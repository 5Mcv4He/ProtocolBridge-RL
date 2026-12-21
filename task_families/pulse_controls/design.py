"""Short synchronous control contracts. Ports are explicit, including all prior state."""
from dataclasses import dataclass
from itertools import product
from functools import cached_property

from research.phase_v import semantics
from research.phase_iv6.coverage import require
from research.phase_iii.assignment_guard import allowed
from task_families.lin_service import logic

LEVELS = ('pulse','state','joined')
DIALECT = ("Return just one assign per output, in any order. Single bits only. RHS may use "
           "only the listed inputs, 1'b0, 1'b1, parentheses, ~ & ^ | (decreasing precedence). "
           "No XNOR, adjacent negations, comments, declarations or intermediate names. "
           "ASCII, at most 160 lexical tokens and 2048 bytes. All binary inputs legal. "
           "Use the values immediately before each edge. rst forces every output low.")


@dataclass(frozen=True)
class Trigger:
    mode: str
    threshold: int
    clear_wins: bool
    level: str

    @property
    def family(self):
        return 'spi_capture' if self.mode=='spi' else 'dma_threshold'

    @property
    def name(self):
        return f'{self.mode}_{self.threshold}_{"clear" if self.clear_wins else "set"}_{self.level}_v1'

    @property
    def pins(self):
        if self.mode=='spi':
            return ('selected','sample','eighth','parity_ok')
        return ('valid','ready','hi','lo')

    @property
    def inputs(self):
        return ('rst',)+self.pins+dict(pulse=(),state=('pending','clear'),
                                       joined=('pending','clear','mask'))[self.level]

    @property
    def outputs(self):
        return dict(pulse=('hit',),state=('pending_d',),
                    joined=('hit','pending_d','irq'))[self.level]

    def spec(self):
        if self.mode=='spi':
            rule = ('SPI receive. An event occurs only on a selected sample marking the eighth bit '
                    'with parity_ok high. All four qualifiers must hold.')
        else:
            encoding = 'reflected Gray (00,01,11,10 for 0,1,2,3)' if self.mode=='gray' else 'binary'
            rule = (f'DMA descriptor issue. An event occurs on a valid and ready transfer with '
                    f'pre-transfer free count (hi,lo), unsigned {encoding}, at least {self.threshold}.')
        if 'hit' in self.outputs:
            rule += ' hit is the event.'
        if self.level!='pulse':
            priority = 'clear' if self.clear_wins else 'the event'
            rule += (' pending_d holds pending until clear or an event. Clear resets the flag; '
                     f'an event sets it. When simultaneous, {priority} wins.')
        if self.level=='joined':
            rule += ' irq reflects the NEW pending value unless mask is high, when irq must be low.'
        return description(self,rule)

    def expected(self,b):
        rst,a,b0,x,y,*extra = b
        if rst:
            return (0,)*len(self.outputs)
        if self.mode=='spi':
            event = int(all((a,b0,x,y)))
        else:
            count = 2*x+(y^x if self.mode=='gray' else y)
            event = int(a and b0 and count>=self.threshold)
        if not extra:
            return (event,)
        pending,clear,*mask = extra
        if self.clear_wins and clear:
            pending = 0
        elif event:
            pending = 1
        elif clear:
            pending = 0
        return (event,pending,pending & (1-mask[0])) if mask else (pending,)

    def equations(self,kind):
        if self.mode=='spi':
            event = 'selected & sample & eighth & parity_ok'
            bad = 'selected & sample & eighth'
        else:
            valid = ('hi | lo','hi','hi & lo')[self.threshold-1]
            if self.mode=='gray':
                valid = ('hi | lo','hi','hi & ~lo')[self.threshold-1]
            event = f'valid & ready & ({valid})'
            bad = f'valid & ({valid})'
        if kind=='qualifier':
            event = bad
        if kind=='reset':
            reset = "1'b1"
        else:
            reset = '~rst'
        priority = self.clear_wins ^ (kind=='priority')
        state = f'~clear & (pending | ({event}))' if priority else f'(pending & ~clear) | ({event})'
        interrupt = 'pending' if kind=='old' else f'({state})'
        return dict(hit=f'{reset} & ({event})',pending_d=f'{reset} & ({state})',
                    irq=f'{reset} & ~mask & {interrupt}')

    def source(self,kind):
        return source(self,kind)

    @cached_property
    def space(self):
        return space(self)


