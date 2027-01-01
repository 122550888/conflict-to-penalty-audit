"""Template-cue baseline for the language comparison.

It counts Arabic digits in capacity
sentences and flags blocks whose single written rhs equals one of those numbers.
"""
import json, re
from pathlib import Path
from mechanism import rows_pts, mus_of, history_disagree, unif

HERE = Path(__file__).resolve().parent


def spell(n):
    ones = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
    tens = 'zero ten twenty thirty forty fifty sixty seventy eighty ninety'.split()
    if n < 20:
        return ones[n]
    return tens[n // 10] + ('-' + spell(n % 10) if n % 10 else '')


nums = {spell(i): str(i) for i in range(100)}
words = re.compile(r'\b(?:' + '|'.join(sorted(nums, key=len, reverse=True)) + r')\b')


def restore(t):
    return words.sub(lambda m: nums[m[0]], t)


def digits(t):
    return re.findall(r'\d+', t)


def data(t):
    a = [s for s in t.split('. ') if not s.startswith(('Each x', 'All y loads bypass this gate and use',
                                                       'The same consumption rates'))]
    return tuple(map(int, digits(restore(' '.join(a)))))


def old_alloc(state):
    active = list(state['active'])
    n = len(active)
    written = state['written']
    desc = state['desc']
    demand = written.get('demand')
    cur = {b: rows_pts(written[b]) for b in active}
    mus = mus_of(active, written, demand)
    h = bool(mus)
    loc = set()
    for c in mus:
        loc |= {j for j in range(n) if c[j]}
    histdiff = history_disagree(state, active, cur)
    vals = [data(desc[b]) for b in active]
    multi = {j for j, v in enumerate(vals) if len(v) > 1}
    copy = {j for j in multi if len(written[active[j]]) == 1 and written[active[j]][0]['rhs'] in vals[j]}
    text = {j for j, b in enumerate(active) if len(digits(desc[b])) >= 4}
    union = text | histdiff
    strong = h or bool(copy)
    medium = bool(multi) if not strong else False
    t = 1.0 if strong else (0.5 if medium else 0.0)
    if h:
        p_full = unif(n, loc if loc else set(range(n)))
    else:
        p_full = unif(n, union if union else set(range(n)))
    p = [t * x for x in p_full]
    status = 'S' if strong else ('M' if medium else 'W')
    return dict(p=p, p_full=list(p_full), t=t, tier=status, fallback=0,
                status=[''] * n, mus=mus, H=sorted(histdiff), W=[], R=[],
                copy=sorted(copy), multi=sorted(multi), text=sorted(text))
