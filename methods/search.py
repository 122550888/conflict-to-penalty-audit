import sys,json,random,gzip,math,itertools as it
from mechanism import parse_cached
from functools import lru_cache
@lru_cache(None)
def points(a,b,s,r):
 return frozenset((x,y) for x in range(21) for y in range(21) if {'<=':a*x+b*y<=r,'>=':a*x+b*y>=r,'==':a*x+b*y==r}[s])

I=range(3)
sets=[s for k in (1,2,3) for s in it.combinations(I,k)]
def play(t,rep,cont,L,demand,start,hints):
 pool=[];log=[];epoch=-1;first=best=None
 def node(rows,path,idx):
    ps=[points(*row[:2],'<=',row[2]) for row in rows]
    core=next((s for s in sets if not demand.intersection(*(ps[i] for i in s))),())
    err=sum(len(h^p) for h,p in zip(hints,ps) if h is not None)
    u=dict(rows=rows,path=path,id=idx,core=core,err=err,N=0,Z=0,kids=[],moves=[])
    if len(path)==3 or (not core and not cont):return u
    rng=random.Random(str((t,rep,epoch,path)))
    moves=[]
    for i in I:
        if i in [j for j,_ in path]:continue
        a,b,r=rows[i];ds=[3,-3,6]
        if hints[i] is not None:ds.sort(key=lambda d:len(hints[i]^points(a,b,'<=',r+d)))
        elif i not in core:rng.shuffle(ds)
        for rank,d in enumerate(ds):moves.append((rank,i not in core,rng.random(),i,d))
    u['moves']=[m[-2:] for m in sorted(moves)[:3]]
    return u
 def free(u):return bool(u['moves']) or any(map(free,u['kids']))
 for step in range(12):
    if not step or not free(root):
        epoch+=1;root=node(start,[],-1);assert root['core']
    chain=[root];u=root
    while not u['moves']:
        u=max(filter(free,u['kids']),key=lambda c:c['Z']/c['N']+math.sqrt(u['N'])/(3*(1+c['N'])))
        chain.append(u)
    i,d=u['moves'].pop(0);rows=[r[:] for r in u['rows']];rows[i][2]+=d
    v=node(rows,u['path']+[(i,d)],step);u['kids'].append(v);chain.append(v)
    hit=not v['core']
    eligible=[c for c in chain[1:] if c['path'][-1][0] in v['core']]
    for c in chain:
        c['N']+=1;c['Z']+=int(hit)
    if L:
        for c in eligible:c['Z']-=1/len(eligible)
    if hit:
        if first is None:first=step
        if best is None or v['err']<log[best][5]:best=step
    log.append([epoch,u['id'],i,d,v['core'],v['err'],first,best])
 return log
with gzip.GzipFile('runs.gz','wb',mtime=0) as f:
 for t,(m,start,texts) in enumerate(json.load(open('tasks.json'))):
    p=[parse_cached(s)['psets'] for s in texts]
    hints=[q[0] if len(q)==1 else None for q in p]
    for rep,cont,L in it.product(range(3),range(2),range(2)):
        log=play(t,rep,cont,L,points(1,1,'>=',m),start,hints)
        f.write((json.dumps([t,rep,cont,L,list(map(len,p)),log])+chr(10)).encode())
