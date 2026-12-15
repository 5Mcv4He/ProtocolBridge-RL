"""Post-hoc order-only counterexample challenge for archived 001 sources."""
from hashlib import sha256
from itertools import groupby
import json

from research import bridge_history_probe as probe
from scripts.legacy_score_v1 import require, read, sha

LABELS = ('reference', 'reordered', '29', '34')
INTERVENTIONS = {
    '29': (b' && !cur_write;', b';', 2),
    '34': (b'if (!is_write && aw_full && w_full)', b'if (aw_full && w_full)', 1),
}


def intervention(label, raw):
    """Researcher controls, never model edits. Remove only the stale direction guard."""
    before,after,count = INTERVENTIONS[label]
    require(raw.count(before)==count, 'Unmatched guard sites')
    return raw.replace(before,after)

BEFORE = """    for(int i=0;i<48;i++) begin
      request(i,1,0);
      request(i+48,0,0);
    end"""
AFTER = """    for(int i=0;i<48;i++) request(i,1,0);
    for(int i=0;i<48;i++) request(i+48,0,0);"""


def design():
    text = probe.TB.read_text()
    require(text.count(BEFORE)==1 and sha(probe.TB)==read(probe.BASE/'sequence-plan.json')['bench'],
            'Different testbench')
    return text.replace(BEFORE, AFTER).encode()


def inspect(log):
    """Check acceptance and launch specifically. Other obligations belong to the full suite."""
    lines = [s.split() for s in log.splitlines() if s.startswith('C ')]
    end = [s for s in log.splitlines() if s in ('WATCHDOG','CAPTURE_DONE')]
    require(len(end)==1 and lines and all(len(r)==23 and int(r[2])==i
            for i,r in enumerate(lines,1)), 'Broken log')
    groups = [(n,list(g)) for n,g in groupby(lines,key=lambda r:int(r[1]))]
    require([n for n,_ in groups]==list(range(len(groups))) and len(groups)<=104,'Wrong requests')
    stats = dict(end=end[0], cycles=len(lines),writes=0,reads=0)
    for n,rows in groups[:96]:
        write = n<48
        channels = [4,6] if write else [9]
        accepted = {}
        offered = {}
        launch = complete = retire = None
        for row in rows:
            tick = int(row[2])
            if row[3]=='0':
                require(n==0 and not offered, 'Unexpected reset')
                continue
            require(row[3]=='1','No reset sample')
            for i in channels:
                if row[i][0]=='1':
                    require(i not in accepted,'Repeated transfer')
                    offered.setdefault(i,tick)
                    if tick-offered[i]>=16 and row[i][1]=='0':
                        return dict(stats,first_violation='acceptance_bound',request=n,cycle=tick,
                                    channel={4:'AW',6:'W',9:'AR'}[i],first=offered[i])
                    if row[i][1]=='1':
                        accepted[i]=tick
            ready = len(accepted)==len(channels)
            p = row[11]
            if p[:2]=='10':
                require(ready and launch is None and int(row[12],16)==
                        (0x81000000 if write else 0x42000000)+4*n and p[3]==str(int(write)),
                        'Unexpected APB setup')
                launch=tick
            if ready and not launch and tick-max(accepted.values())>=16 and p[:2]=='00':
                return dict(stats,first_violation='setup_bound',request=n,cycle=tick,
                            first=max(accepted.values()))
            if p[:3]=='111':
                require(launch and not complete and tick>launch,'Unexpected APB completion')
                complete=tick
            if row[18 if write else 20]=='11':
                require(complete and not retire,'Unexpected retirement')
                retire=tick
        require(retire and launch and complete,'No observed violation before incomplete request')
        stats['writes' if write else 'reads']+=1
    require(len(groups)==104 and end==['CAPTURE_DONE'],'Insufficient completion evidence')
    return dict(stats,first_violation=None)


def observe(manifest, config, directory, start=None):
    bank = probe.inputs(manifest)
    first = read(probe.BASE/'sequence-observations.json')
    result = {}
    for label in (*LABELS, '29-edited', '34-edited'):
        parent = label.split('-')[0]
        src = bank[parent]
        prev = first['results'][parent]
        require(sha256(src).hexdigest()==prev['source'] and prev['first_violation'] is None
                and not prev['unresolved'],'Expected clean alternating run')
        if label!=parent:
            src=intervention(parent,src)
        driver = probe.h.ShortJob(config)
        settings = {k:driver.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
        files = {n:(probe.ROOT/n).read_bytes() for n in probe.h.FILES}
        files.update({'bank.sv':src+b'\n'+design(),'candidate.sv':src,
                      'config.json':json.dumps(settings,sort_keys=True).encode()})
        identity = dict(previous=prev['archive'], observer=sha(__file__),
                        files={n:sha256(b).hexdigest() for n,b in files.items()})
        path = directory/label
        if not path.exists() and start:
            start()
            path.mkdir()
            driver.launch(files,probe.h.JOB,[],path,identity)
            driver.collect(path,[*files,'grade'],identity)
        root,job = probe.check(path,probe.h.JOB,files)
        require(read(root/'request.json')['identity']==identity and
                all((root/n).read_bytes()==v for n,v in files.items()),'Job differs')
        log = root/'grade/simulation.log'
        result[label]=dict(job,parent=prev['source'],source=sha256(src).hexdigest(),
                           log=sha(log),**inspect(log.read_text()))
    require(len({r['archive'] for r in result.values()})==6,'Repeated job')
    return dict(prior=sha(probe.BASE/'sequence-observations.json'), observer=sha(__file__),
                bench=sha256(design()).hexdigest(), results=result, rollouts_added=0)
