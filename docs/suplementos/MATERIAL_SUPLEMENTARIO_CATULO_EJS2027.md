---
title: "In the Name of Love — Supplementary Technical Material: Experimental Design, Ground Truth Provenance and Reproducibility"
lang: es
---

# Alcance

Este suplemento documenta el corpus y los conjuntos de referencia, las configuraciones de recuperación y enlace, los experimentos complementarios, las pruebas agrupadas y las condiciones necesarias para repetir el análisis. Las tablas en CSV incluyen resultados por configuración, poema y tipo. Los hashes identifican artefactos congelados. Para una réplica exacta se necesitan los archivos que corresponden a esos hashes. El depósito de artefactos se rige por las denominaciones y permisos de cada fuente. Los archivos CSV, la figura S1 y los documentos de prompts y ejemplos anonimizados se distribuyen junto a este suplemento, con sus rutas relativas. Las comparaciones de EL histórico se restringen a ocurrencias alineadas; las evaluaciones posicionales de NER y del proceso integral excluyen las predicciones originales de GPT-4.1.

# A. Corpus y versiones del ground truth

Se utilizaron 108 TXT del corpus experimental de Catulo fijado por la entrega JAIIO, identificada con el tag jaiio-2026. La unidad es una ocurrencia textual. Cada posición es un intervalo de caracteres Unicode `[inicio, fin)` sobre los TXT en UTF-8 y saltos LF. La auditoría verifica que el literal guardado coincide con el corte de texto. La referencia pública conserva ID, poema, literal, tipo, inicio, fin, decisión y QID admitidos. Las dos tareas de anotación son la fijación de límites y tipo, y la decisión referencial.

| Conjunto | N | Con QID | NIL explícito | Uso |
|---|---:|---:|---:|---|
| JAIIO original | 723 | 615 | — | Referencia histórica. 108 filas sin QID consignado. |
| Cierre heredado | 690 | 602 | 85 | Inventario previo a reincorporaciones. Tres excluidas de NER. |
| Cierre ampliado | 737 | 648 | 86 | Incluye las tres exclusiones. |
| GT final elegible | 734 | 648 | 86 | Inventario ampliado de NER y EL positivo. |
| Campaña principal | 685 | 601 | 84 | Recuperación, ranking, inferencia, recursos y contrastes principales. |
| Suplemento computacional | 49 | 49 según los insumos de inferencia | 0 en los insumos | Entradas adicionales de la unión histórica y curada. |
| Comparación pareada | 304 | 304 | 0 | EL histórico sobre ocurrencias con predicciones alineadas por poema e intervalo reconstruido. Los QID originales se conservan. |
| Efecto del GT | 286 | 286 | 0 | Subconjunto con QID en ambos inventarios. |
| NER general | 734 | 648 | 86 | Dos versiones de LatinCy, corpus completo de 108 poemas. |
| C61 exhaustivo | 85 | 84 | 1 | NER exhaustivo; enlace integral positivo sobre las 84 menciones con QID. |
| Principal sin C61–62 | 521 | 521 | 0 | Sensibilidad en EL con mención suministrada. |

El cruce inicial por poema y límites entre 723 y 690 produjo 677 posiciones compartidas, 46 exclusivamente históricas y 13 exclusivamente heredadas. Se reincorporaron 45 ocurrencias históricas y se añadieron dos específicas de C61. Cuatro decenas de las reincorporaciones son Himeneo, 24 en C61 y 16 en C62. Al excluir tres registros por el criterio de anotación quedaron 734. La unión disjunta de los 685 y 49 insumos computacionales también contiene 734 IDs. Entre ellos hay dos entradas históricas ajenas al GT final y faltan dos NIL finales. La unión computacional contiene las 648 menciones finales con QID.

La revisión final corrige el tipo de Ityli (C65, `[503,508)`) de PERSON;LOC a PERSON, sin modificar los QID admitidos. La referencia final contiene 495 PERSON, 158 LOC, 38 NORP, 24 PERSON;LOC, 16 NORP;LOC y 3 OTHER. Bajo la política ANY-OF, se considera acierto cualquier QID en el conjunto aceptado para esa ocurrencia. La corrección solo afecta la evaluación posicional de NER: los tipos suministrados en la inferencia de EL y las predicciones permanecen congelados. En NER, typed_any_of permite cualquiera de las etiquetas componentes de una anotación compuesta junto con límites exactos. Los ejemplos de anotación del artículo se interpretan en relación con su pasaje. El caso de Himeneo ilustra la admisión de alternativas de representación para una misma mención textual.

## A.1. Alineación retrospectiva de las predicciones históricas

Los límites de caracteres generados por GPT-4.1 original no eran suficientemente fiables para una evaluación posicional, por lo que esta evaluación no se realizó en el trabajo de JAIIO. En la extensión, GPT-4.1 se conserva únicamente como comparador de EL sobre las ocurrencias que pudieron alinearse retrospectivamente. La proyección buscó la superficie archivada en el TXT de cada poema, contemplando la equivalencia u/v y el tratamiento de espacios. Los offsets generados por el modelo se utilizaron como indicio del orden relativo, no como límites finales. Las formas repetidas se localizaron cuando coincidían las asignaciones monotónicas de izquierda a derecha y de derecha a izquierda. Si fallaba la alineación secuencial, se conservaron las superficies con una única posición disponible. Se descartaron los casos sin posición resuelta.

La proyección utilizó poema, forma y orden archivados. La etiqueta predicha se exigió como campo de salida, pero el cruce para EL empleó poema e intervalo exacto. Ni el tipo correcto ni los QID aceptados del GT intervinieron en la selección de las posiciones. Los QID de referencia se utilizaron posteriormente para determinar la elegibilidad de las ocurrencias y puntuar los enlaces. Se conservaron los QID originales de las predicciones. De las 304 menciones enlazables de la comparación pareada, 286 tienen QID en ambos inventarios y constituyen el subconjunto empleado para medir el efecto del GT con predicciones fijas. En ocho intervalos de la cohorte de 304 había dos salidas archivadas de GPT-4.1; siete pertenecían también al subconjunto de 286. En todos esos casos ambas salidas contenían el mismo QID, de modo que conservar una sola salida por intervalo no modificó los resultados de EL. Las comparaciones se interpretan condicionadas a las ocurrencias alineadas, no como medidas de la cobertura de detección de GPT-4.1.

