"""Recompute Fig. 2a from labelled graphs, with no recorded search inputs."""
import csv
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

EDGES = tuple(combinations(range(5), 2))
MASKS = tuple((1 << u) | (1 << v) for u, v in EDGES)


def values(edges):
    # A cover is minimal exactly when deleting any one member breaks coverage.
    covers = {x for x in range(32) if all(x & e for e in edges)}
    minimal = sorted(x for x in covers if all(x ^ (1 << j) not in covers
                                              for j in range(5) if x & (1 << j)))
    a = np.array([[(x >> i) & 1 for i in range(5)] for x in minimal], dtype=float)
    equal = np.array([sum((e >> i) & 1 for e in edges) for i in range(5)]) / (2 * len(edges))
    # Maximize z subject to a p >= z, sum p = 1 and p >= 0.
    result = linprog([0]*5 + [-1], A_ub=np.column_stack((-a, np.ones(len(a)))),
                     b_ub=np.zeros(len(a)), A_eq=[[1]*5 + [0]], b_eq=[1], method='highs')
    if not result.success:
        raise RuntimeError(result.message)
    return len(a), np.min(a @ equal), -result.fun


def main():
    bins = Counter()
    worlds = 0
    for code in range(1, 1 << len(MASKS)):
        edges = [e for i, e in enumerate(MASKS) if code & (1 << i)]
        count, two, mm = values(edges)
        worlds += count
        bins[round(100 * (mm-two), 7)] += 1
    with (Path(__file__).parent/'data'/'ecdf.csv').open(encoding='utf8') as f:
        expected = {float(r['gain_pp']): int(r['graphs']) for r in csv.DictReader(f)}
    if bins != expected or worlds != 3535:
        raise ValueError((worlds, bins))
    print(f'Fig. 2a verified: {worlds} minimal covers, {bins[0]} ties, {1023-bins[0]} gains.')


if __name__ == '__main__':
    main()
