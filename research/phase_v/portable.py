"""Turn preassigned controller problems into bounded samples or evaluation-only prompts."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import freeze,digest,require,read
from . import semantics as s
from .policy_audit import messages
from .compact import d

FILE = 'target.sv'


def problem(p,fault,role):
    spec,start = p.spec(),d.source(p,fault)
    source = p.family
    template = 'shadow-transfer' if source=='pwm_shadow' else 'event-policy'
    meta = s.identity(spec,FILE,start,source,template,p.name,p.level)
    return dict(meta,relation=role,fault=fault,joint=template)


def problems():
    found = {}
    for p,k,role in d.enroll():
        row = problem(p,k,role)
        require(row['problem'] not in found,'Repeated public input')
        found[row['problem']] = row
        yield row


def compare(p,start,answer):
    """Operator-only diagnosis. Enumerated rows are ordered by the published input names."""
    surface = p.space
    want = surface.pack(p.expected(b) for b in surface.rows)
    def execute(src):
        return surface.run(d.parse(p,src.encode()))
    old,new = execute(start),execute(answer)
    stats = surface.diagnose(want,old,new)
    boundaries = {'reset':lambda b:b[0]}
    if p.family in ('quadrature_decoder','temperature_trip'):
        boundaries.update(disabled=lambda b:not b[0] and not b[1])
        if p.family=='quadrature_decoder':
            boundaries.update(opposite=lambda b:not b[0] and b[1] and b[2]!=b[4] and b[3]!=b[5])
        else:
            boundaries.update(deadband=lambda b:not b[0] and b[1] and 4*b[2]+2*b[3]+b[4] in (3,4),
                              threshold=lambda b:not b[0] and b[1] and 4*b[2]+2*b[3]+b[4] in (2,5))
    elif p.family=='pwm_shadow':
        boundaries.update(wrap_write=lambda b:not b[0] and b[1] and b[3],
                          trip=lambda b:not b[0] and b[2])
    elif p.level!='pulse':
        boundaries.update(clear=lambda b:not b[0] and b[6])
    stats['boundaries'] = {}
    for name,applies in boundaries.items():
        ix = {i for i,b in enumerate(surface.rows) if applies(b)}
        stats['boundaries'][name] = dict(rows=len(ix),before=len(ix.intersection(stats['before'])),
                                         after=len(ix.intersection(stats['errors'])))
    return dict(stats,behavior=surface.signature(new),start_behavior=surface.signature(old))


def build(encode):
    # Freeze all input identities and choices before producing even the first label.
    specs = list(problems())
    records = []
    for row,(p,k,role) in zip(specs,d.enroll(),strict=True):
        start,answer = d.source(p,k),d.source(p,'good')
        evidence = compare(p,start,answer)
        require(evidence['fixed'] and not evidence['errors'],'Vacuous repair')
        chat = messages(p.spec(),FILE,start,answer)
        meta = s.identify(row,chat,encode)
        partition = {'train':'train','independent_rule':'evaluation'}.get(role,'diagnostic')
        records.append(dict(meta,partition=partition,messages=chat,behavior=evidence['behavior'],
                            start_behavior=evidence['start_behavior'],kind='engineered_control'))
    # Repeated target or draft exposure is intrinsic to some comparisons.
    # Do not relabel the equivalent solutions to hide collisions.
    anchors = [x for x in records if x['partition']!='diagnostic']
    s.isolate(anchors,strict=True)
    for group in s.groups(records):
        require(len({x['partition'] for x in group if x['partition']!='diagnostic'})<=1,
                'A probe connects train and evaluation')
    return records


def exposure(records):
    fields = ['problem','normalized','initial','input','prompt','label','target','text_label',
              'contract','behavior','start_behavior','source','template','joint']
    anchors = [x for x in records if x['partition']=='train']
    for role in sorted({r['relation'] for r in records}):
        group = [r for r in records if r['relation']==role]
        yield dict(relation=role,n=len(group),tokens=[min(x['length'] for x in group),
            max(x['length'] for x in group)],distinct={k:len({r[k] for r in group}) for k in fields},
            matching_train={k:sum(r[k] in {a[k] for a in anchors} for r in group) for k in fields})


def export(records,root):
    # These views are intentionally disjoint; distribute only the requested subdirectory.
    root.mkdir(parents=True,exist_ok=False)
    files = {}
    for name in ('train','diagnostic','evaluation'):
        folder = root/name
        folder.mkdir()
        view = []
        for r in records:
            if r['partition']!=name:
                continue
            if name=='train':
                view.append(r)
            else:
                keys = ('problem','file','spec','initial','contract','objective','relation','partition',
                        'source','template','joint','prompt','input','parents')
                view.append(dict({k:r[k] for k in keys},messages=r['messages'][:2]))
        files[name] = dict(count=len(view),sha256=freeze(folder/'examples.jsonl',view))
    return freeze(root/'index.jsonl',[dict(files=files,tokenizer=s.VOCAB,template=s.TEMPLATE,
                                          exposure=list(exposure(records)))])


def load(root,pin,partition,encode):
    require(digest(root/'index.jsonl')==pin,'Wrong release')
    entry, = read(root/'index.jsonl')
    require(entry['tokenizer']==s.VOCAB and entry['template']==s.TEMPLATE,'Template drift')
    meta = entry['files'][partition]
    path = root/partition/'examples.jsonl'
    require(digest(path)==meta['sha256'],'Bad examples digest')
    group = list(read(path))
    require(len(group)==meta['count'],'Truncated examples')
    for r in group:
        msgs = r['messages']
        require(partition==r['partition'] and s.key(msgs[:2])==r['input'] and
                s.key(encode(msgs[:2]))==r['prompt'],'Unexpected prompt')
        if partition=='train':
            fields = s.encoded(msgs,encode)
            require(fields.items()<=r.items(),'Training label mismatch')
        else:
            require(len(msgs)==2 and 'label' not in r,'Reference exposure')
    return group


def grade(problem_id,candidate,prefix=None,diagnostic=False):
    """Keep output masks off the evaluation and probe interfaces."""
    from .compact import Grade
    from .pulse_entry import PULSE
    PULSE.audit()
    qualified = [(p,k,role) for p,k,role in d.enroll() if problem(p,k,role)['problem']==problem_id]
    require(len(qualified)==1,'Unknown problem')
    p,k,role = qualified[0]
    require(not diagnostic or role=='train','Per-input map restricted to training rules')
    before = digest(candidate)
    result = Grade(p,prefix).evaluate(candidate,'terminal')
    require(result['source_sha256']==before==digest(candidate),'Unstable candidate')
    brief = dict(problem=problem_id,source=before,category=result['category'],reward=result['reward'])
    if diagnostic and result['reward'] is not None:
        stats = compare(p,d.source(p,k),candidate.read_bytes().decode())
        require((not stats['errors'])==bool(result['reward']) and digest(candidate)==before,
                'Disagreement in behavior map')
        brief.update(diagnosis=stats,inputs=p.inputs)
    return brief


if __name__=='__main__':
    from .pulse_entry import PULSE
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('tokenizer',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    PULSE.audit()
    codec = s.chatml(args.tokenizer)
    pin = export(build(codec),args.out)
    for name in ('train','diagnostic','evaluation'):
        print(name,len(load(args.out,pin,name,codec)))
    print(pin)
