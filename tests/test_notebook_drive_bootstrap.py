"""Execute the actual notebook Drive bootstrap with simulated Colab sessions."""
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest


pytestmark = pytest.mark.skipif(
    not Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').is_file(), reason="Historical private notebook"
)


def bootstrap():
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    source=''.join(next(c['source'] for c in notebook['cells']
                        if c['cell_type']=='code' and 'def connect_drive_project' in ''.join(c['source'])))
    # Bootstrap is deliberately self contained: it must work before Drive imports.
    return source.split('# Load the package only after Drive is accessible.')[0]


def environment(monkeypatch,tmp_path,mounted=False,failures=0):
    state={'mounted':mounted,'calls':[]}
    project=tmp_path/'project'
    def mount(path,force_remount=False):
        state['calls'].append(force_remount)
        if len(state['calls'])<=failures:raise RuntimeError('credential propagation was unsuccessful')
        state['mounted']=True
    colab=ModuleType('google.colab');colab.drive=SimpleNamespace(mount=mount)
    monkeypatch.setitem(sys.modules,'google.colab',colab)
    monkeypatch.setattr('os.path.ismount',lambda path:state['mounted'])
    monkeypatch.setattr('time.sleep',lambda seconds:None)
    return project,state


def test_existing_mount_reused_without_authorization(monkeypatch,tmp_path):
    project,state=environment(monkeypatch,tmp_path,mounted=True)
    project.mkdir()
    ns={};exec(bootstrap(),ns)
    assert ns['connect_drive_project'](project)==project.resolve()
    assert state['calls']==[]


def test_transient_auth_failure_retries_then_recovers(monkeypatch,tmp_path):
    project,state=environment(monkeypatch,tmp_path,failures=1)
    project.mkdir()
    ns={};exec(bootstrap(),ns)
    assert ns['connect_drive_project'](project)==project.resolve()
    assert state['calls']==[False,True]


def test_auth_failure_is_bounded_and_blocks_subsequent_execution(monkeypatch,tmp_path):
    project,state=environment(monkeypatch,tmp_path,failures=99)
    ns={'PROJECT_READY':True};exec(bootstrap(),ns)
    with pytest.raises(RuntimeError,match='autorizar Drive'):
        ns['connect_drive_project'](project)
    assert len(state['calls'])==3
    assert ns['PROJECT_READY'] is False


def test_wrong_folder_does_not_trigger_reauthorization(monkeypatch,tmp_path):
    project,state=environment(monkeypatch,tmp_path,mounted=True)
    ns={};exec(bootstrap(),ns)
    with pytest.raises(FileNotFoundError,match='cuenta'):
        ns['connect_drive_project'](project)
    assert state['calls']==[]


def test_downstream_cells_block_before_imports_or_paid_calls():
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    guarded=[c for c in notebook['cells'] if c['cell_type']=='code'
             and 'globals().get(\'PROJECT_READY\'' in ''.join(c['source'])]
    assert len(guarded)==6
    for cell in guarded:
        with pytest.raises(RuntimeError,match='Drive, paquete y datos'):
            exec(''.join(cell['source']),{'PROJECT_READY':False})
