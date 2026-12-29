package app.traductorenvivo

import android.content.Context
import android.media.AudioFormat
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice as Speaker
import java.io.ByteArrayOutputStream
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Locale

/** Convierte texto en voz con las voces instaladas en el teléfono y entrega el sonido a [onAudio]. */
class Voice(
    private val context: Context,
    private val onAudio: (samples: ShortArray, rate: Int, language: String) -> Unit,
    private val onError: (message: String, language: String) -> Unit,
    private val chosen: (language: String) -> String = { "" },
) {
    private class Request(val text: String, val language: String, val speed: Int)

    private val lock = Any()
    private var ready: Boolean? = null // null: aún se está abriendo
    private val waiting = mutableListOf<Request>()
    private var turn = 0
    private var count = 0
    private var rate = 0
    private var format = AudioFormat.ENCODING_PCM_16BIT
    private val sound = ByteArrayOutputStream()
    private val speakers = HashMap<String, Speaker>()
    private val tts: TextToSpeech = TextToSpeech(context) { status -> opened(status == TextToSpeech.SUCCESS) }

    init {
        tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String) = Unit
            override fun onBeginSynthesis(id: String, sampleRate: Int, audioFormat: Int, channels: Int) {
                rate = sampleRate
                format = audioFormat
                sound.reset()
            }
            override fun onAudioAvailable(id: String, audio: ByteArray) = sound.write(audio)
            override fun onDone(id: String) {
                val (itsTurn, language) = id.split(":")
                val samples = decode(sound.toByteArray())
                sound.reset()
                if (synchronized(lock) { itsTurn.toInt() == turn }) onAudio(trimSilence(samples, rate), rate, language)
            }
            @Deprecated("Deprecated in Java")
            override fun onError(id: String) = failed(id.split(":")[1])
        })
    }

    private fun decode(bytes: ByteArray): ShortArray {
        val buffer = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        return when (format) {
            AudioFormat.ENCODING_PCM_FLOAT ->
                ShortArray(bytes.size / 4) { (buffer.float * 32767).toInt().coerceIn(-32768, 32767).toShort() }
            AudioFormat.ENCODING_PCM_8BIT -> ShortArray(bytes.size) { (((bytes[it].toInt() and 255) - 128) * 256).toShort() }
            else -> ShortArray(bytes.size / 2) { buffer.short }
        }
    }

    private fun opened(works: Boolean) {
        val requests = synchronized(lock) {
            ready = works
            waiting.toList().also { waiting.clear() }
        }
        requests.forEach { say(it.text, it.language, it.speed) }
    }

    fun say(text: String, language: String, speed: Int) {
        val now = synchronized(lock) {
            if (ready == null) { waiting += Request(text, language, speed); return }
            turn
        }
        if (ready == false) return failed(language)
        if (!prepare(language)) return failed(language)
        tts.setSpeechRate(Pace.rate(speed))
        val id = "$now:$language:${count++}"
        // El sonido llega por onAudioAvailable; el archivo solo es un requisito de Android.
        if (tts.synthesizeToFile(text, Bundle(), File(context.cacheDir, "voz.wav"), id) != TextToSpeech.SUCCESS) failed(language)
    }

    /** Voces de ese idioma que ya están en el teléfono y hablan sin internet: nombre interno → nombre claro. */
    fun available(language: String): Map<String, String> {
        val counts = mutableMapOf<String, Int>()
        return local(language).associate { speaker ->
            val country = speaker.locale.getDisplayCountry(Locale("es")).ifEmpty { "General" }
            val number = counts.merge(country, 1, Int::plus)
            speaker.name to "$country · voz $number"
        }
    }

    private fun local(language: String): List<Speaker> = runCatching { tts.voices.orEmpty() }.getOrDefault(emptySet())
        .filter { it.locale.language == language && !it.isNetworkConnectionRequired &&
            TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in it.features.orEmpty() }
        .sortedWith(compareBy({ it.locale.country }, { it.name }))

    /** Pone la voz elegida; si ya no está, la normal de ese idioma. */
    private fun prepare(language: String): Boolean {
        val name = chosen(language)
        if (name.isNotEmpty()) {
            val speaker = speakers[name] ?: local(language).firstOrNull { it.name == name }?.also { speakers[name] = it }
            if (speaker != null && tts.setVoice(speaker) == TextToSpeech.SUCCESS) return true
        }
        return LOCALES.getValue(language).any { tts.setLanguage(it) >= TextToSpeech.LANG_AVAILABLE }
    }

    private fun failed(language: String) {
        val name = if (language == "es") "español" else "inglés"
        onError("No hay voz en $name. Instálala en Opciones → Instalar más voces y vuelve a elegir la salida.", language)
    }

    fun silence() {
        synchronized(lock) { turn++; waiting.clear() }
        if (ready == true) tts.stop()
    }

    fun close() = tts.shutdown()

    private companion object {
        val LOCALES = mapOf(
            "es" to listOf(Locale("es", "US"), Locale("es", "MX"), Locale("es", "ES")),
            "en" to listOf(Locale.US, Locale.UK),
        )
    }
}
