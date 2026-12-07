"""Release gate: does a branch add this machine's identifiers? Prints counts and locations, never values.

    PYTHONPATH=src python scripts/scan_identity.py [BASE] [--untracked]   # the diff against BASE
    PYTHONPATH=src python scripts/scan_identity.py --history [BASE] [--head REF]   # every commit in BASE..REF
    PYTHONPATH=src python scripts/scan_identity.py --tree [REF]   # every file of REF's tree, whole

Default BASE: origin/main. Default REF for --tree: HEAD.

The identifiers are read from this machine at run time, the same set the CLI identity probe uses:
- the account email and its local part, the account names, and the account and organization ids;
- $USER, the home path and the hostname;
- git's user.name and user.email.
So nothing personal has to be written into the repository to check for it.

Diff mode scans only the lines the diff adds. It answers "does the final tree add an identifier?".
`git diff` never shows a file git does not track yet. With --untracked, the scan also reads every
such file whole, minus ignored ones: what a goal created belongs to its diff (the pilot's C10).

History mode answers "would pushing this branch publish an identifier?". It scans three things.
1. Each commit's own added lines. Merges count only lines that differ from every parent, so a
   line is charged to the commit that introduced it.
2. Each commit message.
3. Every blob reachable from HEAD and not from BASE, read whole. This catches content no patch
   view shows.
4. Each commit's author and committer: pushing publishes them too. A rebase, for one, stamps the
   committer from the local git identity unless it is given another.

A blob that carries an identifier no more often than BASE's version of the same file does is
counted as inherited: that exposure is BASE's, and does not fail the scan.

Tree mode answers "what does this tree expose right now?". It reads every file of the tree at
REF whole, and nothing counts as inherited, so it also reports what the other modes leave to BASE:
run on `main`, it lists the files that already carry an identifier there. That is why the release
gates use the diff and history modes, and this one is for an audit of a published tree.

Besides markers(), the scan looks for the email domain, each name token (4+ letters), what is
left of $USER once a name token is removed, and the hostname's first label (6+ characters, without
`.local`), because hand-written grep patterns and shell prompts spell those out.

Author and committer lines are reported apart. git user.name and user.email are expected there,
since every commit carries its author.

Exits 1 if any identifier is found in content or messages; metadata alone does not fail it.
"""
from __future__ import annotations

import subprocess
import sys

from pcim.identity_scan import diff_scan
from pcim.identity_scan import git as _git
from pcim.identity_scan import markers  # noqa: F401  (rewrite_history.py reads it from here)
from pcim.identity_scan import marks as _marks


def _inherited(base: str, path: str, value: str) -> int:
    """How often BASE's version of PATH already contains VALUE (0 if BASE has no such path)."""
    r = subprocess.run(["git", "show", f"{base}:{path}"], capture_output=True)
    return r.stdout.decode("utf-8", errors="replace").lower().count(value) if r.returncode == 0 else 0


def scan_diff(base: str, untracked: bool = False) -> int:
    r = diff_scan(base, untracked)
    print(f"scanned {r.added} added lines against {base}"
          + (f", including {r.untracked_read} untracked file(s) read whole" if untracked else
             " (untracked files not read: --untracked reads them)"))
    if r.unreadable:
        print(f"  could not read: {', '.join(r.unreadable)}")
    for label in sorted(r.hits):
        where = f"   in: {', '.join(sorted(r.files.get(label, ())))}" if r.hits[label] else ""
        print(f"  {label:22} {r.hits[label]}{where}")
    return 1 if r.total else 0


