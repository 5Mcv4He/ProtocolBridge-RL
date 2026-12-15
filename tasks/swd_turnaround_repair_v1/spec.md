# Check both SWD read turnarounds

The target and host share a wire. The target must release it for the
turnaround sample after the host parks the request and again after the
target sends parity. The starter assertion covers only the first gap.

Repair only `property.sv`. Every non-reset rising edge with `park` (request
Park) or `last` (final parity bit) starts a check. The markers never overlap.
Exactly one rising edge later the target output enable `oe` must be zero.
Do not enforce its value on the marker itself or on unrelated samples.
The resolved wire level `line_bit` can vary independently of ownership.
Reset cancels pending checks. The harness supplies clock and reset gating.

Submit one ASCII SVA implication body up to 200 bytes. Use `|->` or `|=>`
with an optional final semicolon. Each side is one atom or two atoms
joined by `&&`, `||`, `==` or `!=`, optionally enclosed in parentheses.
An atom is one of the four named inputs, `1'b0` or `1'b1`, optionally
negated with `!`. The inputs are single bits.

Both trigger ticks and failure ticks must match exactly on legal reads,
injected direction errors and reset or signal independence checks.
Public tests return a category. Call submit to freeze the file for fresh
terminal evaluation. A third partition is evaluated separately.
