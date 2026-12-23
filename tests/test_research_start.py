"""`alter research start`: from notes to a watched hypothesis in one command. Checked:
- with paths, --hypothesis and --yes it adds the notes, records the consent, tests, starts a watch, says what next;
- consent is never assumed: without --yes or a typed yes nothing is sent (no model call) and no watch starts;
- on a terminal it asks for the notes, the consent and the hypothesis; a "no" stops before any call;
- without a hypothesis off a terminal it says how to give one."""
import json

import pytest

from pcim import alter, mayank
from pcim.engine import PersonalCI

FLAGS = ["--provider", "anthropic", "--model", "m-1"]


class Model:
    model = "m-1"

    def __init__(self):
        self.calls = 0

    def generate(self, prompt, max_tokens=None):
        from pcim import invalidate as INV
        from pcim import watch as W
        from pcim.adapters.base import ModelResponse, Usage
        self.calls += 1
        text = {INV.DECOMPOSE_SYSTEM: {"assumptions": [{"id": "a1", "text": "the loggers read true"}]},
                INV.JUDGE_SYSTEM: {"verdicts": []}, INV.TOGETHER_SYSTEM: {"invalidators": []},
                INV.VERIFY_SYSTEM: {"items": []}, INV.COVERAGE_SYSTEM: {"coverage": []},
                W.START_SYSTEM: {"assumptions": [{"text": "the loggers read true"}]}}.get(prompt.system, {})
        if prompt.system == INV.JUDGE_SYSTEM:      # every note judged, none a threat
            ids = [ln.split("]")[0][1:] for ln in prompt.user.split("<notes>\n")[1].split("\n</notes>")[0].splitlines()]
            text = {"verdicts": [{"note": i, "verdict": "neutral"} for i in ids]}
        return ModelResponse(text=json.dumps(text), usage=Usage(1, 1), cost_usd=0.001, latency_ms=1.0,
                             stop_reason="end", model="m-1", provider="mock")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    ci.consent("ana", "user", "egress", provider="anthropic")
    model = Model()
    ci.set_adapter("anthropic", "m-1", model)
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "methods.md").write_text("Loggers were calibrated in June.\n\nThe canopy survey was flown at noon.\n")
    return {"ci": ci, "model": model, "notes": notes}


def test_one_command_adds_allows_tests_and_watches(home, capsys):
    assert alter.cmd_research(["start", str(home["notes"]), "--hypothesis", "Street trees cool blocks", "--yes",
                               *FLAGS]) == 0
    out = capsys.readouterr().out
    assert "Added 1 file(s)" in out and "Allowed (consent" in out and "Watching it (wat" in out
    assert "alter research decide" in out and "alter research check" in out
    w = mayank.watches(home["ci"], "ana")["watches"]
    assert len(w) == 1 and w[0]["hypothesis"] == "Street trees cool blocks" and home["model"].calls > 0


def test_consent_is_never_assumed(home, capsys):
    assert alter.cmd_research(["start", str(home["notes"]), "--hypothesis", "H", *FLAGS]) == 3
    assert "Not allowed, so nothing was sent" in capsys.readouterr().err
    assert home["model"].calls == 0 and mayank.watches(home["ci"], "ana")["watches"] == []


