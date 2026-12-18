"""Verify the mathematical example only. No solver or service data are used."""
from math import sqrt
from itertools import product
from fractions import Fraction as F

def first_three(w, rule, k=1.0, tie=0):
    # Every proposal creates an open infeasible node. Stop at depth 3.
    paths = {(): []}
    visits = {(): 0}
    loss = {(): 0}
    trace = []
    while True:
        p = ()
        while len(paths[p]) == w:
            def score(v):
                penalty = loss[v] if rule == 'bias' else loss[v]/visits[v]
                return k*sqrt(max(visits[p],1))/(w*(1+visits[v])) - penalty
            options=paths[p]
            best=max(score(v) for v in options)
            p=[v for v in options if score(v)==best][tie]
        v=p+(len(paths[p]),)
        paths[p].append(v)
        paths[v]=[]
        visits[v]=0
        loss[v]=int(rule!='off')
        for h in range(len(v)+1):
            visits[v[:h]]+=1
        trace.append(v)
        if len(v)==3:
            return trace
        assert len(trace)<=w*w+w

def main():
    ncheck=0
    for w,tie in product(range(2,33), [0,-1]):
        off=first_three(w,'off',1,tie)
        mean=first_three(w,'mean',1,tie)
        assert len(off)==w+w*w+1
        assert len(mean)==2*w+1
        for k in [0.25,1,4]:
            assert first_three(w,'off',k,tie)==off
            assert first_three(w,'bias',k,tie)==off
        ncheck+=1
    print('Width / tie cases passed:',ncheck)
    for r in ['off','mean','bias']:
        seq=first_three(3,r)
        print(r,len(seq),seq)
    cases=0
    # Exact rational score comparison, including boundary ties.
    for n,m,a,l1,l2 in product(range(2,11),range(1,10),[F(1,3),F(1),F(3,2)],range(6),range(6)):
        if m>=n:continue
        gap=-F(l1,n)+a/(n+1)+F(l2,m)-a/(m+1)
        assert gap == F(l2,m)-F(l1,n)-a*(F(1,m+1)-F(1,n+1))
        t=a*n*m/((n+1)*(m+1))
        assert -t/n+a/(n+1)==-t/m+a/(m+1)
        if l1==l2: assert (gap>0)==(l1>t)
        cases+=1
    print('Exact sibling comparisons passed:',cases)
if __name__=='__main__':
    main()
