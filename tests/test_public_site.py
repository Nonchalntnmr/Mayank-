"""The public MAYANK site (site/, built by scripts/mayank_static.py through scripts/site_build.py): the
sandbox's JavaScript reproduces the shared belief vectors, the vectors follow the reference formulas,
and the build keeps the demo at / with the intro, the sandbox and "what's real" laid over it, loading
nothing from another origin. The browser pass is tests/browser/public_site.cjs (needs Playwright)."""
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import site_build  # noqa: E402


@pytest.mark.skipif(not shutil.which("node"), reason="the browser arithmetic check needs Node.js")
def test_browser_belief_math_reproduces_the_shared_vectors():
    r = subprocess.run(["node", str(ROOT / "tests" / "test_site_beliefs.cjs")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_shared_vectors_follow_the_reference_formulas():
    v = json.loads((ROOT / "tests" / "fixtures" / "beliefs_vectors.json").read_text())
    bf, (lo, hi), (plo, phi) = v["bayes_factors"], v["stated_clamp"], v["posterior_clamp"]

    def own(p0, evidence):
        p = min(hi, max(lo, p0))
        x = math.log(p / (1 - p)) + sum((1 if d == "supports" else -1) * math.log(bf[s]) for d, s in evidence)
        return min(phi, max(plo, 1 / (1 + math.exp(-x))))
    for c in v["cases"]:
        if "own" in c:
            assert own(c["p0"], c["evidence"]) == pytest.approx(c["own"], abs=1e-12), c["name"]
        elif "effective" in c:
            assert math.prod([c["own_p"], *c["assumption_ps"]]) == pytest.approx(c["effective"], abs=1e-12), c["name"]
        else:
            assert (c["p"] - c["outcome"]) ** 2 == pytest.approx(c["brier"], abs=1e-12), c["name"]


def test_the_site_is_laid_over_the_demo_and_loads_nothing_from_elsewhere(tmp_path):
    out = tmp_path / "site"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "mayank_static.py"), "--out", str(out), "--steps", "2",
                        "--pause", "0"], capture_output=True, text=True, timeout=300,
                       env={"PCIM_EMBEDDER": "hashing-512", "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr
    page = (out / "index.html").read_text()
    assert "window.MAYANK_STATIC" in page and '"/static/mayank-app.js"' in page   # the demo is still the site
    assert "Intelligence should compound." in page and 'id="ms-intro"' in page
    assert 'id="ms-sandbox"' in page and 'id="ms-real"' in page and 'id="b-form"' in page and "data-calibration" in page
    assert "<!-- SANDBOX -->" not in page and not (out / "demo").exists() and not (out / "mind").exists()
    sandbox = (out / "sandbox" / "index.html").read_text()
    assert 'id="b-form"' in sandbox and "Content-Security-Policy" in sandbox and "connect-src 'none'" in sandbox
    for name in site_build.ASSETS:
        assert (out / "assets" / name).is_file()
    for html in (page, sandbox):
        site_build.local_only(html, "page")        # raises on any off-site script, stylesheet or image
    for f in (out / "assets").iterdir():
        assert "fetch(" not in f.read_text() and "XMLHttpRequest" not in f.read_text()
    field = json.loads((out / "data" / "field.json").read_text())
    assert field["entities"] and all(e["demo"] for e in field["entities"])


def test_local_only_refuses_an_off_site_script():
    with pytest.raises(SystemExit):
        site_build.local_only('<script src="https://cdn.example.org/x.js"></script>', "page")
    with pytest.raises(SystemExit):
        site_build.local_only('<link rel="stylesheet" href="//fonts.example.org/a.css">', "page")
    site_build.local_only('<a href="https://github.com/">a link is not a load</a><img src="data:image/png;base64,">', "page")
