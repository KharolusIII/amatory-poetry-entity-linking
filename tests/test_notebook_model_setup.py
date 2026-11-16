import ast
import json
from pathlib import Path


def test_full_notebook_starts_with_paid_calls_disabled():
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    sources=[''.join(c['source']) for c in notebook['cells'] if c['cell_type']=='code']
    text='\n'.join(sources)
    assert 'AUTHORIZE_PAID_GPT=False' in text and 'GPT_BUDGET_USD=None' in text
    assert 'precalculate_full_gpt' in text
    for source in sources:ast.parse(source)


def test_full_cells_keep_instructions_before_every_code_cell():
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    for index,cell in enumerate(notebook['cells']):
        if cell['cell_type']=='code':assert index and notebook['cells'][index-1]['cell_type']=='markdown'
