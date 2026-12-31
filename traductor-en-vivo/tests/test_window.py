import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QToolButton, QWidget

from traductor.audio import MIC, SYSTEM, AudioError, Device
from traductor.config import Config
from traductor.engine_base import Status, Subtitle
from traductor.transcript import Transcript
from traductor.writing import MAX_LETTERS, Written
from traductor.window import PRIVACY, SAME_DEVICE, TALK, TEST_PHRASES, WAIT, WRITE, SubtitleWindow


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
        self.heard = config.heard
    def push_audio(self, s): self.audio.append(s)
    def start(self): self.calls.append("start")
    def pause(self): self.calls.append("pause")
    def close(self): self.calls.append("close")


class FakeVoice:
    """Genera un sonido por frase, igual que la voz real pero al instante."""

    def __init__(self, on_audio, on_error): self.on_audio, self.on_error, self.turn = on_audio, on_error, 0
    def say(self, text, language="es", speed=2, name=""):
        self.last_speed, self.last_name = speed, name
        self.on_audio(self.turn, text.encode(), language)
    def voices(self, language): return ["Helena", "Sabina"] if language == "es" else ["Zira"]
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


def choose(box, text):
    assert box.findText(text) >= 0, text
    box.setCurrentIndex(box.findText(text))
    box.activated.emit(box.currentIndex())


def choose_output(w, text): choose(w.output_box, text)


class FakeWriter:
    def __init__(self, emit, _config): self.emit, self.asked = emit, []
    def translate(self, text, source, fallback):
        self.asked.append((text, source, fallback))
        return len(self.asked)
    def cancel(self): self.cancelled = True
    def close(self): pass


class FakeQuieter:
    low = closed = False
    def set(self, low): self.low = low
    def close(self): self.closed = True


@pytest.fixture
def win(tmp_path):
    QApplication.instance() or QApplication([])
    w = SubtitleWindow(FakeEngine, FakeInputs(), FakeVoice, FakePlayer(), Transcript(tmp_path),
                       Config(keep_transcript=True, speak=False), quieter=FakeQuieter(), make_writer=FakeWriter)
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
    win.mode_buttons[SYSTEM].click()
    assert win._running and win._current.kind == SYSTEM and win._config.source == SYSTEM


def test_no_devices_disables_start(win):
    win._inputs.available[SYSTEM] = []
    win._load_devices()
    win.mode_buttons[SYSTEM].click()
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
    choose_output(win, "Automático")
    win._engine.emit(Subtitle(1, "a", "parcial", False, 1.0))
    final(win, "bye", "adiós")
    assert win._player.played == [("adiós", "")]
    win._voice.on_error("sin voz", "es")
    assert not win._config.speak and win.status.text() == "sin voz"
    assert win.output_box.currentData() is None


def test_app_does_not_hear_its_own_voice(win):
    win.mode_buttons[SYSTEM].click()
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
    win.mode_buttons[SYSTEM].click()
    win.toggle()
    for name in ("Auriculares (Bluetooth)", "Altavoces", "Automático", "Auriculares (Bluetooth)"):
        choose_output(win, name)
        final(win)
    assert win._running and win._engine.calls == ["start"]
    assert [o for _t, o in win._player.played] == ["Auriculares (Bluetooth)", "Altavoces", "", "Auriculares (Bluetooth)"]
    win._load_outputs()
    assert win.output_box.currentText() == "Auriculares (Bluetooth)"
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
    assert not win.test_button.isEnabled()
    choose_output(win, "Auriculares (Bluetooth)")
    win.test_button.click()  # funciona aunque no se esté traduciendo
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
    win.mode_buttons[SYSTEM].click()
    win.toggle()
    choose_output(win, "Altavoces")
    final(win)
    assert "mismo aparato" in win.status.text()


def test_disconnected_output_is_remembered(win):
    choose_output(win, "Auriculares (Bluetooth)")
    win._player.names = ["Altavoces"]
    win._player.outputs_changed.emit()
    assert win.output_box.currentText() == "Auriculares (Bluetooth)"


def test_each_source_keeps_its_own_device(win):
    win._inputs.available = {
        MIC: [Device(0, "Mic", 1, 48000), Device(1, "Mic USB", 1, 48000)],
        SYSTEM: [Device(5, "Altavoces", 2, 48000, SYSTEM), Device(6, "HDMI", 2, 48000, SYSTEM)],
    }
    win._load_devices()
    choose(win.input_box, "Mic USB")
    win.toggle()
    assert win._engine.calls == ["start"] and win._current.name == "Mic USB"
    win.mode_buttons[SYSTEM].click()
    choose(win.input_box, "HDMI")
    assert win._running and win._current.name == "HDMI"
    win.mode_buttons[MIC].click()
    assert win._running and win._current.name == "Mic USB"
    win.toggle()
    win.input_box.opening.emit()
    assert win.input_box.currentText() == "Mic USB"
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


