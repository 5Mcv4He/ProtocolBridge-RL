"""Minimum interrupt experiment derived from a real early acknowledgement."""
from . import diagnosis
from .channels import main
from .text_bank import TextBank

class InterruptBank(TextBank):
    def catalog(self):
        for item,slot,job in super().catalog():
            if job.goal=='expose':
                item = dict(item,activity='defect_detection')
            yield item,slot,job


DIAGNOSIS = InterruptBank(diagnosis,'diagnosis',
                     '437e7126c866c80079c57c9570a1a7fb534b7fcf1560ad432f39b415f25e5ccc',
                     '4faf6cb2bb32955f941fe294576800c76cc2c0c0189b049e0c83152bc341f5a6',
                     'stimulus.json','fault_isolation')


if __name__=='__main__':
    main(DIAGNOSIS)
