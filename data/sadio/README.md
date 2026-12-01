# Referencia de Catulo para SADIO

`gt_final.tsv` contiene 734 ocurrencias aceptadas para NER en el corpus de 108 TXT. Hay 648 con al menos un QID admisible y 86 con decisión de referencia NIL. La adjudicación final incluye el cotejo de la referencia heredada y las ocurrencias recuperadas. Algunos enlaces del suplemento aplican decisiones documentadas de correferencia.

- `id` identifica la ocurrencia. `poema` remite al nombre de fichero en [el corpus](../../input/Catulo).
- `entidad` es el literal exacto del span. `inicio` y `fin` son índices Unicode con inicio incluido y fin excluido, sobre UTF-8 decodificado con saltos LF y sin normalización morfológica u ortográfica. El TSV admite literales multilínea entre comillas.
- `tipo` contiene la categoría; `NORP;LOC` y otros compuestos admiten los tipos listados en la evaluación por alternativas.
- `decision` admite `LINKED`, `ANY-OF` o `NIL`. En `qid_aceptados`, el punto y coma separa los identificadores válidos para esa ocurrencia. La lista queda vacía para NIL, una decisión sobre la evidencia revisada.

[Manifest de integridad](manifest.json) · [Referencia JAIIO de 723 filas históricas](../../ground_truth_with_spans.csv)
