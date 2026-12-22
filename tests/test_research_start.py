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
    answers = iter([str(home["notes"]), "y", "Street trees cool blocks"])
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
