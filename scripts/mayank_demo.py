#!/usr/bin/env python3
"""Seed a throwaway PCIM_HOME with demonstration data for MAYANK (/mayank), and optionally keep it live.

Everything goes through ALTER's real objects (memory, projects, goals, the task queue with real
execution in a scratch folder, the claim ledger, growth probes, runs, beliefs), so the page reads the
same structures it reads for real work. Every record says "[demo]", and the page labels it as
demonstration data. Some records cannot be made without a model call and are written directly,
still marked "[demo]" and attributed to "demo (no model call)": challenge records, a debate and one
compiled plan. The beliefs on them are made through beliefs.py exactly as the page makes them: the
model proposals they hold come from those demo records, and are accepted or rejected by the seeder
standing in for the person.

    python scripts/mayank_demo.py --home /tmp/mayank-demo            # seed once
    python scripts/mayank_demo.py --home /tmp/mayank-demo --live     # then keep ALTER busy
    PCIM_HOME=/tmp/mayank-demo pcim serve                            # http://127.0.0.1:8765/mayank

It refuses any home that holds a store it did not make, and never touches ~/.pcim.
"""
from __future__ import annotations

import argparse
import os
import random
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from pcim import beliefs, challenge, intent_compiler, mayank, thirdeye  # noqa: E402
from pcim.cli import write_token  # noqa: E402
from pcim.engine import PersonalCI  # noqa: E402
from pcim.exchange import ClaimLedger  # noqa: E402
from pcim.goals import GoalStore  # noqa: E402
from pcim.governor import Governor  # noqa: E402
from pcim.tasks import TaskQueue  # noqa: E402
from pcim.types import Trust, new_id, utcnow  # noqa: E402
from pcim.workspace import Workspace  # noqa: E402

D = "[demo] "
MARKER = ".mayank-demo"

MEMORY = [
    ("fact", "Derivations stick better than intuitions for me: I need to see why, then how", None, None),
    ("preference", "Explanations should start from the smallest example that breaks", None, None),
    ("fact", "Currently studying eigen-decomposition as the road to PCA", None, None),
    ("fact", "Spaced review works for me only when the check is unassisted", None, None),
    ("fact", "An urban heat island is a city area measurably warmer than the land around it", None, None),
    ("fact", "Street temperature data so far: 40 loggers on lamp posts, every 10 minutes, since 2021", None, None),
    ("fact", "Canopy cover comes from aerial imagery, as the share of each block shaded at noon", None, None),
    ("fact", "Comparing many neighbourhoods at once raises the chance of a false positive", None, None),
    ("fact", "Asphalt can be 20 C hotter than shaded grass on a clear afternoon", None, None),
    ("fact", "The 2023 heatwave lasted nine days with nights above 24 C", None, None),
    ("fact", "Fourier series: any square-integrable periodic function is a sum of sines and cosines", None, None),
    ("fact", "Bayes: the posterior is proportional to likelihood times prior", None, None),
    ("fact", "Gradient descent converges for convex L-smooth functions with step size below 2/L", None, None),
    ("fact", "Hamiltonian mechanics: Hamilton's equations are first-order in phase space", None, None),
    ("fact", "Entropy of a fair coin is one bit", None, None),
    ("fact", "Big-O of heap insertion is log n", None, None),
    ("fact", "Black-Scholes assumes constant volatility, which the volatility smile contradicts", None, None),
    ("fact", "Diversification lowers portfolio variance unless the assets are perfectly correlated", None, None),
    ("preference", "Wants to be challenged when a conclusion rests on one summer of data", None, None),
    ("fact", "Study hour", "study_hour", "6 am"),
    ("fact", "Study hour", "study_hour", "9 pm"),
    ("fact", "View on night-time cooling", "night_cooling_view", "trees always help"),
    ("fact", "Primary language for research code", "research_language", "Python"),
    ("fact", "Linear algebra textbook", "la_textbook", "Strang, Introduction to Linear Algebra"),
    ("fact", "Linear algebra textbook", "la_textbook", "Axler, Linear Algebra Done Right"),
]

