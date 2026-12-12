"""Retain v1 verdict rules and require actual post-update reset observations."""
import re
from task_families.apb_register_v1.results import compile_result
from task_families.apb_register_v1.results import simulation_result as legacy_result

def simulation_result(log,rc,transfers,resets,waits,registers):
    result=legacy_result(log,rc,transfers,resets,waits,registers)
    if result['reward']==1:
        samples=re.findall(r'^PB_REGISTER_RESET_SAMPLES sampled=(\d+)$',log,re.M)
        # Fixed bench holds initial reset for eight edges, later idle resets
        # for three. A marker alone is insufficient: require the exact count.
        expected=8+3*(resets-1)
        if len(samples)!=1 or int(samples[0])!=expected:
            return dict(reward=None,category='incomplete_verification',verification_complete=False)
        result['post_update_reset_samples']=expected
    return result
