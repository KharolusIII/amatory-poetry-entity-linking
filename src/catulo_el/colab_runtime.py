"""Explicit heavy setup helpers for the Colab runtime only."""
import json
import os
from pathlib import Path
import re
import shutil
import signal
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


def stop_kev(process):
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def start_kev(log_dir, checkpoint='kev-0.8b', timeout=1200, *, server_revision=None, managed=False, checkout_root=None):
    from .kev_adapter import CHECKPOINTS, KevDecisionRanker
    if checkout_root is None and not Path('/content').is_dir():
        raise RuntimeError('Kev GPU setup is intended for Colab /content')
    if checkpoint not in CHECKPOINTS:
        raise ValueError('Unknown Kev checkpoint')
    if server_revision is not None and not re.fullmatch(r'[0-9a-f]{40}', server_revision):
        raise ValueError('Kev server revision must be a full Git commit hash')
    probe = KevDecisionRanker(checkpoint, enabled=True, timeout=2)
    try:
        probe.health()
    except ConnectionError:
        pass
    else:
        raise RuntimeError('Port 8009 already has a server. Restart the Colab runtime before launching a new checkpoint.')
    target = Path(log_dir)
    target.mkdir(parents=True, exist_ok=True)
    parent = Path(checkout_root) if checkout_root is not None else Path('/content')
    parent.mkdir(parents=True, exist_ok=True)
    repo = parent / ('kev' if server_revision is None else f'kev-{server_revision[:12]}')
    if not repo.exists():
        subprocess.run(['git', 'clone', 'https://github.com/jaredpalmer/kev.git', str(repo)], check=True)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
    if server_revision is not None and revision != server_revision:
        subprocess.run(['git', 'fetch', 'origin', server_revision], cwd=repo, check=True)
        subprocess.run(['git', 'checkout', '--detach', server_revision], cwd=repo, check=True)
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
        if revision != server_revision:
            raise RuntimeError('Kev checkout does not match the requested server revision')
    if not shutil.which('uv'):
        subprocess.run([sys.executable, '-m', 'pip', 'install', 'uv'], check=True)
    flags = ['--frozen', '--extra', 'serve'] if managed else ['--extra', 'serve']
    subprocess.run(['uv', 'sync', *flags], cwd=repo, check=True)
    environment = None
    if managed:
        environment = {k: v for k, v in os.environ.items() if not k.startswith('KEV_') and k != 'OPENAI_API_KEY'}
        environment.update(KEV_TRUNCATE_STATES='0', KEV_DATE_FACTS='0')
    log = (target/'kev_server.log').open('a', encoding='utf-8')
    # The server is a separate environment and process; no secret values are printed.
    process = subprocess.Popen(['uv', 'run', *flags, 'python', '-m', 'kev.serve',
                                '--run', CHECKPOINTS[checkpoint], '--port', '8009', '--device', 'cuda'],
                               cwd=repo, env=environment, stdout=log, stderr=subprocess.STDOUT,
                               start_new_session=True)
    log.close()
    (target/'kev_launch.json').write_text(json.dumps({'git_commit': revision, 'pid': process.pid,
                                                      'checkpoint': CHECKPOINTS[checkpoint]}), encoding='utf-8')
    ranker = KevDecisionRanker(checkpoint, enabled=True)
    deadline = time.monotonic() + timeout
    last_update = 0
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f'Kev stopped; inspect {target / "kev_server.log"}')
            try:
                health = ranker.health()
            except ConnectionError:
                if time.monotonic() - last_update > 30:
                    print(f'Waiting for Kev; log: {target / "kev_server.log"}', flush=True)
                    last_update = time.monotonic()
                time.sleep(5)
                continue
            if managed:
                card = next(m for m in health['models'] if m['name'] == 'kev-latest')
                if card.get('run') != CHECKPOINTS[checkpoint] or card.get('truncate_states') is not False:
                    raise RuntimeError('Kev checkpoint or context settings differ from the pilot')
                (target/'kev_health.json').write_text(json.dumps(card), encoding='utf-8')
                return process
            return ranker
        raise TimeoutError(f'Kev not ready; inspect {target / "kev_server.log"}')
    except BaseException:
        stop_kev(process)
        raise
