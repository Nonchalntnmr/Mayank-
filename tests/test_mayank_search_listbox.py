"""The search results are a listbox the search box controls, so a screen reader hears which result is chosen. axe had
reported aria-required-children (critical) on the open list: a listbox whose rows were not options. Checked against the
page and the app: every row is an option (the empty and error rows disabled), the chosen one aria-selected and pointed at
by the box's aria-activedescendant, and the box says whether the list is open."""
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
HTML = (DASH / "mayank.html").read_text()
APP = (DASH / "mayank-app.js").read_text()


def test_every_row_is_an_option_and_the_chosen_one_is_selected():
    assert '<div class="panel" id="cmdout" role="listbox" aria-label="Search results"></div>' in HTML
    assert APP.count('role="option" id="res-${k}" aria-selected="${k === resultSel}"') == 2       # a record, and "ask MAYANK"
    assert 'role="option" aria-disabled="true" aria-selected="false" style="color:var(--ink3)">nothing close' in APP
    assert '<div class="r" role="option" aria-disabled="true" aria-selected="false">${esc(err.message)}</div>' in APP


def test_the_box_is_a_combobox_that_names_the_chosen_option():
    assert 'id="q" autocomplete="off" spellcheck="false" placeholder="Type instead" role="combobox" aria-controls="cmdout" aria-autocomplete="list" aria-expanded="false"' in HTML
    assert 'q.setAttribute("aria-activedescendant", sel.id)' in APP and 'q.setAttribute("aria-expanded", "true")' in APP
    assert 'const hideOut = () => { out.classList.remove("show"); q.setAttribute("aria-expanded", "false"); q.removeAttribute("aria-activedescendant"); };' in APP
    assert 'out.classList.add("show")' not in APP.replace('const showOut = () => { out.classList.add("show");', "")   # every opening goes through showOut
    assert 'out.classList.remove("show")' not in APP.replace('const hideOut = () => { out.classList.remove("show");', "")
