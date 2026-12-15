"""Challenge independent write-half capture on frozen bridge 001. Fixed sources only."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from task_families.legacy_repair_v1 import handoff as h
from task_families.legacy_repair_v1.source import fixture, require, ROOT, read, sha
from task_families.serial_assertions_v1.captures import check

FIELDS = ('address', 'data', 'strobe')
CHANGE = {'address': 0xa0000004, 'data': 0x5aa5c33c, 'strobe': 15}
EXPERIMENT = Path('experiments/cross-model-v1')
SITE = 'paddr<=addr_buf; pwdata<=data_buf; pstrb<=strb_buf;'
ORDERS = ('together', 'data_first', 'address_first')


def replace(text, before, after):
    require(text.count(before)==1, 'Unexpected template')
    return text.replace(before, after)


def controls():
    """Targets restricted to the buffered write branch. No outside HDL is accepted."""
    src = fixture('reference')
    yield 'reference', src
    yield 'reordered', replace(src,SITE,'pstrb<=strb_buf; pwdata<=data_buf; paddr<=addr_buf;')
    for name,old,new in zip(FIELDS,('addr_buf','data_buf','strb_buf'),('s_awaddr','s_wdata','s_wstrb')):
        yield name, replace(src,SITE,replace(SITE,old,new))
    # A narrow counterexample: the address was already accepted when W arrived.
    src = replace(src,'logic ah,wh;', 'logic ah,wh,split;')
    src = replace(src,'wh<=1;', 'wh<=1; split<=ah;')
    yield 'address_first_zero', replace(src,SITE,replace(SITE,'data_buf',
                                      "(split && !strb_buf) ? s_wdata : data_buf"))


def bench(changed):
    require(changed in (*FIELDS,'all'),'Unknown pin change')
    a,d,s = [CHANGE[k] if changed in ('all',k) else 0 for k in FIELDS]
    tb = h.TEMPLATE.read_text().replace('@SHIFT@','0').replace('@MASK@',str(s))
    tb = replace(tb,'s_awaddr = 4*n;', "s_awaddr = 32'h80001000 + 4*n;")
    tb = replace(tb,'s_wdata = n+123;', "s_wdata = 32'h98760010 ^ n;")
    for name,pins in [('A','s_awaddr'),('W','s_wdata,s_wstrb')]:
        original = next(x for x in tb.splitlines() if f'PB_{name} ' in x)
        fmt = ' '.join('%x' for _ in pins.split(','))
        tb = replace(tb, original, f'          $display("PB_{name} %0d %0t {fmt}",n,$time,{pins});')
    for flag,pin,delta in [('aw','s_awaddr',a),('w','s_wdata',d)]:
        clear = f's_{flag}valid = 0;'
        tb = replace(tb,clear,clear+f" {pin} = {pin} ^ 32'h{delta:08x};")
    for tag in ('SETUP','WAIT','ACCESS'):
        line = next(x for x in tb.splitlines() if f'PB_{tag} ' in x)
        signals = 's_awaddr,s_wdata,s_wstrb,paddr,pwdata,pstrb,pprot'
        tb = replace(tb,line,f'      $display("PB_{tag} %0d %0t %b %b %b %b %b %b %x %x %x %x %x %x %x",'
                            f'n,$time,s_awvalid,s_wvalid,psel,penable,pready,pwrite,{signals});')
    return tb


def inspect(log, changed):
    lines = [s.split() for s in log.splitlines() if s.startswith('PB_')]
    require(not re.search(r'^(?:Fatal|Error-)',log,re.M) and len(lines)==337
            and lines[-1]==['PB_DONE','48'],'Missing activity')
    changes = tuple(CHANGE[k] if changed in (k,'all') else 0 for k in FIELDS)
    bins = set()
    errors = Counter()
    for n in range(48):
        a,w,*samples,b = lines[7*n:7*n+7]
        if a[0]=='PB_W':
            a,w = w,a
        require(a[:2]==['PB_A',str(n)] and w[:2]==['PB_W',str(n)] and len(a)==4 and len(w)==5
                and b==['PB_B',str(n),'0'],'Unmatched transfer')
        aw,wd = int(a[2]),int(w[2])
        order = 0 if aw==wd else (1 if wd<aw else 2)
        target = tuple(int(x,16) for x in [a[3],w[3],w[4]])
        require(order==n//16 and target==(0x80001000+4*n,0x98760010^n,n%16),'Bad handshake')
        bins.add((order,target[-1]))
        idle = tuple(x^delta for x,delta in zip(target,changes))
        prev = None
        for i,(phase,row) in enumerate(zip(('SETUP','WAIT','WAIT','ACCESS'),samples)):
            require(len(row)==16 and row[:2]==['PB_'+phase,str(n)] and row[3:9]==
                    ['0','0','1',str(int(i>0)),str(int(i==3)),'1'] and row[15]=='0',
                    'Phase mismatch')
            require(int(row[2])>max(aw,wd) and (i==0 or int(row[2])==int(samples[0][2])+10000*i)
                    and tuple(int(x,16) for x in row[9:12])==idle,'Unobserved challenge')
            actual = tuple(int(x,16) for x in row[12:15])
            require(prev is None or actual==prev,'Instability in fixed controls')
            prev = actual
        for key,got,want in zip(FIELDS,prev,target):
            if got!=want:
                errors[(key,ORDERS[order],target[-1])]+=1
    require(len(bins)==48,'Incomplete handshake cross')
    return dict(checked=len(bins),wait_samples=2*len(bins),violations=sum(errors.values()),
                by_field=dict(Counter(k for k,_,_ in errors)),
                by_order=dict(Counter(k for _,k,_ in errors)),
                masks=sorted({v for _,_,v in errors}))


def cases():
    for key,source in controls():
        for change in (*FIELDS,'all'):
            yield key, source.encode(), change


def plan():
    deps = h.dependencies()
    for p in ('research/bridge_acceptance.py','scripts/legacy_score_v1.py',
              'tasks/axil_to_apb4_001/spec.md','fixtures/reference.sv'):
        deps[p] = sha(ROOT/p)
    return dict(sources=deps, max_builds=24, model_requests=0, concurrency=1,
                scope='Isolated write capture on six fixed sources. Not a full design qualification.',
                cases={key+'-'+change:dict(source=sha256(raw).hexdigest(),
                     bench=sha256(bench(change).encode()).hexdigest(),
                     expected=48 if key in FIELDS and change in (key,'all') else
                     int(key=='address_first_zero' and change in ('data','all')))
                     for key,raw,change in cases()})


def evaluate(directory, config, *, before_launch=None):
    policy = plan()
    driver = h.ShortJob(config)
    cfg = {n:driver.cfg[n] for n in ('eda_env_script','environment_entry_sha256')}
    results = {}
    for key,raw,change in cases():
        label = key+'-'+change
        folder = directory/label
        files = {n:(ROOT/n).read_bytes() for n in h.FILES}
        files.update({'bank.sv':raw+b'\n'+bench(change).encode(),'candidate.sv':raw,
                      'config.json':json.dumps(cfg,sort_keys=True).encode()})
        identity = dict(case=label, inputs={n:sha256(v).hexdigest() for n,v in files.items()},
                        sources=policy['sources'])
        if not folder.exists() and before_launch:
            before_launch()
            folder.mkdir(parents=True)
            driver.launch(files,h.JOB,[],folder,identity)
            driver.collect(folder,[*files,'grade'],identity)
        root,job = check(folder,h.JOB,files)
        require(read(root/'request.json')['identity']==identity and
                all((root/n).read_bytes()==v for n,v in files.items()),'Changed inputs')
        out = inspect((root/'grade/simulation.log').read_text(),change)
        require(out['violations']==policy['cases'][label]['expected'],'Unexpected witness '+label)
        if out['violations']:
            field = 'data' if key=='address_first_zero' else key
            require(out['by_field']=={field:out['violations']} and
                    (out['violations']!=1 or (out['masks']==[0] and out['by_order']=={'address_first':1})),
                    'Wrong failure mechanism')
        results[label]=dict(job,**out,bank=identity['inputs']['bank.sv'])
    require(len({v['archive'] for v in results.values()})==24,'Repeated evidence')
    return dict(policy=policy,results=results)
