"""Regrade frozen diagnostic pairs, then derive public differential pin questions.

Set IV to the Icarus prefix. The JSON report contains no terminal stimuli.
Pass questions(report) to a consumer and send only item['public'] to a solver.
The derived items inherit previously observed sources. Never use as new holdout
or training data. The target is an observation, not a judgement of correctness.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
from random import Random
import re

from research.phase_ii.challenge import simulate
from research.phase_vi.assets import pin, require
from research.phase_vi.pipeline import write
from research.phase_vii.generalization import handoff as h, handoff_grade as grade, whole
from task_families.transaction_paths.score import slices
from . import mining

VERSION = 'paired-pins-v1'


def jobs():
    """One job per exact unordered pair of delivered modules. Keep all receipts."""
    records = list(mining.handoff())
    lookup = {(r['run'], r['id']): r for r in records}
    tasks = {(k, t['id']): t for k in ('historical', 'blind', 'camouflage', 'replica')
             for t in h.tasks(k)}
    groups = {}
    for item in mining.pairs(records):
        (run, case, good), (_, _, bad) = item['receipts']
        study = lookup[run, case]['study']
        if study == 'closing':
            panel = 'replica' if item['split_group'] == 'alarm' else 'blind'
            case = case.rsplit('/', 1)[0]
        else:
            panel = mining.STUDIES[study][0]
        task = tasks[panel, case]
        sources = {}
        for answer, sha in zip(('chosen', 'rejected'), (good, bad)):
            clean = grade.unwrap(item[answer])
            src = grade.revision(task, clean, item['mode'])
            require(pin(src) == sha and grade.scope(task, clean, item['mode']), 'Revision drift')
            sources[sha] = src
        key = tuple(sorted(sources))
        # Camouflage changes the faulty draft only, not the frozen oracle.
        ident = dict(panel='blind' if panel == 'camouflage' else panel,
                     obj=task['obj'], version=task['version'], good=good, bad=bad)
        job = groups.setdefault(key, dict(contract=ident, sources=sources, parents=[]))
        require(job['contract'] == ident, 'Shared pair requires separate contracts')
        job['parents'].append(dict(question=item['question'], damaged=item['damaged'],
                                   receipts=item['receipts']))
    for key, job in sorted(groups.items()):
        yield dict(job, id=pin(VERSION + ''.join(key)), order=list(key))


def public_drives(panel, obj):
    """Pack public drivers only, MSB first. Never derive a prefix from a private test."""
    if panel == 'historical':
        g = h.historical()[obj][1]
        c = g.c
        _, packed, size = g.steps.material(c, 'public')
        rows = [row[:sum(w for w, _ in c.inputs)] for row in packed.splitlines()]
        require(len(rows) == size and not c.observer and rows[0][0] == '1', 'Driver mismatch')
        return c.inputs, c.outputs, 'before', rows
    rng = Random(81803)
    rows = []
    for _ in range(16):
        rows.append('1' + '0' * 16)
        rows.extend('0' + format(rng.randrange(65536), '016b') for _ in range(32))
    return [(1, 'rst'), (16, 'd')], [(16, 'y')], 'after', rows


def bench(inputs, outputs, phase, n):
    """Observe A and B in lockstep without passing any expected values to the bench."""
    width = sum(w for w, _ in inputs)
    out = sum(w for w, _ in outputs)
    def ports(name):
        return ', '.join(['clk', *slices('d', inputs), *slices(name, outputs)])
    tick = '#1 clk=1; #4;'
    return f"""module monitor;
reg clk=0;
reg [{width-1}:0] rows[0:{n-1}], d;
wire [{out-1}:0] a,b;
A lhs({ports('a')});
B rhs({ports('b')});
integer i;
initial begin
 $readmemb("input.mem", rows);
 for(i=0; i<{n}; i=i+1) begin
  #1 d=rows[i]; #3;
  {tick if phase == 'after' else ''}
  if ((^a === 1'bx) || (^b === 1'bx)) begin
   $display("DIFF %0d unknown 0 1",i); $finish;
  end
  if (a !== b) begin
   $display("DIFF %0d pins %b %b",i,a,b); $finish;
  end
  {tick if phase == 'before' else ''}
  clk=0; #1;
 end
 $display("COMPLETE {n}"); $finish;
