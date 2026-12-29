package app.traductorenvivo

private val TITLES = setOf("mr", "mrs", "ms", "dr", "prof", "st", "sr", "sra", "srta", "dra", "vs")
private val STARTERS = setOf(
    "he", "she", "it", "they", "we", "i", "you", "the", "this", "that", "but", "and", "so", "in", "my", "there",
)
private val SUBJECTS = STARTERS + setOf(
    "yo", "tú", "él", "ella", "ellos", "ellas", "nosotros", "el", "la", "los", "las", "eso", "esto", "no", "me", "se",
)
private val INITIALS = Regex("(?:[a-z]\\.)+[a-z]")
private const val EDGES = " \"'()¿¡"

/** ¿Termina una frase en [word]? El punto de «Dr.», «U.S.» o «p.m.» no siempre la termina. */
fun endsSentence(word: String, following: String): Boolean {
    val w = word.trim { it in EDGES }
    val f = following.trim { it in EDGES }
    if (w.endsWith("?") || w.endsWith("!")) return true
    if (!w.endsWith(".") || f.firstOrNull()?.isLowerCase() == true) return false
    val core = w.trimEnd('.').lowercase()
    if (core in TITLES) return false
    if (INITIALS.matches(core) && core != "a.m" && core != "p.m") {
        return f.lowercase().takeWhile { it.isLetterOrDigit() } in STARTERS // «U.S. Army» sigue; «U.S. He…» no
    }
    return true
}

/** ¿Empieza en [word] otra idea completa? «…, but you get» sí; «reflection, and dispersion» no. */
fun startsClause(before: String, word: String, following: String): Boolean {
    if (before.trimEnd().lastOrNull() !in listOf(',', ';')) return false
    val w = word.trim().lowercase()
    if (w in setOf("but", "because", "although", "pero", "porque", "aunque")) return true
    return w in setOf("and", "so", "or", "y", "así", "o") && following.trim(' ', ',', '.').lowercase() in SUBJECTS
}

fun words(text: String): List<String> = text.split(' ', '\n').filter { it.isNotBlank() }

/** El traductor se salta frases si recibe varias juntas, así que se traducen por separado. */
fun splitSentences(text: String): List<String> {
    val words = words(text)
    val out = mutableListOf<String>()
    var start = 0
    for (i in words.indices) {
        if (i + 1 == words.size || endsSentence(words[i], words[i + 1])) {
            out += words.subList(start, i + 1).joinToString(" ")
            start = i + 1
        }
    }
    return out
}

// Para que «\b» y «\w» cuenten las tildes. Android ya lo hace solo y no acepta esta marca.
private val ACCENTS = if (runCatching { Regex("(?U)a") }.isSuccess) "(?U)" else ""

private fun rule(pattern: String, replacement: String) =
    Regex(ACCENTS + pattern, RegexOption.IGNORE_CASE) to replacement

private val FILLERS = mapOf(
    "en" to listOf(
        rule("\\b(?:u+m+|u+h+|uhm|erm|hmm+)\\b[,.]?\\s*", ""),
        rule(",\\s*(?:you know|i mean|like|sort of|kind of)\\s*,\\s*", " "),
        rule("^(?:you know|i mean),\\s*", ""),
        rule(",\\s*you know(?=[.?!]|$)", ""),
        rule("^((?:and |but |so )?)it's like,\\s*", "$1"),
        rule("\\b(of|was|is|and) like,\\s*", "$1 "),
        rule("\\b(i|you|he|she|it|we|they|the|a|an|and|but|or|so|to|of|in|on|at|is|was|my|your|this|if|as|with|for)" +
            "(?:,?\\s+\\1\\b)+", "$1"), // «we, we should»
    ),
    "es" to listOf(
        rule("\\b(?:e+h+|e+m+|m+h*m+)\\b[,.]?\\s*", ""),
        rule(",\\s*(?:o sea|este|digamos|sabes)\\s*,\\s*", " "),
        rule("^(?:o sea|este),\\s*", ""),
        rule("\\b(yo|tú|él|el|la|los|las|un|una|y|pero|o|de|en|que|a|con|por|para|es|mi|su|si)(?:,?\\s+\\1\\b)+", "$1"),
    ),
)
private val STUTTER = rule("\\b(\\w+(?: \\w+){1,2}),?\\s+\\1\\b", "$1") // «we should, we should»

