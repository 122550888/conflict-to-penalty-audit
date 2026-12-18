"""Exact feasibility and certified row deletion; fixed variable domains stay active."""
import copy,time
from exact_evaluator import parse,Budget,tree_search,verify_tree,stable_hash
VERSION='exact_feasibility_row_deletion_v1.0'

def validate(model):parse(model)

def subset(p,names):
    q=copy.deepcopy(p);q['rows']=[r for r in p['rows'] if r['name'] in names];return q

def verify_conflict(model,result):
    try:
        if result['status']!='infeasible' or result['source_hash']!=stable_hash(model):return False
        p=parse(model);members=result['iis'];names=[m['name'] for m in members]
        actual={r['name']:r['block'] for r in p['rows']}
        if len(names)!=len(set(names)) or any(actual.get(m['name'])!=m['block'] for m in members):return False
        q=subset(p,set(names));proof=result['conflict_proof']
        if proof['status']!='closed' or not verify_tree(q,proof):return False
        removals=result['removal_witnesses']
        return (set(removals)==set(names) and all(removals[n]['status']=='witness' and
                verify_tree(subset(q,set(names)-{n}),removals[n]) for n in names))
    except (ValueError,KeyError,TypeError):return False

class RealDiagnosis:
    def __init__(self,seconds=30,max_nodes=256,max_pivots=5000):
        self.seconds=seconds;self.max_nodes=max_nodes;self.max_pivots=max_pivots
        self.counters={'solver_calls':0,'solver_seconds':0.,'iis_calls':0,'LP_nodes':0,'pivots':0,'unknowns':0}
    def __call__(self,model):
        p=parse(model);budget=Budget(self.seconds,self.max_nodes,self.max_pivots);calls=0
        def solve(q):
            nonlocal calls
            calls+=1;t=tree_search(q,budget)
            if t['status']!='unknown' and not verify_tree(q,t):return {'status':'unknown','reason':'certificate_verification_failed'}
            return t
        t=solve(p);r={'status':{'witness':'feasible','closed':'infeasible','unknown':'unknown'}[t['status']],
            'version':VERSION,'source_hash':stable_hash(model),'feasibility_proof':t,
            'objective_role':'zero_objective_feasibility; stored business objective immutable, not optimized',
            'iis':[],'row_minimal_verified':False,'conflict_infeasible_certified':False}
        if r['status']=='infeasible':
            self.counters['iis_calls']+=1
            members=list(dict.fromkeys(row['name'] for row in p['rows']));proof=t;removals={};complete=True
            # Original equality row is one removable member; both oriented inequalities travel together.
            for n in members[:]:
                trial=[x for x in members if x!=n];test=solve(subset(p,set(trial)))
                if test['status']=='closed':members=trial;proof=test
                elif test['status']=='unknown':complete=False
            if complete:
                for n in members:
                    test=solve(subset(p,set(members)-{n}))
                    if test['status']!='witness':complete=False;break
                    removals[n]=test
            blocks={row['name']:row['block'] for row in p['rows']}
            r.update(iis=[{'name':n,'block':blocks[n]} for n in members],conflict_proof=proof,removal_witnesses=removals)
            certified=complete and verify_conflict(model,r)
            r.update(row_minimal_verified=certified,conflict_infeasible_certified=certified)
            if not certified:r['diagnostic_incomplete']=True
        elapsed=time.perf_counter()-budget.started
        self.counters['solver_calls']+=calls;self.counters['solver_seconds']+=elapsed
        self.counters['LP_nodes']+=budget.nodes;self.counters['pivots']+=budget.pivots
        self.counters['unknowns']+=r['status']=='unknown'
        r.update(seconds=elapsed,solver_calls=calls,LP_nodes=budget.nodes,pivots=budget.pivots)
        return r
