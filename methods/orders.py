"""Enumerate antichains, then test every order by scanning proper prefixes."""
from itertools import permutations
from math import factorial
def families(remaining,chosen=()):
 while remaining:
    x,*remaining=remaining
    yield chosen+(x,)
    yield from families([y for y in remaining if (x&y) not in (x,y)],chosen+(x,))
tot=[0]*6
for f in range(1,6):
 a=[0]*6
 orders=list(permutations([1<<j for j in range(f)]))
 for family in families(list(range(1,2**f))):
    mandatory=(1<<f)-1
    for m in family:mandatory&=m
    feasible=[any(m&k==m for m in family) for k in range(2**f)]
    count=0
    for order in orders:
        v=0
        for k in order:
            v|=k
            if feasible[v]:break
        full=v==(1<<f)-1
        assert full==bool(mandatory&order[-1])
        count+=full
    assert count==mandatory.bit_count()*factorial(f-1)
    a[0]+=1;a[1 if not count else 3 if count==len(orders) else 2]+=1
    a[4]+=len(orders);a[5]+=count
 print(f,a)
 tot=[x+y for x,y in zip(tot,a)]
assert tot==[7768,7015,748,5,913581,20531]
print('closure verified',tot)
