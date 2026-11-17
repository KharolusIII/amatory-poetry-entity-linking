# SADIO v2 — progreso

## Etapa actual
Etapas 1–9 realizadas; la auditoría final identifica una candidata offline con pendientes de diseño y de validación real. Ver SADIO_V2_RELEASE_CHECK.md. Los cierres de etapas anteriores describen entregas de ingeniería y no garantizan que todos los criterios científicos estén satisfechos.

## Rama y base
- Rama activa: research/sadio-pipeline-v2, creada desde main en 107dab6.
- Estado inicial limpio; main alineada con origin/main.
- No había tags; no se inventó jaiio-2026-v1. No se hizo push.

## Archivos modificados
- docs/SADIO_V2_BRIEF.md — reglas persistentes y alcance SADIO 2027.
- docs/legacy_pipeline_audit.md — inventario, conteos, componentes, discrepancias ASAID-15 y mapa mínimo.
- docs/SADIO_V2_PROGRESS.md — este registro.

No se modificaron notebooks, CSV, entradas ni salidas históricos. Los artefactos adjuntos del dummy no se copiaron al repo.

## Decisiones y hallazgos
- CSV histórico: 723 filas. Manifiesto dummy: fuente de auditoría posterior de 690; se mantienen separados.
- Dummy: 72 casos base + 24 de desafío dirigido; no es gold validado.
- No hay README raíz. Hay configuración fija y lógica duplicada en notebooks.
- El PDF adjunto no tenía extractor local disponible. Se consultó la versión publicada del artículo JAIIO para las secciones solicitadas; las cifras se registran como publicadas, no reproducidas.

## Comandos e inspecciones realizados
- git status --short --branch; git branch -a; git log --oneline --decorate -12; git tag --list.
- git switch -c research/sadio-pipeline-v2 desde árbol limpio.
- Inspección estructural de latin.ipynb, gpt.ipynb, evaluation_bert.ipynb, evaluation_gpt.ipynb y generate_gt.ipynb con PowerShell ConvertFrom-Json.
- Conteo CSV con Import-Csv: 723 filas; conteo de archivos de Catulo y outputs.
- Inspección de requirements.txt y búsqueda de claves/modelos/configuración.
- Consulta del artículo del portal JAIIO. No se ejecutaron notebooks ni inferencia.

## Verificación y limitaciones
- No se ejecutaron tests; la etapa fue documental.
- Python no está disponible en el entorno (el alias python remite a Microsoft Store); no se instalaron dependencias/modelos.
- Los 690 provienen de original_n del manifiesto; no se recalcularon desde el XLSX fuente, que no fue adjuntado.
- No se calcularon hashes nuevos de artefactos históricos. Revisar git status antes de la siguiente etapa.

## Pendiente
- Revisión humana de los documentos y, si se requiere, recálculo de 690 desde el Excel fuente.
- Adaptadores reales, protocolo de evaluación y validación humana del dummy: etapas posteriores.

## Etapa 2 — 2026-11-15

Archivos añadidos: pyproject.toml; configs/offline_smoke.yaml; src/catulo_el/{__init__,contracts,interfaces,pipeline,offline,cli}.py; tests/test_contracts.py; tests/test_smoke.py; docs/SADIO_V2_ARCHITECTURE.md. Archivos actualizados: este progreso y .gitignore (cachés generadas por Python/pytest).

Decisiones: Python >=3.10; base sin dependencias externas; extras labse, latin, kev (vacío a la espera de definición) y notebook. YAML restringido al subconjunto JSON para no requerir parser extra. Se congelan los candidatos antes de probar rankers. Fixture y QID de smoke son sintéticos. Híbrido apagado.

Comandos ejecutados: py -0p; comprobación de wheel/setuptools/pytest; intento de instalación editable sin red con Python 3.11 (falló por falta de wheel); instalación editable con Python 3.10 mediante pip install --no-index --no-build-isolation -e . (exitosa); CLI validate-data y run --config configs/offline_smoke.yaml (exitosas); pytest -q (5 passed). Tras completar la documentación y adaptadores fake, se repitió la verificación final. No hubo consultas de red, descarga de modelos, inferencia GPU ni uso de API paga.

