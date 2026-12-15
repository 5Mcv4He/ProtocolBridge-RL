# Design a diagnostic sequence

Make the correct trace and every faulty trace pairwise distinct. Two identical wrong traces cannot diagnose which fault occurred.

Replace only `tests.json` with an array of rows using unsigned decimal
JSON integers. Limit the file to 1024 UTF-8 bytes. Supply no executable code.

## Probe an APB4 register bank

Use 1–8 rows of `[byte_address, strobe, write_data]`. Use only the addresses
below, a four-bit strobe (0–15) and 32-bit data. Each write is followed by
a read of that word, with 3 wait cycles per transfer.
The trace records each readback. Reset once at the start. State persists
across rows. Strobe bit i enables byte i, starting at the low byte.
Only enabled bits in the writable mask can change. RW replaces them with
data, W1C clears bits written with ones, RO ignores all writes.

| Address | Rule | Reset | Writable mask |
| --- | --- | --- | --- |
| 192 | rw | 0x13572468 | 0xffffffff |
| 196 | rw | 0x24681357 | 0xf00ff00f |
| 204 | w1c | 0xffffffff | 0x55aa55aa |
| 268 | ro | 0x89764523 | 0x00000000 |

## What the driver compares

Each device receives the same sequence. Each faulty device changes only
one rule from the description above.

1. Treat every byte as enabled.
2. Enable byte i from strobe bit 3−i, leaving data and masks in place.
3. Replace instead of clearing on all W1C words.
4. Allow ordinary strobed writes to every bit of read-only words.
5. Allow strobed writes to every bit on RW words.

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
