# Contributing to ALTER

ALTER is a research prototype with one maintainer. Issues and pull requests are welcome. The
rules below are the ones the repository already enforces, written down.

**Security issues** do not go here: report them privately, as `SECURITY.md` describes.

## Set up

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -c requirements-lock.txt pip   # the pinned, audited pip
.venv/bin/python -m pip install -c requirements-lock.txt -e ".[test,api,mcp,anthropic]"
```

`requirements-lock.txt` is a constraints file: it pins every package that gets installed, and
installs nothing by itself. This is the same command CI runs.

## Check

```sh
scripts/check.sh               # ruff (if installed) and the whole pytest suite, as CI runs them
scripts/check.sh -k routing    # extra arguments go to pytest
```

`scripts/check.sh` runs against a throwaway `PCIM_HOME`, never your own store, and with the
offline embedder, so no test downloads a model or calls one.

## What a pull request needs

- **Green checks.** `main` is protected: every change arrives through a pull request with the
  required checks passing. Nobody pushes to `main` directly, the maintainer included.
- **Tests for behavior.** A change in what the code does comes with a test that fails without
  it.
- **Numbers from records.**
  - Every figure in `docs/CI_BENCHMARKS.md` and `experiments/e1/REPORT.md` is checked against
    the recorded run it cites (`tests/test_ci_benchmarks_match_records.py`,
    `tests/test_e1_docs_match_results.py`).
  - To change a number, re-run the measurement and commit its record. The doc follows the data.
- **Claims only with evidence.**
  - `docs/CI_SECURITY_MODEL.md` calls a threat "controlled" only where code enforces the rule
    and a named test exercises it. Model instructions never count as a control.
  - No claim that ALTER beats direct model use is made without the registered evaluation. The
    release gate stays CONDITIONAL until the human pilot.
- **Registered experiments stay registered.** A confirmatory E1 rerun requires the files hashed
  in `experiments/e1/PREREG_HASHES.json` to be unchanged. A change to them makes the next run
  exploratory.
- **No personal identifiers.** Before you push, run:

  ```sh
  PYTHONPATH=src .venv/bin/python scripts/scan_identity.py --history origin/main
  ```

  It reads this machine's identifiers at run time and reports only counts, never values. It
  must exit 0.
- **Dependencies are changed openly.** A new or bumped pin goes in `requirements-lock.txt`, in
  a pull request that says why. The supply-chain check audits the lock on every pull request.

## License

ALTER is licensed under Apache-2.0 (`LICENSE`). By submitting a contribution, you agree it is
licensed under the same terms, as section 5 of the license describes.
