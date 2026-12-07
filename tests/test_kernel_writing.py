"""MAYANK's writing that is checked before it is trusted: reading the requirements a request states, measuring a text
against them, and the kernel's write-measure-rewrite loop."""
from __future__ import annotations

from pcim.kernel import writing, writing_tasks
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel, ScriptedModels

BACKPACK = writing_tasks.TASKS[0]


def kernel(models) -> Kernel:
    return Kernel(Store(None), seed=1, audit=False, models=models)


def sequence(replies: list[str], seen: list | None = None) -> ScriptedModels:
    it = iter(replies)

    def answer(prompt: str) -> str:
        if seen is not None:
            seen.append(prompt)
        return next(it, replies[-1])
    return ScriptedModels({"sim:w": (1.0, 1, 0.0)}, answer)


# ------------------------------------------------------------------ reading what is asked
def test_the_reader_reads_every_stated_requirement_and_nothing_else():
    for rows in (writing_tasks.TASKS, writing_tasks.HELDOUT, writing_tasks.HELDOUT_V2):
        for r in rows:
            got = writing.requirements(r["request"])
            assert sorted(map(str, got)) == sorted(map(str, r["checks"])), (r["request"], got)


def test_negations_quotes_and_ends_are_read_the_right_way_round():
    req = writing.requirements
    assert req("no more than 25 words") == [{"kind": "words", "op": "<=", "n": 25}]
    assert req("no shorter than 25 words") == [{"kind": "words", "op": ">=", "n": 25}]
    assert req("under 25 words") == [{"kind": "words", "op": "<=", "n": 24}]
    assert req("Don't mention \"caffeine\" or \"alcohol\".") == [{"kind": "exclude", "text": "caffeine"}, {"kind": "exclude", "text": "alcohol"}]
    assert req("starting with \"Hey\"") == [{"kind": "starts", "text": "Hey"}]          # not also "must include Hey"
    assert req("a 100-word bio") == [] and req("a six-word story") == [{"kind": "words", "op": "==", "n": 6}]   # "about 100" is not a rule
    assert req("Write about the team's launch") == []                                  # an apostrophe is not a quotation mark


def test_measuring_counts_the_same_way_for_every_text():
    m = lambda r, t: writing.measure(r, t)[0]
    assert m({"kind": "words", "op": "==", "n": 6}, "It's a well-known fact — 42 times.")   # six: "—" alone is not a word
    assert m({"kind": "sentences", "op": "==", "n": 3}, "One. Two? Three!") and m({"kind": "sentences", "op": "==", "n": 2}, "One. And two")
    items = "Intro line\n- first point\n- second point\n3. third point"
    assert m({"kind": "items", "op": "==", "n": 3}, items) and not m({"kind": "items", "op": "==", "n": 3}, "no list here")
    assert m({"kind": "item_words", "op": "<=", "n": 2}, items) and not m({"kind": "item_words", "op": "<=", "n": 1}, items)
    assert m({"kind": "lines", "op": "==", "n": 2}, "a\n\nb\n") and m({"kind": "paragraphs", "op": "==", "n": 2}, "a b\nc\n\nd")
    assert m({"kind": "chars", "op": "<=", "n": 5}, "  abcde \n") and not m({"kind": "chars", "op": "<=", "n": 4}, "abcde")
    assert m({"kind": "include", "text": "Late Fees"}, "no late fees here") and not m({"kind": "exclude", "text": "sale"}, "a big sale")
    assert m({"kind": "exclude", "text": "sale"}, "wholesale prices") and not m({"kind": "exclude", "text": "!"}, "wow!")
    assert m({"kind": "starts", "text": "Hey"}, '"**hey** there') and m({"kind": "ends", "text": "?"}, 'Is it "done?"')
    assert m({"kind": "ends", "text": "Thank you for your patience."}, "... Thank you for your patience")
    assert m({"kind": "lowercase"}, "all small 123") and not m({"kind": "uppercase"}, "MOSTLY Caps")
    assert not m({"kind": "no_emoji"}, "nice 🎉") and m({"kind": "no_emoji"}, "nice") and not m({"kind": "no_digits"}, "route 66")


def test_a_preface_quotes_and_a_fence_are_not_part_of_the_text():
    assert writing.clean("Here's a slogan:\nWheels true, rides new") == "Wheels true, rides new"
    assert writing.clean('"Wheels true, rides new"') == "Wheels true, rides new"
    assert writing.clean("```\nline one\nline two\n```") == "line one\nline two"
    assert writing.clean('He said "go" and "stay".') == 'He said "go" and "stay".'      # inner quotes stay


def test_a_rewrite_says_how_far_off_each_count_is_and_the_best_version_is_kept():
    reqs = [{"kind": "words", "op": "==", "n": 6}, {"kind": "chars", "op": "<=", "n": 40}]
    res = writing.check(reqs, "Left at the station, the umbrella waited patiently.")
    prompt = writing.rewrite_prompt("a six-word story", "Left at the station, the umbrella waited patiently.", res)
    assert "exactly 6 words: it has 8 words (remove 2 words)" in prompt and "(remove at least 11 characters)" in prompt
    versions = writing.candidates("Option 1: Left behind on the bus today.\n---\nVersion 2:\nUmbrella left; rain came anyway.\n---\n- a\n- b")
    assert versions == ["Left behind on the bus today.", "Umbrella left; rain came anyway.", "- a\n- b"]
    picked, result = writing.best(reqs, versions)
    assert picked == "Left behind on the bus today." and result["ok"]


