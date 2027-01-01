import json,gzip,pandas as pd,numpy as np,itertools as it
tasks=json.load(open('tasks.json'));targets=json.load(open('targets.json'))
out=[]
for t,rep,c,l,h,log in map(json.loads,gzip.open('runs.gz')):
 m,start,_=tasks[t]
 def feasible(rows):
    return {(x,y) for x in range(21) for y in range(21) if x+y>=m and all(a*x+b*y<=r for a,b,r in rows)}
 target=feasible(targets[t]);assert target
 states=[];exact=[]
 for k,(epoch,parent,i,d,core,err,f,b) in enumerate(log):
    rows=[r[:] for r in (start if parent<0 else states[parent])]
    rows[i][2]+=d;states.append(rows);s=feasible(rows);assert bool(s)==(not core)
    exact.append(s==target)
    if k in (5,11):
        out.append([t,rep,c,l,k+1,h.count(1),epoch,int(any(exact)),int(f is not None and exact[f]),int(b is not None and exact[b])])
a=pd.DataFrame(out,columns='task rep cont L budget parsed restart found first best'.split())
a.to_csv('paired.csv',index=False)
print(a.groupby(['budget','L','cont'])[['restart','found','first','best']].sum(),a.drop_duplicates('task').parsed.value_counts())
for B,L in it.product([6,12],[1,0]):
 x,y=[a.query('budget==@B and L==@L and cont==@i').set_index(['task','rep']) for i in [0,1]]
 assert x['first'].equals(y['first'])
 for k,d in [('total',y.best-x['first']),('closure',y.best-x.best),('discovery',y.found-x.found),('penalty',y.best-a.query('budget==@B and L==0 and cont==1').set_index(['task','rep']).best)]:
    z=d.groupby(level=0).mean().to_numpy()
    ci=np.quantile(np.random.default_rng(3309).choice(z,(10000,len(z))).mean(1),[.025,.975])
    print(B,L,k,(d>0).sum(),(d<0).sum(),d.mean(),ci)
