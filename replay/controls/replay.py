"""Offline study. No API, keys or network. See README.md for the experiment design."""
from precheck import prepare
from run_study import Engine, FixedStream, STREAMS, task_for, backend_for, compare_replay, HERE, load, stable_hash
import math,json,hashlib,csv,itertools,gzip
from collections import Counter
from statistics import mean
OUT=HERE/'out'
ARMS=['OFF','DFS','Mean-LW','Mean-Blind','Bias-LW','Bias-Blind']
class Trial(Engine):
    def __init__(self,fx,cache,key,arm,seed,k,beta):
        self.key=key;self.arm=arm;self.seed=seed;self.k=k;self.beta=beta
        super().__init__(task_for(fx),'C' if arm.endswith(('-LW','-Blind')) else 'B',
                         budget=12,backend=backend_for(cache,key[0],key[2]))
    def _score(self,p,c,without_penalty=False):
        reward=c.rewards/c.visits
        fee=0 if without_penalty else (self.beta*c.penalties if self.arm.startswith('Bias') else c.penalties/c.visits)
        return reward-fee+self.k*math.sqrt(max(p.visits,1))/(self.width*(1+c.visits))
    def select(self):
        if self.arm=='DFS':
            def descend(p):
                if p.blocked or p.terminal or p.depth>=self.depth_limit:return None
                for cid in p.children:
                    child=descend(self.nodes[cid])
                    if child is not None:return child
                return p if len(p.children)<self.width else None
            return descend(self.nodes[0]),[]
        p,s=super().select()
        for dec in s:
            parent=self.nodes[dec['parent']]
            dec['parent_N']=parent.visits
            candidates=dec['candidates']
            for c in candidates:
                c['bonus']=self.k*math.sqrt(max(parent.visits,1))/(self.width*(1+c['visits']))
            for typ in ('mean','bias'):
                def score(c):
                    fee=c['penalties']/c['visits'] if typ=='mean' else self.beta*c['penalties']
                    return c['rewards']/c['visits']-fee+c['bonus']
                dec[typ+'_choice']=max(candidates,key=score)['node_id']
        return p,s
    def update(self,c):
        cr=super().update(c)
        if self.arm.endswith('-Blind') or self.arm in ('Mean-Once','Bias-Once'):
            path=[x['node_id'] for x in cr['updates'] if x['node_id']!=0][::-1]
            if self.arm.endswith('-Blind'):
                q=len(cr['penalties'])
                def rank(nid):
                    # Pseudorandom priority independent of writer labels. Same draw in paired arms.
                    return hashlib.sha256(json.dumps([self.seed,*self.key,path,nid],separators=(',',':')).encode()).digest()
                chosen=sorted(path,key=rank)[:q]
                fees={n:1/q for n in chosen}
                assert abs(sum(fees.values())-cr['penalty_total'])<1e-10 and len(fees)==q and 0 not in fees
            else:
                # A strictly diagnostic arm. Charge new infeasible nodes once, irrespective of pool.
                fees={c.id:1.} if c.diagnosis['status']=='infeasible' else {}
            for u in cr['updates']:
                n=self.nodes[u['node_id']];amt=fees.get(n.id,0.)
                delta=amt-u['penalty'];n.penalties+=delta;n.value-=delta
                u['penalty']=amt;u['after'].update(W=n.value,Q=n.q)
            cr.update(penalties=fees,penalty_total=sum(fees.values()))
        return cr

