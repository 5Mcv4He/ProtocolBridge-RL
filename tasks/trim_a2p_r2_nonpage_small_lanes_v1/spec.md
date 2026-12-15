# Design a diagnostic sequence

Make the correct trace and every faulty trace pairwise distinct. Two identical wrong traces cannot diagnose which fault occurred.

Replace only `tests.json` with an array of rows using unsigned decimal
JSON integers. Limit the file to 1024 UTF-8 bytes. Supply no executable code.

## Drive an AHB-Lite to APB4 bridge

Use 1–8 independent writes of `[system_byte_address, number_of_bytes]`.
Sizes are 1, 2 or 4. Align each address to its size. All transferred bytes
must lie in [260, 288). Each request completes before
the next one starts. Observe the pair (local word byte address, byte strobe)
at APB Access. Subtract 260 and round down to a multiple of four.
Each transferred byte enables its own little-endian lane in this word.
A byte at offset 1 enables lane 1. No waits or errors are inserted.

## What the driver compares

Each device receives the same sequence. Each faulty device changes only
one rule from the description above.

1. Toggle bit 2 of the correct local address.
2. Send the aligned system word address without subtracting the base.
3. Always assert all four byte lanes.
4. Send the exact local byte offset without rounding down.

Two legal implementations must agree with an independent event model.
The public test reports a category for your current sequence. Use submit
to deliver it for independent grading. An additional undisclosed fault is
evaluated separately and does not affect your score.

## Minimize this existing diagnostic

The original array separates all the listed devices but has redundant rows.
Only delete whole rows. Preserve order and every integer in the rows you keep.
Find the shortest nonempty subsequence that still separates all devices.
Reset once at the start and execute the remaining rows in order.
A longer diagnostic fails even if it separates all devices. The independent
additional defect is evaluated separately for detection only.
