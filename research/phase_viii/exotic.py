"""Structural extrapolation using a shared operand across two binary branches."""
from functools import lru_cache
from random import Random

from research.phase_vii.generalization.handoff_sources import _Design, _Gate, _source
from .reserve import _parts, _rule


_DESIGNS = {
    "pwm": _Design(
        """wire request = d[8], lockout = d[9], immediate = d[10];
wire invert = d[11], inhibit = d[12], boost = d[13];
reg [3:0] phase, duty;
reg level;
reg [6:0] transitions;
wire wrap = phase == 15, below = phase < duty;
@gates@
always @(posedge clk) begin
 if (rst) begin phase <= 0; duty <= 0; level <= 0; transitions <= 0; end
 else begin
   phase <= phase + 1;
   if (install) duty <= d[3:0];
   level <= drive;
   if (level != drive) transitions <= transitions + 1;
 end
end
assign y = {transitions,level,phase,duty};""",
        (
            _Gate("install", "wrap ? request && immediate : request || !lockout",
                  _rule("wrap", "request && !lockout", "request && immediate",
                        "At wrap, install on request with lockout clear. Otherwise install on request with immediate set."),
                  _rule("wrap", "request || immediate", "request && !lockout",
                        "At wrap, install on request or immediate or both. Otherwise install on request with lockout clear.")),
            _Gate("drive", "invert ? !below && !inhibit : below && boost",
                  _rule("invert", "!below && !inhibit", "below || boost",
                        "If invert is set, drive when below and inhibit are both clear. Otherwise drive on below or boost or both."),
                  _rule("invert", "!below || boost", "below && !inhibit",
                        "If invert is set, drive when below is clear or boost is set or both. Otherwise drive on below with inhibit clear.")),
        ),
        # Update precisely when the period rolls over and cross duty zero.
        ((5,) * 15 + (4, 0, 8, 16, 32), (1,) * 15 + (3, 5, 1, 40, 24)),
    ),
    "bank_pair": _Design(
        """wire scrub = d[8], damaged = d[9], locked = d[10], cpu_req = d[11];
wire snoop = d[12], dma_req = d[13], read_en = d[14];
wire same_bank = d[4] == d[5];
reg [3:0] bank0, bank1, readback, forwards;
wire hazard;
@gates@
assign hazard = store && same_bank;
always @(posedge clk) begin
 if (rst) begin bank0 <= 0; bank1 <= 0; readback <= 0; forwards <= 0; end
 else begin
   if (store) begin
     if (d[4]) bank1 <= d[3:0];
     else bank0 <= d[3:0];
   end
   if (capture) begin
     readback <= hazard ? d[3:0] : (d[5] ? bank1 : bank0);
     if (hazard) forwards <= forwards + 1;
   end
 end
end
assign y = {forwards,readback,bank1,bank0};""",
        (
            _Gate("store", "scrub ? damaged && locked : cpu_req || !locked",
                  _rule("scrub", "damaged && !locked", "cpu_req && !locked",
                        "During scrub, store on damaged with locked clear. Outside scrub, store on cpu_req with locked clear."),
                  _rule("scrub", "damaged || !locked", "cpu_req && !locked",
                        "During scrub, store if damaged is set or locked is clear or both. Otherwise store on cpu_req with locked clear.")),
            _Gate("capture", "hazard ? snoop && dma_req : read_en || !snoop",
                  _rule("hazard", "snoop && dma_req", "dma_req && read_en",
                        "On a hazard, capture with snoop and dma_req together. Otherwise capture with dma_req and read_en together."),
                  _rule("hazard", "snoop || dma_req", "read_en && !snoop",
                        "On a hazard, capture for snoop or dma_req or both. Otherwise capture with read_en set and snoop clear.")),
        ),
        ((8, 56, 112, 3, 7, 116, 40), (127, 1, 69, 96, 83)),
    ),
}


def systems():
    out = []
    for obj, design in _DESIGNS.items():
        for v in (0, 1):
            rules = [g.rule(v) for g in design.gates]
            out.append(dict(obj=obj, version=v, good=_source(design, [x.rhs for x in rules]),
                            names=[g.name for g in design.gates], errors=[g.fault for g in design.gates],
                            clauses=[x.clause for x in rules], rules=[_parts(x.rhs) for x in rules]))
    return out


def _pwm(version, seq):
    # The pulse for the current tick samples the old duty. A load applies next tick.
    elapsed = width = changes = 0
    previous = False
    for rst, word in seq:
        if rst:
            elapsed = width = changes = 0
            previous = False
        else:
            flags = word >> 8
            invert = bool(flags & 8)
            value = (elapsed % 16 < width) != invert
            if invert == bool(version):
                value |= bool(flags & 32)
            elif flags & 16:
                value = False
            changes += value != previous
            previous = value
            elapsed += 1
            if (elapsed % 16 == 0) != bool(version):
                load = flags & 3 == 1
            else:
                load = bool(flags & 5) if version else flags & 5 == 5
            if load:
                width = word % 16
        yield (changes % 128 << 9) | (int(previous) << 8) | (elapsed % 16 << 4) | width


def _bank_pair(version, seq):
    # Use a transactional memory updated before a simultaneous read.
    memory = [0, 0]
    output = forwards = 0
    for rst, word in seq:
        if rst:
            memory = [0, 0]
            output = forwards = 0
        else:
            flags = word >> 8
            wr, rd = word >> 4 & 1, word >> 5 & 1
            if flags & 1:
                update = flags & 6 != 4 if version else flags & 6 == 2
            else:
                update = flags & 12 == 8
            if update:
                memory[wr] = word % 16
            bypass = update and wr == rd
            if version:
                read = bool(flags & 48) if bypass else flags & 80 == 64
            else:
                read = bool(flags & 32 and flags & (16 if bypass else 64))
            if read:
                output = memory[rd]
                forwards += bypass
        yield (forwards % 16 << 12) | (output << 8) | (memory[1] << 4) | memory[0]


_SEEDS = (78109, 92179)
_MODELS = dict(pwm=_pwm, bank_pair=_bank_pair)


@lru_cache(None)
def _stimulus(obj, seed):
    rng = Random(seed)
    events = []
    for burst in _DESIGNS[obj].bursts:
        events.append((1, rng.randrange(65536)))
        events.extend((0, (flags << 8) | rng.randrange(256)) for flags in burst)
    events.append((1, 65535))
    if obj == "pwm":
        for mask in range(8):
            # Set width eight before testing both sides of the compare.
            events.append((0, 0x508))
            events.extend((0, mask << 11) for _ in range(14))
            events.append((0, mask << 8 | 1))
        events.extend((0, ((i & 1) << 13)) for i in range(132))
    else:
        # Alternate both banks, force forwarding, then wrap the event counter.
        events.extend((0, 0x3800 | ((i & 1)*48) | i % 16) for i in range(19))
        events.extend((0, word) for word in (0x6812, 0x6823, 0x6000, 0x4020, 0x7001))
    for _ in range(2):
        events.append((1, rng.randrange(65536)))
        commands = list(range(128))
        rng.shuffle(commands)
        events.extend((0, flags << 8 | rng.randrange(256)) for flags in commands)
    return tuple(events)


@lru_cache(None)
def _truth(obj, v, seed):
    return tuple(_MODELS[obj](v, _stimulus(obj, seed)))
