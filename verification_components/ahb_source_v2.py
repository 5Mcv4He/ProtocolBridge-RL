"""Single-target AHB grader entry with ordered ANSI ports, in a fresh process."""
from task_families.ahb_to_apb_v1 import grade as base
from verification_components.rtl_interface_v1.ports import compare

lexical_policy = base.source_policy


def source_policy(text):
    reason = lexical_policy(text)
    if reason not in (None, 'fixed_interface'):
        return reason
    return compare(text, (base.HERE/'bridge.sv.in').read_text())


if __name__ == '__main__':
    # Only the standalone grading process changes policy. No candidate rewrite.
    base.source_policy = source_policy
    raise SystemExit(base.main())
