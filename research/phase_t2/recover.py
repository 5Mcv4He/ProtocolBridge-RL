"""Quarantine an incomplete, guard-stopped diagnosis attempt with no recorded predictions."""
import fcntl,sys,time
from pathlib import Path
from .queue import sha,write,read
from research.phase_t0.guard import snapshot,GIB

def recover(root,name):
    spec=root/'plans/sealed.json'
    pin=sha(spec)
    job=next(x for x in read(spec)['jobs'] if x['name']==name)
    assert job['module']=='agent' and job['panel']=='locked'
    src=job['source']
    d=root/'runs'/name
    marker=root/('lab-opened-'+src+'.json')
    with (root/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert all(sha(Path(k))==v for k,v in read(spec)['pins'].items())
        assert not (d/'done.json').exists() and not list((d/'model').glob('*'))
        g=read(d/'guard.json')
        assert g['guard_stop']=='sustained_memory_or_response_pressure' and g['exit_code']!=0
        assert read(marker)==dict(policy=job['policy'],data=job['data'])
        assert sha(root/'lab-locked.jsonl')==job['data']
        folders=root/'interruptions'
        dest=folders/(name+'-'+str(time.time_ns()))
        dest.mkdir(parents=True)
        write(dest/'audit.json',dict(plan=pin,job=name,outputs=0,policy=job['policy'],data=job['data'],
             reason=g['guard_stop'],seconds=g['seconds'],receipt=sha(marker),guard=sha(d/'guard.json')))
        marker.rename(dest/marker.name)
        d.rename(dest/'attempt')
        with (root/'journal').open('a')as fp:
            import json
            fp.write(json.dumps(dict(job=name,time=time.time(),status='quarantined',audit=sha(dest/'audit.json')))+'\n')
    for _ in range(60):
        s=snapshot(root)
        if s['kernel_pressure'] in (1,2) and s['available']>4*GIB and s['disk_free']>5*GIB and s['swap']<=g['before']['swap'] and s['response_seconds']<.2:
            return
        time.sleep(20)
    raise SystemExit(2)

if __name__=='__main__':recover(Path(sys.argv[1]),sys.argv[2])
