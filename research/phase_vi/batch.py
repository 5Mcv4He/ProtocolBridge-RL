"""Reconstruct the 1,000-input experiment or process a local intake without API calls."""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json
import os

from .activity import produce
from .assets import pin,require
from .clocked import select
from .factory import identity
from .funnel import gates
from .intake import intake
from .pipeline import database,read,write


def sample(db):
    excluded={row[-1] for row in select(db,2048)}
    groups=defaultdict(list)
    query="""select sha,id,family,task,contract,lineage,content from session
             join revision using(id) join blob using(sha)
             where kind='submission' and filename='target.sv' and stage='phase-v' order by id"""
    for h,key,family,task,spec,group,src in db.execute(query):
        if h in excluded:
            continue
        require(pin(src)==h,'Changed archive')
        excluded.add(h)
        groups[family].append(dict(id=key,family=family,task=task,spec=spec,
                                   lineage=group or key,source=src))
    return [group[i] for i in range(max(map(len,groups.values())))
            for group in groups.values() if i<len(group)][:1000]


def fingerprint(root):
    receipts={}
    for path in sorted(root.rglob('*')):
        if path.is_file() and path.name in ('job','gate','review'):
            receipts[path.relative_to(root).as_posix()]=sha256(path.read_bytes()).hexdigest()
    return identity(receipts)


def execute(source,out):
    # Deliberately fail on tool/code drift or any change after a successful run.
    out.mkdir(parents=True,exist_ok=True)
    engines=[Path(os.environ['IV'])/'bin'/tool for tool in ('iverilog','vvp')]
    engines.extend([Path(os.environ['VL'])/'bin/verilator_bin',Path(os.environ['YS'])])
    files=[Path(__file__).with_name(k+'.py') for k in (
        'assets','factory','activity','clocked','screen','pipeline','intake','sequences',
        'cones','funnel','batch')]+engines
    write(out/'engine.json',dict(programs={p.name:sha256(p.read_bytes()).hexdigest() for p in files},
                                 inputs=pin(source.read_text())))
    end=out/'complete.json'
    if end.exists():
        require(read(end)['receipts']==fingerprint(out),'Changed completed product')
    intake(source,out/'stream')
    with database(out/'stream/index.db') as db:
        activity=produce(db,out/'stream/clocked',out/'stress')
        n,unique=db.execute('select count(*),count(distinct sha) from revision').fetchone()
    data=dict(inputs=n,distinct=unique,activity=activity,receipts=fingerprint(out),
              pairs=gates(out,'stream/tasks'),switching=gates(out,'stress'))
    write(end,data)
    return data


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    arg=cli.add_mutually_exclusive_group(required=True)
    arg.add_argument('--archive',type=Path)
    arg.add_argument('--input',type=Path)
    cli.add_argument('output',type=Path)
    opt=cli.parse_args()
    source=opt.input
    if opt.archive:
        opt.output.mkdir(parents=True,exist_ok=True)
        source=opt.output/'intake.ndjson'
        with database(opt.archive) as db:
            content=''.join(json.dumps(item)+'\n' for item in sample(db))
        if source.exists():
            require(source.read_text()==content,'Changed cohort')
        else:
            with source.open('x') as f:
                f.write(content)
    print(json.dumps(execute(source,opt.output),sort_keys=True))