def test_conversation_uses_headphones_for_you_and_the_speaker_for_the_other(win):
    win.show()
    win.mode_buttons[SYSTEM].click()
    win.toggle()
    old = win._engine
    win.mode_buttons[TALK].click()
    assert win._engine is not old and win._engine.heard == ("en", "es") and win._running and win._current.kind == MIC
    assert win.face_button.isVisible()
    choose_output(win, "Auriculares (Bluetooth)")
    assert "inglés por «Altavoces»" in win.hint.text()
    final(win, "How are you?", "¿Cómo estás?")
    win._engine.emit(Subtitle(1, "Fine, thanks.", "Bien, gracias.", True, 1.0, "es"))
    assert win._player.played == [("¿Cómo estás?", "Auriculares (Bluetooth)"), ("Fine, thanks.", "Altavoces")]
    win._player.speaking = True  # el inglés suena por el altavoz: el micrófono no debe oírlo
    win._inputs.on_audio(np.ones(5, np.float32))
    assert not win._engine.audio[-1].any()
    win._update_meters()
    assert win.status.text() == WAIT
    win._player.speaking = False
    win._update_meters()
    assert win.status.text() != WAIT
    win._player.names.append("HDMI")
    win._load_outputs()
    win._choose_other("HDMI")
    win._engine.emit(Subtitle(2, "Bye.", "Adiós.", True, 1.0, "es"))
    assert win._player.played[-1] == ("Bye.", "HDMI")
    choose_output(win, "Sin voz (solo subtítulos)")
    win._engine.emit(Subtitle(3, "Bye.", "Adiós.", True, 1.0, "es"))
    assert len(win._player.played) == 3
    win.mode_buttons[SYSTEM].click()
    assert win._running and win._current.kind == SYSTEM and win.face_button.isHidden()
    assert win._engine.heard == ("en",)


def test_missing_voice_for_the_other_person_keeps_yours(win):
    win.mode_buttons[TALK].click()
    choose_output(win, "Altavoces")
    win._voice.on_error("no hay inglés", "en")
    assert win._config.speak and win.status.text() == "no hay inglés"


def test_choosing_english_translates_from_spanish(win):
    choose_output(win, "Auriculares (Bluetooth)")
    win.toggle()
    choose(win.language_box, "Oír en inglés")
    assert win._running and win._engine.heard == ("es",) and "español" in win.hint.text()
    win._engine.emit(Subtitle(0, "I need a doctor.", "Necesito un médico.", True, 1.0, "es"))
    assert win._player.played == [("I need a doctor.", "Auriculares (Bluetooth)")]
    assert 'align="right"' not in win.text.toHtml()
    win.test_button.click()
    assert win._player.played[-1][0] == TEST_PHRASES["en"]
    win.toggle()
    assert win.status.text() == "En pausa."
    choose(win.language_box, "Oír en español")
    assert win._engine.heard == ("en",) and win.status.text() == "Pulsa Iniciar para traducir del inglés al español."


def test_video_is_lowered_only_while_the_voice_speaks(win):
    win.mode_buttons[SYSTEM].click()
    choose_output(win, "Auriculares (Bluetooth)")
    win.toggle()
    states = []
    for win._player.speaking in (False, True, False, True):
        win._update_meters()
        states.append(win._quieter.low)
    win.actions_by_option["lower_video"].setChecked(False)
    win._update_meters()
    states.append(win._quieter.low)
    win.actions_by_option["lower_video"].setChecked(True)
    win.mode_buttons[MIC].click()
    win._update_meters()
    assert [*states, win._quieter.low] == [False, True, False, True, False, False]
    win.close()
    assert win._quieter.closed


def test_pauses_when_the_automatic_headphones_disconnect(win):
    win._player.names = ["Auriculares (Bluetooth)", "Altavoces"]
    win._load_outputs()
    choose_output(win, "Automático")
    win.toggle()
    win._player.names = ["Auriculares (Bluetooth)", "Altavoces", "HDMI"]
    win._player.outputs_changed.emit()
    assert win._running
    win._player.names = ["Altavoces"]
    win._player.outputs_changed.emit()
    assert not win._running and "audífonos" in win.status.text()


