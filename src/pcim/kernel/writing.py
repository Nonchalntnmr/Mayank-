"""Writing that is checked before it is trusted: the requirements a request states that a program can check.

A request such as "a product description in under 60 words, mention 'lifetime warranty', no exclamation marks"
carries requirements a program can check exactly. Models are unreliable at them, word and sentence counts above all.
This module reads them from the request (`requirements`), measures a text against them (`check`), and words the
prompts: the writer is told the requirements, and a draft that breaks one goes back with what was measured.

What is read, with its rule:
- **counts** of words, sentences, bullet points (or list items), lines and paragraphs: "at most / under / no more
  than / within N", "at least / more than N", "exactly N", "between A and B", and "a three-sentence email";
- **characters:** "under 200 characters";
- **each item** of a list or line no longer than N words;
- **phrases:** a quoted phrase or a hashtag to include ("mention 'late fees'"), and one to leave out ("without the
  word 'money'");
- **the ends:** the start ("starting with 'Hey'") and the end ("end with a question", "ending with the phrase '...'");
- **letters and symbols:** "all lowercase", "all caps", no exclamation marks, no emojis, no digits, no hashtags.

Phrasings that leave the number open are not read as requirements: "a 100-word bio" means about a hundred, so only a
short "six-word story" is taken as exact. A phrase must be in quotes (or be a hashtag) to be required or banned.

How things are counted, the same for every text:
- **words:** whitespace-separated pieces containing a letter or a digit;
- **sentences:** pieces ending in . ! or ?, plus a final piece without one;
- **items:** lines starting with -, *, • or "1." (or, with none of those, the non-empty lines);
- **paragraphs:** blocks separated by a blank line.
"""
from __future__ import annotations

import re
import unicodedata

_NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                   "fifteen sixteen seventeen eighteen nineteen twenty".split())}
N = r"(\d+|" + "|".join(_NUM) + r")"
_Q = r"(?:[\"“]([^\"”“\n]{1,80})[\"”]|(?<![A-Za-z0-9])['‘]([^'’‘\n]{1,80})['’](?![A-Za-z0-9]))"
_UNITS = {"words": "words", "word": "words", "sentences": "sentences", "sentence": "sentences", "bullet points": "items",
          "bullet point": "items", "bullets": "items", "bullet": "items", "items": "items", "item": "items", "points": "items",
          "lines": "lines", "line": "lines", "paragraphs": "paragraphs", "paragraph": "paragraphs", "characters": "chars",
          "character": "chars", "chars": "chars"}
_UNIT = r"(words?|sentences?|bullet points?|bullets?|items?|lines?|paragraphs?|characters?|chars)"
_AT_MOST = r"(?:at most|no more than|not more than|no longer than|not longer than|up to|within|a maximum of|maximum of|max(?:imum)?\.?|not exceeding)"
_BELOW = r"(?<!no )(?<!not )(?:under|fewer than|less than|below|shorter than)"
_AT_LEAST = r"(?:at least|no fewer than|no less than|no shorter than|not shorter than|not under|not below|a minimum of|minimum of)"
_ABOVE = r"(?<!no )(?<!not )(?:more than|over|longer than)"
_EMOJI = re.compile("[\U0001F000-\U0001FAFF]|[☀-➿⬀-⯿]️|[⌚⌛⏩-⏬⏰⏳◽◾"
                    "☔☕♈-♓♿⚓⚡⚪⚫⚽⚾⛄⛅⛎⛔⛪⛲"
                    "⛳⛵⛺⛽✅✊✋✨❌❎❓-❕❗➕-➗➰➿"
                    "⬛⬜⭐⭕]")   # emoji, not every symbol: a check mark, a star or a heart in plain text is not one
_TITLES = re.compile(r"(?:^|\s)(?:dr|mr|mrs|ms|prof|sr|jr|st|mt|rev|gen|col|capt|lt|sgt|no|vs)\.$", re.I)


def _quotes(text: str) -> list[str]:
    return [(a or b).strip() for a, b in re.findall(_Q, text) if (a or b).strip()]


def _n(s: str) -> int:
    return int(s) if s.isdigit() else _NUM[s.lower()]


