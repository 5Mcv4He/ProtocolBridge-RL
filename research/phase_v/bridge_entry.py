"""Research entries for bounded bridge designs and reference scoreboards."""
from . import bridges
from .channels import Bank,main

BRIDGES = Bank(bridges,'bridges',
               '1ab255d8df5079906ec3bd0c9dd966958f81ae9cd5fc8de5d63b7ac9bd620415',
               'b474e951f27db2c1732ac4bc5491042bd0f7ac8c0b81111dcf4f02efc9b1ecf0')


if __name__=='__main__':
    main(BRIDGES)
