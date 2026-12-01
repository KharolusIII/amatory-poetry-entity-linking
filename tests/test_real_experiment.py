import json
from pathlib import Path
from types import SimpleNamespace
import pytest

from catulo_el.contracts import Candidate, DecisionStatus, RankedCandidate
from catulo_el.decisions import DecisionResult
from catulo_el.dummy_data import DEFAULT_DIR, STEM
from catulo_el.gpt_adapter import GPTDecisionRanker, BudgetExceeded
from catulo_el.offline import FIXTURE
from catulo_el.real_run import read_reference, reference_match, run_real_experiment


def test_gpt_budget_cache_and_schema(tmp_path):
    calls = []
    raw = {'status': 'completed', 'output': [{'type': 'message', 'content': [
        {'type': 'output_text', 'text': '{"choice":"Q1"}'}]}],
           'usage': {'input_tokens': 100, 'output_tokens': 20}}
    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(model_dump=lambda **_: raw)
    adapter = GPTDecisionRanker(SimpleNamespace(responses=SimpleNamespace(create=create)), tmp_path/'ledger.json')
    candidates = (Candidate('Q1', ('Luna',), provenance='test'),)
    assert adapter.decide(FIXTURE[0], candidates).qid == 'Q1'
    assert adapter.decide(FIXTURE[0], candidates).qid == 'Q1'
    assert len(calls) == 1
    assert calls[0]['store'] is False and calls[0]['max_output_tokens'] == 1024
    assert 'NO_CANDIDATE' in calls[0]['text']['format']['schema']['properties']['choice']['enum']
    tiny = GPTDecisionRanker(SimpleNamespace(), tmp_path/'tiny.json', max_usd=0.001)
    with pytest.raises(BudgetExceeded):
        tiny.decide(FIXTURE[0], candidates)


def test_timeout_keeps_budget_reservation(tmp_path):
    def fail(**kwargs):
        raise TimeoutError('uncertain response')
    adapter = GPTDecisionRanker(SimpleNamespace(responses=SimpleNamespace(create=fail)), tmp_path/'ledger.json')
    with pytest.raises(TimeoutError):
        adapter.decide(FIXTURE[0], (Candidate('Q1', ('Luna',), provenance='test'),))
    saved = json.loads((tmp_path/'ledger.json').read_text())
    assert saved[0]['usd'] > 0 and saved[0]['status'] == 'reserved'


def test_reference_match_does_not_guess_duplicate_surfaces():
    row = {'poem_id': 'p', 'mention': 'Venus', 'span': {'start_token_original': 99, 'end_token_original': 99}}
    ref = [{'poem_id': 'p', 'mention': 'Venus', 'start_token': '1', 'end_token': '1'}]
    assert reference_match(row, ref) == (0, ref[0])
    assert reference_match(row, ref*2) is None


@pytest.mark.skipif(not (DEFAULT_DIR / (STEM + ".jsonl")).is_file(), reason="Private exploratory dataset")
def test_full_real_orchestration_with_injected_models(tmp_path, monkeypatch):
    import catulo_el.real_run as module
    class NLP:
        def __call__(self, text):
            class Doc(list):
                ents = ()
            return Doc([SimpleNamespace(lemma_=text)])
    class Primary:
        name = 'test_primary'
        def rank(self, mention, candidates):
            return tuple(RankedCandidate(c, .8-i*.1, i+1) for i,c in enumerate(candidates))
    class Secondary:
        model = 'test_gpt'
        def health(self):
            return {'mock': True}
        def decide(self, mention, candidates):
            return DecisionResult(mention.id, DecisionStatus.LINKED, candidates[0].qid, 'mock', 'test')
    class Generator:
        def retrieve(self, mention):
            return (Candidate('Q1', ('test',), provenance='mock'),)
    class Enrich:
        def __init__(self, generator): pass
        def enrich(self, candidates): return candidates
    monkeypatch.setattr(module, 'LegacyNotebookRanker', lambda path, primary: Primary())
    monkeypatch.setattr(module, 'WikidataEnrichment', Enrich)
    report = run_real_experiment(tmp_path/'run', DEFAULT_DIR, Path('input/Catulo'),
                                 'ground_truth_with_spans.csv', 'latin.ipynb', Generator(), Primary(),
                                 Secondary(), NLP(), historical_gold_confirmed=True, gpt=Secondary())
    assert report['complete'] and not report['failures']
    assert report['matched_reference'] == 75 and report['matched_nonempty_qids'] == 60
    assert len((tmp_path/'run/decisions.jsonl').read_text().splitlines()) == 96*8
    assert len(report['historical_quality']) == 16
    for key, metrics in report['historical_quality'].items():
        if 'gpt' in key or 'kev' in key:
            assert metrics['overall']['mrr'] is None
