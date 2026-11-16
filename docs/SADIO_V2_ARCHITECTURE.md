# Arquitectura SADIO v2 — esqueleto

Python es la implementación de referencia. Colab importará el mismo paquete editable catulo_el; los notebooks no duplicarán la lógica. El paquete usa src layout, pyproject.toml y Python >=3.10. La instalación base no declara dependencias externas. Los extras labse, latin, kev y notebook son puntos de extensión; kev está vacío hasta definir el motor y su licencia/dependencias. test agrega pytest. requirements.txt histórico sigue intacto.

## Contratos

- Mention: id, poema, superficie, tipo, procedencia, offsets opcionales de caracteres con final exclusivo y contexto opcional.
- Candidate: QID, etiquetas, descripciones, alias, tipos P31, procedencia y marca fallback. Los QID se validan sintácticamente.
- RankedCandidate: candidato, score finito y posición.
- LinkingDecision: LINKED, NIL, NO_CANDIDATE o ABSTAIN; un LINKED debe seleccionar un QID de la lista rankeada. La ausencia de QID no declara NIL.
- RunMetadata: identificadores de corrida/configuración/dataset/ranker y modo offline.

Los Protocol de interfaces.py separan loader, NER, retrieval, enrichment, ranker, política de híbrido y evaluación. Un conjunto de Candidate se congela por Mention antes del ranking; run_rankers entrega esa misma tupla a cada ranker y comprueba que la lista resultante preserve los QID. Esto permite comparar rankers sin volver a consultar Wikidata ni inyectar etiquetas gold.

## Smoke y CLI

configs/offline_smoke.yaml usa el subconjunto de YAML compatible con JSON que lee la librería estándar. Solo acepta la configuración sintética conocida. FakeLoader, FakeNER, FakeRetrieval, IdentityEnrichment, LexicalRanker y DisabledHybridPolicy procesan un poema inventado con dos QID sintéticos; FakeEvaluator sirve como adaptador de ejemplo. No hay llamadas de red, modelos, GPU ni API paga. El híbrido está desactivado.

Comandos desde la raíz, tras instalar en editable:

    py -3.10 -m pip install --no-index --no-build-isolation -e .
    py -3.10 -m catulo_el.cli validate-data
    py -3.10 -m catulo_el.cli run --config configs/offline_smoke.yaml
    py -3.10 -m pytest -q

La CLI acepta validate-data sobre el dummy real de 96 por defecto y sobre el fixture sintético con --dataset synthetic. El smoke run sigue usando únicamente datos sintéticos. El CSV JAIIO de 723 y la auditoría fuente declarada de 690 no se importan en la ejecución. El dummy 96 no es gold humano.

## Datos de la etapa 3

data/dummy contiene copias byte a byte del JSONL, XLSX y manifiesto adjuntos. El loader JSONL preserva los campos originales record_id, subset, source, poem_id, mention, span, entity_type_original, qid_original_raw, qid_original_list, qid_status, smoke_expected_qid_UNVERIFIED, gold_exact_qids, gold_validation_status, nil_confirmed, context_text y restantes campos de auditoría. Comprueba esquema, unicidad de IDs, correspondencia con manifest y procedencia, 96 filas y distribución 72 estratificada_base / 24 desafio_dirigido.

Existen tres poblaciones distintas: GT-JAIIO histórico 723; auditoría posterior 690 declarada por el manifiesto y no recalculada desde su Excel fuente; dummy 96 derivado de esa auditoría. Los 24 casos dirigidos no son una muestra probabilística. No se deben agregar resultados de ambas partes como si fueran una muestra representativa.

Las 96 filas tienen gold_exact_qids vacío, gold_validation_status PENDING_HUMAN_VALIDATION, nil_confirmed falso y context_text nulo. smoke_expected_qid_UNVERIFIED prueba cableado exclusivamente; no es gold. QID ausente no confirma NIL y QID múltiple no representa varias respuestas gold. require_publishable_gold impide métricas de publicación con estas filas. require_context rechaza inferencia contextual sin texto. --poems-dir permite leer TXT futuros por poem_id en un mapa separado, sin modificar los registros ni fabricar char offsets o versos. tests/fixtures/synthetic_gold.json es una fixture inventada y separada para probar futuros cálculos de métricas.

## Próxima integración

Implementar adapters reales detrás de los Protocol sin cambiar contratos ni tocar notebooks/resultados v1. Antes de métricas, fijar protocolo de matching, offsets verificados y política de NIL; evaluar Kev/LaBSE por separado. El híbrido LaBSE → GPT permanecerá apagado hasta autorización expresa.
