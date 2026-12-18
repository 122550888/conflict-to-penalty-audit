"""Exact-decimal, bounded LP/MILP assessment with independently checked certificates.

All decisions concern the rational values represented by JSON numbers, not business
semantics or a tolerance neighbourhood. Resource exhaustion is UNKNOWN.
"""
from decimal import Decimal
from fractions import Fraction as F
import hashlib
import json
import math
import time

VERSION = 'exact_decimal_certified_v1.0'
POLICY = dict(version=VERSION,number_semantics='exact_JSON_decimal_rational',
              row_threshold='0',integer_threshold='0',positive_scaling='exact',
              max_seconds=30,max_nodes=256,max_pivots=5000,max_bits=32768)

class Limit(Exception): pass
class SchemaError(ValueError): pass

def number(x):
    if isinstance(x,bool) or not isinstance(x,(int,float,Decimal,F)):
        raise SchemaError('numeric fields must contain finite JSON numbers')
    if isinstance(x,float) and not math.isfinite(x): raise SchemaError('nonfinite')
    if isinstance(x,Decimal) and not x.is_finite(): raise SchemaError('nonfinite')
    q=x if isinstance(x,F) else F(str(x))
    if max(q.numerator.bit_length(),q.denominator.bit_length())>32768:
        raise SchemaError('numeric representation too large')
    return q

def json_loads(s):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d: raise SchemaError('duplicate JSON key: '+k)
            d[k]=v
        return d
    return json.loads(s,parse_float=Decimal,parse_constant=lambda s: (_ for _ in ()).throw(SchemaError(s)),object_pairs_hook=pairs)

def serial(x):
    if isinstance(x,(F,Decimal)): return str(x)
    raise TypeError(type(x).__name__)

def json_dumps(value):
    """JSON with Decimal emitted as a number, without conversion through float."""
    if isinstance(value,Decimal):
        number(value);return str(value)
    if isinstance(value,dict):
        if not all(isinstance(k,str) for k in value):raise TypeError('JSON object keys must be strings')
        return '{'+','.join(json.dumps(k,ensure_ascii=False)+':'+json_dumps(v) for k,v in sorted(value.items()))+'}'
    if isinstance(value,(list,tuple)):return '['+','.join(json_dumps(v) for v in value)+']'
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))

