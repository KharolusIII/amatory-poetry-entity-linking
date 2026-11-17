# Auditoría científica posterior de FULL690

Campaña full690_246b9b34c6 · 17 de noviembre de 2026 · orden original · análisis independiente de predicciones persistidas.

Esta auditoría no modifica referencia, candidatos, predicciones, pesos ni umbrales. No ejecuta inferencia, parser, entrenamiento ni API paga. La referencia es una auditoría IA aceptada operativamente, todavía sin validación filológica independiente. Los indicadores de sospecha son etiquetas adicionales: no alteran los recuentos de error.

## 1. Qué se auditó y qué no se puede reconstruir

Se leen los 690 registros originales derivados, el Excel fuente, los 690 snapshots de prepared.json, el CSV histórico con offsets, los textos de 108 poemas y 5.556 archivos originales de predicción: cinco configuraciones para las 690 filas y las 31 variantes para las 81 filas focales. Se conserva una copia analítica con hashes y rutas originales. No se sustituyen las predicciones individuales por el CSV agregado.

Cinco configuraciones globales: LaBSE, Kev-9B directo, Kev-9B reranking, Luna directo y Luna reranking. Para las otras 26 variantes se auditan individualmente las 81 filas de 61/62; no se afirma un nuevo desglose global por tipo de esas variantes. El resultado por tipo de las cinco configuraciones se entrega en estadisticas_desempeno.csv.

LaBSE solo persistió sus 10 primeros candidatos. Se puede reconstruir recall@5/@10 y la shortlist top 5; no una posición exacta 11–15 de un QID que quedó fuera del ranking guardado. No hay árboles de dependencias, POS ni análisis de escansión guardados para FULL690. Se usan lema y tipo disponibles; no se ejecutó un parser nuevo por la restricción de no inferencia.

El tipo del EL se proporciona desde la referencia normalizada, no desde predicciones nuevas de NER. El scorer histórico es una adaptación con candidatos/contextos actuales; no una reproducción end-to-end del artículo. Dependencias históricas declaradas: LatinCy la_core_web_lg 3.9.0 y spaCy 3.8.14; preparación FULL690: 3.9.8 y 3.8.18. No se demuestra retrospectivamente qué pesos estuvieron cargados durante la ejecución del artículo.

## 2. Definiciones operativas antes de las cifras

| Término | Definición |
| --- | --- |
| Original | Orden congelado del snapshot de recuperación; toda esta auditoría usa ese orden. |
| Directo | El segundo decisor elige entre todos los candidatos congelados, hasta 15. |
| Reranking | LaBSE ordena; el segundo decisor recibe solo sus cinco primeros candidatos, más NIL y NO_CANDIDATE. |
| Cascada | Conserva LaBSE salvo ausencia de ranking, score <0,30 o margen <0,05; si deriva, usa top 5. |
| Shuffle / reverse | Permutación con semilla fija / inversión del conjunto. No se ejecutan nuevamente aquí. En reranking LaBSE puede neutralizar la permutación inicial. |
| NIL | QID original vacío, por política del usuario; no una demostración de inexistencia en Wikidata. |
| NO_CANDIDATE | La lista no contiene una opción adecuada; se distingue de NIL. |
| Fallback ON/OFF | ON acepta objetivos operativos incluidos los relacionados; OFF usa exact_qids y excluye filas sin objetivo exacto. |
| Hipérbaton / encabalgamiento / metro | Orden/discontinuidad sintáctica / continuidad sintáctica entre versos / patrón de cantidades. Son fenómenos distintos y no se deducen unos de otros. |

## 3. Verificaciones y reconstrucción de los resultados

Se ejecutaron 30 controles de consistencia: 30 correctos, 0 discrepancias. Se verifican IDs, hash de referencia, pertenencia de QID predichos a candidatos y a la shortlist efectiva, estados/QID y coincidencia de exactitudes recalculadas con evaluation.json.

| Poema | N | LaBSE | Kev-9B directo | Kev-9B rerank | Luna directo | Luna rerank |
| --- | --- | --- | --- | --- | --- | --- |
| Catulo_Carmen_061 | 59 | 44 | 46 | 17 | 19 | 19 |
| Catulo_Carmen_062 | 22 | 2 | 17 | 17 | 2 | 18 |

Se reconstruyen las diez cifras publicadas de los dos poemas sin corregir datos para forzar coincidencias.

