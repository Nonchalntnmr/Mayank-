"""Camera hands' files, kept on this computer and checked by SHA-256 (pinned MediaPipe tasks-vision 0.10.14).

The page holds this person's API token and approver secret, so it never runs code fetched from a third party at the
moment it is used: `alter hands install` downloads the library, its WebAssembly and the two models once, keeps each
only if it matches its pinned size and SHA-256, and the local server serves them from its own origin
(/vendor/mediapipe/…), under a Content-Security-Policy that allows scripts from itself alone. The public
demonstration, which holds no token, still loads them from the CDN.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import urllib.request
from pathlib import Path

VERSION = "0.10.14"
_MP = f"https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@{VERSION}/"
_MODELS = "https://storage.googleapis.com/mediapipe-models/"
FILES = {  # served name: (source, bytes, sha256), as downloaded and hashed 2026-12-23
    "vision_bundle.mjs": (_MP + "vision_bundle.mjs", 136870,
                          "e77f281f9619150d937023c355bae170e9120e3b9e43f1e23a2a7bee07197669"),
    "wasm/vision_wasm_internal.js": (_MP + "wasm/vision_wasm_internal.js", 209826,
                                     "9440cf0cc0cea21800e31581ec32aeedcc5fbf9df4509796bbc7d3f99e52ab9c"),
    "wasm/vision_wasm_internal.wasm": (_MP + "wasm/vision_wasm_internal.wasm", 9423986,
                                       "f82a8e6c05e08a44cc9f9e7ec5f845935bcbb1b1500ebe8c2f4812fb4e2917dc"),
    "wasm/vision_wasm_nosimd_internal.js": (_MP + "wasm/vision_wasm_nosimd_internal.js", 209735,
                                            "abe9b6fbeaf86fcb53a5edce3926c82ccb0619e18fed4d9d9ce561ee7f55e054"),
    "wasm/vision_wasm_nosimd_internal.wasm": (_MP + "wasm/vision_wasm_nosimd_internal.wasm", 9294247,
                                              "38b61feab2fd7934e05cbe9f68baa308978a5e3b7f85c1913bb8ae89b8ef8b97"),
    "hand_landmarker.task": (_MODELS + "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task", 7819105,
                             "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"),
    "blaze_face_short_range.tflite": (_MODELS + "face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
                                      229746, "b4578f35940bf5a1a655214a1cce5cab13eba73c1297cd78e1a04c2380b0152f"),
}
TYPES = {".mjs": "text/javascript", ".js": "text/javascript", ".wasm": "application/wasm"}


class HandsUnavailable(RuntimeError):
    """A file did not match its pinned hash, or could not be fetched."""


def hands_dir() -> Path:
    if os.environ.get("ALTER_HANDS_DIR"):
        return Path(os.environ["ALTER_HANDS_DIR"]).expanduser()
    return Path(os.environ.get("ALTER_HOME") or "~/.alter").expanduser() / "hands"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def path_of(name: str) -> Path | None:
    """The kept file for a served name, only if the name is one of FILES and the file has its pinned size."""
    if name not in FILES:
        return None
    p = hands_dir() / name
    return p if p.is_file() and p.stat().st_size == FILES[name][1] else None


def status() -> dict:
    missing = [n for n in FILES if path_of(n) is None]
    return {"installed": not missing, "dir": str(hands_dir()), "version": VERSION, "missing": missing,
            "why": None if not missing else "camera hands' files are not on this computer yet: alter hands install"}


def install(progress=print, opener=urllib.request.urlopen) -> Path:
    """Download each file once, keeping it only if it matches its pinned size and SHA-256. Intact files are kept."""
    d = hands_dir()
    for name, (url, size, digest) in FILES.items():
        dest = d / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file() and dest.stat().st_size == size and _sha256(dest) == digest:
            progress(f"  {name}: already here")
            continue
        tmp = dest.with_name(dest.name + ".part")
        progress(f"  {name}: downloading {size / 1e6:.1f} MB")
        with opener(url) as r, open(tmp, "wb") as out:
            shutil.copyfileobj(r, out, 1 << 20)
        got = _sha256(tmp)
        if got != digest or tmp.stat().st_size != size:
            tmp.unlink(missing_ok=True)
            raise HandsUnavailable(f"{name} did not match its pinned SHA-256 ({got[:12]}…); nothing was kept")
        tmp.replace(dest)
    return d
