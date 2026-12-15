#!/usr/bin/env python3
"""Serve a static build on this machine with the response headers its vercel.json gives the host, so the journeys
before a release run under the same content security policy the public site will send.

    python scripts/mayank_site/serve_static.py <site folder> <port>

Only the `headers` of vercel.json are honoured: sources the host would match on every path ("/(.*)"), and folder
sources ("/static/(.*)"), which are sent with the files under that folder.
"""
from __future__ import annotations

import functools
import http.server
import json
import sys
from pathlib import Path


def headers_for(site: Path) -> list[tuple[str, str]]:
    conf = site / "vercel.json"
    if not conf.is_file():
        return []
    out = []
    for rule in json.loads(conf.read_text()).get("headers", []):
        if rule.get("source") == "/(.*)":
            out += [(h["key"], h["value"]) for h in rule.get("headers", [])]
    return out


def folder_headers_for(site: Path) -> list[tuple[str, list[tuple[str, str]]]]:
    """The rules for one folder ("/static/(.*)"): the folder's path prefix, and its headers."""
    conf = site / "vercel.json"
    if not conf.is_file():
        return []
    out = []
    for rule in json.loads(conf.read_text()).get("headers", []):
        src = rule.get("source", "")
        if src != "/(.*)" and src.endswith("/(.*)") and "(" not in src[:-4]:
            out.append((src[:-4], [(h["key"], h["value"]) for h in rule.get("headers", [])]))
    return out


class Handler(http.server.SimpleHTTPRequestHandler):
    extra: list[tuple[str, str]] = []
    folders: list[tuple[str, list[tuple[str, str]]]] = []

    def end_headers(self):
        for k, v in self.extra:
            self.send_header(k, v)
        path = self.path.split("?", 1)[0]
        for prefix, headers in self.folders:
            if path.startswith(prefix):
                for k, v in headers:
                    self.send_header(k, v)
        super().end_headers()

    def log_message(self, *a):
        pass


def main(argv=None) -> int:
    site, port = Path((argv or sys.argv[1:])[0]).resolve(), int((argv or sys.argv[1:])[1])
    Handler.extra, Handler.folders = headers_for(site), folder_headers_for(site)
    http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(site))).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
