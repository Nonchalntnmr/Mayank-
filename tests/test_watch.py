"""pcim.watch: each new note checked as it arrives. The model is a scripted double. Checked:
- putting a hypothesis under watch works out its assumptions from it and the kept notes (one call);
- a note judged no threat costs one call and raises nothing;
- a flagged note is checked against the kept notes, and one a kept note answers raises no alert;
- the answer must be a kept note's id; every checked note joins what is known; cost and calls add up."""
import json

from pcim import watch as W
from pcim.embed import HashingEmbedder

EMB = HashingEmbedder(512).embed
KEPT = [{"id": "k1", "text": "Loggers recalibrated in July against a ventilated screen; sun bias removed", "source": "log"},
        {"id": "k2", "text": "Canopy from noon aerial survey", "source": "methods"}]


class Model:
    def __init__(self, threats, answers):
        self.threats, self.answers, self.calls = threats, answers, []

    def __call__(self, system, user):
        self.calls.append(system)
        if system == W.START_SYSTEM:
            return json.dumps({"assumptions": [{"text": "The loggers read true in sun"}]}), 0.01
        new = user.split("<notes>\n")[-1].split("]")[0][1:]
        if system == W.DETECT_SYSTEM:
            return json.dumps({"threatens": new in self.threats, "type": "measurement problem", "strength": "strong",
                               "why": "sun bias"}), 0.001
        if system == W.ANSWERED_SYSTEM:
            return json.dumps({"answered_by": self.answers.get(new)}), 0.002
        raise AssertionError(system)


def test_a_watch_detects_remembers_and_alerts_only_on_what_is_unanswered():
    m = Model(threats={"a1", "a2"}, answers={"a1": "k1", "a2": "made-up"})
    st = W.start("Street trees cool blocks by 2 C", KEPT, m, EMB)
    assert st["assumptions"][0]["text"] == "The loggers read true in sun" and st["calls"] == 1
    quiet = W.check(st, {"id": "q1", "text": "Bought new zip ties"}, m, EMB)
    assert not quiet["threatens"] and not quiet["alert"] and m.calls.count(W.ANSWERED_SYSTEM) == 0
    ans = W.check(st, {"id": "a1", "text": "Pendant shields read 1.4 C high in full sun"}, m, EMB)
    assert ans["threatens"] and ans["answered_by"] == "k1" and not ans["alert"]
    live = W.check(st, {"id": "a2", "text": "Imagery taken at noon misses afternoon shade"}, m, EMB)
    assert live["alert"] and live["answered_by"] is None                     # an id no kept note has is not an answer
    assert [a["note"] for a in st["alerts"]] == ["a2"] and len(st["known"]) == 5 and st["checked"] == 3
    assert st["calls"] == 1 + 1 + 2 + 2 and abs(st["cost_usd"] - (0.01 + 0.001 + 2 * 0.003)) < 1e-9


def test_a_note_that_responds_without_removing_a_threat_marks_it_addressed_and_it_still_alerts():
    class Responds(Model):
        def __call__(self, system, user):
            if system == W.ANSWERED_SYSTEM:
                self.calls.append(system)
                return json.dumps({"answered_by": None, "addressed_by": "k2", "why": "argues noon is representative"}), 0.002
            return super().__call__(system, user)
    m = Responds(threats={"t1"}, answers={})
    st = W.start("Street trees cool blocks by 2 C", KEPT, m, EMB)
    v = W.check(st, {"id": "t1", "text": "Shade at 3 pm differs from noon"}, m, EMB)
    assert v["alert"] and v["answered_by"] is None and v["addressed_by"] == "k2"      # never muted
    assert v["addressed_text"].startswith("Canopy from noon") and v["answered_why"] == "argues noon is representative"
    assert "rival interpretation" in W.DETECT_SYSTEM and "addressed_by" in W.ANSWERED_SYSTEM
    v2 = W.check(st, {"id": "t2", "text": "x"}, Model(threats={"t2"}, answers={"t2": ["k2"]}), EMB)
    assert v2["alert"] and v2["answered_by"] is None                                    # an id is a string, nothing else


class _Garbled(Model):
    """The detector's reply is fixed; everything else as Model."""
    def __init__(self, reply, threats=()):
        super().__init__(threats=set(threats), answers={})
        self.reply = reply

    def __call__(self, system, user):
        if system == W.DETECT_SYSTEM:
            self.calls.append(system)
            return self.reply, 0.001
        return super().__call__(system, user)


def test_a_reply_that_cannot_be_read_is_unknown_never_no_threat():
    """Not JSON, not an object, no clear yes or no: unknown. No alert, not counted as checked, not yet known (so the
    caller checks it again), and the call is still paid for."""
    for reply in [None, "", "Sorry, I can't judge that.", "[1, 2]", '{"why": "no verdict"}', '{"threatens": null}',
                  '{"threatens": "maybe"}', '{"threatens": 1}', '{"threatens": 0}']:
        m = _Garbled(reply)
        st = W.start("Street trees cool blocks by 2 C", KEPT, m, EMB)
        v = W.check(st, {"id": "g1", "text": "Pendant shields read 1.4 C high in full sun"}, m, EMB)
        assert v["unknown"] and v["threatens"] is None and not v["alert"] and v["why"] == W.UNKNOWN_WHY, reply
        assert st["checked"] == 0 and st["unknown"] == ["g1"] and st["alerts"] == [], reply
        assert [k["id"] for k in st["known"]] == ["k1", "k2"], reply                 # not yet known: checked again later
        assert st["calls"] == 2 and abs(st["cost_usd"] - 0.011) < 1e-9 and W.ANSWERED_SYSTEM not in m.calls, reply


def test_true_and_false_as_strings_read_as_the_booleans():
    m = _Garbled('{"threatens": "false", "why": "unrelated"}')
    st = W.start("Street trees cool blocks by 2 C", KEPT, m, EMB)
    v = W.check(st, {"id": "f1", "text": "Bought new zip ties"}, m, EMB)
    assert v["threatens"] is False and not v["alert"] and "unknown" not in v and st["checked"] == 1   # bool("false") was a threat
    m = _Garbled('{"threatens": " TRUE ", "why": "sun bias"}')
    st = W.start("Street trees cool blocks by 2 C", KEPT, m, EMB)
    v = W.check(st, {"id": "t1", "text": "Imagery taken at noon misses afternoon shade"}, m, EMB)
    assert v["threatens"] is True and v["alert"] and st["checked"] == 1


def test_assumptions_that_cannot_be_read_are_marked_unknown_not_shown_as_none():
    st = W.start("H", KEPT, lambda s, u: ("I could not do that.", 0.01), EMB)
    assert st["assumptions"] == [] and st["assumptions_unknown"]
    st = W.start("H", KEPT, lambda s, u: ('{"assumptions": "none"}', 0.01), EMB)
    assert st["assumptions_unknown"]
    st = W.start("H", KEPT, lambda s, u: ('{"assumptions": []}', 0.01), EMB)
    assert st["assumptions"] == [] and "assumptions_unknown" not in st
