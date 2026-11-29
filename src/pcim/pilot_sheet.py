"""The pilot sheet, the pilot folder and the participant id, for `alter pilot` (PILOT.md §5, §6).

The sheet is a CSV with one row per logged task, in `<pilot folder>/<participant>_PILOT_SHEET.csv`. Its
header and the allowed values of each column are PILOT.md §6's. Nothing here measures anything: every
value is what the person answers, except the scan count, which comes from the identity scan.
"""

from __future__ import annotations

import csv
import math
import os
import re
from pathlib import Path

COLUMNS = ("entry", "participant", "kind", "difficulty", "got_what_asked", "person_minutes", "finish_minutes",
           "lost_work", "surprise", "identity_hits", "deliberate_interrupt", "notes")
CHOICES = {
    "kind": ("fix", "feature", "refactor", "tests", "config", "other"),
    "difficulty": ("1", "2", "3"),
    "got_what_asked": ("yes", "partly", "no"),
    "lost_work": ("yes", "no", "not resumed"),
    "surprise": ("yes", "no"),
    "deliberate_interrupt": ("yes", "no"),
}
HELP = {
    "kind": "fix / feature / refactor / tests / config / other",
    "difficulty": "1 easy, 2 medium, 3 hard (your own view)",
    "got_what_asked": "yes / partly / no (yes is your success)",
    "person_minutes": "your own stopwatch total: only the time you attended to the task",
    "finish_minutes": "your own minutes after the goal ended to finish or fix it; 0 if none",
    "lost_work": "yes / no / not resumed: did a resume lose recorded work or run an action twice?",
    "surprise": "yes / no: was anything sent or done that you did not expect?",
    "identity_hits": "the scan count, or 'no git'",
    "deliberate_interrupt": "yes / no: did you interrupt the goal on purpose?",
    "notes": "optional, one line, no code, no file names, no names",
}
NOTES_MAX = 200
SUFFIX = "_PILOT_SHEET.csv"


class PilotError(ValueError):
    """Something the person can fix; the message says what."""


def pilot_dir() -> Path:
    """ALTER_PILOT_DIR, else `<ALTER_HOME or ~/.alter>/pilot`. Not created here."""
    env = os.environ.get("ALTER_PILOT_DIR")
    if env:
        return Path(env).expanduser()
    return Path(os.environ.get("ALTER_HOME") or "~/.alter").expanduser() / "pilot"


def _ensure_dir(d: Path) -> Path:
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    return d


def sheet_path(participant: str, d: Path | None = None) -> Path:
    return (d or pilot_dir()) / f"{participant}{SUFFIX}"


# --------------------------------------------------------------------------- the participant
def _valid_participant(p: str) -> str:
    p = p.strip()
    if not re.fullmatch(r"[A-Za-z0-9-]{1,16}", p):
        raise PilotError("a participant id is 1 to 16 letters, digits or dashes, like P01")
    return p


def stored_participant(d: Path | None = None) -> str | None:
    f = (d or pilot_dir()) / "participant"
    try:
        return _valid_participant(f.read_text()) if f.exists() else None
    except (OSError, PilotError):
        raise PilotError(f"{f} is not a participant id; fix or delete it") from None


def _store_participant(p: str, d: Path) -> None:
    f = _ensure_dir(d) / "participant"
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(p + "\n")


def resolve_participant(given: str | None = None, ask=None) -> str:
    """--participant (stored once in the folder), else the stored one, else the prefix of the only sheet
    there, else `ask()` if given, else an error. A different id from the stored one is refused."""
    d = pilot_dir()
    stored = stored_participant(d)
    if given:
        given = _valid_participant(given)
        if stored and stored != given:
            raise PilotError(f"this pilot folder's participant is {stored}; delete {d / 'participant'} to change it")
        if not stored:
            _store_participant(given, d)
        return given
    if stored:
        return stored
    sheets = sorted(d.glob(f"*{SUFFIX}")) if d.is_dir() else []
    if len(sheets) == 1:
        return _valid_participant(sheets[0].name[:-len(SUFFIX)])
    if ask is not None:
        p = _valid_participant(ask())
        _store_participant(p, d)
        return p
    raise PilotError("which participant are you? pass --participant ID (P01 …); it is stored in "
                     f"{d} for next time")


# --------------------------------------------------------------------------- values
def check_value(col: str, raw: str) -> str:
    """The value to write for COL, or PilotError saying what is allowed."""
    v = " ".join(str(raw).split())
    if col in CHOICES:
        v = v.lower().replace("_", " ")
        if v not in CHOICES[col]:
            raise PilotError(f"{col}: one of {' / '.join(CHOICES[col])}")
        return v
    if col in ("person_minutes", "finish_minutes"):
        try:
            x = float(v)
        except ValueError:
            x = math.nan
        if not math.isfinite(x) or not 0 <= x <= 7 * 24 * 60:
            raise PilotError(f"{col}: a number of minutes, 0 or more")
        return f"{x:g}"
    if col == "identity_hits":
        if v.lower() == "no git":
            return "no git"
        if not re.fullmatch(r"\d{1,6}", v):
            raise PilotError("identity_hits: a count, or 'no git'")
        return str(int(v))
    if col == "entry":
        if not re.fullmatch(r"plog_[A-Za-z0-9]+", v):
            raise PilotError("entry: a pilot log id (plog_…)")
        return v
    if col == "participant":
        return _valid_participant(v)
    if col == "notes":
        if len(v) > NOTES_MAX:
            raise PilotError(f"notes: one short line, at most {NOTES_MAX} characters")
        return v
    raise PilotError(f"unknown column {col}")


def validate_row(row: dict) -> dict:
    """Every column checked; PilotError names all the bad ones. Extra or missing columns are refused."""
    if set(row) != set(COLUMNS):
        raise PilotError("a row has exactly these columns: " + ", ".join(COLUMNS))
    out, bad = {}, []
    for c in COLUMNS:
        try:
            out[c] = check_value(c, row[c])
        except PilotError as e:
            bad.append(str(e))
    if bad:
        raise PilotError("; ".join(bad))
    return out


# --------------------------------------------------------------------------- the file
def filled_entries(path: Path) -> set[str]:
    """The entries that already have a row. A file with another header is refused, never guessed at."""
    if not path.exists():
        return set()
    with open(path, newline="") as f:
        rd = csv.DictReader(f)
        if tuple(rd.fieldnames or ()) != COLUMNS:
            raise PilotError(f"{path} does not have the pilot sheet's header; nothing is written to it")
        return {r["entry"] for r in rd}


def append_row(path: Path, row: dict) -> None:
    """Add one validated row, creating the file (mode 0600, with the header) if it is missing. A second
    row for the same entry is refused."""
    row = validate_row(row)
    if row["entry"] in filled_entries(path):
        raise PilotError(f"{row['entry']} already has a row in {path}")
    _ensure_dir(path.parent)
    new = not path.exists()
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a+", newline="") as f:
        if not new:  # a hand-edited file may lack its last newline
            f.seek(0, os.SEEK_END)
            if f.tell():
                f.seek(f.tell() - 1)
                if f.read(1) not in ("\n", "\r"):
                    f.write("\n")
        w = csv.writer(f, lineterminator="\n")
        if new:
            w.writerow(COLUMNS)
        w.writerow([row[c] for c in COLUMNS])
