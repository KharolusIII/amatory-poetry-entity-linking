"""Crossed evaluation of frozen JAIIO outputs and the SADIO campaign."""

from collections import Counter, defaultdict
import csv
from dataclasses import asdict, replace
from hashlib import sha256
import io
import re

from ..contracts import Mention
from .ner import evaluate_end_to_end, evaluate_ner
from .references import ReferenceRow, read_frozen, validate
from .reports import csv_table
from .statistics import holm, paired_poems
from .storage import digest, read_json, write_json


JAIIO = "GT JAIIO 723"
SADIO = "GT SADIO 690"
EXTENDED = "GT SADIO ampliado"
BASELINES = ("JAIIO modular", "JAIIO GPT-4.1")
SCORES = ("exactitud", "precision", "recall", "f1")


def position(m):
    return m.poem_id, m.start, m.end


def load_closed_gt(directory, manifest_sha, archived, texts):
    manifest_path = directory / "manifest.json"
    if sha256(manifest_path.read_bytes()).hexdigest() != manifest_sha:
        raise ValueError("El manifiesto del GT de cierre difiere de la versión aprobada")
    manifest = read_json(manifest_path)
    names = ("GT_JAIIO_690_cierre.json", "GT_JAIIO_ampliado.json", "GT_JAIIO_limpio_ampliado.json",
             "Denominadores_y_procedencia.json")
    for name in names:
        if sha256((directory / name).read_bytes()).hexdigest() != manifest["archivos_sha256"][name]:
            raise ValueError(f"El archivo {name} difiere del manifiesto del GT de cierre")
    core, core_ref = read_frozen(directory / names[0])
    extended, extended_ref = read_frozen(directory / names[1])
    clean, clean_ref = read_frozen(directory / names[2])
    if ([r.mention for r in core] != [r.mention for r in archived] or tuple(extended[:len(core)]) != tuple(core)
            or [(r.mention.id, r.status, r.accepted) for r in extended] != [(r.mention.id, r.status, r.accepted) for r in clean]):
        raise ValueError("El GT de cierre cambió la alineación o las decisiones entre vistas")
    checks = validate(extended, texts=texts)
    if checks["missing_offsets"] or checks["duplicate_spans"] or any(r.status == "PENDING" for r in extended):
        raise ValueError("El GT final contiene ocurrencias sin resolver o repetidas")
    return core, extended, clean, {"heredado": core_ref, "ampliado": extended_ref, "limpio": clean_ref}


def old_reference(content, texts):
    rows = []
    for i, row in enumerate(csv.DictReader(io.StringIO(content.lstrip("\ufeff"))), 2):
        p, a, b = row["poem_id"], int(row["char_start"]), int(row["char_end"])
        surface = row["mention"]
        if texts[p][a:b] != surface:
            raise ValueError(f"Literal histórico incorrecto en fila CSV {i}")
        context = texts[p][max(0, a - 150):a] + "<mention>" + surface + "</mention>" + texts[p][b:b + 150]
        mention = Mention(f"JAIIO-{i:04d}", p, surface, row["type"], "JAIIO CSV", a, b,
                          context=context, author="Catulo")
        qids = tuple(dict.fromkeys(re.findall(r"\bQ[1-9][0-9]*\b", row["qid"] or "")))
        rows.append(ReferenceRow(mention, "LINKED" if qids else "PENDING", "JAIIO", accepted=qids,
                                 occurrence_reviewed=True))
    if len(rows) != 723 or len({position(r.mention) for r in rows}) != len(rows):
        raise ValueError("Inventario JAIIO distinto del original de 723 filas")
    return tuple(rows)


