"""Serial register fault localization with an open pin-level grader."""
from . import radio_gate
from .channels import Bank,main


RADIO = Bank(radio_gate,'radio',
             '41cba357e7cc443c38341fa1cc6062cca765e299e3c96e6713395f06f7344ee3',
             'ce99dfa76f5437f895d633f4450883b8ff47d7ea65d84d1541ab8072c35af014')


if __name__=='__main__':
    main(RADIO)
