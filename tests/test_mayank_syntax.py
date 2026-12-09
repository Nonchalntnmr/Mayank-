"""Every dashboard script parses as the module the browser loads it as. `node --check` on a .js file with imports does
not say so: it passes a file the browser refuses ("Unexpected token 'else'" passed it), so each is checked as .mjs."""
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize("name", sorted(p.name for p in DASH.glob("*.js")))
def test_the_dashboard_script_parses_as_a_module(tmp_path, name):
    copy = tmp_path / (Path(name).stem + ".mjs")
    shutil.copyfile(DASH / name, copy)
    r = subprocess.run(["node", "--check", str(copy)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
