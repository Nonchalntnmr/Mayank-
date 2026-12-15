"""The public demonstration's response headers (scripts/mayank_static.py writes them into vercel.json, and
scripts/mayank_site/serve_static.py sends them on this machine before a release). Checked:
- every inline script is allowed by its own hash and nothing else inline runs: no 'unsafe-inline' for scripts;
- the page cannot be framed, types are not sniffed, and the referrer and permissions policies are set;
- the local server sends exactly what vercel.json gives the host."""
import base64
import hashlib
import json
import sys
import threading
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "scripts" / "mayank_site"))
import mayank_static as S  # noqa: E402
import serve_static  # noqa: E402

PAGE = '<script>window.A = 1;</script><script type="module" src="/static/app.js"></script><SCRIPT>b()</SCRIPT>'


def sha(code: str) -> str:
    return f"'sha256-{base64.b64encode(hashlib.sha256(code.encode()).digest()).decode()}'"


def test_inline_scripts_are_allowed_by_hash_and_scripts_with_a_src_are_not_hashed():
    assert S.inline_hashes([PAGE, PAGE]) == sorted([sha("window.A = 1;"), sha("b()")])


def test_the_policy_allows_no_inline_script_and_no_framing():
    h = {x["key"]: x["value"] for x in S.security_headers([PAGE])}
    script = next(d for d in h["Content-Security-Policy"].split("; ") if d.startswith("script-src"))
    assert "'unsafe-inline'" not in script and "'unsafe-eval'" not in script and sha("b()") in script
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"] and "object-src 'none'" in h["Content-Security-Policy"]
    assert h["X-Content-Type-Options"] == "nosniff" and h["X-Frame-Options"] == "DENY"
    assert h["Referrer-Policy"] and "camera=(self)" in h["Permissions-Policy"] and "geolocation=()" in h["Permissions-Policy"]


def test_vercel_json_is_written_from_the_built_pages_and_served_locally_as_written(tmp_path):
    (tmp_path / "index.html").write_text(PAGE)
    (tmp_path / "why.html").write_text("<script>w()</script>")
    S.write_headers(tmp_path)
    conf = json.loads((tmp_path / "vercel.json").read_text())
    csp = next(x["value"] for x in conf["headers"][0]["headers"] if x["key"] == "Content-Security-Policy")
    assert conf["headers"][0]["source"] == "/(.*)" and sha("w()") in csp and sha("window.A = 1;") in csp
    import functools
    import http.server
    serve_static.Handler.extra = serve_static.headers_for(tmp_path)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(serve_static.Handler, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/why.html", timeout=10) as r:
            assert r.headers["Content-Security-Policy"] == csp and r.headers["X-Content-Type-Options"] == "nosniff"
    finally:
        srv.shutdown()


def test_static_and_data_files_may_be_reused_for_a_while_and_the_pages_are_always_checked(tmp_path):
    """Reviewer 24: every file was sent with max-age=0. The scripts and data are not content-hashed, so nothing is
    immutable: they are reused for a while and checked in the background after that; the pages keep the host default."""
    (tmp_path / "index.html").write_text(PAGE)
    (tmp_path / "static").mkdir()
    (tmp_path / "static" / "a.js").write_text("1")
    S.write_headers(tmp_path)
    rules = {r["source"]: {h["key"]: h["value"] for h in r["headers"]} for r in json.loads((tmp_path / "vercel.json").read_text())["headers"]}
    assert "Cache-Control" not in rules["/(.*)"]
    for src in ("/static/(.*)", "/data/(.*)"):
        cc = rules[src]["Cache-Control"]
        assert "max-age=" in cc and "immutable" not in cc and "stale-while-revalidate" in cc
    import functools
    import http.server
    serve_static.Handler.extra = serve_static.headers_for(tmp_path)
    serve_static.Handler.folders = serve_static.folder_headers_for(tmp_path)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(serve_static.Handler, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        with urllib.request.urlopen(base + "/static/a.js?v=1", timeout=10) as r:
            assert r.headers["Cache-Control"] == rules["/static/(.*)"]["Cache-Control"] and r.headers["X-Content-Type-Options"] == "nosniff"
        with urllib.request.urlopen(base + "/index.html", timeout=10) as r:
            assert r.headers["Cache-Control"] is None
    finally:
        srv.shutdown()
        serve_static.Handler.folders = []
