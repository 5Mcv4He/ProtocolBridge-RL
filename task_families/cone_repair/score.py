"""Independent complete truth tables, including negative ties and clipping."""
from fractions import Fraction
from random import Random
from .design import FIR,MODES

STAGES = ('public','terminal','heldout')


def expected(c,d):
    if c.family==FIR:
        signed = [((d>>i)+8)%16-8 for i in (8,4,0)]
        value = round(Fraction(sum(x*k for x,k in zip(signed,MODES[c.mode],strict=True)),4))
        fixed = min(7,max(-8,value))
        return (fixed&15)+16*(fixed!=value)
    word = format(d,'08b')
    counts = dict(population=word.count('1'),leading_zero=8-len(word.lstrip('0')),
                  trailing_zero=8-len(word.rstrip('0')),
                  adjacent_changes=sum(a!=b for a,b in zip(word,word[1:])))
    count = counts[c.mode]
    return count or 16


def material(c,role):
    seed = (511,7001,2371)[STAGES.index(role)]
    values = list(range(1<<c.width))
    Random(seed).shuffle(values)
    rows = ''.join(format(x,f'0{c.width}b')+format(expected(c,x),'05b')+'\n' for x in values)
    n = len(values)
    text = f"""module monitor;
reg [{c.width+4}:0] vectors [0:{n-1}];
reg [{c.width-1}:0] stimulus;
reg [4:0] answer;
wire [4:0] actual;
target device(stimulus, actual);
integer i;
initial begin
  $readmemb("input.mem",vectors);
  for(i=0;i<{n};i=i+1) begin
    {{stimulus,answer}}=vectors[i];
    #1;
    if(answer!==actual) begin
      $display("DIFF %0d pins %b %b",i,answer,actual);
      $finish;
    end
  end
  $display("COMPLETE {n}");
  $finish;
end
endmodule
"""
    return text,rows,n
