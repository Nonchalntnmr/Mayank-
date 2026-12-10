"""Cognitive replay: how a belief came to be, step by step, from its own history. Checked against the app: each step is
a record the server kept when it happened (what the belief was after the change, when, and what made it change), with
nothing recomputed in the page; a change that came from beliefs it rests on names them, one click from the field; the
step being replayed is ringed on the belief's line; the step survives the panel being drawn again; and under reduced
motion it moves a step a press."""
import re
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
HTML = (DASH / "mayank.html").read_text()
APP = (DASH / "mayank-app.js").read_text()


def fn(name):
    """The source of one top-level function of the app, up to the next top-level declaration."""
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


def test_each_step_is_the_servers_own_record():
    draw = fn("replayDraw")
    assert "const hist = b.history, k = Math.max(0, Math.min(hist.length - 1, REPLAY.k)), x = hist[k];" in draw
    assert "<b>${pct(x.effective)}</b> · ${esc(when(x.ts))} · ${esc(causeText(x.cause))}" in draw
    assert "api(" not in draw                                                  # nothing fetched or recomputed
    assert "const via = (x.via || []).filter(id => id !== e.id);" in draw and 'data-go="${esc(id)}"' in draw


def test_the_step_is_ringed_and_survives_a_redraw():
    assert '`<circle data-k="${k}"${k === at ? \' class="on"\' : ""} cx=' in APP           # by step, not by position
    assert 'spark.querySelectorAll("circle[data-k]").forEach(c => c.classList.toggle("on", +c.dataset.k === k));' in fn("replayDraw")
    assert "sparkline(b.history, REPLAY.bid === e.id ? REPLAY.k : -1)" in APP
    assert "if (b && REPLAY.bid === e.id) replayDraw(e, b);" in APP
    assert "svg.spark circle.on {" in HTML


def test_it_is_offered_only_with_more_than_one_step_and_respects_reduced_motion():
    assert '${hist.length > 1 ? `<button id="b-replay">replay how it came to be</button><div id="b-replay-box"></div>` : ""}' in APP
    draw = fn("replayDraw")
    assert "if (REDUCED.matches) { go(1); return; }" in draw and "1400" in draw
    assert 'aria-label="The step before"' in draw and 'aria-label="The step after"' in draw and 'class="step" aria-live="polite"' in draw
