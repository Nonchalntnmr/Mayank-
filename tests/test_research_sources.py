"""Where a researcher's notes come from: their vault (under its own opt-in) and folders they add. Checked:
- `alter research add` takes .md/.txt from files and folders, skips hidden folders, files over 2 MB and files already
  added, and stores paragraphs as untrusted notes (source "notes") that go to a model only with consent for them;
- a hypothesis test reads the vault only when it was sent to this vendor, never a private note, and a watch sees a
  vault section that is new, and checks an edited one again."""
import json

from pcim import alter, mayank, thirdeye
from pcim.engine import PersonalCI
from pcim.types import Trust
from pcim.workspace import Workspace


class Model:
    """A test, then a watch: every note is a threat; nothing is answered. Keeps what it was sent."""
    model = "m-1"

    def __init__(self):
        self.sent = []

    def generate(self, prompt, max_tokens=None):
        from pcim import invalidate as INV
        from pcim import watch as W
        from pcim.adapters.base import ModelResponse, Usage
        self.sent.append(prompt.user)
        notes = [ln.split("]")[0][1:] for ln in prompt.user.split("<notes>\n")[-1].split("\n</notes>")[0].splitlines()]
        if prompt.system in (INV.DECOMPOSE_SYSTEM, W.START_SYSTEM):
            text = json.dumps({"assumptions": [{"text": "x"}]})
        elif prompt.system == INV.JUDGE_SYSTEM:
            text = json.dumps({"verdicts": [{"note": i, "verdict": "invalidates", "strength": "strong"} for i in notes]})
        elif prompt.system == INV.TOGETHER_SYSTEM:
            text = json.dumps({"invalidators": []})
        elif prompt.system == W.DETECT_SYSTEM:
            text = json.dumps({"threatens": True, "strength": "strong", "why": "w"})
        else:
            text = json.dumps({"items": [], "answered_by": None})
        return ModelResponse(text=text, usage=Usage(1, 1), cost_usd=0.0, latency_ms=1.0, stop_reason="end",
                             model=self.model, provider="mock")


def world(tmp_path):
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    return ci, Workspace(ci)


def test_notes_are_added_from_folders_once_untrusted_and_need_their_own_consent(tmp_path):
    ci, ws = world(tmp_path)
    d = tmp_path / "notes"
    (d / "sub").mkdir(parents=True)
    (d / ".obsidian").mkdir()
    (d / "a.md").write_text("Loggers read high in full sun.\n\nShade cools pavement.")
    (d / "sub" / "b.txt").write_text("Canopy survey flown at noon.")
    (d / ".obsidian" / "c.md").write_text("hidden")
    (d / "big.md").write_bytes(b"x" * (alter.NOTE_MAX_BYTES + 1))
    (d / "img.png").write_bytes(b"\x89PNG")
    r = alter.research_add(ci, "ana", [str(d)])
    assert r == {"files": 2, "items": 3, "skipped": 0, "too_big": 1, "pdfs": 0, "no_text": {}, "other_kinds": {".png": 1},
                 "links": 0, "long_pdfs": 0, "private": 0, "private_sections": 0}
    assert alter.research_add(ci, "ana", [str(d / "a.md")])["skipped"] == 1          # the same bytes: not again
    items = [i for i in ci.memory.current("ana") if i.source == "notes"]
    assert len(items) == 3 and all(i.trust is Trust.UNTRUSTED for i in items)
    m = Model()
    ci.set_adapter("anthropic", "m-1", m)
    ci.consent("ana", "user", "egress", provider="anthropic")
    rep = mayank.invalidate(ci, "ana", "Trees cool streets", provider="anthropic", model="m-1")
    assert "Loggers read high" not in "\n".join(m.sent) and rep["withheld"] >= 3        # no consent for notes yet
    ci.consent("ana", "notes", "egress", provider="anthropic")
    rep = mayank.invalidate(ci, "ana", "Trees cool streets", provider="anthropic", model="m-1")
    assert any("Loggers read high" in it["text"] for it in rep["items"])


def test_the_vault_is_read_only_when_sent_to_this_vendor_never_a_private_note_and_edits_are_checked(tmp_path):
    ci, ws = world(tmp_path)
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "Sensors.md").write_text("# Sensors\nThe pendant loggers read high in full sun by over a degree.\n")
    (vault / "Diary.md").write_text("---\nprivate: true\n---\nSomething nobody should read about the canopy study.\n")
    ci.consent("ana", "user", "egress", provider="anthropic")
    m = Model()
    ci.set_adapter("anthropic", "m-1", m)
    thirdeye.set_source(ws, "ana", "vault", True, vault_path=str(vault), vendors=["openai"])
    mayank.invalidate(ci, "ana", "Trees cool streets", provider="anthropic", model="m-1", ws=ws)
    assert "pendant loggers" not in "\n".join(m.sent)                                   # the vault goes to openai only
    thirdeye.set_source(ws, "ana", "vault", True, vendors=["anthropic"])
    rep = mayank.invalidate(ci, "ana", "Trees cool streets", provider="anthropic", model="m-1", ws=ws)
    sent = "\n".join(m.sent)
    assert "pendant loggers" in sent and "nobody should read" not in sent
    assert any(it["source"] == "vault: Sensors" for it in rep["items"])
    w = mayank.watch_start(ci, "ana", "Trees cool streets", provider="anthropic", model="m-1", ws=ws)
    assert mayank.watch_check(ci, "ana", ws=ws)["checked"] == 0
    (vault / "Sensors.md").write_text("# Sensors\nThe pendant loggers read high in full sun by two degrees.\n")
    r = mayank.watch_check(ci, "ana", ws=ws)
    assert r["checked"] == 1 and r["alerts"][0]["source"] == "vault: Sensors" and w["id"] == r["alerts"][0]["watch"]


