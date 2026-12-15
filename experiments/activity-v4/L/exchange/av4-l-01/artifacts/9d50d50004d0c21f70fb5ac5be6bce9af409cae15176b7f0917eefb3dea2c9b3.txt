# Complete a byte readback scoreboard

Two SPMI targets can have different values at the same byte address. A single
extended transfer may carry several bytes. Complete the two continuous
assignments in `scoreboard.sv` so the monitor can distinguish a corrupted
read from a byte whose value it cannot yet know.

## What a sample means

Each step is one decoded byte of a completed extended transfer. All signals
are unsigned, binary and stable before observation. The four-bit `target`
and eight-bit starting address `base_addr` stay fixed during a transfer.
The eight-bit `offset` counts from zero. Transfers have 1–16 bytes and never
cross address 255. Form a 12-bit `slot` with the target in its high four bits
and the effective byte address in its low eight bits. Slot identity is checked
on every byte, including the first write.

The trusted wrapper provides `known` and eight-bit `expected` for the selected
slot before this step. Initially every slot is unknown. When `reading` is low,
the wrapper records the eight-bit `observed` value as the newest byte there.
Reads leave state unchanged. Raise `alarm` exactly on a read whose known value
differs from the observed byte. An unwritten byte can return any value.
Do not report an error on a write, even when overwriting a known byte.

## Allowed submission

Return only `assign slot = ...;` followed by `assign alarm = ...;`. Use at
most 256 ASCII bytes, without comments, modules or extra statements.

* For slot use a concatenation `{high, low}`. Choose high from `target` and
  `4'h0`. Choose low from `base_addr`, `offset` or their sum in either order.
* For alarm join one to three terms with `&&`. A term can be `reading`,
  `!reading`, `known`, `!known`, `1'b0`, `1'b1` or a comparison of
  `observed` and `expected` using `==` or `!=` in either order.

Public tests return a result category. Submit explicitly. Each valid
submission is compiled and checked on an independent replay of captured
traffic with controlled read variations. A separate evaluation does not
contribute to reward. Arbitration and raw serial decoding are outside the
assignment.
