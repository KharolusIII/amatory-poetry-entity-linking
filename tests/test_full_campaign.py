import json
from pathlib import Path
from types import SimpleNamespace
import pytest

from catulo_el.contracts import Candidate
from catulo_el.decisions import choice_question,parse_choice
from catulo_el.full_data import load_full,POLICY
from catulo_el.full_eval import evaluate_full,poem_bootstrap,paired_against_baseline
from catulo_el.full_experiment import run_full_gpt
from catulo_el.offline import FIXTURE
from catulo_el.labse import LaBSERanker


@pytest.mark.skipif(not Path("data/full").is_dir(), reason="Private provisional data")
def test_full_reference_has_explicit_policy_and_expected_counts():
    rows,manifest=load_full('data/full')
    assert len(rows)==690 and len({r['record_id'] for r in rows})==690
    assert sum(r['nil_by_user_policy'] for r in rows)==111
    assert sum(r['had_multiple_original_qids'] for r in rows)==35
    assert all(r['reference_status']==POLICY and not r['human_validation_claimed'] for r in rows)
    assert manifest['source_sha256']=='762f6d81c83f1a863b376239997ac2c5a6a8f56199f073e4ae13b2cf51926e6e'
    assert all(not r['accepted_qids'] for r in rows if r['nil_by_user_policy'])


def test_nil_choice_is_explicit_and_distinct_from_missing_candidate():
    mention=FIXTURE[0]
    _,questions=choice_question(mention,(),include_nil=True)
    assert set(questions['entity_link']['criteria'])=={'NIL','NO_CANDIDATE'}
    response={'answers':{'entity_link':{'choice':'NIL'}}}
    result=parse_choice(mention,(),'mock','mock',response,include_nil=True)
    assert result.status.value=='NIL' and result.qid is None
    with pytest.raises(ValueError):parse_choice(mention,(),'mock','mock',response)


def test_full_metrics_fallback_and_nil_not_conflated():
    row={'record_id':'m','poem_id':'p','reference_status':POLICY,'exact_qids':[],
         'accepted_qids':['Q1'],'related_geographic_qids':['Q1'],'nil_by_user_policy':False,
         'had_multiple_original_qids':False}
    snapshots={'m':(Candidate('Q1',('place',),provenance='test'),)}
    outputs={'m':{'qid':'Q1','status':'LINKED','ranked':None}}
    assert evaluate_full([row],snapshots,outputs,False)['target_scorable']==0
    assert evaluate_full([row],snapshots,outputs,True)['accuracy']==1
    nil={**row,'accepted_qids':[],'nil_by_user_policy':True}
    output={'m':{'qid':None,'status':'NO_CANDIDATE','ranked':None}}
    assert evaluate_full([nil],snapshots,output,True)['correct']==0
    output['m']['status']='NIL'
    assert evaluate_full([nil],snapshots,output,True)['accuracy']==1


def test_full_paid_calls_stay_disabled_without_budget(tmp_path):
    with pytest.raises(PermissionError):run_full_gpt(tmp_path,tmp_path,object())


def test_ablation_disables_encoder_without_changing_default_weights():
    class NoEncode:
        def encode(self,*a,**kw):raise AssertionError('Embedding ablated')
    ranker=LaBSERanker(NoEncode(),similarity=lambda a,b:float(a==b),signals={'embedding':False})
    mention=FIXTURE[0];candidate=Candidate('Q1',('Luna',),provenance='test')
    ranked=ranker.rank(mention,(candidate,))
    assert ranked[0].score==pytest.approx(.25*.3+.15)


