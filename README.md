# Reconocimiento y enlace de entidades en la poesía de Catulo

`research/journal-sadio-ejs2027` es la rama de referencia del artículo y reúne el código, la notebook de la campaña final y el GT público. La campaña compara reconocimiento de entidades (NER), recuperación de candidatos en Wikidata y desambiguación. Evalúa LatinCy, LaBSE, Kev-9B y GPT-6 Luna junto con las predicciones archivadas de JAIIO 2026.

| Recurso | Acceso |
| --- | --- |
| Colab | [Campaña maestra](notebooks/Catulo_EJS_Colab_Campana_Maestra.ipynb) |
| Terminal y configuración | [Cómo reproducir el flujo](docs/SADIO_FINAL.md) |
| Referencia auditada | [TSV de 734 ocurrencias](data/sadio/gt_final.tsv) · [Esquema y procedencia](data/sadio/README.md) · [Manifiesto de integridad](data/sadio/manifest.json) |
| Antecedente JAIIO | [Tag jaiio-2026](https://github.com/KharolusIII/amatory-poetry-entity-linking/tree/jaiio-2026) · [GT de 723 filas](ground_truth_with_spans.csv) |
| Citas y atribución | [Créditos](NOTICE.md) · [Datos bibliográficos](CITATION.cff) |

Desde la raíz, con Python 3.11 y un entorno virtual activo:

```sh
python -m pip install -e ".[test]"
python -m catulo_el.ejs2027.release validate
python -m catulo_el.ejs2027.release compare-jaiio
```

La notebook empieza con la misma validación. Las inferencias, la GPU y el uso de API de pago se eligen en la configuración. La evaluación positiva usa los QID admitidos en la referencia. La evaluación end-to-end se presenta para el carmen 61, que cuenta con anotación exhaustiva.
