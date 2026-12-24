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
    assert "TITLES_RESULTS.md" in page and "matched by title" in page.lower()
    assert '/static/check-og.jpg">' in page and (out / "static" / "check-og.jpg").read_bytes() == (SITE / "check-og.jpg").read_bytes()
    assert "Nothing is sent to this site" in page
    csp = next(h["value"] for h in json.loads((out / "vercel.json").read_text())["headers"][0]["headers"]
               if h["key"] == "Content-Security-Policy")
    connect = next(d for d in csp.split("; ") if d.startswith("connect-src"))
    assert connect == "connect-src 'self' https://cdn.jsdelivr.net https://storage.googleapis.com https://api.crossref.org"


def test_the_only_network_call_is_to_crossref_without_credentials():
    js = JS.read_text()
    # every request goes through get(), with one set of options: no credentials, no referrer
    assert "fetch(" not in js and js.count("fetch") == 1 and "f = f || fetch;" in js
    assert js.count("f(url, OPTS)") == 2 and js.count('credentials: "omit"') == 1 and js.count('referrerPolicy: "no-referrer"') == 1
    assert js.count("get(") == 3                                   # the helper, the DOI batches, the title search
    assert 'const API = "https://api.crossref.org/works"' in js
    for word in ("localStorage", "sessionStorage", "document.cookie", "XMLHttpRequest", "sendBeacon", "mailto"):
        assert word not in js


# ---------------------------------------------------------------- references without a DOI
def item(title, family=None, year=None, updated=()):
    it = {"DOI": "10.9/" + str(abs(hash((title, family, year))) % 10**6), "title": [title]}
    if family:
        it["author"] = [{"family": family, "given": "A"}]
    if year:
        it["issued"] = {"date-parts": [[year]]}
    if updated:
        it["updated-by"] = [notice(t, "publisher", "10.1/n", (2010, 2, 6)) for t in updated]
    return it


WAKEFIELD = ('[1] A. J. Wakefield et al., "Ileal-lymphoid-nodular hyperplasia, non-specific colitis, and pervasive '
             'developmental disorder in children," Lancet, vol. 351, pp. 637-641, 1998.')
T = "Ileal-lymphoid-nodular hyperplasia, non-specific colitis, and pervasive developmental disorder in children"


@needs_node
def test_only_what_names_a_paper_is_sent_for_a_lookup():
    """A reference manager's export carries private notes and file paths; they stay on the page."""
    bib = ('@article{k1, author = {Smith, A. and {van Dam}, B.}, title = "One {Big} result", year = 2001, '
           'note = {my secret note, year = 1999}, file = {/Users/someone/x.pdf}, abstract = {private words}}')
    ris = "TY  - JOUR AU  - Smith, A. TI  - One Big result PY  - 2001 N1  - my secret note AB  - private words L1  - /Users/someone/x.pdf ER  - "
    a, b = node(f"console.log(JSON.stringify([C.cleanRef({json.dumps(bib)}), C.cleanRef({json.dumps(ris)})]))")
    for got in (a, b):
        assert "Smith, A." in got and "One Big result" in got and "2001" in got, got
        assert not any(w in got for w in ("secret", "private", "/Users", "1999")), got


def test_references_are_split_one_per_entry():
    texts = {
        "numbered": "[1] A. B, \"One,\" J, 2001.\n[2] C. D, \"Two\nwrapped,\" K, 2002.",
        "dotted": "1. Smith A. One. J. 2001.\n2. Jones B. Two. K. 2002.",
        "paragraphs": "Smith, A. (2001). One.\nJournal.\n\nJones, B. (2002). Two.",
        "lines": "Smith A. One. 2001\nJones B. Two. 2002",
        "bibtex": "@article{a, title={One}, year={2001}}\n@book{b,\n title = {Two},\n}",
        "ris": "TY  - JOUR\nTI  - One\nER  - \nTY  - JOUR\nTI  - Two\nER  - ",
    }
    got = node(f"console.log(JSON.stringify(Object.fromEntries(Object.entries({json.dumps(texts)}).map(([k, t]) => [k, C.splitRefs(t)]))))")
    assert [len(v) for v in got.values()] == [2, 2, 2, 2, 2, 2], got
    assert got["numbered"][1] == '[2] C. D, "Two wrapped," K, 2002.'
    clean = node(f"console.log(JSON.stringify([C.cleanRef({json.dumps(got['bibtex'][1])}), C.cleanRef({json.dumps(got['ris'][0])}), "
                 f"C.cleanRef('[12] A. B, \"T,\" https://x.org/y 2001')]))")
    assert clean == ["Two", "One", 'A. B, "T," 2001']


@needs_node
def test_only_references_without_a_doi_are_looked_up():
    refs = [WAKEFIELD, "Smith A. Title. 2001. doi:10.1/x", "Reviews.", "[3] ibid."]
    assert node(f"console.log(JSON.stringify({json.dumps(refs)}.map(C.looksLikeRef)))") == [True, False, False, False]


