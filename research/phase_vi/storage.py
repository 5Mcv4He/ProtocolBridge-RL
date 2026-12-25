"""Turn a confirmed downstream inference into a signal-localization exercise."""
from dataclasses import asdict,dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re

from .factory import identity,pin,require
from .cones import yosys
from .screen import command,eligible,strip_comments
from .pipeline import write


def signals(src):
    require(eligible(src)=='module','Unsupported artifact')
    with TemporaryDirectory() as td:
        path=Path(td)/'u.sv'
        path.write_text(strip_comments(src))
        vl=Path(os.environ['VL']).resolve()
        rc,warnings,_=command([vl/'bin/verilator_bin','--lint-only','-Wno-fatal','u.sv'],
                         dict(PATH=os.defpath,VERILATOR_ROOT=str(vl/'share/verilator')),td)
        require(rc==0,'Lint failed')
        flagged=set(re.findall(r"Latch inferred for signal '\w+\.(\w+)'",warnings))
        path.write_text(re.sub(r'\balways_comb\b','always @*',strip_comments(src)))
        rc,log,_=yosys(td,'read_verilog -sv u.sv; hierarchy -auto-top; proc; write_json n.json')
        require(rc==0,'Inconclusive synthesis')
        found=re.findall(r"Latch inferred for signal `\\\w+\.\\(\w+)(?: \[[^\]]+\])?'",log)
        require(found and len(found)==log.count('Latch inferred for signal'),'Unparsed inference')
        return sorted(set(found)),sorted(flagged)


@dataclass
class Storage:
    ref:str
    parents:list
    kind:str='storage'
    file:str='signals.json'

    @property
    def name(self):
        return 'storage_'+identity(['inference-v1',pin(self.ref)])[:20]

    def initial(self):
        return ""


    def spec(self):
        return f"""Diagnose the following SystemVerilog design before technology mapping.
List exactly the signals for which a level-sensitive latch is inferred.
A branch that leaves a value unassigned may imply storage. Exclude edge-triggered
registers and signals that do not actually infer a latch. Count a vector once
if any bit is latched. Return a JSON array of unique case-sensitive signal names
in signals.json. No hierarchy, bit indexes or commentary. Order is free.
The diagnostic pass substitutes always @* for always_comb to allow inference
analysis in Yosys proc. The original design is checked separately in synthesis.
This diagnostic question makes no claim of observable functional failure.
{self.ref}
"""

    def grade(self,src):
        if len(src)>2048 or not re.fullmatch(r'[\s\[\]",a-zA-Z0-9_]+',src):
            return None,'invalid_submission',{}
        try:
            names=json.loads(src)
        except (ValueError,RecursionError):
            return None,'invalid_submission',{}
        if (not isinstance(names,list) or not all(isinstance(n,str) for n in names)
                or len(names)!=len(set(names))):
            return None,'invalid_submission',{}
        labels,_=signals(self.ref)
        require(identity(labels)==self.parents[0]['industrial_labels'],'Changed inference')
        expected=set(labels)
        got=set(names)
        return (int(got==expected),'pass' if got==expected else 'insufficient_detection',
                dict(hits=len(expected & got),extra=len(got-expected),missed=len(expected-got)))


def convert(src,parent,industrial,count,out):
    """Caller provides independently parsed names and count for this exact artifact."""
    target,lint=signals(src)
    require(parent['sha']==pin(src) and parent['analyzed']==pin(strip_comments(src)),'Wrong design')
    require(len(industrial)==count>0 and sorted(set(industrial))==target and
            set(target)<=set(lint),'Inconsistent diagnostics')
    job=Storage(src,[dict(parent,industrial_labels=identity(target))])
    results=[job.grade(json.dumps(names)) for names in (target[:-1],target)]
    require([x[0] for x in results]==[0,1],'Bad localization gate')
    write(out/job.name/'job',asdict(job))
    write(out/job.name/'gate',dict(name=job.name,parents=job.parents,spec=pin(job.spec()),
          start=pin(job.initial()),results=results,lint_count=len(lint),signals=count))
    return job
