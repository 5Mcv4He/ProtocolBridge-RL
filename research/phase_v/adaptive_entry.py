"""Opt-in production-test research panel. Keep all earlier diagnostic snapshots intact."""
from pathlib import Path

from research.phase_iv6.coverage import digest, read, require
from . import adaptive_gate as gate
from .channels import main
from .text_bank import TextBank

DATA = Path(__file__).resolve().parents[2]/'experiments/phase-v/adaptive'


class PolicyBank(TextBank):
    def receipts(self):
        return [DATA/'open.jsonl', DATA/'vcs.jsonl']

    def audit(self, prefix=None, replay=False):
        super().audit(prefix, replay)
        for name, pin in [
            ('costs', 'f6790553c9396d219f31708d04059be611cfb1e1b1bd38ba5b658899ffd406dd'),
            ('controls', '80c5e8fad98aa3b72121dddf70d1118afdae943e52a2ff2e0eadd953b75b2075'),
        ]:
            path = DATA/(name+'.jsonl')
            require(digest(path) == pin, 'Changed policy gate')
            if replay or name == 'costs':
                actual = gate.report() if name == 'costs' else gate.controls(prefix)
                require(list(read(path)) == list(actual), 'Policy evidence drift')

    def entries(self):
        for item, slot, p in super().catalog():
            yield dict(item, parent=p.base.name), slot, p

    def catalog(self):
        path = DATA/'panel.jsonl'
        require(digest(path) == 'b9060a7642064aa18463fcf9460fa0b25288bef73b4fa74f9599123d9fb15af3', 'Changed panel')
        items = list(self.entries())
        require([dict(i, slot=s) for i, s, _ in items] == list(read(path)), 'Changed task or verifier')
        yield from items


BANK = PolicyBank(gate, 'adaptive',
                  'daad971f474f249bb4d510998af659eb81e094ad5db340b2c97bad831906c36e',
                  '6422eb8e004f7f0e4d3016045c7538324d307d71f051885de4320644540b9bd5',
                  'policy.json', 'adaptive_diagnosis')


if __name__ == '__main__':
    main(BANK)
