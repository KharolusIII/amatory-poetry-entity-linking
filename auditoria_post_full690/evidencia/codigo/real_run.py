"""Bounded real experiments with historical gold held out of retrieval."""
import ast
from collections import Counter
import csv
from dataclasses import asdict, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import platform
from importlib.metadata import version, PackageNotFoundError
from time import perf_counter

from .contracts import Mention, RankedCandidate, DecisionStatus
from .dummy_data import load_dummy, file_sha256
from .evaluation import GoldRecord, evaluate_linking
from .hybrids import run_variant, write_experiment_records
from .jaiio_v1 import WikidataEnrichment, write_candidate_snapshot
from .pipeline import FrozenCandidates


def read_reference(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def reference_match(row, reference):
    """Exact poem/surface/token tuple; ambiguous matches are never guessed."""
    matches = [(i, r) for i, r in enumerate(reference) if r['poem_id'] == row['poem_id']
               and r['mention'] == row['mention']
               and str(r['start_token']) == str(row['span']['start_token_original'])
               and str(r['end_token']) == str(row['span']['end_token_original'])]
    if len(matches) == 1:
        return matches[0]
    surface_matches = [(i, r) for i, r in enumerate(reference)
                       if r['poem_id'] == row['poem_id'] and r['mention'] == row['mention']]
    return surface_matches[0] if len(surface_matches) == 1 else None


def prepare_mentions(data_dir, poems_dir, reference_path, nlp):
    rows, _, texts = load_dummy(Path(data_dir), Path(poems_dir))
    reference = read_reference(reference_path)
    mentions, alignment = [], []
    for row in rows:
        text = texts.get(row['poem_id'])
        if not text:
            raise ValueError(f"Missing poem text: {row['poem_id']}")
        match = reference_match(row, reference)
        start = end = None
        if match:
            ref = match[1]
            if ref.get('char_start') and ref.get('char_end'):
                a, b = int(ref['char_start']), int(ref['char_end'])
                if text[a:b] == row['mention']:
                    start, end = a, b
        # With no verified span, use the full supplied poem; never invent offsets.
        context = text[max(0, start-150):min(len(text), end+150)] if start is not None else text
        lemma = ' '.join(token.lemma_ for token in nlp(row['mention'])).strip() or row['mention']
        mentions.append(Mention(row['record_id'], row['poem_id'], row['mention'],
                                row['entity_type_original'] or 'UNKNOWN', 'dummy_real_poem',
                                start, end, context, lemma))
        alignment.append({'record_id': row['record_id'], 'subset': row['subset'],
                          'reference_row': match[0]+2 if match else None,
                          'alignment_rule': ('exact_tokens' if match and
                              str(match[1]['start_token']) == str(row['span']['start_token_original']) and
                              str(match[1]['end_token']) == str(row['span']['end_token_original'])
                              else 'unique_poem_surface' if match else 'unmatched_or_ambiguous'),
                          'reference_qids': re.findall(r'Q\d+', match[1]['qid']) if match else [],
                          'context_mode': 'verified_span_window' if start is not None else 'full_poem'})
    return rows, tuple(mentions), alignment, reference, texts


class LegacyNotebookRanker:
    """Execute only EntityRanker and constants from the trusted historical notebook."""
    name = 'jaiio_legacy_scoring'

    def __init__(self, notebook, encoder):
        import numpy as np
        from rapidfuzz import fuzz
        nb = json.loads(Path(notebook).read_text(encoding='utf-8'))
        source = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code')
        tree = ast.parse(source)
        selected = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == 'EntityRanker':
                selected.append(node)
            elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {
                    'AUTHOR_EPOCHS', 'TYPE_MAP', 'EXPECTED_TYPES_SET'} for t in node.targets):
                selected.append(node)
        scope = {'np': np, 'fuzz': fuzz}
        exec(compile(ast.Module(body=selected, type_ignores=[]), str(notebook), 'exec'), scope)
        class EncoderBridge:
            def encode_context(self, mention):
                return np.array(encoder._encode(f"{mention['text']} . {mention['context']}"))
            def encode_batch(self, texts):
                return np.array([encoder._encode(text) for text in texts])
        self.engine = scope['EntityRanker'](EncoderBridge())

    def rank(self, mention, candidates):
        old_mention = {'text': mention.surface, 'lemma': mention.lemma or mention.surface,
                       'label': mention.entity_type, 'context': mention.context, 'author': mention.author}
        old_candidates = [{'qid': c.qid, 'label': c.labels[0],
                           'description': c.descriptions[0] if c.descriptions else '',
                           'same_as': list(c.aliases), 'instance_of': list(c.p31),
                           'birth_year': c.birth_year, 'death_year': c.death_year} for c in candidates]
        by_qid = {c.qid: c for c in candidates}
        return tuple(RankedCandidate(by_qid[r['qid']], r['score'], i)
                     for i, r in enumerate(self.engine.rank(old_mention, old_candidates), 1))


