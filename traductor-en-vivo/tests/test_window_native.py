"""En Windows, con ventanas de verdad: maximizar no debe tapar la barra de tareas."""
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")

SCRIPT = """
import os, sys, tempfile
from pathlib import Path
sys.path[:0] = [".", "tests"]
from PySide6.QtTest import QTest
from test_window import *
app = QApplication([])
w = SubtitleWindow(FakeEngine, FakeInputs(), FakeVoice, FakePlayer(), Transcript(Path(tempfile.mkdtemp())), Config())
w.show(); QTest.qWait(500)
normal = w.geometry()
w.maximize_button.click(); QTest.qWait(500)
print(app.platformName(), "maximizada", w.geometry(), "libre", w.screen().availableGeometry(), "total", w.screen().geometry())
assert w.isMaximized() and w.geometry() == w.screen().availableGeometry()
w.maximize_button.click(); QTest.qWait(500)
assert w.geometry() == normal, (w.geometry(), normal)
w.showMinimized(); QTest.qWait(500)
assert w.isMinimized()
w.showNormal(); QTest.qWait(500)
assert w.geometry() == normal
folder = Path(os.environ.get("CAPTURAS") or tempfile.mkdtemp())
folder.mkdir(exist_ok=True)
check_nothing_is_cut_off(w, lambda name: w.grab().save(str(folder / f"{name}.png")))
w.close()
print("BIEN")
"""


def test_native_window_states(capsys):
    run = subprocess.run([sys.executable, "-X", "utf8", "-c", SCRIPT], capture_output=True, text=True,
                         encoding="utf-8", timeout=60, env={**os.environ, "QT_QPA_PLATFORM": "windows"})
    with capsys.disabled():
        print("\n" + ascii(run.stdout + run.stderr))
    assert run.returncode == 0 and "BIEN" in run.stdout
