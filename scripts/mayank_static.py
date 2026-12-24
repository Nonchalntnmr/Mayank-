#!/usr/bin/env python3
"""Build MAYANK as a static site you can share: demonstration data only, with no ALTER behind it.

    python scripts/mayank_static.py --out ../mayank-site          # then deploy that folder anywhere static

It seeds a fresh throwaway home with scripts/mayank_demo.py, records some real governed actions in
it, and writes:

    index.html         the page in static mode: read-only, and it says so, with link previews, a row of
                       links (the guided demo, why, install, source) and the guided demo itself
    why.html           why ALTER exists, what MAYANK shows, what is real here and what is not
    evidence.html      MAYANK against the model alone, every figure computed from experiments/mayank_kernel
    check.html         paste a reference list: its DOIs checked for retractions with Crossref, in the browser
                       (static/check.js; nothing goes through this site)
    static/*.js        the renderer, unchanged
    static/og.jpg      the link-preview image (static/check-og.jpg: check.html's, from make_check_og.cjs); static/demo.mp4, the clip on the why page
                       (both made from a build by scripts/mayank_site/capture.mjs, and kept in the repo)
    data/field.json    the field, exactly as /v1/mayank/field returned it
    data/replay.json   the audit events of the recorded actions, with their timing, replayed as a loop
    data/invalidate.json  the hypothesis tests recorded once with a real model on the made-up notebook
                       (scripts/mayank_site/invalidate_demo.py), shown as recorded
    vercel.json        the response headers the host sends with every file: a content security policy that
                       allows only this site's own scripts (inline ones by hash), no framing, nosniff, a referrer
                       policy and a permissions policy (security_headers below); and how long a browser may
                       reuse /static and /data files (CACHE below)

Nothing is read from ~/.pcim. It refuses to write any file that contains an absolute path, the
throwaway home's path or this machine's user name.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import datetime as dt
import getpass
import json
import math
import re
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

from mayank_demo import Busy, open_home, seed  # noqa: E402
from mayank_site.narrate import current as narration  # noqa: E402  (scripts/mayank_site/narrate.py)
from pcim import mayank  # noqa: E402
from pcim.exchange import ClaimLedger  # noqa: E402
from pcim.governor import Governor  # noqa: E402
from pcim.tasks import TaskQueue  # noqa: E402
from pcim.workspace import Workspace  # noqa: E402

DASH = REPO / "src" / "pcim" / "dashboard"
ASSETS = ("mayank-app.js", "mayank-gl.js", "mayank-forms.js", "mayank-learn.js", "mayank-xr.js", "mayank-hands.js", "mayank-session.js",
          "mayank-body-worker.js")
SITE_DIR = REPO / "scripts" / "mayank_site"          # the page around the demo, and its media
SITE_URL = "https://mayank-site-orcin.vercel.app"    # where the site is published: link previews need absolute URLs
SOURCE_URL = "https://github.com/Nonchalntnmr/Mayank-"
LINKS = {
    "check": "/check.html",
    "why": "/why.html",
    "install": f"{SOURCE_URL}/blob/main/docs/release/INSTALL.md",
    "source": SOURCE_URL,
}
TITLE = "MAYANK: know what could break your hypothesis"
DESCRIPTION = ("MAYANK reads your research notes for everything that could prove your hypothesis wrong, then keeps "
               "watching as new notes arrive. On your computer, with the model you choose. This demo uses made-up data.")


def record(steps: int, pause: float) -> tuple[dict, dict]:
    with tempfile.TemporaryDirectory(prefix="mayank-static-") as tmp:
        home, ci = open_home(Path(tmp) / "home", fresh=True)
        info = seed(home, ci)
        uid = info["uid"]
        start = mayank.audit_seq(ci, uid)
        busy = Busy(home, ci, seed=11)
        for _ in range(steps):
            busy.step()
            time.sleep(pause)
        events, cursor = [], start
        while True:
            got = mayank.events(ci, uid, cursor, wait=0)
            if not got["events"]:
                break
            events += got["events"]
            cursor = got["cursor"]
        ws = Workspace(ci)
        ledger = ClaimLedger(ws)
        try:
            from pcim.run_service import RunService
            runs = RunService(ci)
        except ImportError:
            runs = None
        field = mayank.build(ci, uid, ws=ws, queue=TaskQueue(ws, Governor(ws), claims=ledger), ledger=ledger, runs=runs)
        last = None
        for e in events:
            t = dt.datetime.fromisoformat(e["ts"])
            e["dt"] = round((t - last).total_seconds(), 3) if last else 1.0
            last = t
        replay = {"recorded_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"), "events": events}
        real = [e["id"] for e in field["entities"] if not e["demo"]]
        if real:  # only demonstration records may be published; anything else is someone's real data
            raise SystemExit(f"mayank_static: refusing to publish {len(real)} records not marked demo, e.g. {real[:3]}")
        return check(field, str(home)), check(replay, str(home))


def check(obj, home: str):
    """Nothing that names this machine leaves it: absolute paths, the throwaway home, the user name."""
    text = json.dumps(obj)
    bad = [s for s in (home, str(Path(home).resolve()), "/Users/", "/private/", "/home/", getpass.getuser()) if s and s in text]
    if bad:
        raise SystemExit(f"mayank_static: refusing to write data that contains {bad!r}")
    return obj


def meta_tags(site: str, path: str = "/") -> str:
    """Link previews: a large image and a description that speak to whoever the link was sent to."""
    esc = lambda s: s.replace("&", "&amp;").replace('"', "&quot;")  # noqa: E731
    tags = [("name", "description", DESCRIPTION),
            ("property", "og:type", "website"), ("property", "og:url", site + path),
            ("property", "og:title", TITLE), ("property", "og:description", DESCRIPTION),
            ("property", "og:image", f"{site}/static/og.jpg"),
            ("property", "og:image:width", "1200"), ("property", "og:image:height", "630"),
            ("property", "og:image:alt", "A field of glowing points shaped like a person: an AI's memory, drawn by MAYANK"),
            ("name", "twitter:card", "summary_large_image"), ("name", "twitter:title", TITLE),
            ("name", "twitter:description", DESCRIPTION), ("name", "twitter:image", f"{site}/static/og.jpg")]
    return "".join(f'<meta {a}="{k}" content="{esc(v)}">\n' for a, k, v in tags) + f'<link rel="canonical" href="{site}{path}">\n'


def clip() -> Path | None:
    """The why page's clip: demo.mp4 where the browser that made it could record MP4, else demo.webm."""
    return next((p for p in (SITE_DIR / "demo.mp4", SITE_DIR / "demo.webm") if p.is_file()), None)


