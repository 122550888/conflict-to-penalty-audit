# When Solver Conflicts Are Not Blame

**Limits of Attribution, Penalty Allocation, and Branch Closure in LP/MILP Repair**

This branch contains code and aggregate results for checking the manuscript's numerical comparisons and rebuilding Figures 1–4. The [main branch](https://github.com/122550888/conflict-to-penalty-audit/tree/main) documents an earlier study with different table numbers and experiments.

## Start here

From this branch's root, run the first check with Python 3.12 and its standard library. The graph enumeration and plotting commands also use the packages in the requirements file.

```sh
python -B verify.py
python -m pip install -r requirements.txt
python -B graph_check.py
python -B rebuild_figures.py --plots-only
```

To include the argument diagram in Figure 1, install Tectonic or pdfLaTeX with TikZ and run `python -B rebuild_figures.py`. With a populated Tectonic cache, add `--cached` to stay offline. The PDFs are written to `build/`. Font availability may affect layout.

## What to check

| Research question | Inputs | Check |
|---|---|---|
| When does a robust allocation improve the worst-case hit share? | [Graph distribution](data/ecdf.csv) and [paired intervals](data/paired_intervals.csv) | [Graph enumeration](graph_check.py) reconstructs the 1,023 graphs and their 3,535 minimal covers. Figure 2a has 605 gains and 418 ties. |
| What happens when no conflict survives among active writers? | [Fallback decomposition](data/fallback.csv) | The 145 fallbacks among 216 mixed adaptive updates contribute +9.95 percentage points. The other 71 contribute −0.23. See Table 7 and Supplementary Table S6. |
| Where is penalty mass lost? | [Public model estimates](data/fig3_estimates.csv) | Check the three loss components, mixed-pool hits and gains at matched cost in Figure 3. |
| Does finding an acceptable candidate improve the returned answer? | [Both penalty settings](data/controlled.csv), [rates](data/fig4ab_rates.csv), [paired changes](data/fig4c_paired_effects.csv), [restart groups](data/restart_pairs.csv) | Compare Table 10, Figure 4 and Supplementary Table S13. At 12 attempts under L, continuation gains 13 and loses 29 text-selected returns. Restart groups are descriptive. |

## How to interpret the data

- L splits a charge over eligible writers in one selected conflict. U splits it over all active writers. O applies no penalty. The minimax and two-level rules use U when the active conflict family is empty.
- A mixed active pool contains both deviating and non-deviating writers. In the fallback table, units count tasks or models. Adaptive gaps weight mixed updates equally. Public-model gaps weight models equally, retaining each model's full mixed-update denominator in both contributions.
- In Figure 3, A denotes a missing active target, B a target excluded from the selected conflict and C loss from splitting within its pool. The three public interventions change thresholds, coefficients or direction with an adjusted threshold.
- Found counts runs with any acceptable candidate. First and Text count acceptable returns under two selectors applied to the same stream. Each setting has 240 tasks with three repetitions. The six-attempt results use prefixes of the twelve-attempt searches. Wins and losses for continuation compare it with closure.
- Rates use percentages. Differences use percentage points. The plotted 95% intervals are supplied estimates. Full resampling details are in the supplementary methods, Sections S6, S8, S9 and S13.

## Scope

The graph check solves a linear program for each graph. The other checks test arithmetic and consistency across published aggregates. The figure scripts render these aggregates. Recomputing the empirical estimates and intervals from individual runs requires the experiment archive accompanying the paper. Its entry points are listed in Supplementary Table S3.

This branch excludes individual ratings, service exchanges, task-level search traces, provider identifiers, manuscript files and submission archives.
