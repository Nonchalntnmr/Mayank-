"""The local page runs no third-party code (whole-system audit, 2026-12-23: camera hands imported MediaPipe from a CDN
into the origin that holds the token and approver secret, with no Content-Security-Policy). Checked:
- `hands.install` keeps a file only if it matches its pinned size and SHA-256, and keeps nothing of a bad download;
- the server serves only the pinned names from this computer (no other path, no traversal), with their types;
- /mayank and / carry a policy that allows scripts from this origin only (the inline script by hash, never
  'unsafe-inline' for scripts) and no fetch elsewhere;
- the page loads camera hands from /vendor/mediapipe on the local server and from the CDN only on the public demo."""
import base64
import hashlib
import io
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pcim import hands
from pcim.api import create_app, page_csp
from pcim.engine import PersonalCI

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"


def fake_files(tmp_path, monkeypatch, good=True):
    body = {"vision_bundle.mjs": b"export const x = 1;\n", "wasm/a.wasm": b"\x00asm\x01\x00\x00\x00"}
    monkeypatch.setattr(hands, "FILES", {n: (f"https://example.invalid/{n}", len(b), hashlib.sha256(b).hexdigest())
                                         for n, b in body.items()})
    monkeypatch.setenv("ALTER_HANDS_DIR", str(tmp_path / "hands"))
    served = {f"https://example.invalid/{n}": (b if good else b[:-1] + b"X") for n, b in body.items()}
    return lambda url: io.BytesIO(served[url])


def test_install_keeps_only_files_that_match_their_pin(tmp_path, monkeypatch):
    with pytest.raises(hands.HandsUnavailable):
        hands.install(progress=lambda *_: None, opener=fake_files(tmp_path, monkeypatch, good=False))
    assert not list((tmp_path / "hands").rglob("*.mjs")) and not list((tmp_path / "hands").rglob("*.part"))
    assert hands.status()["installed"] is False and "alter hands install" in hands.status()["why"]
    hands.install(progress=lambda *_: None, opener=fake_files(tmp_path, monkeypatch, good=True))
    assert hands.status()["installed"] is True


@pytest.fixture
def client(tmp_path, monkeypatch):
    opener = fake_files(tmp_path, monkeypatch)
    hands.install(progress=lambda *_: None, opener=opener)
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    return TestClient(create_app(ci))


def test_only_pinned_files_are_served_with_their_types(client):
    r = client.get("/vendor/mediapipe/vision_bundle.mjs")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/javascript")
    assert client.get("/vendor/mediapipe/wasm/a.wasm").headers["content-type"] == "application/wasm"
    for bad in ("../../home/master.key", "%2e%2e/master.key", "nothing.js", "wasm/../vision_bundle.mjs.part"):
        assert client.get(f"/vendor/mediapipe/{bad}").status_code == 404


def test_pages_allow_scripts_from_this_origin_only(client):
    for path, name in (("/mayank", "mayank.html"), ("/", "index.html")):
        r = client.get(path)
        csp = r.headers["content-security-policy"]
        script = re.search(r"script-src ([^;]+)", csp).group(1)
        assert "'self'" in script and "'unsafe-inline'" not in script and "http" not in script
        assert "connect-src 'self'" in csp and "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
        for inline in re.findall(r"<script>(.*?)</script>", (DASH / name).read_text(), re.S):
            digest = base64.b64encode(hashlib.sha256(inline.encode()).digest()).decode()
            assert f"'sha256-{digest}'" in script


def test_the_page_loads_hands_locally_and_the_cdn_only_on_the_public_demo():
    js = (DASH / "mayank-hands.js").read_text()
    assert 'const MP = LOCAL ? "/vendor/mediapipe" : CDN_MP;' in js and "alter hands install" in js
    assert "!!window.MAYANK_STATIC.private" in js       # a private demo on the local server is local
    assert page_csp("<p>no inline script</p>").startswith("default-src 'self'; script-src 'self' 'wasm-unsafe-eval';")
