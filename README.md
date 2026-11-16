# Entity linking en poesía de Catulo

Este repositorio conserva dos líneas de trabajo. La versión histórica JAIIO 2026 está en los notebooks raíz, CSV y directorios input/output. Trátelos como evidencia del artículo y no los sobrescriba. SADIO v2 vive en src/catulo_el y se desarrolla en research/sadio-pipeline-v2. Python es la implementación de referencia; Colab importa el mismo paquete desde [la notebook](notebooks/Catulo_SADIO_v2_Colab.ipynb).

## Preparación local

Requiere Python 3.10 o posterior. En Windows PowerShell:

    py -3.10 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -e ".[test]"
    .\.venv\Scripts\python.exe -m catulo_el.cli validate-data
    .\.venv\Scripts\python.exe -m catulo_el.cli run --config configs/offline_smoke.yaml
    .\.venv\Scripts\python.exe -m pytest -q

En Linux/macOS:

    python3 -m venv .venv
    .venv/bin/python -m pip install -e '.[test]'
    .venv/bin/python -m catulo_el.cli validate-data
    .venv/bin/python -m catulo_el.cli run --config configs/offline_smoke.yaml
    .venv/bin/python -m pytest -q

El flujo anterior no requiere modelos ni red, excepto la instalación editable estándar. validate-data lee el dummy 96 y run usa fixtures sintéticos. Para leer TXT locales: agregue --poems-dir RUTA a validate-data. La notebook Colab abre este mismo paquete; la instalación está en una celda optativa.

## Extras opcionales

- `.[labse]`: Sentence Transformers y RapidFuzz; requiere modelo al ejecutar.
- `.[latin]`: spaCy y LatinCy.
- `.[kev]`: vacío intencionalmente. Instale el servidor desde las instrucciones oficiales de Kev; `pip install kev` puede instalar otro proyecto.
- `.[laya]`: cliente Python de Laya; los pesos se descargan solo al activar explícitamente el adaptador.
- `.[notebook]`: Jupyter y pandas.
- `.[test]`: pytest.

Las instrucciones de Kev/Laya, licencias y límites constan en [modelos de decisión](docs/SADIO_V2_DECISION_MODELS.md). Modelos y credenciales nunca se guardan en notebooks/configs. No use el dummy provisional para métricas científicas.

## Datos y protocolo

El CSV JAIIO tiene 723 registros; una auditoría posterior declara 690; el dummy toma 96 (72 base y 24 dirigidos). Son recursos distintos. El protocolo de experimentos, snapshots, ablaciones y métricas está en [EXPERIMENTAL_PROTOCOL.md](docs/EXPERIMENTAL_PROTOCOL.md). El estado detallado se mantiene en [SADIO_V2_PROGRESS.md](docs/SADIO_V2_PROGRESS.md).
