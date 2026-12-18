"""Generate the three two-variable LP templates, their certificates and baselines."""
import itertools
import run_study as rs
from iis_selection_sensitivity.run_iis_selection_sensitivity import diagnose_in_order
from exact_evaluator import parse

def model(template, k, corrected=False):
    def row(name, variables, sense, rhs):
        return dict(name=name, coeff={v: 1 for v in variables}, sense=sense, rhs=k*rhs)

    x, y = (6, 5) if corrected else (2, 1)
    need_y = 0 if template == 'mandatory' else 3
    link = ('>=', 0) if template == 'no' else ('==', 8)
    return dict(blocks=dict(
        capX=[row('capX', 'X', '<=', x)],
        capY=[row('capY', 'Y', '<=', y)],
        demands=[row('needX', 'X', '>=', 4), row('needY', 'Y', '>=', need_y)],
        link=[row('link', 'X' if template == 'no' else 'XY', *link)]),
        objective=dict(X=1, Y=1), sense='min',
        variables=[dict(name=v, type='C', lb=0, ub=20*k) for v in 'XY'])

def main():
    for template, k in itertools.product(('mandatory', 'no', 'optional'), range(1, 5)):
        topology = template + '_inclusion'
        fid = f'{topology}_{k}'
        fx = dict(id=fid, topology=topology, initial=model(template,k), reference=model(template,k,True))
        for order in ('forward', 'reverse'):
            cache = {}
            def diagnose(m):
                h = rs.stable_hash(m)
                if h not in cache:
                    names = list(dict.fromkeys(row['name'] for row in parse(m)['rows']))
                    if order == 'reverse':
                        names.reverse()
                    cache[h] = diagnose_in_order(m, names)
                    assert cache[h]['status'] in ('feasible', 'infeasible')
                return rs.copy.deepcopy(cache[h])
            for stream, mode in itertools.product(rs.STREAMS, 'ABC'):
                z = rs.Engine(rs.task_for(fx), mode, budget=12, backend=diagnose).run(rs.FixedStream(fx,stream))
                returned = z['selected_output']
                status = 'no_return'
                if returned:
                    m = returned['model']
                    test = rs.assess(m, fx['reference'])
                    assert rs.verify_assessment(m, fx['reference'], test)
                    status = test['status']
                name = '_'.join((fid,stream,order,mode))
                rec = dict(id=name, fixture_id=fid, topology=topology, order=order, mode=mode,
                           stream=stream, search=z, analysis=dict(metrics=dict(R_status=status)))
                rs.dump(rs.BASE / (name+'.json'), rec)
    assert len(rs.read_baseline()) == 144

if __name__ == '__main__':
    main()
