"""The memo and receipt end to end, offline, with no model. Every sentence carries a tag; there is no recommendation; the
receipt carries every item the owner listed; the whole run is repeatable."""
import json
import re

from invest_support import Q, run
from pcim.invest import memo as M, run as R

TAGGED = re.compile(r"^- \*\*(computed|sourced|model-inference|unsupported)\*\* · ")


def written(tmp_path, monkeypatch, **kw):
    r = run(tmp_path, monkeypatch, out=tmp_path / "out", **kw)
    return r, tmp_path / "out"


def test_four_files_are_written(tmp_path, monkeypatch):
    _, out = written(tmp_path, monkeypatch)
    assert {p.name for p in out.iterdir()} == {"memo.md", "memo.json", "receipt.md", "receipt.json"}
    json.loads((out / "memo.json").read_text())
    json.loads((out / "receipt.json").read_text())


def test_every_claim_line_has_a_tag_and_the_counts_match(tmp_path, monkeypatch):
    r, out = written(tmp_path, monkeypatch)
    lines = [ln for ln in (out / "memo.md").read_text().splitlines() if ln.startswith("- **")]
    assert len(lines) == len(r["claims"]) and all(TAGGED.match(ln) for ln in lines)
    counts = {}
    for ln in lines:
        counts[TAGGED.match(ln).group(1)] = counts.get(TAGGED.match(ln).group(1), 0) + 1
    assert counts == r["tag_counts"] == json.loads((out / "receipt.json").read_text())["checks"]["claims_by_tag"]


def test_no_recommendation_language_outside_the_quoted_question(tmp_path, monkeypatch):
    _, out = written(tmp_path, monkeypatch)
    text = "\n".join(ln for ln in (out / "memo.md").read_text().splitlines() if not ln.startswith("> Question:"))
    assert not M.FORBID.search(text), M.FORBID.search(text)
    assert "not investment advice" in text and "## Decisions left for you" in text


def test_unsupported_claims_are_kept_out_of_the_body_and_listed_apart(tmp_path, monkeypatch):
    r, out = written(tmp_path, monkeypatch)
    text = (out / "memo.md").read_text()
    body, tail = text.split("## Not supported by your documents")
    body = body.split("## Summary")[1]
    assert "**unsupported**" not in body and tail.count("**unsupported**") == r["tag_counts"]["unsupported"] == 3
    assert "Orphan and unmapped" in tail


def test_the_run_is_repeatable_apart_from_timestamps(tmp_path, monkeypatch):
    a, oa = written(tmp_path, monkeypatch)
    b = run(tmp_path, monkeypatch, out=tmp_path / "out2")
    assert (oa / "memo.md").read_text() == (tmp_path / "out2" / "memo.md").read_text()
    assert a["id"] == b["id"]


def test_the_model_free_chain_has_no_model_stage(tmp_path, monkeypatch):
    r, _ = written(tmp_path, monkeypatch)
    assert all(s["deterministic"] and s["model_calls"] == 0 and s["cost_usd"] == 0 for s in r["stages"]) and r["cost_usd"] == 0.0


def test_two_companies_are_required(tmp_path, monkeypatch):
    import pytest
    (tmp_path / "solo").mkdir()
    (tmp_path / "solo" / "a.md").write_text("---\nentity: Solo Fictional\nperiod: Q1 FY2031\nunits: USD millions\nclass: filing\n---\nRevenue: 5.0\n")
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "h"))
    with pytest.raises(R.NotComparable):
        R.run_memo(tmp_path / "solo", Q, yes=True, save=False)
