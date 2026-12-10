"""Week by week: how the person's thinking moved, from the records' own dates and titles, with no model. Checked against
the page and the app: weeks start on Monday, newest first, twelve at most; what was done is counted by the person's own
kinds of record, with what models wrote counted apart; the words come only from what the person asked or wrote (not
from work, and not from a model's arguments, counterexamples or assumptions), plurals folded and filler left out; what
was new is what no earlier week had; and the panel opens on W, closes on Esc, and opens a record in the field."""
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


def test_weeks_start_on_monday_newest_first_twelve_at_most():
    assert "d.setDate(d.getDate() - ((d.getDay() + 6) % 7))" in APP          # Monday
    w = fn("weeksOf")
    assert "function weeksOf(m, max = 12)" in w and "return out.reverse().slice(0, max);" in w
    assert "api(" not in w and "api(" not in fn("toggleWeeks")               # no model, no call: the records only


def test_a_models_words_are_never_counted_as_the_persons():
    doing = APP[APP.index("const WEEK_DOING = ["):APP.index("const THINK_KINDS")]
    assert '["models wrote", ["argument", "counter", "alternative", "assumption", "experiment"]]' in doing
    assert '["debated", ["debate"]], ["challenged", ["hypothesis"]]' in doing    # the person's own, not the model's turns
    think = APP[APP.index("const THINK_KINDS = new Set(["):]
    think = think[:think.index("]);")]
    for k in ("argument", "counter", "assumption", "alternative", "experiment", "commit", "task", "run", "agent"):
        assert f'"{k}"' not in think, k                                       # no model's text, and no merge lines
    assert "if (THINK_KINDS.has(m.entities[i].kind)) for (const t of new Set(titleWords(" in fn("weeksOf")


def test_the_words_are_particular_to_their_week_and_new_ones_are_new():
    w = fn("weeksOf")
    assert ".filter(([, n]) => n >= 2).map(([t, n]) => [t, n * Math.log(1 + N / df.get(t))])" in w   # two titles at least
    assert "filter(([t, n]) => n >= 2 && !seen.has(t))" in w and "fresh: k ? fresh.slice(0, 5) : []" in w
    assert 'const singular = w => /ies$/.test(w)' in APP and ".map(singular).filter(w => !STOPWORDS.has(w))" in APP
    assert "return !named.has(t) && named.add(t);" in w                    # one button per title


def test_the_panel_opens_on_w_closes_on_escape_and_opens_a_record():
    assert '<div class="panel" id="weeks" role="dialog" aria-label="Week by week: how your thinking moved"></div>' in HTML
    assert '<button id="weeksbtn" title="week by week (W)" aria-keyshortcuts="W" data-k="W">week by week</button>' in HTML
    assert 'else if (e.key === "w" || e.key === "W") toggleWeeks();' in APP
    assert 'e.target.closest("#assess, #calib, #weeks, #help, #talknotice, #kernel")' in APP and 'else if (dialog.id === "weeks") closeWeeks();' in APP
    t = fn("toggleWeeks")
    assert '<button data-id="${esc(m.entities[i].id)}">' in t and "const j = S.model.byId.get(b.dataset.id); if (j != null) select(j, { fly: true });" in t
    esc = APP[APP.index('  else if (e.key === "Escape") { if (TALK.on) endTalk();'):]
    assert 'if (KER.open) closeKernel(); if ($("#weeks").classList.contains("show")) closeWeeks();' in esc[:esc.index("\n")]   # wherever the focus is
    assert 'k("W", "week by week")' in APP and "body:has(#calib.show, #weeks.show," in HTML
