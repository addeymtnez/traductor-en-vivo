package app.traductorenvivo

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioDeviceInfo.*
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioPlaybackCaptureConfiguration
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.projection.MediaProjection
import android.os.Handler
import android.os.Looper
import android.util.Log
import java.util.concurrent.LinkedBlockingDeque
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.math.abs

/** Aparatos de sonido con nombres que se entienden. */
class Devices(context: Context) {
    private val manager = context.getSystemService(AudioManager::class.java)!!
    private val inputs = setOf(TYPE_BUILTIN_MIC, TYPE_WIRED_HEADSET, TYPE_USB_DEVICE, TYPE_USB_HEADSET)
    private val outputs = setOf(
        TYPE_BUILTIN_SPEAKER, TYPE_WIRED_HEADSET, TYPE_WIRED_HEADPHONES, TYPE_BLUETOOTH_A2DP,
        TYPE_USB_DEVICE, TYPE_USB_HEADSET, TYPE_BLE_HEADSET, TYPE_BLE_SPEAKER, TYPE_HEARING_AID, TYPE_HDMI,
    )

    // El micrófono Bluetooth no se ofrece: al usarlo, Android baja la calidad y corta la voz.
    fun microphones(): Map<String, AudioDeviceInfo> = named(AudioManager.GET_DEVICES_INPUTS, inputs)
    fun speakers(): Map<String, AudioDeviceInfo> = named(AudioManager.GET_DEVICES_OUTPUTS, outputs)

    private fun named(flag: Int, types: Set<Int>): Map<String, AudioDeviceInfo> {
        val out = LinkedHashMap<String, AudioDeviceInfo>()
        manager.getDevices(flag).filter { it.type in types }.forEach { out.putIfAbsent(name(it), it) }
        return out
    }

    /** [changed] recibe si se han quitado unos audífonos. */
    fun watch(changed: (headphonesGone: Boolean) -> Unit): () -> Unit {
        val callback = object : android.media.AudioDeviceCallback() {
            override fun onAudioDevicesAdded(added: Array<out AudioDeviceInfo>?) = changed(false)
            override fun onAudioDevicesRemoved(removed: Array<out AudioDeviceInfo>?) =
                changed(removed.orEmpty().any { it.isSink && isPrivate(it) })
        }
        manager.registerAudioDeviceCallback(callback, null)
        return { manager.unregisterAudioDeviceCallback(callback) }
    }

    companion object {
        const val PHONE_SPEAKER = "Altavoz del teléfono"

        fun name(device: AudioDeviceInfo): String = when (device.type) {
            TYPE_BUILTIN_MIC -> "Micrófono del teléfono"
            TYPE_BUILTIN_SPEAKER -> PHONE_SPEAKER
            TYPE_WIRED_HEADSET, TYPE_WIRED_HEADPHONES -> "Audífonos con cable"
            else -> device.productName.toString().ifBlank { "Otro aparato" }
        }

        /** Con audífonos, el micrófono no oye la voz de la app. */
        fun isPrivate(device: AudioDeviceInfo?) = device != null && device.type in setOf(
            TYPE_WIRED_HEADSET, TYPE_WIRED_HEADPHONES, TYPE_BLUETOOTH_A2DP, TYPE_BLE_HEADSET, TYPE_USB_HEADSET, TYPE_HEARING_AID,
        )
    }
}

/** Escucha el micrófono, o lo que suena en el teléfono si recibe un permiso de captura. */
class Listener(
    device: AudioDeviceInfo?, projection: MediaProjection?,
    private val onAudio: (FloatArray) -> Unit, private val onLost: () -> Unit,
) {
    private var step = 1 // cuántas muestras recibidas hacen una de las que usa el reconocedor
    private val record: AudioRecord
    @Volatile private var running = true

    init {
        // Algunos teléfonos no dejan capturar a 16 kHz: entonces se captura a 48 kHz y se reduce aquí.
        record = open(projection, 1) ?: open(projection, 3) ?: error("Android no abrió el sonido")
        try {
            if (projection == null) record.preferredDevice = device
            record.startRecording()
            check(record.recordingState == AudioRecord.RECORDSTATE_RECORDING) { "otra app lo está usando" }
        } catch (e: IllegalStateException) {
            record.release()
            throw e
        }
        thread(name = "escuchar") { run() }
    }

    @SuppressLint("MissingPermission") // la pantalla pide el permiso antes de llegar aquí
    private fun open(projection: MediaProjection?, times: Int): AudioRecord? {
        val format = AudioFormat.Builder().setSampleRate(RATE * times).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setChannelMask(AudioFormat.CHANNEL_IN_MONO).build()
        val size = maxOf(RATE * times, AudioRecord.getMinBufferSize(RATE * times, AudioFormat.CHANNEL_IN_MONO, format.encoding))
        val builder = AudioRecord.Builder().setAudioFormat(format).setBufferSizeInBytes(size)
        if (projection != null) {
            builder.setAudioPlaybackCaptureConfig(AudioPlaybackCaptureConfiguration.Builder(projection)
                .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                .addMatchingUsage(AudioAttributes.USAGE_GAME)
                .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN).build())
        } else {
            builder.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
        }
        val opened = runCatching { builder.build() }.onFailure { Log.w("Traductor", "Captura a ${RATE * times} Hz", it) }.getOrNull()
        if (opened?.state == AudioRecord.STATE_INITIALIZED) return opened.also { step = times }
        Log.w("Traductor", "Android no abrió la captura a ${RATE * times} Hz")
        opened?.release()
        return null
    }

    private fun run() {
        val buffer = ShortArray(RATE / 10 * step)
        while (running) {
            val read = record.read(buffer, 0, buffer.size)
            if (read < 0) {
                if (running) onLost()
                break
            }
            if (read >= step) onAudio(FloatArray(read / step) { at ->
                var sum = 0
                for (i in at * step until (at + 1) * step) sum += buffer[i]
                sum / (32768f * step)
            })
        }
        record.release()
    }

    fun stop() {
        running = false
        runCatching { record.stop() }
    }
}

