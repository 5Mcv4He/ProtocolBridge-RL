"""Held-out synchronous controllers with two separately editable priority rules."""
from functools import lru_cache
from itertools import product
import os
from random import Random

from research.phase_vi.assets import pin, require
from research.phase_vii.generalization import pins, whole
from research.phase_vii.generalization.handoff_sources import _Design, _Gate, _Rule, _source


def _rule(select, high, low, clause):
    return _Rule(f"{select} ? {high} : {low}",
                 f"({select} && ({high})) || (!{select} && ({low}))", clause)


_DESIGNS = {
    "stuff_tx": _Design(
        """wire fresh = d[8], takeover = d[9], sync_word = d[10];
wire step = d[11], hold = d[12], tick = d[13];
reg [7:0] stream;
reg [3:0] remaining;
reg [2:0] ones;
reg serial;
wire idle = remaining == 0, tail = remaining == 1;
@gates@
always @(posedge clk) begin
 if (rst) begin stream <= 0; remaining <= 0; ones <= 0; serial <= 0; end
 else if (load_word) begin
   stream <= d[7:0]; remaining <= 8; ones <= 0; serial <= 0;
 end else if (advance && !idle) begin
   if (ones == 5) begin serial <= 0; ones <= 0; end
   else begin
     serial <= stream[7];
     ones <= stream[7] ? ones + 1 : 0;
     stream <= {stream[6:0],1'b0};
     remaining <= remaining - 1;
   end
 end
end
assign y = {ones,serial,remaining,stream};""",
        (
            _Gate("load_word", "idle ? fresh : takeover || sync_word",
                  _rule("idle", "fresh", "takeover && sync_word",
                        "When idle, load_word follows fresh. Otherwise load_word requires both takeover and sync_word."),
                  _rule("idle", "fresh && sync_word", "takeover",
                        "When idle, load_word requires both fresh and sync_word. Otherwise load_word follows takeover.")),
            _Gate("advance", "tail ? step : tick || hold",
                  _rule("tail", "step && !hold", "tick",
                        "At tail, assert advance only for step with hold clear. Outside tail, advance follows tick."),
                  _rule("tail", "step", "tick && !hold",
                        "At tail, advance follows step. Outside tail, assert advance only for tick with hold clear.")),
        ),
        ((1, 2, 4, 6, 32, 0, 2, 4), (5,) + (32,) * 7 + (24, 8, 32, 40),
         (5, 48, 32, 34, 38, 32, 6)),
    ),
    "watchdog": _Design(
        """wire unlocked = d[8], pet = d[9], start = d[10], debug = d[11];
wire fast = d[12], beat = d[13], sleep_mode = d[14];
reg [7:0] delay_left, expires;
wire urgent = delay_left <= 3;
@gates@
always @(posedge clk) begin
 if (rst) begin delay_left <= 0; expires <= 0; end
 else if (reload) delay_left <= d[7:0];
 else if (elapse && delay_left != 0) begin
   delay_left <= delay_left - 1;
   if (delay_left == 1) expires <= expires + 1;
 end
end
assign y = {expires,delay_left};""",
        (
            _Gate("reload", "unlocked ? pet && start : debug",
                  _rule("unlocked", "pet || start", "debug",
                        "If unlocked, assert reload for either pet or start or both. If locked, reload follows debug."),
                  _rule("unlocked", "pet", "debug && start",
                        "If unlocked, reload follows pet. If locked, assert reload for debug and start together.")),
            _Gate("elapse", "urgent ? fast : beat || !sleep_mode",
                  _rule("urgent", "fast", "beat && !sleep_mode",
                        "If urgent, elapse follows fast. Otherwise elapse requires beat with sleep_mode clear."),
                  _rule("urgent", "fast || beat", "!sleep_mode",
                        "If urgent, assert elapse for fast or beat or both. Otherwise elapse follows the inverse of sleep_mode.")),
        ),
        ((5, 0, 3, 0, 64, 96, 8, 32, 12, 112), (7, 32, 16, 8, 64, 3, 12, 35, 0)),
    ),
    "frame_xor": _Design(
        """wire cpu_mode = d[8], cpu_write = d[9], rx_valid = d[10], parity_bad = d[11];
wire force_close = d[12], boundary = d[13], link_err = d[14];
reg [7:0] accum, previous;
reg empty;
@gates@
always @(posedge clk) begin
 if (rst) begin accum <= 0; previous <= 0; empty <= 1; end
 else if (commit) begin
   previous <= accum;
   accum <= consume ? d[7:0] : 0;
   empty <= !consume;
 end else if (consume) begin accum <= accum ^ d[7:0]; empty <= 0; end
end
assign y = {previous,accum};""",
        (
            _Gate("consume", "cpu_mode ? cpu_write : rx_valid || parity_bad",
                  _rule("cpu_mode", "cpu_write", "rx_valid && !parity_bad",
                        "In cpu_mode, consume follows cpu_write. Otherwise accept with consume on rx_valid with parity_bad clear."),
                  _rule("cpu_mode", "cpu_write && !parity_bad", "rx_valid",
                        "In cpu_mode, consume requires cpu_write with parity_bad clear. Otherwise consume follows rx_valid.")),
            _Gate("commit", "force_close ? !empty : boundary || link_err",
                  _rule("force_close", "!empty", "boundary && !link_err",
                        "On force_close, commit whenever empty is clear. Otherwise commit only on boundary with link_err clear."),
                  _rule("force_close", "!link_err", "boundary && !empty",
                        "On force_close, commit whenever link_err is clear. Otherwise commit only on boundary with empty clear.")),
        ),
        ((4, 12, 32, 16, 0, 11, 35, 80, 4, 96), (3, 3, 32, 36, 4, 112, 20, 11, 64)),
    ),
    "stepper": _Design(
        """wire manual = d[8], jog_up = d[9], brake = d[10], pos_edge = d[11];
wire homing = d[12], follow_down = d[13], manual_down = d[14];
reg [3:0] position;
reg [5:0] collisions, limited;
wire at_zero = position == 0;
@gates@
always @(posedge clk) begin
 if (rst) begin position <= 0; collisions <= 0; limited <= 0; end
 else if (ascend && descend) collisions <= collisions + 1;
 else if (ascend && position == 15 || descend && at_zero) limited <= limited + 1;
 else if (ascend) position <= position + 1;
 else if (descend) position <= position - 1;
end
assign y = {limited,collisions,position};""",
        (
            _Gate("ascend", "manual ? jog_up : pos_edge || brake",
                  _rule("manual", "jog_up && !brake", "pos_edge",
                        "If manual, ascend requires jog_up with brake clear. Otherwise ascend follows pos_edge."),
                  _rule("manual", "jog_up", "pos_edge && !brake",
                        "If manual, ascend follows jog_up. Otherwise ascend requires pos_edge with brake clear.")),
            _Gate("descend", "homing ? !at_zero : follow_down && manual_down",
                  _rule("homing", "!at_zero", "follow_down || manual_down",
                        "When homing, descend follows the inverse of at_zero. Otherwise either follow_down or manual_down or both request descend."),
                  _rule("homing", "!at_zero && follow_down", "manual_down",
                        "When homing, assert descend on follow_down with at_zero clear. Otherwise descend follows manual_down.")),
        ),
        ((8, 7, 12, 32, 16, 64, 48, 3, 40), (8,) * 17 + (72, 64, 32, 16, 48)),
    ),
}


