import json
from types import SimpleNamespace
import pytest
from catulo_el.gpt_adapter import GPTDecisionRanker, QuotaUnavailable, reconcile_rejected_quota
from catulo_el.contracts import Candidate
from catulo_el.offline import FIXTURE


def test_luna_rejection_releases_reservation_and_stops_paid_calls(tmp_path):
    calls=[]
    class NoCredit(Exception):
        code='credit_balance_exhausted'
    def fail(**kw):
        calls.append(kw)
        raise NoCredit()
    gpt=GPTDecisionRanker(SimpleNamespace(responses=SimpleNamespace(create=fail)),tmp_path/'ledger.json',model='gpt-6-luna')
    for i in range(2):
        with pytest.raises(QuotaUnavailable):
            gpt.decide(FIXTURE[0],(Candidate('Q1',('Luna',),provenance='test'),))
    assert len(calls)==1 and gpt.health()['charged_or_reserved_usd']==0


def test_reconciliation_requires_matching_evidence_and_preserves_unknown(tmp_path):
    ledger=tmp_path/'ledger.json'; report=tmp_path/'report.json'
    ledger.write_text(json.dumps([{'mention_id':'m1','status':'reserved','usd':.1},
                                  {'mention_id':'m2','status':'reserved','usd':.2}]))
    report.write_text(json.dumps({'failures':[{'mention_id':'m1','stage':'gpt','error':'credit_balance_exhausted'}]}))
    result=reconcile_rejected_quota(ledger,report)
    assert result=={'released_reservations_usd':.1,'remaining_usd':.2}
    assert ledger.with_suffix('.before_quota_reconcile.json').exists()
