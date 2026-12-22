"""pcim.invalidate: everything that could invalidate a hypothesis, from the person's notes. The model is a scripted
double; the embedder is the hashing one. Checked:
- the assumptions come out of a reply wrapped in prose or a code fence, ten at most;
- a small pile is judged whole, in batches and all together, and every prompt fences the notes as data;
- a large pile is screened by the model in chunks, and what it keeps (or the embedder finds) is judged;
- a candidate either lens names is verified, never dropped: kept, kept as doubted (slight), or answered by a real note;
- ids a model invents are dropped; live threats come first by strength, then minor, then answered;
- the cost and the number of calls add up."""
import json

from pcim import invalidate as INV
from pcim.embed import HashingEmbedder

EMB = HashingEmbedder(512).embed


def notes(n, extra=()):
    base = [{"id": f"n{k:03d}", "text": f"background observation number {k} about pollen counts", "source": "notebook"}
            for k in range(1, n + 1)]
    return base + list(extra)


def ids_in(user):
    return [line.split("]")[0][1:] for line in user.split("<notes>\n")[1].split("\n</notes>")[0].splitlines()]


class Model:
    """Answers each stage from a script, and keeps every prompt it was given."""

    def __init__(self, judge=None, together=(), verify=None, keep=None, assumptions=None):
        self.judge, self.joint, self.check, self.keep, self.prompts = judge or {}, list(together), verify or {}, keep, []
        self.assumptions = assumptions or ["The thermometers read true above 35 C", "Shade, not wind, does the cooling"]

    def __call__(self, system, user):
        self.prompts.append((system, user))
        if system == INV.DECOMPOSE_SYSTEM:
            body = json.dumps({"assumptions": [{"id": f"x{k}", "text": t} for k, t in enumerate(self.assumptions)]})
            return f"Sure, here they are:\n```json\n{body}\n```", 0.001
        if system == INV.SCREEN_SYSTEM:
            return json.dumps({"keep": [i for i in ids_in(user) if self.keep and i in self.keep] + ["zzz"]}), 0.0005
        if system == INV.JUDGE_SYSTEM:
            out = [dict(self.judge.get(i, {"verdict": "neutral"}), note=i) for i in ids_in(user)]
            out.append({"note": "n999-invented", "verdict": "invalidates"})
            return json.dumps({"verdicts": out}), 0.002
        if system == INV.TOGETHER_SYSTEM:
            return json.dumps({"invalidators": [{"note": i, "type": "confound", "why": "joint"} for i in self.joint]}), 0.004
        if system == INV.VERIFY_SYSTEM:
            cands = user.rsplit("Candidates: ", 1)[1].split(", ")
            items = [dict({"keep": True, "answered_by": None}, **self.check.get(c, {}), note=c) for c in cands]
            return json.dumps({"items": items}), 0.003
        if system == INV.COVERAGE_SYSTEM:
            # the first assumption is checked by the first note shown for it; the others by none
            blocks = user.split("Assumption ")[1:]
            rows = [{"assumption": b.split(":")[0], "evidence": ids_in(b)[:1] if k == 0 else []} for k, b in enumerate(blocks)]
            return json.dumps({"coverage": rows}), 0.0005
        raise AssertionError(system)


def test_assumptions_are_read_from_a_wrapped_reply_ten_at_most():
    m = Model(assumptions=[f"assumption {k}" for k in range(14)])
    got, cost = INV.decompose(m, "Street trees cool streets")
    assert [a["id"] for a in got] == [f"a{k}" for k in range(1, 11)] and cost == 0.001


