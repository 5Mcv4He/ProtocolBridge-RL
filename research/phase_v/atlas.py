"""Extend the frozen historical register from complete, disjoint, digest-bound waves."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from statistics import mean

from research.phase_iv6 import matrix,stability
from research.phase_iv6.coverage import read,digest,require,freeze
from research.phase_iv5.report import counts
from . import observations,consolidate,calibration,workbench,history,links,sensitivity

DATA = calibration.DATA
ORIGINAL = 'ed42f80ed43f3d62ef1eb996216789df2d414cdcd830b7f463533564e0d49c31'
ROLES = dict(consolidate.ROLES, **{
    'conflict_fifo':('storage','one-place FIFO','full replacement under simultaneous pop'),
    'conflict_status':('registers','sticky interrupt','simultaneous event and clear'),
    'conflict_lease':('data_movement','DMA lease','same-edge release and reacquisition'),
    'conflict_divider':('control','two-phase divider','tick relative to sync'),
    'quadrature_decoder':('sensor','sampled encoder','cyclic direction and illegal transitions'),
    'temperature_trip':('sensor','threshold alarm','hysteresis and edge qualification'),
    'dma_threshold':('data_movement','descriptor issuer','free-count qualification and pending priority'),
    'spi_capture':('serial','SPI capture','parity and interrupt coalescing'),
    'finite_ahb_apb_v1':('conversion','pipelined bridge','associate write data'),
    'axil_to_apb4_decoupled_004':('conversion','write adapter','independent channel capture'),
    'axil_to_apb4_router_002':('routing','two-target path','target identity'),
    'axil_to_apb4_queue_003':('interconnect','read adapter','slot retirement'),
    'lin_service':('serial','decoded LIN subscriber','checksum and publication'),
    'mapped_netlist_audit':('automation','mapped partition','control reachability and exact cover'),
    'window_watchdog':('control','supervisor','feed window and interrupt ordering'),
    'qualified_edge':('sensor','synchronized input','filter history and interrupt priority'),
    'spmi':('power_management_bus','command endpoint','address selection'),
    'isolated_power_domain':('power','isolation monitor','power transition'),
    'burst_audit':('verification','return monitor','tag attribution'),
    'byte_walk':('peripheral','address generator','response-gated advancement'),
    'apb-register-contract-v1':('registers','write collision','priority'),
    'display_boundary':('video','frame boundary','sample timing'),
    'stereo_mailbox':('audio','serial stream','alignment and mailbox retention'),
    'display_monitor':('video','raster stream','frame recovery'),
    'saturating_fir':('arithmetic','filter cone','rounding and saturation'),
    'sampled_receiver':('sampled_data','converter','sample to delivery'),
    'page_ingress':('storage','calibration page','integrity before publication'),
    'pin_atpg':('test','scan pins','separate stuck-at signatures'),
    'structured-stimulus-task-v1':('verification','bus translation','separate transaction faults'),
    'rffe-register-v1':('radio','serial register','turnaround and parity'),
    'bitfold-synth-v1':('synthesis','encoder','functional equivalence'),
})


def load(ledger,edits,folder,manifest,request_ids=None):
    old,versions = links.load(ledger,edits)
    added,reports = [],{}
    seen = set() if request_ids is None else request_ids
    require(not seen,"Require a fresh request ledger")
    for bank,pin in consolidate.PANELS:
        idx = DATA/'calibration'/f'{bank.stem}-12.jsonl'
        rows,batches = calibration.calibration(bank,3,idx.parent,idx,pin,seen)
        for batch in batches:
            for doc in read(idx.parent/batch['batch']/'records.jsonl'):
                t = doc['slot']['trial']
                require(t not in versions,'Repeated calibration')
                versions[t] = history.edits(doc)
        reports[bank.stem] = calibration.report(rows,batches)
        for r in rows:
            r.update(component=bank.stem,study_role='calibration')
        added.extend(rows)
    for item in manifest:
        partial = item.get('partial') is True
        fields = {'bank','index','replications','sha256'}
        require(set(item)==(fields|{'partial'} if partial else fields),'Unexpected manifest fields')
        name,index,rep,pin = (item[k] for k in ('bank','index','replications','sha256'))
        require(name not in reports and type(rep) is int and 0<=rep<=3 and
                Path(index).name==index and index.endswith('.jsonl'),'Invalid study manifest')
        if name=='compact':
            from .pulse_entry import PULSE
            bank = PULSE
        elif name=='conflict':
            from .conflict_entry import RULES
            bank = RULES
        elif name=='bridgepair':
            from .clocked_bank import BRIDGE
            bank = BRIDGE
        elif name=='lasttrace':
            from .contrast_order import LAST
            bank = LAST
        elif name=='fixedtrace':
            from .contrast_fixed import FIXED
            bank = FIXED
        elif name=='longtrace':
            from .contrast_long import LONG
            bank = LONG
        elif name=='contrast':
            from .contrast_entry import STUDY
            bank = STUDY
        elif name=='alarm':
            from .alarm_entry import ALARM
            bank = ALARM
        elif name=='review':
            from .maintenance import REVIEW
            bank = REVIEW
        elif name=='sensor':
            from .sensor_entry import SENSOR
            bank = SENSOR
        else:
            bank = workbench.BANKS[name]
        rows,batches = observations.collect(bank,rep,folder,folder/index,pin,seen,versions,partial=partial)
        reports[name] = dict(calibration.report(rows,batches),full_repetitions=rep,
                             scope='partial third wave' if partial else 'complete' if rep else 'first-wave prefix')
        for r in rows:
            if name in ('conflict','review','alarm','contrast','longtrace','fixedtrace','lasttrace','bridgepair'):
                r.update(component=name,study_role='diagnostic',exclude=True)
            else:
                r.update(component=name,study_role='development')
        added.extend(rows)
    require(len(seen)==sum(r['requests'] for r in added),'Requests do not reconcile')
    for r in added:
        domain,role,capability = ROLES[r['family']]
        r.update(domain=domain,role=role,capability=capability,phase='V',status='open-study',
                 base=r['family'],cohort=r['window'],industrial_jobs=[],
                 industrial_evidence=['control comparisons'])
    return old,versions,added,reports


def contrast(rows):
    cells = defaultdict(dict)
    for r in rows:
        if r['component']!='repair':
            continue
        key = (r['parent_trial'],r['window'].split('-')[1])
        a = r['arm']
        require(a in ('plain','reminder') and a not in cells[key],'Ambiguous repair arm')
        cells[key][a] = r
    by_parent = defaultdict(list)
    for (parent,rep),pair in cells.items():
        require(pair.keys()=={'plain','reminder'},'Unpaired intervention')
        a,b = pair['plain'],pair['reminder']
        require(all(a[k]==b[k] for k in ('initial','task','limits','verifier','provider','model')),
                'Mismatched arms')
        by_parent[parent].append(dict(rep=rep,plain=a['reward'],reminder=b['reward'],
                                      change=int(b['reward']==1)-int(a['reward']==1)))
    return {p:dict(pairs=pairs,delta=mean(r['change'] for r in pairs)) for p,pairs in by_parent.items()}


def build(ledger,edits,folder,manifest,out):
    require(digest(DATA/'original.jsonl')==ORIGINAL,'Changed original scope')
    old,versions,added,reports = load(ledger,edits,folder,manifest)
    current = matrix.current_configs(old)|{r['config'] for r in added}
    rows = old+added
    require(len(rows)==len({r['trial'] for r in rows}),'Duplicate trial')
    prior = [dict(r) for r in old]
    ancestry = links.connect(rows,versions)
    comparisons = sensitivity.audit(prior,added,versions,ancestry)
    after = matrix.gaps(rows,list(matrix.new_starts()),current)
    changes = []
    for base,r in zip(read(DATA/'original.jsonl'),after,strict=True):
        require(r['id']==base['id'],'Requirement drift')
        def applies(t):
            alias = lambda x:matrix.ALIASES.get(x,x)
            return t['family'] in r['families'] and alias(t['activity'])==alias(r['activity'])
        hits = [t for t in added if applies(t)]
        require(len(hits)==r['history']['records']-base['history']['records'],'Wrong membership')
        changes.append(dict(r,before=base['gaps'],observations_added=len(hits),
                            evidence=sorted({t['config'] for t in hits})))
    costs = Counter()
    for report in reports.values():
        for block in report['batches']:
            for k in ('tokens','requests','peak_estimate_micro_cny','grade_s','request_s'):
                costs[k] += block[k]
    require(costs['tokens']==sum(r['tokens'] for r in added),'Token mismatch')
    out.mkdir(parents=True)
    summary = dict(cumulative=counts(rows),new=stability.rates(added),costs=costs,
                   repeats=stability.repeats(added),lineage=ancestry,sensitivity=comparisons,
                   before=Counter(k for r in changes for k in r['before']),
                   after=Counter(k for r in changes for k in r['gaps']),
                   trials=freeze(out/'additional.jsonl',added),transition=freeze(out/'transition.jsonl',changes),
                   banks=freeze(out/'banks.jsonl',[reports]),contrast=contrast(added),
                   by={k:calibration.group(added,k) for k in ('component','family','domain','activity','origin')})
    return freeze(out/'summary.jsonl',[summary])


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    for key in ('ledger','edits','folder','manifest','out'):
        p.add_argument(key,type=Path)
    p.add_argument('--sha256',required=True)
    args = p.parse_args()
    require(digest(args.manifest)==args.sha256,'Manifest mismatch')
    print(build(args.ledger,args.edits,args.folder,list(read(args.manifest)),args.out))
