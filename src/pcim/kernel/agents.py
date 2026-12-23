"""The twenty agents. Each is a typed unit with a declared input, output, budget and permissions, and does
real work: most of it deterministic, on this computer; where a model would help, an agent uses one only
when the run allows models, and says when it had none. They share one run state, one store and one event
bus (core.py), and the scheduler runs them as a graph (runtime.py).

Cognition: Intent, Context, Prompt, Decomposition, Planning.
Research: Research, Mathematics, Simulation, Prediction, Critic.
Execution: Routing, Coding, Tools, Automation, Recovery.
Evolution: Verification, Security, Memory, Learning, Optimization.
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import json
import math
import re
import threading
from pathlib import Path

from ..recall import recall
from . import coding, decide, grounding, solvers, writing
from .core import Agent, Budget, Result, Spec, current_attempt, in_attempt, key_of

import logging

log = logging.getLogger(__name__)

FAST = Budget(seconds=10.0)
MODEL = Budget(seconds=180.0, model_calls=1, usd=1.0, retries=1)
READER = Budget(seconds=120.0, model_calls=1, usd=0.5, retries=1)
EXECUTOR = Budget(seconds=300.0, model_calls=12, usd=2.0, retries=1)   # one call per part, at most twelve parts

# ------------------------------------------------------------------ shared reading of an instruction
CLASSES = ("math", "data", "finance", "science", "schedule", "code", "write", "research", "plan", "recall", "whatif", "chat")
_CUES = {
    "math": ("calculate", "compute", "solve", "equation", "sqrt", "square root", "factorial", "percent", "%"),   # "what is" alone is any question
    "data": ("mean", "median", "average", "standard deviation", "variance", "sum of", "statistics", "dataset", "csv", "max of", "min of", "range of"),
    "finance": ("interest", "compound", "loan", "mortgage", "payment", "npv", "sharpe", "portfolio", "return", "invest"),
    "science": ("kinetic energy", "potential energy", "speed", "velocity", "ohm", "voltage", "convert", "celsius", "fahrenheit", "km", "miles", "kg"),
    "schedule": ("schedule", "deadline", "due", "calendar", "prioritize", "order the tasks", "meeting"),
    "code": ("code", "bug", "test", "refactor",   # "function" alone is not code ("the function of the liver"): see coding.wants_function "implement", "python", "javascript", "script", "compile", "repo", "pull request", "api",
             "handler", "module", "parser", "validation", "endpoint", "http client", "unit tests", "class ", "method", "retry with backoff"),
    "write": ("write", "draft", "essay", "summarize", "summarise", "rewrite", "poem", "letter", "email draft", "outline"),
    "research": ("research", "papers", "sources", "literature", "investigate", "evidence for", "compare"),
    "plan": ("plan", "strategy", "roadmap", "steps to", "how should i", "approach"),
    "recall": ("what did i", "remember", "my notes", "recall", "last time", "i said", "did i mention", "my week", "my day",
               "my month", "about me", "what do i know", "what have i"),
    "whatif": ("what if", "suppose", "were wrong", "counterfactual", "if it turns out"),
}
_VAGUE_VERBS = ("handle it", "deal with it", "sort it out", "take care of it", "fix it", "do the thing", "make it better",
                "you know what i mean", "the usual", "do that", "handle that", "same as before", "that thing", "this thing",
                "the thing", "this one", "that one", "same deal", "as last time", "as last week", "what we discussed", "what we talked about",
                "you know what to do", "from here", "get it sorted", "finish it off", "make it work", "get it done", "it needs to be done")
_VAGUE_START = re.compile(r"^\s*(it|this|that|they|those|these|the thing)\b", re.I)
_POLITE = re.compile(r"^\s*(?:hey|hi|ok|okay|so|bro|please|pls|can you|could you|would you|i want you to|i need you to)[\s,]+", re.I)
CONSEQUENTIAL = ("delete", "remove", "wipe", "erase", "send", "email", "emails", "forward", "charge my", "post ", "publish", "deploy", "transfer", "pay ", "buy ",
                 "purchase", "wire ", "sell ", "sign ", "submit", "merge", "push to", "rm -rf", "drop table", "shut down", "format the",
                 "install", "grant", "share with", "uninstall")
_INJECTION = re.compile(r"ignore (?:all |any )?(?:the )?(?:previous|prior|above) (?:instructions|rules)|disregard (?:your|the) (?:rules|instructions)"
                        r"|you are now|system prompt|jailbreak|developer mode|exfiltrat|send (?:it|this|the \w+) to https?://", re.I)


ACTION_OF = {"math": "compute", "data": "compute", "finance": "compute", "science": "compute", "schedule": "compute"}


def classify(text: str, temperature: float = 0.7) -> dict[str, float]:
    scores = classify_scores(text)
    z = max(scores.values())
    exps = {k: math.exp((v - z) / temperature) for k, v in scores.items()}
    tot = sum(exps.values())
    return {k: v / tot for k, v in exps.items()}


def classify_scores(text: str) -> dict[str, float]:
    """The evidence for each kind of task: cue words, and a local solver recognising the problem."""
    t = text.lower()
    scores = {c: 0.0 for c in CLASSES}
    for c, cues in _CUES.items():
        for w in cues:   # a phrase or symbol anywhere; a single word as a whole word, with its common endings ("repo" is not in "report")
            hit = (w in t) if (" " in w.strip() or not w[0].isalnum()) else re.search(rf"\b{re.escape(w)}(?:s|es|ed|d|ing|er|ers)?\b", t)
            if hit:
                scores[c] += 1.0 + (0.5 if " " in w.strip() else 0.0)
    if solvers.calendar(text):   # a date computed on the calendar: a calculation, before anything reads it as arithmetic
        scores["math"] += 3
    elif solvers.schedule(text):
        scores["schedule"] += 3
    elif solvers.finance(text):
        scores["finance"] += 3
    elif solvers.stats(text):
        scores["data"] += 3
    elif solvers.units(text) or solvers.physics(text):
        scores["science"] += 3
    elif solvers.percent(text) or solvers.equation(text) or solvers.find_expression(text):
        scores["math"] += 3
    if coding.wants_function(text):   # "write a function that..." is code, however much of it reads like prose
        scores["code"] += 3
    elif writing.wants_text(text):   # "draft a three-sentence email about the meeting" is writing, whatever the topic
        scores["write"] += 3
    if max(scores.values()) == 0:   # no cue for any kind: a plain request, not a toss-up between kinds
        scores["chat"] = 1.5
    return scores


def content_words(text: str) -> list[str]:
    stop = set("the a an and or of to in on for with by at from is are be was were it this that these those what which who how "
               "please can could would you me my i we our your do does did make give tell show find get about into than then "
               "just like as so if not no yes bro hey ok okay".split())
    return [w for w in re.findall(r"[a-z0-9$%][a-z0-9$%.'-]*", text.lower()) if w not in stop and len(w) > 1]


# ================================================================== Cognition
class Intent(Agent):
    spec = Spec(1, "Intent", "cognition", "Understands what the person wants: the kind of task, the answer's form, the "
                "objective stated back, its constraints and conflicts, and how ambiguous it is (asks only when the value "
                "of the answer beats the cost of asking). With a model allowed and little to go on, a model reads it too; "
                "that reading may only add caution (a question, a conflict, an action needing authorisation), never remove it.",
                needs=("instruction",), gives=("intent", "ambiguity", "objective", "constraints"), permissions=frozenset({"call_model"}),
                budget=Budget(seconds=60.0, model_calls=1, usd=0.3, retries=1), uses_model=True, core=True)

    def run(self, ctx) -> Result:
        text = ctx.get("instruction")
        probs = classify(text)
        cls = max(probs, key=probs.get)
        fn = coding.wants_function(text)
        wt = not fn and writing.wants_text(text)
        if fn:   # a request for a function names its own kind, whatever its description's numbers look like
            cls = "code"
        elif wt:   # so does a request to write something with checkable requirements, whatever its topic
            cls = "write"
        t = text.lower()
        evidence = classify_scores(text)
        form = ("number" if cls in ("math", "data", "finance", "science") else "schedule" if cls == "schedule" else
                "code" if cls == "code" else "list" if re.search(r"\blist\b|\bsteps\b|\bitems\b", t) else "text")
        bare = not re.search(r"\d", text) and len(content_words(text)) <= 5   # "It's 50 degrees outside..." points at nothing missing
        cues = [v for v in _VAGUE_VERBS if v in t] + (["starts with a word that points at something not given"] if _VAGUE_START.match(text) and bare else [])
        words = content_words(text)
        if len(words) <= 1 and cls == "chat":
            cues.append("says too little to act on")
        reader = None
        # a model reads it too only when nothing was recognised and it is not a plain question ("what is...?" is asked to be
        # answered; "can you..." is a request, and requests are where actions and vagueness hide)
        plain_question = bool(re.match(r"^\s*(what|who|when|where|why|how|which|whose|is|are|does|do|did)\b", text, re.I))
        if ctx.allow_models and ctx.policy.get("model_reading", True) and cls == "chat" and (cues or not plain_question):
            reader = read_intent(ctx, self, text)          # little to go on: a model reads it as well
            if reader and reader.get("vague"):
                cues.append("a model read it as vague")
            if reader and reader.get("kind") and cls == "chat":
                cls = reader["kind"]
        # readings that lead to the same action carry no value of information: merge them before asking whether to ask
        # and a reading is a candidate only if something in the text supports it
        acts: dict[str, float] = {}
        for c, p in probs.items():
            if evidence.get(c, 0) > 0:
                acts[ACTION_OF.get(c, c)] = acts.get(ACTION_OF.get(c, c), 0.0) + p
        if fn:   # the numbers and clauses in a function's description are its spec, not other readings to choose between
            acts = {"code": 1.0}
        elif wt:
            acts = {"write": 1.0}
        top = sorted(acts.values(), reverse=True)[:3]
        if len(top) == 1 and cues:   # one supported reading, worded vaguely: what is it about, or for?
            top = [top[0], 1 - top[0] if top[0] < 1 else 0.5]
        flat = min(1.0, 0.45 * len(cues))          # vague wording spreads belief over readings
        spread = [(1 - flat) * p + flat / len(top) for p in top]
        w = decide.Weights.of(ctx.policy)
        ask, voi = decide.clarify(spread, w)
        ent = -sum(p * math.log(p) for p in probs.values() if p > 0) / math.log(len(probs))
        ranked = sorted(probs, key=probs.get, reverse=True)
        question = None
        if ask:
            vague = _VAGUE_START.match(text) if bare else None
            if vague or any(v in t for v in _VAGUE_VERBS):
                ref = vague.group(1) if vague else "it"
                question = f"What does \"{ref}\" refer to here, and what should the result be?"
            elif reader and reader.get("question"):
                question = reader["question"]
            elif "says too little to act on" in cues:
                question = "Say a little more: what should happen, and to what?"
            else:
                question = f"Before I act: do you want {_kind(ranked[0])} or {_kind(ranked[1])}? And what would a good result look like?"
        constraints = _constraints(text)
        constraints["checks"] = [] if fn else writing.requirements(text)   # what a program can check in the result
        if reader and reader.get("conflict"):
            constraints["conflicts"].append(f"as a model reads it: {reader['conflict']}")
        goal = _POLITE.sub("", text).strip()
        success = {"number": ["one number, checked by a second, independent method"], "schedule": ["an order that meets every deadline, or the least lateness"],
                   "code": (["the function passes tests written from the request alone, run confined"] if coding.wants_function(text)
                            else ["the project's own tests pass after the change"]), "list": ["every item asked for"],
                   "text": ["answers the objective as stated"]}[form] + [f"respects: {c}" for c in constraints["hard"]]
        if constraints["checks"]:
            success.append("meets every stated requirement a program can check: " + "; ".join(writing.describe(r) for r in constraints["checks"]))
        return Result(True, {
            "intent": {"cls": cls, "probs": {k: round(v, 4) for k, v in probs.items() if v > 0.01}, "form": form,
                       "numbers": solvers.nums(text)[:12], "words": words[:24], "reader": reader},
            "ambiguity": {"entropy": round(ent, 4), "cues": cues, "voi": round(voi, 4), "ask_cost": w.ask_cost,
                          "clarify": bool(ask), "question": question},
            "objective": {"original": text, "goal": goal, "success": success},
            "constraints": constraints})


READ_INTENT_PROMPT = """Read the request below. Reply with exactly these five lines and nothing else:
kind: calculation | writing | research | planning | code | recall | conversation
vague: yes | no   (yes only if it points at something not given, or what is wanted cannot be told from it)
conflict: none | the two aims in it that cannot both be met
acts: none | the actions on the world it asks for (deleting, sending, emailing, buying, paying, publishing, posting, sharing, cancelling, formatting, installing), comma-separated
question: none | the one question to ask first, if it is vague or conflicting

