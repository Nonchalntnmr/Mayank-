// Makes check-og.jpg, the 1200x630 link preview of check.html (X, Bluesky, Slack, Hacker News readers).
//   NODE_PATH=<a node_modules with playwright> node scripts/mayank_site/make_check_og.cjs
// The two example rows are real, public retractions (Crossref notices 10.1016/s0140-6736(10)60175-4 and
// 10.1038/nature13598); nothing on the card is made up.
"use strict";
const path = require("path");
const { chromium } = require("playwright");
const OUT = path.join(__dirname, "check-og.jpg");
const page = `<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;width:1200px;height:630px;background:#050403;color:#efe8db;font-family:-apple-system,"Helvetica Neue",Helvetica,Arial,sans-serif}
.w{position:absolute;inset:0;padding:64px 72px;box-sizing:border-box}
.mark{font-size:22px;letter-spacing:.42em;color:rgba(239,232,219,.78)}
.mark i{display:inline-block;width:12px;height:12px;border-radius:50%;background:#d6935f;margin-right:16px;vertical-align:2px}
h1{margin:54px 0 18px;font-weight:300;font-size:78px;line-height:1.04;letter-spacing:-.01em}
p{margin:0;font-size:29px;line-height:1.4;color:rgba(239,232,219,.72);max-width:960px}
.rows{position:absolute;left:72px;right:72px;bottom:64px;border-top:1px solid rgba(239,232,219,.14)}
.r{display:flex;gap:22px;align-items:baseline;padding:14px 0;border-bottom:1px solid rgba(239,232,219,.1);font-size:22px;white-space:nowrap;overflow:hidden}
.t{color:#ff8a7a;letter-spacing:.08em;font-size:16px;min-width:130px}
.x{color:rgba(239,232,219,.86);overflow:hidden;text-overflow:ellipsis}
.y{margin-left:auto;color:rgba(239,232,219,.5);font-size:18px}
</style></head><body><div class="w">
<div class="mark"><i></i>MAYANK</div>
<h1>Is anything you cite retracted?</h1>
<p>Paste your reference list, with or without DOIs. Every paper checked against Crossref and Retraction Watch. Free, in your browser.</p>
<div class="rows">
<div class="r"><span class="t">RETRACTED</span><span class="x">Ileal-lymphoid-nodular hyperplasia, non-specific colitis, and pervasive developmental disorder in children</span><span class="y">Lancet 1998 · retracted 2010</span></div>
<div class="r"><span class="t">RETRACTED</span><span class="x">Stimulus-triggered fate conversion of somatic cells into pluripotency</span><span class="y">Nature 2014 · retracted 2014</span></div>
</div></div></body></html>`;
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  await p.setContent(page, { waitUntil: "load" });
  await p.screenshot({ path: OUT, type: "jpeg", quality: 88 });
  await b.close();
  console.log(OUT);
})();
