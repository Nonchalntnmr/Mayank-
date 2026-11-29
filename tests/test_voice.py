"""MAYANK's natural voice (voice.py): status, the verified download, WAV output, the API, and the CLI.

No network and no model in these tests: downloads go through a fake opener, synthesis through a stand-in.
One test speaks with the real model, only where it is installed (`alter voice install`)."""

import hashlib
import io
import os
import wave

import pytest

from pcim import voice


@pytest.fixture
def vdir(tmp_path, monkeypatch):
    d = tmp_path / "voice"
    monkeypatch.setenv("ALTER_VOICE_DIR", str(d))
    voice._engine = None
    yield d
    voice._engine = None


def test_status_says_what_is_missing(vdir, monkeypatch):
    monkeypatch.setattr(voice, "package_available", lambda: False)
    st = voice.status()
    assert st["installed"] is False and "pip install" in st["why"] and st["dir"] == str(vdir) and st["local"] is True
    monkeypatch.setattr(voice, "package_available", lambda: True)
    st = voice.status()
    assert st["installed"] is False and "alter voice install" in st["why"]


def test_install_keeps_only_files_that_match_their_pinned_hash(vdir, monkeypatch):
    good, bad = b"model bytes", b"tampered bytes"
    monkeypatch.setattr(voice, "FILES", {"m.onnx": (len(good), hashlib.sha256(good).hexdigest())})
    monkeypatch.setattr(voice, "package_available", lambda: False)   # no espeak copy in this test
    served = {"body": bad}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    opener = lambda url: Resp(served["body"])
    with pytest.raises(voice.VoiceUnavailable, match="SHA-256"):
        voice.install(progress=lambda *_: None, opener=opener)
    assert not (vdir / "m.onnx").exists() and not (vdir / "m.onnx.part").exists()
    served["body"] = good
    voice.install(progress=lambda *_: None, opener=opener)
    assert (vdir / "m.onnx").read_bytes() == good and voice.files_present(vdir)
    calls = []
    voice.install(progress=calls.append, opener=lambda url: pytest.fail("an intact file is not fetched again"))
    assert any("already here" in c for c in calls)


def test_wav_is_16_bit_mono_at_the_given_rate():
    np = pytest.importorskip("numpy")
    data = voice.wav(np.array([0.0, 0.5, -0.5, 2.0], dtype=np.float32), 24000)
    with wave.open(io.BytesIO(data)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 24000, 4)
        frames = w.readframes(4)
    assert int.from_bytes(frames[6:8], "little", signed=True) == 32767   # clipped, not wrapped


def test_clean_speaks_words_only():
    assert voice.clean("You saved **two** studies [1] [2] — see https://example.org/x.\n```code```") \
        == "You saved two studies — see"
    assert len(voice.clean("a" * 5000)) == voice.MAX_CHARS


def _client(world):
    from fastapi.testclient import TestClient

    from pcim.api import create_app
    from pcim.engine import PersonalCI
    return TestClient(create_app(PersonalCI(world["data"], seed=0))), {"Authorization": "Bearer " + world["token"]}


from test_mayank import world  # noqa: E402,F401  (a fixture)


def test_api_says_503_until_installed_then_speaks_wav(world, vdir, monkeypatch):
    np = pytest.importorskip("numpy")
    c, h = _client(world)
    monkeypatch.setattr(voice, "package_available", lambda: False)
    st = c.get("/v1/mayank/voice", headers=h).json()
    assert st["installed"] is False and st["voices"] == []
    r = c.post("/v1/mayank/voice", json={"text": "hello"}, headers=h)
    assert r.status_code == 503 and "pip install" in r.json()["detail"]

    said = []

    def fake(text, name=voice.DEFAULT_VOICE, speed=1.0):
        if not voice.clean(text):
            raise ValueError("nothing to say")
        said.append((voice.clean(text), name))
        return np.zeros(2400, dtype=np.float32), 24000
    monkeypatch.setattr(voice, "synthesize", fake)
    r = c.post("/v1/mayank/voice", json={"text": "Hello there [1]."}, headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"
    assert said == [("Hello there .", voice.DEFAULT_VOICE)]
    assert c.post("/v1/mayank/voice", json={"text": "**"}, headers=h).status_code == 422
    assert c.post("/v1/mayank/voice", json={"text": ""}, headers=h).status_code == 422
    assert c.post("/v1/mayank/voice", json={"text": "hi"}).status_code == 401


def test_cli_status_and_usage(vdir, monkeypatch, capsys):
    from pcim import alter
    monkeypatch.setattr(voice, "package_available", lambda: False)
    assert alter.main(["voice", "status"]) == 1
    out = capsys.readouterr().out
    assert "not installed" in out and "pip install" in out
    assert alter.main(["voice", "bogus"]) == 2


REAL = os.path.expanduser("~/.alter/voice")


@pytest.mark.skipif(not (voice.package_available() and voice.files_present(voice.Path(REAL))),
                    reason="the natural voice is not installed here (alter voice install)")
def test_the_real_model_speaks(monkeypatch):
    monkeypatch.setenv("ALTER_VOICE_DIR", REAL)
    voice._engine = None
    samples, rate = voice.synthesize("Hello. This is MAYANK's voice, running on this computer.")
    assert rate == 24000 and len(samples) > rate      # more than a second of audio
    assert "af_heart" in voice.voices()
    voice._engine = None
