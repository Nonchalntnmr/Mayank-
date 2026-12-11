"""Where things sit, so that none covers another (a UX audit's findings 7, 11, 12, 13 and 14), checked against the source,
and the pieces with logic run in node: the toast's place, the home's Tab trap, the thought strip closing on Esc."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
HTML = (DASH / "mayank.html").read_text()
APP = (DASH / "mayank-app.js").read_text()
PHONE = HTML[HTML.index("@media (max-width: 800px)"):]


def fn(name):
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


def test_phone_forms_are_one_scrolling_row_of_44px_targets():
    rule = PHONE[PHONE.index("#forms { top: 0;"):]
    assert "overflow-x: auto" in rule.split("}")[0] and "display: flex" in rule.split("}")[0]
    assert "min-height: 44px" in PHONE[PHONE.index("#forms button { flex: none;"):].split("}")[0]
    assert "max-width: calc(100vw - 2 * var(--edge))" in PHONE    # the notice has the width: it is not clipped
    assert "#home { top: 176px;" in PHONE and "overflow-y: auto" in PHONE[PHONE.index("#home { top: 176px;"):].split("}")[0]


def test_panels_sit_below_the_form_list():
    insp = HTML[HTML.index("#inspector { position: fixed;"):].split("}")[0]
    assert "top: 276px" in insp                                   # the list ends at 264
    note = HTML[HTML.index("#formnote { position: fixed;"):].split("}")[0]
    assert "background: rgba(14, 11, 9, 0.72)" in note            # a plate: readable over the points
    more = HTML[HTML.index("#morepanel { padding"):].split("}")[0]
    assert "max-height: calc(100vh - 360px)" in more and "overflow-y: auto" in more
    assert HTML.count('<details class="sec') == 3                 # three sections, not thirteen groups
    for must in ("palettes", "smaller", "cambtn", "weeksbtn", "placesgrp", "privgrp", "depthrow", "ampgrp", "voicegrp", "vrbtn"):
        assert f'id="{must}"' in HTML, must                       # nothing was taken away


def test_the_inspector_opens_at_its_title():
    body = fn("inspector")
    assert 'else if (tryit && same && turned) tryit.scrollIntoView' in body   # only a what-if begun on this record scrolls
    assert "!same || turned" not in body


def test_esc_ends_the_thought_strip():
    esc = APP[APP.index('else if (e.key === "Escape") { if (TALK.on)'):].split("\n")[0]
    assert 'intentStrip(null)' in esc and '$("#intent").classList.contains("show")' in esc


def test_the_home_is_a_modal_dialog():
    assert 'id="home" role="dialog" aria-modal="true"' in HTML
    assert '$("#home").addEventListener("keydown", homeTrap, true)' in APP
    assert "HOME.ret" in fn("homeOpen")                            # focus returns to where it was


def test_a_dialog_clears_the_toast_under_it():
    assert 'for (const id of ["calib", "weeks", "help", "kernel", "assess", "talknotice"])' in APP
    assert "toastDismiss()" in APP


NODE = shutil.which("node")


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_the_toast_the_trap_and_the_dock_in_node(tmp_path):
    script = r"""
