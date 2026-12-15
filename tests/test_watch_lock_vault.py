"""One check per watch at a time, and the vault as a researcher keeps it. Checked:
- two checks of one watch at once (two threads, or another process holding the lock) never check a note twice:
  the second reports the watch `busy`; the retraction check likewise reports "already running";
- a stop, a rating or the retraction switch changed while a check runs survives the check's save;
- the vault never reads a note tagged `private` (a `tags:` list or a YAML block list) nor a `#private` section
  (with what is under it), and reads a YAML block list of aliases;
- a vault section keeps its id when edited: the watch checks it again and updates its one alert, never doubles it;
- a watch saved with the old ids (a hash of the words) checks nothing again and moves its alerts to the new ids;
- a PDF in the vault is read only when a readable note links to it, never from an excluded folder, and its DOIs
  reach the retraction check."""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from pcim import mayank, pdftext, thirdeye, vault
from pcim.engine import PersonalCI
from pcim.workspace import Workspace

ROOT = Path(__file__).resolve().parents[1]
needs_reader = pytest.mark.skipif(not pdftext.available(), reason="pypdf (the pdf extra) is not installed")


class Model:
    """Every note threatens; nothing answers it. `hold` makes the detect call wait (a slow model)."""
    model = "m-1"

    def __init__(self):
        self.detected = []
        self.hold = None
        self.during = None

    def generate(self, prompt, max_tokens=None):
        from pcim import watch as W
        from pcim.adapters.base import ModelResponse, Usage
        if prompt.system == W.DETECT_SYSTEM:
            self.detected.append(prompt.user)
            if self.during:
                f, self.during = self.during, None
                f()
            if self.hold:
                self.hold.wait(10)
        text = {W.START_SYSTEM: {"assumptions": [{"text": "the loggers read true"}]},
                W.DETECT_SYSTEM: {"threatens": True, "strength": "strong", "why": "w"}}.get(prompt.system,
                                                                                           {"answered_by": None})
        return ModelResponse(text=json.dumps(text), usage=Usage(1, 1), cost_usd=0.0, latency_ms=1.0,
                             stop_reason="end", model="m-1", provider="mock")


def world(tmp_path, with_vault=False):
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    ci.consent("ana", "user", "egress", provider="anthropic")
    m = Model()
    ci.set_adapter("anthropic", "m-1", m)
    ws = Workspace(ci)
    v = tmp_path / "vault"
    if with_vault:
        v.mkdir()
        thirdeye.set_source(ws, "ana", "vault", True, vault_path=str(v), vendors=["anthropic"])
    return ci, ws, m, v


def watch(ci, ws):
    return mayank.watch_start(ci, "ana", "Street trees cool city blocks", provider="anthropic", model="m-1", ws=ws)


# ------------------------------------------------------------------------------------------------- the lock
def test_two_checks_at_once_never_check_a_note_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(mayank, "LOCK_WAIT", 0.2)
    ci, ws, m, _ = world(tmp_path)
    w = watch(ci, ws)
    ci.remember("ana", "Loggers at the mill read 3 C high in full sun", "fact")
    m.hold = threading.Event()
    first = {}
    t = threading.Thread(target=lambda: first.update(mayank.watch_check(ci, "ana", ws=ws)))
    t.start()
    for _ in range(200):
        if m.detected:
            break
        time.sleep(0.01)
    second = mayank.watch_check(ci, "ana", ws=ws)
    m.hold.set()
    t.join(10)
    assert second["checked"] == 0 and second["watches"] == [{"id": w["id"], "new": 0, "pending": None, "busy": True}]
    assert first["checked"] == 1 and len(first["alerts"]) == 1 and len(m.detected) == 1
    saved = mayank._watches(ci, "ana")["watches"][w["id"]]
    assert len(saved["alerts"]) == 1 and len(saved["seen"]) == len(set(saved["seen"]))
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 0             # nothing left: it was checked once


