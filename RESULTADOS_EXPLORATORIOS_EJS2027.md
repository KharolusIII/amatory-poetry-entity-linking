# Resultados exploratorios EJS-SADIO 2027

`REFERENCE_STATUS = PROVISIONAL`. Los resultados usan `SADIO_OPERATIONAL_V1` con fallback histórico activado, salvo donde se indica otra política. FULL690 ya se examinó durante el desarrollo. Los intervalos y las comparaciones de particiones se interpretan como evidencia exploratoria.

## Regresión de FULL690

Se recalcularon los resultados de cinco sistemas a partir de 690 predicciones individuales por sistema, sobre 108 poemas, 579 menciones enlazables y 111 NIL operativos. El snapshot A y las listas del decisor se reconstruyeron con el orden original.

| Sistema | Aciertos | Exactitud micro | Macro por poema | Macro por payload |
|---|---:|---:|---:|---:|
| Luna reranking@5 | 310 | 44,93 % | 50,16 % | 43,99 % |
| Luna directo | 291 | 42,17 % | 45,86 % | 44,17 % |
| Kev-9B directo | 281 | 40,72 % | 32,87 % | 35,51 % |
| Kev-9B reranking@5 | 251 | 36,38 % | 34,16 % | 34,98 % |
| LaBSE histórico | 202 | 29,28 % | 19,12 % | |

Luna reranking produjo 380 errores disjuntos. En 238 faltaba un QID aceptado en A. En 18 el ranking lo dejó fuera del top 5. En 54 el decisor tuvo una opción válida y se equivocó. En 70 la referencia era NIL y la decisión fue distinta.

| Orden | Recall@1 | Recall@5 | Recall@10 | Recall@15 |
|---|---:|---:|---:|---:|
| Candidatos A archivados | 21,76 % | 42,49 % | 55,27 % | 58,89 % |
| LaBSE ejecutado localmente sobre A | 35,06 % | 55,79 % | 57,69 % | 58,89 % |

El LaBSE nuevo procesó las 690 menciones en CPU y reprodujo los 202 aciertos al aplicar los pesos y el umbral históricos. Conservó el ranking completo de los candidatos disponibles. La extracción de señales tomó aproximadamente 742 segundos de tiempo transcurrido y 1.303 segundos de CPU, con 46 segundos de inicialización en esta máquina. El piloto B obtuvo respuestas `maxlag` de la API pública de Wikidata. La comparación real A/B y sus cortes de 30 y 50 esperan un snapshot completo.

## Contrastes y repeticiones

| Comparación | Diferencia micro | IC 95 % agrupado por poema | Permutación por poema, p con Holm |
|---|---:|---:|---:|
| LaBSE → Luna reranking | +15,65 pp | +5,17 a +26,55 pp | 0,00050 |
| LaBSE → Kev-9B directo | +11,45 pp | +7,80 a +17,11 pp | 0,00050 |
| Luna directo → Luna reranking | +2,75 pp | −1,28 a +9,16 pp | 1,00000 |
| Kev-9B directo → Kev-9B reranking | −4,35 pp | −12,94 a +1,38 pp | 1,00000 |
| Luna reranking → Kev-9B directo | −4,20 pp | −12,37 a +4,67 pp | 1,00000 |

Los intervalos usaron 10.000 remuestreos por poema. Al excluir 61 y 62, Luna reranking quedó en 44,83 %, Luna directo en 44,33 % y Kev-9B directo en 35,80 %. En el macro por payload, Luna directo obtuvo 44,17 % y Luna reranking 43,99 %. La referencia operativa permite agrupar por QID único. Con ese agrupamiento, Luna directo obtuvo 45,42 % y Luna reranking 44,37 % sobre sus respectivos grupos evaluables. Las menciones NIL y los conjuntos con varios QID requieren otra asignación para entrar en ese macro.

## Ablaciones y cascadas

Se extrajeron cinco señales por candidato con el checkpoint local de LaBSE. Los perfiles se ajustaron solo en poemas de desarrollo. La selección comparó las cinco ablaciones y el scorer completo sobre poemas distintos.

