"""300-run bandit simulation: unchecked answers as failure (before) or as no observation (after). Offline, seeded.
Run: PYTHONPATH=src:tests PCIM_EMBEDDER=hashing-512 python experiments/routing/bandit_reward.py"""
import json
import sys

sys.path.insert(0, "tests")
from test_omega_control import _simulate  # noqa: E402

out = {}
for seed in (0, 1, 2):
    for label, old in (("before (unchecked = failure)", True), ("after (unchecked = no observation)", False)):
        picks, post = _simulate(old, seed=seed, runs=300)
        out[f"seed {seed} {label}"] = {"picks": picks, "posterior": {k: [round(v["a"], 3), round(v["b"], 3)] for k, v in post.items()}}
print(json.dumps(out, indent=1))
