# Créditos y procedencia

La campaña SADIO extiende el trabajo de Carlos Javier Nusch, Luciana Tanevitch, Diego Torres, Gimena del Rio Riande, Leticia Cecilia Cagnina, Leandro Antonelli y Marcelo Luis Errecalde, «Entity Disambiguation and Linking in Catullan Poetry: Toward an Enriched Digital Edition and a Knowledge Graph», ASAID, 55.º JAIIO (2026). El tag `jaiio-2026` conserva esa línea del proyecto. [Registro institucional](https://memorias.lifia.ar/publications/entity-disambiguation-and-linking-in-catullan-poetry-toward-an-enriched-digital-edition-and-a-knowledge-graph) · [Autores](https://noticias.uai.edu.ar/facultades/tecnolog%C3%ADa-inform%C3%A1tica/2026/presencia-destacada-de-la-uai-en-las-55-jaiio/)

| Componente | Procedencia que debe citarse |
| --- | --- |
| Pipeline y datos históricos | El notebook latino del proyecto JAIIO y sus predicciones archivadas. Las adaptaciones de lectura, señales y proyección se encuentran en `jaiio_v1.py`, `labse.py`, `real_run.py` y `ejs2027/legacy_projection.py`. |
| LatinCy | Patrick J. Burns (2023), *LatinCy: Synthetic Trained Pipelines for Latin NLP*. [Preprint](https://arxiv.org/abs/2305.04365) · [Modelo](https://huggingface.co/latincy/la_core_web_lg) · [Tablas históricas](https://github.com/diyclassics/spacy-lookups-data/tree/5f2b7e60d3b461cd61649c0bb75f65a242b56ece) |
| LaBSE | Feng, Yang, Cer, Arivazhagan y Wang (2022), *Language-agnostic BERT Sentence Embedding*. [Artículo ACL](https://aclanthology.org/2022.acl-long.62/) · [Checkpoint](https://huggingface.co/sentence-transformers/LaBSE) |
| Fusión de rankings | Cormack, Clarke y Büttcher (2009), *Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods*. R1 adapta el algoritmo agrupando por forma. [Artículo original](https://doi.org/10.1145/1571941.1572114) |
| Kev | Jared Palmer, adaptador Kev-9B v1.0 y servidor oficial, instalado en un entorno separado. [Ficha del modelo](https://huggingface.co/jaredpalmer/kev-9b) · [Servidor](https://github.com/jaredpalmer/kev) |
| Luna y GPT-4.1 | Modelos de OpenAI. La campaña SADIO utiliza Luna; GPT-4.1 identifica un conjunto histórico de predicciones JAIIO. [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [GPT-4.1](https://platform.openai.com/docs/models/gpt-4.1) |
| Wikidata | Wikidata y MediaWiki Action API. Los datos estructurados de Wikidata se ofrecen bajo CC0 y sus clientes deben respetar la política de acceso. [Licencias](https://www.wikidata.org/wiki/Wikidata:Licensing) · [Política API](https://www.mediawiki.org/wiki/API:Etiquette) |
| Bibliotecas | Se importan [spaCy](https://spacy.io/), [Sentence Transformers](https://sbert.net/), [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) y [OpenAI Python](https://github.com/openai/openai-python) mediante sus interfaces publicadas. |

Las licencias de las dependencias y de los pesos pertenecen a sus respectivos titulares. Consultá las fichas originales para redistribuirlos. Este aviso atribuye fuentes y describe dependencias. La licencia del conjunto de contribuciones del proyecto queda sujeta a la decisión de sus titulares.
