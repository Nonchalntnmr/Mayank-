"""Saved context: a second run on the same folder reports what changed; only verified facts are saved."""
import json

from invest_support import Q, folder
from pcim.invest import context, run as R


def test_second_run_reports_unchanged_then_exactly_the_edited_file(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    d = folder(tmp_path)
    first = R.run_memo(d, Q, yes=True)
    assert first["diff"] == {"first_run": True}
    second = R.run_memo(d, Q, yes=True)
    assert second["diff"]["files_changed"] == [] and second["diff"]["facts_changed"] == []
    f = d / "bmd_q3_filing_excerpt.md"
    f.write_text(f.read_text().replace("Total debt: 60.0", "Total debt: 70.0"))
    third = R.run_memo(d, Q, yes=True)
    assert third["diff"]["files_changed"] == ["bmd_q3_filing_excerpt.md"]
    assert third["diff"]["facts_changed"] == ["Brightmere Dynamics|debt|Q3 FY2031|bmd_q3_filing_excerpt.md:19"]


def test_saved_snapshot_holds_facts_with_provenance_and_no_claims(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    d = folder(tmp_path)
    R.run_memo(d, Q, yes=True)
    snap = json.loads(context.path_for(d).read_text())
    assert set(snap) == {"run", "slots", "files", "facts", "question"}
    assert all("|" in k and ":" in k.split("|")[-1] for k in snap["facts"])
    assert snap["slots"] == {}                                    # defaults are not saved as confirmed answers
    assert (context.path_for(d).stat().st_mode & 0o777) == 0o600


def test_nothing_is_saved_with_no_save(tmp_path, monkeypatch):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    R.run_memo(folder(tmp_path), Q, yes=True, save=False)
    assert not (tmp_path / "home").exists()
