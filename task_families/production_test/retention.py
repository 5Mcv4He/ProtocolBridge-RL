"""A retention domain operated from an always-on test controller."""
NAME = 'retention_island'
OPS = ('L','H','S','F','T','I','P','W','R','U','N')
FAULTS = ('clean','bypass','lost','late','stale','ignored')
TEXT = """One live bit and one saved bit start at zero in RUN. L/H write live
to 0/1. S copies live to saved. F/T write 0/1 to live AND save the
new value. Saved is otherwise unchanged, even across power loss.
In RUN use L H S F T or I. I isolates the output and enters CLAMP.
In CLAMP only P is legal. P removes power, clears live and enters OFF.
W powers up from OFF to WAKE with live still zero. R is mandatory in
WAKE and restores saved to live while still isolated. U is mandatory
next and releases isolation, returning to RUN. N is an idle cycle legal
in any state. End in RUN. Sample the output after every instruction,
including the last. The output is live in RUN and zero elsewhere.
A device has at most one of these defects.
bypass: the isolation clamp never hides live.
lost: P clears saved too.
late: after U the clamp remains active for one extra sample.
stale: F and T save the previous live value.
ignored: S does nothing. All other behavior is ideal."""

INITIAL = (0,0,0,0)


def pins(op):
    # Sample on the following cycle without changing the device.
    return (OPS.index(op),15)


def advance(state,op):
    if op=='N':
        return state
    if state==0 and op in OPS[:5]:
        return 0
    if op==OPS[5+state]:
        return (state+1)%5
    return None


def complete(state):
    return state==0


def tick(fault,state,cmd):
    live,saved,phase,delay = state
    if cmd==15:
        visible = phase==0 and not delay or fault=='bypass'
        return state,int(visible and live)
    op = OPS[cmd]
    if op in ('F','T'):
        saved = live if fault=='stale' else int(op=='T')
    if op in ('L','H','F','T'):
        live = int(op in ('H','T'))
    if op=='S' and fault!='ignored':
        saved = live
    if op=='P':
        live = 0
        if fault=='lost':
            saved = 0
    if op=='R':
        live = saved
    return (live,saved,advance(phase,op),int(op=='U' and fault=='late')),None


RTL = """
module device #(parameter F=0)(input clk,rst, input [3:0] cmd, output q);
  reg live,retained,iso,delay;
  assign q = !rst && cmd==15 && live && (F==1 || !(iso || delay));
  always @(posedge clk)
    if (rst) begin
      live <= 0; retained <= 0; iso <= 0; delay <= 0;
    end else if (cmd!=15) begin
      delay <= F==3 && cmd==9;
      case (cmd)
        0,1: live <= cmd[0];
        2: if (F!=5) retained <= live;
        3,4: begin live <= cmd==4; retained <= F==4 ? live : cmd==4; end
        5: iso <= 1;
        6: begin live <= 0; if (F==2) retained <= 0; end
        8: live <= retained;
        9: iso <= 0;
        default: ;
      endcase
    end
endmodule
"""
