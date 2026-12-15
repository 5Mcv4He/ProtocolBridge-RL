# Write the receiver assertion

At each valid SPMI extended write payload event the eight data bits and parity bit together must have odd parity. Check every asserted valid cycle, even a repeated byte.
Idle data and parity may be arbitrary. A high reset disables checking and
cancels pending obligations. The harness supplies the clock and reset clause.

Submit only the body of one SystemVerilog concurrent assertion in
`property.sv`. The template is `assert property (@(posedge clk) disable
iff(reset) BODY)`. Write an antecedent, one implication operator and a
consequent. Use `|->` for the same sample or `|=>` for the next. An optional
trailing semicolon is accepted. No module, comments or other statements.

Each side is an atom or two atoms joined by `==`, `!=`, `&&` or `||`.
Parentheses may surround individual atoms or whole sides, including nested pairs. The one-bit atoms are
`valid`, `reset`, `parity`, `^data` (reduction XOR on eight bits), `1'b0`
and `1'b1`. A single ! may prefix an atom except ^data. Limit 256 ASCII bytes.

The test replays decoded transfers from industrial simulation at the receiver
boundary with compressed idle gaps. It injects controlled faults and reset.
Antecedent coverage must match every enabled valid sample exactly. Failures
must occur on precisely the violating cycles. Both missed violations and
false alarms fail. A public test returns only the result category. Submit
the current file for a fresh independent run. A separate capture partition
is evaluated outside reward. Raw serial bus timing is outside this contract.
