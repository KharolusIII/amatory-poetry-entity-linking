# Referencia de Catulo para SADIO

[gt_final.tsv](gt_final.tsv) contiene 734 ocurrencias aceptadas para NER en el corpus de 108 TXT. Hay 366 con un QID aceptado, 282 con varios QID aceptados y 86 con decisión de referencia NIL. La unidad de evaluación es cada aparición de la mención en el poema. La adjudicación final incluye el cotejo de la referencia heredada y las ocurrencias recuperadas. Algunos enlaces del suplemento aplican decisiones documentadas de correferencia.

- `id` identifica la ocurrencia. `poema` remite al nombre de fichero en [el corpus](../../input/Catulo).
- `entidad` es el literal exacto del span. `inicio` y `fin` son índices Unicode con inicio incluido y fin excluido, sobre UTF-8 decodificado con saltos LF y sin normalización morfológica u ortográfica. El TSV admite literales multilínea entre comillas.
- `tipo` contiene la categoría; `NORP;LOC` y otros compuestos admiten los tipos listados en la evaluación por alternativas.
- `decision` admite `LINKED`, `ANY-OF` o `NIL`. En `qid_aceptados`, el punto y coma separa los identificadores válidos para esa ocurrencia. En EL positivo, cualquiera de los QID aceptados cuenta como acierto. La lista queda vacía para NIL, que registra que la auditoría no encontró un enlace defendible con la evidencia consultada.

El [manifiesto de integridad](manifest.json) registra los SHA-256 del TSV y de los 108 TXT de la edición experimental. La referencia pública amplía la anotación de Nusch et al. (2026). [Artículo de JAIIO](https://revistas.unlp.edu.ar/JAIIO/article/view/22179) · [Referencia JAIIO de 723 filas históricas](../../ground_truth_with_spans.csv)

La revisión del 5 de diciembre de 2026 fija el tipo de *Ityli* (C65, intervalo `[503,508)`) en `PERSON`. La decisión de enlace sigue siendo `ANY-OF` para Q1675357 y Q1675360. La [referencia de la campaña archivada](https://github.com/KharolusIII/amatory-poetry-entity-linking/blob/2789b9a263f1a3957c1a1719f5bb7fa1eff0a3f6/data/sadio/gt_final.tsv) admitía `PERSON;LOC` para esta ocurrencia.

Al puntuar las predicciones archivadas de los 108 poemas con el criterio de límites exactos y tipo admitido, LatinCy 3.8.0 pasa de 501 a 500 aciertos sobre 734 (predijo `LOC` en *Ityli*). LatinCy 3.9.8 conserva 536 aciertos sobre 734 (predijo `PERSON`).
