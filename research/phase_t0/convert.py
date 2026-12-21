"""Bound the MLX allocator while converting public Qwen weights to affine int4."""
import argparse
from pathlib import Path
import mlx.core as mx
from mlx_lm.convert import convert

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--memory-gib',type=float,default=3.5)
    a=p.parse_args()
    mx.set_memory_limit(int(a.memory_gib*1024**3));mx.set_cache_limit(128*1024**2)
    convert(str(a.source),str(a.out),quantize=True,q_bits=4,q_group_size=64,
            trust_remote_code=False)

if __name__=='__main__':main()