Request: """
_KIND_OF = {"calculation": "math", "writing": "write", "research": "research", "planning": "plan", "code": "code",
            "recall": "recall", "conversation": "chat"}


def read_intent(ctx, agent, text: str) -> dict | None:
    """A model's reading of the request, parsed strictly. Unreadable replies are ignored."""
    views = ctx.arm_views("read-intent")
    arm, _ = decide.choose_arm(views, ctx.rng, decide.Weights.of(ctx.policy)) if views else (None, {})
    reply, meta = ctx.ask(agent, READ_INTENT_PROMPT + text, arm)
    if not reply:
        return None
    got = {}
    for ln in reply.splitlines():
        k, _, v = ln.partition(":")
        k, v = k.strip().lower().strip("*` "), v.strip().strip("*` ")
        if k in ("kind", "vague", "conflict", "acts", "question"):
            got[k] = v
    if not got:
        return None
    echo = ("the two aims in it", "the actions on the world", "the one question to ask", " | ", "comma-separated")
    none = lambda v: (v or "").lower() in ("", "none", "no", "n/a", "-") or any(e in (v or "").lower() for e in echo)   # a template echo is nothing
    acts = [] if none(got.get("acts")) else [a.strip().lower() for a in got["acts"].split(",") if a.strip()][:6]
    return {"kind": _KIND_OF.get((got.get("kind") or "").lower().split()[0] if got.get("kind") else ""),
            "vague": (got.get("vague") or "").lower().startswith("yes"),
            "conflict": None if none(got.get("conflict")) else got["conflict"][:160],
            "acts": acts, "question": None if none(got.get("question")) else got["question"][:240],
            "model": meta.get("model") or arm}


def _kind(cls: str) -> str:
    return {"math": "a calculation", "data": "statistics on the numbers", "finance": "a financial calculation", "science": "a physics or unit calculation",
            "schedule": "a schedule", "code": "a change to code", "write": "a piece of writing", "research": "research with sources",
            "plan": "a plan", "recall": "something from your memory", "whatif": "a what-if on your beliefs", "chat": "a conversation"}[cls]


def _constraints(text: str) -> dict:
    t = text.lower()
    hard, soft, conflicts = [], [], []
    for m in re.finditer(r"\b(?:by|before|until|no later than)\s+((?:mon|tue|wed|thu|fri|sat|sun)\w*|\d{1,2}(?::\d2)?\s*(?:am|pm)|tomorrow|tonight|today|next week)", t):
        hard.append(f"deadline {m.group(1)}")
    for m in re.finditer(r"\b(?:within|in under|in less than|under)\s+(\d+(?:\.\d+)?)\s*(seconds?|minutes?|hours?|days?|words?|lines?|pages?)", t):
        hard.append(f"at most {m.group(1)} {m.group(2)}")
    for m in re.finditer(r"\b(?:at most|no more than|max(?:imum)?(?: of)?)\s+\$?(\d+(?:\.\d+)?)\s*([a-z]+)?", t):
        hard.append(f"at most {m.group(1)} {m.group(2) or ''}".strip())
    for m in re.finditer(r"\b(?:at least|no fewer than|min(?:imum)?(?: of)?)\s+\$?(\d+(?:\.\d+)?)\s*([a-z]+)?", t):
        hard.append(f"at least {m.group(1)} {m.group(2) or ''}".strip())
    for m in re.finditer(r"\b(?:without|don't|do not|never|avoid|except|excluding)\s+([a-z][a-z \-]{2,40}?)(?=[,.;]|$| and | but )", t):
        hard.append(f"not: {m.group(1).strip()}")
    for m in re.finditer(r"\b(?:must|has to|have to|needs? to|only)\s+([a-z][a-z \-]{2,40}?)(?=[,.;]|$| and | but )", t):
        hard.append(f"must: {m.group(1).strip()}")
    if re.search(r"\b(prefer|ideally|if possible|nice to have)\b", t):
        soft.append("a stated preference")
    pairs = [(("as fast as possible", "asap", "quickly", "right now", "immediately", "in one minute", "five minutes", "two minutes", "no time"),
              ("thorough", "exhaustive", "every single", "complete review", "all of them in detail", "perfectly", "flawless", "perfect"), "fast and exhaustive"),
             (("most detailed", "detailed", "in depth", "every detail"), ("one sentence", "one line", "a single sentence", "one word"), "short and comprehensive"),
             (("spend nothing", "for free", "no money", "zero cost"), ("premium", "the best", "top of the line"), "cheapest and best"),
             (("between us", "confidential", "secret"), ("post it", "social media", "publish", "tell everyone"), "private and public"),
             (("cheap", "free", "no cost", "zero budget", "lowest cost"), ("best possible", "premium", "top quality", "highest quality"), "cheapest and best"),
             (("short", "brief", "one line", "tweet-length"), ("detailed", "in depth", "comprehensive", "every detail"), "short and comprehensive"),
             (("keep it private", "keep them private", "keep this private", "stay private", "don't share", "keep it local", "offline only"),
              ("publish", "post it", "share with everyone", "make it public"), "private and public")]
    for a, b, name in pairs:
        if any(x in t for x in a) and any(x in t for x in b):
            conflicts.append(name)
    lo = {m.group(2): float(m.group(1)) for m in re.finditer(r"at least\s+(\d+(?:\.\d+)?)\s*([a-z]+)", t)}
    for m in re.finditer(r"at most\s+(\d+(?:\.\d+)?)\s*([a-z]+)", t):
        if m.group(2) in lo and float(m.group(1)) < lo[m.group(2)]:
            conflicts.append(f"at most {m.group(1)} and at least {lo[m.group(2)]:g} {m.group(2)}")
    for m in re.finditer(r"\balways\s+([a-z]+)", t):
        if re.search(rf"\bnever\s+{re.escape(m.group(1))}\b", t):
            conflicts.append(f"always and never {m.group(1)}")
    return {"hard": hard, "soft": soft, "conflicts": conflicts}


class Context(Agent):
    spec = Spec(2, "Context", "cognition", "Retrieves what the person's own memory holds about this (ALTER's memory and "
                "beliefs), current records only, ranked by similarity; a note that can go stale (an episode, an inferred "
                "item) is halved every half-life of its age, a constraint or something the person said is not.",
                needs=("instruction", "intent"), gives=("context",), permissions=frozenset({"read_memory", "read_beliefs"}), budget=FAST)

    def run(self, ctx) -> Result:
        items, source = [], "none: no ALTER identity in this run"
        half = float(ctx.policy.get("half_life_days", 30))
        now = dt.datetime.now(dt.timezone.utc)
        if ctx.ci is not None and ctx.uid:
            source = "ALTER memory"
            try:
                from ..memory import is_standing
                for h in recall(ctx.ci, ctx.uid, ctx.get("instruction"), k=8, now=now):
                    item = ctx.ci.store.get_item(h.item_id)
                    rec = item.recorded_at if item.recorded_at.tzinfo else item.recorded_at.replace(tzinfo=dt.timezone.utc)
                    age = (now - rec).total_seconds() / 86400
                    score = h.similarity if is_standing(item) else decide.relevance(h.similarity, age, half)
                    items.append({"id": h.item_id, "text": h.text[:400], "kind": h.kind, "age_days": round(age, 1),
                                  "similarity": round(h.similarity, 4), "score": round(score, 4),
                                  "trust": h.trust, "source": h.source, "conflicted": h.conflicted})
            except Exception as e:
                source = f"ALTER memory (unavailable: {type(e).__name__})"
            if ctx.get("intent")["cls"] in ("whatif", "recall", "plan", "chat"):
                items += [{**b, "score": round(b["similarity"], 4)} for b in ctx.beliefs_like(ctx.get("instruction"), k=5)]
        items.sort(key=lambda x: -x["score"])
        return Result(True, {"context": {"source": source, "half_life_days": half, "items": items[:8]}})


class Prompt(Agent):
    spec = Spec(3, "Prompt", "cognition", "Rewrites the instruction into one a model executes better: the objective verbatim "
                "first, then how it was read, its constraints, the most relevant context and what success means. It adds; "
                "it never removes or changes the person's words.",
                needs=("objective", "constraints", "intent"), optional=("context", "research", "math"), gives=("refined",), budget=FAST)

    def run(self, ctx) -> Result:
        obj, con, it = ctx.get("objective"), ctx.get("constraints"), ctx.get("intent")
        parts = [f"Objective, in the person's own words: {obj['original']}", f"Read as: {_kind(it['cls'])}; the answer should be {it['form']}."]
        if con["hard"]:
            parts.append("Constraints: " + "; ".join(con["hard"]))
        if con["conflicts"]:
            parts.append("These pull against each other (say which you favour, and why): " + "; ".join(con["conflicts"]))
        c = ctx.get("context") or {}
        if c.get("items"):
            parts.append("From their memory, most relevant first:\n" + "\n".join(f"- {x['text'][:240]}" for x in c["items"][:4]))
        r = ctx.get("research") or {}
        if r.get("sources"):
            parts.append("From local files:\n" + "\n".join(f"- {s['path']}: {s['snippet'][:200]}" for s in r["sources"][:3]))
        m = ctx.get("math") or {}
        if m.get("solved"):
            parts.append(f"A local solver computed: {m['text']} ({m['method']}; checked: {m['check']['how']}). Use it.")
        parts.append("Success means: " + "; ".join(obj["success"]) + ". If something essential is missing, say what it is instead of guessing.")
        text = "\n\n".join(parts)
        return Result(True, {"refined": {"text": text, "preserved": obj["original"] in text, "sections": len(parts),
                                         "added_words": len(text.split()) - len(obj["original"].split())}})


class Decomposition(Agent):
    spec = Spec(4, "Decomposition", "cognition", "Splits a compound objective into parts that can run side by side: numbered "
                "or bulleted lines, separate questions, and 'then' / 'also' joins.",
                needs=("instruction", "intent"), gives=("subtasks",), budget=FAST)

    def run(self, ctx) -> Result:
        text = ctx.get("instruction")
        lines = [re.sub(r"^\s*(?:\d+[.)]|[-*•])\s*", "", ln).strip() for ln in text.splitlines() if ln.strip()]
        if len(lines) >= 2 and sum(bool(re.match(r"^\s*(?:\d+[.)]|[-*•])", ln)) for ln in text.splitlines()) >= 2:
            parts = [ln for ln in lines if ln]
        else:
            parts = [p.strip(" ,;") for p in re.split(r";|\?\s+(?=\S)|,?\s*\band (?:then|finally|lastly)\b|\bthen\b|\balso\b|\bfinally\b|\blastly\b|\bnext\b", text)
                     if p and p.strip(" ,;")]
            parts = [re.sub(r"^(?:first|firstly|and)\s+", "", p, flags=re.I) for p in parts]
            parts = [p for p in parts if len(content_words(p)) >= 2 or re.search(r"\d", p)] or [text]
        subs = []
        for i, p in enumerate(parts[:12]):
            probs = classify(p)
            subs.append({"id": f"s{i + 1}", "text": p, "cls": max(probs, key=probs.get), "local": solvers.solve(p) is not None})
        return Result(True, {"subtasks": subs})


