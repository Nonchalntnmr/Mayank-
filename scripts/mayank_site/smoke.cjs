// The public demonstration's journeys, in a browser, against any copy of the site: the build served from this
// machine before release, then the public URL after promotion (scripts/mayank_site/release.py runs both).
//
//   NODE_PATH=<node_modules with playwright> [MAYANK_CREDIT="<who made it>"] node scripts/mayank_site/smoke.cjs <url>
//
// Prints one JSON line, {"pass": bool, "checks": [...], "timings": {...}}, and exits 1 unless every check passes.
// What it checks:
// - the page reaches ready without a page error and asks for nothing off its own origin;
// - it says it is a demonstration, and shows the credit when one is given;
// - a thought explored from the home gathers the field (three records at least) and the strip says so; put back
//   returns it;
// - Run, pressed on an empty box, opens the recorded test as the main view and moves the focus to it; a hypothesis
//   nothing recorded matches opens the closest recorded test under a banner that says so;
// - the demo closes the home card, reveals the evidence weight and a recorded event, and offers a what-if;
// - on a phone, the page reaches ready, Run is a 44 px target, and a thought gathers;
// - at seven sizes, from a phone to a wide desktop, no two pinned pieces (the welcome card, the wordmark and its
//   links, the badges, the sections) overlap;
// - every page is sent with the security headers (CSP with frame-ancestors, nosniff, referrer and permissions
//   policies) and none of them trips the CSP, the why, evidence and check pages included;
// - check.html finds the DOIs in a pasted reference list (in the browser; the smoke test sends nothing to Crossref).
const { chromium } = require("playwright");

const url = process.argv[2], credit = process.env.MAYANK_CREDIT || "";
const checks = [], timings = {};
const ok = (name, pass, detail) => checks.push({ name, pass: !!pass, ...(detail === undefined ? {} : { detail }) });

// check.html end to end against a fake Crossref (the smoke test never asks the real one): the example list plus a DOI
// Crossref does not know and a reference nothing matches. Expected: the two DOIs and the title match flagged, the
// unknown DOI and the unmatched reference listed as not checked (never counted clean), and a summary to copy.
const LACOUR = { DOI: "10.1126/science.1256151", title: ["RETRACTED: When contact changes minds: An experiment on transmission of support for gay equality"],
  author: [{ family: "LaCour", given: "Michael J." }], issued: { "date-parts": [[2014, 12, 12]] },
  "updated-by": [{ DOI: "10.1126/science.aac6638", type: "retraction", label: "Retraction", source: "retraction-watch", updated: { "date-parts": [[2015, 6, 5]] } }] };
