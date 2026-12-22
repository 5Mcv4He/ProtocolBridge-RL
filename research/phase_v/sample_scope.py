"""Read the fixed stimulus as a waveform. Do not expose alignment or difference labels."""
from collections import defaultdict
from dataclasses import dataclass
import json
from types import SimpleNamespace

from research.phase_iv6.coverage import require
from . import sample_split as split, semantics
from .sample_split import Grade

screen = split.design.screen


def pins(job):
    device,goal = job.base.device,job.base.goal
    return [[list(x) for x in screen.observe(device,goal,outputs)]
            for outputs in screen.run(device,job.program)]


@dataclass(frozen=True)
class Observed(split.design.Exercise):
    def spec(self):
        return (super().spec()+'\nCaptured output bit patterns as unsigned integers. '
                'One row per command, in order. Each row lists A, B, C, D. '
                'Use only the observed outputs above.\n'+
                ''.join(json.dumps(x)+'\n' for x in pins(self)))


def objects():
    for job in split.design.objects():
        if job.parent:
            yield Observed(job.base,job.parent)


design = SimpleNamespace(objects=objects, STARTS=('draft',))


def validate(job):
    """Match every published sample to all four RTL pin lanes in the frozen fixture."""
    material,_ = split.design.fixture.bench(job.base,[job.program])
    rows = material[1].splitlines()[1:]
    width = sum(w for w,_ in job.base.device.OUTPUTS)
    for reported,line in zip(pins(job),rows,strict=True):
        data = line[-7*width:]
        for idx,out in enumerate(reported):
            bits = ''.join(format(x,'0'+str(w)+'b') for x,(w,_) in zip(out,job.base.device.OUTPUTS))
            require(data[idx*width:(idx+1)*width].startswith(bits) and len(bits)>0,
                    'Trace differs from timed fixture')
    return len(rows)


class ScopeBank(split.SplitBank):
    def catalog(self):
        for item,slot,p in super().catalog():
            validate(p)
            yield item,slot,p


def index():
    from sys import modules
    bank = ScopeBank(modules[__name__],'scope',split.BANK.opened,split.BANK.industrial,
                     'stimulus.json','response_table')
    return {**{k:v for k,v in split.index().items() if v[3].parent},
            **{i['config']:(bank,i,s,p) for i,s,p in bank.catalog()}}


def schedule(entries):
    by_trial = defaultdict(list)
    for bank,item,slot,p in entries.values():
        by_trial[p.parent['trial']].append((bank.stem,item,slot))
    require(len(by_trial)==12,'Incomplete prediction study')
    for wave in range(1,4):
        ordered = sorted(by_trial,key=lambda k:semantics.key('scope-study',wave,k))
        for n,key in enumerate(ordered):
            group = sorted(by_trial[key],key=lambda e:e[0])
            (a,_,s),(b,_,t) = group
            require((a,b)==('scope','split') and s['spec']!=t['spec'] and
                    all(s[k]==t[k] for k in ('initial','task','limits','feedback','verifier')),
                    'Waveform changed the underlying problem')
            if (n+wave)%2:
                group.reverse()
            for offset,(stem,item,slot) in enumerate(group):
                yield dict(wave=wave,trial=f'hscope-v1-w{wave}-{2*n+offset:02d}',stem=stem,
                           panel='scope',pair=key,config=item['config'],parent=key,
                           family=item['family'],role=item['activity'],slot=slot)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,2,12,22,32,42,52,62]
    for a,b in zip(offsets,offsets[1:]+[72],strict=True):
        yield 'history-'+jobs[a]['trial'],jobs[a:b]


def labels(job,text):
    """Ex post only. A missing or out-of-domain prediction gets no partial credit."""
    try:
        words,predicted = job.parse(text.encode())
    except ValueError as error:
        return dict(invalid=str(error))
    table,_ = split.decode(job,words,split.design.fixture.bench(job.base,[words])[0])
    _,before = job.parse(job.source('draft').encode())
    return dict(matches=[i for i,x in enumerate(predicted) if x==table[i]],
                fixed=[i for i,x in enumerate(predicted) if x==table[i]!=before[i]],
                regressions=[i for i,x in enumerate(predicted) if x!=table[i]==before[i]])


def examine(folder,entries,prefix):
    from . import sample_wave
    for name,jobs in blocks(entries):
        path = folder/'sessions'/name/'records.jsonl'
        for j,d in zip(jobs,split.read(path),strict=True):
            bank,item,s,p = entries[j['config']]
            require(d['slot']==dict(s,trial=j['trial']), 'Changed recording')
            with split.TemporaryDirectory() as tmp:
                _,_,grader,replay = bank.bind(s,split.Path(tmp)/'initial',prefix)

                def check(text):
                    r = sample_wave.grade(grader,replay,text,item['file'])
                    info = labels(p,text)
                    expected = None if 'invalid' in info else int(len(info['matches'])==6)
                    require(r['reward']==expected, 'Prediction does not match pins')
                    return dict(source=split.fingerprint(text),assigned=r,diagnostics=info)

                edits = [dict(check(e['action']['content']),action=e['action_index']) for e in d['trace']
                         if e['executed'] and e['action']['tool']=='edit']
                end = check(d['submission']) if 'submission' in d else None
                yield dict(trial=j['trial'],config=j['config'],edits=edits,final=end)
