"""Run only our child with a resource watchdog; never signal unrelated programs."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import psutil

GIB = 1024**3

def snapshot(path):
    start = time.monotonic()
    subprocess.run(['/usr/bin/true'], timeout=3, check=True)
    response = time.monotonic()-start
    v = psutil.virtual_memory()
    pressure=subprocess.run(['/usr/sbin/sysctl','-n','kern.memorystatus_vm_pressure_level'],
                            capture_output=True,text=True,timeout=3)
    return dict(time=time.time(), available=v.available, memory_percent=v.percent,
                swap=psutil.swap_memory().used, disk_free=psutil.disk_usage(path).free,
                response_seconds=response,kernel_pressure=int(pressure.stdout.strip())if pressure.returncode==0 else None)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--swap-growth-gib', type=float, default=.75)
    p.add_argument('--rss-gib', type=float, default=5)
    p.add_argument('--seconds', type=int, default=7200)
    p.add_argument('command', nargs=argparse.REMAINDER)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    before = snapshot(a.out)
    command = a.command[1:] if a.command[:1] == ['--'] else a.command
    assert command
    samples = []
    reason = None
    start = time.monotonic()
    with (a.out/'console.log').open('x') as log, (a.out/'resources.jsonl').open('x') as stream:
        child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        (a.out/'pid').write_text(str(child.pid))
        pressure_streak = 0
        while child.poll() is None:
            try:
                s = snapshot(a.out)
            except (OSError,subprocess.TimeoutExpired) as error:
                s=dict(samples[-1] if samples else before,observation_error=type(error).__name__)
                reason='watchdog_observation_error'
            try:
                process = psutil.Process(child.pid)
                s['rss'] = process.memory_info().rss + sum(
                    x.memory_info().rss for x in process.children(recursive=True) if x.is_running())
            except psutil.NoSuchProcess:
                s['rss'] = 0
            s['swap_growth'] = s['swap']-before['swap']
            samples.append(s)
            stream.write(json.dumps(s)+'\n'); stream.flush()
            worsened=(s.get('kernel_pressure')is not None and
                      s['kernel_pressure']>before.get('kernel_pressure',1))
            pressure_streak = pressure_streak+1 if s['available'] < .75*GIB or s['response_seconds'] > 1 or worsened else 0
            if reason:
                pass
            elif s.get('kernel_pressure')==4:
                reason='critical_kernel_memory_pressure'
            elif s['swap_growth'] > a.swap_growth_gib*GIB:
                reason = 'swap_growth_limit'
            elif s['rss'] > a.rss_gib*GIB:
                reason = 'child_rss_limit'
            elif s['disk_free'] < 4*GIB:
                reason = 'disk_free_limit'
            elif pressure_streak >= 3:
                reason = 'sustained_memory_or_response_pressure'
            elif time.monotonic()-start > a.seconds:
                reason = 'wallclock_limit'
            if reason:
                os.killpg(child.pid, signal.SIGINT)
                try:
                    child.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                break
            time.sleep(2)
        code = child.wait()
    result = dict(command=command, pid=child.pid, exit_code=code, guard_stop=reason,
                  seconds=time.monotonic()-start, before=before, after=snapshot(a.out),
                  peak_rss=max((s['rss'] for s in samples), default=0),
                  peak_swap_growth=max((s['swap_growth'] for s in samples), default=0),
                  min_available=min((s['available'] for s in samples), default=before['available']),
                  peak_response_seconds=max((s['response_seconds'] for s in samples), default=0))
    (a.out/'guard.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))
    raise SystemExit(code if code >= 0 else 128-code)

if __name__ == '__main__':
    main()
