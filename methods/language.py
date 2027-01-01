import random,json,csv,itertools as it
from mechanism import allocate,rows_pts
from old_rule import old_alloc,spell
from functools import lru_cache
rng=random.Random(3309)
def row(a,b,c,s='<='):return [dict(coeff=dict(x=a,y=b),sense=s,rhs=c)]
def text(i,a,b,r,style):
    show=lambda v:spell(v) if style=='words' else str(v)
    k=i%4
    cap=[f'This station has {show(r)} hours available.',f'The shift allowance is capped at {show(r)} hours.',f'Of the {show(r+7)} hours on the roster, only {show(r)} hours may be used.',f'Available machine time is {show(r)} hours for this order.'][k]
    rate=[f'Each x consumes {show(a)} hours and each y consumes {show(b)} hours.',f'Each unit of x requires {show(a)} hours. Each unit of y requires {show(b)} hours.',f'Processing x takes {show(a)} hours per unit and processing y takes {show(b)} hours per unit.',f'The hours needed per unit are {show(a)} for x and {show(b)} for y.'][k]
    return (rate+' '+cap) if style=='reorder' else (cap+' '+rate)
names='ABC'
grid=set(it.product(range(21),repeat=2))
def generate():
 for i in range(60):
    x,y=rng.randint(3,8),rng.randint(3,8)
    demand=row(1,1,x+y,'>=')
    refs={}
    for b in names:
        a,c=rng.randint(1,5),rng.randint(1,5)
        refs[b]=(a,c,a*x+c*y+rng.randrange(3))
    yield i,refs,demand
@lru_cache(None)
def predict(payload):
    obj=json.loads(payload)
    return [fn(obj) for fn in (allocate,old_alloc)]
with open('language.csv','w',newline='') as f,open('tasks.jsonl','w') as g:
 out=csv.writer(f);out.writerow('task style delta active trigger bad mixed rule spent hit full missed'.split())
 for i,refs,demand in generate():
    desc={s:{b:text(i+j,*refs[b],s) for j,b in enumerate(names)} for s in ['base','words','reorder']}
    print(json.dumps([i,refs,demand,desc]),file=g)
    for delta in it.product([-3,0,3],repeat=3):
        rows={b:row(a,c,r+d) for (b,(a,c,r)),d in zip(refs.items(),delta)}
        sets={b:rows_pts(rows[b]) for b in names}
        truth={b:sets[b]!=rows_pts(row(*refs[b])) for b in names}
        cs=[]
        for size in (1,2,3):
            for subset in it.combinations(names,size):
                if not any(c<=set(subset) for c in cs) and not rows_pts(demand).intersection(*(sets[b] for b in subset)):cs.append(set(subset))
        for mask in range(1,8):
            active=[b for j,b in enumerate(names) if mask>>j&1]
            bad=sum(truth[b] for b in active)
            for style,des in desc.items():
                obs=dict(active=active,written={**{b:rows[b] for b in active},'demand':demand},desc={b:des[b] for b in active},hist_sig={})
                for rule,p in zip(['semantic','legacy'],predict(json.dumps(obs))):
                    h=sum(v for b,v in zip(active,p['p']) if truth[b])
                    full=sum(v for b,v in zip(active,p['p_full']) if truth[b])
                    assert abs(sum(p['p'])-p['t'])<1e-8
                    out.writerow([i,style,','.join(map(str,delta)),''.join(active),int(bool(cs and cs[0].intersection(active))),bad,int(0<bad<len(active)),rule,p['t'],h,full,int(bad>0 and h<1e-9)])
    predict.cache_clear()
