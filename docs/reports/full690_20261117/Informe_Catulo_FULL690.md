## Catulo · Entity Linking
Informe completo de la campaña FULL 690

Metodología, modelos heredados, híbridos, ablaciones y evaluación estadística

| Campaña | Estado comprobado |
| --- | --- |
| Identificador | full690_246b9b34c6 |
| Fecha del informe | 17 de noviembre de 2026 |
| Referencia | Auditoría IA aceptada por el usuario; no es gold humano independiente |
| Volumen | 690 menciones, 108 poemas, 31 variantes y 93 combinaciones variante/orden |
| Predicciones previstas | 64.170; informe de completitud: True |
| Modelos ejecutados | LaBSE/histórico; Kev 0.8B/4B/9B; cuatro Laya/Vega; GPT Luna |
| Modelos excluidos | GPT Sol y Kev-27B no forman parte de esta ejecución |

Orden de lectura: primero se definen datos, términos y combinaciones; después las métricas, los resultados y las pruebas estadísticas. Los anexos contienen las 93 combinaciones, resultados por poema y trazabilidad de fuentes.

Los resultados describen esta implementación y este conjunto acotado. No son una reproducción integral del artículo anterior ni una validación independiente de las recomendaciones de la auditoría.

## Índice de secciones

El índice y los marcadores del PDF permiten navegar a las definiciones, tablas y anexos. Las definiciones y el protocolo preceden a la presentación de resultados.

## 1. Glosario previo a las métricas

### Mención

Ocurrencia textual que se desea enlazar. El experimento recibe las 690 menciones del conjunto; no exige que el modelo de EL las detecte primero.

### QID

Identificador de una entidad Wikidata. El sistema debe seleccionar un QID de la lista proporcionada o una salida especial.

### Candidatos congelados / snapshot

Lista recuperada y enriquecida una vez para cada mención. Los modelos comparados usan ese mismo conjunto; la referencia no se inyecta para agregar el QID correcto.

### Scorer o ranker

Componente que asigna puntajes y ordena candidatos. Un puntaje de LaBSE no es una probabilidad calibrada de acierto.

### LaBSE

Codificador semántico que representa textos mediante vectores. En este pipeline su similitud se combina con tipo, léxico y heurísticas; no es el único componente del score.

### Directo

Kev, Laya o Luna elige entre hasta 15 candidatos del snapshot, sin preselección por LaBSE. Sigue dependiendo del recuperador común; no es búsqueda libre en Wikidata.

### Reranking / reclasificación

LaBSE ordena el conjunto; el segundo modelo decide sobre sus cinco mejores candidatos. No se promedian puntajes: se sustituye la decisión final.

### Cascada

LaBSE decide primero. Se deriva al segundo modelo si no hay ranking, si el primer score es menor que 0,30 o si la diferencia entre primero y segundo es menor que 0,05. La derivación usa el top 5; los casos restantes mantienen la decisión de LaBSE.

### Híbrido

Composición de componentes diferentes: aquí, preselección o decisión de LaBSE seguida, cuando corresponde, por Kev, Laya o Luna. No implica entrenamiento conjunto ni ensamble por votación.

## 2. Orden, NIL, fallback y ablación

### Original

Orden que conserva la recuperación/enriquecimiento del snapshot. No significa orden correcto ni orden de los QID de referencia.

### Reverse / inverso

Invierte la lista de candidatos del snapshot. Mantiene los mismos candidatos y permite explorar sesgo de posición.

### Shuffle / mezclado

Permutación reproducible con semilla 20261116. Se crea un generador nuevo por lista; no son múltiples semillas independientes. Cambia el orden, no el conjunto.

### Límite de esta prueba de orden

En reranking y en la rama delegada de cascada el segundo modelo recibe el top 5 reordenado por LaBSE. Por ello, original/reverse/shuffle pueden terminar generando exactamente el mismo prompt. Cero cambios allí no prueba ausencia de sesgo posicional del segundo modelo.

### NIL

Según la política del usuario: una fila sin QID original se considera NIL. La salida NIL representa ausencia de referente Wikidata; en este experimento esa ausencia procede de la política de referencia, no de una comprobación exhaustiva de Wikidata.

### NO_CANDIDATE

Ningún candidato listado corresponde a la mención. Puede existir un QID fuera de la lista. No equivale a NIL y no cuenta como acierto en una fila NIL.

### ABSTAIN / abstención

LaBSE no enlaza porque su score está por debajo de 0,30. LINKED significa que se produjo un QID, no que ese QID sea correcto.

### Fallback geográfico

Aceptación de un QID relacionado geográficamente cuando lo permite la referencia derivada. Ejemplo conceptual: un lugar asociado a un gentilicio no es necesariamente el referente exacto de ese gentilicio.

### Ablación

Desactivar una señal de LaBSE manteniendo las restantes. Aquí no se reentrena el modelo, no se renormalizan pesos y no se recalibra el umbral. La caída puede incluir más abstenciones además de cambios de orden.

## 3. Datos y construcción de la referencia

Fuente: hoja Curacion del Excel Auditoria_GT_Catulo_SADIO_IA_trazable_2026-11-05.xlsx. Se preserva el archivo fuente y se deriva un registro por fila con ID estable. Los 690 registros corresponden a 108 poemas. El nombre dummy_full designa el conjunto de prueba completo; sus textos y modelos son reales, no inferencia simulada.

| Característica | Cantidad | Interpretación |
| --- | --- | --- |
| Menciones totales | 690 | Unidad principal de evaluación |
| Casos no NIL | 579 | Admiten QID de referencia |
| NIL por política | 111 | QID original vacío |
| QID originales múltiples | 35 | 16 resueltos por propuesta IA; 19 conservan alternativas any-of |
| Gentilicios | 29 | Subgrupo morfológico |
| Adjetivos geográficos | 37 | Subgrupo morfológico |
| Fallback admisible | 70 | No todos son objetivos exclusivamente relacionados |
| Solo objetivo geográfico relacionado | 43 | Excluidos del denominador exacto sin fallback |
| Propuesta IA explícita aceptada | 560 | Regla principal en filas no NIL |

Prioridad de reglas: si el QID original está vacío, la fila es NIL incluso si otra columna sugiere candidatos. En las restantes, se acepta la propuesta IA explícita si existe; de lo contrario se retienen los QID originales. Para alternativas múltiples basta coincidir con uno de los QID admitidos (any-of); no se afirma que esos QID sean equivalentes.

La política se identifica como USER_ACCEPTED_AI_AUDIT_V1 y human_validation_claimed=false. No hay una separación de entrenamiento/desarrollo/test ni ajuste supervisado dentro de esta campaña. La auditoría aceptada tiene posible error y dependencia del juicio de IA; los resultados miden concordancia con ella.

Los subgrupos pueden solaparse: no deben sumarse para reconstruir 690. El análisis sin múltiples excluye las 35 filas originalmente multivaluadas, aunque algunas hayan quedado resueltas por la propuesta IA.

## 4. Pipeline común: textos, candidatos y controles

| Etapa | Operación | Salida |
| --- | --- | --- |
| 1. Texto y contexto | Leer el poema de Catulo; verificar offsets frente al texto literal | Ventana ±150 caracteres cuando hay span verificable; si no, poema completo |
| 2. Lema y formas | LatinCy sobre la mención; superficie, lema, raíz heurística y variantes u/v, ae/e | Consultas reproducibles a Wikidata |
| 3. Recuperación | MediaWiki wbsearchentities en latín e inglés; deduplicación y límite 15 | Lista candidata inicial |
| 4. Enriquecimiento | SPARQL: etiqueta, descripción, alias, P31, nacimiento y muerte disponibles | Snapshot compartido por todos los modelos |
| 5. Puntaje primario | Histórico adaptado / LaBSE y cinco ablaciones | Ranking y umbral de abstención |
| 6. Segundo decisor | Directo, reranking o cascada por familia de modelos | QID / NIL / NO_CANDIDATE |
| 7. Persistencia | JSON por mención, variante y orden; ledger API y caché de respuestas | Reanudación sin repetir las salidas guardadas |
| 8. Evaluación | Referencia de auditoría aplicada solo después de las decisiones | Métricas y pruebas sobre predicciones guardadas |

