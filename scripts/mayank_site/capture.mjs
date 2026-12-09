// Make the site's media from a local build of it: the link-preview image (og.jpg, 1200x630) and the
// why page's clip (demo.mp4, or demo.webm where this Chrome cannot record MP4).
//
//   python scripts/mayank_static.py --out /tmp/mayank-build
//   python -m http.server 8899 --directory /tmp/mayank-build &
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core node scripts/mayank_site/capture.mjs \
//     http://127.0.0.1:8899 scripts/mayank_site
//
// It needs Google Chrome (WebGL2 on the real GPU) and playwright-core; neither is a dependency of ALTER.
// The clip is recorded from the canvas itself (MediaRecorder), so it holds the field and nothing else.
import { createRequire } from "node:module";
import { writeFileSync, rmSync, renameSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { join } from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");
const [base = "http://127.0.0.1:8899", outDir = "scripts/mayank_site"] = process.argv.slice(2);
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const CHROME_ONLY = "#status, #ticker, #forms, #formnote, #legendwrap, #perf, #cmd, #demo, #brandlinks, #toast, #story, #labels, svg#leaders, #home, #intent";

const browser = await chromium.launch({ executablePath: CHROME, args: ["--use-angle=metal", "--ignore-gpu-blocklist"] });

async function open(width, height) {
  const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.goto(base + "/");
  await page.waitForFunction(() => window.__mayank && window.__mayank.ready, null, { timeout: 45000 });
  return page;
}

// the link preview: the field and the wordmark, and one line that says what it is
{
  const page = await open(1200, 630);
  await page.waitForTimeout(5000);   // the camera's opening move (about 3.8 s)
  await page.mouse.move(600, 315); await page.mouse.wheel(0, -130);   // a little closer: the figure carries the card
  await page.waitForTimeout(2200);
  await page.addStyleTag({ content: `${CHROME_ONLY} { display: none !important; } #brand .sub { display: none; }
    #ogline { position: fixed; left: 32px; bottom: 44px; max-width: 400px; color: #efe8db; font: 300 32px/1.2 -apple-system, "Helvetica Neue", sans-serif; }
    #ogline small { display: block; white-space: nowrap; margin-top: 14px; font: 500 13px/1.4 -apple-system, sans-serif; letter-spacing: .16em; text-transform: uppercase; color: #d6935f; }` });
  await page.evaluate(() => {
    const d = document.createElement("div"); d.id = "ogline";
    d.innerHTML = "An AI's memory,<br>drawn as one field<br>you can explore.<small>MAYANK · the view of ALTER · made-up demo data</small>";
    document.body.appendChild(d);
  });
  await page.waitForTimeout(400);
  writeFileSync(join(outDir, "og.jpg"), await page.screenshot({ type: "jpeg", quality: 86 }));
  console.log("wrote og.jpg");
  await page.context().close();
}

// the clip: human, constellation, network and back to human, so it loops
{
  const page = await open(1280, 720);
  await page.waitForTimeout(4500);
  await page.addStyleTag({ content: `${CHROME_ONLY}, #brand { display: none !important; }` });
  const { b64, type } = await page.evaluate(async () => {
    const wait = ms => new Promise(r => setTimeout(r, ms));
    const types = ["video/mp4;codecs=avc1.640028", "video/mp4;codecs=avc1.42E01E", "video/mp4", "video/webm;codecs=vp9", "video/webm"];
    const type = types.find(t => MediaRecorder.isTypeSupported(t));
    const rec = new MediaRecorder(document.querySelector("canvas#gl").captureStream(30), { mimeType: type, videoBitsPerSecond: 1_200_000 });
    const chunks = [];
    rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    const stopped = new Promise(r => { rec.onstop = r; });
    rec.start(500);
    const M = window.__mayank;
    await wait(3200); M.setForm("constellation");
    await wait(3800); M.setForm("network");
    await wait(3800); M.setForm("human");
    await wait(3200);
    rec.stop(); await stopped;
    const buf = new Uint8Array(await new Blob(chunks, { type }).arrayBuffer());
    let s = "";
    for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
    return { b64: btoa(s), type };
  });
  const ext = type.startsWith("video/mp4") ? "mp4" : "webm";
  rmSync(join(outDir, ext === "mp4" ? "demo.webm" : "demo.mp4"), { force: true });   // one clip, never two
  const clip = join(outDir, `demo.${ext}`);
  writeFileSync(clip, Buffer.from(b64, "base64"));
  // MediaRecorder writes a fragmented MP4 with no duration and no index: players cannot seek it, and some
  // cut the loop short. Rewrite it as one indexed file, the samples unchanged (macOS avconvert, passthrough).
  if (ext === "mp4") {
    try {
      execFileSync("avconvert", ["--source", clip, "--output", clip + ".tmp.mp4", "--preset", "PresetPassthrough", "--replace"], { stdio: "ignore" });
      renameSync(clip + ".tmp.mp4", clip);
    } catch {
      console.warn("could not rewrite the clip with avconvert: it stays fragmented (elsewhere: ffmpeg -i demo.mp4 -c copy -movflags +faststart out.mp4)");
    }
  }
  console.log(`wrote demo.${ext} (${type})`);
  await page.context().close();
}

await browser.close();
