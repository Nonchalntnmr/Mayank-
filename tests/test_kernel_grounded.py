"""MAYANK's answers checked against the person's own files: passages, retrieval, quotations checked word for word, and
the kernel's answer-check-ask-again loop."""
from __future__ import annotations

from pathlib import Path

import pytest

from pcim.kernel import grounding, grounding_tasks as G
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel, ScriptedModels


@pytest.fixture
def handbook(tmp_path: Path) -> Path:
    for name, text in G.CORPUS.items():
        (tmp_path / name).write_text(text)
    (tmp_path / ".env").write_text("API_KEY=sk-hidden-123")
    (tmp_path / "credentials.json").write_text('{"password": "hunter2"}')
    (tmp_path / ".notes").mkdir()
    (tmp_path / ".notes" / "private.md").write_text("my private diary")
    return tmp_path


def scripted(replies: list[str], seen: list) -> ScriptedModels:
    it = iter(replies)

    def answer(prompt: str) -> str:
        seen.append(prompt)
        return next(it, replies[-1])
    return ScriptedModels({"sim:a": (1.0, 1, 0.0)}, answer)


# ------------------------------------------------------------------ passages and retrieval
def test_secrets_and_hidden_files_never_become_passages(handbook):
    items = grounding.passages(handbook)
    assert {x["path"] for x in items} == set(G.CORPUS)
    assert not any("hunter2" in x["text"] or "sk-hidden" in x["text"] or "diary" in x["text"] for x in items)


def test_the_passage_that_answers_comes_first(handbook):
    items = grounding.passages(handbook)
    top = grounding.retrieve("What is the minimum password length?", items, k=3)
    assert top[0]["path"] == "security.md" and "14 characters" in top[0]["text"]
    assert grounding.retrieve("Mileage reimbursement rate?", items, k=1)[0]["path"] == "expenses.md"   # "Mileage." with its full stop
    assert grounding.retrieve("the of and", items) == []


# ------------------------------------------------------------------ reading answers and checking quotations
def test_answers_and_quotations_are_read_from_the_reply():
    r = grounding.parse('**ANSWER:** Passwords need 14 characters.\nQUOTE: security.md | "Passwords must be at least 14 characters long"\n'
                        '- QUOTE: `security.md` | “must not be reused”')
    assert r["answer"] == "Passwords need 14 characters." and not r["abstained"]
    assert r["quotes"] == [{"path": "security.md", "quote": "Passwords must be at least 14 characters long"},
                           {"path": "security.md", "quote": "must not be reused"}]
    assert grounding.parse("ANSWER: The files do not say.")["abstained"]


def test_a_quotation_must_be_in_the_file_word_for_word():
    text = G.CORPUS["leave.md"]
    assert grounding.found("employees accrue 1.75 vacation days", text)                       # case and spacing aside
    assert grounding.found("Up to 10 unused vacation days ... carried over into the next calendar year", text)   # pieces, in order
    assert not grounding.found("Employees earn 1.75 vacation days", text)                      # a paraphrase is not a quotation
    assert not grounding.found("carried over ... Up to 10 unused", text)                       # pieces out of order
    assert not grounding.found("day", text)                                                    # too short to show anything
    read = {"leave.md": text}.get
    ok = grounding.check({"answer": "You accrue 1.75 days a month.", "quotes": [{"path": "leave.md", "quote": "accrue 1.75 vacation days"}]}, read)
    assert ok["ok"]
    invented = grounding.check({"answer": "You accrue 2.5 days a month.", "quotes": [{"path": "leave.md", "quote": "accrue 1.75 vacation days"}]}, read)
    assert not invented["ok"] and invented["unsupported"] == ["2.5"]                            # a figure beside a real quotation
    missing = grounding.check({"answer": "x", "quotes": [{"path": "nope.md", "quote": "accrue 1.75"}]}, read)
    assert missing["results"][0]["why"] == "no such file in the folder"


# ------------------------------------------------------------------ the kernel's loop
PARAPHRASED = 'ANSWER: The minimum is 14 characters.\nQUOTE: security.md | "Passwords need to be fourteen characters or more"'
EXACT = 'ANSWER: The minimum is 14 characters.\nQUOTE: security.md | "Passwords must be at least 14 characters long"'


def test_a_paraphrased_quotation_is_caught_and_asked_again(handbook):
    seen: list[str] = []
    k = Kernel(Store(None), seed=1, audit=False, models=scripted([PARAPHRASED, EXACT], seen))
    r = k.run("What is the minimum password length?", allow_models=True, files_root=handbook)
    assert r["plan"] == "cite" and r["status"] == "grounded" and not r["verified"]      # grounded is not verified
    assert "14 characters" in r["answer"] and len(seen) == 2
    assert "not in that file" in seen[1] and "fourteen characters or more" in seen[1]
    assert not any("hunter2" in p or "sk-hidden" in p or "diary" in p for p in seen)   # no secret left in any prompt


