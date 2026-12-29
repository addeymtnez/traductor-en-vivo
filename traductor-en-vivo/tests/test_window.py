import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from traductor.audio import MIC, SYSTEM, AudioError, Device
from traductor.config import Config
from traductor.engine_base import Status, Subtitle
from traductor.transcript import Transcript
from traductor.window import PRIVACY, TEST_PHRASES, SubtitleWindow


class FakeInputs:
    def __init__(self):
        self.fail = self.is_lost = False
        self.on_audio = None
        self.available = {MIC: [Device(0, "Mic", 1, 48000)],
                          SYSTEM: [Device(5, "Altavoces", 2, 48000, SYSTEM)]}

    def devices(self, kind): return self.available[kind]
    def open(self, _device, _rate, on_audio):
        if self.fail:
            raise AudioError("no disponible")
        self.on_audio, self.is_lost = on_audio, False
    def lost(self): return self.is_lost
    def refresh(self): pass
    def stop(self): pass
    def close(self): pass


class FakeEngine:
    sample_rate = 16000

    def __init__(self, emit, config):
        self.emit, self.model, self.calls, self.audio = emit, config.whisper_model, [], []
        self.conversation = config.conversation
    def push_audio(self, s): self.audio.append(s)
    def start(self): self.calls.append("start")
    def pause(self): self.calls.append("pause")
    def close(self): self.calls.append("close")


class FakeVoice:
    """Genera un sonido por frase, igual que la voz real pero al instante."""

    def __init__(self, on_audio, on_error): self.on_audio, self.on_error, self.turn = on_audio, on_error, 0
    def say(self, text, language="es", speed=2):
        self.last_speed = speed
        self.on_audio(self.turn, text.encode(), language)
    def silence(self): self.turn += 1
    def close(self): pass


class FakePlayer(QObject):
    notice = Signal(str)
    outputs_changed = Signal()

    def __init__(self):
        super().__init__()
        self.names, self.played, self.speaking, self.current_output = list(OUTPUTS), [], False, ""
        self.behind, self.current_language = 0.0, "es"

    def outputs(self): return self.names
    def play(self, pcm, _rate, output, language="es"):
        self.current_language = language
        self.played.append((pcm.decode(), output))
        self.current_output = output or self.names[0]
    def stop(self): pass


OUTPUTS = ["Altavoces", "Auriculares (Bluetooth)"]


def choose_output(w, text, language="es"):
    box = w.output_boxes[language]
    box.setCurrentIndex(box.findText(text))
    box.activated.emit(box.currentIndex())


@pytest.fixture
def win(tmp_path):
    QApplication.instance() or QApplication([])
    w = SubtitleWindow(FakeEngine, FakeInputs(), FakeVoice, FakePlayer(), Transcript(tmp_path), Config(keep_transcript=True))
    yield w
    w.close()


def final(w, en="hello", es="hola"):
    w._engine.emit(Subtitle(0, en, es, True, 1.2))


def test_partial_is_replaced_by_final(win):
    win.toggle()
    win._engine.emit(Subtitle(0, "hello <b>", "hola", False, 1.0))
    final(win, "hello <b> friend", "hola amigo")
    text = win.text.toPlainText()
    assert text.count("hola") == 1 and "hola amigo" in text and "<b>" in text


def test_toggle(win):
    win.hotkey_pressed.emit()
    assert win.toggle_button.text() == "Pausar"
    win.hotkey_pressed.emit()
    assert win.toggle_button.text() == "Iniciar"
    assert win._engine.calls == ["start", "pause"]


def test_errors_are_shown(win):
    win._inputs.fail = True
    win.toggle()
    assert not win._running and "no disponible" in win.status.text()
    win._inputs.fail = False
    win.toggle()
    win._engine.emit(Status("sin internet", error=True))
    assert not win._running and win.status.text() == "sin internet"


def test_reconnects_when_device_returns(win):
    win.toggle()
    mic, win._inputs.is_lost, win._inputs.available[MIC] = win._inputs.available[MIC], True, []
    win._check_device()
    win._check_device()
    assert win._running and "Reconectando" in win.status.text()
    win._inputs.available[MIC] = mic
    win._check_device()
    assert win._running and win.status.text() == "Escuchando…"


def test_change_source_keeps_listening(win):
    win.toggle()
    win.source_buttons[SYSTEM].click()
    assert win._running and win._current.kind == SYSTEM and win._config.source == SYSTEM


def test_no_devices_disables_start(win):
    win._inputs.available[SYSTEM] = []
    win._load_devices()
    win.source_buttons[SYSTEM].click()
    assert not win.toggle_button.isEnabled()
    win.hotkey_pressed.emit()
    assert not win._running


