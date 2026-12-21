"""Shared handoff for a sampled line and integrity-checked storage pages."""
from . import handoffs
from .channels import Bank,main



class HandoffBank(Bank):
    def catalog(self):
        for item,slot,p in super().catalog():
            if p.observer:
                item = dict(item,activity='checker_design')
            elif p.family==handoffs.design.PAGE and slot['origin']!='scaffold':
                item = dict(item,activity='module_design' if slot['origin']=='design' else 'module_repair')
            yield item,slot,p


HANDOFFS = HandoffBank(handoffs,'handoffs',
                   '4030789e4fcbc1a63a609d2de863180c53068d9314837c1de61276c516165968',
                   '59c4890d7d81f5cd701d8ab569b900c80a436abe18ee7d79e0b335c3ab77cf05')


if __name__=='__main__':
    main(HANDOFFS)
