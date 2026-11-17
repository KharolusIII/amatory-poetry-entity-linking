import importlib.util
from pathlib import Path

import pytest

spec=importlib.util.spec_from_file_location('audit_module',Path(__file__).parents[1]/'scripts/auditar.py')
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)


def row(mid='m',nil=False):
    return {'record_id':mid,'accepted_qids':[] if nil else ['Q1'],'exact_qids':[] if nil else ['Q1'],
            'nil_by_user_policy':nil}


def pred(qid='Q2',status='LINKED'):
    return {'qid':qid,'status':status}


def test_exclusive_error_stages_and_nil_distinction():
    r=row();candidate={'qid':'Q1'};wrong={'qid':'Q2'}
    assert a.classify(r,{'candidates':[]},{'ranked':[]},pred())=='ERROR_RECUPERACION'
    assert a.classify(r,{'candidates':[candidate]},{'ranked':[wrong]*5+[candidate]},pred())=='ERROR_TOP5'
    assert a.classify(r,{'candidates':[candidate]},{'ranked':[candidate]},pred())=='ERROR_DECISOR'
    assert a.classify(r,{'candidates':[candidate]},{'ranked':[candidate]},pred('Q1'))=='ACIERTO_QID'
    assert a.classify(row(nil=True),{'candidates':[]},{'ranked':[]},pred(None,'NIL'))=='ACIERTO_NIL'
    assert a.classify(row(nil=True),{'candidates':[]},{'ranked':[]},pred(None,'NO_CANDIDATE'))=='ERROR_NIL_NO_CANDIDATE'
    assert a.classify(row(nil=True),{'candidates':[]},{'ranked':[]},pred())=='ERROR_NIL_LINKED'


def test_fallback_off_does_not_treat_related_only_as_an_error():
    r={**row(),'exact_qids':[]}
    assert a.correct(r,pred('Q1'))
    assert a.correct(r,pred('Q1'),False) is None
    assert a.classify(r,{'candidates':[]},{'ranked':[]},pred(),False)=='NO_EVALUABLE_EXACTO'


def test_retrieval_order_and_labse_shortlist_are_distinct():
    rows=[row('a'),row('b'),row('c',nil=True)]
    items={'a':{'candidates':[{'qid':'Q2'}]*5+[{'qid':'Q1'}],
                'primary':{'ranked':[{'qid':'Q1'}]}},
           'b':{'candidates':[],'primary':{'ranked':[]}},
           'c':{'candidates':[],'primary':{'ranked':[]}}}
    predictions={'a':pred('Q1'),'b':pred(None,'NO_CANDIDATE'),'c':pred(None,'NIL')}
    s=a.stats(rows,items,predictions)
    assert s['snapshot_recall_at_5']==0
    assert s['labse_recall_at_5']==.5
    assert s['snapshot_recall_at_15_denominator']==2
    assert s['accuracy_non_nil_given_top5_n']==1
    assert s['accuracy_non_nil_given_top5']==1
    assert s['correct']==2 and s['scorable']==3


def test_occurrence_matching_does_not_count_hymen_inside_hymenaee():
    assert a.occurrences('o Hymen Hymenaee','Hymen')==[(2,7)]
    assert a.occurrences('Phrygium Venus','Phrygium ')==[(0,9)]


def test_repeated_form_without_saved_offset_is_not_adjudicated():
    text='Hymenaee\nHymenaee\n'
    r={'mention':'Hymenaee'};item={'mention':{'start':None,'end':None,'context':text}}
    loc=a.location(r,item,text)
    assert loc['anchor'] is None and loc['state']=='OCURRENCIA_AMBIGUA'
    assert loc['possible_lines']==[1,2] and loc['context_full']
    assert loc['context_verified']


def test_unique_posthoc_alignment_does_not_claim_saved_window():
    text='Phrygium Venus\niudicem\n'
    loc=a.location({'mention':'Venus'},{'mention':{'start':None,'end':None,'context':text}},text)
    assert loc['state'].startswith('ALINEACION_LITERAL_UNICA_POSTHOC')
    assert loc['anchor']==(9,14)
    assert not loc['stored_span_valid']