def test_a_watch_checks_new_papers_with_queries_the_person_sees_and_nothing_else_goes_out(tmp_path):
    from pcim import papers as P

    class Lit(Model):
        def generate(self, prompt, max_tokens=None):
            from pcim.adapters.base import ModelResponse, Usage
            if prompt.system == P.QUERIES_SYSTEM:
                self.sent.append(prompt.user)
                return ModelResponse(text=json.dumps({"queries": ["street trees air temperature", "logger radiation shield bias"]}),
                                     usage=Usage(1, 1), cost_usd=0.0, latency_ms=1.0, stop_reason="end", model=self.model, provider="mock")
            return super().generate(prompt, max_tokens)

    ci, ws = world(tmp_path)
    ci.consent("ana", "user", "egress", provider="anthropic")
    ci.remember("ana", "My secret field site is behind the old mill", "fact")
    m = Lit()
    ci.set_adapter("anthropic", "m-1", m)
    w = mayank.watch_start(ci, "ana", "Street trees cool city blocks", provider="anthropic", model="m-1", ws=ws)
    pp = mayank.watch_papers(ci, "ana", w["id"], since="2026-12-01", ws=ws)
    assert pp["queries"] == ["street trees air temperature", "logger radiation shield bias"] and pp["on"]
    urls = []

    def get(url):
        urls.append(url)
        return {"results": [{"id": "https://openalex.org/W1", "title": "Canopy does not cool streets at 3 pm",
                             "publication_date": "2026-12-05", "doi": "https://doi.org/10.1/x",
                             "abstract_inverted_index": {"No": [0], "cooling": [1], "found": [2]},
                             "primary_location": {"source": {"display_name": "Urban Climate"}}}]}

    r = mayank.watch_check(ci, "ana", ws=ws, paper_get=get)
    assert r["papers"] == 1 and r["alerts"][0]["url"] == "https://doi.org/10.1/x" and r["alerts"][0]["paper"]
    assert all("mill" not in u and "secret" not in u for u in urls) and len(urls) == 2   # only the queries went out
    assert "from_publication_date%3A2026-12-01" in urls[0]
    assert mayank.watch_check(ci, "ana", ws=ws, paper_get=get)["papers"] == 0            # a paper is checked once
    assert P.abstract({"b": [1], "a": [0]}) == "a b"


def test_when_openalex_says_too_many_requests_the_check_says_so_and_the_paper_comes_next_time(tmp_path):
    import io
    import urllib.error

    from pcim import papers as P

    class Lit(Model):
        def generate(self, prompt, max_tokens=None):
            from pcim.adapters.base import ModelResponse, Usage
            if prompt.system == P.QUERIES_SYSTEM:
                return ModelResponse(text=json.dumps({"queries": ["street trees air temperature"]}), usage=Usage(1, 1),
                                     cost_usd=0.0, latency_ms=1.0, stop_reason="end", model=self.model, provider="mock")
            return super().generate(prompt, max_tokens)

    ci, ws = world(tmp_path)
    ci.consent("ana", "user", "egress", provider="anthropic")
    ci.set_adapter("anthropic", "m-1", Lit())
    w = mayank.watch_start(ci, "ana", "Street trees cool city blocks", provider="anthropic", model="m-1", ws=ws)
    mayank.watch_papers(ci, "ana", w["id"], since="2026-12-01", ws=ws)
    limited = [True]

    def get(url):
        if limited[0]:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, io.BytesIO(b""))
        return {"results": [{"id": "https://openalex.org/W1", "title": "Canopy does not cool streets at 3 pm",
                             "publication_date": "2026-12-05", "doi": "", "abstract_inverted_index": None,
                             "primary_location": None}]}

    r = mayank.watch_check(ci, "ana", ws=ws, paper_get=get)
    assert r["papers"] == 0 and r["paper_problems"] == [{"watch": w["id"], "problem": P.LIMIT_REACHED}]
    assert mayank.watches(ci, "ana")["watches"][0]["papers"]["problem"] == P.LIMIT_REACHED
    limited[0] = False
    r = mayank.watch_check(ci, "ana", ws=ws, paper_get=get)
    assert r["papers"] == 1 and "paper_problems" not in r
    assert mayank.watches(ci, "ana")["watches"][0]["papers"]["problem"] == ""
