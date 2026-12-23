"""MAYANK's page is organised around five sections: NOW (what needs the person), MIND (hypotheses and the record of
one), INTENTIONS, AUTHORITY and CAPTURE; the field and its forms stay as Explore. Static checks of the page:
- the five sections exist with accessible names, and Explore is still there;
- the record view reads the fields of contract mayank/1 and posts to the routes in docs/MAYANK_API_V1.md;
- the recorded demonstration and the person's own workspace are told apart by a badge;
- the retraction check has an entry point;
- the 22 December result is disclosed plainly, and no indicator suggests activity that is not happening."""
import re
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
APP = (DASH / "mayank-app.js").read_text()
HTML = (DASH / "mayank.html").read_text()


def fn(name: str) -> str:
    return re.search(rf"\n(?:async )?function {name}\(.*?\n\}}", APP, re.S).group(0)


def test_the_five_sections_exist_with_accessible_names_and_explore_stays():
    assert '<nav id="sections" aria-label="MAYANK sections">' in HTML
    for sec in ("now", "mind", "intentions", "authority", "capture"):
        assert f'data-sec="{sec}" id="secbtn-{sec}" aria-controls="workspace"' in HTML
        assert re.search(rf'<section id="sec-{sec}" class="wssec" aria-labelledby="h-{sec}" hidden><h2 id="h-{sec}"', HTML)
    assert 'id="sec-explore"' in HTML and 'aria-pressed="true"' in HTML
    assert '<div class="panel" id="workspace" role="region" aria-label="MAYANK workspace" hidden>' in HTML
    assert 'aria-label="Close the section and go back to Explore (Esc)"' in HTML
    # the field, its forms and its tray are still there, behind Explore
    assert '<canvas id="gl"' in HTML and '<nav id="forms" aria-label="Forms">' in HTML
    assert 'const SECTION_IDS = ["now", "mind", "intentions", "authority", "capture"];' in APP
    assert 'e.key === "Escape"' in fn("sectionsInit") and "secClose()" in fn("sectionsInit")


def test_the_record_view_reads_contract_mayank_1():
    rec = fn("secRecord")
    for field in ("r.hypothesis", "r.versions", "r.assumptions", "r.assumptions_unknown", "r.objections", "r.answered", "r.support",
                  "r.history", "r.test", "r.contract", "t.unread", "t.unjudged", "t.unverified", "t.uncovered", "x.was", "x.status"):
        assert field in rec, field
    for field in ("o.sha256", "o.file", "o.why", "o.assumption_status", "o.strength", "o.state", "o.decisions"):
        assert field in rec, field
    assert '"mayank/1"' in rec and "Test again" in rec and "secMC()" in rec          # labelled as a model call
    assert "secDecideForm" in rec and "data-assume=\"confirm\"" in rec and "data-assume=\"restore\"" in rec
    wire = fn("secWire")
    assert "/v1/mayank/watches/${encodeURIComponent(b.dataset.w)}/alerts/${encodeURIComponent(b.dataset.o)}/decision" in wire
    assert "/assumptions/${encodeURIComponent(b.dataset.a)}" in wire and "/assumptions`" in wire and "/retest`" in wire
    assert 'decision: b.dataset.decision, why,' in wire and "Say why" in wire          # reasons are required
    assert '{ action: b.dataset.assume,' in wire
    assert "/v1/mayank/watches/${encodeURIComponent(w.id)}" in fn("secRecords")
    now = fn("secNow")
    assert 'o.state === "open" || o.state === "reopened"' in now and "STRENGTH_RANK" in now
    for part in ("o.text", "o.file", "o.strength", "r.hypothesis", "data-inspect", "data-decide-open", "/v1/mayank/beliefs/due", "awaiting_approval"):
        assert part in now, part


def test_the_other_sections_use_existing_endpoints_and_say_where_there_is_none():
    assert '"/v1/projects"' in fn("secIntentions") and "alter goals list" in fn("secIntentions") and "no list endpoint" in fn("secIntentions")
    auth = fn("secAuthority")
    for route in ("/v1/autonomy", "/v1/consent", "/v1/tasks", "/v1/audit"):
        assert route in auth
    assert "No endpoint lists permissions per tool" in auth
    cap = fn("secCapture")
    assert "Leaves this machine" in cap and "voicePrivacy()" in cap and "remember this note" in cap
    assert '"/v1/memory", "POST"' in fn("secWire")


