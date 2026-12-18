"""Drive four fixed controllers with a validated vector and observe all twelve pins."""
from pathlib import Path
from functools import lru_cache

from task_families.sampled_service import verify as parent
from task_families.sampled_cell.session import stable
from research.phase_ii import intervention as v
from research.phase_ii.audit import fingerprint,require
from . import case


def identity():
    return dict(base=parent.identity(),adapter=v.sha(Path(__file__)),case=v.sha(Path(case.__file__)))


@lru_cache(maxsize=6)
def bank(c):
    body = []
    for i,label in enumerate(('reference','fast_assumed','policy','both')):
        raw = case.cat.program(c,label).encode()
        nodes = parent.logic.parse(raw,c.inputs,c.outputs)
        body.append(parent.core.circuit(c,nodes).replace('module policy(',f'module policy{i}('))
    return '\n'.join(body)


def material(c,bits,role):
    require(len(bits)==11 and not bits[0] and set(bits)<={0,1} and role in parent.rx.MODES,
            'Invalid drive')
    outputs = case.outcome(c,bits)
    word = ''.join(map(str,bits))
    signal = ''.join(''.join(map(str,unit)) for unit in outputs)
    order = {'public':[0,1,2,3],'terminal':[3,2,1,0],'heldout':[2,0,3,1]}[role]
    calls = []
    for n in order:
        pins = [f'p[{j}]' for j in reversed(range(11))]
        pins += [f'y[{j}]' for j in reversed(range(9-3*n,12-3*n))]
        calls.append(f'policy{n} u{n}('+','.join(pins)+');')
    gap = parent.rx.MODES.index(role)+1
    header = '\n'.join(calls)
    text = f"""module monitor;
reg [10:0] p; wire [11:0] y;
{header}
initial begin
 p = 11'b{word};
 #{gap};
 if (y !== 12'b{signal}) $display("DIFF 0 outputs %h %h",12'b{signal},y);
 else $display("COMPLETE 1");
 $finish;
end
endmodule
"""
    return text,'',1


class Grader:
    def __init__(self,task,prefix=None):
        self.task,self.prefix = task,prefix
        self.binding = identity()

    def evaluate(self,path,role):
        require(identity()==self.binding and role in parent.rx.MODES,'Changed qualification')
        task = self.task
        h = v.sha(path)
        bits = task.parse(path.read_bytes())
        info = dict(task_id=task.name,evaluation_role=role,source_sha256=h,
                    verifier=v.api.digest(self.binding))
        if bits is None:
            return dict(info,category='invalid_submission',reward=None,verification_complete=False)
        bench = material(task.c,bits,role)
        rtl = bank(task.c)
        obs = parent.core.challenge.simulate(self.prefix,bench,rtl)
        require(obs.get('status')=='pass' and obs['observations']==1 and h==v.sha(path),
                'Behavioral oracle and HDL disagree')
        outputs = case.outcome(task.c,bits)
        sig = case.signature(outputs)
        good = sig==task.goal
        return dict(info,category='pass' if good else 'insufficient_detection',
                    verification_complete=True,reward=int(good),signature=sig,
                    checked=1,evidence_sha256=v.api.digest([task.name,bits,outputs]),
                    bench=fingerprint(bench[0]),dut=fingerprint(rtl),observation=obs)

    def grade(self,path,dest,role):
        dest.mkdir()
        f = dest/'witness.json'
        f.write_bytes(path.read_bytes())
        row = self.evaluate(f,role)
        v.save(dest/'result.json',row)
        return row

    def replay(self,dest,role,h):
        row = v.read(dest/'result.json')
        require(row['source_sha256']==h and stable(row)==stable(
            self.evaluate(dest/'witness.json',role)),'Invalid evidence')
        return row


def census(c,prefix=None):
    """Check every active input, including those predicted to mask both faults."""
    vectors = []
    for sig,words in sorted(case.classes(c).items()):
        for bits in words:
            values = case.outcome(c,bits)
            require(case.signature(values)==sig and values[0]==c.expected(bits),
                    'Predictions disagree')
            vectors.append(''.join(map(str,(*bits,*(b for y in values for b in y)))))
    require(len(vectors)==len({z[:11] for z in vectors})==1024,'Incomplete domain')
    header = material(c,(0,)*11,'public')[0].split('initial begin')[0]
    text = header+"""reg [22:0] words[0:1023];
integer i;
initial begin
 $readmemb("input.mem",words);
 for(i=0;i<1024;i=i+1) begin
  p=words[i][22:12];
  #1;
  if(y !== words[i][11:0]) begin
   $display("DIFF %0d outputs %h %h",i,words[i][11:0],y);
   $finish;
  end
 end
 $display("COMPLETE 1024");
 $finish;
end
endmodule
"""
    stim = '\n'.join(vectors)+'\n'
    dut = bank(c)
    obs = parent.core.challenge.simulate(prefix,(text,stim,1024),dut)
    require(obs['status']=='pass' and obs['observations']==1024,'Signature bank diverged')
    return dict(object=c.name,counts={k:len(w) for k,w in case.classes(c).items()},
                dut=fingerprint(dut),bench=fingerprint(text),vectors=fingerprint(stim),
                verifier=v.api.digest(identity()),observed=obs)
