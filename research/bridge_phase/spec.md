# Repair the upstream/downstream phase checker

Deliver only `checker.json`. The checker sees a sampled single-target read bridge. At each rising edge it must reject the **first** illegal sample and accept every prefix of a legal trace. No error recovery is required after rejection. This is a local timing contract for mapped, aligned successful reads. It fixes the setup latency and excludes writes, errors, data and address translation.

Each input word contains six bits in this order.

| Position | Meaning |
| --- | --- |
| 1 | Reset inactive (1) or sampled reset (0) |
| 2 | Upstream request active |
| 3 | Upstream ready |
| 4 | APB select |
| 5 | APB enable |
| 6 | Downstream ready |

Begin idle. Reset accepts the sample regardless of the other bits, cancels outstanding work and returns to idle for the next edge. In idle the upstream ready signal must be high and select and enable must both be low. An active upstream request with upstream ready high is accepted, including on the edge that completes a previous transfer.

The edge following acceptance must be Setup. Select must be high and enable and upstream ready low. Setup lasts one cycle. Access follows with select and enable high. During Access upstream ready must equal downstream ready. Stay in Access until ready is high, then return to idle unless a new request is accepted on that edge. Ignore downstream ready outside Access. An active request while upstream ready is low does not create an obligation. The checker does not enforce request stability, eventual completion or any other input constraints.

Use a JSON object with one through six states. State names are strings chosen from `"0"` through `"5"`, with initial state `"0"`. Each value is a list of zero through 32 ordered rules. A rule such as `["11-000","2"]` means that when the six bits match the pattern, accept this edge and enter state 2. A dash matches either bit. First match wins. A destination of `"!"` or no match rejects this edge. All other destinations must exist. Use UTF-8, at most 8,192 bytes, with no duplicate keys.

Public tests use short captures. Independent terminal checks compare all reachable states and all 64 possible next words. A checker that always accepts, rejects valid traffic or silently misses a violation fails.
