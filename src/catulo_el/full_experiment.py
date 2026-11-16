"""Staged, resumable full audit experiment. No commercial calls in this module."""
from dataclasses import asdict,replace
from hashlib import sha256
import gc
import json
from pathlib import Path
import random
from time import perf_counter

from .contracts import Candidate,Mention
from .decisions import choice_question
from .full_data import load_full
from .full_eval import full_metric_matrix,poem_bootstrap,paired_against_baseline
from .gpt_adapter import MODEL_RATES
from .gpt_replay import _candidate
from .jaiio_v1 import WikidataCandidateGenerator,WikidataEnrichment
from .labse import LaBSERanker,ThresholdPolicy
from .real_run import LegacyNotebookRanker,read_reference,reference_match


def _save(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(path)


def prepare_full(repo,run_dir,nlp):
    repo,run=Path(repo),Path(run_dir);run.mkdir(parents=True,exist_ok=True)
    rows,manifest=load_full(repo/'data/full')
    reference=read_reference(repo/'data/reference/ground_truth_with_spans.csv')
    generator=WikidataCandidateGenerator('CatuloEL/2.0 (https://github.com/KharolusIII/amatory-poetry-entity-linking)',
                                        allow_network=True,cache_dir=repo/'cache/wikidata',timeout=30,retries=2)
    items=[]
    for index,row in enumerate(rows,1):
        path=run/'prepared'/f"{row['record_id']}.json"
        if path.exists():
            items.append(json.loads(path.read_text(encoding='utf-8')));continue
        print(f"prepare [{index}/690] {row['mention']}",flush=True)
        text=(repo/'data/poems/Catulo'/f"{row['poem_id']}.txt").read_text(encoding='utf-8')
        query={'poem_id':row['poem_id'],'mention':row['mention'],
               'span':{'start_token_original':row['start_token_original'],'end_token_original':row['end_token_original']}}
        matched=reference_match(query,reference);start=end=None
        if matched and matched[1]['char_start'] and matched[1]['char_end']:
            a,b=int(matched[1]['char_start']),int(matched[1]['char_end'])
            if text[a:b]==row['mention']:start,end=a,b
        context=text[max(0,start-150):min(len(text),end+150)] if start is not None else text
        lemma=' '.join(t.lemma_ for t in nlp(row['mention'])).strip() or row['mention']
        mention=Mention(row['record_id'],row['poem_id'],row['mention'],row['entity_type'],
                        'full_user_accepted_audit',start,end,context,lemma)
        candidates=tuple(WikidataEnrichment(generator).enrich(generator.retrieve(mention)))
        item={'mention':asdict(mention),'candidates':[asdict(c) for c in candidates],
              'reference_sha256':manifest['derived_sha256']}
        _save(path,item);items.append(item)
    _save(run/'prepared.json',items)
    _save(run/'input_manifest.json',manifest)
    from importlib.metadata import version,PackageNotFoundError
    versions={}
    for package in ('spacy','la-core-web-lg','torch','sentence-transformers','rapidfuzz','laya','openai'):
        try:versions[package]=version(package)
        except PackageNotFoundError:versions[package]=None
    _save(run/'runtime_preparation.json',versions)
    return {'prepared':len(items),'run_dir':str(run)}


def _items(repo,run_dir):
    rows,manifest=load_full(Path(repo)/'data/full')
    items=json.loads((Path(run_dir)/'prepared.json').read_text(encoding='utf-8'))
    if len(items)!=690 or len({r['mention']['id'] for r in items})!=690:
        raise ValueError('Expected 690 prepared unique mentions')
    if any(i['reference_sha256']!=manifest['derived_sha256'] for i in items):
        raise ValueError('Reference changed; use a new campaign')
    return rows,items


def ordered_candidates(candidates,order):
    result=list(candidates)
    if order=='reverse':result.reverse()
    elif order=='shuffle':random.Random(20261116).shuffle(result)
    elif order!='original':raise ValueError('Unknown order')
    return tuple(result)


def run_full_primary(repo,run_dir,orders=('original','reverse','shuffle'),device='cpu'):
    repo,run=Path(repo),Path(run_dir);rows,items=_items(repo,run)
    primary=LaBSERanker(device=device,allow_model_load=True,max_ranked=15)
    legacy=LegacyNotebookRanker(repo/'data/reference/latin_reference.json',primary)
    variants={'jaiio_legacy':legacy,'labse':primary}
    for signal in ('embedding','type','string','latin','history'):
        ablation=LaBSERanker(encoder=primary._model(),signals={signal:False},max_ranked=15)
        ablation._vectors=primary._vectors
        variants['labse_without_'+signal]=ablation
    for variant,ranker in variants.items():
        for order in orders:
            for index,item in enumerate(items,1):
                mention=Mention(**item['mention']);path=run/'outputs'/variant/order/f'{mention.id}.json'
                if path.exists():continue
                candidates=ordered_candidates(tuple(_candidate(c) for c in item['candidates']),order)
                t=perf_counter();ranked=tuple(ranker.rank(mention,candidates))
                if variant!='jaiio_legacy':ranked=ranked[:10]
                decision=ThresholdPolicy(.3).decide(mention,ranked)
                _save(path,{'mention_id':mention.id,'poem_id':mention.poem_id,'qid':decision.qid,
                            'status':decision.status.value,'latency_ms':(perf_counter()-t)*1000,
                            'ranked':[{'qid':r.candidate.qid,'score':r.score} for r in ranked],
                            'model':'LaBSE','variant':variant,'order':order})
            print('Completed',variant,order,flush=True)


def run_full_decider(repo,run_dir,name,decider,orders=('original','reverse','shuffle')):
    rows,items=_items(repo,run_dir);run=Path(run_dir)
    for order in orders:
        for index,item in enumerate(items,1):
            mention=Mention(**item['mention'])
            primary=json.loads((run/'outputs/labse'/order/f'{mention.id}.json').read_text(encoding='utf-8'))
            candidates=ordered_candidates(tuple(_candidate(c) for c in item['candidates']),order)
            by_qid={c.qid:c for c in candidates}
            shortlist=tuple(by_qid[c['qid']] for c in primary['ranked'][:5])
            margin=(primary['ranked'][0]['score']-primary['ranked'][1]['score']) if len(primary['ranked'])>1 else float('inf')
            uncertain=not primary['ranked'] or primary['ranked'][0]['score']<.3 or margin<.05
            for mode in ('direct','rerank','cascade'):
                path=run/'outputs'/f'{name}_{mode}'/order/f'{mention.id}.json'
                if path.exists():continue
                t=perf_counter()
                try:
                    if mode=='cascade' and not uncertain:
                        output={**primary,'ranked':None,'route':'primary_only'}
                    else:
                        decision=decider.decide(mention,candidates if mode=='direct' else shortlist)
                        if decision.qid is not None and decision.qid not in {c.qid for c in (candidates if mode=='direct' else shortlist)}:
                            raise ValueError('Model chose outside shortlist')
                        output={'mention_id':mention.id,'poem_id':mention.poem_id,'qid':decision.qid,
                                'status':decision.status.value,'ranked':None,'raw_response':decision.raw_response,
                                'metadata':decision.metadata,'route':'second_model','model':decision.model}
                    output.update(latency_ms=(perf_counter()-t)*1000,variant=f'{name}_{mode}',order=order)
                    _save(path,output)
                except Exception as exc:
                    _save(run/'errors'/f'{name}_{mode}'/order/f'{mention.id}.json',{'error':str(exc)})
                    raise  # Stop, checkpoint and resume; never silently omit a failed heavy model.
            if index%10==0:print(name,order,index,'/690',flush=True)


def precalculate_full_gpt(repo,run_dir,models=('gpt-6.1-sol','gpt-6-luna'),orders=('original','reverse','shuffle')):
    _,items=_items(repo,run_dir);run=Path(run_dir)
    unique={};cascade_calls=0
    for order in orders:
        for item in items:
            mention=Mention(**item['mention'])
            candidates=ordered_candidates(tuple(_candidate(c) for c in item['candidates']),order)
            by_qid={c.qid:c for c in candidates}
            ranked=json.loads((run/'outputs/labse'/order/f'{mention.id}.json').read_text(encoding='utf-8'))['ranked']
            shortlist=tuple(by_qid[r['qid']] for r in ranked[:5])
            margin=ranked[0]['score']-ranked[1]['score'] if len(ranked)>1 else float('inf')
            cascade_calls+=not ranked or ranked[0]['score']<.3 or margin<.05
            for pool in (candidates,shortlist):
                state,questions=choice_question(mention,pool,include_nil=True)
                payload=json.dumps({'state':state,'questions':questions},ensure_ascii=False)
                unique[payload]=len(payload.encode('utf-8'))+8192
    results={}
    for model in models:
        i,o=MODEL_RATES[model]
        results[model]={'unique_requests_upper_bound':len(unique),'input_token_upper_bound':sum(unique.values()),
                        'output_token_upper_bound':1024*len(unique),
                        'conservative_usd_upper_bound':(sum(unique.values())*i+1024*len(unique)*o)/1e6}
    data={'models':results,'orders':list(orders),'planned_cascade_delegations':cascade_calls,
          'exact_tokenization':False,'paid_execution_authorized':False,'budget_usd':None}
    _save(run/'gpt_precalculation.json',data);return data


def summarize_full(repo,run_dir,plan=None):
    rows,items=_items(repo,run_dir);run=Path(run_dir)
    snapshots={r['mention']['id']:tuple(_candidate(c) for c in r['candidates']) for r in items}
    metrics={};sensitivity={};original_outputs={};intervals={}
    for variant in sorted((run/'outputs').iterdir()):
        if not variant.is_dir():continue
        decisions={}
        for order in sorted(variant.iterdir()):
            if not order.is_dir():continue
            outputs={r['mention_id']:r for p in order.glob('*.json') for r in [json.loads(p.read_text(encoding='utf-8'))]}
            ordered={mid:ordered_candidates(candidates,order.name) for mid,candidates in snapshots.items()}
            metrics[f'{variant.name}/{order.name}']=full_metric_matrix(rows,ordered,outputs)
            decisions[order.name]=outputs
        original=decisions.get('original',{})
        original_outputs[variant.name]=original
        intervals[variant.name]=poem_bootstrap(rows,original)
        sensitivity[variant.name]={order:sum((r['qid'],r['status'])!=(original[mid]['qid'],original[mid]['status'])
                                             for mid,r in result.items() if mid in original)
                                   for order,result in decisions.items() if order!='original'}
    report={'reference':'USER_ACCEPTED_AI_AUDIT_V1','human_validation_claimed':False,
            'metrics':metrics,'order_changed_decisions':sensitivity,'poem_bootstrap':intervals,
            'paired_vs_labse':{name:paired_against_baseline(rows,original_outputs.get('labse',{}),outputs)
                               for name,outputs in original_outputs.items() if name!='labse'}}
    expected=7+4*3+4*3+2*3
    report['completion']={'planned_variants':expected,'observed_variants':len(original_outputs),
                          'observed_variant_orders':len(metrics),
                          'planned_variant_orders':expected*3,
                          'fully_complete':len(metrics)==expected*3 and
                              all(value['all/fallback_True/exclude_multi_False']['completed']==690 for value in metrics.values())}
    if plan is not None:
        variants=list(plan['primary'])+[
            f'{model}_{mode}' for family in ('kev','laya','gpt')
            for model in plan[family] for mode in plan['decision_modes']]
        expected_keys=[f'{variant}/{order}' for variant in variants for order in plan['orders']]
        incomplete=[key for key in expected_keys if key not in metrics or
                    metrics[key]['all/fallback_True/exclude_multi_False']['completed']!=len(rows)]
        report['completion']={'planned_variants':len(variants),
                              'observed_variants':len(original_outputs),
                              'observed_variant_orders':len(metrics),
                              'planned_variant_orders':len(expected_keys),
                              'incomplete_variant_orders':incomplete,
                              'fully_complete':not incomplete}
    _save(run/'evaluation.json',report)
    return report


def evaluate_full_ner(repo,run_dir,nlp):
    from collections import Counter
    repo,run=Path(repo),Path(run_dir);rows,items=_items(repo,run)
    gold=Counter();predicted=Counter();unverified=[]
    for item in items:
        m=item['mention']
        if m['start'] is None or m['entity_type']=='UNKNOWN':unverified.append(m['id'])
        else:gold[(m['poem_id'],m['start'],m['end'],m['entity_type'])]+=1
    for poem in sorted({r['poem_id'] for r in rows}):
        text=(repo/'data/poems/Catulo'/f'{poem}.txt').read_text(encoding='utf-8')
        predicted.update((poem,e.start_char,e.end_char,e.label_) for e in nlp(text).ents)
    tp=sum((gold&predicted).values());ng=sum(gold.values());np=sum(predicted.values())
    p=tp/np if np else 0;r=tp/ng if ng else 0
    result={'reference':'USER_ACCEPTED_AI_AUDIT_V1','ner':'latincy_exact_verified_span_type',
            'gold_spans':ng,'predicted_spans':np,'precision':p,'recall':r,'f1':2*p*r/(p+r) if p+r else 0,
            'unverified_gold_ids':unverified,'warning':'Unverified spans excluded; not comparable to JAIIO published NER'}
    _save(run/'ner.json',result);return result


def run_full_gpt(repo,run_dir,client,*,authorized=False,budget_usd=None,models=('gpt-6.1-sol','gpt-6-luna')):
    if not authorized or budget_usd is None or budget_usd<=0:
        raise PermissionError('Full-campaign GPT inference has no authorized budget; precalculation only')
    from .gpt_adapter import GPTDecisionRanker
    ledger=Path(run_dir)/'gpt_full_budget.json'
    for model in models:
        ranker=GPTDecisionRanker(client,ledger,model=model,max_usd=budget_usd,
                                 campaign_limit_usd=budget_usd,include_nil=True)
        run_full_decider(repo,run_dir,model,ranker)
