"""`alter mayank`: MAYANK opens signed in through a one-time code, and the token never goes in a URL.

The code works once and expires. Only its hash is kept on disk, in an owner-only folder. The route
hands over the home's token once, and the CLI opens a link that holds the code, never the token."""

import os
import stat

import pytest
from fastapi.testclient import TestClient

from pcim import alter, handoff
from pcim.api import create_app
from pcim.cli import write_token
from pcim.engine import PersonalCI


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    ci = PersonalCI(h, seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    write_token(h, token)
    return h, ci, token


def test_a_code_works_once_and_only_its_hash_is_kept(home):
    h, _, _ = home
    code = handoff.issue(h)
    d = h / "handoff"
    assert stat.S_IMODE(os.stat(d).st_mode) == 0o700
    files = list(d.iterdir())
    assert len(files) == 1 and code not in files[0].name and stat.S_IMODE(os.stat(files[0]).st_mode) == 0o600
    assert handoff.redeem(h, code) is True
    assert handoff.redeem(h, code) is False                   # spent
    assert handoff.redeem(h, "not-a-code") is False
    assert list(d.iterdir()) == []


def test_a_late_code_gets_nothing_and_is_swept(home):
    h, _, _ = home
    late = handoff.issue(h, ttl=-1)
    assert handoff.redeem(h, late) is False
    stale = handoff.issue(h, ttl=-1)
    handoff.issue(h)                                          # issuing sweeps what has expired
    assert all(f.name != handoff._name(stale) for f in (h / "handoff").iterdir())


def test_the_route_trades_a_live_code_for_the_token_once(home):
    h, ci, token = home
    c = TestClient(create_app(ci))
    code = handoff.issue(h)
    r = c.post("/v1/mayank/handoff", json={"code": code})
    assert r.status_code == 200 and r.json() == {"token": token, "approver": c.app.state.approver}
    assert c.get("/v1/mayank/field", headers={"Authorization": "Bearer " + r.json()["token"]}).status_code == 200
    assert c.post("/v1/mayank/handoff", json={"code": code}).status_code == 401
    assert c.post("/v1/mayank/handoff", json={"code": "guess"}).status_code == 401
    assert c.post("/v1/mayank/handoff", json={}).status_code == 422


def test_alter_mayank_opens_a_link_with_a_code_never_the_token(home, monkeypatch, capsys):
    h, _, token = home
    monkeypatch.setenv("PCIM_HOME", str(h))
    opened = []

    class Up:
        def close(self):
            pass
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=3: Up())
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    assert alter.main(["mayank", "--port", "8799"]) == 0
    assert len(opened) == 1 and opened[0].startswith("http://127.0.0.1:8799/mayank#code=")
    assert token not in opened[0] and token not in capsys.readouterr().out
    assert handoff.redeem(h, opened[0].split("#code=", 1)[1]) is True


def test_alter_mayank_says_so_when_no_server_answers(home, monkeypatch, capsys):
    h, _, _ = home
    monkeypatch.setenv("PCIM_HOME", str(h))

    def down(url, timeout=3):
        raise OSError("refused")
    monkeypatch.setattr("urllib.request.urlopen", down)
    monkeypatch.setattr("webbrowser.open", lambda url: pytest.fail("nothing to open"))
    assert alter.main(["mayank"]) == 2
    assert "pcim serve" in capsys.readouterr().err
    assert not (h / "handoff").exists() or list((h / "handoff").iterdir()) == []


def test_the_code_lasts_about_a_minute():
    assert 30 <= handoff.TTL_S <= 120