def _parts(expression):
    high, low = expression.split(" : ")
    return (*high.split(" ? "), low)


def systems():
    rows = []
    for obj, design in _DESIGNS.items():
        for v in (0, 1):
            rules = [g.rule(v) for g in design.gates]
            rows.append(dict(obj=obj, version=v, good=_source(design, [r.rhs for r in rules]),
                             names=[g.name for g in design.gates], errors=[g.fault for g in design.gates],
                             clauses=[r.clause for r in rules], rules=[_parts(r.rhs) for r in rules]))
    return rows


def _stuff_tx(version, seq):
    # The stuffed zero consumes a clock but not a payload bit.
    bits = []
    streak = output = 0
    for rst, data in seq:
        if rst:
            bits = []
            streak = output = 0
        else:
            flags = data >> 8
            accepted = bool(flags & (2 if bits else 1))
            if bool(bits) != bool(version):
                accepted &= bool(flags & 4)
            final = len(bits) == 1
            pulse = bool(flags & (8 if final else 32))
            if final != bool(version) and flags & 16:
                pulse = False
            if accepted:
                bits = list(f"{data & 255:08b}")
                streak = output = 0
            elif pulse and bits:
                output = 0 if streak == 5 else int(bits.pop(0))
                streak = streak + 1 if output else 0
        word = int("".join(bits).ljust(8, '0'), 2)
        yield (streak << 13) | (output << 12) | (len(bits) << 8) | word


def _watchdog(version, seq):
    remaining = total = 0
    for rst, data in seq:
        if rst:
            remaining = total = 0
        else:
            flags = data >> 8
            if version:
                service = flags & 3 == 3 or flags & 13 == 12
                ticks = flags & 48 if remaining <= 3 else not flags & 64
            else:
                service = bool(flags & 6) if flags & 1 else flags & 8
                ticks = flags & 16 if remaining <= 3 else flags & 96 == 32
            if service:
                remaining = data & 255
            elif ticks and remaining:
                remaining -= 1
                total += remaining == 0
        yield (total % 256) * 256 + remaining


def _frame_xor(version, seq):
    # Finalize the old frame before taking a simultaneous byte into the next frame.
    pending = None
    previous = 0
    for rst, data in seq:
        if rst:
            pending, previous = None, 0
        else:
            flags = data >> 8
            consume = bool(flags & (2 if flags & 1 else 4))
            if bool(flags & 1) == bool(version) and flags & 8:
                consume = False
            close = bool(flags & 48)
            check_empty = bool(flags & 16) != bool(version)
            if close and (pending is not None if check_empty else not flags & 64):
                previous, pending = pending or 0, None
            if consume:
                pending = (pending or 0) ^ (data & 255)
        yield previous * 256 + (pending or 0)


