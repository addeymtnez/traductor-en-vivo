import sys
import time

import pytest

from traductor.quieter import LOWERED, Quieter, windows_mixer, windows_playing


class Mixer(dict):
    """Volumen de cada sonido: {"programa\nsonido": volumen}."""

    def open(self):
        return lambda: [(n, lambda n=n: self[n], lambda v, n=n: self.__setitem__(n, v)) for n in list(self)]


def wait(ready):
    limit = time.monotonic() + 3
    while not ready() and time.monotonic() < limit:
        time.sleep(0.01)
    assert ready()


def test_lowers_and_restores_each_program(tmp_path):
    memory = tmp_path / "volumen.json"
    mixer = Mixer({"chrome\n1": 1.0, "chrome\n2": 0.5, "spotify\n1": 0.0})
    before = dict(mixer)
    quieter = Quieter(memory, mixer.open)
    quieter.set(True)
    wait(lambda: mixer == {"chrome\n1": LOWERED, "chrome\n2": 0.5 * LOWERED, "spotify\n1": 0.0} and memory.exists())
    quieter.set(False)
    wait(lambda: mixer == before and not memory.exists())
    quieter.set(True)
    wait(lambda: mixer["chrome\n1"] == LOWERED)
    quieter.close()  # al salir también se recupera
    assert mixer == before and not memory.exists()


def test_respects_a_volume_changed_by_hand(tmp_path):
    mixer = Mixer({"chrome\n1": 1.0})
    quieter = Quieter(tmp_path / "v.json", mixer.open)
    quieter.set(True)
    wait(lambda: mixer["chrome\n1"] == LOWERED)
    mixer["chrome\n1"] = 0.6
    quieter.close()
    assert mixer["chrome\n1"] == 0.6


def test_recovers_after_a_crash(tmp_path):
    memory = tmp_path / "v.json"
    mixer = Mixer({"chrome\n1": 0.8, "zoom\n1": 1.0})
    crashed = Quieter(memory, mixer.open)
    crashed.set(True)
    wait(lambda: mixer["zoom\n1"] == LOWERED)
    left = {"chrome\n77": mixer["chrome\n1"]}  # la app se cerró de golpe; el navegador se reinició y Zoom no está
    mixer = Mixer(left)
    again = Quieter(memory, mixer.open)
    wait(lambda: mixer["chrome\n77"] == 0.8)
    mixer["zoom\n5"] = LOWERED
    again.set(True)
    wait(lambda: mixer["chrome\n77"] == 0.8 * LOWERED)
    again.close()
    assert mixer == {"chrome\n77": 0.8, "zoom\n5": 1.0}


def test_problems_never_stop_the_app(tmp_path):
    def broken():
        raise OSError("sin audio")
    (tmp_path / "v.json").write_text("{roto")
    quieter = Quieter(tmp_path / "v.json", broken)
    quieter.set(True)
    quieter.close()


@pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")
def test_real_windows_mixer_answers(capsys):
    sounds = windows_mixer()()
    assert isinstance(windows_playing(), list)
    with capsys.disabled():
        print("\nsonidos abiertos:", len(sounds))
    assert all(0 <= read() <= 1 for _name, read, _write in sounds)
