package app.traductorenvivo

import com.k2fsa.sherpa.onnx.EndpointConfig
import com.k2fsa.sherpa.onnx.OnlineModelConfig
import com.k2fsa.sherpa.onnx.OnlineRecognizer
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig
import com.k2fsa.sherpa.onnx.SileroVadModelConfig
import com.k2fsa.sherpa.onnx.Vad
import com.k2fsa.sherpa.onnx.VadModelConfig
import java.io.File
import java.util.concurrent.LinkedBlockingQueue
import kotlin.concurrent.thread

data class Subtitle(
    val id: Int, val english: String, val spanish: String, val final: Boolean, val latency: Double, val source: String,
) {
    /** Primero lo que se dijo y debajo su traducción. */
    fun text() = if (source == "en") "$english\n$spanish" else "$spanish\n$english"
}

/** Oye, reconoce y traduce dentro del teléfono: el sonido no sale de él. [heard]: idiomas que se van a hablar. */
class Engine(private val models: File, private val heard: List<String>, val listener: Listener) {
    interface Listener {
        fun onStatus(message: String, error: Boolean = false)
        fun onReady()
        fun onSubtitle(subtitle: Subtitle)
    }

    private class Chunk(val samples: FloatArray?, val at: Long) // sin sonido: cerrar la frase pendiente
    private class Job(val hypothesis: Hypothesis, val at: Long)

    private val audio = LinkedBlockingQueue<Chunk>()
    private val jobs = ArrayDeque<Job>()
    private val lock = Object()
    @Volatile var closed = false
        private set
    @Volatile var ready = false
        private set
    private var loading = false

    /** Carga los modelos, si hace falta. Se puede llamar otra vez si falló. */
    @Synchronized fun start() {
        if (ready) return listener.onReady()
        if (loading) return
        loading = true
        thread(name = "reconocer") { run() }
    }

    fun push(samples: FloatArray) {
        if (ready && !closed) audio += Chunk(samples, System.nanoTime())
    }

    fun flush() { audio += Chunk(null, System.nanoTime()) }

    fun close() {
        closed = true
        audio += Chunk(null, 0)
        synchronized(lock) { lock.notifyAll() }
    }

    private fun run() {
        val toClose = mutableListOf<() -> Unit>()
        try {
            val recognizers: Map<String, Recognizer>
            val translators: Map<String, Translator>
            val vad: Vad
            try {
                if (Models.missing(models, Models.listening(heard)) > 0) {
                    var shown = -1
                    Models.download(models, Models.listening(heard), { closed }) { percent ->
                        if (percent != shown) listener.onStatus("Descargando lo necesario… $percent %. Solo la primera vez.")
                        shown = percent
                    }
                }
                listener.onStatus("Preparando el traductor…")
                recognizers = heard.associateWith { code ->
                    LiveRecognizer(File(models, Models.speech(code))).also { toClose += it::close }
                }
                translators = heard.associateWith { code ->
                    Translator(File(models, Models.translation(code)), code).also { toClose += it::close }
                }
                vad = Vad(null, VadModelConfig(
                    sileroVadModelConfig = SileroVadModelConfig(
                        model = File(models, "pausas/silero_vad.onnx").path,
                        threshold = 0.5f, minSilenceDuration = PAUSE, minSpeechDuration = 0.15f,
                    ),
                    sampleRate = RATE, numThreads = 1,
                ))
                toClose += vad::release
            } catch (e: Throwable) {
                if (!closed) listener.onStatus("No se pudo preparar el traductor. ¿Hay internet y espacio libre? (${e.message})", true)
                return
            }
            if (closed) return
            val translating = thread(name = "traducir") { translate(translators) }
            toClose.add(0) { translating.join() } // no se puede cerrar un modelo mientras se usa
            ready = true
            listener.onReady()
            listen(Segmenter(recognizers) { samples ->
                vad.acceptWaveform(samples)
                while (!vad.empty()) vad.pop()
                vad.isSpeechDetected()
            })
        } catch (e: Throwable) {
            ready = false // Iniciar vuelve a preparar todo
            if (!closed) listener.onStatus("Se detuvo por un error (${e.message}). Pulsa Iniciar otra vez.", true)
            closed = true
            synchronized(lock) { lock.notifyAll() }
        } finally {
            ready = false
            synchronized(this) { loading = false }
            toClose.forEach { runCatching(it) }
        }
    }

    private fun listen(segmenter: Segmenter) {
        while (!closed) {
            val chunk = audio.take()
            if (closed) return
            val out = if (chunk.samples == null) segmenter.finish() else segmenter.feed(chunk.samples)
            if (out.isEmpty()) continue
            synchronized(lock) {
                jobs.removeAll { !it.hypothesis.final } // un texto provisional viejo ya no sirve
                out.forEach { jobs += Job(it, chunk.at) }
                lock.notifyAll()
            }
        }
    }

    private fun translate(translators: Map<String, Translator>) {
        while (true) {
            val job = synchronized(lock) {
                while (jobs.isEmpty() && !closed) lock.wait()
                if (closed) return
                jobs.removeFirst()
            }
            val heard = job.hypothesis
            val result = try {
                translators.getValue(heard.language).translate(heard.text, heard.final)
            } catch (e: Throwable) {
                listener.onStatus("No se pudo traducir una frase (${e.message}).", true)
                continue
            }
            val (english, spanish) = if (heard.language == "en") heard.text to result else result to heard.text
            listener.onSubtitle(Subtitle(
                heard.id, english, spanish, heard.final, heard.lag + (System.nanoTime() - job.at) / 1e9, heard.language))
        }
    }

    private class LiveRecognizer(folder: File) : Recognizer {
        private val recognizer = OnlineRecognizer(null, OnlineRecognizerConfig(
            modelConfig = OnlineModelConfig(
                transducer = OnlineTransducerModelConfig(
                    encoder = File(folder, "encoder.onnx").path,
                    decoder = File(folder, "decoder.onnx").path,
                    joiner = File(folder, "joiner.onnx").path,
                ),
                tokens = File(folder, "tokens.txt").path,
                numThreads = 2,
            ),
            endpointConfig = EndpointConfig(),
            enableEndpoint = false, // las pausas las decide Segmenter
        ))
        private var stream = recognizer.createStream("")
        private var heard = 0.0
        override var lag = 0.0
            private set

        override fun accept(samples: FloatArray) {
            heard += samples.size.toDouble() / RATE
            stream.acceptWaveform(samples, RATE)
            decode()
        }

        override fun text(): String {
            val result = recognizer.getResult(stream)
            lag = maxOf(0.0, heard - (result.timestamps.lastOrNull() ?: 0f))
            return result.text
        }

        override fun finish(): String {
            // Entiende por bloques: sin silencio detrás se perdería la última palabra.
            stream.acceptWaveform(FloatArray(RATE * 3 / 2), RATE)
            stream.inputFinished()
            decode()
            val text = text()
            stream.release()
            stream = recognizer.createStream("")
            heard = 0.0
            return text
        }

        private fun decode() { while (recognizer.isReady(stream)) recognizer.decode(stream) }

        fun close() {
            stream.release()
            recognizer.release()
        }
    }

    private companion object { const val PAUSE = 0.6f }
}
