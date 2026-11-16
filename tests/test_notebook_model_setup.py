import ast
import json
from pathlib import Path


def test_replay_notebook_does_not_restart_open_models():
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    sources=[''.join(c['source']) for c in notebook['cells'] if c['cell_type']=='code']
    text='\n'.join(sources)
    assert 'replay_gpt' in text and 'estimate_replay' in text
    assert 'start_kev(' not in text and 'LaBSERanker(' not in text
    assert 'EXECUTE_LUNA = False' in text
    for source in sources: ast.parse(source)


def test_replay_cells_keep_instructions_before_every_code_cell():
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    for index,cell in enumerate(notebook['cells']):
        if cell['cell_type']=='code':
            assert index and notebook['cells'][index-1]['cell_type']=='markdown'
