"""Independent logic equations and fault injection sites."""
from .contract import Contract


def equations(c):
    if c.kind=='mailbox':
        free = '~valid' if c.variant else '(~valid | drain)'
        put = '(complete & selected & good)'
        return ('valid & drain', f'{put} & {free}',
                f'(sticky & ~clear) | ({put} & ~({free}))')
    if c.kind=='reply':
        allow = '(~busy | (finish & ~good))' if c.variant else '~busy'
        start = f'(header & selected & valid & ~cancel & {allow})'
        return (start,'busy & finish & good & ~cancel',
                f'{start} | (busy & ~finish & ~cancel)')
    event = '(complete & selected & (~good | full))'
    new = f'({event} | (pending & ~ack))'
    capture = event if c.variant else f'{event} & (~pending | ack)'
    return capture,new,f'{new} & ~masked'


def program(c, label):
    bodies = list(equations(c))
    guards = ['~reset']*3
    if label=='alternate':
        return ''.join(f'assign {name} = ~(reset | ~({expr}));\n'
                       for name,expr in reversed(list(zip(c.outputs,bodies))))
    if label=='lifecycle':
        bodies = list(equations(Contract(c.kind,1-c.variant)))
    elif label=='reset':
        guards[2] = "1'b1"
    elif label=='owner':
        bodies = [expr.replace('selected',"1'b1") for expr in bodies]
    elif label=='priority':
        if c.kind=='mailbox':
            guards[2] += ' & ~clear'
        elif c.kind=='reply':
            bodies[1] = 'busy & finish & good'
        else:
            guards[1] += ' & ~ack'
    elif label=='multiple':
        return program(c,'lifecycle').replace('selected',"1'b1")
    elif label=='blank':
        return ''.join(f"assign {name} = 1'b0;\n" for name in c.outputs)
    elif label!='reference':
        raise ValueError('Unknown control')
    return ''.join(f'assign {n} = {g} & ({body});\n'
                   for n,g,body in zip(c.outputs,guards,bodies))


GOOD = ('reference','alternate')
BAD = ('lifecycle','reset','owner','priority','multiple','blank')
