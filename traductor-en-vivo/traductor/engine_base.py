"""Contrato común de todos los motores de traducción."""
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Subtitle:
    id: int
    english: str
    spanish: str
    final: bool
    # Peor caso: desde que se captó el audio nuevo más antiguo hasta tener la traducción.
    latency: float
    source: str = "en"  # idioma en que se habló


@dataclass(frozen=True)
class Status:
    message: str
    error: bool = False
    ready: bool = False


Event = Subtitle | Status


class TranslationEngine(ABC):
    """`on_event` se llama desde hilos internos: la interfaz debe pasarlo a su propio hilo."""

    sample_rate: int

    def __init__(self, on_event: Callable[[Event], None]):
        self.on_event = on_event

    @abstractmethod
    def start(self) -> None:
        """Empieza o reanuda. No bloquea."""

    @abstractmethod
    def push_audio(self, samples: np.ndarray) -> None:
        """Audio mono float32 (-1..1) a `sample_rate`. No bloquea."""

    @abstractmethod
    def pause(self) -> None:
        """Deja de escuchar y termina la frase pendiente. No bloquea."""

    @abstractmethod
    def close(self) -> None:
        """Libera los recursos."""
