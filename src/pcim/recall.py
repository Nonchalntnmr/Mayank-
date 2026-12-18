"""One retrieval path for long-term memory, shared by every caller (docs/omega/04_memory.md).

`TemporalMemory.search` stays the raw primitive (cosine over sealed vectors). `recall` wraps it so that
every caller gets the same answer to four questions the primitive leaves open:

- *Which rows?* Current ones, unless the caller asks for history. A superseded row never outranks the
  row that replaced it by default.
- *Where did it come from?* Each result carries trust, source, dates, effective confidence, whether it is
  conflicted (and with what) and, in history, what superseded it.
- *How old is too old?* One decay rule (`memory.decay_factor`): constraints, pinned items and things the
  person said do not decay; episodes and inferred items do, as a gentle tie-breaker (a perfect match is
  still found).
- *Does the lexical embedder get any help?* With an embedder that is only lexical (`planned_retrieval`
  False) cosine is fused with an IDF-weighted content-word overlap. A semantic embedder is left alone: the
  fusion measurably hurt it.

`compact` shortens a chosen context before it is rendered for a model: it folds near-duplicates (on by default)
and, only when asked, drops weakly related items. It never drops a pinned item or a constraint and never deletes
a memory.

The weights here (0.7/0.3 decay blend, 0.25 lexical weight, 0.8 fold, relevance 0.25) are proposals set
before the labelled set was scored; see experiments/recall/README.md for what was measured and how.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import math
import os

import numpy as np

from .memory import decay_factor, effective_confidence
from .types import MemoryItem, utcnow

DECAY_BLEND = 0.3        # score = sim * (1 - DECAY_BLEND + DECAY_BLEND * decay)
LEXICAL_WEIGHT = 0.25    # only for an embedder that is lexical
FOLD_COS = 0.8
KEEP_RELEVANCE = 0.25
KEEP_TOP = 8


@dataclasses.dataclass
class Recall:
    item_id: str
    text: str
    kind: str
    score: float
    similarity: float
    effective_confidence: float
    trust: str
    source: str
    recorded_at: str
    valid_from: str
    conflicted: bool = False
    conflicts_with: tuple[str, ...] = ()
    superseded_by: str | None = None
    current: bool = True
    shared_words: tuple[str, ...] = ()

    def provenance(self) -> dict:
        """What a caller shows next to the text."""
        return {"trust": self.trust, "source": self.source, "recorded_at": self.recorded_at,
                "valid_from": self.valid_from, "confidence": self.effective_confidence,
                "conflicted": self.conflicted, "conflicts_with": list(self.conflicts_with),
                "superseded_by": self.superseded_by, "current": self.current}


def _words(text: str) -> set[str]:
    from .mayank import content_words   # late: mayank imports a great deal
    return content_words(text)


def _conflict_map(ci, uid: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    try:
        rows = ci.store.list_conflicts(uid, status="open")
    except Exception:
        return out
    for c in rows:
        out.setdefault(c["item_a"], []).append(c["item_b"])
        out.setdefault(c["item_b"], []).append(c["item_a"])
    return out


def recall(ci, uid: str, query: str, k: int = 8, now: dt.datetime | None = None,
           include_history: bool = False, lexical: bool | None = None) -> list[Recall]:
    """The `k` records nearest `query`, with provenance. `include_history` also returns superseded rows
    (retracted ones never come back). `lexical` forces the lexical fusion on or off; the default follows the
    embedder."""
    query = " ".join(str(query or "").split())[:300]
    ids, mat = ci.memory.embeddings(uid)
    if not query or mat is None:
        return []
    now = now or utcnow()
    if include_history:
        pool = {i.id: i for i in ci.memory.all(uid) if i.status == "active"}
    else:
        pool = {i.id: i for i in ci.memory.current(uid, now)}
    rows = [(j, pool[i]) for j, i in enumerate(ids) if i in pool]
    if not rows:
        return []
    q = np.asarray(ci.embedder.embed([query])[0], dtype=np.float32)
    sims = mat[[j for j, _ in rows]] @ q
    qwords = _words(query)
    if lexical is None:
        lexical = not getattr(ci.embedder, "planned_retrieval", True)
    hays = [_words(it.content) for _, it in rows]
    lex = np.zeros(len(rows))
    if lexical and qwords:
        df: dict[str, int] = {}
        for h in hays:
            for w in h:
                df[w] = df.get(w, 0) + 1
        n = len(hays)

        def idf(w: str) -> float:
            return math.log(1 + n / df.get(w, 0.5))
        total = sum(idf(w) for w in qwords) or 1.0
        lex = np.array([sum(idf(w) for w in qwords & h) / total for h in hays])
    conflicts = _conflict_map(ci, uid)
    scored = []
    for (_, it), s, lx, h in zip(rows, sims, lex, hays):
        base = float(s) + LEXICAL_WEIGHT * float(lx)
        # a negative similarity must not be made less negative by decay: only scale a positive one
        score = base * (1 - DECAY_BLEND + DECAY_BLEND * decay_factor(it, now)) if base > 0 else base
        scored.append((score, float(s), it, sorted(qwords & h)))
    scored.sort(key=lambda t: (-t[0], t[2].id))
    out = []
    for score, sim, it, shared in scored[:max(1, k)]:
        out.append(Recall(
            item_id=it.id, text=it.content, kind=it.kind, score=round(score, 4), similarity=round(sim, 4),
            effective_confidence=round(effective_confidence(it, now), 3), trust=it.trust.value, source=it.source,
            recorded_at=it.recorded_at.isoformat(), valid_from=it.valid_from.isoformat(),
            conflicted="conflicted" in it.flags or it.id in conflicts, conflicts_with=tuple(conflicts.get(it.id, ())),
            superseded_by=it.superseded_by, current=it.is_current(now), shared_words=tuple(shared[:4])))
    return out


def compact(chosen: list[MemoryItem], emb: dict[str, np.ndarray], anchors: np.ndarray,
            band: tuple[float, float] = (0.2, 0.8), fold_cos: float = FOLD_COS,
            keep_relevance: float = KEEP_RELEVANCE, keep_top: int = KEEP_TOP, drop: bool | None = None) -> tuple[list[MemoryItem], dict]:
    """Shorten a chosen context. Returns (kept, report). `anchors` are the task and planned-search embeddings
    (rows); an item's relevance is its best cosine to any of them, mapped through the embedder's band.

    1. Pinned items and constraints are always kept and never folded.
    2. Another item folds into an earlier same-kind item whose cosine exceeds `fold_cos` (the higher trust, then
       the newer, is the one kept); `report["folded"]` maps the kept id to the ids folded into it.
    3. Of the rest, an item is kept if its relevance reaches `keep_relevance` or it is among the `keep_top`
       most relevant. Step 3 is OPT-IN: `drop=True`, or `drop=None` with PCIM_COMPACT_DROP=1 in the environment.
       By default only step 2 (folding) runs: with MiniLM step 3 cut relevant records present from 1.000 to 0.935, and
       on a lexical embedder it removed half of them (experiments/recall/README.md).
    Order of `chosen` is preserved. Nothing is deleted from memory: this only decides what is sent."""
    if not chosen:
        return [], {"folded": {}, "dropped": [], "in": 0, "out": 0}
    anchors = np.atleast_2d(anchors) if anchors is not None and len(anchors) else None
    if drop is None:
        drop = os.environ.get("PCIM_COMPACT_DROP") == "1"
    lo, hi = band
    rel: dict[str, float] = {}
    for it in chosen:
        v = emb.get(it.id)
        if v is None or anchors is None:
            rel[it.id] = 1.0   # nothing to judge by: keep
        else:
            rel[it.id] = float(np.clip((float(np.max(anchors @ v)) - lo) / (hi - lo), 0.0, 1.0))
    standing = {it.id for it in chosen if it.pinned or it.kind == "constraint"}
    order = sorted((it for it in chosen if it.id not in standing),
                   key=lambda it: (-it.trust.rank, -it.valid_from.timestamp(), it.id))
    kept_ids = set(standing)
    folded: dict[str, list[str]] = {}
    survivors: list[MemoryItem] = []
    for it in order:
        v = emb.get(it.id)
        home = None
        if v is not None:
            for s in survivors:
                sv = emb.get(s.id)
                if s.kind == it.kind and sv is not None and float(sv @ v) > fold_cos:
                    home = s
                    break
        if home is not None:
            folded.setdefault(home.id, []).append(it.id)
        else:
            survivors.append(it)
    ranked = sorted(survivors, key=lambda it: (-rel[it.id], it.id))
    top = {it.id for it in ranked[:keep_top]}
    dropped = []
    for it in survivors:
        if not drop or rel[it.id] >= keep_relevance or it.id in top:
            kept_ids.add(it.id)
        else:
            dropped.append(it.id)
    kept = [it for it in chosen if it.id in kept_ids]
    return kept, {"folded": folded, "dropped": dropped, "in": len(chosen), "out": len(kept)}
