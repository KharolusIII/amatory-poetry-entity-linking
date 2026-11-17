"""Evaluate the explicitly user-accepted AI reference without relabelling it human gold."""
from .full_data import POLICY


def evaluate_full(rows, snapshots, outputs, fallback=False, exclude_multiple=False):
    if any(r['reference_status']!=POLICY for r in rows):
        raise ValueError('Expected user-accepted AI audit reference')
    selected = [r for r in rows if not (exclude_multiple and r['had_multiple_original_qids'])]
    eligible = [r for r in selected if r['nil_by_user_policy'] or (r['accepted_qids'] if fallback else r['exact_qids'])]
    completed = [r for r in eligible if r['record_id'] in outputs]
    correct = linked = abstain = nil_tp = nil_fp = nil_fn = 0
    reciprocal = 0.0
    rank_n = 0
    recalls = {k:0 for k in (1,5,10,15)}
    linkable = [r for r in completed if not r['nil_by_user_policy']]
    for row in completed:
        mid = row['record_id']; result = outputs[mid]
        targets = set(row['accepted_qids'] if fallback else row['exact_qids'])
        predicted_nil = result['status']=='NIL'
        correct += int(predicted_nil if row['nil_by_user_policy'] else result['qid'] in targets)
        linked += result['status']=='LINKED'
        abstain += result['status'] in ('ABSTAIN','NO_CANDIDATE')
        nil_tp += predicted_nil and row['nil_by_user_policy']
        nil_fp += predicted_nil and not row['nil_by_user_policy']
        nil_fn += row['nil_by_user_policy'] and not predicted_nil
        if result['qid'] is not None and result['qid'] not in {c.qid for c in snapshots[mid]}:
            raise ValueError('Prediction outside frozen candidates')
        if not row['nil_by_user_policy']:
            for k in recalls:
                recalls[k] += bool({c.qid for c in snapshots[mid][:k]} & targets)
            if result.get('ranked') is not None:
                rank_n += 1
                rank = next((i for i,c in enumerate(result['ranked'],1) if c['qid'] in targets),None)
                reciprocal += 1/rank if rank else 0
    n=len(completed)
    nil_p=nil_tp/(nil_tp+nil_fp) if nil_tp+nil_fp else None
    nil_r=nil_tp/(nil_tp+nil_fn) if nil_tp+nil_fn else None
    return {'reference_policy':POLICY,'fallback':fallback,'exclude_multiple':exclude_multiple,
            'requested':len(selected),'target_scorable':len(eligible),'completed':n,
            'missing_outputs':len(eligible)-n,'accuracy':correct/n if n else None,
            'correct':correct,'linkable_completed':len(linkable),
            **{f'candidate_recall_at_{k}':v/len(linkable) if linkable else None for k,v in recalls.items()},
            'mrr':reciprocal/rank_n if rank_n else None,'rank_evaluable':rank_n,
            'coverage':linked/n if n else None,'abstention':abstain/n if n else None,
            'nil_precision':nil_p,'nil_recall':nil_r,
            'nil_f1':(2*nil_p*nil_r/(nil_p+nil_r) if nil_p+nil_r else 0)
                     if nil_p is not None and nil_r is not None else None}


def poem_bootstrap(rows,outputs,repetitions=1000):
    import random
    grouped={}
    for row in rows:
        result=outputs.get(row['record_id'])
        if result is None:continue
        correct=result['status']=='NIL' if row['nil_by_user_policy'] else result['qid'] in row['accepted_qids']
        a,b=grouped.get(row['poem_id'],(0,0));grouped[row['poem_id']]=(a+int(correct),b+1)
    values=list(grouped.values())
    if not values:return None
    rng=random.Random(20261116);scores=[]
    for _ in range(repetitions):
        draw=rng.choices(values,k=len(values));scores.append(sum(a for a,b in draw)/sum(b for a,b in draw))
    scores.sort()
    return {'policy_accuracy_ci95':[scores[int(.025*repetitions)],scores[min(repetitions-1,int(.975*repetitions))]],
            'poem_clusters':len(values),'replicates':repetitions,'seed':20261116,
            'reference_status':POLICY}


def paired_against_baseline(rows,baseline,outputs):
    from math import comb
    gained=lost=common=0
    for row in rows:
        mid=row['record_id']
        if mid not in baseline or mid not in outputs:continue
        def correct(r):
            return r['status']=='NIL' if row['nil_by_user_policy'] else r['qid'] in row['accepted_qids']
        a,b=correct(baseline[mid]),correct(outputs[mid]);common+=1
        gained+=not a and b;lost+=a and not b
    n=gained+lost
    p=min(1.,2*sum(comb(n,k) for k in range(min(gained,lost)+1))/2**n) if n else 1.
    return {'common':common,'gained':gained,'lost':lost,'mcnemar_exact_two_sided_p':p,
            'exploratory_multiple_comparisons':True}


def full_metric_matrix(rows,snapshots,outputs):
    groups={'all':rows,'gentilicios':[r for r in rows if r['is_gentilicio']],
            'without_gentilicios':[r for r in rows if not r['is_gentilicio']],
            'geographic_adjectives':[r for r in rows if r['is_geographic_adjective']],
            'multiple_original':[r for r in rows if r['had_multiple_original_qids']],
            'nil':[r for r in rows if r['nil_by_user_policy']],
            'non_nil':[r for r in rows if not r['nil_by_user_policy']]}
    report={}
    for name,group in groups.items():
        for fallback in (False,True):
            for exclude in (False,True):
                report[f'{name}/fallback_{fallback}/exclude_multi_{exclude}']=evaluate_full(group,snapshots,outputs,fallback,exclude)
    report['by_poem']={poem:evaluate_full([r for r in rows if r['poem_id']==poem],snapshots,outputs,True)
                       for poem in sorted({r['poem_id'] for r in rows})}
    return report