def test_on_a_terminal_it_asks(home, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    answers = iter([str(home["notes"]), "y", "Street trees cool blocks", "", "",   # how sure, the threat: skipped
                    ""])   # Enter: the assumptions hold
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert alter.cmd_research(["start", *FLAGS]) == 0
    assert mayank.watches(home["ci"], "ana")["watches"][0]["hypothesis"] == "Street trees cool blocks"


def test_a_no_on_the_terminal_stops_before_any_call(home, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    answers = iter([str(home["notes"]), "n"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert alter.cmd_research(["start", *FLAGS]) == 3
    assert home["model"].calls == 0 and mayank.watches(home["ci"], "ana")["watches"] == []


def test_without_a_hypothesis_off_a_terminal_it_says_how(home, capsys):
    assert alter.cmd_research(["start", str(home["notes"]), "--yes", *FLAGS]) == 2
    assert "--hypothesis" in capsys.readouterr().err and home["model"].calls == 0


def test_disallow_takes_the_consent_back_and_stop_ends_a_watch(home, capsys):
    assert alter.cmd_research(["start", str(home["notes"]), "--hypothesis", "H", "--yes", *FLAGS]) == 0
    out = capsys.readouterr().out
    assert "alter research disallow anthropic" in out and "{provider}" not in out
    assert alter._notes_may_go(home["ci"], "ana", "anthropic")
    assert alter.cmd_research(["disallow", "anthropic"]) == 0
    assert "1 consent(s) taken back" in capsys.readouterr().out and not alter._notes_may_go(home["ci"], "ana", "anthropic")
    assert alter.cmd_research(["disallow", "nobody"]) == 2
    wid = mayank.watches(home["ci"], "ana")["watches"][0]["id"]
    capsys.readouterr()
    assert alter.cmd_research(["stop", wid]) == 0 and "Stopped watching" in capsys.readouterr().out
    assert mayank.watches(home["ci"], "ana")["watches"][0]["stopped"] is True
    assert alter.cmd_research(["stop", "wat_none"]) == 2


def test_notes_marked_private_are_never_read_however_they_are_added(home, capsys):
    v = home["notes"]
    (v / "diary.md").write_text("---\nprivate: true\n---\nMy bank PIN and my worries about the grant.\n")
    (v / "tagged.md").write_text("---\ntags:\n  - private\n---\nReviewer gossip.\n")
    (v / "plan.md").write_text("# Plan\nMeasure at noon.\n\n## Reviews #private\nWhat referee 2 said about me.\n\n"
                               "## Methods\nLoggers on every block.\n")
    assert alter.cmd_research(["start", str(v), "--hypothesis", "H", "--yes", *FLAGS]) == 0
    assert "Never read: 2 note(s) marked private and 1 #private section(s)." in capsys.readouterr().out
    import datetime as dt
    texts = " ".join(i.content for i in home["ci"].memory.current("ana", dt.datetime.now(dt.timezone.utc)))
    assert "PIN" not in texts and "gossip" not in texts and "referee 2" not in texts
    assert "Measure at noon" in texts and "Loggers on every block" in texts


def test_consent_given_for_claude_cli_is_seen_as_given(home, capsys):
    """claude-cli's consent is kept under its vendor (anthropic); asked by the provider's name it was never found."""
    assert not alter._notes_may_go(home["ci"], "ana", "claude-cli")
    assert alter.cmd_research(["allow", "claude-cli"]) == 0
    assert alter._notes_may_go(home["ci"], "ana", "claude-cli")
    capsys.readouterr()
    assert alter.cmd_research(["add", str(home["notes"])]) in (0, 1)
    assert "alter research allow claude-cli" not in capsys.readouterr().out          # no stale hint


def test_the_report_says_what_could_break_it_first_and_quotes_notes_on_one_line(home, capsys):
    assert alter._quote("# Sleep log\nThe evening group\n\n## slept less", 200) == "Sleep log The evening group slept less"
    assert alter._quote("x" * 300, 10) == "x" * 9 + "…"
    rep = {"considered": 3, "notes": 3, "model": "m", "calls": 4, "cost_usd": 0.0, "withheld": 0, "groups": None,
           "assumptions": [{"id": "a1", "text": "the loggers read true"}], "coverage": [],
           "items": [{"note": "n1", "live": True, "strength": "strong", "type": "confound", "target": "hypothesis",
                      "text": "# Sleep log\nThe evening group slept less", "why": "sleep", "answered": None}]}
    assert alter._print_test(rep, "claude-cli") == 0
    out = capsys.readouterr().out
    assert out.index("could break it") < out.index("It rests on 1 assumption(s)")
    assert "another explanation: Sleep log The evening group slept less" in out
