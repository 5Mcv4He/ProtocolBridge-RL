"""Expand equivalent ANSI grouping; retain all previous source safety checks."""
from task_families.apb_register_v2.campaign import source_policy as historical_policy
from task_families.apb_register_v1.generate import PORTS
from verification_components.rtl_interface_v1.ports import compare


def source_policy(text):
    old=historical_policy(text)
    if old not in (None,'fixed_interface'):return old
    return compare(text,PORTS)
