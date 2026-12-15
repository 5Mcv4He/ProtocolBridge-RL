# Design a bounded APB diagnostic test

An APB4 register bank can complete every transfer on time and still update the
wrong bits. Choose **one or two** probes. A trusted driver applies each probe
to every implementation and compares the complete readbacks. All five signatures (correct and four faulty) must be **pairwise distinct**. If two faults give the same wrong result you have detected trouble but cannot diagnose which fault occurred.

## Deliver only `tests.json`

Replace the empty array with an array of one or two four-integer arrays.
Each row is `[RW_strobe, RW_data, W1C_strobe, W1C_data]`. Use unsigned decimal
JSON integers. Strobes range from 0 to 15 and data from 0 to 4294967295.
No comments, extra fields or code. Limit the file to 512 UTF-8 bytes.

Each probe starts from reset. It writes both words once and then reads both
words once, with no intervening writes. The two words are independent.
The signature is the ordered sequence of (RW readback, W1C readback) pairs,
one pair per probe. A second probe starts afresh.

| Word | Byte address | Reset | Writable bits | Write operation |
| --- | --- | --- | --- | --- |
| RW | `0xffffffe0` | `0xa5a55a5a` | `0xa50000a5` | Replace with data |
| W1C | `0xffffffe8` | `0xffffffff` | `0x01010101` | Ones clear, zeros preserve |

Bit i of the strobe enables byte i, with byte 0 at bits 7 through 0.
Only enabled writable bits can change. For example strobe 2 on RW selects
a byte with no writable bits. A write using that strobe cannot change a
correct RW word. Everything else retains its previous value.

## Faults you must expose

1. RW uses the W1C write operation.
2. W1C uses the RW write operation.
3. RW strobe bit i selects byte 3−i. Data and writable masks stay in place.
4. Faults 1 and 3 occur together.

Each fault affects only the stated rule. The driver checks both correct
implementations, the four faulty implementations and actual completed transfers.
Public test reports pass, insufficient detection or invalid submission. Independent
grading reruns the submitted probes after submit. The private evaluator and
implementation sources cannot be modified.
