"""Traducción de texto escrito, sin escuchar nada."""
import re
import threading
import unicodedata
from dataclasses import dataclass

from .config import Config, other
from .engine_base import Status
from .phrases import lookup
from .segmenter import ends_sentence

MAX_LETTERS = 5000
MAX_WORDS = 50  # el modelo recorta las frases muy largas


@dataclass(frozen=True)
class Written:
    turn: int  # a qué petición responde
    text: str
    source: str
    done: bool


def pieces(line: str) -> list[str]:
    """Frases de una línea. Las muy largas se parten, mejor por una coma."""
    words, out, start = line.split(), [], 0
    for i, word in enumerate(words):
        size = i + 1 - start
        if (i + 1 == len(words) or ends_sentence(word, words[i + 1]) or size == MAX_WORDS
                or size > MAX_WORDS // 2 and word[-1] in ",;:"):
            out.append(" ".join(words[start:i + 1]))
            start = i + 1
    return out


def _plain(word: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c))


# Palabras que sin tilde (o sin ñ) no significan otra cosa.
_ACCENTED = {_plain(w): w for w in (
    "mañana también adiós día días aquí allí ahí después teléfono médico médica número español española niño niña niños "
    "niñas sábado miércoles así todavía inglés café perdón jamás además rápido fácil difícil próximo próxima último "
    "última más quizás quizá reunión dirección atención información habitación estación canción televisión baño año años "
    "señor señora pequeño pequeña cumpleaños compañero compañera sueño mamá podría podrías debería quería tenía había "
    "gustaría estaría llámame déjame avísame espérame ayúdame están será serán según través").split()}
_QUESTIONS = [(re.compile(p, re.I), r) for p, r in (
    (r"\bcomo (?=est[aá])", "cómo "), (r"\bdonde (?=est[aá])", "dónde "), (r"\bque (?=(?:tal|horas?)\b)", "qué "),
    (r"(?<=cómo )estas\b", "estás"), (r"(?<=cómo )esta\b", "está"), (r"(?<=dónde )estas\b", "estás"),
    (r"(?<=dónde )esta\b", "está"),
)]


def with_accents(text: str) -> str:
    """Mucha gente escribe sin tildes y el modelo entiende otra cosa: «como estas» no es «cómo estás»."""
    def fix(match):
        word = match[0]
        right = _ACCENTED.get(word.lower())
        return word if right is None else right.capitalize() if word[0].isupper() else right

    text = re.sub(r"\w+", fix, text)
    for pattern, right in _QUESTIONS:
        text = pattern.sub(lambda m, r=right: r.capitalize() if m[0][0].isupper() else r, text)
    return text


_EN = set("""the a an and or but if of to in on at by for with from is are was were be been am do does did have has had
will would can could should not don't it's i'm that's you're this that these those it he she we they you i my your his her
our their what who when where why how there here all some more very just about like know think want need get go going one
two time people good because so than then up out please tomorrow today cant dont im hello thanks""".split())
_ES = set("""el la los las un una unos unas y o pero si de del al en por para con sin es son era está están ser estar soy
estoy ha he han hay había muy más que qué quien quién cuando cuándo donde dónde como cómo porque no lo le les se te mi tu
su nos sus mis yo tú él ella nosotros ellos esto eso esta este ese esa todo todos también ya bien quiero puedo tengo tiene
va vamos aquí ahora hasta desde sobre entre cada otro hoy hola gracias""".split()) | set(_ACCENTED)
_EN_FORM = re.compile(r"th|wh|sh|oo|ee|ck|gh|w|k|ing$|ed$|tion$|ly$|'")
_ES_FORM = re.compile(r"[áéíóúñü]|ción$|ado$|ada$|ando$|iendo$|mente$|[aeiou]s?$|ll|rr")


def guess(text: str) -> float:
    """Positivo: español. Negativo: inglés. Cuanto más lejos de cero, más seguro."""
    en, es = (lookup(text, code) is not None for code in ("en", "es"))
    if en != es:
        return -9.0 if en else 9.0
    score = 3.0 if "¿" in text or "¡" in text else 0.0
    for raw in text.lower().replace("’", "'").split():
        word = raw.strip(".,;:!?¡¿\"'()«»-…")
        if word in _ES or word in _EN:
            score += 2 * (word in _ES) - 2 * (word in _EN)
        elif word:
            score += 0.6 * len(_ES_FORM.findall(word)) - 0.8 * len(_EN_FORM.findall(word))
    return score


def _same(a: str, b: str) -> bool:
    return re.sub(r"\W+", "", a).lower() == re.sub(r"\W+", "", b).lower()


def translate_text(translator, text: str, source: str | None, fallback: str, progress=lambda _text, _source: True):
    """Devuelve (traducción, idioma del texto). Con `source=None` lo reconoce.

    `progress` recibe lo que ya está traducido; si devuelve False, se deja a medias y el resultado es None.
    """
    def run(code: str) -> str | None:
        lines = []
        for line in text.splitlines():
            lines.append("")
            for piece in pieces(line):
                result = translator.sentence(with_accents(piece) if code == "es" else piece, code)
                if piece[-1] not in ".!?…":
                    result = result.removesuffix(".")  # si no pusiste punto, no se inventa
                lines[-1] = f"{lines[-1]} {result}".strip()
                if not progress("\n".join(lines), code):
                    return None
        return "\n".join(lines)

    if source:
        return run(source), source
    score = guess(text)
    source = "es" if score > 0 else "en" if score < 0 else fallback
    result = run(source)
    if result is not None and abs(score) < 2 and _same(result, text):
        # «house» no cambia al traducirla del español: era inglés.
        second = run(other(source))
        if second is None or not _same(second, text):
            return second, other(source)
    return result, source


class Writer:
    """Traduce en otro hilo. Si llega otro texto, deja el anterior."""

    def __init__(self, on_event, config: Config):
        self._on_event = on_event
        self._config = config
        self._cond = threading.Condition()
        self._job: tuple[int, str, str | None, str] | None = None
        self._turn = 0
        self._closed = False
        threading.Thread(target=self._run, daemon=True).start()

    def translate(self, text: str, source: str | None, fallback: str) -> int:
        with self._cond:
            self._turn += 1
            self._job = self._turn, text, source, fallback
            self._cond.notify_all()
            return self._turn

    def cancel(self) -> None:
        with self._cond:
            self._turn += 1
            self._job = None

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._turn += 1
            self._cond.notify_all()

    def _run(self) -> None:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._closed or self._job)
                if self._closed:
                    return
                (turn, text, source, fallback), self._job = self._job, None
            try:
                from .models import shared_translator

                translator = shared_translator(self._config.nllb_model, self._config.nllb_threads)

                def progress(partial: str, code: str, turn=turn) -> bool:
                    self._on_event(Written(turn, partial, code, False))
                    return turn == self._turn

                result, source = translate_text(translator, text, source, fallback, progress)
                if result is not None:
                    self._on_event(Written(turn, result, source, True))
            except Exception as exc:
                if turn == self._turn:
                    self._on_event(Status(f"No se pudo traducir. ¿Hay internet? ({exc})", error=True))
