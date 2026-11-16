"""Full 96-row engineering run; synthetic candidates never use provisional QIDs."""
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import csv
import json
from pathlib import Path
from time import perf_counter

from .contracts import Mention
from .dummy_data import DEFAULT_DIR, STEM, file_sha256, load_dummy
from .jaiio_v1 import write_candidate_snapshot
from .offline import FakeRetrieval, IdentityEnrichment, LexicalRanker
from .pipeline import freeze_candidates
from .hybrids import run_variant, write_experiment_records


def run_dummy(out_dir, data_dir=DEFAULT_DIR, poems_dir=None):
    """Process every source row, retaining IDs/subsets separately from decisions."""
    rows, manifest, texts = load_dummy(Path(data_dir), Path(poems_dir) if poems_dir else None)
    mentions = tuple(Mention(r['record_id'], r['poem_id'], r['mention'],
                             r['entity_type_original'] or 'UNKNOWN', 'dummy_unvalidated',
                             context=texts.get(r['poem_id'])) for r in rows)
    frozen = freeze_candidates(mentions, FakeRetrieval(), IdentityEnrichment())
    records = []
    for item in frozen:
        records.append(run_variant('labse', item.mention, item.candidates, LexicalRanker(), None,
                                   {'threshold': 0.3}, resources={'device': 'cpu', 'mode': 'synthetic_offline'}))
    target = Path(out_dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=False)
    write_candidate_snapshot(target / 'candidates.synthetic.json', frozen)
    write_experiment_records(target / 'decisions.synthetic.jsonl', records)
    exported = []
    for row, record in zip(rows, records):
        exported.append({'record_id': row['record_id'], 'poem_id': row['poem_id'],
                         'subset': row['subset'], 'mention': row['mention'],
                         'source': row['source'], 'gold_validation_status': row['gold_validation_status'],
                         'context_available': row['poem_id'] in texts,
                         'synthetic_qid': record.qid, 'status': record.status.value,
                         'route': record.route, 'latency_ms': record.latency_ms,
                         'model_executed': 'lexical_fake', 'real_models_executed': False})
    (target / 'records.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in exported), encoding='utf-8')
    fields = [k for k in exported[0] if k != 'source']
    with (target / 'records.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(exported)
    summary = {'mode': 'full_dummy_synthetic_offline', 'records': len(records),
               'subsets': dict(Counter(r['subset'] for r in rows)),
               'poems_with_text': len(texts), 'mentions_with_text': sum(r['context_available'] for r in exported),
               'statuses_by_subset': {subset: dict(Counter(r['status'] for r in exported if r['subset'] == subset))
                                      for subset in sorted({r['subset'] for r in rows})},
               'quality_metrics_computed': False, 'real_models_executed': False,
               'provisional_qids_used_for_retrieval': False,
               'source_audit_n_declared': manifest['original_n'],
               'input_sha256': file_sha256(Path(data_dir) / (STEM + '.jsonl')),
               'created_utc': datetime.now(timezone.utc).isoformat(), 'out_dir': str(target)}
    summary['output_sha256'] = {p.name: file_sha256(p) for p in sorted(target.iterdir()) if p.is_file()}
    (target / 'manifest.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary, exported, records
