"""The six-step demonstration opens over the field and restores it on exit."""
import re
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
APP = (DASH / "mayank-app.js").read_text()
PAGE = (DASH / "mayank.html").read_text()


def fn(name):
    """The source of one top-level function of the app, up to the next top-level declaration."""
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


STORY = re.search(r"const STORY = \[(.*?)\n\];", APP, re.S).group(1)
STEPS = re.findall(r'\{ form: "([a-z]+)", text: "([^"]+)"', STORY)


def test_the_six_steps_start_with_the_decision_and_offer_a_local_what_if():
    assert len(STEPS) == 6
    assert "69 percent to 18 percent" in STEPS[0][1]
    assert 'act: "whatif"' in STORY and 'data-s="try"' in STORY


def test_every_way_on_takes_it_back_and_the_talk_starts_over_the_field():
    undo = fn("storyUndo")
    assert "if (story.gather) { story.gather = false; if (GATHER.on) putBack(); S.search = new Map(); updateState(); }" in undo
    assert undo.index("if (next && next.keep) return;") < undo.index("if (story.gather)")
    assert "storyUndo();" in fn("stopStory") and "storyUndo();" in fn("storyEnd")
    assert "body.story #inspector, body.story #putback { opacity: 0 !important; pointer-events: none !important; }" in PAGE
    assert "if (HOME.open) homeOpen(false);" in fn("startStory")
