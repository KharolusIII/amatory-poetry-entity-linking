# Piloto Kev-9B con P1 y P4

La muestra pareada se evaluó sobre 49 menciones, 7 con NIL humano. Los literales del manifiesto coinciden con los del archivo de prompts técnicos. Es un experimento exploratorio.

| Prompt | Aciertos | Aciertos con QID visible | NIL correctos | NIL emitidos | Tokens entrada | Tokens salida |
|---|---:|---:|---:|---:|---:|---:|
| P1_generic_v1 | 32/49 | 27/29 | 5/7 | 14 | 17182 | 7137 |
| P4_philology_v1 | 31/49 | 27/29 | 4/7 | 11 | 21298 | 7167 |

La diferencia de un acierto global se produjo en el registro NIL. La preparación y el contexto del piloto son distintos de la evaluación positiva final con P2. Este ensayo no establece la capacidad de certificar NIL a partir de candidatos.

- checkpoint jaredpalmer/kev-9b@v1.0.
- server_commit 65b1e763943ace53fd3a4aae00d8d08dbd849772.
- reference_sha256 2c43a2fe54e2b7f53678d30abbb3d0f694140726b4d8eef1ee9b42d2b0ac289c.
- snapshot_sha256 2eae662510ac7049614d4ad5e5de82dab4dc56fca94e0dca298477682570a41b.
- ranking_sha256 69e5178e19ec90468dfebd760b7857586c4bc7e0bc9351e133bae5582f92b78d.
- P1_generic_v1 f5a153166b9f272a981b98bec9afe112d253950d99486b31d38a04e8b2d16df1.
- P4_philology_v1 bf1a02973e170e62a868f7678230f9f093a17a303918c013a2b82e2ef70d3ed3.
