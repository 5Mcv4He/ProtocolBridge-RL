# Cover UART receive transitions

Edit only `frames.json`. Supply a JSON array of 1–8 unsigned decimal byte
values (0 to 255), up to 256 UTF-8 bytes. Each test starts from reset.

An active transmitter sends the bytes in order with idle gaps, one low
start bit, eight data bits least significant first, no parity and one high
stop bit. A good receiver emits each input byte once, with a one-cycle
valid pulse. Consecutive bytes mean adjacent frames, regardless of idle time.

Design a sequence that makes **each** of four separate output adapters
disagree with the good receiver at least once.

* Force data bit 7 to zero.
* Exchange bits 0 and 7.
* Drop a receive event when its byte equals the preceding input byte.
* Invert bit 0 when bit 7 falls from one input byte to the next.

Also cover the interaction in one contiguous triple. The first two
bytes must be identical with bit 7 set, and the third must have bit 7
clear. Separate occurrences elsewhere cannot replace this triple.

Use test for the public result and submit to freeze the file. Invalid
format gets no score. A valid sequence missing any requirement scores
zero. Independent evaluation varies the idle timing.
