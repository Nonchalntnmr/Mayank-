"""MAYANK's public site, added to the static demo when it is built (scripts/mayank_static.py calls this).

The demo stays the site, at /. This adds, without touching src/pcim/dashboard/:
- an intro over the field on a first visit ("Intelligence should compound."), with Explore and
  "How calibrated are you?";
- two small controls on the field: the sandbox (a calibration quiz and a belief update) and "what's real";
- /sandbox/, the same sandbox as a page of its own;
- /assets/, the site's CSS and scripts.

Sources are in site/. Nothing loads from another origin: every script, stylesheet and image the pages
reference is a path on this site or a data: URI, and the sandbox page also carries a
Content-Security-Policy that blocks anything else. The sandbox makes no network requests at all.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SITE = REPO / "site"
ASSETS = ("mayank-site.css", "ui.js", "beliefs.js", "statements.js", "calibration.js", "belief.js", "overlay.js")
SCRIPTS = ("ui.js", "beliefs.js", "statements.js", "calibration.js", "belief.js", "overlay.js")
MARK = "<!-- SANDBOX -->"


def _with_sandbox(template: str) -> str:
    assert template.count(MARK) == 1, "site: a page template needs exactly one sandbox marker"
    return template.replace(MARK, (SITE / "sandbox.html").read_text())


def inject(page: str) -> str:
    """The demo page, with the site's stylesheet, the intro, the controls, both panels and their scripts."""
    assert page.count("</head>") == 1 and page.count("</body>") == 1, "site: unexpected demo page shape"
    head = '<link rel="stylesheet" href="/assets/mayank-site.css">\n'
    tail = _with_sandbox((SITE / "overlay.html").read_text())
    tail += "".join(f'<script defer src="/assets/{name}"></script>\n' for name in SCRIPTS)
    return page.replace("</head>", head + "</head>").replace("</body>", tail + "</body>")


def write(out: Path) -> None:
    """/assets/ and /sandbox/ next to the demo, then a check that no page loads anything from elsewhere."""
    (out / "assets").mkdir(parents=True, exist_ok=True)
    for name in ASSETS:
        shutil.copyfile(SITE / "assets" / name, out / "assets" / name)
    (out / "sandbox").mkdir(exist_ok=True)
    (out / "sandbox" / "index.html").write_text(_with_sandbox((SITE / "sandbox" / "index.html").read_text()))
    for page in (out / "index.html", out / "sandbox" / "index.html"):
        if page.exists():
            local_only(page.read_text(), page.name)


LOADS = re.compile(r"<(script|link|img|iframe|source|video|audio)\b[^>]*?\b(?:src|href)=\"([^\"]*)\"", re.I)


def local_only(html: str, name: str) -> None:
    """Every script, stylesheet, image or frame a page loads is on this site (or a data: URI)."""
    for tag, url in LOADS.findall(html):
        if url.startswith("data:") or (url.startswith("/") and not url.startswith("//")):
            continue
        raise SystemExit(f"site: {name} would load {url!r} ({tag}) from another origin")


if __name__ == "__main__":
    raise SystemExit("site_build: run scripts/mayank_static.py --out DIR; it builds the demo and the site together")
