"""Reproduce la voz en el altavoz o los audífonos elegidos."""
import time
from collections import deque

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices

GAP = 0.2  # pausa entre frases seguidas


def render(pcm16: bytes, rate: int, out_rate: int, channels: int, sample_format) -> bytes:
    """Adapta la voz (mono, 16 bits) al formato propio del aparato."""
    import av

    source = np.frombuffer(pcm16, np.int16)[None, :]
    frame = av.AudioFrame.from_ndarray(source, format="s16", layout="mono")
    frame.sample_rate = rate
    resampler = av.AudioResampler(format="flt", layout="mono", rate=out_rate)
    parts = [f.to_ndarray().reshape(-1) for f in [*resampler.resample(frame), *resampler.resample(None)]]
    mono = np.concatenate([*parts, np.zeros(int(GAP * out_rate))])
    frames = np.zeros((len(mono), channels), np.float32)
    frames[:, :2] = np.clip(mono, -1, 1)[:, None]
    if sample_format == QAudioFormat.SampleFormat.Int16:
        return (frames * 32767).astype(np.int16).tobytes()
    if sample_format == QAudioFormat.SampleFormat.Int32:
        return (frames.astype(np.float64) * 2147483647).astype(np.int32).tobytes()
    if sample_format == QAudioFormat.SampleFormat.UInt8:
        return (frames * 127 + 128).astype(np.uint8).tobytes()
    return frames.tobytes()


class Player(QObject):
    """Mantiene abierto el aparato mientras hay conversación: abrirlo en cada frase deja huecos de segundos.

    Se usa solo desde el hilo de la interfaz, salvo `speaking` y `current_output`.
    """

    notice = Signal(str)
    outputs_changed = Signal()
    MAX_BEHIND = 12.0  # segundos; si la voz se atrasa más, se salta lo más viejo
    WAKE_UP = 0.25  # los audífonos Bluetooth tardan en despertar y se comerían la primera sílaba
    KEEP_OPEN = 20.0  # segundos sin voz hasta soltar el aparato
    BUFFER = 0.4
    STUCK = 4.0
    ECHO_TAIL = 0.3

    def __init__(self):
        super().__init__()
        self._media = QMediaDevices(self)
        self._media.audioOutputsChanged.connect(self.outputs_changed)
        self._pending: deque[tuple[bytes, int, str, str]] = deque()
        self._sink: QAudioSink | None = None
        self._stream = None  # donde se escribe el sonido
        self._device_id = b""
        self._format: QAudioFormat | None = None
        self._data = memoryview(b"")  # lo que falta por escribir de la frase actual
        self._heard_until = 0.0  # cuándo se termina de oír lo ya escrito
        self._progress_at = 0.0
        self.current_output = ""
        self.current_language = ""
        self._pump_timer = QTimer(self, interval=30)
        self._pump_timer.timeout.connect(self._pump)

    @property
    def speaking(self) -> bool:
        return bool(self._pending or self._data) or time.monotonic() < self._heard_until + self.ECHO_TAIL

    @property
    def behind(self) -> float:
        """Segundos de voz que aún no se han oído."""
        writing = len(self._data) / self._format.bytesForDuration(1_000_000) if self._data else 0.0
        waiting = sum(len(pcm) / 2 / rate + GAP for pcm, rate, _output, _language in self._pending)
        return max(0.0, self._heard_until - time.monotonic()) + writing + waiting

    def outputs(self) -> list[str]:
        """Nombres de las salidas conectadas; la predeterminada de Windows va primero."""
        default = QMediaDevices.defaultAudioOutput().description()
        names = dict.fromkeys(d.description() for d in QMediaDevices.audioOutputs())
        return sorted(names, key=lambda n: n != default)

    def play(self, pcm16: bytes, rate: int, output: str, language: str = "es") -> None:
        if not pcm16:
            return
        self._pending.append((pcm16, rate, output, language))
        while len(self._pending) > 1 and self.behind > self.MAX_BEHIND:
            self._pending.popleft()
            self.notice.emit("Hablan muy rápido: la voz se saltó una frase. Está en los subtítulos.")
        self._pump_timer.start()
        self._pump()

    def stop(self) -> None:
        self._pending.clear()
        self._close()

    # --- escritura continua ---

    def _pump(self) -> None:
        now = time.monotonic()
        if self._sink is not None and self._sink.state() == QAudio.State.StoppedState:
            return self._fail("rechazó el sonido")
        if not self._data and self._pending:
            self._next(now)
        if self._sink is None:
            return
        if not self._data:
            if now > self._heard_until + self.KEEP_OPEN:
                self._close()
            elif self._queued() < 0.1:
                self._write_silence(0.1)  # mantiene despierto el aparato entre frases
            return
        size = min(self._sink.bytesFree(), len(self._data))
        written = self._stream.write(bytes(self._data[: size - size % self._format.bytesPerFrame()]))
        if written > 0:
            self._data = self._data[written:]
            self._heard_until = now + self._queued()
            self._progress_at = now
        elif now - self._progress_at > self.STUCK:
            self._fail("dejó de responder")

    def _next(self, now: float) -> None:
        pcm16, rate, output, language = self._pending[0]
        if output:
            device = next((d for d in QMediaDevices.audioOutputs() if d.description() == output), None)
        else:
            device = QMediaDevices.defaultAudioOutput()
        if device is None or device.isNull():
            self._pending.clear()
            self._close()
            self.notice.emit(f"«{output or 'La salida de audio'}» no está conectado. Elige otra salida para la voz.")
            return
        if self._sink is not None and device.id().data() != self._device_id:
            if now < self._heard_until:
                return  # primero se termina de oír la frase que suena por el otro aparato
            self._close()
        if self._sink is None:
            self._open(device)
        self._pending.popleft()
        self.current_output, self.current_language = device.description(), language
        self._data = memoryview(render(pcm16, rate, self._format.sampleRate(), self._format.channelCount(),
                                       self._format.sampleFormat()))
        self._progress_at = now

    def _open(self, device) -> None:
        self._device_id, self._format = device.id().data(), device.preferredFormat()
        self._sink = QAudioSink(device, self._format, self)
        self._sink.setBufferSize(self._format.bytesForDuration(int(self.BUFFER * 1_000_000)))
        self._stream = self._sink.start()
        self._write_silence(self.WAKE_UP)

    def _queued(self) -> float:
        """Segundos ya escritos que el aparato aún no ha tocado."""
        return self._format.durationForBytes(max(0, self._sink.bufferSize() - self._sink.bytesFree())) / 1e6

    def _write_silence(self, seconds: float) -> None:
        size = min(self._format.bytesForDuration(int(seconds * 1_000_000)), self._sink.bytesFree())
        blank = b"\x80" if self._format.sampleFormat() == QAudioFormat.SampleFormat.UInt8 else b"\0"
        if self._stream is not None and size > 0:
            self._stream.write(blank * (size - size % self._format.bytesPerFrame()))

    def _fail(self, problem: str) -> None:
        self._pending.clear()
        self._close()
        self.notice.emit(f"«{self.current_output}» {problem}. Reconéctalo o elige otra salida para la voz.")

    def _close(self) -> None:
        self._data = memoryview(b"")
        self._heard_until = min(self._heard_until, time.monotonic())
        sink, self._sink, self._stream = self._sink, None, None
        if sink is not None:
            sink.stop()
            sink.deleteLater()
        if not self._pending:
            self._pump_timer.stop()