def scan_history(base: str, head: str = "HEAD") -> int:
    marks = _marks()
    commits = _git("rev-list", "--reverse", f"{base}..{head}").split()
    content: dict[str, dict[str, set[str]]] = {}   # label -> commit -> files
    message: dict[str, set[str]] = {}               # label -> commits
    meta: dict[str, int] = {}                       # label -> commits whose author/committer match
    for sha in commits:
        who = _git("show", "-s", "--format=%an%n%ae%n%cn%n%ce", sha).lower()
        msg = _git("show", "-s", "--format=%B", sha).lower()
        patch = _git("show", "--format=", "--diff-merges=dense-combined", "--no-color", sha)
        current = None
        for line in patch.splitlines():
            if line.startswith("+++ "):
                current = line[6:] if line.startswith("+++ b/") else None
                continue
            if line.startswith("++") and current:          # a combined-diff line: '++' or '+ '/' +'
                low = line[2:].lower()
            elif line.startswith("+") and current:
                low = line[1:].lower()
            elif line.startswith(" +") and current:         # combined diff, added against one parent
                low = line[2:].lower()
            else:
                continue
            for label, value in marks.items():
                if value in low:
                    content.setdefault(label, {}).setdefault(sha, set()).add(current)
        for label, value in marks.items():
            if value in msg:
                message.setdefault(label, set()).add(sha)
            if value in who:
                meta[label] = meta.get(label, 0) + 1

    # every blob reachable from HEAD but not from BASE, read whole
    objs = _git("rev-list", "--objects", f"{base}..{head}").splitlines()
    blob_paths: dict[str, str] = {}
    for row in objs:
        parts = row.split(" ", 1)
        if len(parts) == 2:
            blob_paths[parts[0]] = parts[1]
    kinds = subprocess.run(["git", "cat-file", "--batch-check=%(objectname) %(objecttype)"],
                           input="\n".join(blob_paths), capture_output=True, text=True, check=True).stdout
    blobs = [ln.split()[0] for ln in kinds.splitlines() if ln.endswith(" blob")]
    blob_hits: dict[str, set[str]] = {}
    inherited: dict[str, set[str]] = {}
    for sha in blobs:
        data = subprocess.run(["git", "cat-file", "blob", sha], capture_output=True, check=True).stdout
        low = data.decode("utf-8", errors="replace").lower()
        for label, value in marks.items():
            n = low.count(value)
            if n:
                path = blob_paths[sha]
                # a file that already carries it on BASE, no more often, is BASE's exposure
                target = inherited if n <= _inherited(base, path, value) else blob_hits
                target.setdefault(label, set()).add(path)

    short = lambda s: s[:7]  # noqa: E731
    print(f"history of {base}..{head}: {len(commits)} commits, {len(blobs)} blobs new to the branch")
    failed = False
    for label in sorted(marks):
        c = content.get(label, {})
        m = message.get(label, set())
        b = blob_hits.get(label, set())
        print(f"  {label:22} content: {len(c)} commits   messages: {len(m)}   "
              f"blobs: {len(b)} (+{len(inherited.get(label, ()))} as on {base})   "
              f"author/committer: {meta.get(label, 0)}")
        for sha in sorted(c, key=commits.index):
            print(f"      {short(sha)} adds it in: {', '.join(sorted(c[sha]))}")
        for sha in sorted(m, key=commits.index):
            print(f"      {short(sha)} message")
        for path in sorted(b):
            print(f"      blob: {path}")
        failed |= bool(c or m or b or meta.get(label, 0))   # an author or committer is published with the commit
    return 1 if failed else 0


def _read_blobs(shas: list[str]) -> dict[str, bytes]:
    """Each blob's bytes, from one `git cat-file --batch` call."""
    out = subprocess.run(["git", "cat-file", "--batch"], input="".join(f"{s}\n" for s in shas).encode(),
                         capture_output=True, check=True).stdout
    blobs, i = {}, 0
    for sha in shas:
        nl = out.index(b"\n", i)
        size = int(out[i:nl].split()[2])  # "<sha> blob <size>", then the bytes and a newline
        blobs[sha] = out[nl + 1:nl + 1 + size]
        i = nl + 1 + size + 1
    return blobs


def scan_tree(ref: str = "HEAD") -> int:
    """Every file of REF's tree, read whole; nothing is counted as inherited."""
    if subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{tree}}"], capture_output=True).returncode:
        print(f"scan_identity: {ref} is not a commit or a tree", file=sys.stderr)
        return 2
    marks = _marks()
    files: list[tuple[str, str]] = []  # (path, blob); --full-tree: the whole tree, from any subfolder
    for row in _git("ls-tree", "-r", "-z", "--full-tree", ref).split("\0"):
        if row:
            meta, path = row.split("\t", 1)
            _mode, kind, sha = meta.split()
            if kind == "blob":  # a symlink is a blob holding its target; a submodule is not read
                files.append((path, sha))
    data = _read_blobs(sorted({sha for _, sha in files}))
    hits: dict[str, dict[str, int]] = {}  # label -> path -> occurrences
    for path, sha in files:
        low = data[sha].decode("utf-8", errors="replace").lower()
        for label, value in marks.items():
            n = low.count(value)
            if n:
                hits.setdefault(label, {})[path] = n
    print(f"tree of {ref}: {len(files)} files read whole (nothing counts as inherited, so this includes "
          "what BASE already exposes)")
    for label in sorted(marks):
        found = hits.get(label, {})
        print(f"  {label:22} {sum(found.values())}" + (f" in {len(found)} file(s)" if found else ""))
        for path in sorted(found):
            print(f"      {path}: {found[path]}")
    return 1 if hits else 0


def main(argv: list[str]) -> int:
    history = "--history" in argv
    tree = "--tree" in argv
    head = "HEAD"
    has_head = "--head" in argv
    if has_head:
        i = argv.index("--head")
        head = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    untracked = "--untracked" in argv
    if history and untracked:
        print("scan_identity: --untracked reads the working tree; it works with the diff mode only", file=sys.stderr)
        return 2
    rest = [a for a in argv if a not in ("--history", "--untracked", "--tree")]
    if tree:
        if history or untracked or has_head or len(rest) > 1:
            print("scan_identity: --tree takes one REF, and no --history, --head or --untracked", file=sys.stderr)
            return 2
        return scan_tree(rest[0] if rest else "HEAD")
    base = rest[0] if rest else "origin/main"
    return scan_history(base, head) if history else scan_diff(base, untracked)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