def requirements(request: str) -> list[dict]:
    """The checkable requirements a request states, each once."""
    t = " ".join(request.split())
    lo = t.lower()
    out: list[dict] = []

    def add(r: dict) -> None:
        if r not in out:
            out.append(r)
    for m in re.finditer(rf"\bbetween\s+{N}\s+and\s+{N}\s+{_UNIT}\b", lo):
        u = _UNITS[m.group(3)]
        add({"kind": u, "op": ">=", "n": _n(m.group(1))})
        add({"kind": u, "op": "<=", "n": _n(m.group(2))})
    for m in re.finditer(rf"\b{N}\s+to\s+{N}\s+{_UNIT}\b", lo):
        u = _UNITS[m.group(3)]
        add({"kind": u, "op": ">=", "n": _n(m.group(1))})
        add({"kind": u, "op": "<=", "n": _n(m.group(2))})
    for m in re.finditer(rf"\bexactly\s+{N}\s+{_UNIT}\b", lo):
        add({"kind": _UNITS[m.group(2)], "op": "==", "n": _n(m.group(1))})
    for pat, op, d in ((_BELOW, "<=", -1), (_AT_MOST, "<=", 0), (_ABOVE, ">=", 1), (_AT_LEAST, ">=", 0)):
        for m in re.finditer(rf"\b{pat}\s+{N}\s+{_UNIT}\b", lo):
            before = lo[max(0, m.start() - 40): m.start()]
            if re.search(r"\b(?:each|every)\s+(?:\w+\s+){0,2}$", before) or re.search(r"\bthe\s+$", before):
                continue   # "each bullet under 10 words" is about items (read below); "the over 50 words rule" is a topic
            per = re.match(r"\s+(?:per|in each|each|a|for each)\s+(sentence|line|bullet|item|point|paragraph)\b", lo[m.end():])
            if per and _UNITS[m.group(2)] == "words":   # "five words per sentence" limits each sentence, not the whole text
                each = {"sentence": "sentence_words", "paragraph": "paragraph_words"}.get(per.group(1), "item_words")
                if op == "<=":
                    add({"kind": each, "op": "<=", "n": _n(m.group(1)) + d})
                continue
            add({"kind": _UNITS[m.group(2)], "op": op, "n": _n(m.group(1)) + d})
    # "in 60 words" is a ceiling; "in two sentences" is a count
    for m in re.finditer(rf"\bin\s+(?:just\s+|only\s+)?{N}\s+(?:short\s+|brief\s+)?{_UNIT}\b", lo):
        u = _UNITS[m.group(2)]
        add({"kind": u, "op": "<=" if u in ("words", "chars") else "==", "n": _n(m.group(1))})
    # "five words max", "30 words or fewer"
    for m in re.finditer(rf"\b{N}\s+{_UNIT}\s+(?:max(?:imum)?|or (?:fewer|less)|at most|tops)\b", lo):
        add({"kind": _UNITS[m.group(2)], "op": "<=", "n": _n(m.group(1))})
    # "a three-sentence email", "two short paragraphs", "3 bullet points", "a six-word story" (short word counts only)
    for m in re.finditer(rf"\b{N}[- ](?:short |brief |concise )?(sentence|paragraph|line|bullet|item)s?\b", lo):
        before = lo[max(0, m.start() - 14): m.start()]
        if not re.search(r"(?:exactly|between|and|to|than|most|least|under|over|within|in|of)\s+$", before) and not _topic(lo, m.start()):
            add({"kind": _UNITS[m.group(2)], "op": "==", "n": _n(m.group(1))})
    for m in re.finditer(rf"\b{N}[- ]word\b", lo):
        before = lo[max(0, m.start() - 14): m.start()]
        if _n(m.group(1)) <= 12 and not re.search(r"(?:than|most|least|under|over|within|exactly|in)\s+$", before) and not _topic(lo, m.start()):
            add({"kind": "words", "op": "==", "n": _n(m.group(1))})
    for m in re.finditer(rf"\b(?:numbered|bulleted|bullet)?\s*list\s+of\s+{N}\b", lo):   # "a numbered list of 7 study tips"
        add({"kind": "items", "op": "==", "n": _n(m.group(1))})
    for m in re.finditer(rf"\b{N}[- ]item\s+list\b", lo):
        add({"kind": "items", "op": "==", "n": _n(m.group(1))})
    # "5 tips for better sleep as bullet points", "five rules for a book club, as a bulleted list"
    for m in re.finditer(rf"\b{N}\s+(?:[\w'-]+,?\s+){{0,5}}?(?:as|in)\s+(?:a\s+)?(?:numbered\s+|bulleted\s+)?(?:list|bullet points|bullets)\b", lo):
        add({"kind": "items", "op": "==", "n": _n(m.group(1))})
    if re.search(r"\b(?:in|as)\s+(?:one|a single)\s+sentence\b|\bone[- ]sentence\b|\ba single sentence\b", lo):
        add({"kind": "sentences", "op": "==", "n": 1})
    if re.search(r"\b(?:in|as)\s+(?:one|a single)\s+paragraph\b|\ba single paragraph\b", lo):
        add({"kind": "paragraphs", "op": "==", "n": 1})
    for m in re.finditer(rf"\b(?:each|every)\s+(?:\w+\s+){{0,2}}?(?:{_BELOW}|{_AT_MOST})\s+{N}\s+words?\b", lo):
        op_below = re.search(_BELOW, m.group(0))
        add({"kind": "item_words", "op": "<=", "n": _n(m.group(m.lastindex)) - (1 if op_below else 0)})
    # phrases, quoted (the request's own spelling is kept). One rule for wanted and unwanted: what precedes the verb in its
    # own clause decides, so "doesn't include 'cheap'" leaves it out and "contains 'great' and doesn't contain 'bad'" splits
    for m in re.finditer(rf"\b(?P<verb>{_VERBS})\s+(?:the\s+|any\s+)?(?:exact\s+)?(?:word|phrase|term|words|phrases|terms|line)?\s*{_Q}"
                         rf"(?:\s*(?:,|and|or|nor)\s*{_Q})*", t, re.I):
        verb, before = m.group("verb").lower(), lo[max(0, m.start() - 40): m.start()]
        if verb == "with" and re.search(r"(?:start|starts|starting|begin|begins|beginning|end|ends|ending)\s+(?:it\s+)?$", before):
            continue   # "starting with 'Hey'" is about where the text starts, read below
        unwanted = verb in _UNWANTED or bool(re.search(_NEG, _clause(before)))
        for q in _quotes(m.group(0)):
            add({"kind": "exclude" if unwanted else "include", "text": q})
    for m in re.finditer(rf"\bbut not\s+(?:the\s+)?(?:word|phrase|term)?\s*{_Q}", t, re.I):
        for q in _quotes(m.group(0)):
            add({"kind": "exclude", "text": q})
    for m in re.finditer(r"\b(?P<verb>include|includes|including|add|with|use|uses|using|contain|contains|containing)\s+"
                         r"((?:the\s+)?(?:hashtags?\s+)?#\w+(?:(?:\s*,\s*|\s+and\s+|\s+)#\w+)*)", t, re.I):
        unwanted = bool(re.search(_NEG, _clause(lo[max(0, m.start() - 40): m.start()])))
        for tag in re.findall(r"#\w+", m.group(2)):
            add({"kind": "exclude" if unwanted else "include", "text": tag})
    if re.search(r"\b(?:no|without|avoid|don't use|do not use|never use)\s+(?:any\s+)?exclamation\s+(?:marks?|points?)\b", lo):
        add({"kind": "exclude", "text": "!"})
    if re.search(r"\b(?:no|without|avoid|don't use|do not use|never use)\s+(?:any\s+)?emojis?\b", lo):
        add({"kind": "no_emoji"})
    if re.search(r"\b(?:no|without|avoid|don't use|do not use)\s+(?:any\s+)?hashtags?\b", lo):
        add({"kind": "exclude", "text": "#"})
    if re.search(r"\b(?:no|without|avoid|using no|don't use|do not use)\s+(?:any\s+)?(?:digits|numerals|numbers)\b", lo):
        add({"kind": "no_digits"})
    for m in re.finditer(rf"\b(?:start|starts|starting|begin|begins|beginning)\s+with\s+(?:the\s+)?(?:words?|phrase|line)?\s*{_Q}", t, re.I):
        add({"kind": "starts", "text": _quotes(m.group(0))[0]})
    if re.search(r"\bend(?:s|ing)?\s+(?:it\s+)?with\s+a\s+question\b", lo):
        add({"kind": "ends", "text": "?"})
    if re.search(r"\bend(?:s|ing)?\s+(?:it\s+)?with\s+a\s+(?:period|full stop)\b", lo):
        add({"kind": "ends", "text": "."})
    for m in re.finditer(rf"\bend(?:s|ing)?\s+(?:it\s+)?with\s+(?:the\s+)?(?:words?|phrase|line|sentence)?\s*{_Q}", t, re.I):
        add({"kind": "ends", "text": _quotes(m.group(0))[0]})
    if re.search(r"\b(?:all|entirely|only)\s+(?:in\s+)?lower[- ]?case\b|\bin lower[- ]?case\b|\bno capital letters\b|\bwithout capital letters\b", lo):
        add({"kind": "lowercase"})
    if re.search(r"\b(?:all|entirely|only)\s+(?:in\s+)?(?:caps|capitals|capital letters|upper[- ]?case)\b|\bin all caps\b", lo):
        add({"kind": "uppercase"})
    return out