El tipo de entidad proporcionado al EL procede de tipo_normalizado/type_original del conjunto, y no de una predicción NER fresca. Se evalúa EL con menciones y tipos dados. La evaluación NER separada no se encadena aquí para producir una métrica end-to-end.

La búsqueda se detiene al acumular al menos 15 QID y conserva los primeros 15; formas posteriores pueden no consultarse. El enriquecimiento conserva solo candidatos con información válida recuperada. Una búsqueda por formas latinas puede fallar en epítetos, gentilicios o variantes no cubiertas. Los snapshots impiden que una consulta posterior a Wikidata cambie la comparación entre modelos.

## 5. Modelos heredados y puntuación de LaBSE

Histórico adaptado: se extraen mediante AST la clase EntityRanker y sus constantes desde la copia del notebook histórico. Se conecta ese scorer a los vectores LaBSE, menciones, contexto y candidatos de esta campaña. No se vuelve a ejecutar todo el notebook anterior ni se usan aquí sus consultas históricas originales. La comparación controla los insumos actuales; no reproduce integralmente los resultados publicados.

LaBSE completo: implementación modular de las cinco señales del scorer. La fórmula ejecutada es:

score = 0,45 × similitud semántica + 0,25 × compatibilidad de tipo + 0,15 × similitud léxica + 0,05 × bonus latino + bonus histórico

| Señal | Definición ejecutada |
| --- | --- |
| Semántica | Producto de vectores normalizados de «mención . contexto» y «etiqueta : descripción». |
| Tipo | Coincidencia de P31 con el conjunto esperado para PERSON/LOC/NORP; valores heurísticos para información ausente o incompatible. |
| Léxico | RapidFuzz token_sort_ratio sobre superficie/lema contra etiqueta y alias; los alias pueden recibir factor 1,05. |
| Latino | Fracción de marcadores léxicos latinos en la descripción, saturada al alcanzar tres. |
| Historia | Solapamiento de nacimiento/muerte con la época de Catulo (−84 a −54). Sin fechas completas, 0; sin solapamiento, −0,2; con solapamiento, hasta +0,3. |

LaBSE guarda como máximo 10 candidatos tras calcular puntajes para el conjunto; el scorer histórico conserva su ranking completo, hasta 15. Ambos enlazan el primero si score ≥0,30, y no producen NIL explícito. Esto limita su comparación con decisores que sí pueden acertar los 111 NIL.

No hay suma de probabilidades entre LaBSE y el segundo modelo. Los scores de LaBSE se usan para ordenar y decidir la ruta; los decisores reciben etiquetas/descripciones y contexto, sin los scores numéricos ni los QID gold.

## 6. Cómo se combinan Kev, Laya/Vega y Luna

| Familia | Configuración ejecutada | Combinaciones |
| --- | --- | --- |
| Kev | jaredpalmer/kev-0.8b, kev-4b, kev-9b @v1.0; servidor local SystemOne | 3 tamaños × 3 modos × 3 órdenes = 27 |
| Laya inglés | convaiinnovations/laya, subcarpeta por defecto | 3 modos × 3 órdenes = 9 |
| Laya multilingüe | Mismo repositorio, subcarpeta multilingual | 9 |
| Laya Typed | Mismo repositorio, subcarpeta typed-decisions | 9 |
| Laya/Vega 4B | laya.load(vegaml='4b', device='cuda') | 9 |
| GPT Luna | gpt-6-luna; Responses API; reasoning low; salida JSON restringida | 9 |
| Primarios | Histórico, LaBSE y cinco ablaciones | 7 × 3 órdenes = 21 |

Total: 21 + 27 + 36 + 9 = 93 combinaciones. Cada una produce 690 decisiones: 64.170 archivos previstos. Vega 4B es otro backbone usado a través de Laya, no un quinto modelo ni una versión más grande del encoder multilingüe. Sol y Kev-27B fueron excluidos por selección final de coste y hardware.

Ejemplo de cascada: si LaBSE asigna 0,62 y 0,49 a sus dos mejores candidatos, conserva el primero; si asigna 0,41 y 0,39, deriva al segundo modelo porque el margen 0,02 es menor que 0,05. Si solo hay un candidato, el margen se trata como infinito y la derivación depende del score o de la ausencia de ranking.

El precálculo registra 1185 derivaciones sobre 2070 pares mención/orden (57,2%) para la cascada de cada segundo modelo. Los otros 885 conservan LaBSE. Son rutas lógicas, no llamadas únicas: payloads idénticos pueden reutilizar caché.

El payload común contiene poema, mención, tipo y contexto, más las alternativas con QID, etiqueta y descripción. Se agregan NIL y NO_CANDIDATE como opciones diferentes. La instrucción general textual menciona QID/NO_CANDIDATE y la definición de NIL está en su alternativa; esa formulación debe revisarse en una futura auditoría de prompts.

Laya encoders usa max_len=8192 y rechaza truncamiento si el backend lo informa. Esto no constituye una auditoría independiente de todas las ventanas internas. Las probabilidades reportadas por estos modelos no se consideran calibradas sobre Catulo.

## 7. Métricas y estadística: cómo leer los resultados

### Exactitud / accuracy

Aciertos dividido por filas evaluables con salida. En NIL solo acierta la salida NIL; en no NIL debe coincidir con un QID aceptado. Se informan solicitados, evaluables, completados y faltantes para que una cohorte parcial no parezca completa.

### Fallback ON y OFF

ON usa accepted_qids y evalúa las 690 filas. OFF usa exact_qids: 43 filas con solo objetivo relacionado quedan fuera, por lo que el denominador es 647. Una subida porcentual OFF no demuestra que retirar fallback mejoró el sistema: cambió el conjunto evaluable.

### Recall de candidatos @1/5/10/15

Fracción de casos no NIL cuyo QID aceptado aparece en los primeros k elementos del snapshot. Este indicador se refiere al orden de recuperación entregado al evaluador, no al top k reclasificado por LaBSE. @15 cubre el conjunto completo; los otros valores cambian al permutarlo.

### MRR

Media del recíproco de la posición del primer QID aceptado en el ranking guardado; 0 si no está. Solo en no NIL y modelos que guardan ranking. No se imputa MRR a decisores de elección única; «—» significa no calculable, no cero.

### Cobertura y abstención

Cobertura = proporción LINKED. Abstención = ABSTAIN o NO_CANDIDATE. NIL es una tercera salida: por ello cobertura + abstención puede ser menor que 100%. Cobertura alta no garantiza exactitud.

### NIL P/R/F1

Precisión: NIL correctos entre todos los NIL predichos. Recall: NIL correctos entre los 111 NIL de referencia. F1: media armónica. Si una tasa no está definida, el evaluador puede guardar null y se presenta «—».

### Bootstrap por poema

1.000 remuestreos con reemplazo de los 108 poemas, semilla fija 20261116. En cada remuestreo se calcula exactitud micro ponderada por menciones. Se informa intervalo percentil 95%; no es un intervalo de la diferencia entre modelos.

### McNemar y multiplicidad

Prueba exacta bilateral sobre aciertos discordantes del modelo y LaBSE, orden original y fallback ON. Ganados/perdidos son casos que cambian acierto/error. El informe agrega ajuste Holm para las 30 comparaciones contra LaBSE. Sigue siendo exploratorio: selección posterior, referencia IA y correlación intrapoema; McNemar por mención no modela esa correlación.

## 8. Resultados globales: orden original, fallback ON

Todas las filas siguientes tienen 690 resultados y cero faltantes. La tabla mantiene una única condición común; no selecciona a posteriori el mejor orden de cada modelo.

