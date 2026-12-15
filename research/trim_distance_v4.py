"""Compare actual final deletions against the previously measured family of shortest masks."""
import json
from task_families.probe_reduction_v1 import task
from task_families.probe_reduction_v1.exhaust import HOME as PRIOR, REPORT, parent, expected, read, require, sha

HOME = PRIOR.parent/'activity-v4'


def analyze():
    out = []
    for group in ('T','P'):
        for trial in read(HOME/group/'results.json')['rows']:
            folder = HOME/group/'exchange'/trial['trial_id']
            require(sha(folder/'manifest.json')==trial['manifest_sha256'],'Changed record')
            src = folder/'artifacts'/(trial['final_sha256']+'.json')
            require(sha(src)==trial['grade_audit'][-1]['source_sha256'],'Wrong submission')
            eid, = [k for k in task.select() if parent(k)[1]['base_task_id']==trial['base_task_id']]
            z,_,_,_,file,rows = parent(eid)
            proof = read(REPORT)['jobs'][eid]
            require(sha(file)==proof['source'] and expected(z['contract'],rows).items()<=proof.items()
                    and proof['compile_exit']==proof['simulation_exit']==0,'Unmeasured masks')
            selected = json.loads(src.read_bytes())
            record = dict(trial=trial['trial_id'],origin=eid,receipt=proof['archive'],length=len(selected),
                          minimum=proof['minimum'],reward=trial['outcome']['reward'])
            if not task.deletion_only(rows,selected):
                require(record['reward'] is None,'Invalid subsequence scored')
                record.update(violation='changed_or_reordered')
            else:
                mask = sum(1<<rows.index(line) for line in selected)
                sets = proof['minimum_masks']
                contained = [m for m in sets if m&mask==m]
                require(record['reward']==int(mask in sets),'Terminal disagrees with exhaustive run')
                record.update(kept=[i+1 for i in range(len(rows)) if (mask>>i)&1],
                              contains_optimum=bool(contained),minimum_reinsertions=min(
                                  (m & ~mask).bit_count() for m in sets))
            out.append(record)
    return dict(scope='Offline. No mask hint delivered. Positions start at one.',reviewer=sha(__file__),
                exhaustive=sha(REPORT),rows=out)


if __name__=='__main__':
    print(json.dumps(analyze(),indent=2))
