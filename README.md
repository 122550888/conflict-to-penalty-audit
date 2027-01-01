# When Solver Conflicts Are Not Blame

**Limits of Attribution, Penalty Allocation, and Branch Closure in LP/MILP Repair**

This branch accompanies the manuscript. The [main branch](https://github.com/122550888/conflict-to-penalty-audit/tree/main) documents an earlier study.

## Choose a result

| Question | What to open | What you can verify |
|---|---|---|
| Which edits can a conflict implicate? | [Graph enumeration](graph_check.py) · [Distribution](data/ecdf.csv) | Recompute all 1,023 graphs and 3,535 minimal covers. Minimax improves the worst case on 605 graphs and ties on 418. |
| Why did the observed advantage change sign? | [Fallback decomposition](data/fallback.csv) · [Weighting sensitivity](data/weighting.csv) | On 216 mixed adaptive updates, uniform fallback contributes +9.95 percentage points and the remaining updates contribute −0.23. |
| How much penalty can move? | [Model means](data/public_means.csv) · [Grouping](data/grouping.csv) · [Figure 3 estimates](data/fig3_estimates.csv) | Recalculate the model-weighted estimates, intervals and changes on matched triggers. |
| Does finding a repair improve the answer? | [Controlled search](data/controlled.csv) · [Paired contrasts](data/fig4c_paired_effects.csv) · [Restarts](data/restart_pairs.csv) | Regenerate 240 tasks and 2,880 searches. Under L at twelve attempts, continuation gains 13 text-selected returns and loses 29. |
| What did the language models do? | [Model labels and counts](data/model_activity.csv) · [Generation](data/generation.csv) · [Blind review](data/review.csv) · [Repair](data/repair.csv) | Check the model groups, response counts and verdicts for each stage. |

[Full verification guide and data definitions](VERIFICATION.md) · [Figure source](figures/) · [Experiment code](methods/)

## Run the checks

Use Python 3.12. From the repository root, run the first command with the standard library. Install the pinned dependencies for the remaining commands.

```sh
python -B verify.py
python -m pip install -r requirements.txt
python -B reproduce.py
python -B rebuild_figures.py --plots-only
```

The first command checks file integrity and aggregate comparisons. The second Python script rebuilds the deterministic studies and resamples the released summaries. The last command writes Figures 2–4 to `build/`. Use `python -B rebuild_figures.py` with Tectonic or pdfLaTeX and TikZ to include Figure 1. A populated Tectonic cache supports `--cached`.

No live model queries or commercial solver licenses are needed. Service outcomes and public benchmark solutions are supplied as aggregates. Both the input data available here and the limits of each check are documented in the [verification guide](VERIFICATION.md).