function fakeCrossref(u) {
  const q = new URL(u).searchParams, rd = { DOI: "", title: [""], "updated-by": [{ DOI: "10.1/n", type: "retraction", label: "Retraction", source: "publisher", updated: { "date-parts": [[2014, 7, 2]] } }] };
  if (q.get("filter")) return q.get("filter").split(",").map(f => f.slice(4)).filter(d => !d.includes("doesnotexist"))
    .map(d => /lancet|s0140|nature12968/.test(d) ? { ...rd, DOI: d, title: ["RETRACTED: a paper " + d] } : { DOI: d, title: ["fine"] });
  const ref = q.get("query.bibliographic") || "";
  return /LaCour/.test(ref) ? [LACOUR] : [{ DOI: "10.5/other", title: ["Something else entirely about another topic"], author: [{ family: "Nobody" }] }];
}
async function checkJourney(browser, href) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const asked = [];
  await page.route("https://api.crossref.org/**", r => { asked.push(r.request().url());
    r.fulfill({ status: 200, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: JSON.stringify({ message: { items: fakeCrossref(r.request().url()) } }) }); });
  await page.route(u => !u.href.startsWith(new URL(href).origin) && !u.href.startsWith("https://api.crossref.org/"), r => r.abort());
  await page.addInitScript(() => { window.__copied = null; Object.defineProperty(navigator, "clipboard", { value: { writeText: async t => { window.__copied = t; } } }); });
  const errors = []; page.on("pageerror", e => errors.push(String(e)));
  await page.goto(href, { waitUntil: "load" });
  await page.click("#example");
  await page.fill("#refs", (await page.inputValue("#refs")) + "\nFake. doi:10.5555/doesnotexist\nNobody Z. An unpublished manuscript about tides. 2023.");
  ok("check.html counts DOIs and references without one", /4 DOIs and 2 references without one found/.test(await page.textContent("#found")), await page.textContent("#found"));
  await page.click("#run");
  await page.waitForFunction(() => /Checked/.test(document.querySelector("#status").textContent), null, { timeout: 30000 });
  const status = await page.textContent("#status"), out = await page.textContent("#out");
  ok("check.html: 4 of 6 checked, 3 retracted, 2 not checked", /Checked 4 of 6 references/.test(status) && /3 retracted/.test(status) && /2 not checked/.test(status), status);
  ok("check.html: a reference without a DOI is matched by title, and says so", /When contact changes minds/.test(out) && /matched by title/.test(out));
  ok("check.html: an unknown DOI and an unmatched reference are listed as not checked", /Not in Crossref/.test(out) && /10\.5555\/doesnotexist/.test(out) && /No sure match/.test(out));
  ok("check.html: Crossref asked once a second, 1 batch then 2 searches", asked.length === 3 && /filter=/.test(asked[0]) && asked.slice(1).every(a => /query\.bibliographic=/.test(a)), asked.length);
  await page.click("#copy");
  const copied = await page.evaluate(() => window.__copied);
  ok("check.html: the results can be copied", copied && /3 retracted/.test(copied) && /\[matched by title\]/.test(copied) && copied.includes("/check.html"), (copied || "").slice(0, 120));
  ok("check.html: no page errors", errors.length === 0, errors.slice(0, 3));
  await ctx.close();
}

async function open(browser, viewport) {
  const page = await browser.newPage({ viewport });
  const errors = [], offsite = [], origin = new URL(url).origin;
  await page.addInitScript(() => { window.__csp = []; document.addEventListener("securitypolicyviolation", e => window.__csp.push(`${e.violatedDirective} ${e.blockedURI}`.slice(0, 160))); });
  page.on("pageerror", e => errors.push(e.message.slice(0, 200)));
  page.on("request", r => { const u = r.url(); if (!u.startsWith(origin) && !u.startsWith("data:") && !u.startsWith("blob:")) offsite.push(u.slice(0, 120)); });
  await page.addInitScript(() => { try { localStorage.setItem("mayank.voice.noticed", "1"); localStorage.setItem("mayank.storySound", "off"); } catch (_) {} });
  const t0 = Date.now();
  const res = await page.goto(url, { waitUntil: "load", timeout: 60000 });
  await page.waitForFunction(() => window.__mayank && window.__mayank.ready, null, { timeout: 60000 });
  return { page, errors, offsite, headers: res ? res.headers() : {}, readyMs: Date.now() - t0 };
}

// Pairs of visible, pinned (position: fixed) elements whose boxes overlap by more than a sliver, named by id or class.
// Layers that cover the whole window (the field and its labels) are the background, not pieces laid over it.
function overlaps() {
  const W = innerWidth, H = innerHeight;
  const els = [...document.querySelectorAll("body *")].filter(e => {
    const s = getComputedStyle(e);
    if (s.position !== "fixed" || s.display === "none" || s.visibility === "hidden" || +s.opacity < 0.05) return false;
    const r = e.getBoundingClientRect();
    return r.width > 2 && r.height > 2 && !(r.width >= W * 0.9 && r.height >= H * 0.9);
  });
  const name = e => e.id ? "#" + e.id : e.tagName.toLowerCase() + (e.classList.length ? "." + [...e.classList].join(".") : "");
  const out = [];
  for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) {
    const a = els[i], b = els[j];
    if (a.contains(b) || b.contains(a)) continue;
    const r = a.getBoundingClientRect(), q = b.getBoundingClientRect();
    const w = Math.min(r.right, q.right) - Math.max(r.left, q.left), h = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
    if (w > 4 && h > 4) out.push(`${name(a)} over ${name(b)} (${Math.round(w)}x${Math.round(h)} px)`);
  }
  return out;
}

