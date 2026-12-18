"""Expose one reproducible witness on a public test. No terminal input or reference."""
import json
import time

from research.phase_ii import intervention as v, probes
from research.phase_ii.audit import require
from .feedback import explain, alarm
from task_families.sampled_cell.generate import Cell
from task_families.sampled_cell.verify import parse

CELL = 'public_counterexample'
FIFO = 'public_objective'


def mismatch(cell, raw):
    terms = parse(cell, raw)
    require(terms is not None, 'No legal decision program')
    for bits in cell.rows():
        selected = [i for i,t in enumerate(terms,1)
                    if all(a=='-' or int(a)==b for a,b in zip(t,bits))]
        if bool(selected)!=cell.truth(bits):
            return dict(pins=dict(zip(cell.pins,bits)), active_terms=selected)
    raise ValueError('No public discrepancy')


def attach(s, slot):
    policy = slot['feedback']
    if policy in ('deletion_class_v1','deletion_pair_first_v1'):
        from . import shrink
        return shrink.attach(s,slot)
    if policy=='public_mismatch_flags_v1':
        from . import masking
        return masking.attach(s,slot)
    if policy in ('public_decision_pin_v1','public_decision_delta_v1'):
        from . import preservation
        return preservation.attach(s,slot)
    if policy=='sequence_reserve_action_v1':
        from . import reserve
        return reserve.attach(s,slot)
    if policy in ('service_boundary_probe','service_boundary_difference'):
        from . import sideband
        return sideband.attach(s,slot)
    if policy in ('sequence_failure_class_v1','sequence_wave_v1'):
        from . import wave_study
        return wave_study.attach(s,slot)
    if policy=='first_unmet_direction_v1':
        from . import partial
        return partial.attach(s,slot)
    if policy in ('read_first_service_edge_v1','inline_first_service_edge_v1'):
        from . import service_scope
        return service_scope.attach(s,slot)
    if policy in ('input_constraint_v1','observed_pins_v1'):
        from . import pin_report
        return pin_report.attach(s,slot)
    if policy not in (CELL, FIFO):
        return explain(s,policy)
    require(s.actions==0, 'Cannot switch treatment')
    if policy==CELL:
        cell = Cell(slot['kind'])
        require(s.task['task_id']==cell.name and s.filename=='decision.json' and
                (s.work/'spec.md').read_text()==cell.spec(), 'Unrecognized receiver')
    else:
        explain(s,'state')
    base = s.handle

    def handle(action):
        result = base(action)
        if result.get('status')=='FAIL':
            f = s.work/s.filename
            require(action=={'tool':'test'} and v.sha(f)==result['source_sha256']
                    and s.trace[-1]['observation'] is result, 'Unbound public result')
            if policy==CELL:
                require(result['category']=='transition_mismatch', 'Unrecognized error')
                witness = mismatch(cell, f.read_bytes())
                if (s.out/f'public-{s.actions:02d}'/'result.json').exists():
                    r = v.read(s.out/f'public-{s.actions:02d}'/'result.json')
                    index = int(''.join(map(str, witness['pins'].values())),2)
                    require(r['evaluation_role']=='public' and r['source_sha256']==v.sha(f)
                            and r['observation']['index']==index, 'First failure disagrees')
            else:
                text = f.read_text()
                cause, reward = probes.predict({'spec.md':(s.work/'spec.md').read_text(),
                                                'tests.json':text}, text)
                require(reward==0 and result['category']=='insufficient_detection',
                        'Different public behavior')
                witness = ('illegal_sequence' if alarm(json.loads(text),5) else
                           'triggered_but_too_long' if cause=='length' else 'target_not_triggered')
            result[policy] = witness
            v.save(s.out/'trace.json',s.trace)
        return result
    s.handle = handle


def run(folder, task, files, grade, slot, send):
    require(slot['task']==task['task_id'] and v.sha(files['spec.md'])==slot['spec']
            and v.sha(files[task['deliverable']])==slot['initial'], 'Unbound start')
    s = v.start(folder,task,files,grade,v.Limits(**slot['limits']))
    attach(s,slot)
    times = []
    def clock():
        times.append(time.monotonic())
        return times[-1]
    if slot['feedback']=='service_boundary_probe':
        from . import sideband
        reason = v.solve(s,lambda i,b,t:send(i,sideband.request(b),t),clock)
    elif slot['feedback']=='read_first_service_edge_v1':
        from .service_scope import request
        reason = v.solve(s,lambda i,b,t:send(i,request(b),t),clock)
    else:
        reason = v.solve(s,send,clock)
    v.save(folder/'stop.json',dict(reason=reason, clock=times, submitted=s.submitted,
                                   actions=s.actions, tests=s.tests))
    r = s.finalize(True)
    v.save(folder/'terminal.json',r)
    if s.submitted:
        f = s.out/'submission'/s.filename
        z = grade(f,folder/'reserved','heldout')
        require(v.sha(f)==r['source_sha256']==z['source_sha256'], 'Changed delivery')
        v.save(folder/'reserved.json',z)
