"""Stratify terminal spot checks of the extended panels by artifact, family and result."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from research.phase_ii import challenge
from research.phase_iii.challenges import observation
from . import earlier, continuation
from .coverage import digest, require


def selected(records):
    groups = defaultdict(list)
    for item,slot,doc in records:
        a = doc['audit']
        # Trace search uses its own multi-device testbench and observation format.
        if item['file'] in ('events.json','keep.json') or a['reward'] not in (0,1):
            continue
        groups[item['family'],item['file'],a['reward'],a['category']=='compile_error'].append((item,slot,doc))
    for k,g in sorted(groups.items()):
        ordered = sorted(g,key=lambda row:sha256(('verification-46/'+row[1]['trial']).encode()).digest())
        yield from ordered if k[-1] else ordered[:2]


def capture(item,slot,doc,prefix):
    """Trusted, sequential review. Take simulator inputs from a fresh grade of a sealed file."""
    a = doc['audit']
    maker = earlier.bind if 'signature' in item else continuation.materialize
    runs = []
    simulate = challenge.simulate

    def collect(prefix,material,source):
        result = simulate(prefix,material,source)
        runs.append((material,source,observation(result)))
        return result

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        _,_,g,replay = maker(item,root/'task',prefix)
        source = root/item['file']
        source.write_bytes(doc['submission'].encode())
        require(doc['slot']==slot and digest(source)==a['source'],'Changed terminal input')
        with patch.object(challenge,'simulate',collect):
            z = g.grade(source,root/'terminal','terminal')
        require(z==replay(g,root/'terminal','terminal',a['source']) and
                all(z[k]==a[k] for k in ('category','reward')), 'Changed terminal outcome')
    require(len(runs)==1,'Review alternative simulation path')
    mat,rtl,expected = runs[0]
    require(expected['status'] in ('pass','counterexample','compile_error') and
            (expected['status']=='compile_error')==(z['category']=='compile_error'),
            'Missing or inconsistent functional result')
    def sha(text):
        return sha256(text.encode()).hexdigest()
    return dict(trial=slot['trial'],family=item['family'],artifact=a['source'],reward=a['reward'],
                source=sha(rtl),bench=sha(mat[0]),vectors=sha(mat[1]),opened=expected),mat,rtl


PANELS = {
    'continuation': ('continuation','7181fd6ecc842bf749b65e583e7fe6240058eb1f848e62dcc26f3933626c4a07'),
    'earlier': ('early_calibration','6f57ef7adc24ea0fc3fe3fa217e01c8fd278c58c73156e32e25fff2a54a98189'),
}


def validate(path, pin):
    from .coverage import read
    require(digest(path)==pin,'Industrial receipt mismatch')
    for z in read(path):
        require(z['vcs'] and len(z['compile_sha256'])==64 and z['compile_seconds']>0,
                'Incomplete industrial compile receipt')
        if z['compile_exit']:
            require(z['status']=='compile_error' and z['code'] and 'run_exit' not in z,
                    'Unclassified compile failure')
        else:
            require(z['run_exit']==0 and z['status'] in ('pass','counterexample') and
                    z['run_seconds']>0 and len(z['run_sha256'])==64,'Inconclusive simulation')
        yield z


def links(rows, simulate=False, prefix=None):
    """Reconstruct the sampling frame. Simulator observations are not task verdicts."""
    from .coverage import ROOT, read
    historical = [r for r in rows if r['phase']!='IV.6']
    current = [r for r in rows if r['phase']=='IV.6']
    prior = [r for r in current if r['study_role'] in ('standard','allowance')]
    for name,(role,pin) in PANELS.items():
        path = ROOT/name
        indexed = {r['trial']:r for r in current if r['study_role']==role}
        batches = (earlier.schedule(read(path/'plan.jsonl')) if name=='earlier'
                   else continuation.plan(historical,prior))
        def documents():
            for key,cells in batches:
                for (item,s),d in zip(cells,read(path/key/'records.jsonl'),strict=True):
                    r = indexed[s['trial']]
                    require(s==d['slot'] and r['family']==item['family'] and r['file']==item['file']
                            and r['cohort']==key and all(r[k]==d['audit'][k] for k in
                            ('submitted','source','reward','category')), 'Unbound panel input')
                    yield item,s,d

        sample = list(selected(documents()))
        for i,(entry,z) in enumerate(zip(sample,validate(path/'industrial.jsonl',pin),strict=True)):
            item,s,d = entry
            r = indexed[s['trial']]
            require(z['trial']==s['trial'] and z['family']==r['family'] and r['submitted']
                    and z['artifact']==r['source'] and z['reward']==r['reward'], 'Changed selection')
            if simulate:
                meta,_,_ = capture(item,s,d,prefix)
                require(all(z[k]==v for k,v in meta.items()), 'Simulator input or observation drift')
            match = observation(z)==z['opened']
            stage = 'matched observation' if match else 'different observation'
            yield s['trial'],dict(tool='VCS',stage=stage,file=name+'/industrial.jsonl',index=i)


if __name__=='__main__':
    from argparse import ArgumentParser
    from collections import Counter
    from .coverage import read
    p = ArgumentParser(description=__doc__)
    p.add_argument('ledger',type=Path)
    p.add_argument('--prefix',type=Path)
    args = p.parse_args()
    print(Counter(j['stage'] for _,j in links(list(read(args.ledger)),True,args.prefix)))
