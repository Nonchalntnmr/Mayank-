"""Whether a record is about a thought at all, not only which records are nearest it. Checked on a seeded
demonstration home:
- a record is about a thought when it shares a word that says what something is about, or is close in meaning
  (half way up the embedder's calibrated relevance band);
- a thought of only subjectless words, or of words no record holds, is about nothing, though it still has
  "nearest" records;
- the page's demonstration search uses the same word list as the server;
- on the home, a thought nothing is about says so, and lights, gathers and opens nothing."""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
APP = (REPO / "src" / "pcim" / "dashboard" / "mayank-app.js").read_text()


def _home(tmp_path):
    """A seeded demonstration home, and what mayank.search needs to read its field."""
    sys.path.insert(0, str(REPO / "scripts"))
    from mayank_demo import open_home, seed
    from pcim.exchange import ClaimLedger
    from pcim.governor import Governor
    from pcim.tasks import TaskQueue
    from pcim.workspace import Workspace
    home, ci = open_home(tmp_path / "home", fresh=True)
    uid = seed(home, ci)["uid"]
    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    return ci, uid, {"ws": ws, "queue": TaskQueue(ws, Governor(ws), claims=ledger), "ledger": ledger}


def test_a_record_is_about_a_thought_when_it_shares_a_subject_word(tmp_path):
    from pcim import mayank
    ci, uid, kw = _home(tmp_path)
    r = mayank.search(ci, uid, "tree canopy cooling the streets", k=40, **kw)["results"]
    about = [x for x in r if x["about"]]
    assert len(about) >= 3 and all(x["shared"] for x in about if x["semantic"] < 0.5)
    assert {"canopy", "tree", "street", "cool"} & {w for x in about for w in x["shared"]}
    for q in ("what should I do about my own", "zebra purple submarine quartet"):
        r = mayank.search(ci, uid, q, k=40, **kw)["results"]
        assert r and not any(x["about"] for x in r), q          # nearest records exist; none is about it


def test_content_words_drop_subjectless_words_and_stem_lightly():
    from pcim.mayank import content_words
    assert content_words("Do the streets cool by planting trees?") == {"street", "cool", "plant", "tree"}
    assert content_words("what should I do about my own") == set()


def test_the_demonstration_search_uses_the_same_words_as_the_server():
    from pcim.mayank import STOPWORDS
    js = re.search(r'const NO_SUBJECT = new Set\("([^"]+)"\.split\(" "\)\);', APP).group(1).split(" ")
    assert set(js) == set(STOPWORDS) and len(js) == len(STOPWORDS)


def test_on_the_home_a_thought_nothing_is_about_says_so_and_gathers_nothing():
    go = APP[APP.index("async function homeGo("):APP.index("function homeWire()")]
    none = go[go.index("if (res.none && intent !== \"build\") {"):]
    none = none[:none.index("return;") + len("return;")]
    assert "Nothing your records hold is about this yet" in none and "S.search = new Map(); updateState(); select(-1);" in none
    assert "gatherAround" not in none and "select(top.i" not in none
    assert go.index("if (res.none") < go.index("const gathered = gatherAround(res.found);")
    assert "if (s > LIT_AT && about) S.search.set(i, s);" in APP          # only what is about it is lit
    assert "none: !r.results.some(x => x.about !== false)" in APP
