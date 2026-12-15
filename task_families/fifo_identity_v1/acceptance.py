"""Apply the sequence SDK protocol to identity edits without changing the frozen challenge."""
from importlib.util import module_from_spec, spec_from_file_location

from scripts import sequence_acceptance_v1 as previous
from . import task


def cases(key):
    examples = {label:b for label,b,_ in task.cases(key)}
    return examples['actual'],examples['two'],examples['correct-0']


spec = spec_from_file_location(previous.__name__+'_identity',previous.__file__)
implementation = module_from_spec(spec)
spec.loader.exec_module(implementation)
implementation.runner = lambda key:task
implementation.cases = cases
prepare = implementation.prepare
verify = implementation.verify
validate = implementation.validate
