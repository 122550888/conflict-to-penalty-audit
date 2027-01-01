from itertools import combinations
from fractions import Fraction as Q
from collections import Counter
import csv
def solve(rows,rhs):
 a=[[Q(x) for x in r]+[Q(b)] for r,b in zip(rows,rhs)]
 for j in range(len(rows)):
  k=next((k for k in range(j,len(a)) if a[k][j]),None)
  if k is None:return None
  a[k],a[j]=a[j],a[k];a[j]=[x/a[j][j] for x in a[j]]
  for i in range(len(a)):
   if i!=j and a[i][j]:a[i]=[x-a[i][j]*y for x,y in zip(a[i],a[j])]
 return [r[-1] for r in a]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cover(M,n):
 # minimum total weight subject to Mx>=1 and x>=0
 allrows=M+[[int(i==j) for j in range(n)] for i in range(n)]
 rhs=[1]*len(M)+[0]*n
 for I in combinations(range(len(allrows)),n):
  x=solve([allrows[i] for i in I],[rhs[i] for i in I])
  if x and min(x)>=0 and all(dot(m,x)>=1 for m in M):yield sum(x)
def certificate(T,h,n):
 # Every vertex has support <= n+1; pin k-1 column constraints in addition to normalization.
 for k in range(1,min(n+1,len(T))+1):
  for B in combinations(T,k):
   for I in combinations(range(n),k-1):
    p=solve([[1]*k]+[[r[i] for r in B] for i in I],[1]+[h]*(k-1))
    if p and min(p)>=0 and all(dot(p,col)<=h for col in zip(*B)):return True
 return False
def families(P,a=()):
 for i,x in enumerate(P):
  yield a+(x,)
  yield from families([v for v in P[i+1:] if x&v not in (x,v)],a+(x,))
with open('exact.csv','w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['n','conflict bit masks','h','minimax','certificate'])
 for n in range(1,5):
  P=list(range(1,2**n));c=Counter()
  for H in families(P):
   D=[d for d in P if all(d&e for e in H) and all(any(not ((d^b)&e) for e in H) for b in (1<<i for i in range(n)) if d&b)]
   M=[[int(d>>i&1) for i in range(n)] for d in D]
   q=[sum(Q(e>>j&1,e.bit_count()) for e in H)/len(H) for j in range(n)]
   h=min(dot(q,m) for m in M);T=[m for m in M if dot(q,m)==h]
   v=1/min(cover(M,n));ok=certificate(T,h,n)
   assert ok==(v==h) and v>=h
   w.writerow([n,H,h,v,ok]); c[ok]+=1
  assert (sum(c.values()),c[True],c[False])==[(1,1,0),(4,4,0),(18,15,3),(166,78,88)][n-1]
  print(n,sum(c.values()),c[True],c[False])