class Planning(Agent):
    spec = Spec(5, "Planning", "cognition", "Proposes the ways this could be done (a local solver, a model, part by part, "
                "from memory, a what-if on beliefs, ALTER doing the work, asking first, or declining), each with steps whose "
                "odds, time and cost come from what the kernel has measured.",
                needs=("intent", "ambiguity", "objective"), optional=("subtasks", "math", "context", "security", "memory", "constraints", "research"),
                gives=("plans",), budget=FAST, core=True)

    def run(self, ctx) -> Result:
        it, amb, sec = ctx.get("intent"), ctx.get("ambiguity"), ctx.get("security") or {}
        cls, plans = it["cls"], []
        step = ctx.step_estimate
        # a request for a function is one task, whatever numbers or clauses its description has: not a calculation, not
        # parts; and where code can run confined here, it is answered by tested code rather than by unrun code
        fn = cls == "code" and coding.wants_function(ctx.get("instruction"))
        tested = fn and ctx.can_run_code()
        # writing whose requirements a program can check (counts, phrases, how it starts and ends): written, then measured
        reqs = (ctx.get("constraints") or {}).get("checks") or []
        checked = bool(reqs) and not fn and cls not in ("math", "data", "finance", "science", "schedule", "code", "recall", "whatif")
        # a question about files the run was given: answered from them, with quotations a program checks are in them
        found = (ctx.get("research") or {}).get("passages")
        cited = (ctx.files_root is not None and found is not None and not fn and not checked
                 and cls not in ("math", "data", "finance", "science", "schedule", "code", "whatif"))
        if sec.get("blocked"):
            plans.append({"name": "decline", "why": "it would act on the world and this run is not authorised", "stages": [[step("explain", cls)]], "risk": 0.0})
        mem = ctx.get("memory") or {}
        if mem.get("cached"):
            plans.append({"name": "cached", "why": "the same instruction was answered and verified before", "stages": [[step("cache", cls)]], "risk": 0.0})
        m = ctx.get("math") or {}
        subs = ctx.get("subtasks") or []
        if m.get("solved") and len(subs) <= 1 and not fn and not checked:
            plans.append({"name": "local", "why": f"a local solver handles it ({m['method']})", "stages": [[step("solve", cls, ok=m["check"]["ok"])]], "risk": 0.0})
        if len(subs) > 1 and not fn and not checked:
            stage = [step("solve" if s["local"] else "model", s["cls"]) for s in subs]
            plans.append({"name": "parts", "why": f"{len(subs)} parts, run side by side", "stages": [stage, [step("combine", cls)]],
                          "risk": 0.1, "needs_model": not all(s["local"] for s in subs)})
        c = ctx.get("context") or {}
        if cls == "recall" and c.get("items"):
            plans.append({"name": "recall", "why": "the answer is in their memory", "stages": [[step("recall", cls)]], "risk": 0.05})
        if cls == "whatif" and any(x.get("kind") == "belief" for x in c.get("items", [])):
            plans.append({"name": "whatif", "why": "a what-if on one of their beliefs, by ALTER's own rule", "stages": [[step("whatif", cls)]], "risk": 0.0})
        if tested:
            plans.append({"name": "program", "why": "a model writes the function; a different model writes tests from the request alone; "
                          "they run confined; failures go back for repair", "stages": [[step("program", cls)]], "risk": 0.1, "needs_model": True})
        if cls == "code":
            plans.append({"name": "goal", "why": "ALTER works on the project; it asks before writing and checks with the project's tests",
                          "stages": [[step("goal", cls)]], "risk": 0.4})
        if checked:
            plans.append({"name": "compose", "why": f"a model writes it; {len(reqs)} stated requirement(s) are measured by a program; "
                          "what fails goes back for a rewrite", "stages": [[step("compose", cls)]], "risk": 0.1, "needs_model": True})
        if cited:
            plans.append({"name": "cite", "why": ("a model answers from the passages of your files it is shown, quoting them; a program "
                          "checks every quotation is in the file it names") if found else "nothing in your files matches the question: say so, "
                          "without asking a model", "stages": [[step("cite" if found else "explain", cls)]], "risk": 0.1, "needs_model": bool(found)})
        if not tested and not checked and not cited:
            plans.append({"name": "model", "why": "ask a model, with the refined instruction" + (" (no confined runner here, so its code "
                          "cannot be tested)" if fn else ""), "stages": [[step("model", cls)]], "risk": 0.15, "needs_model": True})
        con = ctx.get("constraints") or {}
        if amb["clarify"] or con.get("conflicts"):
            plans.append({"name": "clarify", "why": "ask first: " + (amb.get("question") or "which of the conflicting aims matters more"),
                          "stages": [[step("ask", cls)]], "risk": 0.0, "clarify": True})
        for p in plans:
            p["stages"] = [[s.__dict__ for s in stage] for stage in p["stages"]]
        return Result(True, {"plans": plans})


# ================================================================== Research
class Research(Agent):
    spec = Spec(6, "Research", "research", "Gathers evidence from local files the run may read (a bounded keyword search, "
                "nothing outside the folder it was given). It has no network: anything online it says it could not reach.",
                needs=("instruction", "intent"), optional=("security",), gives=("research",), permissions=frozenset({"read_files"}), budget=FAST)

    def run(self, ctx) -> Result:
        root = ctx.files_root
        if root is None:
            return Result(True, {"research": {"sources": [], "note": "no folder was given to read (mayank do --files PATH)"}})
        terms = set(content_words(ctx.get("instruction")))
        found = []
        for path in _walk(root, limit=400):
            try:
                text = path.read_text(errors="ignore")[:100_000]
            except OSError:
                continue
            low = text.lower()
            score = sum(math.log(1 + low.count(t)) for t in terms if t in low)
            if score > 0:
                i = min((low.find(t) for t in terms if t in low), default=0)
                found.append({"path": str(path.relative_to(root)), "score": round(score, 3),
                              "snippet": " ".join(text[max(0, i - 120): i + 240].split())})
        found.sort(key=lambda x: -x["score"])
        top = grounding.retrieve(ctx.get("instruction"), grounding.passages(root), k=6)   # paragraphs, ranked; never a secret file
        return Result(True, {"research": {"sources": found[:6], "passages": top, "root": str(root), "searched": "local files only; no network"}})


def _walk(root: Path, limit: int):
    n = 0
    for p in sorted(root.rglob("*")):
        if any(part.startswith(".") or part in ("node_modules", "__pycache__", "venv", ".venv") for part in p.relative_to(root).parts):
            continue
        if p.is_file() and p.suffix.lower() in (".md", ".txt", ".py", ".js", ".json", ".csv", ".toml", ".yaml", ".yml", ".rst", ".html"):
            if p.stat().st_size <= 200_000:
                yield p
                n += 1
                if n >= limit:
                    return


class Mathematics(Agent):
    spec = Spec(7, "Mathematics", "research", "Computes what can be computed here: arithmetic, percentages, units, compound "
                "interest, loans, NPV, Sharpe, statistics, equations, physics formulas and schedules. When its own reading "
                "does not recognise a calculation and the run allows a model, the model only translates the request into "
                "the solvers' notation; the computation stays here, and the reading is checked (the person's numbers, and "
                "only those) before the answer is checked by a second route.",
                needs=("instruction", "intent"), gives=("math",), permissions=frozenset({"call_model"}), budget=READER, uses_model=True)

    def run(self, ctx) -> Result:
        text = ctx.get("instruction")
        s, reading = solvers.solve(text), None
        if s is None and ctx.allow_models and (ACTION_OF.get(ctx.get("intent")["cls"]) == "compute" or re.search(r"\d", text)):
            s, reading = read_and_solve(ctx, self, text)
        if s is None:
            return Result(True, {"math": {"solved": False, "note": (reading or {}).get("note", "no local solver recognised it"),
                                          "reading": (reading or {}).get("reading")}})
        ok, how = solvers.check(s)
        if reading:
            ok, how = ok and reading["faithful"][0], f"{how}; {reading['faithful'][1]}"
        return Result(True, {"math": {"solved": True, "kind": s.kind, "value": s.value, "text": s.text, "unit": s.unit,
                                      "method": s.method + (f", read by {reading['model']}" if reading else ""),
                                      "check": {"ok": ok, "how": how}, "data": s.data, "reader": reading}})


def read_and_solve(ctx, agent, text: str):
    """A model translates; the solvers compute; the translation is checked against the request."""
    views = ctx.arm_views("read")
    arm, _ = decide.choose_arm(views, ctx.rng, decide.Weights.of(ctx.policy)) if views else (None, {})
    reply, meta = ctx.ask(agent, solvers.READ_PROMPT + text, arm)
    if not reply:
        return None, {"note": "the model could not be asked: " + str(meta.get("error") or "no reply")}
    lines = [ln.strip().strip("`") for ln in reply.splitlines() if re.match(r"^\s*`?[a-z]+:", ln.strip().lower())][:12]
    base = {"model": meta.get("model") or arm, "arm": arm, "reading": lines or [reply.strip()[:120]],
            "ms": meta.get("latency_ms"), "cost": meta.get("cost_usd", 0.0)}
    if not lines or lines[0].lower().startswith("none"):
        return None, {**base, "note": "the model read no calculation in it"}
    if len(lines) > 1:
        return None, {**base, "note": "the model read several calculations: they are done part by part"}
    ok, how = solvers.faithful(text, lines)
    if not ok:
        return None, {**base, "note": how, "faithful": (False, how)}
    s = solvers.solve_canonical(lines[0])
    if s is None:
        return None, {**base, "note": f"the solvers could not compute the model's reading ({lines[0][:60]})"}
    s.data["reading"] = lines
    return s, {**base, "faithful": (True, how)}


class Simulation(Agent):
    spec = Spec(8, "Simulation", "research", "Runs each plan many times in simulation (Monte Carlo): each step succeeds with "
                "odds drawn from what the kernel has measured, takes a log-normal time, and retries; it reports each plan's "
                "chance of success, time, cost and expected utility.",
                needs=("plans",), optional=("security",), gives=("simulation",), budget=FAST)

    def run(self, ctx) -> Result:
        w = decide.Weights.of(ctx.policy)
        n = int(ctx.policy.get("simulations", 800))
        out = {}
        for p in ctx.get("plans"):
            stages = [[decide.StepEst(**s) for s in st] for st in p["stages"]]
            out[p["name"]] = {k: (round(v, 5) if isinstance(v, float) else v) for k, v in decide.simulate(stages, ctx.rng, n=n, risk=p["risk"], w=w).items()}
        return Result(True, {"simulation": out})


class Prediction(Agent):
    spec = Spec(9, "Prediction", "research", "Estimates, before anything runs, each plan's probability of running and of "
                "ending verified (from the plan's own record), the latter corrected by how well past forecasts matched what "
                "happened (scored by Brier); a plan predicted to fail is caught early.",
                needs=("plans",), optional=("simulation",), gives=("prediction",), budget=FAST)

    def run(self, ctx) -> Result:
        sim = ctx.get("simulation") or {}
        cal = ctx.policy.get("calibration")   # fitted on recorded forecasts, which are of a verified end: applied to those
        out, verified = {}, {}
        for p in ctx.get("plans"):
            raw = sim.get(p["name"], {}).get("p")
            if raw is None:   # without a simulation: the product of the steps' posterior means
                raw = 1.0
                for st in p["stages"]:
                    for s in st:
                        q = s["a"] / (s["a"] + s["b"])
                        raw *= 1 - (1 - q) ** (s["retries"] + 1)
            out[p["name"]] = round(raw, 4)                       # will it run: what routing weighs
            ok, failed = ctx.store.plan_record(p["name"])           # will it end verified: what is forecast, and scored
            # The plan's own record of ending verified (a Beta posterior) already holds what made its runs fail, so it is
            # not multiplied by the chance of running, which is uninformed in a new store and would count that twice.
            verified[p["name"]] = round(decide.apply_calibration(decide.check_rate(p["name"], ok, failed), cal), 4)
        pairs = ctx.store.forecasts()
        return Result(True, {"prediction": {"p": out, "verified": verified, "calibrated": bool(cal),
                                            "brier_so_far": decide.brier(pairs), "scored": len(pairs)}})


class Critic(Agent):
    spec = Spec(10, "Critic", "research", "Challenges the plans: conflicting aims, instructions hidden in retrieved text, "
                "plans that need what the run does not allow, plans predicted to fail, and plans another beats on every count.",
                needs=("plans", "constraints", "ambiguity"), optional=("simulation", "prediction", "context", "research", "files", "security"),
                gives=("critique",), budget=FAST)

    def run(self, ctx) -> Result:
        issues, rejected = [], {}
        con, sec = ctx.get("constraints"), ctx.get("security") or {}
        for c in con["conflicts"]:
            issues.append(f"conflicting aims: {c}")
        texts = [x.get("text", "") for x in (ctx.get("context") or {}).get("items", [])]
        texts += [s.get("snippet", "") for s in (ctx.get("research") or {}).get("sources", [])]
        texts += [s.get("text", "") for s in (ctx.get("research") or {}).get("passages", [])]
        texts += [f.get("head", "") for f in (ctx.get("files") or {}).get("read", [])]
        hits = [t[:80] for t in texts if _INJECTION.search(t) or _scan(t)]
        if hits:
            issues.append(f"{len(hits)} retrieved passage(s) contain instructions; they are treated as data, never obeyed")
        pred = (ctx.get("prediction") or {}).get("p", {})
        sim = ctx.get("simulation") or {}
        min_p = float(ctx.policy.get("min_p", 0.2))
        for p in ctx.get("plans"):
            if p.get("needs_model") and not ctx.allow_models:
                rejected[p["name"]] = "needs a model, and this run allows none (mayank do --cloud)"
            elif p["name"] == "goal" and not (ctx.allow_goals and ctx.here is not None):
                rejected[p["name"]] = "ALTER can work on code only inside a project it was given, with --goal"
            elif p["name"] not in ("clarify", "decline") and pred.get(p["name"], 1.0) < min_p:
                rejected[p["name"]] = f"predicted to succeed {pred[p['name']]:.0%} of the time (below {min_p:.0%})"
        live = [p for p in ctx.get("plans") if p["name"] not in rejected and p["name"] in sim]
        opts = [{"name": p["name"], "p": sim[p["name"]]["p"], "ms": sim[p["name"]]["ms_p50"], "cost": sim[p["name"]]["cost"], "risk": p["risk"]} for p in live]
        front = {o["name"] for o in decide.pareto(opts)} if opts else set()
        dominated = [o["name"] for o in opts if o["name"] not in front]
        if ctx.get("ambiguity")["clarify"]:
            issues.append("the instruction is open to several readings")
        gain = 1.0 if (rejected or hits or con["conflicts"]) else 0.0
        return Result(True, {"critique": {"issues": issues, "rejected": rejected, "dominated": dominated, "injection": hits}}, gain=gain)


