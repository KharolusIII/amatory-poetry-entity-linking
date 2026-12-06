# Ejemplos reales del piloto P1/P4

Se reconstruyeron los 98 cuerpos de solicitud. Las huellas coinciden con las registradas por Kev. Se ocultan las menciones y las fichas, y se conserva el orden.

## P1_generic_v1

SHA-256 del cuerpo original c6475e7ea9334a53ca4779fea69b0998cedfa0d4719470bcfb97cb176c606faf.

```json
{
  "model": "kev-latest",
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
      "instructions": "Choose the listed Wikidata item that refers to the marked mention in context. Use NO_CANDIDATE when no listed item fits or the list does not allow an identification. Use NIL only if there is independent evidence that the referent has no suitable item under the linking policy. Absence from this list alone is not evidence for NIL.",
      "criteria": {
        "Candidato_1": "[etiqueta y descripción ocultas]",
        "Candidato_2": "[etiqueta y descripción ocultas]",
        "Candidato_3": "[etiqueta y descripción ocultas]",
        "Candidato_4": "[etiqueta y descripción ocultas]",
        "Candidato_5": "[etiqueta y descripción ocultas]",
        "NO_CANDIDATE": "None of these items fits the mention or the available list is insufficient.",
        "NIL": "Independent evidence supports no suitable Wikidata item under the linking policy."
      }
    }
  }
}
```

Respuesta de elección anonimizada.

```json
{"answers": {"entity_link": {"choice": "Candidato_2"}}}
```

## P4_philology_v1

SHA-256 del cuerpo original 6ebfefec8b970bd0f0d6d93c4ac025b4fa2c19e5823fea39ce36bb7408c57d94.

```json
{
  "model": "kev-latest",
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
      "instructions": "Choose the listed Wikidata item that refers to the marked mention in context. Use NO_CANDIDATE when no listed item fits or the list does not allow an identification. Use NIL only if there is independent evidence that the referent has no suitable item under the linking policy. Absence from this list alone is not evidence for NIL. In Latin, use the surface form and lemma together. Consider case, vocatives, spelling and enclitics when they affect the interpretation. For epithets, cognomina, demonyms and personification, identify what the expression refers to in this passage. Treat the supplied entity type as a clue that can be wrong. Keep a derived name distinct from a place, group or person when the context makes that distinction.",
      "criteria": {
        "Candidato_1": "[etiqueta y descripción ocultas]",
        "Candidato_2": "[etiqueta y descripción ocultas]",
        "Candidato_3": "[etiqueta y descripción ocultas]",
        "Candidato_4": "[etiqueta y descripción ocultas]",
        "Candidato_5": "[etiqueta y descripción ocultas]",
        "NO_CANDIDATE": "None of these items fits the mention or the available list is insufficient.",
        "NIL": "Independent evidence supports no suitable Wikidata item under the linking policy."
      }
    }
  }
}
```

Respuesta de elección anonimizada.

```json
{"answers": {"entity_link": {"choice": "Candidato_2"}}}
```
