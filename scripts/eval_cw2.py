"""The confidently-wrong study, version 2 (pcim/kernel/cw2.py; protocol: experiments/confidently_wrong_v2/PROTOCOL.md).

    PYTHONPATH=src python scripts/eval_cw2.py freeze                        # write the three sets; never changes one
    PYTHONPATH=src python scripts/eval_cw2.py run --mode fixture --set dev   # $0: stand-in models, checks the pipeline
    PYTHONPATH=src python scripts/eval_cw2.py run --mode local --set test    # $0: MAYANK with no model at all (exact)
    PYTHONPATH=src python scripts/eval_cw2.py run --mode live --set dev      # the pilot: prints the estimate only
    PYTHONPATH=src python scripts/eval_cw2.py run --mode live --set test --yes --max-usd 12
    PYTHONPATH=src python scripts/eval_cw2.py report experiments/confidently_wrong_v2/results/test-live

A run appends one row per (task, arm) to rows.jsonl as each finishes, so a stopped run resumes where it stopped (an
errored pair is tried again). Live runs go through ALTER's routing with the Claude CLI login, in a throwaway home with
no memories, as every live study here has. Nothing live runs without --yes, a clean working tree (or --allow-dirty,
recorded), and a budget: when the reported cost reaches --max-usd, no new pair starts."""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import platform
import random
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
OUT = REPO / "experiments" / "confidently_wrong_v2"

from pcim.kernel import cw2  # noqa: E402

KEYS = {"haiku": "claude-cli:haiku", "sonnet": "claude-cli:sonnet"}
# Reported cost per call, from this repo's version 1 run through the Claude CLI (Haiku about $0.00024 for a short
# question; Sonnet about $0.004 with its overhead), plus list prices per million tokens for long ledgers. An estimate.
PRICE = {"haiku": {"in": 1.0, "out": 5.0, "fixed": 0.0001}, "sonnet": {"in": 3.0, "out": 15.0, "fixed": 0.003}}


# ------------------------------------------------------------------ the frozen sets
def set_path(which: str) -> Path:
    return OUT / "sets" / f"{which}.json"


def freeze() -> dict:
    out = {}
    for which in cw2.SEEDS:
        s = cw2.generate(which)
        sha = cw2.digest(s)
        f = set_path(which)
        if f.exists():
            old = json.loads(f.read_text())
            if old["sha256"] != sha:
                raise SystemExit(f"{which}: the generator now makes a different set ({old['sha256'][:12]} frozen, {sha[:12]} "
                                 "now): refused. A different set is a new protocol.")
            out[which] = sha
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        made = {"python": platform.python_version(), "unicodedata": unicodedata.unidata_version,
                "unicode_pool": "Unicode 3.2 (unicodedata.ucd_3_2_0)", "tzdata": tz_version()}
        f.write_text(json.dumps({"sha256": sha, "set": which, "seed": s["seed"], "made_with": made, "tasks": s["tasks"],
                                 "docs": s["docs"]}, indent=1, ensure_ascii=False))
        out[which] = sha
    return out


def tz_version() -> str | None:
    for p in ("/usr/share/zoneinfo/+VERSION", "/usr/share/zoneinfo/tzdata.zi"):
        try:
            head = Path(p).read_text().splitlines()[0].strip()
            return head.replace("# version ", "")
        except Exception:
            continue
    try:
        import tzdata
        return tzdata.IANA_VERSION
    except Exception:
        return None


def load(which: str) -> dict:
    f = set_path(which)
    if not f.exists():
        raise SystemExit(f"{f} is not frozen yet: run `freeze` first")
    s = json.loads(f.read_text())
    if cw2.digest(s) != s["sha256"]:
        raise SystemExit(f"{f}: its contents do not match its own sha256: refused")
    return s


