"""Decoded frame services with integrity and publication control."""
from . import frames
from .channels import Bank,main



FRAMES = Bank(frames,'frames',
                   '7807c0c45031c1fea64b27499347995c6494912069fb0fb8eca088087bc47ad9',
                   '9165d997a0ed479e264d943b69fa1019218a747ce046b9fffaa43bfac7cac137')


if __name__=='__main__':
    main(FRAMES)