def _stepper(version, seq):
    position = blocked = conflicts = 0
    for rst, data in seq:
        if rst:
            position = blocked = conflicts = 0
        else:
            flags = data >> 8
            up = bool(flags & (2 if flags & 1 else 8))
            if (bool(flags & 1) != bool(version)) and flags & 4:
                up = False
            if flags & 16:
                down = position > 0 and (not version or bool(flags & 32))
            else:
                down = bool(flags & (64 if version else 96))
            if up and down:
                conflicts += 1
            elif 0 <= position + up - down <= 15:
                position += up - down
            else:
                blocked += 1
        yield ((blocked % 64) << 10) | ((conflicts % 64) << 4) | position


_SEEDS = (50147, 57221)
_MODELS = dict(stuff_tx=_stuff_tx, watchdog=_watchdog, frame_xor=_frame_xor, stepper=_stepper)


@lru_cache(None)
def _stimulus(obj, seed):
    rng = Random(seed)
    events = []
    for burst in _DESIGNS[obj].bursts:
        events.append((1, rng.randrange(65536)))
        events.extend((0, (cmd << 8) | rng.randrange(256)) for cmd in burst)
    events.append((1, 65535))
    if obj == "stuff_tx":
        events.append((0, 0x5FF))
        events.extend([(0, 0x2800)] * 10)
    elif obj == "watchdog":
        # Cross the urgency threshold, force an expiry, then wrap the strike count.
        events.extend((0, data) for data in (0x704, 0x2000, 0x1000, 0x2301, 0x3000))
        events.extend([(0, 0x701), (0, 0x3000)] * 256)
    elif obj == "frame_xor":
        events.extend((0, data) for data in (0x40A, 0x40A, 0x1000, 0x4A5, 0x245A, 0x1000))
    else:
        events.extend([(0, 0x4000)] * 65 + [(0, 0x4800)] * 65)
    for _ in range(3):
        events.append((1, rng.randrange(65536)))
        events.extend((0, rng.randrange(65536)) for _ in range(128))
    return tuple(events)


@lru_cache(128)
def _measure(obj, text, seed, prefix, simulate):
    seq = _stimulus(obj, seed)
    try:
        return tuple(simulate(whole.ports.strip_comments(text), seq)[0])
    except ValueError as exc:
        if not str(exc).startswith(("Trusted core failed to compile:", "Incomplete or unknown measurement")):
            raise
        design = _DESIGNS[obj]
        reference = _source(design, [g.first.rhs for g in design.gates])
        values, _ = simulate(reference, seq)
        require(tuple(values) == _truth(obj, 0, seed), "Simulator failed known-good replay")
        return None


def _trace(obj, src, seed):
    return _measure(obj, src, seed, os.environ.get("IV"), pins.simulate)


@lru_cache(None)
def _truth(obj, version, seed):
    return tuple(_MODELS[obj](version, _stimulus(obj, seed)))


def check(obj, version, src):
    require(obj in _DESIGNS and version in (0, 1), "Unknown reserve task")
    if not whole.permitted(src):
        return dict(category="invalid", errors=None)
    errors = []
    for seed in _SEEDS:
        values = _trace(obj, src, seed)
        if values is None:
            return dict(category="compile", errors=None)
        errors.append(sum(x != y for x, y in zip(values, _truth(obj, version, seed), strict=True)))
    return dict(category="mismatch" if any(errors) else "pass", errors=errors)


def controls():
    records = []
    for row in systems():
        obj, v = row["obj"], row["version"]
        design = _DESIGNS[obj]
        labels = [g.rule(v).rhs for g in design.gates]
        choices = {"good": labels, "other": [g.rule(1-v).rhs for g in design.gates], "fault": row["errors"]}
        cases = {a+"_"+b: (choices[a][0], choices[b][1]) for a, b in product(choices, repeat=2)}
        cases["alternative"] = [g.rule(v).alternative for g in design.gates]
        seen = [set() for _ in _SEEDS]
        for case, rhs in cases.items():
            text = _source(design, rhs)
            result = check(obj, v, text)
            expected = case in ("good_good", "alternative")
            require(result["category"] == ("pass" if expected else "mismatch") and
                    all(bool(n) != expected for n in result["errors"]), f"Weak control {obj}/{v}/{case}")
            traces = [_trace(obj, text, seed) for seed in _SEEDS]
            if case != "alternative":
                for values, prior in zip(traces, seen, strict=True):
                    require(values not in prior, "Indistinguishable controls")
                    prior.add(values)
            records.append(dict(obj=obj, version=v, case=case, sha=pin(text),
                                traces=[pin(str(t)) for t in traces], **result))
    return records
