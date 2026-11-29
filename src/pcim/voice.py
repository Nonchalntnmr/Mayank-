"""A natural voice for MAYANK that runs on this computer.

MAYANK's spoken replies used the browser's speech synthesis, and on a Mac without downloaded premium
voices that is a robotic compact voice. This module speaks with Kokoro-82M, an open text-to-speech model
(Apache-2.0), through `kokoro-onnx` (MIT) on ONNX Runtime. It needs no network once the model files are
here, and no reply text leaves the machine.

- The package comes from the optional extra: `pip install 'contextual-intelligence[voice]'`.
- The model files (about 120 MB) come once, from the kokoro-onnx release, with `alter voice install`.
  Each file is checked against a pinned SHA-256 before it is kept.
- They live in ALTER_VOICE_DIR, else `<ALTER_HOME or ~/.alter>/voice`.
- Text becomes sounds through espeak-ng (GPL-3.0), which `espeakng-loader` ships as a separate library.
  espeak-ng keeps its data path in a buffer of about 160 bytes. A longer path is silently cut, and it
  then fails on a path from the machine the library was built on. So its data is copied once into the
  voice folder, whose path is short.

Nothing here is a model call in ALTER's sense. No consent is needed and nothing is audited, because the
text was already shown to the person and it goes nowhere.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import threading
import urllib.request
import wave
from pathlib import Path

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {  # name: (bytes, sha256) of the kokoro-onnx model-files-v1.0 release
    "kokoro-v1.0.int8.onnx": (92361271, "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb"),
    "voices-v1.0.bin": (28214398, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
}
DEFAULT_VOICE = "af_heart"      # Kokoro's most natural English voice
ENGLISH = ("af_", "am_", "bf_", "bm_")
MAX_CHARS = 600                 # one sentence or two per request; the page sends a reply in pieces
ESPEAK_PATH_MAX = 150           # below espeak-ng's path buffer, with room for the file names it appends


class VoiceUnavailable(RuntimeError):
    """The natural voice cannot speak here: the package or the model files are missing."""


def voice_dir() -> Path:
    if os.environ.get("ALTER_VOICE_DIR"):
        return Path(os.environ["ALTER_VOICE_DIR"]).expanduser()
    return Path(os.environ.get("ALTER_HOME") or "~/.alter").expanduser() / "voice"


def package_available() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 - any import failure means the extra is not usable here
        return False


def files_present(d: Path | None = None) -> bool:
    d = d or voice_dir()
    return all((d / name).is_file() and (d / name).stat().st_size == size for name, (size, _) in FILES.items())


def status() -> dict:
    d = voice_dir()
    pkg, files = package_available(), files_present(d)
    if not pkg:
        why = "the voice package is not installed: pip install 'contextual-intelligence[voice]'"
    elif not files:
        why = "the model files are not here yet: alter voice install"
    else:
        why = None
    return {"installed": pkg and files, "package": pkg, "files": files, "dir": str(d), "default": DEFAULT_VOICE,
            "why": why, "local": True}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def install(progress=print, opener=urllib.request.urlopen) -> Path:
    """Download the model files once, verified by SHA-256. A file already here and intact is kept."""
    d = voice_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name, (size, digest) in FILES.items():
        dest = d / name
        if dest.is_file() and dest.stat().st_size == size and _sha256(dest) == digest:
            progress(f"  {name}: already here")
            continue
        tmp = d / (name + ".part")
        progress(f"  {name}: downloading {size / 1e6:.0f} MB")
        with opener(RELEASE + name) as r, open(tmp, "wb") as out:
            shutil.copyfileobj(r, out, 1 << 20)
        got = _sha256(tmp)
        if got != digest:
            tmp.unlink(missing_ok=True)
            raise VoiceUnavailable(f"{name} did not match its pinned SHA-256 ({got[:12]}…); nothing was kept")
        tmp.replace(dest)
    if package_available():
        _espeak_data()
    return d


def _espeak_data() -> str:
    """espeak-ng's data, at a path short enough for its buffer (see the module docstring)."""
    import espeakng_loader
    src = Path(espeakng_loader.get_data_path())
    if len(str(src)) <= ESPEAK_PATH_MAX:
        return str(src)
    dst = voice_dir() / "espeak-ng-data"
    if not (dst / "phontab").is_file():
        tmp = voice_dir() / "espeak-ng-data.part"
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src, tmp)
        shutil.rmtree(dst, ignore_errors=True)
        tmp.replace(dst)
    if len(str(dst)) > ESPEAK_PATH_MAX:
        raise VoiceUnavailable(f"the voice folder's path is too long for espeak-ng ({len(str(dst))} characters); "
                               "set ALTER_VOICE_DIR to a shorter one")
    return str(dst)


_lock = threading.Lock()
_engine = None


def _kokoro():
    global _engine
    if _engine is None:
        st = status()
        if not st["installed"]:
            raise VoiceUnavailable(st["why"])
        from kokoro_onnx import EspeakConfig, Kokoro
        d = voice_dir()
        _engine = Kokoro(str(d / "kokoro-v1.0.int8.onnx"), str(d / "voices-v1.0.bin"),
                         espeak_config=EspeakConfig(data_path=_espeak_data()))
    return _engine


def voices() -> list[str]:
    try:
        return [v for v in _kokoro().get_voices() if v.startswith(ENGLISH)]
    except VoiceUnavailable:
        return []


def clean(text: str) -> str:
    """Words only: what the page already strips, again, so nothing odd is ever spoken."""
    t = re.sub(r"```.*?```", " ", str(text or ""), flags=re.S)
    t = re.sub(r"\[(?:\d+|n)\]|https?://\S+|[*_`#>|]+", " ", t)
    return " ".join(t.split())[:MAX_CHARS]


def synthesize(text: str, voice: str = DEFAULT_VOICE, speed: float = 1.0):
    """Float samples in [-1, 1] and the sample rate. One request at a time: the session is not shared."""
    text = clean(text)
    if not text:
        raise ValueError("nothing to say")
    if not (0.5 <= float(speed) <= 2.0):
        raise ValueError("speed is between 0.5 and 2")
    k = _kokoro()
    if voice not in k.get_voices():
        raise ValueError(f"no voice {voice!r}")
    lang = "en-gb" if voice.startswith(("bf_", "bm_")) else "en-us"
    with _lock:
        samples, rate = k.create(text, voice=voice, speed=float(speed), lang=lang)
    return samples, rate


def wav(samples, rate: int) -> bytes:
    """16-bit mono WAV, with no other dependency."""
    import numpy as np
    pcm = (np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(pcm)
    return buf.getvalue()