def run(key,arm,seed=0,k=1,beta=1,group='main'):
    fid,s,o=key
    trial=Trial(f[fid],d,key,arm,seed,k,beta)
    z=trial.run(FixedStream(f[fid],s))
    if group=='main' and arm in ('OFF','Mean-LW'):
        orig=old[(*key,'B' if arm=='OFF' else 'C')]
        # Additional diagnostic fields are outside the frozen snapshot schema.
        import copy
        clean=copy.deepcopy(z)
        for e in clean['events']:
            for b in e['selection_snapshots']:
                for n in ['parent_N','mean_choice','bias_choice']:del b[n]
                for c in b['candidates']:del c['bonus']
        compare_replay(clean,orig,str(key))
    assert z['attempts']==12 and len(z['events'])==12
    first=z['selected_output']['attempt'] if z['selected_output'] else None
    t3=None;parents=[];depth=[];roots=[];status=[];events=[];ctr=Counter()
    for e in z['events']:
        assert e['status'] in ('infeasible','feasible') and e['usage']==dict(prompt_tokens=0,completion_tokens=0)
        u=trial.nodes[e['child_node']];cl=assessments[fid,e['candidate_hash']]
        assert (cl=='accepted')==(e['status']=='feasible')
        status.append(cl)
        cr=e['credit']; fees=cr['penalties']; q=len(fees)
        assert e['status']=='feasible' or cr['conflict_certified']
        if q:
            ctr['mass']+=sum(fees.values());ctr['targets']+=q;ctr['overlap']+=len(set(fees)&set(cr['all_producers']))
            ctr['choices']+=int(q<u.depth)
            ctr['repeat_events']+=int(any(trial.nodes[n].id!=u.id and any(n in prev['credit']['penalties'] for prev in z['events'][:e['attempt']-1]) for n in fees))
        parents.append(e['selected_node']);depth.append(u.depth)
        v=u
        while v.parent!=0:v=trial.nodes[v.parent]
        roots.append(v.id)
        if u.depth==3 and t3 is None:t3=e['attempt']
        if e['phase']=='pre_return':
            for b in e['selection_snapshots']:
                if len(b['candidates'])>=2:
                    ctr['decisions']+=1;ctr['flips']+=int(b['mean_choice']!=b['bias_choice'])
        if group=='main':
            events.append(dict(t=e['attempt'],parent=u.parent,depth=u.depth,root_branch=v.id,action=e['action'],state=e['candidate_hash'],status=e['status'],reference=cl,iis=e['diagnosis']['iis'],writers=cr['all_producers'],fees=fees,decisions=e['selection_snapshots'],updates=cr['updates']))
    assert first==next((i for i,t in enumerate(status,1) if t=='accepted'),None)
    h=first or 12
    r=dict(template=f[fid]['topology'],fixture=fid,stream=s,order=o,arm=arm,seed=seed,k=k,beta=beta,group=group,
           O=int(bool(first)),D=int('accepted' in status),R=int(bool(first) and status[h-1]=='accepted'),first=first,t3=t3,
           pre_depth=max(depth[:h]),depth_at_4=depth[3],max_at_4=max(depth[:4]),max_depth=max(depth),
           streak=max(len(list(g)) for _,g in itertools.groupby(roots[:h])),
           **{a:ctr[a] for a in ['mass','targets','overlap','choices','repeat_events','decisions','flips']},
           parents=' '.join(map(str,parents)),depths=' '.join(map(str,depth)),branches=' '.join(map(str,roots)))
    if group=='main':trace.write(json.dumps(dict(run=r,events=events),separators=(',',':'))+'\n')
    return r

def grid():
    for key in sorted({t[:3] for t in old}):
        main={a:run(key,a) for a in ARMS}
        yield from main.values()
        for a in ('Mean-Once','Bias-Once'):
            z=run(key,a,group='once');yield z
            if a=='Bias-Once':
                h=main['OFF']['first'] or 12
                assert z['parents'].split()[:h]==main['OFF']['parents'].split()[:h]
        for k in (.25,4):
            for a in ARMS:
                if a=='DFS':continue
                z=run(key,a,k=k,group='k');yield z
                if a=='OFF':
                    h=main['OFF']['first'] or 12
                    assert z['parents'].split()[:h]==main['OFF']['parents'].split()[:h]
        for b in (.25,4):
            for a in ARMS[-2:]:yield run(key,a,beta=b,group='beta')
        for seed in range(1,20):
            for a in ('Mean-Blind','Bias-Blind'):yield run(key,a,seed=seed,group='seed')
if __name__=='__main__':
    f,d,old=prepare()
    verified=load(OUT/'precheck.json')
    assert not verified['counts'].get('order_discrepancy')
    assessments={(s['fid'],s['model_hash']):s['assessment'] for s in verified['states']}
    with gzip.open(OUT/'primary.jsonl.gz','wt') as trace,open(OUT/'runs.csv','w',newline='') as fp:
        for i,r in enumerate(grid()):
            if i==0:
                writer=csv.DictWriter(fp,fieldnames=list(r));writer.writeheader()
            writer.writerow(r)
            if i%300==0:print(i,flush=True);fp.flush()
    print('Finished',i+1)
