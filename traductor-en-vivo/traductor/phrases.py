"""Expresiones cortas con traducción fija: con tan pocas palabras el modelo se inventa el resto."""
import re

EN_ES = {
    "yes": "Sí", "yeah": "Sí", "yep": "Sí", "yup": "Sí", "yes yes": "Sí, sí", "yeah yeah": "Sí, sí",
    "no": "No", "nope": "No", "no no": "No, no", "maybe": "Quizás", "not really": "La verdad es que no",
    "okay": "De acuerdo", "ok": "De acuerdo", "all right": "Está bien", "alright": "Está bien",
    "right": "Correcto", "exactly": "Exacto", "correct": "Correcto", "absolutely": "Por supuesto",
    "sure": "Claro", "of course": "Por supuesto", "definitely": "Sin duda", "got it": "Entendido",
    "i see": "Ya veo", "i understand": "Entiendo", "i know": "Lo sé", "i don't know": "No lo sé",
    "i think so": "Creo que sí", "i don't think so": "Creo que no", "me too": "Yo también",
    "hello": "Hola", "hi": "Hola", "hey": "Oye", "hi there": "Hola", "hi everyone": "Hola a todos",
    "hello everyone": "Hola a todos", "welcome": "Bienvenidos", "welcome back": "Bienvenidos de nuevo",
    "good morning": "Buenos días", "good afternoon": "Buenas tardes", "good evening": "Buenas noches",
    "good night": "Buenas noches", "good morning everyone": "Buenos días a todos",
    "bye": "Adiós", "bye bye": "Adiós", "goodbye": "Adiós", "see you": "Nos vemos",
    "see you later": "Hasta luego", "see you tomorrow": "Hasta mañana", "take care": "Cuídate",
    "have a nice day": "Que tengas un buen día", "have a good day": "Que tengas un buen día",
    "nice to meet you": "Mucho gusto", "how are you": "¿Cómo estás?", "how are you doing": "¿Cómo estás?",
    "i'm fine": "Estoy bien", "i'm good": "Estoy bien",
    "thank you": "Gracias", "thanks": "Gracias", "thank you very much": "Muchas gracias",
    "thank you so much": "Muchísimas gracias", "thanks a lot": "Muchas gracias",
    "you're welcome": "De nada", "no problem": "No hay problema", "no worries": "No te preocupes",
    "please": "Por favor", "sorry": "Perdón", "i'm sorry": "Lo siento", "excuse me": "Disculpa",
    "wow": "¡Guau!", "oh": "Oh", "oh my god": "¡Dios mío!", "great": "Genial", "good": "Bien", "nice": "Qué bien",
    "perfect": "Perfecto", "awesome": "Genial", "cool": "Genial", "good job": "Buen trabajo",
    "well done": "Bien hecho", "congratulations": "Felicidades", "good luck": "Buena suerte",
    "wait": "Espera", "stop": "Para", "help": "Ayuda", "listen": "Escucha", "look": "Mira", "come on": "Vamos",
    "let's go": "Vamos", "go ahead": "Adelante", "one moment": "Un momento", "just a moment": "Un momento",
    "so": "Entonces", "well": "Bueno", "um": "Eh", "uh": "Eh", "hmm": "Mmm", "anyway": "En fin",
    "hold on": "Un momento", "hang on": "Un momento", "hold on a second": "Un momento", "i mean": "O sea",
    "you know": "Ya sabes", "calm down": "Cálmate", "not at all": "Para nada", "same here": "Yo también",
    "fair enough": "Me parece justo", "for sure": "Seguro", "totally": "Totalmente", "oops": "Uy",
    "shut up": "Cállate", "hurry up": "Date prisa", "good point": "Buen punto", "good question": "Buena pregunta",
    "next question": "Siguiente pregunta", "next slide": "Siguiente diapositiva", "cheers": "Salud",
    "bless you": "Salud", "no way": "Ni hablar", "kind of": "Más o menos", "it depends": "Depende",
    "that's right": "Así es", "my bad": "Fue culpa mía", "guess what": "¿Sabes qué?", "see?": "¿Ves?",
    "what time is it?": "¿Qué hora es?", "what about you?": "¿Y tú?", "are you okay?": "¿Estás bien?",
    "right?": "¿Verdad?", "okay?": "¿De acuerdo?", "ok?": "¿De acuerdo?", "really?": "¿De verdad?",
    "yes?": "¿Sí?", "yeah?": "¿Sí?", "what?": "¿Qué?", "why?": "¿Por qué?", "who?": "¿Quién?",
    "where?": "¿Dónde?", "when?": "¿Cuándo?", "how?": "¿Cómo?", "hello?": "¿Hola?", "sorry?": "¿Perdón?",
    "excuse me?": "¿Disculpa?", "what happened?": "¿Qué pasó?", "what's up?": "¿Qué tal?",
}
ES_EN = {
    "sí": "Yes", "si": "Yes", "sí sí": "Yes, yes", "no": "No", "no no": "No, no", "quizás": "Maybe",
    "tal vez": "Maybe", "ok": "Okay", "okay": "Okay", "vale": "Okay", "de acuerdo": "Okay", "está bien": "All right",
    "correcto": "Correct", "exacto": "Exactly", "claro": "Sure", "claro que sí": "Of course",
    "por supuesto": "Of course", "entiendo": "I understand", "entendido": "Got it", "ya veo": "I see",
    "lo sé": "I know", "ya sé": "I know", "no sé": "I don't know", "no lo sé": "I don't know",
    "no entiendo": "I don't understand", "creo que sí": "I think so", "creo que no": "I don't think so",
    "yo también": "Me too", "hola": "Hello", "hola a todos": "Hello everyone", "bienvenido": "Welcome",
    "bienvenidos": "Welcome", "buenos días": "Good morning", "buen día": "Good morning",
    "buenas tardes": "Good afternoon", "buenas noches": "Good evening", "buenas": "Hello",
    "adiós": "Goodbye", "chao": "Bye", "hasta luego": "See you later", "hasta mañana": "See you tomorrow",
    "nos vemos": "See you", "cuídate": "Take care", "que tengas un buen día": "Have a nice day",
    "mucho gusto": "Nice to meet you", "encantado": "Nice to meet you", "encantada": "Nice to meet you",
    "cómo estás": "How are you?", "cómo está": "How are you?", "qué tal": "How's it going?",
    "estoy bien": "I'm fine", "bien": "Good", "muy bien": "Very good",
    "gracias": "Thank you", "muchas gracias": "Thank you very much", "de nada": "You're welcome",
    "no hay problema": "No problem", "no te preocupes": "Don't worry", "por favor": "Please",
    "perdón": "Sorry", "lo siento": "I'm sorry", "disculpa": "Excuse me", "disculpe": "Excuse me",
    "permiso": "Excuse me", "genial": "Great", "perfecto": "Perfect", "qué bien": "Great",
    "felicidades": "Congratulations", "buena suerte": "Good luck", "espera": "Wait", "espere": "Wait",
    "un momento": "One moment", "ayuda": "Help", "mira": "Look", "escucha": "Listen", "vamos": "Let's go",
    "adelante": "Go ahead", "bueno": "Well", "entonces": "So", "eh": "Um", "en fin": "Anyway",
    "un segundo": "One second", "dime": "Tell me", "oye": "Hey", "mira esto": "Look at this",
    "con permiso": "Excuse me", "no pasa nada": "It's okay", "más o menos": "More or less", "depende": "It depends",
    "yo tampoco": "Me neither", "aquí tiene": "Here you go", "tranquilo": "Relax", "tranquila": "Relax",
    "con cuidado": "Be careful", "salud": "Cheers", "ojalá": "I hope so", "dale": "Go ahead", "listo": "Ready",
    "lista": "Ready", "nada": "Nothing", "así es": "That's right", "igualmente": "Likewise",
    "buen provecho": "Enjoy your meal", "feliz cumpleaños": "Happy birthday", "no gracias": "No, thank you",
    "sí gracias": "Yes, thank you", "tengo hambre": "I'm hungry",
    "verdad?": "Right?", "de verdad?": "Really?", "en serio?": "Really?", "sí?": "Yes?", "no?": "Right?",
    "qué?": "What?", "por qué?": "Why?", "quién?": "Who?", "dónde?": "Where?", "cuándo?": "When?",
    "cómo?": "Sorry?", "perdón?": "Sorry?", "qué pasó?": "What happened?", "cuánto cuesta?": "How much is it?",
    "me entiendes?": "Do you understand me?",
}
TABLES = {"en": EN_ES, "es": ES_EN}


def lookup(sentence: str, source: str) -> str | None:
    """Traducción fija de `sentence`, o None si debe traducirla el modelo."""
    question = sentence.rstrip().endswith("?")
    key = " ".join(re.findall(r"[^\W_]+(?:'[^\W_]+)?", sentence.lower().replace("’", "'")))
    table = TABLES[source]
    found = table.get(key + "?") if question else None
    found = found or table.get(key)
    if found is None:
        return None
    if found[-1] in "?!":
        return found
    if question:
        return f"¿{found}?" if source == "en" else f"{found}?"
    return found + "."
