"""Rebuild deterministic studies and check archived aggregates without service calls."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from verify import check, ROOT

DATA = ROOT/'data'
METHODS = ROOT/'methods'


def read(name):
    return pd.read_csv(DATA/(name+'.csv'))


def interval(values):
    a = np.asarray(values, dtype=float)
    samples = np.random.default_rng(3309).choice(a, (10_000, len(a))).mean(axis=1)
    return 100*np.r_[a.mean(), np.percentile(samples, [2.5, 97.5])]


def equal(x, y):
    np.testing.assert_allclose(np.asarray(x, float), np.asarray(y, float), rtol=0, atol=1e-6)


def empirical():
    # Preserve the cluster order, including clusters with no mixed updates.
    a = read('bootstrap_blocks')
    rng = np.random.default_rng(202612)
    w = np.zeros((20_000, len(a)), dtype=int)
    for label in ('P1','P2','D1','N1','Pair'):
        ids = np.flatnonzero(a.stratum == label)
        k = len(ids)
        w[:, ids] = rng.multinomial(k, [1/k]*k, len(w))
    assert len(a)==120 and (w.sum(axis=1)==120).all()
    sums = a.minimax_sum-a.L_sum
    rep = w @ np.c_[sums, a.updates]
    rep = rep[rep[:,1]>0]
    compare = read('paired_intervals').set_index('setting')
    equal(100*np.r_[sums.sum()/a.updates.sum(), np.percentile(rep[:,0]/rep[:,1],[2.5,97.5])],
          compare.loc['adaptive'])
    v = read('public_means')
    rhs = v[v.kind=='rhs']
    equal(interval(rhs.mm-rhs.L), compare.loc['threshold'])
    for r in read('fig3_estimates').itertuples():
        y = v[v.kind==r.intervention]
        assert len(y)==r.models and y['mixed' if r.panel=='b' else 'triggers'].sum()==r.updates
        equal(interval(y[r.metric]), [r.estimate, r.lo95, r.hi95])
    print('Recomputed Fig. 2b and Fig. 3 estimates and bootstrap limits.')


def language(path):
    df = pd.read_csv(path/'language.csv')
    semantic = df[df.rule=='semantic']
    m = semantic[semantic['style']=='base']
    hit = m.hit.sum()
    full = m.full.sum()
    spent = m.spent.sum()
    err = m[m.bad>0]
    mixed = semantic[semantic.mixed==1].groupby('style').hit.mean()
    assert (len(m), len(err), err.missed.sum(), m.mixed.sum())==(11340,9040,1268,3285)
    assert (len(err[err.trigger==1]),err.loc[err.trigger==1,'missed'].sum())==(2689,139)
    values = [mixed.base, mixed.base-mixed.min(), 1-(spent-hit)/(len(m)-full),
              hit/full, err.missed.mean(), hit-spent*full/len(m)]
    tests = [values[0]>=.75,values[1]<=.05,values[2]>=.30,
             values[3]>=.85,values[4]<=.05,values[5]>0]
    assert tests == [False,True,True,True,False,True]
    print('Table S11, six criteria in order:', [round(float(v),6) for v in values])


def controlled(path):
    v = pd.read_csv(path/'paired.csv')
    assert len(v)==5760
    keys=['task','rep']
    for r in read('controlled').itertuples():
        s = v[(v.budget==r.budget)&(v.L==int(r.penalty=='L'))&(v.cont==int(r.branch=='continue'))]
        assert (len(s),s.found.sum(),s['first'].sum(),s.best.sum(),s.restart.sum())==(
            r.runs,r.found,r.first,r.text,r.restarts)
    for b in [6,12]:
        x = v[(v.budget==b)&(v.L==1)]
        c,t = [x[x.cont==j].set_index(keys).sort_index() for j in [0,1]]
        assert c.index.equals(t.index) and c['first'].equals(t['first'])
        for r in read('fig4ab_rates').query('budget==@b').itertuples():
            y = c if r.branch=='close' else t
            col = {'first':'first','text':'best','discovery':'found'}[r.outcome]
            equal(interval(y[col].groupby(level=0).mean()), [r.rate_pct,r.lo95_pct,r.hi95_pct])
        diffs = {'combined':t.best-c['first'],'selection_close':c.best-c['first'],
                 'continuation_text':t.best-c.best,'discovery':t.found-c.found}
        for r in read('fig4c_paired_effects').query('budget==@b').itertuples():
            delta = diffs[r.contrast]
            assert ((delta>0).sum(),(delta==0).sum(),(delta<0).sum())==(r.wins,r.ties,r.losses)
            equal(interval(delta.groupby(level=0).mean()),[r.difference_pp,r.lo95_pp,r.hi95_pp])
    print('Reproduced Table 10 and Fig. 4, including task bootstrap intervals.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study',choices=['all','intervals','theory','search','language'],default='all')
    study=parser.parse_args().study
    check()
    if study in ('all','intervals'):
        empirical()
    expected=json.loads((DATA/'synthetic_checksums.json').read_text(encoding='utf8'))
    with TemporaryDirectory() as tmp:
        path=Path(tmp)
        def run(script):
            subprocess.run([sys.executable,'-B',str(script)],cwd=path,check=True)
        def compare(name):
            raw=(path/name).read_bytes().replace(b'\r\n',b'\n')
            if hashlib.sha256(raw).hexdigest()!=expected[name]:
                raise ValueError('Output differs from reference: '+name)
        if study in ('all','theory'):
            run(ROOT/'graph_check.py')
            run(METHODS/'orders.py')
            run(METHODS/'exact.py')
            compare('exact.csv')
            run(METHODS/'check_equal.py')
            run(METHODS/'tolerance.py')
        if study in ('all','search'):
            for script in ('generate','search','score','trace_audit'):
                run(METHODS/(script+'.py'))
            for filename in ('tasks.json','targets.json','paired.csv'):
                compare(filename)
            controlled(path)
        if study in ('all','language'):
            run(METHODS/'language.py')
            compare('language.csv')
            language(path)
    print('Requested checks passed.')


if __name__=='__main__':
    main()

