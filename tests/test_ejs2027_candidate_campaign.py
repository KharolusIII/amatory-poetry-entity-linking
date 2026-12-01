import pytest

from catulo_el.contracts import Candidate, Mention
from catulo_el.ejs2027.budget import PaidDecider, request
from catulo_el.ejs2027.candidate_campaign import nil_diagnostics, review_queue
from catulo_el.ejs2027.hybrid import execute
from catulo_el.ejs2027.references import ReferenceRow
from catulo_el.kev_adapter import CANDIDATE_ONLY, P1, KevDecisionRanker


def test_candidates_only_contract_matches_across_providers_and_skips_empty_lists(tmp_path):
    mention = Mention('x', 'poem', 'Iuno', 'PERSON', 'LatinCy', 0, 4, context='<mention>Iuno</mention>')
    candidates = (Candidate('Q1', ('Iuno',)),)
    settings = {'choice_prompt': CANDIDATE_ONLY, 'max_output_tokens': 128, 'PAID_EXECUTION_AUTHORIZED': True,
                'BUDGET_USD': 1, 'usd_per_million_input': .125, 'usd_per_million_output': .5}
    kev = KevDecisionRanker('kev-9b', prompt=CANDIDATE_ONLY)
    luna = PaidDecider(None, tmp_path / 'ledger.sqlite', 'gpt-6-luna', settings)
    assert kev.choice_payload(mention, candidates) == luna.choice_payload(mention, candidates)
    body = request(mention, candidates, luna.model, settings)
    options = body['text']['format']['schema']['properties']['choice']['enum']
    assert options == ['Q1', 'NO_CANDIDATE']
    assert request(mention, candidates, luna.model, {**settings, 'choice_prompt': P1})['text']['format']['schema'][
        'properties']['choice']['enum'] == [*options, 'NIL']
    with pytest.raises(ValueError, match='outside frozen candidates'):
        luna._parse(mention, candidates, {'status': 'completed', 'output': [
            {'type': 'message', 'content': [{'type': 'output_text', 'text': '{"choice": "NIL"}'}]}]}, 'key', 0, False)
    for decider in (kev, luna):
        outcome = execute(mention, (), (), decider, mode='direct')
        assert outcome['status'] == 'NO_CANDIDATE' and outcome['payload_group'] is None


def test_evaluate_abstention_and_wrong_link_on_nil_independently():
    def reference(mid, status, targets=()):
        mention = Mention(mid, 'p', mid, 'PERSON', 'test')
        return ReferenceRow(mention, status, 'HUMAN', accepted=targets, reviewed=True)

    rows = [reference('a', 'NIL'), reference('b', 'NIL'), reference('c', 'LINKED', ('Q1',))]
    outcomes = {'a': {'status': 'LINKED', 'qid': 'Q1'}, 'b': {'status': 'NO_CANDIDATE', 'qid': None},
                'c': {'status': 'NO_CANDIDATE', 'qid': None}}
    outcomes = {mid: {**value, **{k: ['Q1'] for k in ('retrieved', 'ranked', 'offered')}}
                for mid, value in outcomes.items()}
    policy = {'require_human': True, 'fields': ['accepted']}
    result, = nil_diagnostics(rows, {'R1_Luna_directo15': outcomes}, policy)
    assert result['wrong_link_on_nil'] == result['no_candidate_on_nil'] == result['no_candidate_on_linkable'] == 1
    assert result['nil_correct'] == 0
    queue = review_queue(tuple(row.mention for row in rows), {'R1_Luna_directo15': outcomes})
    assert [mention.id for mention, _ in queue] == ['b', 'c']
