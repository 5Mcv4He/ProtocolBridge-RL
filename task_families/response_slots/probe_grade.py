"""Cross-check a submitted command stream on four independently instantiated RTL endpoints."""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from research.phase_ii.audit import require, fingerprint
from task_families.production_test import verify as base
from . import probes as design, enumerate_probes as search


def hardware(family, words, structure='positive', substitute=None):
    lanes = design.devices(family)
    inputs = lanes[0].inputs
    outs = lanes[0].outputs
    answer = [(w, f'q{i}_{k}') for i in range(4) for w,k in outs]
    io = SimpleNamespace(observer=False, inputs=inputs, outputs=answer)
    seq, want = [], []
    for word in words:
        ticks, models = design.observe(family, word)
        seq.extend(ticks)
        want.extend(sum(group, ()) for group in zip(*models, strict=True))
    packed = base.packer.pack(io,seq,want,1)
    modules = []
    wires = ['input clk'] + [design.design.decl('input',w,k) for w,k in inputs]
    wires += [design.design.decl('output',w,k) for w,k in answer]
    calls = []
    for i, endpoint in enumerate(lanes):
        src = endpoint.source(structure)
        modules.append(src.replace('module target(', f'module dut{i}('))
        ports = ['clk'] + [k for w,k in inputs] + [f'q{i}_{k}' for w,k in outs]
        lane = substitute[1] if substitute and i==substitute[0] else i
        calls.append(f"dut{lane} u{i}("+','.join(ports)+');')
    rtl = ''.join(modules)+'\nmodule target('+','.join(wires)+');\n'+'\n'.join(calls)+'\nendmodule\n'
    return base.edge_audit.separate(packed), rtl


def parse(family, raw):
    if len(raw) > 256 or not raw.isascii():
        return None
    try:
        program = json.loads(raw.decode('ascii'))
    except ValueError:
        return None
    if (not isinstance(program,list) or not 1 <= len(program) <= design.LIMIT[family]
            or not all(op in design.OPS[family] for op in program)):
        return None
    return tuple(program)


def diagnose(job, program):
    observed = design.evaluate(job.base, program)
    if observed is None:
        return 'illegal_schedule'
    if job.overlap and set(program[:2]) != {'A','B'}:
        return 'missing_overlap'
    if observed != design.expected(job.goal):
        return 'incorrect_partition'
    if len(program) > len(search.solutions(job)[0]):
        return 'nonminimal'
    return 'pass'


class Grade(base.Grade):
    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        paths = [Path(m.__file__) for m in (design, design.design, design.score, search,
                 base, base.session, base.packer, base.fields, base.edge_audit, base.challenge)]
        paths.extend([Path(__file__), Path(base.fields.__file__).with_name('monitor.sv')])
        return {str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in paths}

    def evaluate(self, path, role):
        require(self.files == self.identity() and role in ('public','terminal','heldout'), 'Verifier drift')
        raw = path.read_bytes()
        rec = dict(task_id=self.c.name, source_sha256=sha256(raw).hexdigest(), verifier=self.files,
                   evaluation_role=role, method='response-probe-v1')
        ops = parse(self.c.base,raw)
        if not ops:
            return dict(rec,reward=None,category='invalid_submission',verification_complete=False)
        status = diagnose(self.c, ops)
        require((status=='pass') == (ops in search.solutions(self.c)), 'Rule engines disagree')
        structure = 'positive' if role=='public' else 'negative'
        mat, rtl = hardware(self.c.base, [ops], structure)
        result = base.simulate(mat,rtl,self.prefix)
        require(raw == path.read_bytes(), 'Changed program')
        # The frozen agent protocol treats unknown public failures as infrastructure loss.
        category = 'insufficient_detection' if role=='public' and status!='pass' else status
        return dict(rec,reward=int(status=='pass'),category=category,verification_complete=status=='pass',
                    observation=result, vectors=fingerprint(mat[1]),bench=fingerprint(mat[0]),
                    emitted=fingerprint(rtl))
