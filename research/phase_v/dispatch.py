"""Diagnose all missing public test receipts independently of any training split."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import re
import subprocess

from research.phase_ii import challenge
from verification_components.rtl_interface_v1 import ports
from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze,require
from . import consume,release,workbench


def interruptions(root):
    for r in consume.rows(root/'revised',release.CURRENT,phase='V'):
        if r['reviewed']:
            continue
        doc = release.trace(root,r['trial'])['transcript']
        a = doc['interruption']
        trace = doc['trace']
        require(a['action']==len(trace) and trace[-1]['action']['tool']=='test'
                and r['reward'] is None and not r['submitted'],'Unknown termination')
        raw = doc['initial']['target.sv']
        for step in trace:
            if step['executed'] and step['action']['tool']=='edit':
                raw = step['action']['content']
        require(fingerprint(raw)==a['source'] and '$' not in raw and '`' not in raw,'Invalid edit')
        bank = workbench.BANKS[r['component']]
        obj = next(p for i,s,p in bank.catalog() if i['config']==r['config'])
        yield r['trial'],bank,obj,raw


def assess(root,iv,vl,yosys,intervention=False):
    for trial,b,p,text in interruptions(root):
        if intervention:
            text = perturb(trial,text)
        g = b.engine.Grade(p,iv)
        with TemporaryDirectory() as td:
            f = Path(td)/'unit.sv'
            f.write_bytes(text.encode())
            src = ports.strip_comments(text)
            if b.stem=='radio':
                require(not any(b.engine.campaign.source_policy(x) for x in (text,src)),'Radio policy')
                material = b.engine.design.material(p,'public')
            else:
                require(not g.policy(text),'Source policy')
                material = g.steps.material(p,'public')
            result = challenge.simulate(iv,material,src)['status']
            query = 'read_verilog -sv unit.sv; hierarchy -auto-top; proc; opt; scc'
            x = subprocess.run([yosys.resolve(),'-Q','-T','-p',query],cwd=td,text=True,timeout=60,
                               capture_output=True,check=True)
            count = re.findall(r'^Found (\d+) SCCs\.$',x.stdout,re.M)
            require(len(count)==1,'Unknown SCC response')
            lint = subprocess.run([vl.resolve()/'bin/verilator_bin','--lint-only','-Wall','-Wno-fatal','unit.sv'],
                                  env={'PATH':os.defpath,'VERILATOR_ROOT':str(vl.resolve()/'share/verilator')},
                                  text=True,cwd=td,capture_output=True,timeout=30)
            codes = sorted(set(re.findall(r'%(?:Warning|Error)-([A-Z0-9_]+)',lint.stderr)))
            require(lint.returncode==0 or codes,'Lint infrastructure failure')
        yield dict(trial=trial,intervention=intervention,source=fingerprint(text),task=p.name,public_replay=result,original_reward=None,
                   loop_components=int(count[0]),lint_exit=lint.returncode,lint_categories=codes)


def perturb(trial,text):
    # Single-variable interventions for diagnosis only. No revised reward.
    old,new = {
        'radio-round1-005':('logic [3:0] i;', 'logic [4:0] i;'),
        'radio-round3-001':('logic i;', 'logic [5:0] i;'),
        'frames-round1-032':('stored_valid && !do_commit;', 'stored_valid;'),
        'vstd-4-v-6a84431f05de3b':('always_comb begin','always @* begin'),
    }[trial]
    require(text.count(old)==(3 if old.startswith('always') else 1),'Unexpected intervention')
    return text.replace(old,new)


def separate_router(root,iv):
    """Move look-ahead to its own process. Keep every assignment and operator."""
    trial = 'vstd-4-v-6a84431f05de3b'
    doc = release.trace(root,trial)['transcript']
    text = [x['action']['content'] for x in doc['trace'] if x['executed'] and x['action']['tool']=='edit'][-1]
    require(fingerprint(text)=='eb2b4b37d38a27b3ebf42fee3a6fb49d5bc6552b4dfb5daa18e8be8b549129f8',
            'Wrong routing draft')
    bank = workbench.BANKS['paths']
    obj = next(p for i,s,p in bank.catalog() if p.name==doc['slot']['task'])
    mat = bank.engine.Grade(obj,iv).steps.material(obj,'public')
    for marker in ('level_after = count_after;', 'select1_after = request[1] && ((!request[0]) || preferred_after);'):
        require(text.count(marker)==1,'Unknown split')
        code = text.replace(marker,'end\nalways_comb begin\n    '+marker)
        require(not bank.engine.Grade(obj,iv).policy(code),'Unapproved change')
        result = challenge.simulate(iv,mat,ports.strip_comments(code))
        yield dict(trial=trial,marker=marker,source=fingerprint(code),public_replay=result['status'],
                   samples=mat[2],original_reward=None)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for k in ('root','iv','vl','yosys','out'):
        cli.add_argument(k,type=Path)
    cli.add_argument('--intervention',action='store_true')
    a = cli.parse_args()
    print(freeze(a.out,assess(a.root,a.iv,a.vl,a.yosys,a.intervention)))
