"""The public site's reference-list check (scripts/mayank_site/check.html and check.js):
- check.js finds the same DOIs as src/pcim/retractions.py on the same texts, and reads a Crossref reply the same
  way (worst notice first, a notice reported twice counted once), so the page and the CLI agree;
- the build writes check.html with no placeholder left and ships check.js, and the content security policy lets
  the browser reach api.crossref.org and nothing else new;
- the page sends nothing to this site: its only network call is to Crossref, with no credentials or referrer,
  and it says what it checks, citing the measurement."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pcim import retractions as R

from test_retractions import notice

REPO = Path(__file__).resolve().parents[1]
SITE = REPO / "scripts" / "mayank_site"
DASH = REPO / "src" / "pcim" / "dashboard"
JS = SITE / "check.js"

TEXTS = [
    "see https://doi.org/10.1016/S0140-6736(97)11096-0. and doi:10.1038/NATURE12968, (10.1126/science.1219861). "
    "A PDF line break: 10.1234/abc-\ndef42 and http://dx.doi.org/10.5555/x.y;",
    "no doi here, 10.12/short and 1.1038/x",
    "see 10.274-\n1/4740, 10.2307-\n/2259014 and 10.5555/22-\n59",
    "Wakefield AJ. Lancet. 1998. doi:10.1016/S0140-6736(97)11096-0\r\nLeCun Y. Nature. 2015. https://doi.org/10.1038/nature14539.",
    "[1] DOI: 10.1002/jcp.28071; [2] 10.1007/s00500-024-09695-y, [3] <10.1007/s10143-024-02987-9>",
]
ITEMS = [
    {"DOI": "10.1038/NATURE12968", "title": ["  Stimulus-triggered   fate "],
     "updated-by": [notice("correction", "publisher", "10.1/c", (2014, 3, 1)),
                    notice("retraction", "retraction-watch", "10.1038/nature13598", (2014, 7, 2)),
                    notice("retraction", "publisher", "10.1038/nature13598", (2014, 7, 2))]},
    {"DOI": "10.5/x", "title": ["Fine"], "updated-by": [{"DOI": "10.1/v2", "type": "new_version", "source": "publisher"}]},
    {"DOI": "10.6/y", "title": [], "updated-by": [notice("expression_of_concern", "retraction-watch", "10.6/n", (2021, 1, 9))]},
]

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def node(code: str) -> object:
    r = subprocess.run(["node", "-e", f"const C = require({json.dumps(str(JS))}); {code}"], capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_the_page_finds_the_same_dois_as_the_cli():
    got = node(f"console.log(JSON.stringify({json.dumps(TEXTS)}.map(t => [...C.extractDois(t)].sort())))")
    assert got == [sorted(R.extract_dois(t)) for t in TEXTS]


@needs_node
def test_the_page_reads_a_crossref_reply_like_the_cli():
    got = node(f"console.log(JSON.stringify({json.dumps(ITEMS)}.map(C.verdict)))")
    assert got == [R._verdict(i) for i in ITEMS]


@needs_node
def test_the_page_asks_crossref_in_the_same_form():
    # both sort the DOIs before batching (check() here, run() in the page)
    url = node('console.log(JSON.stringify(C.batchUrl(["10.1016/s0140-6736(97)11096-0", "10.1038/nature12968"])))')
    seen = []
    R.check(["10.1038/nature12968", "10.1016/s0140-6736(97)11096-0"], get=lambda u: seen.append(u) or {"message": {}})
    assert url == seen[0]
    assert node("console.log(JSON.stringify([C.BATCH, C.MAX_DOIS]))") == [R.BATCH, 2000]


def test_the_build_ships_the_page_and_lets_it_reach_only_crossref(tmp_path):
    sys.path.insert(0, str(REPO / "scripts"))
    import mayank_static
    field, replay = (json.loads((DASH / f).read_text()) for f in ("demo-field.json", "demo-replay.json"))
    out = tmp_path / "site"
    mayank_static.build(out, field, replay)
    page = (out / "check.html").read_text()
    assert "@@" not in page and '<script src="/static/check.js" defer></script>' in page
    assert (out / "static" / "check.js").read_text() == JS.read_text()
    assert "99 of 100" in page and "0 of 100" in page and "experiments/retractions/RESULTS.md" in page
    assert "Nothing is sent to this site" in page
    csp = next(h["value"] for h in json.loads((out / "vercel.json").read_text())["headers"][0]["headers"]
               if h["key"] == "Content-Security-Policy")
    connect = next(d for d in csp.split("; ") if d.startswith("connect-src"))
    assert connect == "connect-src 'self' https://cdn.jsdelivr.net https://storage.googleapis.com https://api.crossref.org"


def test_the_only_network_call_is_to_crossref_without_credentials():
    js = JS.read_text()
    assert js.count("fetch(") == 2 and js.count('credentials: "omit"') == 2 and js.count('referrerPolicy: "no-referrer"') == 2
    assert 'const API = "https://api.crossref.org/works"' in js
    for word in ("localStorage", "sessionStorage", "document.cookie", "XMLHttpRequest", "sendBeacon", "mailto"):
        assert word not in js
