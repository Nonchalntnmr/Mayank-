## What and why

<!-- What this changes, and what it fixes or makes possible. -->

## Evidence

<!-- The tests that cover it, and the commands you ran with their results. For a number in a
doc: the record it comes from. -->

## Checklist

- [ ] `scripts/check.sh` passes
- [ ] A change in behavior comes with a test that fails without it
- [ ] Numbers in docs come from committed records (the docs-match-records tests pass)
- [ ] No new claim of a security control, or of beating direct model use, without its evidence
- [ ] Any dependency change is in `requirements-lock.txt` and explained above
- [ ] `scan_identity.py --history origin/main` exits 0