| Señal retirada | Exactitud fija en selección | Exactitud recalibrada en selección |
|---|---:|---:|
| Ninguna | 29,25 % | 29,25 % |
| Embedding | 21,70 % | 25,94 % |
| Tipo | 11,79 % | 19,81 % |
| Léxico | 21,23 % | 27,83 % |
| Bonus latino | 29,25 % | 29,25 % |
| Cronología | 30,66 % | 30,66 % |

La variante sin cronología resultó finalista y registró 36/124 aciertos (29,03 %) en los poemas reservados, con MRR 0,399. El resultado corresponde a esta grilla y a una partición del corpus conocido.

| Regla recalibrada con respuestas archivadas | Delegación en poemas reservados | Exactitud de la cascada | Exactitud del reranking fijo | Aciertos recuperados / perdidos frente a LaBSE |
|---|---:|---:|---:|---:|
| Luna | 40,32 % | 36,29 % | 45,97 % | 6 / 0 |
| Kev-9B | 2,42 % | 31,45 % | 40,32 % | 0 / 0 |

La simulación reutiliza las decisiones del reranking histórico que vería el decisor idealmente delegado. El porcentaje de delegación baja con la regla elegida y los dos sistemas dejan un margen superior a ocho puntos con respecto a su reranking completo en esos 124 casos.

## NER, ocurrencias y presupuesto

De las 690 filas, 482 tienen un offset persistido que coincide con la forma textual. Como dos IDs comparten un mismo intervalo, la cohorte tiene 481 spans únicos. Otras 208 filas carecen de offsets. Las predicciones que no se emparejan quedan disponibles para revisión, con precisión y F1 completos pendientes de adjudicar la cobertura.

La comparación usó los mismos 108 TXT y los mismos 481 spans únicos.

| spaCy / LatinCy | Predicciones | Span y tipo | Span sin tipo | Solapamiento | Sin pareja para revisión |
|---|---:|---:|---:|---:|---:|
| 3.8.9 / 3.8.0 | 670 | 355 (73,80 %) | 456 (94,80 %) | 461 (95,84 %) | 209 |
| 3.8.18 / 3.9.8 | 645 | 330 (68,61 %) | 393 (81,70 %) | 400 (83,16 %) | 245 |

Los porcentajes son recall sobre los spans verificables. Se proyectaron los offsets a la edición original, incluso cuando el modelo normalizó espacios o transformó `v/V` en `u/U`. Una ejecución adicional con spaCy 3.8.18 / LatinCy 3.9.8 reprodujo las 260 coincidencias tipadas sobre 482 filas al usar los offsets emitidos por el modelo, tal como hacía FULL690. La comparación anterior emplea la proyección y deduplica el span compartido por dos IDs. El entorno de spaCy 3.8.14 / LatinCy 3.9.0 quedó pendiente por la compilación de su dependencia en Windows. En 198 de las 208 filas sin offset se encontraron posiciones textuales posibles para adjudicación.

En el diagnóstico end-to-end de 61 y 62, LatinCy 3.8.0 produjo 80 menciones. La cadena con recuperación por forma y lema desde el archivo A y ranking LaBSE acertó 4 de las 20 menciones con span verificable. Las 16 restantes se distribuyeron en 1 error de detección, 3 de tipo, 7 de recuperación y 5 de desambiguación. La referencia deja otras 61 menciones sin offsets en esos dos poemas. El 20 % es recall de enlazado sobre los spans verificables en esa condición exploratoria.

El dry run de Luna sobre los inputs completos de A contó 4.204 solicitudes únicas para el conjunto de directo, reranking@5/10/15, cascadas y sensibilidad posicional@5. La estimación conservadora conjunta fue USD 15,70. El reranking@5 aislado cuenta 566 solicitudes únicas y USD 2,07 de planificación. El estimador usa tarifas de trabajo de FULL690 y un límite aproximado de tokens. El gasto de la nueva campaña fue USD 0.

Las [tablas, figuras y artefactos de ejecución](docs/reports/ejs2027/) incluyen métricas por poema y referente, análisis de repetición y los resultados de regresión.