def extended_reference(raw, original, c61):
    """Propose a checked supplement without replacing existing annotations."""
    raw_by_pos = {position(r.mention): r for r in raw}
    c61_by_pos = {position(r.mention): r for r in c61}
    original_by_pos = {position(r.mention): r for r in original}
    c62 = "Catulo_Carmen_062"

    def shared_qids(poem, names):
        options = {frozenset(r.accepted) for r in raw if r.mention.poem_id == poem
                   and r.mention.surface in names and r.status == "LINKED"}
        if len(options) != 1:
            raise ValueError(f"La referencia curada tiene criterios distintos en {poem} {names}")
        return tuple(sorted(options.pop()))

    manual = {
        "JAIIO-0047": (None, "Misma ocurrencia que Arabas [129,135). Se conserva Arabasve en JAIIO.",
                       "https://dcc.dickinson.edu/catullus/11"),
        "JAIIO-0112": ((), "Se repite el vocativo del verso anterior. Queda pendiente la identidad del aludido.",
                       "https://dcc.dickinson.edu/catullus/29"),
        "JAIIO-0194": ((), "Acusativo griego de Acme. PERSON confirmado. EL queda sin QID corroborado.",
                       "https://dcc.dickinson.edu/catullus/45"),
        "JAIIO-0389": (shared_qids("Catulo_Carmen_063", {"Phrygiam", "Phrygia", "Phrygiae"}),
                       "Adjetivo geográfico en Phrygium nemus. Aplica el criterio LOC ya usado para las formas de Frigia.",
                       "https://dcc.dickinson.edu/catullus/63"),
        "JAIIO-0401": (shared_qids("Catulo_Carmen_063", {"Attis", "Attin"}),
                       "Es el mismo Atis que atraviesa el poema.", "https://dcc.dickinson.edu/catullus/63"),
        "JAIIO-0545": (shared_qids("Catulo_Carmen_065", {"Ortale"}),
                       "Segunda ocurrencia, documentada en la capa filológica anterior.",
                       "https://dcc.dickinson.edu/catullus/65"),
    }
    additions, ledger = [], []
    for row in original:
        m = row.mention
        span = position(m)
        if span in raw_by_pos:
            continue
        if span in c61_by_pos:
            addition = c61_by_pos[span]
            why, source = "Ocurrencia ya aprobada en la capa exhaustiva de C61.", "GT_C61_e2e.json"
        else:
            if m.poem_id == c62 and m.surface == "Hymen":
                qids = shared_qids(c62, {"Hymenaee"})
                why, source = "Invocación del mismo estribillo de C62.", "https://dcc.dickinson.edu/catullus/62"
            else:
                qids, why, source = manual[m.id]
            addition = None if qids is None else replace(row, accepted=qids, status="LINKED" if qids else "PENDING",
                                                         source="SUPLEMENTO_DOCUMENTADO")
        if addition:
            additions.append(addition)
        ledger.append((row, addition, why, source))
    for span, row in c61_by_pos.items():
        if span not in raw_by_pos and span not in original_by_pos:
            additions.append(row)
            ledger.append((None, row, "Ocurrencia aprobada en la capa exhaustiva de C61.", "GT_C61_e2e.json"))
    if (len(ledger), len(additions), sum(r.status == "LINKED" for r in additions)) != (48, 47, 45):
        raise ValueError("Las diferencias posicionales ya no corresponden al inventario auditado")
    return (*raw, *additions), ledger


def key_maps(original, raw, extended, model_inputs):
    """Join by exact archival offsets, then use stable IDs on the clean model text."""
    main_ids = {r.mention.id for r in model_inputs}
    main = {position(r.mention): r for r in raw if r.mention.id in main_ids}
    input_rows = {**{position(r.mention): r for r in original if r.accepted},
                  **{position(r.mention): r for r in extended if r.status == "LINKED"}, **main}
    old = {input_rows[position(r.mention)].mention.id: r for r in original if r.accepted}
    new = {r.mention.id: r for r in raw if r.status == "LINKED"}
    added = {r.mention.id: r for r in extended if r.status == "LINKED"}
    supplement = tuple(r for r in input_rows.values() if r.mention.id not in main_ids)
    return {JAIIO: old, SADIO: new, EXTENDED: added}, supplement


def status_of(qid):
    return {"status": "LINKED" if qid else "LEGACY_UNSPECIFIED", "qid": qid,
            "retrieved": [qid] if qid else [], "offered": [qid] if qid else []}


def el_score(reference, outputs):
    if any(mid not in outputs for mid in reference):
        return None
    hits = sum(outputs[mid]["status"] == "LINKED" and outputs[mid]["qid"] in r.accepted for mid, r in reference.items())
    links = sum(outputs[mid]["status"] == "LINKED" for mid in reference)
    n = len(reference)
    return {"n": n, "aciertos": hits, "enlaces_emitidos": links,
            "exactitud": hits / n, "precision": hits / links if links else None,
            "recall": hits / n, "f1": 2 * hits / (n + links)}


