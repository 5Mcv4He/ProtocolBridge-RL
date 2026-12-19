"""External port budgets. Correlations are between modes, never within a mode."""
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class Port:
    early: int
    late: int
    shortest: int
    longest: int
    first: int
    second: int

    def budget(self,output):
        if output:
            return [self.shortest-self.first-self.late,self.longest+self.second-self.early]
        return [self.first+self.shortest+self.early,self.second+self.longest+self.late]


@dataclass(frozen=True)
class Contract:
    name: str
    modes: tuple

    def limits(self):
        result = {}
        for k,ports in zip('abyz',zip(*self.modes,strict=True),strict=True):
            values = [p.budget(k in 'yz') for p in ports]
            result[k] = [min(x for x,_ in values),max(y for _,y in values)]
        return result

    def start(self,k):
        if k=='blank':
            return ''
        values = self.limits()
        if k in ('inputs','outputs'):
            for key in ('ab' if k=='inputs' else 'yz'):
                values[key] = [0,0]
        elif k=='hold':
            for port in 'yz':
                values[port][0] = -values[port][0]
        elif k=='setup':
            for port in 'ab':
                values[port][1] += 50
        elif k=='swapped':
            values['z'],values['y'] = values['y'],values['z']
        elif k=='reverse':
            values = dict(reversed(list(values.items())))
        elif k!='reference':
            raise ValueError(k)
        return json.dumps(values)

    def spec(self):
        table = '\n'.join(f"{i} {k} {p.early} {p.late} {p.shortest} {p.longest} {p.first} {p.second}"
                           for i,mode in enumerate(self.modes) for k,p in zip('abyz',mode,strict=True))
        return f"""Deliver external I/O constraints for a two-register synchronous device.
The internal clock edge is at time 0. Inputs a,b arrive from two launch
registers. Output pins y,z drive two external capture registers. Each external
clock edge may occur anywhere in [early,late] relative to the internal
edge. A negative offset means an earlier clock. All quantities are ps.
The table lists mutually exclusive operating modes. Within each mode the
ranges are independent. Never combine conditions from two modes on one path.

mode port early late wire_min wire_max first second
{table}

For inputs, first and second are min and max external clock-to-Q. Specify
the earliest and latest possible arrivals at our pins relative to time 0.
For outputs, first is receiver hold and second is receiver setup. Use signed
SDC output delays. With requested pair [min,max], our earliest output
transition must be at or after -min, and the latest at or before period-max.
At the receiver, new data may reach it no earlier than the current external
edge plus hold, and must arrive no later than its next edge minus setup.
Single-cycle common period, no added uncertainty or multicycle exceptions.
Report the tightest common pair covering all modes for each port. Do not
add a period to any constraint. No extra guard band.

Replace constraints.json with one ASCII JSON object, keys a,b,y,z exactly
once. Each value is [min,max] in integer ps, -3000..3000, min <= max.
At most 512 bytes. A starting budget may be absent, incomplete (zeros) or
incorrect. Check all four ports. Submit the entire file explicitly.
"""


def targets():
    # Paired profiles: the same board, then clock movement, then mode coupling.
    for board in range(2):
        x = board*25
        pins = ((80+x,300+x),(160,370),(160-x,200),(300,240+x))
        wires = ((30,110),(60,150),(40+x,120+x),(70,190))
        ideal = tuple(Port(0,0,*w,*p) for w,p in zip(wires,pins,strict=True))
        moving = tuple(Port(a-x,b+x,*w,*p) for (a,b),w,p in zip(
            ((-40,60),(30,90),(-80,-10),(15,100)),wires,pins,strict=True))
        other = (Port(45,135,10,40,60+x,180), Port(-80,-5,80,115,220,450),
                 Port(20,130,100,150,65,300), Port(-85,0,15,230,340,120))
        for name,modes in [('ideal',(ideal,)),('skew',(moving,)),('modes',(moving,other))]:
            yield Contract(f'links_{board}_{name}',modes)
