## Perfil vigente: reanudación A100 40 GB y Luna

El usuario autorizó GPT Luna con un límite de US$10 para FULL 690. La notebook actual habilita esa ejecución y excluye Sol; puede desactivarse con AUTHORIZE_PAID_GPT=False. Kev usa 0.8B/4B/9B y excluye 27B. Se mantienen las cuatro variantes Laya/Vega y todos los modos/órdenes: 31 variantes × 3 órdenes = 93 combinaciones, 64.170 salidas previstas. No se repite la preparación por defecto (PREPARE_AND_PRECALCULATE=False); desde cero debe activarse.

REPO_DIR=None resuelve la raíz única en Drive. La selección efectiva se aplica después de leer el JSON y se registra en runs/full690_<hash>/campaign_plan.json. La inferencia GPT vuelve a comprobar que solo se use Luna y que el límite no supere US$10 antes de consultar secretos o API. El ledger conserva el gasto y las reservas entre reanudaciones. No reiniciar ni borrar ese ledger para reanudar.

El control GPU exige al menos 35 GiB para este perfil y 75 GiB si se usa Kev-27B desde el módulo. Esto no garantiza memoria libre suficiente. No hay monkeypatch en la notebook. Los modelos abiertos con todas sus salidas guardadas no se cargan de nuevo. La evaluación usa la matriz seleccionada y lista combinaciones incompletas; conserva cualquier resultado adicional previo.

La descripción siguiente documenta el plan máximo original (80 GB, Sol y Luna, sin autorización paga inicial), anterior a esta selección. Ante diferencias rige el perfil vigente de arriba.

---

# Campaña completa de auditoría: 690 menciones

## Estado y autorización

Se prepararon datos, código, matriz y notebook; no se ejecutaron modelos pesados ni API paga desde Windows. El usuario autorizó tratar las recomendaciones de la auditoría como referencia experimental y usar A100/H100 80 GB en Colab. Para GPT pidió **solo precálculo por ahora**. AUTHORIZE_PAID_GPT=False y GPT_BUDGET_USD=None: la notebook no lee la clave ni envía inferencia comercial en ese estado. El límite de la prueba anterior de 96 no se extiende a esta campaña.

La referencia se llama USER_ACCEPTED_AI_AUDIT_V1, con human_validation_claimed=false. Aceptarla para esta prueba no equivale a una revisión filológica independiente; las métricas dependen de esa decisión metodológica. No se debe presentar esta campaña como validación definitiva del dataset ni reproducción histórica.

## Datos derivados y reglas

data/full conserva el XLSX original byte a byte, dummy_full.jsonl, dummy_full.csv y manifest.json. La hoja Curacion contiene 690 registros únicos. SHA256 fuente: 762f6d81c83f1a863b376239997ac2c5a6a8f56199f073e4ae13b2cf51926e6e. Es el origen declarado por el dummy 96. CSV 723, dummy 96 y sus resultados permanecen intactos.

- 111 QID originales vacíos se convierten en NIL por decisión explícita del usuario.
- Se acepta qid_candidato_IA_NO_VALIDADO cuando contiene una propuesta explícita; nunca se afirma que se comprobó externamente por ello.
- De 35 filas originalmente múltiples, 16 tienen una selección IA y 19 conservan alternativas. Para esas 19, basta acertar una alternativa; eso no declara identidad entre QID. Se informa sensibilidad excluyendo las 35 filas originalmente múltiples.
- Se conservan las clasificaciones morfológicas y recomendaciones de fallback: 29 gentilicios, 37 adjetivos de procedencia y 70 casos de fallback admisible.
- Los QID geográficos estructurados se mantienen como relación, separados de identidad. Hay 43 objetivos únicamente relacionados; en la evaluación estricta no tienen identidad exacta resuelta y se excluyen con denominador visible. En fallback ON se evalúan conforme a la política aceptada. No comparar porcentajes ON/OFF sin mirar los denominadores.
- Las recomendaciones textuales como «investigar» o «comprobar» se preservan íntegramente; no se inventa una investigación ni un QID exacto ausente. Campos originales, IDs, notas, regla aplicada y hash quedan en cada registro.

NIL y NO_CANDIDATE son opciones separadas para decisores de esta campaña. Un modelo puede rechazar una lista incompleta sin afirmar ausencia en toda Wikidata. Los baselines LaBSE abstienen o devuelven NO_CANDIDATE; no se convierten automáticamente en NIL. Esa diferencia de capacidad se muestra en NIL P/R/F1. No se alimenta ningún QID aceptado de referencia al retrieval ni a los prompts.

## Matriz máxima y ejecución secuencial

configs/full_campaign.json enumera el plan: scorer histórico, LaBSE y cinco ablaciones (sin embedding, tipo, léxico, bonus latino o historia); Kev 0.8B/4B/9B/27B; Laya English/Multilingual/Typed y Vega 4B; GPT Sol y Luna. Cada decisor tiene directo/rerank/cascada. Se ensayan orden original, inverso y shuffle con semilla fija. Total previsto: 37 variantes por 3 órdenes por 690 filas = 76.590 salidas; los errores/etapas no ejecutadas no se sustituyen por datos ficticios.

