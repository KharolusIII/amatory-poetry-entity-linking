# Prompts experimentales recuperados

Los hashes siguientes corresponden al texto UTF-8 exacto de la instrucción, sin salto final. Los hashes de payload, configuración y respuestas de las rutas tienen su propio manifiesto.

## P1_generic_v1

Fuente src/catulo_el/kev_adapter.py y notebook piloto. Ejecución Kev y variantes de piloto. SHA-256 `f5a153166b9f272a981b98bec9afe112d253950d99486b31d38a04e8b2d16df1`.

```text
Choose the listed Wikidata item that refers to the marked mention in context. Use NO_CANDIDATE when no listed item fits or the list does not allow an identification. Use NIL only if there is independent evidence that the referent has no suitable item under the linking policy. Absence from this list alone is not evidence for NIL.
```

## P2_candidate_only_v1

Fuente src/catulo_el/kev_adapter.py. Ejecución Kev-9B y GPT-6 Luna, maestra 2026-12-01. SHA-256 `91f1bbdaf03c700a51786db2765c3d400ad330ed221520ef95a31aa2033fe64b`.

```text
Choose the listed Wikidata item that refers to the marked mention in context. Return NO_CANDIDATE if none of these items fits or the list does not allow an identification. Decide only whether a listed item fits the mention.
```

## P4_philology_v1

Fuente prompts-first50-20261130/build_notebook.py. Ejecución piloto pareado de 49 casos. SHA-256 `bf1a02973e170e62a868f7678230f9f093a17a303918c013a2b82e2ef70d3ed3`.

```text
Choose the listed Wikidata item that refers to the marked mention in context. Use NO_CANDIDATE when no listed item fits or the list does not allow an identification. Use NIL only if there is independent evidence that the referent has no suitable item under the linking policy. Absence from this list alone is not evidence for NIL. In Latin, use the surface form and lemma together. Consider case, vocatives, spelling and enclitics when they affect the interpretation. For epithets, cognomina, demonyms and personification, identify what the expression refers to in this passage. Treat the supplied entity type as a clue that can be wrong. Keep a derived name distinct from a place, group or person when the context makes that distinction.
```

## Formato y parámetros de P2

El estado incluye las claves `poem_id`, `mention`, `lemma`, `entity_type` y `context`. El marcador del contexto se convierte de <mention>…</mention> a ⟦…⟧. La pregunta `questions.entity_link` tiene `type: choice` y `instructions` igual a P2. En `criteria`, el QID apunta a la primera etiqueta, seguida de dos puntos, un espacio y la primera descripción si existe. Se incorpora exactamente:

```text
None of these items fits the mention or the available list is insufficient.
```

En P1/P4 se incorpora además la opción `NIL` con este criterio:

```text
Independent evidence supports no suitable Wikidata item under the linking policy.
```

Kev envía `state` y `questions` con `model: kev-latest` al servidor SystemOne. Espera `answers.entity_link.choice`. Para P2 el adaptador rechaza contexto truncado. El proveedor puede añadir su propia serialización. Sus bytes internos no están certificados por los manifiestos de la aplicación.

Luna recibe como `input` el JSON de estado y preguntas serializado con `ensure_ascii=False`. El cliente llama Responses con `gpt-6-luna`, `reasoning.effort=low`, `max_output_tokens=1024`, `store=false` y `service_tier=default`. El formato de texto es JSON Schema estricto:

```json
{"type":"json_schema","name":"entity_link_choice","strict":true,"schema":{"type":"object","properties":{"choice":{"type":"string","enum":["<QID_1>","<QID_2>","NO_CANDIDATE"]}},"required":["choice"],"additionalProperties":false}}
```

Los nombres entre ángulos representan los QID de la lista efectiva. El adaptador procesa la respuesta `choice` y valida que figure entre las opciones. P2 no configura temperatura ni top_p. P1/P4 dependen de evidencia independiente para seleccionar NIL. La prueba usa P1/P4 como condiciones experimentales, con los tamaños y artefactos del piloto. La campaña de evaluación positiva usa P2.

## Plantillas históricas y ejemplos

La disponibilidad de una plantilla versionada permite atribuir su texto al código. La fecha, fase y hash del payload íntegro requieren el ensayo correspondiente. Los prompts históricos de GPT-4.1 se examinan en el apéndice privado de extracción. El texto presentado allí conserva el origen declarado por cada archivo. Un prompt que figura como helper o ejemplo de notebook se considera código disponible hasta certificar su uso y sus roles en un registro histórico.


## Ejemplos archivados disponibles

Se reconstruyeron 98 solicitudes del piloto Kev. Los hashes verifican los payloads íntegros de P1 y P4. El ejemplo de P2 del suplemento computacional se vinculó a la solicitud por el hash de la entrada y la clave completa de la llamada en el ledger de Luna.

- [Solicitudes y respuestas P1/P4 anonimizadas](EJEMPLOS_P1_P4_ANONIMIZADOS.md).
- [Solicitud y respuesta P2 anonimizadas](EJEMPLO_P2_ANONIMIZADO.md).
