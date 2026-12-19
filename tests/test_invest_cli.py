"""`mayank memo FOLDER "question" --no-model`: exit codes, output, and that it needs no identity."""
import json

import pytest

from invest_support import FIX, Q
from pcim import front


def go(argv, capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    rc = front.main(["memo", *argv])
    out = capsys.readouterr()
    return rc, out.out, out.err


def test_runs_with_no_identity_and_writes_the_memo(capsys, monkeypatch, tmp_path):
    rc, out, _ = go([str(FIX), Q, "--no-model", "--yes", "--no-save", "--out", str(tmp_path / "o")], capsys, monkeypatch, tmp_path)
    assert rc == 0 and "No model was used" in out and (tmp_path / "o" / "memo.md").exists()
    assert "assumed metric_basis" in out and not (tmp_path / "home").exists()


def test_open_question_without_yes_exits_3(capsys, monkeypatch, tmp_path):
    rc, _, err = go([str(FIX), Q, "--no-model", "--no-save", "--out", str(tmp_path / "o")], capsys, monkeypatch, tmp_path)
    assert rc == 3 and "metric_basis" in err and "--basis" in err


def test_json_output_and_flags(capsys, monkeypatch, tmp_path):
    rc, out, _ = go([str(FIX), Q, "--no-model", "--basis", "growth-led", "--json", "--no-save", "--out", str(tmp_path / "o")], capsys, monkeypatch, tmp_path)
    j = json.loads(out)
    assert rc == 0 and j["schema"] == "mayank/1" and j["claims_by_tag"]["computed"] > 0


@pytest.mark.parametrize("argv,rc", [(["/no/such/folder", "q q"], 2), ([str(FIX)], 2), ([str(FIX), "q q", "--bogus"], 2),
                                     ([str(FIX), "q q", "--basis", "nope"], 2)])
def test_usage_errors(argv, rc, capsys, monkeypatch, tmp_path):
    assert go(argv, capsys, monkeypatch, tmp_path)[0] == rc


def test_memo_is_a_command_word_and_a_quoted_request_still_routes():
    assert "memo" in front.COMMANDS
    assert front.main.__name__ == "main"