def test_transcript_includes_unfinished_sentence(win, tmp_path):
    win.toggle()
    final(win, "Good morning.", "Buenos días.")
    win._engine.emit(Subtitle(1, "see you", "nos vemos", False, 1.0))
    win.close()
    text = next(tmp_path.glob("*.txt")).read_text(encoding="utf-8-sig")
    assert text.count("EN:") == 2 and "ES: Buenos días." in text and "ES: nos vemos" in text


def test_transcript_can_be_disabled(win, tmp_path):
    win.actions_by_option["keep_transcript"].setChecked(False)
    win.toggle()
    final(win)
    assert not list(tmp_path.glob("*.txt"))


def test_hide_english(win):
    final(win)
    win.actions_by_option["show_english"].setChecked(False)
    assert win.text.toPlainText().strip() == "hola"


def test_voice_speaks_finals_only_when_enabled(win):
    win.toggle()
    final(win)
    choose_output(win, "Predeterminada de Windows")
    win._engine.emit(Subtitle(1, "a", "parcial", False, 1.0))
    final(win, "bye", "adiós")
    assert win._player.played == [("adiós", "")]
    win._voice.on_error("sin voz", "es")
    assert not win._config.speak and win.status.text() == "sin voz"
    assert win.output_boxes["es"].currentData() is None


def test_app_does_not_hear_its_own_voice(win):
    win.source_buttons[SYSTEM].click()
    win.toggle()
    sound = np.ones(10, np.float32)
    heard = lambda: (win._inputs.on_audio(sound), win._engine.audio[-1].any())[1]
    assert heard()
    win._player.speaking, win._player.current_output = True, "Altavoces"
    assert not heard()
    win._player.current_output = "Audífonos"  # la voz sale por otro lado: no hay eco
    assert heard()
    win._player.current_output = "Altavoces"
    assert not heard()
    win._config.mute_while_speaking = False
    assert heard()


def test_change_model_ignores_old_engine(win):
    win.toggle()
    old = win._engine
    win._change_model("tiny.en")
    assert old.calls[-1] == "close" and win._engine.model == "tiny.en" and win._running
    old.emit(Subtitle(9, "old", "viejo", True, 1.0))
    assert "viejo" not in win.text.toPlainText()


def test_switching_output_never_interrupts_listening(win):
    win.source_buttons[SYSTEM].click()
    win.toggle()
    for name in ("Auriculares (Bluetooth)", "Altavoces", "Predeterminada de Windows", "Auriculares (Bluetooth)"):
        choose_output(win, name)
        final(win)
    assert win._running and win._engine.calls == ["start"]
    assert [o for _t, o in win._player.played] == ["Auriculares (Bluetooth)", "Altavoces", "", "Auriculares (Bluetooth)"]
    win._load_outputs()
    assert win.output_boxes["es"].currentText() == "Auriculares (Bluetooth)"
    choose_output(win, "Sin voz (solo subtítulos)")
    final(win)
    assert len(win._player.played) == 4


def test_microphone_keeps_listening_when_voice_uses_headphones(win):
    win.toggle()
    heard = lambda: (win._inputs.on_audio(np.ones(5, np.float32)), win._engine.audio[-1].any())[1]
    win._player.speaking = True
    choose_output(win, "Auriculares (Bluetooth)")
    final(win)
    assert heard()
    choose_output(win, "Altavoces")
    final(win)
    assert not heard()


def test_voice_test_button(win):
    assert not win.test_buttons["es"].isEnabled()
    choose_output(win, "Auriculares (Bluetooth)")
    win.test_buttons["es"].click()  # funciona aunque no se esté traduciendo
    assert win._player.played == [(TEST_PHRASES["es"], "Auriculares (Bluetooth)")]


def test_cancelled_speech_is_not_played(win):
    choose_output(win, "Altavoces")
    old = win._voice.turn
    win._voice.silence()
    win._voice.on_audio(old, b"viejo", "es")
    assert win._player.played == []


def test_controls_can_be_hidden(win):
    win.show()
    win.controls_button.click()
    assert win.controls.isHidden() and win.toggle_button.isVisible()
    win.controls_button.click()
    assert win.controls.isVisible()


def test_warns_when_input_and_output_are_the_same(win):
    win.source_buttons[SYSTEM].click()
    win.toggle()
    choose_output(win, "Altavoces")
    final(win)
    assert "mismo aparato" in win.status.text()


def test_disconnected_output_is_remembered(win):
    choose_output(win, "Auriculares (Bluetooth)")
    win._player.names = ["Altavoces"]
    win._player.outputs_changed.emit()
    assert win.output_boxes["es"].currentText() == "Auriculares (Bluetooth)"


def choose_input(w, kind, text):
    box = w.device_boxes[kind]
    box.setCurrentIndex(box.findText(text))
    box.activated.emit(box.currentIndex())