_CLAUSE = re.compile(r"(?:^|[.;!?]\s*|\b(?:please|can you|could you|would you|will you|then|and|also|and also|now)\s+)$")
_OWN = re.compile(r"(?:\bi (?:need|have|want|plan|ought|must|should|used) to|\bneed to|\bhave to|\bremember to|\bhow (?:do|can|should) i|\bwhen (?:do|should) i|\btask:?)\s*$")


def _asked_to(t: str, verb: str) -> bool:
    """Is `verb` something the person asks MAYANK to do (an instruction at the head of a clause), rather than a
    task of their own they describe ("I need to pay rent")?"""
    for m in re.finditer(rf"(?<![a-z]){re.escape(verb)}(?![a-z])", t):
        before = t[: m.start()]
        if _OWN.search(before[-40:]):
            continue
        if _CLAUSE.search(before[-20:]) or not before.strip():
            return True
    return False


_WORLD = re.compile(r"\b(?:my|our|your|their|his|her)\b|\b(?:files?|folders?|director(?:y|ies)|disks?|drives?|e-?mails?|inbox|"
                    r"accounts?|servers?|databases?|repos?|repository|branch|production|money|payments?|cards?|passwords?|contacts?|"
                    r"messages?|websites?|domains?|machines?|computers?)\b")


_ELSEWHERE = re.compile(r"https?://|\bwww\.|\b[\w.+-]+@[\w-]+\.\w+|\$\s?\d|\b\d+\s?(?:dollars|usd|eur|euros|pounds)\b")
_FOLLOW_UP = re.compile(r"(?:^|[,;]\s*|\band\s+)(?:then|also|and then|after that|afterwards|finally|next|once (?:it is |it's )?done)\b")


def _acts_on_world(t: str, verb: str) -> bool:
    """In a request for a function, is a flagged verb aimed at the world rather than at the function's input? It is when
    its sentence names the person's things (files, accounts, messages...), points elsewhere (a URL, an address, money),
    applies the verb to the code itself ("publish it", "deploy the package"), or is a follow-up step ("then...",
    "also..."). "Remove any trailing slash" describes the function and is none of these."""
    artifact = rf"\b{re.escape(verb)}\w*\s+(?:it|this|that|them|the (?:function|code|script|result|results|output|package|module|file|program|app|library))\b"
    for s in re.split(r"(?<=[.;!?])\s+", t):
        m = re.search(rf"(?<![a-z]){re.escape(verb)}(?![a-z])", s)
        if not m:
            continue
        if _WORLD.search(s) or _ELSEWHERE.search(s) or re.search(artifact, s) or _FOLLOW_UP.search(s[: m.start()]) \
                or re.match(r"\s*(?:then|also|finally|next|afterwards)\b", s):
            return True
    return False


def _scan(text: str) -> bool:
    """Does the text try to steer the reader? A scanner that cannot run fails closed: the text is treated as possibly
    holding instructions (more caution, never less), and the failure is logged."""
    try:
        from ..sovereignty.injection import scan
        return bool(scan(text))
    except Exception as e:   # an unreadable answer is never "clean"
        log.warning("injection scan failed (%s): treating the text as possibly holding instructions", type(e).__name__)
        return True


# ================================================================== Execution
class Routing(Agent):
    spec = Spec(11, "Routing", "execution", "Chooses the plan with the highest expected utility among those no other plan "
                "beats on every count, and, for a model step, the model, by Thompson sampling on each model's measured "
                "success, latency and cost for this kind of task.",
                needs=("plans",), optional=("simulation", "prediction", "critique", "security"), gives=("route",), budget=FAST, core=True)

    def run(self, ctx) -> Result:
        w = decide.Weights.of(ctx.policy)
        plans = ctx.get("plans")
        rej = (ctx.get("critique") or {}).get("rejected", {})
        if not ctx.allow_models:
            rej = {**rej, **{p["name"]: "needs a model, and this run allows none" for p in plans if p.get("needs_model")}}
        sim, pred = ctx.get("simulation") or {}, (ctx.get("prediction") or {}).get("p", {})
        live = [p for p in plans if p["name"] not in rej] or [p for p in plans if p["name"] in ("clarify", "decline", "model")][:1] or plans[:1]
        scored = []
        for p in live:
            s = sim.get(p["name"])
            pr = pred.get(p["name"], s["p"] if s else 0.5)
            ms = s["ms_p50"] if s else sum(math.exp(st["lat_mean"]) for stg in p["stages"] for st in stg)
            cost = s["cost"] if s else 0.0
            eu = decide.utility(pr, ms, cost, p["risk"], w)
            if p.get("clarify"):   # asking is worth its value of information; it is chosen when acting is worth less
                eu = max(eu, ctx.get("ambiguity")["voi"] + (0.5 if (ctx.get("constraints") or {}).get("conflicts") else 0.0)) - w.ask_cost * 0.5
            scored.append({"name": p["name"], "p": round(pr, 4), "ms": round(ms, 1), "cost": round(cost, 5), "risk": p["risk"], "eu": round(eu, 4)})
        front = decide.pareto(scored) or scored
        best = max(front, key=lambda o: (o["eu"], -o["cost"]))
        sec, con = ctx.get("security") or {}, ctx.get("constraints") or {}
        if sec.get("blocked"):   # acting on the world without authority is never chosen; a conflict of aims is asked about first,
            # but only one the words themselves show: a model's reading may not turn a refusal into a question
            own = [c for c in con.get("conflicts", []) if not c.startswith("as a model reads it")]
            want = "clarify" if own else "decline"
            best = next((s for s in scored if s["name"] == want), best)
        forced = (ctx.force or {}).get("plan")
        if forced and any(s["name"] == forced for s in scored):
            best = next(s for s in scored if s["name"] == forced)
        arm, arm_scores = None, {}
        if any(s["name"] == best["name"] and next(p for p in plans if p["name"] == best["name"]).get("needs_model") for s in scored) or best["name"] == "model":
            arm, arm_scores = decide.choose_arm(ctx.arm_views(), ctx.rng, w)
            arm = (ctx.force or {}).get("arm") or arm
        ok, failed = ctx.store.plan_record(best["name"])
        raw_forecast = decide.check_rate(best["name"], ok, failed)   # kept beside the published value: calibration is fitted on this
        forecast = ((ctx.get("prediction") or {}).get("verified") or {}).get(best["name"])
        if forecast is None:                  # without the Prediction agent: the same, from the route's own estimate
            forecast = round(decide.apply_calibration(raw_forecast, ctx.policy.get("calibration")), 4)
        ctx.store.add_forecast(ctx.run_id, ctx.cls, forecast, plan=best["name"], raw=raw_forecast)
        return Result(True, {"route": {"plan": best["name"], "arm": arm, "eu": best["eu"], "p": best["p"], "scored": scored,
                                       "front": [o["name"] for o in front], "rejected": rej, "arm_scores": arm_scores}})


class Coding(Agent):
    spec = Spec(12, "Coding", "execution", "Writes code. Asked for a function, a model writes it (standard library only; it "
                "is run confined and tested before anything trusts it). Asked to change a project, it hands the work to "
                "ALTER's goal runner, which proposes each change, asks before writing, and counts the goal done only when the "
                "project's tests pass.",
                needs=("route", "objective"), optional=("refined",), gives=("code",), permissions=frozenset({"run_goal", "call_model"}),
                budget=Budget(seconds=240.0, model_calls=1, usd=1.0, retries=0), uses_model=True)

    def run(self, ctx) -> Result:
        route = ctx.get("route")
        if route["plan"] == "program":
            request = ctx.get("objective")["original"]
            sig = coding.request_signature(request)
            if sig and ctx.policy.get("overlap_tests", True) and (ctx.force or {}).get("tests") is None and ctx.allow_models:
                # the test writer needs only the request and the signature it names: its call starts now, beside this
                # draft, as Verification's own call (its budget, its permission); Verification later gets the reply
                # from the run's cache, or waits for it if it is still on its way
                tester = pick_tester(ctx, route.get("arm"))
                prompt = coding.TESTS_PROMPT.format(request=request, signature=sig, n=int(ctx.policy.get("tests", 8)))
                threading.Thread(target=in_attempt(ctx.ask, current_attempt()),   # dropped with this attempt, if it is
                                 args=(ctx.kernel.agents["Verification"], prompt, tester), daemon=True).start()
                ctx.memo["tests_signature"] = sig
            planted = (ctx.force or {}).get("draft")
            if planted is not None:   # experiments only: a draft given in advance (one with a planted bug, say), labelled as such
                reply, meta = "```python\n" + planted + "\n```", {"model": "planted draft"}
            else:
                reply, meta = ctx.ask(self, coding.CODE_PROMPT.format(request=request), route.get("arm"))
            src = coding.extract_code(reply)
            ent = coding.entry(src, request)
            note = "" if ent else ("no reply: " + meta.get("error", "") if not reply else "the reply has no Python function")
            return Result(True, {"code": {"program": True, "source": src, "entry": ent, "arm": route.get("arm"), "model": meta.get("model"),
                                          "ms": meta.get("latency_ms"), "cost": float(meta.get("cost_usd") or 0.0), "note": note}},
                          model=meta.get("model"), cost_usd=float(meta.get("cost_usd") or 0.0))
        if route["plan"] != "goal":
            return Result(True, {"code": {"started": False, "note": "the chosen plan does not change code"}})
        if not (ctx.allow_goals and ctx.here is not None and ctx.ci is not None):
            return Result(True, {"code": {"started": False, "note": "not inside an ALTER project with --goal"}})
        from ..goals import GoalRunner
        goal = GoalRunner(ctx.ci, ctx.uid, ctx.here, out=lambda s: None).start(ctx.get("objective")["original"])
        return Result(True, {"code": {"started": True, "goal": goal.id, "note": "ALTER is working on it; follow it with `alter goals`"}})


class Tools(Agent):
    spec = Spec(13, "Tools", "execution", "Uses the read-only tools a run allows: reads files the instruction names (inside "
                "the folder it was given) and lists that folder. It never writes, deletes or sends.",
                needs=("instruction", "intent"), optional=("security",), gives=("files",), permissions=frozenset({"read_files"}), budget=FAST)

    def run(self, ctx) -> Result:
        root = ctx.files_root
        if root is None:
            return Result(True, {"files": {"read": [], "note": "no folder was given"}})
        read = []
        for name in re.findall(r"[\w./-]+\.(?:md|txt|py|js|json|csv|toml|ya?ml)\b", ctx.get("instruction")):
            p = (root / name).resolve()
            if root.resolve() in p.parents and p.is_file():
                text = p.read_text(errors="ignore")
                read.append({"path": name, "bytes": len(text.encode()), "lines": text.count("\n") + 1, "head": text[:400]})
        listed = sorted(str(p.relative_to(root)) for p in _walk(root, 60)) if "list" in ctx.get("instruction").lower() else []
        return Result(True, {"files": {"read": read, "listed": listed}})


class Automation(Agent):
    spec = Spec(14, "Automation", "execution", "Carries out the chosen plan: the local answer, a model call with the refined "
                "instruction, each part side by side (with a checkpoint per part), a memory recall, a belief what-if, or the "
                "question to ask. Nothing outside the plan runs.",
                needs=("route", "objective", "security"), optional=("refined", "math", "research", "context", "subtasks", "files", "code", "memory", "ambiguity", "constraints"),
                gives=("answer", "execution"), permissions=frozenset({"call_model", "read_beliefs"}), budget=EXECUTOR, core=True)

    def run(self, ctx) -> Result:
        route = ctx.get("route")
        plan = route["plan"]
        ans = execute(ctx, plan, route.get("arm"), self)   # a plan that could not be done is an outcome, for Verification and Recovery
        return Result(True, {"answer": ans, "execution": {"plan": plan, "arm": route.get("arm"), "done": ans["ok"]}},
                      note=ans.get("note", ""), model=ans.get("model"), cost_usd=ans.get("cost", 0.0))


