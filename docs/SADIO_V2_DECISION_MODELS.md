# Modelos abiertos de decisión — etapa 5

## Contratos verificados

Kev: el [README oficial](https://github.com/jaredpalmer/kev#api) documenta POST /v1/systemone con state, model y questions; choice usa criteria {nombre_de_opción: descripción} y devuelve answers[id].choice, probabilities y confidence. GET /v1/models sirve para comprobar el servidor. Kev publica los checkpoints [0.8B, 4B y 9B](https://github.com/jaredpalmer/kev#models) y etiquetas v1.0. El servidor carga un checkpoint con --run; el request usa model=kev-latest. Nuestros configs fijan la relación entre nombre de variante y checkpoint servido, pero el cliente no puede garantizar por sí solo qué checkpoint cargó el servidor. Registrar el modelo y respuesta completos en cada corrida.

Laya: el [README oficial](https://github.com/NandhaKishorM/laya#quickstart) documenta laya.Agent("convaiinnovations/laya-multilingual") y Agent.predict(state, questions); la respuesta contiene answers[id].choice, probabilities y otros metadatos. El checkpoint multilingüe queda opcional e independiente de Kev. La carga requiere una activación explícita, pues descarga pesos si no están en caché. No se probó inferencia real en esta etapa.

DecisionRanker recibe una Mention con contexto y una tupla congelada de Candidate. Envía QID y descripción de cada candidato y siempre incluye NO_CANDIDATE como opción. DecisionResult registra proveedor, checkpoint, estado, QID escogido, respuesta íntegra y metadatos. No crea scores tipo LaBSE. Si el proveedor devuelve un QID fuera de la lista, el adaptador falla.

Las probabilidades de Kev y Laya representan distribuciones entre las opciones de una pregunta concreta, incluida NO_CANDIDATE. Cambian con la lista, el orden y la calibración; el coseno LaBSE mide similitud vectorial y no es una probabilidad. El [README de Kev](https://github.com/jaredpalmer/kev#api) advierte que confidence no es una tasa de acierto medida; el [README de Laya](https://github.com/NandhaKishorM/laya#calibration) indica que el checkpoint multilingüe necesita calibración propia. Ninguna de esas cantidades se compara directamente ni se usa aquí como umbral de publicación. El dummy de 96 carece de gold humano.

## Instalación aislada y activación futura

El [README de Kev](https://github.com/jaredpalmer/kev#run-it-locally) advierte que pip install kev corresponde a otro proyecto. Para un entorno CUDA o Colab, preparar por separado Python 3.12/3.13 y uv; clonar jaredpalmer/kev, ejecutar uv sync --extra serve y, solo con autorización para descargar pesos/usar GPU, iniciar uv run --extra serve python -m kev.serve --run jaredpalmer/kev-0.8b@v1.0 --port 8009 --device cuda (o 4b/9b). El repositorio oficial describe memoria y dispositivos para cada checkpoint. El cliente local se apunta a http://127.0.0.1:8009. No ejecutar esos pasos por defecto.

Antes de una decisión real, comprobar GET /v1/models con KevDecisionRanker.health(); sin servidor, el adaptador da un error explicativo. Si el servidor requiere autenticación, el cliente lee KEV_API_KEY del entorno y envía Bearer; no hay secretos en los configs. Configs open_kev08.yaml y open_kev4b.yaml están desactivados; kev-9b es configurable en el constructor con su checkpoint v1.0. El extra kev del paquete queda vacío deliberadamente: el servidor se instala desde su repositorio, no desde el paquete homónimo de PyPI. El extra laya permite instalar la biblioteca oficial en un entorno aparte, pero el adaptador no carga pesos hasta allow_model_load=True.

## Proveedores comerciales: solo esquema deshabilitado

No hay endpoints, secretos ni clientes activos para GPT generativo, Jev, Microsoft-Decision-1 o GPT Luna Decisions. Posibles adapters futuros deben implementar DecisionRanker y conservar raw_response, con activación, presupuesto y contratos verificados antes de cualquier llamada. Ejemplos intencionalmente comentados:

    # provider = "gpt_generative"; enabled = False
    # provider = "jev"; enabled = False
    # provider = "microsoft_decision_1"; enabled = False
    # provider = "gpt_luna_decisions"; enabled = False

