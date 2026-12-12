"""Bounded engineering-domain adapters for the shared material consumer.

The dispatch keys identify qualified domains, never individual task IDs or
candidate-selected Python modules. Historical runners remain unchanged.
"""
from importlib import import_module
from types import SimpleNamespace

DOMAINS = {
    'apb_register_v3': ('environment.register_backend_v3', 'environment.register_semantic_admission_v3', 'register-semantic-admission-v3'),
}


def load(domain):
    if not isinstance(domain, str) or domain not in DOMAINS:
        raise ValueError('Unsupported qualified engineering domain')
    backend, admission, schema = DOMAINS[domain]
    b, a = import_module(backend), import_module(admission)
    return SimpleNamespace(Backend=b.Backend, validate=a.validate,
                           sources=list(a.GATE_SOURCES), admission_schema=schema)
