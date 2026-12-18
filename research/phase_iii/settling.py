"""First order step at a finite aperture. SI inputs expressed in ohm, pF and ns."""
from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class Line:
    resistance: int
    capacitance: int = 1
    aperture: int = 2

    def __post_init__(self):
        for x, lo, hi in ((self.resistance, 500, 3000), (self.capacitance, 1, 3),
                          (self.aperture, 2, 8)):
            if type(x) is not int or not lo <= x <= hi:
                raise ValueError('Out of characterized domain')

    def deck(self, refined=True):
        option = '.option delmax=1p reltol=1e-5\n' if refined else ''
        return f"""Interconnect step
Vin in 0 DC 0 PWL(0 0 1n 0 1.01n 1 10n 1)
R1 in out {self.resistance}
C1 out 0 {self.capacitance}p
{option}.tran 1p 10n
.measure tran t50 WHEN v(out)=0.5 RISE=1
.measure tran sample FIND v(out) AT={self.aperture}n
.end
"""

    def predict(self):
        # Convolution of a unit ramp of duration 10 ps with an ideal RC.
        tau = self.resistance * self.capacitance / 1000
        c = math.expm1(.01/tau) * tau / .01
        return 1 + tau * math.log(2*c), 1 - c * math.exp((1-self.aperture)/tau)

    def compare(self, ns, volts):
        t, v = self.predict()
        if not (0 < volts < 1 and abs(ns-t) <= .010 and abs(volts-v) <= .005):
            raise ValueError('Outside timing or voltage tolerance')
        if min(abs(ns-self.aperture), abs(t-self.aperture)) <= .010:
            return 'boundary'
        if (volts > .5) != (ns < self.aperture) or volts == .5:
            raise ValueError('Inconsistent sample')
        return 'settled' if volts > .5 else 'late'


def measurements(log):
    if '***** job concluded' not in log or '**error**' in log.lower():
        raise ValueError('Incomplete transient')
    def value(name):
        tokens = re.findall(rf'(?m)^[ \t]*{name}=[ \t]*(\S+)', log)
        if len(tokens) != 1:
            raise ValueError('Missing or duplicate measurement')
        m = re.fullmatch(r'([0-9]+(?:[.][0-9]*)?(?:[eE][+-]?[0-9]+)?)([munp]?)', tokens[0])
        if not m:
            raise ValueError('Invalid measurement')
        return float(m[1]) * {'':1., 'm':1e-3, 'u':1e-6, 'n':1e-9, 'p':1e-12}[m[2]]
    return value('t50')*1e9, value('sample')


def review(rows):
    required = {(r, False) for r in (1000, 2000)} | {(r, True) for r in (1000, 1440, 2000)}
    if len(rows)!=len(required) or {(r['ohm'], r['refined']) for r in rows}!=required:
        raise ValueError('Incomplete refinement')
    from hashlib import sha256
    for r in rows:
        line = Line(r['ohm'])
        if (r['exit']!=0 or not r['elapsed']>0 or type(r['refined']) is not bool
                or sha256(line.deck(r['refined']).encode()).hexdigest()!=r['deck']
                or line.compare(r['crossing_ns'], r['sample_v'])!=r['outcome']):
            raise ValueError('Unbound measurement')
        t, v = line.predict()
        yield dict(ohm=r['ohm'], refined=r['refined'], outcome=r['outcome'],
                   error_ps=round((r['crossing_ns']-t)*1000, 4),
                   error_mv=round((r['sample_v']-v)*1000, 4))


if __name__=='__main__':
    import json
    from pathlib import Path
    for record in review(json.loads(Path('experiments/phase-iii/lines.json').read_text())):
        print(record)
