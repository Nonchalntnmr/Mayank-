"""The daily digest (mayank.digest, `alter research digest`, `alter research check --quiet/--json`). Checked, with a
stand-in model and a stand-in Crossref (no model call, no network):
- it counts the notes checked, lists new alerts, counts objections muted because a kept note answers them (with
  the answering note), lists new retraction notices and alerts not yet rated, and says it in one headline;
- it holds nothing from before the last digest (or `since`); a look with `since` does not move the last digest;
- `check --quiet` prints nothing and exits 3 when something is new, 0 when not; `--json` prints only when new;
- the JSON shape, the API route (a look does not reset it), and a bad --since."""
import json
import re

import pytest
from fastapi.testclient import TestClient
from test_retractions import Crossref, notice

from pcim import alter, mayank
from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.workspace import Workspace

ANSWER = "Pre-dawn readings match the shaded loggers, so the noon gap is not a sensor artefact"


class Model:
    """Every new note threatens; one that says 'objection' is answered by the kept note ANSWER."""
    model = "m-1"

    def generate(self, prompt, max_tokens=None):
        from pcim import watch as W
        from pcim.adapters.base import ModelResponse, Usage
        if prompt.system == W.START_SYSTEM:
            obj = {"assumptions": [{"text": "the loggers read true"}]}
        elif prompt.system == W.DETECT_SYSTEM:
            obj = {"threatens": True, "strength": "strong", "type": "measurement problem", "why": "w"}
        else:
            older = prompt.user.split("Older notes:")[1].split("The flagged note:")
            ans = next((m for m in re.findall(r"\[([^\]]+)\][^\n]*Pre-dawn", older[0])), None)
            obj = {"answered_by": ans if "objection" in older[1] else None, "why": "the pre-dawn check rules it out"}
        return ModelResponse(text=json.dumps(obj), usage=Usage(1, 1), cost_usd=0.0, latency_ms=1.0,
                             stop_reason="end", model="m-1", provider="mock")


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    (tmp_path / "home" / "token").write_text(token)
    ci.consent("ana", "user", "egress", provider="anthropic")
    ci.set_adapter("anthropic", "m-1", Model())
    ws = Workspace(ci)
    ci.remember("ana", ANSWER, "fact")
    w = mayank.watch_start(ci, "ana", "Street trees cool city blocks", provider="anthropic", model="m-1", ws=ws)
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    return {"ci": ci, "ws": ws, "w": w["id"], "token": token, "tmp": tmp_path}


def add_news(ci):
    ci.remember("ana", "Loggers in full sun were unshielded at noon (doi:10.1038/nature12968)", "fact")
    ci.remember("ana", "An objection: the noon gap could be sensor heating", "fact")


def test_digest_counts_alerts_muted_and_retractions_and_says_it_in_one_line(world):
    ci, ws = world["ci"], world["ws"]
    add_news(ci)
    mayank.retractions_on(ci, "ana")
    r = mayank.watch_check(ci, "ana", ws=ws, retract_get=Crossref({"10.1038/nature12968": [notice("retraction", "publisher")]}))
    assert len(r["alerts"]) == 1 and r["retractions"]["alerts"]
    d = mayank.digest(ci, "ana", ws=ws)
    assert d["checked_notes"] == 2 and d["checked_papers"] == 0 and d["unrated"] == 1 and d["new"]
    assert [a["text"][:7] for a in d["alerts"]] == ["Loggers"] and d["alerts"][0]["hypothesis"] == "Street trees cool city blocks"
    assert d["muted"]["count"] == 1 and d["muted"]["examples"][0]["answer"] == ANSWER
    assert [e["doi"] for e in d["retractions"]] == ["10.1038/nature12968"]
    assert d["headline"] == ("2 new notes checked · 1 could break your hypothesis · 1 objection muted (your notes answer "
                             "them) · 1 cited paper retracted")
    assert set(d) >= {"format", "since", "until", "watches", "alerts", "muted", "retractions", "unrated", "headline", "new"}
    again = mayank.digest(ci, "ana", ws=ws)                       # the first digest moved the last-digest time
    assert again["headline"] == "Nothing new" and not again["new"] and again["since"] == d["until"]
    old = mayank.digest(ci, "ana", ws=ws, since="2000-01-01")     # an explicit since looks back, and does not reset
    assert len(old["alerts"]) == 1 and mayank.digest(ci, "ana", ws=ws, mark=False)["since"] == again["until"]
    assert mayank.digest(ci, "ana", ws=ws, since="2999-01-01")["headline"] == "Nothing new"
    with pytest.raises(ValueError):
        mayank.digest(ci, "ana", ws=ws, since="last tuesday")


def test_check_quiet_and_json_exit_3_only_on_news(world, capsys):
    ci = world["ci"]
    assert alter.cmd_research(["check", "--quiet"]) == 0 and capsys.readouterr().out == ""
    add_news(ci)
    assert alter.cmd_research(["check", "--quiet"]) == 3 and capsys.readouterr().out == ""
    ci.remember("ana", "Another unshielded logger reading", "fact")
    assert alter.cmd_research(["check", "--json"]) == 3
    out = json.loads(capsys.readouterr().out)
    assert out["checked"] == 1 and len(out["alerts"]) == 1
    assert alter.cmd_research(["check", "--quiet", "--json"]) == 0 and capsys.readouterr().out == ""
    assert alter.cmd_research(["check", "--loud"]) == 2


def test_cli_digest_and_api(world, capsys):
    ci = world["ci"]
    add_news(ci)
    alter.cmd_research(["check", "--quiet"])
    c = TestClient(create_app(PersonalCI(world["tmp"] / "home", seed=0)))
    h = {"Authorization": "Bearer " + world["token"]}
    assert c.get("/v1/mayank/digest", headers=h).json()["muted"]["count"] == 1
    assert c.get("/v1/mayank/digest", headers=h).json()["muted"]["count"] == 1      # a look does not reset it
    assert c.get("/v1/mayank/digest?since=nonsense", headers=h).status_code == 422
    assert alter.cmd_research(["digest", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["alerts"][0]["strength"] == "strong"
    assert alter.cmd_research(["digest"]) == 0
    assert capsys.readouterr().out.startswith("Nothing new")
    assert alter.cmd_research(["digest", "--since", "2000-01-01"]) == 0
    out = capsys.readouterr().out
    assert "Muted:" in out and "your note answers it" in out and "not rated yet" in out
    assert alter.cmd_research(["digest", "--since", "nope"]) == 2
    assert alter.cmd_research(["digest", "--bogus"]) == 2
