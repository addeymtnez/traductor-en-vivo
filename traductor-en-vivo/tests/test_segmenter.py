import numpy as np

from traductor.segmenter import RATE, Segmenter, Word


def seg(readings, span=lambda b: [(0, len(b))]):
    it = iter(readings)
    return Segmenter(lambda _a, _l: next(it), span)


def words(text, step=0.4):
    return [Word(" " + w, (i + 1) * step) for i, w in enumerate(text.split())]


SECOND = np.zeros(RATE, np.float32)


def test_partial_updates_keep_same_id():
    s = seg([words("hello"), words("hello my friend")])
    a, b = s.feed(SECOND)[0], s.feed(SECOND)[0]
    assert (a.final, b.final, a.id == b.id) == (False, False, True)
    assert b.text == "hello my friend"


def test_sentence_is_fixed_while_speaker_continues():
    s = seg([words("I am here. We"), words("I am here. We should go")])
    s.feed(SECOND)
    done, partial = s.feed(SECOND)
    assert (done.text, done.final) == ("I am here.", True)
    assert (partial.text, partial.final, partial.id) == ("We should go", False, done.id + 1)
    assert len(s._buffer) == 2 * RATE - int(1.35 * RATE)


def test_pause_closes_sentence():
    s = seg([words("good morning")], span=lambda b: [(0, RATE // 4)])
    out = s.feed(SECOND)
    assert [(h.text, h.final) for h in out] == [("good morning", True)]


def test_nonstop_speech_is_cut():
    long = words(" ".join(f"w{i}" for i in range(20)))
    s = seg([long] * 20)
    out = [h for _ in range(13) for h in s.feed(SECOND)]
    assert any(h.final for h in out)
    assert len(s._buffer) < 13 * RATE


def test_silence_emits_nothing_and_stays_small():
    s = seg([], span=lambda b: [])
    assert all(s.feed(SECOND) == [] for _ in range(5))
    assert len(s._buffer) == RATE // 2


def test_flush_closes_pending_text():
    s = seg([words("one two"), words("one two three")])
    s.feed(SECOND)
    assert [(h.text, h.final) for h in s.flush()] == [("one two three", True)]
    assert len(s._buffer) == 0


def test_very_short_speech_waits():
    s = seg([], span=lambda b: [(0, RATE // 2)] if len(b) < RATE else [])
    assert s.feed(SECOND[: RATE // 2]) == []


def test_split_sentences():
    from traductor.models import split_sentences

    assert split_sentences("Hi Dr. Smith. How are you? Good") == ["Hi Dr. Smith.", "How are you?", "Good"]


def test_periods_that_do_not_end_a_sentence():
    from traductor.models import split_sentences

    whole = ["The U.S. economy grew.", "The U.S. Army came.", "At 4 p.m. we left.", "El Sr. García llega a las 3 p.m. mañana."]
    assert all(split_sentences(s) == [s] for s in whole)
    assert split_sentences("He moved to the U.S. He lives there. ¿Sí? No.") == [
        "He moved to the U.S.", "He lives there.", "¿Sí?", "No."]


def test_live_text_is_not_cut_at_abbreviations():
    s = seg([words("the U.S. economy grew"), words("the U.S. economy grew fast")])
    s.feed(SECOND)
    assert [h.final for h in s.feed(SECOND)] == [False]


def test_language_reaches_the_result():
    s = seg([[Word(" hola", 0.5, "es")]])
    assert s.feed(SECOND)[0].language == "es"


def test_quick_reply_is_a_separate_turn():
    """La PC va atrasada: en el mismo trozo llegan una frase, una pausa y la respuesta en otro idioma."""
    calls = []

    def transcribe(audio, language):
        calls.append((len(audio) / RATE, language))
        return [Word(" hello.", 1.0)] if len(calls) == 1 else [Word(" hola", 1.0, "es"), Word(" amigo", 1.5, "es")]

    first = lambda b: [(0, 2 * RATE), (3 * RATE, 5 * RATE)] if len(b) == 5 * RATE else [(RATE // 2, len(b))]
    s = Segmenter(transcribe, first)
    out = s.feed(np.zeros(5 * RATE, np.float32))
    assert [(h.text, h.final, h.language) for h in out] == [("hello.", True, "en"), ("hola amigo", False, "es")]
    assert calls == [(2.2, None), (2.8, None)] and len(s._buffer) == int(2.8 * RATE)
    s.feed(SECOND)
    assert calls[-1][1] == "es"  # el idioma ya es seguro: no se busca otra vez
    s.flush()
    assert s._language is None


def test_long_sentence_is_delivered_in_parts():
    text = "you get started maybe a little slowly, but you get enough done in the first week"
    s = seg([words(text)] * 6)
    out = [h for _ in range(5) for h in s.feed(SECOND)]
    assert [h.text for h in out if h.final] == ["you get started maybe a little slowly,"]


def test_lists_are_not_clauses():
    from traductor.segmenter import starts_clause

    assert not starts_clause("reflection,", "and", "dispersion") and not starts_clause("slowly", "but", "you")
    assert starts_clause("slowly,", "but", "you") and starts_clause("tarde,", "y", "yo")
