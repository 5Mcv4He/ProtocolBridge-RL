"""Specification-dependent test programs. Public inputs only, separate from Standard."""

from research.phase_iv6.coverage import digest, read, require
from . import response_gate as gate
from .channels import main
from .response_recheck import DATA
from .text_bank import TextBank


class ProbeBank(TextBank):
    def receipts(self):
        return [DATA/'open.jsonl', DATA/'vcs.jsonl']

    def audit(self, prefix=None, replay=False):
        super().audit(prefix, replay)
        for tag,pin in [
            ('coverage','0452f45559939add9c12f33110a2f51e37fb8b80ff1e060455f10e5add9dfbff'),
            ('controls','94863298c36ee7c90b1211dd2e1d59cf44d493ef46c7f76c20dfa3355abce86c')]:
            path = DATA/(tag+'.jsonl')
            require(digest(path)==pin,'Changed probe evidence')
            if replay:
                current = gate.coverage() if tag=='coverage' else gate.controls(prefix)
                require(list(current)==list(read(path)),'Probe controls changed')

    def entries(self):
        for item,slot,problem in super().catalog():
            yield dict(item,parent=problem.base),slot,problem

    def catalog(self):
        path = DATA/'panel.jsonl'
        require(digest(path)==PIN, 'Changed probe panel')
        items = list(self.entries())
        require([dict(item,slot=s) for item,s,_ in items]==list(read(path)),'Probe drift')
        yield from items


PIN = 'd42b4b4f1f7b866fdcebc3881cccd04b7f6a9192d1cc28a6f8669eadad4eaba1'
BANK = ProbeBank(gate,'responses',
                 'e854a2512db88823c928e6446a5c7cb191cd5c8553f20c8612aaf24b02c75361',
                 'd70beab2811bbe14b3864208d84cca0e3802637ddf14b0eb7335cb8201b4d983',
                 'stimulus.json','response_isolation')


if __name__=='__main__':
    main(BANK)
