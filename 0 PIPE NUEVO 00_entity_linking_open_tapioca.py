

!pip -q install rapidfuzz tqdm orjson requests-cache

import os, re, json, time, glob
from pathlib import Path
from tqdm import tqdm
from rapidfuzz import fuzz
import orjson
import requests, requests_cache
import pandas as pd

def jdumpl(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(orjson.dumps(obj).decode("utf-8")+"\n")

def jloadl(path):
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)

def normalize(t):
    if not isinstance(t, str): return ""
    t = t.lower()
    t = re.sub(r"[\W_]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()

# Cache HTTP (persistente entre ejecuciones)
requests_cache.install_cache("/content/http_cache", backend="sqlite", expire_after=7*24*3600)
SESSION = requests.Session()

"""#Celda 1 — NER optimizado (NER + batching y salida “delgada”)

Igual a lo tuyo, pero con nlp.pipe y salida compacta (CSV tidy).
"""

import spacy
from pathlib import Path

nlp = spacy.load("la_core_web_lg")

folders = [
    '/content/drive/My Drive/A___Doctorado/Tareas_PLN/100_datos_thesis/Catulo',
    '/content/drive/My Drive/A___Doctorado/Tareas_PLN/100_datos_thesis/Tibulo',
    '/content/drive/My Drive/A___Doctorado/Tareas_PLN/100_datos_thesis/Propercio',
]

rows = []
for folder in folders:
    folder = Path(folder)
    author = folder.name
    texts = []
    files = list(folder.glob("*.txt"))
    for fp in files:
        texts.append((fp.name, fp.read_text(encoding="utf-8")))

    for (filename, text), doc in tqdm(zip(texts, nlp.pipe((t for _, t in texts), batch_size=16)), total=len(texts), desc=f"NER {author}"):
        for ent in doc.ents:
            rows.append([filename, author, ent.text, ent.label_])

df_ner = pd.DataFrame(rows, columns=["filename","author","entity","entity_type"])
csv_ner = '/content/drive/My Drive/A___Doctorado/Tareas_PLN/100_datos_thesis/Entidades/entities_ner.csv'
df_ner.to_csv(csv_ner, index=False)
csv_ner

"""#Celda 2 — VIAF como “candidatero” (con cache y términos únicos)

En lugar de 10 columnas por fila, guardamos candidatos por término en JSONL (viaf_candidates.jsonl) y luego “propagamos” por join.
"""

BASE = '/content/drive/My Drive/A___Doctorado/Tareas_PLN/100_datos_thesis/Entidades'
df = pd.read_csv(f"{BASE}/entities_lematized_index_checked.csv")  # tu CSV con entity/lemma/author/entity_type
terms = pd.Series(pd.concat([df["entity"], df["lemma"]], ignore_index=True).dropna().unique()).astype(str)

def viaf_autosuggest(term, max_results=5):
    url = f"https://viaf.org/viaf/AutoSuggest?query={term}"
    try:
        r = SESSION.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
        out = []
        for it in (data.get("result") or [])[:max_results]:
            vid = it.get("viafid","")
            out.append({
                "source": "viaf",
                "id": vid,
                "label": it.get("term",""),
                "uri": f"https://viaf.org/viaf/{vid}" if vid else "",
                "aliases": [],
                "types": it.get("nametype") or []
            })
        return out
    except Exception as e:
        return []

viaf_path = f"{BASE}/viaf_candidates.jsonl"
if os.path.exists(viaf_path):
    os.remove(viaf_path)

for t in tqdm(terms, desc="VIAF terms"):
    cands = viaf_autosuggest(t)
    jdumpl(viaf_path, {"key": t, "candidates": cands})
viaf_path

"""#Celda 3 — Pleiades candidatos (tu enfoque, pero centralizado en términos únicos)

Igual a lo tuyo, pero escribimos candidatos por término.
"""

pleiades_base = '/content/drive/My Drive/A___Doctorado/Tareas_PLN/100_datos_thesis/Pleiades_CSVs'
df_names = pd.read_csv(f"{pleiades_base}/names.csv", usecols=['place_id','attested_form','romanized_form_1','romanized_form_2','romanized_form_3','uri'])
pts = pd.read_csv(f"{pleiades_base}/location_points.csv", usecols=['place_id','geometry_wkt']).rename(columns={'geometry_wkt':'geometry_point'})
polys = pd.read_csv(f"{pleiades_base}/location_polygons.csv", usecols=['place_id','geometry_wkt']).rename(columns={'geometry_wkt':'geometry_polygon'})
df_names = df_names.merge(pts, on='place_id', how='left').merge(polys, on='place_id', how='left')

for col in ['attested_form','romanized_form_1','romanized_form_2','romanized_form_3']:
    df_names[col] = df_names[col].astype(str).str.lower().str.strip()

def pleiades_lookup(term, max_results=5):
    t = term.lower().strip()
    m = df_names[
        df_names[['attested_form','romanized_form_1','romanized_form_2','romanized_form_3']]
        .apply(lambda r: t in {r[0],r[1],r[2],r[3]}, axis=1)
    ].head(max_results).copy()
    out=[]
    for _,r in m.iterrows():
        out.append({
            "source":"pleiades",
            "id": str(r["place_id"]),
            "label": r.get("attested_form") or "",
            "uri": r.get("uri") or "",
            "aliases":[x for x in [r.get("romanized_form_1"),r.get("romanized_form_2"),r.get("romanized_form_3")] if isinstance(x,str)],
            "types":["place"],
            "coords":{"point": r.get("geometry_point"), "polygon": r.get("geometry_polygon")}
        })
    return out

pleiades_path = f"{BASE}/pleiades_candidates.jsonl"
if os.path.exists(pleiades_path):
    os.remove(pleiades_path)

for t in tqdm(terms, desc="Pleiades terms"):
    jdumpl(pleiades_path, {"key": t, "candidates": pleiades_lookup(t)})
pleiades_path

"""#Celda 4 — Wikidata candidatos con OpenTapioca (en vez de bucle de wbsearchentities+wbgetentities)

Es más rápido y te devuelve QIDs + metadata útil para tu reranker.
"""

!pip -q install spacyopentapioca

import spacy
nlp_wd = spacy.blank("xx")  # multilingüe
# Opción A: usar instancia pública por defecto
nlp_wd.add_pipe("opentapioca")
# Opción B (recomendado p/ lotes): instancia local
# nlp_wd.add_pipe("opentapioca", config={"url":"http://localhost:8000/api"})

def opentapioca_candidates(term):
    doc = nlp_wd(term)
    out=[]
    for ent in doc.ents:
        out.append({
            "source":"wikidata",
            "id": ent.kb_id_,
            "label": ent.text,
            "uri": f"https://www.wikidata.org/wiki/{ent.kb_id_}" if ent.kb_id_ else "",
            "aliases": getattr(ent._,"aliases",[]) or [],
            "types": getattr(ent._,"types",[]) or [],
            "sitelinks": getattr(ent._,"nb_sitelinks",None),
            "score": getattr(ent._,"score", None)
        })
    return out

wd_path = f"{BASE}/wikidata_candidates.jsonl"
if os.path.exists(wd_path):
    os.remove(wd_path)

for t in tqdm(terms, desc="Wikidata (OpenTapioca) terms"):
    jdumpl(wd_path, {"key": t, "candidates": opentapioca_candidates(t)})
wd_path

"""#Celda 5 — Propagación de candidatos a filas + re-ranking (tu módulo)

Usamos el módulo de re-ranking/fusión que te pasé antes (VIAF+Pleiades+Wikidata), ahora alimentado por estos tres JSONL.

Resultado: ENTIDADES_refined.csv + ENTIDADES_refined_candidates.jsonl.
"""

from pathlib import Path

# Guarda 'refine_linking.py' con el módulo que te pasé.
# Aquí asumimos que ya lo tienes en /content/refine_linking.py
from refine_linking import refine

entities_csv       = f"{BASE}/entities_lematized_index_checked.csv"
viaf_dir           = BASE  # contiene viaf_candidates.jsonl
wikidata_dir       = BASE  # contiene wikidata_candidates.jsonl
pleiades_dir       = BASE  # contiene pleiades_candidates.jsonl
refined_csv_path   = f"{BASE}/ENTIDADES_refined.csv"
refined_jsonl_path = f"{BASE}/ENTIDADES_refined_candidates.jsonl"

# Pequeño adaptador: si el módulo espera carpetas con *.jsonl, estamos OK.
# (en caso contrario, puedes mover/renombrar archivos a subcarpetas)
refine(
    entities_csv=entities_csv,
    viaf_dir=viaf_dir,
    wikidata_dir=wikidata_dir,
    pleiades_dir=pleiades_dir,
    refined_csv_path=refined_csv_path,
    refined_jsonl_path=refined_jsonl_path,
    key_col="id",     # o el que uses realmente
    mode="strict",
)
refined_csv_path, refined_jsonl_path

"""#Celda 6 — (Opcional) spaCy EntityLinker (oficial) con KB unificado

Si querés que un solo componente de spaCy entregue el ID final (VIAF/Pleiades/Qid), construimos un KB con tus dumps:
"""

!pip -q install spacy

import spacy
from spacy.kb import KnowledgeBase
from collections import defaultdict

# 1) Cargamos nlp-base y KB
nlp_kb = spacy.blank("xx")
kb = KnowledgeBase(vocab=nlp_kb.vocab, entity_vector_length=64)  # vector_length puede ser 0 si no usas vectores

# 2) Armamos diccionarios desde tus JSONL de candidatos consolidados
def load_candidates_map(path):
    m = {}
    for obj in jloadl(path):
        m[obj["key"]] = obj["candidates"]
    return m

viaf_map = load_candidates_map(viaf_path)
wd_map   = load_candidates_map(wd_path)
pl_map   = load_candidates_map(pleiades_path)

# 3) Construimos entradas del KB: ids + alias + prior
id2alias = defaultdict(set)
id2desc  = {}
id2prior = defaultdict(lambda: 1.0)

def add_source(m):
    for _, cands in m.items():
        for c in cands:
            kb_id = f'{c["source"]}:{c["id"]}'
            label = c.get("label") or ""
            id2alias[kb_id].add(label)
            for a in c.get("aliases") or []:
                id2alias[kb_id].add(a)
            if c["source"]=="wikidata" and c.get("sitelinks"):
                id2prior[kb_id] = max(id2prior[kb_id], 1.0 + min(c["sitelinks"]/50.0, 1.0))

add_source(viaf_map); add_source(wd_map); add_source(pl_map)

# 4) Alta en KB
for kb_id, aliases in id2alias.items():
    kb.add_entity(entity=kb_id, freq=int(1000*id2prior[kb_id]), vector=[0.0]*64)  # sin vectores reales
    for a in aliases:
        if a:
            kb.add_alias(alias=a, entities=[kb_id], probabilities=[1.0/len(aliases)])

# 5) Entrenar un linker (se requiere dataset de ejemplos mapeando spans -> kb_id).
# Aquí sólo mostramos el KB. Con un pequeño conjunto de oro (de tus TEI), podemos entrenarlo.

