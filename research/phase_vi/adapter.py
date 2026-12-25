"""Use the existing four-action runtime. Only the public category crosses the boundary."""
from pathlib import Path
from research.phase_ii import intervention as runtime
from .factory import pin,require


class Assessment:
    def __init__(self, job):
        self.job=job

    def assess(self, path, role):
        require(role in ('public','terminal','heldout'),'Unknown role')
        h=runtime.sha(path)
        reward,category,metrics=self.job.grade(path.read_bytes().decode())
        require(runtime.sha(path)==h,'Changed delivery')
        return dict(task_id=self.job.name,source_sha256=h,evaluation_role=role,
                    method='reuse-v1',category=category,reward=reward,
                    verification_complete=reward is not None,metrics=metrics)

    def grade(self,path,dest,role):
        dest.mkdir()
        f=dest/self.job.file
        f.write_bytes(path.read_bytes())
        result=self.assess(f,role)
        runtime.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        r=runtime.read(dest/'result.json')
        require(r['source_sha256']==h and r==self.assess(dest/self.job.file,role),'Receipt drift')
        return r


def bind(job,folder):
    folder.mkdir()
    files={}
    for name,src in [('spec.md',job.spec()),(job.file,job.initial())]:
        files[name]=folder/name
        files[name].write_bytes(src.encode())
    return dict(task_id=job.name,deliverable=job.file),files,Assessment(job),Assessment.replay
