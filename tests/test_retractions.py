"""Is a paper your notes rest on still standing? (pcim.retractions, mayank.retractions_*). Checked, with a stand-in for
Crossref (no network):
- DOIs are found as people write them (doi.org links, "doi:", capitals, trailing punctuation, a ")" that belongs to
  the DOI, a DOI broken across a PDF line) and checked in batches; only DOIs go out;
- the worst notice wins and a notice reported by both Retraction Watch and the publisher counts once;
- nothing happens until the check is on; a notice is alerted once, again only when it gets worse; the alert names
  the notes and PDFs citing the paper and the watched hypotheses resting on them; a check runs at most about once a
  day unless forced; Crossref unreachable is said, not hidden;
- the CLI and the API."""
import json
import urllib.parse

import pytest
from fastapi.testclient import TestClient

from pcim import alter, mayank
from pcim import retractions as R
from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.workspace import Workspace

RETRACTED = "10.1038/nature12968"
LANCET = "10.1016/s0140-6736(97)11096-0"
FINE = "10.1126/science.1219861"


def notice(kind, source, doi="10.9/notice", date=(2014, 7, 2)):
    return {"DOI": doi, "type": kind, "label": kind.title(), "source": source, "updated": {"date-parts": [list(date)]}}


class Crossref:
    """Answers like api.crossref.org/works?filter=doi:…,doi:… for the DOIs it knows; records what it was asked."""

    def __init__(self, known):
        self.known, self.urls = known, []

    def __call__(self, url):
        self.urls.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        asked = [f.split(":", 1)[1] for f in q["filter"].split(",")]
        items = [{"DOI": d, "title": [f"Paper {d}"], "updated-by": self.known[d]} for d in asked if d in self.known]
        return {"status": "ok", "message": {"items": items + [{"DOI": d, "title": ["ok"]} for d in asked if d not in self.known]}}


def test_dois_are_found_as_people_write_them():
    text = (f"see https://doi.org/10.1016/S0140-6736(97)11096-0. and doi:10.1038/NATURE12968, ({FINE}). "
            "A PDF line break: 10.1234/abc-\ndef42 and http://dx.doi.org/10.5555/x.y;")
    assert R.extract_dois(text) == {LANCET, RETRACTED, FINE, "10.1234/abcdef42", "10.5555/x.y"}
    assert R.extract_dois("no doi here, 10.12/short and 1.1038/x") == set()
    assert R.extract_dois("see 10.274-\n1/4740, 10.2307-\n/2259014 and 10.5555/22-\n59") == {
        "10.2741/4740", "10.2307/2259014", "10.5555/2259"}


def test_batches_worst_notice_wins_and_duplicates_count_once():
    cr = Crossref({RETRACTED: [notice("retraction", "retraction-watch", "10.1038/nature13598"),
                               notice("retraction", "publisher", "10.1038/nature13598")],
                   LANCET: [notice("correction", "retraction-watch", "10.1/c", (2004, 3, 6)),
                            notice("retraction", "retraction-watch", "10.1/r", (2010, 2, 6))],
                   FINE: [{"DOI": "10.1/v2", "type": "new_version", "source": "publisher"}]})
    dois = [RETRACTED, LANCET, FINE] + [f"10.4242/x{k}" for k in range(R.BATCH)]
    found = R.check(dois, get=cr)
    assert len(cr.urls) == 2                                       # 43 DOIs, 40 a request
    assert set(found) == {RETRACTED, LANCET}                       # a new version is not a reason to alert
    assert found[RETRACTED]["status"] == "retracted" and len(found[RETRACTED]["notices"]) == 1
    assert found[RETRACTED]["notices"][0]["sources"] == ["publisher", "retraction-watch"]
    assert [n["status"] for n in found[LANCET]["notices"]] == ["retracted", "corrected"]
    assert found[LANCET]["notices"][0]["date"] == "2010-02-06"
    assert all("filter=doi" in u for u in cr.urls)


