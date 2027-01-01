"""Check discovery, score ties and restarts on locally regenerated paths."""
from pathlib import Path
from functools import lru_cache
import json
import gzip
import numpy as np
import pandas as pd

TEST = Path.cwd()

def counts(d):
    return (int((d>1e-8).sum()), int((abs(d)<=1e-8).sum()), int((d< -1e-8).sum()))


@lru_cache(maxsize=None)
def region(m,rows):
    return frozenset((x,y) for x in range(21) for y in range(21)
                     if x+y>=m and all(a*x+b*y<=c for a,b,c in rows))


def paths():
    """Rebuild errors from parsed task text and verify the ordered text selector."""
    from mechanism import parse_cached
    tasks=json.loads((TEST/'tasks.json').read_bytes())
    targets=json.loads((TEST/'targets.json').read_bytes())
    paired=pd.read_csv(TEST/'paired.csv').set_index(['task','rep','L','cont','budget'])
    assert paired.index.is_unique and len(paired)==5760
    rows=[]
    for t,rep,cont,L,hints,log in map(json.loads,gzip.open(TEST/'runs.gz')):
        m,start,texts=tasks[t]
        parsed=[parse_cached(s)['psets'] for s in texts]
        assert list(map(len,parsed))==hints
        target=region(m,tuple(map(tuple,targets[t])))
        assert target and len(log)==12
        states=[]; feasible=[]; good=[]; scores=[]; epochs=[]
        for j,(epoch,parent,idx,inc,core,err,first,best) in enumerate(log):
            state=list(map(tuple,start)) if parent<0 else list(states[parent])
            if parent>=0:
                assert parent<j and epochs[parent]==epoch
            a,b,c=state[idx]
            state[idx]=(a,b,c+inc)
            actual=region(m,tuple(state))
            assert bool(actual)==(not core)
            # A parsed limit is scored individually on the entire grid.
            assert err==sum(len(q[0]^region(0,(r,))) for q,r in zip(parsed,state) if len(q)==1)
            assert epoch in (0,1) and (epoch==0 if j==0 else epoch>=epochs[-1])
            states.append(state);scores.append(err);epochs.append(epoch)
            if actual: feasible.append(j)
            if actual==target: good.append(j)
            assert first==(feasible[0] if feasible else None)
            assert best==(min(feasible,key=lambda k:(scores[k],k)) if feasible else None)
            if j not in (5,11): continue
            rec=paired.loc[(t,rep,L,cont,j+1)]
            assert (rec.restart,rec.found,rec['first'],rec.best)==(
                epoch,int(bool(good)),int(first in good),int(best in good))
            # If a repair exists but is passed over, its minimum score cannot beat the winner.
            rank='none'
            if good and best not in good:
                val=min(scores[k] for k in good)
                assert scores[best]<=val
                rank='strict' if scores[best]<val else 'tie'
            before=[k for k in feasible if epochs[k]==0]
            selected=min(before,key=lambda k:(scores[k],k)) if before else None
            rows.append(dict(task=t,rep=rep,L=L,cont=cont,budget=j+1,
                             restart=epoch,found=int(bool(good)),text=int(best in good),
                             rank=rank,found0=int(any(epochs[k]==0 for k in good)),
                             text0=int(selected in good),first=int(first in good)))
    u=pd.DataFrame(rows)
    assert len(u)==5760 and not u.duplicated(['task','rep','L','cont','budget']).any()
    assert u.loc[u.budget==6,'restart'].sum()==0
    assert (u.found==u.found0).all() and (u.text==u.text0).all()
    print(u.groupby(['budget','L','cont'])[['restart','found','first','text','found0','text0']].sum().to_string())
    for L in [1,0]:
        v=u[(u.L==L)&(u.budget==12)]
        c,d=[v[v.cont==i].set_index(['task','rep']).sort_index() for i in [0,1]]
        assert c.index.equals(d.index) and len(c)==720 and c['first'].equals(d['first'])
        assert c.restart.sum()==47 and d.restart.sum()==0
        dt=d.text-c.text
        print('Rule',L,'restart among Close, wins/ties/losses for Continue minus Close:')
        for r in [0,1]:
            w=c.restart==r
            print(r, int(w.sum()), counts(dt[w]), int(dt[w].sum()),
                  'Close/Continue discoveries',int(c.found[w].sum()),int(d.found[w].sum()),
                  'text',int(c.text[w].sum()),int(d.text[w].sum()))
        print('On losses, Continue selector status:',d.loc[dt<0,'rank'].value_counts().to_dict())
        print('On wins, Close selector status:',c.loc[dt>0,'rank'].value_counts().to_dict())
        print('Loss without discovery vs loss with discovery:',int((d.found[dt<0]==0).sum()),
              int(d.found[dt<0].sum()))
        print('Close changes after restart, discoveries and text:',counts(c.found-c.found0),
              counts(c.text-c.text0))
        actual=tuple(d.loc[dt<0,'rank'].eq(k).sum() for k in ['none','tie','strict'])
        assert actual==((9,18,2) if L else (6,26,2))
        if L:
            assert c.loc[dt>0,'rank'].value_counts().to_dict()=={'none':10,'tie':3}
            assert counts(dt)==(13,678,29) and d.found[dt<0].sum()==20
            assert counts(dt[c.restart.eq(1)])==(7,36,4)
            assert counts(dt[c.restart.eq(0)])==(6,642,25)
        else:
            assert counts(dt[c.restart.eq(1)])==(7,36,4)
            assert counts(dt[c.restart.eq(0)])==(6,637,30)



if __name__ == '__main__':
    paths()
