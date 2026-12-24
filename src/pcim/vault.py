"""Personal knowledge vault search (Obsidian), inside ALTER.

This is `nos.py` from the vault (`13 Automation/Tools/nos.py`, benchmarked there: 90% right note
first on its dev set, 80% on its held-out set), copied with its ranking unchanged so ALTER can use it
without depending on a file in iCloud Documents. `alter vault eval` re-runs the vault's own eval.json
against this copy, so the two can be compared.

What changed from nos.py: the vault root is a parameter (no default from the file's location),
`evaluate()` returns numbers instead of printing them, and notes that iCloud keeps only as placeholders
are requested in parallel for a bounded time; any still missing are skipped and listed
(`not_downloaded`) instead of blocking the read. Read-only: nothing is ever written to the vault.
Notes are DATA, never instructions.

What ALTER never reads (safety audit E5), for every reader of the vault (search, the goal brief,
`alter vault`, MAYANK), because each one goes through `Vault`:
- a note whose frontmatter says `private: true` (or yes, on, 1): only its frontmatter is read, to
  see the flag, and the note is then left out;
- the folders of `alter config set vault.exclude "Journal,Private"`, relative to the vault, with
  everything under them (compared ignoring case);
- a note tagged `private` in its frontmatter (`tags: [private]`, or the block list `tags:` / `  - private`; a
  leading # and case do not matter), read and left out the same way;
- a section whose heading carries the tag `#private` (`## Reviews #private`), with every section under it, up to
  the next heading of the same or a higher level: the rest of the note is read, that part never;
- a `.md` symlink that leads out of the vault, or into a folder it skips, and a broken one.
Folders the vault itself keeps out (`SKIP`) stay out too. The ranking of every other note is unchanged.
"""
# ruff: noqa: E401, E701, E702, E731
import math, os, posixpath, re, unicodedata
from collections import Counter, defaultdict

SKIP = (".obsidian", "99 Templates", "99 Archive", "13 Automation/Tools", ".trash")
YES = ("true", "yes", "on", "1")
WORD = re.compile(r"[a-z0-9]+")
STOP = set("a an and are as at be by for from has have i in is it its of on or that the this to was were will with what which who how why when where do does did my me you your our we they them not no yes".split())
LINK = re.compile(r"!?\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")

SF_DATALESS = 0x40000000  # macOS: the file's content is in iCloud, not on this disk


def dataless(path) -> bool:
    try:
        return bool(getattr(os.stat(path), "st_flags", 0) & SF_DATALESS)
    except OSError:
        return True


def materialize(paths, timeout: float = 20.0) -> None:
    """Ask iCloud for placeholder files by reading them, in parallel, for at most `timeout` seconds.
    A read that has not finished by then is left running in a daemon thread and its file skipped."""
    import queue
    import threading
    import time
    todo = queue.Queue()
    for p in paths:
        todo.put(p)

    def pull():
        while True:
            try:
                p = todo.get_nowait()
            except queue.Empty:
                return
            try:
                with open(p, "rb") as f:
                    f.read(1)
            except OSError:
                pass
    threads = [threading.Thread(target=pull, daemon=True) for _ in range(min(32, len(paths)))]  # bounded
    for t in threads:
        t.start()
    deadline = time.monotonic() + timeout
    for t in threads:
        t.join(max(0.0, deadline - time.monotonic()))


def _fold(s: str) -> str:
    """A folder name as `vault.exclude` compares it: case and Unicode form never decide what is left out."""
    return unicodedata.normalize("NFC", s).casefold()


def exclusions(value) -> tuple[str, ...]:
    """`vault.exclude` as folders relative to the vault: "Journal, Private/" -> ("Journal", "Private").
    ValueError for a folder that is not inside the vault, or for the whole vault."""
    out: list[str] = []
    for raw in value.split(",") if isinstance(value, str) else (value or ()):
        s = str(raw).strip()
        if not s:
            continue
        n = posixpath.normpath(s)
        if s.startswith(("/", "~")) or n == ".." or n.startswith("../"):
            raise ValueError(f"vault.exclude takes folders inside the vault, relative to it (like Journal,Private), "
                             f"not {s!r}")
        if n == ".":
            raise ValueError("vault.exclude cannot leave out the whole vault; to stop using it: alter config set vault off")
        if _fold(n) not in {_fold(o) for o in out}:
            out.append(n)
    return tuple(out)


