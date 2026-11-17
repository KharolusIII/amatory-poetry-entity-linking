# Evidencia exploratoria EJS-SADIO

`REFERENCE_STATUS = PROVISIONAL`. Los informes usan la referencia operativa y la evidencia archivada de FULL690.

| Análisis | Artefactos |
|---|---|
| Regresión y resultados globales | [Regresión](regression.json), [tabla global](global.csv), [exactitud](accuracy.svg), [Recall@k](recall.svg), [etapa de los errores](errors.svg) |
| Poemas, tipos y repetición | [Por poema](by_poem.csv), [por tipo](by_type.csv), [por subgrupo](subgroups.csv), [por referente](by_referent.csv), [por prompt agrupado](by_payload.csv), [sensibilidad](sensitivity.csv) |
| Distribuciones | [Poemas](poems.svg), [tipos](types.svg), [repetición](repetition.svg) |
| Inferencia | [Contrastes pareados](paired.csv), [partición por poema](split.json) |
| Ranking local | [LaBSE sobre A](labse-a-summary.json), [ablaciones en CSV](ablation-release.csv), [configuraciones elegidas](ablation-release.json), [simulación de cascadas](cascade_replay.json) |
| NER y end-to-end | [Comparación NER](ner-release.csv), [matrices y grupos para revisión](ner-release.json), [offsets nativos de FULL690](ner-full690-native-offset-check.json), [ocurrencias](occurrences.csv), [end-to-end 61/62](e2e-carmen-61-62.json) |
| Recursos | [Recursos archivados](resources.csv), [resultados de dry run](dry-run-a.json), [auditoría Laya/Vega](laya_response_audit.json) |
