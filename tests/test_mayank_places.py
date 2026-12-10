"""Places: S keeps where you are, and "places" under "more" takes you back. Checked against the page and the app: a
place is the form, the camera's view and the record open there; going back sets the form without its own framing, flies
to the same view and opens the record if it is still shown (and says so if not); places are kept in this browser,
twelve at most, newest first, a demonstration's apart from your own; keeping one can be taken back (Cmd-Z); and one can
be forgotten."""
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


def test_a_place_is_the_form_the_view_and_the_record():
    keep = fn("keepPlace")
    assert "view: [c.theta, c.phi, c.radius, [...c.target]], record: sel ? sel.id : null" in keep
    assert "placesKeep([place, ...placesAll()])" in keep                                   # newest first
    assert 'canUndo(`Kept this place: “${name}”`' in keep                                   # keeping one can be taken back
    assert 'const PLACES_KEY = STATIC ? "mayank.places.demo" : "mayank.places", PLACES_MAX = 12;' in APP
    assert "localSet(PLACES_KEY, JSON.stringify(list.slice(0, PLACES_MAX)))" in APP


def test_going_back_flies_to_the_same_view_and_opens_the_record_if_it_is_there():
    go = fn("goPlace")
    assert "setForm(p.form, { frame: false })" in go                                       # not the form's own framing
    assert "R.camera.frame(theta, phi, radius, target," in go
    assert "its record is no longer shown" in go and "S.model.byId.get(p.record)" in go


def test_the_key_the_list_and_forgetting_one():
    assert 'else if (e.key === "s" || e.key === "S") keepPlace();' in APP
    assert '<div class="grp" id="placesgrp"><span class="caps">places</span><div class="row" id="places"></div></div>' in HTML
    render = fn("renderPlaces")
    assert 'aria-label="Forget the place ${esc(p.name)}"' in render and "None yet: press S to keep the place you are at." in render
    assert 'k("S", "keep this place (more → places)")' in APP
