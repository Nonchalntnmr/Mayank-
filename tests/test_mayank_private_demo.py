"""The private demonstration: the app can show MAYANK on made-up records shipped with ALTER, without anything of the
person's own on screen, and without asking their ALTER for anything. Checked against what ships and what runs: the
snapshot is all demonstration data and names nothing on this machine; the page boots it only on the private flag,
before the app, and a real static build's own settings win; the token is not even held; the banner says what it is
and ends it; and the toggle is not offered where there are no records of one's own."""
import getpass
import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASH = ROOT / "src" / "pcim" / "dashboard"


def test_the_snapshot_that_ships_is_all_demonstration_data_and_names_nothing_here():
    field = json.loads((DASH / "demo-field.json").read_text())
    replay = json.loads((DASH / "demo-replay.json").read_text())
    assert field["entities"] and field["demo"] == len(field["entities"]) and all(e.get("demo") for e in field["entities"])
    assert replay["events"]
    text = (DASH / "demo-field.json").read_text() + (DASH / "demo-replay.json").read_text()
    for marker in ("/Users/", "/home/", "/private/", getpass.getuser()):
        assert marker not in text, marker
    pkg = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert "dashboard/*" in json.dumps(pkg)                       # so both files ship in the package


def test_the_page_boots_it_only_when_asked_and_a_static_builds_own_settings_win():
    html = (DASH / "mayank.html").read_text()
    boot = html[html.index("// A private demonstration (?private=1"):html.index('<script type="module" src="/static/mayank-app.js"></script>')]
    assert 'sessionStorage.getItem("mayank.private") === "on"' in boot and '"/static/demo-field.json"' in boot
    assert "private: true" in boot and 'q === "0"' in boot        # ?private=0 ends it
    static = (ROOT / "scripts" / "mayank_static.py").read_text()
    assert 'page.replace(tag, f"<script>window.MAYANK_STATIC = {json.dumps(config)};</script>\\n{tag}")' in static   # set later: it wins


def test_nothing_in_it_can_reach_the_store():
    app = (DASH / "mayank-app.js").read_text()
    assert "const PRIVATE = !!(STATIC && STATIC.private);" in app
    assert "if (PRIVATE) token = \"\";" in app                    # not even held
    assert "if (STATIC) return staticApi(path, method);" in app   # every API call stays in the page
    assert "async function natCheck() {\n  if (STATIC) return;" in app and "if (handoffCode && !STATIC)" in app
    assert 'id="privend"' in app and "nothing of yours is shown or sent" in app
    assert '$("#privgrp").hidden = !!STATIC;' in app               # offered only where there are records of one's own