@dataclass(frozen=True)
class Commit:
    """Double-buffered PWM comparator update. Trip inhibits publication independently of writes."""
    bypass: bool
    level: str
    family = 'pwm_shadow'
    inputs = ('rst','wrap','trip','write','dirty')

    @property
    def name(self):
        return f'pwm_{"forward" if self.bypass else "old"}_{self.level}_v1'

    @property
    def outputs(self):
        return dict(pulse=('load',),state=('dirty_d',),
                    joined=('load','dirty_d','from_bus'))[self.level]

    def spec(self):
        rule = ('PWM duty shadow register. Each write overwrites the shadow and marks it dirty. '
                'Only a wrap without trip can transfer a dirty shadow to the active register. '
                'Transfer consumes the dirty flag. ')
        rule += ('Process write BEFORE transfer. ' if self.bypass else 'Process transfer BEFORE write. ')
        if 'load' in self.outputs:
            rule += 'load marks a transfer. '
        if 'dirty_d' in self.outputs:
            rule += 'dirty_d is the next dirty flag. '
        if 'from_bus' in self.outputs:
            rule += 'from_bus is high only for a transfer using the current write data.'
        return description(self,rule)

    def expected(self,b):
        rst,wrap,trip,write,dirty = b
        if rst:
            return (0,)*len(self.outputs)
        value = 'previous' if dirty else None
        if self.bypass and write:
            value = 'bus'
        active = None
        if wrap and not trip:
            active,value = value,None
        if not self.bypass and write:
            value = 'bus'
        values = dict(load=active is not None,dirty_d=value is not None,from_bus=active=='bus')
        return tuple(int(values[k]) for k in self.outputs)

    def equations(self,kind):
        early = self.bypass ^ (kind=='priority')
        enable = 'wrap' if kind=='qualifier' else 'wrap & ~trip'
        reset = "1'b1" if kind=='reset' else '~rst'
        store = 'dirty | write' if early else 'dirty'
        after = f'({store}) & ~({enable})' if early else f'write | (dirty & ~({enable}))'
        take = f'{reset} & ({enable}) & write' if early else "1'b0"
        return dict(load=f'{reset} & ({enable}) & ({store})',dirty_d=f'{reset} & ({after})',
                    from_bus=take)

    def source(self,kind):
        return source(self,kind)

    @cached_property
    def space(self):
        return space(self)


def description(obj,rule):
    return (rule+'\nInputs: '+', '.join(obj.inputs)+'. Outputs: '+', '.join(obj.outputs)+
            '.\n'+DIALECT+'\n')


def space(obj):
    return semantics.Space(obj.inputs,obj.outputs,tuple(product((0,1),repeat=len(obj.inputs))))


def source(obj,kind):
    require(kind in ('good','alternate')+faults(obj),'Unknown control')
    eq = obj.equations(kind)
    if kind=='alternate':
        return alternate(obj)
    return ''.join(f'assign {name} = {eq[name]};\n' for name in obj.outputs)


def faults(obj):
    extra = ('priority',) if isinstance(obj,Commit) or obj.level!='pulse' else ()
    if isinstance(obj,Trigger) and obj.level=='joined':
        extra += ('old',)
    return ('qualifier','reset')+extra


def parse(obj,raw):
    if not allowed(raw):
        raise logic.Invalid('ambiguous operator')
    return logic.parse(raw,obj.inputs,obj.outputs)


def enroll():
    """Declare exposure by rule and draft, before writing any solution."""
    for level in LEVELS:
        for threshold,clear in ((1,False),(2,False),(1,True)):
            if level=='pulse' and clear:
                continue
            p = Trigger('binary',threshold,clear,level)
            yield p,'qualifier','train'
            if threshold==1 and not clear:
                yield p,'reset','new_draft'
        yield Trigger('binary',3,False,level),'qualifier','new_parameter'
        if level!='pulse':
            yield Trigger('binary',2,True,level),'priority','unseen_combination'
        yield Trigger('gray',3,False,level),'qualifier','other_encoding'
        yield Trigger('spi',0,False,level),'qualifier','other_protocol'
        for bypass in (False,True):
            yield Commit(bypass,level),'priority','independent_rule'


def alternate(obj):
    if isinstance(obj,Commit):
        hold = '(~wrap | trip)'
        ready = 'dirty | write' if obj.bypass else 'dirty'
        valid = f'~(rst | {hold})'
        q = f'({ready}) & {hold}' if obj.bypass else f'(dirty & {hold}) | write'
        values = dict(load=f'({ready}) & {valid}',dirty_d=f'({q}) & ~rst',
                      from_bus=f'write & {valid}' if obj.bypass else 'rst & ~rst')
    else:
        if obj.mode=='spi':
            idle = '~eighth | ~selected | ~parity_ok | ~sample'
        else:
            few = ('(~hi & ~lo)','~hi','~hi | lo' if obj.mode=='gray' else '~hi | ~lo')
            idle = f'~ready | ~valid | {few[obj.threshold-1]}'
        block = f'~pending & ({idle}) | clear' if obj.clear_wins else f'(clear | ~pending) & ({idle})'
        values = dict(hit=f'~(rst | {idle})',pending_d=f'~(rst | {block})',
                      irq=f'~(mask | rst | {block})')
    return ''.join(f'assign {k} = {values[k]};\n' for k in reversed(obj.outputs))
