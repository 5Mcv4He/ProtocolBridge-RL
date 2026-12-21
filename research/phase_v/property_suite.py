"""Property writing and repair with a closed syntax and a separate industrial cross-check."""
from dataclasses import asdict
from pathlib import Path

from research.phase_ii.audit import fingerprint,require
from research.phase_iv.audio_suite import v
from research.phase_iv.delivery import configuration
from research.phase_iv6.coverage import digest
from task_families.event_properties import verify as engine
from . import property_gate

EVIDENCE = Path('experiments/phase-v/properties-vcs.jsonl')
PIN = 'caae5b7f0ea39eff876244ae6bdff46908230c9563bc0644b95cac26e1aa166e'


class Properties:
    stem = 'properties'
    engine = engine

    def receipts(self):
        return [EVIDENCE,Path(property_gate.__file__)]

    def catalog(self):
        require(digest(EVIDENCE)==PIN,'Unqualified source')
        property_gate.audit(EVIDENCE)
        for p in engine.contracts.objects():
            for k in engine.STARTS:
                spec,start = p.spec(),p.source(k)
                meta = dict(task=p.name,kind=p.family,origin=k,spec=fingerprint(spec),
                            initial=fingerprint(start),verifier=v.api.digest(engine.Grade.identity()))
                slot = dict(meta,condition=v.api.digest(meta),bank=PIN,
                            feedback='category',arm=k,limits=asdict(v.Limits(3,False,actions=16,requests=16)))
                item = dict(file='property.sv',config=configuration(slot,'property.sv'),
                            family=p.family,activity='assertion',key=slot['condition'],runtime='direct')
                yield item,slot,p

    def bind(self,slot,root,prefix=None):
        for _,s,p in self.catalog():
            if s=={k:z for k,z in slot.items() if k!='trial'}:
                root.mkdir(parents=True,exist_ok=False)
                files = {'spec.md':root/'spec.md','property.sv':root/'property.sv'}
                files['spec.md'].write_bytes(p.spec().encode())
                files['property.sv'].write_bytes(p.source(s['origin']).encode())
                return dict(task_id=p.name,deliverable='property.sv'),files,engine.Grade(p),engine.Grade.replay
        raise ValueError('Unregistered property')
