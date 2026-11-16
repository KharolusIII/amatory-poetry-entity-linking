# Protocolo experimental SADIO v2

## Conjuntos y procedencia

No mezclar tres tamaños: GT-JAIIO tiene 723 menciones históricas; el manifiesto de la auditoría que originó el dummy declara 690 filas; el dummy contiene 96 (72 estratificada_base y 24 desafio_dirigido). El manifiesto es la única evidencia de los 690 en este checkout; no se recalculó desde el XLSX fuente. Las 24 dirigidas son intencionales y no probabilísticas. Ningún registro del dummy está humanamente validado: gold_exact_qids vacío no confirma NIL, y smoke_expected_qid_UNVERIFIED solo sirve para revisar cableado. El dummy no produce resultados publicables.

## Matriz y baseline

configs/variants.yaml declara labse, kev, labse_kev_rerank y labse_kev_cascade. Están apagadas por defecto. El baseline JAIIO v1 equivalente está en configs/jaiio_v1_equivalent.yaml: retrieval hasta 15, ranking hasta 10, umbral 0.3 y puntuación 0.45 embedding + 0.25 tipo + 0.15 léxico + 0.05 bonus latino + ajuste histórico. Es una referencia de código, no un benchmark reproducido.

Las ablaciones de embedding, tipos, léxico, bonus latino e historia están previstas: el ranker actual tiene pesos fijos y el loader de configuración exige los valores históricos. Editar YAML no ejecuta ablaciones. Requieren implementación posterior y registrar la configuración exacta sin recalibrar contra el dummy. FALLBACK_GEO es una opción aparte, apagada, basada en relaciones QID revisadas. Un lugar no equivale automáticamente a su colectivo. GPT rerank/cascade, Jev, Microsoft Decision y GPT Luna están previstos, no activados ni llamados.

## Snapshots y comparabilidad

Congelar una única tupla ordenada de candidatos por mención antes de llamar cualquier ranker. Guardar snapshot JSONL y su SHA256 junto al nombre de variante, configuración, fuente, fecha y versiones/checkpoint. Todas las variantes que comparen una mención deben reportar el mismo hash. Conservar score/ranking, QID, abstención/NIL, ruta, latencia, recursos y respuesta completa de modelos de decisión. Registrar por poema para intervalos agrupados. Ejecutar pruebas de sensibilidad al orden por permutación controlada; no ocultar cambios de decisión.

## Métricas y criterios

Separar NER de entity linking. NER: precision, recall y F1 sobre menciones gold alineadas. EL: Recall@k de generación, Accuracy@1 estricta, MRR cuando hay ranking, cobertura, abstención y métricas NIL solo para NIL confirmado. Informar exacta y geográfica relacionada en columnas distintas; una relación geográfica requiere anotación explícita y revisión humana. Todos los cálculos de calidad deben rechazar gold provisional. Las probabilidades de Kev/Laya no son cosenos LaBSE ni garantías de exactitud. No seleccionar umbral usando el dummy.

tests/fixtures/synthetic_eval.json permite verificar fórmulas solamente; sus cifras son artificiales. Ningún valor de esa fixture debe citarse como resultado sobre Catulo.
