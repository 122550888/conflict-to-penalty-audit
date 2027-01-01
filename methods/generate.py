import random,json
rng=random.Random(330927)
obs=[];refs=[];seen=set();n=0
while len(obs)<240:
 n+=1
 x,y=[rng.randint(3,8) for _ in range(2)]
 rows=[];texts=[]
 for j in range(3):
    a,b=rng.choices(range(1,6),k=2);r=a*x+b*y+rng.randrange(3)
    rows.append([a,b,r])
    cap=rng.choice([f'This station has {r} hours available.',f'The shift allowance is capped at {r} hours.',f'Of the {r+7} hours on the roster, only {r} hours may be used.',f'Available machine time is {r} hours for this order.'])
    rate=rng.choice([f'Each x consumes {a} hours and each y consumes {b} hours.',f'Each unit of x requires {a} hours. Each unit of y requires {b} hours.',f'Processing x takes {a} hours per unit and processing y takes {b} hours per unit.',f'The hours needed per unit are {a} for x and {b} for y.'])
    texts.append(cap+' '+rate)
 shifts=[-3,-3,3];rng.shuffle(shifts)
 start=[[a,b,r+d] for (a,b,r),d in zip(rows,shifts)]
 if any(all(a*i+b*(x+y-i)<=r for a,b,r in start) for i in range(x+y+1)):continue
 key=str([x+y,rows])
 if key in seen:continue
 seen.add(key)
 obs.append([x+y,start,texts]);refs.append(rows)
for k,v in [('tasks',obs),('targets',refs)]:open(k+'.json','w').write(json.dumps(v))
print(n,len(obs))
