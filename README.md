# Conflict-to-Penalty Attribution Audit

Reproduction code and aggregate results for *Conflict-to-Penalty Attribution Audit: Conditional Mechanism Boundaries in Constraint-Block LP/MILP Repair*.

A solver conflict can identify a set of incompatible constraints. Which past edit, if any, should receive a penalty? Does finding a feasible model earlier improve the model returned? This repository tests those questions separately using controlled examples.

## Quick start

Use Python 3.12 with the standard library and assertions enabled. Run from the repository root.

```sh
python verify.py
python verify.py --full
```

The first command checks SHA-256 digests and selected totals. The second copies only Python code into a temporary directory and regenerates the computational results. Expect the message `Offline reproduction completed.` No external solver, API key, network connection or model service is required.

## What the experiments reproduce

| Question | Result in the tested settings | Files |
|---|---|---|
| Does registration change under a rewrite? | With matched conflict blocks, LNC preserves all six T1 comparisons. Selecting a fresh IIS changes the conflict blocks once. | [Rewrite study](rewrites/) · [Table 3 counts](rewrites/summary.json) |
| Which constraints appear in the conflict? | In the five-row test, 40 of 120 deletion orders include the correct scripted edit. | [Sensitivity results](replay/sensitivity/summary.json) |
| Does search return an accepted model? | OFF and DFS each accept 48/48 frozen returns. Mean-LW accepts 32/48. Mean-Once and Bias-Once each accept 48/48. | [Table 5 counts](replay/controls/out/summary.csv) · [Paired comparisons](replay/controls/out/pair_summary.csv) |
| Can all faults be repaired before a branch closes? | In 20,531 of 913,581 family–order pairs, the first feasible state is the fully repaired state. | [Repair orders](repair_orders/) · [Table 8 counts](repair_orders/summary.csv) |

These counts describe the constructed cases. They do not estimate production failure rates.

## How the replay works

[The generator](replay/sensitivity/generate.py) builds three two-variable LP templates at four scales. Two proposal streams and two row-deletion orders give 48 matched settings. The generator computes local diagnoses and the 144 baseline runs from the model equations. The [search controls](replay/controls/replay.py) vary traversal, penalty recipients and score updates. The full run checks 1,536 row subsets and 2,880 trials, including [coefficient](replay/controls/out/grid.csv) and [seed](replay/controls/out/seeds.csv) comparisons. A separate [selector](replay/controls/check.py) checks the paths against the same diagnoses.

The public checks compare regenerated summaries to saved aggregate results. All per-run traces, diagnostic caches and individual enumeration records are generated locally and discarded after verification. The public checks do not authenticate the archived trajectories that were used in the study.

## Online service results

[Table S39](aggregates/S39.csv) covers the 54 retained online runs. [Table S40](aggregates/S40.csv) reports rating coverage and penalty mass. For WB54, 108 of 110 units have matched labels. The table's share is conditional on known labels. The checks validate selected totals only. Individual ratings, raw service logs and the submission archive are excluded.

See [CITATION.cff](CITATION.cff) for software citation metadata.
