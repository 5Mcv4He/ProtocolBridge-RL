"""Functional witnesses for seven manifest-bound legacy instances, without executing capsule scripts."""
from hashlib import sha256
import json
from pathlib import Path
import re

from environment.activity_feedback_v1 import ShortJob
from scripts.legacy_material_v1 import SOURCE
from task_families.package import verify
from task_families.bridge_sites_v1.pins import TEMPLATE, ROOT, FILES, JOB, dependencies, require, read, sha, check

PAIRS = {r['task_id']:r['package_manifest_sha256'] for r in read(SOURCE)['checks']
         if 'package_manifest_sha256' in r}


def describe(package):
    info = verify(package)
    key = info['task_id']
    require(PAIRS[key]==sha(package/'family-manifest.json'), 'Unrecognized frozen package')
    p = info['parameters']
    require(key==p['task_id'], 'Unmatched contract')
    if 'windows' in p:
        return dict(key=key, windows=p['windows'], ports=3, negative='bad_wrong_read_mux')
    if 'targets' in p:
        require(p['capacity']['w']==p['capacity']['aw'], 'Independent data capacity unsupported')
        return dict(key=key, aw=p['capacity']['aw'], ar=p['capacity']['ar'], ports=3,
                    base=p['targets'][2][0], negative='bad_early_credit')
    return dict(key=key, aw=p['write_capacity'], ar=p['read_capacity'], ports=1, base=0,
                negative='bad_early_credit')


def render(spec):
    # Reuse the sampled pin layout and time base, but drive the local contract.
    router = 'windows' in spec
    src = TEMPLATE.read_text().replace('@KEY@','2' if router else '3').replace('@PHASE@','0')
    src = src.replace('@PORT@',str(spec['ports']))
    if router:
        # Visit each first, last and interior word. Generate stimuli from the bounds,
        # then recover local offsets independently by interval membership on the bus.
        addresses = [base+offset for idx in range(3) for base,size in spec['windows']
                     for offset in [(0,size-4,8)[idx]]]
        body = ''.join(f"      {i}: global_address=32'h{a:08x};\n" for i,a in enumerate(addresses))
        left,tail = src.split('    if (K!=2)')
        _,right = tail.split('    endcase')
        return left+'    case(i)\n'+body+'      default: global_address=0;\n    endcase'+right
    left,tail = src.split('        s_awvalid=offered<3;')
    _,right = tail.split('        s_bready=cycle>=12+PHASE;')
    # Hold the first B to the end. Independently fill AR after APB completion.
    # Offer one more address than fits in each queue. No credit can be returned.
    return left+f"""        s_awvalid=offered<{spec['aw']+1};
        s_awaddr=32'h{spec['base']:08x}+4*offered;
        s_wvalid=accepted_w<{spec['aw']};
        s_wdata=32'h5241+accepted_w;
        s_wstrb='1;
        s_bready=0;
        s_arvalid=cycle>=12;
        s_araddr=0;"""+right


