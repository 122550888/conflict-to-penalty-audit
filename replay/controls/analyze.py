from pathlib import Path
import csv,statistics as st,itertools,collections,json,gzip
p=Path(__file__).parent/'out'
def save(name,data):
    with open(p/(name+'.csv'),'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
def number(s):
    try:return int(s)
    except ValueError:
        try:return float(s)
        except ValueError:return s
runs=[{k:number(v) for k,v in r.items()} for r in csv.DictReader(open(p/'runs.csv'))]
assert len(runs)==2880 and all(a['O']==a['D']==a['R'] for a in runs)
def pick(rows,**kw):return [r for r in rows if all(r[k]==v for k,v in kw.items())]
def group(rows,*keys):
    g=collections.defaultdict(list)
    for r in rows:g[tuple(r[k] for k in keys)].append(r)
    return g
def total(rs,k):return sum(r[k] for r in rs)
main=pick(runs,group='main')
assert len(main)==288
def summary(rs):
    return dict(N=len(rs),O=total(rs,'O'),D=total(rs,'D'),R=total(rs,'R'),no_return=len(rs)-total(rs,'O'),
            T4=sum(r['first']==4 for r in rs),T7=sum(0<(r['first'] or 13)<=7 for r in rs),
            depth3_by_first_or_budget=sum((r['t3'] or 13)<=(r['first'] or 12) for r in rs),
            depth3_by_12=sum(bool(r['t3']) for r in rs),mass=total(rs,'mass'),eligible_draw_events=total(rs,'choices'),
            target_slots=total(rs,'targets'),writer_overlap=total(rs,'overlap'),repeated_charge_events=total(rs,'repeat_events'),
            decisions=total(rs,'decisions'),changed_choice=total(rs,'flips'))
summ=[]; timing=[]
for keys in [('arm',),('arm','template'),('arm','template','stream')]:
    for k,rs in group(main+pick(runs,group='once'),*keys).items():
        prefix=dict(arm=k[0],template=k[1] if len(k)>1 else 'all',stream=k[2] if len(k)>2 else 'all')
        summ.append(dict(**prefix,**summary(rs)))
        for t in range(1,13):
            at=[r for r in rs if (r['first'] or 13)>=t]
            timing.append(dict(**prefix,t=t,N=len(rs),at_risk=len(at),feasible_by_t=sum((r['first'] or 13)<=t for r in rs),depth3_by_t=sum((r['t3'] or 13)<=t for r in rs),mean_depth_at_risk=st.mean(int(r['depths'].split()[t-1]) for r in at) if at else ''))
save('summary',summ);save('timing',timing)
grid=[]
for k,rs in group([x for x in runs if x['group']!='seed'],'arm','k','beta').items():
    grid.append(dict(arm=k[0],k=k[1],beta=k[2],**summary(rs)))
save('grid',grid)
def pair(a,b):
    h=min(a['first'] or 12,b['first'] or 12)
    def pref(r,k):return list(map(int,r[k].split()[:h]))
    def streak(r):return max(len(list(g)) for _,g in itertools.groupby(pref(r,'branches')))
    return dict(diff=a['R']-b['R'],h=h,depth_diff=max(pref(a,'depths'))-max(pref(b,'depths')),streak_diff=streak(a)-streak(b),parents_differ=int(a['parents']!=b['parents']),prefix_differ=int(pref(a,'parents')!=pref(b,'parents')),first_divergence=next((i for i,(x,y) in enumerate(zip(a['parents'].split(),b['parents'].split()),1) if x!=y),''),same_depth_series=int(a['depths']==b['depths']))
pairs=[];contr=[]
for k,rs in group(main+pick(runs,group='once'),'template','fixture','stream','order').items():
    m={r['arm']:r for r in rs}
    assert len(m)==8
    target=lambda a:m[a+'-LW']['R']-m[a+'-Blind']['R']
    contr.append(dict(template=k[0],fixture=k[1],stream=k[2],order=k[3],mean_delta=target('Mean'),bias_delta=target('Bias'),interaction=target('Mean')-target('Bias')))
    for a,b in itertools.combinations(m,2):
        pairs.append(dict(template=k[0],fixture=k[1],stream=k[2],order=k[3],a=a,b=b,**pair(m[a],m[b])))
save('pairs',pairs);save('contrasts',contr)
agg=[]
for (a,b),rs in group(pairs,'a','b').items():
    agg.append(dict(a=a,b=b,wins=sum(r['diff']>0 for r in rs),ties=sum(r['diff']==0 for r in rs),losses=sum(r['diff']<0 for r in rs),parents_differ=total(rs,'parents_differ'),prefix_differ=total(rs,'prefix_differ'),same_depth_series=total(rs,'same_depth_series'),deeper=sum(r['depth_diff']>0 for r in rs),shallower=sum(r['depth_diff']<0 for r in rs),streak_longer=sum(r['streak_diff']>0 for r in rs),streak_shorter=sum(r['streak_diff']<0 for r in rs)))
save('pair_summary',agg)
seeds=[]
for keys in [('arm','seed'),('arm','seed','template')]:
    for k,rs in group([x for x in runs if x['group'] in ('main','seed') and x['arm'].endswith('Blind')],*keys).items():
        seeds.append(dict(arm=k[0],seed=k[1],template=k[2] if len(k)>2 else 'all',**summary(rs)))
save('seeds',seeds)
for k,rs in group(seeds,'arm','template').items():
    v=[r['R'] for r in rs];print(k,min(v),st.mean(v),max(v))
with gzip.open(p/'primary.jsonl.gz','rt') as fp:
    tr=[json.loads(l) for l in fp]
assert len(tr)==288 and [r['run']['arm'] for r in tr]==[r['arm'] for r in main]
shared=[]
for n in range(0,288,6):
    z={s['run']['arm']:s['events'] for s in tr[n:n+6]}
    assert all([e['action'] for e in es]==[e['action'] for e in z['OFF']] for es in z.values())
    for rule in ['Mean','Bias']:
        for x,y in zip(z[rule+'-LW'],z[rule+'-Blind']):
            if x['parent']!=y['parent']:break
            assert x['state']==y['state'] and x['writers']==y['writers'] and x['iis']==y['iis']
            assert len(x['fees'])==len(y['fees']) and sum(x['fees'].values())==sum(y['fees'].values())
            if x['fees']:
                shared.append(dict(fixture=tr[n]['run']['fixture'],stream=tr[n]['run']['stream'],order=tr[n]['run']['order'],rule=rule,t=x['t'],q=len(x['fees']),depth=x['depth'],alternative=int(x['depth']>len(x['fees'])),changed=int(x['fees']!=y['fees'])))
            if x['fees']!=y['fees']:break
save('shared',shared)
for k,rs in group(shared,'rule').items():print(k,len(rs),total(rs,'alternative'),total(rs,'changed'))
