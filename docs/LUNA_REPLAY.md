# Reanudar con Luna sin repetir Wikidata, LaBSE ni Kev

La notebook unica de Drive ahora usa gpt-6-luna en modo replay. Los candidatos y rankings se leen de runs/real96_20261116T141447Z_f0616fd5. No se descargan modelos ni se necesita GPU. Ejecute primero con EXECUTE_LUNA=False: mostrara el presupuesto sin inferencia; luego active True y ejecute solo la celda de Luna.

Precalculo de esta corrida: hasta 175 payloads unicos; cota conservadora de input 1.807.171 tokens y output 179.200 tokens. Es un limite por bytes con margen de framing, no una tokenizacion exacta. Con tarifas conservadoras del controlador ($0.25/$1 por millon, superiores a Standard $0.10/$0.50), resulta US$0.63099275 como cota de ejecucion de Luna y sus hibridos. El uso real puede ser menor por longitud, cache y cascada. El presupuesto acumulado sigue siendo US$5.

OpenAI rechazo las llamadas previas por credit_balance_exhausted. Se reconciliaron 73 reservas con el reporte de errores correspondiente y se liberaron US$4.947905 de contabilidad local; no es un reembolso de cargos facturados. El ledger original se respaldo como gpt_budget_real96.before_quota_reconcile.json. Las reservas ambiguas por timeout no se liberan. El controlador actualizado detiene llamadas posteriores cuando aparece falta de saldo. La cuenta API necesita credito aun con Luna.

Las metricas de los cinco modelos abiertos se recalculan usando sus resultados guardados independientemente de fallos GPT. Se muestran denominadores por variante/estrato para no confundir comparaciones parciales. Los resultados Luna se guardan bajo runs/luna_replay_*. No se ejecutaron llamadas pagas durante esta modificacion. Se verificaron 44 tests offline y un recorrido completo del replay con un decisor simulado sobre los snapshots reales guardados; esa simulacion no es un resultado de Luna.

Fuente de tarifas y soporte del modelo: https://developers.openai.com/api/docs/models/gpt-6-luna.md