def test_the_demonstration_and_the_workspace_are_told_apart():
    assert '<div id="wsbadge" role="status"></div>' in HTML
    badge = fn("secBadge")
    assert "Recorded demonstration · made-up data" in badge and "Your workspace" in badge and "STATIC" in badge
    assert "Private demonstration · made-up data" in badge
    assert "#wsbadge.demo" in HTML and "#wsbadge.workspace" in HTML
    for name in ("secNow", "secMind", "secIntentions", "secAuthority"):
        assert "if (STATIC) return" in fn(name)              # the demonstration reads no server and invents no data


def test_first_run_guides_into_one_hypothesis_workflow():
    first = re.search(r"const secFirstRun = .*?</div></div>`;", APP, re.S).group(0)
    assert "Put it under watch" in first and "Test it once" in first and "Come back to Mind" in first
    assert "secFirstRun()" in fn("secNow") and "secFirstRun()" in fn("secMind")
    assert '"/v1/mayank/watches", "POST", { hypothesis: text }' in fn("secWire") and "testHypothesis(text)" in fn("secWire")


def test_the_retraction_check_has_an_entry_point():
    assert 'id="retract"' in APP and "Retraction check" in APP
    assert "/v1/mayank/retractions" in fn("retractBlock") and "retractions/check" in fn("retractBlock")
    assert 'name === "mind" && $("#retract")) retractBlock()' in fn("secWire")
    assert "Open the retraction check" in fn("secMind") and '"/check.html"' in fn("secMind")      # the public site's page


def test_the_december_22_result_is_disclosed_plainly():
    text = re.search(r"const DISCLOSURE = `(.*?)`;", APP, re.S).group(1)
    for part in ("pre-registered", "ordinary retrieval (RAG)", "14 held-out scenarios × 3 runs", "88%", "18%", "$0.36", "91%", "21%", "$1.03",
                 "not significant", "the watch is not better than ordinary retrieval", "experiments/watch/RESULTS.md"):
        assert part in text, part
    assert 'id="resultbtn"' in HTML and 'id="disclosure"' in HTML and "brand-results" in APP
    assert "DISCLOSURE" in fn("secMind") and "${DISCLOSURE}" in APP.split("const secTail")[1].split("\n")[0]


def test_no_indicator_suggests_activity_or_certainty_without_data():
    assert '<span id="livetext">connecting</span>' not in HTML and "not connected yet" in HTML
    assert "animation: pulse" not in re.search(r"#status \.dot\.on \{[^}]*\}", HTML).group(0)      # a pulse would suggest activity
    assert 'setLive(true, "live")' not in APP and "live · audit" not in APP
    assert "if (!opts.replay && !opts.sample)" in fn("onEvent")                                 # a recorded event moves nothing
    assert "nothing here is happening now" in fn("staticChrome")
    assert "not continuously" in fn("showWatches") and "as MAYANK finds it" not in APP


def test_now_shows_what_only_your_own_reasons_kept_quiet_and_lets_you_reopen_it():
    """A threat muted only by the person's own earlier reasons is listed in Now (a reason is not evidence), with a
    reason box and a reopen that posts to the reopen route."""
    js = (DASH / "mayank-app.js").read_text()
    assert "Kept quiet only by your own earlier reasons" in js and "by_your_reasons" in js
    assert "/reopen`" in js and "data-reopen-why" in js


def test_the_record_shows_what_you_expected_and_lets_you_stop_with_an_outcome():
    """Parity with the terminal: prediction and outcome in Mind, a late prediction marked after results, stop with
    held or failed, and 'what would change your mind' in the decision form."""
    js = (DASH / "mayank-app.js").read_text()
    assert "What you expected" in js and "given before any result" in js and "/prediction`" in js
    assert 'data-outcome="held"' in js and 'data-outcome="failed"' in js and "outcome: b.dataset.outcome" in js
    assert "data-unless" in js and "...(unless ? { unless } : {})" in js