def test_phrases_can_be_repeated_copied_and_cleared(win, monkeypatch):
    final(win, "Hello.", "Hola.")
    win._engine.emit(Subtitle(1, "Bye.", "Adiós.", True, 1.0, "es"))
    win._engine.emit(Subtitle(2, "not yet", "aún no", False, 1.0))
    win.text.anchorClicked.emit(QUrl("0"))
    assert not win._player.played and "Elige una salida" in win.status.text()
    choose_output(win, "Altavoces")
    win.text.anchorClicked.emit(QUrl("0"))
    win.text.anchorClicked.emit(QUrl("1"))
    assert [t for t, _o in win._player.played] == ["Hola.", "Bye."]
    assert win.text.toHtml().count("<a href") == 2  # la frase a medias no se puede tocar
    win._copy_all()
    assert QApplication.clipboard().text() == "Hello.\nHola.\n\nAdiós.\nBye."
    monkeypatch.setattr(win, "_ask", lambda *_a: False)
    win._clear()
    assert win._finals
    monkeypatch.setattr(win, "_ask", lambda *_a: True)
    win._clear()
    assert not win._finals and not win.text.toPlainText()


def test_voice_can_be_chosen_and_is_heard(win):
    choose_output(win, "Altavoces")
    win.voice_menus["es"].aboutToShow.emit()
    actions = {a.text(): a for a in win.voice_menus["es"].actions()}
    assert list(actions) == ["Predeterminada", "Helena", "Sabina"] and actions["Predeterminada"].isChecked()
    actions["Sabina"].trigger()
    assert win._config.spanish_voice == "Sabina" and win._voice.last_name == "Sabina"
    assert win._player.played == [(TEST_PHRASES["es"], "Altavoces")]


def test_same_device_warning_goes_away_when_solved(win):
    choose_output(win, "Altavoces")
    win.mode_buttons[SYSTEM].click()
    win._inputs.available[SYSTEM] = [Device(5, "Altavoces", 2, 48000, SYSTEM)]
    win._load_devices()
    win.toggle()
    win._warn_same_device()
    assert win.status.text() == SAME_DEVICE
    choose_output(win, "Auriculares (Bluetooth)")
    assert win.status.text() == "Escuchando…"


def test_welcome_shows_every_step_only_while_empty(win):
    win.show()
    assert win.text.welcome.isVisible() and "3. Pulsa Iniciar." in win.text.welcome.text()
    final(win, "Hello.", "Hola.")
    assert not win.text.welcome.isVisible()
    win._finals = []
    win._render()
    assert win.text.welcome.isVisible()


def test_videos_follow_the_device_that_is_sounding(win):
    speakers, buds = (Device(i, n, 2, 48000, SYSTEM) for i, n in ((5, "Altavoces"), (6, "Auriculares (OnePlus)")))
    win._inputs.available[SYSTEM] = [speakers]
    win._inputs.refresh = lambda: win._inputs.available.update({SYSTEM: [speakers, buds]})  # recién conectado
    win.mode_buttons[SYSTEM].click()
    assert "pon a sonar el vídeo" in win.status.text()
    win.toggle()
    win._playing = lambda: ["Auriculares (OnePlus)"]
    win._check_device()
    assert win._current == speakers  # aún no lleva callado bastante
    win._sound_at -= 3
    win._check_device()
    assert win._running and win._current == buds and win.input_box.currentText() == buds.name
    assert win._config.system_device == buds.name and "Ya lo escucho" in win.status.text()
    win._inputs.on_audio(np.full(9, 0.2, np.float32))
    win._playing = lambda: ["Altavoces"]  # suena un aviso en otro aparato, pero el vídeo se oye
    win._check_device()
    assert win._current == buds


def test_unknown_sounding_device_is_searched_only_once(win):
    refreshes = []
    win._inputs.refresh = lambda: refreshes.append(1)
    win._playing = lambda: ["Otro aparato"]
    win.mode_buttons[SYSTEM].click()
    win.toggle()
    win._sound_at -= 11
    win._check_device()
    win._check_device()
    assert refreshes == [1] and win._running and "No llega sonido" in win.status.text()


def test_videos_tell_when_nothing_is_sounding(win):
    win.mode_buttons[SYSTEM].click()
    win.toggle()
    win._sound_at -= 11
    win._check_device()
    assert "No llega sonido" in win.status.text() and win._running
    win._show_status("Escuchando…")
    win._check_device()  # se dice una sola vez por silencio
    assert win.status.text() == "Escuchando…"


