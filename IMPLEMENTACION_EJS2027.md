# Implementación técnica EJS-SADIO 2027

## Repositorio y evidencia

El tag `jaiio-2026` apunta a `22268a2`, extremo de la rama de la entrega JAIIO. El prerelease `v0.2.0-alpha.1` fija el commit `9c84719` con la auditoría posterior a FULL690. Las copias de evidencia tienen el atributo Git `-text` para que los hashes sobrevivan al checkout en Windows. El snapshot, las predicciones y los informes heredados sirven como fuentes de solo lectura. El libro `Catulo_GT_cotejo_integrado_690_SADIO_JAIIO.xlsx` queda bajo la auditoría filológica del investigador.

| Componente | Trabajo JAIIO y FULL690 | Implementación EJS-SADIO | Condición de comparabilidad |
|---|---|---|---|
| Referencia | JAIIO original y aceptación operativa de propuestas para FULL690 | Procedencia por fila, versiones congeladas con SHA-256 y políticas de identidad externas | Recalcular con la misma política al comparar. V2 requiere aprobación humana |
| Recuperación | Búsqueda la/en, hasta 15 QID y enriquecimiento SPARQL | A archivado y B independiente, búsqueda por formas documentadas, idioma, alias, posición y enriquecimiento por revisión | Misma cohorte y comparación A@15/B@15 antes de estudiar B@30/50 |
| Ranking | LaBSE con pesos fijos y diez resultados persistidos para FULL690. Scorer original JAIIO aparte | Señales registradas por candidato, ranking completo, cronología configurable y calibración agrupada | Conservar las profundidades de ranking en cada reporte. Las nuevas señales se calculan sobre candidatos fijos |
| Decisión | Directo, reranking@5 y cascada histórica | Shortlists 5/10/15, umbrales recalibrables y permutaciones después del ranking | Misma lista de QID y contexto para medir posición, identificar payloads y respuestas únicas |
| NER | LatinCy previo y 482 filas con offsets en FULL690 | Adaptador versionado, proyección al TXT, matriz de tipos, errores de límites y revisión de predicciones sin pareja | Cotejar la misma edición y los mismos spans. Tratar la cobertura incompleta como provisional |
| End-to-end | EL con mención y tipo de referencia en FULL690 | Poema → LatinCy → recuperación → ranking → decisión con emparejamiento por span | Para evaluación completa se exige anotación exhaustiva. La búsqueda offline por forma se informa como diagnóstico |
| Inferencia | Comparaciones por mención y bootstrap histórico | Micro, macro, bootstrap y permutación por poema, McNemar descriptivo y ajuste Holm | Las particiones de FULL690 siguen siendo exploratorias |
| Coste | Ledger histórico y precálculo | Dry run por candidato, reserva transaccional, caché persistente y reanudación por hash | Comparar experimentos bajo hardware, presupuesto y caché documentados |

## Decisiones y validaciones

- Los conjuntos de QID quedan ligados a cada mención. `RELATIONAL_FALLBACK` exige una relación explícita, un referente exacto de origen, una justificación y aprobación humana. Un grupo macro usa el ID de referente revisado o, en su ausencia, un QID operativo único. Los conjuntos any-of con varios QID quedan fuera de ese segundo mecanismo.
- `NIL` es una decisión de referencia. `NO_CANDIDATE` indica que el decisor no encontró el referente entre sus alternativas. `ABSTAIN` representa una abstención. Se preservan como estados diferentes.
- Los resultados se guardan por mención y configuración con hash de candidatos y ranking. Los archivos de referencia y snapshots finalizados se publican de forma atómica en el sistema de archivos local. El ledger SQLite reserva cada payload antes de enviarlo.
- Los offsets de LatinCy se remapean al TXT con normalización de espacios o saltos de línea. El componente `uv_normalizer` también permite remapear `v/V → u/U` cuando toda la secuencia de caracteres coincide con esa transformación. Cualquier otra diferencia interrumpe la evaluación de esa ejecución. Para una referencia parcial, los spans sin pareja quedan en una cola de revisión.
- El macro por payload agrupa el prompt serializado con contexto, poema, mención, tipo y candidatos en orden. Agrupar evita que una repetición idéntica pese como múltiples decisiones independientes.
- Wikidata B está probado con un transporte sintético que recorre todas las consultas, conserva alias y deduplica antes de fijar tres tamaños. El piloto real encontró `maxlag`. El cliente conserva la verificación TLS, respeta la espera solicitada y reanuda un snapshot desde los checkpoints válidos.

## Diagnóstico técnico Laya/Vega

Se inspeccionó el código que cargó `convaiinnovations/laya` con los subdirectorios predeterminado, `multilingual` y `typed-decisions`, y `laya.load(vegaml='4b')` para Vega. Los tres primeros enviaron `max_len=8192`. La llamada Vega usó el valor por defecto de su backend. El payload contiene el latín del poema y las etiquetas y descripciones recuperadas en los idiomas disponibles, con instrucciones de decisión en inglés. Se comprobaron las etiquetas devueltas, las alternativas NIL y NO_CANDIDATE y los rangos de probabilidades a partir de las respuestas archivadas de 61 y 62.

El paquete `laya` carece de número de versión en el manifiesto de preparación de FULL690. Las respuestas Vega conservan recuentos de tokens y omiten el indicador de truncamiento. Las salidas directas de las cuatro variantes conservaron las 81 etiquetas archivadas por variante y tenían probabilidades en el rango [0, 1]. La versión inglesa devolvió `NO_CANDIDATE` en 75 de sus 81 decisiones directas. La revisión del checkpoint, el tokenizador exacto y los efectos del idioma quedan inconclusos. Laya y Vega quedan fuera de la matriz principal.

## Evidencia y dependencias

El wheel oficial de LatinCy 3.9.0 se verificó con SHA-256. Su dependencia `latincy-preprocess>=0.2.0,<0.3.0` se distribuye para Windows solo como código fuente. La compilación local requiere Rust y herramientas de enlace que el entorno no tenía disponibles. El perfil queda fijado para una ejecución posterior en un entorno con esa dependencia.

La suite conjunta pasó 77 pruebas. El recorrido end-to-end se ejecutó con LatinCy 3.8.0, recuperación por forma en el archivo A y LaBSE sobre 61 y 62. El comando `evaluate` volvió a leer el artefacto de predicciones. Los resultados se detallan en el [informe exploratorio](RESULTADOS_EXPLORATORIOS_EJS2027.md) y los comandos en el [manual](README_EJS2027.md). La ejecución final queda pendiente de la disponibilidad de Wikidata, del servidor y checkpoint elegidos para Kev, de la autorización específica de gasto para Luna y de la referencia humana aprobada.
