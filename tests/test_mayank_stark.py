"""Stark mode: what the hands do beyond holding the field, on the real engine (CameraHands.process) with synthetic
hands. Checked:
- holding a record with one pinch, a second pinch rips it open: the spread is the distance between the pinches against
  where they started, it grows as they part, and letting one go ends the rip with the last spread;
- a record pulled toward you (the hand larger in the image) opens, once;
- a record let go fast is thrown back; let go slowly it is only released;
- the page draws the hands as light (every bone, fingertips, a pinch filament, a beam and a ring on what is locked),
  bursts a record into the threats of an open test or its linked records, and keeps sound and the calm view opt-out."""
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"

SCRIPT = r"""
import assert from "node:assert/strict";
import { CameraHands } from "./hands.mjs";
function hand(cx, cy, s, pose) {
  const P = Array.from({ length: 21 }, () => [cx, cy, 0]);
  const at = (i, x, y) => { P[i] = [cx + x * s, cy + y * s, 0]; };
  at(0, 0, 0.10);
  const cols = [-0.03, -0.01, 0.01, 0.03];
  [[5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]].forEach(([m, p, d, t], f) => {
    const x = cols[f]; at(m, x, 0);
    const curled = pose === "fist" || (pose === "point" && f > 0);
    if (pose === "pinch" && f === 0) { at(p, -0.03, -0.04); at(d, -0.045, -0.05); at(t, -0.055, -0.04); return; }
    if (curled) { at(p, x, -0.03); at(d, x, -0.01); at(t, x, 0.02); } else { at(p, x, -0.04); at(d, x, -0.07); at(t, x, -0.10); }
  });
  at(1, -0.04, 0.07); at(2, -0.06, 0.04);
  if (pose === "open") { at(3, -0.07, 0.02); at(4, -0.09, 0.0); }
  else if (pose === "pinch") { at(3, -0.065, 0.0); at(4, -0.055, -0.035); }
  else { at(3, -0.03, 0.0); at(4, 0.005, -0.025); }
  return P;
}
function rig() {
  const c = { rip: [], ripEnd: [], thrown: [], expand: 0, select: [], pulls: 0, putBack: 0 };
  const h = new CameraHands({
    size: () => [1280, 800], pick: () => 7, hovered: () => 7, hover: () => {}, select: i => c.select.push(i),
    pullTo: () => c.pulls++, expand: () => c.expand++, putBack: () => c.putBack++, nextForm: () => {}, caption: () => {},
    render: () => {}, preview: () => {}, holdStart: () => {}, holdTo: () => {}, holdEnd: () => {},
    rip: (i, s) => c.rip.push([i, s]), ripEnd: (i, s) => c.ripEnd.push([i, s]), throwBack: (i, v) => c.thrown.push([i, v]),
  });
  let t = 0;
  c.f = hands => { h.process({ t, hands: hands.map(([label, lm]) => ({ label, score: 0.95, lm })) }); t += 1 / 30; };
  return [h, c];
}
// one hand pinches the record, then the other pinches and they part: a rip, growing; one lets go: it ends
{
  const [h, c] = rig();
  for (let k = 0; k < 6; k++) c.f([["Right", hand(0.55, 0.5, 1, "pinch")]]);
  assert.deepEqual(c.select, [7]);
  for (let k = 0; k < 20; k++) c.f([["Right", hand(0.55 + k * 0.006, 0.5, 1, "pinch")], ["Left", hand(0.45 - k * 0.006, 0.5, 1, "pinch")]]);
  assert.ok(c.rip.length >= 15, "ripping");
  const first = c.rip[2][1], last = c.rip[c.rip.length - 1][1];
  assert.ok(last > first * 1.8 && last > 2, `spread grows: ${first} -> ${last}`);
  c.f([["Right", hand(0.67, 0.5, 1, "pinch")], ["Left", hand(0.33, 0.5, 1, "open")]]);
  assert.equal(c.ripEnd.length, 1); assert.equal(c.ripEnd[0][0], 7); assert.ok(c.ripEnd[0][1] > 2);
}
// pulled toward you: opens once
{
  const [h, c] = rig();
  for (let k = 0; k < 30; k++) c.f([["Right", hand(0.5, 0.5, 1 + k * 0.03, "pinch")]]);
  assert.equal(c.expand, 1, "opens once");
}
// let go fast: thrown; slowly: released only
{
  const [h, c] = rig();
  for (let k = 0; k < 8; k++) c.f([["Right", hand(0.5, 0.5, 1, "pinch")]]);
  for (let k = 0; k < 4; k++) c.f([["Right", hand(0.5 + k * 0.09, 0.5, 1, "pinch")]]);
  c.f([["Right", hand(0.86, 0.5, 1, "open")]]);
  assert.equal(c.thrown.length, 1, "thrown"); assert.ok(c.thrown[0][1][0] > 0, "thrown to the right");
  const [h2, c2] = rig();
  for (let k = 0; k < 8; k++) c2.f([["Right", hand(0.5, 0.5, 1, "pinch")]]);
  for (let k = 0; k < 8; k++) c2.f([["Right", hand(0.5, 0.5, 1, "open")]]);
  assert.equal(c2.thrown.length, 0, "a slow release is not a throw");
}
console.log("stark ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_rip_pull_open_and_throw_on_the_real_engine(tmp_path):
    (tmp_path / "hands.mjs").write_text((DASH / "mayank-hands.js").read_text())
    (tmp_path / "t.mjs").write_text(SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "stark ok" in r.stdout


def test_the_page_draws_the_hands_as_light_and_keeps_calm_and_sound_optional():
    app, html = (DASH / "mayank-app.js").read_text(), (DASH / "mayank.html").read_text()
    stark = app[app.index("function starkRender("):app.index("function ripSet(")]
    assert "for (const [a, b] of BONES)" in stark and "[4, 8, 12, 16, 20]" in stark   # every bone, fingertips bright
    assert "the filament between finger and thumb" in stark and "the beam, from the pointing fingertip" in stark
    rip = app[app.index("function ripSet("):app.index("function starkRipEnd(")]
    assert "BREAKS.rep" in rip and "m.out[i], ...m.inn[i]" in rip                      # threats of a test, else links
    assert 'localGet("mayank.stark", "on") !== "off"' in app and 'localGet("mayank.starkSound", "on") !== "off"' in app
    assert 'id="tune-stark"' in html and 'id="tune-sound"' in html
    assert "rip: (i, spread) => starkRip(i, spread)" in app and "throwBack: (i, v) => starkThrow(i, v)" in app
    assert "if (!STARK.sound || !STARK.on || !CAM.hands?.on) return;" in app           # sound only with the camera on
