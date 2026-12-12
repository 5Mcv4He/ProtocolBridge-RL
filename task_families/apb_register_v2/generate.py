"""Reuse the v1 engineering contract, introduce a separately bound checker.

No historical package is edited. Canonical regeneration verifies the complete
material set, including dependencies omitted by an untrusted manifest.
"""
import argparse, hashlib, json, tempfile
from pathlib import Path
from task_families.apb_register_v1 import generate as base
from task_families.apb_register_v1.contract import validate

ROOT=Path(__file__).resolve().parents[2]
VERSION='apb-register-verifier-v2'
DEPENDENCIES=tuple('task_families/apb_register_v1/'+n for n in
    ('__init__.py','contract.py','generate.py','verification.py','results.py','tb.sv.in'))+tuple(
    'task_families/apb_register_v2/'+n for n in ('__init__.py','generate.py','campaign.py','results.py','tb.sv.in'))

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):Path(p).write_text(json.dumps(v,indent=2)+'\n')

def state_output(c):
    s=base.rtl(c,packed=True)
    anchor='pready=rst_n && psel && penable && (waits>=%d);'%c['wait_cycles']
    if c['wait_cycles']:
        # Ready is a function of registered wait state; reset need not be
        # combinationally connected to the output. Completion clears waits.
        return s.replace(anchor,'pready=(waits>=%d);'%c['wait_cycles'])
    # Zero-wait Access still needs combinational phase qualification. A
    # separately reset state bit replaces the direct reset-to-output gate.
    s=s.replace('integer waits;','integer waits;\nlogic reset_armed;\nalways_ff @(posedge clk) reset_armed <= rst_n;')
    return s.replace(anchor,'pready=reset_armed && psel && penable;')

def generate(c,out):
    validate(c);out=Path(out);base.generate(c,out)
    (out/'verification/tb.sv').write_bytes(Path(__file__).with_name('tb.sv.in').read_bytes())
    (out/'fixtures/reference_state_output.sv').write_text(state_output(c))
    ref=base.rtl(c)
    anchor='pready=rst_n && psel && penable && (waits>=%d);'%c['wait_cycles']
    for name,expr in [('ready_in_reset',"(!rst_n) || (psel && penable && (waits>=%d))"%c['wait_cycles']),
                      ('always_ready',"1'b1")]:
        (out/('fixtures/bad_'+name+'.sv')).write_text(ref.replace(anchor,'pready='+expr+';'))
    meta=json.loads((out/'task.json').read_text());meta['verifier_version']=VERSION
    meta['references'].append('fixtures/reference_state_output.sv')
    meta['negative_controls']+=['fixtures/bad_ready_in_reset.sv','fixtures/bad_always_ready.sv']
    save(out/'task.json',meta)
    obligations=json.loads((out/'obligations.json').read_text())
    obligations.append(dict(id='RESET_OBSERVATION',kind='verifier_validity',witness='Accept state-driven outputs after synchronous reset; reject persistent incorrect reset outputs; active transfers retain pre-update sampling'))
    save(out/'obligations.json',obligations)
    m=dict(schema='apb-register-materials-v2',task_id=c['task_id'],family=meta['family'],verifier_version=VERSION,
        files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file() and p.name!='manifest.json'},
        source_dependencies={n:sha(ROOT/n) for n in DEPENDENCIES},industrial_admission=False)
    save(out/'manifest.json',m);return m

def inputs(package):
    package=Path(package).resolve()
    if any(p.is_symlink() for p in package.rglob('*')):raise ValueError('Symlinked material forbidden')
    c=validate(json.loads((package/'contract.json').read_text()))
    with tempfile.TemporaryDirectory() as d:
        generated=Path(d)/'materials';generate(c,generated)
        expected={str(p.relative_to(generated)):p.read_bytes() for p in generated.rglob('*') if p.is_file()}
        actual={str(p.relative_to(package)):p.read_bytes() for p in package.rglob('*') if p.is_file()}
        if actual!=expected:raise ValueError('Incomplete or noncanonical source-bound materials')
    return c,json.loads((package/'task.json').read_text())

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('contract');p.add_argument('out');a=p.parse_args()
    print(json.dumps(generate(json.loads(Path(a.contract).read_text()),a.out),indent=2))