function headersOk(h) {
  const csp = h["content-security-policy"] || "";
  return /frame-ancestors 'none'/.test(csp) && /script-src 'self'/.test(csp) && !/script-src[^;]*'unsafe-inline'/.test(csp) &&
    h["x-content-type-options"] === "nosniff" && !!h["referrer-policy"] && /camera=\(self\)/.test(h["permissions-policy"] || "");
}

async function explore(page, text) {
  if (!(await page.evaluate(() => window.__mayank.home.open))) await page.evaluate(() => window.__mayank.homeOpen(true));
  await page.fill("#home-in", text);
  const t0 = Date.now();
  await page.click('#home .intents button[data-intent="explore"]');
  await page.waitForFunction(() => window.__mayank.gather.on, null, { timeout: 20000 }).catch(() => {});
  return Date.now() - t0;
}

(async () => {
  const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  try {
    // ---- desktop
    const d = await open(browser, { width: 1440, height: 900 });
    const p = d.page;
    timings.desktopReadyMs = d.readyMs;
    ok("says it is a demonstration", await p.evaluate(() => /demonstration/i.test(document.body.innerText)));
    if (credit) ok("shows the credit, on screen", await p.evaluate(c => {   // styled in capitals: compare without case
      const el = [...document.querySelectorAll(".credit")].find(e => e.textContent.toLowerCase().includes(c.toLowerCase()));
      if (!el) return false;
      const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && r.top >= 0 && r.left >= 0 && cs.visibility !== "hidden" && +cs.opacity > 0.3;
    }, credit));
    timings.exploreToGatherMs = await explore(p, "tree canopy cooling the streets");
    const g = await p.evaluate(() => window.__mayank.gather);
    ok("a thought gathers the field", g.on && g.n >= 3, { n: g.n });
    ok("the strip says what gathered", await p.evaluate(() => /have gathered around it/.test(window.__mayank.home.strip || "")));
    await p.waitForFunction(() => !window.__mayank.morphing, null, { timeout: 20000 }).catch(() => {});
    const back = await p.$("#intent button[data-back]");
    if (back) await back.click();
    await p.waitForTimeout(800);
    ok("put back returns the field", back && !(await p.evaluate(() => window.__mayank.gather.on)));
    // the front door: Run opens the recorded test, as the main view, with the focus on it
    await p.evaluate(() => window.__mayank.homeOpen(true)); await p.waitForTimeout(300);
    await p.fill("#home-in", "");
    await p.click("#home-run");
    await p.waitForSelector("#breaks.show h3", { timeout: 10000 }).catch(() => {});
    const t = await p.evaluate(() => ({ open: document.querySelector("#breaks").classList.contains("show"), focus: document.activeElement && document.activeElement.id,
      main: document.body.classList.contains("testing"), banner: !!document.querySelector("#breaks .closest"), items: document.querySelectorAll("#breaks .threats > li").length }));
    ok("Run opens the recorded test as the main view, focused", t.open && t.focus === "breaks-h" && t.main && !t.banner && t.items > 0, t);
    await p.click("#breaks-x"); await p.waitForTimeout(300);
    await p.evaluate(() => window.__mayank.homeOpen(true)); await p.waitForTimeout(300);
    await p.fill("#home-in", "sleep deprivation impairs memory consolidation");
    await p.click("#home-run");
    await p.waitForSelector("#breaks.show .closest", { timeout: 10000 }).catch(() => {});
    ok("a hypothesis nothing recorded matches is said to be the closest recorded test", await p.evaluate(() => /Nothing recorded matches what you typed/.test(document.querySelector("#breaks .closest")?.textContent || "")));
    await p.click("#breaks-x"); await p.waitForTimeout(300);
    ok("closing the test gives the field back", await p.evaluate(() => !document.body.classList.contains("testing")));
    // the guided demo, from its button
    await p.evaluate(() => window.__mayank.homeOpen(true)); await p.waitForTimeout(400);
    await p.click("#storybtn"); await p.waitForTimeout(800);
    ok("the demo closes the home's card", (await p.evaluate(() => window.__mayank.story)) === 0 && !(await p.evaluate(() => window.__mayank.home.open)));
    const next = p.locator('#story button[data-s="next"]');
    await next.click(); await next.click();
    await p.locator("#story summary").click();
    ok("evidence shows its assigned weight", (await p.locator("#story details").innerText()).includes("0.1"));
    await next.click(); await next.click();
    ok("privacy shows a recorded event", (await p.locator("#story code").innerText()).length > 0);
    await next.click();
    ok("sixth step offers a what-if", await p.locator('#story [data-s="try"]').isVisible());
    await p.click('#story button[data-s="close"]'); await p.waitForTimeout(400);
    ok("no page errors (desktop)", d.errors.length === 0, d.errors.slice(0, 3));
    ok("nothing asked of another origin (desktop)", d.offsite.length === 0, d.offsite.slice(0, 3));
    ok("security headers on the page", headersOk(d.headers), Object.keys(d.headers).filter(k => /policy|options/.test(k)));
    const v = await p.evaluate(() => window.__csp);
    ok("the CSP blocks nothing the page uses (desktop)", v.length === 0, v.slice(0, 3));
    await p.close();
    for (const name of ["why.html", "evidence.html", "check.html"]) {
      const q = await browser.newPage({ viewport: { width: 1280, height: 800 } });
      await q.addInitScript(() => { window.__csp = []; document.addEventListener("securitypolicyviolation", e => window.__csp.push(`${e.violatedDirective} ${e.blockedURI}`.slice(0, 160))); });
      const r = await q.goto(new URL(name, url).href, { waitUntil: "load", timeout: 60000 });
      await q.waitForTimeout(600);
      const pv = await q.evaluate(() => window.__csp);
      ok(`${name}: headers, and the CSP blocks nothing`, r && r.ok() && headersOk(r.headers()) && pv.length === 0, pv.slice(0, 3));
      if (name === "check.html") {  // the reference-list check finds DOIs in the browser (no request is made here)
        ok("check.html finds the DOIs in a reference list", await q.evaluate(() => window.__check && window.__check.ready &&
          JSON.stringify(window.__check.extract("Lancet. doi:10.1016/S0140-6736(97)11096-0. Nature 10.1038/nat-\nure12968")) ===
          JSON.stringify(["10.1016/s0140-6736(97)11096-0", "10.1038/nature12968"])));
        await checkJourney(browser, new URL(name, url).href);
      }
      await q.close();
    }
    // ---- phone
    const m = await open(browser, { width: 390, height: 844 });
    timings.phoneReadyMs = m.readyMs;
    const rb = await m.page.evaluate(() => { const r = document.querySelector("#home-run").getBoundingClientRect(); return { w: r.width, h: r.height }; });
    ok("Run is a 44 px target on a phone", rb.h >= 44 && rb.w >= 44, rb);
    await explore(m.page, "tree canopy cooling the streets");
    const gm = await m.page.evaluate(() => window.__mayank.gather);
    ok("a thought gathers on a phone", gm.on && gm.n >= 3, { n: gm.n });
    ok("no page errors (phone)", m.errors.length === 0, m.errors.slice(0, 3));
    ok("nothing asked of another origin (phone)", m.offsite.length === 0, m.offsite.slice(0, 3));
    const vm = await m.page.evaluate(() => window.__csp);
    ok("the CSP blocks nothing the page uses (phone)", vm.length === 0, vm.slice(0, 3));
    await m.page.close();
    // ---- layout: the journeys above prove the page works; this proves a person can see it. At a phone's, a tablet's
    //      and desktops' sizes, nothing pinned over the field overlaps anything else pinned.
    for (const [w, h] of [[390, 844], [430, 932], [768, 1024], [1024, 768], [1280, 800], [1440, 900], [1920, 1080]]) {
      const v = await open(browser, { width: w, height: h });
      await v.page.waitForTimeout(1500);   // the welcome card rises in
      const hits = await v.page.evaluate(overlaps);
      ok(`nothing pinned overlaps at ${w}x${h}`, hits.length === 0, hits.slice(0, 4));
      await v.page.close();
    }
  } catch (e) {
    ok("journeys ran to the end", false, String(e.message || e).slice(0, 300));
  } finally {
    await browser.close();
  }
  const pass = checks.length > 0 && checks.every(c => c.pass);
  console.log(JSON.stringify({ pass, checks, timings }));
  process.exit(pass ? 0 : 1);
})();