| Variante | Aciertos | Exactitud | Δ vs LaBSE (pp) | Cobertura | MRR |
| --- | --- | --- | --- | --- | --- |
| Luna · reranking | 310 | 44,9% | +15.7 | 63,9% | — |
| Luna · directo | 291 | 42,2% | +12.9 | 67,7% | — |
| Kev-9b · directo | 281 | 40,7% | +11.4 | 63,5% | — |
| Kev-9b · reranking | 251 | 36,4% | +7.1 | 60,7% | — |
| Luna · cascada | 246 | 35,7% | +6.4 | 74,6% | — |
| Kev-4b · directo | 240 | 34,8% | +5.5 | 58,7% | — |
| Kev-4b · reranking | 223 | 32,3% | +3.0 | 55,9% | — |
| Kev-9b · cascada | 219 | 31,7% | +2.5 | 73,5% | — |
| LaBSE sin historia | 211 | 30,6% | +1.3 | 93,6% | 0,453 |
| Histórico adaptado | 202 | 29,3% | +0.0 | 93,0% | 0,444 |
| LaBSE completo | 202 | 29,3% | +0.0 | 93,0% | 0,443 |
| LaBSE sin bonus latino | 201 | 29,1% | -0.1 | 91,7% | 0,441 |
| Kev-4b · cascada | 199 | 28,8% | -0.4 | 69,7% | — |
| LaBSE sin léxico | 184 | 26,7% | -2.6 | 60,4% | 0,435 |
| Laya Typed · cascada | 164 | 23,8% | -5.5 | 67,0% | — |
| Kev-0.8b · cascada | 154 | 22,3% | -7.0 | 73,5% | — |
| Kev-0.8b · directo | 152 | 22,0% | -7.2 | 65,1% | — |
| Kev-0.8b · reranking | 143 | 20,7% | -8.6 | 59,1% | — |
| Laya multilingüe · cascada | 143 | 20,7% | -8.6 | 84,6% | — |
| LaBSE sin embedding | 141 | 20,4% | -8.8 | 60,9% | 0,390 |
| Laya/Vega 4B · cascada | 133 | 19,3% | -10.0 | 55,8% | — |
| Laya inglés · cascada | 113 | 16,4% | -12.9 | 44,8% | — |
| Laya Typed · reranking | 99 | 14,3% | -14.9 | 46,4% | — |
| Laya/Vega 4B · reranking | 95 | 13,8% | -15.5 | 30,7% | — |
| Laya/Vega 4B · directo | 89 | 12,9% | -16.4 | 54,9% | — |
| LaBSE sin tipo | 84 | 12,2% | -17.1 | 55,2% | 0,314 |
| Laya multilingüe · directo | 57 | 8,3% | -21.0 | 86,1% | — |
| Laya Typed · directo | 57 | 8,3% | -21.0 | 69,1% | — |
| Laya multilingüe · reranking | 55 | 8,0% | -21.3 | 79,7% | — |
| Laya inglés · directo | 8 | 1,2% | -28.1 | 8,1% | — |
| Laya inglés · reranking | 5 | 0,7% | -28.6 | 3,2% | — |

«Histórico adaptado» y LaBSE completo coinciden en aciertos, pero no necesariamente en todos los puntajes ni rankings; sus MRR son ligeramente diferentes. Las comparaciones entre familias incluyen diferencias de capacidad para emitir NIL y de candidatos disponibles en directo/top 5.

## 9. Comparación visual e interpretación principal

Barras: exactitud puntual. Segmentos: IC95% bootstrap por poema. La superposición de intervalos no sustituye una prueba pareada.

LaBSE → Luna en reranking logra 310/690 (44,9%), frente a 202/690 (29,3%) de LaBSE: +108 aciertos y +15,7 puntos porcentuales. Respecto del baseline gana 146 casos y pierde 38. El IC95% del mejor sistema es 39,8–50,0%; el de LaBSE es 20,1–38,5%.

De los 108 aciertos netos adicionales de Luna reranking, 41 proceden de NIL acertados y 67 de casos no NIL. La mejora, por tanto, no se explica solo por incorporar la opción NIL. En no NIL pasa de 202/579 a 269/579; aun así, el techo del recuperador sigue siendo bajo.

Luna directo obtiene 291/690 y Kev-9B directo 281/690. La cascada Luna baja a 246/690 porque conserva parte de las decisiones de LaBSE. Esto sugiere que los umbrales actuales dejan sin revisar errores del primario; no demuestra que toda cascada sea inferior. Los umbrales no se optimizaron en un conjunto de desarrollo separado.

## 10. Ablaciones de LaBSE y pruebas pareadas

| Señal retirada | Aciertos | Exactitud | Δ (pp) | MRR | Gana / pierde | p exacta | p Holm (30) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| embedding | 141 | 20,4% | -8.84 | 0,390 | 7 / 68 | 1.2e-13 | 2e-12 |
| tipo | 84 | 12,2% | -17.10 | 0,314 | 9 / 127 | 8.3e-28 | 2.3e-26 |
| léxico | 184 | 26,7% | -2.61 | 0,435 | 19 / 37 | 0.022 | 0.16 |
| bonus latino | 201 | 29,1% | -0.14 | 0,441 | 3 / 4 | 1 | 1 |
| historia | 211 | 30,6% | +1.30 | 0,453 | 23 / 14 | 0.19 | 0.75 |

Ablación de una señal por vez, pesos restantes y umbral 0,30 fijos.

Quitar el tipo provoca la mayor caída: −17,1 pp; quitar embedding: −8,8 pp. La señal léxica aporta una diferencia menor (−2,6 pp al retirarla), cuya p sin corregir no debe confundirse con evidencia tras corrección múltiple. El bonus latino cambia apenas un acierto neto. Quitar historia mejora 9 aciertos (+1,3 pp), pero p=0,188 sin corregir: no hay evidencia suficiente para concluir una mejora consistente.

Estos resultados no identifican contribuciones causales aisladas de representación: al retirar una señal se reduce o cambia la escala del score y la frecuencia de abstención. Para una comparación de calidad de ranking deben leerse también los MRR; para separar calibración y ranking haría falta recalibrar umbrales en desarrollo y evaluar luego en datos reservados.

## 11. Todas las familias: directo frente a híbridos

| Segundo modelo | Directo | Reranking | Cascada | Mejor modo original |
| --- | --- | --- | --- | --- |
| Kev-0.8b | 22,0% | 20,7% | 22,3% | cascade |
| Kev-4b | 34,8% | 32,3% | 28,8% | direct |
| Kev-9b | 40,7% | 36,4% | 31,7% | direct |
| Laya inglés | 1,2% | 0,7% | 16,4% | cascade |
| Laya multilingüe | 8,3% | 8,0% | 20,7% | cascade |
| Laya Typed | 8,3% | 14,3% | 23,8% | cascade |
| Laya/Vega 4B | 12,9% | 13,8% | 19,3% | cascade |
| Luna | 42,2% | 44,9% | 35,7% | rerank |

Comparación de los ocho decisores con idéntica referencia y orden original.

Kev mejora de tamaño en el modo directo: 0.8B 22,0%, 4B 34,8%, 9B 40,7%. Ese patrón describe esta tarea y no es una ley de escalado. Para Kev-9B, el recorte al top 5 reduce exactitud respecto del conjunto directo; para Luna, la preselección ayuda. La utilidad del híbrido depende de la interacción entre recuperador, ranker y decisor.

Laya/Vega: ninguna variante original supera LaBSE. El mejor resultado es Typed en cascada (23,8%); parte de ese resultado procede de decisiones conservadas del primario. Los resultados muy bajos de English y la alta sensibilidad del multilingüe requieren auditar compatibilidad de checkpoint, payload, idioma y respuestas antes de atribuir la diferencia solo a la capacidad intrínseca de los modelos.

## 12. Sensibilidad al orden de candidatos

