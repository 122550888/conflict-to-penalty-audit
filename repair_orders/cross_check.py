"""Independent check via monotone Boolean tables and prefix dynamic programming."""
from pathlib import Path
from itertools import permutations
from math import factorial
import json, csv

if not __debug__: raise RuntimeError("Please enable assertions.")
root=Path(__file__).resolve().parent

def tables(n):
    if n==0: return [0,1]
    smaller=tables(n-1)
    half=1<<(n-1)
    # The restrictions without and with the last bit must be ordered pointwise.
    return [a|(b<<half) for a in smaller for b in smaller if (a & ~b)==0]

def check(record):
    n=record['f']
    full=(1<<n)-1
    states=range(full+1)
    bits=[1<<i for i in range(n)]
    possible=[any(s&m==m for m in record['mcs']) for s in states]
    # Recover all minimal true masks and maximal false masks.
    assert [s for s in states if possible[s] and all(not possible[s^b] for b in bits if s&b)]==record['mcs']
    edges=sorted(full^s for s in states if not possible[s] and all(possible[s|b] for b in bits if not s&b))
    assert edges==record['conflicts']
    assert min(bin(x).count('1') for x in record['mcs'])==record['tau']
    # Count all paths avoiding feasible states. A first hit at depth d
    # represents (n-d)! full permutations with that prefix.
    live=[0]*(full+1)
    live[0]=1
    hits=[0]*n
    for s in range(1,full+1):
        ways=sum(live[s^b] for b in bits if s&b)
        if possible[s]:
            d=bin(s).count('1')
            hits[d-1]+=ways*factorial(n-d)
        else: live[s]=ways
    last=[live[full^b] for b in bits]
    assert last==record['successes_by_last']
    assert sum(b for b,num in zip(bits,last) if num)==record['common']
    assert sum(hits)==record['orders']==factorial(n)
    assert hits==record['first_by_depth'] and hits[-1]==record['reach']==sum(last)
    assert sum(hits[:-1])==record['early']
    return sum(1<<s for s in states if possible[s])

def other_cases():
    # A changes x=1 to x>=0. B and C change x<=0 to x>=1.
    def points(order):
        return [x for x in range(3) if ('A' in order or x==1) and
                all((x>=1 if b in order else x<=0) for b in 'BC')]
    states=['','A','B','C','AB','AC','BC','ABC']
    p={s:points(s) for s in states}
    minimal=[s for s in states if p[s] and all(not p[t] for t in states if set(t)<set(s))]
    assert minimal==['A','BC']
    assert [s for s in states if p[s]==[1,2]]==['ABC']
    reached=[''.join(o) for o in permutations('ABC') if not any(points(o[:i]) for i in (1,2))]
    assert reached==['BAC','CAB']
    # The same minimal feasible sets in a different, monotone system.
    # These constraints are a+b>=1 and a+c>=1 with zero caps on unrestored blocks.
    assert all((('A' in s) or ('B' in s and 'C' in s)) ==
               all(set(s)&set(row) for row in ('AB','AC')) for s in states)
    return dict(nonmonotone_points=p,nonmonotone_reached=reached)

def main():
    all_rows=[json.loads(line) for line in (root/'families.jsonl').read_text().splitlines()]
    summary=list(csv.DictReader((root/'summary.csv').read_text().splitlines()))
    assert len(summary)==5
    for n,total in enumerate(summary,1):
        rows=[r for r in all_rows if r['f']==n]
        got={check(r) for r in rows}
        expected=set(tables(n))-{0,(1<<(1<<n))-1}
        assert got==expected and len(got)==len(rows)==int(total['families'])
        assert int(total['f'])==n
        for field in ['orders','early','reach']:
            assert sum(r[field] for r in rows)==int(total[field])
        assert int(total['all_early'])==sum(r['reach']==0 for r in rows)
        assert int(total['mixed'])==sum(0<r['early']<r['orders'] for r in rows)
        assert int(total['none_early'])==sum(r['early']==0 for r in rows)
    assert len(all_rows)==sum(int(t['families']) for t in summary)
    assert any(r['f']==3 and r['mcs']==[1,6] and r['reach']==0 for r in all_rows)
    print('All nonconstant monotone tables matched exactly once.')
    print('Families:',len(all_rows),'orders:',sum(r['orders'] for r in all_rows))
    print(json.dumps(other_cases(),sort_keys=True))

if __name__=='__main__':main()