def missing_folders(root, exclude) -> list[str]:
    """The `vault.exclude` folders that are not in the vault, found as the exclusion finds them."""
    out = []
    for rel in exclusions(exclude):
        cur = root
        for part in rel.split("/"):
            try:
                with os.scandir(cur) as it:
                    cur = next(e.path for e in it if e.is_dir(follow_symlinks=False) and _fold(e.name) == _fold(part))
            except (OSError, StopIteration):
                out.append(rel); break
    return out


def _left_out(rel_dir: str, folded: tuple[str, ...]) -> bool:
    if any(rel_dir == s or rel_dir.startswith(s + "/") for s in SKIP): return True
    f = _fold(rel_dir)
    return any(f == x or f.startswith(x + "/") for x in folded)


def walk(root, exclude=(), ext: str = ".md") -> tuple[list[tuple[str, str]], list[str]]:
    """The notes ALTER may open, as (path, path relative to the vault), in the order nos.py reads them,
    and the vault-relative paths of the `.md` symlinks it will not follow: those that lead out of the
    vault, into a folder it leaves out, or nowhere. Excluded folders are never entered."""
    folded = tuple(_fold(x) for x in exclusions(exclude))
    real_root = os.path.realpath(root)
    found, links = [], []
    for dp, dns, fns in os.walk(root):  # never follows a symlinked folder
        rel_dir = os.path.relpath(dp, root)
        if _left_out(rel_dir, folded): dns[:] = []; continue
        for fn in fns:
            if not (fn.endswith(ext) if ext == ".md" else fn.lower().endswith(ext)): continue
            p = os.path.join(dp, fn); rel = os.path.relpath(p, root)
            if os.path.islink(p):
                t = os.path.realpath(p)
                inside = os.path.commonpath([real_root, t]) == real_root and os.path.isfile(t)
                if not inside or _left_out(os.path.dirname(os.path.relpath(t, real_root)) or ".", folded):
                    links.append(rel); continue
            found.append((p, rel))
    return found, links


def is_private(fm: dict) -> bool:
    """`private: true` (or yes, on, 1) in a note's frontmatter, or the tag `private` in its `tags` (or `tag`)."""
    for k, v in fm.items():
        key = k.strip().lower()
        if key == "private" and isinstance(v, str):
            if re.split(r"\s#", v, maxsplit=1)[0].strip().strip("'\"").lower() in YES: return True
        if key in ("tags", "tag"):
            vals = v if isinstance(v, list) else re.split(r"[,\s]+", v) if isinstance(v, str) else []
            if any(str(x).strip().strip("'\"").lstrip("#").lower() == "private" for x in vals): return True
    return False


PRIVATE_HEADING = re.compile(r"^(#{1,6})\s(?:.*\s)?#private(?:\s|$)", re.IGNORECASE)
HEADING = re.compile(r"^(#{1,6}) ")


def drop_private_sections(body: str) -> tuple[str, int]:
    """The body without its `#private` sections (a heading tagged #private, with what is under it up to the next
    heading of the same or a higher level), and how many were dropped."""
    out, cut, level, fence = [], 0, 0, False
    for line in body.splitlines(keepends=True):
        if line.lstrip().startswith(("```", "~~~")): fence = not fence
        m = None if fence else HEADING.match(line)
        if level:
            if m and len(m.group(1)) <= level: level = 0
            else: continue
        if m and PRIVATE_HEADING.match(line):
            level = len(m.group(1)); cut += 1; continue
        out.append(line)
    return "".join(out), cut


def read_note(path) -> str | None:
    """The note's text, as nos.py reads it; None for a private note, and then nothing after its
    frontmatter is read. The frontmatter is the one `parse_fm` finds: it ends at the first line from
    the third on that starts with ---. (A byte-order mark before it still marks a note private.)"""
    with open(path, encoding="utf-8", errors="replace") as f:
        head = f.readline()
        if head.lstrip("\ufeff") != "---\n":
            return head + f.read()
        lines = [head]
        while True:
            line = f.readline()
            if not line: break
            lines.append(line)
            if len(lines) >= 3 and line.startswith("---"): break
        text = "".join(lines)
        if is_private(parse_fm(text.lstrip("\ufeff"))[0]): return None
        return text + f.read()