## 4. Descomposición mutuamente excluyente del mejor sistema

| Categoría exclusiva | N | % sobre 690 |
| --- | --- | --- |
| ACIERTO_NIL | 41 | 5,94% |
| ACIERTO_QID | 269 | 38,99% |
| ERROR_DECISOR | 54 | 7,83% |
| ERROR_NIL_LINKED | 46 | 6,67% |
| ERROR_NIL_NO_CANDIDATE | 24 | 3,48% |
| ERROR_RECUPERACION | 238 | 34,49% |
| ERROR_TOP5 | 18 | 2,61% |
| TOTAL | 690 | 100,00% |

Reglas: primero se determina acierto; en los errores no NIL se atribuye la primera etapa que imposibilita acertar: recuperación, exclusión del top 5, decisión final. El estado de salida erróneo es una dimensión separada. En NIL se separan LINKED, NO_CANDIDATE y otros estados. Las etiquetas de sospecha de referencia nunca se suman como categorías de error.

| Etapa | Salida incorrecta | N |
| --- | --- | --- |
| ERROR_DECISOR | NO_CANDIDATE | 7 |
| ERROR_DECISOR | QID_EQUIVOCADO | 47 |
| ERROR_NIL_LINKED | QID_EQUIVOCADO | 46 |
| ERROR_NIL_NO_CANDIDATE | NO_CANDIDATE | 24 |
| ERROR_RECUPERACION | NIL | 18 |
| ERROR_RECUPERACION | NO_CANDIDATE | 148 |
| ERROR_RECUPERACION | QID_EQUIVOCADO | 72 |
| ERROR_TOP5 | NO_CANDIDATE | 11 |
| ERROR_TOP5 | QID_EQUIVOCADO | 7 |

Dentro de los 54 errores de decisión con objetivo en top 5, 29 eligen Q63532530 frente al Q506770 aceptado. La concentración y la distinción griego/romano se auditan en las secciones 7 y 8; no se recodifican como aciertos.

## 5. Recuperación, shortlist y exactitud condicional

### Fallback ON

| Indicador | Numerador | Denominador | Valor |
| --- | --- | --- | --- |
| Accuracy global | 310 | 690 | 44,93% |
| Recall snapshot @1 | 126 | 579 | 21,76% |
| Recall snapshot @5 | 246 | 579 | 42,49% |
| Recall snapshot @10 | 320 | 579 | 55,27% |
| Recall snapshot @15 | 341 | 579 | 58,89% |
| Recall ranking LaBSE @5 | 323 | 579 | 55,79% |
| Recall ranking LaBSE @10 | 334 | 579 | 57,69% |
| Recall shortlist efectiva | 323 | 579 | 55,79% |
| Accuracy no NIL  /  QID en snapshot | 269 | 341 | 78,89% |
| Accuracy no NIL  /  QID en top 5 | 269 | 323 | 83,28% |

### Fallback OFF

| Indicador | Numerador | Denominador | Valor |
| --- | --- | --- | --- |
| Accuracy global | 304 | 647 | 46,99% |
| Recall snapshot @1 | 123 | 536 | 22,95% |
| Recall snapshot @5 | 237 | 536 | 44,22% |
| Recall snapshot @10 | 310 | 536 | 57,84% |
| Recall snapshot @15 | 330 | 536 | 61,57% |
| Recall ranking LaBSE @5 | 313 | 536 | 58,40% |
| Recall ranking LaBSE @10 | 323 | 536 | 60,26% |
| Recall shortlist efectiva | 313 | 536 | 58,40% |
| Accuracy no NIL  /  QID en snapshot | 263 | 330 | 79,70% |
| Accuracy no NIL  /  QID en top 5 | 263 | 313 | 84,03% |

Los recalls no NIL usan todos los casos evaluables del grupo, incluidos los que carecen de QID recuperado. La exactitud condicional usa solo los no NIL cuyo objetivo está en la lista especificada. No se añaden los NIL al denominador condicional. El recall del snapshot @5 y el recall del ranking LaBSE @5 son operaciones distintas. La shortlist efectiva de Luna reranking es precisamente ese top 5 de LaBSE, no los primeros cinco resultados de búsqueda.

## 6. Desempeño por tipo de entidad y otros subgrupos

