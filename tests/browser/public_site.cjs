/* The public MAYANK site as a visitor meets it, on a desktop and on an iPhone. Run against a local
   build (scripts/mayank_static.py --out DIR, served on 127.0.0.1) with playwright-core:
     PW_CORE=/path/to/playwright-core node tests/browser/public_site.cjs http://127.0.0.1:8791 <screenshot-dir>
   Checks: the intro over the field, Explore remembered, Esc, the quiz and its score, the belief numbers
   against tests/fixtures/beliefs_vectors.json, "what's real", /sandbox/, no horizontal scroll, no
   console errors, and no request to any other origin. */
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const { chromium, devices } = require(process.env.PW_CORE || "playwright-core");
const statements = require("../../site/assets/statements.js");
const V = require("../fixtures/beliefs_vectors.json");
const [base, out] = process.argv.slice(2);
const origin = new URL(base).origin;
const truth = new Map(statements.map(s => [s.id, s.truth]));
const LEVELS = [50, 60, 70, 80, 90, 99];
const results = [];
const check = (name, ok, info = "") => { results.push(!!ok); console.log(`${ok ? "PASS" : "FAIL"} ${name}${info ? `  (${info})` : ""}`); };
const near = (a, b) => Math.abs(Number(a) - b) <= 1e-9;

