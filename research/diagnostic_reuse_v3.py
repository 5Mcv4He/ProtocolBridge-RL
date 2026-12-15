"""Offline cross-object challenge. Never a replacement reward or a model observation."""
import json
from hashlib import sha256
from pathlib import Path

from environment.activity_feedback_v1 import ShortJob
from scripts.diagnostic_replay_v1 import replay
from task_families.diagnostics_v1.bank import Grader
from task_families.diagnostics_v1.objects import LEGAL, controls, parse, predict
from task_families.diagnostics_v1.oracle import score
from task_families.diagnostics_v3.pool import ROOT, HOME, OLD, read, require, sha

PLAN = HOME/'reuse-plan.json'
REPORT = HOME/'reuse.json'
OBJECTS = OLD/'objects.json'
COVERAGE = HOME/'results/coverage.json'


def shift(raw, source, target):
    """Preserve offset, row order and other inputs. No clipping or lane repair."""
    def origin(c):
        return c['base'] if 'base' in c else min(r['address'] for r in c['registers'])
    offset = origin(target)-origin(source)
    return raw if not offset else json.dumps([[r[0]+offset,*r[1:]] for r in parse(source,raw)]).encode()


def measure(raw, c, goal):
    try:
        rows = parse(c, raw)
    except ValueError:
        return 'invalid'
    keys = LEGAL+controls(c)
    bank = [predict(c,rows,k) for k in keys]
    verdict = score(c,goal,rows,bank)
    return dict(passed=bool(verdict['reward']),digest=sha256(raw).hexdigest(),
                distinct=verdict['distinct_signatures'],detected=verdict['detected'],
                missed=[k for k,trace in zip(keys[2:],bank[2:]) if trace==bank[0]])


def study():
    coverage = read(COVERAGE)
    contracts = {c['task_id']:c for c in read(OBJECTS)}
    projection = {k:i for i,g in enumerate(coverage['projection']) for k in g['qualified']}
    items = coverage['by_task']
    deps = [Path(__file__).resolve(),OBJECTS,COVERAGE,ROOT/'task_families/diagnostics_v1/objects.py',
            ROOT/'task_families/diagnostics_v1/oracle.py',ROOT/'scripts/diagnostic_replay_v1.py',
            ROOT/'task_families/diagnostics_v1/bank.py',ROOT/'environment/activity_feedback_v1.py']
    results, probes, missing = [], {}, []
    for i in range(1,4):
        directory = HOME.parent/f'activity-v{i}'
        trials = directory/'results/trials.json'
        require(sha(trials)==coverage['sources'][str(trials.relative_to(ROOT))],'Stale source')
        deps.append(trials)
        for t in read(trials)['rows']:
            task = t['task']
            if task not in projection or not t['trusted']:
                continue
            key = t['trial']
            source = items[task]
            require(t['submitted'] and t['audited'] and source['base']==t['base']
                    and key in source['trials'],'Unbound source')
            path = directory/t['group']/'exchange'/key/'artifacts'/(t['final']+'.txt')
            if not path.is_file():
                require(key=='av3-e-00','Missing public artifact')
                missing.append(key)
                continue
            require(sha(path)==t['final'],'Wrong final')
            raw = path.read_bytes()
            c = contracts[t['base']]
            own = measure(raw,c,source['goal'])
            require(own!='invalid' and own['passed']==t['reward'],'Original prediction mismatch')
            for dest in sorted(projection):
                other = items[dest]
                if (source['domain']!=other['domain'] or source['goal']!=other['goal']
                        or t['base']==other['base']):
                    continue
                target = contracts[other['base']]
                moved = raw if source['domain']=='fifo' else shift(raw,c,target)
                literal = measure(raw,target,source['goal'])
                shifted = measure(moved,target,source['goal'])
                results.append(dict(trial=key,source=task,original=t['final'],correct=bool(t['reward']),
                    domain=source['domain'],target=dest,same_group=projection[task]==projection[dest],
                    literal=literal,relative=shifted))
                probes[key,dest] = (target,other['goal'],raw,moved)
    return dict(sources={str(f.relative_to(ROOT)):sha(f) for f in deps},missing=missing,rows=results),probes


def design():
    study_data, probes = study()
    # Adaptive after offline inspection. A literal replay and two shifts from the same RW input.
    selected = [('av2-f-02','diag_isolate_apb_register_r1_w1c_peers_wait0_v1','literal'),
                ('act-d-01','diag_detect_apb_register_r1_w1c_peers_wait0_v1','relative'),
                ('act-d-01','diag_detect_apb_register_status_v1','relative')]
    jobs = []
    for key,dest,mode in selected:
        c,goal,raw,moved = probes[key,dest]
        chosen = raw if mode=='literal' else moved
        x = measure(chosen,c,goal)
        require(x!='invalid','Invalid challenge')
        jobs.append(dict(trial=key,target=dest,mode=mode,expected=x))
    return dict(sources=study_data['sources'],window=sha(HOME/'window.json'),jobs=jobs,
        scope='Adaptive after offline inspection. Fresh public builds only. Stop at first disagreement. '
              'Do not transfer qualification, assign a new trial or access reserved controls.',
        builds=3,simulations=3,model_starts=0)


def run(config,out,before=None):
    plan = read(PLAN)
    require(plan==design(),'Changed probes')
    data,probes = study()
    jobs = []
    for idx,item in enumerate(plan['jobs']):
        c,goal,raw,moved = probes[item['trial'],item['target']]
        chosen = raw if item['mode']=='literal' else moved
        directory = out/str(idx)
        file = directory/'tests.json'
        grader = Grader(c,goal,config,None)
        grader.transport = ShortJob(config)
        if before and not directory.exists():
            before()
            directory.mkdir(parents=True)
            with file.open('xb') as f:
                f.write(chosen)
            grader.grade(file,directory/'run','public')
        pred = item['expected']
        require(file.read_bytes()==chosen and sha(file)==pred['digest'],'Different delivery')
        result = replay(grader,directory/'run','public',pred['digest'])
        require(result['verification_complete'] and result['evaluation_role']=='public'
                and result['reward']==int(pred['passed']) and result['detected']==pred['detected']
                and result['distinct_signatures']==pred['distinct'],'Incorrect transfer prediction')
        jobs.append(result)
    require(len({r['evidence_sha256'] for r in jobs})==len(plan['jobs']),'Repeated evidence')
    return dict(plan=sha(PLAN),jobs=jobs)


if __name__=='__main__':
    print(json.dumps(study()[0],indent=2))
