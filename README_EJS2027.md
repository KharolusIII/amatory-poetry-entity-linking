# Catulo Entity Linking · EJS-SADIO 2027

La rama `research/journal-sadio-ejs2027` desarrolla la extensión del trabajo de JAIIO 2026. La etiqueta `jaiio-2026` identifica la entrega original y `v0.2.0-alpha.1` fija el punto de partida con la auditoría de FULL690. El código nuevo vive en `src/catulo_el/ejs2027`. Las ejecuciones de ejemplo escriben en `runs/ejs2027_pipeline_v2`.

[Implementación](IMPLEMENTACION_EJS2027.md) · [Resultados exploratorios](RESULTADOS_EXPLORATORIOS_EJS2027.md) · [Plan de campaña](PLAN_CAMPANA_EJS2027.md) · [Tablas y figuras](docs/reports/ejs2027/)

## Instalación y regresión FULL690

Desde la raíz del repositorio, en PowerShell:

```powershell
py -3.11 -m pip install -e '.[ejs2027,test,labse]'
$run = 'runs/ejs2027_pipeline_v2'
py -3.11 -m pytest tests auditoria_post_full690/tests -q
py -3.11 -m catulo_el.ejs2027 baseline --out "$run/baseline" --figures
py -3.11 -m catulo_el.ejs2027 occurrences --out "$run/ocurrencias.csv"
```

`baseline` reconstruye las predicciones de cinco sistemas para las 690 menciones, la regresión esperada, las métricas por categoría, los análisis por poema y las comparaciones pareadas. `--full690-run` agrega las cascadas y ablaciones históricas cuando se dispone de los archivos originales por mención. Usá destinos distintos para nuevos informes y configuraciones. Los resultados completos de `link` y `retrieve` verifican sus artefactos y reanudan la misma configuración desde los checkpoints.

## Referencias y revisión humana

```powershell
py -3.11 -m catulo_el.ejs2027 freeze --version JAIIO_ORIGINAL --out "$run/refs/jaiio.json"
py -3.11 -m catulo_el.ejs2027 freeze --version SADIO_OPERATIONAL_V1 --out "$run/refs/operativa.json"
py -3.11 -m catulo_el.ejs2027 freeze --version SADIO_SENSITIVITY --out "$run/refs/sensibilidad.json"
```

`JAIIO_ORIGINAL` usa los QID y tipos originales conservados en la auditoría, con los IDs que permiten cotejarlos con FULL690. `SADIO_OPERATIONAL_V1` y `SADIO_SENSITIVITY` llevan `REFERENCE_STATUS = PROVISIONAL`. La segunda se evalúa con `--policy EXPERIMENTAL_SENSITIVITY` para incluir hipótesis explícitas.

El importador abre el Excel en modo lectura. Para integrar la auditoría humana, proporcioná una hoja o un CSV/JSONL con las columnas canónicas de la tabla. Los offsets son intervalos de caracteres semiabiertos en el TXT de la edición usada y con saltos de línea normalizados a LF.

| Columna | Contenido |
|---|---|
| `mention_id`, `poem_id`, `surface`, `entity_type` | ID estable de FULL690, poema, forma y tipo |
| `start`, `end`, `lemma` | Offsets y lema si están disponibles |
| `source`, `status` | Origen `ORIGINAL`, `OPERATIONAL`, `AI` o `HUMAN` y estado `LINKED`, `NIL` o `PENDING` |
| `exact`, `accepted`, `proposed` | QID exactos, QID adicionales aceptados e hipótesis. En CSV y Excel se admite `Q1\|Q2` |
| `relations` | Lista JSON con `qid`, `exact_qid`, `relation`, `rationale`, `approved` |
| `reviewed`, `occurrence_reviewed` | Booleanos separados para adjudicación del referente y del offset |
| `groups`, `referent_id` | Categorías opcionales, como `divinity`, `mythological` y `formulaic`, e ID de referente revisado |

```powershell
py -3.11 -m catulo_el.ejs2027 freeze --source revisado.xlsx --sheet Exportacion-EJS --version SADIO_HUMAN_REVIEWED_V2 --approval 'Identificador de aprobación explícita' --out "$run/refs/revisado.json"
py -3.11 -m catulo_el.ejs2027 --policy HUMAN_ANY_OF baseline --reference "$run/refs/revisado.json" --out "$run/full690-revaluado"
```

El libro de cotejo conserva su esquema original. La exportación canónica debe reflejar tus decisiones explícitas de tipo, identidad y ocurrencia. La aprobación permite congelar una V2 si coincide la lista de IDs y poemas, cada decisión tiene procedencia humana y cada mención enlazable tiene un referente exacto. Los casos sin offsets pueden seguir siendo evaluables en EL con menciones conocidas. El NER y end-to-end completos requieren una cohorte de spans única, tipada y verificada, además de una declaración explícita de cobertura completa.

