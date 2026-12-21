"""Measured partition audit and cell-count optimization under fixed boundaries."""
from . import mapped
from .channels import main
from .text_bank import TextBank


class Mapping(TextBank):
    def receipts(self):
        return [mapped.design.OPEN,mapped.design.DC]

    def catalog(self):
        for item,s,c in super().catalog():
            if c.goal!='diagnose':
                item = dict(item,activity='structure_optimization')
            yield item,s,c


MAPPING = Mapping(mapped,'mapping',
                  '72c1f012088228c87c7627a43561191ad4b3ec20946d465b1b7376d8bc4e7d23',
                  'dfe239034fd171bb0c7157f7265f1d7ab021d5900cf967a122e020442e8943ee',
                  'partition.json','report_analysis')


if __name__=='__main__':
    main(MAPPING)
