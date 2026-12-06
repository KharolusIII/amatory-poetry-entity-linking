# Ejemplo real anonimizado de P2

Solicitud del suplemento reconstruida desde la mención y la captura. La huella del JSON íntegro coincide con la del registro de la solicitud. Fecha UTC 2026-12-01T20:25:34+00:00 y SHA-256 c2158ecf47607d6875139e44e51cfe8400e9659c9795defe91a4748ba0094657. Los rótulos Candidato_n representan los QID reales en el mismo orden. El esquema completo se documenta en PROMPTS_COMPLETOS.md.

```json
{
  "state": {
    "poem_id": "[oculto]",
    "mention": "[oculto]",
    "lemma": "[oculto]",
    "entity_type": "[oculto]",
    "context": "[oculto]"
  },
  "questions": {
    "entity_link": {
      "type": "choice",
      "instructions": "Choose the listed Wikidata item that refers to the marked mention in context. Return NO_CANDIDATE if none of these items fits or the list does not allow an identification. Decide only whether a listed item fits the mention.",
      "criteria": {
        "Candidato_1": "[etiqueta y descripción ocultas]",
        "Candidato_2": "[etiqueta y descripción ocultas]",
        "Candidato_3": "[etiqueta y descripción ocultas]",
        "Candidato_4": "[etiqueta y descripción ocultas]",
        "Candidato_5": "[etiqueta y descripción ocultas]",
        "Candidato_6": "[etiqueta y descripción ocultas]",
        "Candidato_7": "[etiqueta y descripción ocultas]",
        "Candidato_8": "[etiqueta y descripción ocultas]",
        "Candidato_9": "[etiqueta y descripción ocultas]",
        "Candidato_10": "[etiqueta y descripción ocultas]",
        "NO_CANDIDATE": "None of these items fits the mention or the available list is insufficient."
      }
    }
  }
}
```

Respuesta recibida, con QID sustituido por el mismo rótulo.

```json
{"choice": "Candidato_4"}
```
