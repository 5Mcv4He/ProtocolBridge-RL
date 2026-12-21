"""T1 local binary control contracts. Profiles are explicit derivatives, not full IP."""
from itertools import product

# Object, pins, output, requirement, five choices. Inputs are simultaneous pre-edge observations.
CATALOG = {
'fifo': ('push full pop flush replay locked rst', 'accept',
         'FIFO write admission. Require push and room.',
         [('No room when full.', 'A pop makes room even when full.'),
          ('Ignore flush.', 'Flush blocks admission.'),
          ('Ignore replay.', 'Replay may overwrite even without room.'),
          ('Ignore locked.', 'A locked queue blocks admission.'),
          ('Ignore rst.', 'Reset blocks admission.')]),
'irq': ('pending evt ack masked enable fault rst', 'pending_next',
        'Interrupt latch. Keep pending until ack. A qualified event (evt) sets pending.',
        [('A set wins over ack.', 'Ack wins over set.'),
         ('Ignore masked.', 'Only unmasked events qualify.'),
         ('Ignore enable.', 'Only enabled events qualify.'),
         ('Ignore fault.', 'A fault is an additional unconditional set subject to the same ack priority.'),
         ('Ignore rst.', 'Reset clears the latch above all.')]),
'apb': ('sel access ready write strobe error secure rst', 'update',
        'APB register lane. Require sel, access and ready.',
        [('Reads and writes update.', 'Only a write updates.'),
         ('Ignore strobe.', 'Require strobe.'),
         ('Ignore error.', 'An error blocks update.'),
         ('Ignore secure.', 'Require secure.'),
         ('Ignore rst.', 'Reset inhibits all updates.')]),
'dma': ('active ready tail last_row cancel abort pause', 'done',
        'DMA completion. A normal finish requires active, ready and the tail byte.',
        [('Pulse on every row.', 'Only finish on last_row.'),
         ('Ignore cancel.', 'Cancel blocks a normal finish.'),
         ('Ignore abort.', 'Abort independently finishes an active operation even if cancelled or paused.'),
         ('Ignore pause.', 'Pause blocks normal finish.'),
         ('No other paths.', 'A cancel while inactive produces a completion regardless of the other inputs.')]),
'scan': ('old host host_bit shift shifted mask test_en hold_host', 'bit_next',
         'Scan shadow register. Hold old in absence of an eligible write. Host writes host_bit on host. Scan writes shifted on shift.',
         [('Host wins a collision.', 'Scan wins a collision.'),
          ('Host ignores mask.', 'Host requires mask.'),
          ('Scan ignores mask.', 'Scan requires mask.'),
          ('Scan ignores test_en.', 'Scan requires test_en.'),
          ('Ignore hold_host.', 'Inhibit host writes when hold_host is high.')]),
'burst': ('beat owned last_word err valid cancel retry', 'release_tag',
          'Burst tag retirement requires an owned slot and a final beat, meaning beat with last_word.',
          [('Ignore err.', 'A beat with err also counts as final.'),
           ('Ignore valid.', 'Only a valid beat can retire.'),
           ('Ignore retry.', 'Retry suppresses beat retirement.'),
           ('Ignore cancel.', 'Cancel also retires an owned tag independently of all beat conditions.'),
           ('No orphan cleanup.', 'An unowned beat with err pulses release_tag for cleanup, ignoring valid, cancel and retry.')]),
'stamp': ('full capture take missed clear armed rst', 'missed_next',
          'Timestamp capture. Keep missed until clear. An eligible capture into a full slot sets missed.',
          [('A take does not help.', 'Take frees the slot before capture.'),
           ('Ignore armed.', 'Capture requires armed.'),
           ('Capture loss wins over clear.', 'Clear wins over capture loss.'),
           ('Ignore rst.', 'Reset forces zero above all.'),
           ('No other sets.', 'A take from an empty slot also sets missed with the same priority as a capture loss.')]),
'slots': ('req owned complete tag_match fault retry halt', 'grant',
          'Tagged response slot. Require req and a free slot. Initially free iff not owned.',
          [('No same-cycle reuse.', 'A matching completion also frees the slot.'),
           ('Ignore fault for release.', 'A matching fault independently frees the slot.'),
           ('Ignore retry.', 'Retry blocks all grants.'),
           ('Ignore halt.', 'Halt blocks grant.'),
           ('No global veto.', 'A fault on a nonmatching tag blocks all grants.')]),
'watch': ('tick feed early deadline enable rst debug', 'trip',
          'Window watchdog. Trip on a tick at deadline without feed. early and deadline are independent warning inputs.',
          [('A feed at deadline is legal.', 'A feed on the deadline tick is too late and also trips.'),
           ('Ignore early.', 'A feed on an early tick also trips.'),
           ('Ignore enable.', 'Only trip when enabled.'),
           ('Ignore rst.', 'Reset suppresses every trip.'),
           ('Ignore debug.', 'Debug suppresses every trip.')]),
'raster': ('valid active sof eol fifth blank rst', 'bad_line',
           'Raster receiver. Inspect an accepted pixel only. In an active line signal an error on an early eol or missing eol at the fifth pixel.',
           [('Ignore sof.', 'A sof begins a new line even if active, so only eol is erroneous on that pixel.'),
            ('Ignore inactive pixels unless beginning a line.', 'An inactive pixel without sof is also erroneous.'),
            ('Ignore blank.', 'Blank prevents acceptance.'),
            ('Accept valid pixels only.', 'Accept every pixel regardless of valid.'),
            ('Ignore rst.', 'Reset suppresses any error.')])
}
TRAIN = tuple(CATALOG)[:6]
TRANSFER = ('stamp','slots')
EXTERNAL = ('watch','raster')


