"""Consume the pin stream as a peripheral target and a separate upstream client."""


def audit(p, rows):
    pending = None
    previous = None
    coverage = set()
    for index,(request,actual) in enumerate(rows):
        rst,req,wr,addr,data,mask,ready,err,rd = request
        sel,en,we,pa,pd,done,failed,result = actual
        completion = (0,0,0)
        access = False
        if rst:
            if pending:
                coverage.add('cancel')
            pending = None
        elif pending is None:
            if req:
                if mask:
                    pending = [addr,wr,data,mask,0,0]
                else:
                    completion = (1,0,0)
                    coverage.add('empty')
        elif not previous[1]:
            access = True
        elif not ready:
            coverage.add('wait')
            access = True
            if actual != previous:
                raise ValueError(f'Unstable wait at {index}')
        else:
            base,write,_,remaining,word,sticky = pending
            pos = (previous[3]-base) ^ (3 if p.reverse else 0)
            if not 0<=pos<4 or remaining % (2<<pos) != (1<<pos):
                raise ValueError(f'Out-of-order transfer at {index}')
            remaining ^= 1<<pos
            if err:
                if remaining:
                    coverage.add('early_error')
                sticky = 1
                if not p.drain:
                    remaining = 0
            elif not write:
                word |= rd << (8*pos)
            if remaining:
                pending[3:] = remaining,word,sticky
            else:
                completion = (1,sticky,word)
                pending = None
        if pending:
            base,write,payload,left,_,_ = pending
            low = (left & -left).bit_length()-1
            target = base | (low ^ (3 if p.reverse else 0))
            bus = (1,int(access),write,target,(payload >> (8*low)) & 255 if write else 0)
        else:
            bus = (0,)*5
        if actual != bus+completion:
            raise ValueError(f'Interface disagreement at {index}')
        previous = actual
    if pending or coverage != {'cancel','empty','early_error','wait'}:
        raise ValueError('Incomplete challenge')
