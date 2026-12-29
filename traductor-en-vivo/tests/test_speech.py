import numpy as np
import pytest

from traductor.speech import trim_silence, without_fillers


@pytest.mark.parametrize("said, clean", [
    ("So, you know, you get started slowly.", "So you get started slowly."),
    ("I think, um, we should, we should uh move it.", "I think, we should move it."),
    ("And it's like, that was the level.", "And that was the level."),
    ("The level of like, rancor.", "The level of rancor."),
    ("Um, hello.", "Hello."),
    ("I I want the the car.", "I want the car."),
    # Lo que no se debe tocar:
    ("Um.", "Um."), ("You know.", "You know."), ("It is very, very good.", "It is very, very good."),
    ("I know you like it.", "I know you like it."), ("Do you know, by any chance?", "Do you know, by any chance?"),
    ("He had had enough.", "He had had enough."), ("No, no.", "No, no."), ("", ""),
    ("I saw that that was wrong.", "I saw that that was wrong."),
])
def test_english_fillers(said, clean):
    assert without_fillers(said, "en") == clean


@pytest.mark.parametrize("said, clean", [
    ("Eh, quiero, o sea, cambiar la cita.", "Quiero cambiar la cita."),
    ("Este niño come mucho.", "Este niño come mucho."), ("Eh.", "Eh."),
])
def test_spanish_fillers(said, clean):
    assert without_fillers(said, "es") == clean


def test_trim_silence():
    voice = np.full(1000, 5000, np.int16)
    padded = np.concatenate([np.zeros(9000, np.int16), voice, np.zeros(9000, np.int16)])
    assert 1000 <= len(trim_silence(padded.tobytes(), 22050)) / 2 < 3000
    assert trim_silence(bytes(4000), 22050) == b""
