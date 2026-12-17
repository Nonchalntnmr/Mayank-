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


def test_the_home_holds_the_question_four_intents_and_the_memory_promise():
    home = HTML[HTML.index('<div class="panel" id="home"'):HTML.index('<div class="panel" id="intent"')]
    assert "What could break your hypothesis?" in home and "MAYANK reads your notes for everything that could prove it wrong." in home
    assert 'id="home-in"' in home and 'const HOME = { open: false, intent: "test"' in APP   # the research question leads
    for intent, label in (("test", "Test a hypothesis"), ("explore", "Explore an idea"), ("challenge", "Challenge my thinking"),
                          ("build", "Build something")):
        assert f'data-intent="{intent}">{label}</button>' in home
    assert "You control what MAYANK remembers." in home and 'id="home-story"' in home
    assert 'id="homebtn"' in HTML and 'role="button"' in HTML                 # the wordmark goes home
    assert "body.home #ticker" in HTML and "body.home #inspector" in HTML      # the instruments step back meanwhile
    # so does the last thought's strip (back on Escape, replaced by a new thought) and the hands panel: nothing sits on the card
    assert "body.home #intent" in HTML and "body.home #tune" in HTML


def test_it_opens_on_arrival_but_not_for_a_link_straight_into_the_story_or_the_turn():
    start = APP[APP.index("window.__mayank.ready = true;"):APP.index("natCheck();")]
    assert "homeWire();" in start and 'if (!["#demo", "#try", "#test"].includes(location.hash) && !toAgents) homeOpen(true);' in start
    assert 'const toAgents = params.get("view") === "agents" && !STATIC;' in start   # `mayank cockpit` opens on the runs instead
    assert "if (open && asked) { if (story) stopStory(); if (TRY.on) tryRestore(true);" in HOME   # going home ends what was showing


def test_the_field_answers_the_thought_as_it_is_typed_and_letters_are_never_shortcuts_there():
    assert 'inp.addEventListener("input", homeLive);' in HOME and "homeSearch(v)" in HOME
    assert "S.search.set(i, s)" in HOME                                        # brighter and larger the closer
    assert 'document.addEventListener("keydown", e => {' in HOME and "inp.value += e.key; homeLive();" in HOME and "}, true);" in HOME


def test_a_hypothesis_test_in_the_demonstration_shows_a_recorded_one_and_calls_nothing():
    test = APP[APP.index("async function testHypothesis(text, opts = {}) {"):APP.index("async function homeGo(intent, text) {")]
    static = test[test.index("if (STATIC) {"):test.index("BREAKS.t0 = Date.now();")]
    assert "fetch(STATIC.invalidate)" in static and "api(" not in static and "return;" in static
    assert 'api("/v1/mayank/invalidate", { method: "POST"' in test                 # with ALTER: the governed route
    assert "Recorded once with" in APP and "This page cannot run a new test" in APP


def test_the_demonstration_starts_nothing_and_calls_no_model():
    build = HOME[HOME.index('if (intent === "build") {'):HOME.index("if (!top) {")]
    static = build[build.index("if (STATIC) {"):build.index("return;") + len("return;")]
    assert "nothing was started" in static and "startAmbition" not in static and "askMayank" not in static
    challenge = HOME[HOME.index('if (intent === "challenge") {'):HOME.index("const gathered = gatherAround(res.found);")]
    s2 = challenge[challenge.index("if (STATIC) {"):]
    s2 = s2[:s2.index("return;")]
    assert "tryWhatIf(e.id" in s2 and "challengeClaim" not in s2 and "Nothing is saved." in s2
    assert "words: this demonstration has no embedder" in HOME                 # how it found them, said


def test_with_alter_a_model_call_is_only_offered_behind_a_labelled_button():
    assert 'acts: [{ label: `argue against it (${MODEL_CALL()})`, go: () => challengeClaim(e.label) }]' in HOME
    assert 'acts: ask ? [{ label: `ask MAYANK (${MODEL_CALL()})`, go: () => askMayank(text) }] : []' in HOME
    calls = [line for line in HOME.splitlines() if ("challengeClaim(" in line or "askMayank(" in line) and "go: () =>" not in line]
    assert not calls, calls                                                     # never called outright from the home
    # the record's own buttons say so too, through the same words, and each still asks before it calls
    for label in ("challenge this", "two models debate it", "challenge again with this evidence", "interrogate this assumption on its own"):
        assert f"btn(`{label} (${{MODEL_CALL()}})`" in APP, label
    buttons = [line for line in APP.splitlines() if "btn(" in line and ("challengeClaim(" in line or "startDebate(" in line)]
    assert buttons and all("${MODEL_CALL()}" in line for line in buttons), buttons
    claim = APP[APP.index("function challengeClaim(claim) {"):APP.index("function challengeClaim(claim) {") + 600]
    debate = APP[APP.index("async function startDebate("):APP.index("async function startDebate(") + 400]
    assert "if (!confirm(" in claim and "if (!confirmModel()) return;" in debate
    evidence = APP[APP.index("btn(`challenge again with this evidence"):][:400]
    interrogate = APP[APP.index("btn(`interrogate this assumption on its own"):][:300]
    assert "if (!confirm(" in evidence and "if (!confirmModel()) return;" in interrogate