[Kev oficial](https://github.com/jaredpalmer/kev) documenta Kev-27B para GPU de 80 GB. El código exige al menos 75 GiB detectados y para cada checkpoint inicia un servidor en entorno uv separado, guarda commit/log y termina únicamente su grupo de procesos antes del siguiente. No crea H100 ni servicios cloud externos. Se necesitan varias decenas de GB de descargas, espacio adicional para caché y posiblemente varias horas; Colab puede interrumpir. Los checkpoints por mención/variante/orden permiten reanudar.

[Laya oficial](https://github.com/NandhaKishorM/laya) expone sus encoders originales y laya.load(vegaml='4b', device='cuda'). Vega 4B es otro backbone, no una ampliación del checkpoint Multilingual. English y Typed sirven como controles; no se presupone que sean los mejores para latín. La interfaz se verificó documentalmente; la compatibilidad efectiva y la memoria deben verificarse en Colab. Se rechaza truncamiento explícitamente indicado por la respuesta. No se comparan sus probabilidades como si fueran cosenos LaBSE ni tasas de exactitud calibradas sobre Catulo.

Preparación y precálculo pueden usar CPU de Colab. RUN_OPEN_MODELS=False evita comenzar la matriz pesada antes de revisar el plan. El usuario puede activarlo para ejecutar la matriz abierta autorizada. GPT sigue cerrado de forma independiente. Cambiar a GPU 80 GB solo es necesario para esa fase; disponibilidad de H100/A100 80 GB depende de Colab.

## Evaluaciones

Accuracy sobre referencia aceptada; Recall@1/5/10/15 de candidatos no NIL; MRR solo donde hay ranking, incluyendo cero para listas vacías en casos linkables; cobertura, abstención y NIL P/R/F1. Desgloses con/sin gentilicios, adjetivos geográficos, múltiples/no múltiples, NIL/no NIL y por poema. Fallback ON/OFF y exclusión de múltiples se calculan sobre los mismos resultados, sin gastar nueva inferencia. Bootstrap por poema (1.000 réplicas), comparación pareada de McNemar contra LaBSE y sensibilidad de decisión al orden son exploratorios; no prueban superioridad general ni corrigen automáticamente comparaciones múltiples.

NER LatinCy se evalúa por span/tipo exactos en los poemas, únicamente con spans del histórico que coinciden literalmente con el TXT. Se informan menciones sin span verificable; no se fabrican offsets ni versos. EL usa menciones fijas del dataset completo y NER se informa aparte. La detección generativa NER de GPT no está implementada en esta campaña: GPT es un selector entre candidatos para menciones fijas, por lo que esto no reproduce el GPT end-to-end de JAIIO.

El precálculo GPT deriva payloads de candidatos y rankings reales preparados, deduplica por texto y enumera cotas por bytes/outputs. No es tokenización exacta; usa tarifas conservadoras del controlador, por encima de Standard. El resultado exacto depende de preparar primero los snapshots. No se presenta una cifra monetaria inventada antes de eso. Las cascadas reutilizan solicitudes idénticas al rerank. El informe final marca completitud de las 111 combinaciones variante/orden y mantiene faltantes visibles.

## Abrir y reanudar

Una sola notebook ejecutable permanece en Journal SADIO/Catulo_SADIO_v2_Colab.ipynb. PREPARE_AND_PRECALCULATE=True prepara snapshots y baselines y muestra el precálculo. La carpeta runs/full690_<hash> se reutiliza mientras el conjunto de referencia sea idéntico; cada etapa omite salidas guardadas. No editar checkpoints a mano ni mezclar versiones/modelos cambiados en la misma carpeta: para otra configuración/modelos use una carpeta nueva. No hay descarga de pesos durante los tests locales.

Antes de habilitar cualquier GPT completo, revisar gpt_precalculation.json, saldo API y presupuesto nuevo. El secreto solo se leerá si se activa la etapa pagada con un monto positivo. Por ahora esa autorización no existe. Revisar y archivar los resultados antes de cambiar la política del dataset.

## Recuperación de Drive y bloqueo de etapas

La notebook reutiliza el montaje existente; ante fallo de autorización permite hasta tres intentos, sin imprimir credenciales. Una ruta ausente en un Drive ya conectado produce un diagnóstico de cuenta/ruta en lugar de forzar otra autorización. PROJECT_READY se invalida al iniciar la conexión y las seis etapas posteriores lo comprueban antes de importar modelos o leer secretos. En reanudación se validan los 690 snapshots, su hash de referencia y la presencia de los baselines LaBSE de los tres órdenes. El código no puede reparar una autorización rechazada por Google; si persiste, hay que recuperar la sesión del navegador y repetir la celda de Drive. No se borran checkpoints ni se reinicia el runtime. Verificación: 58 pruebas offline, incluidos montaje existente, reintento, fallo persistente, ruta ausente y bloqueo de todas las etapas posteriores.
