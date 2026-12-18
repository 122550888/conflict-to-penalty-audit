"""Reproduce the exact single-variable rewrite audit. Python 3.9+, no packages."""
from fractions import Fraction as F
from itertools import combinations, permutations
from pathlib import Path
import json
import csv

if not __debug__:
    raise RuntimeError("Run without -O to keep the checks enabled.")
OUT = Path(__file__).resolve().parent
# A row consists of an occurrence name, sense, coefficient and RHS.
def row(name, op, rhs, coeff=1):
    return (name, op, F(coeff), F(rhs))

def interval(rows):
    lo, hi = F(0), F(4)
    for _, op, a, b in rows:
        assert op in ('=', '<=', '>=') and a > 0
        if op in ('=', '>='): lo = max(lo, b/a)
        if op in ('=', '<='): hi = min(hi, b/a)
    return None if lo > hi else (lo, hi)

def key(rows, normalized=False):
    def signature(r):
        _, op, a, b = r
        scale = next((abs(z) for z in (a,b) if z), F(1)) if normalized else F(1)
        return op, a/scale, b/scale
    return sorted(map(signature,rows))

def passes(level, left, right):
    if key(left) == key(right): return True
    if level == 1: return False
    if key(left,True) == key(right,True): return True
    if level == 2: return False
    short, long = sorted((left,right),key=len)
    if len(long)==len(short)+1:
        for i in range(len(long)):
            rest = long[:i]+long[i+1:]
            if key(rest,True)==key(short,True) and interval(rest)==interval(long):
                return True
    return level==4 and interval(left)==interval(right)

def iises(blocks,order):
    seq=[(block,r) for block in order for r in blocks[block]]
    for size in range(1,len(seq)+1):
        for subset in combinations(seq,size):
            rows=[r for _,r in subset]
            if interval(rows) is not None: continue
            witnesses=[interval(rows[:i]+rows[i+1:]) for i in range(size)]
            if all(w is not None for w in witnesses):
                yield dict(pool=''.join(sorted({b for b,r in subset})),
                           rows=','.join(r[0] for r in rows),
                           deletion_witnesses=','.join(str(w[0]) for w in witnesses))

def shares(pool, sources):
    eligible=[b for b in pool if sources[b] is not None]
    return tuple(F(1,len(eligible)) if b in eligible else F(0) for b in 'ABC')

def show(vector):
    return ','.join(map(str,vector))

def run():
    u=row('u','<=',1)
    v=row('v','<=',2)
    tests=[([u,v],[row('v_new','<=',2),row('u_new','<=',1)]),
           ([u],[row('scaled','<=',2,2)]),
           ([u],[v,u]),
           ([row('equal','=',1)],[u,row('lower','>=',1)])]
    records=[]
    for level,(left,right) in enumerate(tests,1):
        for k in range(1,5):
            assert passes(k,left,right)==passes(k,right,left)==(k>=level)
        # B and C acquire distinct writers before the rewrite of A.
        start=dict(A=left,B=[row('oldB','>=',3)],C=[row('oldC','>=',4)])
        mid=dict(start,B=[row('B','>=',2)])
        before=dict(mid,C=[row('C','>=',3)])
        after=dict(before,A=right)
        for M in (start,mid,before,after):
            assert interval(sum(M.values(),[])) is None
        for order in permutations('ABC'):
            old=next(iises(before,order))
            new=list(iises(after,order))
            # Match row occurrences via the original names, with the tight
            # upper bound as the conflicting direction of the equality.
            mapped={'u':'u_new','v':'v_new'} if level==1 else (
                    {'u':'scaled'} if level==2 else {'equal':'u'} if level==4 else {})
            wanted={mapped.get(r,r) for r in old['rows'].split(',')}
            fixed=next(c for c in new if c['pool']==old['pool'] and
                       set(c['rows'].split(','))==wanted)
            fresh=new[0]
            item=dict(level=level,order=''.join(order))
            for tag,cert in [('base',old),('matched',fixed),('fresh',fresh)]:
                item.update({tag+'_'+k:v for k,v in cert.items()})
            item['switch']=int(old['pool']!=fresh['pool'])
            for k in range(1,5):
                writers={b:None for b in 'ABC'}
                for i,(b,M,N) in enumerate([('B',start,mid),('C',mid,before),('A',before,after)],1):
                    if i==3:
                        baseline=shares(old['pool'],writers)
                        assert writers==dict(A=None,B=1,C=2)
                    if not passes(k,M[b],N[b]):
                        writers[b]=i
                item['base_mass']=show(baseline)
                for tag,cert in [('matched',fixed),('fresh',fresh)]:
                    amount=shares(cert['pool'],writers)
                    assert sum(amount)==1
                    item[f'R{k}_{tag}_mass']=show(amount)
                    item[f'R{k}_{tag}_change']=int(amount!=baseline)
            records.append(item)
    assert len(records)==24
    totals={}
    for level in range(1,5):
        cases=[case for case in records if case['level']==level]
        assert len(cases)==6
        totals[f'T{level}']={k:sum(case[k] for case in cases) for k in cases[0]
                            if k=='switch' or k.endswith('_change')}
        for case in cases:
            for k in range(1,5):
                assert case[f'R{k}_matched_change']==int(k<level)
                assert case[f'R{k}_fresh_change']==int(k<level or case['switch'])
    with (OUT/'paired_checks.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=records[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(records)
    (OUT/'summary.json').write_text(json.dumps(totals,indent=2)+'\n',encoding='utf-8')
    print('level, block switches, LNC matched/fresh changes, semantic matched/fresh changes')
    for k,v in totals.items():
        print(k,*(v[key] for key in ('switch','R1_matched_change','R1_fresh_change','R4_matched_change','R4_fresh_change')))

if __name__=='__main__':
    run()
