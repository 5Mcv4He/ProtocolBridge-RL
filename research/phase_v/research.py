"""Controlled follow-ups. Never choose a treatment from its measured outcome."""
from research.phase_iv.audio_suite import v
from research.phase_iv6.coverage import require


def blocks(bank,replicates):
    entries = [(i,s) for i,s,p in bank.catalog()]
    require(len({i['config'] for i,s in entries})==len(entries),'Repeated inputs')
    for rep in range(1,replicates+1):
        key = f'{bank.stem}-round{rep}'
        ordered = sorted(entries,key=lambda x:v.api.digest([key,x[0]['config']]))
        if bank.stem=='repair':
            # Put both arms in a common window, randomize order within pair.
            ordered.sort(key=lambda x:v.api.digest([key,x[1]['parent_trial']]))
        jobs = [(i,dict(s,trial=f'{key}-{j:03}')) for j,(i,s) in enumerate(ordered)]
        pilot = 4 if rep==1 else 0
        if pilot:
            yield key+'-pilot',jobs[:pilot]
        for offset in range(pilot,len(jobs),12):
            yield f'{key}-from{offset:03}',jobs[offset:offset+12]
