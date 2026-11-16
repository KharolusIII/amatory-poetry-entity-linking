# SADIO v2 — progreso

## Etapa actual
Etapas 1 y 2 completadas: auditoría histórica y esqueleto modular offline. No se integraron motores reales.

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