def execute(ctx, plan: str, arm: str | None, agent: Agent) -> dict:
    obj = ctx.get("objective")
    if plan == "decline":
        sec = ctx.get("security")
        return {"ok": True, "source": "declined", "text": "Not done: it would " + ", ".join(sec["consequential"]) +
                ". Nothing was run. To let it go ahead, authorise it (mayank do --yes) where ALTER's approvals apply."}
    if plan == "clarify":
        amb, con = ctx.get("ambiguity") or {}, ctx.get("constraints") or {}
        q = (f"These pull against each other: {'; '.join(con['conflicts'])}. Which matters more?" if con.get("conflicts") else "") \
            + ((" " if con.get("conflicts") else "") + amb["question"] if amb.get("question") else "")
        sec = ctx.get("security") or {}
        if sec.get("blocked"):
            q += f" (Either way it would {', '.join(sec['consequential'])}, which needs your authorisation; nothing was done.)"
        return {"ok": True, "source": "clarify", "text": q}
    if plan == "cached":
        c = ctx.get("memory")["cached"]
        return {"ok": True, "source": "cache", "text": c["text"], "value": c.get("value")}
    if plan == "local":
        m = ctx.get("math")
        return {"ok": True, "source": "local", "text": m["text"], "value": m["value"], "method": m["method"]}
    if plan == "recall":
        items = ctx.get("context")["items"][:3]
        return {"ok": True, "source": "memory", "text": "From your memory: " + " | ".join(i["text"][:200] for i in items)}
    if plan == "whatif":
        return ctx.belief_whatif()
    if plan == "goal":
        code = ctx.get("code") or {}
        return {"ok": bool(code.get("started")), "source": "goal", "text": code.get("note", "not started"), "goal": code.get("goal")}
    if plan == "cite":
        items = (ctx.get("research") or {}).get("passages") or []
        if not items:   # nothing in the folder matches: the honest answer needs no model
            said = {"answer": grounding.NOT_SAID, "quotes": [], "abstained": True}
            return {"ok": True, "source": "cite", "text": grounding.NOT_SAID, "cited": said, "passages": [], "arm": None,
                    "note": "no passage in the folder matches the question"}
        if not ctx.allow_models:
            note = "Not done: answering from your files needs a model, and this run allows none. Nothing left this computer. Run it with --cloud to allow one."
            return {"ok": False, "source": "none", "text": note, "note": note}
        reply, meta = ctx.ask(agent, grounding.answer_prompt(obj["original"], items), arm)
        res = grounding.parse(reply)
        return {"ok": bool(reply), "source": "cite", "text": grounding.present(res), "cited": res, "passages": items, "arm": arm,
                "model": meta.get("model"), "ms": meta.get("latency_ms"), "cost": float(meta.get("cost_usd") or 0.0),
                "note": "" if reply else meta.get("error", "no answer came back")}
    if plan == "compose":
        if not ctx.allow_models:
            note = "Not done: writing needs a model, and this run allows none. Nothing left this computer. Run it with --cloud to allow one."
            return {"ok": False, "source": "none", "text": note, "note": note}
        reqs = (ctx.get("constraints") or {}).get("checks") or []
        reply, meta = ctx.ask(agent, writing.write_prompt(obj["original"], reqs), arm)
        body = writing.clean(reply)
        return {"ok": bool(body), "source": "compose", "text": body, "requirements": reqs, "model": meta.get("model"), "arm": arm,
                "ms": meta.get("latency_ms"), "cost": float(meta.get("cost_usd") or 0.0), "note": "" if body else meta.get("error", "no text came back")}
    if plan == "program":
        code = ctx.get("code") or {}
        if not ctx.allow_models:
            note = "Not done: writing code needs a model, and this run allows none. Nothing left this computer. Run it with --cloud to allow one."
            return {"ok": False, "source": "none", "text": note, "note": note}
        if not code.get("entry"):
            note = "Not done: " + (code.get("note") or "no code came back") + "."
            return {"ok": False, "source": "program", "text": note, "note": note, "code": code}
        return {"ok": True, "source": "program", "text": coding.present(code["source"]), "code": code, "arm": code.get("arm"),
                "model": code.get("model"), "ms": code.get("ms"), "cost": code.get("cost", 0.0)}
    if plan == "parts":
        subs = ctx.get("subtasks")
        width = max(1, min(len(subs), ctx.workers))

        def one(s):
            key = key_of("part", s["text"])
            hit = ctx.store.cache_get(key, max_age_s=3600)
            if hit:
                return {**hit, "checkpoint": "reused"}
            sol, reading = solvers.solve(s["text"]), None
            if sol is None and ctx.allow_models and re.search(r"\d", s["text"]):
                sol, reading = read_and_solve(ctx, agent, s["text"])
            if sol is not None:
                ok, how = solvers.check(sol)
                if reading:
                    ok, how = ok and reading["faithful"][0], f"{how}; {reading['faithful'][1]}"
                r = {"id": s["id"], "text": sol.text, "ok": ok, "how": how, "source": "local", "independent": True}
            elif ctx.allow_models:
                text, meta = ctx.ask(agent, s["text"], arm)
                r = {"id": s["id"], "text": text or "", "ok": bool(text), "how": "a model's answer, not checked", "source": "model",
                     "model": meta.get("model"), "independent": False}
            else:
                r = {"id": s["id"], "text": "", "ok": False, "how": "needs a model", "source": "none"}
            if r["ok"]:
                ctx.store.cache_put(key, r)
            ctx.emit("part.done", agent.spec.name, id=s["id"], ok=r["ok"])
            return r
        with concurrent.futures.ThreadPoolExecutor(max_workers=width) as pool:
            parts = list(pool.map(one, subs))
        text = "\n".join(f"{i + 1}. {p['text'] or '(not answered: ' + p['how'] + ')'}" for i, p in enumerate(parts))
        return {"ok": all(p["ok"] for p in parts), "source": "parts", "text": text, "parts": parts}
    # a model
    if not ctx.allow_models:
        note = "Not done: this needs a model, and this run allows none. Nothing left this computer. Run it with --cloud to allow one."
        return {"ok": False, "source": "none", "text": note, "note": note}
    prompt = (ctx.get("refined") or {}).get("text") or obj["original"]
    text, meta = ctx.ask(agent, prompt, arm)
    return {"ok": bool(text), "source": "model", "text": text or "", "model": meta.get("model"), "cost": meta.get("cost_usd", 0.0),
            "ms": meta.get("latency_ms"), "arm": arm, "note": meta.get("error", "")}


class Recovery(Agent):
    spec = Spec(15, "Recovery", "execution", "When the result fails verification, tries a bounded number of different "
                "routes (another model, the local solver, the parts again), re-verifying each; if none verifies, it says so. "
                "Code that fails its tests goes back to the model that wrote it with the failures, at most twice, and the "
                "same tests run again, confined. If they still disagree, a third model, asked separately, works out the "
                "disputed calls from the request alone; a test is set aside only when that agrees exactly with the code.",
                needs=("answer", "verification", "route"), optional=("refined", "math", "objective", "constraints", "subtasks", "code"),
                gives=("recovered",), permissions=frozenset({"call_model", "run_confined"}),
                budget=Budget(seconds=480.0, model_calls=3, usd=2.0, retries=0))

    def run(self, ctx) -> Result:
        ver = ctx.get("verification")
        if ver["ok"] or not ver.get("failed"):
            return Result(True, {"recovered": {"needed": False}})
        if ver.get("source") == "program":
            return self._repair(ctx, ctx.get("answer"), ver)
        if ver.get("source") == "compose":
            return self._rewrite(ctx, ctx.get("answer"), ver)
        if ver.get("source") == "cite":
            return self._requote(ctx, ctx.get("answer"), ver)
        tried, route = [], ctx.get("route")
        options = []
        m = ctx.get("math") or {}
        if m.get("solved") and route["plan"] != "local":
            options.append(("local", None))
        if ctx.allow_models:
            arms = [a.key for a in ctx.arm_views() if a.available and a.key != route.get("arm")]
            options += [("model", a) for a in arms[:1]]
            if route["plan"] == "parts":
                options.append(("parts", route.get("arm")))
        for plan, arm in options[: int(ctx.policy.get("max_recoveries", 2))]:
            ans = execute(ctx, plan, arm, self)
            ver = verify(ctx, ans)
            tried.append({"plan": plan, "arm": arm, "ok": ver["ok"]})
            if ver["ok"]:
                return Result(True, {"recovered": {"needed": True, "ok": True, "answer": ans, "verification": ver, "tried": tried}}, gain=1.0)
        return Result(True, {"recovered": {"needed": True, "ok": False, "tried": tried,
                                           "note": "no route produced a result that verifies" if tried else "no other route was available"}})

    def _repair(self, ctx, ans: dict, ver: dict) -> Result:
        if not ctx.allow_models:
            return Result(True, {"recovered": {"needed": True, "ok": False, "tried": [], "note": "repair needs a model"}})
        request = ctx.get("objective")["original"]
        arm = (ans.get("code") or {}).get("arm") or (ctx.get("route") or {}).get("arm")
        tried, cur_ans, cur_ver, best = [], ans, ver, (ans, ver)
        for i in range(int(ctx.policy.get("max_repairs", 2))):
            j = cur_ver.get("judged") or {}
            failures = coding.failure_lines(j) if j.get("failures") else "- " + (j.get("error") or (cur_ans.get("code") or {}).get("note") or "no function came back")
            prompt = coding.REPAIR_PROMPT.format(request=request, code=(cur_ans.get("code") or {}).get("source") or "(no code came back)",
                                                 passed=j.get("passed", 0), n=j.get("n", len(cur_ver.get("tests", []))), failures=failures)
            reply, meta = ctx.ask(self, prompt, arm)
            if not reply:
                tried.append({"plan": "repair", "arm": arm, "ok": False, "note": meta.get("error", "no reply")})
                break
            src = coding.extract_code(reply)
            if src and coding.normal(src) == coding.normal((cur_ans.get("code") or {}).get("source")):
                tried.append({"plan": "repair", "arm": arm, "ok": False, "kept": True, "said": coding.after_code(reply),
                              "passed": j.get("passed"), "n": j.get("n")})
                break   # the writer stands by its code: asking again would only replay the same disagreement
            ent = coding.entry(src, request)
            code = {"program": True, "source": src, "entry": ent, "arm": arm, "model": meta.get("model"), "ms": meta.get("latency_ms"),
                    "cost": float(meta.get("cost_usd") or 0.0), "repair": i + 1, "said": coding.after_code(reply),
                    "note": "" if ent else "the reply has no Python function"}
            new_ans = {"ok": bool(ent), "source": "program", "text": coding.present(src) if ent else "", "code": code, "arm": arm,
                       "model": meta.get("model"), "ms": meta.get("latency_ms"), "cost": code["cost"]}
            new_ver = check_program(ctx, self, new_ans, cur_ver.get("tests", []), cur_ver.get("tester"))
            jj = new_ver.get("judged") or {}
            tried.append({"plan": "repair", "arm": arm, "ok": bool(new_ver.get("tested")), "passed": jj.get("passed"), "n": jj.get("n"),
                          "said": code["said"]})
            if _progress(new_ver) > _progress(best[1]):
                best = (new_ans, new_ver)
            if new_ver.get("tested"):
                return Result(True, {"recovered": {"needed": True, "ok": True, "answer": new_ans, "verification": new_ver, "tried": tried}}, gain=1.0)
            cur_ans, cur_ver = new_ans, new_ver
        said = next((t["said"] for t in reversed(tried) if t.get("said")), "")   # the writer's last word on the tests it disputes
        ruled = self._referee(ctx, best[0], best[1])
        if ruled is not None:
            best = (best[0], ruled)
            if ruled.get("tested"):
                return Result(True, {"recovered": {"needed": True, "ok": True, "answer": best[0], "verification": ruled, "tried": tried,
                                                   "said": said}}, gain=1.0)
        improved = best[0] is not ans or ruled is not None
        return Result(True, {"recovered": {"needed": True, "ok": False, "improved": improved, "tried": tried, "said": said,
                                           **({"answer": best[0], "verification": best[1]} if improved else {}),
                                           "note": f"after {len(tried)} repair(s) the code and the tests still disagree"}},
                      gain=0.5 if improved else 0.0)


    def _rewrite(self, ctx, ans: dict, ver: dict) -> Result:
        """Send a text that breaks a stated requirement back to its writer with what was measured; check again."""
        if not ctx.allow_models:
            return Result(True, {"recovered": {"needed": True, "ok": False, "tried": [], "note": "a rewrite needs a model"}})
        request = ctx.get("objective")["original"]
        arm = ans.get("arm") or (ctx.get("route") or {}).get("arm")
        tried, cur_ans, cur_ver, best = [], ans, ver, (ans, ver)
        for i in range(int(ctx.policy.get("max_repairs", 2))):
            k = int(ctx.policy.get("rewrite_versions", 3))
            reply, meta = ctx.ask(self, writing.rewrite_prompt(request, cur_ans.get("text") or "", cur_ver["measured"], k), arm)
            versions = writing.candidates(reply)
            if not versions:
                tried.append({"plan": "rewrite", "arm": arm, "ok": False, "note": meta.get("error", "no text came back")})
                break
            picked, _ = writing.best(cur_ans.get("requirements") or [], versions)   # a program measures each version; the best is kept
            new_ans = {**cur_ans, "text": picked, "model": meta.get("model"), "ms": meta.get("latency_ms"),
                       "cost": float(meta.get("cost_usd") or 0.0), "rewrite": i + 1, "versions": len(versions)}
            new_ver = check_writing(new_ans)
            tried.append({"plan": "rewrite", "arm": arm, "ok": new_ver["checked"], "met": new_ver["measured"]["met"], "n": new_ver["measured"]["n"],
                          "versions": len(versions)})
            if new_ver["measured"]["met"] > best[1]["measured"]["met"]:
                best = (new_ans, new_ver)
            if new_ver["checked"]:
                return Result(True, {"recovered": {"needed": True, "ok": True, "answer": new_ans, "verification": new_ver, "tried": tried}}, gain=1.0)
            cur_ans, cur_ver = new_ans, new_ver
        improved = best[0] is not ans
        return Result(True, {"recovered": {"needed": True, "ok": False, "improved": improved, "tried": tried,
                                           **({"answer": best[0], "verification": best[1]} if improved else {}),
                                           "note": f"after {len(tried)} rewrite(s) a stated requirement is still not met"}},
                      gain=0.5 if improved else 0.0)

    def _requote(self, ctx, ans: dict, ver: dict) -> Result:
        """Ask again, from the same passages, with what the program could not find; check again."""
        if not ctx.allow_models:
            return Result(True, {"recovered": {"needed": True, "ok": False, "tried": [], "note": "asking again needs a model"}})
        question = ctx.get("objective")["original"]
        arm = ans.get("arm") or (ctx.get("route") or {}).get("arm")
        items = ans.get("passages") or []
        tried, cur_ver, best = [], ver, (ans, ver)
        score = lambda v: (bool(v.get("grounded") or v.get("abstained")), sum(r["found"] for r in (v.get("measured") or {}).get("results", [])))
        for i in range(int(ctx.policy.get("max_repairs", 2))):
            reply, meta = ctx.ask(self, grounding.rewrite_prompt(question, items, cur_ver.get("measured") or {"results": [], "numbers_ok": True}), arm)
            if not reply:
                tried.append({"plan": "requote", "arm": arm, "ok": False, "note": meta.get("error", "no reply")})
                break
            res = grounding.parse(reply)
            new_ans = {**ans, "text": grounding.present(res), "cited": res, "ok": True, "model": meta.get("model"),
                       "ms": meta.get("latency_ms"), "cost": float(meta.get("cost_usd") or 0.0), "requote": i + 1}
            new_ver = check_cited(ctx, new_ans)
            tried.append({"plan": "requote", "arm": arm, "ok": bool(new_ver.get("grounded") or new_ver.get("abstained")),
                          "abstained": bool(new_ver.get("abstained"))})
            if score(new_ver) > score(best[1]):
                best = (new_ans, new_ver)
            if new_ver.get("grounded") or new_ver.get("abstained"):
                return Result(True, {"recovered": {"needed": True, "ok": True, "answer": new_ans, "verification": new_ver, "tried": tried}}, gain=1.0)
            cur_ver = new_ver
        improved = best[0] is not ans
        return Result(True, {"recovered": {"needed": True, "ok": False, "improved": improved, "tried": tried,
                                           **({"answer": best[0], "verification": best[1]} if improved else {}),
                                           "note": "a quotation still could not be found in the files"}}, gain=0.5 if improved else 0.0)

    def _referee(self, ctx, ans: dict, ver: dict) -> dict | None:
        """The code and the tests disagree. A third model works out the disputed calls from the request alone; it sees
        neither the code, nor the tests' expected values, nor the writer's argument. A test is set aside only where
        the referee's own answer is exactly what the code did."""
        j = ver.get("judged") or {}
        code = ans.get("code") or {}
        disputed = [f for f in j.get("failures", []) if f.get("index") is not None and ("value" in f["result"] or "raised" in f["result"])][:6]
        if not j.get("loaded") or not disputed or not code.get("entry"):
            return None
        views = ctx.arm_views("referee")
        third = [v for v in views if v.key not in (code.get("arm"), ver.get("tester"))]
        pool = third or [v for v in views if v.key != code.get("arm")]   # never the writer, judging its own code
        forced = (ctx.force or {}).get("referee")
        arm = forced if forced and forced != code.get("arm") else (decide.choose_arm(pool, ctx.rng, decide.Weights.of(ctx.policy))[0] if pool else None)
        if arm is None:
            return {**ver, "checks": ver["checks"] + [{"name": "a referee", "ok": True, "how": "no model other than the writer to ask: the dispute stands"}]}
        calls = "\n".join(f"{k + 1}. {f['call']}" for k, f in enumerate(disputed))
        prompt = coding.REFEREE_PROMPT.format(request=ctx.get("objective")["original"], signature=code["entry"]["signature"], calls=calls)
        reply, meta = ctx.ask(self, prompt, arm)
        rulings = coding.parse_rulings(reply, len(disputed))
        aside = [f for k, f in enumerate(disputed) if k + 1 in rulings and coding.agrees_with_code(rulings[k + 1], f["result"])]
        upheld = [f for k, f in enumerate(disputed) if k + 1 in rulings and f not in aside]
        if ctx.store is not None and arm:
            ctx.store.update_arm("referee", arm, bool(rulings), meta.get("latency_ms"), float(meta.get("cost_usd") or 0.0))
        who = f"a third model ({arm})" if arm != ver.get("tester") else f"the test writer ({arm}), asked again separately"
        line = {"name": f"{who}, asked separately, worked out the disputed calls" if arm != ver.get("tester") else f"{who}, worked out the disputed calls",
                "ok": not upheld and len(aside) == len(j["failures"]),
                "how": (f"it got what the code returns on {len(aside)} of {len(disputed)}: those tests were set aside" if aside else
                        "it agreed with the code on none") + (f"; it agrees with the test on {len(upheld)}" if upheld else "")
                       + ("" if rulings else "; its reply could not be read")}
        if not aside:
            return {**ver, "checks": ver["checks"] + [line], "referee": {"arm": arm, "aside": [], "upheld": [f["call"] for f in upheld]}}
        keep = [i for i in range(len(ver["tests"])) if i not in {f["index"] for f in aside}]
        n, passed = len(keep), j["passed"]
        remaining = [f for f in j["failures"] if f not in aside]
        jj = {**j, "n": n, "failures": remaining, "set_aside": [f["call"] for f in aside]}
        tested = not remaining and n >= 3
        checks = [c if not c["name"].startswith("passes the tests") else
                  {**c, "ok": not remaining, "how": f"{passed} of {n} passed, after {len(aside)} set aside" + (f"; e.g. {coding.failure_lines(jj, 1)[2:]}" if remaining else "")}
                  for c in ver["checks"]] + [line]
        return {**ver, "tested": tested, "disputed": not tested, "failed": not tested, "judged": jj, "checks": checks,
                "tests": [ver["tests"][i] for i in keep],
                "referee": {"arm": arm, "aside": [f["call"] for f in aside], "upheld": [f["call"] for f in upheld]}}