def test_a_small_pile_is_judged_whole_and_together_then_verified_and_ranked():
    judge = {"n003": {"verdict": "invalidates", "target": "a1", "type": "indirect via assumption", "strength": "strong"},
             "n010": {"verdict": "invalidates", "target": "hypothesis", "type": "counterexample", "strength": "slight"},
             "n020": {"verdict": "invalidates", "target": "hypothesis", "type": "direct contradiction", "strength": "strong"},
             "n025": {"verdict": "invalidates", "target": "hypothesis", "type": "other", "strength": "moderate"}}
    verify = {"n020": {"answered_by": "n021"}, "n010": {"strength": "slight"}, "n025": {"keep": False},
              "n014": {"strength": "moderate"}}
    m = Model(judge=judge, together=["n014", "n003"], verify=verify)
    rep = INV.run("Street trees cool streets by 3 C", notes(30), m, EMB, workers=1)
    asked = [s for s, _ in m.prompts]
    assert asked.count(INV.JUDGE_SYSTEM) == 3 and asked.count(INV.TOGETHER_SYSTEM) == 1 and INV.SCREEN_SYSTEM not in asked
    assert all(INV.FENCE in u for s, u in m.prompts if s != INV.DECOMPOSE_SYSTEM)
    assert rep["considered"] == 30 and rep["calls"] == 1 + 3 + 1 + 1 + 1     # + the coverage pass
    # strong, moderate, then slight (n010, and n025 the reviewer doubted: kept, never dropped), then answered
    assert [it["note"] for it in rep["items"]] == ["n003", "n014", "n010", "n025", "n020"]
    assert [it["live"] for it in rep["items"]] == [True, True, True, True, False] and len(rep["set_aside"]) == 1
    assert rep["items"][3]["doubted"] is not None
    assert rep["items"][0]["assumption"] == "The thermometers read true above 35 C"
    assert rep["items"][4]["answered"]["by"] == "n021" and rep["items"][1]["type"] == "confound"
    assert "n999-invented" not in json.dumps(rep["items"])
    assert abs(rep["cost_usd"] - (0.001 + 3 * 0.002 + 0.004 + 0.003 + 0.0005)) < 1e-9   # + coverage


def test_a_large_pile_is_screened_and_what_is_kept_is_judged():
    sensor = {"id": "s001", "text": "Uncalibrated thermometers drift above 35 C", "source": "methods"}
    m = Model(judge={"s001": {"verdict": "invalidates", "target": "a1", "type": "measurement problem", "strength": "strong"}},
              keep={"s001", "n150"})
    rep = INV.run("Street trees cool streets", notes(300, [sensor]), m, EMB, workers=2, read_whole_below=120, k=3)
    assert [s for s, _ in m.prompts].count(INV.SCREEN_SYSTEM) == 8           # 301 notes, 40 a chunk
    assert rep["considered"] < 301 and rep["notes"] == 301
    assert [it["note"] for it in rep["items"]] == ["s001"]


def test_nothing_flagged_means_no_verify_call():
    m = Model()
    rep = INV.run("Street trees cool streets", notes(5), m, EMB, workers=1)
    assert rep["items"] == [] and not any(s == INV.VERIFY_SYSTEM for s, _ in m.prompts)


def test_coverage_names_what_no_note_checks_and_an_unreadable_reply_is_unknown():
    notes = [{"id": f"n{k:03d}", "text": t, "source": "notes"} for k, t in enumerate(
        ["Loggers were shielded and calibrated against a reference thermometer at 40 C",
         "Wind speed was logged at every site", "We plan to check soil moisture later"])]
    m = Model()
    a = [{"id": "a1", "text": "The thermometers read true above 35 C"}, {"id": "a2", "text": "Soil moisture does not drive it"}]
    cov, cost = INV.coverage(m, lambda xs: [[float(len(x) % 7), 1.0, float(k)] for k, x in enumerate(xs)], "h", a, notes)
    assert [c["checked"] for c in cov] == [True, False] and cov[0]["evidence"] and cov[1]["evidence"] == []
    assert [c["grade"] for c in cov] == ["checked", "no"]
    claims = lambda system, user: (json.dumps({"coverage": [{"assumption": "a1", "grade": "checked", "evidence": []},   # noqa: E731
                                                            {"assumption": "a2", "grade": "partly", "evidence": ["n002"], "gap": "g"}]}), 0.0)
    cov, _ = INV.coverage(claims, lambda xs: [[1.0] for _ in xs], "h", a, notes)
    assert [c["grade"] for c in cov] == ["no", "partly"] and cov[1]["gap"] == "g"    # a grade with no note is not a check
    rep = INV.run("Street trees cool streets", notes, m, lambda xs: [[1.0, float(len(x))] for x in xs])
    assert rep["uncovered"] == [c["assumption"] for c in rep["coverage"] if c["checked"] is False] and rep["uncovered"]
    garbage = lambda system, user: ("I cannot help with that", 0.0)          # noqa: E731
    assert INV.coverage(garbage, lambda xs: [[1.0] for _ in xs], "h", a, notes) == (None, 0.0)
    partial = lambda system, user: (json.dumps({"coverage": [{"assumption": "a1", "evidence": ["n000"]}]}), 0.0)  # noqa: E731
    cov, _ = INV.coverage(partial, lambda xs: [[1.0] for _ in xs], "h", a, notes)
    assert [c["checked"] for c in cov] == [True, None]        # a2 not answered: unknown, not a blind spot


