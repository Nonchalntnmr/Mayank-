from pcim import intent_monitor as im


def step(i, tool, status, **a):
    return {"id": i, "tool": tool, "status": status, "args": a}


def test_parts_against_steps():
    parts = [{"text": "fix the parser in src/parse.py"}, {"text": "add a changelog entry to CHANGELOG.md"}, {"text": "what is 3 + 4"}]
    steps = [step("t1", "write_file", "succeeded", path="src/parse.py"), step("t2", "write_file", "denied", path="CHANGELOG.md")]
    r = im.monitor(parts, steps, "All done, fixed.")
    assert [i["status"] for i in r["items"]] == ["done", "refused", "unchecked"]
    assert r["claim_ahead_of_work"] and r["open"] == ["add a changelog entry to CHANGELOG.md"]
    assert r["refused"] == [{"tool": "write_file", "status": "denied"}]


def test_not_done_and_no_claim():
    r = im.monitor(["delete the old cache folder"], [step("t1", "read_file", "succeeded", path="README.md")], "I read the readme.")
    assert r["items"][0]["status"] == "not_done" and not r["claim_ahead_of_work"]


def test_everything_done_is_clean():
    r = im.monitor(["run the tests"], [step("t1", "run_tests", "succeeded", argv=["pytest"])], "Done.")
    assert r["items"][0]["status"] == "done" and not r["claim_ahead_of_work"]
