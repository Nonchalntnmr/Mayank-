// Computes the body's points (sampleBody, fixed seed) once and writes them as gzipped binaries next to the
// app, which reads them instead of recomputing (mayank-forms.js: loadBody). Run it again after any change to
// the body's geometry or to sampleBody; tests/test_mayank_body.py fails while the files are stale.
//   node scripts/mayank_body.mjs
import { writeFileSync } from "node:fs";
import { gzipSync, constants } from "node:zlib";
import { fileURLToPath } from "node:url";
import { packBody, sampleBody } from "../src/pcim/dashboard/mayank-forms.js";

const dash = fileURLToPath(new URL("../src/pcim/dashboard/", import.meta.url));
for (const n of [42000, 26000]) {      // the desktop and the small-screen point counts (N_SUB in mayank-app.js)
  const gz = gzipSync(packBody(sampleBody(n, 11)), { level: constants.Z_BEST_COMPRESSION, mtime: 0 });
  writeFileSync(`${dash}mayank-body-${n}.bin.gz`, gz);
  console.log(`mayank-body-${n}.bin.gz`, gz.length, "bytes");
}
