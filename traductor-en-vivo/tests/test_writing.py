import threading

from traductor.engine_base import Status
from traductor.writing import MAX_WORDS, Written, guess, pieces, translate_text, with_accents


class Fake:
    """«house» solo se traduce si se lee como inglés."""

    def sentence(self, text, source):
        words = {"en": {"house": "casa."}, "es": {"casa": "house."}}[source]
        return words.get(text.lower().rstrip("."), text if len(text.split()) == 1 else f"[{source}] {text}")


def test_long_text_is_cut_into_pieces_without_losing_words():
    assert pieces("Dr. Smith came. He sat down.") == ["Dr. Smith came.", "He sat down."]
    line = " ".join(f"palabra{i}{',' if i == 40 else ''}" for i in range(130))
    parts = pieces(line)
    assert " ".join(parts) == line and all(len(p.split()) <= MAX_WORDS for p in parts) and parts[0].endswith("40,")
    assert pieces("  ") == []


def test_accents_people_forget():
    assert with_accents("Manana no puedo, como estas") == "Mañana no puedo, cómo estás"
    assert with_accents("Donde esta el nino? Que tal") == "Dónde está el niño? Qué tal"
    assert with_accents("Quiero estas flores como regalo") == "Quiero estas flores como regalo"


def test_language_is_recognised():
    for text in ("mañana no puedo", "manana no puedo ir", "que mañana y no puedo", "Buenos días", "hola como estas"):
        assert guess(text) > 0, text
    for text in ("i cant come tomorrow", "Can you call me later", "Good morning", "see you"):
        assert guess(text) < 0, text


def test_lines_and_full_stops_are_kept():
    assert translate_text(Fake(), "casa\n\nmi casa es grande.", None, "es") == ("house\n\n[es] mi casa es grande.", "es")
    assert translate_text(Fake(), "casa.", "es", "es") == ("house.", "es")


def test_single_words_are_tried_in_both_directions():
    assert translate_text(Fake(), "house", None, "es") == ("casa", "en")
    assert translate_text(Fake(), "Madrid", None, "es")[0] == "Madrid"


def test_newer_text_replaces_the_old_one(monkeypatch):
    from traductor import models, writing
    from traductor.config import Config
    inside, go, done, events = threading.Event(), threading.Event(), threading.Event(), []

    class Slow(Fake):
        def sentence(self, text, source):
            inside.set()
            go.wait(3)
            return super().sentence(text, source)

    def on_event(event):
        events.append(event)
        if isinstance(event, Status) or event.done:
            done.set()

    monkeypatch.setattr(models, "shared_translator", lambda *_a: Slow())
    writer = writing.Writer(on_event, Config())
    writer.translate("una frase vieja. y otra más.", "es", "es")
    assert inside.wait(3)
    last = writer.translate("casa", "es", "es")
    go.set()
    assert done.wait(3)
    writer.close()
    assert [e for e in events if e.done] == [Written(last, "house", "es", True)]
