# Repair a two-channel synchronous I/O budget

A fixed two-register device samples a into y and b into z on each rising edge
of clk. An external transmitter launches on the same edge. The receiver
checks setup at the next rising edge and hold at the current edge. The ideal
clock has no skew. Timing is single-cycle in all three clock settings
(8, 10 and 12 ns). Do not include a clock period in any delay.

Edit only `constraints.json`. Submit one ASCII JSON object of at most 512 bytes
with each port name a, b, y and z exactly once. Values are arrays of two
integers [min, max] in ps, inclusive range −3000 through 3000 and min ≤ max.
The first number applies to the hold check, the second to setup.

| Input | External clock-to-Q range (ps) | Wire delay range (ps) |
| --- | --- | --- |
| a | 80 to 300 | 30 to 110 |
| b | 160 to 370 | 60 to 150 |

Input delays describe the earliest and latest arrivals at the device pins.

| Output | Wire delay range (ps) | Receiver hold (ps) | Receiver setup (ps) |
| --- | --- | --- | --- |
| y | 40 to 120 | 160 | 200 |
| z | 70 to 190 | 300 | 240 |

Output delays use the signed SDC convention. An increase in min increases
hold slack, an increase in max reduces setup slack. Budget the external
wire plus receiver requirement. A positive receiver hold requires the
new value to reach the receiver no earlier than that time after launch.

The harness emits only the eight I/O constraints. It checks each measured
slack change against the same mapped path with zero external delays and
checks every port against the interface budget. The absolute chip slack
and whether the chip meets timing do not affect this task. Public feedback
reports agreement or mismatch for the whole file. Submit explicitly.
