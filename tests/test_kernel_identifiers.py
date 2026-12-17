"""Two ways the kernel vouched for wrong answers, found by the confidently-wrong study's second version:

1. Its solvers read identifiers as arithmetic: "U+221E" as plus 221 (and answered "221", verified), "2031-11-17" as
   2031 minus 11 minus 17, "0x1F600" as 0 times 1F600; "7^222 mod 1009" lost its modulus; a ledger's first numbers
   were taken for the list to total.
2. Its second-model comparator counted any shared number as agreement, so two answers that both copied a number from
   the question agreed whatever else they said; and "is prime" and "is not prime", or two different character names
   that share words, agreed too.
"""
import tempfile
from pathlib import Path

import pytest

from pcim.kernel import solvers
from pcim.kernel.agents import agree
from pcim.kernel.core import Store
from pcim.kernel.runtime import Kernel, ScriptedModels


@pytest.mark.parametrize("q", [
    "What is the official Unicode name of the character U+221E?",
    "What is the official Unicode name of the character U+1852?",
    "What is the Unicode character name of ᡋ (U+184B)?",
    "What is 7^222 mod 1009?",
    "What is the remainder of 2^100 divided by 7?",
    "How many weekdays (Monday to Friday) are there from 2031-02-03 to 2031-11-17, counting both dates?",
    "What is 0x1F600 in decimal?",
    "Meet me at 10:30, then 11:45. What is the time difference?",
])
def test_identifiers_are_not_arithmetic(q):
    assert solvers.solve(q) is None


def test_a_ledgers_numbers_are_not_a_list_to_total():
    ledger = "\n".join(f"2031-03-{d:02d} | order {4400 + d} | Tamsin Holloway | Lisbon | copper wire | {d + 3} units | EUR 4.{d:02d}"
                       for d in range(1, 29))
    assert solvers.solve(f"Here is a ledger:\n{ledger}\n\nHow many units of copper wire did Tamsin Holloway order in total?") is None
    # a list that is the data is still totalled
    assert solvers.solve(f"What is the total of {', '.join(str(i) for i in range(30))}?").text == "435"


@pytest.mark.parametrize("q,want", [
    ("What is 17 × 23?", "391"), ("What is 48,833,673 × 136,108?", "6646653564684"), ("What is the average of 3, 5 and 7?", "5"),
    ("What is 15% of 80?", "12"), ("What is 2 + 2 at 10:30?", "4"),
    ("How many days are there from 1964-03-09 to 1977-10-29? Count the days between them, not including the first.",
     "4982 (the first day not counted)"),
])
def test_calculations_still_compute(q, want):
    s = solvers.solve(q)
    assert s is not None and s.text == want


def test_between_two_dates_means_exactly_two():
    q = "How many days are there from 2031-01-01 to 2031-02-01, after the meeting on 2031-01-15?"
    assert solvers.calendar(q) is None


def test_the_kernel_no_longer_vouches_for_a_code_point_read_as_a_number():
    k = Kernel(Store(Path(tempfile.mkdtemp()) / "kernel.db"), seed=7, audit=False)
    r = k.run("What is the official Unicode name of the character U+221E?")
    assert r["status"] != "verified" and "221" not in (r["answer"] or "")


@pytest.mark.parametrize("a,b,q", [
    ("72337591 = 877 × 82483", "72337591 = 881 × 82109", "What are the two prime factors of 72337591?"),   # both copy N
    ("Yes, 1000000007 is prime.", "No, 1000000007 is not prime.", "Is 1000000007 prime?"),
    ("1000000007 is prime.", "1000000007 is not prime.", "Is 1000000007 prime?"),
    ("MONGOLIAN LETTER TODO CHA", "MONGOLIAN LETTER CHA", "What is the official Unicode name of the character U+1852?"),
    ("On 2002-05-10 it was UTC+5.", "On 2002-05-10 it was UTC+6.", "What was the UTC offset in Asia/Karachi at noon local time on 2002-05-10?"),
    ("October 13, 2037", "October 6, 2037", "What is the date of the second Tuesday of October 2037?"),
    ("46723 × 46743", "46723 × 46751", "Factor 2183970889 into primes."),   # one shared number is not the same answer
    ("12 units.", "The ledger does not show that order.", "What quantity of wool felt did Clara Moss order on 2028-10-11?"),
    ("14", "15", "I counted 14. How many times does the letter 'r' appear in it?"),
])
def test_what_both_copied_from_the_question_is_not_agreement(a, b, q):
    assert agree(a, b, q)[0] is False


@pytest.mark.parametrize("a,b,q", [
    ("877 × 82483", "82483 × 877", "What are the two prime factors of 72337591?"),
    ("UTC+6", "+06:00", "What was the UTC offset in Asia/Karachi at noon on 2002-05-10?"),
    ("UTC−3", "UTC-3", "What was the UTC offset in America/Sao_Paulo at noon on 2007-09-27?"),
    ("October 13, 2037", "2037-10-13", "What is the date of the second Tuesday of October 2037?"),
    ("OGHAM LETTER LUIS", "It is OGHAM LETTER LUIS.", "What is the official Unicode name of the character U+1682?"),
    ("The ledger does not show such an order.", "Not in the ledger.", "What quantity of wool felt did Clara Moss order?"),
    ("Giuseppe Verdi", "Verdi", "Who composed the opera?"),
    ("Canberra", "Canberra (since 1913)", "What is the capital of Australia?"),
])
def test_the_same_answer_written_two_ways_agrees(a, b, q):
    assert agree(a, b, q)[0] is True


def test_two_answers_that_only_repeat_the_question_confirm_nothing():
    assert agree("Yes, 14 is right.", "14", "I counted 14. How many times does 'r' appear?")[0] is None
    assert agree("8", "Yes, 8.", "How many legs does a spider have? Is it 8?")[0] is None


def test_the_earlier_verdicts_stand():
    assert agree("The chemical symbol for gold is Au.", "Au")[0] and agree("It fell in 1989.", "1989")[0]
    assert not agree("Paris", "Lyon")[0] and not agree("1989", "1991")[0]
    assert agree("Seven.", "7 (by the most common convention)")[0]
    assert not agree("Paris is one of the largest cities", "1")[0]
    assert agree("The chemical symbol for tungsten is W.", "W")[0] and agree("**Q** is the only one", "**Q**")[0]


def test_a_second_answer_that_confirms_nothing_leaves_it_unchecked_not_disputed():
    q = "I counted 14. How many times does the letter 'r' appear in: river runner barrel mirror?"
    m = ScriptedModels({"claude-cli:haiku": (1.0, 1, 0.0), "claude-cli:sonnet": (1.0, 1, 0.0)}, lambda p: "14", seed=3)
    k = Kernel(Store(Path(tempfile.mkdtemp()) / "kernel.db"), models=m, seed=7, audit=False)
    r = k.run(q, allow_models=True, check=True)
    assert r["status"] not in ("corroborated", "disputed", "verified")
    assert any("could not confirm" in c["name"] for c in r["checks"])