def test_a_build_never_says_it_started_something_that_will_not_start():
    build = HOME[HOME.index("async function homeBuild("):HOME.index("async function homeGo(")]
    assert "if (!use) {" in build and "Nothing has started yet." in build and "Which project is this for?" in build
    assert "acts: projects.slice(0, 8).map(p => ({ label: trunc(p.label, 36), go: () => homeBuild(text, null, p.id) }))" in build
    assert build.index("if (!use) {") < build.index("Starting an ambition run")    # what is needed is said before anything is claimed
    assert "fail: msg => intentStrip({" in build and "Nothing was started. ${msg}" in build   # a failed start replaces "starting"
    go = HOME[HOME.index('if (intent === "build") {'):HOME.index("if (!top) {")]
    assert "Starting an ambition run" not in go and "homeBuild(text," in go


def test_the_question_to_think_about_has_a_place_to_answer_that_goes_nowhere():
    strip = HOME[HOME.index("function intentStrip(h) {"):HOME.index("function hintOnce(")]
    assert 'id="think-in"' in strip and "h.think" in strip and "It is never sent anywhere" in strip
    assert 'think.addEventListener("keydown", e => { if (e.key === "Escape") think.blur(); e.stopPropagation(); })' in strip
    for line in HOME.splitlines():
        assert "what would it take to change your mind?\", note: true" not in line   # no unanswerable prompt is left as a note
    assert "api(" not in strip and "fetch(" not in strip and "localSet(" not in strip      # what is typed there is kept nowhere


def test_a_lookup_answers_the_lookup_and_the_what_if_is_a_labelled_choice():
    sure = HOME[HOME.index('} else if (key === "sure") {'):HOME.index("} else {\n    S.search = new Map(set.map(i => [i, i === top ? 1 : 0.75]))")]
    static = sure[sure.index("if (STATIC) {"):sure.index("return;")]
    assert "tryWhatIf(e.id" in static and "go: () => tryWhatIf(e.id" in static          # only behind a click
    assert "what if a strong fact went against it? (a what-if, nothing is saved)" in static
    assert "\n      tryWhatIf(" not in static


def test_each_intent_says_what_it_does_once_chosen():
    assert 'id="home-does"' in HTML and "#home .does" in HTML
    for intent in ("explore", "challenge", "build"):
        assert f"  {intent}: " in HOME[HOME.index("const HOME_DOES"):HOME.index("function homeIntent")]
    assert "$(\"#home-does\")" in HOME and "does.textContent" in HOME


# ---- the front door, after the 39 walks (reviewers 12, 13, 14, 24, 37)
def test_run_is_a_visible_button_and_empty_on_the_demonstration_opens_the_recorded_test():
    home = HTML[HTML.index('<div class="panel" id="home"'):HTML.index('<div class="panel" id="intent"')]
    assert '<button id="home-run" class="primary run">Run</button>' in home and 'aria-label="Mode: what Run does with it"' in home
    run = APP[APP.index("function homeRun("):APP.index("function homeEarly(")]
    assert "if (!text && STATIC && intent === \"test\" && STATIC.invalidate)" in run and "testHypothesis(RECORDED_EXAMPLE, { typed: false })" in run
    assert "Write it in the box first, then press Run." in run                  # never a press that silently does nothing
    assert '$("#home-run").onclick = () => homeRun();' in HOME and "homeRun(HOME.intent, inp.value)" in HOME   # Enter does what Run does


def test_the_demonstration_says_run_opens_a_recorded_test_not_a_new_one():
    assert "This demonstration cannot run a new test. Run opens a test recorded once with a real model" in APP
    render = APP[APP.index("function renderBreaks("):APP.index("async function playWatch(")]
    assert 'class="closest" role="note"' in render and "Nothing recorded matches what you typed." in render
    assert "Not a test of what you typed." in render and render.index("${closest}") < render.index("<h3>")   # first, above the title
    assert 'matched: same ? "same" : best.n > 0' in APP                           # only the same words count as the same test


def test_the_front_door_is_drawn_before_the_field_and_a_run_pressed_meanwhile_is_kept():
    early = APP[APP.index("function homeEarly() {"):APP.index("async function homeGo(")]
    assert "if (!STATIC || PRIVATE || HOME.open" in early and 'HOME.pending = { intent: HOME.intent, text: inp.value };' in early
    assert APP.index("homeEarly();\nstart();") > 0
    start = APP[APP.index("window.__mayank.ready = true;"):APP.index("natCheck();")]
    assert "if (HOME.pending) {" in start and "homeRun(p.intent, p.text)" in start


def test_the_open_test_is_the_main_view_and_takes_the_focus():
    panel = APP[APP.index("function breaksPanel(html) {"):APP.index("function breakRow(")]
    assert 'document.body.classList.add("testing")' in panel and 'document.body.classList.remove("testing")' in panel
    assert "h.focus({ preventScroll: true })" in panel and 'el.setAttribute("aria-labelledby", "breaks-h")' in panel
    assert "BREAKS.ret" in panel                                                   # focus goes back where it was on close
    assert "body.testing #gl { opacity: .35; }" in HTML and "body.testing #forms" in HTML and "body.testing #legendwrap" in HTML


def test_touch_targets_are_at_least_44px():
    css = HTML[HTML.index("@media (max-width: 800px), (pointer: coarse) {"):]
    css = css[:css.index("\n}\n")]
    for sel in ("#tray button", "#mic", "#breaks button", "#home .intents button", "#home .starters button", "#brandlinks a::after"):
        assert sel in css, sel
    assert css.count("44px") >= 6 and "#home .run" in HTML and "min-height: 48px" in HTML
