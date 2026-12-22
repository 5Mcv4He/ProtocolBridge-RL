"""Use the direct Agent contract for stream RTL, monitors and production tests."""
import sys
from research.phase_iv6.coverage import read,require
from .channels import Bank,main,v
from .text_bank import TextBank
from . import stream_gate,ownership


class Pinned:
    def catalog(self):
        panel = self.receipts()[0].parent/'stream'/'panel.jsonl'
        require(v.sha(panel)=='c9106bf6bb47929cd5539df318587d702c6d29725468df08898c8b0a570e24d8',
                'Panel changed')
        expected = [r for r in read(panel) if r['file']==self.filename]
        current = list(super().catalog())
        require(expected==[dict(i,slot=s) for i,s,_ in current],'Unqualified version')
        yield from current


class StreamBank(Pinned,Bank):
    filename = 'target.sv'


class ProbeBank(Pinned,TextBank):
    def audit(self,prefix=None,replay=False):
        super().audit(prefix,replay)
        controls = self.receipts()[0].parent/'stream'/'controls.jsonl'
        require(v.sha(controls)=='6317c6aaa961dbdfc984f1cdc6ded82013278ab25d6338b3a4bbbb5a8e742a1d',
                'Changed test controls')
        if replay:
            require(list(read(controls))==list(stream_gate.check(prefix)),'Grading drift')


STREAMS = StreamBank(ownership,'stream',
               '0058a155b46e52eb42594b8d70a2c478feead1d0ed923e6e3ed2ac664afa6d4b',
               'e2cd5eba55b249d9a98c0cfd8144305a13b475b5030c8b51a1f4f0a130a1aa16')
PROBES = ProbeBank(stream_gate,'probes',
                   'be2a7d2d0bd4cdc057d58c22f95f9ff29abc8cda68baf0fbfbb0e9007c80999c',
                   '09c82add2463e497f00d4deec05f451c3a89c80f446c76a3d40569f5ec406270',
                   'stimulus.json','fault_isolation')


if __name__=='__main__':
    if sys.argv[1:2]==['probes']:
        del sys.argv[1]
        main(PROBES)
    else:
        main(STREAMS)