# ------------------------------------------------------------------ the kernel's loop
LONG = ("Here's a description:\nMeet the TrailPro: a fully waterproof hiking backpack built for storms, rivers and mud! It carries everything you need "
        "with padded straps, a hydration sleeve and roomy pockets, and it stays dry when the weather turns. Every pack is backed by our lifetime "
        "warranty, so it is the last backpack you will ever buy for the trail ahead of you and for every trail after that one.")
SHORT = ("The TrailPro is a waterproof hiking backpack built for storms, rivers and mud. Padded straps, a hydration sleeve and roomy pockets keep "
         "you organised, and everything inside stays dry. Every pack comes with a lifetime warranty.")


def test_writing_with_checkable_requirements_is_written_measured_and_rewritten():
    seen: list[str] = []
    models = sequence([LONG, SHORT], seen)
    r = kernel(models).run(BACKPACK["request"], allow_models=True)
    assert r["plan"] == "compose" and r["status"] == "checked" and not r["verified"]   # checked is not verified
    assert r["answer"] == SHORT and models.calls == 2
    assert "at most 59 words" in seen[0] and "whitespace-separated" in seen[0] and 'leave out "!"' in seen[0]
    assert seen[1].startswith("Your text breaks requirements") and 'leave out "!": it appears 1 time(s)' in seen[1]


def test_text_that_still_breaks_a_requirement_is_never_called_checked():
    r = kernel(sequence([LONG])).run(BACKPACK["request"], allow_models=True)
    assert r["status"] == "unverified" and any(not c["ok"] and c["name"] == 'leave out "!"' for c in r["checks"])


def test_checkable_writing_routes_to_compose_and_nothing_else_does():
    k = kernel(sequence(["?"]))
    for t in writing_tasks.TASKS:   # "meeting", "interest" and "return" are topics here, not a schedule or a sum
        r = k.run(t["request"], mode="think", allow_models=True)
        assert r["plan"] == "compose" and not r["state"]["ambiguity"]["clarify"], (t["id"], r["plan"])
    for q in ("Calculate the compound interest on $1000 at 5% for 3 years", "What is 15% of 80?",
              "Write a Python function merge(a, b) that merges two sorted lists", "Write a poem about the sea"):
        assert k.run(q, mode="think", allow_models=True)["plan"] != "compose", q
    assert k.run(BACKPACK["request"], allow_models=False)["status"] == "needs a model"


# ------------------------------------------------------------------ regressions from the independent review
def test_a_negated_phrase_is_left_out_never_required():
    req = writing.requirements
    assert req("Make sure it doesn't include the word \"cheap\".") == [{"kind": "exclude", "text": "cheap"}]
    assert req("The slogan shouldn't say \"free\".") == [{"kind": "exclude", "text": "free"}]
    assert req("Write it so it never uses \"very\".") == [{"kind": "exclude", "text": "very"}]
    assert req("A review that contains the words \"it's great\" and doesn't contain \"bad\".") == [
        {"kind": "include", "text": "it's great"}, {"kind": "exclude", "text": "bad"}]
    assert req("Mention \"Paris\" but not \"London\".") == [{"kind": "include", "text": "Paris"}, {"kind": "exclude", "text": "London"}]
    assert req("Don't include #ad, but include #launch.") == [{"kind": "exclude", "text": "#ad"}, {"kind": "include", "text": "#launch"}]


def test_a_count_in_the_topic_is_not_a_rule_and_a_per_sentence_limit_is_not_a_total():
    req = writing.requirements
    assert req("a summary of the three-line bug fix") == [] and req("Explain our 10-word limit policy") == []
    assert req("Explain the over 50 words rule") == []
    assert req("no more than five words per sentence") == [{"kind": "sentence_words", "op": "<=", "n": 5}]
    assert writing.measure({"kind": "sentence_words", "op": "<=", "n": 5}, "Short one here. This sentence has far too many words.")[0] is False


def test_phrases_are_whole_words_and_look_alikes_are_caught():
    m = lambda r, t: writing.measure(r, t)[0]
    assert not m({"kind": "include", "text": "AI"}, "We maintain servers.") and m({"kind": "include", "text": "AI"}, "AI helps.")
    assert not m({"kind": "exclude", "text": "fast food"}, "no fast\nfood here")          # across a line break
    assert not m({"kind": "exclude", "text": "!"}, "wow！")                               # a full-width exclamation mark
    assert len(writing.sentences("Dr. Smith arrived at 3 p.m. on Tue. He sat.")) == 2
    assert m({"kind": "no_emoji"}, "done ✓ ★ ♥") and not m({"kind": "no_emoji"}, "party 🎉")