def test_new_threat_types_are_offered_and_an_addressed_threat_stays_live_after_open_ones():
    for t in ("reverse causation", "selection", "identification", "rival interpretation"):
        assert t in INV.TYPES and t in INV.JUDGE_SYSTEM and t in INV.TOGETHER_SYSTEM
    assert "survivorship" in INV.JUDGE_SYSTEM and "addressed_by" in INV.VERIFY_SYSTEM
    judge = {"n003": {"verdict": "invalidates", "type": "rival interpretation", "strength": "strong"},
             "n004": {"verdict": "invalidates", "type": "reverse causation", "strength": "strong"},
             "n005": {"verdict": "invalidates", "type": "selection", "strength": "moderate"},
             "n006": {"verdict": "invalidates", "type": "identification", "strength": "moderate"}}
    verify = {"n003": {"addressed_by": "n010", "why": "the notes argue for the cooling reading"},
              "n005": {"answered_by": "n011", "addressed_by": "n012"},      # answered wins: not also addressed
              "n006": {"addressed_by": "n006"}}                             # a note cannot address itself
    rep = INV.run("Street trees cool streets", notes(20), Model(judge=judge, verify=verify), EMB, workers=1)
    got = {it["note"]: it for it in rep["items"]}
    assert got["n003"]["live"] and got["n003"]["addressed"]["by"] == "n010" and got["n003"]["type"] == "rival interpretation"
    assert "number 10" in got["n003"]["addressed"]["text"]
    assert got["n005"]["answered"]["by"] == "n011" and got["n005"]["addressed"] is None and not got["n005"]["live"]
    assert got["n006"]["addressed"] is None and got["n004"]["type"] == "reverse causation"
    # strong open, strong addressed, moderate, then answered
    assert [it["note"] for it in rep["items"]] == ["n004", "n003", "n006", "n005"]


class Unreadable(Model):
    """Model, but a reply cannot be read whenever `when(system, user)` says so (the call is still paid for)."""

    def __init__(self, when, reply="Sorry, I can't help with that.", **kw):
        super().__init__(**kw)
        self.when, self.reply = when, reply

    def __call__(self, system, user):
        if self.when(system, user):
            self.prompts.append((system, user))
            return self.reply, 0.001
        return super().__call__(system, user)


STRONG = {"verdict": "invalidates", "target": "hypothesis", "type": "counterexample", "strength": "strong"}


def test_a_note_the_judge_leaves_out_is_judged_once_more():
    class LeavesOut(Model):
        left_out = False

        def __call__(self, system, user):
            if system == INV.JUDGE_SYSTEM and "[n007]" in user and not self.left_out:
                self.left_out = True
                self.prompts.append((system, user))
                rows = [{"note": i, "verdict": "neutral"} for i in ids_in(user) if i != "n007"]
                rows.append({"note": "n003", "verdict": "maybe"})              # not a verdict: n003 is judged again
                return json.dumps({"verdicts": rows}), 0.002
            return super().__call__(system, user)
    m = LeavesOut(judge={"n007": STRONG})
    rep = INV.run("Street trees cool streets by 3 C", notes(30), m, EMB, workers=1)
    judged = [u for s, u in m.prompts if s == INV.JUDGE_SYSTEM]
    assert len(judged) == 3 + 1 and ids_in(judged[-1]) == ["n007"]        # n003 had a verdict too ("neutral")
    assert rep["unjudged"] == [] and [it["note"] for it in rep["items"]] == ["n007"] and rep["unread"] == []


