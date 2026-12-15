"""PDF papers as research notes (`alter research add paper.pdf`). Checked, on PDFs written here byte by byte:
- the text comes out as passages of a few sentences, words hyphenated across lines rejoined, the reference
  list at the end cut;
- `research_add` stores them as untrusted "notes" items, once per file;
- a PDF with no text layer (a scan), a malformed one, and any PDF when the reader is not installed are left out
  with their reason, and the command says what to do."""
import builtins

import pytest

from pcim import alter, pdftext
from pcim.engine import PersonalCI

needs_reader = pytest.mark.skipif(not pdftext.available(), reason="pypdf (the pdf extra) is not installed")


def make_pdf(pages: list[list[str]]) -> bytes:
    """A valid PDF (Helvetica text, one line per string) with a correct xref table."""
    objs: list[bytes] = []
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, lines in enumerate(pages):
        esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
        body = "BT /F1 10 Tf 14 TL 50 780 Td " + " ".join(f"({ln}) Tj T*" for ln in esc) + " ET"
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
                    f"/Contents {5 + 2 * i} 0 R >>".encode())
        objs.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream".encode())
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


BODY = [
    "Urban heat islands and street trees: a field study",
    "We measured surface temperature under canopy and in full sun across",
    "forty blocks. Shaded pavement was cooler by 11 degrees at noon. The",
    "effect held after controlling for albedo, but the loggers in full sun",
    "were not shielded, which may inflate the difference. A contra-",
    "diction with earlier satellite estimates is discussed below.",
]
MORE = [f"Sentence {k} about canopy cover and night-time cooling in dense blocks of the city." for k in range(40)]
REFS = ["References", "1. Smith J. Heat and trees. Journal of Cities. 2019.", "2. Doe A. Albedo again. 2021."]


def paper(tmp_path, name="paper.pdf"):
    p = tmp_path / name
    p.write_bytes(make_pdf([BODY, MORE[:20], MORE[20:] + REFS]))
    return p


@needs_reader
def test_passages_rejoin_words_cut_the_references_and_stay_short(tmp_path):
    parts, problem = pdftext.passages(paper(tmp_path))
    assert problem == ""
    text = " ".join(parts)
    assert "contradiction with earlier satellite" in text            # "contra-" + "diction"
    assert "loggers in full sun were not shielded" in text           # lines joined into sentences
    assert "Journal of Cities" not in text and "Sentence 39" in text  # references cut, the last page's body kept
    assert len(parts) > 2 and all(len(p) <= pdftext.PASSAGE_CHARS * 3 for p in parts)


@needs_reader
def test_research_add_stores_a_pdf_once_as_untrusted_notes(tmp_path):
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    d = tmp_path / "papers"
    d.mkdir()
    paper(d)
    (d / "scan.pdf").write_bytes(make_pdf([[]]))                    # a page with no text: a scan, to us
    (d / "broken.pdf").write_bytes(b"%PDF-1.4\nnot really\n")
    r = alter.research_add(ci, "ana", [str(d)])
    assert r["files"] == 1 and r["pdfs"] == 1 and r["items"] >= 3
    assert r["no_text"] == {"no text": 1, "unreadable": 1}
    items = [i for i in ci.memory.current("ana") if i.source == "notes"]
    assert len(items) == r["items"] and all(i.trust.value == "untrusted" for i in items)
    assert all(i.provenance.get("title") == "paper.pdf" for i in items)
    assert alter.research_add(ci, "ana", [str(d / "paper.pdf")])["skipped"] == 1


def test_without_the_reader_a_pdf_is_left_out_and_the_command_says_how_to_get_it(tmp_path, monkeypatch, capsys):
    real = builtins.__import__

    def no_pypdf(name, *a, **k):
        if name == "pypdf" or name.startswith("pypdf."):
            raise ImportError(name)
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_pypdf)
    assert pdftext.passages(paper(tmp_path)) == ([], "no reader") and not pdftext.available()

    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    assert alter.cmd_research(["add", str(tmp_path / "paper.pdf")]) == 1      # nothing could be read
    out = capsys.readouterr().out
    assert "Added 0 file(s)" in out and 'pip install "contextual-intelligence[pdf]"' in out