def _mcnemar(better: int, worse: int) -> float:
    """Exact two-sided McNemar test: how often chance alone would split the pairs that differ this unevenly."""
    n = better + worse
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(better, worse) + 1)) / 2 ** n) if n else 1.0


def _chance(p: float) -> str:
    return f"unlikely to be chance (p = {p:.3f})" if p < 0.05 else f"small enough to be chance (p = {p:.3f})"


def _model(name: str) -> str:
    return "Claude " + name.split(":")[-1].capitalize()


EVIDENCE_FILES = ("live-writing-v2.json", "live-writing.json", "code-mutation.json", "live-code-repair.json", "live-code.json",
                  "live-code-hard.json", "live-code-overlap.json", "live-grounded.json", "live-grounded-recheck.json")


def check_numbers(repo: Path) -> dict[str, str]:
    """check.html's measured claims, computed from experiments/retractions when the site is built (never typed by
    hand): the blind DOI measurement (results.json) and the matching of references without a DOI
    (titles-results.json, TITLES_PROTOCOL.md). A worse rerun changes the sentence, not only the numbers."""
    d = repo / "experiments" / "retractions"
    doi = json.loads((d / "results.json").read_text())
    titles = json.loads((d / "titles-results.json").read_text())["score"]
    frac = lambda v: tuple(int(x) for x in (v.split("/") if isinstance(v, str) else v))   # "99/100" or [99, 100]
    rec, fp = frac(doi["recall"]), frac(doi["false_retracted_alerts"])
    trec, tfp, wrong = frac(titles["retracted_alerted"]), frac(titles["controls_alerted_retracted"]), frac(titles["wrong_doi_accepted"])
    none = lambda k: "none" if k == 0 else str(k)
    wrong_s = f"{none(wrong[0])} matched to the wrong paper" if wrong[0] != 1 else "1 matched to the wrong paper"
    false = fp[0] + tfp[0]
    proof = (f"{rec[0]} of {rec[1]} retracted papers caught by DOI, and {trec[0]} of {trec[1]} cited without one; "
             + (f"not one of the {fp[1]} unretracted papers flagged" if not false else f"{false} unretracted papers wrongly flagged"))
    sentence = (f"Cited without a DOI, the same papers, written as IEEE and APA references, were matched by title "
                f"under rules fixed before the test: {trec[0]} of {trec[1]} retracted papers flagged, {none(tfp[0])} of "
                f"{tfp[1]} controls called retracted, {wrong_s} out of {wrong[1]} "
                f"(<a href=\"{SOURCE_URL}/blob/main/experiments/retractions/TITLES_RESULTS.md\">the protocol and every miss</a>). "
                "Those references were built from Crossref’s own records; real ones abbreviate and misspell, so expect "
                "fewer matches, and every match says so on the page.")
    return {"PROOF": proof, "TITLES": sentence}


