#!/usr/bin/env python3
"""Narrate the public demo's captions with ALTER's own voice (Kokoro-82M), for the static site.

    PYTHONPATH=src ~/.alter/venv/bin/python scripts/mayank_site/narrate.py    # after `alter voice install`

It reads the captions from src/pcim/dashboard/mayank-app.js (STORY and STORY_END), says each with
pcim.voice, compresses it to AAC with macOS afconvert, and writes scripts/mayank_site/voice/: one file
per step, end.m4a, and manifest.json with a hash of each caption and how long it is said. A caption
already said in the same voice keeps its recording, so only changed captions are said again. The site
builder includes the voice only while every caption is still the one its file says (`current`).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "src" / "pcim" / "dashboard" / "mayank-app.js"
OUT = Path(__file__).resolve().parent / "voice"


def captions(app_js: str) -> list[str]:
    """The demo's captions in order, then the end card's."""
    story = re.search(r"const STORY = \[(.*?)\n\];", app_js, re.S).group(1)
    steps = [text for _, text in re.findall(r'\{ form: "([a-z]+)", text: "([^"]+)"', story)]
    if len(steps) != story.count("{ form: "):     # a step written another way would be skipped, and the recordings renumbered
        raise ValueError("every step must begin { form: \"...\", text: \"...\" (found "
                         f"{story.count('{ form: ')} steps, read {len(steps)} captions)")
    return steps + [re.search(r'const STORY_END = "([^"]+)";', app_js).group(1)]


def spoken(text: str) -> str:
    """How a caption is said: the two names as words. A voice may spell out a word written in capitals."""
    return text.replace("ALTER", "Alter").replace("MAYANK", "Mayank")


def digest(text: str) -> str:
    return hashlib.sha256(spoken(text).encode()).hexdigest()[:16]


def files(n: int) -> list[str]:
    return [f"{i + 1}.m4a" for i in range(n - 1)] + ["end.m4a"]


def current(voice_dir: Path = OUT, app_js: str | None = None) -> dict | None:
    """The manifest, if every file exists and says the caption the page now shows; else None."""
    m = voice_dir / "manifest.json"
    if not m.is_file():
        return None
    man = json.loads(m.read_text())
    texts = captions(app_js if app_js is not None else APP.read_text())
    have = man.get("files", [])
    if [f["file"] for f in have] != files(len(texts)):
        return None
    if any(f["text_sha256"] != digest(t) or not (voice_dir / f["file"]).is_file() for f, t in zip(have, texts)):
        return None
    return man


SPEED = 1.1   # a little quicker than conversation: a demo is read, not talked to


def main() -> int:
    sys.path.insert(0, str(REPO / "src"))
    from pcim import voice
    texts = captions(APP.read_text())
    OUT.mkdir(exist_ok=True)
    manifest = {"voice": voice.DEFAULT_VOICE, "speed": SPEED, "engine": "Kokoro-82M through pcim.voice", "files": []}
    old = OUT / "manifest.json"
    old = json.loads(old.read_text()) if old.is_file() else {}
    same_voice = (old.get("voice"), old.get("speed")) == (manifest["voice"], SPEED)
    kept = {f["text_sha256"]: f for f in old.get("files", []) if same_voice and (OUT / f["file"]).is_file()}
    said = 0
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "step.wav"
        for name, text in zip(files(len(texts)), texts):
            k = kept.get(digest(text))
            if k is not None:      # this caption is already said, in this voice: keep the recording (moved if its step moved)
                if k["file"] != name:
                    (Path(tmp) / name).write_bytes((OUT / k["file"]).read_bytes())
                manifest["files"].append({"file": name, "text_sha256": k["text_sha256"], "seconds": k["seconds"]})
                continue
            samples, rate = voice.synthesize(spoken(text), speed=SPEED)
            wav.write_bytes(voice.wav(samples, rate))
            subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "48000", str(wav), str(Path(tmp) / name)], check=True)
            manifest["files"].append({"file": name, "text_sha256": digest(text), "seconds": round(len(samples) / rate, 2)})
            said += 1
        for f in manifest["files"]:
            if (Path(tmp) / f["file"]).is_file():
                (OUT / f["file"]).write_bytes((Path(tmp) / f["file"]).read_bytes())
    old_names = {f["file"] for f in old.get("files", [])} - {f["file"] for f in manifest["files"]}
    for name in old_names:  # a step that no longer exists
        (OUT / name).unlink(missing_ok=True)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    total = sum(f["seconds"] for f in manifest["files"])
    print(f"narrated {said} changed caption{'s' if said != 1 else ''} of {len(texts)} with {manifest['voice']}: "
          f"{total:.1f} s in all, into {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
