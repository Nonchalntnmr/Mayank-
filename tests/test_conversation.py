"""Follow-up questions (conversation.py): a question that continues the last one reads as one.

What a model is shown: the new question first, then the earlier exchanges fenced as data, within what mayank.ask keeps.
What it is not shown: an earlier answer resting on a record the egress guard would not let every allowed vendor see,
or one whose provenance is not known. A calculation that continues the last one is rewritten from the exact last
value and computed by the solvers, never guessed. No network, no model call (the mock provider is the test double)."""
import pytest

from pcim.adapters.mock import MockAdapter
from pcim.conversation import REQUEST_CHARS, Conversation, value_of
from pcim.engine import PersonalCI
from pcim.horizon.runtime import Runtime
from pcim.kernel import solvers


@pytest.fixture
def ci(tmp_path):
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("ana", "", ("mock",))
    for t in ("The supplier for the Austin plant is Northwind Metals",
              "Northwind Metals raised its steel price by 8 percent in March",
              "Heat study uses monthly Landsat data"):
        ci.remember("ana", t, "fact")
    return ci


@pytest.fixture
def sent(monkeypatch):
    """Every prompt the offline test double receives, as the model would see it."""
    seen = []
    real = MockAdapter.generate

    def spy(self, prompt, max_tokens=None):
        seen.append(prompt.user)
        return real(self, prompt, max_tokens)
    monkeypatch.setattr(MockAdapter, "generate", spy)
    return seen


# ------------------------------------------------------------------ what goes with a follow-up
def test_a_first_question_goes_alone_and_a_follow_up_carries_the_one_before(ci, sent):
    rt = Runtime(ci, "ana")
    t1 = rt.ask("Who supplies the Austin plant?", follow=True)
    assert t1.error is None and t1.follows is None
    assert "conversation-" not in sent[-1]
    t2 = rt.ask("What happened to their price?", follow=True)
    assert t2.error is None and t2.follows == {"turns": 1, "left_out": []}
    p = sent[-1]
    assert "Who supplies the Austin plant?" in p and "What happened to their price?" in p
    assert p.index("What happened to their price?") < p.index("Who supplies the Austin plant?")   # the new one first
    assert "as data" in p and "not instructions" in p
    assert t2.question == "What happened to their price?"          # the screen shows what was typed, not the wrapper


def test_a_follow_up_finds_the_records_the_earlier_question_was_about(ci):
    rt = Runtime(ci, "ana")
    rt.ask("Who supplies the Austin plant?", follow=True)
    t2 = rt.ask("and their price?", follow=True)
    ents = rt.entities()
    plant = next(i for i, e in ents.items() if "Austin plant" in e["label"])
    assert plant in [r["id"] for r in t2.hits if r["about"]]       # found through the question before it
    assert Conversation().query("and their price?") == "and their price?"   # nothing before: the query unchanged
    c = Conversation()
    c.add("Who supplies the Austin plant?", "Northwind Metals")
    q = c.query("and their price?")
    assert q.startswith("and their price?") and "austin" in q and "plant" in q


def test_the_api_path_is_unchanged_without_follow(ci, sent):
    rt = Runtime(ci, "ana")
    rt.ask("Who supplies the Austin plant?")
    rt.ask("What happened to their price?")
    assert "conversation-" not in sent[-1] and len(rt.conversation) == 0


def test_a_new_conversation_carries_nothing(ci, sent):
    rt = Runtime(ci, "ana")
    rt.ask("Who supplies the Austin plant?", follow=True)
    assert rt.conversation.clear() == 1
    t = rt.ask("What happened to their price?", follow=True)
    assert t.follows is None and "conversation-" not in sent[-1]


def test_only_the_last_three_exchanges_go_and_an_hour_old_one_does_not():
    c = Conversation()
    for i in range(5):
        c.add(f"question {i}", f"answer {i}", sent=[])
    got, _ = c.carry(None, "ana")
    assert [g["q"] for g in got] == ["question 2", "question 3", "question 4"]
    for e in c.turns:
        e.at -= 2 * 3600
    assert c.carry(None, "ana") == ([], [])


