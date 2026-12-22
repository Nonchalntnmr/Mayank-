"""MAYANK's terminal (pcim/horizon): one runtime, two windows.

The design tokens are the website's own; the session log is shared and sealed; each step of a question is an
event emitted when it is true; claims are checked against the person's records and agreement between models is
never called evidence; the terminal and the page rebuild a turn by the same rules; nothing on screen moves
without an event. No network, no model call (the mock provider is ALTER's offline test double)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from pcim.api import create_app
from pcim.engine import PersonalCI
from pcim.horizon import blocks, bus, design, verify
from pcim.horizon.braille import Canvas
from pcim.horizon.nucleus import Nucleus, HALF_LIFE_DAYS
from pcim.horizon.runtime import Runtime
from pcim.horizon.screen import Screen, color_depth, rgb256
from pcim.horizon.session import Session
from pcim.horizon import tui

REPO = Path(__file__).resolve().parents[1]
DASH = REPO / "src" / "pcim" / "dashboard"


@pytest.fixture
def store(tmp_path):
    ci = PersonalCI(tmp_path / "data", seed=0)
    token = ci.onboard("ana", "", ("mock",))["api_token"]
    for t in ("Eigenvalues of a symmetric matrix are real",
              "The spectral theorem says a real symmetric matrix is orthogonally diagonalizable",
              "Canopy cover cools streets at night in Austin",
              "Heat study uses monthly Landsat data"):
        ci.remember("ana", t, "fact")
    return ci, token


# ------------------------------------------------------------------ design: the website's tokens, not new ones
def test_every_css_token_is_the_pages_own():
    page = (DASH / "mayank.html").read_text()
    for name, value in design.CSS.items():
        assert re.search(rf"--{name}:\s*{re.escape(value)};", page), f"--{name} is not {value} on the page"
    for name, alpha in (("ink2", design.INK2_ALPHA), ("ink3", design.INK3_ALPHA), ("line", design.LINE_ALPHA)):
        assert re.search(rf"--{name}:\s*rgba\(239, 232, 219, {alpha:.2f}\);", page)
    assert "letter-spacing: 0.56em" in page and design.WORDMARK == " ".join("MAYANK")


def test_every_shader_colour_is_the_renderers_own():
    gl = (DASH / "mayank-gl.js").read_text()
    names = {"plat": "PLAT", "cyan_gl": "CYAN", "violet": "VIOLET", "amber": "AMBER"}
    for key, shader in names.items():
        r, g, b = design.GL[key]
        assert f"{shader} = vec3({r:.2f}, {g:.2f}, {b:.2f})" in gl, f"{shader} changed on the page"


def test_no_green_hacker_palette():
    for name, rgb in vars(design.Palette).items():
        if isinstance(rgb, tuple) and len(rgb) == 3:
            r, g, b = rgb
            assert not (g > r + 40 and g > b + 40), f"{name} is green"


# ------------------------------------------------------------------ the session log
def test_the_session_is_shared_across_processes_and_sealed(store, tmp_path):
    ci, _ = store
    bus.Bus(ci, "ana", "terminal").emit("intent", text="are eigenvalues real?", words=["eigenvalue"])
    other = PersonalCI(tmp_path / "data", seed=0)          # a second process on the same store
    got = bus.since(other, "ana", 0)
    assert [e["kind"] for e in got["events"]] == ["intent"] and got["events"][0]["origin"] == "terminal"
    bus.Bus(other, "ana", "cockpit").emit("halt")
    assert [e["origin"] for e in bus.since(ci, "ana", 0)["events"]] == ["terminal", "cockpit"]
    raw = ci.store._db.execute("SELECT state_ct FROM policy_states WHERE name=?", (bus.STATE,)).fetchone()[0]
    assert b"eigenvalues" not in bytes(raw)                 # sealed with the person's key, like every record


def test_unknown_events_are_refused_and_the_ring_is_bounded(store):
    ci, _ = store
    b = bus.Bus(ci, "ana", "terminal")
    with pytest.raises(ValueError):
        b.emit("sparkle")
    for i in range(bus.RING + 5):
        b.emit("error", text=str(i))
    got = bus.since(ci, "ana", 0, bus.RING)
    assert got["kept"] == bus.RING and got["cursor"] == bus.RING + 5 and got["events"][0]["text"] == "5"


def test_forget_deletes_the_log_and_says_so_in_the_audit(store):
    ci, _ = store
    bus.Bus(ci, "ana", "terminal").emit("intent", text="x")
    assert bus.forget(ci, "ana") == 1
    assert bus.since(ci, "ana", 0)["events"] == []
    assert any(e["event"] == "mayank.session.forget" for e in ci.store.query(
        "SELECT event FROM audit WHERE user_id='ana'"))


# ------------------------------------------------------------------ the runtime
def test_a_question_emits_each_step_in_order_and_only_when_true(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    seen = []
    rt.bus.listen(seen.append)
    t = rt.ask("Are the eigenvalues of a symmetric matrix real?")
    kinds = [e["kind"] for e in seen]
    assert kinds[:4] == ["intent", "retrieve", "orchestrate", "answer"] and kinds[-1] == "complete"
    assert t.error is None and t.answer["served_by"].startswith("mock")
    assert seen[3]["test_double"] is True                   # the mock is labelled, never passed off as a model
    ret = seen[1]
    assert ret["about"] >= 1 and all(set(h) >= {"id", "score", "about"} for h in ret["hits"])
    assert set(seen[3]["sent"]) == set(t.answer["sent"])


def test_claims_are_sourced_only_by_a_record_and_say_which(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    records = list(rt.entities().values())
    out = verify.match(ci, ["Eigenvalues of a symmetric matrix are real numbers always",
                            "Quantum chromodynamics explains the colour of gluons in jets"], records)
    assert out[0]["state"] == "sourced" and "Eigenvalues" in out[0]["evidence"][0]["label"]
    assert out[1]["state"] == "unsupported" and out[1]["evidence"] == []
    assert "not checked" not in verify.uncertainty(out[0]) and "model's statement alone" in verify.uncertainty(out[1])


def test_a_claim_resting_on_a_contradicted_memory_is_contested(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    recs = [dict(e, meta=dict(e["meta"], conflict=True)) for e in rt.entities().values() if "Canopy" in e["label"]]
    out = verify.match(ci, ["Canopy cover cools streets at night in Austin by a lot"], recs)
    assert out[0]["state"] == "contested"


def test_model_agreement_is_never_reported_as_evidence():
    claims = [{"i": 0, "text": "a", "state": "unsupported", "evidence": [], "history": []},
              {"i": 1, "text": "b", "state": "sourced", "evidence": [{"relevance": 0.9}], "history": []}]
    changed = verify.parse_check('{"claims": [{"n": 1, "dispute": false}, {"n": 2, "dispute": true, "why": "w", '
                                 '"correction": "c"}]}', claims, "other:model")
    assert [c["state"] for c in changed] == ["agreed", "disputed"]
    assert "not evidence" in verify.uncertainty(claims[0])
    assert claims[1]["correction"] == {"by": "other:model", "why": "w", "text": "c"} and claims[1]["text"] == "b"
    assert verify.parse_check("not json", claims, "x") == []


def test_check_refuses_honestly_without_a_second_model(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    rt.ask("Are the eigenvalues of a symmetric matrix real?")
    s = Session()
    for e in bus.since(ci, "ana", 0)["events"]:
        s.apply(e)
    if s.turn_for_check() is None:
        pytest.skip("the mock answer had no claims")
    r = rt.check(s.turn)
    assert r["ok"] is False and "no second model" in r["why"] and "nothing was sent" in r["why"]


def test_home_shows_only_records_and_names_what_it_could_not_read(store):
    ci, _ = store
    h = Runtime(ci, "ana").home()
    assert set(h) >= {"goals", "waiting", "due", "recent", "unread", "halted"}
    assert all(r["kind"] in ("memory", "note", "decision", "knowledge") for r in h["recent"])
    assert isinstance(h["unread"], list)


def test_halt_from_one_window_is_seen_by_the_other(store):
    ci, token = store
    rt = Runtime(ci, "ana")
    rt.halt()
    assert rt.halted() and bus.since(ci, "ana", 0)["events"][-1]["kind"] == "halt"
    rt.resume()
    assert not rt.halted()


def test_since_last_counts_actions_without_text(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    assert rt.since_last() is None
    rt.mark_seen()
    ci.remember("ana", "A new fact arrives", "fact")
    s = rt.since_last()
    assert s["events"] >= 1 and all(isinstance(n, int) for _, n in s["by"])


# ------------------------------------------------------------------ the page is the same session
def test_a_question_asked_on_the_page_reaches_the_terminal(store):
    ci, token = store
    c = TestClient(create_app(ci))
    h = {"Authorization": f"Bearer {token}"}
    r = c.post("/v1/mayank/ask", json={"question": "Are eigenvalues of a symmetric matrix real?"}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert {"interaction_id", "text", "served_by", "sent", "claims"} <= set(body)
    got = c.get("/v1/mayank/session?after=0", headers=h).json()
    assert got["events"][0]["kind"] == "intent" and got["events"][0]["origin"] == "cockpit"
    s = Session()
    for e in bus.since(ci, "ana", 0)["events"]:      # what the terminal's poller reads
        s.apply(e)
    assert s.turn["origin"] == "cockpit" and s.turn["answer"]["interaction"] == body["interaction_id"]
    assert c.post("/v1/mayank/session/check", headers=h).status_code in (200, 409)
    assert c.delete("/v1/mayank/session", headers=h).json()["deleted_versions"] == 1
    assert c.get("/v1/mayank/session").status_code == 401


def test_an_empty_question_is_refused_before_anything_is_recorded(store):
    ci, token = store
    with pytest.raises(ValueError):
        Runtime(ci, "ana").ask("   ")
    assert bus.since(ci, "ana", 0)["events"] == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_page_rebuilds_a_turn_by_the_terminals_rules(store, tmp_path):
    ci, _ = store
    rt = Runtime(ci, "ana")
    rt.ask("Are the eigenvalues of a symmetric matrix real?")
    rt.bus.emit("correction", i=0, by="other:m", why="w", text="c")
    evs = bus.since(ci, "ana", 0)["events"]
    s = Session()
    for e in evs:
        s.apply(e)
    js = tmp_path / "run.mjs"
    shutil.copyfile(DASH / "mayank-session.js", tmp_path / "session.mjs")
    js.write_text("import { reduce, blank } from './session.mjs';\nimport fs from 'fs';\n"
                  "let t = blank(); for (const e of JSON.parse(fs.readFileSync(process.argv[2]))) t = reduce(t, e);\n"
                  "console.log(JSON.stringify(t));\n")
    (tmp_path / "ev.json").write_text(json.dumps(evs))
    r = subprocess.run(["node", str(js), str(tmp_path / "ev.json")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    page = json.loads(r.stdout)
    py = json.loads(json.dumps(s.turn))
    for k in ("origin", "question", "words", "about", "plan", "answer", "errors", "done"):
        assert page[k] == py[k], k
    assert [(c["text"], c["state"], c.get("correction")) for c in page["claims"]] == \
           [(c["text"], c["state"], c.get("correction")) for c in py["claims"]]


# ------------------------------------------------------------------ intelligence objects
MD = """# Result