# The street-tree study's notebook: what a researcher keeps while testing "street trees cool city blocks". Made up,
# like everything here. Among ordinary notes are the kinds of things that can quietly break the hypothesis (a sensor
# that reads high in sun, imagery taken at the wrong hour, a confound, a sample from one part of town), and an
# objection the notebook itself answers, so the demonstration's hypothesis test has something real to find.
RESEARCH = [
    "Hypothesis for the council report: each 10 points of canopy cover lowers a block's 3 pm street temperature by about 0.5 C",
    "First pass, summer 2022: blocks above 40% canopy averaged 1.9 C cooler at 3 pm than blocks under 15%",
    "Regression across 40 loggers: -0.054 C per point of canopy at 3 pm, r2 0.41",
    "Loggers are Onset-style pendants in white radiation shields, strapped to lamp posts at 3 m",
    "Calibration check in June against a ventilated reference screen: pendant shields in full afternoon sun read 1.2 to 1.6 C high; in shade they agree within 0.2 C",
    "Logger placement was chosen with the parks team in 2021, by where lamp posts had free brackets",
    "Canopy cover per block comes from the city's aerial survey, flown at solar noon in May",
    "At 3 pm in July the sun is in the south-west: tree shadows fall north-east of the trunks, so a block's afternoon shade is not its noon shade",
    "West-facing streets get almost no shade from street trees between 2 and 5 pm, by the shadow model",
    "Leafy blocks in this city are mostly the older residential ones: lower buildings, wider verges, fewer cars",
    "Building height and street width both change how much sky a street sees, which drives afternoon heat on their own",
    "All 40 loggers are in the two northern districts; the dense centre and the industrial south have none",
    "Summer 2022 was the wettest in ten years; the parks team watered street trees twice as often as usual",
    "Evapotranspiration from watered trees can cool more than shade alone; drought-stressed trees transpire far less",
    "Harbour Street has 38% canopy but its logger is the warmest in the network in most afternoons",
    "Harbour Street's logger is 20 m from the bus depot's exhaust vents, which run all afternoon; the parks team plans to move it",
    "Night readings: the logger under the densest canopy stayed about 0.8 C warmer than the open street from midnight to 5 am",
    "The council report is about afternoon heat for outdoor workers, not night-time temperatures",
    "Literature: a meta-analysis of 47 cities found canopy cooling of 0.2 to 0.9 C per 10 points of cover at mid-afternoon",
    "The meta-analysis mostly used stationary air-temperature sensors in parks, not on streets",
    "Surface temperature from the satellite pass at 10:30 am tracks canopy closely, but surface and air temperature differ by several degrees",
    "Thermal walk in August with a handheld sensor: shaded pavement felt much cooler, but air temperature differed by only 0.6 C",
    "Talked to Priya (stats): with 40 loggers and 12 candidate predictors, the r2 of 0.41 may be optimistic; she suggests a held-out year",
    "Data for 2023 exist for 31 of the 40 loggers; nine were stolen or failed in the heatwave",
    "The nine loggers lost in 2023 were mostly on the leafiest blocks, where brackets are older",
    "2023 heatwave: nine days, nights above 24 C; afternoon differences between leafy and bare blocks were similar to 2022",
    "Asphalt resurfacing on three bare blocks in spring 2022 left fresh black surfaces there all summer",
    "Wind: sea breeze reaches the northern districts after 2 pm on most summer days",
    "Canopy cover by block ranges from 4% to 61%, median 22%",
    "Tree species are mostly London plane and lime, both with dense summer leaf",
    "The parks team will plant 300 trees next spring if the report shows a clear effect",
    "Ethics: no personal data are collected; loggers record temperature and humidity only",
    "Humidity readings rise slightly under canopy, which matters for heat stress more than temperature alone",
    "Reminder: report figures in air temperature at 1.5 m when possible; ours are at 3 m",
    "Air temperature at 3 m and at 1.5 m can differ by up to 0.5 C over hot asphalt in still air",
    "Funding covers one more summer of logging and 20 new loggers",
    "Idea: put the 20 new loggers in the centre and the south, half on west-facing streets",
    "Idea: re-fly the canopy survey at 3 pm, or model afternoon shade from tree heights",
]

SKILLS = {  # path: unassisted attempts (True correct), then assisted ones (logged, never counted)
    "mathematics / linear algebra / vectors and spans": ([1, 1, 1, 1, 1, 1], []),
    "mathematics / linear algebra / matrix multiplication": ([1, 1, 0, 1, 1, 1, 1], []),
    "mathematics / linear algebra / determinants": ([1, 0, 1, 1, 1], [1]),
    "mathematics / linear algebra / eigenvalues": ([0, 1, 0, 1, 1], [1, 1]),
    "mathematics / linear algebra / singular value decomposition": ([0, 0, 1], [1, 1, 1]),
    "mathematics / linear algebra / principal component analysis": ([0, 1], [1, 1]),
    "mathematics / probability / bayes rule": ([1, 1, 1, 1, 1, 1], []),
    "mathematics / probability / conditional expectation": ([1, 0, 1, 1], []),
    "mathematics / probability / martingales": ([0, 0, 1], [1]),
    "mathematics / calculus / gradients": ([1, 1, 1, 1, 1], []),
    "mathematics / calculus / convexity": ([1, 1, 0, 1], []),
    "mathematics / analysis / fourier series": ([0, 1, 0], [1]),
    "physics / mechanics / lagrangian": ([1, 0, 1], []),
    "physics / mechanics / hamiltonian": ([0, 0], [1, 1]),
    "physics / thermodynamics / entropy": ([1, 1, 1, 0, 1], []),
    "computer science / algorithms / heaps": ([1, 1, 1, 1], []),
    "computer science / algorithms / dynamic programming": ([1, 0, 0, 1, 1], [1]),
    "computer science / systems / concurrency": ([0, 1], []),
    "finance / portfolio theory / mean-variance": ([1, 1, 1, 1], []),
    "finance / portfolio theory / covariance shrinkage": ([1, 0, 1], [1]),
    "statistics / inference / hypothesis tests": ([1, 1, 0, 1], []),
    "statistics / inference / difference in differences": ([0, 1, 0], [1, 1]),
    "finance / derivatives / black-scholes": ([1, 0], [1]),
    "finance / risk / value at risk": ([0], [1]),
}

CHALLENGES = [
    {"claim": "More tree canopy reliably makes a street cooler, day and night", "status": "open", "p": 0.34,
     "assumptions": [("Canopy is the cause, not the richer, greener neighbourhoods that have it", "high",
                      "canopy and income rise together in this city"),
                     ("Daytime shade and night-time cooling work the same way", "high", "none given"),
                     ("Lamp-post loggers measure what a pedestrian feels", "medium", "none given")],
     "counter": ["Dense canopies can trap heat at night by blocking longwave radiation to the sky",
                 "Two of the shadiest blocks were among the warmest at 3 am during the 2023 heatwave",
                 "Wind through open streets cooled some unshaded blocks faster after sunset"],
     "objection": "Trees cool streets by day through shade, but at night the effect can reverse; one rule for both is wrong",
     "experiment": "Compare blocks matched on income and building height, before and after the 2022 planting, "
                   "separately for afternoons and nights",
     "if_true": "plant for both day and night", "if_false": "plant for shade, and keep night air moving",
     "cost": "two weeks, existing logger data", "change": "matched blocks that cool at night as well as by day"},
    {"claim": "Eigen-decomposition is the only way to compute PCA", "status": "failed", "p": 0.08,
     "assumptions": [("PCA is defined through the covariance matrix", "medium", "standard textbook definition"),
                     ("Numerical methods do not change the result", "low", "none given")],
     "counter": ["The SVD of the centred data matrix gives the same components without forming the covariance",
                 "Iterative methods (power iteration, randomized SVD) find the top components alone"],
     "objection": "SVD of the data matrix is the usual way, and it is more stable",
     "experiment": "Compute PCA of a 1000x50 matrix both ways and compare the components",
     "if_true": "only eigen-decomposition works", "if_false": "SVD is equivalent",
     "cost": "ten minutes", "change": "two methods that agree to numerical precision"},
    {"claim": "Spaced review beats rereading for retaining linear algebra", "status": "held", "p": 0.81,
     "assumptions": [("Retention is measured by unassisted checks", "high", "growth probes count only those"),
                     ("The material is the same in both arms", "medium", "same chapters")],
     "counter": ["Rereading can win when the first exposure was too weak to recall anything"],
     "objection": "The effect could come from the extra time spent, not the spacing",
     "experiment": "Alternate chapters between spaced checks and rereading for four weeks; compare unassisted scores",
     "if_true": "keep spaced review", "if_false": "return to rereading",
     "cost": "four weeks", "change": "no difference in unassisted scores"},
]


