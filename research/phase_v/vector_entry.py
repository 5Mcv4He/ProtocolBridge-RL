"""Generate coverage workloads on the same qualified receiver pairs."""
from . import coverage_gate
from .channels import main
from .text_bank import TextBank


VECTORS = TextBank(coverage_gate,'waveforms',
                     '2e8d263e438eaaa1164b72798c7484222a66a801f2923e3e88ef267f4e9b518f',
                     '93c781083e63729efc924afc81357d3078d3a2495734fff9747a78830c38451d',
                     'stimulus.json','coverage')


if __name__=='__main__':
    main(VECTORS)