def stable_hash(x):
    def canonical(v):
        if isinstance(v,dict): return {k:canonical(x) for k,x in sorted(v.items())}
        if isinstance(v,(list,tuple)): return [canonical(x) for x in v]
        if isinstance(v,(int,float,Decimal,F)) and not isinstance(v,bool):
            q=number(v);return {'$rational':[q.numerator,q.denominator]}
        return v
    return hashlib.sha256(json.dumps(canonical(x),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def parse(model):
    if not isinstance(model,dict) or set(model)!= {'variables','objective','sense','blocks'}:
        raise SchemaError('model keys')
    vs=model['variables'];bs=model['blocks'];obj=model['objective']
    if not isinstance(vs,list) or not vs or not isinstance(bs,dict) or not bs:
        raise SchemaError('variables/blocks')
    names=[];lo=[];hi=[];ints=[]
    for v in vs:
        if not isinstance(v,dict) or set(v)!= {'name','lb','ub','type'}: raise SchemaError('variable keys')
        if not isinstance(v['name'],str) or not v['name'] or v['name'] in names: raise SchemaError('variable name')
        if v['type'] not in ('C','I','B'): raise SchemaError('variable type')
        l,u=number(v['lb']),number(v['ub'])
        if l>u or (v['type']=='B' and (l<0 or u>1)): raise SchemaError('bounds')
        names.append(v['name']);lo.append(l);hi.append(u)
        if v['type']!='C': ints.append(len(names)-1)
    if model['sense'] not in ('min','max') or not isinstance(obj,dict) or not set(obj)<=set(names): raise SchemaError('objective')
    objective={k:number(v) for k,v in obj.items()}
    rows=[];row_names=set();n=len(names);pos={k:i for i,k in enumerate(names)}
    # Certificates must survive deterministic JSON serialization and key reordering.
    if not all(isinstance(b,str) for b in bs):raise SchemaError('block id')
    for b in sorted(bs):
        rr=bs[b]
        if not isinstance(b,str) or not b or not isinstance(rr,list) or not rr: raise SchemaError('block')
        for r in rr:
            if not isinstance(r,dict) or set(r)!= {'name','coeff','sense','rhs'}: raise SchemaError('row keys')
            name=r['name'];co=r['coeff']
            if not isinstance(name,str) or not name or name in row_names: raise SchemaError('row name')
            if not isinstance(co,dict) or not co or not set(co)<=set(names): raise SchemaError('coefficients')
            if r['sense'] not in ('<=','>=','=='): raise SchemaError('relation')
            row_names.add(name);a=[F(0)]*n
            for k,v in co.items():a[pos[k]]=number(v)
            rhs=number(r['rhs'])
            for sign in ([1,-1] if r['sense']=='==' else [1] if r['sense']=='<=' else [-1]):
                rows.append(dict(a=[sign*v for v in a],b=sign*rhs,block=b,name=name,sign=sign))
    contract=[[(v['name'],v['type'],lo[i],hi[i]) for i,v in enumerate(vs)],objective,model['sense'],sorted(bs)]
    return dict(names=names,lo=lo,hi=hi,ints=ints,rows=rows,contract=contract)

def dot(a,b):return sum((x*y for x,y in zip(a,b)),F(0))
def pack(q):return str(q)
def qlist(xs):return [F(x) for x in xs]

def system(p,branches=()):
    A=[r['a'][:] for r in p['rows']];b=[r['b'] for r in p['rows']];n=len(p['lo'])
    for i,u in enumerate(p['hi']):
        a=[F(0)]*n;a[i]=F(1);A.append(a);b.append(u)
    for i,s,k in branches:
        a=[F(0)]*n;a[i]=F(s);A.append(a);b.append(F(k))
    return A,b

def primal(p,x,branches=(),integer=True):
    if len(x)!=len(p['lo']) or any(v<l or v>u for v,l,u in zip(x,p['lo'],p['hi'])):return False
    if integer and any(x[i].denominator!=1 for i in p['ints']):return False
    A,b=system(p,branches)
    return all(dot(a,x)<=rhs for a,rhs in zip(A,b))

def verify_dual(p,c,cert,branches=(),infeasible=False):
    """Small checker; does not invoke simplex, MILP, or floating point."""
    try:
        A,b=system(p,branches);y=qlist(cert['multipliers']);l=p['lo']
        if len(y)!=len(A) or any(v<0 for v in y):return False
        shifted=[rhs-dot(a,l) for a,rhs in zip(A,b)]
        lhs=[sum((y[i]*A[i][j] for i in range(len(A))),F(0)) for j in range(len(l))]
        value=dot(y,shifted)
        if infeasible:return all(v>=0 for v in lhs) and value<0
        bound=dot(c,l)+value
        return all(a>=v for a,v in zip(lhs,c)) and bound==F(cert['upper'])
    except (ValueError,KeyError,TypeError,ZeroDivisionError):return False

class Budget:
    def __init__(self,seconds=30,nodes=256,pivots=5000):
        self.started=time.perf_counter();self.deadline=self.started+seconds
        self.max_nodes=nodes;self.max_pivots=pivots;self.nodes=0;self.pivots=0
    def check(self):
        if time.perf_counter()>=self.deadline:raise Limit('time_limit')
        if self.pivots>self.max_pivots:raise Limit('pivot_limit')
    def node(self):
        self.check();self.nodes+=1
        if self.nodes>self.max_nodes:raise Limit('node_limit')

def lp(p,c,budget,branches=()):
    """Two-phase rational primal simplex, Bland entering/leaving order.

    Row operations retain multipliers; all final decisions are checked separately.
    """
    budget.node();A,b=system(p,branches);n=len(p['lo']);m=len(A)
    rhs=[v-dot(a,p['lo']) for a,v in zip(A,b)];sgn=[1 if q>=0 else -1 for q in rhs]
    negative=[i for i in range(m) if sgn[i]<0];art={i:n+m+j for j,i in enumerate(negative)}
    size=n+m+len(negative);T=[];E=[];basis=[]
    for i in range(m):
        row=[F(0)]*(size+1)
        for j in range(n):row[j]=sgn[i]*A[i][j]
        row[n+i]=F(sgn[i]);row[-1]=sgn[i]*rhs[i]
        if i in art:row[art[i]]=F(1)
        T.append(row);E.append([F(int(i==j)) for j in range(m)]);basis.append(art.get(i,n+i))
    def pivot(i,j):
        budget.pivots+=1;budget.check();v=F(T[i][j])
        T[i]=[x/v for x in T[i]];E[i]=[x/v for x in E[i]]
        for k in range(len(T)):
            if k==i or not T[k][j]:continue
            f=T[k][j];T[k]=[x-f*y for x,y in zip(T[k],T[i])];E[k]=[x-f*y for x,y in zip(E[k],E[i])]
            if k%8==0:budget.check()
        basis[i]=j
        if any(max(x.numerator.bit_length(),x.denominator.bit_length())>POLICY['max_bits'] for x in T[i]):raise Limit('rational_bit_limit')
    def optimize(cost,allowed):
        while True:
            budget.check();rc=cost[:]
            for i,k in enumerate(basis):
                if cost[k]:rc=[v-cost[k]*a for v,a in zip(rc,T[i][:-1])]
            j=next((j for j in allowed if rc[j]>0),None)
            if j is None:return
            eligible=[i for i in range(len(T)) if T[i][j]>0]
            if not eligible:raise Limit('unexpected_unbounded_relaxation')
            i=min(eligible,key=lambda i:(T[i][-1]/T[i][j],basis[i]));pivot(i,j)
    def certificate(cost):
        norm=[sum((cost[k]*E[i][j] for i,k in enumerate(basis)),F(0)) for j in range(m)]
        return dict(multipliers=[pack(sgn[j]*v) for j,v in enumerate(norm)])
    if negative:
        phase=[F(0)]*size
        for i,j in art.items():phase[j]=F(-1)
        optimize(phase,range(size))
        value=sum((phase[k]*T[i][-1] for i,k in enumerate(basis)),F(0))
        if value<0:
            cert=certificate(phase)
            if not verify_dual(p,c,cert,branches,True):raise Limit('invalid_farkas_certificate')
            return dict(status='infeasible',certificate=cert)
        for i in range(len(T)-1,-1,-1):
            if basis[i]>=n+m:
                j=next((j for j in range(n+m) if T[i][j]),None)
                if j is None:T.pop(i);E.pop(i);basis.pop(i)
                else:pivot(i,j)
    cost=list(c)+[F(0)]*(size-n);optimize(cost,range(n+m))
    y=[F(0)]*n
    for i,k in enumerate(basis):
        if k<n:y[k]=T[i][-1]
    x=[v+l for v,l in zip(y,p['lo'])];cert=certificate(cost);cert['upper']=pack(dot(c,x))
    if not primal(p,x,branches,False) or not verify_dual(p,c,cert,branches):raise Limit('invalid_primal_dual_certificate')
    return dict(status='optimal',x=x,upper=dot(c,x),certificate=cert)

def tree_search(p,budget,c=None,threshold=None,branches=()):
    """Exact integer disjunctions; LP bounds prove inclusion, witnesses disprove it."""
    c=[F(0)]*len(p['lo']) if c is None else c
    try:r=lp(p,c,budget,branches)
    except Limit as e:return dict(status='unknown',reason=str(e))
    if r['status']=='infeasible':return dict(status='closed',kind='infeasible',certificate=r['certificate'])
    if threshold is not None and r['upper']<=threshold:
        return dict(status='closed',kind='upper_bound',certificate=r['certificate'])
    x=r['x'];i=next((i for i in p['ints'] if x[i].denominator!=1),None)
    if i is None:
        assert primal(p,x,branches,True)
        return dict(status='witness',x=list(map(pack,x)),value=pack(dot(c,x)))
    k=x[i].numerator//x[i].denominator
    left=tree_search(p,budget,c,threshold,branches+((i,1,k),))
    if left['status']=='witness':return left
    right=tree_search(p,budget,c,threshold,branches+((i,-1,-k-1),))
    if right['status']=='witness':return right
    if left['status']=='closed' and right['status']=='closed':
        return dict(status='closed',kind='branch',variable=i,floor=k,left=left,right=right)
    return dict(status='unknown',reason=left.get('reason') or right.get('reason') or 'incomplete_branch')

def verify_tree(p,tree,c=None,threshold=None,branches=()):
    try:
        c=[F(0)]*len(p['lo']) if c is None else c
        if tree['status']=='witness':
            x=qlist(tree['x'])
            return primal(p,x,branches,True) and (threshold is None or dot(c,x)>threshold)
        if tree['status']!='closed':return False
        kind=tree['kind']
        if kind=='infeasible':return verify_dual(p,c,tree['certificate'],branches,True)
        if kind=='upper_bound':
            return threshold is not None and verify_dual(p,c,tree['certificate'],branches) and F(tree['certificate']['upper'])<=threshold
        if kind=='branch':
            i,k=tree['variable'],tree['floor']
            return (type(i) is int and i in p['ints'] and type(k) is int
                    and verify_tree(p,tree['left'],c,threshold,branches+((i,1,k),))
                    and verify_tree(p,tree['right'],c,threshold,branches+((i,-1,-k-1),)))
        return False
    except (ValueError,KeyError,TypeError,IndexError,ZeroDivisionError):return False

def feasibility(model,seconds=30,max_nodes=256,max_pivots=5000):
    p=parse(model);budget=Budget(seconds,max_nodes,max_pivots);proof=tree_search(p,budget)
    if proof['status']!='unknown' and not verify_tree(p,proof):proof=dict(status='unknown',reason='certificate_verification_failed')
    status={'witness':'feasible','closed':'infeasible','unknown':'unknown'}[proof['status']]
    return dict(status=status,proof=proof,seconds=time.perf_counter()-budget.started,nodes=budget.nodes,pivots=budget.pivots,version=VERSION)

def normalized_rows(p):
    """Exact positive scaling only; no coefficient dropping or rounding."""
    result=[]
    for r in p['rows']:
        values=r['a']+[r['b']];scale=max(map(abs,values),default=F(0)) or F(1)
        result.append(tuple(x/scale for x in values))
    return sorted(set(result))

def assess(candidate,reference,seconds=30,max_nodes=256,max_pivots=5000):
    budget=Budget(seconds,max_nodes,max_pivots);checks=[];witnesses={}
    def report(status,reason,**extra):
        return dict(status=status,reason=reason,version=VERSION,number_semantics=POLICY['number_semantics'],
                    seconds=time.perf_counter()-budget.started,nodes=budget.nodes,pivots=budget.pivots,
                    candidate_hash=stable_hash(candidate),reference_hash=stable_hash(reference),
                    feasibility=witnesses,checks=checks,**extra)
    try:r=parse(reference)
    except (SchemaError,TypeError,KeyError) as e:return dict(status='unknown',reason='invalid_reference_schema',detail=str(e),version=VERSION)
    try:c=parse(candidate)
    except (SchemaError,TypeError,KeyError) as e:return dict(status='rejected',reason='candidate_schema',detail=str(e),version=VERSION)
    if c['contract']!=r['contract']:return report('rejected','fixed_contract')
    for label,p in [('reference',r),('candidate',c)]:
        if label=='candidate' and normalized_rows(c)==normalized_rows(r):
            proof=witnesses['reference']
            if primal(c,qlist(proof['x'])):witnesses[label]=proof;continue
        proof=tree_search(p,budget)
        if proof['status']=='unknown':return report('unknown',label+'_feasibility_unresolved',detail=proof.get('reason'))
        if not verify_tree(p,proof):return report('unknown','certificate_verification_failed')
        witnesses[label]=proof
        if proof['status']=='closed':
            return report('unknown' if label=='reference' else 'rejected','invalid_reference_infeasible' if label=='reference' else 'candidate_infeasible')
    if normalized_rows(c)==normalized_rows(r):return report('accepted','exact_normalized_rows')
    unresolved=False
    for direction,source,target in [('candidate_implies_reference',c,r),('reference_implies_candidate',r,c)]:
        for row in target['rows']:
            proof=tree_search(source,budget,row['a'],row['b'])
            check=dict(direction=direction,block=row['block'],row=row['name'],sign=row['sign'],proof=proof);checks.append(check)
            if proof['status']=='unknown':unresolved=True;continue
            if not verify_tree(source,proof,row['a'],row['b']):return report('unknown','certificate_verification_failed')
            if proof['status']=='witness':return report('rejected','exact_counterexample')
    return report('unknown','inclusion_unresolved') if unresolved else report('accepted','proved_bidirectional_inclusion')

def verify_assessment(candidate,reference,result):
    """Recheck a saved ACCEPT/REJECT certificate without any optimizer."""
    try:
        r=parse(reference)
        try:c=parse(candidate)
        except (SchemaError,TypeError,KeyError):
            return result['status']=='rejected' and result['reason']=='candidate_schema'
        if result['status']=='rejected' and result['reason']=='fixed_contract':return c['contract']!=r['contract']
        if c['contract']!=r['contract']:return False
        if result['candidate_hash']!=stable_hash(candidate) or result['reference_hash']!=stable_hash(reference):return False
        fr=result['feasibility'];rp=fr['reference']
        if not verify_tree(r,rp):return False
        if result['reason']=='invalid_reference_infeasible':return rp['status']=='closed'
        if rp['status']!='witness':return False
        cp=fr['candidate']
        if not verify_tree(c,cp):return False
        if result['reason']=='candidate_infeasible':return result['status']=='rejected' and cp['status']=='closed'
        if cp['status']!='witness':return False
        if result['reason']=='exact_normalized_rows':return result['status']=='accepted' and normalized_rows(c)==normalized_rows(r)
        expected=[(d,row) for d,src,tgt in [('candidate_implies_reference',c,r),('reference_implies_candidate',r,c)] for row in tgt['rows']]
        if result['status']=='accepted' and len(result['checks'])!=len(expected):return False
        for i,check in enumerate(result['checks']):
            d,row=expected[i];source=c if d=='candidate_implies_reference' else r
            if (check['direction'],check['block'],check['row'],check['sign'])!=(d,row['block'],row['name'],row['sign']):return False
            proof=check['proof']
            if result['status']=='rejected' and result['reason']=='exact_counterexample':
                if proof['status']=='witness' and verify_tree(source,proof,row['a'],row['b']):return True
                continue
            if proof['status']!='closed' or not verify_tree(source,proof,row['a'],row['b']):return False
        return result['status']=='accepted' and result['reason']=='proved_bidirectional_inclusion'
    except (ValueError,KeyError,TypeError,IndexError,ZeroDivisionError):return False
