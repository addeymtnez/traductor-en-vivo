"""Decide qué parte del audio ya es una frase terminada y cuál sigue cambiando."""
import re
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

RATE = 16000


@dataclass(frozen=True)
class Word:
    text: str
    end: float  # segundos desde el inicio del audio recibido
    language: str = "en"


@dataclass(frozen=True)
class Hypothesis:
    id: int
    text: str
    final: bool
    language: str = "en"


Transcribe = Callable[[np.ndarray, str | None], list[Word]]
DetectSpeech = Callable[[np.ndarray], list[tuple[int, int]]]  # tramos con voz, en muestras


def _norm(word: str) -> str:
    return "".join(c for c in word.lower() if c.isalnum())


def _join(words: list[Word]) -> str:
    return "".join(w.text for w in words).strip()


TITLES = {"mr", "mrs", "ms", "dr", "prof", "st", "sr", "sra", "srta", "dra", "vs"}
STARTERS = {"he", "she", "it", "they", "we", "i", "you", "the", "this", "that", "but", "and", "so", "in", "my", "there"}


def ends_sentence(word: str, following: str) -> bool:
    """¿Termina una frase en `word`? El punto de «Dr.», «U.S.» o «p.m.» no siempre la termina."""
    word, following = word.strip(" \"'()¿¡"), following.strip(" \"'()¿¡")
    if word.endswith(("?", "!")):
        return True
    if not word.endswith(".") or following[:1].islower():
        return False
    core = word.rstrip(".").lower()
    if core in TITLES:
        return False
    if re.fullmatch(r"(?:[a-z]\.)+[a-z]", core) and core not in ("a.m", "p.m"):
        return re.split(r"\W", following.lower())[0] in STARTERS  # «U.S. Army» sigue; «U.S. He…» no
    return True


SUBJECTS = STARTERS | {"yo", "tú", "él", "ella", "ellos", "ellas", "nosotros", "el", "la", "los", "las", "eso", "esto", "no", "me", "se"}


def starts_clause(before: str, word: str, following: str) -> bool:
    """¿Empieza en `word` otra idea completa? «…, but you get» sí; «reflection, and dispersion» no."""
    if not before.rstrip().endswith((",", ";")):
        return False
    word, following = word.strip().lower(), following.strip(" ,.").lower()
    if word in ("but", "because", "although", "pero", "porque", "aunque"):
        return True
    return word in ("and", "so", "or", "y", "así", "o") and following in SUBJECTS


class Segmenter:
    SILENCE = 0.6  # pausa que cierra una frase
    MAX_SECONDS = 11.0  # si alguien no hace pausas, se corta aquí
    CLAUSE_SECONDS = 4.5  # una frase más larga se entrega por partes («…, but you…») para no hacer esperar
    MIN_PARTIAL = 1.0  # con menos voz que esto, Whisper se inventa palabras
    CUT_MARGIN = 0.15  # Whisper suele marcar el final de la palabra un poco antes
    SURE_OF_LANGUAGE = 2.0  # segundos de voz para fiarse del idioma reconocido
    KEEP = 0.5  # audio que se conserva en silencio, para no perder la primera sílaba

    def __init__(self, transcribe: Transcribe, detect_speech: DetectSpeech):
        self._run_transcribe = transcribe
        self._language: str | None = None  # el de la frase en curso, si ya es seguro
        self._detect = detect_speech
        self._buffer = np.zeros(0, np.float32)
        self._previous: list[Word] = []
        self._id = 0

    def feed(self, samples: np.ndarray) -> list[Hypothesis]:
        self._buffer = np.concatenate([self._buffer, samples])
        spans = self._detect(self._buffer)
        if not spans:
            out = self._finalize(self._previous)
            self._drop(max(0, len(self._buffer) - int(self.KEEP * RATE)))
            return out
        out = []
        # Cada pausa cierra una frase, aunque detrás ya haya más voz (quizá de otra persona).
        start, dropped = spans[0][0], 0
        following = [s for s, _e in spans[1:]] + [len(self._buffer)]
        for (_s, end), resume in zip(spans, following, strict=True):
            if resume - end < self.SILENCE * RATE:
                continue
            cut = end + int(0.2 * RATE) - dropped
            out += self._finalize(self._transcribe(self._buffer[:cut]))
            self._drop(cut)
            dropped += cut
            start = resume
        if start >= dropped + len(self._buffer):
            return out  # no queda voz por transcribir

        start, end = start - dropped, spans[-1][1] - dropped
        if end - start < self.MIN_PARTIAL * RATE:
            return out
        words = self._transcribe(self._buffer)
        cut = self._cut_index(words)
        if cut:
            out += self._finalize(words[:cut])
            offset = words[cut - 1].end + self.CUT_MARGIN
            self._drop(int(offset * RATE))
            words = [Word(w.text, w.end - offset, w.language) for w in words[cut:]]
        self._previous = words
        if words:
            out.append(Hypothesis(self._id, _join(words), False, words[0].language))
        return out

    def flush(self) -> list[Hypothesis]:
        """Cierra lo pendiente (al pausar) y deja todo limpio."""
        words = self._transcribe(self._buffer) if self._detect(self._buffer) else self._previous
        out = self._finalize(words)
        self._buffer = np.zeros(0, np.float32)
        return out

    def _transcribe(self, audio: np.ndarray) -> list[Word]:
        words = self._run_transcribe(audio, self._language)
        if words and len(audio) >= self.SURE_OF_LANGUAGE * RATE:
            self._language = words[0].language
        return words

    def _cut_index(self, words: list[Word]) -> int:
        """Cuántas palabras se pueden fijar ya. Solo cuentan las que dos lecturas repiten."""
        agreed = 0
        for a, b in zip(self._previous, words):
            if _norm(a.text) != _norm(b.text):
                break
            agreed += 1
        for i in range(min(agreed, len(words) - 2), 0, -1):
            if ends_sentence(words[i - 1].text, words[i].text):
                return i
        seconds = len(self._buffer) / RATE
        if seconds > self.CLAUSE_SECONDS:
            for i in range(min(agreed, len(words) - 2), 3, -1):
                if starts_clause(words[i - 1].text, words[i].text, words[i + 1].text):
                    return i
        if seconds > self.MAX_SECONDS:
            commas = [i for i in range(4, agreed + 1) if words[i - 1].text.rstrip().endswith(",")]
            return max(commas, default=agreed or len(words))
        return 0

    def _finalize(self, words: list[Word]) -> list[Hypothesis]:
        self._previous = []
        self._language = None
        text = _join(words)
        if not text:
            return []
        result = Hypothesis(self._id, text, True, words[0].language)
        self._id += 1
        return [result]

    def _drop(self, samples: int) -> None:
        self._buffer = self._buffer[samples:]
