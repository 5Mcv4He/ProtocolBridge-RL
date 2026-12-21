"""Event qualification and interrupts with shared interface observation."""
from . import supervisors
from .channels import Bank,main

SUPERVISORS = Bank(supervisors,'supervisors',
                   'c89887610757ba0405f6bfc22043ac654128598907343caeceadb47e7a41f80b',
                   'e609ba5996a9a77305cc9b2b079e470c33a03dab0516679dea6ae1371f7bb4ec')


if __name__=='__main__':
    main(SUPERVISORS)
