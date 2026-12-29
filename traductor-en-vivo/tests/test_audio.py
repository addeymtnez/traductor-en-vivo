import numpy as np

from traductor.audio import Resampler


def test_resample_stereo_48k_to_mono_16k():
    t = np.arange(48000) / 48000
    tone = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
    pcm = np.repeat(tone[:, None], 2, axis=1)
    r = Resampler(48000, 2, 16000)
    out = np.concatenate([r.convert(pcm[i:i + 2400].tobytes()) for i in range(0, 48000, 2400)])
    assert abs(len(out) - 16000) < 100
    assert abs(np.argmax(np.abs(np.fft.rfft(out))) * 16000 / len(out) - 440) < 5
    assert 0.45 < np.abs(out).max() < 0.52


def test_silence_filler_covers_only_gaps():
    from traductor.audio import SilenceFiller

    out = []
    f = SilenceFiller(1000, out.append, now=0.0)
    f.real(np.ones(50, np.float32), 0.05)
    f.tick(0.10)
    assert len(out) == 1
    f.tick(1.05)
    assert len(out[1]) == 1000 and not out[1].any()
    f.tick(1.10)
    assert len(out) == 2
