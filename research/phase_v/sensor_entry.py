"""Sample-qualified protection and encoder controls."""
from . import sensor
from .text_bank import TextBank
from .channels import main

SENSOR = TextBank(sensor,'sensor',
                  '74b65d57866121f16b8ae31d6020e98b66eb331dc41764fb2c736c34ef4cb252',
                  '979f5e921747e15816e0d30704a3cff7a54a3e08230b916cf8952748a441e541',
                  'target.sv','control_repair')


if __name__=='__main__':
    main(SENSOR)
