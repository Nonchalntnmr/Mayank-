"""A readable receipt of one research test: what was asked, what was read, what left the computer, what the model
said, and which parts of the answer are quoted source text, which are the model's interpretation, and which are
assumptions.

Every line of a receipt is labelled with its kind:

- **source**: text quoted verbatim from a stored note, with the file it came from and that file's sha256;
- **model**: a judgment or interpretation by the named model (an assumption list, a threat's "why", a strength,
  a coverage grade) — never evidence by itself;
- **assumption**: something the hypothesis rests on, as the model listed it;
- **computed**: counts, costs, hashes, timestamps worked out by ALTER;
- **external**: a record fetched from an outside service (Crossref's retraction data).

A receipt holds no personal information beyond what the person's own notes hold, and it is built only from the
report the test returned, the store's own records (note provenance, the files `research add` kept) and the audit
log entries written during the run. It never calls a model.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from pathlib import Path

FORMAT = "research-receipt/1"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _clean(s, n: int | None = None) -> str:
    """Quoted text as it appears in a receipt: e-mail addresses masked, whitespace collapsed."""
    s = EMAIL.sub("[e-mail]", " ".join(str(s or "").split()))
    return s if n is None or len(s) <= n else s[: n - 1] + "…"


def _git_sha() -> str | None:
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parent, capture_output=True,
                           text=True, timeout=5)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _provenance(ci, uid: str, ids: set[str]) -> dict[str, dict]:
    """note id -> {"file", "paragraph", "text"} for stored notes (vault sections carry their own source)."""
    from .types import utcnow
    out = {}
    for it in ci.memory.current(uid, utcnow()):
        if it.id in ids:
            p = getattr(it, "provenance", None) or {}
            out[it.id] = {"file": p.get("title") or it.source, "paragraph": p.get("paragraph"), "text": it.content}
    return out


def _files(ci, uid: str) -> dict[str, dict]:
    """file name -> {"sha256", "notes"} for every file `research add` kept."""
    from .alter import NOTES_STATE
    loaded = ci.store.load_policy_state(uid, NOTES_STATE)
    seen = json.loads(loaded[1]) if loaded else {}
    return {v.get("name"): {"sha256": h, "notes": v.get("items")} for h, v in seen.items() if isinstance(v, dict)}


def build(ci, uid: str, rep: dict, *, started: str, finished: str | None = None,
          retractions: dict | None = None, extra: dict | None = None) -> dict:
    """The receipt of the test `rep` (mayank.invalidate's report). `started` is the ISO time the run began: the audit
    entries written since then (egress decisions, the run's own entry) say what left the computer."""
    from . import __version__
    finished = finished or dt.datetime.now(dt.timezone.utc).isoformat()
    cited = set()
    for it in rep.get("items", []):
        cited.add(it["note"])
        for k in ("answered", "addressed"):
            if it.get(k) and it[k].get("by"):
                cited.add(it[k]["by"])
    prov = _provenance(ci, uid, cited)
    files = _files(ci, uid)

    def where(nid: str) -> dict:
        p = prov.get(nid, {})
        f = p.get("file")
        return {"note": nid, "file": f, "paragraph": p.get("paragraph"), "file_sha256": (files.get(f) or {}).get("sha256")}

    by_text = {it["note"]: it.get("text") for it in rep.get("items", [])}
    threats = []
    for it in rep.get("items", []):
        t = {"kind": "source", **where(it["note"]), "passage": _clean(it.get("text")),
             "live": bool(it.get("live")),
             "model": {"kind": "model", "type": it.get("type"), "strength": it.get("strength"),
                       "against": it.get("target"), "why": _clean(it.get("why"))}}
        for k in ("answered", "addressed"):
            if it.get(k):
                by = it[k].get("by")
                t[k] = {"kind": "model", "why": _clean(it[k].get("why")),
                        "by": {"kind": "source", **where(by), "passage": _clean(it[k].get("text") or by_text.get(by)
                                                                       or (prov.get(by) or {}).get("text") or "", 600)}}
        if it.get("doubted"):
            t["doubted"] = {"kind": "model", "why": _clean(it["doubted"])}
        threats.append(t)

    egress, run_entry = [], None
    for e in ci.audit.entries(uid):
        if not started <= str(e.get("ts", "")) <= finished:     # this run's entries only
            continue
        p = e.get("payload") or {}
        if e.get("event") == "egress":
            egress.append({"kind": "computed", "to": p.get("provider"), "model": p.get("model"),
                           "records_sent": p.get("allowed_n"), "records_withheld": p.get("blocked_n"),
                           "ids_sha256": p.get("allowed_sha256"), "at": e.get("ts")})
        elif e.get("event") == "mayank.invalidate" and p.get("ref") == rep.get("id"):
            run_entry = {"at": e.get("ts"), "hash": e.get("hash")}
    ok, bad = ci.audit.verify()
    used = {where(n)["file"] for n in cited} - {None}
    return {
        "format": FORMAT,
        "kinds": {"source": "quoted verbatim from a stored note", "model": "the model's judgment, not evidence",
                  "assumption": "what the hypothesis rests on, as the model listed it",
                  "computed": "worked out by ALTER", "external": "fetched from an outside service"},
        "run": {"kind": "computed", "id": rep.get("id"), "hypothesis": rep.get("hypothesis"),
                "provider": rep.get("provider"), "model": rep.get("model"), "calls": rep.get("calls"),
                "cost_usd": round(float(rep.get("cost_usd") or 0), 4), "notes": rep.get("notes"),
                "considered": rep.get("considered"), "withheld": rep.get("withheld"),
                "started": started, "finished": finished, "alter_version": __version__, "git_sha": _git_sha(),
                "test_double": bool(rep.get("test_double"))},
        "files": [{"kind": "computed", "file": f, **v, "cited": f in used} for f, v in sorted(files.items())],
        "assumptions": [{"kind": "assumption", "id": a.get("id"), "text": _clean(a.get("text")),
                         "listed_by": rep.get("model")} for a in rep.get("assumptions", [])],
        "coverage": [{"kind": "model", "assumption": c.get("assumption"), "grade": c.get("grade"),
                      "checked": c.get("checked"), "gap": _clean(c.get("gap")),
                      "evidence": c.get("evidence") or []} for c in rep.get("coverage") or []],
        "threats": threats,
        "undecided": {"kind": "computed", "unread": list(rep.get("unread") or []),
                      "unjudged": [where(n) for n in rep.get("unjudged") or []],
                      "unverified": [where(n) for n in rep.get("unverified") or []],
                      "screened_whole": int(rep.get("screened_whole") or 0)},
        "arguments": [{"kind": "model", "rank": g.get("rank"), "strength": g.get("strength"), "type": g.get("type"),
                       "against": g.get("target"), "why": _clean(g.get("why")), "shown": bool(g.get("shown")),
                       "addressed": bool(g.get("addressed")), "lead": where(g["lead"]),
                       "notes": len(g.get("notes") or []), "sources": len(g.get("sources") or [])}
                      for g in rep.get("groups") or []],
        "retractions": ({"kind": "external", "source": "Crossref (Retraction Watch data)", **retractions}
                        if retractions is not None else None),
        "left_the_computer": egress,
        "audit": {"kind": "computed", "run_entry": run_entry, "chain_verified": ok, "first_bad_entry": bad,
                  "head": ci.audit.head()},
        **({"extra": extra} if extra else {}),
    }


def _loc(x: dict) -> str:
    f = x.get("file") or "?"
    return f"{f} ¶{x['paragraph']}" if x.get("paragraph") is not None else f


def _undecided(u: dict) -> list[str]:
    """What the run could not decide because a model's reply could not be read; nothing when it decided everything."""
    L, unread = [], set(u.get("unread") or [])
    if u.get("unjudged"):
        L.append(f"- **Not judged:** {len(u['unjudged'])} note(s); the model's reply about them could not be read, "
                 "twice. Nothing below covers them: " + ", ".join(_loc(x) for x in u["unjudged"][:20])
                 + (" …" if len(u["unjudged"]) > 20 else ""))
    if "assumptions" in unread:
        L.append("- **What it rests on** could not be worked out: the model's reply could not be read.")
    if "together" in unread:
        L.append("- **The pass that reads every note together** could not be read; the note-by-note verdicts stand.")
    if u.get("unverified"):
        L.append(f"- **Not double-checked:** {len(u['unverified'])} threat(s); the reviewer's reply could not be read, "
                 "so they are shown as found.")
    if u.get("screened_whole"):
        L.append(f"- {u['screened_whole']} batch(es) of notes could not be screened, so every note in them was read.")
    return (["## What it could not decide [computed]", ""] + L + [""]) if L else []


def markdown(r: dict) -> str:
    """The receipt as a page a person reads. Each line says what kind of claim it is."""
    run = r["run"]
    L = [f"# Research receipt: {run['id']}", "",
         f"> **Hypothesis:** {_clean(run['hypothesis'])}", "",
         "Each line is labelled: **[source]** quoted verbatim from a stored note · **[model]** the model's judgment, "
         "not evidence · **[assumption]** what the hypothesis rests on, as the model listed it · **[computed]** "
         "worked out by ALTER · **[external]** fetched from an outside service.", "",
         "## The run [computed]", "",
         f"- Model: {run['provider']} / {run['model']}" + (" (a test double, not a real model)" if run["test_double"] else ""),
         f"- Read {run['considered']} of {run['notes']} notes in {run['calls']} model calls, ${run['cost_usd']:.4f}"
         + (f"; {run['withheld']} withheld (no consent for this model)" if run.get("withheld") else ""),
         f"- Started {run['started']}, finished {run['finished']}",
         f"- ALTER {run['alter_version']}" + (f", commit {run['git_sha'][:12]}" if run.get("git_sha") else ""), ""]
    L += _undecided(r.get("undecided") or {})
    L += ["## What was read [computed]", ""]
    for f in r["files"]:
        L.append(f"- {f['file']}: {f['notes']} notes, sha256 `{(f['sha256'] or '')[:16]}…`" + (" · cited below" if f["cited"] else ""))
    L += ["", "## What left this computer [computed]", ""]
    for e in r["left_the_computer"] or [{"to": None}]:
        if e.get("to") is None:
            L.append("- Nothing.")
            break
        L.append(f"- {e['records_sent']} notes to {e['to']} ({e['model']}); {e['records_withheld']} withheld; "
                 f"ids sha256 `{(e['ids_sha256'] or '')[:16]}…` at {e['at']}")
    if r.get("retractions") is not None:
        x = r["retractions"]
        L.append(f"- {x.get('dois_checked', 0)} DOIs (and nothing else) to Crossref for the retraction check.")
    L += ["", "## What it rests on [assumption]", ""]
    cov = {c["assumption"]: c for c in r["coverage"]}
    for a in r["assumptions"]:
        c = cov.get(a["id"])
        grade = f" — **[model]** checked by the notes: {c['grade']}" + (f"; left unchecked: {c['gap']}" if c.get("gap") else "") if c else ""
        L.append(f"- **{a['id']}** {a['text']}{grade}")
    live = [t for t in r["threats"] if t["live"]]
    answered = [t for t in r["threats"] if not t["live"]]
    args = r.get("arguments") or []
    if args:                       # the short view first: threats making the same argument grouped, as the CLI shows
        passage = {t["note"]: t["passage"] for t in r["threats"]}
        shown = [g for g in args if g["shown"]]
        rest = [g for g in args if not g["shown"]]
        L += ["", f"## What could break it, in short ({len(shown)} of {len(args)} arguments from {len(live)} standing "
                  "threats; every one is listed after)", ""]
        for g in shown:
            also = f" · {g['notes']} notes from {g['sources']} file{'s' if g['sources'] != 1 else ''}" if g["notes"] > 1 else ""
            L += [f"{g['rank']}. **{g['strength']} · {g['type']} · against {g['against']}**"
                  + (" · addressed, still standing" if g["addressed"] else "") + also,
                  f"   - **[source]** {_loc(g['lead'])}: “{_clean(passage.get(g['lead']['note'], ''), 500)}”",
                  f"   - **[model]** {g['why']}"]
        if rest:
            L.append(f"\n{len(rest)} more argument(s), {sum(g['notes'] for g in rest)} note(s): below, and with "
                     "`alter research test … --all`.")
    L += ["", f"## What could break it ({len(live)} standing, {len(answered)} answered by other notes)", ""]
    for n, t in enumerate(live + answered, 1):
        m = t["model"]
        L += [f"### {n}. {m['strength']} · {m['type']} · against {m['against']}" + ("" if t["live"] else " · answered"), "",
              f"- **[source]** {_loc(t)}: “{_clean(t['passage'], 700)}”",
              f"- **[model]** {m['why']}"]
        if t.get("addressed"):
            a = t["addressed"]
            L.append(f"- **[model]** addressed, still standing: {a['why']}  \n  **[source]** {_loc(a['by'])}: “{a['by']['passage']}”")
        if t.get("answered"):
            a = t["answered"]
            L.append(f"- **[model]** answered: {a['why']}  \n  **[source]** {_loc(a['by'])}: “{a['by']['passage']}”")
        if t.get("doubted"):
            L.append(f"- **[model]** a second look doubted it: {t['doubted']['why']}")
        L.append("")
    if r.get("retractions") is not None:
        x = r["retractions"]
        L += ["## Retraction check [external]", "",
              f"- {x.get('dois_found', 0)} DOIs found in the files; {x.get('dois_checked', 0)} checked with {x['source']}; "
              f"{len(x.get('flagged') or [])} retracted, under an expression of concern or corrected."]
        for p in x.get("flagged") or []:
            L.append(f"  - {p.get('doi')}: {p.get('status')}")
        L.append("")
    a = r["audit"]
    L += ["## Audit [computed]", "",
          f"- Audit chain verified: {'yes' if a['chain_verified'] else 'NO (first bad entry ' + str(a['first_bad_entry']) + ')'}; "
          f"head `{(a['head'] or '')[:16]}…`" + (f"; this run's entry `{a['run_entry']['hash'][:16]}…`" if a.get("run_entry") else ""),
          ""]
    for k, v in (r.get("extra") or {}).items():
        L.append(f"- {k}: {v}")
    return "\n".join(L).rstrip() + "\n"


def write(r: dict, path: str | Path) -> Path:
    """Write the receipt: JSON when the path ends in .json, else the readable page."""
    p = Path(path).expanduser()
    p.write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n" if p.suffix.lower() == ".json" else markdown(r),
                 encoding="utf-8")
    return p
