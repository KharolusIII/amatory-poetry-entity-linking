import json
import pytest
from catulo_el.dummy_data import DEFAULT_DIR, STEM
from catulo_el.dummy_run import run_dummy


@pytest.mark.skipif(not (DEFAULT_DIR / (STEM + ".jsonl")).is_file(), reason="Private exploratory dataset")
def test_all_dummy_rows_are_exported_with_strata_and_without_gold_leakage(tmp_path):
    target = tmp_path / 'run'
    summary, rows, records = run_dummy(target)
    assert len(rows) == len(records) == summary['records'] == 96
    assert len({r['record_id'] for r in rows}) == 96
    assert summary['subsets'] == {'desafio_dirigido': 24, 'estratificada_base': 72}
    assert not summary['quality_metrics_computed'] and not summary['real_models_executed']
    assert not summary['provisional_qids_used_for_retrieval']
    assert all(r['model_executed'] == 'lexical_fake' for r in rows)
    assert len((target / 'records.jsonl').read_text(encoding='utf-8').splitlines()) == 96
    assert json.loads((target / 'manifest.json').read_text(encoding='utf-8'))['input_sha256']
    with pytest.raises(FileExistsError):
        run_dummy(target)
