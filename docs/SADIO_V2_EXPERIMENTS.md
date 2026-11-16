# Experimentos comparables — etapa 6

## Arquitecturas y matriz

configs/variants.yaml contiene cuatro variantes apagadas por defecto: labse, kev, labse_kev_rerank y labse_kev_cascade. Un ejecutor explícito recibe las mismas Mention y Candidate congeladas, más adapters inyectados. Cada registro conserva SHA256 del conjunto de candidatos, score primario, ranking, QID, estado de abstención o NIL, ruta, latencia, recursos, modelos y respuesta completa del segundo decisor. write_experiment_records guarda JSONL con poem_id para futuros intervalos agrupados. La matriz no carga modelos por sí sola.

HybridRerank siempre consulta el segundo decisor con los primeros k candidatos rankeados, si hay candidatos. HybridCascade consulta solo cuando el mejor score queda por debajo de min_score o el margen entre los dos primeros queda por debajo de min_margin. Los valores de la matriz son parámetros de ingeniería sin calibración; no se ajustaron con el dummy. Ambas rutas validan que el QID escogido pertenezca a la shortlist recibida. candidate_order_sensitivity repite una variante con el orden inverso y registra si cambió la decisión. Ninguna probabilidad Kev se suma o compara numéricamente con el coseno LaBSE.

GeoFallbackPolicy está separada de ambos rankers. Su flag está apagado en la matriz y solo marca candidatos mediante un mapa de relaciones QID revisado externamente. Cada candidato marcado conserva fallback_origin_qid y fallback_relation=related_geography. No se infiere un colectivo desde un topónimo ni se declara Italia equivalente a italianos. La evaluación estricta exige QID exacto; la alternativa relacionada cuenta únicamente cuando el QID geográfico figura entre los permitidos por gold validado y el candidato conserva una relación revisada con un QID exacto. La opción geográfica no cambia la verdad gold.

Se reservaron como future_disabled las rutas LaBSE→GPT rerank y LaBSE→GPT cascada, Jev, Microsoft-Decision-1 y GPT Luna Decisions. No hay cliente, credencial ni llamada activa para ellas.

## Evaluación

evaluation.py separa NER (precision, recall, F1 por ID de mención) de EL. Para EL calcula Recall@k de generación sobre el orden del snapshot, Accuracy@1 estricta, Accuracy@1 con relación geográfica revisada, MRR solo cuando existe ranking, cobertura, abstención y precisión/recall NIL confirmado. El informe incluye overall y by_poem. GoldRecord exige HUMAN_VALIDATED y un QID exacto o NIL confirmado. El dummy 96 contiene PENDING_HUMAN_VALIDATION y se rechaza antes de calcular calidad. No se evalúa la muestra dirigida como si fuera probabilística.

Tabla de comprobación con tests/fixtures/synthetic_eval.json, datos inventados y separados del corpus:

| Métrica sintética | Valor |
| --- | ---: |
| NER F1 | 0.667 |
| Recall@1 candidatos | 0.500 |
| Accuracy@1 estricta | 0.500 |
| Accuracy@1 relacionada | 1.000 |
| MRR | 0.500 |
| Cobertura | 0.667 |
| Recall NIL | 1.000 |

Estas cifras prueban fórmulas y guardas; no representan rendimiento sobre Catulo. La sensibilidad a orden puede cambiar resultados y debe registrarse en ensayos futuros. Los intervalos agrupados por poema requieren una muestra gold real validada.