/** Pide a las otras apps que bajen el volumen mientras habla la voz. */
class Quieter(context: Context) {
    private val manager = context.getSystemService(AudioManager::class.java)!!
    private val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
        .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
        .setOnAudioFocusChangeListener({}, Handler(Looper.getMainLooper())).build()

    fun set(on: Boolean) { if (on) manager.requestAudioFocus(request) else manager.abandonAudioFocusRequest(request) }
}

/** Dice las frases seguidas, sin huecos, por la salida elegida. [talking] avisa cuando empieza y cuando termina. */
class Player(private val devices: Devices, private val talking: (Boolean) -> Unit, private val notice: (String) -> Unit) {
    private class Phrase(val samples: ShortArray, val rate: Int, val output: String, val language: String) {
        val seconds get() = samples.size.toDouble() / rate + GAP
    }

    private val pending = LinkedBlockingDeque<Phrase>()
    @Volatile private var heardUntil = 0L
    @Volatile private var turn = 0 // cambia al callar, para soltar la frase a medias
    @Volatile private var closed = false
    @Volatile var language = ""
        private set
    @Volatile var device: AudioDeviceInfo? = null // por donde suena de verdad
        private set
    @Volatile private var writing = false
    private var active = false // solo lo usa el hilo «hablar»

    init { thread(name = "hablar") { run() } }

    val speaking get() = writing || pending.isNotEmpty() || System.nanoTime() < heardUntil + ECHO_TAIL
    /** Segundos de voz que aún no se han oído. */
    val behind get() = maxOf(0.0, (heardUntil - System.nanoTime()) / 1e9) + pending.sumOf { it.seconds }

    fun play(samples: ShortArray, rate: Int, output: String, language: String) {
        if (samples.isEmpty()) return
        pending += Phrase(samples, rate, output, language)
        while (pending.size > 1 && behind > MAX_BEHIND) {
            pending.poll()
            notice("Hablan muy rápido: la voz se saltó una frase. Está en los subtítulos.")
        }
    }

    fun stop() {
        pending.clear()
        turn++
        heardUntil = 0
    }

    fun close() {
        closed = true
        stop()
        pending += Phrase(ShortArray(0), RATE, "", "")
    }

    private fun run() {
        var track: AudioTrack? = null
        var rate = 0
        var output = ""
        while (!closed) {
            val phrase = next()
            if (closed) break
            writing = true
            if (!active) { active = true; talking(true) }
            val now = turn
            try {
                val target = if (phrase.output.isEmpty()) null else devices.speakers()[phrase.output]
                if (phrase.output.isNotEmpty() && target == null) {
                    pending.clear()
                    notice("«${phrase.output}» no está conectado. Elige otra salida para la voz.")
                    continue
                }
                if (track == null || rate != phrase.rate || output != phrase.output) {
                    // Primero se termina de oír lo que suena por el otro aparato.
                    while (System.nanoTime() < heardUntil && now == turn) Thread.sleep(20)
                    track?.release()
                    track = open(phrase.rate).also { it.preferredDevice = target; it.play() }
                    rate = phrase.rate
                    output = phrase.output
                }
                if (System.nanoTime() > heardUntil + ASLEEP) {
                    track.write(ShortArray(rate / 4), 0, rate / 4) // los audífonos Bluetooth tardan en despertar
                    heardUntil = System.nanoTime() + 250_000_000L
                }
                language = phrase.language
                val samples = phrase.samples + ShortArray((GAP * rate).toInt())
                heardUntil = maxOf(System.nanoTime(), heardUntil) + (phrase.seconds * 1e9).toLong()
                var at = 0
                while (at < samples.size && now == turn) {
                    val wrote = track.write(samples, at, minOf(rate / 20, samples.size - at))
                    if (wrote < 0) throw IllegalStateException("código $wrote")
                    at += wrote
                    device = track.routedDevice ?: target
                }
                if (now != turn) {
                    track.pause()
                    track.flush()
                    track.play()
                    heardUntil = 0
                }
            } catch (e: Exception) {
                pending.clear()
                heardUntil = 0
                track?.release()
                track = null
                notice("No se pudo usar la salida de la voz (${e.message}). Elige otra.")
            } finally {
                writing = false
            }
        }
        track?.release()
    }

    /** Espera la próxima frase. Si tarda en llegar, avisa de que la voz terminó. */
    private fun next(): Phrase {
        while (active) {
            val rest = maxOf(0, heardUntil + CALM - System.nanoTime())
            pending.poll(rest, TimeUnit.NANOSECONDS)?.let { return it }
            if (System.nanoTime() >= heardUntil + CALM) { active = false; talking(false) }
        }
        return pending.take()
    }

    private fun open(rate: Int): AudioTrack {
        val format = AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()
        return AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .setAllowedCapturePolicy(AudioAttributes.ALLOW_CAPTURE_BY_NONE).build()) // no se traduce a sí misma
            .setAudioFormat(format).setBufferSizeInBytes(rate / 2).build()
    }

    private companion object {
        const val GAP = 0.2
        const val MAX_BEHIND = 12.0
        const val ECHO_TAIL = 400_000_000L
        const val CALM = 700_000_000L // para no subir y bajar el vídeo entre dos frases
        const val ASLEEP = 1_500_000_000L
    }
}

fun peak(samples: FloatArray): Float = samples.maxOfOrNull { abs(it) } ?: 0f