def _lock_file(ci, name):
    digest = hashlib.sha256(f"ana:{name}".encode()).hexdigest()[:24]
    return Path(ci.store.path).parent / f".mayank-check-{digest}.lock"


def _hold_in_another_process(path):
    code = ("import fcntl, os, sys, time\n"
            "fd = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR, 0o600)\n"
            "fcntl.flock(fd, fcntl.LOCK_EX)\n"
            "print('held', flush=True)\n"
            "sys.stdin.read()\n")
    p = subprocess.Popen([sys.executable, "-c", code, str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True)
    assert p.stdout.readline().strip() == "held"
    return p


def test_a_check_in_another_process_holds_the_watch_and_the_retraction_check(tmp_path, monkeypatch):
    monkeypatch.setattr(mayank, "LOCK_WAIT", 0.1)
    ci, ws, m, _ = world(tmp_path)
    w = watch(ci, ws)
    mayank.retractions_on(ci, "ana", True)
    ci.remember("ana", "Loggers at the mill read 3 C high in full sun", "fact")
    p = _hold_in_another_process(_lock_file(ci, f"watch:{w['id']}"))
    q = _hold_in_another_process(_lock_file(ci, "retractions"))
    try:
        r = mayank.watch_check(ci, "ana", ws=ws, retract_get=lambda url: pytest.fail("no Crossref call"))
        assert r["checked"] == 0 and r["watches"][0]["busy"] and not m.detected
        assert r["retractions"]["skipped"] == "a retraction check is already running"
    finally:
        p.communicate("")
        q.communicate("")
    assert mayank.watch_check(ci, "ana", ws=ws, retract_get=lambda url: {"message": {"items": []}})["checked"] == 1


def test_a_stop_or_a_rating_made_while_a_check_runs_is_kept(tmp_path):
    ci, ws, m, _ = world(tmp_path)
    w = watch(ci, ws)
    ci.remember("ana", "Loggers at the mill read 3 C high in full sun", "fact")
    first = mayank.watch_check(ci, "ana", ws=ws)["alerts"][0]
    ci.remember("ana", "Canopy survey flown at noon in May", "fact")

    def meanwhile():           # the panel, while the CLI's check waits on the model
        mayank.alert_feedback(ci, "ana", w["id"], first["note"], "useful")
        mayank.watch_stop(ci, "ana", w["id"])
        mayank.retractions_on(ci, "ana", True)
    m.during = meanwhile
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 1
    saved = mayank._watches(ci, "ana")["watches"][w["id"]]
    assert saved["stopped"] is True and len(saved["alerts"]) == 2
    assert saved["alerts"][0]["feedback"]["verdict"] == "useful"
    assert mayank.retractions(ci, "ana")["on"] is True


def test_the_retraction_check_keeps_a_switch_turned_off_while_it_ran(tmp_path):
    ci, ws, _m, _ = world(tmp_path)
    mayank.retractions_on(ci, "ana", True)
    ci.remember("ana", "As shown in doi:10.1234/abc.5678 the loggers drift.", "fact")

    def get(url):
        mayank.retractions_on(ci, "ana", False)
        return {"message": {"items": []}}
    mayank.retractions_check(ci, "ana", get=get, force=True)
    assert mayank.retractions(ci, "ana")["on"] is False


# ------------------------------------------------------------------------------------------ what is private
def test_private_tags_and_private_sections_are_never_read(tmp_path):
    v = tmp_path / "v"
    v.mkdir()
    (v / "Tagged.md").write_text("---\ntags: [project, Private]\n---\nThe grant reviewers were wrong about canopy.\n")
    (v / "Block.md").write_text("---\ntitle: x\ntags:\n  - field\n  - '#private'\n---\nMy salary talk notes go here.\n")
    (v / "Open.md").write_text(
        "---\naliases:\n  - Heat study\n  - UHI\n---\n# Open\nLoggers were shaded in the second season.\n"
        "## Reviews #private\nReviewer two is my old advisor and hates the design.\n"
        "### Replies\nWhat I really think of reviewer two and the whole panel.\n"
        "## Methods\nPendant loggers sat under radiation shields at 2 m height.\n"
        "```\n## not a heading #private\n```\n")
    vt = vault.Vault(str(v))
    assert sorted(vt.private) == ["Block.md", "Tagged.md"] and vt.private_sections == 1
    text = "\n".join(s["text"] for s in vt.sections) + "\n".join(d["body"] for d in vt.notes.values())
    assert "advisor" not in text and "really think" not in text and "salary" not in text and "grant" not in text
    assert "radiation shields" in text and "not a heading" in text
    assert vt.resolve("UHI") == "Open" and vt.resolve("Heat study") == "Open"


def test_a_private_tag_is_never_sent_to_a_model(tmp_path):
    ci, ws, m, v = world(tmp_path, with_vault=True)
    (v / "Diary.md").write_text("---\ntags:\n  - private\n---\nSomething nobody should read about canopy.\n")
    (v / "Field.md").write_text("# Field\nThe loggers sat in full sun all summer long, unshielded.\n"
                                "## Gossip #private\nWho slept through the canopy survey again and again.\n")
    watch(ci, ws)
    (v / "Field2.md").write_text("# Field2\nA second logger array was placed under tree cover in June.\n")
    mayank.watch_check(ci, "ana", ws=ws)
    sent = "\n".join(m.detected)
    assert "second logger array" in sent and "nobody should read" not in sent and "slept through" not in sent


# ------------------------------------------------------------------------------------------------ stable ids
def test_an_edited_section_keeps_its_id_and_its_one_alert(tmp_path):
    ci, ws, m, v = world(tmp_path, with_vault=True)
    note = v / "Sensors.md"
    note.write_text("# Sensors\nThe pendant loggers read high in full sun by over a degree.\n")
    before = mayank._vault_sections(thirdeye.settings(ws, "ana"))[0]
    w = watch(ci, ws)
    note.write_text("# Sensors\nThe pendant loggers read high in full sun by two degrees.\n")
    after = mayank._vault_sections(thirdeye.settings(ws, "ana"))[0]
    assert [s["id"] for s in before] == [s["id"] for s in after] and before[0]["hash"] != after[0]["hash"]
    r = mayank.watch_check(ci, "ana", ws=ws)
    assert r["checked"] == 1 and r["watches"][0]["edited"] == 1 and r["alerts"][0]["note"] == after[0]["id"]
    mayank.alert_feedback(ci, "ana", w["id"], after[0]["id"], "knew")
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 0                          # unchanged: not again
    note.write_text("# Sensors\nThe pendant loggers read high in full sun by three degrees.\n")
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 1
    saved = mayank._watches(ci, "ana")["watches"][w["id"]]
    assert len(saved["alerts"]) == 1 and "three degrees" in saved["alerts"][0]["text"]
    assert saved["alerts"][0]["edited"] and not saved["alerts"][0].get("feedback")    # a rating of the old words goes
    assert len(saved["seen"]) == len(set(saved["seen"]))


def test_a_watch_saved_with_the_old_ids_checks_nothing_again(tmp_path):
    ci, ws, m, v = world(tmp_path, with_vault=True)
    (v / "Sensors.md").write_text("# Sensors\nThe pendant loggers read high in full sun by over a degree.\n"
                                  "## Shade\nShaded blocks were cooler by eleven degrees at noon in July.\n")
    secs = mayank._vault_sections(thirdeye.settings(ws, "ana"))[0]
    w = watch(ci, ws)

    def as_before(doc):        # what a watch saved before this change holds: the old ids, no hashes
        x = doc["watches"][w["id"]]
        x["seen"] = [i for i in x["seen"] if not i.startswith("vault:")] + [s["legacy"] for s in secs]
        x.pop("hashes", None)
        x["alerts"] = [{"note": secs[1]["legacy"], "text": secs[1]["text"], "at": "2026-12-01T00:00:00+00:00",
                        "feedback": {"verdict": "useful", "at": "2026-12-02T00:00:00+00:00"}}]
        return json.dumps(doc).encode()
    ci.store.update_policy_state("ana", mayank.WATCH_STATE, lambda cur: as_before(json.loads(cur)))
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 0 and not m.detected
    saved = mayank._watches(ci, "ana")["watches"][w["id"]]
    assert saved["alerts"][0]["note"] == secs[1]["id"] and saved["alerts"][0]["feedback"]["verdict"] == "useful"
    assert saved["hashes"] == {s["id"]: s["hash"] for s in secs}
    assert mayank.alert_feedback(ci, "ana", w["id"], secs[1]["id"], "noise")["noise"] == 1


# ------------------------------------------------------------------------------------------------ vault PDFs
def _pdf(path, lines):
    sys.path.insert(0, str(ROOT / "tests"))
    from test_research_pdf import make_pdf
    path.write_bytes(make_pdf([lines]))


PAPER = ["Street canopy and surface heat in forty city blocks of the old town",
         "We measured surface temperature under canopy and in full sun across",
         "forty blocks. Shaded pavement was cooler by eleven degrees at noon in",
         "July. The loggers in full sun were not shielded, which may inflate it.",
         "See doi:10.5555/heat.2019.01 for the earlier satellite estimates of it.",
         "Further sentences about canopy cover and cooling in dense city blocks."]


@needs_reader
def test_a_vault_pdf_is_read_only_when_a_readable_note_links_to_it(tmp_path):
    ci, ws, m, v = world(tmp_path, with_vault=True)
    (v / "files").mkdir()
    (v / "Journal").mkdir()
    _pdf(v / "files" / "canopy.pdf", PAPER)
    _pdf(v / "files" / "unlinked.pdf", [ln.replace("canopy", "orchard") for ln in PAPER])
    _pdf(v / "Journal" / "hidden.pdf", [ln.replace("canopy", "hedgerow") for ln in PAPER])
    (v / "Reading.md").write_text("# Reading\nThe heat paper I keep going back to: ![[canopy.pdf]] and also "
                                  "[[Journal/hidden.pdf]] for the hedgerow side of the story.\n")
    thirdeye.set_vault_exclude(ws, "ana", "Journal")
    st = thirdeye.settings(ws, "ana")
    secs = mayank._vault_sections(st)[0]
    pdf = [s for s in secs if s.get("pdf")]
    assert pdf and {s["pdf"] for s in pdf} == {os.path.join("files", "canopy.pdf")}
    assert all(s["text"] and s["source"] == "vault: canopy.pdf" for s in pdf)
    text = "\n".join(s["text"] for s in secs)
    assert "orchard" not in text and "hedgerow blocks" not in text
    assert "10.5555/heat.2019.01" in mayank.citations(ci, "ana", ws)
    assert [s["id"] for s in mayank._vault_sections(st)[0]] == [s["id"] for s in secs]   # stable, and from the cache


def test_a_watch_without_hashes_takes_the_words_of_today_as_its_baseline(tmp_path):
    ci, ws, m, v = world(tmp_path, with_vault=True)
    note = v / "Sensors.md"
    note.write_text("# Sensors\nThe pendant loggers read high in full sun by over a degree.\n")
    w = watch(ci, ws)
    ci.store.update_policy_state("ana", mayank.WATCH_STATE, lambda cur: json.dumps(
        {**json.loads(cur), "watches": {w["id"]: {**json.loads(cur)["watches"][w["id"]], "hashes": {}}}}).encode())
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 0
    note.write_text("# Sensors\nThe pendant loggers read high in full sun by two degrees.\n")
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 1