def observe(spec, log):
    records = [s.split() for s in log.splitlines() if s.startswith('PB_')]
    require(len(records)==101 and records[-1][0]=='PB_DONE' and
            not re.search(r'^(?:Error-|Fatal)',log,re.M), 'Incomplete sample')
    a = w = b = reads = 0
    pending, transfers, replies, wrong = [], [], [], []
    for n, row in enumerate(records[:-1]):
        tag,t,write,read_pins,aa,ra,sel,access,addr,bus,data,rsp = row
        require(tag=='PB_EDGE' and int(t)==n and re.fullmatch('[01]{13}',write+read_pins+access),
                'Invalid edge')
        av,ay,wv,wy,bv,by = map(int,write)
        rv,ry,dv,dy = map(int,read_pins)
        enabled,ready,writing = map(int,access)
        lanes = int(sel,16)
        complete = enabled and ready and lanes
        if 'windows' in spec:
            require(not (av or wv or bv) and rv==(len(pending)<9 and len(pending)==len(replies))
                    and dy==(n%4<2), 'Unexpected read scheduling')
            if rv and ry:
                offered = int(ra,16)
                target, = [(i,offered-base) for i,(base,size) in enumerate(spec['windows'])
                           if base<=offered<base+size]
                pending.append(target)
            if complete:
                i = len(transfers)
                lane,offset = pending[i]
                value = (int(bus,16)>>(32*lane)) & 0xffffffff
                require(not writing and lanes==1<<lane and int(addr,16)==offset
                        and value==0x13571000+16*i+lane, 'Wrong downstream identity')
                transfers.append(value)
            if dv:
                i = len(replies)
                require(i<len(transfers) and rsp=='00','Response without valid data')
                if int(data,16)!=transfers[i]:
                    require(int(data,16)==0x13571000+16*i, 'Unrelated data error')
                    wrong.append(i)
                if dy:
                    replies.append(n)
            continue
        require(av==(a<=spec['aw']) and int(aa,16)==spec['base']+4*a and wv==(w<spec['aw'])
                and not (by or dy or dv) and rv==(n>=12) and int(ra,16)==0, 'Unexpected queue stimulus')
        if av and ay:
            a += 1
            if a>spec['aw']:
                require(bv and transfers and n>transfers[0], 'Unrelated overflow')
                wrong.append(n)
        w += wv and wy
        reads += rv and ry
        if complete:
            require(writing and int(addr,16)==0 and lanes==1<<(spec['ports']-1),
                    'Wrong write selection')
            transfers.append(n)
        if bv:
            require(len(transfers)==1 and n==transfers[0]+1+b, 'B was not held continuously')
            b += 1
    require(list(map(int,records[-1][1:]))==[a+reads+len(pending),len(transfers),len(replies)],
            'Incomplete activity ledger')
    if 'windows' in spec:
        required = {(i,k) for i,(_,size) in enumerate(spec['windows']) for k in [0,8,size-4]}
        require(set(pending)==required and len(transfers)==len(replies)==len(required)==9
                and len(set(transfers))==9,'Incomplete target cross')
        return dict(reads=9, wrong_reads=len(set(wrong)), reward=int(not wrong))
    require(a>=spec['aw'] and w==spec['aw'] and reads==spec['ar'] and len(transfers)==1
            and b>80 and b+transfers[0]==99,'Missing capacity or backpressure')
    return dict(accepted_aw=a, accepted_ar=reads, stalled_b=b, premature=len(wrong),reward=int(not wrong))


def design(packages, config):
    rows = {}
    for folder in packages:
        spec = describe(folder)
        name = spec['key']
        require(name not in rows,'Duplicate package')
        rows[name] = dict(spec=spec,manifest=PAIRS[name],bench=sha256(render(spec).encode()).hexdigest())
    require(rows.keys()==PAIRS.keys(),'Incomplete capsule list')
    sources = dependencies()
    for f in (__file__, SOURCE, ROOT/'task_families/package.py',ROOT/'scripts/legacy_material_v1.py'):
        sources[str(Path(f).resolve().relative_to(ROOT))] = sha(f)
    return dict(sources=sources,config=sha(config),objects=rows,builds=14,simulations=14,
                scope='Frozen reference and mutant pairs. Require 6/9 wrong reads or exactly one premature '
                      'AW during B stall, zero on reference. Stop on discrepancies. Pin challenge only.')


def challenge(folder, config, target, frozen, before=None):
    spec = describe(folder)
    name = spec['key']
    bench = render(spec).encode()
    require(frozen['config']==sha(config) and all(sha(ROOT/n)==v for n,v in frozen['sources'].items())
            and frozen['objects'][name]==dict(spec=spec,manifest=PAIRS[name],bench=sha256(bench).hexdigest()),
            'Changed pin challenge')
    tool = ShortJob(config)
    cfg = {n:tool.cfg[n] for n in ('eda_env_script','environment_entry_sha256')}
    scores = {}
    for label in ['reference',spec['negative']]:
        dest = target/name/label
        sub = 'task002' if 'windows' in spec else 'task003'
        raw = (folder/'fixtures'/sub/(label+'.sv')).read_bytes()
        files = {n:(ROOT/n).read_bytes() for n in FILES}
        files.update({'bank.sv':raw+b'\n'+bench,'candidate.sv':raw,
                      'config.json':json.dumps(cfg,sort_keys=True).encode()})
        identity = dict(manifest=PAIRS[name],control=label,inputs={n:sha256(x).hexdigest() for n,x in files.items()})
        if before and not dest.exists():
            before()
            dest.mkdir(parents=True)
            tool.launch(files,JOB,[],dest,identity)
            tool.collect(dest,[*files,'grade'],identity)
        root, job = check(dest,JOB,files)
        require(read(root/'request.json')['identity']==identity and
                all((root/n).read_bytes()==v for n,v in files.items()), 'Unmatched inputs')
        row = observe(spec,(root/'grade/simulation.log').read_text())
        expected = int(label=='reference')
        require(row['reward']==expected and (row['wrong_reads']==6*(1-expected) if 'windows' in spec
                else row['premature']==1-expected), 'Unexpected functional result')
        scores[label] = dict(job,**row,source=identity['inputs']['candidate.sv'],build=identity['inputs']['bank.sv'])
    return scores
