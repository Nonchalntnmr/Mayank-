"""An interface that follows what the person does and never changes behind their back. Checked against the app: the
form they choose (a button or a key, not the gesture tour's passes) is the one the field opens in next time, in the live
app only; and reaching for the architect's detail at a simpler depth (the twenty agents, a : command) three times
brings one suggestion of the architect depth, with a way to say no, never asked again whatever the answer."""
import re
from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard" / "mayank-app.js").read_text()


def fn(name):
    """The source of one top-level function of the app, up to the next top-level declaration."""
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


def test_the_form_you_choose_is_the_one_you_come_back_to():
    assert 'function chooseForm(form) { if (!STATIC && FORMS.includes(form)) localSet("mayank.form", form); }' in APP
    assert "setForm(b.dataset.form); chooseForm(b.dataset.form);" in APP and "setForm(FORMS[n - 1]); chooseForm(FORMS[n - 1]);" in APP
    assert APP.count("chooseForm(") == 3                                   # defined once, called from a button and a key only
    assert 'if (!STATIC) { const last = localGet("mayank.form", "human"); if (FORMS.includes(last)) S.form = last; }' in APP
    assert "const f = frameFor(S.form); R.camera.theta = 0.9;" in APP     # the opening flight frames that form


def test_the_architect_depth_is_suggested_once_and_never_imposed():
    sig = fn("architectSignal")
    assert 'if (STATIC || depth() === "architect" || localGet("mayank.adapt.asked", "") === "yes") return;' in sig
    assert "if (n < ADAPT_AT) return;" in sig and "const ADAPT_AT = 3;" in APP
    assert sig.index('localSet("mayank.adapt.asked", "yes")') < sig.index("toastChoice(")   # asked once, whatever the answer
    assert '["switch to architect", () => { localSet("mayank.depth", "architect"); applyDepth();' in sig
    assert '["keep this depth", () => toast("Kept. MAYANK will not ask again.", 2200)]' in sig
    assert 'renderKernel(); architectSignal("open the twenty agents"); };' in APP
    assert 'hideOut(); architectSignal("type commands"); return; }' in APP
