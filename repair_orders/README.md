# Feasibility under different repair orders

These files reproduce Section 3.4 and Table 8. They evaluate the consequence of closing a branch at its first feasible state for a prescribed family of repairs. The counts refer to labeled mathematical configurations, including isomorphic families. They cannot estimate a rate for service trajectories.

## Reproduction

Use Python 3.9 or later, standard library only, with assertions enabled. Run in the extracted directory.

    python3 verify_closure.py
    python3 cross_check.py

The first script writes families.jsonl, examples.json and summary.csv in its directory. The second script reads the records, independently verifies completeness and order counts, and prints the nonmonotone example. No network connection, model service, saved trace or solver installation is needed.

## Construction

For each f from 1 to 5, the generator enumerates nonempty antichains of nonempty subsets of f labeled indices. A family represents all minimal conflicts of the erroneous cap blocks against a fixed background. Each edge C supplies a hard covering inequality requiring at least one binary variable indexed by C to equal one. Initially all variables have additional upper bounds of zero. One restoration changes the specified upper bound to one permanently. All orders are legal. The all-ones vector belongs to the reference and every proper restoration excludes it.

For every restored subset the script enumerates the feasible binary points and compares the full set with the reference. It derives the minimal conflicts from the infeasible retained caps and the minimal correction subsets from the feasible restored states. It compares the latter with all minimal hitting sets. It then traces the first feasible prefix of every permutation. A permutation with an early feasible prefix is counted once even though the branch would stop at that prefix. Thus distinct planned suffixes can share the same observed prefix.

The independent checker recursively constructs monotone Boolean functions by splitting on the last variable, keeping all pointwise ordered pairs of smaller functions. It removes the two constant functions. Every remaining truth table must occur exactly once in the generated records. A subset dynamic program propagates paths only from infeasible states and weights a first hit at depth d by (f-d)! to count full permutations. It verifies all first-hit histograms and all counts by last block. The nonmonotone example is excluded from Table 8.

## Record format

A subset is an integer mask. Indices 1, 2, 3, 4, 5 correspond to bits 1, 2, 4, 8, 16. For example, 5 denotes the first and third indices. A binary point is encoded by its support. The family containing masks 3, 5 and 6 consists of the three pairs on three indices.

- families.jsonl has one record per family. `conflicts` and `mcs` are lists of subset masks. `common` is the intersection mask of all MCSs. `tau` is the smallest MCS size. `first_by_depth` counts orders by first feasible depth, starting at one. `successes_by_last` counts completions by final block, starting at index one. `orders`, `early` and `reach` count total permutations, early stops and completions.
- summary.csv groups by f. The columns all_early, mixed and none_early count families. The columns orders, early and reach count family–order pairs. Table 8 omits the redundant early column and includes sums over f.
- examples.json evaluates all six permutations in each three-block example directly from its defining inequalities. Its points field lists supports at the first feasible prefix. The separate nonmonotone example in cross_check.py uses actual scalar values in {0,1,2}.

Across 7,768 families there are 913,581 planned orders, of which 20,531 first reach feasibility at the complete restoration. The two three-block examples and the independent check do not add observations to these totals.
