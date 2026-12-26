"""`mayank demo`: what MAYANK does with an idea and your notes, in two minutes, with nothing set up.

A made-up school's notes, one hypothesis, then a note that arrives later. By default it shows a recorded run (no model,
no network, nothing written). `--live` runs the same steps for real in a throwaway home, with your own Claude login:
a few small-model calls. Both print through `show`, so the recording can only show what a live run returned."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

RECORDED = Path(__file__).parent / "data" / "demo_run.json"

HYPOTHESIS = "Starting school an hour later raised our students' grades"
NOTES = {
    "grades": "Average grade across the school went from 71 to 75 in the term after we moved the first bell from 7:30 to 8:30.",
    "sleep-diary": "Sleep diaries, 212 students: they slept 34 minutes longer on school nights after the later bell.",
    "staff-meeting": "Staff meeting, September: from this term, students may retake any test once and keep the better mark. "
                     "This applies to every class.",
    "neighbour-school": "Called Eastfield, the school across town. They kept the 7:30 bell. Their average grade rose from 70 to 73 "
                        "over the same two terms.",
    "teachers": "Six of nine teachers say first period is calmer and fewer students fall asleep.",
    "buses": "The bus company needs the new timetable by March. Two routes have to be merged.",
    "canteen": "Breakfast club now closes at 8:15. Moved the cereal order to Tuesdays.",
}
LATER = ("registrar", "Registrar's list: 38 students left at the end of last term, most of them from the lowest grade band. "
                      "The after-term average does not include them.")


def run(model: str = "haiku", say=lambda s: None) -> dict:
    """The real pipeline on the made-up notes, in a home that is deleted afterwards."""
    from . import mayank
    from .alter import research_add
    from .engine import PersonalCI
    from .types import Sensitivity
    tmp = Path(tempfile.mkdtemp(prefix="mayank-demo-"))
    try:
        ci = PersonalCI(tmp / "home", seed=0)
        ci.onboard("demo", "Demo", providers=("claude-cli",))
        folder = tmp / "notes"
        folder.mkdir()
        for name, text in NOTES.items():
            (folder / f"{name}.md").write_text(text + "\n")
        research_add(ci, "demo", [str(folder)])
        ci.consent("demo", "notes", "egress", provider="claude-cli", max_sensitivity=Sensitivity.PERSONAL)
        say("Reading the seven notes…")
        rep = mayank.invalidate(ci, "demo", HYPOTHESIS, provider="claude-cli", model=model)
        w = mayank.watch_start(ci, "demo", HYPOTHESIS, provider="claude-cli", model=model, report=rep)
        (folder / f"{LATER[0]}.md").write_text(LATER[1] + "\n")
        research_add(ci, "demo", [str(folder / f"{LATER[0]}.md")])
        say("A new note arrived; checking it…")
        chk = mayank.watch_check(ci, "demo", w["id"])
        by = {it["note"]: it for it in rep["items"]}
        groups = [g for g in rep.get("groups") or [] if g["shown"]]
        found = [{**by[g["lead"]], "strength": g["strength"]} for g in groups] if rep.get("groups") else \
            [it for it in rep["items"] if it["live"] and it["strength"] != "slight"]
        keep = lambda it: {k: it.get(k) for k in ("text", "why", "strength")}   # noqa: E731
        return {"hypothesis": HYPOTHESIS, "model": rep["model"], "considered": rep["considered"], "notes": rep["notes"],
                "calls": rep["calls"], "cost_usd": rep.get("cost_usd"), "found": [keep(x) for x in found],
                "assumptions": [a["text"] for a in rep.get("assumptions") or []],
                "unchecked": [c["text"] for c in rep.get("coverage") or [] if c.get("checked") is False],
                "checked": chk["checked"], "alerts": [keep(x) for x in chk["alerts"]]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def show(r: dict, live: bool, when: str = "") -> str:
    """The run as a person reads it: only what `r` holds."""
    import textwrap

    from .textsafe import terminal_safe

    def wrap(s: str, by: str = "     ") -> str:
        return textwrap.fill(" ".join(str(s or "").split()), 92, initial_indent=by, subsequent_indent=by)
    out = ["A made-up school moved its first bell an hour later, and grades went up. The head wants to tell everyone why.", "",
           f"  The idea:  \u201c{r['hypothesis']}\u201d", f"  The notes: {len(NOTES)} short ones, as people keep them. "
           "Two are about buses and breakfast.", ""]
    n = len(r["found"])
    out.append(f"MAYANK read {r['considered']} of {r['notes']} notes. " + (f"{n} thing{'' if n == 1 else 's'} could break the idea:" if n else
               "It found nothing that threatens the idea strongly."))
    for i, x in enumerate(r["found"], 1):
        out += ["", f"  {i}. [{x['strength']}] from the notes:", wrap(f"\u201c{x['text']}\u201d"), wrap(x["why"])]
    if r["unchecked"]:
        k = len(r["unchecked"])
        out += ["", f"Nothing in the notes checks {'this, which' if k == 1 else 'these, which'} the idea needs to be true:"]
        out += [f"   - {x.split(':')[0].strip().rstrip('.')}" for x in r["unchecked"][:4]]   # each one's headline
    out += ["", "Later, a new note is added. MAYANK's daily check reads it against the idea.", "", wrap(f"\u201c{LATER[1]}\u201d"), ""]
    if r["alerts"]:
        a = r["alerts"][0]
        out += [f"MAYANK speaks up [{a['strength']}]:", wrap(a["why"])]
    else:
        out.append("MAYANK checked it and did not raise it.")
    cost = f", ${r['cost_usd']:.3f} at list price for the first reading" if r.get("cost_usd") else ""
    out += ["", (f"Just now: {r['model']}{cost}. The throwaway notes are deleted." if live else
                 f"This is a recording of a real run ({r['model']}, {when}{cost}); the notes are invented. Run it yourself: mayank demo --live"),
            "", "Now yours. It asks before any note goes to a model:",
            "  alter setup", '  alter research start ~/your-notes --hypothesis "what you believe"']
    return terminal_safe("\n".join(out))


def main(argv: list[str]) -> int:
    known = {"--live", "--json"}
    if set(argv) - known:
        print("usage: mayank demo [--live] [--json]   (--live: a few small-model calls with your own Claude login)", file=sys.stderr)
        return 2
    live = "--live" in argv
    if live:
        from .adapters.base import ProviderError
        from .engine import RoutingError
        try:
            r, when = run(say=lambda s: print(s, file=sys.stderr, flush=True)), ""
        except (ProviderError, RoutingError, RuntimeError) as e:
            print(f"The live run did not finish: {type(e).__name__}: {str(e)[:200]}. The recorded one: mayank demo", file=sys.stderr)
            return 1
    else:
        doc = json.loads(RECORDED.read_text())
        r, when = doc["run"], doc["recorded"]
    print(json.dumps(r, indent=1, ensure_ascii=False) if "--json" in argv else show(r, live, when))
    return 0
