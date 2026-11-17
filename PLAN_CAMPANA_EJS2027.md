# Plan experimental EJS-SADIO 2027

## Secuencia

| Etapa | Diseño | Condición de ejecución |
|---|---|---|
| A · Preservación | Referencias Git para JAIIO y FULL690 más auditoría y evidencia archivada | Punto de partida fijado con `jaiio-2026` y `v0.2.0-alpha.1` |
| B · Reconstrucción | Regresión, políticas, tipos, focos por poema y repetición, inferencia agrupada, ranking y cascadas | Exploratoria con la referencia operativa |
| C · Recuperación | A fijo frente a B con la misma cohorte. B conserva un único orden con cortes 15/30/50 | API pública de Wikidata disponible y snapshots íntegros |
| D · NER y EL | Mismas ediciones y anotaciones, spans tipados, spans exactos, solapamiento y end-to-end | Cohorte parcial para diagnósticos. Evaluación completa tras adjudicar la cobertura |
| E · Decisores | LaBSE, Kev-9B y Luna. Kev-4B como comparación de eficiencia. Shortlists, cascadas, permutaciones | Checkpoint y hardware compatibles para Kev. Autorización y presupuesto nuevos para Luna |
| F · Referencia humana | Importar, congelar, repetir métricas, contrastes e informes | Aprobación explícita de `SADIO_HUMAN_REVIEWED_V2` |

## Comparaciones y selección

- Recuperación frente a ranking en los mismos poemas. Informar Recall@k, QID admitido en shortlist, aciertos condicionales y la etapa de cada error.
- LaBSE fijo con sus cinco componentes frente a cinco ablaciones. La comparación recalibrada usa perfiles de pesos moderados, tres configuraciones cronológicas y umbrales 0,20/0,30/0,40. La señal cronológica pesa de forma independiente del scorer histórico JAIIO.
- Agrupar por poema con semilla 20261117. Usar desarrollo para ajustar, selección para elegir y la partición reservada para evaluar al finalista. Las tres particiones reutilizan FULL690, que ya fue examinado. Una evaluación confirmatoria requiere datos adicionales reservados antes de observar resultados.
- Comparar directo, reranking@5/10/15 y cascadas para Kev-9B y Luna. Elegir cascadas de desarrollo a partir de límites tentativos de delegación de 30 %, 50 % y 70 %, y comprobar el límite de 70 % en selección. La evaluación final de cada regla usa el comparador fijo de reranking.
- En sensibilidad posicional, probar ranking original, inverso y tres permutaciones reproducibles. Para estudiar contexto, registrar el mismo ID adjudicado en las seis ventanas y al añadir el marcador. Una dependencia que cruza versos queda como evidencia exploratoria.
- Informar micro por mención, macro por poema y macro por referente o payload. Explicitar las exclusiones de 61 y 62, los casos de 64, los grupos con pocos ejemplos y los patrones repetidos. La inferencia usa 10.000 remuestreos por poema, permutación pareada por poema y ajuste Holm por familia de contrastes.

## Presupuesto y recursos

`configs/ejs2027/campaign.json` inicia con `PAID_EXECUTION_AUTHORIZED = false` y `BUDGET_USD = null`. El precálculo enumera payloads y permite deduplicar entre arquitecturas. Usa bytes serializados más una reserva de formato y tarifas conservadoras de planificación heredadas de FULL690. La estimación se vuelve a generar para cada snapshot y cohorte.

La ejecución paga requiere un archivo de configuración autorizado, un presupuesto positivo y un ledger nuevo de la campaña compartido por todas las variantes. Los intentos se reservan antes de enviarse. Una solicitud con facturación incierta conserva su reserva para conciliación y un reinicio puede reutilizar respuestas confirmadas. La disponibilidad del ID de modelo y las tarifas autorizadas corresponden al momento de activar la campaña.

LaBSE puede ejecutarse en CPU con un checkpoint local. Registrar preparación, tiempo de inferencia, uso de CPU y VRAM máxima si se usa CUDA. Kev requiere un servidor local y una comprobación del modelo anunciado. FULL690 se preparó para una GPU de al menos 35 GiB en su matriz completa. Para el diseño nuevo la VRAM de Kev se medirá en la configuración real. Los tiempos, tokens y costes se informan por evento y estado de caché. Comparar latencias solo bajo hardware y condiciones de caché equivalentes.
