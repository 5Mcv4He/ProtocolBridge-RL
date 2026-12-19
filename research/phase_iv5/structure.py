"""Observable contract sizes, independent of implementation size or model outcomes."""
from dataclasses import asdict
from functools import lru_cache
from task_families.sampled_cell import generate
from task_families.lin_service import contract as lin
from task_families.sampled_service import contract as sampled
from task_families.stereo_ingress import contract as stereo
from task_families.display_monitor import design as display
from task_families.page_ingress import design as page
from task_families.scan_shadow import design as scan
from task_families.burst_audit import design as burst
from task_families.byte_walk import design as walk
from . import timing,preservation,report
from .matched import require


@lru_cache(None)
def catalog():
    groups = {}
    for family,module,fields in [
        ('display_monitor',display,dict(pixel_bits=24)),
        ('page_ingress',page,dict(page_bytes=256,check_bits=16)),
        ('burst_audit',burst,dict(locations=2,beats=4,beat_bits=32,overlapping_channels=2)),
        ('scan_shadow',scan,dict(live_registers=2,shift_bits=16)),
        ('byte_walk',walk,dict(command_bits=32,peripheral_bits=8,max_transfers=4))]:
        groups[family] = {p.name:dict(fields,**asdict(p)) for p in module.targets()}
    groups['display_boundary'] = groups['display_monitor']
    groups['page_acyclic'] = groups['page_ingress']
    groups['stereo_mailbox'] = {p.name:dict(input_bits=len(stereo.INPUTS),**asdict(p))
                                for p in stereo.ports()}
    for name,contracts in [('lin_service',lin.family()),('sampled_service',sampled.family())]:
        groups[name] = {p.name:dict(input_bits=len(p.inputs),outputs=len(p.outputs),
                                    binary_rows=2**len(p.inputs)) for p in contracts}
    groups['io_envelope'] = {p.name:dict(modes=len(p.modes),ports=4,required_bounds=8,
            clock_offset=any(w.early or w.late for mode in p.modes for w in mode))
            for p in timing.design.targets()}
    pins = {}
    for p in preservation.faults.a.inventory().values():
        table,_,n = preservation.oracle(p.name)
        pins[p.name] = dict(input_bits=len(p.pins),outputs=len(p.outputs),gates=len(p.gates),
                            binary_rows=len(table),stuck_sites=len(p.sites),minimum_patterns=n)
    groups['pin_atpg'] = pins
    groups['sampled_receiver'] = {c.name:dict(input_bits=len(c.pins),binary_rows=2**len(c.pins))
                                  for c in map(generate.Cell,generate.RULES)}
    return groups


def enrich(rows):
    by_id = {r['trial']:r for r in rows}
    for r in rows:
        family = r.get('family')
        group = catalog().get(family)
        if not group or r['phase'] not in ('III','IV','IV-extra','IV.5'):
            continue
        obj = r['task']
        if r.get('cohort')=='patch-study':
            parent = by_id.get(r['origin'])
            require(parent and parent['family']==family and parent['joint']==r['joint'],
                    'Unlinked decision patch')
            obj = parent['task']
        names = [k for k in group if obj==k or obj.startswith(k+'_')]
        require(len(names)==1,'Ambiguous object')
        base = names[0]
        r['engineering_object'] = base
        features = group[base]
        r['complexity'] = [f'{k}={v}' for k,v in sorted(features.items())]


def matrix(rows):
    fields = ('phase','family','engineering_object','activity','complexity')
    for k,g in report.strata(rows,fields).items():
        yield dict(zip(fields,k),tasks=len({r.get('task') for r in g}),
                   configurations=len({r['config'] for r in g if r.get('config')}),
                   **report.counts(g))


def balance(rows):
    """Report launch, configuration, object and conservative group estimands separately."""
    from statistics import mean
    items = [r for r in rows if r['phase']=='IV.5']
    require(items and len({x['trial'] for x in rows})==len(rows),'Repeated or missing starts')
    previous = {x.get('config') for x in rows if x['phase']!='IV.5'}
    counts = report.counts(items)
    require(counts['unknown']==0 and all(x.get('engineering_object') for x in items),
            'Unknown outcome or object')
    out = dict(launches=counts,first_observed_configs=len({r['config'] for r in items}-previous),
               by_role={k[0]:report.counts(g) for k,g in report.strata(items,['study_role']).items()})
    for key in ('task','family','config','engineering_object','condition','joint'):
        cells = report.strata(items,[key])
        require((None,) not in cells,'Missing level')
        rates = [report.counts(g)['raw_rate'] for g in cells.values()]
        leave = [(sum(rates)-x)/(len(rates)-1) for x in rates] if len(rates)>1 else []
        out[key] = dict(groups=len(cells),largest=max(map(len,cells.values())),
                        equal_rate=mean(rates),leave_one_range=[min(leave),max(leave)] if leave else None)
    return out


if __name__=='__main__':
    import json,sys
    with open(sys.argv[1]) as stream:
        print(json.dumps(balance(list(map(json.loads,stream))),sort_keys=True,indent=2))
