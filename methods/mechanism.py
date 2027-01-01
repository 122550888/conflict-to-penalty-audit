"""Evidence-constrained attribution with conservative abstention.

Uses: joint feasibility of written active constraints, minimal conflict sets,
history disagreement (compared as feasible point sets), semantic parsing of
descriptions (mathematical equivalence by 21x21 integer point sets), and
abstention when evidence is insufficient.
"""
import json
import itertools as it
from functools import lru_cache
import numpy as np
from scipy.optimize import linprog
from parser import parse_description

GRID = [(x, y) for x in range(21) for y in range(21)]


@lru_cache(None)
def _row_points(a, b, s, r):
    if s == '<=':
        return frozenset((x, y) for x, y in GRID if a * x + b * y <= r)
    if s == '>=':
        return frozenset((x, y) for x, y in GRID if a * x + b * y >= r)
    return frozenset((x, y) for x, y in GRID if a * x + b * y == r)


@lru_cache(None)
def pts(rows_json):
    rows = json.loads(rows_json)
    out = None
    for a, b, s, r in rows:
        cur = _row_points(a, b, s, r)
        out = cur if out is None else out & cur
    return frozenset(out if out is not None else ())


def rows_pts(rows):
    canon = sorted((r['coeff'].get('x', 0), r['coeff'].get('y', 0), r['sense'], r['rhs']) for r in rows)
    return pts(json.dumps(canon))


@lru_cache(None)
def pset(a, b, r):
    return frozenset((x, y) for x, y in GRID if a * x + b * y <= r)


@lru_cache(None)
def game(F):
    """Minimax allocation over a family of error sets (rows)."""
    A = np.array(F, float)
    m, n = A.shape
    G = np.vstack([np.c_[A, -np.ones(m)], np.c_[np.eye(n), np.zeros(n)]])
    cand = []
    for ix in it.combinations(range(m + n), n):
        M = np.vstack([np.r_[np.ones(n), 0], G[list(ix)]])
        if abs(np.linalg.det(M)) < 1e-9:
            continue
        z = np.linalg.solve(M, np.eye(n + 1)[0])
        if min(G @ z) >= -1e-9:
            cand.append(z)
    best = max(z[-1] for z in cand)
    p = np.unique([z[:-1].round(12) for z in cand if z[-1] >= best - 1e-9], axis=0).mean(0)
    dual = linprog(np.eye(m + 1)[-1], np.c_[A.T, -np.ones(n)], np.zeros(n), [np.r_[np.ones(m), 0]], [1])
    assert dual.success and abs(dual.fun - best) < 1e-8 and min(A @ p) > best - 1e-8
    return tuple(float(x) for x in p), float(best)


def unif(n, s):
    s = list(s)
    return tuple(1.0 / len(s) if j in s else 0.0 for j in range(n))


def minimal_family(n, clauses=None, require=None, forbid=None):
    """Minimal non-empty subsets E of range(n): hit every clause, include require, avoid forbid."""
    clauses = [set(c) for c in (clauses or [])]
    require = set(require or [])
    forbid = set(forbid or [])
    out = []
    for mask in range(1, 1 << n):
        E = {j for j in range(n) if mask >> j & 1}
        if E & forbid:
            continue
        if not require <= E:
            continue
        if not all(E & c for c in clauses):
            continue
        out.append(E)
    # keep minimal
    mins = [E for E in out if not any(D < E for D in out)]
    return tuple(tuple(int(j in E) for j in range(n)) for E in mins), [sorted(E) for E in mins]


@lru_cache(None)
def parse_cached(text):
    res = parse_description(text)
    # make candidates hashable & compute point sets
    cands = res.get('candidates') or []
    ps = []
    for c in cands:
        ps.append(pset(*c))
    uniq = tuple(sorted(set(ps), key=lambda p: (len(p), sorted(p)[:1])))
    return dict(status=res['status'], cands=tuple(cands), psets=uniq, reason=res.get('reason'))


def semantic_status(text, written_pset):
    p = parse_cached(text)
    if not p['psets']:
        return 'U', p
    if len(p['psets']) == 1:
        return ('R' if written_pset == p['psets'][0] else 'W'), p
    # ambiguous candidate set
    if all(written_pset == q for q in p['psets']):
        return 'R', p
    if all(written_pset != q for q in p['psets']):
        return 'W', p
    return 'A', p


