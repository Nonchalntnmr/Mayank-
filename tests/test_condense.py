"""invalidate.condense: a test's threats grouped into arguments, ranked, and cut to a short default view.

- threats that attack the same assumption in the same way with near-identical reasons are one argument;
- one document's many passages are one source (mandate §14: copies are not corroboration), and a group backed by
  more distinct files ranks above one backed by more passages of a single file;
- the default view is every strong argument and the first SHOW_MODERATE moderate ones; nothing is dropped: every
  live threat keeps its item and the number of its group, and the rest are counted;
- the CLI prints the grouped view, `--all` the old full list.
"""
from __future__ import annotations

from pcim import alter, invalidate as INV, mayank
from pcim.embed import HashingEmbedder
from pcim.engine import PersonalCI

EMB = HashingEmbedder()


def item(note, why, strength="moderate", target="a1", kind="confound", origin=None, live=True, text=None):
    return {"note": note, "why": why, "text": text or why, "strength": strength, "target": target, "type": kind,
            "origin": origin or f"file-{note}", "source": "notes", "live": live, "answered": None if live else {"by": "x"},
            "addressed": None, "assumption": target}


def test_same_argument_is_one_group_and_copies_are_one_source():
    why = "treated creeks were chosen by landowner access so they differ from controls"
    items = [item("n1", why, origin="report.pdf"), item("n2", why, origin="report.pdf"),
             item("n3", why, origin="other.pdf"),
             item("n4", why, kind="measurement problem"),                    # same words, another way of attacking
             item("n5", "the clam counts used a sieve that misses the smallest juveniles", strength="strong")]
    rep = INV.condense(items, EMB.embed, EMB.relevance_band)
    g = next(g for g in rep["groups"] if g["lead"] in ("n1", "n2", "n3"))
    assert sorted(g["notes"]) == ["n1", "n2", "n3"] and g["sources"] == ["other.pdf", "report.pdf"]
    assert len(rep["groups"]) == 3 and rep["groups"][0]["lead"] == "n5"          # strong first
    assert all(it["group"] for it in items)


def test_distinct_files_outrank_repeated_passages():
    a = [item(f"a{i}", "baseline densities differed before any trapping began", origin="one.pdf") for i in range(3)]
    b = [item("b1", "a nearby estuary saw no rise after removing crabs", target="a2", kind="counterexample", origin="x.pdf"),
         item("b2", "a nearby estuary saw no rise after removing crabs", target="a2", kind="counterexample", origin="y.pdf")]
    rep = INV.condense(a + b, EMB.embed, EMB.relevance_band)
    assert [g["lead"] for g in rep["groups"]][:2] == ["b1", "a0"]


def test_default_view_cuts_but_drops_nothing():
    reasons = ["sediment grain differs", "salinity was higher upstream", "observers knew the treatment",
               "storm reset the plots", "predators other than crabs", "sampling months differed",
               "the gauge drifted in august", "two creeks were dredged"]
    items = [item("s", "the opposite result in the first september", strength="strong", kind="direct contradiction")]
    items += [item(f"m{i}", r, target=f"a{i}") for i, r in enumerate(reasons)]
    items += [item("w", "a weak doubt about the season", strength="slight"), item("done", "answered", live=False)]
    rep = INV.condense(items, EMB.embed, EMB.relevance_band)
    shown = [g for g in rep["groups"] if g["shown"]]
    assert [g["strength"] for g in shown] == ["strong"] + ["moderate"] * INV.SHOW_MODERATE
    assert rep["shown"] == 1 + INV.SHOW_MODERATE
    assert rep["rest"] == {"groups": 8 - INV.SHOW_MODERATE + 1, "notes": 8 - INV.SHOW_MODERATE + 1}
    assert len(items) == 11 and next(it for it in items if it["note"] == "done")["group"] is None
    assert sum(len(g["notes"]) for g in rep["groups"]) == 10                     # every live threat is in a group
    every = INV.condense(items, EMB.embed, EMB.relevance_band, show_moderate=None)
    assert every["shown"] == 9 and every["rest"]["groups"] == 1                  # only the slight one folded


def test_no_live_threats():
    assert INV.condense([item("x", "y", live=False)], EMB.embed) == {"groups": [], "shown": 0,
                                                                      "rest": {"groups": 0, "notes": 0}}


def _world(tmp_path, monkeypatch, rep):
    ci = PersonalCI(tmp_path / "home", seed=0)
    ci.onboard("ana", "", ("mock",))
    monkeypatch.setattr(alter.T, "_open", lambda: (ci, "ana"))
    monkeypatch.setattr(mayank, "invalidate", lambda *a, **k: rep)


def _rep():
    items = [item("s", "the opposite result in the first september", strength="strong", kind="direct contradiction")]
    items += [item(f"m{i}", f"reason number {i} about {w}", target=f"a{i}")
              for i, w in enumerate(["sediment", "salinity", "observers", "storms", "predators", "months", "gauges"])]
    rep = {"considered": 8, "notes": 8, "calls": 3, "cost_usd": 0.0, "withheld": 0, "model": "m", "assumptions": [],
           "coverage": [], "items": items}
    rep.update(INV.condense(items, EMB.embed, EMB.relevance_band))
    return rep


def test_cli_prints_the_grouped_view_and_all_on_request(tmp_path, monkeypatch, capsys):
    _world(tmp_path, monkeypatch, _rep())
    assert alter.cmd_research(["test", "crabs limit clams"]) == 0
    out = capsys.readouterr().out
    assert "6 argument(s) could break it" in out and "2 more argument(s) from 2 note(s)" in out and "--all" in out
    assert "reason number 6" not in out
    assert alter.cmd_research(["test", "crabs limit clams", "--all"]) == 0
    out = capsys.readouterr().out
    assert "8 thing(s) could break it" in out and "reason number 6" in out