| Tipo / condición | N | NIL | LaBSE | Kev-9B directo | Kev-9B rerank | Luna directo | Luna rerank |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tipo_PERSON | 475 | 88 | 33,26% | 45,47% | 38,74% | 46,32% | 50,32% |
| tipo_LOC | 139 | 10 | 28,78% | 40,29% | 41,01% | 42,45% | 42,45% |
| tipo_NORP | 74 | 11 | 5,41% | 12,16% | 13,51% | 14,86% | 16,22% |
| tipo_UNKNOWN | 2 | 2 | 0,00% | 0,00% | 0,00% | 50,00% | 0,00% |
| gentilicios | 29 | 4 | 10,34% | 3,45% | 3,45% | 6,90% | 10,34% |
| adjetivos_geograficos | 37 | 4 | 5,41% | 16,22% | 16,22% | 16,22% | 13,51% |
| multiples | 35 | 0 | 8,57% | 62,86% | 45,71% | 48,57% | 60,00% |

Los tipos son categorías operativas de anotación y no deben confundirse con ontologías validadas de referentes. Gentilicios, adjetivos geográficos y múltiples se solapan con los tipos; no se suman. UNKNOWN contiene solo dos filas. Son comparaciones descriptivas: no se realiza selección de modelos por subgrupo ni se presentan nuevas pruebas confirmatorias.

| Grupo | Recuperación ausente | Excluido top 5 | Decisor incorrecto | NIL incorrecto |
| --- | --- | --- | --- | --- |
| tipo_PERSON | 142 | 11 | 35 | 48 |
| tipo_LOC | 52 | 3 | 16 | 9 |
| tipo_NORP | 44 | 4 | 3 | 11 |
| tipo_UNKNOWN | 0 | 0 | 0 | 2 |

## 7. Carmen 61 y 62: factores de confusión

| Factor | Carmen 61 | Carmen 62 |
| --- | --- | --- |
| Menciones | 59 | 22 |
| Tipos | {'LOC': 6, 'PERSON': 51, 'NORP': 2} | {'LOC': 1, 'PERSON': 20, 'NORP': 1} |
| NIL | 0 | 0 |
| Contextos que son el poema completo | 42 | 19 |
| Objetivos en snapshot | 49/59 | 19/22 |
| Objetivos en top 5 LaBSE | 49/59 | 19/22 |
| Formas distintas | 22 | 5 |
| Hymenaee/Hymen | 36 | 16 |

### Catulo_Carmen_061

| Forma | Filas de payload idéntico | Referencia | Top snapshot | Top LaBSE | LaBSE | Kev directo | Kev rerank | Luna directo | Luna rerank |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hymenaee | 29 | ['Q506770'] | 9 | 1 | 29/29 | 29/29 | 0/29 | 0/29 | 0/29 |
| Hymen | 7 | ['Q506770'] | 1 | 1 | 7/7 | 7/7 | 7/7 | 7/7 | 7/7 |
| Venus | 4 | ['Q47652'] | 2 | 1 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| Heliconii | 1 | ['Q215516'] | None | None | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 |
| Uraniae | 1 | ['Q104002'] | None | None | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 |
| Vinia | 1 | ['Q21710861'] | None | None | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 |

Evidencia: 'Hymenaee', 29 filas, ID de ejemplo GT-0273-1a1f812684add6da; referencia ['Q506770']. labse=('LINKED', 'Q506770'); kev-9b_direct=('LINKED', 'Q506770'); kev-9b_rerank=('LINKED', 'Q63532530'); gpt-6-luna_direct=('LINKED', 'Q63532530'); gpt-6-luna_rerank=('LINKED', 'Q63532530').

Evidencia: 'Hymen', 7 filas, ID de ejemplo GT-0284-fee9c6c89a143a97; referencia ['Q506770']. labse=('LINKED', 'Q506770'); kev-9b_direct=('LINKED', 'Q506770'); kev-9b_rerank=('LINKED', 'Q506770'); gpt-6-luna_direct=('LINKED', 'Q506770'); gpt-6-luna_rerank=('LINKED', 'Q506770').

Evidencia: 'Venus', 4 filas, ID de ejemplo GT-0277-eb260268522711b8; referencia ['Q47652']. labse=('LINKED', 'Q47652'); kev-9b_direct=('LINKED', 'Q47652'); kev-9b_rerank=('LINKED', 'Q47652'); gpt-6-luna_direct=('LINKED', 'Q47652'); gpt-6-luna_rerank=('LINKED', 'Q47652').

