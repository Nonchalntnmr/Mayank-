"""MAYANK's home: what's on your mind? The first thing the page shows is an invitation to think, with three things to
do with a thought, and it says only what it did. Checked against the page and the app: what the home holds, that it
opens on arrival (not for a link straight into the story or the visitor's turn), that the field answers the thought as
it is typed, that a typed letter is never a shortcut while it is open, that in the static demonstration nothing is
started or sent to a model, and that with ALTER a model call is only ever offered behind a labelled button."""
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
HTML = (DASH / "mayank.html").read_text()
APP = (DASH / "mayank-app.js").read_text()
HOME = APP[APP.index("// ---------------------------------------------------------------- home: what's on your mind?"):APP.index("// for automated checks (and the curious)")]


def test_the_home_holds_the_question_three_intents_and_the_memory_promise():
    home = HTML[HTML.index('<div class="panel" id="home"'):HTML.index('<div class="panel" id="intent"')]
    assert "What's on your mind?" in home and "Bring a thought, a problem, or something you want to understand." in home
    assert 'id="home-in"' in home and "Start with anything" in home
    for intent, label in (("explore", "Explore an idea"), ("challenge", "Challenge my thinking"), ("build", "Build something")):
        assert f'data-intent="{intent}">{label}</button>' in home
    assert "You control what MAYANK remembers." in home and 'id="home-story"' in home
    assert 'id="homebtn"' in HTML and 'role="button"' in HTML                 # the wordmark goes home
    assert "body.home #ticker" in HTML and "body.home #inspector" in HTML      # the instruments step back meanwhile
    # so does the last thought's strip (back on Escape, replaced by a new thought) and the hands panel: nothing sits on the card
    assert "body.home #intent" in HTML and "body.home #tune" in HTML


def test_it_opens_on_arrival_but_not_for_a_link_straight_into_the_story_or_the_turn():
    start = APP[APP.index("window.__mayank.ready = true;"):APP.index("natCheck();")]
    assert "homeWire();" in start and 'if (!["#demo", "#try"].includes(location.hash)) homeOpen(true);' in start
    assert "if (open && asked) { if (story) stopStory(); if (TRY.on) tryRestore(true);" in HOME   # going home ends what was showing


def test_the_field_answers_the_thought_as_it_is_typed_and_letters_are_never_shortcuts_there():
    assert 'inp.addEventListener("input", homeLive);' in HOME and "homeSearch(v)" in HOME
    assert "S.search.set(i, s)" in HOME                                        # brighter and larger the closer
    assert 'document.addEventListener("keydown", e => {' in HOME and "inp.value += e.key; homeLive();" in HOME and "}, true);" in HOME


def test_the_demonstration_starts_nothing_and_calls_no_model():
    build = HOME[HOME.index('if (intent === "build") {'):HOME.index("if (!top) {")]
    static = build[build.index("if (STATIC) {"):build.index("return;") + len("return;")]
    assert "nothing was started" in static and "startAmbition" not in static and "askMayank" not in static
    challenge = HOME[HOME.index('if (intent === "challenge") {'):HOME.index("select(top.i, { fly: true });                         // explore")]
    s2 = challenge[challenge.index("if (STATIC) {"):]
    s2 = s2[:s2.index("return;")]
    assert "tryWhatIf(e.id" in s2 and "challengeClaim" not in s2 and "Nothing is saved." in s2
    assert "words: this demonstration has no embedder" in HOME                 # how it found them, said


def test_with_alter_a_model_call_is_only_offered_behind_a_labelled_button():
    assert 'acts: [{ label: "argue against it (a routed model call)", go: () => challengeClaim(e.label) }]' in HOME
    assert 'acts: ask ? [{ label: "ask MAYANK (a routed model call)", go: () => askMayank(text) }] : []' in HOME
    calls = [line for line in HOME.splitlines() if ("challengeClaim(" in line or "askMayank(" in line) and "go: () =>" not in line]
    assert not calls, calls                                                     # never called outright from the home
