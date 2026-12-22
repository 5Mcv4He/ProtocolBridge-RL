"""Diagnose host collectors with a fresh, public packet. No score vectors or edits."""
from argparse import ArgumentParser
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json

from research.phase_ii import challenge
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import require
from verification_components.rtl_interface_v1 import ports
from . import collector,edge_audit


@dataclass(frozen=True)
class Packet:
    ack: int
    word: int
    flip: bool = False
    ownership: int = -1
    collide: bool = False
    cancel: int = -1

    def events(self,p):
        end = 38 if self.ack==1 or p.mode=='padded' else 5
        require(self.ack in range(8) and 0<=self.word<1<<32 and
                self.ownership in (-1,*range(1,end+1)) and self.cancel in (-1,*range(end+1)),
                'Unreachable packet setting')
        yield 'reset',(1,0,0,0)
        for t in range(end+1):
            phase = 'payload'
            x = 0
            if t==0:
                phase = 'request'
            elif t==1:
                phase = 'turnaround'
            elif t==end:
                phase = 'completion'
            elif t<5:
                phase,x = 'ack',self.ack>>(t-2)&1
            elif t==37:
                phase,x = 'parity',(self.word.bit_count()&1)^int(self.flip)
            else:
                x = self.word>>(t-5)&1
            if self.ack!=1 and phase in ('payload','parity'):
                phase = 'padding'
            yield phase,(int(self.cancel==t),int(t==0 or self.collide and t==3),
                         int(2<=t<end)^int(t==self.ownership),x)
        yield 'idle',(0,0,0,1)

    def result(self):
        if self.cancel>=0:
            return (0,0,0,0)
        if self.ownership>=0 or self.ack not in (1,2) or (self.flip and self.ack==1):
            return (1,0,1,0)
        return (1,1,0,0) if self.ack==2 else (1,0,0,self.word)


CASES = dict(data=Packet(1,0x80400001),parity=Packet(1,3,True),
             turnaround=Packet(1,0,ownership=1),wait=Packet(2,7,True),
             fault=Packet(4,17),collision=Packet(1,23,collide=True),
             release=Packet(1,13,ownership=38),cancel=Packet(1,31,cancel=19))


@lru_cache(maxsize=4)
def pack(p):
    labels,seq,expected = [],[],[]
    for name,case in CASES.items():
        for phase,x in case.events(p):
            labels.append((name,phase))
            seq.append(x)
            expected.append(case.result() if phase=='completion' else (0,0,0,0))
    require(list(collector.score.predict(p,seq))==expected,'Unexpected probe prediction')
    raw = collector.score.packing.pack(p,seq,expected,54073)
    return labels,edge_audit.separate(raw)


def diagnose(p,text,prefix,*,exclude_reset=False):
    require(not collector.Grade(p,prefix).policy(text),'Outside the allowed module profile')
    labels,mat = pack(p)
    if exclude_reset:
        tb,mem,n = mat
        reset = sum(w for w,_ in p.inputs+(p.outputs if p.observer else []))-1
        require(tb.count('if(answer!==actual)')==1,'Unexpected comparator')
        # Skip only the observation. Apply the identical reset stimulus to the DUT.
        mat = tb.replace('if(answer!==actual)',f'if(!stimulus[{reset}] && answer!==actual)'),mem,n
    result = observation(challenge.simulate(prefix,mat,ports.strip_comments(text)))
    if result['status']=='counterexample':
        i = result['index']
        case,phase = labels[i%len(labels)]
        return dict(result,case=case,phase=phase,observations='perturbed' if i>=len(labels) else 'clean')
    require(result['status'] in ('pass','compile_error'),'Inconclusive simulation')
    return result


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    devices = {p.name:p for p in collector.design.objects()}
    cli.add_argument('task',choices=devices)
    cli.add_argument('file',type=Path)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--exclude-reset',action='store_true',
                     help='Diagnostic only. Suppress comparisons while rst is high.')
    args = cli.parse_args()
    print(json.dumps(diagnose(devices[args.task],args.file.read_text(),args.prefix,exclude_reset=args.exclude_reset)))