## Recuperación, ranking y experimentos

```powershell
$ca = py -3.11 -c 'import certifi; print(certifi.where())'
py -3.11 -m catulo_el.ejs2027 retrieve --online --ca-bundle $ca --sample 15 --out "$run/wikidata-b-15"
py -3.11 -m catulo_el.ejs2027 retrieval-report --snapshot "$run/wikidata-b-15/snapshot.json" --out "$run/recuperacion-ab.json"
py -3.11 -m catulo_el.ejs2027 features --checkpoint $labseLocal --threads 3 --out "$run/labse-a-features.json"
py -3.11 -m catulo_el.ejs2027 link --features "$run/labse-a-features.json" --out "$run/labse-a" --model LaBSE
py -3.11 -m catulo_el.ejs2027 calibrate --features "$run/labse-a-features.json" --out "$run/ablaciones-a.json"
py -3.11 -m catulo_el.ejs2027 dry-run --features "$run/labse-a-features.json" --out "$run/precosto-a.json"
```

`$labseLocal` apunta a un directorio local de Sentence Transformers. Sin `--snapshot`, las menciones conocidas usan los candidatos A archivados. Para B usá `--snapshot` y `--candidate-size 15|30|50` en los comandos de señales e inferencia. Si el snapshot corresponde al piloto, repetí `--sample 15` con la misma semilla. Cada alícuota de B conserva el prefijo del mismo orden inicial y la procedencia de todo el conjunto recuperado. B usa la API pública de búsqueda por etiquetas y alias y enriquece los primeros 50 ítems con revisiones, descripciones, alias y declaraciones. [Documentación de Wikibase](https://www.mediawiki.org/wiki/Wikibase/API)

Para el decisor Kev elegí `--model kev-9b` o `kev-4b` con un servidor del checkpoint indicado en loopback. `--mode direct|rerank|cascade` elige la ruta. `--shortlist 5|10|15` fija los candidatos ofrecidos y `--cascade archivo.json` permite cargar la regla seleccionada. Para medir sensibilidad posicional, usá `--mode rerank --positional`. Cada permutación ocurre después del ranking, con el mismo conjunto de QID y contexto. La ejecución agrupa los payloads idénticos.

Para una prueba de contexto con menciones revisadas, usá `--context 150|300|500|line|stanza|poem --verified-only` en `features` y `link`. Repetí las dos condiciones con y sin `--mark` sobre los mismos IDs. Los TXT delimitan estrofas por líneas en blanco. `occurrences` genera las posiciones posibles y marca duplicaciones. `ner --dependencies` registra dependencias que cruzan versos para revisión filológica.

## NER y end-to-end

Los perfiles `full690` y `documented_historical` verifican versiones exactas de spaCy y LatinCy. Instalalos en entornos de Python distintos. Los pesos de los modelos tienen aproximadamente 300 MB por wheel. [LatinCy 3.9.8](https://huggingface.co/latincy/la_core_web_lg) · [Wheel histórico 3.9.0](https://huggingface.co/latincy/la_core_web_lg/tree/025948f5e1b853639014d37eec127d428727aeed)

```powershell
& $pythonFull690 -m catulo_el.ejs2027 ner --profile full690 --dependencies --out "$run/ner-398.json"
& $pythonHistorico -m catulo_el.ejs2027 ner --profile documented_historical --out "$run/ner-390.json"
py -3.11 -m catulo_el.ejs2027 compare-ner --inputs "$run/ner-398.json" "$run/ner-390.json" --out "$run/ner-comparacion.json"

py -3.11 -m catulo_el.ejs2027 retrieve --online --ca-bundle $ca --ner-output "$run/ner-398.json" --out "$run/wikidata-b-ner"
py -3.11 -m catulo_el.ejs2027 features --ner-output "$run/ner-398.json" --snapshot "$run/wikidata-b-ner/snapshot.json" --checkpoint $labseLocal --out "$run/features-e2e.json"
py -3.11 -m catulo_el.ejs2027 link --ner-output "$run/ner-398.json" --snapshot "$run/wikidata-b-ner/snapshot.json" --features "$run/features-e2e.json" --out "$run/e2e"
```

`ner --poem Catulo_Carmen_061` selecciona el poema completo. `features` y `link` también admiten `--archived-forms` como diagnóstico offline que busca candidatos archivados por superficie y lema. Esa condición sirve para probar la conexión entre NER y EL y queda identificada como `FULL690_ARCHIVED_FORM_LOOKUP`.

`evaluate --results ruta/results.json --reference ruta/revisado.json` vuelve a evaluar predicciones sin invocar decisores. Para end-to-end agregá el `--ner-output` de esa misma ejecución. Para las comparaciones históricas de sistemas, `baseline` genera estadística y tablas CSV con fecha, política, n y hashes, además de SVG opcionales.
