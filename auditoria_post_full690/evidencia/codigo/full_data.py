"""Derive a policy reference from the 690-row AI audit, preserving its status."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import csv

POLICY = 'USER_ACCEPTED_AI_AUDIT_V1'


def qids(value):
    return list(dict.fromkeys(re.findall(r'\bQ\d+\b', str(value or ''))))


def build_full_dataset(workbook, destination):
    import openpyxl
    source, destination = Path(workbook), Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    digest = sha256(source.read_bytes()).hexdigest()
    shutil.copyfile(source, destination/source.name)
    book = openpyxl.load_workbook(source, read_only=True, data_only=True)
    iterator = iter(book['Curacion'].values)
    columns = next(iterator)
    records = []
    for values in iterator:
        if not values or not values[0]:
            continue
        row = dict(zip(columns, values))
        original = qids(row['qid_original'])
        proposed = qids(row['qid_candidato_IA_NO_VALIDADO'])
        nil = not original  # Explicit user policy, not a new philological finding.
        geo = qids(row['qid_geografico_relacionado'])
        fallback = str(row['fallback_admisible'] or '').startswith('CONDICIONAL')
        accepted = [] if nil else proposed or original
        related = [q for q in geo if q in accepted] if fallback and not nil else []
        exact = [q for q in accepted if q not in related]
        if nil:
            rule = 'EMPTY_ORIGINAL_QID_AS_NIL_BY_USER'
        elif proposed:
            rule = 'EXPLICIT_AI_RECOMMENDATION_ACCEPTED_BY_USER'
        elif len(original) > 1:
            rule = 'ANY_OF_ALTERNATIVES_NOT_IDENTITY_EQUIVALENCE'
        else:
            rule = 'ORIGINAL_QID_RETAINED'
        morphology = str(row['clase_morfologica'] or '')
        records.append({
            'record_id': row['id_auditoria_estable'], 'poem_id': row['poem_id'],
            'mention': row['mention'], 'entity_type': row['tipo_normalizado'] or row['type_original'] or 'UNKNOWN',
            'start_token_original': row['start_token'], 'end_token_original': row['end_token'],
            'reference_status': POLICY, 'human_validation_claimed': False,
            'exact_qids': exact, 'related_geographic_qids': related, 'accepted_qids': accepted,
            'nil_by_user_policy': nil, 'had_multiple_original_qids': len(original)>1,
            'is_gentilicio': morphology.startswith('gentilicio /'),
            'is_geographic_adjective': morphology.startswith('adjetivo de procedencia'),
            'fallback_allowed': fallback, 'target_rule': rule,
            'source': {'filename': source.name, 'sha256': digest, 'sheet': 'Curacion',
                       'original_excel_row': row['fila_original']},
            'audit_original': row})
    book.close()
    if len(records) != 690 or len({r['record_id'] for r in records}) != 690:
        raise ValueError('Expected 690 unique audit records')
    text = ''.join(json.dumps(r, ensure_ascii=False, default=str)+'\n' for r in records)
    (destination/'dummy_full.jsonl').write_bytes(text.encode('utf-8'))
    fields=['record_id','poem_id','mention','entity_type','exact_qids','related_geographic_qids',
            'accepted_qids','nil_by_user_policy','had_multiple_original_qids','is_gentilicio',
            'is_geographic_adjective','fallback_allowed','target_rule','reference_status']
    with (destination/'dummy_full.csv').open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fields,extrasaction='ignore',lineterminator='\n');writer.writeheader()
        for row in records:
            writer.writerow({k:'|'.join(v) if isinstance(v,list) else v for k,v in row.items() if k in fields})
    summary = {'policy': POLICY, 'records': len(records), 'source_sha256': digest,
               'derived_sha256': sha256(text.encode('utf-8')).hexdigest(),
               'nil_by_user_policy': sum(r['nil_by_user_policy'] for r in records),
               'multiple_original_qids': sum(r['had_multiple_original_qids'] for r in records),
               'gentilicios': sum(r['is_gentilicio'] for r in records),
               'geographic_adjectives': sum(r['is_geographic_adjective'] for r in records),
               'fallback_allowed': sum(r['fallback_allowed'] for r in records),
               'related_only_targets': sum(not r['exact_qids'] and bool(r['related_geographic_qids']) for r in records),
               'rules': dict(Counter(r['target_rule'] for r in records)),
               'human_validation_claimed': False,
               'warning': 'AI audit accepted as experiment reference by user; not independent human validation'}
    (destination/'manifest.json').write_bytes(json.dumps(summary, ensure_ascii=False, indent=2).encode('utf-8'))
    return summary


def load_full(directory):
    directory = Path(directory)
    raw = (directory/'dummy_full.jsonl').read_bytes()
    manifest = json.loads((directory/'manifest.json').read_text(encoding='utf-8'))
    if sha256(raw).hexdigest() != manifest['derived_sha256']:
        raise ValueError('Full reference hash mismatch')
    rows = [json.loads(line) for line in raw.decode('utf-8').splitlines()]
    if len(rows)!=690 or len({r['record_id'] for r in rows})!=690:
        raise ValueError('Invalid full dataset size/IDs')
    if any(r['reference_status']!=POLICY for r in rows):
        raise ValueError('Unexpected reference policy')
    return rows, manifest