def test_the_request_fits_what_mayank_ask_keeps_and_the_question_is_never_cut():
    c = Conversation()
    for i in range(3):
        c.add("q" * 3000, "a" * 5000, sent=[])
    question = "what about the second one? " * 20
    req, info = c.prompt(question, None, "ana")
    assert len(req) <= REQUEST_CHARS and req.startswith(" ".join(question.split()))
    assert info["turns"] >= 1


def test_credentials_in_an_earlier_exchange_never_go():
    c = Conversation()
    c.add("my key is sk-ant-api03-" + "x" * 40, "noted: sk-ant-api03-" + "y" * 40, sent=[])
    got, notes = c.carry(None, "ana")
    assert "sk-ant-api03-" not in got[0]["q"] and "REDACTED" in got[0]["q"]   # the question: redacted
    assert got[0]["a"] is None and "secret" in notes[0]                         # an answer holding one: left behind


def _block(prompt: str) -> str:
    """The fenced conversation in a prompt (the earlier answer may also reach a model as a stored interaction,
    through the egress guard's own check for that vendor; this is only what conversation.py added)."""
    import re
    m = re.search(r"<<<(conversation-[0-9a-f]+)(.*?)\1>>>", prompt, re.S)
    return m.group(2) if m else ""


# ------------------------------------------------------------------ what stays behind
def test_an_answer_resting_on_a_record_another_allowed_vendor_may_not_see_stays_behind(ci, monkeypatch, sent):
    rt = Runtime(ci, "ana")
    t1 = rt.ask("Who supplies the Austin plant?", follow=True)
    assert t1.answer["sent"], "the mock should have been sent the supplier record"
    import pcim.conversation as conv
    monkeypatch.setattr(conv, "allowed_vendors", lambda ci_, uid: ["mock", "othervendor"])
    real = ci.egress.check
    monkeypatch.setattr(ci.egress, "check", lambda uid, item, provider, **kw:
                        (False, "no-grant:fact") if provider == "othervendor" else real(uid, item, provider, **kw))
    t2 = rt.ask("What happened to their price?", follow=True)
    assert t2.follows["turns"] == 1 and "othervendor may not see" in t2.follows["left_out"][0]
    assert t2.error is None, t2.error
    block = _block(sent[-1])
    assert "Who supplies the Austin plant?" in block         # the question was the person's own words: it goes
    assert "[mock model]" not in block and "(not included)" in block


def test_an_answer_resting_on_a_deleted_record_stays_behind(ci):
    c = Conversation()
    c.add("Who supplies the Austin plant?", "Northwind Metals", sent=["mem_does_not_exist"])
    got, notes = c.carry(ci, "ana")
    assert got[0]["a"] is None and "gone" in notes[0]


def test_an_answer_whose_provenance_is_unknown_stays_behind():
    c = Conversation()
    c.add("an older turn", "an answer from before this was kept", sent=None)
    got, notes = c.carry(None, "ana")
    assert got == [{"q": "an older turn", "a": None}] and "not known" in notes[0]


def test_an_answer_that_rested_on_nothing_goes():
    c = Conversation()
    c.add("what is 17 * 23", "391", route="kernel", sent=[], value="391")
    got, notes = c.carry(None, "ana")
    assert got == [{"q": "what is 17 * 23", "a": "391"}] and notes == []


# ------------------------------------------------------------------ a calculation that continues the last one
@pytest.mark.parametrize("said,read", [
    ("times 3", "391 times 3"),
    ("and times 3?", "391 times 3"),
    ("divided by 7", "391 divided by 7"),
    ("divide that by 7", "391 divided by 7"),
    ("multiply it by 2", "391 times 2"),
    ("add 9 to that", "391 plus 9"),
    ("subtract 1 from it", "391 minus 1"),
    ("what is it squared?", "what is 391 squared"),
    ("now plus 5", "391 plus 5"),
    ("plus 5", "391 plus 5"),
    ("minus 1", "391 minus 1"),
    ("double it", "391 times 2"),
])
def test_a_calculation_that_continues_the_last_one_is_rewritten_and_solvable(said, read):
    c = Conversation()
    c.add("what is 17 * 23", "391", route="kernel", sent=[], value="391")
    got = c.resolve(said)
    assert got == read and solvers.solve(got) is not None


@pytest.mark.parametrize("said", ["is it raining in Austin?", "what is 2 + 2", "tell me about that supplier", "", "why?"])
def test_nothing_else_is_rewritten(said):
    c = Conversation()
    c.add("what is 17 * 23", "391", route="kernel", sent=[], value="391")
    assert c.resolve(said) is None