def test_written_text_is_translated_heard_and_copied(win):
    win.show()
    win.toggle()
    win.mode_buttons[WRITE].click()
    assert not win._running and win.writing.isVisible() and win.text.isHidden() and win.input_box.isHidden()
    assert win.toggle_button.text() == "Traducir" and win.toggle_button.isEnabled()
    win.toggle_button.click()
    assert win._writer is None and "Escribe" in win.status.text()  # vacío: no hace nada
    assert not win.say_button.isEnabled()
    win.input_text.setPlainText("  Mañana no puedo ")
    win.toggle_button.click()
    assert win._writer.asked == [("Mañana no puedo", None, "es")]
    win._writer.emit(Written(1, "I can't", "es", False))
    assert win.output_text.toPlainText() == "I can't"
    win._writer.emit(Written(1, "I can't tomorrow", "es", True))
    win._writer.emit(Written(0, "vieja", "es", True))  # respuesta de un texto anterior
    assert win.output_text.toPlainText() == "I can't tomorrow" and "del español al inglés" in win.status.text()
    win.copy_button.click()
    assert QApplication.clipboard().text() == "I can't tomorrow"
    win.say_button.click()  # aunque la voz esté apagada, aquí se pide a mano
    assert win._player.played == [("I can't tomorrow", "")]
    choose(win.direction_box, "Inglés → Español")  # si se equivocó de idioma, se corrige aquí
    assert win._writer.asked[-1] == ("Mañana no puedo", "en", "es")
    win._writer.emit(Status("sin internet", error=True))
    assert win.status.text() == "sin internet"
    win.erase_button.click()
    assert not win.input_text.toPlainText() and not win.output_text.toPlainText() and not win.copy_button.isEnabled()
    win.input_text.setPlainText("a" * (MAX_LETTERS + 1))
    win.toggle()
    assert "muy largo" in win.status.text() and len(win._writer.asked) == 2
    win.mode_buttons[TALK].click()
    assert win.text.isVisible() and win.writing.isHidden() and win.toggle_button.text() == "Iniciar" and win.input_box.isVisible()
    win.toggle()
    assert win._running
    win.mode_buttons[WRITE].click()
    win.mode_buttons[SYSTEM].click()
    assert win._config.source == SYSTEM and not win._config.conversation and not win._running


def test_view_for_two(win):
    win.show()
    win.mode_buttons[TALK].click()
    win.face_button.click()
    assert win.faces.isVisible() and win.text.isHidden() and win.controls.isHidden() and win.leave_button.isVisible()
    final(win, "How are you?", "¿Cómo estás?")
    theirs, mine = win.face_texts
    assert theirs.toPlainText() == "How are you?" and mine.toPlainText() == "¿Cómo estás?"
    win.leave_button.click()
    assert win.text.isVisible() and win.controls.isVisible() and win.faces.isHidden()


def test_asks_before_a_big_download_on_limited_data(win, monkeypatch):
    win._download = lambda _config: 770
    asked = []
    monkeypatch.setattr(win, "_ask", lambda title, *_a: asked.append(title) or len(asked) > 1)
    win.toggle()
    assert not win._running
    win.toggle()
    assert win._running and asked == ["Descargar 770 MB"] * 2


def check_nothing_is_cut_off(win, picture=lambda _name: None):
    for mode in (MIC, SYSTEM, TALK, WRITE):
        win.mode_buttons[mode].click()
        for width, height in ((780, 420), (900, 560), (700, 240 if mode != WRITE else 300)):
            if win._hidden != (width == 700):
                win.controls_button.click()
            win.resize(width, height)
            QApplication.processEvents()
            picture(f"{mode}-{width}")
            for w in win.findChildren(QWidget):
                if w.isVisible() and isinstance(w, (QPushButton, QToolButton, QLabel)) and w.text():
                    needed = w.heightForWidth(w.width()) if w.hasHeightForWidth() else w.minimumSizeHint().height()
                    assert w.height() >= needed, (mode, w.text(), w.height(), needed)
                    if not (isinstance(w, QLabel) and w.wordWrap()):
                        assert w.width() >= w.sizeHint().width(), (mode, w.text(), w.width(), w.sizeHint().width())


@pytest.mark.skipif(sys.platform == "win32", reason="en Windows la pantalla simulada no tiene letras: ver test_window_native")
def test_no_text_is_cut_off(win):
    win.show()
    check_nothing_is_cut_off(win)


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
    win.resize(win.width(), 440)
    QApplication.processEvents()
    assert bar.value() == bar.maximum()  # al achicar se sigue viendo lo último


def test_saving_is_off_by_default_and_warns(win):
    assert not Config().keep_transcript
    win.actions_by_option["keep_transcript"].setChecked(False)
    win.actions_by_option["keep_transcript"].setChecked(True)
    assert win.status.text() == PRIVACY


def test_window_size_is_remembered(win):
    win.show()
    win.resize(790, 450)
    win.maximize_button.click()
    win.close()
    assert (win._config.window_width, win._config.window_height) == (790, 450)