def evidence_numbers(repo: Path) -> dict[str, object]:
    """The evidence page's figures, and the sentences that depend on them, computed from the live result files in
    experiments/mayank_kernel when the site is built: never typed by hand, so the page cannot say more than the files
    do, and a worse rerun changes the words as well as the numbers."""
    d = repo / "experiments" / "mayank_kernel"

    def j(name: str) -> dict:
        assert name in EVIDENCE_FILES, name      # the page links every file a figure comes from
        return json.loads((d / name).read_text())

    w, w0, m, r = j("live-writing-v2.json"), j("live-writing.json"), j("code-mutation.json"), j("live-code-repair.json")
    codes, o, g, again = [j("live-code.json"), j("live-code-hard.json")], j("live-code-overlap.json"), j("live-grounded.json"), j("live-grounded-recheck.json")

    better = sum(1 for x in w["rows"] if x["final_ok"] and not x["raw_ok"])
    worse = sum(1 for x in w["rows"] if x["raw_ok"] and not x["final_ok"])
    compare = (f"Of the {better + worse} requests where the two differ, {better} went MAYANK’s way and {worse} the model’s, "
               f"a split {_chance(_mcnemar(better, worse))}." if better + worse else "The two met every rule on the same requests.")
    drafts = (f"MAYANK’s own first drafts did no better: {w['draft_ok']} of {w['ran']}. The difference is the counting."
              if w["draft_ok"] <= w["direct_ok"] else
              f"MAYANK’s own first drafts met every rule {w['draft_ok']} times of {w['ran']}; counting and rewriting took that to {w['final_ok']}.")
    misses = [rule for x in w["rows"] if not x["raw_ok"] for rule in x["broken_direct"]]
    caught_only = sum(1 for x in m["rows"] if x["caught"] and not x["sample_caught"])
    sample_only = sum(1 for x in m["rows"] if x["sample_caught"] and not x["caught"])

    d_n, d_right, fixed = (sum(c[k] for c in codes) for k in ("ran", "draft_right", "fixed"))
    repaired = (", so there was nothing to repair" if d_right == d_n else
                f", and {fixed} of the {d_n - d_right} wrong ones were repaired")
    before, after = statistics.median(o["baseline_ms"]) / 1000, statistics.median(x["ms"] for x in o["rows"]) / 1000
    speed = (f"Writing the tests while the code is drafted cut the median time from {before:.1f} s to {after:.1f} s, on {o['ran']} problems."
             if after < before else
             f"Writing the tests while the code is drafted did not make it faster: the median went from {before:.1f} s to {after:.1f} s, on {o['ran']} problems.")

    right, direct = g["mayank_right"], g["direct_right"]          # the run's own figures: a later rerun is a note, not the headline
    rerun = sum(1 for x in again["rows"] if x["mayank_right"])
    verdict = (f"MAYANK got {direct - right} fewer right. On a handbook small enough to hand a model whole, it adds "
               "checking and privacy, not accuracy." if right < direct else
               "A tie. On a handbook small enough to hand a model whole, MAYANK adds checking and privacy, not accuracy."
               if right == direct else f"MAYANK got {right - direct} more right.")
    rerun_said = ("" if not rerun else "Asked again, live, after a fix, one of the questions it got wrong came back right."
                  if rerun == 1 else f"Asked again, live, after a fix, {rerun} of the questions it got wrong came back right.")
    return {
        "W_N": w["ran"], "W_DIRECT": w["direct_ok"], "W_MAYANK": w["final_ok"], "W_DRAFTS": drafts,
        "W_MISSES": "; ".join(html.escape(x) for x in misses) or "nowhere",
        "W_COMPARE": compare, "W_CB": f"{w['checked_but_broken']} of {w['checked']}",
        "W_CALLS": f"{w['calls_mayank']} model calls for {w['ran']} requests, against {w0['calls_direct']} for the model alone",
        "W_EARLIER": (f"An earlier version, with one rewrite where this one has three, met every rule on {w0['final_ok']} of {w0['ran']}. "
                      "The change was made after that run, on the same requests."),
        "W_MODELS": f"{_model(w['writer'])} in both" if w0["writer"] == w["writer"] else f"{_model(w0['writer'])} alone, {_model(w['writer'])} through MAYANK",
        "C_CAUGHT": m["caught"], "C_BUGS": m["bugs"], "C_PCT": f"{m['caught'] / m['bugs']:.1%}", "C_SAMPLE": m["sample_caught"],
        "C_CHANCE": _chance(_mcnemar(caught_only, sample_only)),
        "R_FIXED": r["fixed"], "R_N": r["ran"], "R_CALLS": r["calls"], "R_WRONG": f"{r['tested_but_wrong']} of {r['tested']}",
        "D_N": d_n, "D_RIGHT": d_right, "D_REPAIRED": repaired,
        "T_RIGHT": sum(c["tested_right"] for c in codes), "T_N": sum(c["tested"] for c in codes),
        "CODE_CALLS": sum(c["calls"] for c in codes), "SPEED": speed,
        "C_MODELS": f"{_model(codes[0]['writer'])} writes, {_model(codes[0]['tester'])} writes the tests, {_model(r['referee'])} referees",
        "G_N": g["ran"], "G_DIRECT": direct, "G_MAYANK": right, "G_VERDICT": verdict, "G_RERUN": rerun_said,
        "G_GW": f"{g['grounded_but_wrong']} of {g['grounded']}",
        "G_DQ": f"{g['direct_quotes_not_found']} of {g['direct_quotes']}", "G_MQ": f"{g['mayank_quotes_not_found']} of {g['mayank_quotes']}",
        "G_MODELS": f"{_model(g['writer'])} in both, {g['calls_mayank']} model calls through MAYANK against {g['calls_direct']}",
    }


