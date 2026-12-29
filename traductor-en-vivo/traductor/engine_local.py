"""Motor local: faster-whisper (inglés) + NLLB (español). El audio no sale de la PC."""
import threading
import time
from collections import deque

import numpy as np

from .config import Config
from .engine_base import Status, Subtitle, TranslationEngine
from .segmenter import RATE, Hypothesis, Segmenter


class LocalEngine(TranslationEngine):
    sample_rate = RATE
    STEP = 0.5  # audio nuevo mínimo antes de volver a transcribir

    def __init__(self, on_event, config: Config):
        super().__init__(on_event)
        self._config = config
        self._cond = threading.Condition()
        self._audio: list[np.ndarray] = []
        self._audio_since = 0.0
        self._listening = False
        self._flush = False
        self._closed = False
        self._ready = False
        self._jobs: deque[tuple[Hypothesis, float]] = deque()
        self._threads: list[threading.Thread] = []

    # --- llamadas desde la interfaz ---

    def start(self) -> None:
        with self._cond:
            self._listening = True
            if self._ready:
                self.on_event(Status("Escuchando…", ready=True))
            if not self._threads:
                self._threads = [threading.Thread(target=self._run_asr, daemon=True)]
                self._threads[0].start()

    def push_audio(self, samples: np.ndarray) -> None:
        with self._cond:
            if not (self._listening and self._ready):
                return
            if not self._audio:
                self._audio_since = time.monotonic() - len(samples) / RATE
            self._audio.append(samples)
            self._cond.notify_all()

    def pause(self) -> None:
        with self._cond:
            self._listening = False
            self._flush = True
            self._cond.notify_all()

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._listening = False
            self._cond.notify_all()

    # --- hilos internos ---

    def _load(self) -> None:
        from .models import NllbTranslator, WhisperTranscriber

        self.on_event(Status("Cargando modelos… La primera vez se descargan de internet y puede tardar."))
        model, languages = self._config.whisper_model, ("en",)
        if self._config.conversation:
            model, languages = model.removesuffix(".en"), ("en", "es")
        self._asr = WhisperTranscriber(model, self._config.whisper_threads, languages)
        self._translator = NllbTranslator(self._config.nllb_model, self._config.nllb_threads)

    def _run_asr(self) -> None:
        try:
            self._load()
        except Exception as exc:
            with self._cond:
                self._threads = []  # permite reintentar con Iniciar
                self._listening = False
            self.on_event(Status(f"No se pudieron cargar los modelos. ¿Hay internet? ({exc})", error=True))
            return
        translate_thread = threading.Thread(target=self._run_translate, daemon=True)
        with self._cond:
            self._ready = True
            self._threads.append(translate_thread)
            listening = self._listening
        translate_thread.start()
        if listening:
            self.on_event(Status("Escuchando…", ready=True))

        segmenter = Segmenter(self._asr.transcribe, self._asr.detect_speech)
        while True:
            with self._cond:
                self._cond.wait_for(
                    lambda: self._closed or self._flush or sum(map(len, self._audio)) >= self.STEP * RATE
                )
                if self._closed:
                    return
                chunks, self._audio = self._audio, []
                since = self._audio_since if chunks else time.monotonic()
                flush, self._flush = self._flush, False
            try:
                out = segmenter.feed(np.concatenate(chunks)) if chunks else []
                if flush:
                    out += segmenter.flush()
            except Exception as exc:
                self.on_event(Status(f"Error al transcribir: {exc}", error=True))
                segmenter = Segmenter(self._asr.transcribe, self._asr.detect_speech)
                continue
            if out:
                self._enqueue(out, since)

    def _enqueue(self, hypotheses: list[Hypothesis], since: float) -> None:
        with self._cond:
            # Un texto parcial viejo ya no sirve; las frases terminadas nunca se descartan.
            self._jobs = deque(j for j in self._jobs if j[0].final)
            self._jobs.extend((h, since) for h in hypotheses)
            self._cond.notify_all()

    def _run_translate(self) -> None:
        last = last_result = None
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._closed or self._jobs)
                if self._closed:
                    return
                hyp, since = self._jobs.popleft()
            try:
                same = (hyp.text, hyp.language, hyp.final) == last
                result = last_result if same else self._translator.translate(hyp.text, hyp.language, hyp.final)
            except Exception as exc:
                self.on_event(Status(f"Error al traducir: {exc}", error=True))
                continue
            last, last_result = (hyp.text, hyp.language, hyp.final), result
            english, spanish = (hyp.text, result) if hyp.language == "en" else (result, hyp.text)
            self.on_event(Subtitle(hyp.id, english, spanish, hyp.final, time.monotonic() - since, hyp.language))
