"""Count released physical tool jobs separately from task rows, input vectors and trials."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from research.phase_iv6.coverage import freeze,read,digest,require
from . import consume

ROOT = Path(__file__).resolve().parents[2]/'experiments/phase-v'
RANGES = ('falling-witness','procedural-witness','return-witness','lin-witness','audio-witness','restart-xor-witness','restart-witness','beat-witness','orphan-witness','sticky-witness','services-packed','reset-separated','replay666','ack-witness','slot-witness',
          'posted-witness','apertures','cones-industrial','mapping-dc')
PARENTS = {'falling-witness':'supervisors-round3-013','procedural-witness':'supervisors-round3-015','return-witness':'slots-round3-012','lin-witness':'frames-round3-008','audio-witness':'media-round2-135','restart-xor-witness':'media-round2-116','restart-witness':'media-round2-016','beat-witness':'slots-round2-022','orphan-witness':'slots-round2-002','sticky-witness':'supervisors-round2-068','posted-witness':'reset-round2-032','slot-witness':'slots-round1-043',
           'ack-witness':'supervisors-round1-039','collision-vcs':'properties-round1-013'}


def trial(stem,r):
    if stem in ('reset-vcs','reset-separated'):
        return r['control'],r['parent_source']
    if stem.startswith('probe-') or stem in ('priority-vcs','replay666','formal-vcs'):
        return r['trial'],r['delivery']
    if stem=='collision-vcs':
        return PARENTS[stem],r['submission']
    if stem in PARENTS:
        if r['control'] in ('terminal','public','witness') or r['control'].startswith('parent-'):
            return PARENTS[stem],r['source']
    return None,None


def meter(folder=ROOT):
    paths = sorted([*folder.glob('*-vcs.jsonl'),*(folder/(stem+'.jsonl') for stem in RANGES)])
    seen = set()
    for path in paths:
        bank = path.stem
        pin = digest(path)
        require(pin not in seen,'Duplicate evidence file')
        seen.add(pin)
        for line,r in enumerate(read(path),1):
            event = dict(bank=bank,pin=pin,line=line)
            if bank=='apertures':
                require(r['seconds']>0 and r['status']==0,'Missing aperture')
                yield dict(event,tool='HSPICE',seconds=r['seconds'],log=r['log'])
            elif bank in ('cones-industrial','mapping-dc'):
                for field,tool in [('dc','DC'),('fm','Formality')]:
                    if field=='fm' and bank=='mapping-dc':
                        continue
                    item = r[field]
                    require(item['seconds']>0,'Missing elapsed time')
                    yield dict(event,tool=tool,seconds=item['seconds'],log=item['digest'],exit=item['rc'])
            else:
                name,source = trial(bank,r)
                if bank=='radio-vcs':
                    if r['origin']!='new':
                        continue
                    r = r['industrial']
                    sim = 'simulation'
                else:
                    sim = 'run'
                for stage,tool in [('compile','VCS'),(sim,'simv')]:
                    if stage==sim and r['compile_exit']:
                        require(sim+'_exit' not in r,'Recorded simulation after failed compile')
                        continue
                    require(r[stage+'_seconds']>0 and len(r[stage+'_sha256'])==64,'Incomplete tool record')
                    yield dict(event,tool=tool,seconds=r[stage+'_seconds'],log=r[stage+'_sha256'],
                               exit=r[stage+'_exit'],trial=name,source=source)


def tally(records):
    group = {}
    for event in records:
        bucket = group.setdefault(event['tool'],Counter())
        bucket['jobs'] += 1
        bucket['seconds'] += event['seconds']
        bucket['nonzero_exit'] += int(bool(event.get('exit')))
    return {k:dict(v,seconds=round(v['seconds'],4)) for k,v in sorted(group.items())}


def review(rows,records):
    released = {r['trial']:r for r in rows if r['phase']=='V' and r['submitted']}
    mapped,compiled = {},set()
    for e in records:
        t = e.get('trial')
        if not t:
            continue
        r = released[t]
        require(r['source']==e['source'],'Wrong submitted file')
        compiled.add(t)
        if e['tool']=='simv' and e['exit']==0:
            mapped[t] = r
    return dict(submissions=len(released),compile_attempt=len(compiled),simulated=len(mapped),
                distinct_files=len({r['source'] for r in mapped.values()}),
                result=Counter(str(r['reward']) for r in mapped.values()),
                by_family=Counter(r['family'] for r in mapped.values()),
                by_role=Counter(r['study_role'] for r in mapped.values()),trials=sorted(mapped))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    jobs = list(meter())
    coverage = review(consume.rows(args.root,args.sha256),jobs)
    print(freeze(args.out,[dict(root=args.sha256,panels={r['bank']:r['pin'] for r in jobs},
                  total=tally(jobs),sample=coverage,on_submissions=tally([r for r in jobs if r.get('trial')]))]))