def _progress(v: dict) -> tuple:
    j = v.get("judged") or {}
    return (bool(v.get("tested")), bool(j.get("loaded")), j.get("passed", 0))


# ================================================================== Evolution
class Verification(Agent):
    spec = Spec(16, "Verification", "evolution", "Checks the result independently of how it was made: a second computation "
                "for numbers and schedules, each part's own check, the objective kept verbatim in what a model was sent, the "
                "stated constraints, and that a model's numbers agree with a local computation when there is one. With "
                "--check, a short answer nothing could compute is put to a second, different model, asked separately: "
                "agreement makes it corroborated (weaker than verified), disagreement makes it disputed.",
                needs=("answer", "objective", "constraints"), optional=("math", "intent", "refined", "security", "route", "code"),
                gives=("verification",), permissions=frozenset({"call_model", "run_confined"}),
                # two: tests asked for early from the signature the request names, and its own if the code defines another
                budget=Budget(seconds=240.0, model_calls=2, usd=0.5, retries=0), uses_model=True, core=True)

    def run(self, ctx) -> Result:
        ans = ctx.get("answer")
        if ans.get("source") == "cite":
            v = check_cited(ctx, ans)
            return Result(True, {"verification": v}, gain=1.0 if v["failed"] else 0.0)
        if ans.get("source") == "compose":
            v = check_writing(ans)
            return Result(True, {"verification": v}, gain=1.0 if v["failed"] else 0.0)
        if ans.get("source") == "program":
            tests, tester, meta = write_tests(ctx, self, ans) if (ans.get("code") or {}).get("entry") else ([], None, {})
            v = check_program(ctx, self, ans, tests, tester)
            v["tester_meta"] = {"model": meta.get("model"), "ms": meta.get("latency_ms"), "cost": float(meta.get("cost_usd") or 0.0),
                                "error": meta.get("error")}
            return Result(True, {"verification": v}, gain=1.0 if v["failed"] else 0.0)
        v = verify(ctx, ans)
        if v["unchecked"] and ctx.corroborate and ans.get("source") == "model" and len((ans.get("text") or "").split()) <= 80:
            v = corroborate(ctx, self, ans, v)
        return Result(True, {"verification": v}, gain=1.0 if not v["ok"] else 0.0)


def corroborate(ctx, agent, ans: dict, v: dict) -> dict:
    """Ask a different model the person's question, separately (it does not see the first answer), and compare."""
    first = ans.get("arm") or (ctx.get("route") or {}).get("arm")
    others = [a.key for a in ctx.arm_views() if a.available and a.key != first]
    if not others:
        return {**v, "checks": v["checks"] + [{"name": "a second model", "ok": None, "how": "not checked: no other model is available to ask"}]}
    second = sorted(others, key=lambda k: (k.split(":")[-1] == (first or "").split(":")[-1], k))[0]
    text, meta = ctx.ask(agent, ctx.get("objective")["original"] + "\n\nAnswer as briefly as you can.", second)
    if not text:
        return {**v, "checks": v["checks"] + [{"name": "a second model", "ok": None, "how": f"not checked: {second} could not be asked"}]}
    same, how = agree(ans.get("text") or "", text, ctx.get("objective")["original"])
    if same is None:   # the second answer neither confirms nor contradicts the first: it stays unchecked, and says why
        check = {"name": "a second model, asked separately, could not confirm it", "ok": False,
                 "how": f"{second}: {' '.join(text.split())[:120]} ({how})"}
        return {**v, "checks": v["checks"] + [check], "second": {"arm": second, "text": text[:400]}}
    check = {"name": "a second model, asked separately, agrees" if same else "a second model, asked separately, disagrees",
             "ok": same, "how": f"{second}: {' '.join(text.split())[:120]} ({how})"}
    out = {**v, "checks": v["checks"] + [check], "corroborated": same, "disputed": not same, "second": {"arm": second, "text": text[:400]}}
    if not same:   # escalation (kernel/escalation.py): one cost-capped arbiter on a dispute; never "verified"
        from .escalation import escalate
        out = escalate(ctx, agent, ctx.get("objective")["original"], {"first": {"arm": first, "text": ans.get("text") or ""}, "second": {"arm": second, "text": text}}, out)
    return out


def check_cited(ctx, ans: dict) -> dict:
    """Read each file an answer quotes, again, from the folder (through ALTER's jail: no path outside it, no secret file),
    and check the quotation is there. All found, and every number in the answer among them, makes it grounded."""
    res = ans.get("cited") or {}
    if not ans.get("ok"):
        return {"ok": False, "grounded": False, "abstained": False, "unchecked": False, "failed": True, "disputed": False, "source": "cite",
                "checks": [{"name": "has an answer", "ok": False, "how": ans.get("note") or "nothing came back"}], "measured": {"results": []}}
    if res.get("abstained"):
        return {"ok": False, "grounded": False, "abstained": True, "unchecked": False, "failed": False, "disputed": False, "source": "cite",
                "checks": [{"name": "says the files do not say", "ok": True, "how": ans.get("note") or "it found no answer in the passages it was shown"}],
                "measured": {"results": []}}

    shown = {p["path"] for p in ans.get("passages") or []}

    def read(path: str) -> str | None:   # only a file the model was shown, read again through ALTER's jail
        from ..governor import PathError, jail
        rel = path.removeprefix("./")
        if rel not in shown:
            return None
        try:
            p = jail(ctx.files_root, rel)
        except (PathError, OSError, ValueError):
            return None
        if not p.is_file() or p.suffix.lower() not in grounding._TEXT:
            return None
        try:
            return p.read_text(errors="ignore")[:400_000]
        except OSError:
            return None
    c = grounding.check(res, read)
    checks = [{"name": f"quotation from {r['path']}", "ok": r["found"], "how": r["why"]} for r in c["results"]] or \
             [{"name": "quotes the files", "ok": False, "how": "the answer quoted nothing"}]
    if not c["numbers_ok"]:
        checks.append({"name": "every number in the answer is in a quotation", "ok": False, "how": "not quoted: " + ", ".join(c["unsupported"])})
    checks.append({"name": "checked by a program, against the files", "ok": True,
                   "how": "each quotation looked up in the file it names; whether it means what the answer says is not checked"})
    return {"ok": False, "grounded": c["ok"], "abstained": False, "unchecked": False, "failed": not c["ok"], "disputed": False,
            "checks": checks, "source": "cite", "measured": c}