_ASK_TEXT = re.compile(r"^\s*(?:(?:hey|hi|ok|okay|so|please|pls)[\s,]+)*(?:can you\s+|could you\s+|would you\s+|i need you to\s+|i want you to\s+)?"
                       r"(?:please\s+)?(?:write|draft|compose|summari[sz]e|describe|explain|give|list|create|craft|rewrite|tell|make|prepare)\b", re.I)


def wants_text(text: str) -> bool:
    """A request to write something with requirements a program can check: "Draft a three-sentence email about the
    meeting" is writing, whatever its topic words (a meeting, interest, a return) suggest."""
    return bool(_ASK_TEXT.match(text)) and bool(requirements(text))


_VERBS = (r"mention|mentions|mentioning|include|includes|including|use|uses|using|contain|contains|containing|feature|features|featuring|"
          r"say|says|saying|with|avoid|avoids|avoiding|omit|omits|omitting|exclude|excludes|excluding|leave out|leaving out|without")
_UNWANTED = {"avoid", "avoids", "avoiding", "omit", "omits", "omitting", "exclude", "excludes", "excluding", "leave out", "leaving out", "without"}
_NEG = r"n't\b|\bnot\b|\bnever\b|\bno\b|\bwithout\b|\bavoid|\bfree (?:of|from)\b"


