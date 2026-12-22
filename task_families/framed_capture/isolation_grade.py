"""Grade shared stereo calibration waveforms against the eight RTL receivers."""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from research.phase_ii.audit import require, fingerprint
from task_families.production_test import verify as base
from . import isolation as design


def hardware(words,style,swap=None):
    lanes = design.DEVICES
    inputs, outputs = lanes[0].inputs,lanes[0].outputs
    answer = [(w, f'q{i}_{k}') for i in range(len(lanes)) for w,k in outputs]
    io = SimpleNamespace(observer=False,inputs=inputs,outputs=answer)
    seq, want = [], []
    for word in words:
        ticks,models = design.observe(word)
        seq.extend(ticks)
        want.extend(sum(row,()) for row in zip(*models,strict=True))
    decl = design.design.decl
    wires = ['input clk']+[decl('input',w,k) for w,k in inputs]+[decl('output',w,k) for w,k in answer]
    tops, calls = [], []
    for i,d in enumerate(lanes):
        tops.append(d.source(style).replace('module target(',f'module lane{i}('))
        ports = ['clk']+[k for w,k in inputs]+[f'q{i}_{k}' for w,k in outputs]
        j = swap[1] if swap and i==swap[0] else i
        calls.append(f'lane{j} u{i}('+','.join(ports)+');')
    rtl = '\n'.join(tops+['module target('+','.join(wires)+');',*calls,'endmodule',''])
    return base.edge_audit.separate(base.packer.pack(io,seq,want,1)),rtl


def parse(raw):
    if len(raw)>128 or not raw.isascii():
        return None
    try:
        x = json.loads(raw.decode('ascii'))
    except ValueError:
        return None
    if (isinstance(x,list) and len(x)==5 and all(type(y) is int for y in x)
            and all(7<=y<=9 for y in x[:4]) and 0<=x[4]<=7):
        return tuple(x)


def diagnose(job,word):
    result = design.partition(word)
    require(result==design.arithmetic(word), 'Alignment predictions disagree')
    if result!=job:
        return 'incorrect_partition'
    if word not in design.solutions(job):
        return 'nonminimal'
    return 'pass'


class Grade(base.Grade):
    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        files = [Path(m.__file__) for m in (design,design.design,design.score,base,base.session,
                                           base.fields,base.packer,base.edge_audit,base.challenge)]
        files.extend([Path(__file__),Path(base.fields.__file__).with_name('monitor.sv')])
        return {str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in files}

    def evaluate(self,path,role):
        require(self.files==self.identity() and role in ('public','terminal','heldout'),'Verifier drift')
        raw = path.read_bytes()
        rec = dict(task_id=self.c.name,source_sha256=sha256(raw).hexdigest(),verifier=self.files,
                   evaluation_role=role,method='stereo-isolation-v1')
        word = parse(raw)
        if word is None:
            return dict(rec,reward=None,category='invalid_submission',verification_complete=False)
        verdict = diagnose(self.c,word)
        mat,rtl = hardware([word],'forward' if role=='public' else 'reverse')
        result = base.simulate(mat,rtl,self.prefix)
        require(path.read_bytes()==raw,'Changed stimulus')
        passed = verdict=='pass'
        public = 'insufficient_detection' if role=='public' and not passed else verdict
        return dict(rec,reward=int(passed),category=public,verification_complete=passed,
                    observation=result,vectors=fingerprint(mat[1]),bench=fingerprint(mat[0]),
                    emitted=fingerprint(rtl))
