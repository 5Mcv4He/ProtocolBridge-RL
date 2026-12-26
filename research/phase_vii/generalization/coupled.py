"""Same labels and number of faults, one at a time or concentrated in pairs."""
from random import Random
from pathlib import Path
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import write
from . import interval,compound,pins,whole


def training(validate=False):
    rng=Random(725)
    forbidden={(p[1],bound) for _,a,b,_ in compound.BLOCKS.values() for p in (a,b) for bound in p[2:]}
    pairs=[(l,h) for l in range(1,45) for h in range(l+3,min(64,l+18)) if (l,h) not in forbidden]
    rng.shuffle(pairs)
    fit={'single':[],'together':[]}
    checks=[]
    for i in range(64):
        x=rng.choice('step_q cursor index_q position cycle sample_no tap'.split())
        a,b=pairs[2*i:2*i+2]
        ga,gb=rng.choice([('acc','keep'),('fold','last'),('update','watch'),('retain','capture')])
        def render(damage):
            lines=[]
            for j,(name,(lo,hi)) in enumerate([(ga,a),(gb,b)]):
                stmt=f'assign {name} = {x} == {lo};' if damage&(1<<j) else interval.solution(x,name,lo,hi)
                lines.extend(['wire '+name+';',stmt])
            return (whole.HEADER+f'\nwire [5:0] {x} = d[13:8];\nreg [7:0] sum,last_byte;\n'+'\n'.join(lines)+f"""
always @(posedge clk) begin
 if (rst) begin sum <= 0; last_byte <= 0; end
 else if (d[15]) begin
   if ({ga}) sum <= sum + d[7:0];
   if ({gb}) last_byte <= d[7:0];
 end
end
assign y = {{sum,last_byte}};
endmodule""")
        answer=render(0)
        desc='\n'.join(name+': '+interval.requirement(x,*span,'boundary') for name,span in [(ga,a),(gb,b)])
        for group,damage in [('single',1+i%2),('together',3*((i//2)%2))]:
            draft=render(damage)
            prompt=(draft+'\n'+desc+'\nReview both assignments. Either, neither or both may only accept '
                    'the first position. Restore the required ranges. Change nothing else. Return the entire module.')
            fit[group].append(dict(prompt=prompt,answer=answer))
        if validate:
            trace=[]
            seq=[]
            left=right=0
            for k in range(321):
                address=k%64
                sample=(k*17+9)%255+1
                enabled=int(k<=128 or k%3==1)
                rst=int(k in (0,230))
                seq.append((rst,(enabled<<15)+address*256+sample))
                if rst:
                    left=right=0
                elif enabled:
                    if address in range(a[0],a[1]+1):
                        left=(left+sample)%256
                    if address in range(b[0],b[1]+1):
                        right=sample
                trace.append(left*256+right)
            for kind in range(4):
                text=render(kind)
                require(whole.permitted(text),'Policy rejection')
                observed=pins.simulate(text,seq)[0]
                require((observed==trace)==(kind==0),'Training fault not witnessed')
                checks.append(dict(i=i,kind=kind,source=pin(text),wave=pin(str(observed)),
                                   errors=sum(u!=v for u,v in zip(trace,observed,strict=True))))
    return fit,checks


if __name__=='__main__':
    g=Path(sys.argv[1])
    fit,checks=training(True)
    write(g/'coupled-fit.json',fit)
    write(g/'coupled-check.json',checks)
