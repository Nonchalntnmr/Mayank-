"""The one quiet line under the wordmark: which model answers, what this window has spent, what is switched.

Everything on it is read from state the window already holds (the pin, the last route, the receipts of the answers it
showed); nothing is estimated. Items are dropped from the right when the line does not fit."""
from __future__ import annotations


def status_items(app) -> list[str]:
    items: list[str] = []
    if app.pinned:
        items.append(f"model: {app.pinned.split(':')[-1]} (pinned)")
    else:
        chosen = ((app.session.turn.get("plan") or {}).get("chosen"))
        items.append("model: routing chooses" + (f" · last {str(chosen).split(':')[-1]}" if chosen else ""))
    if app.spent > 0:
        items.append(f"this sitting ${app.spent:.4f}")
    if app.lite or app.reduced:
        items.append("motion off")
    if app.discarding:
        items.append("an earlier call is still finishing")
    return items


def status_line(app, width: int) -> str:
    out = ""
    for it in status_items(app):
        nxt = it if not out else out + "  ·  " + it
        if len(nxt) > width:
            break
        out = nxt
    return out