El sistema modular original exportó posiciones nativas de LatinCy/spaCy. Para la extensión se verificaron anclas compatibles y se reproyectaron las ocurrencias desplazadas por forma cuando el conjunto de posiciones libres permitía la correspondencia. En C61, el TXT coincide con el del tag JAIIO: las 80 salidas archivadas corresponden a 80 intervalos distintos después de la proyección, y 21 intervalos fueron ajustados respecto del archivo original. El modular se conserva como comparador retrospectivo para NER y enlace integral en C61. La evaluación general del artículo compara exclusivamente los dos perfiles actuales de LatinCy en los 108 poemas; no se incorpora el modular original a esa tabla, pues no se dispone de su evaluación general archivada sobre las 734 menciones.

El procedimiento se documenta en el código de proyección histórica (https://github.com/KharolusIII/amatory-poetry-entity-linking/blob/research/journal-sadio-ejs2027/src/catulo_el/ejs2027/legacy_projection.py) y el notebook original del modular (https://github.com/KharolusIII/amatory-poetry-entity-linking/blob/jaiio-2026/latin.ipynb).

# B. Modelos, bibliotecas y entornos

| Componente | Versión o identificación acreditada | Uso |
|---|---|---|
| LatinCy | la_core_web_lg 3.8.0 con spaCy 3.8.9 | NER en entorno aislado. Requiere las tablas latinas compatibles del perfil. |
| LatinCy | la_core_web_lg 3.9.8 con spaCy 3.8.18 | NER en segundo entorno. Incluye enclitic_splitter. |
| LaBSE | sentence-transformers/LaBSE, revisión 836121a0533e5664b21c7aacc5d22951f2b8b25b | Representación de menciones y candidatos (Feng et al., 2022). |
| Sentence Transformers, PyTorch, RapidFuzz | 5.4.0, 2.14.1+cu130 y 3.14.6 | Entorno de señales en Linux sobre NVIDIA L4. |
| Kev-9B | jaredpalmer/kev-9b@v1.0, servidor 65b1e763943ace53fd3a4aae00d8d08dbd849772 | Solicitudes a kev-latest del servidor local, backend Torch y bfloat16. |
| OpenAI GPT-6 Luna | gpt-6-luna solicitado y registrado en 2.934 respuestas completadas | P2 mediante Responses, razonamiento low. El alias acredita la identificación registrada. |
| OpenAI GPT-4.1 | Predicciones archivadas del estudio JAIIO | EL histórico sobre ocurrencias alineadas retrospectivamente; excluido de NER posicional y evaluación integral. |
| CLTK | 1.5.0 en el experimento de enclíticos | Control complementario junto a LatinCy 3.9.8. |
| Python | Versión mayor y menor 3.13 documentada para el entorno Colab de LatinCy 3.8.0 | Reproducción local archivada y trabajo de auditoría pueden usar otros entornos. |

Las versiones no registradas del SDK, de drivers y de pesos servidos por alias deben verificarse con los entornos originales. RapidFuzz dispone de registro versionado de software (https://zenodo.org/records/22179577). Las referencias de LatinCy (https://arxiv.org/abs/2305.04365), LaBSE (https://aclanthology.org/2022.acl-long.62/), Kev (https://huggingface.co/jaredpalmer/kev-9b) y Wikibase (https://www.mediawiki.org/wiki/Wikibase/API) documentan sus respectivas herramientas.

Las fichas y versiones de software también se documentan mediante las siguientes URL explícitas: https://huggingface.co/latincy/la_core_web_lg; https://huggingface.co/sentence-transformers/LaBSE/tree/836121a0533e5664b21c7aacc5d22951f2b8b25b; https://pypi.org/project/cltk/1.5.0/; https://pypi.org/project/sentence-transformers/5.4.0/; https://pytorch.org/; https://docs.python.org/3.13/library/difflib.html.

# C. Recuperación de candidatos y capturas

La planificación empieza por la superficie y el lema en minúsculas y sin espacios periféricos. En cada forma se consulta latín y luego inglés. Después se agregan las variantes generadas que pasan los controles contextuales: reducción heurística de sufijos del lema, eliminación de macrones y breves, alternancias iniciales u/v e i/j, y sustitución de la primera secuencia ae por e cuando se cumplen las condiciones. La campaña maestra no incorpora expansiones de un léxico añadido. Se deduplican pares (forma, idioma) manteniendo la primera aparición. El tope es 12 consultas por mención y 15 resultados por consulta de wbsearchentities con type=item. El enriquecimiento usa wbgetentities en lotes de hasta 50 IDs.

Para cada QID e, se registra la posición r en cada búsqueda q y el orden i de esa búsqueda. Tras canonizar redirecciones observadas, R0 ordena ascendentemente por el par mínimo (r, i) y desempata por QID. Si F es el conjunto de formas consultadas y Q(f) contiene las búsquedas de la misma forma, R1 calcula:

$$
s_{\mathrm{R1}}(e)=\sum_{f\in F}\max_{q\in Q(f):\,e\in q}\frac{1}{20+r_q(e)} .
$$

Una forma sin coincidencia aporta cero. R1 ordena de mayor a menor puntaje y usa el orden de R0 al empatar. Las búsquedas de una forma en varios idiomas aportan solo la mejor posición para esa forma. El modelo opera con los primeros 15; los cortes 30 y 50 localizan candidatos desplazados.

Las etiquetas y descripciones se ordenan en la secuencia la/en aplicada a cada campo. Se recurre al QID si no hay etiqueta y se conserva una descripción vacía si falta. Los alias se concatenan en ese orden y se deduplican. Se extrajeron P31 y fechas P569/P570. El modo de evidencia de la captura principal preservó P279 con hasta dos niveles y 250 clases, y las propiedades P1317, P1449, P1559, P1584, P571 y P9736. Los candidatos se canonizan si hay un mapeo válido. En la captura principal la tabla de redirecciones observadas quedó vacía.

Las peticiones secuenciales identifican el cliente, usan maxlag=5 y un intervalo base entre solicitudes. Las respuestas válidas se almacenan por hash de endpoint y parámetros. El transporte puede guardar una pausa reanudable con Retry-After y espera creciente. Una búsqueda faltante o incompleta recibe un estado propio y una respuesta completa vacía se conserva como tal. R0 y R1 comparten la captura principal. El suplemento y los dos perfiles C61 tienen capturas propias. El archivo A15 utiliza candidatos archivados del experimento histórico y sirve como antecedente de otra captura.

| Perfil | R@1 | R@5 | R@10 | R@15 | R@30 | R@50 | MRR@50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Superficie | 127 | 186 | 203 | 207 | 217 | 217 | 0,253 |
| Superficie y lema | 159 | 293 | 367 | 374 | 387 | 388 | 0,371 |
| R0 con variantes | 171 | 330 | 367 | 380 | 437 | 443 | 0,401 |
| R1 | 216 | 382 | 413 | 426 | 438 | 443 | 0,459 |
| A15 archivado | 170 | — | — | 378 | 378 | 378 | 0,365 |

Las columnas R@k muestran el numerador de Recall@k y comparten N=601. Dividir por 601 da la tasa. El MRR@50 es la media del inverso de la posición del primer QID aceptado, con cero si queda fuera de 50.

# D. Ranking, fórmulas, pesos y umbrales

La mención se codifica como la forma textual seguida de « . » y el contexto con la mención marcada, típicamente hasta 150 caracteres por lado. La ficha se codifica con la primera etiqueta disponible, « : » y la primera descripción. Sentence Transformers aplica el pooling del checkpoint. La señal es el producto escalar de vectores normalizados, acotado a [−1, 1].

Sea \(E\) esa similitud coseno, \(T\) la compatibilidad de tipo, \(F\) la similitud de forma, \(L\) el indicio léxico de latín y \(H\) el ajuste biográfico:

$$
S=0.45E+0.25T+0.15F+0.05L+1.00H.
$$

- \(T=1\) si P31 intersecta la lista esperada para el tipo, \(0.2\) ante P31 disponible discordante, \(0.3\) si falta P31 en un tipo con lista y \(0.5\) si no hay lista para el tipo. La campaña usa la etiqueta literal para este cálculo, con listas PERSON, LOC y NORP en jaiio_v1.py.
- \(F\) es el mayor valor de token_sort_ratio/100 para superficie o lema frente a primera etiqueta y alias en minúsculas. La mejor coincidencia con alias se multiplica por 1,05 antes del máximo. El ranking requiere RapidFuzz. El control independiente de similitud de cadenas usa SequenceMatcher.
- \(L\) es el número de palabras únicas de la primera descripción que coinciden con el conjunto {in, et, de, est, nomen, uxor, filius, filia, rex, urbs, via}, dividido por tres y con tope uno. Se usa minúscula y separación por espacios.
- \(H\) usa nacimiento y muerte de precisión de año o mejor, con un año único válido por propiedad. Si falta un extremo, las fechas son inválidas o no aplica el intervalo de Catulo, vale 0. Si el solapamiento con [−84, −54] es nulo o negativo, vale −0,20. Con solapamiento positivo \(d\), vale \(0.30\min(d/30,1)\).
- Los empates se resuelven por orden estable de recuperación. El ranking que decide por sí solo emite un QID si la primera opción llega a 0,30. Una lista vacía y una lista con primera puntuación inferior al umbral generan estados distintos.

En la ablación se fija en cero un coeficiente por vez y se conserva el umbral. El cambio combina efectos en ordenamiento y aceptación. Sobre 648 menciones, las caídas mayores corresponden a tipo (330→91) y forma (330→266). Al desactivar embeddings, se emiten 472 enlaces frente a 611 del ranking completo y los aciertos pasan de 330 a 308. Se evaluaron grillas complementarias de umbrales y pesos sobre sus propias cohortes.

# E. Inventario de experimentos

| Familia | Diseño y alcance |
|---|---|
| Dummy y FULL690 | Validación de esquema en 96 entradas. Replays, calibración, cascadas y controles posicionales archivados con sus referencias. |
| FIRST50 | Pruebas de recuperación, contexto, modos de decisión y NER con cortes provisionales. El número evaluable difiere entre pilotos. |
| A15, R0 y R1 | A15 antecedente. R0 y R1 contrastados en captura común. |
| P1/P4 | Comparación pareada exploratoria en 49 casos. La opción NIL requiere evidencia independiente. |
| NER y enclíticos | Dos versiones de LatinCy y pruebas complementarias con CLTK. |
| Maestra P2 | 36 rutas inferidas de Kev/Luna y cascadas simuladas. Principal, suplemento y dos perfiles C61. |
| Sensibilidad | Subconjuntos por poema, tipos, cobertura y orden. Sus referencias y métricas se indican en las tablas adjuntas. |
| NIL | Pilotos previos y diagnóstico de abstención. La evaluación automática de NIL queda diferenciada de la puntuación positiva. |

# F. Prompts, formatos de opciones y parseo

El archivo Prompts completos (PROMPTS_COMPLETOS.md) reproduce los literales P1, P2 y P4, con hash por instrucción. Describe el estado, criterio, rol efectivo de cada campo y esquema de salida. Ambos decisores reciben los mismos campos de estado en P2. Kev usa SystemOne y Luna recibe un objeto elección con esquema JSON estricto. Se incluyen un ejemplo de P2 (EJEMPLO_P2_ANONIMIZADO.md) y ejemplos de P1 y P4 (EJEMPLOS_P1_P4_ANONIMIZADOS.md) con solicitudes y respuestas archivadas y anonimizadas. P2 permite solo QID ofrecido o NO_CANDIDATE. En el servidor Kev se rechaza el resultado si el contexto fue truncado. Luna almacena la reserva antes de llamar y valida el estado completado y la pertenencia de la respuesta a la lista. Reintentar una reserva sin respuesta exige reconciliación para evitar cobros duplicados.

# G. Tamaño y orden de listas

Directo@15 usa el orden de R0 o R1. Reranking@5 y @10 muestran el prefijo de la lista LaBSE. En el lote de 601, 426 de las listas R1 a quince contienen un QID aceptado. Al mostrar cinco candidatos tras el ranking lo mantienen 409 y al mostrar diez, 425. En el piloto FIRST50 de selección directa, la inversión y la permutación modificaron efectivamente las listas en 47 observaciones. En esas 47 observaciones, Luna cambió 14 decisiones al invertir y 11 al mezclar. Kev-9B cambió 13 y 10, respectivamente. Kev-4B cambió 15 y 11. Los recuentos corresponden a selección directa. En las rutas archivadas de reranking de ese ensayo, el orden se reconstruía antes de presentar la lista, por lo que los payloads comparados resultaron idénticos. No constituyen evidencia de una permutación efectiva de la lista final.

En el ensayo exploratorio de selección directa sobre FULL690, se compararon las listas original, invertida y reordenada aleatoriamente con candidatos e instrucciones constantes. En las 661 observaciones en que cambió el orden, Kev-9B modificó 208 decisiones al invertir (31,47 %) y 137 al mezclar (20,73 %); Luna modificó 127 (19,21 %) y 122 (18,46 %), respectivamente. En un piloto separado con Kev-9B, la permutación posterior al ranking combinado de los cinco candidatos ofrecidos modificó entre cuatro y cinco decisiones de las 40 observaciones con cambio efectivo de orden. La exactitud global fue 21/42 (0,500) para todas las variantes. Los resultados corresponden a ensayos exploratorios y no a la campaña definitiva. La selección directa y el reranking de la campaña definitiva modifican simultáneamente el orden y el tamaño máximo de la lista; su comparación no aísla el efecto posicional.

# H. Controles léxicos y ontológicos

BM25 es una implementación local del control sobre la lista fija de R1 (Robertson y Zaragoza, 2009). Cada documento contiene los términos de etiquetas y alias, sin descripciones. Se hace casefold y se tokenizan secuencias de letras por una expresión regular. Se deduplican las etiquetas y los alias que dan la misma secuencia de tokens. Cada forma de consulta se tokeniza y se calcula el puntaje por separado, con términos únicos dentro de la forma. Con \(k_1=1.2\), \(b=0.75\) e IDF \(\log(1+(N-df+0.5)/(df+0.5))\), se conserva el máximo sobre las formas. Los empates mantienen el orden original.

SequenceMatcher usa el máximo ratio entre cada forma de consulta y cada etiqueta o alias. Un control de fusión combina el orden de recuperación, BM25 y SequenceMatcher con RRF de constante 20. El filtro ontológico descarta incompatibilidades explícitas detectadas en el grafo acotado de clases. La ausencia de una clase o jerarquía suficiente se conserva como evidencia incompleta.

| Control sobre lista fija | QID correcto en primer lugar | QID correcto en algún lugar de la lista |
|---|---:|---:|
| Orden R1 | 216/601 | 426/601 |
| BM25 | 78/601 | 426/601 |
| SequenceMatcher | 225/601 | 426/601 |
| RRF léxico complementario | 188/601 | 426/601 |
| Filtro ontológico explícito | 227/601 | 426/601 |

# I. NER, lematización y enclíticos

La comparación general de NER abarca los 108 poemas y las 734 ocurrencias del inventario auditado. Se incluyen los dos perfiles nativos de LatinCy. Se informa el recall con límites exactos y con límites exactos y un tipo admitido. El CSV por criterio (Tablas/NER_por_criterio.csv) incluye también el solapamiento parcial y los resultados de ambos perfiles en C61. El CSV de C61 por referencia (Tablas/NER_vs_referencias.csv) añade el modular original con sus intervalos reproyectados al TXT de evaluación. La cobertura exhaustiva de C61 permite estimar precisión y F1. Se aplica una correspondencia uno a uno entre detecciones y ocurrencias de referencia. GPT-4.1 original no participa de ninguna evaluación posicional; la alineación histórica descrita en A.1 se utiliza para EL sobre ocurrencias alineadas, no para evaluar su NER. Se incluye C68b en la comparación de los dos perfiles actuales. En Ityli, LatinCy 3.8.0 predijo LOC y LatinCy 3.9.8 predijo PERSON. La corrección del tipo de referencia reduce de 501 a 500 los aciertos de typed_any_of de LatinCy 3.8.0; los 536 de LatinCy 3.9.8 no cambian. Los recuentos de C61 se conservan.

| Perfil (108 poemas) | Límites exactos | Solapamiento parcial | Límites y tipo admitido |
|---|---:|---:|---:|
| LatinCy 3.8.0 | **642/734 (0,875)** | **653/734 (0,890)** | 500/734 (0,681) |
| LatinCy 3.9.8 | 617/734 (0,841) | 625/734 (0,851) | **536/734 (0,730)** |

Las celdas indican aciertos sobre la referencia y recall entre paréntesis. Los valores se presentan con tres decimales a partir de `NER_por_criterio.csv`. El criterio con tipo corresponde a `typed_any_of`. El inventario general no es exhaustivo y solo permite informar el recall de las menciones anotadas. Los restantes criterios diagnósticos del CSV se conservan bajo sus identificadores originales.

En C61, con el GT auditado exhaustivo, los resultados con límites exactos y tipo admitido son:

| Sistema | Aciertos/N | Predicciones | P | R | F1 |
|---|---:|---:|---:|---:|---:|
| LatinCy 3.8.0 | 52/85 | 58 | 0,897 | 0,612 | 0,727 |
| LatinCy 3.9.8 | **78/85** | 80 | **0,975** | **0,918** | **0,945** |
| Modular original (reproyectado) | **78/85** | 80 | **0,975** | **0,918** | **0,945** |

El CSV por referencia conserva también los recuentos diagnósticos sobre los inventarios históricos de C61; no se informa precisión ni F1 para esas referencias no exhaustivas.

El piloto de 18 menciones verificadas de enclíticos usó 12 poemas. El perfil nativo 3.9.8 obtuvo 12 aciertos exactos y tipados, CLTK solo obtuvo uno, el suplemento de CLTK sobre LatinCy mantuvo 12. El control ampliado conservó 446 anotaciones verificadas y registró 315 aciertos exactos tipados para LatinCy nativo, 314 al suplementar con CLTK y 315 cuando las intervenciones se aplicaron tras revisión. Las ganancias o pérdidas en esos ensayos se interpretan sobre la cohorte anotada del piloto.

# J. Modelos decisorios y rutas

Se integraron 18 rutas inferidas por modelo. Tres modalidades (directo@15 y reranking@5/@10) se aplicaron a R0 y R1 del principal, a R0 y R1 del suplemento y a los dos perfiles del C61. Esto da seis rutas por bloque y familia. LaBSE sin decisor, las ablaciones y las cascadas se calcularon por separado a partir de la recuperación, las señales y las salidas guardadas. Comparaciones EL completas (Tablas/EL_completo.csv).

# K. Cascadas y recursos computacionales

Se conserva el primer candidato del ranking si el puntaje llega a 0,30 y, cuando hay segunda opción, el margen llega a 0,05. La abstención o el incumplimiento delegan a una respuesta guardada de Kev o Luna para cinco o diez candidatos. En listas vacías no se hace una consulta efectiva. La simulación a diez reduce entradas con delegado de 663 a 384 en el lote de 685. El coste por ruta y las latencias de cascada se derivan de solicitudes reutilizadas, con sus estados de caché originales.

La planificación de Luna contabilizó 4.818 decisiones lógicas. De ellas, 147 tenían listas vacías. Quedaron 4.671 solicitudes aplicables y 1.737 coincidencias de payload, con 2.934 respuestas completadas únicas. El ledger suma 1.509.763 tokens de entrada y 207.725 de salida, con tarifas de USD 0,125 y 0,50 por millón. Cada solicitud se redondeó hacia arriba al microdólar. La suma verificable asciende a USD 0,293839. Una reserva previa de USD 0,001816 carece de confirmación. El archivo de recursos (Tablas/Recursos_principal.csv) consigna por ruta solicitudes lógicas, latencias sin caché, tokens, reutilización y estimaciones de delegación.

# L. Resultados exhaustivos de C61

C61 contiene 85 ocurrencias, 84 enlazables. La precisión integral divide los aciertos por todos los enlaces emitidos en el poema, incluidas detecciones incorrectas. Un acierto requiere límites exactos, tipo admitido y alguno de los QID del conjunto de referencia. El recall divide los aciertos por las 84 menciones enlazables. Las 60 apariciones de Hymen o Hymenaee se contabilizan por separado. LatinCy 3.9.8 con Luna reranking@10 acertó 60/60 y 12/24 de las restantes. LatinCy 3.8.0 con esa ruta acertó 35/60 y 11/24. El CSV integral de C61 (Tablas/C61_integral.csv) incluye el sistema modular original y todas las modalidades comparadas. El modular se evaluó con intervalos reproyectados y los QID de sus salidas archivadas (sección A.1); GPT-4.1 no se incluyó. El modular obtuvo 54/84 aciertos (80 enlaces emitidos, F1 de 0,659), frente a 72/84 con LatinCy 3.9.8 y Luna en reranking@10 (75 enlaces emitidos, F1 de 0,906). El CSV conserva todas las rutas elegibles y los recuentos históricos de C61; los campos de precisión y F1 no se informan para la referencia histórica no exhaustiva. El F1 de Luna con cascada@5 y LatinCy 3.9.8 se presenta como 0,888 al redondear el valor archivado de 0,8875 a tres decimales.

# M. Resultados por poema y análisis de sensibilidad

En la muestra final enlazable, C61 reúne 84 menciones y C62 reúne 38. En la corrida principal aportan 58 y 22 casos. R1 incorpora en los primeros quince candidatos el QID aceptado de 29 ocurrencias de C61 y 17 de C62 que R0 situaba más abajo. Para examinar la ventaja de los decisores fuera de esos dos poemas se retiran 80 de las 601 menciones positivas. Sobre 521 quedan 226 aciertos para el ranking LaBSE, 302 para Kev reranking@10, 335 para Luna directo@15 y 339 para Luna reranking@10. Véanse los resultados por poema (Tablas/EL_por_poema.csv) y el análisis de sensibilidad (Tablas/Sensibilidad_por_poema.csv).

# N. Pruebas estadísticas

Para un poema i de tamaño \(n_i\) se guardaron los aciertos de ambos sistemas y su diferencia \(d_i\). La diferencia micro es \(\sum d_i/\sum n_i\); la macro es el promedio de \(d_i/n_i\) por poema. Para el bootstrap se remuestrean poemas completos con reemplazo. Los IC95 % se obtienen por percentiles con interpolación lineal. En la prueba de permutación micro histórica se calcula exactamente la distribución bilateral de \(|\sum_i s_i d_i|\), donde los signos \(s_i\) son equiprobables e independientes bajo la hipótesis nula de intercambiabilidad de los sistemas por poema. Se cuentan todas las combinaciones, incluidos los empates; los poemas con diferencia cero pueden omitirse porque multiplican por igual el numerador y el denominador. Una programación dinámica cuenta las multiplicidades con enteros; se comprobó con una formulación por sumas de subconjuntos. Se conserva el bootstrap histórico de 2.000 réplicas. Los p macro históricos son estimaciones Monte Carlo de 2.000 réplicas, y la campaña principal conserva 10.000 réplicas de bootstrap y permutación. Para las permutaciones simuladas se usa \((1+\#\mathrm{extremos})/(1+B)\); la semilla de los procedimientos simulados es 20261117. McNemar exacto bilateral se conserva como diagnóstico por mención (Durkalski et al., 2003). Los IC95 % son puntuales, sin ajuste por multiplicidad.

El recálculo exacto sustituye el p micro histórico estimado por Monte Carlo. Con 2.000 réplicas, el menor p ajustado alcanzable en la familia original de 192 contrastes era 192/2.001 = 0,095952; el procedimiento anterior no podía alcanzar 0,05. Se mantienen las cohortes, predicciones, estadístico micro, bloques y familias. Se aplicó Holm una sola vez a los 192 p exactos (64 por cada uno de tres cruces de referencia y cohorte). En el pareado de 304 menciones de 86 poemas, Luna reranking@10 obtuvo +22,37 pp frente al modular (IC95 % +15,02 a +28,14 pp; p exacto 4,2954 × 10^−8^; p Holm 7,9464 × 10^−6^) y +10,53 pp frente a GPT-4.1 (IC95 % −3,64 a +25,82 pp; p exacto 0,500; p Holm 1,000). La primera diferencia alcanzó significación; la segunda es descriptiva. C64 aportó 18 de los 68 aciertos netos frente al modular y 31 de los 32 frente a GPT-4.1. La distribución por poema fue: frente al modular, −2×1, −1×2, 0×46, +1×25, +2×6, +3×3, +4×2 y +18×1; frente a GPT-4.1, −4×1, −1×8, 0×65, +1×9, +2×2 y +31×1.

La campaña principal conserva los 32 contrastes y sus valores de permutación simulada. El contraste suplementario directo–reranking@10 de Luna sobre 601 dio +0,50 pp (IC95 % −0,56 a +1,83 pp), p bruto 0,556 y p ajustado 1,000 al incorporarlo a la familia suplementaria de 33. La selección exploratoria de configuraciones y las repeticiones por poema limitan la inferencia fuera del corpus. El archivo Contrastes_historicos.csv contiene los p micro exactos y ajustados reportados por el recálculo; los valores se transcriben con la precisión publicada en la tabla de corrección, para los dos contrastes principales, se comprobaron además los valores exactos a partir de las distribuciones de diferencias por poema indicadas arriba. El archivo Contrastes_principal.csv conserva los 32 contrastes principales.

![Figura S1. Cambio de exactitud al cambiar el GT en las 286 menciones con QID en ambas referencias.](Figura_S1_efecto_del_GT.png){width=100%}

Los 192 contrastes completos se presentan en el apéndice N.1 al final de este suplemento.

# O. Análisis de errores y NIL

Para Luna, R1 y reranking@10, de 601 menciones positivas, 158 carecen de QID aceptado en la unión recuperada, 17 lo tienen por debajo de la primera lista de 15, una queda fuera de la lista de diez ofrecida y 15 contienen un QID aceptado que el decisor no elige. Quedan 410 aciertos. La exactitud condicionada es 410/425 y la exactitud general, 410/601.

NIL es una decisión de referencia humana. La lista vacía y la elección NO_CANDIDATE ante una lista se identifican con la procedencia de la decisión. El ranking también puede abstenerse debajo del umbral. Los NIL no participan de la evaluación de EL positivo. Para evaluar la capacidad de determinar NIL se requiere un protocolo con evidencia y búsqueda independientes de la lista entregada al decisor.

# P. Versiones, hashes y reproducción

La rama oficial del artículo (https://github.com/KharolusIII/amatory-poetry-entity-linking/tree/research/journal-sadio-ejs2027) ofrece el punto de entrada. El TSV reducido del GT final (https://github.com/KharolusIII/amatory-poetry-entity-linking/blob/256a6d20d0223b25ac21699c12fd5de0ffe87c90/data/sadio/gt_final.tsv) se identifica por su revisión específica. La revisión del GT utilizada para puntuar NER (corrección de Ityli) se identifica por https://github.com/KharolusIII/amatory-poetry-entity-linking/blob/f1f5fc23d05f4c609df8eb62cdb5a781255db19b/data/sadio/gt_final.tsv. El código de la extensión se identifica por el commit de la entrega SADIO (https://github.com/KharolusIII/amatory-poetry-entity-linking/commit/3dde69c0c50ae10e20a0c64ac3f3e7ffec5d29d4). El cómputo archivado identifica como base 3b0dfbec774f50a8685906b474a3b014a90d592c y como hash del overlay b72fc837bc79a3ba71f1b929a50afdfb7200e607de8275b2eb96b063a128d2fb. La captura principal se identifica con SHA-256 72e4ee538fec7070aec0eb3f517096543227668c7e73eb1b070d1cfe0e2ebf2c. La del suplemento, 46288672d9e52ae096e565a3e9dc2ef1399e3971908a4bb52294f48c9aff456d. El manifiesto público identifica los TXT y la referencia reducida.

Para reproducir la evaluación, partir del commit citado, identificar los TXT del manifiesto, verificar la referencia y comparar los QID de predicción archivados con los conjuntos aceptados. La comparación posicional usa los perfiles de LatinCy y, para C61, el modular original reproyectado. GPT-4.1 se utiliza en EL histórico sobre las ocurrencias alineadas. Las salidas de diagnóstico de las herramientas de reproducción deben interpretarse según el alcance de las tablas de este estudio. Los CSV históricos de EL y de contrastes conservan sus rótulos archivados (por ejemplo, «GT SADIO 690»); esos rótulos no son los denominadores de las cohortes pareadas de 304 y 286 ocurrencias. Se conservan las predicciones, los recuentos de EL, los IC y los diagnósticos archivados; se actualizan los p micro históricos con el recálculo exacto posterior y las filas de NER afectadas por Ityli. Los resultados por tipo de EL conservan el agrupamiento por tipo suministrado en la corrida original; no son una reagrupación por el tipo revisado. Los CSV de NER y de evaluación integral distribuidos con el suplemento se circunscriben a los sistemas elegibles. La delimitación editorial del alcance no implica una modificación del código ni de las predicciones históricas. Para reproducir la campaña completa, usar los snapshots y señales de las rutas archivadas, verificar su hash y remitir las predicciones guardadas al evaluador. Los pasos locales y Colab del checkout público proporcionan un punto de entrada común. Una nueva captura consultaría Wikidata bajo condiciones temporales distintas. El recálculo a partir de predicciones y cachés conserva las condiciones del estudio y evita inferencia adicional. El suplemento completo tiene como destino: https://github.com/KharolusIII/amatory-poetry-entity-linking/blob/research/journal-sadio-ejs2027/docs/suplementos/Suplemento_Catulo_EJS2027.pdf.

# Q. Ensayos complementarios, preliminares e inconclusos

Las cifras de FIRST50, FULL690 y C61 preliminar se mantienen asociadas a sus referencias. La versión anterior del informe C61 tenía 58 menciones positivas. Las tablas integrales actuales usan la proyección con 84. Kev directo, reranking@5 y reranking@10 en el piloto P1 obtuvieron 33, 33 y 32 aciertos. La comparación P1/P4 de 49 casos (PILOTO_KEV_P1_P4.md) documenta 32 y 31 aciertos, con 27/29 aciertos condicionados en ambas configuraciones. El diagnóstico histórico post-FULL690 identificó 29 invocaciones de Hymenaee en C61 con payload idéntico y un criterio previo que admitía solo la ficha griega. Tres rutas devolvían la ficha romana. Los pilotos de recuperación interrumpidos describen acceso y caché, mientras que los replays con captura completa caracterizan la calidad de búsqueda. Las pruebas de mecanismos de NIL se reservan como antecedentes para un protocolo independiente.



# N.1. Familia histórica de contrastes exactos

Cada fila contiene dos contrastes bilaterales de exactitud micro con el poema como bloque. Holm se aplicó conjuntamente a los 192 contrastes. Los valores están redondeados según la tabla de correcciones del 5 de diciembre. Los valores ajustados ≤ 0,05 se destacan en negrita. Las cohortes y configuraciones se solapan; los 49 contrastes significativos no representan 49 réplicas independientes.

## Referencia original · 286 menciones

| Configuración | Modular p exacto | Modular p Holm | GPT-4.1 p exacto | GPT-4.1 p Holm |
|---|---:|---:|---:|---:|
| A15 · kev-9b direct | 0,02651 | 1,000 | 0,9291 | 1,000 |
| A15 · kev-9b rerank | 0,17763 | 1,000 | 0,77013 | 1,000 |
| A15 · labse | 0,04278 | 1,000 | 0,00203 | 0,23351 |
| A15 · gpt-6-luna rerank | 0,00122 | 0,14533 | 0,99763 | 1,000 |
| A15 · gpt-6-luna direct | 0,0002773 | **0,04104** | 1,000 | 1,000 |
| R0 LaBSE | 0,71557 | 1,000 | 0,0135 | 1,000 |
| R1 LaBSE | 0,71557 | 1,000 | 0,0135 | 1,000 |
| R1 LaBSE sin type | 2,751e−10 | **5,144e−8** | 2,889e−12 | **5,547e−10** |
| R1 LaBSE sin string | 0,00193 | 0,2244 | 7,606e−6 | **0,00121** |
| R1 LaBSE sin latin | 0,76511 | 1,000 | 0,029 | 1,000 |
| R1 LaBSE sin history | 0,40043 | 1,000 | 0,00601 | 0,67359 |
| R1 LaBSE sin embedding | 0,50324 | 1,000 | 0,0007913 | 0,0997 |
| R0 Kev directo15 | 0,00131 | 0,15498 | 1,000 | 1,000 |
| R0 Kev rerank5 | 0,000409 | 0,05645 | 0,99999 | 1,000 |
| R0 Kev cascada5 | 0,00877 | 0,97392 | 0,99252 | 1,000 |
| R0 Kev rerank10 | 1,74e−5 | **0,00273** | 0,99962 | 1,000 |
| R0 Kev cascada10 | 0,00212 | 0,24202 | 1,000 | 1,000 |
| R0 Luna directo15 | 2,768e−8 | **5,148e−6** | 0,83167 | 1,000 |
| R0 Luna rerank5 | 3,211e−7 | **5,747e−5** | 0,98715 | 1,000 |
| R0 Luna cascada5 | 0,0004467 | 0,06075 | 1,000 | 1,000 |
| R0 Luna rerank10 | 4,537e−8 | **8,349e−6** | 0,87967 | 1,000 |
| R0 Luna cascada10 | 0,0005256 | 0,07042 | 1,000 | 1,000 |
| R1 Kev directo15 | 2,779e−5 | **0,00431** | 0,99958 | 1,000 |
| R1 Kev rerank5 | 0,000813 | 0,10081 | 1,000 | 1,000 |
| R1 Kev cascada5 | 0,00877 | 0,97392 | 0,98407 | 1,000 |
| R1 Kev rerank10 | 1,74e−5 | **0,00273** | 0,99962 | 1,000 |
| R1 Kev cascada10 | 0,00212 | 0,24202 | 1,000 | 1,000 |
| R1 Luna directo15 | 2,879e−7 | **5,181e−5** | 0,85468 | 1,000 |
| R1 Luna rerank5 | 5,709e−7 | **9,877e−5** | 0,99195 | 1,000 |
| R1 Luna cascada5 | 0,000678 | 0,08787 | 0,99919 | 1,000 |
| R1 Luna rerank10 | 8,036e−8 | **1,462e−5** | 0,87967 | 1,000 |
| R1 Luna cascada10 | 0,0005256 | 0,07042 | 1,000 | 1,000 | |

En este cruce, 13 de 64 contrastes alcanzan el umbral.

## Referencia auditada · 286 menciones

| Configuración | Modular p exacto | Modular p Holm | GPT-4.1 p exacto | GPT-4.1 p Holm |
|---|---:|---:|---:|---:|
| A15 · kev-9b direct | 0,03341 | 1,000 | 0,97549 | 1,000 |
| A15 · kev-9b rerank | 0,1416 | 1,000 | 0,84761 | 1,000 |
| A15 · labse | 1,000 | 1,000 | 0,04115 | 1,000 |
| A15 · gpt-6-luna rerank | 0,0006759 | 0,08787 | 0,99895 | 1,000 |
| A15 · gpt-6-luna direct | 0,0003278 | **0,0472** | 0,99784 | 1,000 |
| R0 LaBSE | 0,79443 | 1,000 | 0,02482 | 1,000 |
| R1 LaBSE | 0,79443 | 1,000 | 0,02482 | 1,000 |
| R1 LaBSE sin type | 7,465e−11 | **1,403e−8** | 5,575e−11 | **1,054e−8** |
| R1 LaBSE sin string | 0,00121 | 0,14533 | 4,574e−6 | **0,000741** |
| R1 LaBSE sin latin | 0,81972 | 1,000 | 0,04381 | 1,000 |
| R1 LaBSE sin history | 0,44026 | 1,000 | 0,01171 | 1,000 |
| R1 LaBSE sin embedding | 0,28056 | 1,000 | 0,0007217 | 0,09165 |
| R0 Kev directo15 | 0,0003648 | 0,0518 | 0,99992 | 1,000 |
| R0 Kev rerank5 | 0,0002424 | **0,03636** | 0,99997 | 1,000 |
| R0 Kev cascada5 | 0,0005143 | 0,06943 | 0,99983 | 1,000 |
| R0 Kev rerank10 | 9,067e−5 | **0,01387** | 0,99929 | 1,000 |
| R0 Kev cascada10 | 0,0003254 | **0,04718** | 0,99985 | 1,000 |
| R0 Luna directo15 | 3,532e−7 | **6,252e−5** | 0,75155 | 1,000 |
| R0 Luna rerank5 | 6,648e−7 | **0,000113** | 0,96803 | 1,000 |
| R0 Luna cascada5 | 4,587e−6 | **0,000741** | 0,99871 | 1,000 |
| R0 Luna rerank10 | 3,762e−7 | **6,621e−5** | 0,88925 | 1,000 |
| R0 Luna cascada10 | 1,122e−5 | **0,00177** | 0,98951 | 1,000 |
| R1 Kev directo15 | 0,0003017 | **0,04435** | 0,99995 | 1,000 |
| R1 Kev rerank5 | 0,0001527 | **0,02321** | 0,99989 | 1,000 |
| R1 Kev cascada5 | 0,0003205 | **0,04679** | 1,000 | 1,000 |
| R1 Kev rerank10 | 5,695e−5 | **0,00877** | 0,99824 | 1,000 |
| R1 Kev cascada10 | 0,0002062 | **0,03114** | 0,99959 | 1,000 |
| R1 Luna directo15 | 1,809e−7 | **3,273e−5** | 0,62578 | 1,000 |
| R1 Luna rerank5 | 3,826e−7 | **6,695e−5** | 0,95047 | 1,000 |
| R1 Luna cascada5 | 2,653e−6 | **0,0004377** | 0,99709 | 1,000 |
| R1 Luna rerank10 | 6,246e−8 | **1,143e−5** | 0,70193 | 1,000 |
| R1 Luna cascada10 | 3,868e−6 | **0,0006305** | 0,97805 | 1,000 | |

En este cruce, 22 de 64 contrastes alcanzan el umbral.

## Referencia auditada · 304 menciones

| Configuración | Modular p exacto | Modular p Holm | GPT-4.1 p exacto | GPT-4.1 p Holm |
|---|---:|---:|---:|---:|
| A15 · kev-9b direct | 0,05929 | 1,000 | 0,91804 | 1,000 |
| A15 · kev-9b rerank | 0,26838 | 1,000 | 0,69246 | 1,000 |
| A15 · labse | 0,82544 | 1,000 | 0,02646 | 1,000 |
| A15 · gpt-6-luna rerank | 0,0004093 | 0,05645 | 0,99907 | 1,000 |
| A15 · gpt-6-luna direct | 0,0003812 | 0,05375 | 0,9964 | 1,000 |
| R0 LaBSE | 1,000 | 1,000 | 0,02482 | 1,000 |
| R1 LaBSE | 1,000 | 1,000 | 0,02482 | 1,000 |
| R1 LaBSE sin type | 1,262e−11 | **2,398e−9** | 1,15e−11 | **2,196e−9** |
| R1 LaBSE sin string | 0,0007998 | 0,09998 | 1,959e−6 | **0,0003292** |
| R1 LaBSE sin latin | 1,000 | 1,000 | 0,04381 | 1,000 |
| R1 LaBSE sin history | 0,60009 | 1,000 | 0,01171 | 1,000 |
| R1 LaBSE sin embedding | 0,27438 | 1,000 | 0,0003512 | 0,05022 |
| R0 Kev directo15 | 0,00103 | 0,12484 | 0,99992 | 1,000 |
| R0 Kev rerank5 | 0,00102 | 0,12484 | 0,99994 | 1,000 |
| R0 Kev cascada5 | 0,0009972 | 0,12266 | 0,99882 | 1,000 |
| R0 Kev rerank10 | 0,0003813 | 0,05375 | 0,99891 | 1,000 |
| R0 Kev cascada10 | 0,0005616 | 0,07413 | 0,99847 | 1,000 |
| R0 Luna directo15 | 6,252e−7 | **0,0001069** | 0,6691 | 1,000 |
| R0 Luna rerank5 | 5,749e−7 | **9,889e−5** | 0,9167 | 1,000 |
| R0 Luna cascada5 | 3,451e−6 | **0,000566** | 0,99418 | 1,000 |
| R0 Luna rerank10 | 4,322e−7 | **7,52e−5** | 0,76955 | 1,000 |
| R0 Luna cascada10 | 6,953e−6 | **0,00111** | 0,94906 | 1,000 |
| R1 Kev directo15 | 0,00165 | 0,19355 | 0,99997 | 1,000 |
| R1 Kev rerank5 | 0,0006884 | 0,08812 | 0,99982 | 1,000 |
| R1 Kev cascada5 | 0,0006678 | 0,08748 | 1,000 | 1,000 |
| R1 Kev rerank10 | 0,0002567 | **0,03825** | 0,99759 | 1,000 |
| R1 Kev cascada10 | 0,0003813 | 0,05375 | 0,99686 | 1,000 |
| R1 Luna directo15 | 8,366e−7 | **0,0001414** | 0,59642 | 1,000 |
| R1 Luna rerank5 | 3,324e−7 | **5,917e−5** | 0,88707 | 1,000 |
| R1 Luna cascada5 | 2,014e−6 | **0,0003363** | 0,98942 | 1,000 |
| R1 Luna rerank10 | 4,295e−8 | **7,946e−6** | 0,5 | 1,000 |
| R1 Luna cascada10 | 2,553e−6 | **0,0004238** | 0,91224 | 1,000 | |

En este cruce, 14 de 64 contrastes alcanzan el umbral.

# Archivos complementarios

Los archivos se distribuyen con sus nombres originales para conservar la trazabilidad y las referencias internas. Los CSV conservan la precisión archivada salvo las columnas micro históricas, transcritas con la precisión disponible de la revisión exacta (con comprobación adicional de los dos contrastes principales), y las filas de NER actualizadas a partir de sus recuentos. Los nombres se conservan para trazabilidad.

| Archivo | Contenido |
|---|---|
| NER_por_criterio.csv | NER de LatinCy sobre 108 poemas y C61. |
| NER_vs_referencias.csv | NER de C61 por inventario y sistema elegible. |
| C61_integral.csv | Enlace integral de C61, rutas actuales y modular histórico. |
| EL_completo.csv | Resultados completos de EL por cohorte. |
| EL_por_poema.csv | EL por poema. |
| EL_por_tipo.csv | EL por tipo de entidad. |
| Recuperacion_completa.csv | Recuperación y cortes. |
| Contrastes_historicos.csv | 192 contrastes históricos. |
| Contrastes_principal.csv | 32 contrastes principales. |
| Recursos_principal.csv | Recursos y latencias por ruta. |
| Sensibilidad_por_poema.csv | Sensibilidad en EL por poema. |
| PROMPTS_COMPLETOS.md | Instrucciones y esquemas de respuesta. |
| PILOTO_KEV_P1_P4.md | Piloto pareado P1/P4. |
| EJEMPLO_P2_ANONIMIZADO.md | Ejemplo de solicitud y respuesta P2. |
| EJEMPLOS_P1_P4_ANONIMIZADOS.md | Ejemplos P1/P4. |
| Figura_S1_efecto_del_GT.png | Figura S1 con denominaciones armonizadas con la figura 3 del artículo. |
