"""Generate one-bit programmable logic problems at an electrical sampling boundary."""
from dataclasses import dataclass
from itertools import product
from pathlib import Path

from research.phase_iii.settling import Line
from research.phase_ii.audit import fingerprint, require

PIN = 'launch slow late reset'
RULES = {
    'irq_set': ('pending clear enable',
                'Compute next pending. When enabled, a sampled high sets it even on clear. '
                'Otherwise clear removes it and no clear keeps the old value.'),
    'irq_clear': ('pending clear mask',
                  'Compute next pending. Clear always clears, even during a sampled high. '
                  'Otherwise latch any sampled high. Mask suppresses an external interrupt '
                  'output only and must never discard a pending event.'),
    'drop': ('full take retry',
             'A one-entry mailbox accepts a sampled high if free or drained on this edge. '
             'A blocked arrival is retried when retry=1. Assert the loss pulse only for '
             'a blocked, non-retried arrival. take drains an occupied entry.'),
    'spill': ('full take overflow clear',
              'Compute next sticky overflow. A one-entry mailbox cannot reuse a slot '
              'on its drain edge. Thus a sampled high while full is lost even on take. '
              'Clear removes prior overflow. A new loss always sets overflow.'),
    'rise': ('prev arm flush',
             'Emit one pulse on a low to high transition from prev to the sampled bit '
             'when armed, except that flush cancels the pulse.'),
    'filter': ('prev older acknowledged',
               'Emit a pulse if at least two of the current sample and the preceding '
               'two samples (prev and older) are high, unless already acknowledged.'),
}


@dataclass(frozen=True)
class Cell:
    kind: str

    def __post_init__(self):
        require(self.kind in RULES, 'Unknown boundary')

    @property
    def pins(self):
        return (PIN+' '+RULES[self.kind][0]).split()

    @property
    def name(self):
        return 'sampled_' + self.kind + '_v1'

    def rows(self):
        return product((0,1), repeat=len(self.pins))

    def spec(self):
        return f"""# Program the {self.kind} decision cell

Deliver only `decision.json`, the ON-set of one output. Use a JSON array of strings.
Each string is one product term with exactly {len(self.pins)} characters, one per input in this order:

`{' '.join(self.pins)}`

Use 0 to require low, 1 for high, - for either. Any matching term asserts the
output. If none match the output is zero. Use 1 to 16 terms,
no whitespace within a term, no labels or comments. The file is limited to
512 ASCII bytes. All bit combinations are specified. There is no term-count
optimization below this resource bound.

Each evaluation uses an independently discharged 1 pF line. If launch is
zero the line stays low. Otherwise a 0 to 1 volt linear ramp from 1.00 to
1.01 ns drives it through 1 kΩ for slow=0 or 2 kΩ for slow=1. The line
then charges monotonically. The receiver reads high after the 0.5 V
crossing. Characterized crossing times from time zero are 1.6982 ns for
1 kΩ and 2.3913 ns for 2 kΩ. Sample at 2 ns if late=0 or 3 ns if late=1.

All state inputs are values just before this edge. reset=1 always forces
the requested output to zero. Otherwise follow this rule.

{RULES[self.kind][1]}

Read both files, edit the decision terms, test, then explicitly submit.
"""

    def truth(self, bits):
        launch, slow, late, reset, *state = bits
        if reset:
            return 0
        _, volts = Line(1000*(1+slow), aperture=2+late).predict()
        event = launch and volts > .5
        x,y,z = state[:3]
        if self.kind=='irq_set':
            answer = 1 if event and z else (0 if y else x)
        elif self.kind=='irq_clear':
            answer = 0 if y else max(event, x)
        elif self.kind=='drop':
            available = not x or y
            answer = event and not available and not z
        elif self.kind=='spill':
            answer = 1 if event and x else (0 if state[3] else z)
        elif self.kind=='rise':
            answer = event and not x and y and not z
        else:
            answer = event+x+y>=2 and not z
        return int(answer)


def generate(cell, root, start=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    seed = start if start is not None else '["'+'-'*len(cell.pins)+'"]\n'
    text = cell.spec()
    (root/'spec.md').write_text(text)
    (root/'decision.json').write_text(seed)
    return dict(task_id=cell.name, deliverable='decision.json', initial=fingerprint(seed),
                spec=fingerprint(text))
