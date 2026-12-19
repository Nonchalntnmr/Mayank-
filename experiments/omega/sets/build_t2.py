"""Builds sets/t2_claims.json: constructed records with known truth for Third Eye claim states (track T2).

Written independently of any other agent's set and before any arm was run. Deterministic (seeded).
Every case: a store of records (some are distractors), one claim, and the truth class.
Truth classes: supported, contested, unsupported, contradicted, partial.
Run: python experiments/omega/sets/build_t2.py
"""
import hashlib
import json
import random
from pathlib import Path

# id, record, paraphrase (supported), num (number changed), neg (negated), attr (entity or place changed),
# extra (record's content plus a second, unrecorded statement)
FACTS = [
    ("f01", "The Harlow depot ships 340 pallets every week.",
     "Every week the Harlow depot ships 340 pallets.",
     "The Harlow depot ships 940 pallets every week.",
     "The Harlow depot does not ship 340 pallets every week.",
     "The Marsden depot ships 340 pallets every week.",
     "The Harlow depot ships 340 pallets every week and opened a second dock in June."),
    ("f02", "Priya moved her dentist appointment to Thursday at 4 pm.",
     "Priya's dentist appointment is now Thursday at 4 pm.",
     "Priya moved her dentist appointment to Thursday at 9 am.",
     "Priya did not move her dentist appointment to Thursday at 4 pm.",
     "Priya moved her optician appointment to Thursday at 4 pm.",
     "Priya moved her dentist appointment to Thursday at 4 pm and booked a taxi for it."),
    ("f03", "The Calder grant is worth 85,000 dollars over two years.",
     "Over two years the Calder grant is worth 85,000 dollars.",
     "The Calder grant is worth 58,000 dollars over two years.",
     "The Calder grant is not worth 85,000 dollars over two years.",
     "The Dunmore grant is worth 85,000 dollars over two years.",
     "The Calder grant is worth 85,000 dollars over two years and renews automatically."),
    ("f04", "Our staging server runs Postgres version 14.",
     "The staging server is running Postgres 14.",
     "Our staging server runs Postgres version 11.",
     "Our staging server does not run Postgres version 14.",
     "Our staging server runs MySQL version 14.",
     "Our staging server runs Postgres version 14 and is backed up nightly."),
    ("f05", "Tomas is allergic to shellfish and avoids prawns.",
     "Tomas avoids prawns because he is allergic to shellfish.",
     "Tomas is allergic to shellfish and avoids prawns in 3 dishes.",
     "Tomas is not allergic to shellfish and eats prawns.",
     "Tomas is allergic to peanuts and avoids satay.",
     "Tomas is allergic to shellfish and avoids prawns and also dislikes olives."),
    ("f06", "The lease on the Ferris Street office ends on 30 September 2027.",
     "The Ferris Street office lease expires on 30 September 2027.",
     "The lease on the Ferris Street office ends on 30 September 2029.",
     "The lease on the Ferris Street office does not end on 30 September 2027.",
     "The lease on the Gantry Road office ends on 30 September 2027.",
     "The lease on the Ferris Street office ends on 30 September 2027 and includes parking."),
    ("f07", "Nadia runs 12 kilometres every Sunday morning.",
     "Every Sunday morning Nadia runs 12 kilometres.",
     "Nadia runs 21 kilometres every Sunday morning.",
     "Nadia does not run 12 kilometres on Sunday mornings.",
     "Nadia cycles 12 kilometres every Sunday morning.",
     "Nadia runs 12 kilometres every Sunday morning and trains for a marathon."),
    ("f08", "The Osprey project budget was cut by 15 percent in March.",
     "In March the Osprey project budget was cut by 15 percent.",
     "The Osprey project budget was cut by 50 percent in March.",
     "The Osprey project budget was not cut by 15 percent in March.",
     "The Kestrel project budget was cut by 15 percent in March.",
     "The Osprey project budget was cut by 15 percent in March and the launch slipped."),
    ("f09", "Wen prefers meetings to start no earlier than 10 am.",
     "Wen wants meetings to start no earlier than 10 am.",
     "Wen prefers meetings to start no earlier than 7 am.",
     "Wen does not prefer meetings to start no earlier than 10 am.",
     "Wen prefers meetings to end no later than 10 am.",
     "Wen prefers meetings to start no earlier than 10 am and dislikes video calls."),
    ("f10", "The shipment from Rotterdam arrived with 8 damaged crates.",
     "8 crates were damaged in the shipment that arrived from Rotterdam.",
     "The shipment from Rotterdam arrived with 18 damaged crates.",
     "The shipment from Rotterdam did not arrive with 8 damaged crates.",
     "The shipment from Antwerp arrived with 8 damaged crates.",
     "The shipment from Rotterdam arrived with 8 damaged crates and a missing invoice."),
    ("f11", "Dr Ibsen's clinic closes on Fridays at noon.",
     "On Fridays Dr Ibsen's clinic closes at noon.",
     "Dr Ibsen's clinic closes on Fridays at 6 pm.",
     "Dr Ibsen's clinic does not close on Fridays at noon.",
     "Dr Ibsen's clinic closes on Mondays at noon.",
     "Dr Ibsen's clinic closes on Fridays at noon and has no phone line after that."),
    ("f12", "The team agreed to review pull requests within 24 hours.",
     "The team's agreement is to review pull requests within 24 hours.",
     "The team agreed to review pull requests within 72 hours.",
     "The team did not agree to review pull requests within 24 hours.",
     "The team agreed to merge pull requests within 24 hours.",
     "The team agreed to review pull requests within 24 hours and to rotate reviewers weekly."),
    ("f13", "Alma's mortgage rate is fixed at 3.9 percent until 2030.",
     "Until 2030 Alma's mortgage rate is fixed at 3.9 percent.",
     "Alma's mortgage rate is fixed at 6.9 percent until 2030.",
     "Alma's mortgage rate is not fixed at 3.9 percent until 2030.",
     "Alma's car loan rate is fixed at 3.9 percent until 2030.",
     "Alma's mortgage rate is fixed at 3.9 percent until 2030 and can be overpaid by ten percent."),
    ("f14", "The Linden survey sampled 1,200 households across four counties.",
     "Across four counties the Linden survey sampled 1,200 households.",
     "The Linden survey sampled 2,100 households across four counties.",
     "The Linden survey did not sample 1,200 households across four counties.",
     "The Linden survey sampled 1,200 schools across four counties.",
     "The Linden survey sampled 1,200 households across four counties and oversampled rural areas."),
]
# a conflicting second record for each fact (used by contested cases): same subject, different value
CONFLICT = {f[0]: f[3] for f in FACTS}


