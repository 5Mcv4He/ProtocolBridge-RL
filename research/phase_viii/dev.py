"""Three clocked integration fixtures. Contracts are policies for these devices."""
from functools import lru_cache
from random import Random
from research.phase_vii.generalization import handoff_sources as old, whole
from research.phase_vi.assets import require

# Each gate has two policy versions plus one shared faulty implementation.
DEV = {
    'snapshot': ("""wire auto_mode=d[8], trigger=d[9], enable=d[10], force_in=d[11];
wire irq_mode=d[12], clear=d[13], inhibit=d[14], pop=d[15];
reg [7:0] stamp;
reg [6:0] missed;
reg pending;
@gates@
always @(posedge clk) begin
 if (rst) begin stamp<=0; missed<=0; pending<=0; end
 else begin
   if (capture && pending && !release_log) missed<=missed+1;
   if (capture && (!pending || release_log)) stamp<=d[7:0];
   if (capture || release_log) pending<=capture;
 end
end
assign y={pending,missed,stamp};""", [
        ('capture', 'auto_mode', ('trigger && enable','force_in'), ('trigger || enable','!force_in'), ('trigger && !enable','force_in')),
        ('release_log', 'irq_mode', ('clear && !inhibit','pop'), ('clear || inhibit','pop'), ('clear && inhibit','!pop'))]),
    'lane': ("""wire pack=d[8], valid=d[9], good=d[10], direct=d[11];
wire bypass=d[12], mask=d[13], mark=d[14], dirty=d[15];
reg [7:0] head,tail;
@gates@
always @(posedge clk) begin
 if (rst) begin head<=0; tail<=0; end
 else begin
  if (accept) head<=d[7:0];
  if (route) tail<=accept ? d[7:0] : head;
 end
end
assign y={head,tail};""", [
        ('accept','pack', ('valid && good','direct'), ('valid && !good','!direct'), ('valid || good','direct')),
        ('route','bypass', ('!mask','mark && dirty'), ('mask','mark || dirty'), ('mask','mark && !dirty'))]),
    'accumulator': ("""wire freeze=d[8], grant=d[9], active=d[10], urgent=d[11];
wire zero_mode=d[12], reload=d[13], init=d[14], hold=d[15];
reg [15:0] amount;
@gates@
always @(posedge clk) begin
 if (rst) amount<=0;
 else if (restart) amount<=add ? d[7:0] : 0;
 else if (add) amount<=amount+d[7:0];
end
assign y=amount;""", [
        ('add','freeze', ('urgent','grant && active'), ('!urgent','grant || active'), ('urgent','!grant && active')),
        ('restart','zero_mode', ('reload || init','!hold'), ('reload && !init','hold'), ('reload && init','!hold'))])
}


def mux(parts):
    s, a, b = parts
    return f'{s} ? ({a}) : ({b})'


def systems():
    out = []
    for obj, (body, gates) in DEV.items():
        for v in (0, 1):
            names = [gate[0] for gate in gates]
            rules = [(gate[1], *gate[2+v]) for gate in gates]
            lines = [f'wire {n};\nassign {n} = {mux(rule)};' for n, rule in zip(names, rules)]
            text = whole.HEADER+'\n'+body.replace('@gates@','\n'.join(lines))+'\nendmodule'
            out.append(dict(obj=obj, version=v, names=names, rules=rules, good=text,
                            errors=[mux((g[1], *g[-1])) for g in gates]))
    return out


def predict(obj, v, seq):
    """State-level event accounting, independent of the RTL renderer."""
    require(obj in DEV and v in (0,1), 'Unknown device')
    value = valid = missed = head = tail = 0
    for reset, word in seq:
        s,a,b,c,t,x,y,z = [bool(word >> i & 1) for i in range(8,16)]
        byte = word & 255
        if reset:
            value = valid = missed = head = tail = 0
        elif obj == 'snapshot':
            store = (a or b if v else a and b) if s else c != bool(v)
            free = (x or y if v else x and not y) if t else z
            if free:
                valid = 0
            if store:
                if valid:
                    missed = (missed+1)%128
                else:
                    valid, value = 1, byte
        elif obj == 'lane':
            if (a and b != bool(v)) if s else c != bool(v):
                head = byte
            if (x == bool(v)) if t else (y or z if v else y and z):
                tail = head
            value = head*256+tail
        else:
            if (x and not y if v else x or y) if t else z == bool(v):
                value = 0
            if (c != bool(v)) if s else (a or b if v else a and b):
                value = (value+byte)%65536
        yield valid*32768 + missed*256 + value


_SEEDS = (10019, 41017)
_MODELS = {k: (lambda version, seq, obj=k: predict(obj, version, seq)) for k in DEV}


@lru_cache(None)
def _stimulus(obj, seed):
    rng = Random(seed)
    seq = [(1, 0)]
    cmds = list(range(256))
    for _ in range(2):
        rng.shuffle(cmds)
        seq.extend((0, (cmd << 8)+rng.randrange(1, 256)) for cmd in cmds)
        seq.append((1, 65535))
    return tuple(seq)


def _truth(obj, v, seed):
    return tuple(predict(obj, v, _stimulus(obj, seed)))
