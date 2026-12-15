#!/usr/bin/env python3
"""The live research demonstration: a real question, real primary documents, a real model, persistence across a
restart, and a receipt of what happened.

    PYTHONPATH=src python scripts/demo/live_research_demo.py --out experiments/demo

It runs in a throwaway ALTER home (a temporary folder, or --home), never the person's own:

1. evidence: the Kroger–Albertsons pack (scripts/demo/kroger_albertsons_pack.py), downloaded and hash-checked;
2. setup: a fresh home, onboarded, and the consent that lets research tests send the added notes to the model;
3. `research add` of the pack (court opinion, FTC complaint, Albertsons' press release);
4. a live hypothesis test on a contested claim about the dispute;
5. a watch on the same claim;
6. a restart: a new process-level object on the same home; the watch and the notes must be there;
7. a document held back until now (the Washington Attorney General's release) is added and the watch checks it live;
8. the retraction check over every DOI the documents cite (only DOIs go to Crossref; legal documents cite few);
9. the receipt of the test (pcim.receipt), with the timings and the restart's result, as Markdown and JSON.

Model calls go through the Claude Code login (claude-cli) on Claude Haiku unless --provider/--model say otherwise.
A spending cap (--budget, default $0.25) stops the run with what it has if reached. Nothing here is mocked.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

HYPOTHESIS = ("Albertsons was entitled to end the merger and collect the termination fee because Kroger, not the "
              "regulators' objections alone, caused the deal to fail by not doing what the merger agreement required "
              "to win antitrust approval.")


class Budget:
    """Wraps a model adapter and refuses further calls once `cap` dollars are spent (shared across restarts). With
    `spend_log`, every call is appended to that file as it happens (step, cost, running total, tokens, time), so a
    crash never loses what was spent."""

    def __init__(self, inner, cap: float, ledger: dict, spend_log: Path | None = None):
        self.inner, self.cap, self.ledger, self.spend_log = inner, cap, ledger, spend_log

    @property
    def model(self):
        return self.inner.model

    def generate(self, prompt, max_tokens=None):
        from pcim.adapters.base import ProviderError
        if self.ledger["spent"] >= self.cap:
            self._log({"refused": f"budget of ${self.cap:.2f} reached"})
            raise ProviderError(f"demo budget of ${self.cap:.2f} reached", kind="budget")
        t = time.monotonic()
        r = self.inner.generate(prompt, max_tokens) if max_tokens else self.inner.generate(prompt)
        self.ledger["spent"] += float(r.cost_usd or 0)
        self.ledger["calls"] += 1
        u = getattr(r, "usage", None)
        self._log({"cost_usd": r.cost_usd, "seconds": round(time.monotonic() - t, 2),
                   "input_tokens": getattr(u, "input_tokens", None), "output_tokens": getattr(u, "output_tokens", None)})
        return r

    def _log(self, row: dict) -> None:
        if self.spend_log is None:
            return
        row = {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "step": self.ledger.get("step"),
               "call": self.ledger["calls"], **row, "total_usd": round(self.ledger["spent"], 6)}
        with open(self.spend_log, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def __getattr__(self, name):
        return getattr(self.inner, name)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "experiments" / "demo")
    ap.add_argument("--home", type=Path, help="the throwaway ALTER home (default: a new temporary folder)")
    ap.add_argument("--pack-cache", type=Path, help="raw downloads already on disk (still hash-checked)")
    ap.add_argument("--provider", default="claude-cli")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--budget", type=float, default=0.25)
    ap.add_argument("--hypothesis", default=HYPOTHESIS)
    ap.add_argument("--leave-out", nargs="*", default=[], metavar="FILE",
                    help="pack files the test should not read (e.g. the 76-passage complaint, to cut cost and time)")
    a = ap.parse_args(argv)

    home = a.home or Path(tempfile.mkdtemp(prefix="alter-demo-"))
    for forbidden in (Path.home() / ".alter", Path.home() / ".pcim"):
        if home.resolve() == forbidden.resolve() or forbidden.resolve() in home.resolve().parents:
            raise SystemExit("the demo never runs in a real ALTER home; give a throwaway --home")
    os.environ["PCIM_HOME"] = str(home)
    work = Path(tempfile.mkdtemp(prefix="alter-demo-pack-"))
    timings, ledger, log = {}, {"spent": 0.0, "calls": 0}, []

    def step(name):
        class T:
            def __enter__(self):
                self.t = time.monotonic()
                ledger["step"] = name
                print(f"→ {name}", flush=True)

            def __exit__(self, *exc):
                timings[name] = round(time.monotonic() - self.t, 2)
                print(f"  {timings[name]} s", flush=True)
        return T()

    import kroger_albertsons_pack as PACK
    from pcim import alter, mayank, receipt as RC, retractions as R
    from pcim.adapters import get_adapter
    from pcim.engine import PersonalCI
    from pcim.types import Sensitivity, utcnow

    with step("1 evidence pack"):
        pack = PACK.build(work, a.pack_cache)
        for name in a.leave_out:
            for f in (work / "pack").glob(name.rsplit(".", 1)[0] + ".*"):
                f.unlink()
                log.append(f"left out {f.name}")
    sha = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    day = dt.date.today().isoformat()
    a.out.mkdir(parents=True, exist_ok=True)
    spend_log = a.out / f"spend-{day}-{a.model}-{sha}.jsonl"
    adapter = Budget(get_adapter(a.provider, a.model), a.budget, ledger, spend_log)

    def open_ci():
        ci = PersonalCI(home)
        ci.set_adapter(a.provider, a.model, adapter)
        return ci

    with step("2 setup"):
        ci = open_ci()
        ci.onboard("demo", "", (a.provider,))
        ci.consent("demo", "notes", "egress", provider=a.provider, max_sensitivity=Sensitivity.PERSONAL)
    with step("3 research add"):
        added = alter.research_add(ci, "demo", [str(work / "pack")])
        log.append(f"added {added['files']} files as {added['items']} notes")
    from pcim.adapters.base import ProviderError
    stopped = []
    with step("4 live test"):
        started = utcnow().isoformat()
        try:
            rep = mayank.invalidate(ci, "demo", a.hypothesis, provider=a.provider, model=a.model)
        except ProviderError as e:
            print(f"The test stopped: {e}. Spent ${ledger['spent']:.4f} in {ledger['calls']} calls; nothing written.",
                  file=sys.stderr)
            return 2
        finished = utcnow().isoformat()
        r = RC.build(ci, "demo", rep, started=started, finished=finished)   # the test's own record, before anything else
        model_name = rep.get("model") or a.model
        stem = a.out / f"receipt-{day}-{model_name}-{sha}"
        r["extra"] = {"label": f"live run, {day}, {a.provider}/{model_name}, commit {sha}",
                      "test_spent_usd": f"{ledger['spent']:.4f} in {ledger['calls']} calls"}
        RC.write(r, stem.with_suffix(".json"))              # kept even if a later step stops the run
        stem.with_suffix(".md").write_text(RC.markdown(r), encoding="utf-8")
        test_spent = dict(ledger)
    w = None
    with step("5 watch"):
        try:
            w = mayank.watch_start(ci, "demo", a.hypothesis, provider=a.provider, model=a.model)
        except ProviderError as e:
            stopped.append(f"5 watch: {e}")
    notes_before = sum(1 for i in ci.memory.current("demo", utcnow()) if i.source == "notes")
    del ci
    with step("6 restart and recover"):
        ci = open_ci()
        ws_after = mayank.watches(ci, "demo")
        ids = [x.get("id") for x in ws_after.get("watches", [])]
        notes_after = sum(1 for i in ci.memory.current("demo", utcnow()) if i.source == "notes")
        recovered = {"watch_recovered": bool(w) and w["id"] in ids, "notes_before": notes_before,
                     "notes_after": notes_after}
        print(f"  {recovered}")
    chk = {"checked": 0, "alerts": []}
    with step("7 later document, watch check"):
        alter.research_add(ci, "demo", [str(work / "later")])
        if w:
            try:
                chk = mayank.watch_check(ci, "demo", watch_id=w["id"])
            except ProviderError as e:
                stopped.append(f"7 watch check: {e}")
    with step("8 retraction check"):
        dois = set()
        for f in sorted((work / "raw").iterdir()):
            text = f.read_text(errors="replace") if f.suffix != ".pdf" else ""
            if f.suffix == ".pdf":
                from pcim import pdftext
                text = "\n".join(pdftext.page_texts(f))
            dois |= R.extract_dois(text)
        found = R.check(sorted(dois), R._get) if dois else {}
        flagged = [{"doi": d, "status": v.get("status")} for d, v in sorted(found.items()) if v and v.get("status")]
        retr = {"dois_found": len(dois), "dois_checked": len(dois), "flagged": flagged}

    extra = {"label": f"live run, {day}, {a.provider}/{model_name}, commit {sha}",
             "timings_s": json.dumps(timings), "restart": json.dumps(recovered),
             "watch_after_restart": json.dumps({"checked": chk.get("checked"), "alerts": len(chk.get("alerts") or [])}),
             "test_spent_usd": f"{test_spent['spent']:.4f} in {test_spent['calls']} calls",
             "spent_usd_all_steps": f"{ledger['spent']:.4f} in {ledger['calls']} calls (test, watch start, watch check)",
             "stopped": json.dumps(stopped),
             "spend_log": spend_log.name,
             "pack": json.dumps([{"file": d["stored_as"], "sha256": d["sha256"], "side": d["side"]}
                                 for d in pack["documents"]]),
             "not_in_pack": json.dumps([h for h, _ in pack["refused"]])}
    r["retractions"] = {"kind": "external", "source": "Crossref (Retraction Watch data)", **retr}
    r["extra"] = extra
    ok, bad = ci.audit.verify()
    r["audit"]["chain_verified_after_restart"] = ok
    r["watch_check"] = {"checked": chk.get("checked"),
                        "alerts": [{"note": x.get("note"), "type": x.get("type"), "strength": x.get("strength"),
                                    "why": RC._clean(x.get("why")), "passage": RC._clean(x.get("text"), 600)}
                                   for x in chk.get("alerts") or []]}
    RC.write(r, stem.with_suffix(".json"))
    page = RC.markdown(r)
    if r["watch_check"]["alerts"]:
        page += "\n## After the restart: the watch on a document added later [model]\n\n"
        for x in r["watch_check"]["alerts"]:
            page += f"- {x['strength']} · {x['type']}: {x['why']}  \n  **[source]** “{x['passage']}”\n"
    else:
        page += f"\n## After the restart: the watch checked {chk.get('checked')} new notes and raised nothing\n"
    stem.with_suffix(".md").write_text(page, encoding="utf-8")
    print(f"receipt: {stem}.md (.json)\nspent ${ledger['spent']:.4f} in {ledger['calls']} calls; timings {timings}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