def build(out: Path, field: dict, replay: dict, site: str = SITE_URL, credit: str | None = None) -> None:
    if out.exists() and any(out.iterdir()) and not (out / "data" / "field.json").exists():
        raise SystemExit(f"mayank_static: {out} is not empty and is not an earlier build; give an empty folder")
    site = site.rstrip("/")
    (out / "static").mkdir(parents=True, exist_ok=True)
    (out / "data").mkdir(exist_ok=True)
    for name in ASSETS:
        shutil.copyfile(DASH / name, out / "static" / name)
    for body in sorted(DASH.glob("mayank-body-*.bin.gz")):   # the body's points, computed once (scripts/mayank_body.mjs)
        shutil.copyfile(body, out / "static" / body.name)
    page = (DASH / "mayank.html").read_text()
    tag = '<script type="module" src="/static/mayank-app.js"></script>'
    assert tag in page
    config = {"field": "/data/field.json", "replay": "/data/replay.json", "recorded": replay["recorded_at"], "links": LINKS}
    tests = SITE_DIR / "demo-invalidate.json"     # hypothesis tests recorded once with a real model (invalidate_demo.py)
    if tests.is_file():
        (out / "data").mkdir(parents=True, exist_ok=True)
        (out / "data" / "invalidate.json").write_text(json.dumps(check(json.loads(tests.read_text()), "/nonexistent-home"),
                                                             separators=(",", ":")))
        config["invalidate"] = "/data/invalidate.json"
    credit = " ".join((credit or "").split())[:80]   # who made it: given when building, never kept in the repository
    if credit:
        config["credit"] = credit
    voiced = narration(SITE_DIR / "voice", (DASH / "mayank-app.js").read_text())   # only while every caption matches
    if voiced:
        (out / "static" / "voice").mkdir(exist_ok=True)
        for f in voiced["files"]:
            shutil.copyfile(SITE_DIR / "voice" / f["file"], out / "static" / "voice" / f["file"])
        config["voice"] = {"steps": [f"/static/voice/{f['file']}" for f in voiced["files"][:-1]], "end": "/static/voice/end.m4a"}
    else:
        print("mayank_static: warning: the demo's narration is missing or says other words than the captions now do: "
              "the demo runs without a voice (scripts/mayank_site/narrate.py makes it again)", file=sys.stderr)
    page = page.replace("<title>MAYANK</title>", "<title>MAYANK</title>\n" + meta_tags(site))
    page = page.replace(tag, f"<script>window.MAYANK_STATIC = {json.dumps(config)};</script>\n{tag}")
    (out / "index.html").write_text(page)
    (out / "data" / "field.json").write_text(json.dumps(field, separators=(",", ":")))
    (out / "data" / "replay.json").write_text(json.dumps(replay, separators=(",", ":")))
    video = clip()
    why = (SITE_DIR / "why.html").read_text()
    import tomllib
    version = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["version"]
    for key, value in {"SITE": site, "SOURCE": SOURCE_URL, "INSTALL": LINKS["install"], "VERSION": version,
                       "CHANGES": f"{SOURCE_URL}/blob/main/CHANGELOG.md",
                       "SECURITY": f"{SOURCE_URL}/blob/main/docs/CI_SECURITY_MODEL.md",
                       "CLIP": video.suffix.lstrip(".") if video else "mp4",
                       "CREDIT": f"<span>created by {html.escape(credit)}</span>" if credit else ""}.items():
        why = why.replace(f"@@{key}@@", value)
    assert "@@" not in why, "mayank_static: why.html has a placeholder left"
    (out / "why.html").write_text(why)
    style = (SITE_DIR / "why.html").read_text().split("<style>", 1)[1].split("</style>", 1)[0]
    evidence = (SITE_DIR / "evidence.html").read_text()
    for key, value in {**evidence_numbers(REPO), "STYLE": style, "SITE": site, "SOURCE": SOURCE_URL, "VERSION": version,
                       "CREDIT": f"<span>created by {html.escape(credit)}</span>" if credit else ""}.items():
        evidence = evidence.replace(f"@@{key}@@", str(value))
    assert "@@" not in evidence, "mayank_static: evidence.html has a placeholder left"
    (out / "evidence.html").write_text(evidence)
    check_page = (SITE_DIR / "check.html").read_text()     # the reference-list retraction check, in the browser
    for key, value in {**check_numbers(REPO), "STYLE": style, "SITE": site, "SOURCE": SOURCE_URL, "VERSION": version,
                       "CREDIT": f"<span>created by {html.escape(credit)}</span>" if credit else ""}.items():
        check_page = check_page.replace(f"@@{key}@@", str(value))
    assert "@@" not in check_page, "mayank_static: check.html has a placeholder left"
    (out / "check.html").write_text(check_page)
    shutil.copyfile(SITE_DIR / "check.js", out / "static" / "check.js")
    media = [SITE_DIR / "og.jpg", SITE_DIR / "check-og.jpg"] + ([video] if video else [])
    for m in media:
        if m.is_file():
            shutil.copyfile(m, out / "static" / m.name)
    missing = [p.name for p in (SITE_DIR / "og.jpg", SITE_DIR / "check-og.jpg") if not p.is_file()] + ([] if video else ["demo.mp4"])
    if missing:
        print(f"mayank_static: warning: no {', '.join(missing)} in {SITE_DIR.relative_to(REPO)}: "
              "make them from this build with scripts/mayank_site/capture.mjs", file=sys.stderr)
    for f in out.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".js", ".json"):
            check(f.read_text(), "/nonexistent-home")
    write_headers(out)


