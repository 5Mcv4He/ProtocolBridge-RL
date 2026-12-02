"""Bounded engineering-domain adapters for the shared material consumer.

The dispatch keys identify qualified domains, never individual task IDs or
candidate-selected Python modules. Historical runners remain unchanged.
"""
from importlib import import_module
from types import SimpleNamespace

DOMAINS = {
    'ahb_to_apb_v1': ('environment.ahb_backend_v1', 'environment.ahb_admission_v1', 'ahb-layered-admission-v1'),
    'apb_register_v1': ('environment.register_backend_v1', 'environment.register_admission_v1', 'register-layered-admission-v1'),
}


def load(domain):
    if not isinstance(domain, str) or domain not in DOMAINS:
        raise ValueError('Unsupported qualified engineering domain')
    backend, admission, schema = DOMAINS[domain]
    b, a = import_module(backend), import_module(admission)
    return SimpleNamespace(Backend=b.Backend, validate=a.validate,
                           sources=list(a.RECEIPT_SOURCES), admission_schema=schema)
