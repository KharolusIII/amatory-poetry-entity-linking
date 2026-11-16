import json
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest


def notebook_code_after(title):
    notebook = json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    for i, cell in enumerate(notebook['cells']):
        if cell['cell_type'] == 'markdown' and title in ''.join(cell['source']):
            return ''.join(notebook['cells'][i+1]['source'])
    raise AssertionError(f'Missing notebook section: {title}')


def test_model_cell_creates_all_three_runtime_components_without_real_inference(monkeypatch, tmp_path):
    class Primary:
        def __init__(self, **kwargs):
            assert kwargs['allow_model_load'] is True
            self.loaded = False
        def _model(self):
            self.loaded = True
    nlp, kev = object(), SimpleNamespace(health=lambda: {'mock': True})
    monkeypatch.setitem(sys.modules, 'torch', SimpleNamespace(cuda=SimpleNamespace(
        is_available=lambda: True, get_device_name=lambda index: 'mock GPU')))
    monkeypatch.setitem(sys.modules, 'spacy', SimpleNamespace(load=lambda name: nlp))
    monkeypatch.setitem(sys.modules, 'catulo_el.labse', SimpleNamespace(LaBSERanker=Primary))
    monkeypatch.setitem(sys.modules, 'catulo_el.colab_runtime', SimpleNamespace(start_kev=lambda *args: kev))
    namespace = {'RUN_REAL': True, 'RUN_GPT': True, 'gpt': object(),
                 'repo': tmp_path, 'LABSE_DEVICE': 'cpu', 'KEV_CHECKPOINT': 'kev-0.8b'}
    exec(notebook_code_after('## 5. GPU y modelos abiertos'), namespace)
    assert namespace['nlp'] is nlp and namespace['kev'] is kev
    assert namespace['primary'].loaded


def test_run_cell_fails_before_network_when_models_are_missing():
    namespace = {'RUN_REAL': True, 'RUN_GPT': True}
    with pytest.raises(RuntimeError, match='primary.*kev.*nlp'):
        exec(notebook_code_after('## 6. Recuperacion real'), namespace)
