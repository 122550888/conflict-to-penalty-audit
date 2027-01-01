"""Check the aggregate tables with Python 3.12 and the standard library."""
import csv
import hashlib
from pathlib import Path
from math import isclose

ROOT = Path(__file__).resolve().parent


def table(name):
    with (ROOT/'data'/(name+'.csv')).open(encoding='utf8', newline='') as f:
        return list(csv.DictReader(f))


def close(x, y):
    if not isclose(float(x), float(y), abs_tol=1e-6):
        raise ValueError((x, y))



def check_recorded_results():
    from fractions import Fraction
    from collections import Counter

    adaptive = {r['arm']:r for r in table('adaptive_returns')}
    for row in adaptive.values():
        assert int(row['returned'])+int(row['late_discovery'])==int(row['discovered'])
        assert int(row['discovered'])+int(row['no_recovery'])+int(row['no_feasible'])==int(row['runs'])
    for field in ('runs','returned','discovered','late_discovery','no_feasible','no_recovery'):
        assert sum(int(adaptive[r][field]) for r in 'OUL')==int(adaptive['OUL'][field])
    for row in table('historical_mass'):
        assert sum(Fraction(row[k]) for k in ['C_mass','I_mass','unreviewed_mass'])==Fraction(row['mass'])
    for row in table('historical_timing'):
        close(row['mean_first_attempt'], int(row['first_attempt_sum'])/int(row['runs']))
    for row in table('weighting'):
        assert sum(int(row[k]) for k in ('wins','ties','losses'))==int(row['units'])
        close(row['difference_pp'], 100*(float(row['minimax'])-float(row['L'])))
    calls = Counter()
    for r in table('model_activity'):
        calls[r['stage'],r['group']] += int(r['responses'])
    for row in table('repair'):
        assert int(row['calls'])==calls['repair_'+row['attempts'],row['group']]
        assert int(row['accepted'])==0 and int(row['feasible'])<=int(row['runs'])
    for r in table('screens'):
        assert sum(int(r[k]) for k in ('format','equal','infeasible','different'))==int(r['outputs'])
        assert 0<=int(r['disjoint_tasks'])<=int(r['infeasible_tasks'])<=int(r['infeasible'])
    for row in table('generation'):
        assert sum(int(row[k]) for k in ('correct','format','wrong'))==200
    assert sum(int(r['correct']) for r in table('generation') if r['repetition']=='0')==372
    assert sum(int(r['passed']) for r in table('review'))==39
    assert sum(int(r['equivalent']) for r in table('review'))==42
    for k, expected in [('rhs',(14,570,1398,14.61)), ('coefficient',(22,138,413,14.15)),
                         ('reverse',(12,393,687,18.14))]:
        rows=[r for r in table('grouping') if r['kind']==k]
        totals=tuple(sum(int(r[col]) for r in rows) for col in ('single_only','group_only','both'))
        effects=[(float(r['group_loss'])-float(r['single_loss']))/int(r['both']) for r in rows if int(r['both'])]
        assert totals==expected[:3] and round(100*sum(effects)/len(effects),2)==expected[3]


def check():
    if not __debug__:
        raise SystemExit('Run without -O.')
    for line in (ROOT/'SHA256SUMS').read_text(encoding='utf8').splitlines():
        digest, path = line.split('  ', 1)
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == digest, path
    total = 0
    for row in table('ecdf'):
        total += int(row['graphs'])
        close(total, row['cumulative_graphs'])
        close(total*100/1023, row['cumulative_pct'])
    assert total == 1023
    gaps = {r['setting']: r for r in table('fallback')}
    assert len(gaps) == 4
    for k, row in gaps.items():
        delta = float(row['minimax_pct']) - float(row['local_pct'])
        close(delta, float(row['fallback_pp']) + float(row['nonempty_pp']))
        assert 0 <= int(row['mixed_fallbacks']) <= int(row['fallbacks']) <= int(row['triggers'])
        assert int(row['mixed_fallbacks']) <= int(row['mixed']) <= int(row['triggers'])
    for row in table('paired_intervals'):
        a = gaps[{'adaptive':'adaptive', 'threshold':'rhs'}[row['setting']]]
        close(row['estimate_pp'], float(a['minimax_pct']) - float(a['local_pct']))
    close(gaps['adaptive']['fallback_pp'], 100*(72.5-51)/216)
    close(gaps['adaptive']['nonempty_pp'], 100*(65-65.5)/216)
    estimates = table('fig3_estimates')
    assert len(estimates) == 24
    for setting in ['rhs','coefficient','reverse']:
        items = [r for r in estimates if r['intervention']==setting]
        x = {r['metric']:float(r['estimate']) for r in items}
        close(x['A'] + x['B'] + x['C'], x['total_loss'])
        close(x['mm'], gaps[setting]['minimax_pct'])
        close(x['L'], gaps[setting]['local_pct'])
        for r in items:
            close(r['models'], gaps[setting]['units'])
            close(r['updates'], gaps[setting]['mixed' if r['panel']=='b' else 'triggers'])
    arms = {(r['budget'],r['penalty'],r['branch']):r for r in table('controlled')}
    assert len(arms) == 8
    for r in table('fig4ab_rates'):
        arm = arms[r['budget'],'L',r['branch']]
        col = {'discovery':'found','first':'first','text':'text'}[r['outcome']]
        close(arm[col], r['successes'])
        close(arm['runs'], r['runs'])
        close(100*int(r['successes'])/int(r['runs']), r['rate_pct'])
    effects = table('fig4c_paired_effects')
    for r in effects:
        c, d = [arms[r['budget'],'L',branch] for branch in ['close','continue']]
        a,b = {'combined':(d['text'],c['first']), 'selection_close':(c['text'],c['first']),
               'continuation_text':(d['text'],c['text']), 'discovery':(d['found'],c['found'])}[r['contrast']]
        net = int(r['wins']) - int(r['losses'])
        assert int(a)-int(b) == net
        assert sum(int(r[k]) for k in ['wins','ties','losses']) == int(r['pairs']) == 720
        close(100*net/720, r['difference_pp'])
    for rule in ['L','O']:
        groups = [r for r in table('restart_pairs') if r['penalty']==rule]
        assert len(groups)==2
        for r in groups:
            assert int(r['text_continue']) - int(r['text_close']) == int(r['wins']) - int(r['losses'])
            assert int(r['pairs']) == sum(int(r[k]) for k in ['wins','ties','losses'])
        for branch in ['close','continue']:
            arm = arms['12',rule,branch]
            close(arm['runs'], sum(int(r['pairs']) for r in groups))
            for k in ['text','found']:
                close(arm[k], sum(int(r[k+'_'+branch]) for r in groups))
        close(arms['12',rule,'close']['restarts'], sum(int(r['pairs'])*int(r['close_restart']) for r in groups))
    check_recorded_results()
    print('Checksums and aggregate comparisons passed.')


if __name__=='__main__':
    check()
