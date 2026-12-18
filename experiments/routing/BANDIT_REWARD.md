# Bandit reward: an unchecked answer is not a failure

Finding P3 (docs/omega/09_control.md). `verify()` returns `ok=False, unchecked=True` for a model answer nothing could
check (kernel/agents.py, `verify`), and `Learning` passed `bool(ver["ok"])` as the success bit, so every free-text
answer added a failure to its arm. The fix passes None for `unchecked and not failed`: `Store.update_arm` then leaves
a and b alone and still measures latency and cost. Checked outcomes also discount older evidence by `ARM_DISCOUNT=0.98`
(kernel/core.py) so a model that changed is learned again.

Setup: two arms in one class, `good_expensive` (true quality 0.95, $0.05) and `bad_cheap` (0.30, $0.005); the sensor
sees neither (every answer is unchecked); 300 runs of Thompson sampling (`decide.choose_arm`, default weights);
seeds 0, 1, 2.

Command (offline, no model):

    PYTHONPATH=src:tests PCIM_EMBEDDER=hashing-512 python experiments/routing/bandit_reward.py

| seed | rule | picks good_expensive / bad_cheap | posterior (a, b) good / bad |
|---|---|---|---|
| 0 | before: unchecked = failure | 39 / 261 | (1, 28.3) / (1, 50.7) |
| 0 | after: no observation | 132 / 168 | (1, 1) / (1, 1) |
| 1 | before | 40 / 260 | (1, 28.7) / (1, 50.7) |
| 1 | after | 117 / 183 | (1, 1) / (1, 1) |
| 2 | before | 33 / 267 | (1, 25.3) / (1, 50.8) |
| 2 | after | 119 / 181 | (1, 1) / (1, 1) |

Reading: before, the posterior records only failures and the cheap arm wins about 87 percent of picks. After, the
posterior stays at the prior, which is the honest state when nothing can be observed. The cheap arm is still picked
about 60 percent of the time because cost and latency still enter the score; the fix removes a false quality signal, it
does not create a real one. Quality learning in such a class needs a checker or the person's feedback.

The "before" posteriors saturate near 1/(1-0.98)=50 failures because the discount is applied in both rows; the old
undiscounted rule would show larger b. Tests: `tests/test_omega_control.py` (`test_p3_*`).
