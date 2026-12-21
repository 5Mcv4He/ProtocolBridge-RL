"""Recheck the renewed APB design population on a separate public pin schedule."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from .coverage import ROOT, require, freeze, read, digest
from .material import cases


def submissions():
    root = ROOT/'material'
    index = root/'index.jsonl'
    require(digest(index)=='6bd8aa2f4b2877b03580b2a92f32947b84b7a1b750a71ee29c156617879c0790',
            'Unrecognized material panel')
    tasks = {x['task_id']:x for x in cases().values() if x['family']=='apb-register-contract-v1'}
    seen = set()
    skipped = set()
    for entry in read(index):
        base = root/entry['batch']
        seal = base/'seal.json'
        path = base/'records.jsonl'
        require(digest(seal)==entry['seal'] and digest(path)==json.loads(seal.read_text())['evidence'],
                'Unbound APB record file')
        for d in read(path):
            s,a = d['slot'],d['audit']
            task = s['task']
            if task not in tasks:
                continue
            if not a['submitted']:
                require(a['reward'] is None and 'submission' not in d,'Unexpected missing submission')
                skipped.add(s['trial'])
                continue
            spec,src = d['initial']['spec.md'],d['submission']
            require(fingerprint(spec)==s['spec']==tasks[task]['spec'] and a['submitted']
                    and fingerprint(src)==a['source']==d['terminal']['source_sha256']
                    and s['trial'] not in seen, 'Unbound model output')
            seen.add(s['trial'])
            yield task,spec,s['trial'],src,a['reward']
    require(len(tasks)==22 and len(seen)==43 and len(skipped)==1 and not skipped & seen,'Missing APB design')


def edits(trial,src):
    """Post hoc single-factor changes, never treated as agent actions."""
    if trial.startswith('material46-1-'):
        start = "access_active <= 1'b1;\n          wait_count    <= 2'd0;"
        require(src.count(start)==1,'Ambiguous start of wait interval')
        yield 'count_first_wait',src.replace(start,start.replace("2'd0","2'd1"))
    else:
        wrong = 'if (pstrb[2]) reg0[23:16] <= pwdata[23:16];'
        right = 'if (pstrb[1]) reg0[15:8] <= pwdata[15:8];'
        require(src.count(wrong)==1 and right not in src,'Ambiguous lane selection')
        yield 'protect_reserved_only',src.replace(wrong,'')
        yield 'add_writable_only',src.replace(wrong,right+'\n              '+wrong)
        yield 'replace_lane',src.replace(wrong,right)


def review(prefix):
    prepared = {}
    for task,spec,trial,src,reward in submissions():
        samples = []
        if task not in prepared:
            mat,controls,policy = challenge.assemble(dict(task=task,file='bridge.sv'),spec)
            prepared[task] = mat,policy
            samples.extend((name,code,None) for name,code in controls.items())
        mat,policy = prepared[task]
        for name,code,original in [*samples,(trial,src,reward)]:
            require(not policy(code),'Recheck source rejected')
            result = observation(challenge.simulate(prefix,mat,code))
            require(result['status'] in ('pass','counterexample'),'Unresolved APB execution')
            if name!=trial:
                expected = {'reference':'pass','alternate':'pass','no_wait':'ready',
                            'no_error':'response'}.get(name,'readback')
                require(result.get('check',result['status'])==expected,'Unexpected control symptom')
            yield dict(task=task,case=name,model=name==trial,source=fingerprint(code),
                       bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),length=mat[2],
                       original=original,**result)

        if task=='apb_register_r1_w1c_peers_wait2_v1':
            for action,changed in edits(trial,src):
                require(not policy(changed),'Edit outside source policy')
                result = observation(challenge.simulate(prefix,mat,changed))
                require(result['status'] in ('pass','counterexample'),'Unresolved edit')
                yield dict(task=task,case=action,model=False,research_parent=trial,
                           source=fingerprint(changed),bench=fingerprint(mat[0]),
                           vectors=fingerprint(mat[1]),length=mat[2],original=None,**result)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    rows = list(review(args.prefix))
    print(Counter((z['model'],z['original'],z.get('check',z['status'])) for z in rows))
    print(freeze(args.out,rows))
