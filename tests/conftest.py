import os

# Tests use the deterministic, offline lexical embedder even where the `semantic` extra is
# installed. Tests of the semantic embedder ask for it explicitly and skip without it.
os.environ.setdefault("PCIM_EMBEDDER", "hashing-512")
# The suite's fake models answer the watch's two-step prompts; the default one-call check (watch.check_retrieval)
# has its own tests in tests/test_watch_retrieval.py, which set the method they test.
os.environ.setdefault("ALTER_WATCH_METHOD", "two-step")
