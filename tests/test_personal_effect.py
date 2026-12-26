"""The measured personal effect (experiments/personal/run.py), pinned so it cannot silently regress.

Offline, MockAdapter, hashing embedder. Asserts the scripted scenario's checkable differences between a first
interaction (new user, baseline notes) and a later one (after stated preferences, a project, a superseding
fact, a retracted preference, a stated twin style and mode default, and earlier questions in the sitting).
It asserts what was sent, never prose, and not answer quality (the model is a test double)."""
import importlib.util
from pathlib import Path

import pytest

RUN = Path(__file__).resolve().parent.parent / "experiments" / "personal" / "run.py"


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    import os
    old = {k: os.environ.get(k) for k in ("PCIM_EMBEDDER", "PCIM_HOME")}
    os.environ["PCIM_EMBEDDER"] = "hashing-512"
    spec = importlib.util.spec_from_file_location("personal_run", RUN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        run = mod.scenario(str(tmp_path_factory.mktemp("personal")), seed=0)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return mod, run, mod.analyse(run)


def rows(run, stage):
    return {r["req"]: r for r in run["rows"] if r["stage"] == stage}


def test_stated_preference_and_twin_style_reach_every_later_prompt_and_no_first_one(result):
    _, run, an = result
    for k in ("H1_ordinary_pref_in_prompt", "H1_twin_style_in_prompt"):
        assert (an[k]["n"], an[k]["one"], an[k]["N"]) == (11, 0, 11), k


def test_a_stated_mode_default_applies_to_code_requests_only(result):
    _, run, an = result
    one, n = rows(run, "1"), rows(run, "N")
    # run.py names a request no word placed "code" (the largest of equal scores); the product calls it general, so of
    # these only the two that are about code get the default. Until 2026-12-24 "When is the Orchid report due?" did too.
    unplaced_or_code = {k for k, r in one.items() if r["task_type"] == "code"}
    assert unplaced_or_code == {"R1", "R2", "R3", "R6", "R7", "F1", "F2", "F3"}
    applied = {k for k, r in n.items() if r["mode_twin"]}
    code = {"R3", "F3"}
    assert applied == code
    assert all(r["mode"] == "learn" and r["mode_source"] == "twin" for k, r in n.items() if k in applied)
    assert not any(r["learn_directive"] for r in one.values())
    assert not any(r["learn_directive"] for k, r in n.items() if k not in code)


def test_follow_up_antecedent_reaches_the_prompt_only_with_the_sitting_carried(result):
    _, run, an = result
    assert an["H3_followup_antecedent"]["one"] == 0 and an["H3_followup_antecedent"]["N"] == 3
    assert all(r["carried_turns"] == 1 for r in rows(run, "N").values() if r["req"].startswith("F"))


def test_superseded_and_retracted_records_are_never_sent_and_the_current_value_is(result):
    _, run, an = result
    assert run["superseded"] == 1
    n = rows(run, "N")
    assert not any(r["stale_sent"] or r["old_deadline_sent"] or r["retracted_sent"] for r in n.values())
    assert n["R1"]["new_deadline_sent"] and not rows(run, "1")["R1"]["new_deadline_sent"]


def test_more_context_costs_tokens_and_the_baseline_records_are_not_all_kept(result):
    _, run, an = result
    assert an["H6_tokens_in_standalone_only"]["mean_diff"] > 0
    assert an["H6_tokens_in_followups_only"]["mean_diff"] > 100
    # the known weakness, pinned: with a 60-token budget the added preferences displace baseline records
    assert an["H5_recall_baseline_only"]["mean_diff"] < 0
