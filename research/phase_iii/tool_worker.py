"""Isolated optional SDK process. Never creates a model session."""
from importlib.metadata import version
from pathlib import Path
import json
import os
import sys


def main():
    from deepseek_harness import DeepSeekHarness
    if (os.environ.get('DEEPSEEK_API_KEY')!='offline-only' or any(
            version(pkg)!='0.2.2rc2' for pkg in ('deepseek-harness-sdk','deepseek-harness-runtime-bin'))):
        raise RuntimeError('Wrong worker configuration')
    here = Path.cwd()
    plugin = dict(id='engineering-actions',name=str(Path(__file__).with_name('tool_executor.mjs')),
                  inject=['tools'],config=dict(socket=str(here/'actions')))
    changes = [dict(id=k,disabled=True) for k in
               ('persistent-bash','persistent-pwsh','tool-fs','tool-working-directory','llm-retry')]
    changes += [dict(id='session-log-deepseek',config=dict(enabled=False)),dict(insert=[plugin])]
    patch = here/'patch.json'
    patch.write_text(json.dumps(changes))
    with DeepSeekHarness(cwd=str(here),dsh_home=str(here/'dsh'),profile='sdk-minimal',
            provider='deepseek-official',model='deepseek-flash',reasoning_effort='off',
            max_tokens=1200,patches=(str(patch),),initialize_timeout_seconds=65,
            request_timeout_seconds=65):
        sys.stdin.readline()


if __name__=='__main__':
    main()