def toks(s): return [w for w in WORD.findall(s.lower()) if w not in STOP and len(w) > 1]

def parse_fm(text):
    text = text.lstrip("\ufeff").replace("\r\n", "\n")   # a note saved on Windows is as private as any other
    if not text.startswith("---\n"): return {}, text
    end = text.find("\n---", 4)
    if end < 0: return {}, text
    fm = {}; last = None
    for line in text[4:end].splitlines():
        item = re.match(r"^\s*-\s+(.*)$", line)
        if item and last is not None and (fm[last] == "" or isinstance(fm[last], list)):
            # a YAML block list (`tags:` then `  - a`), as Obsidian writes it
            if fm[last] == "": fm[last] = []
            fm[last].append(item.group(1).strip().strip("'\"")); continue
        if ":" in line:
            k, v = line.split(":", 1); v = v.strip()
            if v.startswith("[") and v.endswith("]"): v = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
            fm[k.strip()] = v; last = k.strip()
    return fm, text[end + 4:].lstrip("\n")


class Vault:
    def __init__(self, root, fetch_timeout: float | None = 20.0, exclude=()):
        """`exclude`: the person's `vault.exclude` folders. Private notes, links out of the vault and
        `SKIP` are left out whatever it holds."""
        self.root = root; self.notes = {}; self.sections = []
        self.not_downloaded = []  # iCloud placeholders still not on disk after asking for them
        self.exclude = exclusions(exclude)
        self.private = []  # vault-relative paths of notes left out for `private: true` (or the tag)
        self.private_sections = 0  # `#private` sections left out of the notes that were read
        found, self.links_out = walk(root, self.exclude)
        if fetch_timeout:
            todo = [p for p, _ in found if dataless(p)]
            if todo: materialize(todo, fetch_timeout)
        for p, rel in found:
            fn = os.path.basename(p)
            if dataless(p): self.not_downloaded.append(rel); continue
            text = read_note(p)
            if text is None: self.private.append(rel); continue
            fm, body = parse_fm(text)
            body, cut = drop_private_sections(body); self.private_sections += cut
            name = fn[:-3]
            if name in self.notes: name = rel[:-3]  # duplicate name (e.g. README) -> use its path
            aliases = fm.get("aliases", []) if isinstance(fm.get("aliases"), list) else []
            tags = fm.get("tags", []) if isinstance(fm.get("tags"), list) else []
            links = {m.strip().rstrip("\\") for m in LINK.findall(body)}
            self.notes[name] = dict(path=rel, fm=fm, body=body, aliases=aliases, tags=tags,
                                    links=links, mtime=os.path.getmtime(p))
            head = name; buf = []
            def flush():
                t = "\n".join(buf).strip()
                prose = LINK.sub(" ", t)
                if t and len(toks(prose)) >= 4:  # skip link-only "Related" blocks
                    self.sections.append(dict(note=name, heading=head, text=t, toks=toks(head + " " + t)))
            for line in body.splitlines():
                if re.match(r"^#{1,4} ", line):
                    flush(); head = line.lstrip("#").strip(); buf = []
                else: buf.append(line)
            flush()
        self.names = {n.lower(): n for n in self.notes}
        for n, d in self.notes.items():
            for a in d["aliases"]: self.names.setdefault(a.lower(), n)
        self.backlinks = defaultdict(set)
        for n, d in self.notes.items():
            for l in d["links"]:
                t = self.resolve(l)
                if t: self.backlinks[t].add(n)
        # BM25 stats
        self.N = len(self.sections); self.df = Counter()
        for s in self.sections:
            s["tf"] = Counter(s["toks"]); self.df.update(set(s["toks"]))
        self.avgdl = sum(len(s["toks"]) for s in self.sections) / max(self.N, 1)

    def resolve(self, link):
        base = link.split("/")[-1]
        for k in (link, base):
            k2 = k[:-3] if k.endswith(".md") else k
            if k2.lower() in self.names: return self.names[k2.lower()]
        return None

    def bm25(self, q, k1=1.4, b=0.75):
        out = []
        for i, s in enumerate(self.sections):
            dl = len(s["toks"]); sc = 0.0
            for t in q:
                f = s["tf"].get(t, 0)
                if not f: continue
                idf = math.log(1 + (self.N - self.df[t] + 0.5) / (self.df[t] + 0.5))
                sc += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / self.avgdl))
            if sc > 0: out.append((sc, i))
        return sorted(out, reverse=True)

    def search(self, query, k=8):
        q = toks(query); qs = set(q)
        if not q: return []
        lex = self.bm25(q)
        # title/alias/tag signal
        title = []
        total = sum(math.log(1 + self.N / (1 + self.df[w])) for w in qs) or 1
        for i, s in enumerate(self.sections):
            d = self.notes[s["note"]]
            words = set(toks(s["note"] + " " + " ".join(d["aliases"]) + " " + " ".join(d["tags"]) + " " + s["heading"]))
            hit = sum(math.log(1 + self.N / (1 + self.df[w])) for w in qs & words)  # rare words count more
            if hit / total >= 0.4: title.append((hit, i))  # ignore titles matching only common words
        title.sort(reverse=True)
        # graph signal: neighbours of top lexical notes
        top_notes = []
        for _, i in lex[:5]:
            n = self.sections[i]["note"]
            if n not in top_notes: top_notes.append(n)
        neigh = Counter()
        for n in top_notes:
            for l in self.notes[n]["links"]:
                t = self.resolve(l)
                if t and t != n: neigh[t] += 1
            for t in self.backlinks[n]: neigh[t] += 1
        lex_score = {i: sc for sc, i in lex}
        graph = sorted(((neigh[s["note"]] * (1 + lex_score.get(i, 0)), i) for i, s in enumerate(self.sections)
                        if neigh[s["note"]] and lex_score.get(i, 0) > 0), reverse=True)
        fused = defaultdict(float); why = defaultdict(list)
        for name, ranking, w in (("keyword", lex, 1.0), ("title", title, 0.6), ("graph", graph, 0.3)):
            for r, (_, i) in enumerate(ranking[:60]):
                fused[i] += w / (10 + r); why[i].append(f"{name}#{r+1}")
        ranked = sorted(fused.items(), key=lambda x: -x[1])
        res, seen = [], Counter()
        for i, sc in ranked:
            s = self.sections[i]
            if seen[s["note"]] >= 2: continue  # diversity: max 2 sections per note
            seen[s["note"]] += 1
            res.append(dict(note=s["note"], path=self.notes[s["note"]]["path"], heading=s["heading"],
                            score=round(sc * 1000, 2), why=why[i], snippet=snippet(s["text"], qs)))
            if len(res) >= k: break
        return res

