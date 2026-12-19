"""The execution receipt: objective, actions, evidence, checks, cost, uncertainties, limits, and the decisions left to the
person. Built from the run record only; it calls no model. Every count in it can be recomputed from memo.json."""
from __future__ import annotations

from . import audit as AU
from .types import plain

FORMAT = "invest-receipt/1"
LIMITS = ["Only the documents in the folder named were read. No live market data, no network, no outside source.",
          "The two evaluations of a calculation share a formula and inputs, so they do not detect a wrong input, a wrong formula or misaligned periods; the independent cross-checks are few (see checks).",
          "`model-inference` claims in this build are fixed sentences chosen by code from the calculations; no model wrote them.",
          "Extraction reads the registry's metrics from `Label: value (period)` lines and period-headed tables; a number in "
          "other prose is not read (orphan and unmapped numbers are listed).",
          "A quarter's figures are compared; one comparison is not a trend. Multiples annualise the latest quarter (four times).",
          "The weighted comparison is a convention with printed weights, not a finding or a forecast.",
          "The direction check uses a short word list and is heuristic. Claim tags certify how a claim is backed, not that it is true.",
          "This is not investment advice, and no recommendation, price target or position size is produced."]


def build(R: dict) -> dict:
    ctx = R["ctx"]
    read = ctx["read"]
    from ..kernel import grounding as G
    quotes_ok = sum(1 for f in R["facts"] if read(f.span.file) is not None and G.found(f.span.quote, read(f.span.file)) and AU.value_in_quote(f))
    used = {f.span.file for f in R["facts"]} | {s.file for f in R["facts"] for s in f.also}
    counts = R["tag_counts"]
    return {
        "format": FORMAT,
        "objective": {"question": R["question"], "pair": list(R["pair"]), "period": R["period"], "values": R["values"]},
        "actions": [{k: s[k] for k in ("name", "deterministic", "model_calls", "outcome", "ms")} for s in R["stages"]],
        "evidence": {
            "files": [{"file": d.name, "sha256": d.sha256, "class": d.klass, "lines": len(d.lines), "facts": sum(1 for f in R["facts"] if f.span.file == d.name),
                       "used": d.name in used} for d in R["docs"]],
            "left_out": R["left_out"], "facts": len(R["facts"]), "orphans": len(R["orphans"]), "ambiguous": len(R["ambiguous"]), "unmapped": len(R["unmapped"]),
            "rejected_by_verifier": R.get("rejected_by_verifier", 0), "kinds": {"source": "quoted verbatim, with file and line",
                                                                                "computed": "worked out by code", "model": "none in this run"}},
        "checks": {"quotes_found_word_for_word": f"{quotes_ok} of {len(R['facts'])}",
                   "calculations_two_evaluations_agree": f"{sum(1 for c in R['calcs'] if c.agree)} of {len(R['calcs'])} (same formula and inputs, evaluated in Decimal and in exact fractions: catches arithmetic slips only)",
                   "independent_cross_checks": f"{sum(1 for x in R['cross_checks'] if x['agree'])} of {len(R['cross_checks'])} agree (a stated margin against the filing's numbers; a quarter-end gap counted by two date algorithms)",
                   "claims_by_tag": counts, "contradictions_recorded": len(R["contradictions"]),
                   "contradictions_resolved_by_code": 0, "network": "none: the package imports no network client",
                   "recommendation_words": R["recommendation_check"],
                   "not_compared_different_currencies": [f"{m.entity} {m.metric} for {m.period}: {m.reason}" for m in R["missing"]
                                                         if m.reason.startswith("not compared: different currencies")]},
        "cost": {"total_usd": R["cost_usd"], "model": R["model"], "model_calls": sum(s["model_calls"] for s in R["stages"]),
                 "by_stage": [{"stage": s["name"], "usd": s["cost_usd"]} for s in R["stages"]], "test_double": False},
        "uncertainties": [f"{a.slot} was assumed ({a.value}, {a.source}) and changes which side leads" for a in R["assumptions"]
                          if a.changes_outcome] + [f"{len(R['contradictions'])} contradiction(s) unresolved"] * bool(R["contradictions"])
                         + [f"{counts.get('unsupported', 0)} claim(s) are unsupported"] * bool(counts.get("unsupported"))
                         + [f"{len(R['missing'])} calculation(s) could not be made (including those not compared for different currencies)"] * bool(R["missing"]),
        "limits": LIMITS,
        "decisions_for_the_person": R["decisions"],
        "context": {"diff": R["diff"], "saved_to": R.get("saved_to")},
        "run": {"id": R["id"], "started": R["started"], "finished": R["finished"], "folder_sha_basis": "file sha256 list"},
    }


