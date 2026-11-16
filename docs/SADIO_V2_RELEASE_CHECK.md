# Auditoría final SADIO v2 — 2026-11-16

Estado: candidato de ingeniería offline, con pendientes que impiden considerarlo listo para experimentos científicos. Esta auditoría no reproduce las métricas del artículo.

## Probado

- [x] Rama research/sadio-pipeline-v2; main y origin/main permanecen en 107dab6.
- [x] Inventario completo del diff frente a main: 45 archivos; solo .gitignore modifica un archivo preexistente. Los demás son adiciones v2. Ningún notebook raíz, CSV, input/, output/ o requirements.txt figura modificado.
- [x] pytest offline: 33 passed. CLI validate-data: 96 registros, 72 base y 24 dirigidos, gold_validated=false. CLI run con configs/offline_smoke.yaml: decisión sintética Q1.
- [x] Guards de gold provisional, IDs duplicados, QID fuera de candidatos, contexto ausente y servidor simulado. NO_CANDIDATE y ABSTAIN no se convierten automáticamente en NIL.
- [x] No se observan claves reales nuevas incrustadas. Kev lee KEV_API_KEY del entorno; los proveedores comerciales son nombres reservados sin implementaciones activas.

## Contraste con v1 y artículo

La auditoría histórica y el contraste previo con el artículo describen 723 menciones, límites 15/10 y umbral 0.3. LaBSE conserva 0.45*emb + 0.25*typ + 0.15*strn + 0.05*lat + hist, TYPE_MAP y época de Catulo. V2 hace estricto el límite 15 y corta a 10; el notebook histórico puede acumular más QID y serializa todos los rankeados. Son diferencias operativas, no equivalencia experimental demostrada. Las consultas ahora tienen timeout, caché y backoff, y el orden de retrieval se conserva por primera aparición.

LatinCyNER conserva lemas y ventana de 150 caracteres; requiere modelo opcional. El lector de menciones gold no entrega QID al retrieval. Los adapters de decisión reciben únicamente candidatos y contexto, con NO_CANDIDATE. GPT histórico seleccionaba entre candidatos; GPT v2 permanece previsto y apagado. La geografía relacionada exige mapa revisado y se informa aparte de exactitud estricta; no equivale Italia con italianos.

El PDF local ASAID-15 no se pudo extraer en esta etapa (sin biblioteca PDF local). El contraste documental usa la auditoría previa del artículo publicado; queda pendiente comprobar identidad entre ese PDF y el adjunto local.

## Pendiente GPU / servicios / entorno

- [ ] LaBSE real y LatinCy: instalar extras/modelos explícitamente y validar dispositivo CPU/CUDA. RapidFuzz y spaCy no estaban instalados durante los tests; se usaron fakes donde correspondía.
- [ ] Kev: servidor oficial y checkpoint verificable, salud real y prueba de inferencia. Laya: instalación y ejecución del checkpoint real. No se iniciaron servicios ni se descargaron pesos.
- [ ] Wikidata real: verificar límites, prefijos SPARQL y respuesta del servicio con opt-in; los tests actuales usan transportes simulados.
- [ ] Colab/Drive y exportación: solo recorrido local CPU previamente probado. La notebook contiene parámetros reservados y usa tablas sintéticas.
- [ ] Entorno aislado limpio: pip check del Anaconda existente falla por requests-mock, fuzzytm, futures, pyicu faltantes y conflictos clyent/nbformat. Son paquetes ajenos a la base sin dependencias de catulo-el. No corregir el entorno global como parte de esta auditoría. Reinstalación editable sin índice solicitada; pip show posterior confirma catulo-el editable, pero no se obtuvo cierre inequívoco de ese proceso durante la inspección.

## Pendiente GT validado / riesgos de diseño

- [ ] 690 es el tamaño declarado por el manifiesto; falta el Excel fuente para verificarlo. Dummy 96 es provisional; no hay métricas científicas obtenidas con él. Los subconjuntos se preservan pero el evaluador no los agrupa automáticamente: quien ejecute debe separarlos explícitamente.
- [ ] Ablaciones: la fórmula LaBSE tiene pesos fijos. Cambiar YAML no implementa las ablaciones anunciadas en el protocolo anterior. Requiere trabajo posterior; no debe afirmarse que ya funcionan.
- [ ] MRR híbrido: ExperimentRecord.ranked contiene ranking primario, incluso cuando el segundo decisor cambia el QID final. La evaluación debe identificar MRR primario y separar métricas de decisión final; hoy no hay ranking secundario comparable. No interpretar ese MRR como MRR de Kev.
- [ ] NER compara IDs suministrados, no realiza alineación de spans entre LatinCy y gold por sí misma. Necesita protocolo de matching previo.
- [ ] El evaluador general no controla relaciones de subset ni valida toda la semántica de outcomes externos. Los adapters aplican guardas, pero datos externos requieren revisión adicional.
- [ ] Snapshots: write_candidate_snapshot produce JSON (lista), no JSONL. Las rutas y hash deben registrarse explícitamente. Los recursos son metadatos proporcionados por el caller, no medición automática.

Estos límites requieren revisión de diseño antes de ejecutar una comparación científica; no se rediseñaron módulos en esta auditoría.

Prompt independiente propuesto para GPT-6 Astra (no ejecutado): «Revisar src/catulo_el/evaluation.py, hybrids.py y labse.py de SADIO v2. Diseñar corrección mínima de MRR primario vs decisión secundaria, denominadores de abstención/sin candidatos y separación por subset. Proponer cómo conectar ablaciones YAML sin alterar defaults históricos. Exigir tests sintéticos y preservar todos los artefactos JAIIO. No cargar modelos, consultar APIs ni modificar main.»

## Qué se ejecuta hoy y comandos manuales

Desde la raíz y con el paquete editable instalado: validación del dummy, lectura opcional de TXT y smoke sintético; adapters/híbridos se prueban por inyección de mocks. La CLI run admite únicamente offline_smoke, no ejecuta la matriz de modelos por YAML. Los modelos reales necesitan preparación adicional.

    py -3.10 -m pytest -q
    py -3.10 -m catulo_el.cli validate-data
    py -3.10 -m catulo_el.cli validate-data --poems-dir input/Catulo
    py -3.10 -m catulo_el.cli run --config configs/offline_smoke.yaml
    py -3.10 -m pip check
    git diff main -- latin.ipynb gpt.ipynb ground_truth_with_spans.csv input output requirements.txt

No se hizo push. Las pruebas reales y los pendientes anteriores permanecen abiertos.
