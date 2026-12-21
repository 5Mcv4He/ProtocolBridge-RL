"""Isolate pin and translation faults with bounded diagnostic patterns."""
from . import isolation
from .channels import main
from .text_bank import TextBank


ISOLATE = TextBank(isolation,'isolate',
                     'df6bb0edad685f459c59ca9cb1205d5b8230375eb9789a186df2cfde60093465',
                     'a2b9f626adb8290002c15d0a137920dd88c9b2462dda65f864a268c0bfb07232',
                     'stimulus.json','fault_isolation')


if __name__=='__main__':
    main(ISOLATE)
