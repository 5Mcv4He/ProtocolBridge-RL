"""Re-extract compiler locations on byte-pinned public edits. A warning is not a reward."""
from pathlib import Path
import json
import os
import re
from tempfile import TemporaryDirectory
from research.phase_vi.assets import pin,require,revisions
from research.phase_vi.screen import strip_comments,eligible,command
from .holdout import REPORT


def lookup(row):
    path=(REPORT.parents[2]/row['path']).resolve()
    require(path.is_relative_to(REPORT.parents[1]) and path.suffix in ('.json','.jsonl'),'Bad pointer')
    raw=path.read_text()
    doc=json.loads(raw if path.suffix=='.json' else raw.splitlines()[row['line']-1])
    s,=[s for k,i,s,h in revisions(doc) if k==row['kind'] and i==row['step'] and pin(s)==row['sha']]
    return s


def lint(text):
    require(eligible(text)=='module','Unsuitable input')
    vl=Path(os.environ['VL']).resolve()
    with TemporaryDirectory() as tmp:
        (Path(tmp)/'unit.sv').write_text(strip_comments(text))
        rc,log,secs=command([vl/'bin/verilator_bin','--lint-only','-Wall','-Wno-fatal','unit.sv'],
            dict(PATH=os.defpath,TMPDIR=tmp,VERILATOR_ROOT=str(vl/'share/verilator')),tmp)
    require(rc in (0,1),'Lint interruption')
    markers=re.findall(r"^%Warning-ALWCOMBORDER: unit.sv:(\d+):\d+:.*?'(\w+)'",log,re.M)
    return dict(positions=[[int(i),s] for i,s in markers],exit=rc,seconds=secs)


def replay(rows):
    for r in rows:
        src=lookup(r)
        marker=lint(src)
        require(sorted({a for a,b in marker['positions']})==r['warnings'],'Lint drift '+r['sha'])
        yield dict(**r,**marker)