Evidencia: 'Heliconii', 1 filas, ID de ejemplo GT-0271-8d218cd4a8217ab8; referencia ['Q215516']. labse=('LINKED', 'Q65049896'); kev-9b_direct=('NO_CANDIDATE', None); kev-9b_rerank=('NO_CANDIDATE', None); gpt-6-luna_direct=('NO_CANDIDATE', None); gpt-6-luna_rerank=('NO_CANDIDATE', None).

Evidencia: 'Uraniae', 1 filas, ID de ejemplo GT-0272-0a22e5c6661d2650; referencia ['Q104002']. labse=('LINKED', 'Q109740466'); kev-9b_direct=('LINKED', 'Q423622'); kev-9b_rerank=('LINKED', 'Q423622'); gpt-6-luna_direct=('NO_CANDIDATE', None); gpt-6-luna_rerank=('NO_CANDIDATE', None).

Evidencia: 'Vinia', 1 filas, ID de ejemplo GT-0274-0e5b86dc888f92ce; referencia ['Q21710861']. labse=('LINKED', 'Q12093419'); kev-9b_direct=('LINKED', 'Q108464258'); kev-9b_rerank=('NO_CANDIDATE', None); gpt-6-luna_direct=('LINKED', 'Q108464258'); gpt-6-luna_rerank=('NIL', None).

### Catulo_Carmen_062

| Forma | Filas de payload idéntico | Referencia | Top snapshot | Top LaBSE | LaBSE | Kev directo | Kev rerank | Luna directo | Luna rerank |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hymenaee | 16 | ['Q506770'] | 9 | 2 | 0/16 | 16/16 | 16/16 | 0/16 | 16/16 |
| Hespere | 3 | ['Q59697'] | None | None | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| Olympo | 1 | ['Q80344'] | 5 | 5 | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 |
| Oetaeos | 1 | ['Q12882256'] | 1 | 1 | 1/1 | 0/1 | 0/1 | 1/1 | 1/1 |
| Hesperus | 1 | ['Q59697'] | 4 | 1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |

Evidencia: 'Hymenaee', 16 filas, ID de ejemplo GT-0331-3319c54297455b4b; referencia ['Q506770']. labse=('LINKED', 'Q1640630'); kev-9b_direct=('LINKED', 'Q506770'); kev-9b_rerank=('LINKED', 'Q506770'); gpt-6-luna_direct=('LINKED', 'Q63532530'); gpt-6-luna_rerank=('LINKED', 'Q506770').

Evidencia: 'Hespere', 3 filas, ID de ejemplo GT-0338-1b1d6d521cbd2520; referencia ['Q59697']. labse=('LINKED', 'Q2288596'); kev-9b_direct=('NO_CANDIDATE', None); kev-9b_rerank=('NO_CANDIDATE', None); gpt-6-luna_direct=('NO_CANDIDATE', None); gpt-6-luna_rerank=('NO_CANDIDATE', None).

Evidencia: 'Olympo', 1 filas, ID de ejemplo GT-0330-31c10687a3dd4f85; referencia ['Q80344']. labse=('LINKED', 'Q1380189'); kev-9b_direct=('LINKED', 'Q70054479'); kev-9b_rerank=('LINKED', 'Q70054479'); gpt-6-luna_direct=('LINKED', 'Q70054479'); gpt-6-luna_rerank=('LINKED', 'Q70054479').

Evidencia: 'Oetaeos', 1 filas, ID de ejemplo GT-0333-533e7611080082b6; referencia ['Q12882256']. labse=('LINKED', 'Q12882256'); kev-9b_direct=('NO_CANDIDATE', None); kev-9b_rerank=('NO_CANDIDATE', None); gpt-6-luna_direct=('LINKED', 'Q12882256'); gpt-6-luna_rerank=('LINKED', 'Q12882256').

Evidencia: 'Hesperus', 1 filas, ID de ejemplo GT-0344-b16dc699f804e338; referencia ['Q59697']. labse=('LINKED', 'Q59697'); kev-9b_direct=('LINKED', 'Q59697'); kev-9b_rerank=('LINKED', 'Q59697'); gpt-6-luna_direct=('LINKED', 'Q59697'); gpt-6-luna_rerank=('LINKED', 'Q59697').

