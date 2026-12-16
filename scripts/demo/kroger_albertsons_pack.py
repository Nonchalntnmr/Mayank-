#!/usr/bin/env python3
"""The evidence pack for the live research demonstration: primary public documents on the Kroger–Albertsons merger
dispute, re-downloaded from where they were found and checked byte for byte against the hashes below.

    PYTHONPATH=src python scripts/demo/kroger_albertsons_pack.py --dest /tmp/ka-pack

The documents are not kept in this repository; this manifest is. Each was downloaded on 2026-12-15 with the generic
User-Agent below. A host that refused an automated download (403) is listed under REFUSED and left out: its side of
the story is not in the pack, and the demonstration says so.

The pack folder gets:
- `pack/`: what the test reads: the FTC's complaint and Albertsons' press release as PDFs, and the court's opinion as
  text (one passage per paragraph, read by pcim.pdftext) because `research add` keeps only the first 120 passages of
  a PDF and the opinion has more;
- `later/`: a document held back and added after the restart, for the watch to check (the Washington Attorney
  General's release on the state court ruling of the same day).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import re
import sys
import urllib.request
from pathlib import Path

UA = "ALTER research demo (+https://github.com/Nonchalntnmr/Mayank-)"
RETRIEVED = "2026-12-15"

MANIFEST = [
    {"file": "ftc-v-kroger-complaint-2024-02-26.pdf", "use": "pack", "as": "pdf",
     "url": "https://aglaw.psu.edu/wp-content/uploads/2024/03/06-Complaint-FTC-v-Kroger-2.26.24.pdf",
     "sha256": "e4c254cd74e376c26eba5c2cf024ed4f372b0a56eb6be673b3846723bb757d9a",
     "what": "FTC and states' complaint for a temporary restraining order and preliminary injunction, D. Or. "
             "No. 3:24-cv-00347, Document 1, filed 2024-02-26 (copy hosted by Penn State's Agricultural Law Center)",
     "side": "regulator"},
    {"file": "dor-2024-12-10-opinion.pdf", "use": "pack", "as": "text",
     "url": "https://doj.state.or.us/wp-content/uploads/2024/12/10T125935.982.pdf",
     "sha256": "c1152c2ee59c34552d52e93c05c73db41a67f04a83818d655247c5c455fcf53b",
     "what": "Opinion and Order granting the preliminary injunction, D. Or. No. 3:24-cv-00347-AN, 2024-12-10 "
             "(copy hosted by the Oregon Department of Justice)",
     "side": "court"},
    {"file": "albertsons-press-release-2024-12-11.pdf", "use": "pack", "as": "pdf",
     "url": "https://aglaw.psu.edu/wp-content/uploads/2025/01/09-Press-Release-Alberstons-12.11.24.pdf",
     "sha256": "c7af98ac9aaf49e526ee3576ee6d1af51ab5a2f7d67416296c6674e5986c0d57",
     "what": "Albertsons press release 'Albertsons Files Lawsuit Against Kroger for Breach of Merger Agreement', "
             "2024-12-11 (a party's claims, not findings)",
     "side": "Albertsons"},
    {"file": "wa-ag-release-judge-blocks.html", "use": "later", "as": "html",
     "url": "https://www.atg.wa.gov/news/news-releases/judge-blocks-kroger-albertsons-merger-following-ag-ferguson-challenge",
     "sha256": "09648637121e7c8c6e07319f9f997ad4cc8f0d2afcfcc6cdc0b3daa75835cfc4",
     # a web page's markup changes from visit to visit (tokens, scripts) while its words do not: the words are checked
     "text_sha256": "6b8d71be4d3cc42bcd0c19dec43c31d44e3a09476ca5dedea84228a4e7de17a6",
     "what": "Washington Attorney General news release on the King County Superior Court ruling, 2024-12-10",
     "side": "regulator"},
]

# Found while assembling the pack, refused to an automated download on 2026-12-15 (HTTP 403), so not in it.
REFUSED = [
    ("ftc.gov press releases and case page", "the FTC's own statements (its complaint is in the pack via another host)"),
    ("sec.gov EDGAR 8-K and 10-K/10-Q filings of both companies", "SEC asks automated clients for contact details; "
     "none were sent. The companies' own accounts of the termination and of the Delaware suit's later course"),
    ("ir.kroger.com press releases", "Kroger's side: its statement that Albertsons' claims are without merit and its "
             "March 2025 counterclaims"),
    ("albertsonscompanies.com newsroom", "the same Albertsons release (taken from another host instead)"),
]


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:       # noqa: S310 — fixed https URLs from the manifest
        return r.read()


def html_text(raw: bytes) -> str:
    s = raw.decode("utf-8", errors="replace")
    m = re.search(r"<article.*?</article>", s, re.S) or re.search(r"<main.*?</main>", s, re.S)
    s = re.sub(r"<script.*?</script>|<style.*?</style>", "", m.group(0) if m else s, flags=re.S)
    s = re.sub(r"</p>|<br\s*/?>|</h\d>|</li>", "\n\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    paras = [" ".join(p.split()) for p in s.split("\n\n")]
    paras = [p for p in paras if len(p) > 1]
    for k, p in enumerate(paras):          # a release's media contact block (names, phones, addresses) is not evidence
        if p.lower().startswith(("media contact", "general contacts")):
            paras = paras[:k]
            break
    return "\n\n".join(paras) + "\n"


def build(dest: Path, cache: Path | None = None) -> dict:
    """Download (or take from `cache`), verify, and lay out the pack. Returns the manifest with what was done."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from pcim import pdftext
    raw_dir, pack, later = dest / "raw", dest / "pack", dest / "later"
    for d in (raw_dir, pack, later):
        d.mkdir(parents=True, exist_ok=True)
    out = []
    for m in MANIFEST:
        src = (cache / m["file"]) if cache and (cache / m["file"]).exists() else None
        data = src.read_bytes() if src else fetch(m["url"])
        h = hashlib.sha256(data).hexdigest()
        th = hashlib.sha256(html_text(data).encode()).hexdigest() if m["as"] == "html" else None
        same_words = bool(th and m.get("text_sha256") and th == m["text_sha256"])
        if h != m["sha256"] and not same_words:
            raise SystemExit(f"{m['file']}: sha256 {h} is not the manifest's {m['sha256']} (the document changed; "
                             "re-check it before using it)")
        (raw_dir / m["file"]).write_bytes(data)
        target = pack if m["use"] == "pack" else later
        if m["as"] == "pdf":
            (target / m["file"]).write_bytes(data)
            name = m["file"]
        elif m["as"] == "text":
            cap, pdftext.MAX_PASSAGES = pdftext.MAX_PASSAGES, 10_000   # every passage, not the first 120
            try:
                rd = pdftext.read(raw_dir / m["file"])
            finally:
                pdftext.MAX_PASSAGES = cap
            if rd["problem"]:
                raise SystemExit(f"{m['file']}: {rd['problem']}")
            paras = rd["passages"]
            name = m["file"].rsplit(".", 1)[0] + ".txt"
            (target / name).write_text("\n\n".join(paras) + "\n", encoding="utf-8")
        else:
            name = m["file"].rsplit(".", 1)[0] + ".txt"
            (target / name).write_text(html_text(data), encoding="utf-8")
        out.append({**m, "stored_as": f"{target.name}/{name}", "from_cache": bool(src),
                    "verified_by": "bytes" if h == m["sha256"] else "words (the page's markup changed, its text did not)"})
    return {"retrieved": RETRIEVED, "user_agent": UA, "documents": out, "refused": REFUSED}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dest", required=True, type=Path)
    ap.add_argument("--cache", type=Path, help="a folder already holding the raw downloads (checked all the same)")
    a = ap.parse_args(argv)
    r = build(a.dest, a.cache)
    for d in r["documents"]:
        print(f"ok  {d['stored_as']:55s} {d['sha256'][:12]}  {d['side']}")
    for host, what in r["refused"]:
        print(f"not in the pack: {host}: {what}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
