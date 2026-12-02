"""No success without complete summaries and actual directed obligations."""
import re
from .grade_inputs import expectations


def compile_result(log, rc):
    if rc == 0:
        return dict(reward=None, category='compiled_not_verified', verification_complete=False)
    errors = re.findall(r'Error-\[.*?(?=\nError-|\Z)', log, re.S)
    infra = re.search(r'(?:license|licensing)[^\n]*(?:fail|unavailable|denied|error)|cannot[^\n]*check.?out|cannot find', log, re.I)
    candidate = errors and all('candidate.sv' in e[:400] for e in errors) and not infra
    return dict(reward=0.0 if candidate else None, category='compile_error' if candidate else 'infrastructure_error', verification_complete=False)


def simulation_result(log, rc, value, phase, pipeline):
    unknown = dict(reward=None, category='infrastructure_error', verification_complete=False)
    if rc in (124, 137):
        return dict(unknown, category='infrastructure_timeout')
    if rc or 'PB_INFRA' in log or re.search(r'(?:license|licensing)[^\n]*(?:fail|unavailable|denied)|cannot[^\n]*check.?out', log, re.I):
        return unknown
    timeout = re.findall(r'^PB_A2P_TIMEOUT accepted=(\d+) completed=(\d+)$', log, re.M)
    if timeout:
        # The finite watchdog establishes incomplete execution, not by itself
        # a candidate violation. Accepted requests have a separate timing check.
        return dict(unknown, category='test_timeout')
    errors = re.findall(r'^UVM_ERROR\s*:\s*(\d+)\s*$', log, re.M)
    fatals = re.findall(r'^UVM_FATAL\s*:\s*(\d+)\s*$', log, re.M)
    if len(errors) != 1 or fatals != ['0']:
        return unknown
    known = re.findall(r'^UVM_ERROR[^\n]*\[(PB_FUNCTION|PB_TIMING|register_fail:AMBA:[^\]]+)\]', log, re.M)
    if int(errors[0]):
        if len(known) != int(errors[0]):
            return unknown
        return dict(unknown, reward=0.0, category='transaction_functional_error' if known[0] == 'PB_FUNCTION' else 'protocol_timing_error')
    expected = expectations(value, phase)
    counts = (expected['requests'], expected['requests'], expected['apb_transfers'], expected['apb_transfers'], expected['errors'], expected['wait_edges'])
    done = re.findall(r'^PB_A2P_DONE accepted=(\d+) completed=(\d+) apb=(\d+) monitor=(\d+) errors=(\d+) waits=(\d+)$', log, re.M)
    overlaps = re.findall(r'^PB_A2P_OVERLAP observed=(\d+) requested=(\d+)$', log, re.M)
    response = re.findall(r'^PB_A2P_RESPONSE_IDENTITY addresses=(\d+)$', log, re.M)
    reset = re.findall(r'^PB_A2P_RESET cancelled=(\d+) stage=(\d+)$', log, re.M)
    committed = re.findall(r'^PB_A2P_COMMIT_RESET external=(\d+) retired=(\d+) preserved_reads=(\d+)$', log, re.M)
    waits = re.findall(r'^PB_A2P_WAIT_BINS mask=([0-9a-f]+)$', log, re.M)
    if (len(done) != 1 or tuple(map(int, done[0])) != counts
            or len(overlaps) != 1 or int(overlaps[0][1]) != pipeline or (pipeline and int(overlaps[0][0]) == 0)
            or len(response) != 1 or int(response[0]) < 2
            or reset != ([('1', str(phase))] if phase else [])
            or committed != ([('1', '0', '1')] if phase == 3 else []) or waits != ['ff']):
        return dict(unknown, category='incomplete_verification')
    return dict(reward=1.0, category='pass', verification_complete=True, activity=expected,
                wait_bins=8, response_contrast_addresses=int(response[0]), phase_overlaps=int(overlaps[0][0]))
