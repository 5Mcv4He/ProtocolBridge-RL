"""Operator API for controlled contrasts. Never pass the registry or workspace to an agent."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time

from research.phase_iv6.coverage import digest,require
from . import alarm_entry,clocked_entry,conflict_entry,production_entry,stream_entry,consume
from .channels import v
from .first_edit import first

VERSION = 'paired-session-1'


def banks():
    return (production_entry.PROGRAM,production_entry.RETEST,stream_entry.STREAMS,
            stream_entry.PROBES,conflict_entry.RULES,alarm_entry.ALARM,clocked_entry.qualified())


def register(*,short=True,adaptive=False,responses=False,stereo=False,channels=False,search=False,samples=False,common=False,split=False,scope=False,compact=False,support=False,stopping=False,capture=False,collector=False,host=False,queue_budget=False):
    entries = {}
    from .catalog import controllers
    require(sum((adaptive,responses,stereo,channels,search,samples,common,split,scope,compact,support,stopping,capture,collector,host,queue_budget))<=1,'Choose one diagnostic panel')
    if queue_budget:
        from .queue_budget import index
        return index()
    if host:
        from .host_wave import index
        return index()
    if collector:
        from .collector_wave import index
        return index()
    if capture:
        from .capture_wave import index
        return index()
    if stopping:
        from .stop_wave import index
        return index()
    if support:
        from .production_support import index
        return index()
    if compact:
        from .production_shrink import index
        return index()
    if scope:
        from .sample_scope import index
        return index()
    if split:
        from .sample_split import BANK
        sources = (BANK,)
    elif common:
        from .sample_common import BANK
        from .sample_status import BANK as STATUS
        sources = (BANK, STATUS)
    elif samples:
        from .sample_entry import DEVICES, SCREENS
        sources = (DEVICES,SCREENS)
    elif channels:
        sources = (clocked_entry.qualified(channels=True),)
    elif search:
        from .search_entry import BANK
        sources = (BANK,)
    elif stereo:
        from .stereo_entry import BANK
        sources = (BANK,)
    elif responses:
        from .response_entry import BANK
        from .cancel_entry import BANK as CANCELLATION
        sources = (BANK,CANCELLATION)
    elif adaptive:
        from .adaptive_entry import BANK
        sources = (BANK,)
    else:
        sources = banks() + (tuple(controllers().values()) if short else ())
    for bank in sources:
        for item,slot,problem in bank.catalog():
            cid = item['config']
            require(cid not in entries and slot['feedback']=='category' and
                    item['runtime']=='direct','Unapproved controller')
            entries[cid] = bank,item,slot,problem
    return entries


def describe(entry):
    bank,item,slot,_ = entry
    return dict(version=VERSION,panel=getattr(bank,"panel",bank.stem),**item,slot=slot)


def binding(entry,path,prefix):
    bank,item,slot,_ = entry
    bound = bank.bind(slot,path,prefix)
    task,files,_,_ = bound
    require(task['task_id']==slot['task'] and task['deliverable']==item['file'] and
            set(files)=={p.name for p in path.iterdir()}=={'spec.md',item['file']} and
            digest(files['spec.md'])==slot['spec'] and digest(files[item['file']])==slot['initial'],
            'Wrong diagnostic materials')
    return bound


def grade_file(entry,path,prefix=None):
    require(path.is_file() and not path.is_symlink(),'Expected one regular submission')
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        _,_,g,replay = binding(entry,root/'input',prefix)
        pin = digest(path)
        src = root/entry[1]['file']
        src.write_bytes(path.read_bytes())
        results = {}
        for role in ('terminal','heldout'):
            result = g.grade(src,root/role,role)
            require(digest(src)==pin and result==replay(g,root/role,role,pin),'Grade drift')
            results[role] = dict(category=result['category'],reward=result['reward'])
        return dict(config=entry[1]['config'],source=pin,**results)


def guard(body,entry):
    _,item,slot,_ = entry
    # A returned read may legitimately contain a public file digest.
    keys = [item['config'],item['key'],slot['task'],slot['verifier'],slot['bank'],
            slot.get('parent_trial'),slot['condition']]
    raw = json.dumps(body)
    require(not any(k and k in raw for k in keys),'Private identifier in outgoing message')


def evidence(out):
    require(not out.is_symlink(),'Redirected session')
    pins = {}
    for f in out.rglob('*'):
        require(not f.is_symlink(),'Redirected evidence')
        if f.is_file() and f!=out/'summary.json':
            pins[f.relative_to(out).as_posix()] = digest(f)
    return v.api.digest(pins)


def _check(entry,out,bound):
    task,files,g,replay = bound
    _,item,slot,_ = entry
    require(v.read(out/'plan.json')==describe(entry),'Session identity mismatch')
    for name,path in files.items():
        require(digest(path)==digest(out/'input'/name)==slot['spec' if name=='spec.md' else 'initial'],
                'Changed starting bytes')
    audit = v.audit(out,task,files,g,replay,v.Limits(**slot['limits']))
    for step in range(1,audit['requests']+1):
        guard(v.read(out/f'api-{step:02d}.json')['request'],entry)
    reserved = v.read(out/'reserved.json') if audit['submitted'] else {}
    trace = v.read(out/'session/trace.json') if audit['actions'] else []
    _,action,prior_test = first(dict(trace=trace))
    tests = [z['observation'] for z in trace if z['executed'] and z['action']['tool']=='test']
    statuses = [t['status'] for t in tests if audit['submitted'] and t['source_sha256']==audit['source']]
    if audit['server_models']==['offline-control']:
        audit['tokens'] = None
    return dict(audit,config=item['config'],heldout=reserved.get('reward'),evidence=evidence(out),
                first_edit=action,test_before_edit=prior_test if action is not None else None,
                submitted_tests=statuses)


def audit(config,out,prefix=None,*,expected=None,adaptive=False,responses=False,stereo=False,channels=False,search=False,samples=False,common=False,split=False,scope=False,compact=False,support=False,stopping=False,capture=False,collector=False,host=False,queue_budget=False):
    """Reconstruct public actions and validate receipts, without calling the agent."""
    pin = evidence(out)
    require(pin==v.read(out/'summary.json')['evidence'] and (expected is None or expected==pin),
            'Unrecognized session evidence')
    entry = register(adaptive=adaptive,responses=responses,stereo=stereo,channels=channels,search=search,samples=samples,common=common,split=split,scope=scope,compact=compact,support=support,stopping=stopping,capture=capture,collector=collector,host=host,queue_budget=queue_budget)[config]
    with TemporaryDirectory() as tmp:
        result = _check(entry,out,binding(entry,Path(tmp)/'input',prefix))
        require(result==v.read(out/'summary.json'),'Session summary mismatch')
        return result


def first_score(config,out,prefix=None,*,expected=None,adaptive=False,responses=False,stereo=False,channels=False,search=False,samples=False,common=False,split=False,scope=False,compact=False,support=False,stopping=False,capture=False,collector=False,host=False,queue_budget=False):
    """Operator only. Measure the first edit after the trace has been sealed."""
    summary = audit(config,out,prefix,expected=expected,adaptive=adaptive,responses=responses,stereo=stereo,channels=channels,search=search,samples=samples,common=common,split=split,scope=scope,compact=compact,support=support,stopping=stopping,capture=capture,collector=collector,host=host,queue_budget=queue_budget)
    result = dict(config=config,evidence=summary['evidence'],action=summary['first_edit'],
                  prior_test=summary['test_before_edit'],submitted=summary['submitted'],
                  final_reward=summary['reward'],final_source=summary['source'])
    if summary['first_edit'] is None:
        return dict(result,first=None)
    entry = register(adaptive=adaptive,responses=responses,stereo=stereo,channels=channels,search=search,samples=samples,common=common,split=split,scope=scope,compact=compact,support=support,stopping=stopping,capture=capture,collector=collector,host=host,queue_budget=queue_budget)[config]
    suffix = Path(entry[1]['file']).suffix
    src = out/'session'/f"candidate-{summary['first_edit']:02d}{suffix}"
    return dict(result,first=grade_file(entry,src,prefix))


def _run(entry,out,send,prefix):
    out.mkdir(parents=True,exist_ok=False)
    bound = binding(entry,out/'input',prefix)
    task,files,g,_ = bound
    v.save(out/'plan.json',describe(entry))

    def exchange(step,body,timeout):
        guard(body,entry)
        path = out/f'api-{step:02d}.json'
        event = dict(request=body,started=time())
        with path.open('x') as f:
            json.dump(event,f)
        response = deepcopy(send(step,deepcopy(body),timeout))
        v.save(path,dict(event,response=response,ended=time()))
        return response

    v.execute(out,task,files,g.grade,v.Limits(**entry[2]['limits']),exchange)
    result = _check(entry,out,bound)
    v.save(out/'summary.json',result)
    return result


def interact(config,out,send,prefix=None,*,panel='diagnostic'):
    """Only send(step, public_request, timeout) crosses the operator boundary."""
    if panel=='standard':
        from . import reference,suite
        item = consume.single(i for i in suite.roster() if i['config']==config)
        return reference.interact(item,out,send,prefix,channels=True)
    require(panel in ('diagnostic','adaptive','responses','stereo','clockv5','search','samples','common','split','scope','compact','support','stopping','capture','collector','host','queue-budget'),'Unknown session panel')
    adaptive = panel=='adaptive'
    channels = panel=='clockv5'
    common = panel=='common'
    queue_budget = panel=='queue-budget'
    host = panel=='host'
    collector = panel=='collector'
    capture = panel=='capture'
    stopping = panel=='stopping'
    support = panel=='support'
    compact = panel=='compact'
    scope = panel=='scope'
    split = panel=='split'
    samples = panel=='samples'
    search = panel=='search'
    stereo = panel=='stereo'
    responses = panel=='responses'
    return _run(register(adaptive=adaptive,responses=responses,stereo=stereo,channels=channels,search=search,samples=samples,common=common,split=split,scope=scope,compact=compact,support=support,stopping=stopping,capture=capture,collector=collector,host=host,queue_budget=queue_budget)[config],out,send,prefix)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path)
    special = cli.add_mutually_exclusive_group()
    special.add_argument('--queue-budget',action='store_true',help='Matched queue test budgets')
    special.add_argument('--host',action='store_true',help='SWD local assertions')
    special.add_argument('--collector',action='store_true',help='Host response and ownership')
    special.add_argument('--capture',action='store_true',help='Serial receivers and two-lane admission')
    special.add_argument('--stopping',action='store_true',help='Fixed program with or without read history')
    special.add_argument('--support',action='store_true',help='Retest with a table or verified groups')
    special.add_argument('--compact',action='store_true',help='Repair separating overlong tests')
    special.add_argument('--scope',action='store_true',help='Fixed stimulus with and without pin history')
    special.add_argument('--split',action='store_true',help='Isolate trace prediction from stimulus search')
    special.add_argument('--common',action='store_true',help='Rule-neutral public tests for sample history')
    special.add_argument('--samples',action='store_true',help='Select sampled device and production controls')
    special.add_argument('--channels',action='store_true',help='Use reviewed clocked pairs')
    special.add_argument('--search',action='store_true',help='Select real receiver faults')
    special.add_argument('--stereo',action='store_true',help='Use stereo policy isolation')
    special.add_argument('--responses',action='store_true',help='Use the transaction probe panel')
    special.add_argument('--adaptive',action='store_true',help='Use the separate adaptive test panel')
    actions = cli.add_subparsers(dest='action',required=True)
    actions.add_parser('list').add_argument('--panel')
    for action,arg in [('start','out'),('score','src'),('audit','out'),('first','out')]:
        sub = actions.add_parser(action)
        sub.add_argument('config')
        sub.add_argument(arg,type=Path)
        if action in ('audit','first'):
            sub.add_argument('--expected')
    args = cli.parse_args()
    adaptive = args.adaptive
    channels = args.channels
    common = args.common
    queue_budget = args.queue_budget
    host = args.host
    collector = args.collector
    capture = args.capture
    stopping = args.stopping
    support = args.support
    compact = args.compact
    scope = args.scope
    split = args.split
    samples = args.samples
    search = args.search
    stereo = args.stereo
    responses = args.responses
    options = dict(adaptive=adaptive,responses=responses,stereo=stereo,channels=channels,search=search,samples=samples,common=common,split=split,scope=scope,compact=compact,support=support,stopping=stopping,capture=capture,collector=collector,host=host,queue_budget=queue_budget)
    if args.action=='list':
        for entry in register(**options).values():
            if not args.panel or describe(entry)['panel']==args.panel:
                print(json.dumps(describe(entry)))
    elif args.action=='start':
        binding(register(**options)[args.config],args.out,args.prefix)
    elif args.action=='score':
        print(json.dumps(grade_file(register(**options)[args.config],args.src,args.prefix)))
    else:
        fn = audit if args.action=='audit' else first_score
        print(json.dumps(fn(args.config,args.out,args.prefix,expected=args.expected,**options)))
