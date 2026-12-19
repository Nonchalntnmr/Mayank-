"""The workflow reads only the folder: nothing in it imports a network client, and it runs with every socket refused."""
import socket
from pathlib import Path
import subprocess
import sys

from invest_support import run


def test_the_package_pulls_in_no_network_client_or_outside_source():
    src = str(Path(__file__).resolve().parents[1] / "src")
    code = (f"import sys; sys.path.insert(0, {src!r}); import pcim.invest.run, pcim.invest.cli; "
            "bad=[m for m in ('urllib.request','http.client','requests','httpx','ssl','pcim.papers','pcim.retractions',"
            "'pcim.adapters') if m in sys.modules]; print(bad)")
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                         env={"PATH": ""}, cwd=str(Path(src).parent))
    assert out.stdout.strip() == "[]", out.stderr


def test_the_whole_chain_runs_with_sockets_refused(tmp_path, monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a network connection was attempted")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    r = run(tmp_path, monkeypatch, out=tmp_path / "o")
    assert r["tag_counts"]
