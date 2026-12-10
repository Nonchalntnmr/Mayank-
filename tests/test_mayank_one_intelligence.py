"""MAYANK's twenty agents read as one intelligence. Below the architect's depth a kernel run is told as what MAYANK
did, and every line of it comes from the run's own record (how it read the request, the plan it chose, the model
calls and confined code runs it made, each check and how it was made, the outcome), never from an agent merely having
run. Checked against the app and the kernel: every kind of request and every plan the kernel can choose has its plain
words, the story names no agent, and the twenty agents are one button away, and the architect's own view."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "pcim"
APP = (ROOT / "dashboard" / "mayank-app.js").read_text()
HTML = (ROOT / "dashboard" / "mayank.html").read_text()
AGENTS = (ROOT / "kernel" / "agents.py").read_text()
RUNTIME = (ROOT / "kernel" / "runtime.py").read_text()


def js_keys(name):
    block = APP[APP.index(f"const {name} = {{"):]
    block = block[:block.index("};")]
    return set(re.findall(r"\b([a-z_]+): \"", block))


def body(name):
    start = APP.index(f"function {name}(")
    return APP[start:APP.index("\n}\n", start) + 2]


def test_every_kind_of_request_the_kernel_reads_has_plain_words():
    classes = set(re.findall(r'"([a-z]+)"', re.search(r"^CLASSES = \(([^)]*)\)", AGENTS, re.M).group(1)))
    assert len(classes) >= 12 and classes <= js_keys("CLS_PLAIN"), classes - js_keys("CLS_PLAIN")


def test_every_plan_the_kernel_can_choose_has_plain_words():
    plans = set(re.findall(r'"name": "([a-z_]+)"', AGENTS)) | set(re.findall(r'"plan": "([a-z_]+)"', AGENTS + RUNTIME))
    assert {"local", "cite", "compose", "program", "model", "repair"} <= plans
    assert plans <= js_keys("PLAN_PLAIN"), plans - js_keys("PLAN_PLAIN")


def test_the_story_is_the_record_and_names_no_agent():
    story = body("kernelStory")
    for fact in ("x.cls", "x.plan || (run && run.plan)", "run.calls", "(run && run.code)", "x.checks", "x.status", "x.agents", "x.ms"):
        assert fact in story, fact
    names = re.findall(r"\b([A-Z][a-z]+)\b", re.search(r"^AGENT_TYPES = \(([^)]*)\)", AGENTS, re.M | re.S).group(1))
    assert len(names) == 20
    said = " ".join(re.findall(r"`([^`]*)`", story)) + " " + " ".join(re.findall(r'"([^"]*)"', story))
    assert not [n for n in names if re.search(rf"\b{n}\b", said)]       # no line is about an agent having merely run
    assert '"Used no model."' in story and "Asked a model ${calls} time" in story


def test_the_twenty_agents_are_one_button_away_and_the_architects_own_view():
    render = body("renderKernel")
    assert 'const story = depth() !== "architect" && !KER.agents;' in render
    assert "if (story) { el.innerHTML = kernelStory(r, run, rec);" in render
    assert 'id="kernel-agents">show the twenty agents</button>' in APP and 'id="kernel-story">back to what it did</button>' in APP
    depth = body("applyDepth")
    assert 'ab.textContent = arch ? "agents" : "what it did";' in depth
    assert "if (KER.open && KER.data) { KER.sig = \"\"; renderKernel(); }" in depth   # an open panel follows the depth
    assert "body.depth-human #agentsbtn" not in HTML
