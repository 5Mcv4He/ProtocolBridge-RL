"""Separate masking correctness from shape-dependent output projection numerics."""
import mlx.core as mx
import mlx.nn as nn
from research.phase_t0.train import answer_loss


def compare(model,t,b):
    x=mx.array([t[:-1]])
    labels=mx.array([t[1:]])
    hidden=model.model(x)
    head=model.model.embed_tokens.as_linear if model.args.tie_word_embeddings else model.lm_head
    full=head(hidden)
    short=head(hidden[:,b-1:,:])
    reference=full[:,b-1:,:]
    def ce(logits):
        return nn.losses.cross_entropy(logits,labels[:,b-1:])
    def fp(logits):
        return ce(logits.astype(mx.float32)).mean()
    masked=nn.losses.cross_entropy(full.astype(mx.float32),labels)
    keep=mx.arange(len(t)-1)>=b-1
    exact=(mx.where(keep,masked,0).sum()/(len(t)-b)).item()
    a=answer_loss(model,t,b).item()
    c=ce(short).mean().item()
    assert a==c
    diff=abs(exact-fp(reference).item())
    assert diff<1e-5
    # CE(z+d)-CE(z) = log E_softmax(z)[exp(d)] - d[label].
    # BF16 unit roundoff on logits does not bound the absolute loss gap.
    z=reference.astype(mx.float32)
    delta=short.astype(mx.float32)-z
    gold=mx.take_along_axis(delta,labels[:,b-1:,None],axis=-1).squeeze(-1)
    shift=(mx.log((mx.softmax(z,axis=-1)*mx.exp(delta)).sum(axis=-1))-gold).mean().item()
    residual=abs(fp(short).item()-exact-shift)
    assert residual<1e-5
    return dict(ce_shift=shift,ce_residual=residual,dtype=str(short.dtype),sliced=a,full_masked=ce(reference).mean().item(),
                masked_fp32=exact,mask_difference=diff,short_fp32=fp(short).item(),
                head_abs_max=mx.max(mx.abs(reference-short)).item(),
                head_abs_mean=mx.mean(mx.abs(reference-short).astype(mx.float32)).item(),
                relative_head_l2=(mx.linalg.norm((reference-short).astype(mx.float32))/
                                  mx.linalg.norm(reference.astype(mx.float32))).item(),
                next_shift_error=abs(exact-nn.losses.cross_entropy(reference.astype(mx.float32),
                                      x[:,b-1:]).mean().item()))


if __name__=='__main__':
    from .fit import create,encode_row,rows
    from pathlib import Path
    import sys,json
    net,tok,_=create(Path(sys.argv[1]),sys.argv[2],21)
    for k,row in enumerate(list(rows(sys.argv[3]))[::16]):
        print(json.dumps(compare(net,*encode_row(tok,row))),flush=True)
        mx.clear_cache()