# Resolved demo hypotheses for the calibration view: (claim, assumption, counterexample, the challenger's
# estimate, what happened, the person's first confidence, the evidence they weighed (direction, strength,
# text) or None). The outcomes are made up, like everything here; the scores are computed from them.
RESOLVED = [
    ("Lamp-post loggers read warmer than the airport station on clear nights", "The airport station is a fair reference",
     "Airport stations sit on open grass that cools fast", 0.7, "held", 0.6,
     ("supports", "moderate", "three loggers checked against a handheld thermometer read 0.8 C warmer")),
    ("The 2022 planting cooled its blocks within one summer", "Young trees shade enough to matter",
     "Saplings shade almost nothing in their first year", 0.35, "failed", 0.65,
     ("contradicts", "moderate", "the new trees were under 3 m tall all summer")),
    ("White roofs lower street temperature as much as trees do", "Roof cooling reaches the street",
     "White roofs cool the roof, not the air at head height", 0.3, "failed", 0.45, "accept"),
    ("Recalibrating against the airport station removes the drift", "The drift is linear in time",
     "Drift can jump when a logger is knocked", 0.75, "held", 0.7,
     ("supports", "slight", "the residual drift after recalibration was under 0.05 C")),
    ("Wind direction explains the night-time warm spots", "Wind is measured where the warm spots are",
     "The warm spots are just as warm on still nights", 0.45, "failed", 0.55,
     ("contradicts", "slight", "the warm spots stayed warm on two still nights")),
    ("I can prove the spectral theorem unassisted by week 44", "Practice proofs predict the real one",
     "A proof read twice can feel known without being known", 0.5, "held", 0.5,
     ("supports", "moderate", "two clean unassisted attempts in practice")),
    ("Randomized SVD matches the full SVD on the top 10 components of the logger matrix",
     "The spectrum decays quickly", "A flat spectrum makes randomized SVD inaccurate", 0.85, "held", 0.75,
     ("supports", "strong", "the first 10 singular values agreed to four digits")),
    ("Correcting for multiple comparisons leaves the afternoon effect significant", "The effect is not one block",
     "Testing 60 neighbourhoods will find some effect by chance", 0.6, "held", 0.8,
     ("contradicts", "moderate", "the effect shrank by half after the correction")),
    ("Matching blocks on income alone is enough", "Income captures the confounders",
     "Building height differs between matched blocks too", 0.25, "failed", 0.6, "accept"),
]
POLICY = ("Planting 200 street trees will cut heat-related ambulance calls next summer",
          "Ambulance calls track street temperature", "Calls depend on who lives there more than on heat", 0.3)
# What the person built on the canopy assumption: each step stated with confidence, some with evidence of its own, and
# each resting on the one before it, so the whole plan stands on one assumption. (claim, its assumption, the
# challenger's counterexample, the challenger's estimate, what it rests on: "cause" or the index of an earlier
# entry, the person's stated confidence, their evidence (direction, strength, text) or None.) Made up, like the rest.
WEB = [
    ("New trees will cool a block the way its existing canopy does", "Young trees grow into the shade old ones give",
     "The old canopy grew up with the neighbourhood around it", 0.5, "cause", 0.9,
     ("supports", "moderate", "blocks planted in 2012 are now as cool as the old leafy ones")),
    ("Canopy explains most of the 4 C afternoon gap between the hottest and coolest blocks",
     "Nothing else differs as much between those blocks", "The hottest blocks also have the most asphalt and the tallest buildings",
     0.4, "cause", 0.85, ("supports", "moderate", "the afternoon gap tracks canopy block by block")),
    ("The canopy map alone can find the blocks that most need trees", "Where canopy is lowest, heat is highest",
     "Some bare blocks sit by the river and stay cool", 0.45, "cause", 0.9, None),
    ("Each 10 points of added canopy cools a block by about 1 C on heatwave afternoons", "The effect is roughly linear",
     "Shade stops adding cooling once a street is covered", 0.35, 0, 0.95, None),
    ("Planting trees is the cheapest way to cool the hottest blocks", "Trees survive and grow on those streets",
     "A third of street saplings die within five years without watering", 0.4, 1, 0.9, None),
    ("The 12 hottest blocks on the canopy map are the ones to plant first", "The map is up to date",
     "Two of the 12 lost trees to construction since the survey", 0.5, 2, 0.95, None),
    ("Doubling canopy on the hottest blocks will bring them within 1 C of the city average",
     "Canopy can be doubled on those streets", "Narrow pavements leave no room for more trees", 0.3, 3, 0.9, None),
    ("The heat budget does more good spent on street trees than on cool roofs", "Street temperature is what matters most",
     "Most heat deaths happen indoors, under hot roofs", 0.35, 4, 0.9,
     ("supports", "moderate", "trees also cut stormwater runoff, which roofs do not")),
    ("Planting those 12 blocks first will protect the most people over the next decade",
     "The people most at risk live on those blocks", "Many of the most at-risk residents live in tower blocks on wide streets",
     0.45, 5, 0.9, None),
    ("Move the $2M cool-roof programme to street trees this spring", "The programme's money can be moved",
     "The cool-roof grant is tied to roofs by its terms", 0.3, 7, 0.95, None),
    ("My thesis chapter can argue that canopy is the city's best cooling tool", "The chapter's evidence is causal",
     "Every result in the chapter so far is a correlation", 0.3, 6, 0.9, None),
    ("I should present the planting plan to the council in March", "The plan is ready by March",
     "The matched comparison will not be finished until April", 0.4, 9, 0.95, None),
]


