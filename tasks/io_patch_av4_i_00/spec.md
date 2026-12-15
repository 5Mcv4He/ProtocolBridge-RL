# Submit a correction to a two-channel synchronous I/O budget

A fixed two-register device samples a into y and b into z on each rising edge
of clk. An external transmitter launches on the same edge. The receiver
checks setup at the next rising edge and hold at the current edge. The ideal
clock has no skew. Timing is single-cycle in all three clock settings
(8, 10 and 12 ns). Do not include a clock period in any delay.

An earlier budget was applied to the port paths. The measured table below
uses picoseconds, with [min, max] for each port. The first value controls
hold and the second controls setup.

```json
{
  "a": [
    -110,
    410
  ],
  "b": [
    -220,
    520
  ],
  "y": [
    -120,
    200
  ],
  "z": [
    -190,
    240
  ]
}
```

Edit only `patch.json`. Submit all needed changes as one ASCII JSON object
of at most 512 bytes. For each field to change use its name (`a.min`,
`a.max`, and so on) exactly once, with a nonzero signed integer to ADD to
the current value in ps. Omit unchanged fields. For instance, a change
from 53 to 46 ps is −7. Replace the placeholder with your complete patch.
An empty object applies the table unchanged. Only the eight listed fields
can be adjusted. The resulting values must each be in −3000 through
3000 ps, with min ≤ max for each port. All eight values are checked.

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
