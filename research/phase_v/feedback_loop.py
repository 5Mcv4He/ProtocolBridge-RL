"""Diagnose one incomplete all-cycle replay without revising its original reward."""
from argparse import ArgumentParser
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iv6.coverage import digest,freeze,require
from research.phase_ii.audit import fingerprint
from . import preservation,release,workbench

TRIAL = 'media-round3-124'
SOURCE = '3d0acfe5a817987c4bcdda9a7881806bbec22ec01e400dc962c925d4f6bda59b'


def sources(root):
    doc = release.trace(root,TRIAL)['transcript']
    original,n = preservation.pair(doc)
    require(fingerprint(original)==SOURCE and n==4 and doc['audit']['reward']==0,'Wrong public failure')
    bank = workbench.BANKS['media']
    case = next(p for _,s,p in bank.catalog() if s['task']==doc['slot']['task'])
    require(not bank.engine.Grade(case).policy(original),'Unexpected source')
    # Cut only the loop for diagnosis. This is deliberately not a functional repair.
    needle = 'valid && (sof || active)'
    require(original.count(needle)==1,'Missing dependency')
    for name,src,count in [('original',original,1),('cut',original.replace(needle,'valid && sof'),0),
                           ('control',case.source(bank.engine.design.LEGAL[0]),0)]:
        yield case,name,src,count


def check(root,yosys,prefix):
    for p,label,src,expected in sources(root):
        with TemporaryDirectory() as tmp:
            f = Path(tmp)/'circuit.sv'
            f.write_bytes(src.encode())
            command = ('read_verilog -sv circuit.sv; hierarchy -check -top target; proc; opt; '
                       f'scc -expect {expected}')
            r = subprocess.run([yosys.resolve(),'-Q','-T','-p',command],cwd=tmp,text=True,capture_output=True,
                               timeout=60,check=True)
            require(digest(f)==fingerprint(src),'File changed')
            version = subprocess.check_output([yosys.resolve(),'-V'],cwd=tmp,text=True,timeout=60)
        mat = workbench.BANKS['media'].engine.Grade(p,prefix).steps.material(p,'terminal')
        try:
            mismatches = len(preservation.outcomes(prefix,mat,preservation.ports.strip_comments(src)))
        except subprocess.TimeoutExpired as exc:
            require(label=='original' and Path(exc.cmd[0]).name=='vvp','Inconclusive control')
            mismatches = None
        require(label=='original' or (mismatches==0)==(label=='control'),'Unexpected isolation outcome')
        yield dict(trial=TRIAL,role=label,source=fingerprint(src),tool=version.split(' (')[0].strip(),
                   loop_components=expected,exit=r.returncode,samples=mat[2],mismatches=mismatches,
                   replay='complete' if mismatches is not None else 'timeout',terminal_changed=False)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for k in ('root','yosys','prefix','out'):
        cli.add_argument(k,type=Path)
    a = cli.parse_args()
    print(freeze(a.out,check(a.root,a.yosys,a.prefix)))
