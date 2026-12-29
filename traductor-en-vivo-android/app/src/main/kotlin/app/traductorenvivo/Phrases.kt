package app.traductorenvivo

/** Expresiones cortas con traducción fija: con tan pocas palabras el modelo se inventa el resto. */
private val EN_ES = mapOf(
    "yes" to "Sí", "yeah" to "Sí", "yep" to "Sí", "yup" to "Sí", "yes yes" to "Sí, sí", "yeah yeah" to "Sí, sí",
    "no" to "No", "nope" to "No", "no no" to "No, no", "maybe" to "Quizás", "not really" to "La verdad es que no",
    "okay" to "De acuerdo", "ok" to "De acuerdo", "all right" to "Está bien", "alright" to "Está bien",
    "right" to "Correcto", "exactly" to "Exacto", "correct" to "Correcto", "absolutely" to "Por supuesto",
    "sure" to "Claro", "of course" to "Por supuesto", "definitely" to "Sin duda", "got it" to "Entendido",
    "i see" to "Ya veo", "i understand" to "Entiendo", "i know" to "Lo sé", "i don't know" to "No lo sé",
    "i think so" to "Creo que sí", "i don't think so" to "Creo que no", "me too" to "Yo también", "hello" to "Hola",
    "hi" to "Hola", "hey" to "Oye", "hi there" to "Hola", "hi everyone" to "Hola a todos",
    "hello everyone" to "Hola a todos", "welcome" to "Bienvenidos", "welcome back" to "Bienvenidos de nuevo",
    "good morning" to "Buenos días", "good afternoon" to "Buenas tardes", "good evening" to "Buenas noches",
    "good night" to "Buenas noches", "good morning everyone" to "Buenos días a todos", "bye" to "Adiós",
    "bye bye" to "Adiós", "goodbye" to "Adiós", "see you" to "Nos vemos", "see you later" to "Hasta luego",
    "see you tomorrow" to "Hasta mañana", "take care" to "Cuídate", "have a nice day" to "Que tengas un buen día",
    "have a good day" to "Que tengas un buen día", "nice to meet you" to "Mucho gusto",
    "how are you" to "¿Cómo estás?", "how are you doing" to "¿Cómo estás?", "i'm fine" to "Estoy bien",
    "i'm good" to "Estoy bien", "thank you" to "Gracias", "thanks" to "Gracias",
    "thank you very much" to "Muchas gracias", "thank you so much" to "Muchísimas gracias",
    "thanks a lot" to "Muchas gracias", "you're welcome" to "De nada", "no problem" to "No hay problema",
    "no worries" to "No te preocupes", "please" to "Por favor", "sorry" to "Perdón", "i'm sorry" to "Lo siento",
    "excuse me" to "Disculpa", "wow" to "¡Guau!", "oh" to "Oh", "oh my god" to "¡Dios mío!", "great" to "Genial",
    "good" to "Bien", "nice" to "Qué bien", "perfect" to "Perfecto", "awesome" to "Genial", "cool" to "Genial",
    "good job" to "Buen trabajo", "well done" to "Bien hecho", "congratulations" to "Felicidades",
    "good luck" to "Buena suerte", "wait" to "Espera", "stop" to "Para", "help" to "Ayuda", "listen" to "Escucha",
    "look" to "Mira", "come on" to "Vamos", "let's go" to "Vamos", "go ahead" to "Adelante",
    "one moment" to "Un momento", "just a moment" to "Un momento", "so" to "Entonces", "well" to "Bueno",
    "um" to "Eh", "uh" to "Eh", "hmm" to "Mmm", "anyway" to "En fin", "hold on" to "Un momento",
    "hang on" to "Un momento", "hold on a second" to "Un momento", "i mean" to "O sea", "you know" to "Ya sabes",
    "calm down" to "Cálmate", "not at all" to "Para nada", "same here" to "Yo también",
    "fair enough" to "Me parece justo", "for sure" to "Seguro", "totally" to "Totalmente", "oops" to "Uy",
    "shut up" to "Cállate", "hurry up" to "Date prisa", "good point" to "Buen punto",
    "good question" to "Buena pregunta", "next question" to "Siguiente pregunta",
    "next slide" to "Siguiente diapositiva", "cheers" to "Salud", "bless you" to "Salud", "no way" to "Ni hablar",
    "kind of" to "Más o menos", "it depends" to "Depende", "that's right" to "Así es", "my bad" to "Fue culpa mía",
    "guess what" to "¿Sabes qué?", "see?" to "¿Ves?", "what time is it?" to "¿Qué hora es?",
    "what about you?" to "¿Y tú?", "are you okay?" to "¿Estás bien?", "right?" to "¿Verdad?",
    "okay?" to "¿De acuerdo?", "ok?" to "¿De acuerdo?", "really?" to "¿De verdad?", "yes?" to "¿Sí?",
    "yeah?" to "¿Sí?", "what?" to "¿Qué?", "why?" to "¿Por qué?", "who?" to "¿Quién?", "where?" to "¿Dónde?",
    "when?" to "¿Cuándo?", "how?" to "¿Cómo?", "hello?" to "¿Hola?", "sorry?" to "¿Perdón?",
    "excuse me?" to "¿Disculpa?", "what happened?" to "¿Qué pasó?", "what's up?" to "¿Qué tal?",
)

