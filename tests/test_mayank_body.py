"""MAYANK's body: the shipped points equal the computed ones, byte for byte, and the faster parent search gives the same parents."""

import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"

SCRIPT = r"""
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import * as F from "./forms.mjs";

const same = (a, b) => Buffer.compare(Buffer.from(a.buffer, a.byteOffset, a.byteLength), Buffer.from(b.buffer, b.byteOffset, b.byteLength)) === 0;
for (const n of [42000, 26000]) {
  const shipped = F.unpackBody(new Uint8Array(gunzipSync(readFileSync(process.argv[2] + `/mayank-body-${n}.bin.gz`))), n);
  assert.ok(shipped, `the shipped body for ${n} reads back`);
  const computed = F.sampleBody(n, 11);
  for (const k of ["pos", "normal", "info", "anat", "layer"]) assert.ok(same(shipped[k], computed[k]), `${n}: ${k} is byte-identical`);
  assert.deepEqual(shipped.region, computed.region, `${n}: regions`);
}
assert.equal(F.unpackBody(new Uint8Array(100), 42000), null, "a wrong-sized file is refused, not misread");

// the dense-grid parent search against the original string-keyed one
const r = F.rng(5), E = 300, S = 6000;
const ent = new Float32Array(E * 3).map((_, i) => (i % 3 === 1 ? r() * 1.9 - 0.95 : (r() - 0.5) * 0.7));
const pos = new Float32Array(S * 3).map((_, i) => (i % 3 === 1 ? r() * 2.2 - 1.1 : (r() - 0.5) * 1.2));   // some farther than 4 cells from any record
const a = F.assignParents(pos, ent, E), b = F.assignParentsMap(pos, ent, E);
assert.ok(same(a, b), "assignParents equals the original");
assert.ok(a.some(v => v === -1), "the test reaches particles with no record in range");
assert.ok(same(F.assignParents(pos, ent, 0), F.assignParentsMap(pos, ent, 0)), "no records");
// no file and no worker (node has none): computed, and the same
const fb = await F.loadBody(26000, 11, "http://127.0.0.1:1/missing.bin.gz");
const ref = F.sampleBody(26000, 11);
for (const k of ["pos", "normal", "info", "anat", "layer"]) assert.ok(same(fb[k], ref[k]), `fallback ${k}`);
console.log("body ok");
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_shipped_body_equals_the_computed_one(tmp_path):
    shutil.copy(DASH / "mayank-forms.js", tmp_path / "forms.mjs")
    (tmp_path / "t.mjs").write_text(SCRIPT)
    r = subprocess.run(["node", str(tmp_path / "t.mjs"), str(DASH)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "body ok" in r.stdout


def test_the_app_falls_back_to_computing_the_body():
    app = (DASH / "mayank-app.js").read_text()
    assert "loadBody(N_SUB" in app and "sampleBody(N_SUB, 11)" in app   # fetched first; computed when it is not there
    worker = (DASH / "mayank-body-worker.js").read_text()   # the race: a worker computing the same points beside the fetch
    assert "sampleBody(e.data.n, e.data.seed)" in worker and "new Worker(workerUrl" in (DASH / "mayank-forms.js").read_text()
