package app.traductorenvivo

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TextTest {
    @Test fun sentencesEndWhereTheyShould() {
        assertEquals(listOf("Dr. Smith came.", "He sat down."), splitSentences("Dr. Smith came. He sat down."))
        assertEquals(listOf("The U.S. Army left at 5 p.m.", "We stayed."), splitSentences("The U.S. Army left at 5 p.m. We stayed."))
    }

    @Test fun clausesAreNotLists() {
        assertTrue(startsClause("slowly,", "but", "you"))
        assertTrue(startsClause("tarde,", "y", "yo"))
        assertFalse(startsClause("reflection,", "and", "dispersion"))
        assertFalse(startsClause("slowly", "but", "you"))
    }

    @Test fun fillersDisappear() {
        assertEquals("So we should go.", withoutFillers("So, um, you know, we should, we should go.", "en"))
        assertEquals("Yo, quiero que vengas.", withoutFillers("Yo, eh, quiero que que vengas.", "es"))
        assertEquals("Um.", withoutFillers("Um.", "en"))
    }

    @Test fun shortPhrasesAreFixed() {
        assertEquals("¿De verdad?", Phrases.lookup("Really?", "en"))
        assertEquals("Thank you.", Phrases.lookup("Gracias.", "es"))
        assertNull(Phrases.lookup("The train leaves at nine.", "en"))
    }

    @Test fun languageIsRecognised() {
        assertEquals("es", Language.guess("Quiero cambiar mi cita para el lunes."))
        assertEquals("en", Language.guess("Can I change my appointment?"))
        assertEquals("es", Language.guess("Buenos días"))
        assertEquals("en", Language.guess("Good morning"))
        assertNull(Language.guess("No."))
    }

    @Test fun translationIsTidied() {
        assertEquals("Comience despacio.", tidy("- Comience despacio .", "Start slowly."))
        assertEquals("¿Vienes?", tidy("¿Vienes? - Sí.", "Are you coming?"))
    }

    @Test fun voiceSpeedsUpOneStepAtATime() {
        val pace = Pace()
        assertEquals(listOf(2, 3, 4, 4, 3, 2), listOf(0.0, 9.0, 9.0, 9.0, 0.0, 0.0).map { pace.next(2, it) })
    }

    @Test fun silenceIsTrimmed() {
        val samples = ShortArray(16000) { if (it in 8000..9000) 5000 else 0 }
        assertTrue(trimSilence(samples, 16000).size in 2200..2300)
        assertEquals(0, trimSilence(ShortArray(100), 16000).size)
    }

    // --- texto escrito ---

    /** «house» solo se traduce si se lee como inglés. */
    private fun fake(text: String, source: String) = when {
        source == "en" && text.lowercase() == "house" -> "casa."
        source == "es" && text.lowercase().trimEnd('.') == "casa" -> "house."
        ' ' !in text -> text
        else -> "[$source] $text"
    }

    private fun write(text: String, source: String? = null, has: Boolean = true) =
        translateWritten(text, source, "es", { has }, ::fake) { _, _ -> true }

    @Test fun writtenTextKeepsLinesAndFullStops() {
        assertEquals("house\n\n[es] mi casa es grande." to "es", write("casa\n\nmi casa es grande."))
        assertEquals("house." to "es", write("casa.", "es"))
        val stopped = translateWritten("casa", "es", "es", { true }, ::fake) { _, _ -> false }
        assertNull(stopped.first)
    }

    @Test fun singleWordsAreTriedInBothDirections() {
        assertEquals("casa" to "en", write("house"))
        assertEquals("house" to "es", write("house", has = false)) // no se descarga nada solo para probar
        assertEquals("Madrid", write("Madrid").first)
    }

    @Test fun longTextIsCutWithoutLosingWords() {
        val line = (0 until 130).joinToString(" ") { "palabra$it" + if (it == 40) "," else "" }
        val parts = pieces(line)
        assertEquals(line, parts.joinToString(" "))
        assertTrue(parts.first().endsWith("40,") && parts.all { words(it).size <= 50 })
    }

    @Test fun forgottenAccentsAreAdded() {
        assertEquals("Mañana no puedo, cómo estás", withAccents("Manana no puedo, como estas"))
        assertEquals("Dónde está el niño? Qué tal", withAccents("Donde esta el nino? Que tal"))
        assertEquals("Quiero estas flores como regalo", withAccents("Quiero estas flores como regalo"))
    }

    @Test fun writtenLanguageIsRecognised() {
        for (text in listOf("manana no puedo ir", "que mañana y no puedo", "Buenos días", "hola como estas"))
            assertTrue(text, Language.score(text) > 0)
        for (text in listOf("i cant come tomorrow", "Can you call me later", "Good morning")) assertTrue(text, Language.score(text) < 0)
    }
}
