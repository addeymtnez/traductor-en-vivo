from traductor.config import Config, load_config, save_config
from traductor.models import tidy, whisper_name
from traductor.phrases import TABLES, lookup
from traductor.transcript import Transcript
from traductor.voice import LANGUAGES, is_language
from traductor.widgets import HEADER_ORANGE


def test_config_round_trip_and_bad_files(tmp_path):
    path = tmp_path / "a" / "config.json"
    assert load_config(path) == Config()
    save_config(Config(font_size=40, speak=True), path)
    assert load_config(path) == Config(font_size=40, speak=True)
    path.write_text('{"font_size": "grande", "otro": 1, "source": "system"}')
    assert load_config(path) == Config(source="system")
    path.write_text("{roto")
    assert load_config(path) == Config()


def test_languages_that_will_be_spoken():
    assert Config().heard == ("en",) and whisper_name(Config()) == "base.en"  # lo de siempre no cambia
    assert Config(language="en").heard == ("es",) and whisper_name(Config(language="en")) == "base"
    assert Config(conversation=True).heard == ("en", "es") and whisper_name(Config(conversation=True)) == "base"


def test_old_settings_keep_working(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"speak": false, "voice_output": "Buds", "speak_english": true, "english_output": "x", "language": "fr"}')
    assert load_config(path) == Config(speak=False, voice_output="Buds")


def test_spanish_voices():
    assert all(is_language(c, LANGUAGES["es"]) for c in ("40A", "80A", "40A;C0A", "540A"))
    assert not any(is_language(c, LANGUAGES["es"]) for c in ("409", "", "407;x"))


def test_short_phrases():
    assert [lookup(p, "en") for p in ("Okay.", "Good morning!", "Yeah, yeah.", "Right?", "I don’t know")] == [
        "De acuerdo.", "Buenos días.", "Sí, sí.", "¿Verdad?", "No lo sé."]
    assert [lookup(p, "es") for p in ("¿Cómo estás?", "¡Hola!", "Sí.", "¿Sí?")] == ["How are you?", "Hello.", "Yes.", "Yes?"]
    assert lookup("Okay, let's start.", "en") is None and lookup("", "en") is None
    for source, table in TABLES.items():
        assert all(lookup(key, source) for key in table), source  # ninguna clave mal escrita


def test_tidy_removes_invented_dialogue():
    assert tidy("- ¿De verdad? - Sí.", "Really?") == "¿De verdad?"
    assert tidy("Comience lentamente .", "Start slowly.") == "Comience lentamente."
    assert tidy("Es de 10 - 12.", "It is 10 - 12.") == "Es de 10 - 12."


def test_transcript_order(tmp_path):
    log = Transcript(tmp_path)
    log.add("Hi", "Hola")
    log.add("Bye", "Adiós", "es")
    text = log.path.read_text(encoding="utf-8-sig")
    assert text.index("EN: Hi") < text.index("ES: Hola") < text.index("ES: Adiós") < text.index("EN: Bye")


def test_header_text_is_readable():
    channels = [int(HEADER_ORANGE[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    assert 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05) >= 4.5
