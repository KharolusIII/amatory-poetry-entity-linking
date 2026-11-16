# Auditoría del pipeline histórico

Fecha: 2026-11-15. Alcance: notebooks, datos versionados, dependencias, entradas/salidas y artículo ASAID-15. Solo inspección; no se ejecutó el pipeline ni se alteraron artefactos.

## Repositorio y datos
- Rama de trabajo research/sadio-pipeline-v2 creada desde main (107dab6, merge de origin/entity-linking-jaiio), con árbol limpio. No existía previamente la rama ni hay tags; no se creó un tag histórico.
- No hay README de raíz.
- input/Catulo contiene 118 archivos: 117 .txt y desktop.ini; incluye variantes como 014b, 058b y 068a/068b.
- output/bert/Catulo contiene 117 JSON; output/gpt/Catulo, 114 JSON. No se modificaron.
- ground_truth_with_spans.csv tiene 723 filas y columnas poem_id, mention, start_token, end_token, type, qid, wikidata_label_en, char_start, char_end. Es el benchmark histórico, distinto de la auditoría posterior.
- El manifiesto adjunto Catulo_SADIO_dummy_estratificado_96_manifest.json declara original_n=690, selected_n=96, core_n=72, challenge_n=24; distribuciones fuente PERSON 475, NORP 74, LOC 139, SIN_TIPO 2. Esta cifra corresponde a la auditoría que originó el dummy, no al CSV histórico. El manifiesto advierte QID no validados humanamente, spans no verificados, contexto ausente y desafío no probabilístico. JSONL/XLSX se mantuvieron fuera del repo.
- requirements.txt fija numerosas versiones e incluye spaCy/LatinCy, sentence-transformers, Transformers, OpenAI, pandas, scikit-learn, RapidFuzz y SPARQLWrapper, entre otras. Incluye el modelo spaCy desde Hugging Face.

## Componentes observados

### latin.ipynb — LatinCy + Wikidata + LaBSE
Clases: LatinNER, WikidataCandidateGenerator, BiEncoder, EntityRanker, LatinEntityLinker.

Funciones y métodos: extract_mentions; generate_forms, get_candidates, _mwapi_search, _sparql_enrich, _parse, _execute_sparql (parse_year anidada); encode_context, encode_batch; rank, historical_boost, _score, _latin_description_bonus, _type_score, _string_score (best_sim anidada); format_mention y process_corpus.

Configuración observada: NER la_core_web_lg; LaBSE forzado a device=cuda y token literal HF_TOKEN; MediaWiki en la/en; límites de búsqueda 15; pausas de 0.1 y 0.5 s; época de Catulo (-84,-54); tipos esperados codificados en TYPE_MAP; ranking 0.45 embedding + 0.25 tipo + 0.15 string + 0.05 marcador latino + ajuste histórico; umbral de salida 0.3; batch 32. Salida en output/bert/Catulo. Rutas parten de Path().resolve().

### gpt.ipynb — pipeline generativo
Funciones: search_wikidata, get_candidates, build_batch_rag_prompt, load_prompt, call_gpt, process_file, main.

Configura GPT-4.1 y temperature 0; búsquedas MediaWiki la/en; consultas por lema/superficie/combinación y máximo de 8 candidatos únicos tras recuperar hasta 5 por consulta. OpenAI(api_key="OPENAI_APIKEY") contiene un marcador literal, no una clave real visible. No guardar credenciales en notebooks.

### Evaluación y spans
- evaluation_bert.ipynb: parse_qids, is_nil, load_predictions, match_mentions_overlap, eval_entity_linking, eval_mention_detection, safe_mean. Asignación húngara, fuzzy threshold 75, métricas macro.
- evaluation_gpt.ipynb: is_nil, split_qids, is_match, match_mentions, log_errors, load_gt, load_preds, evaluate. Matching greedy, threshold 85, métricas globales.
- generate_gt.ipynb: load_poem y find_all_spans. Busca texto literal y avanza un cursor por poema para asignar ocurrencias; escribe ground_truth_with_spans.csv.

## Duplicaciones y riesgos
- La lógica vive en celdas sin módulos compartidos; la búsqueda Wikidata está duplicada en los pipelines modular y GPT.
- Los evaluadores difieren en alineación, umbrales, agregación y tratamiento de no emparejados; sus resultados no son directamente comparables.
- Hay rutas/modelos/valores operativos fijados. CUDA explícito dificulta ejecución CPU/Colab sin GPU. No se instalaron dependencias.
- process_corpus recibe base_path, pero construye rutas desde BASE_DIR. El orden de variantes adicionales puede cambiar porque se usa set.
- User-Agent contiene email de ejemplo. La clave API es un placeholder. No se observó secreto real en las celdas revisadas; revisar historial antes de publicación.

## Contraste con ASAID-15
Las secciones 3, 4.1–4.3, 5 y 6 describen 723 menciones en 108 poemas, tipos PERSON/LOC/NORP, Wikidata, LatinCy y LaBSE. El CSV confirma 723; el conteo de poemas únicos no se recalculó. El directorio contiene 118 archivos (117 textos) incluyendo variantes, por lo que no equivale directamente a los 108 poemas evaluados.

El artículo describe hasta 15 candidatos iniciales, hasta 10 tras ranking y umbral 0.3. El código confirma límite 15 y umbral 0.3, pero serializa all_candidates sin corte explícito a 10. El artículo no prescribe CUDA ni el token literal HF_TOKEN, presentes en el notebook. El código GPT especifica GPT-4.1 y temperature 0.

El artículo publica LatinCy+LaBSE NER P/R/F1 0.92/0.83/0.85 y linking Acc@1/Recall@10/MRR 0.29/0.40/0.32; GPT-4.1 NER 0.94/0.75/0.83 y Acc@1 0.46. No se reprodujeron aquí. Sus errores incluyen cobertura/clasificación, generación/ranking y ambigüedad ontológica (Tempe, Orci, Sarapim), lo que respalda mantener revisión filológica. El artículo plantea híbridos como trabajo futuro; aquí quedan apagados por defecto.

## Mapa mínimo de migración sin tocar v1
1. Crear módulos compartidos de configuración/rutas, esquemas y validación; usar notebooks como adaptadores.
2. Separar NER, recuperación, enriquecimiento Wikidata, ranking y serialización; hacer configurables dispositivo, límites y pesos preservando defaults legacy.
3. Validar spans y distinguir QID único, múltiple, sin QID y NIL confirmado.
4. Centralizar matching/evaluación y desglosar subconjuntos; documentar métricas legacy en paralelo.
5. Usar dummy 96 solo como fixture no validado, separando base/desafío; no inyectar smoke_expected_qid_UNVERIFIED en candidatos ni gold.
6. Empezar con mocks/fixtures Wikidata y GPT; llamadas pagas e híbrido apagados por defecto.

