"""Small two-state continuous-assignment language. Never run supplied source."""
import re



class Invalid(ValueError):
    pass


PRECEDENCE = {'|':1,'^':2,'&':3}


def parse(raw, inputs, outputs):
    if not raw.isascii() or len(raw)>2048:
        raise Invalid('size')
    tokens = re.findall(r"1'b[01]|[A-Za-z_][A-Za-z_0-9]*|[^ \t\r\n]",raw.decode('ascii'))
    if len(tokens)>160:
        raise Invalid('too many tokens')
    tokens.reverse()

    def take():
        if not tokens:
            raise Invalid('incomplete')
        return tokens.pop()

    def expr(low=1):
        t = take()
        if t=='(':
            left = expr()
            if take()!=')':
                raise Invalid('closing parenthesis')
        elif t=='~':
            if tokens and tokens[-1]=='~':
                raise Invalid('group nested negations')
            left = ('~',expr(4))
        elif t in inputs or t in ("1'b0","1'b1"):
            left = t
        else:
            raise Invalid('term')
        while tokens and PRECEDENCE.get(tokens[-1],0)>=low:
            op = take()
            left = (op,left,expr(PRECEDENCE[op]+1))
        return left

    values = {}
    while tokens:
        if take()!='assign':
            raise Invalid('continuous assignments only')
        name = take()
        if name not in outputs or name in values or take()!='=':
            raise Invalid('assignment target')
        values[name] = expr()
        if take()!=';':
            raise Invalid('terminator')
    if set(values)!=set(outputs):
        raise Invalid('missing driver')
    return [values[n] for n in outputs]


def evaluate(node, inputs):
    if isinstance(node,str):
        return int(node[-1]) if node.startswith("1'b") else inputs[node]
    x = evaluate(node[1],inputs)
    if node[0]=='~':
        return 1-x
    y = evaluate(node[2],inputs)
    return {'&':x&y,'|':x|y,'^':x^y}[node[0]]


def render(node):
    if isinstance(node,str):
        return node
    if node[0]=='~':
        return f'(~{render(node[1])})'
    return f'({render(node[1])} {node[0]} {render(node[2])})'
