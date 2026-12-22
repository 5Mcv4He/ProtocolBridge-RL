"""A source-only edit policy, measured with and without public selection. No model calls."""
from argparse import ArgumentParser
from pathlib import Path
import json
import re
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import require,freeze
from . import diagnostic as lab,conflicts as cf
from .public_probe import scripted,pin


def propose(text):
    """No spec, interface table, arm, feedback, generator or target as input."""
    qualifier = text
    if 'ready' not in text:
        qualifier = re.sub(r'\bvalid\b','(valid & ready)',text)
    if 'sample' not in text:
        qualifier = re.sub(r'\bselected\b','(selected & sample)',qualifier.replace("1'b1",'sample'))
    invert = re.sub(r'(~rst\s*&\s*\()~\(',r'\1(',text,count=1)
    reset = text.replace("1'b1","~rst")
    answers = dict.fromkeys(x for x in (qualifier,invert,reset) if x!=text)
    return list(answers) or [text]


def exact(p,text):
    try:
        return int(cf.behavior(p,text)==cf.truth(p))
    except cf.design.d.logic.Invalid:
        return None


def play(entry,folder,prefix,tests):
    # Isolate the actual edit and selection inputs from the required reads.
    choices,seen,index = [],[],[]
    name = 'target.sv'
    def send(step,body,timeout):
        if step==1:
            return scripted(step,[('read',dict(file='spec.md')),('read',dict(file=name))])
        if step==2:
            last = json.loads(body['messages'][-1]['content'])
            require(last['file']==name,'Wrong policy input')
            choices.extend(propose(last['content']))
        elif tests:
            seen.append(json.loads(body['messages'][-1]['content'])['status'])
        if tests and len(seen)<len(choices):
            text = choices[len(seen)]
            return scripted(step,[('edit',dict(file=name,content=text)),('test',{})])
        selected = seen.index('PASS') if 'PASS' in seen else 0
        index.append(selected)
        batch = [('edit',dict(file=name,content=choices[selected]))] if selected!=len(seen)-1 else []
        return scripted(step,batch+[('submit',{})])

    result = lab._run(entry,folder,send,prefix)
    chosen, = index
    text = choices[chosen]
    require(result['server_models']==['offline-control'] and result['submitted'] and
            result['tests']==(len(choices) if tests else 0) and result['source']==pin(text) and
            result['reward']==result['heldout']==exact(entry[3],text) and
            'ENV_ERROR' not in seen,'Unverified blind edit')
    return dict(candidates=[pin(x) for x in choices],selected=chosen,public=seen,reward=result['reward'])


def short(entries):
    for e in entries.values():
        if e[0].stem in ('compact','sensor','conflict'):
            yield e


def measure(entries,prefix):
    for entry in short(entries):
        bank,item,slot,_ = entry
        with TemporaryDirectory() as tmp:
            plain,using = (play(entry,Path(tmp)/str(k),prefix,k) for k in (False,True))
        require(plain['candidates']==using['candidates'],'Unmatched policies')
        yield dict(config=item['config'],panel=bank.stem,origin=slot['origin'],initial=slot['initial'],
                   fixed=plain['reward'],**using)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    freeze(args.output,measure(lab.register(short=True),args.prefix))