def _demo_challenge(claim, assumption, counter, p, status) -> dict:
    return {"id": new_id("ch"), "ts": utcnow().isoformat(), "interaction": None, "claim": D + claim, "parsed": True,
            "served_by": "demo (no model call)", "status": status,
            "resolved_at": utcnow().isoformat() if status != "open" else None, "note": None,
            "challenge": {"claim": D + claim,
                          "assumptions": [{"text": D + assumption, "load_bearing": "high", "evidence_given": "none given"}],
                          "counterexamples": [D + counter], "strongest_objection": "",
                          "uncertainty": {"p_claim_holds": p, "drivers": [], "label": "the model's estimate, not a measurement"},
                          "falsification": {"experiment": D + "check it against the logger data", "if_true": "", "if_false": "",
                                            "cost": "an afternoon"},
                          "what_would_change_my_mind": "", "verdict": "", "complete": True}}


def seed_beliefs(ci, uid: str, *, hyps: list, web: list, debate: str, claims: list, test_run: str, queue, ledger) -> None:
    """Beliefs on the demo records, made through beliefs.py as the page makes them: stated confidences,
    the person's own evidence, a test run ALTER executed (observed), model proposals accepted and rejected,
    assumptions that propagate (and a plan built on one of them, WEB), and eleven resolved beliefs for the
    calibration view."""
    B = beliefs
    first = hyps[0]["id"]
    canopy_cause, shade_same = f"{first}/a0", f"{first}/a1"
    # what the main hypothesis rests on, and how sure the person is of each
    B.state_confidence(ci, uid, canopy_cause, 0.6, ledger=ledger)
    B.add_evidence(ci, uid, canopy_cause, direction="supports", strength="slight",
                   text=D + "the effect held within the richest third of blocks", ledger=ledger)
    B.state_confidence(ci, uid, shade_same, 0.35, ledger=ledger)
    B.state_confidence(ci, uid, first, 0.75, ledger=ledger)
    B.add_rests_on(ci, uid, first, canopy_cause, ledger=ledger)
    B.add_rests_on(ci, uid, first, shade_same, ledger=ledger)
    B.add_evidence(ci, uid, first, direction="supports", strength="moderate",
                   text=D + "blocks above 30% canopy were cooler on 2023 heatwave afternoons", ledger=ledger)
    props = [e for e in B.export(ci, uid)["beliefs"] if e["id"] == first][0]["evidence"]
    props = [e for e in props if e["provenance"] == "proposed"]
    B.decide(ci, uid, first, props[0]["id"], True)            # the challenger's night-time counterexample: accepted
    B.decide(ci, uid, first, props[2]["id"], False)           # the wind one: rejected
    # a policy claim that rests on the main hypothesis: a change at the bottom reaches it two steps up
    policy = hyps[-1]["id"]
    B.state_confidence(ci, uid, policy, 0.6, ledger=ledger)
    B.add_rests_on(ci, uid, policy, first, ledger=ledger)
    # ...but not only on it: shade over pavements and bus stops cuts what people are exposed to, whatever it does to a
    # block's temperature. So it keeps 30% even if the hypothesis fails, and the one fact barely moves it.
    B.state_otherwise(ci, uid, policy, 0.3, ledger=ledger)
    # the debate: its four turns arrive as proposals; one accepted, one rejected, two left pending
    B.state_confidence(ci, uid, debate, 0.4, ledger=ledger)
    B.add_rests_on(ci, uid, debate, canopy_cause, ledger=ledger)
    turns = [e for e in [e for e in B.export(ci, uid)["beliefs"] if e["id"] == debate][0]["evidence"]
             if e["provenance"] == "proposed"]
    B.decide(ci, uid, debate, turns[1]["id"], True)
    B.decide(ci, uid, debate, turns[2]["id"], False)
    # the plan built on the canopy assumption: each step stated, then rested on the one before it
    for k, (*_, on, p0, evidence) in enumerate(WEB):
        bid = web[k]
        B.state_confidence(ci, uid, bid, p0, ledger=ledger)
        if evidence:
            d, s, text = evidence
            B.add_evidence(ci, uid, bid, direction=d, strength=s, text=D + text, ledger=ledger)
        B.add_rests_on(ci, uid, bid, canopy_cause if on == "cause" else web[on], ledger=ledger)
    # the claims: one stated; one with a test run ALTER executed as observed evidence
    B.state_confidence(ci, uid, claims[0], 0.8, ledger=ledger)
    # a strong-sounding claim from a source the person barely trusts: it counts as 10^0.4, about 2.5, not as 10
    B.add_evidence(ci, uid, claims[0], direction="contradicts", strength="strong", reliability=0.4,
                   text=D + "a forum post says the result does not reproduce", ledger=ledger)
    B.state_confidence(ci, uid, claims[1], 0.6, ledger=ledger)
    B.add_evidence(ci, uid, claims[1], provenance="observed", ref=test_run, strength="moderate", queue=queue, ledger=ledger)
    # resolved: the two decided challenges from before, and the calibration set
    pca, spaced = hyps[1], hyps[2]
    B.state_confidence(ci, uid, pca["id"], 0.3, ledger=ledger)
    pca_props = [e for e in [e for e in B.export(ci, uid)["beliefs"] if e["id"] == pca["id"]][0]["evidence"]
                 if e["provenance"] == "proposed"]
    B.decide(ci, uid, pca["id"], pca_props[0]["id"], True, "strong")
    B.resolve(ci, uid, pca["id"], "failed", ledger=ledger)
    B.state_confidence(ci, uid, spaced["id"], 0.7, ledger=ledger)
    B.add_evidence(ci, uid, spaced["id"], direction="supports", strength="moderate",
                   text=D + "unassisted scores were higher on the spaced chapters", ledger=ledger)
    B.resolve(ci, uid, spaced["id"], "held", ledger=ledger)
    for rec, (_, _, _, _, outcome, p0, evidence) in zip(hyps[3:-1], RESOLVED):
        B.state_confidence(ci, uid, rec["id"], p0, ledger=ledger)
        if evidence == "accept":   # the challenger's counterexample, accepted as it was proposed
            ev = [e for e in B.export(ci, uid)["beliefs"] if e["id"] == rec["id"]][0]["evidence"]
            B.decide(ci, uid, rec["id"], next(e["id"] for e in ev if e["provenance"] == "proposed"), True)
        else:
            d, s, text = evidence
            B.add_evidence(ci, uid, rec["id"], direction=d, strength=s, text=D + text, ledger=ledger)
        B.resolve(ci, uid, rec["id"], outcome, ledger=ledger)
    # self-marked checks with how sure the person said they were (recorded as unassisted checks, as the page does)
    for name, answers in (("mathematics / linear algebra / eigenvalues", [(1, 0.9), (0, 0.9), (1, 0.8), (0, 0.7), (1, 0.99)]),
                          ("mathematics / probability / bayes rule", [(1, 0.8), (1, 0.9), (0, 0.6), (1, 0.7)]),
                          ("mathematics / linear algebra / determinants", [(1, 0.6), (1, 0.5), (1, 0.7)])):
        for ok, c in answers:
            B.record_selfcheck(ci, uid, D + name, bool(ok), c)


