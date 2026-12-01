import ast
import json
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    not Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').is_file(), reason="Historical private notebook"
)


def test_full_notebook_uses_authorized_luna_only_and_resume_profile():
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    sources=[''.join(c['source']) for c in notebook['cells'] if c['cell_type']=='code']
    text='\n'.join(sources)
    controls={}
    exec(sources[0],controls)
    assert controls['GPT_MODELS']==('gpt-6-luna',)
    assert controls['AUTHORIZE_PAID_GPT'] is True and controls['GPT_BUDGET_USD']==10
    assert 'kev-27b' not in controls['KEV_MODELS']
    assert controls['PREPARE_AND_PRECALCULATE'] is False
    assert 'require_campaign_gpu' in text and 'require_80gb_gpu' not in text
    assert 'precalculate_full_gpt' in text
    for source in sources:ast.parse(source)


def test_paid_cell_rejects_sol_before_installation_or_secret_access():
    import pytest
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    source=''.join(next(c['source'] for c in notebook['cells']
                        if c['cell_type']=='code' and 'if AUTHORIZE_PAID_GPT:' in ''.join(c['source'])))
    with pytest.raises(ValueError,match='Solo Luna'):
        exec(source,{'PROJECT_READY':True,'AUTHORIZE_PAID_GPT':True,'GPT_MODELS':('gpt-6.1-sol',)})
    with pytest.raises(PermissionError,match=r'US\$10'):
        exec(source,{'PROJECT_READY':True,'AUTHORIZE_PAID_GPT':True,'GPT_MODELS':('gpt-6-luna',),
                     'plan':{},'GPT_BUDGET_USD':11})


def test_full_cells_keep_instructions_before_every_code_cell():
    notebook=json.loads(Path('notebooks/Catulo_SADIO_v2_Colab.ipynb').read_text(encoding='utf-8'))
    for index,cell in enumerate(notebook['cells']):
        if cell['cell_type']=='code':assert index and notebook['cells'][index-1]['cell_type']=='markdown'
