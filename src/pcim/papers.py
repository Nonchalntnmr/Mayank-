"""New papers for a watched hypothesis, from OpenAlex (https://openalex.org): a free index of scholarly works in
every field, with abstracts.

A watch can also look at what is published (mayank.watch_papers). Once, the model writes a few search queries from
the hypothesis and its assumptions; the person sees them, because they are what goes to OpenAlex, and nothing else
does: no note, no record, no name. At each check, the works published since the last one that each query finds are
fetched, the ones nearest the hypothesis and its assumptions by the local embedder are kept (at most PER_CHECK), and
each is checked like a new note (pcim.watch.check): could it break the hypothesis, and does a note the person already
keeps answer it?

    qs = queries(ask, hypothesis, assumptions)
    works = fetch(q, since="2026-12-01")      # [{"id", "title", "abstract", "date", "venue", "doi", "url"}]
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

from .invalidate import _json

API = "https://api.openalex.org/works"
USER_AGENT = "ALTER research watch (+https://github.com/Nonchalntnmr/Mayank-)"
PER_QUERY = 10
PER_CHECK = 15
ABSTRACT_CHARS = 1500
# Without an API key OpenAlex allows 1000 credits a day per address and a search costs 10 (measured 2026-12-14 from
# its X-RateLimit headers): about 100 searches a day, so about 25 checks of a watch with 4 searches.
LIMIT_REACHED = "OpenAlex's free daily limit is used up (about 100 searches a day); the next check tries again"
UNREACHABLE = "OpenAlex could not be reached; the next check tries again"

QUERIES_SYSTEM = """You help a researcher watch the literature for new papers that could break their hypothesis. \
Write 2 to 4 short search queries (3 to 6 keywords each, no quotes or operators) for a scholarly search engine, aimed \
at new results on the hypothesis itself and on the assumptions it most depends on, including results that would \
contradict it. Reply with JSON only: {"queries": ["...", ...]}."""


def queries(ask, hypothesis: str, assumptions: list[dict]) -> tuple[list[str], float]:
    user = f"Hypothesis: {hypothesis}\n\nAssumptions it depends on:\n" + "\n".join(f"- {a['text']}" for a in assumptions[:8])
    text, cost = ask(QUERIES_SYSTEM, user)
    obj = _json(text) or {}
    out = []
    for q in obj.get("queries", []) if isinstance(obj, dict) else []:
        q = " ".join(str(q).replace('"', " ").split())[:120]
        if q and q.lower() not in {x.lower() for x in out}:
            out.append(q)
    return out[:4], cost or 0.0


def abstract(inverted: dict | None) -> str:
    """OpenAlex keeps an abstract as word -> positions; put it back in order."""
    if not inverted:
        return ""
    at = {}
    for word, places in inverted.items():
        for p in places:
            at[p] = word
    return " ".join(at[k] for k in sorted(at))


def _get(url: str, timeout: float = 20.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


LOOKBACK_DAYS = 45   # OpenAlex indexes a work days to weeks after its publication date


def window_start(since: str, last_check: str | None) -> str:
    """Where a check's search starts: the watch's start date, or LOOKBACK_DAYS before the last check if that is
    later. A search ranked by relevance over an ever-growing window would let older works crowd out new ones."""
    import datetime as dt
    if not last_check:
        return since
    try:
        back = (dt.datetime.fromisoformat(str(last_check)).date() - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    except ValueError:
        return since
    return max(since, back)


def fetch(query: str, since: str, n: int = PER_QUERY, get=_get) -> list[dict]:
    """The works OpenAlex's search ranks first for `query`, published on or after `since` (YYYY-MM-DD)."""
    params = {"search": query, "filter": f"from_publication_date:{since}", "per-page": str(n),
              "select": "id,title,publication_date,doi,primary_location,abstract_inverted_index"}
    data = get(f"{API}?{urllib.parse.urlencode(params)}")
    out = []
    for w in data.get("results", []):
        if not w.get("title"):
            continue
        src = ((w.get("primary_location") or {}).get("source") or {})
        doi = w.get("doi") or ""
        out.append({"id": "paper:" + str(w.get("id", "")).rsplit("/", 1)[-1], "title": " ".join(w["title"].split()),
                    "abstract": abstract(w.get("abstract_inverted_index"))[:ABSTRACT_CHARS],
                    "date": w.get("publication_date"), "venue": src.get("display_name") or "",
                    "doi": doi, "url": doi or str(w.get("id", ""))})
    return out


def as_note(work: dict) -> dict:
    """A work as a note for pcim.watch: its title and abstract, and where it was published."""
    text = work["title"] + (f". {work['abstract']}" if work["abstract"] else "")
    where = ", ".join(x for x in (work["venue"], work["date"]) if x)
    return {"id": work["id"], "text": text, "source": f"paper: {where}" if where else "paper"}
