"""Four bit cells and a March sequencer. Reads observe the pre-write value."""
from itertools import product

NAME = 'march_array'
OPS = tuple(d+op for d,op in product('UD','01R+-'))
FAULTS = ('clean','stuck','slow','destructive','coupled','alias','reverse','open')
TEXT = """Four one-bit cells at addresses 0 to 3 start at zero. Each instruction
sweeps all four addresses up (U, 0 first) or down (D, 3 first).
Append 0 or 1 to write that bit, R to read, + to read then write 1,
or - to read then write 0. Both actions on one address finish before
moving on. Capture one bit for every read, in order. No reset between
instructions. A destructive read returns the old bit before changing it.
A device has at most one of these defects.
stuck: cell 1 always stores zero.
slow: cell 2 cannot make a 0 to 1 transition on a write.
destructive: reading cell 3 clears it.
coupled: a 0 to 1 write transition on cell 1 clears cell 2.
alias: all accesses to address 3 use physical cell 2 instead.
reverse: a 0 to 1 write transition on cell 2 clears cell 1.
open: cell 2 always stores zero. All other accesses are ideal."""


def pins(op):
    for address in (range(4) if op[0]=='U' else reversed(range(4))):
        if op[1] in 'R+-':
            yield address
        if op[1]!='R':
            yield address+4+4*int(op[1] in '1+')


def tick(fault,state,cmd):
    address = cmd%4
    if fault=='alias' and address==3:
        address = 2
    old = state[address]
    memory = list(state)
    if cmd<4:
        if fault=='destructive' and address==3:
            memory[address] = 0
        return tuple(memory),old
    value = int(cmd>=8)
    if fault=='stuck' and address==1 or fault=='slow' and address==2 and not old:
        value = 0
    if fault=='coupled' and address==1 and old==0 and value:
        memory[2] = 0
    if fault=='reverse' and address==2 and old==0 and value:
        memory[1] = 0
    if fault=='open' and address==2:
        value = 0
    memory[address] = value
    return tuple(memory),None


INITIAL = (0,0,0,0)


def advance(state,op):
    return state


def complete(state):
    return True


# Independent RTL uses a packed addressable word, not the Python array operations.
RTL = """
module device #(parameter F=0)(input clk,rst, input [3:0] cmd, output q);
  reg [3:0] mem;
  wire [1:0] addr = F==5 && cmd[1:0]==3 ? 2'd2 : cmd[1:0];
  wire rd = !cmd[3] && !cmd[2];
  assign q = !rst && rd && mem[addr];
  always @(posedge clk)
    if (rst) mem <= 4'b0;
    else if (rd) begin
      if (F==3 && addr==3) mem[3] <= 0;
    end else begin
      if (!(F==7 && addr==2) && !(F==1 && addr==1) && !(F==2 && addr==2 && cmd[3]))
        mem[addr] <= cmd[3];
      if (F==6 && addr==2 && !mem[2] && cmd[3]) mem[1] <= 0;
      if (F==4 && addr==1 && !mem[1] && cmd[3]) mem[2] <= 0;
    end
endmodule
"""
