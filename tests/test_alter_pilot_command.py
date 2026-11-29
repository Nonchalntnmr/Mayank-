"""`alter pilot`: PILOT.md §5's "Per task" as one command (log, start from a known commit, scan, sheet row).
Temp homes, a temp git repository, fake identifiers and the mock agent: no model is called, nothing real is
touched, and nothing here waits for input."""

import builtins
import csv
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from pcim import alter, cli, identity_scan, pilot
from pcim import goals as G
from pcim import pilot_sheet as S
from pcim import terminal as T

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
FAKE = "fakeperson"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def env(tmp_path, monkeypatch):
    marks = tmp_path / "marks.json"
    marks.write_text(json.dumps({"username ($USER)": FAKE}))
    for k, v in dict(PCIM_HOME=str(tmp_path / "home"), ALTER_PILOT_DIR=str(tmp_path / "pilot"),
                     ALTER_HOME=str(tmp_path / "alterhome"), SCAN_IDENTITY_MARKERS=str(marks),
                     GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="T",
                     GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="T",
                     GIT_COMMITTER_EMAIL="t@example.com").items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PCIM_CLI_REQUIRE_ISOLATION", raising=False)
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    repo = tmp_path / "proj"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    monkeypatch.chdir(repo)
    assert alter.main(["init", "--tests", f"{PY} -c \"print('1 passed')\""]) == 0
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    return repo