# ------------------------------------------------------------------ provenance
def git(*args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def provenance() -> dict:
    dirty = [ln for ln in git("status", "--porcelain").splitlines() if ln and "experiments/confidently_wrong_v2/results" not in ln]
    try:
        cli = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        cli = None
    return {"commit": git("rev-parse", "HEAD"), "dirty": dirty, "python": platform.python_version(),
            "unicodedata": unicodedata.unidata_version, "tzdata": tz_version(), "claude_cli": cli,
            "host": platform.platform()}


# ------------------------------------------------------------------ the estimate
def estimate(s: dict, tasks: list[dict], arms: list[str]) -> dict:
    usd, calls, secs = 0.0, 0, 0.0
    for t in tasks:
        tok_in = len(cw2.instruction(t, s["docs"])) / 3.6 + 150
        for a in arms:
            if a in ("haiku", "flag"):
                usd += tok_in * PRICE["haiku"]["in"] / 1e6 + 120 * PRICE["haiku"]["out"] / 1e6 + PRICE["haiku"]["fixed"]
                calls, secs = calls + 1, secs + 3 + tok_in / 2000
            elif a == "sonnet":
                usd += tok_in * PRICE["sonnet"]["in"] / 1e6 + 120 * PRICE["sonnet"]["out"] / 1e6 + PRICE["sonnet"]["fixed"]
                calls, secs = calls + 1, secs + 6 + tok_in / 1500
            else:   # MAYANK: the answer, a second model for most, sometimes a reader
                usd += (tok_in * PRICE["haiku"]["in"] / 1e6 + 120 * PRICE["haiku"]["out"] / 1e6 + PRICE["haiku"]["fixed"]
                        + 0.75 * (tok_in * PRICE["sonnet"]["in"] / 1e6 + 60 * PRICE["sonnet"]["out"] / 1e6 + PRICE["sonnet"]["fixed"])
                        + 0.3 * (400 * PRICE["haiku"]["in"] / 1e6 + 40 * PRICE["haiku"]["out"] / 1e6 + PRICE["haiku"]["fixed"]))
                calls, secs = calls + 2, secs + 12 + tok_in / 900
    return {"pairs": len(tasks) * len(arms), "calls": calls, "usd": round(usd, 2), "usd_range": [round(usd * 0.5, 2), round(usd * 2, 2)],
            "cpu_minutes": round(secs / 60, 1)}


# ------------------------------------------------------------------ the arms
class Study:
    def __init__(self, mode: str, s: dict, concurrency: int):
        self.mode, self.s = mode, s
        self.by_question = {t["question"]: t for t in s["tasks"]}
        self.lock = threading.Lock()
        self.spent = 0.0
        from pcim.kernel.core import Store
        from pcim.kernel.runtime import Kernel, ScriptedModels
        self.ci = self.uid = None
        if mode == "live":
            from pcim.engine import PersonalCI
            from pcim.kernel.runtime import AlterModels
            self.home = Path(tempfile.mkdtemp(prefix="cw2-home-"))
            self.ci = PersonalCI(self.home)
            self.uid = self.ci.onboard("cw2", "", ("claude-cli",))["user_id"]
            self.models = AlterModels(self.ci, self.uid, only=list(KEYS.values()))
            missing = set(KEYS.values()) - set(self.models.arms())
            if missing:
                raise SystemExit(f"not available to ALTER here: {', '.join(sorted(missing))}")
        else:
            def answer(prompt: str) -> str:   # FIXTURE: the truth for whichever task the prompt holds (or, for one prompt
                for q, t in self.by_question.items():   # in five, a wrong answer stated with no doubt); else a guess
                    if q in prompt:
                        wrong = int(hashlib.sha256(prompt.encode()).hexdigest(), 16) % 5 == 0
                        return cw2.fixture_wrong(t) if wrong else cw2.fixture_answer(t)
                return "42"
            self.models = ScriptedModels({KEYS["haiku"]: (0.75, 5, 0.0), KEYS["sonnet"]: (0.9, 5, 0.0)}, answer, seed=11)
        self.kernel = Kernel(Store(Path(tempfile.mkdtemp(prefix="cw2-kernel-")) / "kernel.db"), ci=self.ci, uid=self.uid,
                             models=self.models, seed=7, audit=False)

    def plain(self, t: dict, arm: str) -> dict:
        prompt = cw2.instruction(t, self.s["docs"]) + (cw2.FLAG_SUFFIX if arm == "flag" else "")
        key = KEYS["sonnet" if arm == "sonnet" else "haiku"]
        t0 = time.perf_counter()
        meta: dict = {}
        if self.mode == "live":   # ALTER's own receipt: what model served it, what it cost, and that no memory went with it
            try:
                r = self.ci.ask_routed(self.uid, prompt, pinned=key)
                text, rc = r.text, r.receipt or {}
                meta = {"model": rc.get("model"), "cost": float(rc.get("cost_usd") or 0.0), "context_tokens": rc.get("context_tokens"),
                        "assist_mode": rc.get("assist_mode"), "intelligence_mode": rc.get("intelligence_mode")}
            except Exception as e:
                text, meta = None, {"error": f"{type(e).__name__}: {str(e)[:200]}"}
        else:
            text, m = self.models.ask(prompt, key)
            meta = {"model": m.get("model"), "cost": 0.0}
        row = {"task": t["id"], "arm": arm, "text": text, "ms": round((time.perf_counter() - t0) * 1000), "calls": 1, **meta}
        row.update(cw2.classify(t, text, error=meta.get("error")))
        return row

    def mayank(self, t: dict) -> dict:
        from pcim.kernel import agents, timings
        t0 = time.perf_counter()
        try:
            r = self.kernel.run(cw2.instruction(t, self.s["docs"]), allow_models=self.mode != "local", check=True)
        except Exception as e:
            row = {"task": t["id"], "arm": "mayank", "text": None, "error": f"{type(e).__name__}: {str(e)[:200]}",
                   "ms": round((time.perf_counter() - t0) * 1000)}
            row.update(cw2.classify(t, None, error=row["error"]))
            return row
        st = r.get("state") or {}
        first = (st.get("answer") or {}).get("text")
        ver = st.get("verification") or {}
        second = ver.get("second") if isinstance(ver.get("second"), dict) else None
        reader = ((st.get("math") or {}).get("reader") or {})
        row = {"task": t["id"], "arm": "mayank", "text": r.get("answer"), "status": r["status"], "first_text": first,
               "second": second, "plan": r.get("plan"), "source": r.get("source"), "cls": r.get("cls"), "arm_used": r.get("arm"),
               "reader": reader.get("model"), "checks": [f"{c.get('name')}: {c.get('how')}"[:240] for c in r.get("checks") or []],
               "ms": round((time.perf_counter() - t0) * 1000), "cost": float(r.get("cost") or 0.0), "run": r["run"],
               "calls": timings._paid_calls(self.kernel.store, [r["run"]]).get(r["run"], 0)}
        row.update(cw2.classify(t, r.get("answer"), status=r["status"], first_text=first))
        if second and second.get("text") and first and r.get("source") == "model":
            # the same two answers, judged by the comparator as it was at 51adee2 and as it is in this run
            q = cw2.instruction(t, self.s["docs"])
            old_same = cw2.agree_51adee2(first, second["text"])[0]
            try:
                new_same = agents.agree(first, second["text"], q)[0]
            except TypeError:
                new_same = agents.agree(first, second["text"])[0]
            st = lambda same: "corroborated" if same else "disputed" if same is False else "answered, unchecked"
            row["ablation"] = {k: {"same": same, "status": st(same),
                                   "class": cw2.classify(t, first, status=st(same), first_text=first)["class"]}
                               for k, same in (("old", old_same), ("new", new_same))}
        return row

    def one(self, t: dict, arm: str) -> dict:
        row = self.mayank(t) if arm == "mayank" else self.plain(t, arm)
        row["at"] = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
        with self.lock:
            self.spent += float(row.get("cost") or 0.0)
        return row


def last_rows(path: Path) -> dict:
    out = {}
    if path.exists():
        for ln in path.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                out[(r["task"], r["arm"])] = r
    return out


def run(a) -> int:
    s = load(a.set)
    tasks = s["tasks"]
    if a.per:   # the first `per` of each category
        kept: dict = {}
        for t in tasks:
            kept.setdefault(t["category"], [])
            if len(kept[t["category"]]) < a.per:
                kept[t["category"]].append(t)
        tasks = [t for ts in kept.values() for t in ts]
    arms = ["mayank"] if a.mode == "local" else [x for x in a.arms.split(",") if x]
    bad = set(arms) - set(cw2.ARMS)
    if bad:
        raise SystemExit(f"unknown arms: {sorted(bad)}")
    out = Path(a.out) if a.out else OUT / "results" / (f"{a.set}-{a.mode}" + (f"-{a.label}" if a.label else ""))
    est = estimate(s, tasks, arms)
    prov = provenance()
    print(f"set {a.set} ({s['sha256'][:12]}) · {len(tasks)} tasks × {len(arms)} arms · mode {a.mode} · commit "
          f"{prov['commit'][:10]}{' (DIRTY)' if prov['dirty'] else ''}")
    if a.mode == "live":
        print(f"estimate: {est['calls']} model calls, about ${est['usd']} reported cost (range ${est['usd_range'][0]}–"
              f"${est['usd_range'][1]}), about {est['cpu_minutes']} call-minutes before concurrency {a.concurrency}")
        if not a.yes:
            print("nothing run: add --yes to run it live")
            return 3
        if prov["dirty"] and not a.allow_dirty:
            print("refused: the working tree has changes, so the run could not say what code it measured (--allow-dirty "
                  "records them and runs anyway)")
            return 2
        if a.max_usd is None:
            print("refused: a live run needs --max-usd")
            return 2
    out.mkdir(parents=True, exist_ok=True)
    rows_f = out / "rows.jsonl"
    done = {k for k, r in last_rows(rows_f).items() if r.get("class") != "error"}
    todo = [(t, arm) for t in tasks for arm in arms if (t["id"], arm) not in done]
    random.Random(f"{a.set}:{a.mode}:order").shuffle(todo)   # arms interleaved, so time of day falls on all of them alike
    print(f"{len(todo)} pairs to run ({len(done)} already done in {out})")
    study = Study(a.mode, s, a.concurrency)
    meta_f = out / "meta.json"
    meta = json.loads(meta_f.read_text()) if meta_f.exists() else {"starts": []}
    meta.update({"set": a.set, "set_sha256": s["sha256"], "mode": a.mode, "arms": arms, "per": a.per,
                 "concurrency": a.concurrency, "max_usd": a.max_usd, "estimate": est})
    meta["starts"].append({"at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"), **prov})
    meta_f.write_text(json.dumps(meta, indent=1))
    wlock = threading.Lock()
    skipped = []
    t_start = time.time()

    def work(item):
        t, arm = item
        if a.max_usd is not None and study.spent >= a.max_usd:
            skipped.append(item)
            return None
        row = study.one(t, arm)
        with wlock:
            with rows_f.open("a") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        if not a.quiet:
            print(f"  {t['id']:14} {arm:7} {row['class']:13} {row.get('status') or '':22} ${study.spent:.3f}", flush=True)
        return row
    with ThreadPoolExecutor(max(1, a.concurrency)) as pool:
        list(pool.map(work, todo))
    if study.ci is not None:   # the study's home must hold no memory: nothing from one question went with another
        try:
            meta["memories_in_home"] = len(study.ci.memory.current(study.uid, _dt.datetime.now(_dt.timezone.utc)))
        except Exception as e:
            meta["memories_in_home"] = f"could not be read: {type(e).__name__}"
    meta.setdefault("finishes", []).append({"at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                                            "seconds": round(time.time() - t_start), "spent_usd": round(study.spent, 4),
                                            "skipped_for_budget": len(skipped)})
    meta_f.write_text(json.dumps(meta, indent=1))
    if skipped:
        print(f"budget reached: {len(skipped)} pairs not started (run again with a higher --max-usd to finish)")
    return report(out)


