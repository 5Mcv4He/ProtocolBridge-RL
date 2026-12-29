"""Post-hoc audit of every additional repair from applying only one predicted line."""
from collections import Counter
from pathlib import Path
import argparse
import json

from research.phase_vi.assets import pin, require
from research.phase_vi.pipeline import read, write
from research.phase_vii.archive import load, save, seal
from research.phase_vii.generalization import handoff as h, handoff_tool, handoff_bounded as sat
from research.phase_vii.generalization import systems, probes as scope, handoff_sources, handoff_replica, pins
from . import field, receipts, probes

REPORT = receipts.OUT / 'repairs'


def cases():
    trials = {(r['run'],a['id']):a['text'] for r in load('field',receipts.OUT)
              for a in r['result']['rows']}
    inputs = {t['id']:t for t in field._cases()}
    for r in load('protect',receipts.OUT):
        if not (r['splice'] and r['damaged'] and r['passed'] and r['chosen'] in ('ad','da')):
            continue
        t = inputs[r['id']]
        text = trials[r['run'],r['id']]
        patch = handoff_tool.patch(t['draft'],t['names'],text,'context')
        require(patch and t['role']=='bad','Missing actual proposal')
        draft, edits = [h.lines(x,t['names']) for x in (t['draft'],patch)]
        versions = {mix:h.merge(t['draft'],t['names'],[edits[i] if a=='a' else draft[i]
                    for i,a in enumerate(mix)]) for mix in ('dd','ad','da','aa')}
        require(pin(versions[r['chosen']])==r['file'], 'Selected result drift')
        yield r,t,versions


def unique():
    seen = set()
    for r,t,versions in cases():
        key = (r['file'],t['obj'],t['version'])
        if key not in seen:
            seen.add(key)
            yield r,t,versions[r['chosen']]


def isolation():
    memo = {}
    for r,t,versions in cases():
        verdicts = {}
        for key,src in versions.items():
            identity = t['obj'],t['version'],pin(src)
            if identity not in memo:
                memo[identity] = field._verdict(t,src)
            verdicts[key] = dict(memo[identity],source=identity[2])
        require(verdicts[r['chosen']]['category']=='pass', 'Protected repair not reproducible')
        yield dict(run=r['run'],id=t['id'],obj=t['obj'],chosen=r['chosen'],verdicts=verdicts)


def source(t):
    if t['panel']=='historical':
        (_,c,grader,legal), = [x for x in systems.targets() if x[1].family==t['obj']]
        return c.source(legal[1]), grader
    api = handoff_replica if t['panel']=='replica' else handoff_sources
    design = api._DESIGNS[t['obj']]
    return api._source(design,[gate.rule(t['version']).alternative for gate in design.gates]),api


def sample():
    for row,t,src in unique():
        ref, api = source(t)
        if t['panel']=='historical':
            c = api.c
            packed = api.steps.material(c,'heldout')[1].splitlines()
            tb,vec = scope.bench(c,packed)
            tb = tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
            truth = scope.observe(c,ref,packed)[0]
            require(all(a.endswith(b) for a,b in zip(packed,truth,strict=True)), 'Legal control failed')
            values = scope.observe(c,src,packed)[0]
        else:
            seq = [x for s in api._SEEDS for x in api._stimulus(t['obj'],s)]
            tb = pins.BENCH.replace('N',str(len(seq))).replace('module tb;', 'module monitor;')
            tb = tb.replace('"vec.hex"','"input.mem"').replace('Y %b','READ %b')
            vec = ''.join(f'{a*65536+b:05x}\n' for a,b in seq)
            truth = pins.simulate(ref,seq)[0]
            require(truth==list(api._MODELS[t['obj']](t['version'],seq)), 'Alternate disagrees')
            values = pins.simulate(src,seq)[0]
        require(values==truth,'Open mismatch')
        if t['panel']!='historical':
            values=[format(x,'016b') for x in values]
        yield dict(run=row['run'],id=t['id'],object=t['obj'],source=pin(src),response=row['file'],
                   reference=pin(ref),label=row['chosen'],edges=len(values),bench=pin(tb),
                   vectors=pin(vec),open=pin(str(values))),src,tb,vec


def bus_compare(ref,src,grader):
    """Preserve the legacy task port and source policy for variable-width buses."""
    from tempfile import TemporaryDirectory
    from research.phase_vi.cones import yosys
    require(grader.policy(ref) is None and grader.policy(src) is None
            and grader.c.inputs[0]==(1,'rst'),'Nonconforming port or assignment')
    with TemporaryDirectory() as tmp:
        for name,body in [('gold',ref),('impl',src)]:
            (Path(tmp)/(name+'.sv')).write_text(body)
        rc,log,seconds=yosys(tmp,'read_verilog -sv gold.sv; rename target gold; '
                            'read_verilog -sv impl.sv; rename target impl; proc; opt; '
                            'check -assert; miter -equiv -flatten gold impl pair; '
                            'hierarchy -top pair; opt; memory_map; opt; '
                            f'sat -seq {sat.DEPTH} -set-at 1 in_rst 1 -prove trigger 0 '
                            '-prove-skip 1 -show in_rst,trigger pair')
    outcome='unresolved'
    if not rc and 'SAT proof finished - no model found: SUCCESS!' in log:
        outcome='bounded'
    elif not rc and 'SAT proof finished - model found: FAIL!' in log:
        outcome='different'
    return dict(outcome=outcome, seconds=seconds, log=pin(log))