VAULT = {  # area: [(note, body with [[links]])]
    "Cities": [("Urban heat islands", "Cities run warmer than the land around them. See [[Street trees]] and [[Asphalt and albedo]]."),
               ("Street trees", "Shade cools by day; at night a dense canopy can hold heat in. Linked: [[Urban heat islands]], [[Night cooling]]."),
               ("Asphalt and albedo", "Dark surfaces absorb more sunlight. Measured 20 C above shaded grass. [[Urban heat islands]]"),
               ("Night cooling", "Open sky lets streets radiate heat after sunset; canopy blocks part of it. [[Street trees]] [[Wind corridors]]"),
               ("Wind corridors", "Streets aligned with prevailing wind cool faster. [[Night cooling]]"),
               ("2023 heatwave", "Nine days, nights above 24 C. The loggers caught it. [[Logger network]] [[Night cooling]]"),
               ("Logger network", "40 loggers on lamp posts, every 10 minutes, since 2021. [[Calibration]]")],
    "Methods": [("Calibration", "Loggers drift about 0.2 C a year; recalibrate against the airport station. [[Logger network]]"),
                ("Matched comparisons", "Match blocks on income and building height before comparing. [[Difference in differences]]"),
                ("Difference in differences", "Compare the change in treated blocks with the change in comparison blocks. [[Matched comparisons]]"),
                ("Multiple comparisons", "Testing many neighbourhoods raises false positives; correct for it. [[Matched comparisons]]"),
                ("Confounding by income", "Richer blocks have more canopy and other cooling. [[Matched comparisons]] [[Street trees]]")],
    "Learning": [("Eigenvalues", "λ with Av = λv. For symmetric matrices they are real. [[Spectral theorem]] [[PCA]]"),
                 ("Spectral theorem", "A real symmetric matrix is orthogonally diagonalizable. [[Eigenvalues]]"),
                 ("PCA", "Directions of greatest variance: eigenvectors of the covariance, or the SVD of centred data. [[SVD]] [[Eigenvalues]]"),
                 ("SVD", "A = UΣVᵀ for any matrix. Singular values are √eig(AᵀA). [[PCA]]"),
                 ("Bayes rule", "Posterior ∝ likelihood × prior. Base rates matter. [[Base rate neglect]]"),
                 ("Base rate neglect", "A 99% accurate test for a 1% condition is wrong half the time it says yes. [[Bayes rule]]"),
                 ("Spaced repetition", "Review just before forgetting; only unassisted recall counts. [[Retrieval practice]]"),
                 ("Retrieval practice", "Testing yourself beats rereading. [[Spaced repetition]]")],
    "Reading": [("Tree canopy and night temperature (paper)", "Found canopy cooled afternoons by 2 C but warmed some nights. [[Night cooling]] [[Street trees]]"),
                ("Albedo field study (paper)", "White roofs lowered roof temperature 15 C. [[Asphalt and albedo]]"),
                ("Linear Algebra Done Right", "Axler, determinant-free. Chapter 7 on the spectral theorem. [[Spectral theorem]]"),
                ("Thinking, Fast and Slow", "Base rates and substitution. [[Base rate neglect]]")],
    "Journal": [("Week 1", "Started the street-tree question. [[Urban heat islands]]"),
                ("Week 9", "Calibration problem found in three loggers. [[Calibration]]"),
                ("Week 22", "Heatwave data in. Nights look different from days. [[2023 heatwave]] [[Night cooling]]"),
                ("Week 31", "Matched comparison design settled. [[Matched comparisons]]"),
                ("Week 40", "Eigenvalues finally clicked through PCA. [[PCA]] [[Eigenvalues]]")],
}
COMMITS = ["Set up the logger data folder", "Add calibration notes", "Import 2021 logger readings", "Fix timezone handling",
           "Add airport reference station", "Recalibrate three drifting loggers", "Import 2022 readings", "Plot day vs night",
           "Add canopy measure from aerial survey", "Draft data sources note", "Match blocks on income", "Add building height",
           "Import heatwave readings", "First difference-in-differences estimate", "Split afternoons and nights",
           "Add wind direction", "Correct for multiple comparisons", "Write the heatwave case study", "Tidy figures",
           "Add uncertainty to estimates", "Draft the canopy measure note", "Review notes", "Prepare summary", "Update readme"]