| Variante | Original | Inverso | Shuffle | Cambios inverso | Cambios shuffle |
| --- | --- | --- | --- | --- | --- |
| Luna · reranking | 44,9% | 44,9% | 44,9% | 0 | 0 |
| Luna · directo | 42,2% | 44,1% | 43,6% | 127 | 122 |
| Kev-9b · directo | 40,7% | 34,8% | 40,3% | 208 | 137 |
| Kev-9b · reranking | 36,4% | 36,4% | 36,4% | 0 | 0 |
| Luna · cascada | 35,7% | 35,7% | 35,7% | 0 | 0 |
| Kev-4b · directo | 34,8% | 33,9% | 34,9% | 175 | 161 |
| Kev-4b · reranking | 32,3% | 32,3% | 32,3% | 0 | 0 |
| Kev-9b · cascada | 31,7% | 31,7% | 31,7% | 0 | 0 |
| LaBSE sin historia | 30,6% | 30,6% | 30,6% | 0 | 0 |
| Histórico adaptado | 29,3% | 29,3% | 29,3% | 0 | 0 |
| LaBSE completo | 29,3% | 29,3% | 29,3% | 0 | 0 |
| LaBSE sin bonus latino | 29,1% | 29,1% | 29,1% | 0 | 0 |
| Kev-4b · cascada | 28,8% | 28,8% | 28,8% | 0 | 0 |
| LaBSE sin léxico | 26,7% | 26,7% | 26,7% | 0 | 0 |
| Laya Typed · cascada | 23,8% | 23,8% | 23,8% | 0 | 0 |
| Kev-0.8b · cascada | 22,3% | 22,3% | 22,3% | 0 | 0 |
| Kev-0.8b · directo | 22,0% | 29,4% | 29,0% | 269 | 262 |
| Kev-0.8b · reranking | 20,7% | 20,7% | 20,7% | 0 | 0 |
| Laya multilingüe · cascada | 20,7% | 20,7% | 20,7% | 0 | 0 |
| LaBSE sin embedding | 20,4% | 17,7% | 20,1% | 40 | 12 |
| Laya/Vega 4B · cascada | 19,3% | 19,3% | 19,3% | 0 | 0 |
| Laya inglés · cascada | 16,4% | 16,4% | 16,4% | 0 | 0 |
| Laya Typed · reranking | 14,3% | 14,3% | 14,3% | 3 | 1 |
| Laya/Vega 4B · reranking | 13,8% | 13,8% | 13,8% | 0 | 0 |
| Laya/Vega 4B · directo | 12,9% | 10,3% | 10,6% | 351 | 326 |
| LaBSE sin tipo | 12,2% | 12,2% | 12,2% | 0 | 0 |
| Laya multilingüe · directo | 8,3% | 8,0% | 6,5% | 588 | 558 |
| Laya Typed · directo | 8,3% | 6,8% | 6,7% | 397 | 396 |
| Laya multilingüe · reranking | 8,0% | 8,0% | 8,0% | 1 | 1 |
| Laya inglés · directo | 1,2% | 0,6% | 0,6% | 114 | 88 |
| Laya inglés · reranking | 0,7% | 0,7% | 0,7% | 0 | 0 |

Un cambio compara el par (QID, estado) con original: no cuenta cambios de confianza o explicación si la decisión final permanece igual. Que la exactitud cambie poco no implica estabilidad de las decisiones individuales.

Kev-9B directo baja de 281 a 240 aciertos al invertir candidatos y cambia 208 decisiones; con shuffle obtiene 278 aciertos y cambia 137. Luna directo obtiene 291/304/301 aciertos (original/inverso/shuffle) y cambia 127/122 decisiones. Laya multilingüe directo cambia 588/558 decisiones, aun con exactitudes bajas en todos los órdenes.

En reranking y cascada delegada, LaBSE ordena la shortlist. Los ceros no prueban ausencia de sesgo del segundo modelo: hay que permutar el top 5 después de ordenarlo, manteniendo sus miembros.

## 13. Subgrupos y comportamiento NIL

| Variante | Todos | No NIL | NIL | Gentilicios | Adj. geográficos | Múltiples |
| --- | --- | --- | --- | --- | --- | --- |
| LaBSE completo | 202/690 (29,3%) | 202/579 (34,9%) | 0/111 (0,0%) | 3/29 (10,3%) | 2/37 (5,4%) | 3/35 (8,6%) |
| Luna · reranking | 310/690 (44,9%) | 269/579 (46,5%) | 41/111 (36,9%) | 3/29 (10,3%) | 5/37 (13,5%) | 21/35 (60,0%) |
| Luna · directo | 291/690 (42,2%) | 251/579 (43,4%) | 40/111 (36,0%) | 2/29 (6,9%) | 6/37 (16,2%) | 17/35 (48,6%) |
| Luna · cascada | 246/690 (35,7%) | 222/579 (38,3%) | 24/111 (21,6%) | 3/29 (10,3%) | 6/37 (16,2%) | 5/35 (14,3%) |
| Kev-9b · directo | 281/690 (40,7%) | 279/579 (48,2%) | 2/111 (1,8%) | 1/29 (3,4%) | 6/37 (16,2%) | 22/35 (62,9%) |
| Laya Typed · cascada | 164/690 (23,8%) | 151/579 (26,1%) | 13/111 (11,7%) | 3/29 (10,3%) | 2/37 (5,4%) | 2/35 (5,7%) |

Luna reranking solo acierta 3/29 gentilicios y 5/37 adjetivos geográficos. En los casos no NIL de esos subgrupos, la recuperación @15 es aproximadamente 24%: gran parte del problema aparece antes del decisor. No conviene interpretar todos los errores como incapacidad de comprender el contexto latino.

| Variante | Precisión NIL | Recall NIL | F1 NIL | NIL correctos |
| --- | --- | --- | --- | --- |
| LaBSE completo | — | 0,0% | — | 0 |
| Luna · reranking | 69,5% | 36,9% | 48,2% | 41 |
| Luna · directo | 60,6% | 36,0% | 45,2% | 40 |
| Luna · cascada | 68,6% | 21,6% | 32,9% | 24 |
| Kev-9b · directo | 18,2% | 1,8% | 3,3% | 2 |
| Laya Typed · cascada | 14,1% | 11,7% | 12,8% | 13 |

Luna reranking acierta 41 de los 111 NIL: recall 36,9%, precisión 69,5% y F1 48,2%. LaBSE no emite NIL y por ello su recall NIL es cero. Kev-9B directo acierta 2/111 NIL: su fortaleza relativa está en filas enlazables, no en detección de ausencia de referente.

Las categorías NIL y NO_CANDIDATE son conceptualmente distintas, pero los modelos ven una lista finita y no realizan una búsqueda exhaustiva de Wikidata al decidir. Esa separación es una decisión de evaluación que debe auditarse con ejemplos humanos antes de convertirla en una afirmación sobre inexistencia de entidades.

## 14. Fallback y exclusión de QID múltiples

| Variante | ON, 690 filas | OFF, 647 filas | ON sin múltiples, 655 | OFF sin múltiples, 612 |
| --- | --- | --- | --- | --- |
| Luna · reranking | 310/690 (44,9%) | 304/647 (47,0%) | 289/655 (44,1%) | 283/612 (46,2%) |
| Luna · directo | 291/690 (42,2%) | 286/647 (44,2%) | 274/655 (41,8%) | 269/612 (44,0%) |
| Kev-9b · directo | 281/690 (40,7%) | 275/647 (42,5%) | 259/655 (39,5%) | 253/612 (41,3%) |
| Kev-9b · reranking | 251/690 (36,4%) | 246/647 (38,0%) | 235/655 (35,9%) | 230/612 (37,6%) |
| Luna · cascada | 246/690 (35,7%) | 239/647 (36,9%) | 241/655 (36,8%) | 234/612 (38,2%) |
| Kev-4b · directo | 240/690 (34,8%) | 239/647 (36,9%) | 215/655 (32,8%) | 214/612 (35,0%) |
| Kev-4b · reranking | 223/690 (32,3%) | 219/647 (33,8%) | 203/655 (31,0%) | 199/612 (32,5%) |
| Kev-9b · cascada | 219/690 (31,7%) | 213/647 (32,9%) | 216/655 (33,0%) | 210/612 (34,3%) |
| LaBSE sin historia | 211/690 (30,6%) | 208/647 (32,1%) | 190/655 (29,0%) | 187/612 (30,6%) |
| Histórico adaptado | 202/690 (29,3%) | 199/647 (30,8%) | 199/655 (30,4%) | 196/612 (32,0%) |
| LaBSE completo | 202/690 (29,3%) | 199/647 (30,8%) | 199/655 (30,4%) | 196/612 (32,0%) |
| LaBSE sin bonus latino | 201/690 (29,1%) | 198/647 (30,6%) | 199/655 (30,4%) | 196/612 (32,0%) |
| Kev-4b · cascada | 199/690 (28,8%) | 195/647 (30,1%) | 196/655 (29,9%) | 192/612 (31,4%) |
| LaBSE sin léxico | 184/690 (26,7%) | 182/647 (28,1%) | 182/655 (27,8%) | 180/612 (29,4%) |
| Laya Typed · cascada | 164/690 (23,8%) | 162/647 (25,0%) | 162/655 (24,7%) | 160/612 (26,1%) |
| Kev-0.8b · cascada | 154/690 (22,3%) | 152/647 (23,5%) | 153/655 (23,4%) | 151/612 (24,7%) |
| Kev-0.8b · directo | 152/690 (22,0%) | 150/647 (23,2%) | 138/655 (21,1%) | 136/612 (22,2%) |
| Kev-0.8b · reranking | 143/690 (20,7%) | 141/647 (21,8%) | 129/655 (19,7%) | 127/612 (20,8%) |
| Laya multilingüe · cascada | 143/690 (20,7%) | 140/647 (21,6%) | 140/655 (21,4%) | 137/612 (22,4%) |
| LaBSE sin embedding | 141/690 (20,4%) | 139/647 (21,5%) | 138/655 (21,1%) | 136/612 (22,2%) |
| Laya/Vega 4B · cascada | 133/690 (19,3%) | 130/647 (20,1%) | 132/655 (20,2%) | 129/612 (21,1%) |
| Laya inglés · cascada | 113/690 (16,4%) | 111/647 (17,2%) | 113/655 (17,3%) | 111/612 (18,1%) |
| Laya Typed · reranking | 99/690 (14,3%) | 99/647 (15,3%) | 85/655 (13,0%) | 85/612 (13,9%) |
| Laya/Vega 4B · reranking | 95/690 (13,8%) | 93/647 (14,4%) | 78/655 (11,9%) | 76/612 (12,4%) |
| Laya/Vega 4B · directo | 89/690 (12,9%) | 87/647 (13,4%) | 80/655 (12,2%) | 78/612 (12,7%) |
| LaBSE sin tipo | 84/690 (12,2%) | 82/647 (12,7%) | 82/655 (12,5%) | 80/612 (13,1%) |
| Laya multilingüe · directo | 57/690 (8,3%) | 55/647 (8,5%) | 57/655 (8,7%) | 55/612 (9,0%) |
| Laya Typed · directo | 57/690 (8,3%) | 57/647 (8,8%) | 42/655 (6,4%) | 42/612 (6,9%) |
| Laya multilingüe · reranking | 55/690 (8,0%) | 53/647 (8,2%) | 52/655 (7,9%) | 50/612 (8,2%) |
| Laya inglés · directo | 8/690 (1,2%) | 8/647 (1,2%) | 7/655 (1,1%) | 7/612 (1,1%) |
| Laya inglés · reranking | 5/690 (0,7%) | 5/647 (0,8%) | 2/655 (0,3%) | 2/612 (0,3%) |

