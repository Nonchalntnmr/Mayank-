"""scripts/demo: the live demonstration's evidence pack and guard rails, offline.
- a downloaded document whose bytes are not the manifest's is refused, never used;
- a news release's article text is extracted as paragraphs, scripts and styles dropped;
- the demo refuses to run in the person's real ALTER home;
- every manifest entry names a primary source and a hash, and the refused hosts are listed for the record.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "demo" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "scripts" / "demo"))
    spec.loader.exec_module(mod)
    return mod


def test_a_changed_document_is_refused(tmp_path):
    pack = load("kroger_albertsons_pack")
    cache = tmp_path / "cache"
    cache.mkdir()
    for m in pack.MANIFEST:
        (cache / m["file"]).write_bytes(b"not the document")
    with pytest.raises(SystemExit, match="sha256"):
        pack.build(tmp_path / "out", cache)


def test_release_text_is_the_article_in_paragraphs():
    pack = load("kroger_albertsons_pack")
    raw = (b"<html><nav>menu</nav><article><h1>Title</h1><script>x()</script><p>First &amp; one.</p>"
           b"<p>Second\n  line.</p><p>Media Contact:</p><p>A Person, (555) 555-0100</p></article><footer>f</footer></html>")
    assert pack.html_text(raw) == "Title\n\nFirst & one.\n\nSecond line.\n"


def test_the_manifest_names_sources_and_hashes():
    pack = load("kroger_albertsons_pack")
    assert {m["use"] for m in pack.MANIFEST} == {"pack", "later"}
    for m in pack.MANIFEST:
        assert m["url"].startswith("https://") and len(m["sha256"]) == 64 and m["what"] and m["side"]
    assert pack.REFUSED and "@" not in pack.UA


def test_the_demo_never_runs_in_a_real_home():
    demo = load("live_research_demo")
    with pytest.raises(SystemExit, match="throwaway"):
        demo.main(["--home", str(Path.home() / ".alter" / "x")])


def test_the_budget_refuses_calls_once_spent():
    demo = load("live_research_demo")
    from pcim.adapters.base import ModelResponse, ProviderError, Usage

    class Paid:
        model = "m"

        def generate(self, prompt):
            return ModelResponse("{}", Usage(), 0.2, 1.0, "end", "m", "x")
    ledger = {"spent": 0.0, "calls": 0, "step": "4 live test"}
    log = Path(pytest.importorskip("tempfile").mkdtemp()) / "spend.jsonl"
    b = demo.Budget(Paid(), 0.25, ledger, log)
    b.generate("p")
    b.generate("p")                       # 0.2 < 0.25: allowed, and brings the total to 0.4
    with pytest.raises(ProviderError, match="budget"):
        b.generate("p")
    assert ledger["spent"] == 0.4 and ledger["calls"] == 2 and b.model == "m"
    import json
    rows = [json.loads(x) for x in log.read_text().splitlines()]       # written as the calls happened
    assert [r.get("total_usd") for r in rows] == [0.2, 0.4, 0.4] and rows[-1]["refused"]
    assert all(r["step"] == "4 live test" for r in rows)
