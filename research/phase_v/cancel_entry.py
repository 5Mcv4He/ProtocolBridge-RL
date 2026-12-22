"""Research-only tasks derived from two Standard submissions. Do not split from their parents."""
from research.phase_iv6.coverage import digest, read, require
from . import cancel_gate
from .channels import main
from .response_recheck import DATA
from .text_bank import TextBank


class CancelBank(TextBank):
    def receipts(self):
        return [DATA/'cancel-open.jsonl',DATA/'cancel-vcs.jsonl']

    def audit(self,prefix=None,replay=False):
        super().audit(prefix,replay)
        for name,pin,run in [('cancel-universe','a54d58e8d14b944329d55d7a490f7c740b8991403bc3ac66b2155aa45b4c3536',lambda: cancel_gate.exhaustive()),
                             ('cancel-controls','ffc0dad721395aa2bdec0dee4b134f35f89c33241c9af32fda1cf54aafa96375',lambda: cancel_gate.controls(prefix))]:
            path = DATA/(name+'.jsonl')
            require(digest(path)==pin,'Missing challenge data')
            if replay:
                require(list(run())==list(read(path)),'Different cancellation controls')

    def entries(self):
        for item,slot,p in super().catalog():
            yield dict(item,parents=list(cancel_gate.model.TRIALS)),slot,p

    def catalog(self):
        path = DATA/'cancel-panel.jsonl'
        require(digest(path)==PIN, 'Changed panel')
        entries = list(self.entries())
        require([dict(i,slot=s) for i,s,_ in entries]==list(read(path)), 'Changed inputs')
        yield from entries


PIN = '4c8a0af3d36281e6a1beb8fb99128718e13c34136189a1830061f3a2b2c0747b'
BANK = CancelBank(cancel_gate,'cancellation','62dc0b8f3151b87f5a5980758e253f790ea45a446aa5a904ad429d324816045f',
                  'e48ef614c3bd81ee12d6a770850477faf2ade17fdf2001aab688809369c20a30','stimulus.json','fault_isolation')

if __name__=='__main__':
    main(BANK)
