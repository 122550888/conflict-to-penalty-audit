# Verification guide

The checks have two different starting points. The combinatorial and synthetic experiments start from definitions and seeds. Recorded model calls and benchmark solves start from grouped statistics. No script contacts a model provider. A match against a summary cannot authenticate individual service responses.

## Rebuild one study

Run commands from the root of the `constraints-reproduction` branch after installing [requirements.txt](requirements.txt). Python assertions must be enabled.

| Command | Evidence in the paper | Scope |
|---|---|---|
| `python -B verify.py` | Tables 7, 9, 10 and selected supplemental tables | Check SHA-256 digests, return counts, charge totals, denominators and paired differences. |
| `python -B reproduce.py --study theory` | Proposition 1, Table 6, Fig. 2a, Sections S4, S8 and S13 | Check the alternating construction at ten blocks, 189 certificate decisions, 23 LP cross-checks, 1,023 graphs and 913,581 family–order pairs. |
| `python -B reproduce.py --study search` | Table 10, Fig. 4, Table S13 | Generate 240 tasks, run all policy pairs, compare 5,760 budget records with the archived digest, then recompute paired intervals, restarts and score ties. |
| `python -B reproduce.py --study language` | Table S11 | Generate 60 language tasks, check the complete output digest and recompute the six full-set criteria. |
| `python -B reproduce.py --study intervals` | Figs. 2b and 3 | Recompute estimates and percentile intervals using cluster sums and model means. |
| `python -B rebuild_figures.py --cached` | Figs. 1–4 | Compile the diagram and render the numerical summaries with cached Tectonic assets. |

`python -B reproduce.py` runs all four studies. Synthetic files are generated in a temporary directory. The [reference digests](data/synthetic_checksums.json) use LF line endings. Use the pinned package versions for digest comparisons. A mismatch can arise from numerical or serialization differences. Check the numerical output before drawing conclusions.

## Attribution and allocation

U divides the charge among all active writers. L divides it among eligible writers in the selected conflict. O applies no penalty. When no minimal conflict remains after removing inherited editable blocks, two-level and minimax replay both revert to U.

- [Historical timing](data/historical_timing.csv) gives first-feasibility attempts. [Historical charge totals](data/historical_mass.csv) report correct, incorrect, unrated and reference-identical mass. Reference identity is a separate comparison and is excluded from the sum over ratings. Fractional entries are exact rational numbers.
- [Adaptive search](data/adaptive_returns.csv) contains counts under each rule. UL and OUL are pooled rows. Discovery includes the accepted frozen returns and any subsequent discoveries in unsuccessful runs.
- [Bootstrap blocks](data/bootstrap_blocks.csv) contains 120 anonymous design-cluster summaries, including clusters with no mixed updates. Figure 2b uses 20,000 stratified resamples with seed 202612. [Weighting](data/weighting.csv) gives equal weight in turn to updates, trajectories, tasks and design clusters.
- [Fallback](data/fallback.csv) splits the minimax gap from L using the full mixed sample as the denominator. Adaptive updates have equal weights. Public interventions average within each model first. The two contributions are additive. The decomposition was performed after data collection.
- [Benchmark revisions](data/benchmark_revisions.csv) records the COIN-OR source revisions. The codes net, mip and sample denote Data-Netlib, Data-miplib3 and Data-Sample. [Per-model means](data/public_means.csv) omit model identifiers. The three changes are threshold, coefficient and direction with a new threshold. The A, B and C columns measure loss from absent active targets, conflict exclusion and within-pool splitting. The gain column is the matched-cost gain per trigger. [Grouping](data/grouping.csv) records paired trigger counts and loss sums by model. The data support statistical recalculation after solver classification. Fresh solves and independent checks of individual witnesses require further inputs.

## Discovery and return

[Controlled search](data/controlled.csv) reports 720 runs per setting. Found counts discoveries. First and Text count acceptable returns from the same candidate stream. The six-attempt stream is a prefix of the twelve-attempt run. [Figure 4 rates](data/fig4ab_rates.csv) and [paired effects](data/fig4c_paired_effects.csv) use task resampling with all repetitions retained. Figures 2b (public comparison), 3 and 4 use 10,000 draws with seed 3309. Percentages and percentage-point differences have separate columns.

[Restart groups](data/restart_pairs.csv) condition on whether the closure path restarted. This is a post hoc comparison. The [trace audit](methods/trace_audit.py) reconstructs the 441 assignments in each generated state. In 29 text-selection losses under L, continuation failed to discover an acceptable candidate in nine cases, lost on a tie in 18 and selected a strictly better-scoring unacceptable candidate in two.

## Language model checks

[Model activity](data/model_activity.csv) counts recorded responses by model label. The model identifiers are response metadata. They do not establish checkpoint identity. Qwen groups `qwen4` and `qwen4-35b-a3b` only in stages where both appear. DeepSeek denotes `deepseek-flash` for these checks. The separate historical and adaptive samples are described in Section S13.

- [Generation](data/generation.csv) separates the first pass (0) and repeat (1) on the same 200 reference tasks.
- [Blind review](data/review.csv) separates 19 discrepancies (1) and 19 matched controls (0) per reviewer. A correct control must be explicitly retained to pass the primary rule. An equivalent rewrite preserves feasibility but fails the retention criterion.
- [Deletion screens](data/screens.csv) sum across both model groups. The last two columns count distinct tasks. The other outcome columns count outputs.
- [Repair](data/repair.csv) distinguishes policy runs from distinct calls. Identical requests can share responses within a stage. The six-attempt and 24-attempt stages use different sets of starts. They do not form a paired budget contrast.

Only summaries of historical ratings, model outputs and service calls are distributed. No individual ratings, service transcripts, credentials or per-request identifiers are included. The scripts cannot re-adjudicate the ratings or repeat stochastic service exchanges.