Luna reranking: 310/690 con fallback, 304/647 en referencia exacta. La tasa sube de 44,9% a 47,0% porque se excluyen 43 filas difíciles y cambian los objetivos admitidos; no se modificaron predicciones. La tabla permite distinguir esta sensibilidad de una mejora real del modelo.

## 15. Recuperación, ranking y límites alcanzables

| Indicador sobre 579 no NIL | Resultado |
| --- | --- |
| Recall de candidatos @1 | 21,8% |
| Recall de candidatos @5 | 42,5% |
| Recall de candidatos @10 | 55,3% |
| Recall de candidatos @15 | 58,9% |

El conjunto completo incluye un QID aceptado en 341/579 casos no NIL; en 238 no lo incluye. Incluso un selector perfecto sobre esos candidatos, acertando además los 111 NIL, tendría una cota de 452/690 = 65,5%. Esta es una cota ideal bajo esta referencia y estos snapshots, no una predicción de desempeño alcanzable ni una cota del pipeline con mejor recuperación.

El reranking trabaja con cinco candidatos elegidos por score. El Recall@5 anterior (42,5%) corresponde a los cinco primeros de recuperación, no a esa shortlist; no debe usarse como medición del techo específico del reranking. La evaluación actual no exporta por separado el recall del top 5 reclasificado. Su cálculo adicional requiere examinar los rankings por mención.

MRR del scorer histórico: 0,444; LaBSE completo: 0,443. Eliminar historia sube a 0,453; eliminar embedding baja a 0,390 y eliminar tipo a 0,314. El histórico y LaBSE no tienen exactamente el mismo máximo de candidatos guardados (15 frente a 10), lo que puede afectar esta métrica.

## 16. NER separado y coste de GPT

| NER LatinCy: spans y tipos exactos | Resultado |
| --- | --- |
| Spans de referencia verificables | 482 |
| Spans predichos | 645 |
| Precisión | 40,3% |
| Recall | 53,9% |
| F1 | 46,1% |
| IDs de referencia no verificables | 208 |

NER compara offsets de caracteres y tipo exactos sobre los poemas. Las filas sin span verificable o tipo conocido no entran como gold; los modelos EL, en cambio, reciben las menciones dadas. Este resultado NER no es directamente comparable al artículo anterior ni constituye el resultado end-to-end del híbrido. La referencia parcial puede penalizar predicciones NER válidas no incluidas en el conjunto auditado.

| GPT Luna | Valor |
| --- | --- |
| Solicitudes únicas registradas | 2152 |
| Estados received | 2152 |
| Tokens de entrada registrados | 1,745,679 |
| Tokens de salida registrados | 196,628 |
| Importe contabilizado conservador | US$0.633048 |
| Presupuesto compartido autorizado | US$10 |
| Modelo devuelto por API | gpt-6-luna |

El importe es el cálculo del ledger con tarifas conservadoras configuradas (Luna: US$0,25/M entrada y US$1/M salida), sin descuento de entrada cacheada. No es una factura verificada del proveedor. No se suman metadata.accounted_usd de cada decisión: una respuesta cacheada puede aparecer en varias variantes y ese procedimiento duplicaría costes.

Las 6.210 decisiones de variantes Luna (3 modos × 3 órdenes × 690) no equivalen a 6.210 llamadas pagas: hay reutilización de payloads idénticos y la cascada conserva decisiones primarias. No se midieron aquí coste monetario GPU de Colab ni tiempo total fiable por modelo; las latencias guardadas mezclan rutas, caché y arranque de sesión, y no sostienen un benchmark de velocidad comparable.

## 17. Estadística completa frente a LaBSE

Condición: orden original, fallback ON, 690 pares por comparación. Los IC son bootstrap por poema de la exactitud individual. Holm se calcula en este informe sobre las 30 pruebas exportadas contra LaBSE; la familia no incluye pruebas entre todos los pares de modelos. Los valores p son exploratorios, no una confirmación independiente.

| Variante | IC95% por poema | Gana / pierde | p McNemar | p Holm (30) |
| --- | --- | --- | --- | --- |
| Luna · reranking | 39,8%–50,0% | 146/38 | 4e-16 | 7.9e-15 |
| Luna · directo | 36,7%–47,1% | 129/40 | 4e-12 | 6.5e-11 |
| Kev-9b · directo | 32,8%–48,5% | 96/17 | 1.5e-14 | 2.8e-13 |
| Kev-9b · reranking | 29,8%–41,4% | 93/44 | 3.4e-05 | 0.00038 |
| Luna · cascada | 29,7%–40,2% | 79/35 | 4.6e-05 | 0.00046 |
| Kev-4b · directo | 29,2%–39,9% | 93/55 | 0.0022 | 0.018 |
| Kev-4b · reranking | 26,3%–37,1% | 66/45 | 0.057 | 0.34 |
| Kev-9b · cascada | 24,6%–36,7% | 52/35 | 0.086 | 0.43 |
| LaBSE sin historia | 21,8%–39,6% | 23/14 | 0.19 | 0.75 |
| Histórico adaptado | 20,1%–38,5% | 0/0 | 1 | 1 |
| LaBSE completo | 20,1%–38,5% | Referencia | — | — |
| LaBSE sin bonus latino | 20,1%–38,0% | 3/4 | 1 | 1 |
| Kev-4b · cascada | 22,8%–33,8% | 31/34 | 0.8 | 1 |
| LaBSE sin léxico | 17,5%–35,6% | 19/37 | 0.022 | 0.16 |
| Laya Typed · cascada | 16,3%–33,1% | 15/53 | 4.1e-06 | 5.4e-05 |
| Kev-0.8b · cascada | 17,7%–26,1% | 16/64 | 5.9e-08 | 8.2e-07 |
| Kev-0.8b · directo | 17,4%–25,4% | 63/113 | 0.0002 | 0.0018 |
| Kev-0.8b · reranking | 16,8%–24,2% | 56/115 | 7.6e-06 | 9.1e-05 |
| Laya multilingüe · cascada | 17,2%–23,9% | 28/87 | 3.2e-08 | 4.8e-07 |
| LaBSE sin embedding | 15,4%–24,1% | 7/68 | 1.2e-13 | 2e-12 |
| Laya/Vega 4B · cascada | 15,8%–22,3% | 3/72 | 3.7e-18 | 7.8e-17 |
| Laya inglés · cascada | 13,0%–19,4% | 1/90 | 7.4e-26 | 2e-24 |
| Laya Typed · reranking | 7,9%–24,4% | 45/148 | 5.1e-14 | 9.2e-13 |
| Laya/Vega 4B · reranking | 11,0%–17,8% | 21/128 | 6.5e-20 | 1.5e-18 |
| Laya/Vega 4B · directo | 9,9%–16,8% | 28/141 | 2.4e-19 | 5.4e-18 |
| LaBSE sin tipo | 9,6%–15,6% | 9/127 | 8.3e-28 | 2.3e-26 |
| Laya multilingüe · directo | 5,9%–11,8% | 40/185 | 1.8e-23 | 4.4e-22 |
| Laya Typed · directo | 5,9%–10,6% | 38/183 | 5.9e-24 | 1.5e-22 |
| Laya multilingüe · reranking | 5,8%–10,5% | 43/190 | 3.1e-23 | 7.4e-22 |
| Laya inglés · directo | 0,3%–2,4% | 7/201 | 1.5e-50 | 4.4e-49 |
| Laya inglés · reranking | 0,1%–1,7% | 4/201 | 2.8e-54 | 8.5e-53 |

