"""A framing monitor and a serial stereo receiver share sampled-pin tools."""
from . import media
from .channels import Bank,main


class FramedBank(Bank):
    def catalog(self):
        for item,slot,p in super().catalog():
            if not p.observer:
                item = dict(item,activity={'design':'module_design','scaffold':'completion'}.get(
                    slot['origin'],'module_repair'))
            yield item,slot,p


MEDIA = FramedBank(media,'media',
                   'db815156948e29495a57503c431695443420e73338ddd8234db7f2043da890fa',
                   '11eb166d439e5aab7be28d989615f69a81ed1aa5e0d4fe5e2d1a403faf87dda3')


if __name__=='__main__':
    main(MEDIA)