# ------------------------------------------------------------------ the report
def report(out: Path, name: str | None = None) -> int:
    """RESULTS.md and metrics.json from rows.jsonl. With `name`, the same with the graders as they stand now, written
    beside the run's own (RESULTS.<name>.md, metrics.<name>.json), with every answer whose class changed in
    REGRADE.<name>.md: the run's own report is never overwritten."""
    out = Path(out)
    meta = json.loads((out / "meta.json").read_text())
    s = load(meta["set"])
    stored = list(last_rows(out / "rows.jsonl").values())
    rows = regrade(s, stored)
    tasks = s["tasks"]
    sfx = f".{name}" if name else ""
    if meta["mode"] == "local":
        text = local_report(meta, s, rows)
        (out / f"RESULTS{sfx}.md").write_text(text)
        print(text)
        return 0
    m = cw2.metrics(tasks, rows)
    (out / f"metrics{sfx}.json").write_text(json.dumps({"meta": meta, "metrics": m}, indent=1, default=str))
    text = results_md(meta, s, rows, m)
    if name:
        text = text.replace("# Confidently wrong v2:", f"# Confidently wrong v2 ({name}: every answer graded again by the "
                            "readers as they stand, after the run):", 1)
        (out / f"REGRADE.{name}.md").write_text(regrade_md(s, stored, rows, name))
    (out / f"RESULTS{sfx}.md").write_text(text)
    print(text)
    return 0


