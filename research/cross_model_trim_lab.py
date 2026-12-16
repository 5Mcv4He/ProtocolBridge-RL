"""Portable exhaustive pin comparisons on restricted APB deletion starts."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_trim_starts import material, ex, dump, sha, read, require
from research.cross_model_trim_gate import TRIALS,ROOT
from task_families.diagnostics_v1 import oracle,bench


def study(compiler,runtime):
    report={}
    for trial in TRIALS:
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            info=material(trial,root/'starter')
            eid=read(Path('tasks')/info['base']/'task.json')['origin']
            c=ex.parent(eid)[0]['contract']
            width=len(ex.controls(c))+2
            rows=read(root/'starter/tests.json')
            counts=Counter()
            evidence=[]
            for mask,seq in ex.subsequences(rows):
                source=bench.render(c,seq,'terminal')
                (root/'tb.sv').write_bytes(source)
                subprocess.run([*compiler,'-g2012','-s','tb','-o','sim','tb.sv'],cwd=root,
                               capture_output=True,timeout=15,check=True)
                proc=subprocess.run([*runtime,'sim'],cwd=root,capture_output=True,timeout=15,check=True)
                grade=oracle.audit(c,'isolate',seq,proc.stdout.decode())
                distinct=grade['distinct_signatures']
                ok=distinct==width-1
                require(grade['verification_complete'] and grade['checked']==len(seq)*width
                        and ok==bool(grade['reward']) and (not ok or len(seq)>=info['minimum']),
                        'Unexpected activity or new minimum')
                label='collision' if not ok else 'minimum' if len(seq)==info['minimum'] else 'overlength'
                counts[label]+=1
                counts['observations']+=grade['checked']
                samples=b'\n'.join(s for s in proc.stdout.splitlines() if s.startswith(b'PB_'))
                require(samples,'Missing measurements')
                evidence.append(dict(mask=mask,distinct=distinct,outcome=label,
                     design=sha256(source).hexdigest(),pins=sha256(samples).hexdigest()))
            require(sha256(bytes(r['distinct'] for r in evidence)).hexdigest()==info['signature_counts_sha256']
                    and counts['minimum']>0 and counts['overlength']>0 and counts['collision']>0,
                    'Pin observations or candidate domain disagree with frozen enumeration')
            report[trial]=dict(seed=info['initial'],counts=counts,evidence=evidence)
    return dict(schema='restricted-trim-pins-v1',model_calls=0,industrial_admission=False,
                sources={f.name:sha(f) for f in map(Path,(__file__,bench.__file__,oracle.__file__))},
                cases=report)


if __name__=='__main__':
    import sys
    dump(Path(sys.argv[1]),study(['iverilog'],['vvp']))