import assert from "node:assert/strict";
const mk = () => { const cl = new Set(); return { classList: { add: c => cl.add(c), remove: c => cl.delete(c), contains: c => cl.has(c) }, style: {}, rect: { top: 0 } }; };
const toastEl = mk(), outEl = mk(); outEl.getBoundingClientRect = () => outEl.rect;
const $ = s => s === "#toast" ? toastEl : outEl;
const innerHeight = 900;
const toast = { _t: 0 };
__TOAST__
// results closed: the toast keeps its place
toastShow(toastEl, 50); assert.ok(toastEl.classList.contains("show")); assert.equal(toastEl.style.bottom, "");
// results open at y=462: the toast sits above them, 10 px clear
outEl.classList.add("show"); outEl.rect = { top: 462 }; toastPlace(); assert.equal(toastEl.style.bottom, "448px");
// closed again: back
outEl.classList.remove("show"); toastPlace(); assert.equal(toastEl.style.bottom, "");
// a dialog opens: the stale toast is gone
toastDismiss(); assert.ok(!toastEl.classList.contains("show"));
// the home's Tab trap: last -> first, first (shift) -> last, outside -> in
const HOME = { open: true };
const f = ["in", "a", "b"]; let focused = null; let active = "b";
const els = f.map(n => ({ n, focus() { focused = n; } }));
const homeFocusables = () => els;
const document = { get activeElement() { return els.find(x => x.n === active); } };
const e = (shiftKey) => ({ key: "Tab", shiftKey, preventDefault() { this.p = true; }, stopPropagation() {} });
__TRAP__
let ev = e(false); homeTrap(ev); assert.ok(ev.p); assert.equal(focused, "in");        // Tab off the last
active = "in"; focused = null; ev = e(true); homeTrap(ev); assert.ok(ev.p); assert.equal(focused, "b");   // Shift+Tab off the first
active = "a"; focused = null; ev = e(false); homeTrap(ev); assert.ok(!ev.p && focused === null);     // in the middle: the browser's own order
HOME.open = false; active = "b"; ev = e(false); homeTrap(ev); assert.ok(!ev.p);          // closed: not ours
console.log("layout ok");
""".replace("__TOAST__", "\n".join(fn(n) for n in ("toastPlace", "toastShow", "toastDismiss"))).replace("__TRAP__", fn("homeTrap"))
    (tmp_path / "t.mjs").write_text(script)
    r = subprocess.run([NODE, str(tmp_path / "t.mjs")], capture_output=True, text=True)
    assert r.returncode == 0 and "layout ok" in r.stdout, r.stderr + r.stdout


def test_on_a_phone_the_thought_strip_and_the_records_sheet_do_not_overlap():
    assert "#intent { max-height: 40dvh; overflow-y: auto; }" in PHONE           # a tall thought scrolls in its strip
    room = re.search(r"\nfunction stripRoom\(.*?\n\}", APP, re.S).group(0)
    assert "if (!SMALL || !strip || !el.classList.contains(\"show\")) continue;" in room
    assert "innerHeight - bottom - (st.offsetTop + st.offsetHeight) - 10" in room and "Math.min(css, room)" in room   # never larger than its CSS
    for id_ in ("intent", "inspector", "answer"):
        assert f'"{id_}"' in APP[APP.index('for (const id of ["intent", "inspector", "answer"])'):][:60]
    assert 'new MutationObserver(stripRoom).observe(document.body' in APP and 'addEventListener("resize", stripRoom);' in APP


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_the_sheet_takes_the_room_below_the_strip_in_node(tmp_path):
    script = r"""
import assert from "node:assert/strict";
let SMALL = true; const HOME = { open: false }; const innerHeight = 844;
const mk = (cls, extra = {}) => { const c = new Set(cls); return { classList: { contains: x => c.has(x), add: x => c.add(x), remove: x => c.delete(x) }, style: {}, ...extra }; };
const strip = mk(["show"], { offsetTop: 72, offsetHeight: 320 });
const insp = mk(["show"], { css: { maxHeight: "388px", bottom: "126px" } }), answer = mk([], { css: { maxHeight: "388px", bottom: "126px" } });
const $ = s => ({ "#intent": strip, "#inspector": insp, "#answer": answer })[s];
const getComputedStyle = el => el.css;
__ROOM__
stripRoom(); assert.equal(insp.style.maxHeight, "316px");                    // 844 - 126 - (72 + 320) - 10: its top clears the strip
assert.equal(answer.style.maxHeight, "");                                      // not showing: untouched
strip.offsetHeight = 60; stripRoom(); assert.equal(insp.style.maxHeight, "388px");   // a short strip: the sheet's own cap
strip.classList.remove("show"); stripRoom(); assert.equal(insp.style.maxHeight, "");
strip.classList.add("show"); SMALL = false; stripRoom(); assert.equal(insp.style.maxHeight, "");   // a desktop: untouched
console.log("room ok");
""".replace("__ROOM__", re.search(r"\nfunction stripRoom\(.*?\n\}", APP, re.S).group(0))
    (tmp_path / "r.mjs").write_text(script)
    r = subprocess.run([NODE, str(tmp_path / "r.mjs")], capture_output=True, text=True)
    assert r.returncode == 0 and "room ok" in r.stdout, r.stderr + r.stdout
