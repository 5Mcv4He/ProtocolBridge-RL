"""Research entries for the pending-frame and deferred-commit contracts."""
from . import services
from .channels import Bank,main

SERVICES = Bank(services,'services',
                'defabadaa696843941ac47ee76de08cf0e642fce6f6298005cfbed47275ca739',
                '5c53dbd359366bbbd04482e9e943cb3237bd58e63319e366e7d60fc911c0c5de')


if __name__=='__main__':
    main(SERVICES)
