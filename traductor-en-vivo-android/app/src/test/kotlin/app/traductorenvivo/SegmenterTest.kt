package app.traductorenvivo

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SegmenterTest {
    /** Cada segundo oído «dice» el siguiente texto de la lista. */
    private class Fake(private vararg val texts: String) : Recognizer {
        private var heard = 0
        var finished = 0
        override fun accept(samples: FloatArray) { heard += samples.size }
        override fun text() = texts[(heard / RATE - 1).coerceIn(0, texts.size - 1)]
        override fun finish() = text().also { finished++ }
    }

    private val second = FloatArray(RATE) { 0.1f }
    private var voice = true
    private fun segmenter(vararg recognizers: Pair<String, Recognizer>) = Segmenter(mapOf(*recognizers)) { voice }
    private fun Segmenter.run(seconds: Int) = (1..seconds).flatMap { feed(second) }
    private fun List<Hypothesis>.finals() = filter { it.final }.map { it.text }

    @Test fun sentenceIsDeliveredWhenTheNextOneStarts() {
        val s = segmenter("en" to Fake("Good", "Good morning. How", "Good morning. How are you"))
        val out = s.run(3)
        assertEquals(listOf("Good morning."), out.finals())
        assertEquals("How are you", out.last().text)
        assertTrue(out.last().id > out.first { it.final }.id)
        voice = false
        assertEquals(listOf("How are you"), s.feed(second).finals())
    }

    @Test fun pauseClosesTheSentenceOnlyOnce() {
        val fake = Fake("Hello there")
        val s = segmenter("en" to fake)
        s.run(2)
        voice = false
        assertEquals(listOf("Hello there"), s.feed(second).finals())
        assertTrue(s.feed(second).isEmpty() && s.finish().isEmpty())
        assertEquals(1, fake.finished)
    }

    @Test fun longSentenceIsDeliveredInParts() {
        val text = "you get started maybe a little slowly, but you get enough done in the week"
        val out = segmenter("en" to Fake(text)).run(6)
        assertEquals(listOf("you get started maybe a little slowly,"), out.finals())
    }

    @Test fun someoneWhoNeverPausesIsStillTranslated() {
        val text = (1..30).joinToString(" ") { "word$it" }
        assertEquals(1, segmenter("en" to Fake(text)).run(13).finals().size)
    }

    @Test fun conversationPicksTheRightLanguage() {
        val spanish = segmenter("es" to Fake("Quiero cambiar mi cita"), "en" to Fake("Key arrow camber me cheetah")).run(1).last()
        assertEquals("es" to "Quiero cambiar mi cita", spanish.language to spanish.text)
        val english = segmenter("es" to Fake("Can I change my apointmen"), "en" to Fake("Can I change my appointment")).run(1).last()
        assertEquals("en" to "Can I change my appointment", english.language to english.text)
    }

    @Test fun silenceIsNotSentToTheRecognizers() {
        voice = false
        val fake = Fake("nada")
        assertTrue(segmenter("en" to fake).run(5).isEmpty())
        assertEquals(0, fake.finished)
    }
}
