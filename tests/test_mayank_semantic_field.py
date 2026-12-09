"""MAYANK's field means what it shows: every visual property of a record carries one meaning, and the legend says it.
Checked against the app: a point's size is one function of how many relations it has, the same for every kind (it had
been a weight that meant confidence for a memory, mastery for a skill, and a fixed amount for each other kind); and
each clause of the legend's key is the code it describes: the colour tints, and the shader's boost."""
import re
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
APP = (DASH / "mayank-app.js").read_text()
GL = (DASH / "mayank-gl.js").read_text()


def body(name):
    start = APP.index(f"function {name}(")
    return APP[start:APP.index("\n}\n", start) + 2]


def reading():
    seg = APP[APP.index("const READING = "):]
    seg = seg[:seg.index(";")]                        # the constant's string pieces, joined (a slice: no nested pattern)
    return "".join(re.findall(r'"([^"]*)"', seg))


def test_size_is_one_function_of_relations_for_every_kind():
    size = body("entitySize")
    assert "const n = m.out[i].length + m.inn[i].length;" in size
    assert "return Math.min(SIZE_MAX, 0.55 + 0.42 * Math.log2(1 + n));" in size
    for other in ("kind", "weight", "status", "meta", "p_mastery"):        # nothing but the count decides it
        assert other not in size, other
    assert "eSize[i] = entitySize(m, i);" in APP


def test_more_relations_never_make_a_point_smaller_and_a_hub_is_capped():
    import math
    f = lambda n: min(2.3, 0.55 + 0.42 * math.log2(1 + n))                 # the same expression, in Python
    sizes = [f(n) for n in range(0, 200)]
    assert all(b >= a for a, b in zip(sizes, sizes[1:]))
    assert f(0) == 0.55 and abs(f(1) - 0.97) < 1e-9 and f(1000) == 2.3
    assert abs((f(4) - f(2)) - (f(8) - f(4))) < 0.05                       # each doubling adds about the same step


def test_the_legend_says_what_each_property_means_and_each_clause_is_the_code():
    key = reading()
    color = body("entityColor")
    assert "A point's colour is its kind" in key and "grad(PALETTES[palette], KIND_T[e.kind]" in color
    assert "its size how many relations it has" in key
    # brighter and larger: the shader's boost is activation and search (and the person's own selection and hover)
    assert "Brighter and larger: close to your search or thought, or in use now." in key
    assert "float boost = 1.0 + act * 1.6 + search * 1.2" in GL
    assert "Amber: against, or failed." in key and 'if (e.kind === "counter" || NEGATIVE.has(e.status)) c = mixc(c, ROSE, 0.62);' in color
    assert "Dimmed: replaced, retracted or closed." in key
    assert 'e.status === "superseded" || e.status === "closed" || e.status === "retracted"' in color
    assert "Whiter: held, verified, mastered or succeeded." in key
    assert '["held", "mastered", "succeeded", "verified", "supported"].includes(e.status)) c = mixc(c, IVORY, 0.25)' in color
    assert "Blue‑green: running." in key and 'if (e.status === "running") c = mixc(c, CYAN, 0.5);' in color
    leg = body("legend")
    assert '<div class="reading">${READING}</div>' in leg and '<div class="solid-dashed">Lines: solid' in leg