@pytest.fixture
def notebook(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    (tmp_path / "home" / "token").write_text(token)
    ws = Workspace(ci)
    ci.remember("ana", f"STAP cells: acid stress reprograms somatic cells into stem cells (doi:{RETRACTED})", "fact")
    ci.remember("ana", f"Shade cools pavement by several degrees ({FINE})", "fact")
    for k in range(6):
        ci.remember("ana", f"Unrelated note {k} about field logistics and budgets", "fact")
    st = ci.store.load_policy_state("ana", "research_sources")
    blob = json.dumps({"abc": {"name": "review.pdf", "items": 3, "dois": [LANCET, FINE]}}).encode()
    if st:
        ci.store.overwrite_policy_state("ana", "research_sources", st[0], blob)
    else:
        ci.store.save_policy_state("ana", "research_sources", blob, note="test")
    ci.consent("ana", "user", "egress", provider="anthropic")

    class M:
        model = "m-1"

        def generate(self, prompt, max_tokens=None):
            from pcim.adapters.base import ModelResponse, Usage
            return ModelResponse(text=json.dumps({"assumptions": [{"text": "x"}]}), usage=Usage(1, 1), cost_usd=0.0,
                                 latency_ms=1.0, stop_reason="end", model="m-1", provider="mock")

    ci.set_adapter("anthropic", "m-1", M())
    w = mayank.watch_start(ci, "ana", "Acid stress reprograms somatic cells into stem cells", provider="anthropic",
                           model="m-1", ws=ws)
    return {"ci": ci, "ws": ws, "watch": w["id"], "token": token, "tmp": tmp_path}


def test_off_until_on_then_alert_once_and_again_only_when_worse(notebook):
    ci, ws = notebook["ci"], notebook["ws"]
    cr = Crossref({RETRACTED: [notice("expression_of_concern", "publisher")]})
    assert mayank.retractions_check(ci, "ana", ws=ws, get=cr) == {"on": False, "alerts": [], "checked": 0}
    assert cr.urls == []                                                   # nothing went out while off
    assert set(mayank.citations(ci, "ana", ws)) == {RETRACTED, FINE, LANCET}
    mayank.retractions_on(ci, "ana")
    r = mayank.retractions_check(ci, "ana", ws=ws, get=cr)
    assert r["checked"] == 3 and [a["doi"] for a in r["alerts"]] == [RETRACTED] and r["alerts"][0]["status"] == "concern"
    a = r["alerts"][0]
    assert any("STAP" in x.get("text", "") for x in a["cited_by"])
    assert [w["watch"] for w in a["watches"]] == [notebook["watch"]]        # the hypothesis rests on that note
    sent = " ".join(cr.urls)
    assert "STAP" not in sent and "Shade" not in sent                       # only DOIs go out
    assert mayank.retractions_check(ci, "ana", ws=ws, get=cr)["skipped"] == "checked recently"
    assert mayank.retractions_check(ci, "ana", ws=ws, get=cr, force=True)["alerts"] == []    # once
    cr.known[RETRACTED] = [notice("retraction", "retraction-watch")]
    cr.known[LANCET] = [notice("retraction", "retraction-watch")]
    r = mayank.retractions_check(ci, "ana", ws=ws, get=cr, force=True)
    assert sorted(a["doi"] for a in r["alerts"]) == [LANCET, RETRACTED]     # worse: alerted again; the PDF's too
    lancet = next(a for a in r["alerts"] if a["doi"] == LANCET)
    assert lancet["cited_by"] == [{"pdf": "review.pdf"}] and lancet["watches"] == []
    assert [p["doi"] for p in mayank.retractions(ci, "ana")["papers"]] == sorted([LANCET, RETRACTED])

    def down(url):
        raise OSError("unreachable")

    assert "could not be reached" in mayank.retractions_check(ci, "ana", ws=ws, get=down, force=True)["problem"]


def test_cli_and_api(notebook, monkeypatch, capsys):
    ci = notebook["ci"]
    cr = Crossref({RETRACTED: [notice("retraction", "retraction-watch", "10.1038/nature13598")]})
    monkeypatch.setattr(R, "_get", cr)
    monkeypatch.setattr(R.check, "__defaults__", (cr,))
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    assert alter.cmd_research(["retractions", "check"]) == 0
    assert "off: alter research retractions on" in capsys.readouterr().out
    assert alter.cmd_research(["retractions", "on"]) == 0
    assert "cite 3 paper(s)" in capsys.readouterr().out
    assert alter.cmd_research(["retractions", "check"]) == 0
    out = capsys.readouterr().out
    assert "RETRACTED: Paper 10.1038/nature12968" in out and "rests on it" in out and "Retraction 2014-07-02" in out
    assert alter.cmd_research(["retractions"]) == 0
    assert "retracted 10.1038/nature12968" in " ".join(capsys.readouterr().out.split())
    c = TestClient(create_app(PersonalCI(notebook["tmp"] / "home", seed=0)))
    h = {"Authorization": "Bearer " + notebook["token"]}
    assert c.get("/v1/mayank/retractions", headers=h).json()["papers"][0]["doi"] == RETRACTED
    assert c.post("/v1/mayank/retractions", json={"on": "no"}, headers=h).status_code == 422
    assert c.post("/v1/mayank/retractions", json={"on": False}, headers=h).json() == {"on": False}


def test_the_regular_watch_check_runs_it_too(notebook):
    ci, ws = notebook["ci"], notebook["ws"]
    cr = Crossref({RETRACTED: [notice("retraction", "retraction-watch")]})
    assert mayank.watch_check(ci, "ana", ws=ws, retract_get=cr)["retractions"]["on"] is False and cr.urls == []
    mayank.retractions_on(ci, "ana")
    r = mayank.watch_check(ci, "ana", ws=ws, retract_get=cr)
    assert [a["doi"] for a in r["retractions"]["alerts"]] == [RETRACTED]
    assert mayank.watch_check(ci, "ana", ws=ws, retract_get=cr)["retractions"]["skipped"] == "checked recently"
