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
// - the demo button closes the home's card, and the demo's fourth step gathers around its question, put back when
//   the next step comes;
// - on a phone, the page reaches ready and a thought gathers.
const { chromium } = require("playwright");

const url = process.argv[2], credit = process.env.MAYANK_CREDIT || "";
const checks = [], timings = {};
const ok = (name, pass, detail) => checks.push({ name, pass: !!pass, ...(detail === undefined ? {} : { detail }) });

async function open(browser, viewport) {
  const page = await browser.newPage({ viewport });
  const errors = [], offsite = [], origin = new URL(url).origin;
  page.on("pageerror", e => errors.push(e.message.slice(0, 200)));
  page.on("request", r => { const u = r.url(); if (!u.startsWith(origin) && !u.startsWith("data:") && !u.startsWith("blob:")) offsite.push(u.slice(0, 120)); });
  await page.addInitScript(() => { try { localStorage.setItem("mayank.voice.noticed", "1"); localStorage.setItem("mayank.storySound", "off"); } catch (_) {} });
  const t0 = Date.now();
  await page.goto(url, { waitUntil: "load", timeout: 60000 });
  await page.waitForFunction(() => window.__mayank && window.__mayank.ready, null, { timeout: 60000 });
  return { page, errors, offsite, readyMs: Date.now() - t0 };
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
    await p.close();
    // ---- phone
    const m = await open(browser, { width: 390, height: 844 });
    timings.phoneReadyMs = m.readyMs;
    await explore(m.page, "tree canopy cooling the streets");
    const gm = await m.page.evaluate(() => window.__mayank.gather);
    ok("a thought gathers on a phone", gm.on && gm.n >= 3, { n: gm.n });
    ok("no page errors (phone)", m.errors.length === 0, m.errors.slice(0, 3));
    ok("nothing asked of another origin (phone)", m.offsite.length === 0, m.offsite.slice(0, 3));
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
