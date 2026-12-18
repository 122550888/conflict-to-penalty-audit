"""Second implementation of selection & updates from model status and conflict block sets.
No imports from the replay engine. Reads retained summary files to check each trace."""
import hashlib,json,csv,gzip,collections
from pathlib import Path
p=Path(__file__).parent/'out'
states={(s['fid'],s['order'],s['x'],s['y']):s for s in json.load(open(p/'precheck.json'))['states']}
runs=list(csv.DictReader(open(p/'runs.csv')))
assert len(runs)==2880
logs=iter(json.loads(line) for line in gzip.open(p/'primary.jsonl.gz','rt'))
def test(r):
    fid,o,stream,arm=r['fixture'],r['order'],r['stream'],r['arm']
    k,beta=float(r['k']),float(r['beta'])
    trace=next(logs)['events'] if r['group']=='main' else None
    paths=[[]];models=[['initial','initial']];writers=[[None,None]];term=[False]
    P=[0.];R=[0.];N=[0];kids=[[]];parents=[];times=[];depth=[]
    for t in range(1,13):
        choices=[i for i in range(t) if not term[i] and len(paths[i])<8 and len(kids[i])<3]
        if arm=='DFS':
            parent=max(choices,key=lambda j:len(paths[j]))
        else:
            parent=0
            while parent not in choices:
                active=[c for c in kids[parent] if any(c in paths[i] for i in choices)]
                def score(c):
                    penalty=P[c]*beta if arm.startswith('Bias') else P[c]/N[c]
                    return R[c]/N[c]-penalty+k*N[parent]**.5/(3*(1+N[c]))
                parent=max(active,key=score)
        parents.append(parent);kids[parent].append(t);kids.append([])
        path=paths[parent]+[t];paths.append(path);depth.append(len(path))
        model=models[parent][:];idx=(t-1)%4
        model[idx%2]='reference' if idx>=2 or (idx==0 and stream=='correct_first') else 'initial'
        models.append(model)
        who=writers[parent][:];who[idx%2]=t;writers.append(who)
        s=states[fid,o,*model];feas=s['status']=='feasible'
        term.append(feas)
        if feas:times.append(t)
        targets=[w for w,name in zip(who,('capX','capY')) if w and name in s['selected_IIS']]
        if arm in ['OFF','DFS']:targets=[]
        if arm.endswith('Once'):targets=[] if feas else [t]
        if arm.endswith('Blind'):
            def key(j):
                payload=[int(r['seed']),fid,stream,o,path,j]
                return hashlib.sha256(json.dumps(payload,separators=(',',':')).encode()).hexdigest()
            targets=sorted(path,key=key)[:len(targets)]
        P.append(0.);R.append(0.);N.append(0)
        for j in [0]+path:
            N[j]+=1;R[j]+=int(feas)
            if j in targets:P[j]+=1/len(targets)
        if trace:
            e=trace[t-1]
            assert e['state']==s['model_hash'] and e['reference']==s['assessment']
            assert e['fees']=={str(j):1/len(targets) for j in targets}
            for u in e['updates']:
                j=u['node_id']
                assert (N[j],R[j]-P[j])==(u['after']['N'],u['after']['W'])
    assert list(map(int,r['parents'].split()))==parents
    assert list(map(int,r['depths'].split()))==depth
    assert str(times[0] if times else '')==r['first'] and int(r['R'])==int(bool(times))
    assert sum(P)==float(r['mass'])
for r in runs:test(r)
assert next(logs,None)==None
print('Search sequence, depth, first feasibility, acceptance and mass agreed:',len(runs))
print('Primary state hashes, assignments and backup values agreed:',12*288)
print('Counts:',dict(collections.Counter(r['group'] for r in runs)))
