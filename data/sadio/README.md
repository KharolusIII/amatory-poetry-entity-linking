# Referencia de Catulo para SADIO

[gt_final.tsv](gt_final.tsv) contiene 734 ocurrencias aceptadas para NER en el corpus de 108 TXT. Hay 366 con un QID aceptado, 282 con varios QID aceptados y 86 con decisión de referencia NIL. La unidad de evaluación es cada aparición de la mención en el poema. La adjudicación final incluye el cotejo de la referencia heredada y las ocurrencias recuperadas. Algunos enlaces del suplemento aplican decisiones documentadas de correferencia.

- `id` identifica la ocurrencia. `poema` remite al nombre de fichero en [el corpus](../../input/Catulo).
- `entidad` es el literal exacto del span. `inicio` y `fin` son índices Unicode con inicio incluido y fin excluido, sobre UTF-8 decodificado con saltos LF y sin normalización morfológica u ortográfica. El TSV admite literales multilínea entre comillas.
- `tipo` contiene la categoría; `NORP;LOC` y otros compuestos admiten los tipos listados en la evaluación por alternativas.
- `decision` admite `LINKED`, `ANY-OF` o `NIL`. En `qid_aceptados`, el punto y coma separa los identificadores válidos para esa ocurrencia. En EL positivo, cualquiera de los QID aceptados cuenta como acierto. La lista queda vacía para NIL, que registra que la auditoría no encontró un enlace defendible con la evidencia consultada.

El [manifiesto de integridad](manifest.json) registra los SHA-256 del TSV y de los 108 TXT de la edición experimental. La referencia pública amplía la anotación de Nusch et al. (2026). [Artículo de JAIIO](https://revistas.unlp.edu.ar/JAIIO/article/view/22179) · [Referencia JAIIO de 723 filas históricas](../../ground_truth_with_spans.csv)
