"""MAYANK's type can be read at every size. Checked against the page and the app: one scale, whose every step grows
with the window; nothing that is read set under 11 px (capitals) or 12 px (ordinary case); the field's labels
measured from that stylesheet rather than from sizes of their own, so the boxes the layout keeps apart are the boxes
drawn; and the key to the network's lines placed under the live status, where no label may cover it."""
import re
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
HTML = (DASH / "mayank.html").read_text()
APP = (DASH / "mayank-app.js").read_text()
CSS = HTML[HTML.index("<style>"):HTML.index("</style>")]


def fn(name):
    """The source of one top-level function of the app, up to the next top-level declaration."""
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


def args(call):
    """The arguments of a call, given the text just after its opening parenthesis (nested calls kept whole)."""
    out, depth, cur = [], 0, ""
    for ch in call:
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return out + [cur.strip()]


def scale():
    """Each step of the type scale: (floor, ceiling) in px, read from its clamp()."""
    root = CSS[CSS.index(":root {"):]
    root = root[:root.index("}")]
    steps = {}
    for name in ("label", "data", "name", "zone", "small", "body", "title"):
        decl = root[root.index(f"--t-{name}: clamp("):]
        decl = decl[:decl.index(";")]
        sizes = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)px", decl)]
        assert "100vw" in decl, decl                             # it grows with the window
        steps[name] = (sizes[0], sizes[-1])
    return steps


def test_every_step_of_the_scale_grows_with_the_window_from_a_readable_floor():
    s = scale()
    assert s["label"][0] >= 11 and s["zone"][0] >= 11           # capitals, with tracking
    assert min(s[k][0] for k in ("data", "name", "small")) >= 12 and s["body"][0] >= 13 and s["title"][0] >= 16
    assert all(hi > lo for lo, hi in s.values())


def test_nothing_that_is_read_is_set_under_the_floor():
    small = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
        for decl in re.findall(r"font(?:-size)?:\s*([^;]+)", body):
            px = re.search(r"(\d+(?:\.\d+)?)px", decl)
            if px and "var(--t-" not in decl and float(px.group(1)) < 11:   # a step of the scale is at least its floor
                small.append((sel.strip().splitlines()[-1], decl.strip()))
    assert small == [("#legendtoggle .chev", "9px")], small    # a mark (the legend's ▲), not text to read
    assert ".zone small { display: block; font-size: var(--t-data);" in CSS           # was 8.5 px
    assert "body:not(.depth-architect) .lab small { font-size: var(--t-data);" in CSS  # was 11.5 px
    assert "svg.rel text { fill: rgba(239, 232, 219, .78); font: 12px var(--sans); }" in CSS
    phone = CSS[CSS.index("@media (max-width: 800px)"):]
    assert "svg.rel text { font-size: 14px; }" in phone        # drawn narrower than its 340 units there: 12 px on the screen
    forms = phone[phone.index("#forms button { flex: none;"):].split("}")[0]
    assert "font-size" not in forms                                                  # no 9.5 px of its own any more


def test_the_field_labels_are_measured_from_the_stylesheet():
    lt = fn("labelType")
    assert "getComputedStyle(el).fontSize" in lt and "offsetHeight" in lt and "probe.remove();" in lt
    assert lt.count('class="zone at keep"') == 2 and lt.count('class="zone at tight keep"') == 2   # a phone hides zones not kept: 0 px tall
    assert 'b.contains("depth-architect")' in lt and "innerWidth" in lt          # measured again when either changes
    lab = fn("renderLabels")
    assert "T = labelType()" in lab
    assert "textW(name, big ? T.bigName : T.name)" in lab and "textW(T.tagCaps ? small1.toUpperCase() : small1, T.tag, T.tagEm)" in lab
    assert "textW(z.text.toUpperCase(), Z.px, Z.em)" in lab and "(z.sub ? Z.hSub : Z.h) + 2" in lab
    sizes = [args(call)[1] for call in lab.split("textW(")[1:]]
    assert len(sizes) == 6 and not any(x[:1].isdigit() for x in sizes), sizes   # no size of its own left in the layout
    assert "textW(deep, T.deepPx)" in lab and "deepH: deepEl.offsetHeight" in lt   # close in, the third line too


def test_the_key_to_the_lines_sits_under_the_status_and_no_label_covers_it():
    assert "LAB.keyTop = 14 + Math.max(176, ...[\"#status\", \"#ticker\"]" in fn("labelAvoid")
    lab = fn("renderLabels")
    assert "if (keyed) avoid.push({ x: 20, y: LAB.keyTop - 4," in lab
    assert '`<div class="key" style="top:${Math.round(LAB.keyTop)}px">' in lab
    rule = CSS[CSS.index(".key { position: absolute;"):]
    assert "top:" not in rule[:rule.index("}")]                  # placed by the code, not at 176 px under the status


def test_a_phone_keeps_the_demonstration_badge_clear_of_the_status_buttons():
    phone = CSS[CSS.index("@media (max-width: 800px)"):]
    assert "#demo { top: 104px;" in phone                         # the status and its buttons end at about 93 px
