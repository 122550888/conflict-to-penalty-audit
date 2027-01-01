"""Small finite cross-check of the equilibrium certificate, independent of labels."""
from itertools import combinations
from fractions import Fraction as F
from scipy.optimize import linprog
import numpy as np
def subs(s):
 for r in range(1,len(s)+1):
  for g in combinations(s,r):yield frozenset(g)
for n,expected in [(1,(1,0)),(2,(4,0)),(3,(18,3))]:
 S=list(subs(range(n))); count=exceptions=0
 for edges in subs(S):
  if any(a<b for a in edges for b in edges):continue
  count+=1
  hits=[s for s in S if all(s&e for e in edges)]
  D=[s for s in hits if not any(t<s for t in hits)]
  q=[sum(F(int(i in e),len(e)) for e in edges)/len(edges) for i in range(n)]
  H=[sum(q[i] for i in s) for s in D]
  h=min(H)
  M=np.array([[int(i in s) for i in range(n)] for s in D])
  T=M[[x==h for x in H]]
  a=linprog([0]*n+[-1],np.c_[-M,np.ones(len(M))],[0]*len(M),[[1]*n+[0]],[1])
  cert=linprog([0]*len(T),T.T,[float(h)]*n,[[1]*len(T)],[1])
  assert a.success and cert.status in (0,2)
  assert cert.success==(abs(-a.fun-float(h))<1e-8)
  if not cert.success:
   exceptions+=1
   assert sorted(map(len,edges))==[1,2] and h==F(3,4) and abs(a.fun+1)<1e-8
 assert (count,exceptions)==expected
 print('writers',n,'families',count,'optimal',count-exceptions,'strict gap',exceptions)
