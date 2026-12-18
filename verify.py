"""Check the distributed bytes, then reproduce in a disposable directory."""
from pathlib import Path
import argparse, concurrent.futures, csv, hashlib, json, os, shutil, subprocess, sys, tempfile
ROOT=Path(__file__).resolve().parent
def need(ok,label):
    if not ok:
        raise ValueError(label)
def read(p):
    return json.loads(p.read_bytes())
def table(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))
def integrity():
    rows=(ROOT/'SHA256SUMS').read_text('utf8').splitlines()
    for row in rows:
        h,n=row.split('  ',1)
        p=(ROOT/n).resolve()
        need(p.is_relative_to(ROOT) and p.is_file(),n)
        need(hashlib.sha256(p.read_bytes()).hexdigest()==h,'File differs: '+n)
    print('SHA-256 verified for',len(rows),'files.',flush=True)
def report(r):
    t=table(r/'repair_orders/summary.csv')
    totals=[sum(int(row[k]) for row in t) for k in ('families','all_early','mixed','none_early','orders','reach')]
    need(totals==[7768,7015,748,5,913581,20531],'Repair totals')
    rew=read(r/'rewrites/summary.json')
    need([rew['T'+str(i)]['R1_matched_change'] for i in range(1,5)]==[0,6,6,6],'Rewrite pairs')
    need([rew['T'+str(i)]['switch'] for i in range(1,5)]==[1,0,1,0],'IIS switches')
    c=r/'replay/controls/out'
    arms={row['arm']:int(row['R']) for row in table(c/'summary.csv') if row['template']==row['stream']=='all'}
    need(arms=={'OFF':48,'DFS':48,'Mean-LW':32,'Bias-LW':32,'Mean-Blind':36,'Bias-Blind':36,'Mean-Once':48,'Bias-Once':48},'Replay totals')
    i=read(r/'replay/sensitivity/summary.json')['iis_selection_sensitivity/results/summary.json']
    need((i['enumerated_row_order_count'],i['orders_including_script_correct_capX'])==(120,40),'IIS orders')
    print('Checked summary totals for repair orders, rewrites, the eight search rules and IIS orders.')
    d=r/'aggregates'
    t=table(d/'S39.csv')
    need([(x['arm'],x['accepted'],float(x['median'])) for x in t]==[('OFF','18',13),('LW-U','18',8.5),('Writer-blind','18',7)],'S39')
    need([(x['batch'],x['known'],x['total'],x['share']) for x in table(d/'S40.csv')]==[('A16','39','39','1'),('P24','78','78','233/234'),('WB54','108','110','1')],'S40')
    print('S39 and S40 are aggregate checks only. No individual ratings or service traces are included.')
def module(r,d,commands):
    for cmd in commands:
        p=subprocess.run([sys.executable,'-B',*cmd.split()],cwd=r/d,env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1'),capture_output=True,encoding='utf8',errors='replace')
        need(p.returncode==0, d+'/'+cmd+'\n'+p.stdout[-700:]+p.stderr[-1100:])
        print('PASS',d+'/'+cmd,flush=True)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--full',action='store_true',help='Regenerate results on a temporary copy.')
    options=ap.parse_args()
    need(sys.version_info>=(3,12) and __debug__, 'Use Python 3.12 or later without -O.')
    integrity()
    report(ROOT)
    if not options.full:
        print('Checked saved results. Add --full to run the offline studies.')
        return
    jobs={
        'rewrites':['verify_rewrites.py'],
        'repair_orders':['verify_closure.py','cross_check.py'],
        'replay/sensitivity':['run_study.py','run_sensitivity.py','run_root_exclusion.py','iis_selection_sensitivity/run_iis_selection_sensitivity.py'],
        'replay/controls':['precheck.py','replay.py','analyze.py','check.py','verify_depth.py']}

    with tempfile.TemporaryDirectory(prefix='repair-audit-') as tmp:
        work=Path(tmp)
        # Start with code alone. No cached outcomes enter the simulations.
        for sub in ('rewrites','repair_orders','replay'):
            for script in (ROOT/sub).rglob('*.py'):
                dst=work/script.relative_to(ROOT)
                dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(script,dst)
        (work/'replay/controls/out').mkdir()
        module(work,'replay/sensitivity',['generate.py'])
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            running=[pool.submit(module,work,d,cmds) for d,cmds in jobs.items()]
            for job in running:
                job.result()
        c=work/'replay/controls/out'
        need(len(table(c/'runs.csv'))==2880,'Run count')
        counts=read(c/'precheck.json')['counts']
        need(counts['fresh_subsets']==1536 and counts['verified_IIS']==72,'Subset certificates')
        for name in ('summary','grid','seeds','pair_summary'):
            f=Path('replay/controls/out')/(name+'.csv')
            need(table(work/f)==table(ROOT/f),str(f))
        f=Path('repair_orders/summary.csv')
        need(table(work/f)==table(ROOT/f),str(f))
        f=Path('rewrites/summary.json')
        need(read(work/f)==read(ROOT/f),str(f))
        for path, expected in read(ROOT/'replay/sensitivity/summary.json').items():
            result=read(work/'replay/sensitivity'/path)
            for key, value in expected.items():
                need(result[key]==value,path+' '+key)
        print('Verified 2,880 runs and 1,536 subsets. All computational summaries matched.')
        print('Offline reproduction completed.')
if __name__=='__main__':
    main()