def seed_vault(home: Path, ws, uid: str) -> Path:
    vault, now, rnd = home / "demo-vault", time.time(), random.Random(3)
    notes = [(area, name, body) for area, items in VAULT.items() for name, body in items]
    for k, (area, name, body) in enumerate(notes):
        f = vault / area / f"{name}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"---\ntags: [{area.lower()}]\n---\n[demo] {body}\n")
        age = (len(notes) - k) / len(notes) * 420 * 86400 + rnd.random() * 86400 * 6   # spread over ~14 months
        os.utime(f, (now - age, now - age))
    thirdeye.set_source(ws, uid, "vault", False, vault_path=str(vault))   # shown in MAYANK; never sent to a model
    return vault


def seed_git(root: Path) -> None:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(root), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "Demo", "GIT_AUTHOR_EMAIL": "demo@example.invalid",
           "GIT_COMMITTER_NAME": "Demo", "GIT_COMMITTER_EMAIL": "demo@example.invalid"}
    git = lambda *a, **kw: subprocess.run(["git", "-C", str(root), "-c", "commit.gpgsign=false", *a], env={**env, **kw},  # noqa: E731
                                          capture_output=True, text=True, check=True)
    git("init", "-q")
    now = time.time()
    for k, msg in enumerate(COMMITS):
        f = root / "log" / f"{k:02d}.md"
        f.parent.mkdir(exist_ok=True)
        f.write_text(f"[demo] {msg}\n")
        when = time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime(now - (len(COMMITS) - k) * 3 * 86400))
        git("add", "-A")
        git("commit", "-q", "-m", f"[demo] {msg}", GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)


DEBATE = {
    "claim": "Street trees cool a city more at night than by day",
    "turns": [
        ("for", "Night is when heat stress kills: the 2023 heatwave's danger was nights above 24 C [1]. Canopy blocks the "
                "sun all day, so stored heat in asphalt is lower by evening [2]. Lower stored heat means cooler nights.", 0.48),
        ("against", "The loggers say otherwise: two of the shadiest blocks were among the warmest at 3 am [3], and a dense "
                    "canopy traps longwave radiation that open sky would release [4]. Shade is a daytime effect.", 0.3),
        ("for", "Those two blocks are also low-wind and high-density [5]; matched on wind and height the night gap shrinks. "
                "Less stored heat by evening is still real.", 0.4),
        ("against", "Matching narrows the gap but the sign holds: nights stay warmer under heavy canopy. The day effect, "
                    "2 C in the paper [6], is the larger and better-measured one.", 0.28),
    ],
    "judge": ("The evidence favours AGAINST: canopy cools afternoons clearly, while at night the effect is small and can "
              "reverse under dense canopy. FOR's best point, less stored heat by evening, is plausible but unmeasured here. "
              "Settle it with matched blocks compared night by night, wind included.", 0.3),
}


def seed_debate(ci, uid: str) -> str:
    mem = [i.id for i in ci.memory.current(uid)][:12]
    rec = {"id": new_id("deb"), "ts": utcnow().isoformat(), "claim": D + DEBATE["claim"],
           "models": ["demo (no model call)", "demo (no model call)", "demo (no model call)"], "turns": [], "judge": None}
    for k, (side, text, p_) in enumerate(DEBATE["turns"]):
        rec["turns"].append({"side": side, "text": D + text + f"\nP(claim holds) = {p_}", "p": p_, "ts": utcnow().isoformat(),
                             "served_by": "demo (no model call)", "interaction": None, "sent": mem[k * 3:k * 3 + 3]})
    rec["judge"] = {"text": D + DEBATE["judge"][0], "p": DEBATE["judge"][1], "ts": utcnow().isoformat(),
                    "served_by": "demo (no model call)", "interaction": None}
    version, log = ci._state_json(uid, mayank.DEBATES_STATE, [])
    mayank._write_debates(ci, uid, version, log + [rec])
    ci.audit.append(uid, "debate.new", debate=rec["id"])
    return rec["id"]


def refuse(msg: str) -> None:
    sys.exit(f"mayank_demo: {msg}")


def open_home(home: Path, fresh: bool):
    home = home.expanduser().resolve()
    if home == (Path.home() / ".pcim").resolve():
        refuse("will not use ~/.pcim; give a throwaway folder")
    if fresh:
        if home.exists() and any(home.iterdir()) and not (home / MARKER).exists():
            refuse(f"{home} is not empty and was not made by this script")
        home.mkdir(parents=True, exist_ok=True)
        (home / MARKER).write_text("made by scripts/mayank_demo.py: demonstration data only\n")
    elif not (home / MARKER).exists():
        refuse(f"{home} was not made by this script; seed it first")
    ci = PersonalCI(home)
    return home, ci