A **symmetric** matrix $A = A^T$ has real eigenvalues; see [the proof](https://example.org/p).

- one item with `code`
- two

$$\\lambda = \\frac{x^T A x}{x^T x}$$

| model | ms |
|---|---|
| a | 12 |
| b | 30 |
| c | -4 |

```python
x = 1
```
"""


def test_no_raw_markdown_reaches_the_screen():
    lines = blocks.render(blocks.parse(MD), 60)
    text = "\n".join("".join(t for t, _ in ln) for ln in lines)
    assert "**" not in text and "`" not in text and "$$" not in text and "|---" not in text and "# " not in text
    assert "R E S U L T" in text and "λ" in text and "Aᵀ" in text and "[1] https://example.org/p" in text
    assert all(blocks.width("".join(t for t, _ in ln)) <= 60 for ln in lines)


def test_bars_come_only_from_a_numeric_column():
    rows = blocks._table([["model", "ms"], ["a", "12"], ["b", "30"], ["c", "-4"]], 60, [])
    bars = ["".join(t for t, _ in r) for r in rows[2:]]
    assert bars[1].count("█") > bars[0].count("█") and "█" in bars[2]
    assert all("█" not in "".join(t for t, _ in r) for r in blocks._table([["k", "v"], ["a", "x"], ["b", "y"]], 60, []))


def test_tex_becomes_unicode():
    assert blocks.tex(r"\alpha^2 + \sum_{i} x_i \le \sqrt{n}") == "α² + ∑ᵢ xᵢ ≤ √n"
    assert blocks.tex(r"\mathbb{R}^n") == "ℝⁿ"


# ------------------------------------------------------------------ the nucleus moves only with events
FIELD = {"entities": [{"id": f"e{i}", "kind": "memory", "xyz": [np.cos(i), np.sin(i), 0.1 * i % 1], "weight": 0.2 + 0.1 * i,
                       "t": None, "meta": {"conflict": i == 3}} for i in range(8)],
         "links": [{"a": "e1", "b": "e2", "rel": "contradicts"}]}


def test_without_events_the_nucleus_stays_at_rest():
    n = Nucleus(120)
    n.load(FIELD)
    for _ in range(400):
        n.step(0.05)
    assert n.state == "idle" and not n.branches and not n.claims and float(n.lit.max()) < 1e-6


def test_each_state_follows_its_event():
    n = Nucleus(120)
    n.load(FIELD)
    n.apply({"kind": "intent"})
    assert n.state == "intent"
    n.apply({"kind": "retrieve", "hits": [{"id": "e2", "score": 0.9, "about": True}, {"id": "e5", "score": 0.3, "about": False}]})
    assert n.state == "retrieve" and n.lit_target[2] == 1.0 and 0 < n.lit_target[5] < 0.5
    n.apply({"kind": "orchestrate", "chosen": "a:m1", "fallbacks": ["b:m2"]})
    assert [b["name"] for b in n.branches] == ["a:m1", "b:m2"]
    n.apply({"kind": "answer", "served_by": "a:m1", "sent": ["e4"]})
    assert n.branches[0]["served"] and not n.branches[1]["served"] and n.lit_target[4] >= 0.9
    n.apply({"kind": "claims", "claims": ["x", "y"]})
    n.apply({"kind": "verify", "i": 1, "state": "contested", "evidence": ["e3"]})
    n.apply({"kind": "contradiction", "i": 1, "evidence": ["e3"]})
    assert n.state == "contradiction" and n.claims[1]["evidence"] == [3]
    n.apply({"kind": "complete"})
    for _ in range(80):
        n.step(0.05)
    assert n.state == "idle" and n.focus < 0.05


def test_brightness_is_weight_faded_by_a_stated_half_life():
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc)
    f = {"entities": [{"id": "new", "kind": "memory", "xyz": [0, 0, 0], "weight": 1.0, "t": now.isoformat(), "meta": {}},
                      {"id": "old", "kind": "memory", "xyz": [0, 0, 0], "weight": 1.0,
                       "t": (now - dt.timedelta(days=HALF_LIFE_DAYS)).isoformat(), "meta": {}}], "links": []}
    n = Nucleus(0)
    n.load(f)
    assert n.base[0] > n.base[1] and HALF_LIFE_DAYS == 30.0


def test_reduced_motion_does_not_spin():
    n = Nucleus(60, reduced=True)
    n.load(FIELD)
    a = n.angle
    for _ in range(50):
        n.step(0.1)
    assert n.angle == a


def test_braille_light_adds_and_stays_in_bounds():
    cv = Canvas(4, 2)
    cv.points([0, 1, 100, -3], [0, 0, 0, 0], (200, 100, 50), [1.0, 0.5, 1.0, 1.0])
    cells = list(cv.cells())
    assert len(cells) == 1 and cells[0][2] == chr(0x2800 | 0x01 | 0x08)


# ------------------------------------------------------------------ the terminal
def test_the_composer_works_before_the_runtime_has_opened():
    app = tui.App(100, 30)
    app.draw()
    text = tui.plain(app.screen)
    assert "M A Y A N K" in text and "ask anything" in text and "reading your records" in text
    for ch in "hello":
        app.key(ch)
    app.key("left"), app.key("backspace")
    assert app.buf == "helo" and app.cur == 3
    app.key("enter")
    assert app.jobs.get_nowait() == ("prewarm", None)   # typing a question starts the planner (test_warm_planner)
    assert app.jobs.get_nowait() == ("ask", "helo") and app.busy


def test_commands_queue_work_and_never_fake_it():
    app = tui.App(100, 30)
    app.submit("/m canopy")
    assert app.jobs.get_nowait() == ("search", "canopy")
    app.submit("/check")
    assert app.jobs.empty() and "nothing to check" in app.notice[0]
    app.submit("/halt")
    assert app.jobs.get_nowait() == ("halt", None)
    app.submit("/nope now")
    assert "no command" in app.notice[0]


def test_an_answer_renders_as_objects_with_claim_states(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    app = tui.App(130, 40)
    app.runtime = rt
    app.on_field(rt.field())
    rt.bus.listen(app.on_event)
    rt.ask("Are the eigenvalues of a symmetric matrix real?")
    app.draw()
    text = " ".join("".join(t for t, _ in ln) for ln in app.content(200))
    assert "answered by mock:mock-agent" in text and "a test double, not a model" in text
    if app.session.turn["claims"]:
        assert "C L A I M S" in text and ("●" in text or "○" in text)
        app.key("tab"), app.key("enter")
        app.draw()
        text = " ".join("".join(t for t, _ in ln) for ln in app.content(200))
        assert "M E T H O D" in text and "R E C E I P T" in text


def test_layout_fits_small_wide_and_tiny_terminals():
    for cols, rows in ((60, 20), (200, 60), (40, 12), (320, 90)):
        app = tui.App(cols, rows)
        app.draw()
        assert len(app.screen.cells) == rows and all(len(r) == cols for r in app.screen.cells)
    assert tui.App(40, 12).layout()[0] is None


def test_the_second_frame_writes_only_what_changed():
    app = tui.App(100, 30, structure_n=0)
    app.draw()
    first = app.screen.frame()
    app.draw()
    assert len(app.screen.frame()) < 0.05 * len(first)


def test_keys_and_paste_parse():
    assert tui.parse_keys("a\x1b[A\x1b[5~\r\x7f\x03") == ["a", "up", "pgup", "enter", "backspace", "ctrl-c"]
    assert tui.parse_keys("\x1b[200~two\nlines\x1b[201~") == ["paste:two\nlines"]
    assert tui.parse_keys("\x1b") == ["esc"]


def test_colour_depth_follows_the_terminal():
    assert color_depth({"COLORTERM": "truecolor"}) == 24
    assert color_depth({"TERM": "xterm-256color"}) == 256
    assert color_depth({"NO_COLOR": "1", "COLORTERM": "truecolor"}) == 0
    assert rgb256(5, 4, 3) == 16 and 16 <= rgb256(*design.P.copper) <= 255
    s = Screen(10, 2, depth=0)
    s.put(0, 0, "hi", (255, 0, 0))
    assert "38;" not in s.frame()


def test_one_mayank_front_door_opens_this_view_and_hands_over_to_the_classic_session(monkeypatch):
    from pcim import front
    from pcim.kernel import cli
    assert "mayank cockpit" in front.__doc__ and "mayank session" in front.__doc__ and "mayank cockpit" in cli.__doc__
    assert "session" in front.KERNEL and "cockpit" in front.FRONT
    calls = []
    monkeypatch.setattr(tui, "run", lambda lite=None, **k: calls.append(("view", lite)) or "plain")
    monkeypatch.setattr(front, "session", lambda *a, **k: calls.append(("classic",)) or 0)
    assert front.interactive(motion=False) == 0
    assert calls == [("view", True), ("classic",)]
    import importlib.util
    assert importlib.util.find_spec("pcim.tui") is None   # one full-screen view, not two


def test_plain_and_why_in_the_view():
    app = tui.App(100, 30)
    app.submit("/why")
    assert "no answer yet" in app.notice[0] and app.mode == "home"
    app.submit("/plain")
    assert app.quit and app.leave == "plain"


@pytest.fixture
def kernel(tmp_path):
    from pcim.kernel.runtime import Kernel
    return Kernel.open(tmp_path / "khome", use_alter=False)


def test_a_calculation_goes_to_the_kernel_computed_and_checked_with_no_model(store, kernel):
    from pcim import front
    ci, _ = store
    assert front.route("what is 17 * 23 + 4", None)["route"] == "kernel"
    rt = Runtime(ci, "ana")
    seen = []
    rt.bus.listen(seen.append)
    t = rt.kernel_run("what is 17 * 23 + 4", kernel, why="a calculation", sid="ses_test")
    kinds = [e["kind"] for e in seen]
    assert kinds[0] == "intent" and "answer" in kinds and kinds[-1] == "complete" and t.error is None
    ans = next(e for e in seen if e["kind"] == "answer")
    assert ans["text"] == "395" and ans["served_by"] == "kernel, no model" and ans["cost_usd"] == 0.0
    assert any(c["name"] == "independent recomputation" and c["ok"] for c in ans["checks"])
    assert [c["state"] for c in t.claims] == ["computed"]
    assert "not checked" not in verify.uncertainty(t.claims[0]) and "no model" in verify.uncertainty(t.claims[0])
    turns = front.session_turns(kernel.store, "ses_test")
    assert turns and turns[-1]["text"] == "what is 17 * 23 + 4" and turns[-1]["answer"] == "395"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_page_reads_a_kernel_turn_as_the_terminal_does(store, kernel, tmp_path):
    ci, _ = store
    rt = Runtime(ci, "ana")
    rt.kernel_run("what is 2 + 2", kernel, why="a calculation")
    evs = bus.since(ci, "ana", 0)["events"]
    s = Session()
    for e in evs:
        s.apply(e)
    shutil.copyfile(DASH / "mayank-session.js", tmp_path / "session.mjs")
    js = tmp_path / "run.mjs"
    js.write_text("import { reduce, blank } from './session.mjs';\nimport fs from 'fs';\n"
                  "let t = blank(); for (const e of JSON.parse(fs.readFileSync(process.argv[2]))) t = reduce(t, e);\n"
                  "console.log(JSON.stringify(t));\n")
    (tmp_path / "ev.json").write_text(json.dumps(evs))
    r = subprocess.run(["node", str(js), str(tmp_path / "ev.json")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    page, py = json.loads(r.stdout), json.loads(json.dumps(s.turn))
    for k in ("question", "plan", "answer", "done"):
        assert page[k] == py[k], k
    assert [c["state"] for c in page["claims"]] == [c["state"] for c in py["claims"]] == ["computed"]


# ------------------------------------------------------------------ the body, the morph, the clock, the model
def test_the_body_is_the_pages_own_points_and_records_stand_in_their_regions():
    from pcim.horizon.nucleus import body_points, BODY_REGIONS
    b = body_points()
    assert b is not None and len(b["pos"]) == 26000 and set(np.unique(b["layer"])) <= {0, 1, 2, 3, 4}
    n = Nucleus(60)
    f = {"entities": [{"id": "m", "kind": "memory", "region": "head", "xyz": [0.9, 0.9, 0.9], "weight": 1, "t": None, "meta": {}},
                      {"id": "c", "kind": "claim", "region": "legs", "xyz": [-0.9, 0.9, 0.9], "weight": 1, "t": None, "meta": {}}],
         "links": []}
    n.load(f)
    assert n.anchor[0][1] > 0.6 and n.anchor[1][1] < 0.2   # the head (0.67..0.93) is up, the legs (-0.97..0.15) down
    assert BODY_REGIONS == ("torso", "head", "legs", "arms")


def test_a_question_moves_the_records_out_of_the_body_and_they_return_when_done():
    n = Nucleus(60)
    n.load(FIELD)
    assert n.form == 0.0
    n.apply({"kind": "intent"})
    for _ in range(60):
        n.step(0.05)
    assert n.form > 0.95
    n.apply({"kind": "complete"})
    for _ in range(300):
        n.step(0.05)
    assert n.state == "idle" and n.form < 0.05
    n.pin_meaning = True
    for _ in range(60):
        n.step(0.05)
    assert n.form > 0.95


def test_a_wave_runs_down_the_body_only_for_an_event():
    n = Nucleus(60)
    n.load(FIELD)
    for _ in range(100):
        n.step(0.05)
    assert n.waves == []
    n.apply({"kind": "answer", "served_by": "x", "sent": []})
    assert len(n.waves) == 1
    for _ in range(60):
        n.step(0.05)
    assert n.waves == []


def test_a_pinned_model_is_asked_and_says_so(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    keys = [m["key"] for m in rt.models()]
    assert keys, "the mock test double should be usable"
    key = rt.resolve_model(keys[0].split(":")[-1])
    assert key == keys[0] and rt.resolve_model("no-such-model-anywhere") is None
    seen = []
    rt.bus.listen(seen.append)
    t = rt.ask("Are the eigenvalues of a symmetric matrix real?", pinned=key)
    orch = next(e for e in seen if e["kind"] == "orchestrate")
    assert orch["pinned"] == key and orch["chosen"] == key and t.answer["served_by"] == key


def test_waiting_shows_a_real_clock():
    app = tui.App(130, 40)
    app.on_event({"kind": "intent", "text": "q", "seq": 1, "origin": "terminal"})
    app.on_event({"kind": "orchestrate", "chosen": "claude-cli:opus", "fallbacks": [], "seq": 2})
    app.session.turn["_t0"] -= 4.2
    text = " ".join("".join(t for t, _ in ln) for ln in app.content(120))
    assert "waiting for opus · 4 s" in text
    app.submit("/model haiku")
    assert app.jobs.get_nowait() == ("model", "haiku")


# ------------------------------------------------------------------ ambition, objective, learning
def test_an_ambition_is_told_from_a_question_by_plain_rules_that_say_why():
    from pcim.horizon.objective import is_ambition
    for text in ("I want to start a weekend bakery", "help me plan my thesis", "build a landing page for my shop",
                 "Let's organise the trip to Lisbon"):
        assert is_ambition(text)[0], text
    for text in ("why are eigenvalues real?", "what is a cottage food law", "How do I bake bread", "explain PCA"):
        ok, why = is_ambition(text)
        assert not ok and why, text


def test_an_objective_event_carries_only_the_compilers_record():
    from pcim.horizon.objective import event
    rec = {"id": "plan_1", "status": "needs_answers", "text": "start a bakery", "served_by": "m", "interaction": "int_1",
           "spec": {"goal": "Start a bakery", "interpretations": [{"goal": "a shop", "p": 0.5}, {"goal": "delivery", "p": 0.4}],
                    "outcomes": [{"id": "o1", "kind": "deliverable", "text": "a plan", "by": "ci"},
                                 {"id": "o2", "kind": "external_action", "text": "register", "by": "you"}],
                    "success_criteria": ["covers licensing"], "levels": [["s1"], ["s2"]],
                    "steps": [{"id": "s1", "action": "check rules", "depends_on": [], "serves": ["o1"]},
                              {"id": "s2", "action": "price it", "depends_on": ["s1"], "serves": ["o1"]}],
                    "missing_permissions": [], "unsupported": ["CI cannot register a business"]},
           "gate": {"decision": "clarify", "questions": ["Which city?"], "reasons": ["two readings are close"],
                    "auto_resolved": [], "yours_to_do": ["register"]}}
    ev = event(rec)
    assert ev["status_words"] == "needs your answer" and ev["questions"] == ["Which city?"]
    assert [s["level"] for s in ev["steps"]] == [1, 2] and ev["steps"][1]["after"] == ["s1"]
    assert ev["outcomes"][1]["by"] == "yours to do" and len(ev["readings"]) == 2
    n = Nucleus(60)
    n.load(FIELD)
    n.apply({"kind": "intent", "ambition": True})
    assert n.form_target == 0.0                     # an ambition keeps the person at the centre
    n.apply({"kind": "objective", **ev})
    for _ in range(60):
        n.step(0.05)
    labels = n.draw(Canvas(60, 30))
    assert {"s1", "s2"} <= {t for _, _, t, _ in labels} and n.state in ("objective", "idle")
    app = tui.App(130, 44)
    app.on_event({"kind": "intent", "text": "start a bakery", "seq": 1, "origin": "terminal", "ambition": True})
    app.on_event({"kind": "objective", **ev, "seq": 2})
    text = " ".join("".join(t for t, _ in ln) for ln in app.content(120))
    assert "O B J E C T I V E" in text and "Which city?" in text and "/answer" in text and "D O N E   W H E N" in text


def test_feedback_moves_a_real_posterior_and_says_so(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    t = rt.ask("Are the eigenvalues of a symmetric matrix real?")
    seen = []
    rt.bus.listen(seen.append)
    ev = rt.learn(t.answer["interaction_id"], True)
    assert seen[-1]["kind"] == "learned" and ev["reward"] == 1.0
    if ev["before"] is not None:   # this answer carried context features: the belief moved, by Bayes, not by us
        assert ev["after"]["n"] == ev["before"]["n"] + 1 and ev["after"]["sd"] <= ev["before"]["sd"] + 1e-9
    rows = tui.belief_plot({"mean": 0.4, "sd": 0.3}, {"mean": 0.6, "sd": 0.2}, 40, 4)
    assert len(rows) == 5


def test_the_routing_choice_is_shown_as_the_constrained_choice_it_was(store):
    ci, _ = store
    rt = Runtime(ci, "ana")
    seen = []
    rt.bus.listen(seen.append)
    rt.ask("Are the eigenvalues of a symmetric matrix real?")
    orch = next(e for e in seen if e["kind"] == "orchestrate")
    assert orch["space"]["considered"] and any(c["outcome"].startswith("chosen") for c in orch["space"]["considered"])
    assert "preference" in orch["for_you"]


# ------------------------------------------------------------------ running an approved objective inside the view
RUN_EV = {"kind": "objective", "plan": "plan_9", "status": "approved", "goal": "Add slugify", "request": "add slugify",
          "steps": [{"id": "s1", "text": "write slugify", "level": 1, "after": [], "serves": ["o1"]},
                    {"id": "s2", "text": "run the tests", "level": 2, "after": ["s1"], "serves": ["o1"]}],
          "outcomes": [{"id": "o1", "text": "slugify exists and is tested", "by": "MAYANK can do it"}],
          "state": {"s1": "waiting", "s2": "waiting"}, "running": False, "run_status": "waiting",
          "run_words": "waiting for you", "project": "textdemo", "completion": {"steps_done": 0, "steps_total": 2},
          "pending": [{"id": "task_1", "tool": "write_file", "target": "textutil.py", "reason": "add slugify", "lines": 12}]}


def test_the_run_waits_for_the_person_and_says_exactly_what_for():
    app = tui.App(130, 44)
    app.on_event({"kind": "intent", "text": "add slugify", "seq": 1, "origin": "terminal", "ambition": True})
    app.on_event({**RUN_EV, "seq": 2})
    text = " ".join("".join(t for t, _ in ln) for ln in app.content(120))
    assert "R U N" in text and "waiting for you" in text and "W A I T S   F O R   Y O U" in text
    assert "write_file textutil.py" in text and "12 lines" in text and "/allow" in text
    app.submit("/allow")
    assert app.jobs.get_nowait() == ("resolve", ("plan_9", ["task_1"], True, ""))
    app.busy = False
    app.submit("/deny not like that")
    assert app.jobs.get_nowait() == ("resolve", ("plan_9", ["task_1"], False, "not like that"))
    app.busy = False
    app.submit("/show")
    assert app.jobs.get_nowait() == ("show", "task_1")
    app.submit("/done")
    assert "the id" in app.notice[0] and app.jobs.empty()
    app.submit("/stop")
    assert app.jobs.get_nowait() == ("run", ("plan_9", {"cancel": True}))


def test_nothing_is_ever_allowed_for_the_person():
    import inspect
    src = inspect.getsource(tui)
    assert "resolve(rt.uid, tid, approve" in src and "resolve(rt.uid, tid, True" not in src   # only their /allow


def test_an_objective_runs_only_inside_a_project_folder(store):
    ci, _ = store
    with pytest.raises(ValueError, match="folder"):
        Runtime(ci, "ana").run_objective("plan_x", None)


def test_the_run_is_drawn_from_its_recorded_states():
    n = Nucleus(60)
    n.load(FIELD)
    n.apply({"kind": "intent", "ambition": True})
    n.apply({**RUN_EV, "state": {"s1": "done", "s2": "waiting"}})
    n.apply({"kind": "execute", "event": "task.propose", "refs": []})
    for _ in range(60):
        n.step(0.05)
    labels = n.draw(Canvas(60, 30))
    cols = {t: c for _, _, t, c in labels}
    assert cols["s1"] == design.P.ink and cols["s2"] == design.P.amber
    assert tui.activity_line({"event": "task.propose", "payload": {"tool": "write_file", "status": "awaiting_approval"}}) \
        == "wants to: writing (waits for you)"
    assert tui.activity_line({"event": "task.finish", "payload": {"tool": "run_tests", "status": "done", "ms": 3200}}) \
        == "running the tests: done in 3.2 s"
    assert tui.activity_line({"event": "memory.write", "payload": {}}) is None


def test_terminal_and_page_word_every_claim_state_the_same_and_a_contradiction_is_a_flag():
    """Third Eye's `contradicted` fires on about one claim in eight that nothing contradicts, on a fresh held-out set
    (experiments/claims/RESULTS.md), so the person reads it as a flag to look at, never as a verdict; the page and
    the terminal must say the same words."""
    import re
    from pcim.horizon import tui
    src = (DASH / "mayank-session.js").read_text()
    block = re.search(r"export const WORD = \{(.*?)\};", src, re.S).group(1)
    page = dict(re.findall(r'(\w+): "([^"]*)"', block))
    assert page == tui.WORD
    assert tui.WORD["contradicted"] == "a record may say otherwise"
    assert not re.search(r"\b(wrong|false|differs|contradicts)\b", tui.WORD["contradicted"])


def test_only_an_independent_check_reads_as_checked_and_agreement_never_reads_as_evidence():
    """Record support, a possible contradiction, agreement between models and an independent check are four different
    things (engineering review 2026-12-19, P1 claims). Only the kernel's `computed`, which recomputes a second way,
    may read as checked; `sourced` stays "near" a record and `agreed` stays agreement."""
    import re
    from pcim.horizon import tui, verify
    strong = re.compile(r"\b(verified|checked|confirmed|proven|true|correct|supported|accurate)\b", re.I)
    assert [s for s, w in tui.WORD.items() if strong.search(w)] == ["computed"]
    assert "agree" in tui.WORD["agreed"] and "near" in tui.WORD["sourced"]
    said = {s: verify.uncertainty({"state": s, "evidence": []}) for s in verify.STATES}
    assert "not evidence" in said["agreed"] and "independent" in said["computed"]
    assert [s for s, w in said.items() if "independent" in w] == ["computed"]
    assert not any(strong.search(w) for s, w in said.items() if s in ("sourced", "agreed", "partial", "unsupported"))
