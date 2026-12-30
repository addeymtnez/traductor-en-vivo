package app.traductorenvivo

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.cos
import kotlin.math.sin

class PhotoTest {
    /** Una línea en su sitio, girada [angle] grados. */
    private fun line(text: String, left: Int, top: Int, width: Int, height: Int = 40, angle: Double = 0.0) = text to
        listOf(left to top, left + width to top, left + width to top + height, left to top + height).map { (x, y) ->
            val turn = Math.toRadians(angle)
            Spot((x * cos(turn) - y * sin(turn)).toFloat(), (x * sin(turn) + y * cos(turn)).toFloat())
        }

    private fun texts(vararg lines: Read) = photoParagraphs(listOf(lines.toList())).map { it.text }

    @Test fun aParagraphIsReadWhole() = assertEquals(
        listOf("Please do not leave your bags unattended in this information area. Thank you."),
        texts(line("Please do not leave your bags", 0, 0, 600), line("unattended in this infor-", 0, 50, 590), line("mation area. Thank you.", 0, 100, 400)))

    @Test fun menuDishesAreSeparate() = assertEquals(listOf("Chicken soup", "Beef stew with rice", "Green salad"),
        texts(line("Chicken soup", 0, 0, 200), line("Beef stew with rice", 0, 50, 400), line("Green salad", 0, 100, 180), line("12.50", 0, 160, 80)))

    @Test fun namesDoNotCutASentence() = assertEquals(listOf("Welcome to New York"),
        texts(line("Welcome to", 0, 0, 300), line("New York", 0, 50, 260)))

    @Test fun lettersMeasureTheSameWithOrWithoutTails() {
        val menu = photoParagraphs(listOf(listOf(line("Sopa de pollo", 0, 0, 340, 55)), listOf(line("Ensalada verde", 0, 100, 380, 43))))
        assertEquals(menu[0].letter, menu[1].letter, 1f)
    }

    @Test fun titlesAndListsAreSeparate() {
        assertEquals(listOf("Important", "The office will be closed tomorrow."),
            texts(line("Important", 0, 0, 380, 80), line("The office will be closed", 0, 90, 600), line("tomorrow.", 0, 140, 200)))
        assertEquals(2, texts(line("- Wash your hands before eating", 0, 0, 600), line("- Close the door when you leave", 0, 50, 590)).size)
    }

    @Test fun shoutedSignsAreReadInLowerCase() {
        val sign = photoParagraphs(listOf(listOf(line("DO NOT", 100, 0, 200), line("ENTER THIS AREA", 0, 50, 400)))).single()
        assertEquals("Do not enter this area", sign.toTranslate)
        assertEquals("NO ENTRE", sign.finish("No entre"))
        assertTrue(sign.centered)
    }

    @Test fun tiltedTextIsStraightened() {
        val tilted = photoParagraphs(listOf(listOf(line("Please keep this door", 100, 100, 500, angle = 12.0), line("closed at all times", 100, 150, 480, angle = 12.0)))).single()
        assertEquals(12f, tilted.angle, 0.1f)
        assertEquals(100f, tilted.left, 1f)
        assertEquals(190f, tilted.bottom, 1f)
    }

    @Test fun aParagraphInSeveralBlocksIsJoined() {
        val blocks = listOf(line("The office will be closed", 0, 0, 600), line("tomorrow because of the storm.", 0, 80, 760, 44),
            line("We will open again on Monday.", 0, 160, 750), line("Room 5", 900, 160, 200)).map { listOf(it) }
        assertEquals(listOf("The office will be closed tomorrow because of the storm. We will open again on Monday.", "Room 5"),
            photoParagraphs(blocks).map { it.text })
    }

    @Test fun languageOfThePhoto() {
        val both = photoParagraphs(listOf(listOf(line("Please wash your hands", 0, 0, 500)), listOf(line("Por favor lávese las manos con agua", 0, 300, 700))))
        val more = photoParagraphs(listOf(listOf(line("The door is on the left and the stairs are here", 0, 600, 900))))
        val (source, rest) = photoSource(both + more, "", "es")
        assertEquals("en", source)
        assertEquals(listOf("Please wash your hands", "The door is on the left and the stairs are here"), rest.map { it.text })
        assertEquals("es" to 3, photoSource(both + more, "es", "en").let { it.first to it.second.size })
    }
}
