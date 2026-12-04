"""The public MAYANK site (scripts/mayank_static.py): link previews, the links out, the why page, the
guided demo and its media. Offline: the build uses demonstration data and the hashing embedder."""

import json
import re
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
    assert config["links"] == {"why": "/why.html",
                               "install": "https://github.com/Nonchalntnmr/Mayank-/blob/main/docs/release/INSTALL.md",
                               "source": "https://github.com/Nonchalntnmr/Mayank-"}


def test_the_why_page_says_what_is_real_and_what_is_not(site):
    why = (site / "why.html").read_text()
    assert "@@" not in why                                # every placeholder was filled
    for said in ("This site uses made-up data", "not yet validated by other people", "the human pilot has not run",
                 "No claim that it beats using a model directly", "CONDITIONAL", f"({VERSION})", "no cookies"):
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
    assert 40 <= sum(f["seconds"] for f in man["files"]) <= 90       # the demo is about a minute


def test_a_changed_caption_drops_the_voice():
    """The voice never says words the page no longer shows: one changed caption, and the narration is out."""
    first = narrate.captions(APP)[0]
    assert narrate.current(SITE / "voice", APP) is not None
    assert narrate.current(SITE / "voice", APP.replace(first, first + " And more.", 1)) is None


def test_the_build_carries_the_voice(site):
    config = json.loads(re.search(r"window\.MAYANK_STATIC = (\{.*?\});</script>", (site / "index.html").read_text()).group(1))
    steps = len(narrate.captions(APP)) - 1
    assert config["voice"]["steps"] == [f"/static/voice/{i + 1}.m4a" for i in range(steps)]
    assert config["voice"]["end"] == "/static/voice/end.m4a"
    assert sorted(p.name for p in (site / "static" / "voice").iterdir()) == sorted(narrate.files(steps + 1))


def test_the_demo_visits_every_form_and_shows_each_ones_mathematics():
    forms = set(re.findall(r'"([a-z]+)"', re.search(r"export const FORMS = \[([^\]]+)\]", (DASH / "mayank-forms.js").read_text()).group(1)))
    story = re.search(r"const STORY = \[(.*?)\n\];", APP, re.S).group(1)
    steps = re.findall(r'\{ form: "([a-z]+)", text: "[^"]+",\s*math: ', story)
    assert len(steps) == len(re.findall(r'\{ form: "', story)), "every step shows its mathematics"
    assert set(steps) == forms, f"the demo leaves out {sorted(forms - set(steps))}"
    for act in re.findall(r'act: "([a-z]+)"', story):          # every action is one the demo knows how to do and undo
        assert act == "timelapse" or f'if (what === "{act}")' in APP, act