async function run(browser, label, options, viaKeyboard) {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  const errors = [], offsite = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("response", r => { if (r.status() >= 400) errors.push(`${r.status()} ${r.url()}`); });
  context.on("request", r => { if (/^(https?|wss?):/.test(r.url()) && new URL(r.url()).origin !== origin) offsite.push(r.url()); });
  const shot = name => page.screenshot({ path: path.join(out, `${label}-${name}.png`) });
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

  await page.goto(base + "/");
  const ready = await page.waitForFunction(() => window.__mayank?.ready, null, { timeout: 30000 }).then(() => true, () => false);
  check(`${label}: the MAYANK field loads at /`, ready);
  const intro = page.locator("#ms-intro");
  check(`${label}: the intro opens over the field on a first visit`, await intro.evaluate(d => d.open)
        && (await page.locator("#ms-intro-title").innerText()) === "Intelligence should compound.");
  check(`${label}: Explore has the focus`, await page.evaluate(() => document.activeElement?.textContent === "Explore"));
  await page.waitForTimeout(1500);
  await shot("1-intro");
  check(`${label}: the demo disclosure stays visible`, /made-up data/i.test(await page.locator("#demo").innerText()));

  if (viaKeyboard) {
    await page.keyboard.press("Escape");
    check(`${label}: Esc closes the intro`, !(await intro.evaluate(d => d.open)));
    await page.reload();
    await page.waitForFunction(() => window.__mayank?.ready, null, { timeout: 30000 });
    check(`${label}: dismissal is remembered`, !(await intro.evaluate(d => d.open)));
    await page.locator('#ms-bar [data-open="ms-sandbox"]').focus();
    await page.keyboard.press("Enter");
  } else {
    await page.getByRole("button", { name: "How calibrated are you?" }).click();
    check(`${label}: the intro's second action dismisses it`, !(await intro.evaluate(d => d.open)));
  }
  const sandbox = page.locator("#ms-sandbox");
  check(`${label}: the sandbox opens as a panel over the field`, await sandbox.evaluate(d => d.open));
  const formBefore = await page.evaluate(() => window.__mayank.form);
  await page.locator("#ms-sandbox .ms-close").focus();
  await page.keyboard.press("2");
  check(`${label}: keys in the panel do not reach MAYANK's shortcuts`, (await page.evaluate(() => window.__mayank.form)) === formBefore);

  // the quiz: answer i is right unless i % 3 == 2, at confidence LEVELS[i % 6]
  let expected = 0, right = 0, conf = 0;
  const seen = new Set();
  for (let i = 0; i < 10; i++) {
    const q = page.locator("#ms-sandbox form.q");
    const id = await q.getAttribute("data-id");
    assert.ok(truth.has(id) && !seen.has(id)); seen.add(id);
    const ok = i % 3 !== 2, c = LEVELS[i % 6], answer = ok ? truth.get(id) : !truth.get(id);
    expected += (ok ? (1 - c / 100) ** 2 : (c / 100) ** 2) / 10; right += ok; conf += c / 1000;
    if (viaKeyboard) {
      await q.locator(`input[name=tf][value="${answer}"]`).focus(); await page.keyboard.press("Space");
      await q.locator(`input[name=conf][value="${c}"]`).focus(); await page.keyboard.press("Space");
      await page.keyboard.press("Enter");
      if (i === 0) await shot("2-answered");
      await page.keyboard.press("Enter");            // the focus is on "Next statement"
    } else {
      await q.locator(`label:has(input[name=tf][value="${answer}"])`).click();
      await q.locator(`label:has(input[name=conf][value="${c}"])`).click();
      await q.getByRole("button", { name: "Lock in" }).click();
      await page.locator("#ms-sandbox [data-next]").click();
    }
  }
  const brier = await page.locator("#ms-sandbox [data-brier]").getAttribute("data-brier");
  check(`${label}: quiz completes and its Brier score is right`, near(brier, expected), `${brier} vs ${expected}`);
  check(`${label}: accuracy and mean confidence are right`,
        near(await page.locator("#ms-sandbox [data-accuracy]").getAttribute("data-accuracy"), right / 10)
        && near(await page.locator("#ms-sandbox [data-confidence]").getAttribute("data-confidence"), conf));
  await page.locator("#ms-sandbox .table-alt summary").click();
  const rows = await page.locator("#ms-sandbox tr[data-level]").count();
  check(`${label}: reliability chart and its table`, rows === 6 && await page.locator("#ms-sandbox svg.chart circle.pt").count() === 6);
  check(`${label}: the MAYANK line, marked built, with the pilot not run`,
        /MAYANK keeps this score on your own beliefs and tests, over time\.\s*Built.*human pilot has not run/is.test(await page.locator("#ms-sandbox .mayank").innerText()));
  await page.locator("#ms-sandbox .res-title").scrollIntoViewIfNeeded();
  await shot("3-score");

  // the belief update, case by case from the shared vectors
  const set = async (name, value) => page.locator(`.ms-sandbox label:has(input[name=${name}][value=${value}])`).click();
  const add = async (direction, strength) => { await set("b-dir", direction); await set("b-str", strength); await page.locator("#b-add").click(); };
  const own = () => page.locator('[data-out="own"]').getAttribute("data-p");
  const eff = () => page.locator('[data-out="effective"]').getAttribute("data-p");
  let mismatches = 0, cases = 0;
  for (const c of V.cases.filter(c => "own" in c)) {
    await page.locator("#b-reset").click();
    await page.locator("#b-p").fill(String(Math.round(c.p0 * 100)));
    for (const [d, s] of c.evidence) await add(d, s);
    cases++; if (!near(await own(), c.own)) { mismatches++; console.log("  own", c.name, await own(), c.own); }
  }
  const two = V.cases.find(c => c.name === "rests on two assumptions"), weak = V.cases.find(c => c.name.startsWith("an assumption weakens"));
  await page.locator("#b-reset").click();
  await page.locator("#b-p").fill("80");
  await page.locator("#b-add-assumption").click(); await page.locator("#a1-p").fill("90");
  await page.locator("#b-add-assumption").click(); await page.locator("#a2-p").fill("60");
  cases++; if (!near(await eff(), two.effective)) mismatches++;
  await page.locator("#b-about").selectOption("a1");
  await add("contradicts", "strong");
  cases++; if (!near(await eff(), weak.effective)) mismatches++;
  for (const c of V.cases.filter(c => "brier" in c)) {
    await page.locator("#b-reset").click();
    await page.locator("#b-p").fill(String(Math.round(c.p * 100)));
    await page.locator("#ms-sandbox").getByRole("button", { name: c.outcome ? "It held" : "It failed" }).click();
    cases++; if (!near(await page.locator('[data-out="brier"]').getAttribute("data-value"), c.brier)) mismatches++;
  }
  check(`${label}: belief-update numbers equal the vectors`, mismatches === 0, `${cases} cases, ${mismatches} off`);
  await page.locator("#b-example").click();
  check(`${label}: prompts are labelled as fixed templates, no AI`, /Fixed templates.*No AI/.test(await page.locator(".prompts .label").innerText()));
  await page.locator("#b-readout").scrollIntoViewIfNeeded();
  await shot("4-belief");

  await page.keyboard.press("Escape");
  check(`${label}: Esc closes the sandbox and the focus returns to its control`,
        !(await sandbox.evaluate(d => d.open)) && await page.waitForFunction(() => document.activeElement?.dataset.open === "ms-sandbox",
                                                                              null, { timeout: 3000 }).then(() => true, () => false));
  await page.locator('#ms-bar [data-open="ms-real"]').click();
  const real = await page.locator("#ms-real").innerText();
  check(`${label}: "what's real" states the facts`, /developer tool/.test(real) && /non-inferior/.test(real) && /No superiority is claimed/.test(real)
        && /human pilot has not run/.test(real) && /Made-up data/.test(real));
  await shot("5-real");
  await page.keyboard.press("Escape");
  check(`${label}: no horizontal scroll at /`, await fits());

  await page.goto(base + "/sandbox/");
  await page.locator("[data-calibration] .res").waitFor();   // the same saved quiz, finished on the field
  check(`${label}: /sandbox/ runs the same code and the same saved quiz`, await page.locator("#b-form").count() === 1 && await fits());
  await page.locator("#b-reset").click(); await page.locator("#b-p").fill("70"); await add("supports", "strong");
  check(`${label}: /sandbox/ numbers equal the vectors too`, near(await own(), V.cases[1].own));
  await shot("6-sandbox-page");
  check(`${label}: no console errors or failed loads`, errors.length === 0, errors.slice(0, 3).join(" | "));
  check(`${label}: no requests to any other origin`, offsite.length === 0, `${offsite.length}: ${offsite.slice(0, 3).join(" ")}`);
  await context.close();
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                                          headless: true, args: ["--use-angle=metal"] });
  await run(browser, "desktop", { viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" }, true);
  await run(browser, "iphone", { ...devices["iPhone SE (3rd gen)"] }, false);   // 375 px wide
  await browser.close();
  const passed = results.filter(Boolean).length;
  console.log(`${passed}/${results.length} checks passed`);
  process.exit(passed === results.length ? 0 : 1);
})().catch(e => { console.error(e); process.exit(2); });