Una concentración en invocaciones repetidas cambia fuertemente la ponderación micro por mención. Filas con igual contexto, forma, tipo y candidatos no son ensayos independientes de comprensión de un nuevo contexto. El agrupamiento por poema del informe anterior evita tratarlas como 690 poemas, pero no transforma la comparación de dos poemas en evidencia causal sobre métrica o sintaxis.

Forma y lema importan antes del decisor: los siete Hymen del 61 y los 29 Hymenaee tienen el mismo QID operativo, pero listas de candidatos diferentes. Q63532530 aparece en la lista de Hymenaee y no en la de Hymen; no se puede atribuir toda diferencia de elección solo al vocativo o al contexto. En el 62, Hespere y Hesperus comparten lema Hesperus: el QID aceptado falta en los tres Hespere y está en el único Hesperus. El código puede detenerse al llenar 15 candidatos antes de explorar otras formas; los snapshots no prueban por sí solos la secuencia exacta de consultas que produjo cada lista.

Por tanto, para 61/62 no hay pérdida adicional del QID por el recorte top 5: entran 49/59 y 19/22 tanto al snapshot como al top 5. Las grandes caídas de reranking en el 61 proceden de elecciones finales sobre una opción correcta disponible. En el 62, el cambio de Luna directo a reranking se concentra en las 16 invocaciones repetidas: pasa del QID romano no aceptado al griego aceptado. Esto verifica dónde cambió la salida, no una causa mental ni un efecto del metro.

| Poema | Modelo | Grupos de payload | Accuracy micro | Accuracy macro payload |
| --- | --- | --- | --- | --- |
| Catulo_Carmen_061 | labse | 22 | 74,58% | 31,82% |
| Catulo_Carmen_061 | kev-9b_direct | 22 | 77,97% | 40,91% |
| Catulo_Carmen_061 | kev-9b_rerank | 22 | 28,81% | 36,36% |
| Catulo_Carmen_061 | gpt-6-luna_direct | 22 | 32,20% | 45,45% |
| Catulo_Carmen_061 | gpt-6-luna_rerank | 22 | 32,20% | 45,45% |
| Catulo_Carmen_062 | labse | 5 | 9,09% | 40,00% |
| Catulo_Carmen_062 | kev-9b_direct | 5 | 77,27% | 40,00% |
| Catulo_Carmen_062 | kev-9b_rerank | 5 | 77,27% | 40,00% |
| Catulo_Carmen_062 | gpt-6-luna_direct | 5 | 9,09% | 40,00% |
| Catulo_Carmen_062 | gpt-6-luna_rerank | 5 | 81,82% | 60,00% |

El promedio macro anterior da el mismo peso a cada grupo de payload directo; es una sensibilidad descriptiva, no un gold nuevo ni un contraste de significación. También se entrega rendimiento_repeticion.csv con agrupación por conjunto de QID aceptado; los conjuntos any-of no se tratan como equivalencias ontológicas.

## 8. Auditoría preliminar de referencia y prioridades

| Indicador adicional; categorías solapadas | Filas |
| --- | --- |
| DISCREPANCIA_ENTRE_SISTEMAS_NO_PRUEBA_ERROR_GOLD | 505 |
| COMENTARIO_EDITORIAL_A_COTEJAR | 275 |
| SIN_SPAN_PERSISTIDO_VERIFICABLE | 208 |
| OCURRENCIA_REPETIDA_NO_ADJUDICABLE | 190 |
| REFERENTE_MITOLOGICO_O_ANTIGUO_REQUIERE_COTEJO_NO_ERROR_DEMOSTRADO | 184 |
| QID_ORIGINAL_AUSENTE_NIL_POR_POLITICA_NO_PRUEBA_INEXISTENCIA | 111 |
| ETIQUETA_COMPARTIDA_QID_DISTINTOS_HOMONIMIA_NO_EQUIVALENCIA | 85 |
| CASO_FOCAL_61_62 | 81 |
| FALLBACK_RELACIONAL_REQUIERE_COTEJO | 70 |
| NIL_CON_TRES_O_MAS_SISTEMAS_ENLAZANDO_HIPOTESIS | 52 |
| HIMENEO_GRIEGO_ROMANO_DISTINCION_IDENTITARIA_PENDIENTE | 45 |
| QID_ORIGINALES_MULTIPLES | 35 |
| MENCION_SIN_COINCIDENCIA_LITERAL | 22 |
| ALTERNATIVAS_ANY_OF_NO_EQUIVALENTES | 19 |
| PROPUESTA_IA_DIFIERE_DE_QID_ORIGINAL | 16 |
| ESPACIOS_EN_MENCION | 6 |
| LECTURA_ADJETIVAL_VS_TIPO_REFERENTE_HIPOTESIS_FILOLÓGICA | 5 |
| TIPO_UNKNOWN | 2 |
| DUPLICADO_DE_CLAVE_POEMA_MENCION_TOKENS | 2 |
| LEMA_POTENCIALMENTE_PROBLEMATICO_REVISION_NO_CORRECCION | 2 |
| REFERENCIAS_DIFERENTES_CON_MISMO_PAYLOAD_NO_DISCRIMINABLE | 2 |
| TIPO_NORMALIZADO_DIFIERE_DEL_ORIGINAL | 1 |