def ner_report(nlp, texts, reference):
    """Exact span + type matching over the 50 complete poems, not just 96 mentions."""
    gold, predicted = set(), set()
    skipped = 0
    for row in reference:
        text = texts.get(row['poem_id'])
        if text is None:
            continue
        try:
            start, end = int(row['char_start']), int(row['char_end'])
        except (ValueError, TypeError):
            skipped += 1
            continue
        if text[start:end] != row['mention']:
            skipped += 1
            continue
        gold.add((row['poem_id'], start, end, row['type']))
    for poem_id, text in texts.items():
        predicted.update((poem_id, ent.start_char, ent.end_char, ent.label_) for ent in nlp(text).ents)
    tp = len(gold & predicted)
    p = tp/len(predicted) if predicted else 0
    r = tp/len(gold) if gold else 0
    return {'protocol': 'exact_verified_span_and_type_full_poems', 'poems': len(texts),
            'gold_spans': len(gold), 'predicted_spans': len(predicted), 'skipped_invalid_gold_spans': skipped,
            'precision': p, 'recall': r, 'f1': 2*p*r/(p+r) if p+r else 0}


def run_real_experiment(out_dir, data_dir, poems_dir, reference_csv, legacy_notebook,
                        generator, primary, secondary, nlp, *, historical_gold_confirmed=False,
                        gpt=None):
    """Failures are checkpointed; a partial run is never reported as complete."""
    target = Path(out_dir).resolve()
    target.mkdir(parents=True, exist_ok=False)
    rows, mentions, alignment, reference, texts = prepare_mentions(data_dir, poems_dir, reference_csv, nlp)
    (target/'alignment.json').write_text(json.dumps(alignment, indent=2), encoding='utf-8')
    legacy = LegacyNotebookRanker(legacy_notebook, primary)
    health = secondary.health()
    (target/'kev_health.json').write_text(json.dumps(health, indent=2), encoding='utf-8')
    frozen, results, failures, retrieval_times = [], [], [], {}
    variants = ('jaiio_legacy', 'labse', 'kev', 'labse_kev_rerank', 'labse_kev_cascade')
    if gpt is not None:
        variants += ('gpt', 'labse_gpt_rerank', 'labse_gpt_cascade')
    for position, mention in enumerate(mentions, 1):
        print(f'[{position}/{len(mentions)}] {mention.poem_id}: {mention.surface}', flush=True)
        try:
            start = perf_counter()
            candidates = tuple(WikidataEnrichment(generator).enrich(generator.retrieve(mention)))
            retrieval_times[mention.id] = (perf_counter()-start)*1000
            frozen.append(FrozenCandidates(mention, candidates))
            write_candidate_snapshot(target/'candidates.json', frozen)
        except Exception as exc:
            failures.append({'mention_id': mention.id, 'stage': 'retrieval', 'error': str(exc)})
            continue
        for variant in variants:
            try:
                config = {'top_k': 5, 'threshold': .3, 'min_score': .3, 'min_margin': .05}
                engine_variant = ('labse' if variant == 'jaiio_legacy' else
                                  variant.replace('gpt', 'kev'))
                record = run_variant(engine_variant, mention, candidates,
                                     legacy if variant == 'jaiio_legacy' else primary,
                                     gpt if 'gpt' in variant else secondary, config)
                if variant != engine_variant:
                    record = replace(record, variant=variant)
                if 'gpt' in variant:
                    record = replace(record, models=tuple(gpt.model if m == 'kev' else m for m in record.models))
                results.append(record)
                with (target/'decisions.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(asdict(record), ensure_ascii=False) + '\n')
            except Exception as exc:
                failures.append({'mention_id': mention.id, 'stage': variant, 'error': str(exc)})
        (target/'failures.json').write_text(json.dumps(failures, indent=2), encoding='utf-8')
    by_id = {a['record_id']: a for a in alignment}
    snapshots = {f.mention.id: f.candidates for f in frozen}
    common_completed = set.intersection(*({r.mention_id for r in results if r.variant == variant}
                                         for variant in variants))
    operational, quality = [], {}
    for variant in variants:
        for subset in ('estratificada_base', 'desafio_dirigido'):
            outputs = {r.mention_id: r for r in results if r.variant == variant
                       and by_id[r.mention_id]['subset'] == subset}
            operational.append({'variant': variant, 'subset': subset, 'completed': len(outputs),
                                'requested': sum(r['subset']==subset for r in rows),
                                'statuses': dict(Counter(r.status.value for r in outputs.values())),
                                'second_model_calls': sum(r.secondary is not None for r in outputs.values()),
                                'latency_ms': sum(r.latency_ms for r in outputs.values())})
            if historical_gold_confirmed:
                # Blank historical QID signifies uncertainty, not confirmed NIL.
                eligible = [a for a in alignment if a['subset']==subset and a['reference_row'] is not None
                            and a['reference_qids'] and a['record_id'] in common_completed]
                gold = [GoldRecord(a['record_id'], next(m.poem_id for m in mentions if m.id==a['record_id']),
                                   tuple(a['reference_qids']), 'HUMAN_VALIDATED') for a in eligible]
                if gold:
                    evaluated = {g.mention_id: outputs[g.mention_id] for g in gold}
                    # Primary ranking is not the ranking of the second model.
                    if variant not in ('jaiio_legacy', 'labse'):
                        evaluated = {mid: replace(r, ranked=()) for mid, r in evaluated.items()}
                    quality[f'{variant}/{subset}'] = evaluate_linking(gold,
                        {g.mention_id: snapshots[g.mention_id] for g in gold}, evaluated, k=10)
    report = {'complete': not failures and len(results)==96*len(variants), 'mentions': len(mentions),
              'real_models_requested': True, 'failures': failures, 'operational': operational,
              'historical_quality': quality,
              'historical_gold_confirmed_by_user': historical_gold_confirmed,
              'gpt_budget': gpt.health() if gpt else None,
              'matched_reference': sum(a['reference_row'] is not None for a in alignment),
              'matched_nonempty_qids': sum(bool(a['reference_qids']) for a in alignment),
              'completed_by_all_variants': len(common_completed),
              'retrieval_ms': retrieval_times,
              'ner': ner_report(nlp, texts, reference) if historical_gold_confirmed else None,
              'reference_sha256': file_sha256(Path(reference_csv)),
              'legacy_notebook_sha256': file_sha256(Path(legacy_notebook)),
              'created_utc': datetime.now(timezone.utc).isoformat(),
              'limitations': ['fixed dummy mentions for EL; NER evaluated separately',
                             'shared current retrieval, not historical output reproduction',
                             'no NIL gold inferred from empty QID', 'small selected sample; not representative',
                             'hybrid MRR omitted; primary ranking retained only for tracing']}
    report['runtime'] = {'python': platform.python_version(), 'platform': platform.platform()}
    for package in ('torch', 'spacy', 'la-core-web-lg', 'sentence-transformers', 'rapidfuzz', 'openai'):
        try:
            report['runtime'][package] = version(package)
        except PackageNotFoundError:
            report['runtime'][package] = None
    report['candidate_snapshot_sha256'] = file_sha256(target/'candidates.json') if frozen else None
    report['configuration'] = {'max_retrieval': generator.search_limit if hasattr(generator, 'search_limit') else None,
                               'hybrid_top_k': 5, 'threshold': .3, 'cascade_min_margin': .05,
                               'labse_model': getattr(primary, 'model_name', None),
                               'labse_device': getattr(primary, 'device', None)}
    (target/'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report