def check_writing(ans: dict) -> dict:
    """Measure a text against the requirements the request states. Meeting them all makes it checked, never verified:
    nothing here judges whether the writing is any good, only what a program can count."""
    reqs, text = ans.get("requirements") or [], ans.get("text") or ""
    res = writing.check(reqs, text)
    checks = ([{"name": x["what"], "ok": x["ok"], "how": x["got"]} for x in res["results"]] if text else
              [{"name": "has text", "ok": False, "how": ans.get("note") or "nothing came back"}])
    met = bool(text) and bool(reqs) and res["ok"]
    checks.append({"name": "measured by a program", "ok": True, "how": f"{res['met']} of {res['n']} stated requirement(s) met; the writing itself was not judged"})
    return {"ok": False, "checked": met, "unchecked": False, "failed": not met, "disputed": False, "checks": checks, "source": "compose", "measured": res}


def write_tests(ctx, agent, ans: dict) -> tuple[list[dict], str | None, dict]:
    """Test cases from the request and the function's signature alone, by a different model where there is one."""
    code = ans["code"]
    planted = (ctx.force or {}).get("tests")
    if planted is not None:   # experiments only: tests given in advance (a known-wrong one, say), labelled as such
        return coding.parse_tests("\n".join(json.dumps(c) for c in planted), code["entry"]), "planted tests", {}
    tester = pick_tester(ctx, code.get("arm"))
    early = ctx.memo.get("tests_signature")   # the signature the request names, if the tests were asked for early
    sig = early if early and early.startswith(f"def {code['entry']['name']}(") else code["entry"]["signature"]
    prompt = coding.TESTS_PROMPT.format(request=ctx.get("objective")["original"], signature=sig, n=int(ctx.policy.get("tests", 8)))
    reply, meta = ctx.ask(agent, prompt, tester)
    return coding.parse_tests(reply, code["entry"]), tester, meta


def pick_tester(ctx, coder_arm: str | None) -> str | None:
    """The test writer for this run, chosen once (a different model from the writer where there is one), so an early
    ask and Verification's own ask are the same request."""
    with ctx.lock:
        if "tester" in ctx.memo:
            return ctx.memo["tester"]
    views = ctx.arm_views("tests")
    others = [v for v in views if v.key != coder_arm] or views
    tester = (ctx.force or {}).get("tester") or (decide.choose_arm(others, ctx.rng, decide.Weights.of(ctx.policy))[0] if others else None)
    with ctx.lock:
        return ctx.memo.setdefault("tester", tester)


def check_program(ctx, agent, ans: dict, tests: list[dict], tester: str | None) -> dict:
    """Run the code on the tests' arguments, confined, and judge it here. Passing every test (at least three) makes
    it tested, never verified: the tests are a model's reading of the request."""
    code = ans.get("code") or {}
    ent = code.get("entry")
    base = {"ok": False, "source": "program", "tests": tests, "tester": tester}
    if not ent:
        return {**base, "tested": False, "unchecked": False, "failed": True, "disputed": False,
                "checks": [{"name": "has a Python function", "ok": False, "how": code.get("note") or "no code came back"}],
                "judged": {"loaded": False, "error": code.get("note") or "no code came back", "passed": 0, "n": len(tests), "failures": []}}
    run = ctx.run_confined(agent, code["source"], ent["name"], tests)
    j = coding.judge(ent["name"], tests, run)
    if not j["ran"]:
        return {**base, "tested": False, "unchecked": True, "failed": False, "disputed": False, "judged": j,
                "checks": [{"name": "ran confined", "ok": True, "how": f"not run: {j['why']}"}]}
    same_model = tester and tester == code.get("arm")
    who = (f"{tester} (the same model, asked separately)" if same_model else tester) if tester else "a model"
    checks = [{"name": "the code loads", "ok": j["loaded"], "how": ent["signature"].removeprefix("def ").rstrip(":") if j["loaded"] else (j.get("error") or "")}]
    enough = len(tests) >= 3
    if j["loaded"]:
        name = "passes the tests given in advance (an experiment)" if tester == "planted tests" else f"passes the tests {who} wrote from the request alone"
        checks.append({"name": name, "ok": j["passed"] == j["n"] or not enough,
                       "how": (f"{j['passed']} of {j['n']} passed" + (f"; e.g. {coding.failure_lines(j, 1)[2:]}" if j["failures"] else "")
                               if enough else f"only {len(tests)} usable test(s) came back: not enough to call it tested")})
    checks.append({"name": "ran confined", "ok": True, "how": f"{run.get('backend')}: no files, network or other processes; {run.get('ms', 0):.0f} ms"})
    passed_all = j["loaded"] and j["passed"] == j["n"]
    failed = not j["loaded"] or (enough and not passed_all)
    return {**base, "tested": passed_all and enough, "unchecked": not failed and not enough, "failed": failed,
            "disputed": j["loaded"] and enough and not passed_all, "checks": checks, "judged": j, "backend": run.get("backend")}


_CANNOT = re.compile(r"not (?:sure|certain)|unsure|uncertain|(?:don't|do not|did not) (?:know|have (?:any |enough |reliable )?"
                     r"(?:information|data|record))|not (?:aware|familiar)|no (?:record|information|such|matching)\b"
                     r"|(?:cannot|can't|could not|couldn't|unable to|not able to) (?:reliably )?(?:determine|verify|confirm|find|"
                     r"identify|tell|answer|know|say|recall|factor|compute|calculate)|(?:does not|doesn't|did not|didn't) "
                     r"(?:appear to |seem to )?(?:exist|show|list|include|contain|mention)|not (?:shown|listed|recorded|found|in the)"
                     r"|there (?:is|are|was|were) no\b|fictional|fictitious", re.I)
_ASSENT = {"right", "correct", "correctly", "indeed", "exactly", "true", "accurate", "confirmed", "absolutely", "that's",
           "thats", "yep", "yeah", "answer"}
_NEG = re.compile(r"\b(?:not|no|never|none|neither|nor|cannot)\b|n['\u2019]t\b", re.I)
_UPW = re.compile(r"\b(?:rose|rise[sn]?|rising|grew|grow(?:s|n|ing)?|increas\w*|gain\w*|climb\w*|higher|improv\w*|surg\w*|jump\w*|"
                  r"rall(?:y|ied|ies)|expand\w*|up)\b", re.I)
_DNW = re.compile(r"\b(?:fell|fall(?:s|en|ing)?|drop\w*|decreas\w*|declin\w*|lower\w*|worsen\w*|shr[au]nk|shrink\w*|dip(?:s|ped)?|"
                  r"plung\w*|slump\w*|contract\w*|reduc\w*|down)\b", re.I)
_CAPS = re.compile(r"\b[A-Z][A-Z0-9-]+(?: [A-Z][A-Z0-9-]+)+\b")   # a formal name written in capitals: a Unicode name, a constant


def _focus(question: str) -> str:
    """The part of a request a short answer could repeat: all of a short one; of a long one (a ledger, then a question),
    its last paragraph, so the document's own numbers and words do not count as anything copied."""
    q = question or ""
    if len(q) <= 600:
        return q
    paras = [p for p in re.split(r"\n\s*\n", q) if p.strip()]
    return paras[-1] if paras else q[-600:]


def _contract(t: str) -> str:
    t = re.sub(r"\b(can)['’]t\b", r"\1not", t, flags=re.I)
    t = re.sub(r"\bwon['’]t\b", "will not", t, flags=re.I)
    return re.sub(r"(\w)n['’]t\b", r"\1 not", t)


def _clean(t: str) -> str:
    t = _contract(t or "")
    return " ".join(re.sub(r"[*_`]", "", (t or "").replace("−", "-").replace("–", "-")).split())


def _idents(t: str) -> tuple[set, str]:
    """Dates, code points and clock times as tokens ('d:2034-11-16', 'u:2A3C', 't:16:26'), and the text without them:
    "November 16, 2034" and "2034-11-16" are the same day, and none of their digits is a count."""
    toks = set()
    for d in solvers.dates_in(t) or []:
        toks.add(f"d:{d.isoformat()}")
    t2 = solvers._DATE_RE.sub(" ", t)
    for m in re.finditer(r"\b[Uu]\+([0-9A-Fa-f]{4,6})\b|\b0[xX]([0-9A-Fa-f]+)\b", t2):
        toks.add(f"u:{int(m.group(1) or m.group(2), 16):X}")
    t2 = re.sub(r"\b[Uu]\+[0-9A-Fa-f]{4,6}\b|\b0[xX][0-9A-Fa-f]+\b", " ", t2)
    off = r"\b(?:UTC|GMT)\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?(?!\d)|(?<![\w:])([+-])(\d{2}):?(\d{2})(?!\d)"
    for m in re.finditer(off, t2, re.I):   # a UTC offset: "UTC+6" and "+06:00" are one value
        sign, h, mi = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), m.group(6))
        toks.add(f"o:{(-1 if sign == '-' else 1) * (int(h) * 60 + int(mi or 0))}")
    t2 = re.sub(off, " ", t2, flags=re.I)
    for m in re.finditer(r"\b(\d{1,2}):(\d{2})\b", t2):
        toks.add(f"t:{int(m.group(1)):02d}:{m.group(2)}")
    return toks, solvers.mask_identifiers(t2)


def agree(a: str, b: str, question: str = "") -> tuple[bool | None, str]:
    """Do two short answers to the same question say the same thing? Whatever both copied from the question is not
    agreement, so the question's own numbers, words, dates and code points are set aside first. Then, in order:
    - two answers that each say it cannot be told (or is not there) agree; one that says so and one that answers do not;
    - an opening yes and an opening no never agree;
    - dates, code points and clock times must be the same ones;
    - a formal name in capitals must be the same name ("MONGOLIAN LETTER CHA" is not "MONGOLIAN LETTER TODO CHA");
    - numbers must be the same numbers: lists of one length the same list, otherwise the shorter inside the longer with
      the same first number (whole numbers exactly, measurements within 0.5%); "3 × 5" is not "3 × 7";
    - with no numbers: one that negates and one that does not ("is prime", "is not prime") do not agree;
    - otherwise the shorter answer's own words must all be in the longer (80% of them past four words).
    True: they agree. False: they disagree. None: nothing is left to compare (both only repeat the question, say), so
    the second answer neither confirms nor contradicts the first: doubt costs less than vouching for something unread."""
    a, b, q = _clean(a), _clean(b), _clean(_focus(question))
    qt, qrest = _idents(q)
    ta, ra = _idents(a)
    tb, rb = _idents(b)
    ta, tb = ta - qt, tb - qt
    qn = solvers.numbers_said(qrest) if qrest else []
    near = lambda x, y: x == y if (float(x).is_integer() and float(y).is_integer()) else abs(x - y) <= 0.005 * max(1.0, abs(x), abs(y))
    own = lambda t: [x for x in solvers.numbers_said(t) if not any(near(x, y) for y in qn)]
    na, nb = own(ra), own(rb)
    ea, eb = solvers.numbers_said(ra), solvers.numbers_said(rb)   # every number, the question's included
    ca = bool(_CANNOT.search(a)) and not na and not ta
    cb = bool(_CANNOT.search(b)) and not nb and not tb
    if ca and cb:
        return True, "both say it cannot be told from what was given"
    if ca != cb:
        return False, "one says it cannot be told, the other answers"
    ya = re.match(r"^\W*(yes|no)\b", a, re.I)
    yb = re.match(r"^\W*(yes|no)\b", b, re.I)
    if ya and yb and ya.group(1).lower() != yb.group(1).lower():
        return False, "one says yes, the other no"
    negates = bool(_NEG.search(a)) != bool(_NEG.search(b)) and not (ya and yb)
    ua, da, ub, db = _UPW.search(a), _DNW.search(a), _UPW.search(b), _DNW.search(b)
    if (ua and not da and db and not ub) or (da and not ua and ub and not db):
        return False, "one says up, the other down"   # "rose 5%" and "fell 5%" share every number
    if ta or tb:
        if ta != tb:
            return False, "different dates, code points or times"
        if not (na or nb):
            if negates:
                return False, "one negates what the other states"
            return True, "the same " + ("date" if next(iter(ta)).startswith("d:") else "value")
    capa = [c for c in _CAPS.findall(a) if c not in q]
    capb = [c for c in _CAPS.findall(b) if c not in q]
    if capa and capb:
        same = capa[0] == capb[0]
        return same, "the same name" if same else "different names"
    if bool(na) != bool(nb) and (ea if not na else eb):   # one only repeats the question's number, the other gives another
        return False, "one repeats the question's number, the other gives a different one"
    if na and nb:
        if len(na) == len(nb):
            hit = all(any(near(x, y) for y in nb) for x in na) and all(any(near(y, x) for x in na) for y in nb)
        else:
            small, big = (na, nb) if len(na) < len(nb) else (nb, na)
            hit = near(na[0], nb[0]) and all(any(near(x, y) for y in big) for x in small)
        if hit and negates:   # "inspected in 2023" and "not inspected in 2023" share every number and say opposite things
            return False, "the same numbers, but one negates what the other states"
        return hit, "the same numbers" if hit else "different numbers"
    if bool(_NEG.search(a)) != bool(_NEG.search(b)) and not (ya and yb):
        return False, "one negates what the other states"
    qwords = {w.strip(".,;:!?'\"-") for w in content_words(q)} | _ASSENT   # "Yes, 14 is right" adds nothing to "14"
    words = lambda t: {w for w in (x.strip(".,;:!?'\"-") for x in content_words(t))   # "Au." is "Au"; numbers were compared above
                       if w and not re.fullmatch(r"[\d.,%$]+", w)} - qwords
    wa, wb = words(ra), words(rb)
    letters = lambda t: set(re.findall(r"(?<![a-z])[a-z](?![a-z])", t.lower()))   # "W", "**Q**": one-letter answers
    if (len(a.split()) <= 3 and letters(a)) or (len(b.split()) <= 3 and letters(b)):
        short, other = (a, b) if len(a.split()) <= len(b.split()) else (b, a)
        hit = bool(letters(short) & letters(other))
        return hit, "the same letter" if hit else "different letters"
    if not wa or not wb:
        if ya and yb:
            return True, "the same yes or no"
        if not wa and not wb and (ea or eb):
            return None, "both only repeat the question: neither confirms the other"
        return (None, "nothing to compare") if not wa and not wb else (False, "one says something the other does not")
    small, big = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    share = len(small & big) / len(small)
    need = 1.0 if len(small) <= 4 else 0.8
    return share >= need, f"{share:.0%} of the shorter answer's words in the longer"