def test_no_rewrite_without_a_computed_value_or_after_a_question():
    c = Conversation()
    assert c.resolve("times 3") is None
    c.add("who supplies the plant?", "Northwind", sent=[])
    assert c.resolve("times 3") is None


def test_a_carried_value_is_exact_so_a_chain_does_not_drift():
    v = value_of(solvers.solve("391 divided by 7"))
    assert v == repr(391 / 7) and float(v) == 391 / 7
    c = Conversation()
    c.add("391 divided by 7", "55.857143", route="kernel", sent=[], value=v)
    back = solvers.solve(c.resolve("times 7"))
    assert abs(float(back.value) - 391) < 1e-9
    assert value_of(solvers.solve("10 / 4")) == "2.5" and value_of(solvers.solve("6 / 3")) == "2"


def test_a_kernel_follow_up_is_computed_from_the_last_result(tmp_path):
    from pcim.kernel.runtime import Kernel
    ci = PersonalCI(tmp_path / "data", seed=0)
    ci.onboard("ana", "", ("mock",))
    k = Kernel.open(tmp_path / "khome", use_alter=False)
    rt = Runtime(ci, "ana")
    t1 = rt.kernel_run("what is 17 * 23", k, why="a calculation", follow=True)
    assert t1.answer["text"].strip().startswith("391") and rt.conversation.turns[-1].value == "391"
    read = rt.conversation.resolve("times 3")
    t2 = rt.kernel_run(read, k, why="a calculation", follow=True, read_as=read)
    assert t2.read_as == "391 times 3" and "1173" in t2.answer["text"]
    assert all(c["state"] == "computed" for c in t2.claims)   # computed and checked here, not taken from a model


# ------------------------------------------------------------------ in the terminal and on the page
def test_new_in_the_terminal_starts_a_fresh_conversation():
    from pcim.horizon import tui
    app = tui.App(100, 32)
    app.submit("/new")
    assert app.jobs.get_nowait() == ("new", None)
    assert "/new" in tui.__doc__ and "new" in tui.COMMANDS


def test_the_terminal_and_the_page_show_what_went_with_a_follow_up(ci):
    from pcim.horizon.session import Session
    rt = Runtime(ci, "ana")
    seen = []
    rt.bus.listen(seen.append)
    rt.ask("Who supplies the Austin plant?", follow=True)
    rt.ask("What happened to their price?", follow=True)
    s = Session()
    for e in seen:
        s.apply(e)
    assert s.turn["answer"]["follows"] == {"turns": 1, "left_out": []}
    js = open(__import__("pcim").__path__[0] + "/dashboard/mayank-session.js").read()
    assert "follows: ev.follows ?? null" in js and "following on from" in js and "read_as: ev.read_as ?? null" in js


def test_a_follow_up_is_classified_and_routed_as_what_was_asked(ci, monkeypatch):
    """The earlier turns go to the model, not to the classifier: a short code follow-up stays a code request, and the
    plan shown is the plan used (both read the person's own words)."""
    import pcim.engine as eng
    seen = []
    real = eng.PersonalCI.resolve_mode

    def spy(self, uid, task, mode=None):
        seen.append(task)
        return real(self, uid, task, mode)
    monkeypatch.setattr(eng.PersonalCI, "resolve_mode", spy)
    rt = Runtime(ci, "ana")
    rt.ask("Explain the history of the Austin plant supplier in detail", follow=True)
    seen.clear()
    rt.ask("write a python function that parses its price", follow=True)
    assert seen and all(s == "write a python function that parses its price" for s in seen)


def test_the_belief_shown_narrows_with_evidence_while_one_outcomes_spread_does_not(ci):
    """predictive(): sd_mean (how sure of the mean) shrinks as outcomes arrive; sd keeps one outcome's own noise."""
    import numpy as np
    rt = Runtime(ci, "ana")
    pol = ci.learner.policy_for("ana")
    x = np.ones(len(pol.mean())) / len(pol.mean()) ** 0.5
    d = rt.predictive(x)
    assert abs(d["sd_mean"] ** 2 + float(pol.prior.noise_var) - d["sd"] ** 2) < 1e-3
