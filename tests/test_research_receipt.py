"""pcim.receipt: a readable record of one research test. The model is a scripted double behind the real governed
path (consent, egress audit, mayank.invalidate), so the receipt is built from what actually happened. Checked:
- every threat quotes its note verbatim with the file it came from and that file's sha256 (kind "source"), and the
  model's reason, strength and type are labelled "model", assumptions "assumption";
- what left the computer comes from the egress audit entries written during the run (to whom, how many, withheld);
- an answering note is quoted too; coverage gaps are carried; e-mail addresses in quoted text are masked;
- the audit chain verifies and the run's own entry is found; ALTER's version is recorded;
- `alter research test … --receipt FILE` writes the page (or JSON), and --receipt with no file is one line, exit 2.
"""
from __future__ import annotations

import json

from pcim import alter, invalidate as INV, mayank, receipt as RC
from pcim.adapters.base import ModelResponse, Usage
from pcim.engine import PersonalCI
from pcim.types import Sensitivity, utcnow

NOTES = """Street trees cut noon air temperature by 2 C on the blocks we measured. Contact: lead@lab.example.org

The loggers on the treeless blocks sat on south-facing walls, in full sun.

We re-ran the comparison with shielded loggers on every block and the gap stayed at 1.8 C.

Wind speed was higher on the tree-lined streets during the August campaign.
"""


def ids_in(user):
    return [line.split("]")[0][1:] for line in user.split("<notes>\n")[1].split("\n</notes>")[0].splitlines()]


class Scripted:
    """A model adapter answering each stage of pcim.invalidate from a script."""
    model = "scripted-1"

    def __init__(self, by_text):
        self.by_text, self.calls = by_text, 0

    def generate(self, prompt, max_tokens=None):
        self.calls += 1
        s, u = prompt.system, prompt.user
        if s == INV.DECOMPOSE_SYSTEM:
            out = {"assumptions": [{"id": "a1", "text": "The loggers read air temperature, not sunlit walls"},
                                   {"id": "a2", "text": "Shade, not wind, does the cooling"}]}
        elif s == INV.SCREEN_SYSTEM:
            out = {"keep": ids_in(u)}
        elif s == INV.JUDGE_SYSTEM:
            vs = []
            for i in ids_in(u):
                t = self.by_text[i]
                if "south-facing" in t:
                    vs.append({"note": i, "verdict": "invalidates", "target": "a1", "type": "measurement problem",
                               "strength": "strong", "why": "sunlit loggers read hot"})
                elif "Wind" in t:
                    vs.append({"note": i, "verdict": "invalidates", "target": "a2", "type": "confound",
                               "strength": "moderate", "why": "wind could do the cooling"})
                else:
                    vs.append({"note": i, "verdict": "neutral"})
            out = {"verdicts": vs}
        elif s == INV.TOGETHER_SYSTEM:
            out = {"invalidators": []}
        elif s == INV.VERIFY_SYSTEM:
            cands = u.rsplit("Candidates: ", 1)[1].split(", ")
            shielded = next(i for i, t in self.by_text.items() if "shielded" in t)
            out = {"items": [{"note": c, "keep": True, "strength": "strong" if "south" in self.by_text[c] else "moderate",
                              "answered_by": shielded if "south" in self.by_text[c] else None,
                              "why": "re-run with shields" if "south" in self.by_text[c] else "unanswered"}
                             for c in cands]}
        elif s == INV.COVERAGE_SYSTEM:
            blocks = u.split("Assumption ")[1:]
            out = {"coverage": [{"assumption": b.split(":")[0], "grade": "checked" if k == 0 else "no",
                                 "evidence": ids_in(b)[:1] if k == 0 else [],
                                 "gap": "" if k == 0 else "no wind measurement on both street types"}
                                for k, b in enumerate(blocks)]}
        else:
            raise AssertionError(s[:60])
        return ModelResponse(json.dumps(out), Usage(10, 10), 0.001, 1.0, "end", self.model, "mock")


