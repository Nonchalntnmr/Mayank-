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
// - the demo button closes the home's card, and the demo's fourth step gathers around its question, put back when
//   the next step comes;
// - on a phone, the page reaches ready, Run is a 44 px target, and a thought gathers;
// - every page is sent with the security headers (CSP with frame-ancestors, nosniff, referrer and permissions
//   policies) and none of them trips the CSP, the why, evidence and check pages included;
// - check.html finds the DOIs in a pasted reference list (in the browser; the smoke test sends nothing to Crossref).
const { chromium } = require("playwright");

const url = process.argv[2], credit = process.env.MAYANK_CREDIT || "";
const checks = [], timings = {};
const ok = (name, pass, detail) => checks.push({ name, pass: !!pass, ...(detail === undefined ? {} : { detail }) });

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
    for (let k = 0; k < 3; k++) { await p.click('#story button[data-s="next"]'); await p.waitForTimeout(300); }
    await p.waitForFunction(() => window.__mayank.gather.on, null, { timeout: 20000 }).catch(() => {});
    const s = await p.evaluate(() => ({ step: window.__mayank.story, on: window.__mayank.gather.on, n: window.__mayank.gather.n }));
    ok("the demo's fourth step gathers", s.step === 3 && s.on && s.n >= 3, s);
    await p.click('#story button[data-s="next"]'); await p.waitForTimeout(1200);
    ok("the next step puts it back", !(await p.evaluate(() => window.__mayank.gather.on)));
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
      if (name === "check.html")   // the reference-list check finds DOIs in the browser (no request is made here)
        ok("check.html finds the DOIs in a reference list", await q.evaluate(() => window.__check && window.__check.ready &&
          JSON.stringify(window.__check.extract("Lancet. doi:10.1016/S0140-6736(97)11096-0. Nature 10.1038/nat-\nure12968")) ===
          JSON.stringify(["10.1016/s0140-6736(97)11096-0", "10.1038/nature12968"])));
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
  } catch (e) {
    ok("journeys ran to the end", false, String(e.message || e).slice(0, 300));
  } finally {
    await browser.close();
  }
  const pass = checks.length > 0 && checks.every(c => c.pass);
  console.log(JSON.stringify({ pass, checks, timings }));
  process.exit(pass ? 0 : 1);
})();
