# Catulo — referencia auditada para EJS-SADIO 2027

Publicación de la referencia reducida utilizada en el estudio *In the Name of Love: Ground Truth Auditing and Evaluation of Modular Architectures for an Entity Linking Task in Catullan Poetry*.

La referencia incluye **734 ocurrencias**. De ellas, 366 tienen un QID aceptado, 282 tienen varios QID aceptados y 86 tienen decisión humana NIL. La unidad de evaluación es una aparición de la mención en el poema.

- [Referencia de entidades y enlaces](data/sadio/gt_final.tsv)
- [Manifiesto de integridad](data/sadio/manifest.json)

## Cómo leer el TSV

| Campo | Contenido |
| --- | --- |
| id | Identificador estable de la ocurrencia. |
| poema | Nombre del TXT de la edición experimental de Catulo, sin extensión. |
| entidad | Literal de la mención en el TXT. |
| tipo | Tipo de entidad. El punto y coma separa tipos admitidos en las anotaciones compuestas. |
| inicio, fin | Índices de caracteres Unicode, con inicio incluido y final excluido. |
| decision | Decisión de referencia, LINKED, ANY-OF o NIL. |
| qid_aceptados | Identificadores de Wikidata admitidos para esa ocurrencia, separados por punto y coma. El campo queda vacío para NIL. |

Los offsets corresponden a los TXT UTF-8 con saltos LF de la edición experimental de JAIIO y se aplican sin normalización ortográfica. El TSV usa comillas para los campos que contienen saltos de línea, por lo que se debe leer con un analizador de TSV compatible con ese formato. En EL positivo, cualquiera de los QID aceptados para la ocurrencia cuenta como acierto. NIL registra que la auditoría no encontró un enlace defendible con la evidencia consultada.

El manifiesto contiene los SHA-256 del TSV y de los 108 TXT de la edición experimental. Esta publicación distribuye la anotación y su manifiesto. Para cotejar posiciones, usá la versión del texto que corresponda al hash indicado.

## Procedencia

La referencia auditada amplía el estudio de Nusch, C. J., Tanevitch, L., Torres, D., del Rio Riande, G., Cagnina, L. C., Antonelli, L., y Errecalde, M. L. (2026). [Desambiguación y enlazado de entidades en la poesía de Catulo: hacia una edición digital enriquecida y un grafo de conocimiento](https://revistas.unlp.edu.ar/JAIIO/article/view/22179). *JAIIO, Jornadas Argentinas de Informática, 12*(1), 155–171.
