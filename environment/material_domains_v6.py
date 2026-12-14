"""Allowlisted engineering profiles for the sixth native material runner."""
from types import SimpleNamespace
from environment import ahb_router_admission_v1 as gate
from environment.ahb_router_backend_v1 import Backend


def load(domain):
    if domain != gate.DOMAIN:
        raise ValueError('Unsupported engineering profile')
    return SimpleNamespace(Backend=Backend, validate=gate.validate,
                           sources=gate.GATE_SOURCES, admission_schema=gate.SCHEMA)
