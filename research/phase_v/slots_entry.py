"""Two synchronous return-path designs and their shadow scoreboards."""
from . import slots
from .channels import Bank,main



SLOTS = Bank(slots,'slots',
                   'f7ccd81a2498a1585f3dc6e9aadf49c1be68cd85e58fe2af947b93db91bece3b',
                   '6b5b38f2550def07d9f72e2515c6c7183b4cd25a5396e22e8ce58ad647bf7f17')


if __name__=='__main__':
    main(SLOTS)
