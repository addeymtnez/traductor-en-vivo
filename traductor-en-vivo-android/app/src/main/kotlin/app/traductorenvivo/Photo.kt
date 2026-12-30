package app.traductorenvivo

import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin

/** Una línea leída en la foto, ya enderezada. */
class PhotoLine(val text: String, val left: Float, val top: Float, val right: Float, val bottom: Float) {
    val height get() = bottom - top
    val width get() = right - left

    /** Alto de la letra. Sin rabitos (p, g, j…) el renglón mide menos, aunque la letra sea la misma. */
    val letter get() = if (text.any { it in "gjpqyç,;¿¡()" }) height else height / 0.78f
}

/** Líneas que se traducen juntas. [angle]: cuánto hay que girarlas para que caigan en su sitio de la foto. */
class Paragraph(val lines: List<PhotoLine>, val angle: Float) {
    val left = lines.minOf { it.left }
    val top = lines.minOf { it.top }
    val right = lines.maxOf { it.right }
    val bottom = lines.maxOf { it.bottom }
    val lineHeight = lines.map { it.height }.sorted()[lines.size / 2]
    val letter = lines.map { it.letter }.sorted()[lines.size / 2]

    /** Cartel centrado: los márgenes cambian, pero el centro de cada línea coincide. */
    val centered = lines.size > 1 && lines.maxOf { it.left } - left > lineHeight * 0.5f &&
        lines.all { abs((it.left + it.right) / 2 - (left + right) / 2) < lineHeight * 0.7f }

    val text = lines.drop(1).fold(lines.first().text.trim()) { text, line ->
        val next = line.text.trim()
        // «traduc-» + «ción»
        if (text.length > 1 && text.last() == '-' && text[text.length - 2].isLetter() && next.firstOrNull()?.isLowerCase() == true)
            text.dropLast(1) + next
        else "$text $next"
    }

    /** TODO EN MAYÚSCULAS: el modelo lo entiende mal. */
    val shouting = text.count { it.isLetter() } > 3 && text.none { it.isLowerCase() }
    val toTranslate = if (shouting) text.lowercase().replaceFirstChar { it.uppercase() } else text

    fun finish(translation: String) = if (shouting) translation.uppercase() else translation
}

/** Un punto de la foto. */
class Spot(val x: Float, val y: Float)

/** Una línea leída y sus cuatro esquinas, empezando arriba a la izquierda y en el sentido del reloj. */
typealias Read = Pair<String, List<Spot>>

private fun length(line: Read) = line.second.let { abs(it[1].x - it[0].x) + abs(it[1].y - it[0].y) }

private fun angle(lines: List<Read>): Float {
    val c = lines.maxBy(::length).second // en la más larga se nota mejor
    val angle = Math.toDegrees(atan2((c[1].y - c[0].y).toDouble(), (c[1].x - c[0].x).toDouble())).toFloat()
    return if (abs(angle) < 1.5f) 0f else angle
}

/** Todos los párrafos de la foto. A veces un párrafo llega partido en varios bloques: aquí se vuelve a unir. */
fun photoParagraphs(blocks: List<List<Read>>): List<Paragraph> {
    val written = blocks.map { it.filter { (text, corners) -> text.isNotBlank() && corners.size == 4 } }.filter { it.isNotEmpty() }
    if (written.isEmpty()) return emptyList()
    val main = angle(written.flatten())
    val all = mutableListOf<Paragraph>()
    for (next in written.flatMap { block -> split(block, angle(block).let { if (abs(it - main) < 3) main else it }) }) {
        val before = all.lastOrNull()
        if (before != null && continues(before, next)) all[all.lastIndex] = Paragraph(before.lines + next.lines, before.angle) else all += next
    }
    return all.filter { p -> p.text.count { it.isLetter() } >= 2 } // los precios y números se quedan
}

private fun continues(before: Paragraph, next: Paragraph): Boolean {
    val high = before.lineHeight
    val aligned = abs(before.left - next.left) < high * 0.8f || abs(before.left + before.right - next.left - next.right) / 2 < high * 0.7f
    return before.angle == next.angle && aligned && next.top > before.bottom - high * 0.4f &&
        !startsParagraph(before.lines.last(), next.lines.first(), minOf(before.left, next.left), maxOf(before.right, next.right))
}

/** Separa un bloque en párrafos. */
private fun split(written: List<Read>, angle: Float): List<Paragraph> {
    val turn = Math.toRadians(angle.toDouble())
    val lines = written.map { (text, corners) ->
        val x = corners.map { (it.x * cos(turn) + it.y * sin(turn)).toFloat() }
        val y = corners.map { (-it.x * sin(turn) + it.y * cos(turn)).toFloat() }
        PhotoLine(text, x.min(), y.min(), x.max(), y.max())
    }.sortedBy { it.top }
    val left = lines.minOf { it.left }
    val right = lines.maxOf { it.right }

    val groups = mutableListOf(mutableListOf(lines.first()))
    for (line in lines.drop(1)) {
        if (startsParagraph(groups.last().last(), line, left, right)) groups += mutableListOf(line) else groups.last() += line
    }
    return groups.map { Paragraph(it, angle) }
}

private val BULLET = Regex("^(?:[-–•*·]\\s|\\d{1,2}[.)]\\s)")

private fun startsParagraph(before: PhotoLine, line: PhotoLine, left: Float, right: Float): Boolean {
    val text = line.text.trim()
    val ratio = line.letter / before.letter
    if (ratio > 1.4f || ratio < 0.7f || line.top - before.bottom > maxOf(before.height, line.height) * 1.4f) return true
    if (BULLET.containsMatchIn(text)) return true
    if (text.none { it.isLetter() }) return true // un precio
    val last = before.text.trim()
    val short = right - before.right > (right - left) * 0.25f
    if (last.last() in ".:!?") return short // punto y aparte
    // Mayúscula sin punto antes: platos de un menú, títulos… Los carteles en mayúsculas y «Welcome to / New York» van juntos.
    val joins = !last.last().isLetterOrDigit() || last.substringAfterLast(' ').lowercase() in JOINING
    return !joins && text.first().isUpperCase() && text.any { it.isLowerCase() }
}

private val JOINING = ("the a an of to in on at by for with from and or your my our de del la el los las un una y o a en con por para " +
    "su tu mi al").split(" ").toSet()

/** Qué se traduce de la foto y desde qué idioma. [direction] vacío: se reconoce solo. */
fun photoSource(found: List<Paragraph>, direction: String, fallback: String): Pair<String, List<Paragraph>> {
    if (direction.isNotEmpty()) return direction to found
    val score = found.sumOf { Language.score(it.toTranslate).coerceIn(-9.0, 9.0) }
    val source = if (score > 0) "es" else if (score < 0) "en" else fallback
    // En un cartel en los dos idiomas, lo que ya está en el otro se deja como está.
    val rest = found.filter { p -> Language.score(p.toTranslate).let { if (source == "es") it > -3 else it < 3 } }
    return source to rest
}
