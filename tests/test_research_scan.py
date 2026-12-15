"""`alter research scan PATH…`: a folder of PDFs and notes, and which of the papers they cite are retracted,
under an expression of concern or corrected, at once, with no setup, no consent and no model (only DOIs go to
Crossref). Checked with a stand-in for Crossref:
- a PDF citing a retracted paper and a note citing a corrected one are both found, worst first, with the files
  that cite them; a clean file finds nothing; a symbolic link is not followed; an unreadable file is counted;
- nothing is stored unless --keep; --json is the whole result; exit 3 only for retracted or concern;
- Crossref failing part way keeps what was checked and says so;
- usage errors exit 2, and the command needs no `alter setup` (it never opens ALTER's home)."""
import json
import os

import pytest

from pcim import alter, pdftext
from pcim import retractions as R

from test_research_pdf import make_pdf
from test_retractions import Crossref, LANCET, RETRACTED, notice

needs_reader = pytest.mark.skipif(not pdftext.available(), reason="pypdf (the pdf extra) is not installed")
CORRECTED = "10.1126/science.1219861"
CLEAN = "10.5555/clean.1"

BODY = [f"Sentence {k} about canopy cover and night-time cooling in dense blocks of the city." for k in range(25)]


def library(tmp_path):
    lib = tmp_path / "Zotero" / "storage"
    (lib / "AB12").mkdir(parents=True)
    (lib / "AB12" / "heat.pdf").write_bytes(make_pdf([BODY, ["References",
                                                             f"1. Lacour M. A retracted study. doi:{RETRACTED}",
                                                             f"2. Doe A. Fine. https://doi.org/{CLEAN}"]]))
    (lib / "notes.md").write_text(f"Key paper: https://doi.org/{CORRECTED} (corrected in 2020). Also {CLEAN}.\n")
    (lib / "clean.txt").write_text(f"Only a fine paper here: {CLEAN}\n")
    outside = tmp_path / "elsewhere.md"
    outside.write_text(f"Should never be read: {LANCET}\n")
    os.symlink(outside, lib / "linked.md")
    (lib / "locked.md").write_text(f"{LANCET}\n")
    os.chmod(lib / "locked.md", 0)
    return lib


def crossref():
    return Crossref({RETRACTED: [notice("retraction", "retraction-watch", "10.1038/nature13598")],
                     CORRECTED: [notice("correction", "publisher", "10.1126/science.abc", (2020, 5, 1))],
                     LANCET: [notice("retraction", "retraction-watch", "10.1016/s0140-6736(10)60175-4")]})


@needs_reader
@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a file with no permissions")
def test_a_library_scan_finds_the_retracted_and_the_corrected_worst_first(tmp_path):
    lib = library(tmp_path)
    cr = crossref()
    r = alter.research_scan([str(tmp_path / "Zotero")], get=cr)
    assert [(p["doi"], p["status"]) for p in r["papers"]] == [(RETRACTED, "retracted"), (CORRECTED, "corrected")]
    assert r["papers"][0]["files"] == ["storage/AB12/heat.pdf"]
    assert r["papers"][1]["files"] == ["storage/notes.md"]
    assert r["links"] == 1 and r["unreadable"] == {"could not be opened": 1}
    assert (r["files"], r["pdfs"], r["notes"], r["dois"], r["checked"]) == (3, 1, 2, 3, 3)
    assert r["complete"] and not r["problem"]
    asked = " ".join(cr.urls)
    assert LANCET.split("(")[0] not in asked          # neither the linked nor the locked file was read
    assert len(cr.urls) == 1 and lib.exists()


def test_cli_exit_codes_json_and_nothing_stored(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.md").write_text(f"see {CORRECTED}\n")
    monkeypatch.setattr(R, "_get", crossref())
    opened = []
    monkeypatch.setattr(alter.T, "_open", lambda: opened.append(1) or pytest.fail("scan must not open ALTER's home"))
    assert alter.cmd_research(["scan", str(tmp_path)]) == 0            # corrected only: not an alarm
    out = capsys.readouterr().out
    assert "1 corrected" in out and "a.md" in out and f"https://doi.org/{CORRECTED}" in out
    (tmp_path / "b.txt").write_text(f"and {RETRACTED}\n")
    assert alter.cmd_research(["scan", str(tmp_path), "--json"]) == 3
    j = json.loads(capsys.readouterr().out)
    assert [p["status"] for p in j["papers"]] == ["retracted", "corrected"] and j["files"] == 2
    assert not opened


def test_a_clean_folder_says_so(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.md").write_text(f"see {CLEAN}\n")
    monkeypatch.setattr(R, "_get", crossref())
    assert alter.cmd_research(["scan", str(tmp_path)]) == 0
    assert "None of the 1 checked is retracted" in capsys.readouterr().out


def test_crossref_failing_part_way_keeps_what_was_checked(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.md").write_text(" ".join([RETRACTED] + [f"10.4242/x{k}" for k in range(R.BATCH)]) + "\n")
    cr = crossref()

    def flaky(url):
        if cr.urls:
            raise OSError("down")
        return cr(url)
    r = alter.research_scan([str(tmp_path)], get=flaky)
    assert not r["complete"] and "Crossref could not be reached" in r["problem"]
    assert r["checked"] == R.BATCH and r["dois"] == R.BATCH + 1
    assert [p["doi"] for p in r["papers"]] == [RETRACTED]


def test_unreachable_before_anything_is_checked_exits_1(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.md").write_text(f"{RETRACTED}\n")

    def down(url):
        raise OSError("no network")
    monkeypatch.setattr(R, "_get", down)
    assert alter.cmd_research(["scan", str(tmp_path)]) == 1
    assert "Not finished" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["scan"], ["scan", "--json"], ["scan", "x", "--bogus"]])
def test_usage_errors_exit_2(tmp_path, capsys, argv):
    assert alter.cmd_research(argv) == 2
    assert "usage: alter research scan" in capsys.readouterr().err


def test_a_missing_path_exits_2(tmp_path, capsys):
    assert alter.cmd_research(["scan", str(tmp_path / "nope")]) == 2
    assert "No such file or folder" in capsys.readouterr().err


def test_keep_adds_them_as_notes(tmp_path, monkeypatch, capsys):
    from pcim.engine import PersonalCI
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    monkeypatch.setattr(R, "_get", crossref())
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "a.md").write_text(f"see {CORRECTED}\n")
    assert alter.cmd_research(["scan", str(notes), "--keep"]) == 0
    assert "Kept 1 file(s)" in capsys.readouterr().out
    assert any(i.source == "notes" for i in ci.memory.current("ana"))
