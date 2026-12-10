"""The narrated demonstration's fourth step: ask, and what it knows comes to you. Checked against the source: the step
follows "arranged by meaning" on the same form, says how the distance reads, and gathers the field around its question
with the home's own gathering and search (a demonstration's, by words, in the browser); the next step, going back
past it and closing the story each take it back with the lit search; the floating put-back stays out of the talk;
and starting the talk closes the home's card, which otherwise covered the field for the whole story."""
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


def test_the_fourth_step_asks_and_the_field_comes_to_the_question():
    forms = [f for f, _ in STEPS]
    k = next(i for i, (_, t) in enumerate(STEPS) if t.startswith("Ask it about anything"))
    assert k == 3 and forms[k] == forms[k - 1] == "constellation"           # right after "arranged by meaning"
    assert "The closer something is to the question, the nearer the centre it sits." in STEPS[k][1]
    assert 'act: "gather", quote: "Ask, and it comes to you." },' in STORY
    acts = re.search(r"const STORY_ACTS = \{(.*?)\n\};", APP, re.S).group(1)
    assert "  gather: () => { storyGather(); }," in acts
    go = fn("storyGather")
    assert "homeSearch(STORY_THOUGHT)" in go and "if (gatherAround(res.found)) { gatherFrame(); story.gather = true; }" in go
    assert "if (!res || !story || story.i !== at) return;" in go                 # the talk moved on while it looked
    assert 'const STORY_THOUGHT = "Does tree canopy cool a street?";' in APP


def test_every_way_on_takes_it_back_and_the_talk_starts_over_the_field():
    undo = fn("storyUndo")
    assert "if (story.gather) { story.gather = false; if (GATHER.on) putBack(); S.search = new Map(); updateState(); }" in undo
    assert undo.index("if (next && next.keep) return;") < undo.index("if (story.gather)")
    assert "storyUndo();" in fn("stopStory") and "storyUndo();" in fn("storyEnd")
    assert "body.story #inspector, body.story #putback { opacity: 0 !important; pointer-events: none !important; }" in PAGE
    assert "if (HOME.open) homeOpen(false);" in fn("startStory")
