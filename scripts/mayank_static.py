#!/usr/bin/env python3
"""Build MAYANK as a static site you can share: demonstration data only, with no ALTER behind it.

    python scripts/mayank_static.py --out ../mayank-site          # then deploy that folder anywhere static

It seeds a fresh throwaway home with scripts/mayank_demo.py, records some real governed actions in
it, and writes:

    index.html         the page in static mode: read-only, and it says so, with link previews, a row of
                       links (the guided demo, why, install, source) and the guided demo itself
    why.html           why ALTER exists, what MAYANK shows, what is real here and what is not
    static/*.js        the renderer, unchanged
    static/og.jpg      the link-preview image; static/demo.mp4, the clip on the why page
                       (both made from a build by scripts/mayank_site/capture.mjs, and kept in the repo)
    data/field.json    the field, exactly as /v1/mayank/field returned it
    data/replay.json   the audit events of the recorded actions, with their timing, replayed as a loop

Nothing is read from ~/.pcim. It refuses to write any file that contains an absolute path, the
throwaway home's path or this machine's user name.
"""
from __future__ import annotations

import argparse
import html
import datetime as dt
import getpass
import json
import shutil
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
ASSETS = ("mayank-app.js", "mayank-gl.js", "mayank-forms.js", "mayank-learn.js", "mayank-xr.js", "mayank-hands.js")
SITE_DIR = REPO / "scripts" / "mayank_site"          # the page around the demo, and its media
SITE_URL = "https://mayank-site-orcin.vercel.app"    # where the site is published: link previews need absolute URLs
SOURCE_URL = "https://github.com/Nonchalntnmr/Mayank-"
LINKS = {
    "why": "/why.html",
    "install": f"{SOURCE_URL}/blob/main/docs/release/INSTALL.md",
    "source": SOURCE_URL,
}
TITLE = "MAYANK: an AI's memory, drawn as one field"
DESCRIPTION = ("An AI's memory, goals and beliefs as one living field you can explore. MAYANK is the view of ALTER, "
               "which keeps what your AI models should know about you on your own computer. This demo uses made-up data.")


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


def build(out: Path, field: dict, replay: dict, site: str = SITE_URL, credit: str | None = None) -> None:
    if out.exists() and any(out.iterdir()) and not (out / "data" / "field.json").exists():
        raise SystemExit(f"mayank_static: {out} is not empty and is not an earlier build; give an empty folder")
    site = site.rstrip("/")
    (out / "static").mkdir(parents=True, exist_ok=True)
    (out / "data").mkdir(exist_ok=True)
    for name in ASSETS:
        shutil.copyfile(DASH / name, out / "static" / name)
    page = (DASH / "mayank.html").read_text()
    tag = '<script type="module" src="/static/mayank-app.js"></script>'
    assert tag in page
    config = {"field": "/data/field.json", "replay": "/data/replay.json", "recorded": replay["recorded_at"], "links": LINKS}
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
    media = [SITE_DIR / "og.jpg"] + ([video] if video else [])
    for m in media:
        if m.is_file():
            shutil.copyfile(m, out / "static" / m.name)
    missing = [p.name for p in (SITE_DIR / "og.jpg",) if not p.is_file()] + ([] if video else ["demo.mp4"])
    if missing:
        print(f"mayank_static: warning: no {', '.join(missing)} in {SITE_DIR.relative_to(REPO)}: "
              "make them from this build with scripts/mayank_site/capture.mjs", file=sys.stderr)
    for f in out.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".js", ".json"):
            check(f.read_text(), "/nonexistent-home")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--steps", type=int, default=36, help="governed actions to record for the replay")
    ap.add_argument("--pause", type=float, default=0.8, help="seconds between recorded actions")
    ap.add_argument("--site-url", default=SITE_URL, help="where the site will be published (for link previews)")
    ap.add_argument("--credit", help="who made it, shown as \"created by ...\" on the page and on why.html "
                                     "(given at build time, so it is never written into the repository)")
    a = ap.parse_args(argv)
    field, replay = record(a.steps, a.pause)
    build(a.out.expanduser().resolve(), field, replay, a.site_url, a.credit)
    print(f"built {a.out}: {len(field['entities'])} records, {len(field['links'])} relations, "
          f"{len(replay['events'])} recorded events (all demonstration data)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
