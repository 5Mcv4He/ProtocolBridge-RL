"""Derive repair starts from actual, partially effective directional test pairs."""
from itertools import permutations
from dataclasses import dataclass
from . import pin_report, witness as w, witness_study
from .exchange import v, fingerprint, require

ROW = 'first_unmet_direction_v1'


def outcomes(case,text):
    rows = case.parse(text.encode())
    if rows is not None:
        return tuple(word in good for word,good in zip(rows,case.solutions().values()))


@dataclass(frozen=True)
class Seed:
    case: w.Case
    trial: str
    step: int
    text: str
    effective: int

    def start(self,partial):
        return self.text if partial else self.case.input(False)


def parents():
    """One starting point per faulty controller. Never pick by reserved outcomes."""
    cases = {c.name:c for c in w.catalog() if c.goal=='both'}
    folder = w.receiver.ROOT/'pin-study'
    found = {}
    for row in sorted(witness_study.audit(folder,True),key=lambda r:r['trial']):
        key = row['task']
        if key not in cases or key in found:
            continue
        case = cases[key]
        trial = row['trial']
        transcript = v.read(folder/(trial+'.json'))
        for step in transcript['trace']:
            if step['executed'] and step['action']['tool']=='edit':
                text = step['action']['content']
                pair = outcomes(case,text)
                if pair and sum(pair)==1:
                    require(not any(outcomes(case,case.input(False))),'Nonempty control')
                    found[key] = Seed(case,trial,step['action_index'],text,pair.index(True))
                    break
    return found


def allocation(seeds):
    bank = {slot['task']:slot for slot in w.allocation(list(w.catalog()))}
    for block in range(2):
        for i,key in enumerate(sorted(seeds)):
            seed = seeds[key]
            order = list(permutations(('Z','R','Z+','R+')))[(i*7+block*13)%24]
            for j,arm in enumerate(order):
                partial = arm.startswith('R')
                start = fingerprint(seed.start(partial))
                base = bank[key]
                parent = base['condition']
                lineage = dict(task=parent,initial=start,trial=seed.trial,step=seed.step)
                yield dict(base,trial=f'partial-{block}-{i:02d}-{j}',block=block,arm=arm,
                           parent_condition=parent,initial=start,policies=[],
                           seed_trial=seed.trial,seed_step=seed.step,
                           condition=v.api.digest(lineage) if partial else parent,
                           feedback=ROW if arm.endswith('+') else pin_report.FORMAT)


def materialize(seed,partial,root,prefix=None):
    case = seed.case
    meta,files,grader,replay = w.materialize(case,root/'base',prefix)
    if partial:
        path = root/'witness.json'
        if not path.exists():
            path.write_bytes(seed.text.encode())
        require(v.sha(path)==fingerprint(seed.text) and sum(outcomes(case,seed.text))==1,
                'Unbound start')
        files['witness.json'] = path
    return meta,files,grader,replay


def attach(s,slot):
    require(slot['feedback']==ROW,'Wrong feedback arm')
    pin_report.attach(s,dict(slot,feedback=pin_report.FORMAT))
    case = pin_report.catalog()[slot['task']]
    require(case.goal=='both','Requires two directional obligations')
    original = s.handle

    def handle(action):
        obs = original(action)
        if action==dict(tool='test') and obs.get('status')=='FAIL':
            f = s.work/s.filename
            require(obs['category']=='insufficient_detection' and v.sha(f)==obs['source_sha256']
                    and s.trace[-1]['observation'] is obs,'Unbound public failure')
            pair = outcomes(case,f.read_bytes().decode())
            require(pair and not all(pair),'No failed directional check')
            i = pair.index(False)
            path = s.out/f'public-{s.actions:02d}'/'result.json'
            if path.exists():
                raw = v.read(path)
                check = raw['observation']
                require(raw['evaluation_role']=='public' and raw['source_sha256']==v.sha(f)
                        and check['status']=='counterexample' and check['check']=='polarity'
                        and check['index']==i,'Simulator disagrees')
            obs['first_unmet_row'] = i+1
            v.save(s.out/'trace.json',s.trace)
        return obs
    s.handle = handle
