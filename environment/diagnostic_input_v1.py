"""Public invalid-input feedback prototype. No mutation or grader access."""
from hashlib import sha256
import json

from task_families.diagnostics_v1.objects import parse


def hint(contract, raw, receipt):
    """Only annotate rejected public inputs, never replay or guess a functional verdict."""
    if (receipt.get('schema')!='diagnostic-grade-v1' or receipt.get('evaluation_role')!='public'
            or receipt.get('category')!='invalid_submission' or receipt.get('reward') is not None
            or receipt.get('verification_complete') is not False
            or receipt.get('source_sha256')!=sha256(raw).hexdigest()):
        raise ValueError('Unverified public rejection')
    try:
        parse(contract,raw)
    except ValueError:
        pass
    else:
        raise ValueError('Admissible stimulus was rejected')
    if len(raw)>1024:
        return dict(rule='utf8_byte_limit',maximum=1024)
    try:
        sequence=json.loads(raw.decode('utf8'))
    except ValueError:
        return dict(rule='json_encoding')
    limit=16 if 'depth' in contract else 8
    if type(sequence)!=list or not 1<=len(sequence)<=limit:
        return dict(rule='row_count',minimum=1,maximum=limit)
    for i,row in enumerate(sequence,1):
        if type(row)!=list or len(row)!=(2 if 'base' in contract else 3):
            return dict(row=i,rule='row_shape')
        if any(type(x)!=int or not 0<=x<2**32 for x in row):
            return dict(row=i,rule='unsigned_decimal_integer')
        a,b,*rest=row
        if 'base' in contract:
            if b not in contract['transfer_bytes']:
                return dict(row=i,rule='unsupported_size')
            if a%b:
                return dict(row=i,rule='natural_alignment',address=a,size=b,remainder=a%b)
            if a<contract['base'] or a+b>contract['base']+contract['size']:
                return dict(row=i,rule='aperture')
        elif 'registers' in contract:
            if a not in {r['address'] for r in contract['registers']}:
                return dict(row=i,rule='unknown_address')
            if b>15:
                return dict(row=i,rule='four_bit_strobe',actual=b,maximum=15)
        elif a>4 or max(b,*rest)>255:
            return dict(row=i,rule='opcode_or_id_out_of_range')
    raise ValueError('No known explanation. Require review')