def compare_el(maps, paired_ids, system_outputs, *, statistics=False):
    reviewed = {mid: maps[SADIO][mid] for mid in paired_ids}
    dual = tuple(mid for mid in paired_ids if mid in maps[JAIIO])
    cohorts = [("EL pareado, ambas referencias", JAIIO, {mid: maps[JAIIO][mid] for mid in dual}),
               ("EL pareado, ambas referencias", SADIO, {mid: reviewed[mid] for mid in dual}),
               ("EL pareado, GT aprobado", SADIO, reviewed)]
    cohorts.extend(("EL con mención suministrada", ref, rows) for ref, rows in maps.items())
    results, paired = [], []
    for scope, reference, rows in cohorts:
        values = {name: el_score(rows, found) for name, found in system_outputs.items()}
        for model, scores in values.items():
            if scores is None:
                continue
            result = {"cohorte": scope, "GT": reference, "sistema": model, **scores}
            for baseline in BASELINES:
                prior = values.get(baseline)
                result[f"delta_pp_vs_{baseline}"] = 100 * (scores["exactitud"] - prior["exactitud"]) if prior else None
                if statistics and prior and model != baseline and model not in BASELINES:
                    def correct(mid, output):
                        return output[mid]["status"] == "LINKED" and output[mid]["qid"] in rows[mid].accepted

                    trials = [(row.mention.poem_id, correct(mid, system_outputs[baseline]), correct(mid, system_outputs[model]))
                              for mid, row in rows.items()]
                    paired.append({"cohorte": scope, "GT": reference, "sistema": model, "comparado_con": baseline,
                                   **paired_poems(trials, seed=20261117, replicates=2000)})
            results.append(result)
    by_scope = {(r["cohorte"], r["GT"], r["sistema"]): r for r in results}
    for r in results:
        old = by_scope.get((r["cohorte"], JAIIO, r["sistema"]))
        r["delta_pp_de_GT"] = (100 * (r["exactitud"] - old["exactitud"])
                              if old and r["GT"] == SADIO and r["cohorte"] == "EL pareado, ambas referencias" else None)
    for index, p in holm({i: item["cluster_permutation_micro_p"] for i, item in enumerate(paired)}).items():
        paired[index]["cluster_permutation_micro_p_holm"] = p
    return results, paired


def measurement_row(m, system, scope, reference):
    return {"cohorte": scope, "GT": reference, "sistema": system,
            "n": m["gold"], "aciertos": m["matches"], "predicciones": m["predicted"],
            "precision": m["precision"], "recall": m["verified_reference_recall"], "f1": m["f1"]}


def add_metric_deltas(rows):
    indexed = {(r["cohorte"], r["GT"], r["sistema"]): r for r in rows}
    for row in rows:
        for baseline in BASELINES:
            for metric in ("recall", "f1"):
                before = indexed.get((row["cohorte"], row["GT"], baseline), {}).get(metric)
                row[f"delta_pp_{metric}_vs_{baseline}"] = (None if before is None or row[metric] is None
                                                            else 100 * (row[metric] - before))
    return rows


def compare_ner(original, raw, extended, c61_rows, detections, overlap):
    references = [(JAIIO, original), (SADIO, raw), (EXTENDED, extended)]
    c61 = "Catulo_Carmen_061"
    common = {position(r.mention) for r in original} & {position(r.mention) for r in raw if r.status != "EXCLUDED"}
    results = []
    for name, found in detections.items():
        for label, ref in references:
            for scope, poems, complete in [("NER 107 poemas comunes", overlap, False),
                                            ("NER C61", {c61}, label == EXTENDED)]:
                gold = c61_rows if complete else [r for r in ref if r.mention.poem_id in poems]
                m = evaluate_ner(gold, [m for m in found if m.poem_id in poems], complete=complete)["metrics"]
                for rule in ("exact", "typed_any_of"):
                    results.append(measurement_row(m[rule], name, f"{scope} / {rule}", label))
            if label != EXTENDED:
                gold = [r for r in ref if position(r.mention) in common and r.mention.poem_id in overlap]
                m = evaluate_ner(gold, [m for m in found if m.poem_id in overlap])["metrics"]["typed_any_of"]
                results.append(measurement_row(m, name, "NER mismos spans, efecto de las etiquetas", label))
    return add_metric_deltas(results)