def world(tmp_path, monkeypatch=None):
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    (tmp_path / "trees.md").write_text(NOTES)
    alter.research_add(ci, "ana", [str(tmp_path / "trees.md")])
    ci.consent("ana", "notes", "egress", provider="mock", max_sensitivity=Sensitivity.PERSONAL)
    by_text = {i.id: i.content for i in ci.memory.current("ana", utcnow()) if i.source == "notes"}
    ci.set_adapter("mock", "scripted-1", Scripted(by_text))
    if monkeypatch is not None:
        monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    return ci


def test_the_receipt_labels_quotes_judgments_and_what_left(tmp_path):
    ci = world(tmp_path)
    started = utcnow().isoformat()
    rep = mayank.invalidate(ci, "ana", "Street trees cool city blocks by 2 C at noon", provider="mock", model="scripted-1")
    r = RC.build(ci, "ana", rep, started=started)
    assert r["format"] == RC.FORMAT and r["run"]["model"] == "scripted-1" and r["run"]["alter_version"]
    assert [a["kind"] for a in r["assumptions"]] == ["assumption", "assumption"]
    (f,) = r["files"]
    assert f["file"] == "trees.md" and len(f["sha256"]) == 64 and f["cited"]
    by_type = {t["model"]["type"]: t for t in r["threats"]}
    sun, wind = by_type["measurement problem"], by_type["confound"]
    assert sun["kind"] == "source" and "south-facing walls" in sun["passage"] and sun["file"] == "trees.md"
    assert sun["file_sha256"] == f["sha256"] and sun["model"]["kind"] == "model" and sun["model"]["strength"] == "strong"
    assert not sun["live"] and "shielded loggers" in sun["answered"]["by"]["passage"]
    assert wind["live"] and wind["model"]["against"] == "a2"
    gap = {c["assumption"]: c for c in r["coverage"]}["a2"]
    assert gap["grade"] == "no" and "wind" in gap["gap"]
    (e,) = r["left_the_computer"]
    assert e["to"] == "mock" and e["records_sent"] == 4 and e["records_withheld"] == 0
    assert r["audit"]["chain_verified"] and r["audit"]["run_entry"]
    page = RC.markdown(r)
    assert "[source]" in page and "[model]" in page and "## What left this computer" in page
    assert "lead@lab.example.org" not in page and "lead@lab.example.org" not in json.dumps(r)
    assert "south-facing walls" in page and "no wind measurement" in page
    # the short view: one argument per group, the live one shown, its lead quoted; the full list still follows
    (arg,) = r["arguments"]
    assert arg["shown"] and arg["against"] == "a2" and arg["lead"]["file"] == "trees.md" and arg["kind"] == "model"
    assert "## What could break it, in short (1 of 1 arguments from 1 standing threats" in page
    assert page.index("in short") < page.index("## What could break it (")


def test_notes_without_consent_are_withheld_and_say_so(tmp_path):
    ci = world(tmp_path)
    for g in ci.ledger.grants("ana"):
        if g.source == "notes" and g.purpose == "egress":
            ci.ledger.revoke("ana", g.id)
    started = utcnow().isoformat()
    rep = mayank.invalidate(ci, "ana", "Street trees cool city blocks", provider="mock", model="scripted-1")
    r = RC.build(ci, "ana", rep, started=started)
    assert r["run"]["withheld"] >= 4 and r["threats"] == []
    assert all(e["records_sent"] == 0 or e["records_withheld"] >= 4 for e in r["left_the_computer"])


def test_the_cli_writes_the_receipt(tmp_path, monkeypatch, capsys):
    world(tmp_path, monkeypatch)
    monkeypatch.setattr(alter, "PROVIDERS", alter.PROVIDERS + ("mock",))   # the scripted double, for this test only
    out = tmp_path / "run.md"
    rc = alter.cmd_research(["test", "Street trees cool city blocks by 2 C at noon", "--provider", "mock",
                             "--model", "scripted-1", "--receipt", str(out)])
    assert rc == 0 and out.exists() and "# Research receipt" in out.read_text()
    js = tmp_path / "run.json"
    assert alter.cmd_research(["test", "trees cool blocks", "--receipt=" + str(js), "--provider", "mock",
                               "--model", "scripted-1"]) == 0
    assert json.loads(js.read_text())["format"] == RC.FORMAT
    assert alter.cmd_research(["test", "x", "--receipt"]) == 2
    assert "--receipt needs a file" in capsys.readouterr().err
