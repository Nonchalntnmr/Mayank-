# Latency in the arm choice: single-run spread against posterior of the mean

**This is a simulation, not a measurement of the deployed router.** Adapted from Agent 07's `h4_sim.py`. Environment (two arms, haiku and sonnet,
success rate, cost and log-normal latency taken from stored `confidently_wrong_v2` live-run statistics) and learner state are simulated; the
choice rule is the repository's `decide.choose_arm`. Arms: true utility haiku 0.6869, sonnet 0.7497 (gap 0.0628).

Before: `choose_arm` drew each arm's latency from the spread of single runs (`lat_sd`), which is observation noise. After: it draws the mean
log-latency from its posterior (`lat_sd / sqrt(lat_n)`) and adds the log-normal mean correction. A fixed point estimate (no draw) was tried first and
locked an arm out in some seeds (one bad early timing; share of the dominated arm up to 1.0, regret up to 314), so the draw is kept but shrinks with evidence.

Command (from the repository root, 20 seeds 0-19, 5000 rounds, no network):

    PYTHONPATH=src python experiments/routing/mean_latency_sim.py

Output:

    sampled-latency        | share dominated arm, last 1000 of 5000 : mean 0.1430 sd 0.0202 | cumulative regret: mean 49.98 sd 13.76
    posterior-mean-latency | share dominated arm, last 1000 of 5000 : mean 0.0090 sd 0.0103 | cumulative regret: mean 17.87 sd 14.97

Agent 07's variant (draw with sd / sqrt(n), no mean correction) gave 0.003 and regret 8; the difference is the log-normal mean term.
The unit test `tests/test_kernel.py::test_with_concentrated_quality_posteriors_the_choice_is_deterministic` pins the rule.
