"""Captura del micrófono o del audio del sistema con WASAPI (PyAudioWPatch)."""
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

MIC, SYSTEM = "mic", "system"
LOOPBACK_SUFFIX = " [Loopback]"


class AudioError(Exception):
    pass


@dataclass(frozen=True)
class Device:
    index: int
    name: str
    channels: int
    rate: int
    kind: str = MIC


class Resampler:
    """Convierte cualquier formato de entrada a mono float32, sin cortes entre bloques."""

    def __init__(self, rate: int, channels: int, target: int):
        import av

        self._av = av
        self._rate = rate
        self._channels = channels
        self._resampler = av.AudioResampler(format="flt", layout="mono", rate=target)

    def convert(self, pcm16: bytes) -> np.ndarray:
        mono = np.frombuffer(pcm16, np.int16).reshape(-1, self._channels).astype(np.float32).mean(axis=1) / 32768
        frame = self._av.AudioFrame.from_ndarray(mono.astype(np.float32)[None, :], format="flt", layout="mono")
        frame.sample_rate = self._rate
        parts = [f.to_ndarray().reshape(-1) for f in self._resampler.resample(frame)]
        return np.concatenate(parts) if parts else np.zeros(0, np.float32)


class SilenceFiller:
    """Windows no entrega nada del audio del sistema mientras nadie suena.

    Sin ese silencio el motor no sabría que la frase terminó, así que se rellena aquí.
    """

    GAP = 0.2

    def __init__(self, rate: int, on_audio: Callable[[np.ndarray], None], now: float):
        self._rate = rate
        self._on_audio = on_audio
        self._covered = now  # hasta qué momento ya se entregó audio
        self._lock = threading.Lock()

    def real(self, samples: np.ndarray, now: float) -> None:
        with self._lock:
            self._covered = now
            self._on_audio(samples)

    def tick(self, now: float) -> None:
        with self._lock:
            missing = now - self._covered
            if missing >= self.GAP:
                self._covered = now
                self._on_audio(np.zeros(int(missing * self._rate), np.float32))


class AudioInputs:
    def __init__(self):
        import pyaudiowpatch as pyaudio

        self._pa_module = pyaudio
        self._pa = pyaudio.PyAudio()
        self._stream = None
        self._device: Device | None = None
        self._last_audio = 0.0
        self._stop_filler = threading.Event()

    def devices(self, kind: str) -> list[Device]:
        """Dispositivos disponibles; el predeterminado de Windows va primero."""
        if self._pa is None:
            raise AudioError("El audio de Windows no responde.")
        try:
            api = self._pa.get_host_api_info_by_type(self._pa_module.paWASAPI)
        except OSError as exc:
            raise AudioError("Windows no ofrece audio WASAPI en este equipo.") from exc
        found = []
        for i in range(self._pa.get_device_count()):
            info = self._pa.get_device_info_by_index(i)
            loopback = bool(info.get("isLoopbackDevice"))
            if (info["hostApi"] == api["index"] and info["maxInputChannels"] > 0
                    and loopback == (kind == SYSTEM)):
                name = info["name"].removesuffix(LOOPBACK_SUFFIX)
                found.append(Device(i, name, info["maxInputChannels"], int(info["defaultSampleRate"]), kind))
        default = api["defaultOutputDevice" if kind == SYSTEM else "defaultInputDevice"]
        default_name = self._pa.get_device_info_by_index(default)["name"] if default >= 0 else None
        return sorted(found, key=lambda d: d.name != default_name)

    def refresh(self) -> None:
        """Windows solo informa de aparatos recién conectados si se reinicia el sistema de audio."""
        self.close()
        try:
            self._pa = self._pa_module.PyAudio()
        except OSError:
            pass  # se reintenta en la próxima llamada

    def open(self, device: Device, target_rate: int, on_audio: Callable[[np.ndarray], None]) -> None:
        self.stop()
        if self._pa is None:
            raise AudioError("El audio de Windows no responde.")
        resampler = Resampler(device.rate, device.channels, target_rate)
        filler = SilenceFiller(target_rate, on_audio, time.monotonic()) if device.kind == SYSTEM else None

        def callback(data, _frames, _time, _status):
            self._last_audio = now = time.monotonic()
            samples = resampler.convert(data)
            if len(samples):
                filler.real(samples, now) if filler else on_audio(samples)
            return None, self._pa_module.paContinue

        try:
            self._stream = self._pa.open(
                format=self._pa_module.paInt16, channels=device.channels, rate=device.rate,
                input=True, input_device_index=device.index,
                frames_per_buffer=device.rate // 20, stream_callback=callback,
            )
        except OSError as exc:
            hint = ("Revisa que esté conectado y que Windows permita usar el micrófono "
                    "(Configuración → Privacidad → Micrófono)." if device.kind == MIC
                    else "Revisa que esté conectado o elige otra salida de audio.")
            raise AudioError(f"No se pudo abrir «{device.name}». {hint}") from exc
        self._device = device
        self._last_audio = time.monotonic()
        if filler:
            self._stop_filler = stop = threading.Event()

            def fill():
                while not stop.wait(0.05):
                    filler.tick(time.monotonic())

            threading.Thread(target=fill, daemon=True).start()

    def lost(self) -> bool:
        """True si el dispositivo dejó de funcionar (por ejemplo, se desconectó)."""
        if self._stream is None:
            return False
        try:
            if not self._stream.is_active():
                return True
        except OSError:
            return True
        # Un micrófono entrega audio siempre; el sistema calla cuando nada suena.
        return self._device.kind == MIC and time.monotonic() - self._last_audio > 3

    def stop(self) -> None:
        self._stop_filler.set()
        stream, self._stream = self._stream, None
        if stream is None:
            return
        # Primero parar y luego cerrar: cerrar con audio en curso es menos seguro.
        for action in (stream.stop_stream, stream.close):
            try:
                action()
            except OSError:
                pass  # el dispositivo ya no existe

    def close(self) -> None:
        self.stop()
        pa, self._pa = self._pa, None
        if pa is not None:
            try:
                pa.terminate()
            except OSError:
                pass  # el dispositivo ya no existe
