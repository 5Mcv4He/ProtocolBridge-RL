"""Challenge all permitted expression variants against actual pin observations."""
from hashlib import sha256
import json
from pathlib import Path

from scripts import capsule_campaign_v4 as full, legacy_capsule_pins_v1 as pin
from scripts.legacy_queue_pins_v2 import render as queue
from scripts.capsule_campaign_v4 import ROOT, HOME, require, read, sha
from environment.ahb_admission_v1 import write_new

PLAN = HOME/'repair-pin-plan.json'
DEST = HOME/'repair-pins'
ROLES = ('public','terminal','heldout')


def variant(spec, bad):
    """Derive the editable site from the interface and output shape."""
    if 'windows' in spec:
        anchor = 'prdata[31:0]'
        choices = ['prdata[32*target+:32]', anchor,
                   'prdata[32*(target==1?0:target)+:32]', 'prdata[32*(target==2?0:target)+:32]']
    else:
        ready = 'pready[target]' if spec['ports']==3 else 'pready && pwrite'
        anchor = f'(bpop || (state==ACCESS && {ready}))'
        choices = ['bpop', anchor, 's_bvalid']
    lhs,rhs = bad.split(anchor)
    require(rhs.endswith('\n') and not rhs.endswith('\n\n'), 'Unexpected skeleton ending')
    return {k:(lhs+k+rhs).encode() for k in choices}


def variants(package):
    z = full.description(package)
    spec = pin.describe(package)
    folder = package/'fixtures'/('task'+z['key'])
    original = (folder/(spec['negative']+'.sv')).read_text()
    options = variant(spec,original)
    require(next(iter(options.values()))==(folder/'reference.sv').read_bytes(),
            'Reference must differ only at the site')
    return spec, options


def render(spec, phase):
    require(type(phase) is int and phase in range(3), 'Unknown wait profile')
    source = (pin.render if 'windows' in spec else queue)(spec)
    old = 'waiting >= (completed+PHASE)%3'
    require(source.count(old)==1, 'Unrecognized delay')
    return source.replace(old,f'waiting >= (completed+{phase})%3').encode()


def observe(spec, log, phase):
    result = pin.observe(spec,log)
    stalls = completed = 0
    pending = 0
    for line in log.splitlines():
        if not line.startswith('PB_EDGE '):
            continue
        enabled,ready,_ = map(int,line.split()[7])
        require(ready==int(pending >= (completed+phase)%3), 'Incorrect APB wait schedule')
        if enabled and not ready:
            pending += 1
            stalls += 1
        else:
            pending = 0
        completed += enabled and ready
    require(completed==(9 if 'windows' in spec else 1) and stalls==(9 if 'windows' in spec else phase),
            'Missing scheduled transfers')
    return dict(result, checked_edges=100)


def inputs(packages,config,selector):
    require(set(packages)==set(full.PAIRS),'Incomplete manifest set')
    sources = pin.dependencies()
    for f in [Path(__file__).resolve(), full.PLAN, ROOT/'scripts/legacy_queue_pins_v2.py']:
        sources[str(f.relative_to(ROOT))] = sha(f)
    sources.update(read(full.PLAN)['sources'])
    require(all(sha(ROOT/f)==h for f,h in sources.items()) and sha(config)==read(full.PLAN)['transport'],
            'Parent source changed')
    objects = {}
    for k,folder in packages.items():
        spec,options = variants(folder)
        require(spec['key']==k,'Wrong object')
        jobs = []
        for phase in range(3):
            for i,b in enumerate(options.values()):
                # Exercise both original and missing final LF across roles.
                raw = b if phase!=1 else b[:-1]
                expected = [0,6,3,3] if 'windows' in spec else [0,1,1]
                jobs.append(dict(phase=phase,option=i,source=sha256(raw).hexdigest(),
                                 bench=sha256(render(spec,phase)).hexdigest(),violations=expected[i]))
        objects[k] = dict(manifest=full.PAIRS[k],spec=spec,jobs=jobs)
    count = sum(len(x['jobs']) for x in objects.values())
    return dict(sources=sources,config=sha(config),selector=sha(selector),objects=objects,
                window=sha(HOME/'window.json'),builds=count,simulations=count,model_starts=0,
                policy='Each expression must produce its own observed violations or match all pin obligations. '
                'Reject a different verdict. A terminal success additionally requires a fresh complete suite.')


def exercise(spec,raw,config,out,phase,launch):
    bench = render(spec,phase)
    tool = pin.ShortJob(config)
    cfg = {n:tool.cfg[n] for n in ('eda_env_script','environment_entry_sha256')}
    files = {n:(ROOT/n).read_bytes() for n in pin.FILES}
    files.update({'bank.sv':raw+b'\n'+bench,'candidate.sv':raw,
                  'config.json':json.dumps(cfg,sort_keys=True).encode()})
    identity = dict(manifest=full.PAIRS[spec['key']],source=sha256(raw).hexdigest(),
                    bench=sha256(bench).hexdigest(),plan=sha(PLAN))
    if launch:
        out.mkdir(parents=True)
        tool.launch(files,pin.JOB,[],out,identity)
        tool.collect(out,[*files,'grade'],identity)
    root, job = pin.check(out,pin.JOB,files)
    require(read(root/'request.json')['identity']==identity and
            all((root/n).read_bytes()==b for n,b in files.items()), 'Unmatched pin job')
    sample = observe(spec,(root/'grade/simulation.log').read_text(),phase)
    return dict(job,**identity,**sample)


def verify(data,rows):
    spec = data['spec']
    kind = 'wrong_reads' if 'windows' in spec else 'premature'
    require(len(rows)==len(data['jobs'])==len({r['archive'] for r in rows}),'Incomplete evidence')
    for j,r in zip(data['jobs'],rows):
        require(r['manifest']==data['manifest'] and r['plan']==sha(PLAN)
                and (r['source'],r['bench'])==(j['source'],j['bench']) and r['checked_edges']==100
                and r['compile_exit']==r['simulation_exit']==0 and r[kind]==j['violations']
                and r['reward']==int(j['option']==0),'Incorrect pin result')


def gate(package,config,selector,out,before=None):
    spec,choices = variants(package)
    frozen = read(PLAN)
    key = spec['key']
    item = frozen['objects'][key]
    require(sha(config)==frozen['config'] and sha(selector)==frozen['selector'] and item['spec']==spec
            and all(sha(ROOT/n)==v for n,v in frozen['sources'].items()),'Changed gate')
    rows = []
    for j in item['jobs']:
        folder = out/key/str(j['phase'])/str(j['option'])
        raw = list(choices.values())[j['option']]
        if j['phase']==1:
            raw = raw[:-1]
        launch = bool(before and not folder.exists())
        if launch:
            before()
        result = exercise(spec,raw,config,folder,j['phase'],launch)
        rows.append(result)
        verify(dict(item,jobs=item['jobs'][:len(rows)]),rows)
    return rows