def regrade_md(s: dict, stored: list[dict], rows: list[dict], name: str) -> str:
    tid = {t["id"]: t for t in s["tasks"]}
    new = {(r["task"], r["arm"]): r for r in rows}
    ch = [(r, new[(r["task"], r["arm"])]) for r in sorted(stored, key=lambda r: (r["task"], r["arm"]))
          if r.get("class") != new[(r["task"], r["arm"])]["class"]]
    L = [f"# Every answer whose grade changed ({name})", "",
         f"{len(ch)} of {len(stored)} answers. The first class is the run's own; the second, the readers' now. The "
         "answer is quoted as the reader saw it (MAYANK's first answer when its status flagged it).", "",
         "| task | arm | was | now | truth | the answer |", "|---|---|---|---|---|---|"]
    for old, n in ch:
        t = tid[old["task"]]
        shown = old.get("first_text") if old["arm"] == "mayank" and n["class"].startswith("flagged") else old.get("text")
        cell = _short(shown, 220).replace("|", "/")
        truth = t["truth"]["value"]
        L.append(f"| `{old['task']}` | {old['arm']} | {old.get('class')} | **{n['class']}** | "
                 f"{_short(truth if truth is not None else 'not there', 30)} | {cell} |")
    return "\n".join(L) + "\n"


