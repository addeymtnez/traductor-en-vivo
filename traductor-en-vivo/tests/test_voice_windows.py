"""En Windows: la voz se genera de verdad, y los fallos dan avisos sin cerrar el programa."""
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")

SCRIPT = """
import faulthandler, gc, sys, time
faulthandler.enable()
sys.path.insert(0, ".")
import numpy as np
from traductor.voice import RATE, Voice
errors, audio = [], []
voice = Voice(lambda turn, pcm, _l: audio.append(np.frombuffer(pcm, np.int16)), lambda m, _l: errors.append(m))
names = voice.voices(sys.argv[1])
print("voces", names)
for speed, name in ((2, ""), (3, "ya no instalada"), (4, names[0] if names else "")):
    voice.say("Hello, this is a test of the voice", sys.argv[1], speed, name)
    time.sleep(2)
gc.collect()
voice.close()
time.sleep(1)
print("segundos", [round(len(a) / RATE, 1) for a in audio], "volumen", [int(abs(a).max()) for a in audio], errors)
ok = names and len(audio) == 3 and all(len(a) > RATE and a.max() > 1000 for a in audio)
ok = ok and len(audio[2]) < len(audio[0])  # cada paso habla algo más rápido
print("GENERA" if ok else "SIN VOZ" if errors else "MAL")
"""


@pytest.mark.parametrize("language, expected", [("en", ("GENERA",)), ("es", ("GENERA", "SIN VOZ"))])
def test_voice(language, expected, capsys):
    run = subprocess.run([sys.executable, "-X", "utf8", "-c", SCRIPT, language],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    with capsys.disabled():
        print("\n" + ascii(run.stdout + run.stderr))  # la consola de Windows no admite «→»
    assert run.returncode == 0 and run.stdout.split("\n")[-2].strip() in expected
