"""Check the loss bound in Proposition 1 on the ten-block construction."""
from math import isclose

def check(actual, expected):
    if isinstance(expected, float):
        if isclose(actual, expected, rel_tol=1e-8, abs_tol=1e-8):
            return
    elif actual == expected:
        return
    raise ValueError(f"Observed {actual!r}, expected {expected!r}")


def tolerance_check():
    """Check the displayed k=10 losses both by feasible points and independent LPs."""
    from fractions import Fraction as F
    import numpy as np
    from scipy.optimize import linprog
    # x, y, coordinatewise absolute-difference bounds, guaranteed first-block hit.
    k = 10
    n = 3*k + 1
    basis = np.eye(n)
    x, y, d, h = basis[:k], basis[k:2*k], basis[2*k:3*k], basis[-1]
    objective = -h
    print("S4   Known-fault losses on ten blocks.")
    for epsilon, percent in [(F(0), 90), (F(1,20), 82), (F(1,10), 74),
                             (F(1,5), 58), (F(1,4), 50)]:
        theta = min(4*epsilon, F(1))
        a = [(1-theta)/k + theta*F(i < 2, 2) for i in range(k)]
        b = [(1-theta)/k + theta*F(2 if i == 0 else int(i < 3), 4)
             for i in range(k)]
        check(sum(a), 1)
        check(sum(b), 1)
        check(sum(abs(v-w) for v, w in zip(a, b))/2, epsilon)
        check(1 - min(a[0], b[0]), F(percent, 100))
        equalities = [x.sum(axis=0), y.sum(axis=0)]
        for part, vec, start in [(a, x, 0), (b, y, 1)]:
            for i in range(start, k-1, 2):
                check(part[i], part[i+1])
                equalities.append(vec[i]-vec[i+1])
        constraints = [h-x[0], h-y[0], *(x-y-d), *(y-x-d), d.sum(axis=0)]
        result = linprog(objective, A_eq=equalities,
                         b_eq=[1., 1.]+[0.]*(len(equalities)-2),
                         A_ub=constraints, b_ub=[0.]*(len(constraints)-1)+[2*float(epsilon)],
                         bounds=(0., None), method="highs")
        if not result.success:
            raise ValueError(result.message)
        check(1+result.fun, percent/100)
        print("epsilon, LP loss, exact loss", epsilon, round(1+result.fun, 8), F(percent, 100))
    check(1-F(1, sum(2**i for i in range(k))), F(1022,1023))
    print("Exact invariant loss with ratio 1:2", F(1022,1023))





if __name__ == '__main__':
    tolerance_check()
