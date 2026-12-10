// Computes the body's points off the main thread (the same sampleBody the page would run), for a visitor whose
// connection is too slow to fetch the shipped file sooner. Posts the typed arrays back without copying them.
import { sampleBody } from "/static/mayank-forms.js";
self.postMessage({ hello: true });   // the code has arrived: the page may start its download now
self.onmessage = e => {
  const b = sampleBody(e.data.n, e.data.seed);
  self.postMessage(b, [b.pos.buffer, b.normal.buffer, b.info.buffer, b.anat.buffer, b.layer.buffer]);
};
