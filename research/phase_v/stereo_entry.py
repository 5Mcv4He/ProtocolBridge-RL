"""The stereo calibration lab shares a parent with the Standard receivers."""
from research.phase_iv6.coverage import digest, read, require
from . import stereo_gate as gate
from .channels import main
from .response_recheck import DATA as PREVIOUS
from .text_bank import TextBank

DATA = PREVIOUS.parent/'channel-change'


class StereoBank(TextBank):
    def receipts(self):
        return [DATA/'open.jsonl',DATA/'vcs.jsonl']

    def audit(self,prefix=None,replay=False):
        super().audit(prefix,replay)
        for tag,pin in [
            ('coverage','0e904d46effa3e174ab6e26009d341ff2520463edadc14ad1d59cf6c25efe478'),
            ('controls','8e1dc9399eab40dbe18d4597d208beec5c27a485ba156773261d454f622e1379')]:
            path = DATA/(tag+'.jsonl')
            require(digest(path)==pin,'Changed stereo evidence')
            if replay:
                current = gate.coverage() if tag=='coverage' else gate.controls(prefix)
                require(list(current)==list(read(path)),'Calibration controls changed')

    def entries(self):
        for item,slot,problem in super().catalog():
            yield dict(item,parent=gate.design.design.AUDIO),slot,problem

    def catalog(self):
        path = DATA/'panel.jsonl'
        require(digest(path)==PIN,'Changed stereo panel')
        items = list(self.entries())
        require([dict(item,slot=s) for item,s,_ in items]==list(read(path)),'Stereo panel drift')
        yield from items


PIN = '89c70583540942d7ec3dccdda4fc591bbfd085b9500fa6a2f0619affbbfdd653'
BANK = StereoBank(gate,'stereo',
                  'b321c5276f67a5a6429dbf36f8e22cdc11ed00592a15e264c4dea562c427e4dc',
                  'eee86ab6a97b5f7b314b4fba47a7d8d12f56772c22109074052ef22e5a5e7817',
                  'stimulus.json','stereo_calibration')


if __name__=='__main__':
    main(BANK)