## Etapa 3 — 2026-11-16

Archivos añadidos: data/dummy/Catulo_SADIO_dummy_estratificado_96.jsonl, .xlsx y _manifest.json (copias byte a byte); src/catulo_el/dummy_data.py; tests/test_dummy_data.py; tests/fixtures/synthetic_gold.json. Actualizados: src/catulo_el/cli.py, tests/test_smoke.py, docs/SADIO_V2_BRIEF.md, docs/SADIO_V2_ARCHITECTURE.md y este progreso.

Decisiones: validate-data usa por defecto el JSONL real de 96 y acepta --dataset synthetic. El loader conserva estructura, IDs, provenance, subset y hashes declarados; valida 96 filas, 72 estratificada_base, 24 desafio_dirigido y correspondencia con el manifiesto. Los QID smoke no entran en gold; el guard de publicación rechaza las 96 filas. --poems-dir incorpora texto en memoria por poem_id sin asignar offsets/versos. La parte dirigida no es probabilística. GT-JAIIO=723, auditoría posterior=690 (declarado) y dummy=96 siguen separados.

SHA256 de los tres adjuntos y copias, en orden JSONL/XLSX/manifiesto: c279a81853e3a0494dd17a5f40b1f265505d1397f2cfa4d4334cb597149191fc; 7853bcffd05674d47a056500e37cfdcad086199305879901ee05521e5226ef56; 23939916458f364bc4f375395961266cd634216b5f2e967d1d6bc22e6f3e5633.

Comandos ejecutados: git branch --show-current y git status --short --branch; lectura del procedimiento, brief y progreso; inspección JSONL/manifiesto con Python 3.10; Get-FileHash y comparación fuente/copia; py -3.10 -m catulo_el.cli validate-data (96 registros); mismo comando con --poems-dir input/Catulo (50 poemas con TXT); py -3.10 -m pytest -q (11 passed). No se consultó Wikidata ni se descargaron modelos; no hubo inferencia ni API paga. El Excel fuente de la auditoría de 690 no fue adjuntado, por lo que ese conteo sigue basado en el manifiesto.

