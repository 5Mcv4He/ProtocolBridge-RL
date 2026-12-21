"""Audit reset qualification separately from historical reward."""
from collections import Counter

from research.phase_ii.audit import fingerprint,require
from research.phase_iv6.coverage import digest,read
from .reset_pairs import DATA,observation,parents,ports

PINS = ('42bc44b7cedff11c37874f75c5bfdeecfbafa8774b785a9d09e7a570f6773392',
        'e026748d6e3500ef745c362cac82d61c1f7c4ad0673da25f862ea11637983bae')


def check():
    logs = [DATA/f'reset-{k}.jsonl' for k in ('vcs','separated')]
    require(tuple(map(digest,logs))==PINS,'Changed industrial checks')
    extra = {r['control']:r for r in read(logs[1])}
    counts = Counter()
    for (r,p,src,m,obs),z in zip(parents(),read(logs[0]),strict=True):
        def match(row,tb):
            require(row['task']==p.name and row['control']==r['trial'] and
                    row['source']==fingerprint(ports.strip_comments(src)) and
                    row['parent_source']==r['source'] and row['vectors']==r['vectors'] and
                    row['opened']==obs and row['bench']==tb and row['length']==m[2] and
                    row['compile_seconds']>0 and len(row['compile_sha256'])==64,
                    'Wrong source or bench')
            if row['status']!='compile_error':
                require(row['compile_exit']==row['run_exit']==0 and
                        row['run_seconds']>0 and len(row['run_sha256'])==64,'Unavailable execution')
        match(z,r['bench'])
        if z['status']=='compile_error':
            require(z['compile_exit'] and 'run_seconds' not in z and
                    z['reason']=='incompatible procedural drivers','Unexpected error')
            counts['compile_disagreement'] += 1
        elif observation(z)!=obs:
            adjusted = extra.pop(r['trial'])
            match(adjusted,fingerprint(m[0]))
            require(z['status']=='pass' and observation(adjusted)==obs,'Other divergence')
            counts['agrees_only_after_rescheduling'] += 1
        else:
            counts['same_counterexample'] += 1
    require(not extra,'Orphan rerun')
    return counts


if __name__=='__main__':
    print(check())