# The camera hands (mayank-hands.js) load MediaPipe's tracker from its CDN, and only when the visitor turns the camera on.
CAMERA_SCRIPTS = "https://cdn.jsdelivr.net"
CAMERA_MODELS = "https://storage.googleapis.com"
# check.html asks Crossref about the DOIs a visitor pastes, from the browser (nothing goes through this site).
CROSSREF = "https://api.crossref.org"
INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script(?:\s+[^>]*)?>", re.S | re.I)


def inline_hashes(pages: list[str]) -> list[str]:
    """The CSP source for every inline script of the pages, so those run and nothing injected does."""
    found = {m.group(1) for page in pages for m in INLINE_SCRIPT.finditer(page)}
    return sorted(f"'sha256-{base64.b64encode(hashlib.sha256(code.encode()).digest()).decode()}'" for code in found)


def security_headers(pages: list[str]) -> list[dict]:
    csp = "; ".join([
        "default-src 'self'",
        f"script-src 'self' {' '.join(inline_hashes(pages))} {CAMERA_SCRIPTS} 'wasm-unsafe-eval'",
        "style-src 'self' 'unsafe-inline'",      # the renderer sets inline styles everywhere; scripts are what matter
        "img-src 'self' data: blob:",
        "media-src 'self' blob: mediastream:",
        f"connect-src 'self' {CAMERA_SCRIPTS} {CAMERA_MODELS} {CROSSREF}",
        "worker-src 'self' blob:",
        "font-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    ])
    return [
        {"key": "Content-Security-Policy", "value": csp},
        {"key": "X-Content-Type-Options", "value": "nosniff"},
        {"key": "X-Frame-Options", "value": "DENY"},
        {"key": "Referrer-Policy", "value": "strict-origin-when-cross-origin"},
        {"key": "Permissions-Policy", "value": "camera=(self), microphone=(self), xr-spatial-tracking=(self), fullscreen=(self), "
                                               "geolocation=(), payment=(), usb=(), browsing-topics=()"},
        {"key": "Cross-Origin-Opener-Policy", "value": "same-origin"},
    ]


# How long a browser may reuse a file before asking again. The names are not content-hashed (a release replaces
# /static/mayank-app.js in place), so nothing is immutable: a return visit reuses what it has for a while and checks
# in the background after that. The pages themselves keep the host's default (always checked), so a release is seen
# at once and the scripts it names catch up within the hour.
CACHE = {
    "/static/(.*)": "public, max-age=3600, stale-while-revalidate=86400",
    "/data/(.*)": "public, max-age=300, stale-while-revalidate=3600",
}


def cache_headers() -> list[dict]:
    return [{"source": src, "headers": [{"key": "Cache-Control", "value": value}]} for src, value in CACHE.items()]


def write_headers(out: Path) -> None:
    pages = [p.read_text() for p in sorted(out.glob("*.html"))]
    rules = [{"source": "/(.*)", "headers": security_headers(pages)}] + cache_headers()
    (out / "vercel.json").write_text(json.dumps({"headers": rules}, indent=2) + "\n")


def private_demo(field: dict, replay: dict, dash: Path = DASH) -> None:
    """The app's private demonstration (mayank.html, ?private=1): the same made-up records as the public site, shipped
    with ALTER, so a person can show MAYANK on their own computer without anything of theirs on screen."""
    if field.get("demo") != len(field["entities"]):
        raise SystemExit("mayank_static: refusing a private demonstration with a record that is not demonstration data")
    (dash / "demo-field.json").write_text(json.dumps(field, separators=(",", ":")))
    (dash / "demo-replay.json").write_text(json.dumps(replay, separators=(",", ":")))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, help="the site's folder (required unless --private-demo)")
    ap.add_argument("--private-demo", action="store_true",
                    help="write the app's private demonstration (src/pcim/dashboard/demo-field.json, demo-replay.json) instead")
    ap.add_argument("--steps", type=int, default=36, help="governed actions to record for the replay")
    ap.add_argument("--pause", type=float, default=0.8, help="seconds between recorded actions")
    ap.add_argument("--site-url", default=SITE_URL, help="where the site will be published (for link previews)")
    ap.add_argument("--credit", help="who made it, shown as \"created by ...\" on the page and on why.html "
                                     "(given at build time, so it is never written into the repository)")
    a = ap.parse_args(argv)
    if not a.out and not a.private_demo:
        ap.error("give --out, or --private-demo")
    field, replay = record(a.steps, a.pause)
    if a.private_demo:
        private_demo(field, replay)
        print(f"wrote the private demonstration: {len(field['entities'])} records, {len(field['links'])} relations "
              f"(all demonstration data)")
        return 0
    build(a.out.expanduser().resolve(), field, replay, a.site_url, a.credit)
    print(f"built {a.out}: {len(field['entities'])} records, {len(field['links'])} relations, "
          f"{len(replay['events'])} recorded events (all demonstration data)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
