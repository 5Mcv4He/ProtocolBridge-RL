"""Independent pin schedules for exercises derived from the finite RFFE endpoint."""
from dataclasses import dataclass
from pathlib import Path
from random import Random
from research.phase_iv6 import radio
from research.phase_ii.audit import require
from task_families.rffe_register_v1 import generate

LEGAL = ('reference','alternate')
STARTS = ('design','header','no_read_drive','wrong_read_address','parity_inverted',
          'park_not_zero','wrong_update_semantics','dual')


@dataclass(frozen=True)
class Endpoint:
    mode: str
    observer = False
    family = 'rffe-register-v1'

    @property
    def parent(self):
        return f'rffe_register_{self.mode}_v1'

    @property
    def name(self):
        return self.parent+'_pin_lab_v1'

    @property
    def folder(self):
        return Path('tasks')/self.parent

    def spec(self):
        text = (self.folder/'spec.md').read_text().split('## 交付')[0]
        return text.replace('rffe_register.sv','target.sv')+"""## 交付和反馈

提交一份自包含的 target.sv，ASCII，最多 24000 字节。不得使用外部文件、宏、层次引用、
系统调用、initial、延迟或测试台。可以改写全部实现。公开测试和终局均逐位核对读回、
总线驱动、奇校验与释放，包含闲时复位及连续访问序列。仿真使用理想数字引脚。
"""

    def source(self,k):
        require(k in STARTS+LEGAL,'Unknown repair')
        if k in LEGAL:
            return generate.rtl(self.mode,k=='alternate')
        if k=='design':
            return (self.folder/'workspace/rffe_register.sv').read_text()
        if k=='header':
            return generate.rtl(self.mode).replace('command[11:8]==1','command[11:8]==2')
        errors = generate.controls(self.mode)
        if k=='dual':
            return errors['wrong_update_semantics'].replace('~^regs[command[4:0]]','^regs[command[4:0]]')
        return errors[k]


def objects():
    for mode in ('rw','w1c'):
        yield Endpoint(mode)


def events(role):
    knobs = {'public':(913,5),'terminal':(501,16),'heldout':(665,16)}
    seed,n = knobs[role]
    rng = Random(seed)
    addresses = rng.sample(range(16),n)
    yield None
    for j,a in enumerate(addresses):
        yield a,None
        yield a,1<<(j%8)
    for a in reversed(addresses):
        yield a,None
        yield a,rng.randrange(256)
        yield a,None
    yield None
    for a in addresses:
        yield a,None
        yield a,255
        yield a,0
        yield a,None


def material(c,role):
    # Reuse the pin timings; drive checks in the bench and never expose expected values.
    template = radio.TB.replace('module observe_bus;', 'module monitor;\n  integer index=0;')
    template = template.replace('$display("ownership")','$display("DIFF %0d ownership 0 %b",index,oe)')
    begin = template.index('  task observe;')
    end = template.index('  initial begin',begin)
    template = template[:begin]+"""  task observe(input [8:0] bits);
    integer i;
    begin
      listen=1;
      for(i=8;i>=0;i=i-1) begin
        sclk=1; #499;
        if(oe!==1'b1) begin $display("DIFF %0d drive 1 %b",index,oe); $finish; end
        if(value!==bits[i]) begin
          if(i==0) $display("DIFF %0d parity %b %b",index,bits[i],value);
          else $display("DIFF %0d payload %b %b",index,bits[i],value);
          $finish;
        end
        #1; sclk=0; #500;
      end
      if({oe,value}!==2'b10) begin $display("DIFF %0d park 10 %b%b",index,oe,value); $finish; end
      sclk=1; #499;
      if({oe,value}!==2'b10) begin $display("DIFF %0d park 10 %b%b",index,oe,value); $finish; end
      #1; sclk=0; #13;
      if(oe!==0) begin $display("DIFF %0d release 0 %b",index,oe); $finish; end
      #1; listen=0; #486;
    end
  endtask
"""+template[end:]
    lines = []
    n = 0
    for event in events(role):
        if event is None:
            lines.append('reset_bus;')
            state = [255 if c.mode=='w1c' else 0]*16
            continue
        addr,data = event
        lines.extend([f'index={n};','start_frame;'])
        bits = radio.packet((0x160 if data is None else 0x140)+addr,12)
        if data is not None:
            bits += radio.packet(data,8)
            state[addr] = state[addr]&~data if c.mode=='w1c' else data
        lines.extend(f'send_bit({bit});' for bit in bits+'0')
        if data is None:
            lines.append(f"observe(9'b{radio.packet(state[addr],8)});")
        n += 1
    template = template.replace('/* schedule */','\n'.join(lines))
    return template.replace('"done"',f'"COMPLETE {n}"'),'',n
