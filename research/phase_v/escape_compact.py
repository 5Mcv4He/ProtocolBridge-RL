"""One-checker presentation of the same diagnostic tasks. Never split from their parents."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import freeze,require
from . import consume,escape_entry as entry,policy_audit,semantics as sem


def spec(job):
    original = job.spec()
    instructions = original[original.index('All rows are correct'):original.index('Rows are cycle,')]
    def ports(items):
        return ' '.join(f'{name}:{width}' for width,name in items)
    d = job.device
    header = (
        'Checker should assert bad exactly when observations differ from the device. '+instructions+
        'Rows start at cycle 0. Each row is inputs then observations, in the order below. '
        'Fields are unsigned decimal. Port notation is name:width.\n'+
        ports(d.inputs)+' '+ports([(w,'got_'+n) for w,n in d.outputs])+'\n')
    trace = '\n'.join(' '.join(map(str,x+y)) for x,y in job.base)
    return header+trace+'\n\n'+job.codes[job.side]


def sample(job):
    parent = entry.identity(job)
    text = spec(job)
    meta = sem.identity(text,parent['file'],job.source(),parent['source'],'single-monitor-v1',
                        parent['contract'],parent['objective'],[parent['problem'],*parent['parents']])
    chat = policy_audit.messages(text,meta['file'],job.source(),entry.design.compact(job.answer()))
    return dict(meta,partition=parent['partition'],paired=parent['problem']),chat


def rows(encode):
    paired = consume.authenticated(entry.storage/'features.jsonl',
             'e2f5b966714fceb02ce4b91420ed4c3d1c120c5f0fc61b0c3e41f5c95293505b')
    for (_,slot,j),p in zip(entry.BANK.catalog(),paired,strict=True):
        meta,chat = sample(j)
        text = spec(j)
        payload,tail = text.split('\n\n',1)
        trace = [tuple(map(int,line.split())) for line in payload.splitlines()[-len(j.base):]]
        require(tail==j.codes[j.side] and trace==[x+y for x,y in j.base],'Lossy transcript')
        r = sem.identify(meta,chat,encode)
        require(p['problem']==meta['paired'] and r['label']==p['label'] and
                p['prompt']!=r['prompt'] and p['initial']==r['initial'],'Mismatched presentation')
        yield dict(r,name=j.name,original_length=p['length'],verifier=slot['verifier'],
                   spec_sha256=entry.design.study.rp.fingerprint(text))


def start(task,out):
    job = consume.single(j for j in entry.design.objects() if j.name==task)
    meta,_ = sample(job)
    record = consume.single(r for r in consume.authenticated(
        entry.storage/'single.jsonl',SINGLE) if r['name']==job.name)
    require(meta.items()<=record.items() and record['spec_sha256']==entry.design.study.rp.fingerprint(spec(job))
            and record['verifier']==entry.v.api.digest(entry.Grade.identity()),'Unbound single checker')
    out.mkdir(parents=True)
    (out/'spec.md').write_bytes(spec(job).encode())
    (out/meta['file']).write_bytes(job.source().encode())


SINGLE = 'bc5fee443d78653a6a7179690a0a8f083d60e83e046b06d65979f927478c95fd'


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='cmd',required=True)
    expose = sub.add_parser('start')
    expose.add_argument('--task',required=True)
    report = sub.add_parser('verify')
    report.add_argument('--tokenizer',type=Path,required=True)
    for op in (report,expose):
        op.add_argument('--out',type=Path,required=True)
    args = cli.parse_args()
    if args.cmd=='start':
        start(args.task,args.out)
    else:
        print(freeze(args.out,rows(sem.chatml(args.tokenizer))))
