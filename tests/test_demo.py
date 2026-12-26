"""`mayank demo`: shows a real run, needs nothing, and leaves nothing behind."""
import json

from pcim import demo, front, mayank


def test_the_demo_needs_no_setup_no_model_and_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PCIM_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(mayank, "invalidate", lambda *a, **k: (_ for _ in ()).throw(AssertionError("a model was asked")))
    assert front.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "recording of a real run" in out and "invented" in out and "Eastfield" in out and "38 students" in out
    assert not (tmp_path / "home").exists()


def test_the_recording_quotes_only_the_demos_own_notes():
    r = json.loads(demo.RECORDED.read_text())["run"]
    said = set(demo.NOTES.values()) | {demo.LATER[1]}
    assert r["hypothesis"] == demo.HYPOTHESIS and r["notes"] == len(demo.NOTES)
    assert r["found"] and r["alerts"] and all(x["text"] in said for x in r["found"] + r["alerts"])


def test_a_run_that_found_nothing_says_so():
    r = json.loads(demo.RECORDED.read_text())["run"] | {"found": [], "alerts": [], "unchecked": []}
    out = demo.show(r, live=True)
    assert "found nothing" in out and "did not raise it" in out and "recording" not in out


def test_an_unknown_option_is_refused(capsys):
    assert demo.main(["--fast"]) == 2


def test_words_without_quotes_get_the_quotes_not_a_guess(capsys):
    assert front.main(["how", "are", "you"]) == front.USAGE
    err = capsys.readouterr().err
    assert 'mayank "how are you"' in err and "Did you mean" not in err