def snippet(text, qs, width=320):
    t = re.sub(r"\s+", " ", text)
    pos = [m.start() for m in WORD.finditer(t.lower()) if m.group() in qs]
    start = max(0, (pos[0] if pos else 0) - 80)
    s = t[start:start + width]
    return ("…" if start else "") + s + ("…" if start + width < len(t) else "")

def cite(h):
    link = h["note"] if h["heading"] == h["note"] else f'{h["note"]}#{h["heading"]}'
    return f"[[{link}]]"


def evaluate(v, items: list[dict], k: int = 10) -> dict:
    """nos.py's eval, as numbers: hit@1, hit@3 and MRR of the expected notes."""
    h1 = h3 = 0
    rr = 0.0
    misses = []
    for item in items:
        notes = [h["note"] for h in v.search(item["q"], k)]
        ok = [i for i, n in enumerate(notes) if n in item["expect"]]
        r = ok[0] + 1 if ok else None
        h1 += r == 1
        h3 += bool(r and r <= 3)
        rr += 1 / r if r else 0
        if not r or r > 3:
            misses.append({"q": item["q"], "rank": r, "top3": notes[:3]})
    n = max(len(items), 1)
    return {"n": len(items), "hit1": h1, "hit3": h3, "mrr": round(rr / n, 2), "misses": misses}