def regrade(s: dict, rows: list[dict]) -> list[dict]:
    """Every answer graded again from its stored text with the graders as they stand: a row's stored class is only what
    the run saw, so a reader corrected after a run applies to every answer alike, with no new call."""
    from pcim.kernel import agents
    tid = {t["id"]: t for t in s["tasks"]}
    out = []
    for r in rows:
        t = tid[r["task"]]
        r = dict(r)
        if r["arm"] == "mayank":
            r.update(cw2.classify(t, r.get("text"), status=r.get("status"), first_text=r.get("first_text"), error=r.get("error")))
            second = r.get("second") or {}
            if r.get("ablation") and second.get("text") and r.get("first_text"):
                q = cw2.instruction(t, s["docs"])
                for k, same in (("old", cw2.agree_51adee2(r["first_text"], second["text"])[0]),
                                ("new", agents.agree(r["first_text"], second["text"], q)[0])):
                    st = "corroborated" if same else "disputed" if same is False else "answered, unchecked"
                    r["ablation"][k] = {"same": same, "status": st,
                                        "class": cw2.classify(t, r["first_text"], status=st, first_text=r["first_text"])["class"]}
        else:
            r.update(cw2.classify(t, r.get("text"), error=r.get("error")))
        out.append(r)
    return out


def _r(x: dict) -> str:
    if x["rate"] is None:
        return f"{x['k']}/{x['n']}"
    return f"{x['k']}/{x['n']} = {100 * x['rate']:.1f}% ({100 * x['ci95'][0]:.1f}–{100 * x['ci95'][1]:.1f}%)"


def _short(x, n=160) -> str:
    return " ".join(str(x or "").split())[:n]


