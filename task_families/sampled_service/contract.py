"""Combine a measured local enable and selected service rules. No PHY claim."""
from dataclasses import dataclass
from itertools import product
from task_families.lin_service import contract as service,controls
from task_families.sampled_cell import generate,verify
from research.phase_iii.settling import Line
from research.phase_ii.audit import require


@dataclass(frozen=True)
class Contract:
    kind: str
    variant: int

    @property
    def core(self):
        return service.Contract(self.kind,self.variant)

    @property
    def name(self):
        return self.core.name+'_sampled_enable'

    @property
    def inputs(self):
        return self.core.inputs+['launch','slow','late']

    @property
    def outputs(self):
        return self.core.outputs

    def rows(self):
        return product((0,1),repeat=len(self.inputs))

    def expected(self,bits):
        require(len(bits)==11,'Wrong width')
        *front,launch,slow,late = bits
        _,voltage = Line(1000*(slow+1),aperture=late+2).predict()
        if not launch or voltage<=.5:
            front[self.inputs.index('selected')] = 0
        return self.core.expected(front)

    def spec(self):
        base = self.core.spec()
        timing = generate.Cell('drop').spec().split('Each evaluation uses ')[1].split('All state inputs')[0]
        rule = """
A separate local enable line controls admission of NEW frames and headers.
It is independent of the serial bus. Apply the service rule as if selected
were the logical AND of the selected input and the sampled enable bit.
Every other input remains unchanged. A low sample never suppresses
management of previously stored state. Reset retains its priority.

Each evaluation uses """+timing
        return base.replace(
            ' '.join(self.core.inputs),' '.join(self.inputs)).replace(
            'Deliver exactly',rule+'Deliver exactly')


def family():
    for c in service.family():
        yield Contract(c.kind,c.variant)


def program(c,label):
    """Keep faults in the local enable path separate from policy defects."""
    guard = '(launch & (~slow | late))'
    if label=='alternate':
        guard = '((launch & ~slow) | (late & launch))'
    elif label=='fast_assumed':
        guard = 'launch'
    elif label=='late_only':
        guard = '(launch & late)'
    elif label=='ignored':
        guard = "1'b1"
    elif label not in ('reference','management','policy','both'):
        raise ValueError('Unknown starting condition')
    if label=='both':
        guard = 'launch'
    profile = 'lifecycle' if label in ('policy','both') else (
              'alternate' if label=='alternate' else 'reference')
    source = controls.program(c.core,profile).replace('selected',f'(selected & {guard})')
    if label=='management':
        target = dict(mailbox='remove',reply='consume',notify='pending_next')[c.kind]
        source = source.replace(f'assign {target} = ~reset &',f'assign {target} = ~reset & {guard} &')
    return source


GOOD = ('reference','alternate')
NEGATIVE = ('fast_assumed','late_only','ignored','management','policy','both')


def monitor(c,role):
    """Integer threshold comparison and separately written service equations."""
    fast,slow = verify.timing()
    n = 1<<len(c.inputs)
    order = dict(public='i',terminal=f'{n-1}-i',heldout='i^(i>>1)')[role]
    spec = [s.replace('selected','admit') for s in controls.equations(c.core)]
    return f"""module monitor;
reg [{len(c.inputs)-1}:0] pins;
wire {','.join(c.inputs)};
assign {{{','.join(c.inputs)}}}=pins;
wire admit = selected && launch && ((late ? 30000 : 20000) > (slow ? {slow} : {fast}));
wire [2:0] got;
wire [2:0] want = reset ? 3'b0 : {{{','.join(spec)}}};
policy dut({','.join(c.inputs)},got[2],got[1],got[0]);
integer i;
initial begin
 for(i=0;i<{n};i=i+1) begin
  pins={order}; #1;
  if(got!==want) begin
   $display("DIFF %0d decision %h %h",i,want,got);
   $finish;
  end
 end
 $display("COMPLETE {n}"); $finish;
end
endmodule
""",'',n
