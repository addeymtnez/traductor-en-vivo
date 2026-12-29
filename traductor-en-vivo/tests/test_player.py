import numpy as np
from PySide6.QtMultimedia import QAudioFormat

from traductor.player import render


def test_render_adapts_to_the_device():
    tone = (np.sin(np.arange(22050) * 2 * np.pi * 440 / 22050) * 16000).astype(np.int16).tobytes()
    out = np.frombuffer(render(tone, 22050, 48000, 2, QAudioFormat.SampleFormat.Float), np.float32).reshape(-1, 2)
    assert abs(len(out) / 48000 - 1.20) < 0.01  # un segundo de voz más la pausa
    assert (out[:, 0] == out[:, 1]).all() and 0.4 < out.max() < 0.55
    mono = np.frombuffer(render(tone, 22050, 16000, 1, QAudioFormat.SampleFormat.Int16), np.int16)
    assert abs(len(mono) / 16000 - 1.20) < 0.01 and 13000 < mono.max() < 18000
    surround = np.frombuffer(render(tone, 22050, 48000, 6, QAudioFormat.SampleFormat.Float), np.float32).reshape(-1, 6)
    assert surround[:, :2].any() and not surround[:, 2:].any()