No se calcularon: intervalos bootstrap de diferencias emparejadas, pruebas agrupadas por poema, contrastes independientes entre Luna y Kev, ni ajuste de hiperparámetros con validación externa. El solapamiento de IC individuales no decide por sí solo un contraste. Las múltiples observaciones del mismo poema hacen especialmente importante una futura inferencia agrupada.

## 18. Conclusiones y límites de interpretación

### Resultado más sólido de esta campaña

Luna reranking obtiene la mayor concordancia en orden original (44,9%) y mejora 108 aciertos netos frente a LaBSE. Su mejora incluye 67 casos no NIL y 41 NIL; el rendimiento sigue lejos de una resolución satisfactoria del conjunto completo.

### Primero recuperar mejor

238 de 579 objetivos no NIL están fuera del snapshot. Ampliar o diversificar formas, aliases y lenguas, y auditar gentilicios y epítetos tiene una justificación directa en estos datos. Esto requiere una nueva campaña con snapshots nuevos, preservando la actual.

### Híbridos dependen de la ruta

Reranking beneficia a Luna y perjudica al Kev-9B respecto de su modo directo. Las cascadas actuales heredan errores no derivados; deberían calibrarse en datos de desarrollo distintos antes de evaluar una nueva configuración.

### Ablaciones con evidencia y cautela

Tipo y embedding son señales centrales en esta implementación; la heurística histórica no muestra una mejora respaldada por el contraste. Mantener fijo el umbral impide atribuir toda variación a la calidad de representación.

### Auditar Laya antes de descartarlo

Los resultados son bajos y algunos cambian mucho con el orden. Deben inspeccionarse casos, respuestas, carga de variantes y formato del payload; esta ejecución no distingue de manera causal entre desajuste de tarea, idioma, checkpoint e integración.

### Referencia y comparabilidad

Se aceptaron recomendaciones IA como verdad operativa por instrucción del usuario. Eso no sustituye la auditoría filológica humana. El scorer histórico comparte candidatos actuales; no permite afirmar que supera o reproduce exactamente el pipeline publicado anterior.

### Reproducibilidad parcial

Se conservan snapshots, decisiones y parámetros, pero no están fijadas ni registradas todas las revisiones de pesos y versiones al momento de cada etapa. Los modelos no se entrenaron sobre este conjunto en esta campaña; no se audita contaminación de sus datos preentrenados.

## 19. Anexo A: todas las combinaciones evaluadas

| Variante | Orden | Aciertos / N | Exactitud | NIL F1 |
| --- | --- | --- | --- | --- |
| Luna · reranking | original | 310/690 | 44,9% | 48,2% |
| Luna · reranking | reverse | 310/690 | 44,9% | 48,2% |
| Luna · reranking | shuffle | 310/690 | 44,9% | 48,2% |
| Luna · directo | original | 291/690 | 42,2% | 45,2% |
| Luna · directo | reverse | 304/690 | 44,1% | 53,1% |
| Luna · directo | shuffle | 301/690 | 43,6% | 49,5% |
| Kev-9b · directo | original | 281/690 | 40,7% | 3,3% |
| Kev-9b · directo | reverse | 240/690 | 34,8% | 8,7% |
| Kev-9b · directo | shuffle | 278/690 | 40,3% | 12,2% |
| Kev-9b · reranking | original | 251/690 | 36,4% | 12,9% |
| Kev-9b · reranking | reverse | 251/690 | 36,4% | 12,9% |
| Kev-9b · reranking | shuffle | 251/690 | 36,4% | 12,9% |
| Luna · cascada | original | 246/690 | 35,7% | 32,9% |
| Luna · cascada | reverse | 246/690 | 35,7% | 32,9% |
| Luna · cascada | shuffle | 246/690 | 35,7% | 32,9% |
| Kev-4b · directo | original | 240/690 | 34,8% | 25,0% |
| Kev-4b · directo | reverse | 234/690 | 33,9% | 11,9% |
| Kev-4b · directo | shuffle | 241/690 | 34,9% | 20,5% |
| Kev-4b · reranking | original | 223/690 | 32,3% | 3,2% |
| Kev-4b · reranking | reverse | 223/690 | 32,3% | 3,2% |
| Kev-4b · reranking | shuffle | 223/690 | 32,3% | 3,2% |
| Kev-9b · cascada | original | 219/690 | 31,7% | 6,1% |
| Kev-9b · cascada | reverse | 219/690 | 31,7% | 6,1% |
| Kev-9b · cascada | shuffle | 219/690 | 31,7% | 6,1% |
| LaBSE sin historia | original | 211/690 | 30,6% | — |
| LaBSE sin historia | reverse | 211/690 | 30,6% | — |
| LaBSE sin historia | shuffle | 211/690 | 30,6% | — |
| Histórico adaptado | original | 202/690 | 29,3% | — |
| Histórico adaptado | reverse | 202/690 | 29,3% | — |
| Histórico adaptado | shuffle | 202/690 | 29,3% | — |
| LaBSE completo | original | 202/690 | 29,3% | — |
| LaBSE completo | reverse | 202/690 | 29,3% | — |
| LaBSE completo | shuffle | 202/690 | 29,3% | — |
| LaBSE sin bonus latino | original | 201/690 | 29,1% | — |
| LaBSE sin bonus latino | reverse | 201/690 | 29,1% | — |
| LaBSE sin bonus latino | shuffle | 201/690 | 29,1% | — |
| Kev-4b · cascada | original | 199/690 | 28,8% | 3,3% |
| Kev-4b · cascada | reverse | 199/690 | 28,8% | 3,3% |
| Kev-4b · cascada | shuffle | 199/690 | 28,8% | 3,3% |
| LaBSE sin léxico | original | 184/690 | 26,7% | — |
| LaBSE sin léxico | reverse | 184/690 | 26,7% | — |
| LaBSE sin léxico | shuffle | 184/690 | 26,7% | — |
| Laya Typed · cascada | original | 164/690 | 23,8% | 12,8% |
| Laya Typed · cascada | reverse | 164/690 | 23,8% | 12,8% |
| Laya Typed · cascada | shuffle | 164/690 | 23,8% | 12,8% |
| Kev-0.8b · cascada | original | 154/690 | 22,3% | 0,0% |
| Kev-0.8b · cascada | reverse | 154/690 | 22,3% | 0,0% |
| Kev-0.8b · cascada | shuffle | 154/690 | 22,3% | 0,0% |
| Kev-0.8b · directo | original | 152/690 | 22,0% | 5,4% |
| Kev-0.8b · directo | reverse | 203/690 | 29,4% | 13,8% |
| Kev-0.8b · directo | shuffle | 200/690 | 29,0% | 6,7% |
| Kev-0.8b · reranking | original | 143/690 | 20,7% | 1,6% |
| Kev-0.8b · reranking | reverse | 143/690 | 20,7% | 1,6% |
| Kev-0.8b · reranking | shuffle | 143/690 | 20,7% | 1,6% |
| Laya multilingüe · cascada | original | 143/690 | 20,7% | 17,9% |
| Laya multilingüe · cascada | reverse | 143/690 | 20,7% | 17,9% |
| Laya multilingüe · cascada | shuffle | 143/690 | 20,7% | 17,9% |
| LaBSE sin embedding | original | 141/690 | 20,4% | — |
| LaBSE sin embedding | reverse | 122/690 | 17,7% | — |
| LaBSE sin embedding | shuffle | 139/690 | 20,1% | — |
| Laya/Vega 4B · cascada | original | 133/690 | 19,3% | — |
| Laya/Vega 4B · cascada | reverse | 133/690 | 19,3% | — |
| Laya/Vega 4B · cascada | shuffle | 133/690 | 19,3% | — |
| Laya inglés · cascada | original | 113/690 | 16,4% | 1,7% |
| Laya inglés · cascada | reverse | 113/690 | 16,4% | 1,7% |
| Laya inglés · cascada | shuffle | 113/690 | 16,4% | 1,7% |
| Laya Typed · reranking | original | 99/690 | 14,3% | 15,8% |
| Laya Typed · reranking | reverse | 99/690 | 14,3% | 15,8% |
| Laya Typed · reranking | shuffle | 99/690 | 14,3% | 15,8% |
| Laya/Vega 4B · reranking | original | 95/690 | 13,8% | — |
| Laya/Vega 4B · reranking | reverse | 95/690 | 13,8% | — |
| Laya/Vega 4B · reranking | shuffle | 95/690 | 13,8% | — |
| Laya/Vega 4B · directo | original | 89/690 | 12,9% | — |
| Laya/Vega 4B · directo | reverse | 71/690 | 10,3% | — |
| Laya/Vega 4B · directo | shuffle | 73/690 | 10,6% | — |
| LaBSE sin tipo | original | 84/690 | 12,2% | — |
| LaBSE sin tipo | reverse | 84/690 | 12,2% | — |
| LaBSE sin tipo | shuffle | 84/690 | 12,2% | — |
| Laya multilingüe · directo | original | 57/690 | 8,3% | 30,5% |
| Laya multilingüe · directo | reverse | 55/690 | 8,0% | 27,0% |
| Laya multilingüe · directo | shuffle | 45/690 | 6,5% | 29,8% |
| Laya Typed · directo | original | 57/690 | 8,3% | 11,6% |
| Laya Typed · directo | reverse | 47/690 | 6,8% | 16,5% |
| Laya Typed · directo | shuffle | 46/690 | 6,7% | 12,5% |
| Laya multilingüe · reranking | original | 55/690 | 8,0% | 18,7% |
| Laya multilingüe · reranking | reverse | 55/690 | 8,0% | 18,7% |
| Laya multilingüe · reranking | shuffle | 55/690 | 8,0% | 18,7% |
| Laya inglés · directo | original | 8/690 | 1,2% | 8,5% |
| Laya inglés · directo | reverse | 4/690 | 0,6% | 5,4% |
| Laya inglés · directo | shuffle | 4/690 | 0,6% | 5,7% |
| Laya inglés · reranking | original | 5/690 | 0,7% | 1,6% |
| Laya inglés · reranking | reverse | 5/690 | 0,7% | 1,6% |
| Laya inglés · reranking | shuffle | 5/690 | 0,7% | 1,6% |

