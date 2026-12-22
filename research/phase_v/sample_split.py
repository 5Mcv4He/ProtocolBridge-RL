"""Score finding a program separately from reporting what a fixed program does."""
from itertools import combinations
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest,read,require
from task_families.sample_history import isolate as design
from task_families.sample_history.isolate import Grade
from . import sample_entry
from .text_bank import TextBank


def decode(job,words,material):
    """Unpack the independently simulated pin stream; compare complete histories."""
    obj = job.base
    width = sum(w for w,_ in obj.device.OUTPUTS)
    keep = 2 if obj.goal=='screen' and obj.device==design.screen.timebase else width
    histories = ['']*4
    first = [0]*6
    lines = material[1].splitlines()
    require(len(lines)==1+len(words),'Lost program word')
    for cycle,line in enumerate(lines[1:],1):
        data = line[-7*width:]
        for i in range(4):
            histories[i] += data[i*width:i*width+keep]
        for index,(a,b) in enumerate(combinations(histories,2)):
            if not first[index] and a!=b:
                first[index]=cycle
    ok = (len(set(histories))==4 if obj.goal=='diagnose' else
          histories[0]==histories[1] and histories[0] not in histories[2:])
    return first,ok


def controls(prefix):
    for job in design.objects():
        solution = job.repaired()
        wrong = job.source('draft')
        if job.parent:
            invalid = json.dumps([[0] if job.program!=[0] else [1],[0]*6])
        else:
            invalid = json.dumps([0]*(job.base.limit+1))
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'stimulus.json'
            g = Grade(job,prefix)
            for label,text,expected in [('answer',solution,1),('starter',wrong,0),
                                        ('scope',invalid,None),('type','[true]',None)]:
                p.write_bytes(text.encode())
                r = g.evaluate(p,'terminal')
                require(r['reward']==expected,'Control mismatch')
                if expected is not None:
                    words,labels = job.parse(p.read_bytes())
                    material,_ = design.fixture.bench(job.base,[words])
                    found,valid = decode(job,words,material)
                    require(fingerprint(material[1])==r['vectors'] and
                            int(labels==found if job.parent else valid)==expected,'Pin grade differs')
                yield dict(task=job.name,control=label,source=r['source_sha256'],
                           spec=fingerprint(job.spec()),category=r['category'],reward=expected,
                           vectors=r.get('vectors'))


class SplitBank(TextBank):
    def receipts(self):
        return [sample_entry.DATA/'split-controls.jsonl',design.PARENTS]

    def audit(self,prefix=None,replay=False):
        sample_entry.SCREENS.audit(prefix,replay)
        a,b = self.receipts()
        require((digest(a),digest(b))==(self.opened,self.industrial),'Changed evidence')
        if replay:
            require(list(read(a))==list(controls(prefix)),'Unverified projection')

    def catalog(self):
        for item,slot,p in super().catalog():
            yield dict(item,activity='response_table' if p.parent else item['activity'],
                       parent_task=p.base.name,parent_trial=p.parent['trial'] if p.parent else None,
                       partition='failure_decomposition'),slot,p


BANK = SplitBank(sys.modules[__name__],'split','b4ff03525d705b524b25d02635af5321112e70a27bfe7f4f1ebe929bef462c37',design.PIN,'stimulus.json','stimulus_search')


def index():
    return {i['config']:(BANK,i,s,p) for i,s,p in BANK.catalog()}


def schedule(entries):
    from .semantics import key
    require(len(entries)==18,'Unexpected follow-up sample')
    for wave in range(1,4):
        for n,cid in enumerate(sorted(entries,key=lambda c:key('isolate',wave,c))):
            _,item,slot,p = entries[cid]
            yield dict(wave=wave,trial=f'hsplit-v1-w{wave}-{n:02d}',stem='split',panel='split',
                       pair=slot['condition'],config=cid,parent=item['parent_trial'] or p.base.name,
                       family=item['family'],role=item['activity'],slot=slot)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,2,12,22,32,42,52,54]
    for i,j in zip(offsets,offsets[1:]):
        yield 'history-'+jobs[i]['trial'],jobs[i:j]


def examine(folder,entries,prefix):
    from . import sample_wave
    for name,block in blocks(entries):
        records = folder/'sessions'/name/'records.jsonl'
        for j,doc in zip(block,read(records),strict=True):
            bank,item,s,job = entries[j['config']]
            require(doc['slot']==dict(s,trial=j['trial']),'Wrong starting point')
            with TemporaryDirectory() as tmp:
                _,_,g,replay = bank.bind(s,Path(tmp)/'initial',prefix)
                def check(text):
                    return dict(source=fingerprint(text),
                                assigned=sample_wave.grade(g,replay,text,item['file']))
                edits = [dict(check(e['action']['content']),action=e['action_index']) for e in doc['trace']
                         if e['executed'] and e['action']['tool']=='edit']
                end = check(doc['submission']) if 'submission' in doc else None
                require((end is not None)==doc['audit']['submitted'] and
                        (end is None or (end['source']==doc['audit']['source'] and
                         end['assigned']['reward']==doc['audit']['reward'])),'Unconfirmed split score')
                yield dict(trial=j['trial'],config=j['config'],edits=edits,final=end)