end
endmodule
"""


def compare(job):
    ident = job['contract']
    inputs, outputs, phase, rows = public_drives(ident['panel'], ident['obj'])
    source = []
    for letter, sha in zip('AB', job['order'], strict=True):
        rtl = whole.ports.strip_comments(job['sources'][sha])
        rtl, n = re.subn(r'\bmodule\s+target\b', 'module ' + letter, rtl)
        require(n == 1, 'Unexpected module')
        source.append(rtl)
    tb = bench(inputs, outputs, phase, len(rows))
    result = simulate(Path(os.environ['IV']), (tb, '\n'.join(rows)+'\n', len(rows)),
                      '\n'.join(source))
    require(result['status'] in ('pass', 'counterexample'), 'Inconclusive public simulation')
    if result['status'] == 'pass':
        return dict(status='no_public_witness')
    if result['check'] == 'unknown':
        return dict(status='unknown_output')
    require(result['check'] == 'pins', 'Unknown observation')
    return dict(status='distinguished', edge=result['index']+1,
                a=result['expected'], b=result['actual'])


def question(job, witness):
    ident = job['contract']
    inputs, outputs, phase, rows = public_drives(ident['panel'], ident['obj'])
    edge = witness['edge']
    width = sum(w for w, _ in outputs)
    a, b = witness['a'], witness['b']
    require(1 <= edge <= len(rows) and a != b and
            all(len(s) == width and set(s) <= {'0', '1'} for s in (a, b)), 'Invalid witness')
    # Conceal the exact first mismatch by padding to a public block boundary.
    length = min(len(rows), ((edge+15)//16)*16)
    public = dict(modules={k: job['sources'][sha] for k, sha in zip('AB', job['order'], strict=True)},
                  inputs=inputs, outputs=outputs, events=rows[:length],
                  instruction=f'Drive one row before each rising edge, starting at edge 1. '
                  f'Sample settled outputs {phase} that edge. Fields are [width,name], MSB first. '
                  'Return the first difference as decimal_edge binary_A binary_B with full widths.')
    return dict(id=job['id'], role='diagnostic_only', parent=ident['obj'],
                public=public, target=f'{edge} {a} {b}')


def reward(item, answer):
    return int(isinstance(answer, str) and answer.strip() == item['target'])


def receipt(job, witness):
    data = dict(id=job['id'], contract=job['contract'], parents=job['parents'], witness=witness)
    if witness['status'] == 'distinguished':
        data['task'] = pin(json.dumps(question(job, witness), sort_keys=True))
    return data


def questions(report):
    """Rebuild tasks from a locally verified report. Exclude unresolved cases."""
    require(report['version'] == VERSION, 'Incompatible version')
    for job, row in zip(jobs(), report['rows'], strict=True):
        require(row == receipt(job, row['witness']), 'Question drift')
        if 'task' in row:
            yield question(job, row['witness'])


def report():
    rows = []
    tested = set()
    for job in jobs():
        c = job['contract']
        for role in ('good', 'bad'):
            verdict = h.verify(c['panel'], c['obj'], c['version'], job['sources'][c[role]])
            expected = 'pass' if role == 'good' else (
                'transition_mismatch/transition_mismatch' if c['panel'] == 'historical' else 'mismatch')
            require(verdict['category'] == expected, 'Frozen grade changed for ' + job['id'])
            tested.add((c['panel'], c['obj'], c['version'], c[role]))
        rows.append(receipt(job, compare(job)))
    return dict(version=VERSION, pairs=sum(len(x['parents']) for x in rows),
                checked_contract_modules=len(tested), distinct_pairs=len(rows),
                by_object=Counter(x['contract']['obj'] for x in rows),
                counts=Counter(x['witness']['status'] for x in rows), rows=rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('path', type=Path)
    path = p.parse_args().path
    result = report()
    write(path, result)
    print(json.dumps({k:v for k,v in result.items() if k != 'rows'}, sort_keys=True))