## 20. Anexo B: comparación por poema

Orden original y fallback ON. N es el número de menciones de cada poema. Se muestran LaBSE, el mejor sistema global y Kev-9B directo. Las métricas de todos los modelos, órdenes y poemas se entregan en metricas_por_poema.csv. Poemas con muy pocas menciones generan tasas extremas: no deben interpretarse como estimaciones estables de dificultad.

| Poema | N | LaBSE | Luna reranking | Kev-9B directo | Δ aciertos Luna |
| --- | --- | --- | --- | --- | --- |
| Catulo_Carmen_001 | 3 | 33,3% | 66,7% | 33,3% | +1 |
| Catulo_Carmen_003 | 3 | 33,3% | 33,3% | 33,3% | +0 |
| Catulo_Carmen_004 | 13 | 38,5% | 46,2% | 38,5% | +1 |
| Catulo_Carmen_005 | 1 | 0,0% | 100,0% | 100,0% | +1 |
| Catulo_Carmen_006 | 3 | 33,3% | 33,3% | 33,3% | +0 |
| Catulo_Carmen_007 | 6 | 50,0% | 66,7% | 50,0% | +1 |
| Catulo_Carmen_008 | 3 | 100,0% | 100,0% | 100,0% | +0 |
| Catulo_Carmen_009 | 2 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_010 | 6 | 33,3% | 50,0% | 33,3% | +1 |
| Catulo_Carmen_011 | 15 | 20,0% | 26,7% | 26,7% | +1 |
| Catulo_Carmen_012 | 8 | 0,0% | 37,5% | 25,0% | +3 |
| Catulo_Carmen_013 | 5 | 20,0% | 20,0% | 20,0% | +0 |
| Catulo_Carmen_014 | 7 | 14,3% | 14,3% | 14,3% | +0 |
| Catulo_Carmen_015 | 1 | 0,0% | 100,0% | 0,0% | +1 |
| Catulo_Carmen_016 | 2 | 0,0% | 50,0% | 0,0% | +1 |
| Catulo_Carmen_017 | 4 | 25,0% | 50,0% | 0,0% | +1 |
| Catulo_Carmen_021 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_022 | 3 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_023 | 2 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_024 | 2 | 50,0% | 100,0% | 50,0% | +1 |
| Catulo_Carmen_025 | 4 | 0,0% | 25,0% | 25,0% | +1 |
| Catulo_Carmen_026 | 5 | 40,0% | 60,0% | 40,0% | +1 |
| Catulo_Carmen_027 | 3 | 0,0% | 0,0% | 33,3% | +0 |
| Catulo_Carmen_028 | 6 | 0,0% | 16,7% | 16,7% | +1 |
| Catulo_Carmen_029 | 10 | 30,0% | 30,0% | 30,0% | +0 |
| Catulo_Carmen_030 | 2 | 50,0% | 100,0% | 50,0% | +1 |
| Catulo_Carmen_031 | 6 | 16,7% | 100,0% | 66,7% | +5 |
| Catulo_Carmen_032 | 1 | 0,0% | 100,0% | 0,0% | +1 |
| Catulo_Carmen_033 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_034 | 10 | 40,0% | 50,0% | 50,0% | +1 |
| Catulo_Carmen_035 | 11 | 18,2% | 27,3% | 9,1% | +1 |
| Catulo_Carmen_036 | 12 | 50,0% | 66,7% | 58,3% | +2 |
| Catulo_Carmen_037 | 3 | 0,0% | 33,3% | 33,3% | +1 |
| Catulo_Carmen_038 | 4 | 50,0% | 75,0% | 75,0% | +1 |
| Catulo_Carmen_039 | 10 | 0,0% | 10,0% | 10,0% | +1 |
| Catulo_Carmen_040 | 1 | 0,0% | 100,0% | 0,0% | +1 |
| Catulo_Carmen_041 | 2 | 50,0% | 50,0% | 50,0% | +0 |
| Catulo_Carmen_042 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_043 | 2 | 0,0% | 50,0% | 50,0% | +1 |
| Catulo_Carmen_044 | 11 | 9,1% | 9,1% | 18,2% | +0 |
| Catulo_Carmen_045 | 15 | 13,3% | 53,3% | 20,0% | +6 |
| Catulo_Carmen_046 | 5 | 60,0% | 80,0% | 80,0% | +1 |
| Catulo_Carmen_047 | 6 | 16,7% | 50,0% | 16,7% | +2 |
| Catulo_Carmen_048 | 1 | 0,0% | 100,0% | 0,0% | +1 |
| Catulo_Carmen_049 | 3 | 33,3% | 66,7% | 100,0% | +1 |
| Catulo_Carmen_050 | 3 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_051 | 2 | 50,0% | 100,0% | 100,0% | +1 |
| Catulo_Carmen_052 | 4 | 75,0% | 75,0% | 75,0% | +0 |
| Catulo_Carmen_053 | 2 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_054 | 3 | 0,0% | 100,0% | 0,0% | +3 |
| Catulo_Carmen_055 | 5 | 20,0% | 60,0% | 20,0% | +2 |
| Catulo_Carmen_056 | 4 | 25,0% | 25,0% | 25,0% | +0 |
| Catulo_Carmen_057 | 3 | 33,3% | 33,3% | 33,3% | +0 |
| Catulo_Carmen_058 | 6 | 16,7% | 66,7% | 66,7% | +3 |
| Catulo_Carmen_058b | 6 | 16,7% | 33,3% | 33,3% | +1 |
| Catulo_Carmen_059 | 4 | 0,0% | 25,0% | 0,0% | +1 |
| Catulo_Carmen_060 | 2 | 0,0% | 50,0% | 0,0% | +1 |
| Catulo_Carmen_061 | 59 | 74,6% | 32,2% | 78,0% | -25 |
| Catulo_Carmen_062 | 22 | 9,1% | 81,8% | 77,3% | +16 |
| Catulo_Carmen_063 | 29 | 31,0% | 41,4% | 44,8% | +3 |
| Catulo_Carmen_064 | 119 | 37,8% | 47,9% | 45,4% | +12 |
| Catulo_Carmen_065 | 8 | 0,0% | 37,5% | 25,0% | +3 |
| Catulo_Carmen_066 | 33 | 12,1% | 30,3% | 24,2% | +6 |
| Catulo_Carmen_067 | 10 | 10,0% | 40,0% | 30,0% | +3 |
| Catulo_Carmen_068a | 8 | 25,0% | 37,5% | 37,5% | +1 |
| Catulo_Carmen_068b | 40 | 45,0% | 55,0% | 52,5% | +4 |
| Catulo_Carmen_069 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_070 | 1 | 0,0% | 100,0% | 100,0% | +1 |
| Catulo_Carmen_071 | 1 | 0,0% | 100,0% | 0,0% | +1 |
| Catulo_Carmen_072 | 3 | 33,3% | 100,0% | 100,0% | +2 |
| Catulo_Carmen_074 | 2 | 50,0% | 50,0% | 0,0% | +0 |
| Catulo_Carmen_075 | 1 | 0,0% | 100,0% | 100,0% | +1 |
| Catulo_Carmen_076 | 1 | 100,0% | 100,0% | 100,0% | +0 |
| Catulo_Carmen_077 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_078 | 3 | 0,0% | 100,0% | 0,0% | +3 |
| Catulo_Carmen_079 | 4 | 50,0% | 75,0% | 75,0% | +1 |
| Catulo_Carmen_080 | 2 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_081 | 2 | 50,0% | 50,0% | 50,0% | +0 |
| Catulo_Carmen_082 | 2 | 50,0% | 100,0% | 50,0% | +1 |
| Catulo_Carmen_083 | 1 | 0,0% | 100,0% | 100,0% | +1 |
| Catulo_Carmen_084 | 6 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_086 | 2 | 0,0% | 50,0% | 50,0% | +1 |
| Catulo_Carmen_087 | 1 | 0,0% | 100,0% | 100,0% | +1 |
| Catulo_Carmen_088 | 4 | 0,0% | 25,0% | 50,0% | +1 |
| Catulo_Carmen_089 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_090 | 3 | 33,3% | 33,3% | 33,3% | +0 |
| Catulo_Carmen_091 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_092 | 2 | 0,0% | 100,0% | 100,0% | +2 |
| Catulo_Carmen_093 | 1 | 100,0% | 100,0% | 100,0% | +0 |
| Catulo_Carmen_095 | 9 | 22,2% | 33,3% | 33,3% | +1 |
| Catulo_Carmen_096 | 2 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_097 | 1 | 0,0% | 100,0% | 0,0% | +1 |
| Catulo_Carmen_098 | 2 | 0,0% | 100,0% | 0,0% | +2 |
| Catulo_Carmen_099 | 2 | 0,0% | 50,0% | 0,0% | +1 |
| Catulo_Carmen_100 | 7 | 0,0% | 14,3% | 0,0% | +1 |
| Catulo_Carmen_102 | 2 | 100,0% | 100,0% | 50,0% | +0 |
| Catulo_Carmen_103 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_104 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_105 | 3 | 0,0% | 66,7% | 33,3% | +2 |
| Catulo_Carmen_107 | 1 | 0,0% | 100,0% | 100,0% | +1 |
| Catulo_Carmen_108 | 1 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_110 | 2 | 0,0% | 100,0% | 0,0% | +2 |
| Catulo_Carmen_111 | 1 | 0,0% | 100,0% | 0,0% | +1 |
| Catulo_Carmen_112 | 2 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_113 | 3 | 33,3% | 33,3% | 33,3% | +0 |
| Catulo_Carmen_114 | 2 | 0,0% | 0,0% | 0,0% | +0 |
| Catulo_Carmen_115 | 3 | 33,3% | 66,7% | 33,3% | +1 |
| Catulo_Carmen_116 | 2 | 0,0% | 50,0% | 0,0% | +1 |

