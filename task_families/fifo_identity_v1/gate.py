"""Rebuild the actual miss, the two effective corrections and an ineffective allowed change."""
from environment.ahb_admission_v1 import write_new
from .task import PLAN, GATE, REPORT, require, read, sha, design, parent, Repair, replay, cases, qualify


def execute(config,selector,folder,before=None):
    eid = read(PLAN)['episode']
    frozen = read(GATE)
    z,_,_,_,rows = parent(eid)
    require(frozen==design(eid) and sha(config)==frozen['config'] and sha(selector)==z['reserved_commitment']
            and read(REPORT)['plan']==sha(PLAN),'Wrong scoring basis')
    g = Repair(z,rows,config,read(selector)['bit'])
    jobs = []
    for name,raw,target in cases(eid):
        path = folder/name
        file = folder/(name+'.json')
        if before and not path.exists():
            before()
            folder.mkdir(parents=True,exist_ok=True)
            with file.open('xb') as stream:
                stream.write(raw)
            g.grade(file,path,'terminal')
        require(file.read_bytes()==raw,'Wrong correction')
        job = replay(g,path,'terminal',sha(file))
        require(job['reward']==target,'Unexpected verdict')
        jobs.append(job)
    qualify(frozen,read(REPORT),jobs)
    return dict(gate=sha(GATE),sweep=sha(REPORT),jobs=jobs)
