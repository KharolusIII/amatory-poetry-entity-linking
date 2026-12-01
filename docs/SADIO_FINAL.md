# Reproducción de la campaña de Catulo para SADIO

La notebook y la terminal ejecutan `python -m catulo_el.ejs2027.release`. La notebook prepara el entorno, construye el comando y transmite credenciales desde los secretos de Colab. El módulo ejecuta la campaña y escribe sus informes.

## Inicio

Cloná la rama `research/journal-sadio-ejs2027`. Se usó Python 3.11 para las pruebas locales. En una terminal con entorno virtual activo, desde la raíz del repositorio:

```sh
python -m pip install -e ".[test]"
python -m catulo_el.ejs2027.release validate
python -m catulo_el.ejs2027.release compare-jaiio --output runs/comparacion
python -m pytest -q
```

`validate` verifica la huella del TSV, los TXT, los intervalos y sus decisiones. `compare-jaiio` reproyecta las predicciones publicadas de JAIIO y reproduce las comparaciones de sus dos sistemas con ambas referencias. Los 304 spans pareados requieren una coincidencia exacta y una mención enlazable incluida en la campaña principal. El efecto de la revisión del GT se mide sobre las 286 menciones con QID en ambos inventarios históricos. [Artículo JAIIO](https://memorias.lifia.ar/publications/entity-disambiguation-and-linking-in-catullan-poetry-toward-an-enriched-digital-edition-and-a-knowledge-graph)

## Corrida con modelos

```sh
python -m pip install -e ".[ejs2027,labse,luna]"
python -m catulo_el.ejs2027.release run --output runs/sadio-final --install-ner latincy398
```

- **NER.** `--install-ner latincy398` usa LatinCy 3.9.8 en un entorno separado. Para incorporar el perfil histórico, agregá `--install-ner latincy380 --legacy-wheels /ruta/ruedas`. El directorio debe contener `la_core_web_lg-3.8.0-py3-none-any.whl` y `spacy_lookups_data-1.0.5-py2.py3-none-any.whl` con la tabla latina original. El programa verifica ambos SHA-256. También podés especificar un intérprete ya configurado con `--ner-python PERFIL=/ruta/python`. Cada perfil ejecuta NER en 108 poemas y habilita la evaluación integral exhaustiva de C61.
- **LaBSE.** El módulo descarga la revisión registrada del codificador. Agregá `--device cuda` para usar la GPU con LaBSE. `--labse` permite reutilizar su directorio de snapshot local. La ponderación de las cinco señales vive en [campaign.json](../configs/ejs2027/campaign.json).
- **Kev.** En Linux con CUDA, agregá `--start-kev` para iniciar el servidor fijado con `uv`, o `--kev` para usar ese servidor ya iniciado en el puerto local 8009. La corrida verificará el checkpoint y la configuración. En Windows, ejecutá el flujo completo con Kev desde WSL2 con GPU o desde Colab. [Modelo Kev-9B](https://huggingface.co/jaredpalmer/kev-9b)
- **Luna.** Definí `OPENAI_API_KEY` en el entorno o en Secretos de Colab. Agregá `--luna-budget PRESUPUESTO_USD --luna-rates PRECIO_ENTRADA PRECIO_SALIDA` con los precios verificados por millón de tokens. Consultá `plan_luna.json` después de la preparación. `luna.sqlite` conserva los estados de las solicitudes. Una reserva pendiente exige revisar su estado antes de cualquier reintento con coste. [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)
- **Wikidata y reanudación.** Reutilizá el mismo `--output` para continuar con las mismas opciones. Se conservan las consultas, la espera indicada por el servidor, el snapshot validado, las características LaBSE y las predicciones terminadas. Usá otro directorio cuando cambies la configuración o los perfiles de NER. Hay que repetir el montaje de Drive al cambiar de entorno en Colab. [Política de API de MediaWiki](https://www.mediawiki.org/wiki/API:Etiquette)

## Flujo y unidades de análisis

1. Validar los textos y el GT. Para EL se suministran los spans. Para end-to-end, LatinCy genera los spans a partir del TXT en C61.
2. Construir consultas de Wikidata a partir de superficie, lema disponible y variantes automáticas, en latín e inglés. R0 retiene la mejor posición de búsqueda. R1 suma evidencia de distintas formas a partir de su mejor resultado entre idiomas. La referencia se usa para puntuar los resultados.
3. Normalizar redirecciones, conservar el orden de la API y reunir hasta 15 candidatos por brazo. Guardar la información de Wikidata y la procedencia de la recuperación. LaBSE compara el contexto y la mención con la primera etiqueta y descripción de cada candidato. El ranking agrega señales de tipo, forma, información en latín e historia. La prueba de ablación anula una señal por vez.
4. Comparar el primer candidato del ranking con selección directa sobre hasta 15 candidatos, reranking de los primeros 5 y 10, y cascadas simuladas con un criterio fijo de delegación. Kev y Luna reciben el identificador del poema, tipo, forma, lema disponible y contexto marcado. Para cada opción se incluye su QID, primera etiqueta y primera descripción disponible. La lista también ofrece abstención.
5. Emitir tablas con denominadores. EL positivo mide la elección de un QID aceptado. El NER general mide la recuperación de las ocurrencias anotadas. C61 tiene cobertura exhaustiva para calcular precisión y F1 de detección y del flujo completo. Los contrastes pareados agrupan por poema.

[Diagrama editable Graphviz](sadio_workflow.dot) · [Esquema de la referencia](../data/sadio/README.md) · [Créditos](../NOTICE.md)

La campaña del artículo usa una captura congelada y una vista de trabajo de los textos con lemas previamente preparados. Esta réplica pública usa los TXT publicados y los lemas recuperados por los perfiles instalados. Con una nueva captura pueden cambiar los candidatos, los resultados y el coste. Las tablas del artículo proceden de la corrida archivada y su reevaluación con el GT cerrado. El snapshot y las predicciones completas correspondientes se conservan en el archivo de investigación.
