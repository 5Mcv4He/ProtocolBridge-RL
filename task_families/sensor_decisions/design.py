"""Short design contracts derived from sensor acquisition and protection."""
from dataclasses import dataclass
from functools import cached_property
from task_families.pulse_controls import design as logic
from research.phase_iv6.coverage import require

STARTS = ('unqualified','decision')
LEVELS = ('event','retained','joint')
ENCODER = 'quadrature_decoder'
TRIP = 'temperature_trip'


@dataclass(frozen=True)
class Sample:
    family: str
    level: str

    @property
    def name(self):
        return f'{self.family}_{self.level}_v1'

    @property
    def inputs(self):
        names = ('a','b','new_a','new_b') if self.family==ENCODER else ('msb','mid','lsb')
        state = 'reverse' if self.family==ENCODER else 'hot'
        return ('rst','sample')+names+(() if self.level=='event' else (state,))

    @property
    def outputs(self):
        signals = (('step','reverse_d','illegal') if self.family==ENCODER else
                   ('upper','hot_d','alarm'))
        return signals if self.level=='joint' else (signals[LEVELS.index(self.level)],)

    @cached_property
    def space(self):
        return logic.space(self)

    def spec(self):
        if self.family==ENCODER:
            contract = ('Quadrature motion sensor. Previous AB is (a,b), new pair is (new_a,new_b). '
                        'Forward is the repeating cycle 00 01 11 10. A move by one position in either '
                        'direction asserts step. A move by two positions asserts illegal instead. '
                        'An unchanged code asserts neither. reverse_d is next direction, 1 for a reverse '
                        'step and 0 for a forward step. On all other transitions keep prior reverse.')
        else:
            contract = ('Thermal protection. Unsigned sample (msb,mid,lsb), msb most significant. '
                        'At or above 5 assert upper and set hot_d. At or below 2 clear hot_d. '
                        'Between thresholds keep previous hot. upper is zero below 5. '
                        'Assert alarm only when entering hot from cold on this sample.')
        rule = (' When sample=0 suppress all event outputs and retain prior direction or hot flag. '
                'Only implement outputs listed below. If state is absent only the event is required.')
        return logic.description(self,contract+rule)

    def expected(self,row):
        rst,enabled,*data = row
        if rst:
            return (0,)*len(self.outputs)
        prev = data.pop() if self.level!='event' else 0
        if self.family==ENCODER:
            order = [(0,0),(0,1),(1,1),(1,0)]
            delta = (order.index(tuple(data[2:]))-order.index(tuple(data[:2])))%4 if enabled else 0
            step = delta in (1,3)
            outputs = (step,delta==3 if step else prev,delta==2)
        else:
            value = sum(w*x for w,x in zip((4,2,1),data,strict=True))
            up = enabled and value>=5
            state = up or (prev and (not enabled or value>2))
            outputs = (up,state,state and not prev)
        selected = outputs if self.level=='joint' else (outputs[LEVELS.index(self.level)],)
        return tuple(map(int,selected))

    def source(self,kind):
        require(kind in STARTS+('good','alternate'),'Unknown variant')
        enable = "1'b1" if kind=='unqualified' else 'sample'
        alt = kind=='alternate'
        if self.family==ENCODER:
            x,y = '(a ^ new_a)','(b ^ new_b)'
            moved = f'(({x} | {y}) & ~({x} & {y}))' if alt else f'({x} ^ {y})'
            if kind=='decision':
                moved = f'({x} | {y})'
            pulse = f'({enable} & {moved})'
            backward = '~(a ^ new_b)' if alt else '(b ^ new_a)'
            state = f'(({pulse} & {backward}) | (~{pulse} & reverse))'
            alarm = f'{enable} & {x} & {y}'
        else:
            high = '(msb & mid) | (msb & lsb)' if alt else 'msb & (mid | lsb)'
            if kind=='decision':
                high = 'msb & mid'
            pulse = f'({enable} & ({high}))'
            keep = '~(~msb & (~mid | ~lsb))' if alt else '(msb | (mid & lsb))'
            state = f'({pulse} | (hot & (~{enable} | {keep})))'
            alarm = f'{pulse} & ~hot'
        values = (pulse,state,alarm) if self.level=='joint' else ((pulse,) if self.level=='event' else (state,))
        return ''.join(f'assign {k} = ~rst & ({v});\n' for k,v in zip(self.outputs,values,strict=True))


def objects():
    for family in (ENCODER,TRIP):
        for level in LEVELS:
            yield Sample(family,level)