def bits(index):
    return tuple((index >> i) & 1 for i in range(5))


def rule(name,index):
    pins, output, title, choices = CATALOG[name]
    return title + ' ' + ' '.join(pair[k] for pair,k in zip(choices,bits(index),strict=True))


def expected(name, index, pins):
    """Independent decision procedure, no use of generated Verilog."""
    a,b,c,d,e = bits(index)
    u,v,w,x,y,z,t = pins[:7]
    if name=='fifo':
        if b and x or d and z or e and t:
            return 0
        return int(u and (not v or a and w or c and y))
    if name=='irq':
        if e and t or a and w:
            return 0
        if d and z or v and not (b and x) and (not c or y):
            return 1
        return int(u and not w)
    if name=='apb':
        if not (u and v and w):
            return 0
        if e and pins[7]:
            return 0
        return int((not a or x) and (not b or y) and not (c and z) and (not d or t))
    if name=='dma':
        if not u:
            return e*y
        if c and z:
            return 1
        if b and y or d and t:
            return 0
        return int(v and w and (not a or x))
    if name=='scan':
        h = v and (not b or z) and not (e and pins[7])
        s = x and (not c or z) and (not d or t)
        if s and (a or not h):
            return y
        return w if h else u
    if name=='burst':
        if not v:
            return e*u*x
        if d and z:
            return 1
        if b and not y or c and t:
            return 0
        return int(u and (w or a and x))
    if name=='stamp':
        if d and t or c and y:
            return 0
        if not u and e and w:
            return 1
        if v and u and not (a and w) and (not b or z):
            return 1
        return int(x and not y)
    if name=='slots':
        if not u or d and t or c and z or e and y and not x:
            return 0
        if not v:
            return 1
        return int(x and (a and w or b and y))
    if name=='watch':
        if not u or c and not y or d and z or e and t:
            return 0
        return int(x and (not v or a) or b and w and v)
    if name=='raster':
        if c and z or not d and not u or e and t:
            return 0
        if a and w:
            return x
        if v:
            return int(x!=y)
        return b*(1-w)
    raise ValueError(name)


def expr(name, index):
    """Reference construction separate from the decision procedure."""
    a,b,c,d,e = bits(index)
    if name=='fifo':
        return 'push & (~full'+a*' | pop'+c*' | replay'+')'+b*' & ~flush'+d*' & ~locked'+e*' & ~rst'
    if name=='irq':
        event='evt'+b*' & ~masked'+c*' & enable'+d*' | fault'
        latch=f'(pending | {event}) & ~ack' if a else f'(pending & ~ack | {event})'
        return latch+e*' & ~rst'
    if name=='apb':
        path=a*' & write'+b*' & strobe'+c*' & ~error'+d*' & secure'
        return 'sel & access & ready'+path+e*' & ~rst'
    if name=='dma':
        return 'active & (ready & tail'+a*' & last_row'+b*' & ~cancel'+d*' & ~pause'+c*' | abort'+')'+e*' | ~active & cancel'
    if name=='scan':
        h='host'+b*' & mask'+e*' & ~hold_host'
        s='shift'+c*' & mask'+d*' & test_en'
        hi,lo,first,second=(s,h,'shifted','host_bit') if a else (h,s,'host_bit','shifted')
        return f'({hi}) & {first} | ~({hi}) & (({lo}) & {second} | ~({lo}) & old)'
    if name=='burst':
        return 'owned & (beat & (last_word'+a*' | err'+')'+b*' & valid'+c*' & ~retry'+d*' | cancel'+')'+e*' | ~owned & beat & err'
    if name=='stamp':
        loss = 'capture & full'+a*' & ~take'+b*' & armed'+e*' | take & ~full'
        latch = f'(missed | {loss}) & ~clear' if c else f'(missed & ~clear | {loss})'
        return latch+d*' & ~rst'
    if name=='slots':
        release=' | '.join(k for k,v in [('complete',a),('fault',b)] if v)
        path=' | tag_match & ('+release+')' if release else ''
        return 'req & (~owned'+path+')'+c*' & ~retry'+d*' & ~halt'+e*' & ~(fault & ~tag_match)'
    if name=='watch':
        return 'tick & (deadline'+(not a)*' & ~feed'+b*' | early & feed'+')'+c*' & enable'+d*' & ~rst'+e*' & ~debug'
    if name=='raster':
        fail='active & (fifth ^ eol)'+b*' | ~active & ~sof'
        if a:
            fail='sof & eol | ~sof & ('+fail+')'
        return '('+fail+')'+c*' & ~blank'+(not d)*' & valid'+e*' & ~rst'
    raise ValueError(name)


def domain(name):
    return product((0,1), repeat=len(CATALOG[name][0].split()))
