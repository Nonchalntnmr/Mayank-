"""What can be taken back in MAYANK offers to be, and what cannot says so first. Checked against the app: every undo is
the action's own inverse, offered only where it puts back exactly what the server held (a pin, a retraction, a paused
or resumed run, Stop-all, a rests-on link, a resolve-by date that can still be set, a confidence said before, a model's
proposal accepted or set aside, evidence just added); the toast carries it and Cmd-Z (Ctrl+Z) takes back the last, up
to ten; and a one-way action (a denial, a cancellation, setting aside your own evidence) asks for a second click."""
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


def test_an_undo_is_kept_in_order_and_taken_back_by_its_inverse():
    assert "UNDO.push({ label, inverse }); if (UNDO.length > 10) UNDO.shift();" in fn("canUndo")
    last = fn("undoLast")
    assert "const u = UNDO.pop();" in last and "await u.inverse();" in last and "Could not undo" in last
    assert "<button class=\"undo\" type=\"button\">undo (${MODKEY}Z)</button>" in fn("toastUndo")
    keys = APP[APP.index('document.addEventListener("keydown", e => {'):]
    z = keys.index('(e.key === "z" || e.key === "Z") && !STATIC) { e.preventDefault(); undoLast(); return; }')
    assert keys.index('["TEXTAREA", "INPUT", "SELECT"].includes(e.target.tagName)) return;') < z   # text keeps its own undo
    assert z < keys.index("if (e.metaKey || e.ctrlKey || e.altKey) return;")


def test_each_inverse_puts_back_exactly_what_was_there():
    acts = fn("actions")
    assert 'mem(`pin?pinned=${!pinned}`), mem(`pin?pinned=${pinned}`)' in acts
    assert 'actUndo("Retracted: no longer used, still here to read", mem("retract"), mem("restore"))' in acts
    assert 'actUndo("Restored: in use again", mem("restore"), mem("retract"))' in acts
    assert 'e.status === "running" ? actUndo("Run: paused", run("pause"), run("resume"))' in acts   # only if it changed
    assert 'e.status === "paused" ? actUndo("Run: resumed", run("resume"), run("pause"))' in acts
    assert 'actUndo("Stop-all is on", () => api("/v1/autonomy/halt", { method: "POST" }), () => api("/v1/autonomy/resume", { method: "POST" }))' in APP


def test_a_belief_is_taken_back_only_where_its_server_allows_it():
    panel = APP[APP.index('  const bid = e.id, conf = $("#b-conf");'):APP.index("function arithmeticHtml(")]
    assert 'const dateBack = !prevBy || prevBy >= today ? [bpath(bid, "/resolve_by"), { date: prevBy }, "PUT"] : null;' in panel
    assert 'prevP != null ? [bpath(bid, "/confidence"), { p: prevP }] : null' in panel          # a first statement has none
    assert '[bpath(bid, `/evidence/${x.dataset.acc}/reject`), {}]' in panel                     # an accepted proposal, set aside
    assert 'ev && ev.provenance === "proposed" ? [bpath(bid, `/evidence/${x.dataset.rej}/accept`), { strength: ev.strength }] : null' in panel
    assert '[bpath(bid, `/rests_on/${on}`), null, "DELETE"]' in panel and '[bpath(bid, "/rests_on"), { on: x.dataset.rm }]' in panel
    assert "const addedBack = r =>" in panel and "nu ? [bpath(bid, `/evidence/${nu.id}/reject`), {}] : null" in panel
    assert "canUndo(done, () => beliefCall(...back), msg)" in fn("beliefAct")


def test_a_one_way_action_asks_for_a_second_click_and_says_why():
    once = fn("btnOnce")
    assert "b.dataset.armed = \"1\"; b.textContent = `${label}? Again to confirm: ${why}`;" in once and "4000" in once
    acts = fn("actions")
    assert acts.count('btnOnce("deny"') == 2 and 'btnOnce("cancel", ' in acts and 'btnOnce("cancel run", ' in acts
    panel = APP[APP.index('  const bid = e.id, conf = $("#b-conf");'):APP.index("function arithmeticHtml(")]
    assert 'btnOnce(x.textContent, reject, x.className, "it cannot be counted again")' in panel   # your own evidence
    assert "button[data-armed] { color: var(--rose); border-color: var(--rose); }" in HTML
    assert 'k(`${MODKEY}Z`, "take back the last action that can be")' in APP                    # in the help
