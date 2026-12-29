"""Lo que hace que la voz suene natural: sin muletillas y a un ritmo parejo."""
import re

import numpy as np

_ONE_WORD = "i|you|he|she|it|we|they|the|a|an|and|but|or|so|to|of|in|on|at|is|was|my|your|this|if|as|with|for"
_ONE_WORD_ES = "yo|tú|él|el|la|los|las|un|una|y|pero|o|de|en|que|a|con|por|para|es|mi|su|si"
_FILLERS = {
    "en": [
        (r"\b(?:u+m+|u+h+|uhm|erm|hmm+)\b[,.]?\s*", ""),
        (r",\s*(?:you know|i mean|like|sort of|kind of)\s*,\s*", " "),
        (r"^(?:you know|i mean),\s*", ""),
        (r",\s*you know(?=[.?!]|$)", ""),
        (r"^((?:and |but |so )?)it's like,\s*", r"\1"),
        (r"\b(of|was|is|and) like,\s*", r"\1 "),
    ],
    "es": [
        (r"\b(?:e+h+|e+m+|m+h*m+)\b[,.]?\s*", ""),
        (r",\s*(?:o sea|este|digamos|sabes)\s*,\s*", " "),
        (r"^(?:o sea|este),\s*", ""),
    ],
}


def without_fillers(text: str, language: str) -> str:
    """Quita «um», «you know» y tartamudeos. Si no quedara nada, devuelve el texto tal cual."""
    clean = text
    for pattern, replacement in _FILLERS[language]:
        clean = re.sub(pattern, replacement, clean, flags=re.I)
    words = _ONE_WORD if language == "en" else _ONE_WORD_ES
    clean = re.sub(rf"\b({words})(?:,?\s+\1\b)+", r"\1", clean, flags=re.I)  # «we, we should»
    clean = re.sub(r"\b(\w+(?: \w+){1,2}),?\s+\1\b", r"\1", clean, flags=re.I)  # «we should, we should»
    clean = clean.strip(" ,")
    if not re.search(r"\w", clean):
        return text
    return clean[0].upper() + clean[1:] if text[:1].isupper() else clean


class Pace:
    """Velocidad de la voz (de -10 a 10 en Windows). Si se atrasa acelera poco y de a un paso, para que no se note."""

    BEHIND = (3.0, 6.0)  # segundos pendientes de oír a partir de los que acelera uno o dos pasos

    def __init__(self):
        self._extra = 0

    def next(self, base: int, behind: float) -> int:
        target = sum(behind > limit for limit in self.BEHIND)
        self._extra += (target > self._extra) - (target < self._extra)
        return base + self._extra


def trim_silence(pcm16: bytes, rate: int) -> bytes:
    """Windows añade silencio alrededor de cada frase; sin quitarlo, la voz va a trompicones."""
    samples = np.frombuffer(pcm16, np.int16)
    loud = np.flatnonzero(np.abs(samples.astype(np.int32)) > 200)
    if not len(loud):
        return b""
    margin = int(0.04 * rate)
    return samples[max(0, loud[0] - margin): loud[-1] + margin].tobytes()
