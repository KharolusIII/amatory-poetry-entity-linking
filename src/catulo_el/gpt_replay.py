"""Replay only GPT variants using frozen candidates and saved LaBSE rankings."""
from dataclasses import replace
import json
from pathlib import Path

from .contracts import Candidate, Mention, RankedCandidate
from .decisions import choice_question
from .dummy_data import load_dummy, file_sha256
from .evaluation import GoldRecord, evaluate_linking
from .gpt_adapter import MODEL_RATES
from .hybrids import run_variant, write_experiment_records, UncertaintyPolicy
from .real_run import reference_match, read_reference


def _candidate(data):
    return Candidate(**{k: tuple(v) if k in ('labels', 'descriptions', 'aliases', 'p31') else v
                        for k,v in data.items()})


def replay_inputs(previous_dir, repo):
    previous, repo = Path(previous_dir), Path(repo)
    rows, _, texts = load_dummy(repo/'data/dummy', repo/'data/poems/Catulo')
    reference = read_reference(repo/'data/reference/ground_truth_with_spans.csv')
    report = json.loads((previous/'report.json').read_text(encoding='utf-8'))
    if not report.get('historical_gold_confirmed_by_user'):
        raise ValueError('Historical gold confirmation missing')
    if report.get('reference_sha256') != file_sha256(repo/'data/reference/ground_truth_with_spans.csv'):
        raise ValueError('Historical reference changed since saved run')
    snapshots = {r['mention_id']: tuple(_candidate(c) for c in r['candidates'])
                 for r in json.loads((previous/'candidates.json').read_text(encoding='utf-8'))}
    decisions = [json.loads(s) for s in (previous/'decisions.jsonl').read_text(encoding='utf-8').splitlines()]
    primary = {r['mention_id']: tuple(RankedCandidate(_candidate(c['candidate']), c['score'], c['rank'])
                                    for c in r['ranked']) for r in decisions if r['variant']=='labse'}
    mentions, gold = {}, {}
    for row in rows:
        mid = row['record_id']
        if mid not in snapshots or mid not in primary:
            raise ValueError(f'Missing saved candidates/LaBSE: {mid}')
        match = reference_match(row, reference)
        text = texts[row['poem_id']]
        start = end = None
        if match and match[1]['char_start'] and match[1]['char_end']:
            a, b = int(match[1]['char_start']), int(match[1]['char_end'])
            if text[a:b] == row['mention']:
                start, end = a, b
        context = text[max(0,start-150):min(len(text),end+150)] if start is not None else text
        mentions[mid] = Mention(mid,row['poem_id'],row['mention'],row['entity_type_original'] or 'UNKNOWN',
                                'saved_real_dummy',start,end,context)
        if match:
            import re
            qids = tuple(re.findall(r'Q\d+',match[1]['qid']))
            if qids:
                gold[mid] = GoldRecord(mid,row['poem_id'],qids,'HUMAN_VALIDATED')
    return rows, mentions, gold, snapshots, primary, decisions


def estimate_replay(previous_dir, repo, model='gpt-6-luna'):
    rows, mentions, gold, snapshots, primary, _ = replay_inputs(previous_dir,repo)
    unique = {}
    for mid, mention in mentions.items():
        options = [snapshots[mid], tuple(r.candidate for r in primary[mid][:5])]
        for candidates in options:
            if candidates:
                state, questions = choice_question(mention,candidates)
                payload = json.dumps({'state':state,'questions':questions},ensure_ascii=False)
                unique[payload] = len(payload.encode('utf-8'))+8192
    input_bound = sum(unique.values())
    output_bound = 1024*len(unique)
    i,o = MODEL_RATES[model]
    return {'model':model,'unique_requests_upper_bound':len(unique),
            'input_tokens_conservative_upper_bound':input_bound,
            'output_tokens_upper_bound':output_bound,
            'usd_conservative_upper_bound':(input_bound*i+output_bound*o)/1_000_000,
            'note':'Byte bound incl. framing, not exact tokenization; cache shared across variants',
            'gold_eligible':len(gold)}


def replay_gpt(previous_dir, repo, out_dir, gpt):
    rows, mentions, gold, snapshots, primary, saved = replay_inputs(previous_dir,repo)
    out = Path(out_dir);out.mkdir(parents=True,exist_ok=False)
    class SavedRanker:
        name = 'labse_saved_ranking'
        def rank(self, mention, candidates):
            return primary[mention.id]
    records, failures = [], []
    for i,(mid,mention) in enumerate(mentions.items(),1):
        print(f'[{i}/96] GPT {mention.surface}',flush=True)
        for variant in ('gpt','labse_gpt_rerank','labse_gpt_cascade'):
            try:
                record = run_variant(variant.replace('gpt','kev'),mention,snapshots[mid],SavedRanker(),gpt,
                                     {'threshold':.3,'top_k':5,'min_score':.3,'min_margin':.05})
                models = (('labse_saved_ranking',) if variant != 'gpt' else ())
                if record.secondary is not None:
                    models += (gpt.model,)
                record = replace(record,variant=variant,ranked=(),models=models)
                records.append(record)
                with (out/'decisions.jsonl').open('a',encoding='utf-8') as stream:
                    from dataclasses import asdict
                    stream.write(json.dumps(asdict(record))+'\n')
            except Exception as exc:
                failures.append({'mention_id':mid,'variant':variant,'error':str(exc)})
    # Compare completed open variants independently of failed GPT requests.
    metrics = {}
    subsets = {r['record_id']: r['subset'] for r in rows}
    for variant in ('jaiio_legacy','labse','kev','labse_kev_rerank','labse_kev_cascade',
                    'gpt','labse_gpt_rerank','labse_gpt_cascade'):
        source = records if 'gpt' in variant else [r for r in saved if r['variant']==variant]
        if 'gpt' in variant:
            outputs = {r.mention_id:r for r in source if r.variant==variant}
        else:
            from types import SimpleNamespace
            outputs = {r['mention_id']:SimpleNamespace(status=r['status'],qid=r['qid'],
                       ranked=tuple(RankedCandidate(_candidate(c['candidate']),c['score'],c['rank'])
                                    for c in r['ranked']) if variant in ('jaiio_legacy','labse') else ()) for r in source}
        for subset in ('estratificada_base','desafio_dirigido'):
            eligible = [g for mid,g in gold.items() if subsets[mid]==subset and mid in outputs]
            if eligible:
                metrics[variant+'/'+subset] = evaluate_linking(eligible,
                    {g.mention_id:snapshots[g.mention_id] for g in eligible},
                    {g.mention_id:outputs[g.mention_id] for g in eligible})
    report = {'complete_gpt':not failures,'failures':failures,'metrics':metrics,
              'budget':gpt.health(),'source_run':str(previous_dir),'model':gpt.model,
              'warning':'Compare denominators. Open-model metrics do not depend on GPT completion.'}
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report
