import json
from pathlib import Path
import subprocess
import sys

from catulo_el.ejs2027.master_comparison import BASELINES, compare_el
from catulo_el.ejs2027.release import historical, main, public_data


ROOT = Path(__file__).resolve().parents[1]


def test_public_reference_and_historical_comparison():
    rows, poems, meta = public_data(ROOT)
    assert (len(rows), meta["linked"], len(poems)) == (734, 648, 108)
    assert sum(row.status == "NIL" for row in rows) == 86
    assert sum(row.mention.poem_id == "Catulo_Carmen_061" for row in rows) == 85
    assert not any(row.proposed or row.relations for row in rows)
    old, _, _, shared, maps, _, outputs = historical(ROOT, poems, rows)
    assert len(old) == 723
    cohort = [r for r in compare_el(maps, shared, outputs)[0] if r["n"] == 304]
    assert {row["sistema"]: row["aciertos"] for row in cohort} == dict(zip(BASELINES, (128, 164)))


def test_public_notebook_calls_same_cli_without_network(monkeypatch, tmp_path, capsys):
    path = ROOT / 'notebooks/Catulo_EJS_Colab_Campana_Maestra.ipynb'
    cells = [cell for cell in json.loads(path.read_bytes())['cells'] if cell['cell_type'] == 'code']
    assert all(not cell['outputs'] and cell['execution_count'] is None for cell in cells)
    sources = [''.join(cell['source']) for cell in cells]
    for source in sources:
        compile(source, '<colab>', 'exec')
    scope = {'os': __import__('os'), 'sys': sys, 'subprocess': subprocess}
    exec(sources[0], scope)
    scope.update(REPO=ROOT, SALIDA=tmp_path)

    def execute(argv, *, cwd, env, check):
        assert argv[:3] == [sys.executable, '-m', 'catulo_el.ejs2027.release']
        assert argv[3] == 'validate'
        main([*argv[3:], '--repo', str(cwd)])

    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setattr(subprocess, 'run', execute)
    exec(sources[-1], scope)
    assert '734 spans' in capsys.readouterr().out