def seed(home: Path, ci: PersonalCI) -> dict:
    out = ci.onboard("demo", "Demo", ("mock",))
    write_token(home, out["api_token"])
    uid = out["user_id"] if "user_id" in out else "demo"

    for kind, text, key, value in MEMORY:
        kw = {"key": key, "value": value} if key else {}
        ci.remember(uid, D + (f"{text}: {value}" if key else text), kind, **kw)
    for text in RESEARCH:                   # the street-tree study's notebook
        ci.remember(uid, D + text, "fact")
    # a contradiction: something ALTER inferred disagrees with what the person said, so neither wins
    ci.remember(uid, D + "View on night-time cooling: canopy can trap heat at night", "fact", key="night_cooling_view",
                value="canopy can trap heat at night", trust=Trust.INFERRED, confidence=0.7)
    # questions answered through ALTER's routing (the offline mock model): each records what it was sent
    for q in ("What do I know about eigenvalues?", "What have I decided about the street-tree study?",
              "Which of my skills are weakest?"):
        ci.ask_routed(uid, D + q)

    ws = Workspace(ci)
    ledger = ClaimLedger(ws)
    queue = TaskQueue(ws, Governor(ws), claims=ledger)
    goals = GoalStore(ci)
    root = home / "workspace"
    (root / "notes").mkdir(parents=True, exist_ok=True)
    (root / "check_notes.py").write_text("import pathlib, sys\nsys.exit(0 if any(pathlib.Path('notes').glob('*.md')) else 1)\n")

    research = ws.create_project(uid, D + "Street trees and heat", objective=D + "Find out whether tree canopy "
                                 "cools streets, by day and by night, with matched comparisons", providers=["mock"])
    learning = ws.create_project(uid, D + "Linear algebra, properly", objective=D + "Reach unassisted mastery of "
                                 "eigenvalues, SVD and PCA", providers=["mock"])
    ws.authorize_workspace(uid, research.id, str(root), run_argv=[sys.executable, "check_notes.py"], allow_write=True)
    for kind, text in [("decision", "Match blocks on income and building height before comparing"),
                       ("decision", "Treat afternoons and nights as separate questions"),
                       ("next_step", "Rebuild the canopy measure from the 2024 aerial survey"),
                       ("next_step", "Write up the 2023 heatwave as a case study")]:
        ws.add_note(uid, research.id, kind, D + text)
    for kind, text in [("decision", "Axler first, Strang for computation"),
                       ("next_step", "Prove that symmetric matrices have real eigenvalues, unassisted")]:
        ws.add_note(uid, learning.id, kind, D + text)

    tasks = []
    for objective, files in [
        ("Draft the canopy measure note", ["notes/canopy-measure.md", "notes/data-sources.md"]),
        ("Write the 2023 heatwave case study", ["notes/heatwave-2023.md"]),
    ]:
        g = goals.create(uid, research.id, D + objective)
        session = new_id("ses")
        g.payload["sessions"].append(session)
        g.payload["context"] = {"text": "", "cites": [D + "remembered: earlier goal in this project",
                                                      D + "vault: Cities / Heat islands.md",
                                                      D + "git: notes/ (3 files)"], "withheld": []}
        goals.save(g)
        for path in files:
            t = queue.propose(uid, research.id, "write_file", {"path": path, "content": f"# {path}\n\n[demo] draft\n",
                                                                "reason": D + f"write {path}"}, session_id=session)
            tasks.append(queue.approve(uid, t.id))
        t = queue.propose(uid, research.id, "run_tests", {"reason": D + "check the notes exist"}, session_id=session)
        tasks.append(queue.approve(uid, t.id))
    pending = queue.propose(uid, research.id, "write_file", {"path": "notes/next.md", "content": "# next\n",
                                                             "reason": D + "draft the next section (waiting for you)"})

    claims = [ledger.add(uid, research.id, D + "Blocks above 30% canopy were cooler on 2023 heatwave afternoons",
                         evidence_refs=[t.id for t in tasks[:2]], uncertainty="one episode; not a test")["id"],
              ledger.add(uid, research.id, D + "The notes folder holds a draft of every planned note",
                         evidence_refs=[tasks[2].id] if len(tasks) > 2 else [])["id"]]

    for name, (unassisted, assisted) in SKILLS.items():
        for ok in unassisted:
            ci.probe(uid, D + name, bool(ok), assisted=False, source="demo")
        for ok in assisted:
            ci.probe(uid, D + name, bool(ok), assisted=True, source="demo")

    version, log = challenge._log(ci, uid)
    recs = []
    for c in CHALLENGES:
        rid = new_id("ch")
        recs.append({"id": rid, "ts": utcnow().isoformat(), "interaction": None, "claim": D + c["claim"],
                     "parsed": True, "served_by": "demo (no model call)", "status": c["status"],
                     "resolved_at": utcnow().isoformat() if c["status"] != "open" else None, "note": None,
                     "challenge": {"claim": D + c["claim"],
                                   "assumptions": [{"text": D + a, "load_bearing": lb, "evidence_given": ev}
                                                   for a, lb, ev in c["assumptions"]],
                                   "counterexamples": [D + x for x in c["counter"]],
                                   "strongest_objection": D + c["objection"],
                                   "uncertainty": {"p_claim_holds": c["p"], "drivers": [],
                                                   "label": "the model's estimate, not a measurement"},
                                   "falsification": {"experiment": D + c["experiment"], "if_true": c["if_true"],
                                                     "if_false": c["if_false"], "cost": c["cost"]},
                                   "what_would_change_my_mind": c["change"], "verdict": "", "complete": True}})
    # a revision: the person brought evidence and the estimate moved
    recs += [_demo_challenge(c, a, x, p, outcome) for c, a, x, p, outcome, *_ in RESOLVED]
    recs.append(_demo_challenge(*POLICY, "open"))
    core = list(recs)
    web = [_demo_challenge(c, a, x, p, "open") for c, a, x, p, *_ in WEB]
    recs += web
    first = recs[0]
    rev = dict(first, id=new_id("ch"), revises=first["id"], status="open",
               evidence_offered=D + "Matched blocks planted in 2022 were cooler on 3 of 4 heatwave nights since")
    rev["challenge"] = dict(first["challenge"], uncertainty={"p_claim_holds": 0.46, "drivers": [
        "new out-of-sample evidence raises the estimate", "four episodes are still few"],
        "label": "the model's estimate, not a measurement"})
    recs.append(rev)
    challenge._write(ci, uid, version, log + recs)
    ci.audit.append(uid, "challenge.new", challenge=rev["id"], interaction="demo", parsed=True)

    pversion, plog = intent_compiler._log(ci, uid)
    steps = [("s1", "Collect the logger readings since 2021", [], "o1"),
             ("s2", "Measure canopy per block from the aerial survey", [], "o1"),
             ("s3", "Match blocks on income and building height", ["s1", "s2"], "o1"),
             ("s4", "Compare matched blocks before and after planting, day and night", ["s3"], "o2"),
             ("s5", "Write the result with its uncertainty", ["s4"], "o3")]
    plog.append({"id": new_id("plan"), "ts": utcnow().isoformat(), "text": D + "do street trees cool streets?",
                 "answers": {}, "parent": None, "interaction": None, "served_by": "demo (no model call)",
                 "reask_of": None, "project_id": research.id, "context_items": [], "execution_mode": "contract",
                 "status": "approved", "gate": None, "error": None, "steps_state": {}, "outcomes_state": {},
                 "spec": {"goal": D + "Test whether tree canopy cools streets, day and night",
                          "outcomes": [{"id": "o1", "text": D + "A matched set of blocks with canopy and temperature", "kind": "deliverable", "quote": "", "done_when": "dataset file exists"},
                                       {"id": "o2", "text": D + "A matched before-and-after comparison", "kind": "analysis",
                                        "quote": "", "done_when": "test reported with p-value"},
                                       {"id": "o3", "text": D + "A written result", "kind": "deliverable",
                                        "quote": "", "done_when": "note written"}],
                          "steps": [{"id": s, "action": D + a, "kind": "work", "depends_on": d, "serves": [o],
                                     "role": "fulfilling"} for s, a, d, o in steps]}})
    intent_compiler._write(ci, uid, pversion, plog)

    seed_vault(home, ws, uid)
    seed_git(root)
    debate = seed_debate(ci, uid)
    seed_beliefs(ci, uid, hyps=core, web=[r["id"] for r in web], debate=debate, claims=claims, test_run=tasks[2].id,
                 queue=queue, ledger=ledger)
    try:
        from pcim.run_service import RunService
        RunService(ci).start(uid, learning.id, D + "Prove the spectral theorem for real symmetric matrices", {"mock"},
                             work=[{"id": "w1", "role": "researcher", "objective": D + "Collect the standard proofs",
                                    "depends_on": [], "artifacts": [], "require_write": False},
                                   {"id": "w2", "role": "writer", "objective": D + "Write the proof in your words",
                                    "depends_on": ["w1"], "artifacts": ["proof.md"]},
                                   {"id": "w3", "role": "verifier", "objective": D + "Check every step",
                                    "depends_on": ["w2"], "artifacts": [], "require_write": False}])
    except Exception as e:  # runs need the integrated build; the rest of the demo stands without them
        print(f"(no demo run: {type(e).__name__}: {e})")
    return {"uid": uid, "research": research.id, "pending": pending.id, "root": str(root)}