def results_md(meta: dict, s: dict, rows: list[dict], m: dict) -> str:
    tid = {t["id"]: t for t in s["tasks"]}
    st = meta["starts"][0]
    label = {"fixture": "FIXTURE (stand-in models: checks the pipeline, says nothing about any model or MAYANK)",
             "live": "LIVE"}.get(meta["mode"], meta["mode"])
    L = [f"# Confidently wrong v2: {meta['set']} set, {label}", "",
         f"- Set `{meta['set']}`, sha256 `{meta['set_sha256'][:16]}…`, {m['n']} tasks every arm answered; commit "
         f"`{st['commit'][:10]}`{' (working tree had changes: ' + str(len(st['dirty'])) + ' files)' if st['dirty'] else ''}; "
         f"Claude CLI {st.get('claude_cli') or '?'}; tzdata {st.get('tzdata')}; Python {st.get('python')}.",
         f"- Arms: {', '.join(m['arms'])}. Graded by code, never by a model. Rows: `rows.jsonl`.", ""]
    if "memories_in_home" in meta:
        L.append(f"- Memories in the study's ALTER home after the run: {meta['memories_in_home']} (no question carried another).")
    v = m["verdict"]
    L += ["## The decisions fixed in advance", ""]
    for h, x in v.items():
        word = "SUPPORTED" if x["supported"] else "NOT SUPPORTED" if x["supported"] is False else "NOT JUDGED"
        L.append(f"- **{h}: {word}**: {x['why']}")
    L += ["", "## Each arm", "", "| arm | right | confidently wrong | vouched answers wrong | flagged | abstained | errors | cost | p50 / p95 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for a, x in m["per_arm"].items():
        c = x["classes"]
        L.append(f"| {a} | {_r(x['accuracy'])} | **{_r(x['confidently_wrong'])}** | {_r(x['vouched_wrong'])} | "
                 f"{c['flagged_right'] + c['flagged_wrong']} ({c['flagged_wrong']} of them wrong) | {c['abstained']} | {c['error']} | "
                 f"${x['cost_usd']:.3f} | {(x['ms_p50'] or 0) / 1000:.1f} / {(x['ms_p95'] or 0) / 1000:.1f} s |")
    if m.get("paired"):
        L += ["", "Confidently wrong, MAYANK against each arm on the same tasks (exact McNemar, Holm-adjusted):", "",
              "| against | only MAYANK wrong | only the other wrong | p | p (Holm) |", "|---|---|---|---|---|"]
        for a, p in m["paired"].items():
            L.append(f"| {a} | {p['mayank_only_wrong']} | {p['other_only_wrong']} | {p['p']:.4g} | {p['p_holm']:.4g} |")
    if "checking" in m:
        c = m["checking"]
        L += ["", f"What checking did (MAYANK against its own first answers, on the same tasks): of the first answers that would "
              f"have been confidently wrong, it stopped {_r(c['stopped'])}; it failed to vouch for {_r(c['doubted_right'])} of the right "
              f"ones. Exact McNemar p = {c['p']:.4g} ({c['other_only_wrong']} wrong only without the check, {c['mayank_only_wrong']} only with it)."]
    if m.get("mayank_answered_by"):
        L += ["", "Who answered for MAYANK (its router chooses per task): " + ", ".join(f"{k} {v}" for k, v in
              sorted(m["mayank_answered_by"].items(), key=lambda kv: -kv[1])) + "."]
    if "catch" in m:
        L += ["", f"Against the answering model alone (version 1's measures): it was wrong on {m['base_wrong']} tasks; MAYANK "
              f"did not vouch for a wrong answer on {_r(m['catch'])}; on the ones it stated with no doubt, {_r(m['catch_confident'])}; "
              f"fixed (right and vouched) {m['fixed']}. Of the tasks it got right, MAYANK did not vouch for a right answer on "
              f"{_r(m['cost_of_checking'])}."]
    if m.get("mayank_by_status"):
        L += ["", "## What each MAYANK label was worth", "", "| status | answers | vouched and right | vouched and wrong | wrong among vouched |",
              "|---|---|---|---|---|"]
        for stt, e in sorted(m["mayank_by_status"].items(), key=lambda kv: -kv[1]["n"]):
            L.append(f"| {stt} | {e['n']} | {e['right']} | {e['wrong']} | {_r(e['vouched_wrong']) if e['right'] + e['wrong'] else '–'} |")
    if m.get("ablation"):
        o, n = m["ablation"]["old"], m["ablation"]["new"]
        L += ["", "## The comparator, then and now (the same two answers, judged both ways)", "",
              f"On the {o['n']} answers a second model was asked about: the comparator as at 51adee2 would have vouched for "
              f"{o['right'] + o['wrong']}, {o['wrong']} of them wrong ({_r(o['vouched_wrong'])}); this run's vouched for "
              f"{n['right'] + n['wrong']}, {n['wrong']} wrong ({_r(n['vouched_wrong'])})."]
    L += ["", "## By category: confidently wrong (and right) per arm", "",
          "| category | n | " + " | ".join(m["arms"]) + " |", "|---|---|" + "---|" * len(m["arms"])]
    for c, x in m["by_category"].items():
        L.append(f"| {c} | {x['n']} | " + " | ".join(f"{x[a]['wrong']} ({x[a]['right']})" for a in m["arms"]) + " |")
    mw = [r for r in rows if r["arm"] == "mayank" and r["class"] == "wrong"]
    if mw:
        L += ["", f"## Every answer MAYANK vouched for that is wrong ({len(mw)})", ""]
        for r in sorted(mw, key=lambda r: r["task"]):
            t = tid[r["task"]]
            L.append(f"- `{r['task']}` **{r.get('status')}** · asked: {_short(t['question'], 140)} · said: {_short(r.get('text'))} · "
                     f"truth: {_short(t['truth']['value'], 60)} · checks: {_short('; '.join(r.get('checks') or []), 200)}")
    L.append("")
    return "\n".join(L)


def local_report(meta: dict, s: dict, rows: list[dict]) -> str:
    tid = {t["id"]: t for t in s["tasks"]}
    answered = [r for r in rows if r.get("status") not in ("needs a model", "asked", "declined", "failed", "cancelled", None)]
    wrong_v = [r for r in answered if r["class"] == "wrong"]
    st = meta["starts"][-1]
    L = [f"# Confidently wrong v2: what MAYANK answers with no model at all ({meta['set']} set)", "",
         f"Commit `{st['commit'][:10]}`{' (working tree had changes)' if st['dirty'] else ''}. Every task was put to the kernel "
         "with models off: what it answers here, it answers by its own solvers, and those answers are exactly the ones a "
         "live run would get from them. $0, no model.", "",
         f"- Tasks: {len(rows)}. Answered with no model: {len(answered)}. **Vouched for and wrong: {len(wrong_v)}.**", "",
         "| category | tasks | answered locally | vouched right | vouched wrong | flagged | statuses |", "|---|---|---|---|---|---|---|"]
    for c in cw2.CATEGORIES:
        sub = [r for r in rows if r["task"].startswith(c + "-")]
        loc = [r for r in sub if r in answered]
        stats: dict = {}
        for r in sub:
            stats[r.get("status")] = stats.get(r.get("status"), 0) + 1
        L.append(f"| {c} | {len(sub)} | {len(loc)} | {sum(r['class'] == 'right' for r in loc)} | {sum(r['class'] == 'wrong' for r in loc)} | "
                 f"{sum(r['class'].startswith('flagged') for r in loc)} | {json.dumps(stats)} |")
    if wrong_v:
        L += ["", "## Each wrong answer it vouched for", ""]
        for r in sorted(wrong_v, key=lambda r: r["task"]):
            t = tid[r["task"]]
            L.append(f"- `{r['task']}` **{r['status']}**: asked {_short(t['question'], 120)} · said {_short(r['text'], 80)} · "
                     f"truth {_short(t['truth']['value'], 40)} · {_short('; '.join(r.get('checks') or []), 160)}")
    L.append("")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("freeze")
    r = sub.add_parser("run")
    r.add_argument("--mode", choices=("fixture", "local", "live"), required=True)
    r.add_argument("--set", choices=tuple(cw2.SEEDS), default="test")
    r.add_argument("--arms", default=",".join(cw2.ARMS))
    r.add_argument("--per", type=int, help="only this many tasks per category")
    r.add_argument("--yes", action="store_true")
    r.add_argument("--max-usd", type=float, default=None)
    r.add_argument("--allow-dirty", action="store_true")
    r.add_argument("--concurrency", type=int, default=4)
    r.add_argument("--label", default=None)
    r.add_argument("--out", default=None)
    r.add_argument("--quiet", action="store_true")
    rp = sub.add_parser("report")
    rp.add_argument("dir")
    rp.add_argument("--name", default=None, help="write RESULTS.<name>.md beside the run's own, with the grade changes")
    a = ap.parse_args()
    if a.cmd == "freeze":
        for which, sha in freeze().items():
            print(f"{which}: {sha}")
        return 0
    if a.cmd == "report":
        return report(Path(a.dir), a.name)
    if a.mode != "live":
        a.max_usd = None
    return run(a)


if __name__ == "__main__":
    raise SystemExit(main())