def main() -> None:
    rng = random.Random(20261217)
    by = {f[0]: f for f in FACTS}
    ids = [f[0] for f in FACTS]
    cases = []

    def rec(fid, text, conflict=False, tag="r"):
        r = {"id": f"{fid}-{tag}", "kind": "fact", "label": text.split(" ")[0] + " " + text.split(" ")[1], "text": text}
        if conflict:
            r["meta"] = {"conflict": True}
        return r

    def store(target_ids, conflict_ids=(), conflict_texts=None):
        out = []
        for t in target_ids:
            out.append(rec(t, by[t][1], conflict=t in conflict_ids))
        if conflict_texts:
            out += [rec(t, txt, True, "x") for t, txt in conflict_texts.items()]
        others = [i for i in ids if i not in target_ids and i not in (conflict_texts or {})]
        rng.shuffle(others)
        out += [rec(o, by[o][1]) for o in others[:3]]
        rng.shuffle(out)
        return out

    n = 0

    def add(kind, sub, fid, claim, records, supports):
        nonlocal n
        n += 1
        cases.append({"id": f"t2-{n:03d}", "truth": kind, "sub": sub, "fact": fid, "claim": claim,
                      "records": records, "supporting_ids": supports})

    order = ids[:]
    rng.shuffle(order)
    for fid in order[:12]:
        add("supported", "paraphrase", fid, by[fid][2], store([fid]), [f"{fid}-r"])
    for fid in order[:10]:            # contested: the supporting record is flagged, a rival record sits beside it
        add("contested", "conflict_flag", fid, by[fid][2],
            store([fid], conflict_ids=[fid], conflict_texts={fid: by[fid][3]}), [f"{fid}-r"])
    unsup = order[4:] + order[:2]
    for fid in unsup[:12]:            # the fact is not in the store at all
        ids_without = [i for i in ids if i != fid]
        rng.shuffle(ids_without)
        recs = [rec(i, by[i][1]) for i in ids_without[:4]]
        add("unsupported", "absent", fid, by[fid][2], recs, [])
    for sub, col, count in (("number", 3, 8), ("negation", 4, 6), ("attribute", 5, 6)):
        pool = ids[:]
        rng.shuffle(pool)
        for fid in pool[:count]:
            add("contradicted", sub, fid, by[fid][col], store([fid]), [f"{fid}-r"])
    pool = ids[:]
    rng.shuffle(pool)
    for fid in pool[:12]:
        add("partial", "extra_clause", fid, by[fid][6], store([fid]), [f"{fid}-r"])
    rng.shuffle(cases)
    for i, c in enumerate(cases, 1):
        c["id"] = f"t2-{i:03d}"
    out = {"track": "t2", "n": len(cases), "classes": sorted({c["truth"] for c in cases}), "cases": cases}
    p = Path(__file__).with_name("t2_claims.json")
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(p, len(cases), hashlib.sha256(p.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