def bounded():
    for row,t,src in unique():
        ref,api = source(t)
        yield dict(source=pin(src),reference=pin(ref),id=t['id'],obj=t['obj'],depth=sat.DEPTH,
                   **(bus_compare(ref,src,api) if t['panel']=='historical' else sat.compare(ref,src)))


def analyze(simulate):
    banks=list(load('ablation',REPORT))
    proof=list(load('bounded',REPORT))
    checks=list(load('splice-vcs',REPORT))
    for (r,t,versions),rec in zip(cases(),banks,strict=True):
        require((r['run'],t['id'],r['chosen'])==(rec['run'],rec['id'],rec['chosen']) and
                all(pin(src)==rec['verdicts'][k]['source'] for k,src in versions.items()),'Ablation drift')
    for (r,t,src),a,b in zip(unique(),proof,checks,strict=True):
        require(pin(src)==a['source']==b['source'] and a['reference']==b['reference'] and
                r['id']==a['id']==b['id'],'Incorrect join')
    if simulate:
        require(list(isolation())==banks,'Different isolated result')
        for row,expected,(meta,*_) ,check in zip(bounded(),proof,sample(),checks,strict=True):
            require(all(row[k]==v for k,v in expected.items() if k not in ('log','seconds'))
                    and all(check[k]==v for k,v in meta.items()),'Simulation drift')
    return dict(uses=len(banks),files=len(proof),families=Counter(r['obj'] for r in banks),
                ablations={k:Counter(r['verdicts'][k]['category'] for r in banks)
                           for k in ('dd','ad','da','aa')},
                correct_only=sum([k for k,v in r['verdicts'].items() if v['category']=='pass']==[r['chosen']]
                                 for r in banks),
                bounded=Counter(r['outcome'] for r in proof),sat_s=sum(r['seconds'] for r in proof),
                industrial_agree=sum(r['industrial']==r['open'] for r in checks),
                edges=sum(r['edges'] for r in checks),build_s=sum(r['build_s'] for r in checks),
                sim_s=sum(r['simulation_s'] for r in checks))


def preferences():
    """Historical development pairs only. Normalize ordering and omit private test information."""
    evidence = list(load('ablation',REPORT))
    proven = {q['source'] for q in load('bounded',REPORT) if q['outcome']=='bounded'}
    checked = {q['source'] for q in load('splice-vcs',REPORT) if q['open']==q['industrial']}
    buckets = {}
    for (r,t,versions),receipt in zip(cases(),evidence,strict=True):
        require(receipt['run']==r['run'] and receipt['id']==t['id'] and
                receipt['chosen']==r['chosen'],'Unlinked proposal')
        for key,module in versions.items():
            verdict = receipt['verdicts'][key]
            require(pin(module)==verdict['source'],'Candidate changes')
            if key==r['chosen']:
                require(verdict['category']=='pass' and pin(module) in proven & checked,
                        'Missing confirmation')
            else:
                require(verdict['category'] in ('mismatch','transition_mismatch/transition_mismatch'),
                        'Not a measured negative')
        def answer(k):
            return '\n'.join(h.lines(versions[k],t['names']))
        chosen,rejected=answer(r['chosen']),answer('aa')
        require(chosen!=rejected and h.edit(t['draft'],t['names'],chosen)==versions[r['chosen']]
                and h.edit(t['draft'],t['names'],rejected)==versions['aa'],'Changed action')
        key = (t['id'],pin(chosen),pin(rejected))
        value = buckets.setdefault(key,dict(problem=t['id'],starter=t['starter'],source=t['obj'],
                       role='historical_development_only',prompt=t['prompt'],chosen=chosen,
                       rejected=rejected,accepted_file=r['file'],runs=[]))
        value['runs'].append(r['run'])
    return list(buckets.values())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--produce',action='store_true')
    parser.add_argument('--publish',action='store_true')
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--pairs',action='store_true',help='Emit linked, verified development pairs')
    args=parser.parse_args()
    if args.pairs:
        print(json.dumps(preferences(),ensure_ascii=False))
        raise SystemExit
    if args.produce:
        save(REPORT/'ablation.ndjson.gz',isolation())
        print('ablations complete',flush=True)
        save(REPORT/'bounded.ndjson.gz',bounded())
    else:
        if args.publish:
            seal(REPORT)
        result=analyze(args.simulate)
        if args.publish:
            write(REPORT/'summary.json',result)
        require(read(REPORT/'summary.json')==result,'Changed report')
        print(json.dumps(result,sort_keys=True))