/** Quita «um», «you know» y tartamudeos. Si no quedara nada, devuelve el texto tal cual. */
fun withoutFillers(text: String, language: String): String {
    val clean = (FILLERS.getValue(language) + STUTTER)
        .fold(text) { t, (pattern, replacement) -> pattern.replace(t, replacement) }
        .trim(' ', ',')
    if (clean.none { it.isLetterOrDigit() }) return text
    return if (text.first().isUpperCase()) clean.replaceFirstChar { it.uppercase() } else clean
}

/** El modelo aprendió de subtítulos y a veces añade guiones de diálogo o una respuesta inventada. */
fun tidy(translation: String, original: String): String {
    var out = translation
    if (!original.trimStart().startsWith("-")) out = out.removePrefix("-").trim()
    if (" - " !in original) out = out.substringBefore(" - ")
    return out.replace(Regex("\\s+([.,;!?])"), "$1")
}

/** Reconoce si un texto está en inglés o en español. */
object Language {
    private val EN = ("the a an and or but if of to in on at by for with from is are was were be been am do does did " +
        "have has had will would can could should not don't it's i'm that's you're this that these those it he she we " +
        "they you i my your his her our their what who when where why how there here all some more very just about " +
        "like know think want need get go going one two time people good because so than then up out").split(" ").toSet()
    private val ES = ("el la los las un una unos unas y o pero si de del al en por para con sin es son era está están " +
        "ser estar soy estoy ha he han hay había muy más que qué quien quién cuando cuándo donde dónde como cómo " +
        "porque no lo le les se te mi tu su nos sus mis yo tú él ella nosotros ellos esto eso esta este ese esa todo " +
        "todos también ya bien quiero puedo tengo tiene va vamos aquí ahora hasta desde sobre entre cada otro").split(" ").toSet()
    private val EN_FORM = Regex("th|wh|sh|oo|ee|ck|gh|w|k|ing$|ed$|tion$|ly$|'")
    private val ES_FORM = Regex("[áéíóúñü]|ción$|ado$|ada$|ando$|iendo$|mente$|[aeiou]s?$|ll|rr")

    /** «en», «es», o null si no hay forma de saberlo («No»). */
    fun guess(text: String): String? {
        if (Phrases.knows(text, "en") && Phrases.knows(text, "es")) return null
        val score = score(text, emptySet(), emptySet())
        return if (score > 0) "es" else if (score < 0) "en" else null
    }

    // Palabras que ayudan cuando se escribe deprisa y sin tildes.
    private val EN_WRITTEN = "please tomorrow today cant dont im hello thanks".split(" ").toSet()
    private val ES_WRITTEN = setOf("hoy", "hola", "gracias")

    /** Para texto escrito. Positivo: español. Negativo: inglés. Cuanto más lejos de cero, más seguro. */
    fun score(text: String): Double = score(text, EN_WRITTEN, ES_WRITTEN + ACCENTED.keys)

    private fun score(text: String, moreEn: Set<String>, moreEs: Set<String>): Double {
        val known = Phrases.knows(text, "en")
        if (known != Phrases.knows(text, "es")) return if (known) -9.0 else 9.0
        var score = 0.0
        for (raw in words(text.lowercase().replace('’', '\''))) {
            val word = raw.trim { !it.isLetterOrDigit() }
            if (word.isEmpty()) continue
            val es = word in ES || word in moreEs
            val en = word in EN || word in moreEn
            if (es) score += 2
            if (en) score -= 2
            if (!es && !en) {
                score += 0.6 * ES_FORM.findAll(word).count() - 0.8 * EN_FORM.findAll(word).count()
            }
        }
        if ('¿' in text || '¡' in text) score += 3
        return score
    }
}