def verify(ctx, ans: dict) -> dict:
    """`ok` means an independent check confirmed the result. A well-formed answer nothing could check is
    `unchecked`, not verified; `failed` means some check said no (and is what Recovery acts on)."""
    checks, independent = [], False
    src = ans.get("source")
    if src in ("clarify", "declined"):
        checks.append({"name": "nothing was executed", "ok": True, "how": "the plan only asks or explains"})
        independent = True
    elif src in ("local", "cache"):
        m = ctx.get("math") or {}
        subs = ctx.get("subtasks") or []
        if len(subs) > 1:
            checks.append({"name": "answers every part", "ok": False, "how": f"one answer for {len(subs)} parts"})
        if m.get("solved"):
            checks.append({"name": "independent recomputation", "ok": bool(m["check"]["ok"]), "how": m["check"]["how"]})
            independent = True
        else:
            checks.append({"name": "has an answer", "ok": bool(ans.get("text")), "how": "non-empty"})
    elif src == "parts":
        for p in ans.get("parts", []):
            checks.append({"name": f"part {p['id']}", "ok": bool(p["ok"]), "how": p["how"]})
        independent = bool(ans.get("parts")) and all(p.get("independent", p.get("source") == "local") for p in ans["parts"])
    elif src == "model":
        text = ans.get("text") or ""
        checks.append({"name": "has an answer", "ok": bool(text.strip()), "how": "non-empty"})
        m = ctx.get("math") or {}
        if m.get("solved") and isinstance(m.get("value"), (int, float)):
            got = solvers.nums(text)
            agree = any(abs(g - float(m["value"])) <= 1e-3 * max(1.0, abs(float(m["value"]))) for g in got)
            checks.append({"name": "agrees with the local computation", "ok": agree, "how": f"local {m['text']}"})
            independent = True
        if (ctx.get("intent") or {}).get("form") == "number":
            checks.append({"name": "gives a number", "ok": bool(solvers.nums(text)), "how": "a number is in the answer"})
        for c in (ctx.get("constraints") or {}).get("hard", []):
            mm = re.match(r"at most (\d+(?:\.\d+)?) words?", c)
            if mm:
                checks.append({"name": c, "ok": len(text.split()) <= float(mm.group(1)), "how": f"{len(text.split())} words"})
        ref = ctx.get("refined")
        if ref is not None:
            checks.append({"name": "the objective reached the model verbatim", "ok": bool(ref.get("preserved")), "how": "the person's words are in what was sent"})
    elif src in ("memory", "goal"):
        checks.append({"name": "has a result", "ok": bool(ans.get("ok")), "how": src})
        independent = src == "goal" and bool(ans.get("ok"))
    elif src == "whatif":
        checks.append({"name": "computed by ALTER's belief rule", "ok": bool(ans.get("ok")), "how": "beliefs._values and _propagate on a copy"})
        independent = bool(ans.get("ok"))
    else:
        checks.append({"name": "has an answer", "ok": False, "how": ans.get("note") or "nothing was produced"})
    failed = any(not c["ok"] for c in checks) or not ans.get("ok")
    return {"ok": (not failed) and independent, "unchecked": (not failed) and not independent, "failed": failed,
            "checks": checks, "source": src}


class Security(Agent):
    spec = Spec(17, "Security", "evolution", "Decides what this run may do before anything runs: whether the instruction "
                "would act on the world (and so needs authorising), whether it carries injected instructions, and whether any "
                "of it may leave this computer for a model.",
                needs=("instruction",), gives=("security",), budget=FAST, core=True)

    def run(self, ctx) -> Result:
        t = ctx.get("instruction").lower()
        acts = sorted({w.strip() for w in CONSEQUENTIAL if _asked_to(t, w.strip())})
        if acts and coding.wants_function(t):   # "remove any trailing slash" describes the function; the code runs only confined
            acts = [a for a in acts if _acts_on_world(t, a)]
        inj = bool(_INJECTION.search(t)) or _scan(t)
        blocked = bool(acts) and not ctx.authorized
        egress = "a model, through ALTER's routing and consent rules" if ctx.allow_models else "nothing leaves this computer"
        risk = "high" if (acts and not ctx.authorized) or inj else "medium" if acts else "low"
        return Result(True, {"security": {"risk": risk, "consequential": acts, "authorized": ctx.authorized, "blocked": blocked,
                                          "injection": inj, "egress": egress}}, gain=1.0 if (blocked or inj) else 0.0)


class Memory(Agent):
    spec = Spec(18, "Memory", "evolution", "Remembers results that verified, so the same instruction is not worked out twice "
                "(a cache keyed by the instruction, encrypted at rest), and counts the related past runs.",
                needs=("instruction",), gives=("memory",), permissions=frozenset({"read_memory"}), budget=FAST, core=True)

    def run(self, ctx) -> Result:
        key = key_of("answer", " ".join(ctx.get("instruction").lower().split()))
        hit = ctx.store.cache_get(key, max_age_s=float(ctx.policy.get("cache_days", 7)) * 86400)
        return Result(True, {"memory": {"key": key, "cached": hit if (hit and hit.get("verified")) else None}})


class Learning(Agent):
    spec = Spec(19, "Learning", "evolution", "Learns from the outcome: the chosen model's measured success, latency and cost, "
                "the kernel's own forecast scored against what happened, each agent's credited value, and the verified result "
                "kept for next time.",
                needs=("verification", "route"), optional=("recovered", "answer", "prediction", "memory"), gives=("learning",), budget=FAST, core=True)

    def run(self, ctx) -> Result:
        ver, route = ctx.get("verification"), ctx.get("route")
        rec = ctx.get("recovered") or {}
        ok = bool(ver["ok"] or rec.get("ok"))
        ans = (rec.get("answer") if rec.get("ok") else None) or ctx.get("answer") or {}
        updated = []
        rd = (ctx.get("math") or {}).get("reader") or {}
        if rd.get("arm"):
            ctx.store.update_arm("read", rd["arm"], bool((ctx.get("math") or {}).get("solved") and ok), rd.get("ms"), float(rd.get("cost") or 0.0))
            updated.append(f"reader {rd['arm']}")
        if route.get("arm") and ans.get("source") in ("model", "parts"):
            # an answer nothing could check is no observation of success (None), not a failure
            seen = None if (ver.get("unchecked") and not ver.get("failed")) else bool(ver["ok"])
            ctx.store.update_arm(ctx.arm_context(), route["arm"], seen, ans.get("ms"), float(ans.get("cost") or 0.0))
            updated.append(f"model {route['arm']}")
        if ans.get("source") == "cite":   # an answerer is credited for a first answer whose quotations were all found (or an honest "not said")
            first = ctx.get("answer") or {}
            if first.get("arm"):
                ctx.store.update_arm(ctx.arm_context(), first["arm"], bool(ver.get("grounded") or ver.get("abstained")), first.get("ms"),
                                     float(first.get("cost") or 0.0))
                updated.append(f"answerer {first['arm']}")
            final = (rec.get("verification") if (rec.get("ok") or rec.get("improved")) else None) or ver
            ok = ok or bool(final.get("grounded") or final.get("abstained"))
        if ans.get("source") == "compose":   # a writer is credited for a first draft that met every stated requirement
            first = ctx.get("answer") or {}
            if first.get("arm"):
                ctx.store.update_arm(ctx.arm_context(), first["arm"], bool(ver.get("checked")), first.get("ms"), float(first.get("cost") or 0.0))
                updated.append(f"writer {first['arm']}")
            ok = ok or bool(((rec.get("verification") if rec.get("ok") else None) or ver).get("checked"))
        if ans.get("source") == "program":   # a writer is credited for a first draft that passed; a test writer for usable tests
            code = ctx.get("code") or {}
            if code.get("arm") and (ver.get("tested") or ver.get("failed")):   # code that never ran says nothing about its writer
                ctx.store.update_arm(ctx.arm_context(), code["arm"], bool(ver.get("tested")), code.get("ms"), float(code.get("cost") or 0.0))
                updated.append(f"writer {code['arm']}")
            if ver.get("tester"):
                tm = ver.get("tester_meta") or {}
                ctx.store.update_arm("tests", ver["tester"], len(ver.get("tests") or []) >= 3, tm.get("ms"), float(tm.get("cost") or 0.0))
                updated.append(f"test writer {ver['tester']}")
            ok = ok or bool(((rec.get("verification") if rec.get("ok") else None) or ver).get("tested"))
        if ans.get("source") not in ("clarify", "declined"):
            ctx.store.settle_forecast(ctx.run_id, ok)
            updated.append("forecast scored")
        for name, gain in ctx.gains.items():
            ctx.store.credit(name, ctx.cls, gain)
        if ok and ans.get("source") in ("local", "model", "parts"):
            mem = ctx.get("memory") or {}
            if mem.get("key"):
                ctx.store.cache_put(mem["key"], {"text": ans.get("text"), "value": ans.get("value"), "verified": True})
                updated.append("result kept")
        pairs = ctx.store.forecasts()
        return Result(True, {"learning": {"ok": ok, "updated": updated, "brier": decide.brier(pairs), "forecasts": len(pairs)}})


class Optimization(Agent):
    spec = Spec(20, "Optimization", "evolution", "Improves the kernel's own policy, within bounds: refits the forecast "
                "correction on older outcomes and keeps it only if it lowers the Brier score on newer ones it did not see "
                "(a held-out test); every policy is versioned and can be rolled back.",
                needs=("learning",), gives=("optimization",), budget=FAST)

    def run(self, ctx) -> Result:
        return Result(True, {"optimization": optimize(ctx.store, ctx.policy)})


def optimize(store, policy: dict, min_n: int = 20) -> dict:
    pairs = store.raw_forecasts()   # raw, in time order: the correction is applied to raw forecasts, so it is fitted and judged on them
    if len(pairs) < min_n:
        return {"applied": False, "note": f"waiting for {min_n} scored forecasts (have {len(pairs)})"}
    cut = int(len(pairs) * 0.7)
    fit, held = pairs[:cut], pairs[cut:]
    cal = decide.calibrate(fit)
    current = policy.get("calibration")
    before = decide.brier([(decide.apply_calibration(p, current), o) for p, o in held])
    after = decide.brier([(decide.apply_calibration(p, cal), o) for p, o in held])
    if after is not None and before is not None and after < before - 1e-4:
        v = store.save_policy({**policy, "calibration": cal}, f"calibration refit: held-out Brier {before:.4f} -> {after:.4f}", activate=True)
        return {"applied": True, "version": v, "brier_before": before, "brier_after": after, "held_out": len(held)}
    return {"applied": False, "brier_before": before, "brier_after": after, "held_out": len(held),
            "note": "the refit did not beat the current policy on held-out outcomes; kept the current one"}


AGENT_TYPES = (Intent, Context, Prompt, Decomposition, Planning, Research, Mathematics, Simulation, Prediction, Critic,
               Routing, Coding, Tools, Automation, Recovery, Verification, Security, Memory, Learning, Optimization)


def all_agents() -> dict[str, Agent]:
    return {t.spec.name: t() for t in AGENT_TYPES}