def mus_of(active, written, demand_rows):
    n = len(active)
    sets = {b: rows_pts(written[b]) for b in active}
    d = rows_pts(demand_rows)
    bad = []
    for mask in range(1, 1 << n):
        S = [active[j] for j in range(n) if mask >> j & 1]
        inter = set(d)
        for b in S:
            inter &= sets[b]
        if not inter:
            bad.append(mask)
    mins = [m for m in bad if not any((k & m) == k and k != m for k in bad)]
    return [tuple(int(mask >> j & 1) for j in range(n)) for mask in mins]


def history_disagree(state, active, current_sets):
    out = set()
    hist = state.get('hist_sig', {})
    for j, b in enumerate(active):
        for sig in hist.get(b, []):
            hp = frozenset(map(tuple, sig))
            if hp != current_sets[b]:
                out.add(j)
                break
    return out


def allocate(state, alpha=0.5, policy='semantic'):
    """Return full analysis for one state.

    policy: 'semantic' (frozen primary), 'hard_only' (MUS+history, no parser),
            'no_history', 'full_no_abstain' (t=1 always, U outside evidence).
    """
    active = list(state['active'])
    n = len(active)
    written = state['written']
    desc = state['desc']
    demand = written.get('demand') or state.get('demand_rows')
    cur = {b: rows_pts(written[b]) for b in active}
    res = dict(n=n, active=active)
    # semantic status
    st = {}
    if policy in ('semantic', 'no_history', 'full_no_abstain'):
        for b in active:
            st[b], _ = semantic_status(desc[b], cur[b])
    else:
        for b in active:
            st[b] = 'U'
    Rset = {j for j, b in enumerate(active) if st[b] == 'R'}
    Wset = {j for j, b in enumerate(active) if st[b] == 'W'}
    mus = mus_of(active, written, demand)
    mus_sets = [set(j for j in range(n) if c[j]) for c in mus]
    H = history_disagree(state, active, cur) - Rset - Wset
    res.update(status=st, R=sorted(Rset), W=sorted(Wset), H=sorted(H), mus=mus)
    clauses = list(mus_sets)
    require = set(Wset)
    forbid = set(Rset)
    use_hist = bool(H) and policy != 'no_history'
    hist_clause = [set(H)] if use_hist and not Wset else []
    evidence_strong = bool(Wset or mus)
    evidence_weak = bool(hist_clause)
    # fallback ladder: relax weaker assumptions first
    fallback = 0
    F, Fsets = minimal_family(n, clauses + hist_clause, require, forbid)
    if not F:
        fallback = 1
        F, Fsets = minimal_family(n, clauses, require, forbid)
    if not F:
        fallback = 2
        F, Fsets = minimal_family(n, clauses, require, set())
    if not F:
        fallback = 3
        F, Fsets = minimal_family(n, clauses, set(), set())
    if not F:
        fallback = 4
        F, Fsets = minimal_family(n, hist_clause, set(), set())
    if not F:
        fallback = 5
        F, Fsets = minimal_family(n, [], set(), set())
    if not F:
        # no non-empty error set possible (n=0); safe zero allocation
        res.update(tier='none', fallback=fallback, family=[], p=[0.0] * n, t=0.0,
                   p_full=[0.0] * n, value=0.0)
        return res
    # evidence tier
    if fallback >= 5:
        tier = 'none'
    elif fallback == 4:
        tier = 'weak' if evidence_weak else 'none'
    elif evidence_strong:
        tier = 'strong'
    elif evidence_weak:
        tier = 'weak'
    else:
        tier = 'none'
    if tier == 'none':
        p_full = unif(n, set(range(n)))
        value = 0.0
    else:
        p_full, value = game(F)
    if policy == 'full_no_abstain':
        t = 1.0
    else:
        t = 1.0 if tier == 'strong' else (alpha if tier == 'weak' else 0.0)
    p = [t * x for x in p_full]
    res.update(tier=tier, fallback=fallback, family=Fsets, p=p, t=t, p_full=list(p_full), value=value)
    return res
