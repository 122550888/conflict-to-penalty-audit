"""Check locally generated diagnoses and baseline traces before extending selection."""
from run_study import *
from exact_evaluator import parse,verify_tree,tree_search,Budget
from certified_backend import subset
from collections import Counter
def prepare():
    records=read_baseline()
    f,d=reconstruct(records)
    assert len(d)==96
    return f,d,{(r["fixture_id"],r["stream"],r["order"],r["mode"]):r for r in records}
if __name__=='__main__':
    f,d,old=prepare()
    count=Counter()
    for (fid,s,o,m),r in old.items():
        z=Engine(task_for(f[fid]),m,budget=12,backend=backend_for(d,fid,o)).run(FixedStream(f[fid],s))
        compare_replay(z,r,r['id'])
        count['matched_'+m]+=1
    print(count,flush=True)
    summary=[]
    for fid,fx in f.items():
        for a,b in itertools.product(['initial','reference'],repeat=2):
            model=copy.deepcopy(fx['initial'])
            for k,v in [('capX',a),('capY',b)]:model['blocks'][k]=fx[v]['blocks'][k]
            h=stable_hash(model)
            p=parse(model)
            names=list(dict.fromkeys(x['name'] for x in p['rows']))
            assert len(names)==5
            proofs={}
            for bits in itertools.product([0,1],repeat=5):
                keep=frozenset(x for x,y in zip(names,bits) if y)
                q=subset(p,keep)
                proof=tree_search(q,Budget(30,256,5000))
                assert proof['status'] in ('closed','witness') and verify_tree(q,proof)
                proofs[keep]=proof['status'];count['fresh_subsets']+=1
            test=assess(model,fx['reference'])
            assert verify_assessment(model,fx['reference'],test) and test['status'] in ('accepted','rejected')
            count['model_'+test['status']]+=1
            for order in ('forward','reverse'):
                diag=d[fid,order,h]
                assert verify_tree(p,diag['feasibility_proof'])
                kept=frozenset(names)
                assert (proofs[kept]=='closed')==(diag['status']=='infeasible')
                if diag['status']=='infeasible':
                    assert verify_conflict(model,diag)
                    count['verified_IIS']+=1
                    for k in (names if order=='forward' else names[::-1]):
                        if proofs[kept-{k}]=='closed':kept-= {k}
                    if kept!={v['name'] for v in diag['iis']}:count['order_discrepancy']+=1
                else:count['feasible']+=1
                summary.append(dict(fid=fid,x=a,y=b,order=order,model_hash=h,status=diag['status'],rows=names,selected_IIS=[v['name'] for v in diag['iis']],regenerated_IIS=sorted(kept) if diag['status']=='infeasible' else [],assessment=test['status']))
    print(count)
    dump(HERE/'out/precheck.json',dict(counts=count,states=summary))
