"""Independent review of LIN controller contracts, controls and model sessions."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from task_families.lin_service import contract, generate, verify, controls, logic
from . import exchange
from .receiver import ROOT
from .exchange import require, v, fingerprint


def check(simulate=False,prefix=None):
    base = ROOT/'service-controls.jsonl'
    logs = [json.loads(line) for line in base.read_text().splitlines()]
    queue = [(c,label,role) for c in contract.family() for label in controls.GOOD+controls.BAD
             for role in ('public','terminal','heldout')]
    require(len(logs)==len(queue),'Control count drift')
    with TemporaryDirectory() as tmp:
        for (c,label,role),r in zip(queue,logs):
            count = len(generate.directed(c,label))
            program = controls.program(c,label)
            require(r.pop('failing')==count and r.pop('label')==label and r['task_id']==c.name and
                    r['verifier']==verify.identity() and r['source_sha256']==fingerprint(program)
                    and r['evaluation_role']==role and r['reward']==int(count==0)
                    and r['bench']==fingerprint(verify.material(c,role)[0]),'Unbound control')
            obs = r['observation']
            require(obs['status']==('counterexample' if count else 'pass')
                    and (obs['check']=='decision' and obs['actual']!=obs['expected']
                         if count else obs['observations']==256),'Unrelated detection')
            if simulate:
                f = Path(tmp)/'policy.sv'
                f.write_bytes(program.encode())
                new = verify.Grader(c,prefix).evaluate(f,role)
                require(verify.stable(new)==verify.stable(r),'Control execution changed')
    return len(logs)


def bad(c,text):
    try:
        return set(verify.errors(c,text.encode()))
    except logic.Invalid:
        return None


def analyze(data):
    row = exchange.replay(data)
    c = contract.Contract(row['kind'],row['variant'])
    text = controls.program(c,row['origin'])
    require(data['initial']=={'policy.sv':text,'spec.md':c.spec()},'Wrong initial material')
    original = bad(c,text)
    require(original,'Missing witness')
    invalid = 0
    for step in data['trace']:
        if not step['executed']:
            continue
        a = step['action']
        if a['tool']=='edit':
            text = a['content']
        if a['tool']=='test':
            diff = bad(c,text)
            invalid += diff is None
            require(step['observation']['status']==(
                'INVALID' if diff is None else 'FAIL' if diff else 'PASS'),'Wrong observation')
    final = bad(c,text) if row['submitted'] else None
    require(row['reward']==(None if final is None else int(not final)),'Wrong delivery')
    return dict(row,initial_mismatches=len(original),invalid_tests=invalid,
                remaining=None if final is None else len(final),
                introduced=None if final is None else len(final-original),
                preserved_fixes=None if final is None else len(original-final))


def audit(folder,slots):
    require({s['trial'] for s in slots}=={f.stem for f in folder.glob('*.json')},'Missing trials')
    seen = set()
    for slot in slots:
        data = v.read(folder/(slot['trial']+'.json'))
        require(slot==data['slot'],'Assignment drift')
        for call in data['calls']:
            key = call['response']['id']
            require(key not in seen,'Reused response')
            seen.add(key)
        yield analyze(data)


def summary(rows):
    sums = {k:round(sum(r[k] for r in rows),3) for k in
            ('starts','submitted','submitted_untested','tests','invalid_tests',
             'repair_opportunity_chain','requests','tokens','cache_tokens','seconds','grade_seconds')}
    return dict(sums,success=sum(r['reward']==1 for r in rows),
                failure=sum(r['reward']==0 for r in rows),null=sum(r['reward'] is None for r in rows))



def verify_capture(simulate=False,prefix=None):
    """Recreate the publisher projection, never the private bus payload."""
    from . import lin, service_capture as capture
    frames = []
    for i,owner in enumerate(v.read(ROOT/'lin.json')['publisher']):
        payload = bytes([i+17])*(i+1)
        frames.append(lin.Frame(i,owner,payload,lin.enhanced(lin.protected(i),payload)))
    records = [json.loads(line) for line in (ROOT/'service-replay.jsonl').read_text().splitlines()]
    index = 0
    misses = []
    for crossed in (False,True):
        missed = []
        for c in contract.family():
            rows = list((capture.crossed if crossed else capture.service_rows)(c,frames))
            require(len(set(rows))==(128 if crossed else 32),'Wrong projection')
            words = ''.join(f'{(verify.code(b)<<3)+verify.code(c.expected(b)):03x}\n' for b in rows)
            for label in controls.GOOD+controls.BAD:
                text = controls.program(c,label)
                rtl = verify.circuit(c,logic.parse(text.encode(),c.inputs,c.outputs))
                record = records[index]
                index += 1
                require(record['contract']==c.name and record['control']==label and
                        record['rtl']==fingerprint(rtl) and record['vectors']==fingerprint(words)
                        and record['steps']==len(rows) and record['distinct']==len(set(rows)),
                        'Unmatched service replay')
                errors = verify.errors(c,text.encode())
                first = next((j for j,b in enumerate(rows) if verify.code(b) in errors),None)
                expected = dict(status='pass',observations=len(rows))
                if first is not None:
                    want,got = errors[verify.code(rows[first])]
                    expected = dict(status='counterexample',index=first,check='service',
                                    expected=str(verify.code(want)),actual=str(verify.code(got)))
                elif label in controls.BAD:
                    missed.append((c.name,label))
                require(verify.stable(record)['observation']==expected,'Unrelated challenge')
                if simulate:
                    new = capture.replay(c,frames,label,prefix,independent=crossed)
                    require(verify.stable(new)==verify.stable(record),'Different simulator result')
        misses.append(missed)
    require(len(records)==index,'Extra replay')
    return misses


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    opt = parser.parse_args()
    print('controls',check(opt.simulate,opt.prefix))
    print('misses',verify_capture(opt.simulate,opt.prefix))
    for variant in (0,1):
        folder = ROOT/f'service{variant}'
        if folder.is_dir():
            print(folder.name,summary(list(audit(folder,list(generate.allocation(variant))))))