La hoja referencia_690 conserva la referencia original, la propuesta IA y la operativa, además de las coincidencias literales y comprobaciones de offsets. Todas las decisiones humanas y justificaciones quedan vacías y con estado PENDIENTE DE VALIDACIÓN HUMANA. La lista prioritaria no duplica ID aunque acumule varios indicadores.

No se confunde falta de QID en el recuperador con error de referencia: puede reflejar limitaciones de búsqueda. Tampoco se usa el acuerdo de varios modelos como prueba de que un NIL está mal; comparten candidatos, tipos y sesgos. La categoría CASO_FOCAL_61_62 exige revisión por diseño, no porque esas 81 anotaciones se hayan demostrado incorrectas.

Caso central: los snapshots describen Q506770 como Hymen, Greek god of marriage ceremonies, y Q63532530 como Hymen, Roman deity presiding over matrimony. Elegir el segundo cuando solo se acepta el primero sigue siendo un error computacional de la campaña. La cercanía cultural/semántica exige revisar identidad, relación y política de anotación; las descripciones disponibles no prueban que los QID sean equivalentes. No se añade el segundo al gold ni se presentan aciertos corregidos. Q1640630, descrito como obispo de Jerusalén, es otro homónimo competidor del mismo snapshot.

Insumo no discriminante: GT-0645-e2d08f20e6903cee, Catulo_Carmen_095, 'Zmyrna', referencia ['Q771366'], NIL=False. Comparte payload con otra fila de referencia diferente. Puede haber una distinción válida entre ocurrencias, pero el payload no marca cuál; no se concluye automáticamente que el gold esté mal.

Insumo no discriminante: GT-0648-ceaf59e2c6024d34, Catulo_Carmen_095, 'Zmyrna', referencia [], NIL=True. Comparte payload con otra fila de referencia diferente. Puede haber una distinción válida entre ocurrencias, pero el payload no marca cuál; no se concluye automáticamente que el gold esté mal.

Dos filas Suffenus de Carmen 22 comparten la clave poema/forma/tokens con tokens ausentes. Es una colisión de identificadores de ubicación, no prueba suficiente de anotación duplicada: se conservan los dos ID y se exige adjudicar ocurrencias antes de eliminar nada.

Caso a cotejar: GT-0272-0a22e5c6661d2650, 'Uraniae', tipo PERSON, lema 'uranius', original ['Q104002'], operativo ['Q104002']. Las lecturas adjetivales, epítetos y homonimias se registran como hipótesis; no se reemplaza el QID.

Caso a cotejar: GT-0275-860e5317907ad4c8, 'Manilo', tipo PERSON, lema 'Manilus', original ['Q1283539'], operativo ['Q1283539']. Las lecturas adjetivales, epítetos y homonimias se registran como hipótesis; no se reemplaza el QID.

Caso a cotejar: GT-0278-6a98746aaa09ab47, 'Asia', tipo LOC, lema 'Asia', original ['Q210718', 'Q48'], operativo ['Q210718', 'Q48']. Las lecturas adjetivales, epítetos y homonimias se registran como hipótesis; no se reemplaza el QID.

Caso a cotejar: GT-0329-2a4b894675ea5115, 'Penelopeo', tipo PERSON, lema 'penelopeus', original ['Q165769'], operativo ['Q165769']. Las lecturas adjetivales, epítetos y homonimias se registran como hipótesis; no se reemplaza el QID.

