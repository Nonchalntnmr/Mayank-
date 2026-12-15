"""MAYANK's view of the background queue (the agents panel, A): both depths show it, read from the same poll; a job's
run is one click away; cancel asks for a second click, since a cancelled job never runs; and a change of a job's
state redraws the panel even when no run event came with it."""
import re
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
HTML = (DASH / "mayank.html").read_text()
APP = (DASH / "mayank-app.js").read_text()


def fn(name):
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


def test_both_depths_show_the_queue_before_the_recent_runs():
    story, arch = fn("kernelStory"), fn("renderKernel")
    assert story.index("h += kernelQueue(r);") < story.index('<span class="caps">recent</span>')
    assert arch.index("h += kernelQueue(r);") < arch.index('<span class="caps">recent runs</span>')


def test_a_jobs_words_are_escaped_and_its_run_opens_on_click():
    q = fn("kernelQueue")
    assert 'data-run="${esc(j.run)}">${esc(trunc(' in q and "${esc(label)}" in q
    assert 'if (!jobs.length) return "";' in q                               # nothing queued, nothing shown
    assert 'aria-live="polite"' in q


def test_cancel_and_retry_are_offered_only_where_the_queue_allows_them():
    q = fn("kernelQueue")
    assert 'st === "queued" || (st === "running" || st === "interrupted") && !j.interrupted ? `<button type="button" data-qact="cancel"' in q
    assert 'st === "interrupted" && !j.interrupted || st === "failed" ? `<button type="button" data-qact="retry"' in q


def test_cancel_asks_for_a_second_click():
    wire = fn("kernelWire")
    assert 'if (b.dataset.qact === "cancel" && !b.dataset.armed) {' in wire
    assert "b.textContent = `cancel? Again to confirm: ${b.dataset.why}`;" in wire and "4000" in wire
    q = fn("kernelQueue")
    assert 'data-why="${st === "running" ? "it stops at its next step" : "a cancelled job never runs"}"' in q
    assert "button[data-armed]" in HTML


def test_a_change_in_the_queue_redraws_the_panel():
    assert "(r.jobs || []).map(j => j.id + j.status + j.interrupted).join()" in fn("renderKernel")
    act = fn("queueAct")
    assert '/v1/mayank/queue/${encodeURIComponent(job)}/${action}`, { method: "POST" }' in act
    assert 'KER.sig = ""; clearTimeout(KER.timer); pollKernel();' in act


def test_a_running_dot_holds_still_under_reduced_motion():
    assert "@media (prefers-reduced-motion: reduce) { #kernel .queue .running .dot { animation: none; } }" in HTML
