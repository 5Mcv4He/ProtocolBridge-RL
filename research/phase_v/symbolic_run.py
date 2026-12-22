"""Run and resume per-group open comparisons. Never run unapproved input files."""
from argparse import ArgumentParser
from pathlib import Path
from subprocess import run, DEVNULL, TimeoutExpired
from tempfile import TemporaryDirectory
from time import monotonic
from research.phase_iv6.coverage import freeze,read
from .symbolic import panel, require, fingerprint, script, decode, DEPTH


def flow(name,depth,mem2reg):
    text = script(name,depth)
    return text.replace('read_verilog -sv','read_verilog -sv -mem2reg') if mem2reg else text


def group(tool, cases, depth, mem2reg=False, wall=None):
    with TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        ys = ''
        for i,x in enumerate(cases):
            name = f'case{i}'
            (cwd/(name+'.sv')).write_text(x.miter())
            ys += f'log MARK-{i}\n'+flow(name,depth,mem2reg)
        (cwd/'check.ys').write_text(ys)
        start = monotonic()
        try:
            proc = run([str(tool.resolve()),'-Q','-T','-s','check.ys'],cwd=cwd,stdin=DEVNULL,
                       timeout=wall or 35*len(cases)+10,capture_output=True,text=True)
            output = proc.stdout+'\n'+proc.stderr
            exitcode = proc.returncode
        except TimeoutExpired:
            exitcode,output = None,'timeout'
        elapsed = monotonic()-start
    record = dict(members=[x.key for x in cases],depth=depth,script=fingerprint(ys),
                  elapsed=elapsed,exit=exitcode,log=fingerprint(output))
    if exitcode!=0 and len(cases)>1:
        yield record
        mid = len(cases)//2
        yield from group(tool,cases[:mid],depth,mem2reg,wall)
        yield from group(tool,cases[mid:],depth,mem2reg,wall)
        return
    results = []
    for i,x in enumerate(cases):
        outcome = dict(status='timeout' if exitcode is None else 'tool_error')
        if exitcode==0:
            start = f'\nMARK-{i}\n'
            require(output.count(start)==1,'Missing proof boundary')
            part = output.split(start)[1].partition(f'\nMARK-{i+1}\n')[0]
            outcome = decode(part,sum(w for w,_ in x.inputs),depth)
        results.append(dict(x.identity(),miter=fingerprint(x.miter()),**outcome))
    yield dict(record,results=results)


def batches(tool,dest,jobs,depth,size=5,mem2reg=False,wall=None):
    dest.mkdir(parents=True,exist_ok=True)
    version = run([str(tool.resolve()),'-V'],text=True,capture_output=True,check=True,timeout=30)
    identity = dict(version=version.stdout.split(' (')[0].strip(),depth=depth,size=size,
                    script=fingerprint(flow('case0',depth,mem2reg)),cases=[x.identity() for x in jobs])
    if wall is not None:
        identity['wall'] = wall
    manifest = dest/'manifest.jsonl'
    if not manifest.exists():
        freeze(manifest,[identity])
    require(list(read(manifest))==[identity],'Changed proof job list')
    for i in range(0,len(jobs),size):
        cases = jobs[i:i+size]
        file = dest/f'batch-{i:04d}.jsonl'
        if not file.exists():
            freeze(file,list(group(tool,cases,depth,mem2reg,wall)))
        records = list(read(file))
        rows = [x for r in records for x in r.get('results',[])]
        for case,r in zip(cases,rows,strict=True):
            require(case.identity().items()<=r.items() and fingerprint(case.miter())==r['miter'],
                    'Changed comparison')
        print(i,round(sum(r['elapsed'] for r in records),2),[(x['key'],x['status']) for x in rows
              if x['status']!=('bounded_match' if x['prior'] else 'witness')],flush=True)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('tool',type=Path)
    cli.add_argument('dest',type=Path)
    cli.add_argument('--arrays',action='store_true',help='Recheck three-slot arrays as registers')
    args = cli.parse_args()
    if args.arrays:
        batches(args.tool,args.dest,[x for x in panel() if x.bank=='paths'],DEPTH,size=2,mem2reg=True)
    else:
        batches(args.tool,args.dest,list(panel()),DEPTH)
