"""Envoltorios de los modelos de IA."""
import functools
import re
import threading

import numpy as np

from .config import Config
from .phrases import lookup
from .segmenter import RATE, Word, ends_sentence
from .speech import without_fillers


def whisper_name(config: Config) -> str:
    """El modelo que solo sabe inglés acierta más, pero no sirve si alguien va a hablar en español."""
    return config.whisper_model if config.heard == ("en",) else config.whisper_model.removesuffix(".en")


def missing_megabytes(config: Config) -> int:
    """Lo que falta por descargar para empezar, más o menos."""
    from huggingface_hub import try_to_load_from_cache

    whisper = whisper_name(config)
    sizes = {config.nllb_model: 630}
    if not config.writing:
        size = {"tiny": 78, "base": 148, "small": 486}.get(whisper.removesuffix(".en"), 1500)
        sizes[f"Systran/faster-whisper-{whisper}"] = size
    return sum(size for repo, size in sizes.items() if not isinstance(try_to_load_from_cache(repo, "model.bin"), str))


class WhisperTranscriber:
    def __init__(self, model: str, threads: int, languages: tuple[str, ...] = ("en",)):
        """Con varios idiomas, reconoce en cada frase cuál se está hablando."""
        from faster_whisper import WhisperModel
        from faster_whisper.vad import VadOptions, get_speech_timestamps

        self._model = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
        self._languages = languages
        self._get_speech = get_speech_timestamps
        self._vad = VadOptions(min_silence_duration_ms=300, speech_pad_ms=100)

    def detect_speech(self, audio: np.ndarray) -> list[tuple[int, int]]:
        if len(audio) < RATE // 10:
            return []
        return [(s["start"], s["end"]) for s in self._get_speech(audio, self._vad)]

    def transcribe(self, audio: np.ndarray, language: str | None = None) -> list[Word]:
        """`language`: idioma ya reconocido en esta frase; volver a buscarlo casi duplica el trabajo."""
        if len(self._languages) == 1:
            language = self._languages[0]
        if language is None:
            segments, info = self._run(audio, None)
            language = info.language
            if language not in self._languages:  # p. ej. portugués: se elige el más parecido de los nuestros
                scores = dict(info.all_language_probs or [])
                language = max(self._languages, key=lambda code: scores.get(code, 0.0))
                segments, _ = self._run(audio, language)
        else:
            segments, _ = self._run(audio, language)
        return [Word(w.word, w.end, language) for s in segments for w in s.words or []]

    def _run(self, audio: np.ndarray, language: str | None):
        return self._model.transcribe(
            audio, language=language, beam_size=1, temperature=0.0,
            condition_on_previous_text=False, word_timestamps=True,
        )


def split_sentences(text: str) -> list[str]:
    """NLLB se salta frases si recibe varias juntas, así que se traducen por separado."""
    words = text.split()
    sentences, start = [], 0
    for i, word in enumerate(words):
        if i + 1 == len(words) or ends_sentence(word, words[i + 1]):
            sentences.append(" ".join(words[start:i + 1]))
            start = i + 1
    return sentences


CODES = {"en": "eng_Latn", "es": "spa_Latn"}


class NllbTranslator:
    SHORT = 6  # palabras; las frases cortas se buscan con más cuidado porque son las que más falla

    def __init__(self, repo: str, threads: int):
        import ctranslate2
        from huggingface_hub import snapshot_download
        from tokenizers import Tokenizer

        path = snapshot_download(repo)
        self._model = ctranslate2.Translator(
            path, device="cpu", compute_type="int8", inter_threads=1, intra_threads=threads
        )
        self._tokenizer = Tokenizer.from_file(f"{path}/tokenizer.json")

    def translate(self, text: str, source: str = "en", final: bool = True) -> str:
        """Del inglés al español, o al revés con `source="es"`. Lo provisional se traduce más deprisa."""
        sentences = split_sentences(without_fillers(text, source))
        results = [lookup(s, source) for s in sentences]
        pending = [i for i, r in enumerate(results) if r is None]
        for careful in (True, False):
            group = [i for i in pending if (final or len(sentences[i].split()) <= self.SHORT) == careful]
            if group:
                translated = self._translate([sentences[i] for i in group], source, careful)
                for i, result in zip(group, translated, strict=True):
                    results[i] = tidy(result, sentences[i])
        return " ".join(results)

    def sentence(self, sentence: str, source: str) -> str:
        """Una frase escrita: se traduce tal cual, sin quitarle muletillas."""
        result = lookup(sentence, source) or tidy(self._translate([sentence], source, True)[0], sentence)
        return re.sub(r"(?<=\w) '(?=(?:t|s|m|d|re|ll|ve)\b)", "'", result)  # «can 't»

    def _translate(self, sentences: list[str], source: str, careful: bool) -> list[str]:
        target = CODES["es" if source == "en" else "en"]
        sources = [
            [CODES[source], *self._tokenizer.encode(s, add_special_tokens=False).tokens, "</s>"] for s in sentences
        ]
        results = self._model.translate_batch(
            sources, target_prefix=[[target]] * len(sources),
            beam_size=4 if careful else 1, repetition_penalty=1.0 if careful else 1.1,
            max_decoding_length=20 + 2 * max(map(len, sources)),  # por si se queda repitiendo
        )
        return [self._decode(r.hypotheses[0][1:]) for r in results]

    def _decode(self, tokens: list[str]) -> str:
        return self._tokenizer.decode([self._tokenizer.token_to_id(t) for t in tokens]).strip()


_loading = threading.Lock()


def shared_translator(repo: str, threads: int) -> NllbTranslator:
    """Ocupa mucha memoria: hablar y escribir usan el mismo."""
    with _loading:
        return _translator(repo, threads)


@functools.lru_cache(maxsize=1)
def _translator(repo: str, threads: int) -> NllbTranslator:
    return NllbTranslator(repo, threads)


def tidy(translation: str, original: str) -> str:
    """El modelo aprendió de subtítulos y a veces añade guiones de diálogo o una respuesta inventada."""
    if not original.lstrip().startswith("-"):
        translation = translation.removeprefix("-").strip()
    if " - " not in original:
        translation = translation.split(" - ")[0]
    return re.sub(r"\s+([.,;!?])", r"\1", translation)