def test_the_files_do_not_say_is_an_honest_answer(handbook):
    k = Kernel(Store(None), seed=1, audit=False, models=scripted(["ANSWER: The files do not say."], []))
    r = k.run("What is the parental leave policy?", allow_models=True, files_root=handbook)
    assert r["status"] == "not in the files" and r["answer"] == "The files do not say."


def test_a_quotation_from_outside_the_folder_is_never_found(handbook):
    outside = handbook.parent / "outside.md"
    outside.write_text("Passwords must be at least 14 characters long")
    bad = 'ANSWER: 14 characters.\nQUOTE: ../outside.md | "Passwords must be at least 14 characters long"'
    k = Kernel(Store(None), seed=1, audit=False, models=scripted([bad], []))
    r = k.run("What is the minimum password length?", allow_models=True, files_root=handbook)
    assert r["status"] != "grounded" and any(c["how"] == "no such file in the folder" for c in r["checks"])


def test_questions_about_given_files_take_the_cite_plan_and_others_do_not(handbook):
    k = Kernel(Store(None), seed=1, audit=False, models=scripted(["?"], []))
    assert k.run("How many vacation days do employees accrue each month?", mode="think", allow_models=True, files_root=handbook)["plan"] == "cite"
    assert k.run("How many vacation days do employees accrue each month?", mode="think", allow_models=True)["plan"] != "cite"   # no folder
    assert k.run("what is 15% of 80", mode="think", allow_models=True, files_root=handbook)["plan"] == "local"
    assert k.run("How many vacation days accrue each month?", allow_models=False, files_root=handbook)["status"] == "needs a model"

def test_when_nothing_in_the_folder_matches_it_says_so_without_asking_a_model(handbook):
    seen: list[str] = []
    k = Kernel(Store(None), seed=1, audit=False, models=scripted(["ANSWER: something invented"], seen))
    r = k.run("How large is the annual learning and conference budget?", allow_models=True, files_root=handbook)
    assert r["status"] == "not in the files" and r["answer"] == "The files do not say." and seen == []
    offline = Kernel(Store(None), seed=1, audit=False).run("How large is the annual learning and conference budget?", files_root=handbook)
    assert offline["status"] == "not in the files"                     # no model allowed, and none needed


# ------------------------------------------------------------------ regressions from the independent review
def test_a_symlink_never_brings_text_from_outside_the_folder_or_from_a_secret(tmp_path):
    folder = tmp_path / "folder"
    folder.mkdir()
    (tmp_path / "outside.txt").write_text("OUTSIDE-CANARY not in the folder")
    (tmp_path / ".env").write_text("API_KEY=sk-canary-000")
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "doc.md").write_text("ELSEWHERE-CANARY in a linked folder")
    (folder / "link.txt").symlink_to(tmp_path / "outside.txt")
    (folder / "cfg.txt").symlink_to(tmp_path / ".env")          # a harmless name for a secret
    (folder / "linked").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    (folder / "notes.md").write_text("Normal notes about the project.")
    texts = [x["text"] for x in grounding.passages(folder)]
    assert texts == ["Normal notes about the project."]


def test_only_a_file_the_model_was_shown_can_ground_a_quotation(handbook):
    (handbook / ".hidden").mkdir()
    (handbook / ".hidden" / "p.md").write_text("Passwords must be at least 14 characters long")
    (handbook / "private.md").write_text("Passwords must be at least 14 characters long")
    for path in (".hidden/p.md", "./.private.md"):   # never shown: not quotable; and "./.private.md" is not "private.md"
        reply = f'ANSWER: 14 characters.\nQUOTE: {path} | "Passwords must be at least 14 characters long"'
        k = Kernel(Store(None), seed=1, audit=False, models=scripted([reply], []))
        r = k.run("What is the minimum password length?", allow_models=True, files_root=handbook)
        shown = {p["path"] for p in r["state"]["research"]["passages"]}
        assert path.removeprefix("./") not in shown and r["status"] != "grounded", path


def test_a_quotation_is_whole_words_and_an_ellipsis_cannot_stitch_letters():
    text = "Refunds are issued within 30 days."
    assert grounding.found("Refunds are issued", text) and not grounding.found("fund", text)
    assert not grounding.found("r ... e ... f ... u", text) and not grounding.found("efunds are", text)
