# Auditoría posterior independiente — FULL690

Esta carpeta es un derivado analítico. No se cambia el pipeline, la referencia,
los snapshots ni las predicciones; no se ejecutan modelos, parser, API pagas ni
consultas nuevas de Wikidata. No hay autorización de commit/push para esta tarea.

## Reproducción

Entorno utilizado: Python 3.11 con `openpyxl`, `reportlab` y `pytest` ya instalados.

```powershell
py -3.11 auditoria_post_full690/scripts/capturar_evidencia.py --project "H:\Mi unidad\A___Doctorado\Tareas_PLN\04_PLN_y_TEI\Entity Linking\Journal SADIO" --repo "E:\GitHub\amatory-poetry-entity-linking" --out "E:\GitHub\amatory-poetry-entity-linking\auditoria_post_full690"
py -3.11 auditoria_post_full690/scripts/auditar.py --out "E:\GitHub\amatory-poetry-entity-linking\auditoria_post_full690"
py -3.11 -m pytest auditoria_post_full690/tests -q
```

La captura es reanudable. `evidencia/fuentes.json` contiene rutas y hashes de los
archivos copiados literalmente. `evidencia/predicciones_original.jsonl` conserva
todos los campos JSON de 5.556 predicciones originales normalizados en un
contenedor analítico, junto con el SHA256 de los bytes del archivo original y su
ruta. El hash original no es el del JSON reserializado. Los resultados del análisis
pueden regenerarse sin acceder a Drive usando esas copias.

Se incluyen las cinco configuraciones auditadas para las 690 menciones y las 31
variantes para las 81 menciones de los poemas 61/62. Se utiliza orden original,
con referencia fallback ON y OFF separadas. Las posiciones no guardadas después
del top 10 de LaBSE no se inventan. La numeración versal es la del TXT local, no
una normalización silenciosa a otra edición.

Los XLSX dejan vacíos los campos de decisión humana. Los indicadores estructurales,
discrepancias y lecturas filológicas propuestas no modifican el gold ni prueban que
sea incorrecto. Las categorías de error usadas para sumar son disjuntas; las
etiquetas de referencia son adicionales y pueden solaparse.

Las fuentes externas de métrica/edición se registran en el informe y en
`resumen_auditoria.json`. No se incorporan nuevos candidatos de esas fuentes.
