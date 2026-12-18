# Rewrite levels and IIS selection

This resource reproduces the enumeration in Section 3.3 and Table 3 of the accompanying manuscript. It uses four constructed one-variable cases and six block orders per case. No online generations, external files, random seeds or solver installations are required.

## Reproduction

Run `python3 verify_rewrites.py` with Python 3.9 or later and assertions enabled. The script regenerates `paired_checks.csv` and `summary.json` beside the script. All arithmetic uses exact fractions. Compare the six counts for each row of Table 3 with the following keys in the corresponding entry of the JSON file.

| Column | Key |
|---|---|
| Matched blocks, R1 through R4 | R1_matched_change through R4_matched_change |
| Fresh IIS, Switch | switch |
| Fresh IIS, R4 | R4_fresh_change |

Each cell counts orders out of six. The JSON file also gives changes under fresh selection for R1 through R3.

## Cases and source histories

The variable is continuous on [0,4]. A is initially inherited. Before the comparison, edit 1 replaces the lower bound in B from 3 to 2, and edit 2 replaces the lower bound in C from 4 to 3. Both edits change the block feasible set. Edit 3 rewrites A. The labels u and v stand for x ≤ 1 and x ≤ 2. Ordered row lists specify the order within A. Each row of the following table describes a separate starting A and its replacement.

| Level | A before | A after |
|---|---|---|
| T1 | u, v | v_new, u_new with the same two bounds in reverse order |
| T2 | u | scaled, given by 2x ≤ 2 |
| T3 | u | v, u |
| T4 | equal, given by x = 1 | u, lower with lower given by x ≥ 1 |

R1 is the original LNC comparison of row multisets, ignoring names. R2 compares multisets of positively normalized rows. R3 also accepts one implied row insertion or deletion after normalization. R4 compares the two block feasible sets. R2 through R4 are constructed comparators for this check. The interval routine handles positive coefficients and the three relations used here. It does not implement a general LP or MILP checker.

## Reading the records

The same block order applies before and after each edit. The selector examines row subsets by increasing size and lexicographic order of positions. A certificate requires an empty interval intersection and a nonempty intersection after deleting each selected row in turn. Equalities stay intact for this test. Each deletion witness is the left endpoint of the remaining interval, in the order of the selected rows.

- `base` selects the first certified IIS before the rewrite.
- `matched` uses a certified IIS after the rewrite corresponding to the original conflict. For T1, match occurrence names through the renaming. For T2, use the scaled row. For T3, keep u. For T4, use the upper direction of the old equality.
- `fresh` selects the first certified IIS after the rewrite without requiring a match.
- A `pool` field lists the blocks in the IIS before eligibility filtering. The `switch` flag compares these block sets between base and fresh selection. Changes of row names or row identities within a fixed block set do not count.
- A `mass` field gives executable block shares in A, B, C order under initial-source exclusion, unit budget and Uniform allocation. A change flag compares the entire vector with the pre-edit vector.

The 24 paired checks are a finite enumeration of the specified configurations. They do not estimate frequencies in a solver service or the effect of rewrites on repair quality.
