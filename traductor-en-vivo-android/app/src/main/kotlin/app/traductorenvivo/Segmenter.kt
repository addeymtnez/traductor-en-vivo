package app.traductorenvivo

const val RATE = 16000

/** Una frase reconocida. Mientras no sea [final], el texto puede cambiar. */
data class Hypothesis(
    val id: Int, val text: String, val final: Boolean, val language: String,
    val lag: Double = 0.0, // segundos desde que se dijo la última palabra
)

/** Reconocedor de voz en vivo de un idioma. */
interface Recognizer {
    fun accept(samples: FloatArray)
    fun text(): String
    /** Texto definitivo de lo oído. Deja el reconocedor listo para otra frase. */
    fun finish(): String
    /** Segundos oídos después de la última palabra reconocida. */
    val lag: Double get() = 0.0
}

/** Decide qué parte de lo que se oye ya es una frase terminada y cuál sigue cambiando. */
class Segmenter(
    private val recognizers: Map<String, Recognizer>,
    private val hearsVoice: (FloatArray) -> Boolean, // falso tras una pausa
) {
    private val keep = ArrayDeque<FloatArray>() // justo antes de la voz, para no perder la primera sílaba
    private var talking = false
    private var language: String? = null // el de la frase en curso, si ya es seguro
    private var lastLanguage = recognizers.keys.first()
    private var done = 0 // palabras ya entregadas de lo que lleva reconocido
    private var seconds = 0.0 // desde la última entrega
    private var shown = ""
    private var id = 0

    fun feed(samples: FloatArray): List<Hypothesis> {
        val voice = hearsVoice(samples)
        if (!talking) {
            keep += samples
            while (keep.sumOf { it.size } > KEEP * RATE + samples.size) keep.removeFirst()
            if (!voice) return emptyList()
            talking = true
            while (keep.isNotEmpty()) accept(keep.removeFirst())
        } else {
            accept(samples)
            if (!voice) return finish()
        }
        return update()
    }

    /** Cierra lo pendiente (en cada pausa y al parar). */
    fun finish(): List<Hypothesis> {
        if (!talking) return emptyList()
        talking = false
        val texts = recognizers.mapValues { it.value.finish() }
        val code = language ?: recognize(texts)
        val rest = words(texts.getValue(code)).drop(done).joinToString(" ")
        done = 0
        seconds = 0.0
        language = null
        lastLanguage = code
        return if (rest.none { it.isLetterOrDigit() }) emptyList() else listOf(deliver(rest, code))
    }

    private fun accept(samples: FloatArray) {
        recognizers.values.forEach { it.accept(samples) }
        seconds += samples.size.toDouble() / RATE
    }

    private fun update(): List<Hypothesis> {
        val texts = recognizers.mapValues { it.value.text() }
        val code = language ?: recognize(texts)
        if (recognizers.size == 1 || words(texts.getValue(code)).size >= SURE_WORDS) language = code
        var words = words(texts.getValue(code)).drop(done)
        val out = mutableListOf<Hypothesis>()
        while (language != null) {
            val cut = cutIndex(words)
            if (cut == 0) break
            out += deliver(words.take(cut).joinToString(" "), code)
            done += cut
            seconds = 0.0
            words = words.drop(cut)
        }
        val text = words.joinToString(" ")
        if (text.isNotEmpty() && text != shown) out += Hypothesis(id, text, false, code, recognizers.getValue(code).lag)
        shown = text
        return out
    }

    /** El reconocedor español escribe bien los dos idiomas; el inglés escribe disparates si oye español. */
    private fun recognize(texts: Map<String, String>): String {
        if (texts.size == 1) return texts.keys.first()
        val heard = texts.getValue("es").ifBlank { return if (texts.getValue("en").isBlank()) lastLanguage else "en" }
        val code = Language.guess(heard) ?: lastLanguage
        return if (texts.getValue(code).isBlank()) "es" else code
    }

    /** Cuántas palabras se pueden entregar ya. La última puede estar a medias. */
    private fun cutIndex(words: List<String>): Int {
        for (i in 1..words.size - 1) if (endsSentence(words[i - 1], words[i])) return i
        if (seconds > CLAUSE_SECONDS) {
            for (i in words.size - 2 downTo 4) if (startsClause(words[i - 1], words[i], words[i + 1])) return i
        }
        if (seconds > MAX_SECONDS && words.size > 4) {
            return (words.size - 1 downTo 4).firstOrNull { words[it - 1].endsWith(",") } ?: (words.size - 1)
        }
        return 0
    }

    private fun deliver(text: String, code: String): Hypothesis {
        shown = ""
        return Hypothesis(id++, text, true, code, recognizers.getValue(code).lag)
    }

    private companion object {
        const val KEEP = 0.5
        const val SURE_WORDS = 4
        const val CLAUSE_SECONDS = 4.5 // una frase más larga se entrega por partes para no hacer esperar
        const val MAX_SECONDS = 11.0 // si alguien no hace pausas, se corta aquí
    }
}