class Busy:
    """One governed action at a time in a seeded home: a real task in the scratch folder (some left
    for you to approve), a new memory, or a new unassisted skill check. Each lands in the audit chain."""

    def __init__(self, home: Path, ci: PersonalCI, seed: int | None = None):
        self.ci = ci
        self.uid = ci.user_for_token((home / "token").read_text().strip())
        self.ws = Workspace(ci)
        ledger = ClaimLedger(self.ws)
        self.queue = TaskQueue(self.ws, Governor(self.ws), claims=ledger)
        # the demo project ALTER may write in (found by its workspace, not its name, so older seeds work too)
        self.project = next((p for p in self.ws.list_projects(self.uid)
                             if (self.ws.briefing(self.uid, p.id).get("workspace") or {}).get("can_write")), None)
        if self.project is None:
            refuse("no demo project with a writable workspace here; seed a fresh home")
        self.rnd, self.n = random.Random(seed), 0

    def step(self) -> str:
        ci, uid, queue, pid, rnd = self.ci, self.uid, self.queue, self.project.id, self.rnd
        self.n += 1
        n, roll = self.n, rnd.random()
        if roll < 0.5:
            path = f"notes/live-{n:03d}.md"
            t = queue.propose(uid, pid, "write_file", {"path": path, "content": f"# {n}\n[demo] live\n",
                                                       "reason": D + f"live draft {n}"})
            if rnd.random() < 0.6:
                queue.approve(uid, t.id)
                return f"wrote {path}"
            return f"{path}: waiting for your approval in MAYANK"
        if roll < 0.7:
            r = queue.approve(uid, queue.propose(uid, pid, "run_tests", {"reason": D + "check the notes"}).id)
            return f"tests: {r.status} {r.reason or ''}".rstrip()
        if roll < 0.78:
            name = rnd.choice(list(SKILLS))
            ok = rnd.random() < 0.6
            ci.probe(uid, D + name, ok, assisted=False, source="demo")
            return f"unassisted check: {name} {'right' if ok else 'wrong'}"
        if roll < 0.88:
            q = rnd.choice(["What do I know about heat islands?", "What should I study next?",
                            "What evidence do I have about canopy and night temperature?"])
            ci.ask_routed(uid, D + q)
            return f"asked: {q}"
        fact = rnd.choice(["Noted a new source on heat islands", "Linked eigenvalues to stability of dynamics",
                           "Found a counterexample worth testing", "Re-derived the normal equations"])
        ci.remember(uid, D + f"{fact} ({n})", "fact")
        return f"remembered: {fact}"


def live(home: Path, ci: PersonalCI, interval: float) -> None:
    busy = Busy(home, ci)
    print(f"live: one governed action every {interval:.0f}s (Ctrl-C stops)")
    while True:
        print("  " + busy.step())
        time.sleep(interval)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--home", required=True, type=Path, help="a throwaway PCIM_HOME (never ~/.pcim)")
    ap.add_argument("--live", action="store_true", help="after seeding (or on an already seeded home), keep going")
    ap.add_argument("--interval", type=float, default=4.0)
    a = ap.parse_args(argv)
    seeded = (a.home.expanduser() / "token").exists() and (a.home.expanduser() / MARKER).exists()
    home, ci = open_home(a.home, fresh=not seeded)
    if not seeded:
        info = seed(home, ci)
        print(f"seeded {home} with demonstration data (user {info['uid']}); token in {home / 'token'}")
        print(f"serve it:  PCIM_HOME={home} pcim serve   then open http://127.0.0.1:8765/mayank")
    if a.live:
        try:
            live(home, ci, a.interval)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