def compare_e2e(original, c61_rows, c61, archives):
    poem = "Catulo_Carmen_061"
    references = {JAIIO: [r for r in original if r.mention.poem_id == poem and r.accepted],
                  EXTENDED: [r for r in c61_rows if r.status == "LINKED"]}
    runs = {name: ([m for m in found if m.poem_id == poem], outputs) for name, (found, outputs) in archives.items()}
    for profile, (data, routes) in c61.items():
        runs.update({f"{profile} / {name}": (data[0], outputs) for name, outputs in routes.items()})
    policy = {"require_human": False, "fields": ["accepted"]}
    table = []
    for name, (found, outputs) in runs.items():
        for label, reference in references.items():
            measure = evaluate_end_to_end(reference, found, outputs, policy, complete=True)["metrics"]
            hits, gold = measure["matches"], len(reference)
            links = sum(outputs[m.id]["status"] == "LINKED" for m in found)
            # Precision and F1 need a reference exhaustively reviewed for this poem.
            m = {**measure, "predicted": links, "precision": hits / links if label == EXTENDED and links else None,
                 "f1": 2 * hits / (gold + links) if label == EXTENDED else None}
            table.append(measurement_row(m, name, "End-to-end C61 / span, tipo y QID", label))
    return add_metric_deltas(table)


def write_tables(path, tables):
    path.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        if not rows:
            continue
        csv_table(path / f"{name}.csv", rows, immutable=False)
        groups = defaultdict(list)
        for r in rows:
            groups[r["cohorte"], r["GT"]].append(r)
        md = [f"# {name}", "", "Los deltas se expresan en puntos porcentuales (pp). — indica que la métrica carece de un denominador comparable."]
        for (scope, ref), block in groups.items():
            columns = [key for key in dict.fromkeys(k for row in block for k in row) if key not in {"cohorte", "GT"}
                       and any(row.get(key) is not None for row in block)]
            maxima = {key: max(row[key] for row in block if row.get(key) is not None) for key in columns if key in SCORES}
            md += ["", f"## {scope} · {ref}", "", "| " + " | ".join(columns) + " |",
                   "| " + " | ".join("---" for _ in columns) + " |"]
            for row in block:
                values = []
                for key in columns:
                    v = row.get(key)
                    if v is None:
                        value = "—"
                    elif key.startswith("delta_pp"):
                        value = f"{v:+.2f} pp".replace(".", ",")
                    elif key in SCORES:
                        value = f"{v:.3f}".replace(".", ",")
                        if v == maxima[key]:
                            value = f"**{value}**"
                    else:
                        value = str(v)
                    values.append(value)
                md.append("| " + " | ".join(values) + " |")
        (path / f"{name}.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def write_curation(path, original, raw, extended, ledger):
    path.mkdir(parents=True, exist_ok=True)

    def fields(old, proposed, why, source):
        mention = (proposed or old).mention
        return {"fila_JAIIO": old.mention.id if old else "", "id_propuesto": proposed.mention.id if proposed else "",
                "poema": mention.poem_id, "inicio": mention.start, "fin_exclusivo": mention.end, "literal": mention.surface,
                "tipo": mention.entity_type, "estado_EL": proposed.status if proposed else "MISMA_OCURRENCIA",
                "QID_JAIIO": ";".join(old.accepted) if old else "", "QID_propuestos": ";".join(proposed.accepted) if proposed else "",
                "evidencia": why, "fuente": source}
    cases = [fields(*entry) for entry in ledger]
    approved_pending = [fields(None, row, "Referencia aprobada conserva EL pendiente.", "GT690_jaiio_aprobado.json")
                        for row in raw if row.status == "PENDING"]
    csv_table(path / "Suplemento_posicional.csv", cases, immutable=False)
    csv_table(path / "Pendientes_EL.csv", approved_pending + [r for r in cases if r["estado_EL"] == "PENDING"], immutable=False)
    write_json(path / "Denominadores.json", {name: {"filas": len(r), **Counter(x.status for x in r)}
               for name, r in ((JAIIO, original), (SADIO, raw), (EXTENDED, extended))}, immutable=False)
    proposed = {"version": "CATULO_GT_JAIIO_SADIO_SUPLEMENTO_V1", "status": "SUPLEMENTO_DOCUMENTADO",
                "rows": [asdict(r) for r in extended]}
    write_json(path / "GT_SADIO_suplemento.json", {**proposed, "sha256": digest(proposed)}, immutable=False)