def test_each_source_keeps_its_own_device(win):
    win._inputs.available = {
        MIC: [Device(0, "Mic", 1, 48000), Device(1, "Mic USB", 1, 48000)],
        SYSTEM: [Device(5, "Altavoces", 2, 48000, SYSTEM), Device(6, "HDMI", 2, 48000, SYSTEM)],
    }
    win._load_devices()
    choose_input(win, MIC, "Mic USB")
    win.toggle()
    choose_input(win, SYSTEM, "HDMI")  # la fuente que no se usa: no corta nada
    assert win._engine.calls == ["start"] and win._current.name == "Mic USB"
    win.source_buttons[SYSTEM].click()
    assert win._running and win._current.name == "HDMI"
    win.source_buttons[MIC].click()
    assert win._running and win._current.name == "Mic USB"
    win.toggle()
    win.device_boxes[MIC].opening.emit()
    assert win.device_boxes[MIC].currentText() == "Mic USB"
    assert (win._config.mic_device, win._config.system_device) == ("Mic USB", "HDMI")


def test_minimize_maximize_and_restore(win):
    win.show()
    size = win.size()
    win.maximize_button.click()
    QApplication.processEvents()
    assert win.isMaximized() and win.maximize_button.icon_name == "restore"
    assert all(g.isHidden() for g in win._grips)
    win.maximize_button.click()
    QApplication.processEvents()
    assert not win.isMaximized() and win.size() == size and win.maximize_button.icon_name == "maximize"
    assert not any(g.isHidden() for g in win._grips)
    win.toggle()
    win.showMinimized()
    assert win.isMinimized() and win._running  # minimizada sigue traduciendo


def test_conversation_speaks_each_language_on_its_own_output(win):
    win.show()
    win.source_buttons[SYSTEM].click()
    win.toggle()
    old = win._engine
    win.conversation_button.click()
    assert win._engine is not old and win._engine.conversation and win._running and win._current.kind == MIC
    assert win.cards[SYSTEM].isHidden() and win.output_cards["en"].isVisible()
    choose_output(win, "Auriculares (Bluetooth)", "es")
    choose_output(win, "Altavoces", "en")
    final(win, "How are you?", "¿Cómo estás?")
    win._engine.emit(Subtitle(1, "Fine, thanks.", "Bien, gracias.", True, 1.0, "es"))
    assert win._player.played == [("¿Cómo estás?", "Auriculares (Bluetooth)"), ("Fine, thanks.", "Altavoces")]
    win._player.speaking = True  # el inglés suena por el altavoz: el micrófono no debe oírlo
    win._inputs.on_audio(np.ones(5, np.float32))
    assert not win._engine.audio[-1].any()
    win.conversation_button.click()
    assert win._running and win._current.kind == SYSTEM and win.output_cards["en"].isHidden()
    assert not win._engine.conversation


def test_missing_english_voice_keeps_spanish(win):
    win.conversation_button.click()
    choose_output(win, "Altavoces", "es")
    win._voice.on_error("no hay inglés", "en")
    assert win._config.speak and not win._config.speak_english and win.status.text() == "no hay inglés"


def test_voice_speed_changes_one_step_at_a_time(win):
    win.toggle()
    choose_output(win, "Altavoces")
    speeds = []
    for win._player.behind in (0, 8, 8, 8, 0, 0):
        final(win)
        speeds.append(win._voice.last_speed)
    assert speeds == [2, 3, 4, 4, 3, 2]
    win._set_option("voice_speed", 0)
    final(win)
    assert win._voice.last_speed == 0


def test_reading_back_is_not_interrupted(win):
    win.show()
    for i in range(40):
        final(win, "x", f"frase {i}")
    QApplication.processEvents()
    bar = win.text.verticalScrollBar()
    assert bar.value() == bar.maximum() and win.latest_button.isHidden()
    bar.setValue(100)
    final(win, "x", "nueva")
    assert bar.value() == 100 and win.latest_button.isVisible()
    win.latest_button.click()
    final(win, "x", "otra")
    assert bar.value() == bar.maximum() and win.latest_button.isHidden()
    assert "frase 0" in win.text.toPlainText()
    win.resize(win.width(), 340)
    QApplication.processEvents()
    assert bar.value() == bar.maximum()  # al achicar se sigue viendo lo último


def test_saving_is_off_by_default_and_warns(win):
    assert not Config().keep_transcript
    win.actions_by_option["keep_transcript"].setChecked(False)
    win.actions_by_option["keep_transcript"].setChecked(True)
    assert win.status.text() == PRIVACY


def test_window_size_is_remembered(win):
    win.show()
    win.resize(790, 400)
    win.maximize_button.click()
    win.close()
    assert (win._config.window_width, win._config.window_height) == (790, 400)