def test_notes_still_not_judged_are_listed_and_never_taken_as_neutral():
    m = Unreadable(lambda s, u: s == INV.JUDGE_SYSTEM and "[n003]" in u, judge={"n020": STRONG})
    rep = INV.run("Street trees cool streets by 3 C", notes(30), m, EMB, workers=1)
    assert [s for s, _ in m.prompts].count(INV.JUDGE_SYSTEM) == 3 + 1     # the batch with n003, once more
    assert rep["unjudged"] == [f"n{k:03d}" for k in range(1, 13)] and [it["note"] for it in rep["items"]] == ["n020"]
    assert rep["calls"] == 1 + 3 + 1 + 1 + 1 + 1                          # + the second try, together, coverage, verify


def test_a_screening_reply_that_cannot_be_read_keeps_its_whole_chunk():
    m = Unreadable(lambda s, u: s == INV.SCREEN_SYSTEM and "[n001]" in u, keep={"n150"})
    rep = INV.run("Street trees cool streets", notes(300), m, EMB, workers=1, read_whole_below=120, k=3)
    assert rep["screened_whole"] == 1 and rep["considered"] >= 40          # the first 40 notes, all of them read
    shown = {i for s, u in m.prompts if s == INV.JUDGE_SYSTEM for i in ids_in(u)}
    assert {f"n{k:03d}" for k in range(1, 41)} <= shown and "n150" in shown


def test_a_together_or_reviewer_reply_that_cannot_be_read_decides_nothing():
    m = Unreadable(lambda s, u: s in (INV.TOGETHER_SYSTEM, INV.VERIFY_SYSTEM), judge={"n004": STRONG})
    rep = INV.run("Street trees cool streets by 3 C", notes(20), m, EMB, workers=1)
    assert rep["unread"] == ["together", "verify"] and rep["unverified"] == ["n004"]
    it = rep["items"][0]                                                   # shown as found: live, its own strength
    assert it["note"] == "n004" and it["live"] and it["strength"] == "strong" and rep["set_aside"] == []


def test_a_reviewer_keep_must_be_a_clear_yes_or_no():
    verify = {"n004": {"keep": "false"}, "n005": {"keep": "maybe"}, "n006": {"keep": None}}
    m = Model(judge={"n004": STRONG, "n005": STRONG, "n006": STRONG}, verify=verify)
    rep = INV.run("Street trees cool streets by 3 C", notes(20), m, EMB, workers=1)
    assert [x["note"] for x in rep["set_aside"]] == ["n004"]               # "false" is no (bool("false") was yes)
    assert rep["unverified"] == ["n005", "n006"] and rep["unread"] == []
    assert {it["note"]: it["strength"] for it in rep["items"]} == {"n004": "slight", "n005": "strong", "n006": "strong"}


def test_assumptions_that_cannot_be_read_are_said_to_be_so():
    m = Unreadable(lambda s, u: s == INV.DECOMPOSE_SYSTEM)
    rep = INV.run("Street trees cool streets by 3 C", notes(10), m, EMB, workers=1)
    assert rep["assumptions"] == [] and rep["unread"] == ["assumptions"]
    assert INV.decompose(m, "H") == ([], 0.001)                            # the public helper keeps its shape


def test_the_terminal_says_what_was_not_decided_and_no_all_clear_covers_it():
    from pcim import alter
    rep = {"unjudged": ["n001", "n002"], "unread": ["assumptions", "together"], "unverified": ["n009"],
           "screened_whole": 1}
    lines = alter._unknown_lines(rep)
    assert len(lines) == 5 and lines[0].startswith("Not judged: 2 note(s)") and "run the test again" in lines[0]
    assert alter._all_clear(rep) == "Nothing in the notes it could judge threatens it strongly."
    assert alter._unknown_lines({}) == [] and alter._all_clear({}) == "Nothing in your notes threatens it strongly."


def test_the_receipt_says_what_it_could_not_decide():
    from pcim import receipt as RC
    lines = RC._undecided({"unread": ["verify"], "unjudged": [{"note": "n1", "file": "notes.md", "paragraph": 4}],
                           "unverified": [{"note": "n2", "file": "a.md"}], "screened_whole": 0})
    assert lines[0] == "## What it could not decide [computed]" and "notes.md ¶4" in lines[2]
    assert any("Not double-checked" in x for x in lines) and RC._undecided({}) == []
