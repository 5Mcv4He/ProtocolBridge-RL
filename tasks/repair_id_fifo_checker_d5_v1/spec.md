# Design a diagnostic sequence

Make each faulty trace differ from the correct trace. Two faults may look alike.

Replace only `tests.json` with an array of rows using unsigned decimal
JSON integers. Limit the file to 1024 UTF-8 bytes. Supply no executable code.

## Drive a depth-5 FIFO checker

Use 1–16 cycles of `[op, incoming_id, retired_id]` with IDs in 0–255.
Op 0 idles, 1 pushes, 2 pops, 3 pops the old head and then pushes,
4 resets to empty and clears error. Start empty with error clear.
Unused IDs still drive their pins. A full exchange is legal. Popping empty
(even with a push), retiring the wrong ID or pushing past capacity raises
sticky error and leaves the queue unchanged. Ignore events while in error
until reset. The trace records the error bit after every edge.

## What the driver compares

Each device receives the same sequence. Each faulty device changes only
one rule from the description above.

1. Reject a simultaneous pop and push when full.
2. Skip the retired ID comparison.
3. Compare the retired ID with this row’s incoming ID instead of the old head, even for a pop alone.
4. Clear the sticky error on idle, preserving the queue.

Two legal implementations must agree with an independent event model.
The public test reports a category for your current sequence. Use submit
to deliver it for independent grading. An additional undisclosed fault is
evaluated separately and does not affect your score.

## Repair the existing diagnostic

The supplied delivery misses one of the four specified faulty devices.
Keep all rows, their order and every opcode. You may replace at most one
integer ID in the entire sequence (including unused pins). Whitespace is
irrelevant. The unchanged file is a valid failing test. Submit the entire
array. Your repaired test must still expose all four faults.