@needs_node
def test_the_match_rules_on_real_crossref_shapes():
    cases = [
        # Wakefield: the paper (renamed RETRACTED:) passes; a 1998 letter with the same title by another author and
        # the Lancet's retraction notice do not
        (WAKEFIELD, item("RETRACTED: " + T, "Wakefield", 1998, ["retraction"]), ""),
        (WAKEFIELD, item(T, "Sabra", 1998), "first author"),
        (WAKEFIELD, item("Retraction—" + T, None, 2010), "notice"),
        (WAKEFIELD, item("RETRACTED: " + T, "Wakefield", 2005, ["retraction"]), "year"),
        # a short title must be in the reference as written: "Deep learning" yes, "Deep learning for AI" no
        ('Y. LeCun, Y. Bengio, and G. Hinton, "Deep learning," Nature, vol. 521, 2015.', item("Deep learning", "LeCun", 2015), "title too short"),
        ('Y. LeCun, Y. Bengio, and G. Hinton, "Deep learning," Nature, vol. 521, 2015.', item("Deep learning for AI", "Bengio", 2021), "title not in the reference"),
        ('A. Smith, "Deep learning for medical image analysis of the retina," J, 2019.', item("Deep learning for medical image analysis of the retina", "Smith", 2019), ""),
        ('A. Smith, "Deep learning for medical image analysis of the retina," J, 2019.', item("Deep learning for medical image analysis", "Smith", 2019), ""),  # a known limit: same author, year and a title that is the start of the cited one
        # IEEE renames the retracted paper itself "Notice of Retraction: …": it passes; a notice without one of its own does not
        ('B. Bian, "Quality characterization and impact assessment of urban runoff in a medium size city," 2011.',
         item("Notice of Retraction: Quality characterization and impact assessment of urban runoff in a medium size city", "Bian", 2011, ["retraction"]), ""),
        ('B. Bian, "Quality characterization and impact assessment of urban runoff in a medium size city," 2011.',
         item("Notice of Retraction: Quality characterization and impact assessment of urban runoff in a medium size city", "Bian", 2011), "notice"),
        # an authorless record needs its title word for word
        ("(2025). Development in Practice Reviewer of the Year Prize. Development in Practice, 35(5).",
         item("Development in Practice Reviewer of the Year Prize 2025", None, 2025), "no author, title not in the reference as written"),
        ("A. Ng, \"A study of cats,\" 2020.", item("Correction to: A study of cats and dogs in towns", "Ng", 2020), "notice"),
        # the blind run's one miss: Hindawi titles its retraction notice like a renamed paper, "Retracted: …", with
        # no notice of its own; the paper itself is "[Retracted] …" and carries one
        ('[83] N. Kumar et al., "Development of novel bio-mulberry-reinforced polyacrylonitrile (PAN) fibre organic brake friction composite materials," Bioinorg Chem Appl, 2022.',
         item("Retracted: Development of Novel Bio-mulberry-Reinforced Polyacrylonitrile (PAN) Fibre Organic Brake Friction Composite Materials", None, 2023), "notice"),
        ('[83] N. Kumar et al., "Development of novel bio-mulberry-reinforced polyacrylonitrile (PAN) fibre organic brake friction composite materials," Bioinorg Chem Appl, 2022.',
         item("[Retracted] Development of Novel Bio‐mulberry‐Reinforced Polyacrylonitrile (PAN) Fibre Organic Brake Friction Composite Materials", "Kumar", 2022, ["retraction"]), ""),
    ]
    got = node(f"console.log(JSON.stringify({json.dumps([[r, i] for r, i, _ in cases])}.map(([r, i]) => C.refuse(r, i))))")
    assert got == [want for _, _, want in cases]
    # matchRef takes the first candidate that passes, skipping the letter and the notice
    order = [item(T, "Sabra", 1998), item("Retraction—" + T, None, 2010), item("RETRACTED: " + T, "Wakefield", 1998, ["retraction"])]
    assert node(f"console.log(JSON.stringify(C.matchRef({json.dumps(WAKEFIELD)}, {json.dumps(order)}).DOI))") == order[2]["DOI"]


@needs_node
def test_a_doi_crossref_does_not_return_is_reported_not_counted_clean():
    got = node('console.log(JSON.stringify(C.missingDois(["10.1/a", "10.48550/arxiv.1706.03762", "10.1/b"], [{DOI: "10.1/A"}, {DOI: "10.1/b"}])))')
    assert got == ["10.48550/arxiv.1706.03762"]


@needs_node
def test_the_copied_summary_names_every_finding_and_the_matching():
    papers = [{"doi": "10.1016/x", "by": "title", "v": R._verdict(ITEMS[0])}]
    text = node(f"console.log(JSON.stringify(C.summaryText({{checked: 3, total: 5, papers: {json.dumps(papers)}}}, 'https://site/check.html')))")
    assert text.splitlines()[0] == "Checked for retractions with Crossref and Retraction Watch: https://site/check.html"
    assert "3 of 5 references checked: 1 retracted, 0 under an expression of concern, 0 corrected; 2 not checked." in text
    assert "[matched by title]" in text and "https://doi.org/10.1038/nature13598" in text