def markdown(r: dict) -> str:
    r = plain(r)
    o = r["objective"]
    L = [f"# Execution receipt {r['run']['id']}", "", f"Format {r['format']}. Started {r['run']['started']}, finished {r['run']['finished']}.", "",
         "## 1. Objective", "", f"> {o['question']}", "", f"Compared {o['pair'][0]} and {o['pair'][1]} for {o['period']} under "
         f"{o['values']['metric_basis']}, {o['values']['horizon']} months.", "", "## 2. Actions", ""]
    L += [f"- {a['name']}: {'code' if a['deterministic'] else 'model'}, {a['model_calls']} model call(s), {a['outcome']} ({a['ms']} ms)" for a in r["actions"]]
    e = r["evidence"]
    L += ["", "## 3. Evidence", "", "| file | class | sha256 | lines | facts |", "|---|---|---|---|---|"]
    L += [f"| {f['file']} | {f['class']} | {f['sha256'][:16]}... | {f['lines']} | {f['facts']} |" for f in e["files"]]
    L += ["", f"{e['facts']} facts, {e['orphans']} orphan number(s), {e['ambiguous']} ambiguous line(s), {e['unmapped']} unmapped label(s), {e['rejected_by_verifier']} model proposal(s) rejected by the verifier. "
          f"Left out: {e['left_out'] or 'nothing'}.", "", "## 4. Checks", ""]
    for k, v in r["checks"].items():
        if k == "not_compared_different_currencies":
            L.append(f"- not compared: different currencies: {len(v)} calculation(s) (amounts in different currencies, or one unstated, "
                     "are never combined; no conversion)" + "".join(f"\n  - {x}" for x in v))
        elif k == "recommendation_words":
            L.append(f"- recommendation words: checked {v['checked_lines']} line(s) of the memo; every line that echoes source text is attributed and searched apart, the rest is the memo's own words: "
                     f"{'none found' if v['passed'] else 'FOUND ' + str(v['own_hits'])}; {len(v['quoted_source_hits'])} attributed source "
                     "passage(s) contain such words, shown as source text and not as this memo's view")
        else:
            L.append(f"- {k.replace('_', ' ')}: {v}")
    c = r["cost"]
    L += ["", "## 5. Cost", "", f"Total {c['total_usd']} USD; {c['model_calls']} model call(s); model: {c['model'] or 'none (this run used no model)'}.", "", "## 6. Uncertainties", ""]
    L += [f"- {u}" for u in r["uncertainties"]] or ["- none beyond the limits below"]
    L += ["", "## 7. Limits", ""] + [f"- {x}" for x in r["limits"]]
    L += ["", "## 8. Decisions left for the person", ""] + [f"{i}. {d}" for i, d in enumerate(r["decisions_for_the_person"], 1)]
    d = r["context"]["diff"]
    L += ["", "## 9. Context", "", "First run on this folder." if d.get("first_run") else
          f"Since run {d['previous_run']}: files added {d['files_added']}, changed {d['files_changed']}, removed {d['files_removed']}; "
          f"facts new {len(d['facts_new'])}, changed {len(d['facts_changed'])}, gone {len(d['facts_gone'])}.", ""]
    return "\n".join(L)