Se añadió .gitattributes para marcar data/dummy/** como contenido sin conversión de finales de línea. Se verificaron SHA256 iguales en archivos originales, copias de trabajo y blobs de Git para los tres adjuntos. Los cambios de esta etapa se guardaron exclusivamente en research/sadio-pipeline-v2; main sigue en 107dab6.

## Etapa 4 — 2026-11-16

Archivos añadidos: configs/jaiio_v1_equivalent.yaml, src/catulo_el/jaiio_v1.py, src/catulo_el/labse.py, src/catulo_el/readers.py, tests/test_jaiio_v1.py. Archivos modificados: pyproject.toml, src/catulo_el/contracts.py, src/catulo_el/pipeline.py, src/catulo_el/cli.py, docs/SADIO_V2_BRIEF.md, docs/SADIO_V2_ARCHITECTURE.md y este progreso.

Decisiones: se conservaron fórmula 0.45/0.25/0.15/0.05 + hist, TYPE_MAP y umbral 0.3 del notebook. Se fijan 15 candidatos iniciales y 10 rankeados como pide el procedimiento; el notebook no hace el corte final a 10, discrepancia registrada. Recuperación, enriquecimiento y ranking quedan separados. HTTP exige User-Agent de contacto, timeout, backoff y caché; servicio real requiere activación explícita. LaBSE y LatinCy se importan/cargan solo por opción explícita. Snapshots y salida JSON legacy se generan fuera de rutas históricas. GoldMentionReader conserva el CSV JAIIO como entrada de solo lectura.

Comandos ejecutados: lectura de notebook latin.ipynb y archivos de etapa anterior; py -3.10 -c para comprobar disponibilidad de rapidfuzz/spacy (no instalados); py -3.10 -m pytest -q (17 passed tras el ajuste final); py -3.10 -m catulo_el.cli validate-data y run --config configs/offline_smoke.yaml (exitosos); git diff --check (sin errores). No se ejecutó wikidata-smoke ni se descargaron modelos; no se reprodujeron métricas publicadas con el dummy.

## Etapa 5 — 2026-11-16

Archivos añadidos: src/catulo_el/decisions.py, kev_adapter.py, laya_adapter.py; configs/open_kev08.yaml, open_kev4b.yaml, open_laya.yaml; tests/test_decision_models.py; docs/SADIO_V2_DECISION_MODELS.md. Modificados: pyproject.toml (extra laya), docs/SADIO_V2_BRIEF.md y este progreso.

Decisiones: contratos verificados en los README oficiales jaredpalmer/kev y NandhaKishorM/laya. Kev usa POST /v1/systemone, GET /v1/models, choice con QID/descripción y NO_CANDIDATE, y checkpoints 0.8B/4B/9B configurables; la respuesta y metadatos se conservan. Laya Multilingual usa Agent.predict y checkpoint documentado. Ambos apagados por defecto y desacoplados de LaBSE; sus probabilidades no se tratan como coseno ni como calibración para Catulo. Proveedores comerciales solo documentados como esquemas comentados e inactivos.

Comandos/inspecciones: git branch --show-current y git status --short --branch; lectura de brief/progreso; consulta de documentación oficial Kev/Laya; py -3.10 -m pytest -q (22 passed); git diff --check (sin errores). No se instaló Kev o Laya, no se inició servidor/GPU, no se descargaron modelos y no hubo peticiones a proveedores comerciales.

## Etapa 6 — 2026-11-16

Archivos añadidos: src/catulo_el/hybrids.py, evaluation.py; configs/variants.yaml; tests/fixtures/synthetic_eval.json; tests/test_hybrids_evaluation.py; docs/SADIO_V2_EXPERIMENTS.md. Modificados: src/catulo_el/contracts.py (procedencia del fallback), jaiio_v1.py (conservar orden de recuperación), docs/SADIO_V2_BRIEF.md y este progreso.

Decisiones: rerank siempre consulta top-k y cascada solo bajo la política de score/margen configurable. Ambos usan candidatos congelados y verifican selección dentro de shortlist. El fallback geográfico queda separado, apagado y requiere relación revisada por QID; no equivale colectividades con lugares. Las métricas NER/EL requieren gold HUMAN_VALIDATED; el dummy provisional se rechaza. Variantes comerciales y GPT quedan declaradas como futuras e inactivas. Los registros incluyen score, ranking, decisión, ruta, latencia, recursos, modelo, hash de candidatos y poema. Los límites de incertidumbre de la matriz son parámetros sin calibración con el dummy.

Comandos: revisión de rama/estado y lectura del procedimiento/brief/progreso; py -3.10 -m pytest -q (30 passed tras los ajustes finales); git diff --check (sin errores). No se ejecutaron modelos, red, GPU ni APIs de pago.

## Etapa 7 — 2026-11-16

Añadido: notebooks/Catulo_SADIO_v2_Colab.ipynb. Actualizado: este progreso. La notebook importa módulos comunes y documenta cada celda en español; Drive, instalación del extra LaBSE, preparación del modelo, salud Kev y exportación quedan desactivados. La visualización usa candidatos sintéticos. Algunos parámetros de modelos e híbrido quedan reservados y se indican como tales, no activan inferencia.

Verificación: lectura JSON, comprobación de una celda Markdown previa a cada celda ejecutable, análisis AST y ejecución secuencial local en CPU de las celdas offline con display simulado; se omitió la celda de instalación con magia IPython. La validación devolvió 96 registros y el smoke sintético fue exitoso. No se ejecutó en Colab ni se validó el montaje Drive, instalación o servidor Kev reales; no se descargaron modelos ni hubo inferencia GPU.

## Etapa 8 — 2026-11-16

Añadidos: README.md, docs/EXPERIMENTAL_PROTOCOL.md, tests/test_routine_guards.py. Actualizados: este progreso y docs/SADIO_V2_BRIEF.md.

La documentación refleja comandos disponibles, instalación Windows/Linux, extras opcionales, separación v1/v2, procedencia/licencias y protocolo de variantes, snapshots, ablaciones y métricas. Añadí guards offline para IDs duplicados, QID vacío/múltiple, corpus ausente, provider Kev apagado y endpoint remoto. La configuración histórica y datos v1 permanecen sin modificar.

Verificación: py -3.10 -m pytest -q (33 passed); py -3.10 -m compileall -q src tests; validación JSON/AST y celda Markdown precedente para notebook; git diff --check sin errores. No hay configuración de linter en el proyecto, por lo que no ejecuté lint. Sin red/modelos/GPU/API paga.

## Etapa 9 — 2026-11-16

Añadido docs/SADIO_V2_RELEASE_CHECK.md; actualizados este progreso y el protocolo experimental para corregir la afirmación de ablaciones operativas. Revisados inventario del diff completo y archivos v2 relevantes frente a main; ningún artefacto histórico figura modificado. Comparación directa de bytes con un blob falló por finales CRLF del checkout: no se interpretó como cambio del dataset.

Ejecutados pytest (33 passed), validate-data (96, 72/24, no validado), offline_smoke (Q1 sintético), pip check (falló por conflictos del Anaconda global, detallados en release check), pip show (editable disponible), validación JSON/AST/orden de notebook (OK), búsqueda de endpoints/claves/activación. Reinstalación sin índice demorada sin cierre inequívoco observado; no se afirma entorno limpio. Un chequeo exhaustivo adicional de blobs quedó demorado; la confirmación histórica se basa en git diff/main y su inventario. No se ejecutaron modelos ni servicios.

Pendientes documentados: ablaciones no conectadas al YAML, MRR de híbridos conserva ranking primario, alineación de spans NER y separación automática por subset, modelos reales/Colab, dependencia del entorno existente y lectura directa del PDF local. Se propuso prompt independiente para Astra; no se delegó ni ejecutó otro modelo.

## Corrección de preparación Colab

Ante ModuleNotFoundError de catulo_el en Colab, se corrigió la celda de instalación de notebooks/Catulo_SADIO_v2_Colab.ipynb: parámetro REPO_DIR, detección de pyproject/src, instalación mediante el Python del kernel, raíz de trabajo y ruta src explícita para importar en la misma sesión. El fallo de repositorio ausente ahora explica qué carpeta falta. Se preparó un ZIP externo al repositorio con los archivos v2 necesarios, sin requerir push.

Verificación local: sintaxis de la celda, comando de instalación interceptado con mock, import real desde src, rechazo de carpeta vacía y smoke sintético exitoso. No se ejecutó Colab ni instalación real en esta corrección.

## Sincronización con Drive

Se actualizó la notebook para buscar el paquete en /content/Catulo_SADIO_v2, en Drive/MyDrive/A___Doctorado/Tareas_PLN/04_PLN_y_TEI/Entity Linking/Journal SADIO (incluida la estructura Catulo_SADIO_v2_Colab_offline/Catulo_SADIO_v2) y en H:/Mi unidad con la misma ruta. Drive requiere activar MOUNT_DRIVE; REPO_DIR permite seleccionar otra ubicación.

Se copiaron los archivos v2 a Journal SADIO y al proyecto anidado existente, con copias sueltas de notebook en ambas carpetas solicitadas y ZIP actualizado. Se verificaron hashes de las copias, sin borrar archivos externos. /content es una ruta del runtime Colab, no un directorio accesible desde Windows; la notebook la resolverá allí. La propagación remota depende del cliente de Google Drive.


## Drive unico y prueba completa del dummy

Journal SADIO es la raiz unica: src, configs, data, docs, pyproject y una notebook suelta. Las copias previas y la notebook ejecutada se respaldaron en C:/Users/carlo/Desktop/SADIO_backups. Se movieron las copias anidadas fuera de Drive; quedo una carpeta antigua vacia bloqueada por Drive. El control automatico rechazo borrados. La inspeccion recursiva confirma una sola notebook.

Anadidos src/catulo_el/dummy_run.py y tests/test_full_dummy_run.py. Notebook actualizada para recorrer 96 filas con candidatos sinteticos y LexicalRanker, conservar IDs/procedencia/subset y exportar CSV, JSONL, snapshot y manifiesto con hashes en carpeta nueva. Sin QID provisional para retrieval ni metricas gold. TXT historicos copiados sin alterar bytes a data/poems/Catulo en Drive: 50 poemas y 96 menciones con texto, sin offsets inventados. No se ejecutaron modelos reales.

Verificacion: 34 tests pasaron; JSON/AST/orden de notebook validos; recorrido completo con 96 filas y 96 contextos. Se sincronizaron copias del paquete y notebook, verificando bytes. main preservado.

## Experimento real autorizado en Colab

El usuario autorizo descarga/inferencia de modelos en GPU Colab, recuperacion Wikidata y hasta US$5 de GPT. Confirmo que el CSV historico es referencia humana utilizable en coincidencias inequivocas. Modelo GPT verificado en docs oficiales: gpt-6.1-sol, Responses API/Structured Outputs, precios Standard $2/$10 por millon. El ledger contabiliza conservadoramente $5/$20, reserva antes de llamar, conserva reservas inciertas y cachea respuestas identicas; secreto solo en memoria de Colab.

Anadidos real_run.py, gpt_adapter.py, colab_runtime.py, tests/test_real_experiment.py y docs/COLAB_REAL_RUN.md. Actualizados notebook, jaiio_v1.py (Accept JSON, prefijos SPARQL, throttling y orden preservado tras enrichment), brief y progreso. Se preparan ocho variantes con retrieval compartido y modelos reales: scoring historico extraido por AST, LaBSE v2, Kev, GPT y cuatro hibridos. NER LatinCy se evalua aparte en poemas completos; GPT se usa como decisor de menciones fijas, no como detector NER ni reproduccion integral del GPT historico. Contexto mediante offsets verificados o poema completo. El cruce encuentra 75 filas unicas, 60 con QID; vacios y ambiguos no crean NIL/gold nuevo. Metricas por estrato y cohorte completada por todas las variantes; MRR secundario omitido.

Verificado: 38 tests offline, incluyendo orquestacion simulada de 96x8 decisiones y budget/cache/timeout; compilacion y sintaxis notebook; diff historico vacio. Una consulta diagnostica local a Wikidata fallo por certificado SSL del Anaconda: no se desactivo TLS. No se descargaron modelos ni se hicieron llamadas GPT desde Windows. Colab debe comprobar instalacion, red y GPU reales. Se sincroniza raiz unica Drive, con CSV/latin.ipynb de referencia copiados byte a byte y notebook previa respaldada externamente.

## Corrección instalación LatinCy en Colab

El usuario reportó fallo de pip en la URL la_core_web_lg-any-py3-none-any.whl. Se verificó en el repositorio oficial que ese alias fue eliminado por nombre de versión inválido (commit eef57207424f80d2e3806315bdc08554f432f740). Se fijó wheel 3.9.8 y SHA256 publicado en colab_runtime.py; la notebook usa el instalador común que captura y muestra diagnósticos pip antes de lanzar error. Se sincronizaron módulo y notebook en Drive. El usuario confirmó que sus dos claves están en Secretos Colab; el código solo lee OPENAI_API_KEY. No se accedió a claves ni se instaló el modelo localmente.

## Corrección importación persistente del kernel

Ante ModuleNotFoundError de colab_runtime se verificó presencia/hash idéntico del módulo en Drive y repositorio. La celda ahora comprueba archivos necesarios antes de instalar, purga módulos catulo_el previos, prioriza el src seleccionado e invalida cachés antes de importar. Imprime el archivo activo y explica faltantes de sincronización. Se verificó recuperación con un paquete obsoleto simulado en sys.modules; import real del módulo y wheel 3.9.8 exitosos. Notebook y módulos requeridos resincronizados; no hubo instalación pesada ni inferencia.

## Autenticación GPT

El runtime del usuario recibió 401 invalid_api_key desde OpenAI. La corrección requiere una clave aceptada por OpenAI en Secretos Colab, fuera del control local. Se añadió validate_openai_access para mostrar diagnóstico sin repetir fragmentos de clave, y se movió esa comprobación antes de cargar modelos GPU. Se sincronizaron notebook y módulo. Se agregó regresión con excepción 401 simulada; no se leyó ninguna clave ni se hicieron llamadas API de inferencia.

## Importaciones de la celda de ejecución

El preflight Wikidata del usuario fue exitoso. La celda falló antes de iniciar el experimento porque dependía de datetime/uuid4 importados en otra celda. Se añadieron imports explícitos en la propia celda, se validó la construcción del identificador en namespace vacío y se sincronizó la notebook de Drive. No se ejecutó inferencia durante la corrección.

## Restauración de la celda de modelos

Ante primary no definido se encontró una regresión de la edición anterior: el reemplazo genérico de celdas con import colab_runtime había sustituido también la celda GPU por otra instalación. Se restauró la creación explícita de nlp/primary/kev y se añadió comprobación de componentes antes de cualquier consulta o corrida. Dos regresiones ejecutan la celda real de la notebook con modelos/servidor simulados y prueban el rechazo anterior a red si faltan variables (2 passed). Notebook sincronizada; no se ejecutó GPU/API local. El usuario actualizó la clave en Secretos Colab; debe recrear el cliente ejecutando la celda GPT, sin cambiar el secreto desde archivos.

## Cambio a Luna y reanudación selectiva

El usuario pidió usar Luna y evitar repetir toda la corrida. Se habilitó gpt-6-luna con tarifas conservadoras por modelo, rechazo explícito de cuota libera reserva y bloquea siguientes llamadas. Se añadió gpt_replay.py para reutilizar candidatos y rankings guardados, sin inferencia de modelos abiertos ni NER nuevo. La notebook muestra primero precálculo (EXECUTE_LUNA=False) y luego permite activar solo las tres variantes GPT. Se comparan métricas abiertas por separado para que una falla GPT no reduzca su cohorte a un caso.

Se reconciliaron 73 reservas con errores credit_balance_exhausted del reporte previo; se preservó backup del ledger y se liberaron US$4.947905 de reservas locales, no de cobros. Cota del replay Luna: hasta 175 payloads únicos, US$0.63099275 con márgenes conservadores. Verificación: 44 tests offline y recorrido con modelo simulado sobre snapshots guardados (16 tablas de métricas), sin llamadas API ni GPU. Documentación en LUNA_REPLAY.md. Secretos y saldo API quedan a cargo del runtime del usuario.

## Campaña FULL de auditoría — preparación terminada

El usuario aportó el Excel de auditoría completo, autorizó aceptar las recomendaciones como referencia experimental, NIL por QID vacío y GPU Colab A100/H100 80 GB. Para GPT eligió solo precálculo, sin presupuesto nuevo. Se creó data/full con fuente XLSX intacta, dummy_full.jsonl, CSV y manifiesto. 690 IDs únicos, 111 NIL por política, 35 originalmente múltiples (16 resueltos por propuesta IA y 19 conjuntos alternativos), 29 gentilicios, 37 adjetivos geográficos, 70 fallback admisible, 43 objetivos solo relacionados sin identidad exacta resuelta. Estado explícito USER_ACCEPTED_AI_AUDIT_V1, human_validation_claimed=false.

Añadidos full_data.py, full_eval.py, full_experiment.py, full_hardware.py, configs/full_campaign.json, tests/test_full_campaign.py y docs/FULL_CAMPAIGN.md. Actualizados adapters para NIL opcional separado de NO_CANDIDATE, LaBSE con ablaciones, servidor Kev con proceso separado y checkpoint 27B, notebook única y pruebas de contrato de notebook. Matriz: 37 variantes x 3 órdenes x 690 = 76.590 salidas previstas, con checkpoints y completitud visible. Evalúa subconjuntos, exacta/relacionada, NIL, candidatos, ranking, orden, pares y bootstrap por poema. NER LatinCy separado; no se implementa detección NER GPT integral. Solo se ejecutarán etapas activadas en Colab.

Verificación: 50 tests offline exitosos, compilación, sintaxis/orden notebook, hashes del Excel y JSONL y disponibilidad local de los TXT; matriz simulada de baselines/decisor/órdenes/evaluaciones sin modelos ni API. El diff de notebooks/CSV/input/output/requirements históricos sigue vacío. No se descargaron pesos ni se llamó GPT. Notebook y paquete se sincronizan en la raíz única Drive, preservando respaldo externo de la versión anterior. GPT completo queda cerrado (AUTHORIZE_PAID_GPT=False, presupuesto None); modelos abiertos pesados se activan aparte (RUN_OPEN_MODELS).

## Ajuste FULL 690: Luna y A100 de 40 GB

Notebook corregida para reanudar la campaña existente sin repetir preparación. Autorización actual del usuario: Luna exclusivamente, límite US$10. Kev 0.8B/4B/9B; Kev-27B excluido, cuatro variantes Laya/Vega conservadas. Control GPU según selección sin monkeypatch, modelos terminados omitidos antes de cargar pesos, selección persistida y completitud evaluada respecto de 31 variantes y 93 combinaciones. Secretos leídos solo en Colab durante inferencia habilitada. No se ejecutaron API, GPU ni descargas de pesos localmente.

## Recuperación de Drive y bloqueo de etapas

La notebook reutiliza el montaje existente; ante fallo de autorización permite hasta tres intentos, sin imprimir credenciales. Una ruta ausente en un Drive ya conectado produce un diagnóstico de cuenta/ruta en lugar de forzar otra autorización. PROJECT_READY se invalida al iniciar la conexión y las seis etapas posteriores lo comprueban antes de importar modelos o leer secretos. En reanudación se validan los 690 snapshots, su hash de referencia y la presencia de los baselines LaBSE de los tres órdenes. El código no puede reparar una autorización rechazada por Google; si persiste, hay que recuperar la sesión del navegador y repetir la celda de Drive. No se borran checkpoints ni se reinicia el runtime. Verificación: 58 pruebas offline, incluidos montaje existente, reintento, fallo persistente, ruta ausente y bloqueo de todas las etapas posteriores.

## Informe de resultados FULL690 — 17 de noviembre de 2026

Generado Informe_Catulo_FULL690.pdf (27 páginas, índice con 21 secciones) a partir de la evaluación final: 31 variantes, 93 combinaciones y 64.170 resultados. Incluye definiciones antes de métricas, metodología heredada/modular, directo/reranking/cascada, orden, ablaciones, subgrupos, NIL, fallback, sensibilidad a múltiples, NER, costes contabilizados y límites. Se añadieron valores p Holm exploratorios para las 30 comparaciones originales contra LaBSE. Exportaciones: 2.604 filas de métricas por condición, 10.044 por poema y 30 contrastes. PDF revisado visualmente y validado en límites de página, marcadores y cifras contra evaluation.json; hashes de fuentes preservados. Generador reproducible scripts/build_full690_report.py, sin llamadas API ni modelos. Entrega PDF/Markdown/CSV/ZIP sincronizada en Drive reports/full690_20261117.