private val ES_EN = mapOf(
    "sí" to "Yes", "si" to "Yes", "sí sí" to "Yes, yes", "no" to "No", "no no" to "No, no", "quizás" to "Maybe",
    "tal vez" to "Maybe", "ok" to "Okay", "okay" to "Okay", "vale" to "Okay", "de acuerdo" to "Okay",
    "está bien" to "All right", "correcto" to "Correct", "exacto" to "Exactly", "claro" to "Sure",
    "claro que sí" to "Of course", "por supuesto" to "Of course", "entiendo" to "I understand",
    "entendido" to "Got it", "ya veo" to "I see", "lo sé" to "I know", "ya sé" to "I know", "no sé" to "I don't know",
    "no lo sé" to "I don't know", "no entiendo" to "I don't understand", "creo que sí" to "I think so",
    "creo que no" to "I don't think so", "yo también" to "Me too", "hola" to "Hello",
    "hola a todos" to "Hello everyone", "bienvenido" to "Welcome", "bienvenidos" to "Welcome",
    "buenos días" to "Good morning", "buen día" to "Good morning", "buenas tardes" to "Good afternoon",
    "buenas noches" to "Good evening", "buenas" to "Hello", "adiós" to "Goodbye", "chao" to "Bye",
    "hasta luego" to "See you later", "hasta mañana" to "See you tomorrow", "nos vemos" to "See you",
    "cuídate" to "Take care", "que tengas un buen día" to "Have a nice day", "mucho gusto" to "Nice to meet you",
    "encantado" to "Nice to meet you", "encantada" to "Nice to meet you", "cómo estás" to "How are you?",
    "cómo está" to "How are you?", "qué tal" to "How's it going?", "estoy bien" to "I'm fine", "bien" to "Good",
    "muy bien" to "Very good", "gracias" to "Thank you", "muchas gracias" to "Thank you very much",
    "de nada" to "You're welcome", "no hay problema" to "No problem", "no te preocupes" to "Don't worry",
    "por favor" to "Please", "perdón" to "Sorry", "lo siento" to "I'm sorry", "disculpa" to "Excuse me",
    "disculpe" to "Excuse me", "permiso" to "Excuse me", "genial" to "Great", "perfecto" to "Perfect",
    "qué bien" to "Great", "felicidades" to "Congratulations", "buena suerte" to "Good luck", "espera" to "Wait",
    "espere" to "Wait", "un momento" to "One moment", "ayuda" to "Help", "mira" to "Look", "escucha" to "Listen",
    "vamos" to "Let's go", "adelante" to "Go ahead", "bueno" to "Well", "entonces" to "So", "eh" to "Um",
    "en fin" to "Anyway", "un segundo" to "One second", "dime" to "Tell me", "oye" to "Hey",
    "mira esto" to "Look at this", "con permiso" to "Excuse me", "no pasa nada" to "It's okay",
    "más o menos" to "More or less", "depende" to "It depends", "yo tampoco" to "Me neither",
    "aquí tiene" to "Here you go", "tranquilo" to "Relax", "tranquila" to "Relax", "con cuidado" to "Be careful",
    "salud" to "Cheers", "ojalá" to "I hope so", "dale" to "Go ahead", "listo" to "Ready", "lista" to "Ready",
    "nada" to "Nothing", "así es" to "That's right", "igualmente" to "Likewise", "buen provecho" to "Enjoy your meal",
    "feliz cumpleaños" to "Happy birthday", "no gracias" to "No, thank you", "sí gracias" to "Yes, thank you",
    "tengo hambre" to "I'm hungry", "verdad?" to "Right?", "de verdad?" to "Really?", "en serio?" to "Really?",
    "sí?" to "Yes?", "no?" to "Right?", "qué?" to "What?", "por qué?" to "Why?", "quién?" to "Who?",
    "dónde?" to "Where?", "cuándo?" to "When?", "cómo?" to "Sorry?", "perdón?" to "Sorry?",
    "qué pasó?" to "What happened?", "cuánto cuesta?" to "How much is it?",
    "me entiendes?" to "Do you understand me?",
)

object Phrases {
    private val WORD = Regex("[\\p{L}\\p{N}]+(?:'[\\p{L}\\p{N}]+)?")

    private fun key(sentence: String) =
        WORD.findAll(sentence.lowercase().replace('’', '\'')).joinToString(" ") { it.value }

    /** Traducción fija de [sentence], o null si debe traducirla el modelo. */
    fun lookup(sentence: String, source: String): String? {
        val question = sentence.trimEnd().endsWith("?")
        val key = key(sentence)
        val table = if (source == "en") EN_ES else ES_EN
        val found = (if (question) table["$key?"] else null) ?: table[key] ?: return null
        return when {
            found.last() in "?!" -> found
            question -> if (source == "en") "¿$found?" else "$found?"
            else -> "$found."
        }
    }

    fun knows(sentence: String, language: String): Boolean {
        val key = key(sentence)
        val table = if (language == "en") EN_ES else ES_EN
        return key in table || "$key?" in table
    }
}
