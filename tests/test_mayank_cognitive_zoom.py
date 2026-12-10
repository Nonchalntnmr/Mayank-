"""Cognitive zoom: the closer the camera, the finer the grain. Checked against the app: three levels measured against
each form's own framing, with a margin so a level does not flicker at its edge; far out the regions are named, closer
in more records and fewer regions, close in no regions but the form's own and, at the centre, a line of what a record
rests on or what argues against it, read from its own links; and the labels' layout still keeps every box apart."""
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


def test_the_level_is_measured_against_the_forms_own_framing_with_a_margin():
    z = fn("zoomLevel")
    assert "R.camera.radius / Math.max(0.1, frameFor(S.form)[2])" in z
    assert 'z >= ZOOM_AT.mid ? "far" : z >= ZOOM_AT.near ? "mid" : "near"' in z
    assert "+ ZOOM_MARGIN) return was;" in z                       # stepping back out waits past the edge
    assert "const ZOOM_AT = { mid: 0.72, near: 0.42 }, ZOOM_MARGIN = 0.04;" in APP


def test_closer_in_more_records_are_named_and_fewer_regions():
    lab = fn("renderLabels")
    assert "more = { far: 1, mid: 2, near: 3 }[zl];" in lab and "Math.min(24, capBase * more)" in lab
    assert 'zoneCap = zl === "far" ? (small ? 12 : 40) : zl === "mid" ? 6 : 12;' in lab
    assert 'if (zl === "near" && !z.keep) continue;' in lab          # close in, only the form's own names stay
    cands = fn("labelCandidates")
    assert 'if (LAB.zoom !== "far") {' in cands and "Math.hypot(x - W / 2, y - H / 2)" in cands   # the centre of the view


def test_close_in_a_record_at_the_centre_says_what_it_rests_on_from_its_own_links():
    deep = fn("deepLine")
    assert "foundations(i, 1).tree" in deep and "rests on “" in deep
    assert 'm.inn[i].filter(l => l.rel === "contradicts").length' in deep and "argued against by" in deep
    assert "api(" not in deep and "ask" not in deep                  # no model: the links only
    lab = fn("renderLabels")
    assert 'zl === "near" && Math.abs(x - W / 2) < 0.3 * W && Math.abs(y - H / 2) < 0.3 * H' in lab
    assert "(deep ? T.deepH - T.h : 0) + 2" in lab and "textW(deep, T.deepPx)" in lab   # its box measured, like the rest
    assert ".lab em { display: block; font-style: normal; font-size: var(--t-data);" in HTML


def test_the_story_and_the_visitors_turn_keep_their_calm():
    z = fn("zoomLevel")
    assert 'if (story || document.body.classList.contains("turn")) return "far";' in z
    assert z.index('return "far";') < z.index("R.camera.radius")              # before any distance is read
