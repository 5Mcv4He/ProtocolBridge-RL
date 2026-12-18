"""Trusted binding for the open-simulator research profile."""
from pathlib import Path

from research.phase_ii import intervention as v
from research.phase_ii.audit import require
from .generate import Cell
from .verify import BANK, judge


def stable(r):
    row = dict(r)
    if 'observation' in row:
        row['observation'] = {k:z for k,z in row['observation'].items()
                              if k not in ('compile_s','simulation_s')}
    return row


class Grader:
    def __init__(self, cell: Cell, prefix=None):
        self.cell = cell
        self.prefix = prefix
        self.source = {p.name:v.sha(p) for p in Path(__file__).parent.glob('*.py')}
        self.bank = v.sha(BANK)

    def evaluate(self, path, role):
        require(v.sha(BANK)==self.bank and self.source==
                {p.name:v.sha(p) for p in Path(__file__).parent.glob('*.py')}, 'Resource drift')
        raw = path.read_bytes()
        r = judge(self.cell, raw, role, self.prefix)
        return dict(r, task_id=self.cell.name, source_sha256=v.sha(path), evaluation_role=role,
                    method='sampled-cell-v1', bank=self.bank, verifier=self.source)

    def grade(self, path, dest, role):
        dest.mkdir()
        copy = dest/'decision.json'
        copy.write_bytes(path.read_bytes())
        result = self.evaluate(copy, role)
        v.save(dest/'result.json', result)
        return result

    def replay(self, dest, role, source):
        recorded = v.read(dest/'result.json')
        require(recorded['source_sha256']==source and
                stable(recorded)==stable(self.evaluate(dest/'decision.json',role)),
                'Changed evaluation')
        return recorded