## 21. Trazabilidad y archivos de respaldo

Fuentes primarias: evaluation.json, overview.csv, ner.json, campaign_plan.json, input_manifest.json, runtime_preparation.json y gpt_full_budget.json de la carpeta H:\Mi unidad\A___Doctorado\Tareas_PLN\04_PLN_y_TEI\Entity Linking\Journal SADIO\runs\full690_246b9b34c6. El informe no ejecutó inferencia, no realizó llamadas API y no cambió la referencia ni los resultados originales.

Código usado para interpretar la ejecución: src/catulo_el/full_data.py; full_experiment.py; full_eval.py; labse.py; real_run.py; jaiio_v1.py; decisions.py; full_hardware.py; gpt_adapter.py. Revisión local consultada: 76a622a3bf3b00e7e40099d602981de8068718b8. Esa revisión del generador no prueba que toda la ejecución anterior haya usado exactamente el mismo commit.

| Paquete al preparar snapshots | Versión registrada |
| --- | --- |
| spacy | 3.8.18 |
| la-core-web-lg | 3.9.8 |
| torch | 2.14.1+cu130 |
| sentence-transformers | 5.7.0 |
| rapidfuzz | 3.14.6 |
| laya | No instalado/registrado en esa etapa |
| openai | 2.54.0 |

La ausencia de versión Laya en runtime_preparation.json no significa que no se ejecutó: la instalación ocurrió después de la preparación. Las 93 combinaciones constan como completas. No se completa retrospectivamente una versión no registrada con una suposición.

Hash del Excel fuente: 762f6d81c83f1a863b376239997ac2c5a6a8f56199f073e4ae13b2cf51926e6e

Hash del JSONL derivado: 246b9b34c662b5bf61496577a0ae287d5bbb1cec1630ed2df7d4725b38cdfd57

evaluation.json · SHA256 bbacc123ec9b4a729f18da1601bfa770c9f1f4a9a7fc0822e501502634d25466

overview.csv · SHA256 d9fcce09af562d8da355a039b146993bf820a256028e0de34fb35ca9d58f301d

ner.json · SHA256 b0ba556b1f21197793607e77083a1358c98b5d7d1b016048de86a161cb93225c

input_manifest.json · SHA256 de031e86f0d3726e2e64945c8490ba9e26a1f2292e97396be17334231748633a

campaign_plan.json · SHA256 a28634deec0106f4b74587b2a4d52d0f1371b10870b37af8548a30ff5f841f86

gpt_precalculation.json · SHA256 732d501fb7c44933f49a78eb64cbe8feb775fbf4dd0cec3bdeef81440fd8a625

| Entrega | Contenido |
| --- | --- |
| Informe_Catulo_FULL690.pdf | Este informe, tablas, figuras y anexos |
| Informe_Catulo_FULL690.md | Versión textual editable |
| metricas_completas.csv | 2604 filas: 93 combinaciones × 28 condiciones de subgrupo/fallback/múltiples |
| metricas_por_poema.csv | 10044 filas: todas las combinaciones y los 108 poemas |
| estadisticas_pareadas.csv | 30 contrastes contra LaBSE, p exacta y ajuste Holm exploratorio |
| trazabilidad.json | Hashes de insumos, revisión del código y completitud |
