"""Enumerate monotone binary repair families and first feasible prefixes.
Run with Python 3.9+ and assertions enabled. No dependencies or network.
"""
import csv
import json
from itertools import permutations
from math import factorial
from pathlib import Path

if not __debug__:
    raise RuntimeError("Please enable assertions.")
OUT = Path(__file__).resolve().parent

def subset(a, b):
    return (a & b) == a

def antichains(todo, prefix=()):
    # An increasing list of masks, with all comparable future masks removed.
    for i, edge in enumerate(todo):
        chosen = prefix + (edge,)
        yield chosen
        rest = [e for e in todo[i+1:] if not subset(edge, e) and not subset(e, edge)]
        yield from antichains(rest, chosen)

def minimal(masks):
    return tuple(m for m in masks if not any(n!=m and subset(n,m) for n in masks))

def audit(f, edges, orders):
    # A mask represents a set of indices. x is the support of a binary assignment.
    full = (1<<f)-1
    masks = range(full+1)
    bits = [1<<i for i in range(f)]
    feasible_ref = [x for x in masks if all(x & e for e in edges)]
    assert full in feasible_ref and 0 not in feasible_ref
    # A restored cap x_i <= 1 frees its bit. Compute the entire feasible set
    # at each state and compare with the reference, without using the theorem.
    feasible = []
    for s in masks:
        points = [x for x in feasible_ref if subset(x, s)]
        assert (points==feasible_ref)==(s==full)
        feasible.append(bool(points))
    # Derive conflicts by retaining exactly t of the erroneous cap groups.
    conflicts = minimal([t for t in masks if not feasible[full ^ t]])
    assert conflicts == edges
    mcs = minimal([s for s in masks if feasible[s]])
    hits = minimal([s for s in masks if all(s & edge for edge in conflicts)])
    assert hits==mcs
    tau = min(bin(s).count('1') for s in mcs)
    common = full
    for m in mcs: common &= m
    assert common == sum(b for b in bits if not feasible[full ^ b])
    assert common == sum(b for b in bits if b in conflicts)
    first = [0]*(f+1)
    successes = [0]*f
    for order in orders:
        s = 0
        for depth, b in enumerate(order, 1):
            s |= b
            if feasible[s]:
                first[depth] += 1
                if depth==f:
                    successes[bits.index(b)] += 1
                break
        assert (s==full) == bool(order[-1] & common)
    n = factorial(f)
    core_count = bin(common).count('1')
    assert sum(first)==n and next(i for i,num in enumerate(first) if num)==tau
    assert first[f] == core_count*factorial(f-1)
    assert (first[f]<n)==(tau<f)
    assert (first[f]==0)==(common==0)
    return dict(f=f,conflicts=edges,mcs=mcs,tau=tau,common=common,
                first_by_depth=first[1:],successes_by_last=successes,
                orders=n,early=n-first[f],reach=first[f])

def examples():
    cases = {}
    for name, edges in [('sum_at_least_two',(3,5,6)),('a_required',(1,6))]:
        record = audit(3,edges,list(permutations((1,2,4))))
        rows = []
        for order in permutations('abc'):
            s=set()
            for i,letter in enumerate(order,1):
                s.add(letter)
                # Independently evaluate original inequalities at all binary points.
                points=[]
                for x in range(8):
                    a,b,c=[(x>>j)&1 for j in range(3)]
                    if any(bit and label not in s for label,bit in zip('abc',(a,b,c))):
                        continue
                    if (a+b+c>=2 if name=='sum_at_least_two' else a>=1 and b+c>=1):
                        points.append(x)
                if points: break
            assert (i==3)==(name=='a_required' and order[-1]=='a')
            rows.append(dict(order=''.join(order),first=i,points=points,accepted=(i==3)))
        assert sum(r['accepted'] for r in rows)==record['reach']
        cases[name]=dict(record=record,details=rows)
    return cases

def main():
    totals=[]
    with (OUT/'families.jsonl').open('w', encoding='utf-8',newline='\n') as records:
        for f in range(1,6):
            orders=list(permutations([1<<j for j in range(f)]))
            counts=dict(f=f,families=0,all_early=0,mixed=0,none_early=0,orders=0,early=0,reach=0)
            seen=set()
            for edges in antichains(list(range(1,1<<f))):
                assert edges not in seen
                seen.add(edges)
                row=audit(f,edges,orders)
                records.write(json.dumps(row,separators=(',',':'))+'\n')
                counts['families']+=1
                counts['all_early' if not row['reach'] else 'none_early' if not row['early'] else 'mixed']+=1
                for k in ('orders','early','reach'): counts[k]+=row[k]
            totals.append(counts)
    with (OUT/'summary.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=totals[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(totals)
    (OUT/'examples.json').write_text(json.dumps(examples(),indent=2)+'\n',encoding='utf-8')
    print((OUT/'summary.csv').read_text())
    print({k:sum(x[k] for x in totals) for k in totals[0] if k!='f'})

if __name__=='__main__':
    main()
