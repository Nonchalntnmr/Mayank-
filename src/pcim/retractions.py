"""Is a paper your notes rest on still standing? Retractions, expressions of concern and corrections, from Crossref.

Crossref (https://www.crossref.org) registers DOIs and, since 2023, carries the Retraction Watch database: each
work lists the notices that update it (`updated-by`: a retraction, an expression of concern, a correction…, with
its date and whether it came from Retraction Watch or the publisher). No key is needed and no model is called.

    dois = extract_dois(text)                       # {"10.1038/nature12968", …}, normalized
    found = check(dois)                             # {doi: {"status": "retracted", "notices": [...], "title": ...}}

Only DOIs leave the computer, in batches (one request per BATCH DOIs), and only when the person turned the
check on (mayank.retractions_on). A DOI with no notice is absent from `found`.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

API = "https://api.crossref.org/works"
USER_AGENT = "ALTER research watch (+https://github.com/Nonchalntnmr/Mayank-)"
BATCH = 40

# Crossref update types, worst first. Anything else (an addendum, a new version) is not a reason to alert.
STATUS = {"retraction": "retracted", "withdrawal": "retracted", "removal": "retracted",
          "expression_of_concern": "concern", "correction": "corrected", "erratum": "corrected",
          "corrigendum": "corrected"}
RANK = {"retracted": 3, "concern": 2, "corrected": 1}

# A DOI as people write it: in text, in a reference list, in a doi.org link. Trailing punctuation is not part of it.
_DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>\]\[{}|\\^`]+)", re.IGNORECASE)
_TRAIL = ".,;:)"


def normalize(doi: str) -> str:
    d = doi.strip()
    d = re.sub(r"^(?:https?://)?(?:dx\.)?doi\.org/", "", d, flags=re.IGNORECASE)
    d = re.sub(r"^doi:\s*", "", d, flags=re.IGNORECASE)
    while d and d[-1] in _TRAIL:
        if d[-1] == ")" and d.count("(") >= d.count(")"):      # 10.1016/S0140-6736(97)11096-0 keeps its ")"
            break
        d = d[:-1]
    return d.lower()


def extract_dois(text: str) -> set[str]:
    """Every DOI in a text, normalized (lowercase, no URL prefix, no trailing punctuation). PDF text can break a
    DOI across a line ("10.1038/nat-\\nure12968"); hyphenated breaks are rejoined before matching."""
    t = str(text or "")
    t = re.sub(r"\b(10\.\d*)-\n([\d/])", r"\1\2", t)              # broken in the prefix: "10.274-" / "1/4740"
    t = re.sub(r"(10\.\d{4,9}/\S*?)-\n(\S)", r"\1\2", t)          # broken after the "/"
    return {normalize(m.group(1)) for m in _DOI.finditer(t)} - {""}


PAUSE = 1.1     # Crossref's public pool allows one request a second, one at a time (its X-Rate-Limit headers)


def _get(url: str, timeout: float = 30.0) -> dict:
    """One request; on 429 (too many requests), wait what Crossref asks (at most 30 s) and try once more."""
    import time
    import urllib.error
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in (0, 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt:
                raise
            try:
                wait = float(e.headers.get("Retry-After") or 5)
            except ValueError:
                wait = 5.0
            time.sleep(min(30.0, max(1.0, wait)))
    raise RuntimeError("unreachable")


def _verdict(item: dict) -> dict | None:
    notices = []
    for u in item.get("updated-by") or []:
        st = STATUS.get(str(u.get("type", "")).lower())
        if not st:
            continue
        date = "-".join(f"{x:02d}" if i else str(x) for i, x in enumerate(((u.get("updated") or {}).get("date-parts") or [[]])[0]))
        notices.append({"status": st, "type": u.get("type"), "label": u.get("label") or u.get("type"),
                        "notice": normalize(u.get("DOI") or ""), "date": date, "source": u.get("source") or ""})
    if not notices:
        return None
    seen, uniq = set(), []
    for n in sorted(notices, key=lambda n: (-RANK[n["status"]], n["date"])):
        key = (n["type"], n["notice"])
        if key not in seen:            # Retraction Watch and the publisher often both report the same notice
            seen.add(key)
            uniq.append({**n, "sources": sorted({m["source"] for m in notices if (m["type"], m["notice"]) == key})})
    return {"status": uniq[0]["status"], "notices": uniq, "title": " ".join(((item.get("title") or [""])[0]).split())}


def check(dois, get=_get) -> dict[str, dict]:
    """{doi: verdict} for every DOI with a retraction, expression of concern or correction. Raises OSError (or
    ValueError on a reply that is not JSON) if Crossref cannot be reached; the caller tries again later."""
    todo = sorted({normalize(d) for d in dois} - {""})
    out: dict[str, dict] = {}
    import time
    for i in range(0, len(todo), BATCH):
        if i and get is _get:
            time.sleep(PAUSE)
        chunk = todo[i:i + BATCH]
        params = {"filter": ",".join(f"doi:{d}" for d in chunk), "rows": str(len(chunk)),
                  "select": "DOI,title,updated-by"}
        data = get(f"{API}?{urllib.parse.urlencode(params)}")
        for item in (data.get("message") or {}).get("items") or []:
            v = _verdict(item)
            if v:
                out[normalize(item.get("DOI") or "")] = v
    return out
