"""Validate audit products against original read-only evidence, not the prose."""
import csv
from collections import Counter
import hashlib
import json
from pathlib import Path

import openpyxl
import pytest

ROOT=Path(__file__).parents[1]
pytestmark=pytest.mark.skipif(not (ROOT/'resumen_auditoria.json').exists(),reason='Generate audit artifacts first')


def csvrows(name):
    with (ROOT/name).open(encoding='utf-8-sig') as stream:return list(csv.DictReader(stream))


def test_690_exclusive_rows_reconstruct_correct_and_error_totals():
    rows=csvrows('descomposicion_errores.csv')
    assert len(rows)==len({r['id'] for r in rows})==690
    counts=Counter(r['categoria_exclusiva_on'] for r in rows)
    assert sum(counts.values())==690
    assert sum(n for k,n in counts.items() if k.startswith('ACIERTO_'))==310
    assert sum(n for k,n in counts.items() if k.startswith('ERROR_'))==380
    assert counts['ERROR_RECUPERACION']==238
    assert counts['ERROR_TOP5']+counts['ERROR_DECISOR']==72
    assert sum(n for k,n in counts.items() if k.startswith('ERROR_NIL_'))==70


def test_focal_workbooks_cover_81_ids_and_all_model_predictions():
    for name,sheet in [('auditoria_carmen_61_62.xlsx','menciones_81'),
                       ('analisis_linguistico_carmen_61_62.xlsx','analisis_81_menciones')]:
        book=openpyxl.load_workbook(ROOT/name,read_only=True,data_only=True)
        values=list(book[sheet].values);header=values[0];ids=[r[header.index('id')] for r in values[1:]]
        assert len(ids)==len(set(ids))==81
        assert book['decisiones_31_modelos'].max_row==2512
        poem=header.index('poema')
        assert Counter(r[poem] for r in values[1:])=={'Catulo_Carmen_061':59,'Catulo_Carmen_062':22}
        book.close()


def test_human_fields_are_not_filled_and_priority_rows_are_unique():
    book=openpyxl.load_workbook(ROOT/'auditoria_referencia.xlsx',read_only=True,data_only=True)
    rows=list(book['referencia_690'].values);header=rows[0]
    assert len(rows)==691
    for row in rows[1:]:
        for key in ('decision_humana','justificacion_filologica','qid_validado_humano'):
            assert row[header.index(key)] is None
        assert row[header.index('estado')]=='PENDIENTE DE VALIDACIÓN HUMANA'
    priority=csvrows('casos_prioritarios_revision.csv')
    assert len(priority)==len({r['id'] for r in priority})
    book.close()


def test_all_copied_sources_still_match_capture_hashes():
    root=ROOT/'evidencia'
    sources=json.loads((root/'fuentes.json').read_text(encoding='utf8'))
    for rel,info in sources.items():
        assert hashlib.sha256((root/rel).read_bytes()).hexdigest()==info['sha256'],rel


def test_recomputed_checks_and_denominators_are_consistent():
    s=json.loads((ROOT/'resumen_auditoria.json').read_text(encoding='utf8'))
    assert all(q['passed'] for q in s['qc']),[q for q in s['qc'] if not q['passed']]
    on=next(r for r in s['estadisticas'] if r['grupo']=='global' and r['modelo']=='gpt-6-luna_rerank' and r['fallback'])
    off=next(r for r in s['estadisticas'] if r['grupo']=='global' and r['modelo']=='gpt-6-luna_rerank' and not r['fallback'])
    assert on['scorable']==690 and off['scorable']==647
    assert on['non_nil_count']==579 and off['non_nil_count']==536
    assert on['snapshot_recall_at_15_numerator']==341
    assert on['shortlist_recall_at_5']==on['labse_recall_at_5']
    assert on['accuracy_non_nil_given_top5_n']==on['shortlist_recall_at_5_numerator']


def test_linguistic_contexts_equal_effective_frozen_payload_contexts():
    prepared={i['mention']['id']:i for i in json.loads((ROOT/'evidencia/prepared.json').read_text(encoding='utf8'))}
    book=openpyxl.load_workbook(ROOT/'analisis_linguistico_carmen_61_62.xlsx',read_only=True,data_only=True)
    values=list(book['analisis_81_menciones'].values);header=values[0]
    for row in values[1:]:
        mid=row[header.index('id')]
        assert row[header.index('contexto_recibido_efectivo')]==prepared[mid]['mention']['context']
        assert row[header.index('estado_revision_filologica')]=='PENDIENTE DE VALIDACIÓN HUMANA'
    book.close()