def _topic(lo: str, start: int) -> bool:
    """A count inside what the text is about ("a summary of the three-line fix", "our 10-word limit policy") is not a rule."""
    return bool(re.search(r"\b(?:of|about|on|regarding|describing|explaining|our|my|your|their|his|her|its)\s+(?:[\w'-]+\s+){0,2}$",
                          lo[max(0, start - 40): start]))


def _clause(before: str) -> str:
    """The words before a verb that are in its own clause: a comma, "and", "but" or a full stop starts a new one."""
    return re.split(r"[,.;:!?]|\band\b|\bbut\b|\bwhile\b|\bthen\b", before)[-1]


def describe(r: dict) -> str:
    k = r["kind"]
    if k in ("words", "sentences", "items", "lines", "paragraphs", "chars", "item_words", "sentence_words", "paragraph_words"):
        unit = {"words": "words", "sentences": "sentences", "items": "list items", "lines": "lines", "paragraphs": "paragraphs",
                "chars": "characters", "item_words": "words in each item", "sentence_words": "words in each sentence",
                "paragraph_words": "words in each paragraph"}[k]
        word = {"<=": "at most", ">=": "at least", "==": "exactly"}[r["op"]]
        return f"{word} {r['n']} {unit}"
    return {"include": lambda: f'include "{r["text"]}"', "exclude": lambda: f'leave out "{r["text"]}"',
            "starts": lambda: f'start with "{r["text"]}"', "ends": lambda: "end with a question mark" if r["text"] == "?" else f'end with "{r["text"]}"',
            "lowercase": lambda: "no capital letters", "uppercase": lambda: "all capital letters", "no_emoji": lambda: "no emojis",
            "no_digits": lambda: "no digits"}[k]()


