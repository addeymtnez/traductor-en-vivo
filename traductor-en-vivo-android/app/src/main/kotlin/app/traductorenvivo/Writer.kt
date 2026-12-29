package app.traductorenvivo

import java.io.File
import java.text.Normalizer
import java.util.concurrent.Executors

/** Traduce texto escrito, sin escuchar nada. Si llega otro texto, deja el anterior. */
class Writer(private val models: File, private val listener: Listener) {
    interface Listener {
        fun onWriting(message: String, error: Boolean)
        fun onWritten(turn: Int, text: String, source: String, done: Boolean)
    }

    private val work = Executors.newSingleThreadExecutor()
    private val translators = mutableMapOf<String, Translator>() // solo se usa en el hilo de [work]
    @Volatile private var turn = 0

    /** [source]: idioma del texto, o null para reconocerlo. [fallback]: el que se supone si no se nota. */
    fun translate(text: String, source: String?, fallback: String): Int {
        val mine = ++turn
        work.execute {
            if (mine != turn) return@execute
            try {
                val (result, language) = translateWritten(text, source, fallback, ::has, { sentence, from -> open(from, mine).written(sentence) }) {
                    partial, from -> listener.onWritten(mine, partial, from, false); mine == turn
                }
                if (result != null) listener.onWritten(mine, result, language, true)
            } catch (e: Throwable) {
                if (mine == turn) listener.onWriting("No se pudo traducir. ¿Hay internet y espacio libre? (${e.message})", true)
            }
        }
        return mine
    }

    private fun has(source: String) = Models.missing(models, Models.writing(source)) == 0L

    private fun open(source: String, mine: Int): Translator = translators.getOrPut(source) {
        if (!has(source)) {
            var shown = -1
            Models.download(models, Models.writing(source), { mine != turn }) { percent ->
                if (percent != shown) listener.onWriting("Descargando lo necesario… $percent %. Solo la primera vez.", false)
                shown = percent
            }
        }
        listener.onWriting("Traduciendo…", false)
        Translator(File(models, Models.translation(source)), source)
    }

    fun cancel() { turn++ }

    /** Suelta la memoria cuando termine lo que esté haciendo. */
    fun close() {
        turn++
        work.execute { translators.values.forEach { it.close() }; translators.clear() }
        work.shutdown()
    }
}

/**
 * Traduce línea a línea. Devuelve la traducción y el idioma del texto; sin traducción si [progress] pide parar.
 * [has]: si ya está descargado lo necesario para traducir desde ese idioma.
 */
fun translateWritten(
    text: String, source: String?, fallback: String, has: (String) -> Boolean,
    translate: (sentence: String, source: String) -> String, progress: (text: String, source: String) -> Boolean,
): Pair<String?, String> {
    fun run(from: String): String? {
        val lines = mutableListOf<String>()
        for (line in text.lines()) {
            lines += ""
            for (piece in pieces(line)) {
                var result = translate(if (from == "es") withAccents(piece) else piece, from)
                if (piece.last() !in ".!?…") result = result.removeSuffix(".") // si no pusiste punto, no se inventa
                lines[lines.lastIndex] = "${lines.last()} $result".trim()
                if (!progress(lines.joinToString("\n"), from)) return null
            }
        }
        return lines.joinToString("\n")
    }
    if (source != null) return run(source) to source
    val score = Language.score(text)
    val first = if (score > 0) "es" else if (score < 0) "en" else fallback
    val result = run(first)
    val second = if (first == "es") "en" else "es"
    if (result != null && kotlin.math.abs(score) < 2 && same(result, text) && has(second)) {
        // «house» no cambia al traducirla del español: era inglés.
        val again = run(second)
        if (again == null || !same(again, text)) return again to second
    }
    return result to first
}

private fun same(a: String, b: String): Boolean {
    fun key(text: String) = text.lowercase().filter { it.isLetterOrDigit() }
    return key(a) == key(b)
}

private const val MAX_WORDS = 50 // el modelo recorta las frases muy largas

/** Frases de una línea. Las muy largas se parten, mejor por una coma. */
fun pieces(line: String): List<String> {
    val words = line.split(Regex("\\s+")).filter { it.isNotEmpty() }
    val out = mutableListOf<String>()
    var start = 0
    for (i in words.indices) {
        val size = i + 1 - start
        if (i + 1 == words.size || endsSentence(words[i], words[i + 1]) || size == MAX_WORDS ||
            size > MAX_WORDS / 2 && words[i].last() in ",;:") {
            out += words.subList(start, i + 1).joinToString(" ")
            start = i + 1
        }
    }
    return out
}

/** Palabras que sin tilde (o sin ñ) no significan otra cosa. */
val ACCENTED: Map<String, String> = ("mañana también adiós día días aquí allí ahí después teléfono médico médica número español " +
    "española niño niña niños niñas sábado miércoles así todavía inglés café perdón jamás además rápido fácil difícil próximo " +
    "próxima último última más quizás quizá reunión dirección atención información habitación estación canción televisión baño " +
    "año años señor señora pequeño pequeña cumpleaños compañero compañera sueño mamá podría podrías debería quería tenía había " +
    "gustaría estaría llámame déjame avísame espérame ayúdame están será serán según través").split(" ")
    .associateBy { Normalizer.normalize(it, Normalizer.Form.NFD).replace(Regex("\\p{Mn}+"), "") }

private val QUESTIONS = listOf(
    "\\bcomo (?=est[aá])" to "cómo ", "\\bdonde (?=est[aá])" to "dónde ", "\\bque (?=(?:tal|horas?)\\b)" to "qué ",
    "(?<=cómo )estas\\b" to "estás", "(?<=cómo )esta\\b" to "está", "(?<=dónde )estas\\b" to "estás", "(?<=dónde )esta\\b" to "está",
).map { (pattern, right) -> Regex(pattern, RegexOption.IGNORE_CASE) to right }

/** Mucha gente escribe sin tildes y el modelo entiende otra cosa: «como estas» no es «cómo estás». */
fun withAccents(text: String): String {
    fun like(original: String, right: String) =
        if (original.first().isUpperCase()) right.replaceFirstChar { it.uppercase() } else right
    val words = Regex("[\\p{L}\\p{N}]+").replace(text) { found -> ACCENTED[found.value.lowercase()]?.let { like(found.value, it) } ?: found.value }
    return QUESTIONS.fold(words) { t, (pattern, right) -> pattern.replace(t) { like(it.value, right) } }
}