Caso a cotejar: GT-0333-533e7611080082b6, 'Oetaeos', tipo NORP, lema 'oetaeus', original ['Q12882256'], operativo ['Q12882256']. Las lecturas adjetivales, epítetos y homonimias se registran como hipótesis; no se reemplaza el QID.

## 9. Características lingüísticas y poéticas potencialmente asociadas con los errores de Entity Linking

### 9.1 Métrica y organización discursiva

El Carmen 61 se describe métricamente como estrofas de cuatro gliconios y un ferecracio; el 62 está en hexámetros dactílicos. Esta caracterización procede de fuentes editoriales, no de una escansión ejecutada en la auditoría. La edición de contraste de 62 distingue voces de jóvenes y doncellas, mientras el TXT experimental no contiene esas etiquetas de hablante. La organización coral/discursiva es un factor distinto del metro y de la sintaxis.

Fuentes: [introducción de UC Press, sección métrica, pp. 34–35 del PDF](https://content.ucpress.edu/chapters/10257.intro.pdf); [Merrill/Alpheios, Carmen 62](https://texts.alpheios.net/text/urn:cts:latinLit:phi0472.phi001.alpheios-text-lat1/passage/62); [Dickinson, 61](https://dcc.dickinson.edu/catullus/61) y [Dickinson, 62](https://dcc.dickinson.edu/catullus/62). Consultadas el 17/11/2026. No se consultó Wikidata externo ni se añadieron candidatos.

Se preserva la numeración del TXT local (línea física y ordinal no vacío). No se iguala automáticamente con los versos de una edición crítica: hay variantes, lagunas y particiones diferentes. Por ejemplo, el local 61 tiene Vinia Manilo donde Dickinson presenta Iunia Manlio; esto exige cotejo editorial y no una corrección automática del texto experimental.

### 9.2 Observaciones textuales y propuestas filológicas

| Mención / poema | Evidencia local | Hipótesis pendiente; no explicación causal verificada |
| --- | --- | --- |
| Heliconii, 61 | Collis o Heliconii / cultor | Relación genitiva y cabeza nominal entre versos; comprobar papel sintáctico. |
| Phrygium, 61 | ad Phrygium Venus / iudicem | Adjetivo y nombre separados por Venus y salto de verso; posible discontinuidad y referencia a París frente a región. |
| Telemacho / Penelopeo, 61 | matre Telemacho manet / fama Penelopeo | Relación de epíteto con el personaje; el QID de Penélope puede ser relacional, no una mención directa. |
| Oetaeos, 62 | Oetaeos ostendit Noctifer ignes | Lectura adjetival de ignes frente a colectivo Oetaei de la referencia; revisar tipo y relación. |
| Hymenaee / Hymen, ambos | Fórmulas con o/O e invocaciones repetidas | La alternativa canto nupcial frente a dios puede depender del contexto; la predicción permite verificar elección, no motivo interno. |
| Hespere / Hesperus, 62 | Hespere ... ignis; mutato ... nomine | Personificación, estrella y cambio de nombre dentro del discurso; no atribuir un error a vocativo sin controlar recuperación. |

Los ejemplos no son anotaciones sintácticas humanas definitivas. No hay parse de dependencias persistido que permita medir automáticamente longitud de arcos o cantidad de hipérbatos. Las distancias que sí se entregan son distancias literales a pistas propuestas, no distancias sintácticas. Las etiquetas potenciales se mantienen separadas de observaciones verificadas de repetición, texto, saltos de línea y ventanas.

### 9.3 Contexto efectivamente recibido

| Condición | Carmen 61 | Carmen 62 |
| --- | --- | --- |
| Poema completo | 42 | 19 |
| Span persistido y verificado | 17 | 3 |
| Ocurrencia no adjudicada | 40 | 19 |
| Con pista propuesta fuera de ventana | 0 | 1 |

El Excel conserva el contexto efectivo completo, el verso anclado solo si puede justificarse, todas las líneas posibles si hay ambigüedad, la pista propuesta, distancia entre bordes de caracteres/tokens aproximados y si esa pista queda dentro del payload. No se inventa el verso individual de una fila repetida sin offset. Un contexto de poema completo no puede ampliarse dentro del mismo poema; sí puede requerir marcadores de mención/verso en otra campaña, cuya utilidad no está probada aquí.

Pista fuera de ventana, sujeta a validación: GT-0344-b16dc699f804e338, 'Hesperus': [{"pista": "nomine", "inicio_pista": 1535, "distancia_bordes_caracteres": 157, "tokens_entre_bordes_aprox": 21, "dentro_contexto_efectivo": false, "certeza": "PISTA_PROPUESTA_NO_VALIDADA"}]. Mejor sistema acierta=True; errores en las cinco configuraciones=[].

El mejor sistema ya resuelve este caso. La pista externa permite proponer un control exploratorio de ventana, pero no demuestra una mejora recuperable ni que la limitación de ±150 haya causado el error de otro modelo.

### 9.4 Hipótesis verificables para una campaña futura

H1: parte del contraste 61/62 está concentrado en payloads formularios repetidos; verificar con tasas por grupo de payload y por referente antes de una inferencia nueva. H2: diferencias directo/reranking se asocian al recorte de alternativas o a cambios de orden/contexto, no necesariamente al metro; los estados y candidatos permiten distinguir exclusión y elección errónea. H3: los lemas problemáticos y las formas adjetivales afectan recuperación; revisar propuestas sin cambiar el gold de esta campaña. H4: marcadores de ocurrencia y versos podrían resolver ambigüedad de una mención repetida en poema completo; requiere diseño de prueba separado y referencia humana validada.

No se concluye que un metro cause más errores por comparar dos poemas. Tipos, NIL, tamaños, repetición, candidatos, top 5, referencia y formato del prompt son confusores explícitos. Las relaciones de sintaxis y discurso deben cotejarse filológicamente antes de codificarlas como variables explicativas.

## 10. Limitaciones y próximos pasos concretos

Prioridad 1: validar manualmente las filas 61/62, NIL, múltiples y lecturas adjetivales, preservando la referencia operativa. Prioridad 2: adjudicar offsets de formas repetidas con una edición fijada. Prioridad 3: estudiar rendimiento por referentes únicos y grupos de payload además de micro por mención. Prioridad 4: diseñar recuperación ampliada y un experimento de permutación de shortlist, sin mezclarlos con este archivo congelado. Prioridad 5: calibrar cascada en datos separados y registrar las versiones exactas de modelos, parser y pesos.

Los análisis se limitan a evidencia persistida. No se atribuyen intenciones internas al decisor; una selección de QID demuestra la salida, no una cadena de razonamiento. Las métricas por tipo son descriptivas y no se presentan como prueba causal. Los indicadores de referencia cubren calidad estructural y candidatos disponibles, no una validación de todas las identidades Wikidata.

## 11. Entregables, trazabilidad y reproducción

| Archivo | Contenido |
| --- | --- |
| auditoria_carmen_61_62.xlsx | 81 menciones; 2.511 decisiones de las 31 variantes; candidatos y rankings; controles. |
| descomposicion_errores.csv | 690 filas con categorías exclusivas ON/OFF y salida errónea separada. |
| auditoria_referencia.xlsx | 690 anotaciones originales/operativas, indicadores y campos vacíos de validación humana. |
| casos_prioritarios_revision.csv | IDs únicos y prioridades; señales superpuestas sin duplicar filas. |
| analisis_linguistico_carmen_61_62.xlsx | 81 filas lingüísticas, versos, contexto, pistas, distancias y todas las decisiones; confusores. |
| estadisticas_desempeno.csv | Cinco sistemas: global, tipo, subgrupos y poema, ON/OFF; recalls ordenados y exactitudes condicionales. |
| recuentos_etapas.csv | Categorías disjuntas por tipo, poema y subgrupos, ON/OFF. |
| control_integridad.csv / manifiesto_predicciones.csv | Verificaciones y rutas/hashes de las 5.556 predicciones originales. |
| evidencia/ | Copias de lectura y código consultado; fuentes.json documenta archivos y hashes. |
| scripts/ y tests/ | Captura, análisis y pruebas reproducibles; sin commit ni push. |

Reproducir sin acceso a modelos: python scripts/auditar.py --out RUTA_AUDITORIA. Para reconstruir las copias de lectura: capturar_evidencia.py --project RAIZ_DRIVE --repo REPOSITORIO --out RUTA_AUDITORIA. La captura solo lee las fuentes y verifica igualdad si una copia ya existe; se debe usar una carpeta nueva si las fuentes cambiaron.
