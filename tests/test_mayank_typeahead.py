"""Typing where no box has focus goes to the box, not to the shortcuts. Run in node on the app's own typeahead():
- a key on its own is its shortcut, a quarter of a second later;
- a second character that soon is typing: both go to the search box, and no shortcut fires;
- keys no sentence starts with (/ : [ ] ?), held keys and keys that are not characters act at once, after any key
  still waiting has had its shortcut;
- a key whose wait ends after the person has gone to a box fires nothing.
Checked against the source: every shortcut still goes through shortcut(), and the dock's words act."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

APP = (Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard" / "mayank-app.js").read_text()


def fn(name):
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


SCRIPT = r"""
import assert from "node:assert/strict";
const fired = [];
const q = { value: "", focused: false, tagName: "INPUT", focus() { q.focused = true; document.activeElement = q; }, dispatchEvent() {} };
const document = { activeElement: { tagName: "BODY" } };
class Event { constructor(t) { this.type = t; } }
const shortcut = e => fired.push(e.key);
__TYPEAHEAD__
const key = (k, extra = {}) => { let prevented = false; const taken = typeahead({ key: k, repeat: false, preventDefault() { prevented = true; }, ...extra }); return { taken, prevented }; };
const wait = ms => new Promise(r => setTimeout(r, ms));

// a key on its own: its shortcut, a quarter of a second later
let r = key("w"); assert.ok(r.taken && r.prevented); assert.deepEqual(fired, []);
await wait(TYPED_MS + 60); assert.deepEqual(fired, ["w"]);
// a sentence: no shortcut, the box has it
fired.length = 0; key("W"); await wait(60); key("h"); await wait(60);
assert.deepEqual(fired, []); assert.ok(q.focused); assert.equal(q.value, "Wh");
await wait(TYPED_MS + 60); assert.deepEqual(fired, []);
// keys no sentence starts with act at once, after a waiting key has had its shortcut
q.value = ""; q.focused = false; document.activeElement = { tagName: "BODY" };
fired.length = 0; key("e"); r = key("?");
assert.equal(r.taken, false); assert.deepEqual(fired, ["e"]);         // "e" fired; "?" goes on to shortcut() itself
for (const k of ["/", ":", "[", "]", "Escape", "ArrowLeft", " "]) assert.equal(key(k).taken, false, k);
// a held key acts at once
fired.length = 0; assert.equal(key("]", { repeat: true }).taken, false);
assert.equal(typeahead({ key: "e", repeat: true, preventDefault() {} }), false);
// gone to a box meanwhile: nothing fires
fired.length = 0; key("s"); document.activeElement = { tagName: "INPUT" }; await wait(TYPED_MS + 60);
assert.deepEqual(fired, []);
console.log("typeahead ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_sentence_goes_to_the_box_and_a_key_on_its_own_is_its_shortcut(tmp_path):
    consts = "\n".join(re.findall(r"^const TYPED(?:_MS)? = .*$", APP, re.M))
    (tmp_path / "t.mjs").write_text(SCRIPT.replace("__TYPEAHEAD__", consts + "\n" + fn("typeahead")))
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "typeahead ok" in r.stdout


def test_every_shortcut_goes_through_shortcut_and_the_dock_words_act():
    handler = APP[APP.index('document.addEventListener("keydown", e => {\n  if (e.target === q'):APP.index("const TYPED = ")]
    assert "if (typeahead(e)) return;" in handler and "shortcut(e);" in handler
    body = fn("shortcut")
    assert 'else if (e.key === "c" || e.key === "C") toggleCamera();' in body and 'else if (e.key === "?") help();' in body
    assert '$("#voicetext").addEventListener("click", () => { if (VOICE_OK) $("#talkbtn").click(); else q.focus(); });' in APP
