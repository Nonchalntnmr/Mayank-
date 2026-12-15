"""`alter research test|watch --provider P --model M`: researchers without the claude CLI choose another model.

- the flags are taken out of the hypothesis's words, in either `--flag value` or `--flag=value` form;
- defaults: ALTER_RESEARCH_PROVIDER / ALTER_RESEARCH_MODEL, then claude-cli with Haiku;
- a provider that needs a model name says so in one line (exit 2), as does an unknown provider;
- the allow hint names the chosen provider, and a model that can't be reached is one line, not a traceback.
"""
from __future__ import annotations

import pytest

from pcim import alter, mayank
from pcim.adapters.base import ProviderError
from pcim.engine import PersonalCI


def world(tmp_path, monkeypatch):
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    for k in ("ALTER_RESEARCH_PROVIDER", "ALTER_RESEARCH_MODEL"):
        monkeypatch.delenv(k, raising=False)
    return ci


REP = {"considered": 3, "notes": 3, "calls": 1, "cost_usd": 0.0, "withheld": 0, "model": "m", "assumptions": [],
       "coverage": [], "items": []}


@pytest.mark.parametrize("argv, want", [
    (["sleep", "loss", "--provider", "local", "--model", "llama3.1"], ("sleep loss", "local", "llama3.1")),
    (["--provider=openai", "--model=gpt-5-mini", "sleep", "loss"], ("sleep loss", "openai", "gpt-5-mini")),
    (["sleep", "loss"], ("sleep loss", "claude-cli", "haiku")),
    (["x", "--provider", "anthropic"], ("x", "anthropic", "claude-haiku-5-5")),
])
def test_flags_choose_the_model(tmp_path, monkeypatch, argv, want):
    world(tmp_path, monkeypatch)
    seen = {}
    monkeypatch.setattr(mayank, "invalidate", lambda ci, uid, h, provider, model, ws=None:
                        seen.update(h=h, provider=provider, model=model) or REP)
    assert alter.cmd_research(["test", *argv]) == 0
    assert (seen["h"], seen["provider"], seen["model"]) == want


def test_environment_sets_the_defaults(tmp_path, monkeypatch):
    world(tmp_path, monkeypatch)
    monkeypatch.setenv("ALTER_RESEARCH_PROVIDER", "local")
    monkeypatch.setenv("ALTER_RESEARCH_MODEL", "qwen3")
    seen = {}
    monkeypatch.setattr(mayank, "watch_start", lambda ci, uid, h, provider, model, ws=None:
                        seen.update(provider=provider, model=model) or {"id": "w1", "provider": provider})
    assert alter.cmd_research(["watch", "a", "claim"]) == 0
    assert seen == {"provider": "local", "model": "qwen3"}


@pytest.mark.parametrize("argv, says", [
    (["test", "x", "--provider", "local"], "needs a model"),
    (["test", "x", "--provider", "nope"], "unknown provider"),
    (["test", "x", "--model"], "needs a value"),
    (["test", "--provider", "local", "--model", "m"], "say what to test"),
    (["watch", "--provider", "openai", "--model", "m"], "say what to watch"),
])
def test_bad_choices_are_one_line(tmp_path, monkeypatch, capsys, argv, says):
    world(tmp_path, monkeypatch)
    monkeypatch.setattr(mayank, "invalidate", lambda *a, **k: pytest.fail("should not run"))
    monkeypatch.setattr(mayank, "watch_start", lambda *a, **k: pytest.fail("should not run"))
    assert alter.cmd_research(argv) == 2
    err = capsys.readouterr().err.strip()
    assert says in err and "\n" not in err


def test_allow_hint_names_the_chosen_provider(tmp_path, monkeypatch, capsys):
    world(tmp_path, monkeypatch)
    monkeypatch.setattr(mayank, "invalidate", lambda *a, **k: {**REP, "considered": 0, "withheld": 4})
    assert alter.cmd_research(["test", "x", "--provider", "local", "--model", "m"]) == 3
    assert "alter research allow local" in capsys.readouterr().err


def test_an_unreachable_model_is_one_line(tmp_path, monkeypatch, capsys):
    world(tmp_path, monkeypatch)

    def boom(*a, **k):
        raise ProviderError("OPENAI_API_KEY is not set", kind="no_credentials")
    monkeypatch.setattr(mayank, "invalidate", boom)
    assert alter.cmd_research(["test", "x", "--provider", "openai", "--model", "m"]) == 2
    err = capsys.readouterr().err
    assert "could not be reached" in err and "OPENAI_API_KEY" in err and "Traceback" not in err


def test_a_real_local_run_reaches_the_adapter(tmp_path, monkeypatch, capsys):
    """End to end through mayank.invalidate: with the notes allowed to `local`, the provider and model given reach
    the adapter, and its refusal comes back as one line."""
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    asked = []

    class Fake:
        model = "llama3.1"

        def generate(self, prompt, max_tokens=None):
            asked.append(prompt.system)
            raise ProviderError("connection refused", kind="transport")
    ci.set_adapter("local", "llama3.1", Fake())
    (tmp_path / "n.md").write_text("Sleep-deprived subjects recalled fewer words than rested ones.\n")
    assert alter.cmd_research(["add", str(tmp_path / "n.md")]) == 0
    assert alter.cmd_research(["allow", "local"]) == 0
    rc = alter.cmd_research(["test", "sleep loss impairs memory", "--provider", "local", "--model", "llama3.1"])
    assert asked and rc == 2
    assert "connection refused" in capsys.readouterr().err
