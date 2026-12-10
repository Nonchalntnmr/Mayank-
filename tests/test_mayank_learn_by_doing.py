"""MAYANK teaches by being used, not by a tour. Checked against the page and the app: the home offers three questions
that need no typing, each answered from the records' own structure (no model, no search, nothing invented), offered
only when something answers it, and naming no record on the home itself; and one line, once, right after the first
time a person clicks a record, changes the form or gets an answer, never over the narrated story."""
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


def test_the_home_offers_three_questions_under_the_intents():
    home = HTML[HTML.index('<div class="panel" id="home"'):HTML.index('<div class="panel" id="intent"')]
    assert home.index('class="intents"') < home.index('id="home-starters"') < home.index('id="home-mem"')
    assert '<div class="starters" id="home-starters" role="group" aria-label="Or start from a question the records answer"></div>' in home
    assert "#home .starters:empty { display: none; }" in HTML                     # nothing to answer: no row at all
    for mine, demo in (("What am I working on?", "What is being worked on here?"), ("What am I most sure of?", "What is held most surely here?"),
                       ("Where do my records disagree?", "Where do these records disagree?")):
        assert f'mine: "{mine}", demo: "{demo}"' in APP
    assert "homeIntent(HOME.intent); homeStarters();" in fn("homeOpen")


def test_each_question_is_answered_from_the_records_own_structure():
    sets = fn("starterSets")
    assert 'AMBITION_KINDS.includes(e.kind) && !CLOSED.has(String(e.status || "").toLowerCase())' in sets   # still open
    assert "if (b && b.effective != null && !b.resolution) sure.push(i);" in sets                           # held, not settled
    assert 'if (l.rel === "contradicts") for (const i of [l.ai, l.bi])' in sets                           # both sides of each
    assert "beliefOf(y).effective - beliefOf(x).effective" in sets                                         # most sure first
    for word in ("api(", "fetch(", "askMayank", "runSearch", "homeSearch"):
        assert word not in sets and word not in fn("homeStart")                     # no model, no search: the records only


def test_a_question_nothing_answers_is_not_offered_and_the_home_names_no_record():
    st = fn("homeStarters")
    assert "STARTERS.filter(s => sets[s.key].length)" in st
    assert "esc(STATIC ? s.demo : s.mine)" in st                                   # a demonstration's records are not "mine"
    assert ".label" not in st and "S.model.entities" not in st                     # what shows is chosen by the click


def test_each_answer_says_what_was_done():
    go = fn("homeStart")
    assert "still open, and lit." in go and "The one with the most relations," in go
    assert 'go: () => tryWhatIf(e.id, "contradicts", "strong")' in go and "nothing is saved" in go                 # a demonstration
    assert 'acts: [{ label: "argue against it (a routed model call)", go: () => challengeClaim(e.label) }]' in go   # with ALTER
    assert "pair${sets.pairs === 1 ? \"\" : \"s\"} of records contradict each other" in go
    assert go.count("select(top, { fly: true });") == 4      # each answer opens its record (the demo too: the what-if is a choice)


def test_learning_by_doing_one_line_once_right_after_the_first_time():
    once = fn("hintOnce")
    assert "if (seen.includes(key) || SMALL || story) return;" in once
    assert 'localSet("mayank.hints", JSON.stringify([...seen, key]))' in once     # once: remembered in this browser
    assert 'else { select(drag.hit); if (drag.hit >= 0) hintOnce("inspect", "Why it is here, and what it rests on.' in APP
    form = 'hintOnce("form", "The same records, arranged another way. Keys 1 to 0 switch between the ten forms.");'
    assert APP.count(form) == 2                                                    # a form's button, and its key
    assert 'hintOnce("answer", "“light what it drew on” makes the records sent with the question glow.");' in fn("askMayank")
    assert '<button id="ans-show">light what it drew on</button>' in fn("showAnswer")   # the line names a real button
