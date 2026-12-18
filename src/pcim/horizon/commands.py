"""What the composer says about a /command it does not know."""
from __future__ import annotations

import difflib


def unknown(cmd: str, known) -> str:
    """"no command /hault; did you mean /halt?" Never a search: a mistyped /halt must not do something else quietly."""
    near = difflib.get_close_matches(cmd, sorted(known), n=2, cutoff=0.6)
    hint = f"; did you mean {' or '.join('/' + n for n in near)}?" if near else "; ? lists them"
    return f"no command /{cmd}{hint}"
