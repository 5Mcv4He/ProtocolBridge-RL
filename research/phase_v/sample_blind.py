"""Closed reference library stress test. Never score this as a model."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze, require
from . import diagnostic, public_probe, sample_data


def probe(entry, answers, prefix, directory):
    filename = entry[1]['file']
    statuses = []
    selected = []
    first = []

    def send(step,body,timeout):
        if step==1:
            first.append(diagnostic.v.api.digest(body))
            # Runtime requires both reads. Only the starter enters the lookup.
            return public_probe.scripted(step,[('read',dict(file='spec.md')),('read',dict(file=filename))])
        if step==2:
            raw = json.loads(body['messages'][-1]['content'])
            require(raw['file']==filename and fingerprint(raw['content'])==entry[2]['initial'],
                    'Unexpected starter')
        if step>2:
            statuses.append(json.loads(body['messages'][-1]['content'])['status'])
        if step<=len(answers)+1:
            return public_probe.scripted(step,[('edit',dict(file=filename,content=answers[step-2])),
                                               ('test',{})])
        index = statuses.index('PASS') if 'PASS' in statuses else 0
        selected.append(index)
        actions = [] if index==len(answers)-1 else [('edit',dict(file=filename,content=answers[index]))]
        return public_probe.scripted(step,[*actions, ('submit',{})])

    result = diagnostic._run(entry,directory,send,prefix)
    require(result['submitted'] and result['tests']==len(answers)==len(statuses) and
            len(first)==len(selected)==1 and result['server_models']==['offline-control'] and
            result['tokens'] is None and result['source']==fingerprint(answers[selected[0]]),
            'Selection mismatch')
    return dict(request=first[0], visible=statuses, choice=selected[0],
                final=result['reward'], heldout=result['heldout'])


def audit(prefix,common=False,status=False):
    require(not (common and status), "Choose one feedback control")
    intervention = common or status
    groups = defaultdict(list)
    for entry in diagnostic.register(samples=not intervention,common=intervention).values():
        if (entry[0].stem=="status")!=status:
            continue
        groups[entry[2]['initial']].append(entry)
    for starter,entries in sorted(groups.items()):
        answers = sorted({sample_data.reference(e[-1]) for e in entries},key=fingerprint)
        require(1<=len(answers)==len(entries)<=2, 'Unexpected library size')
        requests = set()
        for entry in entries:
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                view = probe(entry, answers, prefix, root/'run')
                requests.add(view['request'])
                grades = []
                for text in answers:
                    path = root/entry[1]['file']
                    path.write_text(text)
                    g = diagnostic.grade_file(entry,path,prefix)
                    grades.append([g[k]['reward'] for k in ('terminal','heldout')])
                require(grades[view['choice']]==[view['final'],view['heldout']] and
                        grades.count([1,1])==1, 'Non-discriminating or changed oracle')
                yield dict(config=entry[1]['config'], initial=starter,
                           options=[fingerprint(x) for x in answers], scores=grades, **view)
        require(len(requests)==1,'Different opening request')


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--prefix', type=Path, required=True)
    panel = parser.add_mutually_exclusive_group()
    panel.add_argument('--status',action='store_true')
    panel.add_argument('--common',action='store_true')
    args = parser.parse_args()
    print(freeze(args.out, audit(args.prefix,args.common,args.status)))
