"""The fixes for CodeQL's first scan: the relays cannot split a response, the egress audit's report
cannot confirm a known id and parses query strings in linear time, and MAYANK's source errors say
what failed, never where on this machine.
"""
import http.client
import importlib.util
import json
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from pcim import mayank
from pcim.adapters import cli_probe

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- the relays (response splitting)

class _UpstreamResponse:
    status = 200

    def __init__(self, headers):
        self._headers, self._body = headers, b"ok"

    def getheaders(self):
        return self._headers

    def read1(self, n):
        body, self._body = self._body, b""
        return body


class _Upstream:
    """Stands in for api.anthropic.com: answers with header values that carry CR and LF."""

    def __init__(self, host, timeout=None):
        pass

    def request(self, method, path, body=None, headers=None):
        pass

    def getresponse(self):
        return _UpstreamResponse([("Content-Type", "text/plain\r\nSet-Cookie: stolen=1"),
                                  ("X-Folded", "a,\r\n b")])

    def close(self):
        pass


def test_the_probe_relay_cannot_be_made_to_split_its_response(monkeypatch):
    monkeypatch.setattr(http.client, "HTTPSConnection", _Upstream)
    relay = cli_probe.Relay()
    threading.Thread(target=relay.serve_forever, daemon=True).start()
    try:
        with socket.create_connection(relay.server_address, timeout=5) as s:
            s.sendall(b"GET /v1/models HTTP/1.1\r\nHost: relay\r\nConnection: close\r\n\r\n")
            raw = b""
            while chunk := s.recv(65536):
                raw += chunk
    finally:
        relay.shutdown()
        relay.server_close()
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode().split("\r\n")
    assert not any(line.lower().startswith("set-cookie") for line in lines), lines  # no injected header
    assert "Content-Type: text/plainSet-Cookie: stolen=1" in lines  # the value stayed on its own line
    assert "X-Folded: a, b" in lines  # a folded value is unfolded
    assert body == b"ok"


@pytest.fixture(scope="module")
def audit_egress():
    saved = list(sys.path)
    try:
        spec = importlib.util.spec_from_file_location("audit_egress", ROOT / "scripts" / "audit_egress.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved
    return module


@pytest.mark.parametrize("relay", ["cli_probe", "audit_egress"])
def test_both_relays_put_a_header_on_one_line(relay, audit_egress):
    line = (cli_probe if relay == "cli_probe" else audit_egress)._header_line
    assert line("text/plain\r\nSet-Cookie: stolen=1") == "text/plainSet-Cookie: stolen=1"
    assert line("a,\r\n b") == "a, b"
    assert line("plain") == "plain"


# ---------------------------------------------------------------- the egress audit's report

def test_an_id_label_compares_ids_but_carries_nothing_of_them(audit_egress):
    import hashlib

    account = "3f2a9c1e-5b7d-4e8f-a0b1-c2d3e4f5a6b7"
    first, again, other = audit_egress._fp(account), audit_egress._fp(account), audit_egress._fp("someone-else")
    assert first == again and first != other  # equal ids, equal labels: the analysis still works
    assert account not in first and hashlib.sha256(account.encode()).hexdigest()[:10] != first
    assert first.startswith("id") and first[2:].isdigit()  # a counter, not a digest of the value


def test_query_keys_are_parsed_in_linear_time(audit_egress):
    assert audit_egress._query_keys("/v1/messages?beta=true&x=&flag") == ["beta", "flag", "x"]
    assert audit_egress._query_keys("/v1/messages") == []
    hostile = "/v1/messages?" + "?" * 200_000  # quadratic for the old [?&]([^=&]+)= regex
    started = time.perf_counter()
    audit_egress._query_keys(hostile)
    assert time.perf_counter() - started < 2.0


# ---------------------------------------------------------------- MAYANK's source errors

def test_a_source_error_reaches_the_page_as_a_fixed_phrase_and_the_log_without_paths(caplog):
    field = mayank._Field()

    def unreadable():
        raise FileNotFoundError(2, "No such file or directory", "/Users/someone/Documents/Some Person OS/notes/a.md")

    field.source("vault", unreadable)
    assert field.sources[-1]["error"] == "a file it reads is missing"  # nothing of the exception's text
    assert "vault source failed: FileNotFoundError: [Errno 2] No such file or directory: 'a.md'" in caplog.text
    assert "Some Person" not in caplog.text and "/Users/" not in caplog.text  # the log says what, never where


@pytest.mark.parametrize("error,said", [
    (FileNotFoundError(2, "gone"), "a file it reads is missing"),
    (PermissionError(13, "no"), "permission denied"),
    (TimeoutError(), "it timed out"),
    (subprocess.TimeoutExpired(["git", "log"], 5), "a command it runs timed out"),
    (subprocess.CalledProcessError(1, ["git", "log"]), "a command it runs failed"),
    (sqlite3.DatabaseError("file is not a database"), "its database could not be read"),
    (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), "a file it reads is not text"),
    (json.JSONDecodeError("Expecting value", "x", 0), "a file it reads is damaged"),
    (ValueError("bad"), "its data could not be read"),
    (IsADirectoryError(21, "dir"), "it could not be read"),
    (RuntimeError("anything"), "it failed unexpectedly"),
])
def test_each_error_type_gets_its_phrase_subclasses_first(error, said):
    assert mayank._source_error(error) == said


@pytest.mark.parametrize("text,shown", [
    ("cannot read '/home/a b/c d/e.md'", "cannot read 'e.md'"),
    ('bad config in "/etc/app dir/x.toml"', 'bad config in "x.toml"'),
    ("bad config in /etc/app/x.toml now", "bad config in x.toml now"),
    ("~/Documents/vault/a.md is gone", "a.md is gone"),
    ("fetch https://api.example.com/v1/x failed", "fetch https://api.example.com/v1/x failed"),
    ("ratio 3/4, and/or stays", "ratio 3/4, and/or stays"),
    ("database damaged", "database damaged"),
])
def test_paths_in_an_error_are_cut_to_their_last_part(text, shown):
    assert mayank._no_paths(ValueError(text)) == shown
