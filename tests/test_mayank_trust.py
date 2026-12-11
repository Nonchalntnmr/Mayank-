"""MAYANK's trust and wording: what the page says about itself is what is true, in words a person can follow. Checked
against the page: one headline number for a belief with the others explained (and the system's own at the architect
depth); the public replay shown as a replay, never as live work; no developer wording at the human depth, and a model
call always said to be one; search that does not show raw scores; a public build that does not offer what it cannot do;
and a tour whose numbers are the screen's."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
APP = (DASH / "mayank-app.js").read_text()
HTML = (DASH / "mayank.html").read_text()


def fn(name: str) -> str:
    return re.search(rf"\n(?:async )?function {name}\(.*?\n\}}", APP, re.S).group(0)


def test_a_belief_has_one_headline_number_and_the_others_are_explained():
    nums = fn("beliefNumbers")
    assert '<div class="bnum"><b>${whole(eff)}</b>' in nums                       # the one headline, the one the label shows
    for said in ("You said", "The evidence you accepted moves that to", "which brings it to", "what the other numbers mean"):
        assert said in nums, said
    assert "A model's suggestion does not count until you accept it." in nums
    chips = re.search(r'<div class="bnum arch-only"[^\n]*', nums).group(0)
    assert "effective ${pct(eff)}" in chips and "own ${pct(own)}" in chips and "you said ${pct(said)}" in chips   # the system's own, kept
    assert "body:not(.depth-architect) #inspector .arch-only { display: none; }" in HTML      # shown to the architect only
    assert "beliefNumbers(b)" in fn("beliefPanel")


def test_the_jargon_is_explained_or_kept_for_the_architect():
    assert "<b>Brier</b> is a score for how far your confidence was from what happened" in APP and "Lower is better." in APP
    assert "(Bayesian knowledge tracing)" not in APP.replace('(The estimate is Bayesian knowledge tracing.)', "")
    assert 'depth() === "architect" ? " (The estimate is Bayesian knowledge tracing.)"' in APP
    assert "is in the most (" not in APP and "clashes with the most others" in APP


def test_the_public_replay_is_shown_as_a_replay_not_as_live_work():
    loop = fn("replayLoop")
    assert "replay of recorded demonstration activity, played in a loop" in loop and "replay of recorded demo activity" in loop and "recorded_at" not in loop   # no date that looks like today
    assert '$("#livedot").classList.remove("on")' in loop                         # not the green of a live feed
    assert "sample: true" in loop and "sampleAt" in loop
    row = fn("tickerRow")
    assert row.index("opts.sample") < row.index("toLocaleTimeString")             # a replay row never shows a clock time
    assert "replay ${Math.floor(s / 60)}" in APP and "a sample note" in APP       # and not a test artefact's file name
    assert "if (STATIC) return" in fn("when") and "made-up date" in fn("when")    # no "40 min ago" on made-up records


def test_the_human_depth_has_no_developer_wording_and_a_model_call_says_so():
    assert "scripts/mayank_demo.py" not in re.search(r"demo\.textContent = SMALL \? `Sample data.*", APP).group(0).split("demo.title")[0]
    assert "Sample data" in APP and "records are samples, not yours" in APP
    assert 'const MODEL_CALL = () => (depth() === "architect" ? "a routed model call" : "sends this to an AI model");' in APP
    assert "(a routed model call)" not in APP.replace('"a routed model call"', "")  # never a label of its own, only the architect's wording
    assert "sends the claim to an AI model" in APP and "routed model call through ALTER" not in APP
    src = fn("sourceWords")
    assert "mock:" in src and "written by a built-in stand-in" in src
    assert '"Ready"' not in APP and "Connected to your ALTER, on this computer" in APP


def test_search_shows_words_not_ranks_and_each_row_once():
    assert "matchWord(x.score, topScore)" in APP and 'depth() === "architect" ? x.score.toFixed(2)' in APP
    assert "const same = results.some(" in fn("runSearch")


def test_the_public_build_does_not_offer_what_it_cannot_do():
    assert 'STATIC ? "Search the demonstration" : "Type to MAYANK"' in APP
    assert '${STATIC ? "" : k("T", "test a skill (select it first)")}' in fn("help")
    assert '${STATIC ? "" : k("K", "start or end a spoken conversation")}' in fn("help")
    assert "${STATIC ? \"\" : `<div class=\"priv\">" in fn("help")
    assert '(STATIC ? "" : S.model.entities.some(e => e.kind === "skill") ? " Select a skill and press T' in APP


def test_the_tour_numbers_are_the_screens_and_the_sound_starts_off():
    assert 'localGet("mayank.storySound", "off") === "on"' in APP
    chain = fn("chainPlain")
    assert "${n + 1} in all, counting itself" in chain and "of the ${P.ids.length} beliefs in this chain" in chain
    checked = fn("checkedPlain")
    assert 'e.meta.tool === "run_tests"' in checked and "test runs passed" in checked    # a test result, counted from the data
    assert "math: () => checkedPlain()" in APP


def test_a_search_row_that_is_not_about_the_query_is_not_called_close():
    run = fn("runSearch")
    assert "const about = x.about !== false;" in run and "if (s > 0.35 && about) S.search.set(i, s);" in run   # only what is about it lights
    assert "results.push({ i, score: x.score, about })" in run
    assert "[...results.filter(x => x.about), ...results.filter(x => !x.about)]" in run                       # what is about it first
    draw = fn("drawResults")
    assert "resultWord(x, topScore)" in draw and "Nothing your records hold is about this yet." in draw
    assert 'rows.filter(x => x.about !== false).map(x => x.score)' in draw                                     # close to the best that is about it


NODE = shutil.which("node")


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_the_row_words_in_node(tmp_path):
    words = APP[APP.index("const matchWord ="):APP.index("function drawResults(")]
    script = "import assert from 'node:assert/strict';\nlet D = 'human'; const depth = () => D;\n" + words + """
assert.equal(resultWord({ score: 0.9, about: true }, 0.9), "close");
assert.equal(resultWord({ score: 0.5, about: true }, 0.9), "related");
assert.equal(resultWord({ score: 0.1, about: true }, 0.9), "loosely related");
assert.equal(resultWord({ score: 0.9 }, 0.9), "close");                          // a server from before `about`
for (const s of [0.95, 0.5, 0.05]) assert.equal(resultWord({ score: s, about: false }, 0.9), "not about this");
D = "architect";
assert.equal(resultWord({ score: 0.5, about: true }, 0.9), "0.50");
assert.equal(resultWord({ score: 0.5, about: false }, 0.9), "0.50 · not about this");
console.log("words ok");
"""
    (tmp_path / "w.mjs").write_text(script)
    r = subprocess.run([NODE, str(tmp_path / "w.mjs")], capture_output=True, text=True)
    assert r.returncode == 0 and "words ok" in r.stdout, r.stderr + r.stdout