def words(text: str) -> list[str]:
    return [w for w in text.split() if re.search(r"[A-Za-z0-9]", w)]


def sentences(text: str) -> list[str]:
    """Pieces ending in . ! or ?; a title ("Dr.") or a full stop followed by a small letter or a digit ("3 p.m. on") does not end one."""
    flat = " ".join(ln.strip() for ln in text.splitlines())
    out: list[str] = []
    for p in re.split(r"(?<=[.!?])[\"'”’)\]]*\s+", flat.strip()):
        if out and (_TITLES.search(out[-1]) or re.match(r"[a-z0-9]", p)):
            out[-1] += " " + p
        else:
            out.append(p)
    return [p for p in out if re.search(r"[A-Za-z0-9]", p)]


_BULLET = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+(\S.*)$")


def items(text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    marked = [m.group(1) for m in (_BULLET.match(ln) for ln in lines) if m]
    return marked or [ln.strip() for ln in lines]


def measure(r: dict, text: str) -> tuple[bool, str]:
    """Does `text` meet requirement `r`, and what was measured."""
    k = r["kind"]
    if k in ("words", "sentences", "items", "lines", "paragraphs", "chars"):
        n = {"words": lambda: len(words(text)), "sentences": lambda: len(sentences(text)),
             "items": lambda: len(items(text)) if any(_BULLET.match(ln) for ln in text.splitlines()) else 0,
             "lines": lambda: len([ln for ln in text.splitlines() if ln.strip()]),
             "paragraphs": lambda: len([p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]),
             "chars": lambda: len(text.strip())}[k]()
        ok = n <= r["n"] if r["op"] == "<=" else n >= r["n"] if r["op"] == ">=" else n == r["n"]
        unit = {"chars": "characters", "items": "list items"}.get(k, k)
        return ok, f"{n} {unit}"
    if k in ("item_words", "sentence_words", "paragraph_words"):
        parts = items(text) if k == "item_words" else sentences(text) if k == "sentence_words" else re.split(r"\n\s*\n", text.strip())
        longest = max((len(words(i)) for i in parts), default=0)
        unit = {"item_words": "item", "sentence_words": "sentence", "paragraph_words": "paragraph"}[k]
        return longest <= r["n"], f"the longest {unit} has {longest} words"
    low = " ".join(unicodedata.normalize("NFKC", text).lower().split())   # "！" is "!", and a line break is a space
    if k in ("include", "exclude"):
        p = " ".join(unicodedata.normalize("NFKC", r["text"]).lower().split())
        pat = re.escape(p)
        if re.match(r"\w", p):
            pat = r"(?<![a-z0-9])" + pat
        if re.search(r"\w$", p):
            pat += r"(?![a-z0-9])"   # whole words: "AI" is not in "maintain", "sale" not in "wholesale"
        hits = len(re.findall(pat, low))
        if k == "include":
            return hits > 0, "it is there" if hits else "it is missing"
        return hits == 0, "it is not there" if not hits else f"it appears {hits} time(s)"
    if k == "starts":
        head = text.lstrip(" \t\n\"'“‘*#_").lower()
        return head.startswith(r["text"].lower()), f'it starts "{text.strip()[:30]}"'
    if k == "ends":
        tail = text.rstrip().rstrip("\"'”’)*_ ")
        want = r["text"]
        ok = tail.endswith(want) if want in ("?", ".") else tail.lower().rstrip(".!?").endswith(want.lower().rstrip(".!?"))
        if want == "." and ok:
            ok = not tail.endswith("..")
        return ok, f'it ends "{tail[-30:]}"'
    if k == "lowercase":
        caps = sum(c.isupper() for c in text)
        return caps == 0, f"{caps} capital letter(s)"
    if k == "uppercase":
        small = sum(c.islower() for c in text)
        return small == 0, f"{small} lower-case letter(s)"
    if k == "no_emoji":
        n = len(_EMOJI.findall(text))
        return n == 0, f"{n} emoji character(s)"
    if k == "no_digits":
        n = len(re.findall(r"\d", text))
        return n == 0, f"{n} digit(s)"
    return False, f"unknown requirement {k}"


def check(reqs: list[dict], text: str) -> dict:
    results = []
    for r in reqs:
        ok, got = measure(r, text)
        results.append({"req": r, "what": describe(r), "ok": ok, "got": got})
    return {"ok": all(x["ok"] for x in results), "met": sum(x["ok"] for x in results), "n": len(results), "results": results}


def clean(reply: str | None) -> str:
    """The text itself: no code fence, no "Here's a...:" line before it, no quotation marks around all of it."""
    t = (reply or "").strip()
    t = re.sub(r"^```\w*\n(.*?)\n```$", r"\1", t, flags=re.S).strip()
    lines = t.splitlines()
    if len(lines) > 1 and lines[0].rstrip().endswith(":") and len(lines[0].split()) <= 12 and re.match(r"(?i)\s*(here|sure|certainly|of course|okay|ok)\b", lines[0]):
        t = "\n".join(lines[1:]).strip()
    if len(t) > 1 and t[0] in "\"“" and t[-1] in "\"”" and t.count('"') + t.count("“") + t.count("”") == 2:
        t = t[1:-1].strip()
    return t


TEXT_ONLY = "Reply with the text itself only: no title, preface or notes, and no quotation marks around it."


def write_prompt(request: str, reqs: list[dict]) -> str:
    listed = "".join(f"\n- {describe(r)}" for r in reqs)
    counted = (" (words are counted as whitespace-separated words; sentences end with . ! or ?; list items are lines starting with - or a number)"
               if any(r["kind"] in ("words", "sentences", "items", "item_words") for r in reqs) else "")
    return request + (f"\n\nThese requirements will be checked by a program{counted}:{listed}" if reqs else "") + "\n\n" + TEXT_ONLY


REWRITE_PROMPT = """Your text breaks requirements the request states. Write {k} different versions that meet every one of them, keeping what already works. A program will measure each version and keep one that passes.

Request: {request}

Your text:
{text}

What a program measured:
{broken}

Separate the versions with a line containing only ---. Reply with the versions only: no labels, preface or notes, and no quotation marks around them."""


def _delta(r: dict, got: str) -> str:
    """For a count, how far off it is, in the words a writer can act on: "remove 2 words"."""
    m = re.match(r"(\d+)", got)
    if not m or r["kind"] not in ("words", "sentences", "items", "lines", "paragraphs", "chars"):
        return ""
    have, want = int(m.group(1)), r["n"]
    unit = {"chars": "characters", "items": "list items"}.get(r["kind"], r["kind"])
    if (r["op"] in ("<=", "==")) and have > want:
        return f" (remove {'at least ' if r['op'] == '<=' else ''}{have - want} {unit})"
    if (r["op"] in (">=", "==")) and have < want:
        return f" (add {'at least ' if r['op'] == '>=' else ''}{want - have} {unit})"
    return ""


def rewrite_prompt(request: str, text: str, result: dict, k: int = 3) -> str:
    broken = "\n".join(f"- {x['what']}: it has {x['got']}{_delta(x['req'], x['got'])}" if x["req"]["kind"] in
                       ("words", "sentences", "items", "lines", "paragraphs", "chars") else f"- {x['what']}: {x['got']}"
                       for x in result["results"] if not x["ok"])
    return REWRITE_PROMPT.format(request=request, text=text, broken=broken, k=k)


_LABEL = re.compile(r"^\s*\**\s*(?:option|version|variant|alternative|rewrite)\s*\d+\s*[:.)]?\s*\**\s*", re.I)


def candidates(reply: str | None) -> list[str]:
    """The versions in a reply: split at lines of three or more dashes, each cleaned and stripped of a label."""
    out = []
    for part in re.split(r"(?m)^\s*-{3,}\s*$", reply or ""):
        lines = part.strip().splitlines()
        if lines and _LABEL.match(lines[0]):
            rest = _LABEL.sub("", lines[0], count=1).strip()
            lines = ([rest] if rest else []) + lines[1:]
        text = clean("\n".join(lines))
        if text:
            out.append(text)
    return out


def best(reqs: list[dict], texts: list[str]) -> tuple[str, dict] | None:
    """The version that meets the most requirements (the first, among equals)."""
    scored = [(t, check(reqs, t)) for t in texts]
    return max(scored, key=lambda x: x[1]["met"]) if scored else None
