"""Lift exactly the same training pairs into clocked, two-register controllers."""
from . import handoff_training as tr, handoff as h, pins, whole
from research.phase_vi.assets import pin, require


def frame(names, inputs, lines):
    wires = ''.join(f'wire {x} = d[{i+8}];\n' for i, x in enumerate(inputs))
    a, b = names
    return whole.HEADER + '\n' + wires + f'''reg [7:0] samples, delayed;
wire {a};
wire {b};
{lines}
always @(posedge clk) begin
 if (rst) begin samples <= 0; delayed <= 0; end
 else begin
   if ({a}) samples <= samples + 1;
   if ({b}) delayed <= samples ^ d[7:0];
 end
end
assign y = {{samples,delayed}};
endmodule'''


def build(mode, validate=False):
    require(mode in ('full', 'context'), 'Unknown handoff layout')
    raw, _ = tr.generate(metadata=True)
    out, controls = {}, []
    for arm, batch in raw.items():
        out[arm] = []
        for index, row in enumerate(batch):
            names = [s.split()[1] for s in row['answer'].splitlines()]
            parts = row['prompt'].splitlines()
            descriptions = {s.split(': ')[0]: s.split(': ', 1)[1] for s in parts[2:4]}
            inputs = row['inputs']
            starter = frame(names, inputs, '\n'.join(parts[:2]))
            label = frame(names, inputs, row['answer'])
            prompt = h.request(starter, names, [descriptions[n] for n in names],
                               parts[2].startswith(names[1] + ':'), mode)
            out[arm].append(dict(group=row['group'], mask=row['mask'], prompt=prompt,
                                 starter=pin(starter), answer=label if mode == 'full' else row['answer']))
            if validate:
                # Each register's update is observable from a clean state.
                events = [(rst, x * 256 + 53) for x in range(256) for rst in (1, 0)]
                ref = []
                for x in range(256):
                    levels = [bool(x >> i & 1) for i in range(8)]
                    a, b = [tr.oracle(form, *levels[4*j:4*j+4]) for j, form in enumerate(row['forms'])]
                    ref.extend([0, int(a) * 256 + int(b) * 53])
                good = pins.simulate(label, events)[0]
                draft = pins.simulate(starter, events)[0]
                require(ref == good, 'Bad full-file label')
                mask = int(any((x ^ y) & 0xff00 for x, y in zip(good, draft, strict=True)))
                mask += 2 * int(any((x ^ y) & 255 for x, y in zip(good, draft, strict=True)))
                require(mask == row['mask'], 'Fault count changed')
                controls.append(dict(arm=arm, index=index, damage=mask, label=pin(label),
                                     truth=pin(str(ref)), draft=pin(str(draft))))
    return out, controls
