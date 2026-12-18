"""Select and replay pin-level counterexamples with the corresponding legal controls.

Compiles only regenerated controls and source-bound historical counterexamples,
never arbitrary caller input. No public feedback or qualification is issued.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path

from . import rebuild_router as rebuild, response_edge as edge, setup_ready as setup
from .exchange import fingerprint, require, v
from .receiver import ROOT

# Shared obligations, with family-specific triggers and independent monitors.
OWNERSHIP = {
    'late_data':'accepted_payload', 'late_lanes':'accepted_mask',
    'retain_w':'partial_reset', 'bad_reset_half':'partial_reset',
    'setup_read':'completion_data', 'setup_error':'completion_error',
    'wait_drift':'wait_stability', 'bad_wrong_ready':'selected_ready',
    'bad_wrong_error_mux':'selected_error', 'bad_wrong_read_mux':'selected_data',
    'bad_wrong_read_response':'response_owner', 'bad_wrong_write_response':'response_owner',
    'bad_independent_handshake':'independent_halves',
}


def observation(z):
    return {k:z[k] for k in ('status','check','index','expected','actual','observations') if k in z}


@dataclass
class Probe:
    task: str
    schedule: str
    name: str
    obligation: str
    source: str
    drive: tuple
    result: dict
    evidence: str
    origin: str = 'control'

    def summary(self):
        return dict(task=self.task,schedule=self.schedule,name=self.name,obligation=self.obligation,
                    source=fingerprint(self.source),bench=fingerprint(self.drive[0]),
                    vectors=fingerprint(self.drive[1]),inputs=self.drive[2],origin=self.origin,
                    observed=self.result,evidence=self.evidence)

    def run(self,prefix):
        result = edge.simulate(prefix,self.drive,self.source)
        require(observation(result)==self.result,'Unexpected first observation')
        return dict(compile_s=result['compile_s'],simulation_s=result['simulation_s'])


def axi(packages):
    history = rebuild.originals()
    for _,c,plan in rebuild.recipes():
        task = c['task_id']
        for z,src,drive in rebuild.cases(packages/task/'package',task,plan,history):
            name = z['case']
            original = name in history
            if original:
                # A manifestation is not a diagnosis of the author's implementation.
                code = 'historical_false_positive'
            elif name in rebuild.router.half_reset.LEGAL:
                code = 'legal'
            else:
                code = OWNERSHIP.get(name,name.removeprefix('bad_'))
            yield Probe(task,z['mode'],name,code,src,drive,observation(z['icarus']),
                        z['mode']+'.json','historical' if original else 'control')


def records(file):
    return [json.loads(line) for line in (ROOT/file).read_text().splitlines()]


def ahb():
    rows = records('response-edge.jsonl')
    edge.check(rows)
    for j,z in zip(edge.jobs(),rows,strict=True):
        if j[6] and j[3]=='opposite':
            yield Probe(j[0],'opposite',j[2],'legal' if j[2] in setup.GOOD else 'completion_error',
                        j[5],j[4],observation(z),'response-edge.jsonl')
    full,slots = records('setup-ready.jsonl'),records('setup-isolated.jsonl')
    setup.review(full,slots)
    # Remove internal responder contamination before naming an external trigger.
    for subset,jobs,items in [(False,setup.jobs(),full),(True,setup.isolated(full),slots)]:
        for j,z in zip(jobs,items,strict=True):
            if not j[6] or j[1]!=subset:
                continue
            effect = setup.classify(j,z,subset)
            if effect=='inactive':
                continue
            code = dict(legal='legal',skip='premature_completion',hole='default_response',
                        read='completion_data',error='completion_error')[effect]
            file = 'setup-isolated.jsonl' if subset else 'setup-ready.jsonl'
            yield Probe(j[0],f'ready_{j[3]}',j[2],code,j[5],j[4],observation(z),file)


def select(items,task=None,obligation=None):
    """A negative is selectable only together with its exact positive schedule."""
    groups = defaultdict(list)
    for p in items:
        if task is None or task==p.task:
            groups[p.task,p.schedule].append(p)
    found = False
    for group in groups.values():
        legal = [p for p in group if p.obligation=='legal']
        bad = [p for p in group if p.obligation!='legal' and
               (obligation is None or p.obligation==obligation)]
        if not bad:
            continue
        require(len(legal)==(1 if group[0].schedule=='ready_hole' else 2)
                and len({p.source for p in legal})==len(legal)
                and all(p.drive==group[0].drive for p in group),'Insufficient legal controls')
        require(all(p.result==dict(status='pass',observations=p.drive[2]) for p in legal)
                and all(p.result['status']=='counterexample' and p.result['actual']!=p.result['expected']
                        for p in bad),'Vacuous comparison')
        found = True
        yield from legal+bad
    require(found,'No applicable challenge')


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('--routers',type=Path,help='Include AXI fixtures from rebuild_router')
    cmd.add_argument('--task')
    cmd.add_argument('--obligation')
    cmd.add_argument('--simulate',action='store_true')
    cmd.add_argument('--prefix',type=Path)
    cmd.add_argument('--summary',action='store_true')
    args = cmd.parse_args()
    probes = list(ahb())
    if args.routers:
        probes.extend(axi(args.routers))
    counts = Counter()
    tasks = set()
    for item in select(probes,args.task,args.obligation):
        row = item.summary()
        if args.simulate:
            row['recheck'] = item.run(args.prefix)
        counts[item.obligation] += 1
        tasks.add(item.task)
        if not args.summary:
            print(json.dumps(row,sort_keys=True))
    if args.summary:
        print(json.dumps(dict(tasks=len(tasks),checks=sum(counts.values()),patterns=counts,
                              simulated=args.simulate),sort_keys=True))


if __name__=='__main__':
    main()