def tty(monkeypatch, answers):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    it = iter(answers)

    def fake_input(prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise AssertionError(f"asked more than expected: {prompt!r}") from None

    monkeypatch.setattr(builtins, "input", fake_input)


def start(*extra, task="fix add"):
    return alter.main(["pilot", task, "--estimate", "20", "--model", "mock:mock-agent", *extra])


def goal_ids():
    ci, uid = T._open()
    return [g.id for g in G.GoalStore(ci).list(uid)]


def log():
    ci, uid = T._open()
    return pilot.log_entries(ci, uid)


def sheet(tmp_path, who="P01"):
    return tmp_path / "pilot" / f"{who}_PILOT_SHEET.csv"


ANSWERS = ["fix", "2", "yes", "12", "3", "no", "no", "", "fine"]  # deliberate_interrupt takes its suggestion


# --------------------------------------------------------------------------- refusals
def test_refuses_outside_a_project(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert alter.main(["pilot", "x", "--estimate", "5"]) == 2
    assert "not a project" in capsys.readouterr().err


def test_refuses_a_project_that_is_not_a_git_repository(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.chdir(plain)
    assert alter.main(["init", "--tests", f"{PY} -c pass"]) == 0
    assert alter.main(["pilot", "x", "--estimate", "5", "--participant", "P01"]) == 2
    assert "not a git repository" in capsys.readouterr().err
    assert log() == [] and not (tmp_path / "pilot").exists()


@pytest.mark.parametrize("dirty", ["tracked", "untracked"])
def test_refuses_a_dirty_tree_and_changes_nothing(env, capsys, dirty):
    repo = env
    (repo / ("calc.py" if dirty == "tracked" else "new.txt")).write_text("changed\n")
    before = git(repo, "status", "--porcelain"), git(repo, "rev-parse", "HEAD"), git(repo, "stash", "list")
    assert start("--participant", "P01") == 2
    err = capsys.readouterr().err
    assert "Commit or stash" in err and "does not do it for you" in err
    assert (git(repo, "status", "--porcelain"), git(repo, "rev-parse", "HEAD"), git(repo, "stash", "list")) == before
    assert log() == [] and goal_ids() == []


def test_refuses_without_a_commit(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    assert cli.main(["init", "--user", "u", "--providers", "mock"]) == 0
    repo = tmp_path / "empty"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    monkeypatch.chdir(repo)
    assert alter.main(["init", "--tests", f"{PY} -c pass"]) == 0
    assert alter.main(["pilot", "x", "--estimate", "5", "--participant", "P01"]) == 2
    assert "no commit" in capsys.readouterr().err


def test_a_bad_estimate_logs_nothing(env, capsys):
    assert alter.main(["pilot", "x", "--estimate", "0", "--participant", "P01", "--model", "mock:mock-agent"]) == 2
    assert log() == [] and goal_ids() == []


# --------------------------------------------------------------------------- log, base, goal
def test_logs_with_the_base_commit_and_starts_the_goal_linked_to_it(env, tmp_path, capsys):
    repo = env
    base = git(repo, "rev-parse", "HEAD")
    assert start("--participant", "P01") == 6  # the mock asks to run the tests: waiting for approval
    out = capsys.readouterr().out
    assert "Logged plog_" in out and base[:10] in out and "stopwatch" in out
    (entry,) = log()
    assert entry["base"] == base and entry["text"] == "fix add" and entry["estimate_minutes"] == 20
    (gid,) = goal_ids()
    ci, uid = T._open()
    row = pilot.compute(ci, uid, days=None)["pilot_log"]["entries"][0]
    assert row["entry"] == entry["id"] and row["goal"] == gid
    assert "base" not in json.dumps(pilot.export(pilot.compute(ci, uid, days=None)))  # the export never carries it
    assert "not finished" not in out and f"alter pilot finish {entry['id']}" in out  # the goal waits: finish later
    assert not sheet(tmp_path).exists()  # nothing is written to the sheet before finish
    assert git(repo, "rev-parse", "HEAD") == base


def test_a_goal_that_reaches_a_final_status_runs_finish_right_away(env, tmp_path, capsys, monkeypatch):
    real = alter.start_goal

    def finishing(ci, uid, here, objective, **kw):
        g, code = real(ci, uid, here, objective, **kw)
        assert alter.cmd_event("cancel", [g.id]) == 0  # the goal ends while the command waits on it
        return g, 1

    monkeypatch.setattr(alter, "start_goal", finishing)
    assert start("--participant", "P01") == 1
    out = capsys.readouterr().out
    assert "Identity scan of the goal's diff" in out and "Not a terminal, so nothing is written" in out
    assert not sheet(tmp_path).exists()


def test_a_second_task_is_refused_while_an_earlier_entry_has_no_goal(env, capsys):
    ci, uid = T._open()
    pilot.log_task(ci, uid, "an older task", 10, T._here(ci, uid).project_id)
    assert start("--participant", "P01") == 2
    assert "has no goal" in capsys.readouterr().err
    assert len(log()) == 1 and goal_ids() == []


# --------------------------------------------------------------------------- finish
def _waiting_goal(capsys):
    assert start("--participant", "P01") == 6
    capsys.readouterr()
    return log()[0]["id"], goal_ids()[0]


def test_finish_refuses_a_goal_that_is_not_final(env, tmp_path, capsys):
    entry, gid = _waiting_goal(capsys)
    assert alter.main(["pilot", "finish"]) == 2
    err = capsys.readouterr().err
    assert gid in err and "not finished" in err
    assert not sheet(tmp_path).exists()


def test_finish_scans_an_untracked_file_and_prints_counts_never_the_value(env, tmp_path, capsys):
    repo = env
    entry, gid = _waiting_goal(capsys)
    (repo / "notes.md").write_text(f"Written for {FAKE.title()}.\n")  # what a goal created: git does not track it
    assert alter.main(["cancel", gid]) == 0
    capsys.readouterr()
    assert alter.main(["pilot", "finish"]) == 0  # not a terminal: prints, writes nothing
    out = capsys.readouterr().out
    assert "username ($USER): 1 in notes.md" in out and "1 untracked file(s) read whole" in out
    assert "1 hit(s) in 1 file(s)" in out and "identity_hits=1" in out
    assert "FakePerson" not in out and FAKE not in out.lower().replace("username ($user)", "")
    assert not sheet(tmp_path).exists()


def test_the_scan_is_importable_and_agrees_with_the_script(env, tmp_path):
    repo = env
    (repo / "a.txt").write_text(f"{FAKE}\n")
    r = identity_scan.diff_scan("HEAD", untracked=True, cwd=str(repo))
    assert r.total == 1 and r.flagged_files == {"a.txt"} and r.untracked_read == 1
    out = subprocess.run([PY, str(ROOT / "scripts" / "scan_identity.py"), "HEAD", "--untracked"], cwd=repo,
                         env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
    assert out.returncode == 1 and "in: a.txt" in out.stdout


def test_non_tty_finish_prints_what_is_needed_and_writes_nothing(env, tmp_path, capsys):
    entry, gid = _waiting_goal(capsys)
    alter.main(["cancel", gid])
    capsys.readouterr()
    assert alter.main(["pilot", "finish", entry]) == 0
    out = capsys.readouterr().out
    assert f"entry={entry}" in out and "participant=P01" in out and "identity_hits=0" in out
    assert "person_minutes" in out.split("columns you fill")[1]  # the person answers it
    assert not sheet(tmp_path).exists() and not any(Path(tmp_path / "pilot").glob("*.csv"))


def test_tty_finish_writes_one_validated_row_and_never_a_second(env, tmp_path, capsys, monkeypatch):
    entry, gid = _waiting_goal(capsys)
    alter.main(["cancel", gid])
    capsys.readouterr()
    answers = ["bogus", "fix", "9", "2", "maybe", "yes", "-3", "12", "3.5", "no", "no", "", "all fine"]
    tty(monkeypatch, answers)
    assert alter.main(["pilot", "finish"]) == 0
    out = capsys.readouterr().out
    assert "kind: one of fix / feature" in out and "difficulty: one of 1 / 2 / 3" in out
    assert "person_minutes: a number of minutes" in out
    p = sheet(tmp_path)
    rows = list(csv.DictReader(open(p)))
    assert rows == [{"entry": entry, "participant": "P01", "kind": "fix", "difficulty": "2",
                     "got_what_asked": "yes", "person_minutes": "12", "finish_minutes": "3.5", "lost_work": "no",
                     "surprise": "no", "identity_hits": "0", "deliberate_interrupt": "no", "notes": "all fine"}]
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert alter.main(["pilot", "finish", entry]) == 2  # a second row for the entry is refused, before any prompt
    assert "already has a row" in capsys.readouterr().err
    assert len(list(csv.DictReader(open(p)))) == 1


def test_person_minutes_is_never_filled_from_the_clock(env, tmp_path, capsys, monkeypatch):
    entry, gid = _waiting_goal(capsys)
    alter.main(["cancel", gid])
    capsys.readouterr()
    tty(monkeypatch, ["fix", "1", "yes", "", "", "", "", ""])  # an empty answer to person_minutes is refused
    with pytest.raises(AssertionError, match="asked more than expected"):
        alter.main(["pilot", "finish"])
    assert not sheet(tmp_path).exists()


def test_ctrl_c_while_answering_writes_nothing(env, tmp_path, capsys, monkeypatch):
    entry, gid = _waiting_goal(capsys)
    alter.main(["cancel", gid])
    capsys.readouterr()
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    def stop(prompt=""):
        raise KeyboardInterrupt

    monkeypatch.setattr(builtins, "input", stop)
    assert alter.main(["pilot", "finish"]) == 1
    assert not sheet(tmp_path).exists()


# --------------------------------------------------------------------------- the sheet and the participant
def test_the_new_sheet_has_the_templates_header_and_mode_0600(tmp_path):
    template = (ROOT / "docs" / "release" / "pilot" / "PILOT_SHEET.csv").read_text()
    assert ",".join(S.COLUMNS) + "\n" == template
    p = tmp_path / "d" / "P09_PILOT_SHEET.csv"
    row = dict(entry="plog_a1", participant="P09", kind="fix", difficulty="1", got_what_asked="yes",
               person_minutes="5", finish_minutes="0", lost_work="not resumed", surprise="no",
               identity_hits="no git", deliberate_interrupt="yes", notes="")
    S.append_row(p, row)
    assert p.read_text().splitlines()[0] == template.strip()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    with pytest.raises(S.PilotError, match="already has a row"):
        S.append_row(p, row)
    S.append_row(p, {**row, "entry": "plog_b2"})
    assert [r["entry"] for r in csv.DictReader(open(p))] == ["plog_a1", "plog_b2"]


@pytest.mark.parametrize("col,bad", [("kind", "chore"), ("difficulty", "4"), ("got_what_asked", "sort of"),
                                     ("person_minutes", "-1"), ("person_minutes", "nan"), ("finish_minutes", "abc"),
                                     ("lost_work", "maybe"), ("surprise", "partly"), ("identity_hits", "-2"),
                                     ("deliberate_interrupt", "perhaps"), ("entry", "goal_1"),
                                     ("notes", "x" * 300)])
def test_a_bad_value_is_refused_per_column(col, bad):
    with pytest.raises(S.PilotError):
        S.check_value(col, bad)


def test_good_values_are_normalised_and_a_row_needs_every_column():
    assert S.check_value("lost_work", "Not_Resumed") == "not resumed"
    assert S.check_value("person_minutes", "12.0") == "12" and S.check_value("identity_hits", "No Git") == "no git"
    with pytest.raises(S.PilotError, match="exactly these columns"):
        S.validate_row({"entry": "plog_1"})


def test_a_sheet_with_another_header_is_not_written_to(tmp_path):
    p = tmp_path / "P01_PILOT_SHEET.csv"
    p.write_text("entry,notes\nplog_1,x\n")
    with pytest.raises(S.PilotError, match="header"):
        S.filled_entries(p)


def test_the_participant_is_stored_once_and_reused(env, tmp_path, capsys):
    assert start("--participant", "P07") == 6
    capsys.readouterr()
    assert (tmp_path / "pilot" / "participant").read_text().strip() == "P07"
    assert S.resolve_participant() == "P07"
    with pytest.raises(S.PilotError, match="P07"):
        S.resolve_participant("P08")


def test_the_participant_comes_from_the_only_sheet_else_it_is_asked_or_refused(env, tmp_path):
    d = tmp_path / "pilot"
    with pytest.raises(S.PilotError, match="--participant"):
        S.resolve_participant()  # no tty, nothing stored, no sheet
    d.mkdir()
    (d / "P01_PILOT_SHEET.csv").write_text(",".join(S.COLUMNS) + "\n")
    assert S.resolve_participant() == "P01"
    (d / "P02_PILOT_SHEET.csv").write_text(",".join(S.COLUMNS) + "\n")
    with pytest.raises(S.PilotError):
        S.resolve_participant()
    assert S.resolve_participant(ask=lambda: "P02") == "P02" and S.stored_participant() == "P02"


def test_a_start_without_a_participant_refuses_before_logging_when_not_a_tty(env, capsys):
    assert start() == 2
    assert "--participant" in capsys.readouterr().err
    assert log() == [] and goal_ids() == []


def test_the_pilot_folder_follows_the_environment(monkeypatch, tmp_path):
    monkeypatch.delenv("ALTER_PILOT_DIR", raising=False)
    monkeypatch.setenv("ALTER_HOME", str(tmp_path / "ah"))
    assert S.pilot_dir() == tmp_path / "ah" / "pilot"
    monkeypatch.setenv("ALTER_PILOT_DIR", str(tmp_path / "x"))
    assert S.pilot_dir() == tmp_path / "x"


# --------------------------------------------------------------------------- status
def test_status_counts_progress_against_the_minimum_sample(env, tmp_path, capsys):
    assert alter.main(["pilot", "status"]) == 0
    out = capsys.readouterr().out
    assert "No tasks logged yet" in out and "finished goals: 0 of 30" in out
    assert "paused or interrupted goals: 0 of 5" in out and "calendar days: 0 of 10" in out
    entry, gid = _waiting_goal(capsys)
    ci, uid = T._open()
    pilot.log_task(ci, uid, "a later task, not started", 5, T._here(ci, uid).project_id)
    alter.main(["cancel", gid])
    capsys.readouterr()
    assert alter.main(["pilot", "status"]) == 0
    out = capsys.readouterr().out
    assert f"{entry}" in out and "cancelled" in out and "logged, not run" in out
    assert "Sheet rows: 0 filled, 2 missing, of 2 entries" in out
    assert "finished goals: 1 of 30" in out and "calendar days: 0 of 10" in out
    S.append_row(sheet(tmp_path), dict(entry=entry, participant="P01", kind="fix", difficulty="1",
                                       got_what_asked="yes", person_minutes="1", finish_minutes="0", lost_work="no",
                                       surprise="no", identity_hits="0", deliberate_interrupt="no", notes=""))
    alter.main(["pilot", "status"])
    assert "Sheet rows: 1 filled, 1 missing, of 2 entries" in capsys.readouterr().out
