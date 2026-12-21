"""Open enumeration with industrial qualification of fixed candidate controls."""
from pathlib import Path
from . import cones
from .channels import Bank,main


class ConeBank(Bank):
    def receipts(self):
        base = Path(__file__).resolve().parents[2]/'experiments'/'phase-v'
        return [base/'cones-open.jsonl',base/'cones-industrial.jsonl']

    def catalog(self):
        for item,slot,p in super().catalog():
            job = {'design':'implementation','missing':'completion'}.get(
                slot['origin'],'equivalence_repair')
            yield dict(item,activity=job),slot,p


CONES = ConeBank(cones,'cones',
                 '2c9abbd3d238088e6cf6521de315f3db74657b2b64e69c76de9495c4130c6273',
                 '4cb7d12f7d5619e158cbc705572630c71a345c431129d04b0b12b1e59d3b481b')


if __name__=='__main__':
    main(CONES)
