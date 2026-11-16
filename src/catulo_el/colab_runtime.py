"""Explicit heavy setup helpers for the Colab runtime only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


# Official versioned wheel; the upstream -any- alias was removed (invalid PEP 440).
LATINCY_WHEEL = (
    'https://huggingface.co/latincy/la_core_web_lg/resolve/'
    'eef57207424f80d2e3806315bdc08554f432f740/'
    'la_core_web_lg-3.9.8-py3-none-any.whl'
    '#sha256=5b5ca107fd74f5d5abc5269aa3a9710a93c69ff31109c89a5d7ac289f9ddfe72'
)


def install_dependencies(packages):
    """Make pip diagnostics visible in notebook outputs, including failures."""
    result = subprocess.run([sys.executable, '-m', 'pip', 'install', *packages],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(result.stdout or '(pip emitted no output)', flush=True)
    if result.returncode:
        raise RuntimeError('Dependency installation failed; inspect the pip output above before continuing.')


def start_kev(log_dir, checkpoint='kev-0.8b', timeout=1200):
    from .kev_adapter import CHECKPOINTS, KevDecisionRanker
    if not Path('/content').is_dir():
        raise RuntimeError('Kev GPU setup is intended for Colab /content')
    if checkpoint not in CHECKPOINTS:
        raise ValueError('Unknown Kev checkpoint')
    probe = KevDecisionRanker(checkpoint, enabled=True, timeout=2)
    try:
        probe.health()
    except ConnectionError:
        pass
    else:
        raise RuntimeError('Port 8009 already has a server. Restart the Colab runtime before launching a new checkpoint.')
    target = Path(log_dir)
    target.mkdir(parents=True, exist_ok=True)
    repo = Path('/content/kev')
    if not repo.exists():
        subprocess.run(['git', 'clone', 'https://github.com/jaredpalmer/kev.git', str(repo)], check=True)
    if not shutil.which('uv'):
        subprocess.run([sys.executable, '-m', 'pip', 'install', 'uv'], check=True)
    subprocess.run(['uv', 'sync', '--extra', 'serve'], cwd=repo, check=True)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
    log = (target/'kev_server.log').open('a', encoding='utf-8')
    # The server is a separate environment and process; no secret values are printed.
    process = subprocess.Popen(['uv', 'run', '--extra', 'serve', 'python', '-m', 'kev.serve',
                                '--run', CHECKPOINTS[checkpoint], '--port', '8009', '--device', 'cuda'],
                               cwd=repo, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    log.close()
    (target/'kev_launch.json').write_text(json.dumps({'git_commit': revision, 'pid': process.pid,
                                                      'checkpoint': CHECKPOINTS[checkpoint]}), encoding='utf-8')
    ranker = KevDecisionRanker(checkpoint, enabled=True)
    deadline = time.monotonic() + timeout
    last_update = 0
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'Kev stopped; inspect {target / "kev_server.log"}')
        try:
            ranker.health()
            return ranker
        except ConnectionError:
            if time.monotonic() - last_update > 30:
                print(f'Waiting for Kev; log: {target / "kev_server.log"}', flush=True)
                last_update = time.monotonic()
            time.sleep(5)
    process.terminate()
    raise TimeoutError(f'Kev not ready; inspect {target / "kev_server.log"}')
