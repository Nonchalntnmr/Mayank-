"""The public MAYANK site (scripts/mayank_static.py): link previews, the links out, the why page, the
guided demo and its media. Offline: the build uses demonstration data and the hashing embedder."""

import copy
import html
import json
import re
import shutil
import struct
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SITE = REPO / "scripts" / "mayank_site"
DASH = REPO / "src" / "pcim" / "dashboard"
APP = (DASH / "mayank-app.js").read_text()
PAGE = (DASH / "mayank.html").read_text()
VERSION = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["version"]
URL = "https://mayank-site-orcin.vercel.app"
EVIDENCE = REPO / "experiments" / "mayank_kernel"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("mayank-site") / "site"
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "mayank_static.py"), "--out", str(out), "--steps", "2",
                        "--pause", "0"], capture_output=True, text=True, timeout=300,
                       env={"PCIM_EMBEDDER": "hashing-512", "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr
    assert "warning" not in r.stderr                      # the media are in the repo, so nothing is missing
    return out


def _meta(html: str) -> dict[str, str]:
    return {m.group(2): m.group(3) for m in re.finditer(r'<meta (name|property)="([^"]+)" content="([^"]*)">', html)}


def test_a_shared_link_shows_a_large_image_and_says_it_is_a_demonstration(site):
    page = (site / "index.html").read_text()
    meta = _meta(page)
    assert meta["twitter:card"] == "summary_large_image"
    assert meta["og:image"] == meta["twitter:image"] == f"{URL}/static/og.jpg"   # absolute: previews need it
    assert (meta["og:image:width"], meta["og:image:height"]) == ("1200", "630")
    assert meta["og:url"] == f"{URL}/" and f'<link rel="canonical" href="{URL}/">' in page
    assert "made-up data" in meta["description"]
    assert (site / "static" / "og.jpg").is_file()


def test_the_page_links_out_to_why_install_and_source(site):
    page = (site / "index.html").read_text()
    config = json.loads(re.search(r"window\.MAYANK_STATIC = (\{.*?\});</script>", page).group(1))
    assert config["links"] == {"check": "/check.html", "why": "/why.html",
                               "install": "https://github.com/Nonchalntnmr/Mayank-/blob/main/docs/release/INSTALL.md",
                               "source": "https://github.com/Nonchalntnmr/Mayank-"}


def test_the_why_page_says_what_is_real_and_what_is_not(site):
    why = (site / "why.html").read_text()
    assert "@@" not in why                                # every placeholder was filled
    for said in ("This site uses made-up data", "not yet validated by other people", "the human pilot has not run",
                 "No claim that a one-off test beats asking a model directly", "What is claimed is only what was measured", "CONDITIONAL", f"({VERSION})", "no cookies"):
        assert said in why, said
    assert 'href="/#demo"' in why and 'src="/static/demo.mp4"' in why
    assert (site / "static" / "demo.mp4").is_file()
    meta = _meta(why)
    assert meta["og:url"] == f"{URL}/why.html" and meta["twitter:card"] == "summary_large_image"


def test_the_share_image_is_1200_by_630():
    b = (SITE / "og.jpg").read_bytes()
    assert b[:2] == b"\xff\xd8"
    i = 2
    while b[i + 1] not in (0xC0, 0xC2):                   # walk the markers to the frame header
        i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    assert struct.unpack(">HH", b[i + 5:i + 9]) == (630, 1200)
    assert len(b) < 300_000


def _boxes(b: bytes):
    i = 0
    while i + 8 <= len(b):
        size, kind = struct.unpack(">I4s", b[i:i + 8])
        yield kind.decode("latin1"), i, size
        i += size or len(b)


def test_the_clip_is_one_indexed_mp4_that_says_how_long_it_is():
    """MediaRecorder writes a fragmented MP4 with no duration, which players cannot seek and some cut short:
    capture.mjs rewrites it as one indexed file, its index first."""
    b = (SITE / "demo.mp4").read_bytes()
    kinds = [k for k, _, _ in _boxes(b)]
    assert kinds[0] == "ftyp" and "moof" not in kinds and kinds.index("moov") < kinds.index("mdat")
    start, size = next((i, s) for k, i, s in _boxes(b) if k == "moov")
    mvhd = b.index(b"mvhd", start, start + size) - 4
    scale, duration = (struct.unpack(">II", b[mvhd + 20:mvhd + 28]) if b[mvhd + 8] == 0
                       else struct.unpack(">IQ", b[mvhd + 28:mvhd + 40]))
    assert 8 <= duration / scale <= 30
    assert len(b) < 4_000_000
    assert not (SITE / "demo.webm").exists()             # one clip, never two


def test_every_demo_step_is_a_real_form_and_the_last_says_the_data_is_made_up():
    forms = re.findall(r'"([a-z]+)"', re.search(r"export const FORMS = \[([^\]]+)\]", (DASH / "mayank-forms.js").read_text()).group(1))
    story = re.search(r"const STORY = \[(.*?)\n\];", APP, re.S).group(1)
    steps = re.findall(r'\{ form: "([a-z]+)", text: "([^"]+)"', story)
    assert len(steps) >= 6 and {f for f, _ in steps} <= set(forms), steps
    assert "made-up" in steps[-1][1]


def test_the_demo_and_the_links_exist_only_in_a_static_build():
    assert "if (STATIC) { replayLoop(); staticChrome(); }" in APP
    assert re.search(r"function startStory\(\) \{\n  if \(!STATIC", APP)
    assert "#brandlinks { display: none; }" in PAGE and "body.static #brandlinks { display: flex;" in PAGE


sys.path.insert(0, str(SITE))
import narrate  # noqa: E402  (scripts/mayank_site/narrate.py: the captions, and whether the voice still says them)


def test_the_narration_says_the_captions_the_page_shows():
    man = narrate.current()
    assert man is not None, "the captions changed since the narration: run scripts/mayank_site/narrate.py"
    texts = narrate.captions(APP)
    assert len(man["files"]) == len(texts) and man["voice"] == "af_heart"
    for f in man["files"]:
        b = (SITE / "voice" / f["file"]).read_bytes()
        assert b[4:8] == b"ftyp" and b[8:12] == b"M4A ", f["file"]   # AAC in an MPEG-4 audio file
        assert len(b) < 150_000
    assert 120 <= sum(f["seconds"] for f in man["files"]) <= 180     # the story, said, is under three minutes


def test_a_changed_caption_drops_the_voice():
    """The voice never says words the page no longer shows: one changed caption, and the narration is out."""
    first = narrate.captions(APP)[0]
    assert narrate.current(SITE / "voice", APP) is not None
    assert narrate.current(SITE / "voice", APP.replace(first, first + " And more.", 1)) is None


def test_a_credit_is_given_when_building_and_only_then(site, tmp_path):
    """Who made the site is said on the page and on why.html when the builder is told (--credit); the repository
    itself names no one, so a build without it says nothing."""
    sys.path.insert(0, str(REPO / "scripts"))
    import mayank_static
    assert "created by" not in (site / "index.html").read_text() and "created by" not in (site / "why.html").read_text()
    field, replay = (json.loads((site / "data" / f).read_text()) for f in ("field.json", "replay.json"))
    out = tmp_path / "credited"
    mayank_static.build(out, field, replay, credit="  Ada   Example <b> ")
    config = json.loads(re.search(r"window\.MAYANK_STATIC = (\{.*?\});</script>", (out / "index.html").read_text()).group(1))
    assert config["credit"] == "Ada Example <b>"
    assert "<span>created by Ada Example &lt;b&gt;</span>" in (out / "why.html").read_text()
    app = (DASH / "mayank-app.js").read_text()
    assert "c.textContent = `created by ${STATIC.credit}`" in app and "created by ${esc(STATIC.credit)}" in app   # text, never markup


def test_a_step_the_narrator_cannot_read_stops_it():
    """A step written another way (a field before its text) would be skipped and the recordings renumbered, each
    saying the next step's words: the narrator refuses instead."""
    text = narrate.captions(APP)[0]
    odd = APP.replace(f'{{ form: "human", text: "{text}"', f'{{ form: "human", act: "x", text: "{text}"', 1)
    assert odd != APP
    with pytest.raises(ValueError, match="every step must begin"):
        narrate.captions(odd)


def test_the_build_carries_the_voice(site):
    config = json.loads(re.search(r"window\.MAYANK_STATIC = (\{.*?\});</script>", (site / "index.html").read_text()).group(1))
    steps = len(narrate.captions(APP)) - 1
    assert config["voice"]["steps"] == [f"/static/voice/{i + 1}.m4a" for i in range(steps)]
    assert config["voice"]["end"] == "/static/voice/end.m4a"
    assert sorted(p.name for p in (site / "static" / "voice").iterdir()) == sorted(narrate.files(steps + 1))


def test_the_demo_tells_one_story_in_plain_words():
    """A visitor's first look: what ALTER does for a person, in words anyone can follow. Each step shows a plain
    overlay of the live numbers; no step shows a formula (the owner found the mathematical talk too technical)."""
    forms = set(re.findall(r'"([a-z]+)"', re.search(r"export const FORMS = \[([^\]]+)\]", (DASH / "mayank-forms.js").read_text()).group(1)))
    story = re.search(r"const STORY = \[(.*?)\n\];", APP, re.S).group(1)
    steps = re.findall(r'\{ form: "([a-z]+)", text: "[^"]+",\s*math: ', story)
    assert len(steps) == len(re.findall(r'\{ form: "', story)), "every step shows an overlay"
    assert set(steps) <= forms and {"human", "network", "hypotheses", "execution", "you"} <= set(steps)
    overlays = story + "".join(re.search(rf"function {f}\(.*?\n\}}", APP, re.S).group(0)
                               for f in ("chainPlain", "checkedPlain", "evidencePlain", "scorePlain"))
    for notation in ("logit", "PCA", "SHA-256", "Σ", "Brier", "Bayes", " BF", "P(", "odds", "<sub>", "<sup>", "⁄", " × "):
        assert notation not in overlays, notation
    acts = re.search(r"const STORY_ACTS = \{(.*?)\n\};", APP, re.S).group(1)
    for act in re.findall(r'(?:act|then): "([a-z]+)"', story):   # every action is one the demo knows how to do (and undo)
        assert re.search(rf"^  {act}: \(\) =>", acts, re.M), act
    assert "api(" not in acts and "fetch(" not in acts           # the what-if is computed here and sent nowhere


WHATIF = r"""
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as F from "./forms.mjs";
const views = JSON.parse(readFileSync(process.argv[2], "utf8")), beliefs = new Map(Object.entries(views));
const before = JSON.stringify(views);
const root = F.loadBearing(beliefs), r = F.whatIf(beliefs, root, "contradicts", "strong");
assert.equal(JSON.stringify(views), before, "whatIf changes nothing it is given");
assert.equal(F.whatIf(beliefs, root, "contradicts", "overwhelming"), null);
console.log(JSON.stringify({ root, r }));
"""


EVERY_WHATIF = r"""
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as F from "./forms.mjs";
const views = JSON.parse(readFileSync(process.argv[2], "utf8")), beliefs = new Map(Object.entries(views));
const before = JSON.stringify(views), out = {};
for (const id of beliefs.keys()) for (const d of ["supports", "contradicts"]) for (const s of ["slight", "moderate", "strong"])
  for (const r of [1, 0.4]) out[`${id}|${d}|${s}|${r}`] = F.whatIf(beliefs, id, d, s, r);
assert.equal(JSON.stringify(views), before, "whatIf changes nothing it is given");
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_every_what_if_a_visitor_can_try_is_what_alter_would_do(tmp_path, monkeypatch):
    """On the static demo a visitor may hit any belief with evidence for or against it, slight, moderate or strong
    (tryWhatIf in mayank-app.js, through whatIf in mayank-forms.js), here from a sound source and from a shaky one
    (reliability 0.4). For every one of those choices the browser
    gives what ALTER's own update gives (the steps of beliefs._change, on a copy of the freshly seeded store): the
    belief's own and effective probability, and everything resting on it, with the same depths, paths and numbers.
    Where the browser offers nothing, ALTER has nothing to move: the belief is closed or has no number of its own."""
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    sys.path.insert(0, str(REPO / "scripts"))
    from mayank_demo import open_home, seed
    from pcim import beliefs
    home, ci = open_home(tmp_path / "home", fresh=True)
    uid = seed(home, ci)["uid"]
    doc = beliefs._load(ci, uid)
    vals, rev = beliefs._values(doc), beliefs._rev(doc["beliefs"])
    (tmp_path / "views.json").write_text(json.dumps({k: beliefs._public(doc, k, vals, rev) for k in doc["beliefs"]}))
    shutil.copy(DASH / "mayank-forms.js", tmp_path / "forms.mjs")
    (tmp_path / "t.mjs").write_text(EVERY_WHATIF)
    r = subprocess.run(["node", str(tmp_path / "t.mjs"), str(tmp_path / "views.json")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    js, now = json.loads(r.stdout), "2026-01-01T00:00:00+00:00"
    open_ = {k for k, b in doc["beliefs"].items() if b["stated"] and not b.get("resolution")}
    tried = reached = 0
    for key, w in js.items():
        bid, direction, strength, r = key.split("|")
        if w is None:
            assert bid not in open_, key
            continue
        assert bid in open_, key
        d = copy.deepcopy(doc)
        before = beliefs._values(d)
        d["beliefs"][bid]["evidence"].append({"id": "bev_whatif", "direction": direction, "strength": strength, "text": "a what-if",
                                              "provenance": "stated", "by": "you", "status": "accepted", "ts": now}
                                             | ({} if float(r) == 1 else {"reliability": float(r)}))
        after = beliefs._values(d)
        prop = beliefs._propagate(d, bid, before, after, now)
        assert w["belief"]["own"] == pytest.approx(after[bid][0], abs=1e-12), key
        assert w["belief"]["effective"] == pytest.approx(after[bid][1], abs=1e-12), key
        assert w["whatif"]["before"] == pytest.approx(before[bid][1], abs=1e-12), key
        py, br = {p["id"]: p for p in prop}, {p["id"]: p for p in w["propagated"]}
        assert set(py) == set(br), key
        for k, p in py.items():
            assert br[k]["depth"] == p["depth"] and sorted(br[k]["via"]) == sorted(p["via"]), (key, k)
            assert br[k]["before"] == pytest.approx(p["before"], abs=1e-12) and br[k]["after"] == pytest.approx(p["after"], abs=1e-12), (key, k)
        tried += 1
        reached += len(py)
    assert tried == 12 * len(open_) and len(open_) >= 15 and reached >= 12 * 15, (tried, len(open_), reached)   # 19 beliefs, 228 what-ifs


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_demos_what_if_is_what_alter_itself_would_do(tmp_path, monkeypatch):
    """The talk's one fact is computed in the browser (whatIf in mayank-forms.js). The same strong contradiction,
    through ALTER's own beliefs.add_evidence on a freshly seeded demo store, gives the same numbers, depths and
    paths; and every number the narration says is the data's, rounded."""
    monkeypatch.setenv("PCIM_EMBEDDER", "hashing-512")
    sys.path.insert(0, str(REPO / "scripts"))
    from mayank_demo import open_home, seed
    from pcim import beliefs
    home, ci = open_home(tmp_path / "home", fresh=True)
    uid = seed(home, ci)["uid"]
    doc = beliefs._load(ci, uid)
    vals, rev = beliefs._values(doc), beliefs._rev(doc["beliefs"])
    (tmp_path / "views.json").write_text(json.dumps({k: beliefs._public(doc, k, vals, rev) for k in doc["beliefs"]}))
    shutil.copy(DASH / "mayank-forms.js", tmp_path / "forms.mjs")
    (tmp_path / "t.mjs").write_text(WHATIF)
    r = subprocess.run(["node", str(tmp_path / "t.mjs"), str(tmp_path / "views.json")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    js = json.loads(r.stdout)
    root, label = js["root"], {k: b["label"].replace("[demo] ", "") for k, b in doc["beliefs"].items()}
    assert label[root].startswith("Canopy is the cause")                 # the one assumption the most rests on

    out = beliefs.add_evidence(ci, uid, root, direction="contradicts", strength="strong", text="the demo's what-if")
    assert js["r"]["belief"]["own"] == pytest.approx(out["belief"]["own"], abs=1e-12)
    assert js["r"]["belief"]["effective"] == pytest.approx(out["belief"]["effective"], abs=1e-12)
    py, br = {p["id"]: p for p in out["propagated"]}, {p["id"]: p for p in js["r"]["propagated"]}
    assert set(py) == set(br) and len(py) >= 10
    for k, p in py.items():
        assert br[k]["depth"] == p["depth"] and sorted(br[k]["via"]) == sorted(p["via"]), label[k]
        assert br[k]["before"] == pytest.approx(p["before"], abs=1e-12) and br[k]["after"] == pytest.approx(p["after"], abs=1e-12)
    said = " ".join(narrate.captions(APP))
    pc = lambda x: round(100 * x)
    words = dict(enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                           "sixteen seventeen eighteen nineteen twenty".split()))
    before, after = js["r"]["whatif"]["before"], out["belief"]["effective"]
    flipped = (before >= 0.5 > after) + sum(p["before"] >= 0.5 > p["after"] for p in py.values())
    assert f"Sam is only {pc(before)} percent sure of that" in said
    assert f"The assumption drops from {pc(before)} to {pc(after)} percent" in said
    assert f"{words[len(py)]} of these beliefs rest on one assumption" in said
    assert f"{words[flipped].capitalize()} parts of the plan that looked likely are now unlikely" in said   # crossed even odds
    # the spine the talk climbs (storyPlan): the deepest belief, back through the deepest of what it rests on
    spine, cur = [], max(py.values(), key=lambda p: p["depth"])["id"]
    while cur != root:
        spine.insert(0, cur)
        cur = max(py[cur]["via"], key=lambda v: py[v]["depth"] if v in py else 0)
    assert len(spine) == max(p["depth"] for p in py.values())
    assert "Step by step, the plan looks safe" in said              # every step up the plan stands at 90 percent or more
    assert all(round(vals[k][0], 9) >= 0.9 for k in spine), [(label[k], vals[k][0]) for k in spine]
    # the two the talk names both cross even odds, and both are on the spine
    find = lambda start: next(k for k in py if label[k].startswith(start))
    named = {"moving two million dollars from cool roofs to street trees": find("Move the $2M cool-roof programme"),
             "talk to the council in March": find("I should present the planting plan to the council")}
    for words_said, k in named.items():
        assert words_said in said and k in spine and py[k]["before"] >= 0.5 > py[k]["after"], label[k]


sys.path.insert(0, str(REPO / "scripts"))
import mayank_static  # noqa: E402


def _text(page: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def test_the_evidence_page_says_what_the_result_files_say(site):
    page = (site / "evidence.html").read_text()
    assert "@@" not in page
    text = _text(page)
    w, m, g = (json.loads((EVIDENCE / f).read_text()) for f in ("live-writing-v2.json", "code-mutation.json", "live-grounded.json"))
    for said in (f"The model alone {w['direct_ok']} of {w['ran']} met every rule",
                 f"Through MAYANK {w['final_ok']} of {w['ran']} met every rule",
                 f"{m['caught']} of {m['bugs']}", f"tests caught {m['sample_caught']}",
                 f"given the whole handbook {g['direct_right']} of {g['ran']} right",
                 f"Through MAYANK {g['mayank_right']} of {g['ran']} right",     # the run's own figure: a rerun is only a note
                 "The change was made after that run, on the same requests", "the pilot has not run"):
        assert said in text, said
    rows = re.findall(r'href="https://github\.com/Nonchalntnmr/Mayank-/blob/main/([^"]+)"', page)
    assert all((REPO / f).is_file() for f in rows), rows                      # every link names a file in the repository
    assert set(mayank_static.EVIDENCE_FILES) <= {Path(f).name for f in rows}  # and every file a figure comes from is linked
    assert _meta(page)["og:url"] == f"{URL}/evidence.html"
    assert 'href="/evidence.html"' in (site / "why.html").read_text()



def test_a_worse_rerun_changes_the_words_on_the_evidence_page_not_only_the_numbers(tmp_path):
    """The page's sentences are built from the same files as its numbers: a worse result is said in words, and a
    split is called unlikely to be chance only when it is."""
    d = tmp_path / "experiments" / "mayank_kernel"
    d.mkdir(parents=True)
    for f in mayank_static.EVIDENCE_FILES:
        shutil.copyfile(EVIDENCE / f, d / f)

    def change(name, fn):
        data = json.loads((d / name).read_text())
        fn(data)
        (d / name).write_text(json.dumps(data))

    def no_better(w):
        for x in w["rows"]:
            x["final_ok"] = x["raw_ok"]
        w["final_ok"], w["checked_but_broken"] = w["direct_ok"], 3

    def slower(o):
        for x in o["rows"]:
            x["ms"] = max(o["baseline_ms"]) + 1000

    def tie(g):
        g["mayank_right"] = g["direct_right"]

    def no_rerun(r):
        for x in r["rows"]:
            x["mayank_right"] = False

    for name, fn in (("live-writing-v2.json", no_better), ("live-code-overlap.json", slower), ("live-grounded.json", tie),
                     ("live-grounded-recheck.json", no_rerun)):
        change(name, fn)
    n = mayank_static.evidence_numbers(tmp_path)
    assert n["W_COMPARE"] == "The two met every rule on the same requests."
    assert n["W_CB"].startswith("3 of ")
    assert "did not make it faster" in n["SPEED"] and " cut " not in n["SPEED"]
    assert n["G_VERDICT"].startswith("A tie.") and n["G_RERUN"] == ""
    assert mayank_static._mcnemar(4, 0) == 0.125 and mayank_static._mcnemar(0, 0) == 1.0
    assert mayank_static._chance(0.125).startswith("small enough to be chance")
    assert mayank_static._chance(mayank_static._mcnemar(20, 8)).startswith("unlikely to be chance")


def test_while_the_story_plays_only_the_field_and_the_story_are_on_screen():
    """The working instruments (activity, counts, forms, legend, the input, the tools, the inspector, region tags) step
    back while the story plays, and, all but the inspector the visitor acts in, during the visitor's turn after it."""
    rule = lambda mode: re.search(rf"((?:body\.{mode} [^,{{]+,?\s*)+)\{{ opacity: 0 !important; pointer-events: none !important; \}}", PAGE)
    story, turn = rule("story"), rule("turn")
    assert story and turn
    for el in ("#ticker", "#status", "#forms", "#legendwrap", "#cmd", "#perf", "#brand .sub", "#labels .zone", "#inspector"):
        assert f"body.story {el}" in story.group(1), el
    for el in ("#ticker", "#status", "#forms", "#legendwrap", "#cmd", "#labels .zone"):
        assert f"body.turn {el}" in turn.group(1), el
    assert "body.turn #inspector" not in PAGE                      # the visitor's turn happens in it
    assert 'document.body.classList.add("turn")' in APP and 'document.body.classList.remove("turn")' in APP
    assert "plain ? plainTag(e, note, b)" in APP                    # and the labels say "67% sure", not "hypothesis · open"