def test_full_staged_matrix_with_mock_models(tmp_path,monkeypatch):
    import catulo_el.full_experiment as module
    from catulo_el.contracts import Mention,RankedCandidate
    from catulo_el.decisions import DecisionResult
    from catulo_el.contracts import DecisionStatus
    from dataclasses import asdict
    rows=[];items=[]
    for i in range(2):
        mid=f'synthetic-{i}'
        rows.append({'record_id':mid,'poem_id':'synthetic_poem','reference_status':POLICY,
                     'accepted_qids':['Q1'] if i==0 else [],'exact_qids':['Q1'] if i==0 else [],
                     'nil_by_user_policy':i==1,'had_multiple_original_qids':False,
                     'is_gentilicio':False,'is_geographic_adjective':False})
        mention=Mention(mid,'synthetic_poem','synthetic','PERSON','test',context='synthetic text')
        items.append({'mention':asdict(mention),'candidates':[asdict(Candidate('Q1',('synthetic',),provenance='test'))] if i==0 else []})
    monkeypatch.setattr(module,'_items',lambda *args:(rows,items))
    class FakePrimary:
        def __init__(self,*args,**kwargs):self._vectors={}
        def _model(self):return self
        def rank(self,mention,candidates):return tuple(RankedCandidate(c,.8,i+1) for i,c in enumerate(candidates))
    monkeypatch.setattr(module,'LaBSERanker',FakePrimary)
    monkeypatch.setattr(module,'LegacyNotebookRanker',FakePrimary)
    module.run_full_primary(tmp_path,tmp_path)
    class Decider:
        def decide(self,mention,candidates):
            return DecisionResult(mention.id,DecisionStatus.LINKED if candidates else DecisionStatus.NIL,
                                  candidates[0].qid if candidates else None,'mock','mock')
    module.run_full_decider(tmp_path,tmp_path,'mock',Decider())
    estimate=module.precalculate_full_gpt(tmp_path,tmp_path)
    assert estimate['paid_execution_authorized'] is False and estimate['budget_usd'] is None
    report=module.summarize_full(tmp_path,tmp_path)
    assert len(report['metrics'])==30  # 10 variants x 3 orders
    assert report['metrics']['mock_direct/original']['all/fallback_True/exclude_multi_False']['accuracy']==1
    selected={'primary':['labse'],'kev':[],'laya':[],'gpt':['mock'],
              'orders':['original','reverse','shuffle'],'decision_modes':['direct','rerank','cascade']}
    report=module.summarize_full(tmp_path,tmp_path,plan=selected)
    assert report['completion']['fully_complete']
    assert report['completion']['planned_variant_orders']==12
    (tmp_path/'outputs/mock_direct/shuffle/synthetic-0.json').unlink()
    report=module.summarize_full(tmp_path,tmp_path,plan=selected)
    assert not report['completion']['fully_complete']
    assert report['completion']['incomplete_variant_orders']==['mock_direct/shuffle']


def test_gpu_guard_depends_on_selected_models(monkeypatch):
    import sys
    import catulo_el.full_hardware as module
    gpu=SimpleNamespace(name='A100 40GB',total_memory=40*1024**3)
    torch=SimpleNamespace(cuda=SimpleNamespace(is_available=lambda:True,
                          get_device_properties=lambda _:gpu))
    monkeypatch.setitem(sys.modules,'torch',torch)
    monkeypatch.setattr(module.Path,'is_dir',lambda _:True)
    assert module.require_campaign_gpu(checkpoints=('kev-9b',),models=('laya_vega4b',))['total_gib']==40
    with pytest.raises(RuntimeError,match='80 GB'):module.require_80gb_gpu()
    with pytest.raises(ValueError,match='Unknown'):module.require_campaign_gpu(checkpoints=('typo',))


def test_completed_open_model_does_not_restart_server(tmp_path,monkeypatch):
    import sys
    import catulo_el.full_hardware as module
    import catulo_el.full_experiment as experiment
    import catulo_el.colab_runtime as runtime
    monkeypatch.setattr(experiment,'_items',lambda *a:([],[{'mention':{'id':'m'}}]))
    for order in ('original','reverse','shuffle'):
        for mode in ('direct','rerank','cascade'):
            p=tmp_path/'outputs'/f'kev-4b_{mode}'/order/'m.json'
            p.parent.mkdir(parents=True,exist_ok=True);p.write_text('{}')
    assert module._model_complete(tmp_path,tmp_path,'kev-4b')
    monkeypatch.setattr(module,'require_campaign_gpu',lambda **kw:None)
    monkeypatch.setitem(sys.modules,'torch',SimpleNamespace(cuda=SimpleNamespace(empty_cache=lambda:None)))
    def no_start(*a,**kw):raise AssertionError('Complete model must not start server')
    monkeypatch.setattr(runtime,'start_kev',no_start)
    module.run_full_kev(tmp_path,tmp_path,checkpoints=('kev-4b',))
