"""MAYANK at three depths: human (the default) speaks in plain words, cognitive adds how the knowledge hangs together,
architect shows the system itself. Checked against the page and the app: the depth is chosen in "more" and kept; the
labels are plain unless the architect asks; every audit event ALTER writes has its plain phrase; the counts and the
instruments follow the depth; and the architect sees exactly what the page showed before."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASH = ROOT / "src" / "pcim" / "dashboard"
APP = (DASH / "mayank-app.js").read_text()
HTML = (DASH / "mayank.html").read_text()
PREFIXES = "task|goal|memory|claim|challenge|growth|run|project|note|model|plan|workspace|consent|autonomy|exchange|belief|debate"


def test_the_depth_is_chosen_and_kept_and_human_is_the_default():
    assert 'const DEPTHS = ["human", "cognitive", "architect"];' in APP
    assert 'localGet("mayank.depth", "human")' in APP and 'localSet("mayank.depth", b.dataset.d)' in APP
    row = HTML[HTML.index('id="depthrow"'):HTML.index('id="voicegrp"')]
    assert all(f'data-d="{d}"' in row for d in ("human", "cognitive", "architect"))
    assert "applyDepth(false);" in APP                                   # set while starting up, drawn once ready


def test_every_audit_event_alter_writes_has_a_plain_phrase():
    events = set()
    for f in (ROOT / "src" / "pcim").rglob("*.py"):
        events |= set(re.findall(rf'"((?:{PREFIXES})\.[a-z_]+)"', f.read_text()))
    table = APP[APP.index("const EVENT_PLAIN = {"):APP.index("const plainEvent =")]
    missing = sorted(e for e in events if f'"{e}"' not in table)
    assert not missing, missing
    assert "const plainEvent = e => EVENT_PLAIN[e] || " in APP           # and anything newer still reads as words


def test_labels_and_activity_are_plain_unless_the_architect_asks():
    assert '|| depth() !== "architect";' in APP and "plain ? plainTag(e, note, b)" in APP
    row = APP[APP.index("function tickerRow(ev, opts = {}) {"):APP.index("function ticker() {")]
    assert 'if (depth() === "architect") {' in row and "${ev.event}" in row and "plainEvent(ev.event)" in row
    assert "body:not(.depth-architect) .lab small { font-size: var(--t-data); letter-spacing: .02em; text-transform: none;" in HTML


def test_the_counts_and_the_instruments_follow_the_depth():
    line = APP[APP.index("function countsLine() {"):APP.index("function counts() {")]
    assert 'depth() === "human" ? `${f.entities.length} records`' in line and "structure points" in line
    # the agents are no longer out of the way at human depth: their panel tells the run there as what MAYANK did
    assert "body.depth-human #agentsbtn" not in HTML and "body:not(.depth-architect) #perfline" in HTML
    assert "body:not(.depth-architect) #inspector > .note.mono" in HTML  # a record's id is the architect's
