"""Deterministic, read-only extraction of the provisional development cohort."""
from collections import Counter
import csv
from datetime import date
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from ..contracts import Mention
from .references import QID, ReferenceRow, validate
from .storage import digest, json_bytes, read_json, read_jsonl, read_poems, utc_now, write_bytes, write_json

VERSION = "FIRST50_DEV"
INTEGRATED_VERSION = "SADIO_690_WORKING"
VALIDATED_POLICY = "FIRST50_VALIDATED_R"
INTEGRATED_POLICY = "SADIO_690_VALIDATED_R"
SMOKE_POLICY = "FIRST50_DEVELOPMENT"
JAIIO_SPAN_ROWS = {
    "GT-0022-2377e020effd2348": (0, "Flavi"),
    "GT-0031-c84009c04df86033": (1, "Catulle"),
    "GT-0033-1f9628f05828c154": (139, "Catulle"),
    "GT-0049-147553f60279951f": (28, "Sacas"),
}
STATES = {"VALIDADA", "EN REVISIÓN", "PENDIENTE", "SEGUNDA OPINIÓN", "BLOQUEADA"}
DECISIONS = {"CONSERVAR", "REEMPLAZAR", "ANY-OF", "NIL", "NO_CANDIDATE", "EXCLUIR"}
HEADERS = {0: "ID estable", 1: "Poema", 2: "Mención textual", 3: "Fila JAIIO", 4: "Verso(s) local",
           5: "Pasaje latino", 13: "ESTADO (EDITAR)", 14: "SPAN validado (EDITAR)", 15: "TIPO final (EDITAR)",
           16: "DECISIÓN QID (EDITAR)", 17: "QID(s) aceptados (EDITAR)", 18: "QID rechazados (EDITAR)",
           19: "RELACIÓN QIDs (EDITAR)", 20: "Justificación (EDITAR)", 21: "Fuente / edición (EDITAR)",
           22: "Revisor (EDITAR)", 23: "Fecha ISO (EDITAR)", 24: "Confianza (EDITAR)",
           26: "Tipo · JAIIO", 35: "QID originales · JAIIO", 55: "COMENTARIO ORIGINAL JAIIO"}


def _optional(value):
    return str(value).strip() or None if value is not None else None


def _qids(value):
    if value is None:
        return ()
    entries = tuple(dict.fromkeys(re.split(r"[\s,;|]+", str(value).strip())))
    if any(entry and not QID.fullmatch(entry) for entry in entries):
        raise ValueError("Invalid QID cell. An empty cell carries no NIL decision")
    return tuple(entry for entry in entries if entry)


def resolve(state, original_type, original, human_type, decision, accepted, rejected):
    """Resolve workbook fields without inferring an ontological NIL or a replacement."""
    if state not in STATES or decision not in DECISIONS | {None}:
        raise ValueError(f"Unknown human status or QID decision: {state!r}, {decision!r}")
    if set(accepted).intersection(rejected):
        raise ValueError("A QID is both explicitly accepted and rejected")
    reference_type = human_type or original_type
    human = "HUMAN_CONFIRMED" if state == "VALIDADA" else "HUMAN_PROVISIONAL"
    provenance = {"type": human if human_type else "JAIIO_ORIGINAL" if original_type else "UNRESOLVED",
                  "qid_decision": human if decision else "UNSPECIFIED"}
    previous = tuple(q for q in original if q not in rejected)
    targets = ()
    if decision in {"NIL", "EXCLUIR"}:
        if accepted:
            raise ValueError(f"Decision {decision} conflicts with accepted QIDs")
        status, qid_source = ("NIL" if decision == "NIL" else "EXCLUDED"), human
    elif decision == "CONSERVAR":
        if accepted and not set(accepted) <= set(original):
            raise ValueError("CONSERVAR must select an original JAIIO QID")
        targets, qid_source = (accepted, human) if accepted else (previous, "JAIIO_ORIGINAL")
        status = "LINKED" if targets else "PENDING"
    else:
        if accepted:
            targets, qid_source = accepted, human
        elif decision in {"ANY-OF", "REEMPLAZAR"}:
            qid_source = "UNRESOLVED_HUMAN_DECISION"
        else:
            targets, qid_source = previous, "JAIIO_ORIGINAL" if previous else "UNRESOLVED"
        if decision == "ANY-OF" and len(targets) < 2:
            targets, qid_source = (), "UNRESOLVED_HUMAN_DECISION"
        status = "LINKED" if targets else "PENDING"
    return reference_type, targets, status, {**provenance, "qids": qid_source}


def _record(row, index, original, prepared):
    stable_id, poem_id, surface, annotation_row, verse, context = row[:6]
    if annotation_row is None or int(annotation_row) != annotation_row or int(annotation_row) < 2:
        raise ValueError(f"Invalid JAIIO row at physical Excel row {index}")
    jaiio_row = int(annotation_row)
    jaiio = original[jaiio_row - 1]
    archived = prepared[stable_id]
    original_type, original_qids = _optional(row[26]), _qids(row[35])
    if ((poem_id, surface) != (jaiio[0], jaiio[1]) or (archived.poem_id, archived.surface) != (poem_id, surface)
            or (original_type, original_qids) != (_optional(jaiio[4]), _qids(jaiio[5]))
            or (row[29], row[30], row[55]) != (jaiio[2], jaiio[3], jaiio[8])):
        raise ValueError(f"Excel and archival occurrence disagree at row {index}")
    state, span, human_type, decision, accepted, rejected, relation, notes, sources, reviewer, review_date, confidence = row[13:25]
    human_type, decision = _optional(human_type), _optional(decision)
    accepted, rejected = _qids(accepted), _qids(rejected)
    entity_type, targets, status, provenance = resolve(
        state, original_type, original_qids, human_type, decision, accepted, rejected)
    issues = []
    parts = (entity_type or "").split(";")
    if status == "PENDING":
        issues.append("unresolved_target")
    if not entity_type:
        issues.append("unresolved_type")
    if archived.start is None or span in {"CORREGIR", "NO LOCALIZABLE", "NO ES ENTIDAD"}:
        issues.append("span_requires_alignment")
    if decision == "REEMPLAZAR" and len(accepted) > 1:
        issues.append("replacement_has_multiple_explicit_targets")
    if decision == "ANY-OF" and len(parts) > 1 and relation == "RELACIONADO NO EQUIVALENTE":
        issues.append("compound_any_of_with_non_equivalent_relation")
    if isinstance(review_date, date):
        review_date = review_date.isoformat()[:10]
    return {
        "stable_id": stable_id, "source_excel_row": index, "original_jaiio_row": jaiio_row,
        "poem_id": poem_id, "verse": verse, "mention": surface, "context": context,
        "model_context": archived.context, "lemma": archived.lemma, "original_type": original_type,
        "original_qids": original_qids, "original_jaiio_comment": jaiio[8], "original_gentilicio": jaiio[7],
        "start_token_original": row[29], "end_token_original": row[30],
        "start": archived.start, "end": archived.end,
        "offset_source": "FULL690_ARCHIVE" if archived.start is not None else None,
        "reference_type": entity_type, "reference_qids": targets, "reference_status": status,
        "qid_decision": decision, "accepted_qids": accepted, "rejected_qids": rejected,
        "qid_relation": relation, "span_status": span, "human_status": state, "human_type": human_type,
        "reference_provenance": provenance, "confidence": confidence, "philological_justification": notes,
        "sources": sources, "reviewer": reviewer, "review_date": review_date, "issues": issues,
    }


def extract(source, prepared_path, poems, *, integrated=False):
    from openpyxl import load_workbook

    workbook = Path(source).read_bytes()
    with ZipFile(BytesIO(workbook)) as archive:
        if corrupt := archive.testzip():
            raise ValueError(f"Workbook ZIP failed validation: {corrupt}")
    book = load_workbook(BytesIO(workbook), read_only=True, data_only=True)
    try:
        sheet = book["COTEJO_690"]
        count = 690 if integrated else 50
        header, *physical = sheet.iter_rows(min_row=3, max_row=count + 3, max_col=56, values_only=True)
        if any(header[k] != label for k, label in HEADERS.items()):
            raise ValueError("Unexpected COTEJO_690 column layout")
        original = list(book["FUENTE_JAIIO"].iter_rows(max_col=9, values_only=True))
        if original[0][:9] != ("poem_id", "mention", "start_token", "end_token", "type", "qid",
                               "wikidata_label_en", "Gentilicio", "Comments"):
            raise ValueError("Unexpected JAIIO sheet layout")
        prepared_records = read_json(prepared_path)
        prepared = {item["mention"]["id"]: Mention(**item["mention"]) for item in prepared_records}
        if len(prepared) != len(prepared_records):
            raise ValueError("Duplicate historical mention")
        rows = [_record(row, i, original, prepared) for i, row in enumerate(physical, 4)]
    finally:
        book.close()
    _check_rows(rows, count)
    if integrated and {row["stable_id"] for row in rows} != prepared.keys():
        raise ValueError("The workbook and the FULL690 snapshot have different stable IDs")
    texts = read_poems(poems, (row["poem_id"] for row in rows))
    validate(tuple(to_reference(row, validated_r=integrated,
                                dataset=INTEGRATED_VERSION if integrated else VERSION) for row in rows), texts=texts)
    return rows, sha256(workbook).hexdigest()


def _check_rows(rows, count):
    if (len(rows) != count or [r["source_excel_row"] for r in rows] != list(range(4, count + 4))
            or len({r["stable_id"] for r in rows}) != count):
        raise ValueError(f"Expected {count} unique IDs in physical Excel rows 4–{count + 3}")


def _validated_target(row):
    if row["human_status"] != "VALIDADA":
        return "PENDING", ()
    targets = tuple(row["accepted_qids"])
    decision = row["qid_decision"]
    if decision in {"NIL", "EXCLUIR"}:
        if targets:
            raise ValueError(f"{row['stable_id']} has accepted QIDs and decision {decision}")
        return ("NIL" if decision == "NIL" else "EXCLUDED"), ()
    return ("LINKED", targets) if targets else ("PENDING", ())


def to_reference(row, *, validated_r=False, dataset=VERSION):
    status, targets = (_validated_target(row) if validated_r else
                       (row["reference_status"], tuple(row["reference_qids"])))
    confirmed = row["human_status"] == "VALIDADA" and status != "PENDING"
    modes = set(row["reference_provenance"].values())
    label_source = ("HUMAN" if confirmed else "OPERATIONAL" if "HUMAN_PROVISIONAL" in modes else "ORIGINAL")
    groups = [f"human:{row['human_status']}", *(f"issue:{x}" for x in row["issues"])]
    if row["original_gentilicio"]:
        groups.append("jaiio_gentilicio_flag")
    if ";" in (row["reference_type"] or ""):
        groups.append("compound_type")
    span_usable = row["span_status"] not in {"CORREGIR", "NO LOCALIZABLE", "NO ES ENTIDAD"}
    start, end = (row["start"], row["end"]) if span_usable else (None, None)
    surface = row.get("span_surface", row["mention"])
    m = Mention(row["stable_id"], row["poem_id"], surface, row["reference_type"] or "UNKNOWN",
                dataset, start, end, row["model_context"], row["lemma"])
    return ReferenceRow(m, status, label_source, targets if len(targets) == 1 else (),
                        targets, groups=tuple(groups), reviewed=confirmed,
                        occurrence_reviewed=row["span_status"] == "VERIFICADO" and start is not None)


def recover_jaiio_spans(reference, jaiio_csv, poems):
    """Prepare an evaluation-only view for the four confirmed FIRST50 occurrences."""
    _, parent = load(reference, validated_r=True)
    if parent["version"] != VERSION:
        raise ValueError("The JAIIO span recovery is restricted to FIRST50")
    rows = read_jsonl(reference)
    selected = {row["stable_id"]: row for row in rows if row["stable_id"] in JAIIO_SPAN_ROWS}
    if selected.keys() != JAIIO_SPAN_ROWS.keys():
        raise ValueError("FIRST50 is missing an approved JAIIO occurrence")
    source = Path(jaiio_csv).read_bytes()
    historical = list(csv.DictReader(StringIO(source.decode("utf-8-sig"))))
    texts = read_poems(poems, (row["poem_id"] for row in rows))
    for mid, (token, surface) in JAIIO_SPAN_ROWS.items():
        row = selected[mid]
        poem = row["poem_id"]
        matches = [old for old in historical if (old["poem_id"], old["mention"], old["start_token"])
                   == (poem, surface, str(token))]
        if (len(matches) != 1 or row["span_status"] != "VERIFICADO"
                or row["human_status"] != "VALIDADA" or row["start"] is not None
                or row["mention"].strip().replace("u", "v") != surface.replace("u", "v")):
            raise ValueError(f"Cannot recover the approved JAIIO occurrence {mid}")
        start, end = int(matches[0]["char_start"]), int(matches[0]["char_end"])
        if texts[poem][start:end] != surface:
            raise ValueError(f"JAIIO offsets disagree with the archived poem for {mid}")
        row.update(start=start, end=end, span_surface=surface, offset_source="JAIIO_2026_CSV",
                   issues=[issue for issue in row["issues"] if issue != "span_requires_alignment"])
    validate(tuple(to_reference(row, validated_r=True) for row in rows), texts=texts)
    evidence = {"parent_sha256": parent["sha256"], "jaiio_csv_sha256": sha256(source).hexdigest(),
                "poems_sha256": digest(texts), "recovered_ids": list(JAIIO_SPAN_ROWS)}
    return rows, parent, evidence


def recover_reviewed_spans(reference, adjudications, poems):
    """Add human-adjudicated offsets to a derived reference after checking the archived text."""
    existing, parent = load(reference, validated_r=True)
    rows = read_jsonl(reference)
    by_id = {row['stable_id']: row for row in rows}
    texts = read_poems(poems, (row['poem_id'] for row in rows))
    occupied = {(row.mention.poem_id, row.mention.start, row.mention.end) for row in existing
                if row.mention.start is not None}
    payload = Path(adjudications).read_bytes()
    records = json.loads(payload.decode('utf-8-sig'))
    if not isinstance(records, list) or not records:
        raise ValueError('Expected a nonempty list of adjudicated spans')
    recovered = []
    for entry in records:
        if not isinstance(entry, dict) or set(entry) != {'mention_id', 'start', 'end', 'evidence'}:
            raise ValueError('Each adjudication needs mention_id, start, end and evidence')
        mid, start, end, evidence = (entry[k] for k in ('mention_id', 'start', 'end', 'evidence'))
        row = by_id.get(mid) if isinstance(mid, str) else None
        if (row is None or row['start'] is not None or row['human_status'] != 'VALIDADA'
                or row['span_status'] != 'VERIFICADO' or row['qid_decision'] == 'EXCLUIR'):
            raise ValueError(f'Expected a validated row with a verified occurrence and missing offsets: {mid}')
        text = texts[row['poem_id']]
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
            raise ValueError(f'Invalid offset range: {mid}')
        if not isinstance(evidence, str) or not evidence.strip() or evidence not in (row['philological_justification'] or ''):
            raise ValueError(f'Adjudication evidence does not match the justification: {mid}')
        interval = rf'\[\s*{start}\s*[,;:]\s*{end}\s*\)'
        if not re.search(interval, evidence):
            raise ValueError(f'Offset range is absent from the adjudication evidence: {mid}')
        surface = text[start:end]
        if surface != row['mention'].strip():
            raise ValueError(f'Adjudicated offsets do not match the archived text: {mid}')
        span = row['poem_id'], start, end
        if span in occupied:
            raise ValueError(f'Adjudicated offsets would duplicate a reference occurrence: {mid}')
        occupied.add(span)
        row.update(start=start, end=end, span_surface=surface, offset_source='HUMAN_JUSTIFICATION',
                   offset_evidence=evidence,
                   issues=[issue for issue in row['issues'] if issue != 'span_requires_alignment'])
        recovered.append(mid)
    validate(tuple(to_reference(row, validated_r=True, dataset=parent['version']) for row in rows), texts=texts)
    manifest = {'parent_sha256': parent['sha256'], 'adjudications_sha256': sha256(payload).hexdigest(),
                'poems_sha256': digest(texts), 'recovered_ids': recovered}
    return rows, parent, manifest


def export(path, rows, source_sha, *, code_version, source_name, csv_export=False, replace=False,
           dataset=VERSION, span_recovery=None):
    path = Path(path)
    count = {VERSION: 50, INTEGRATED_VERSION: 690}[dataset]
    _check_rows(rows, count)
    if path.suffix != ".jsonl":
        raise ValueError("FIRST50 output must be JSONL")
    manifest = path.with_suffix(".manifest.json")
    csv_path = path.with_suffix(".csv")
    targets = [path, manifest, *([csv_path] if csv_export else [])]
    if not replace and any(p.exists() for p in targets):
        raise FileExistsError("Use a new destination or pass --replace after refreshing the audit")
    if replace and csv_path.exists() and not csv_export:
        raise ValueError("Pass --csv to refresh the existing CSV together with JSONL")
    payload = b"".join(json_bytes(row) for row in rows)
    if csv_export:
        out = StringIO(newline="")
        fields = dict.fromkeys(key for row in rows for key in row)
        writer = csv.DictWriter(out, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({key: json.dumps(value, ensure_ascii=False, allow_nan=False)
                          for key, value in row.items()} for row in rows)
        write_bytes(csv_path, out.getvalue().encode("utf-8-sig"), immutable=not replace)
    write_bytes(path, payload, immutable=not replace)
    write_json(manifest, {"version": dataset, "REFERENCE_STATUS": "PROVISIONAL", "schema_version": 1,
                          "created_utc": utc_now(), "source_name": source_name, "source_sha256": source_sha,
                          "code_version": code_version, "extractor_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
                          "sha256": sha256(payload).hexdigest(),
                          "physical_rows": [4, count + 3], "records": len(rows),
                          "human_counts": dict(Counter(r["human_status"] for r in rows)),
                          "issues": dict(Counter(i for r in rows for i in r["issues"])),
                          **({"span_recovery": span_recovery} if span_recovery is not None else {})},
               immutable=not replace)


def load(path, *, validated_r=False):
    path = Path(path)
    meta = read_json(path.with_suffix(".manifest.json"))
    dataset = meta["version"]
    if (dataset not in {VERSION, INTEGRATED_VERSION} or meta["REFERENCE_STATUS"] != "PROVISIONAL"
            or meta["schema_version"] != 1
            or sha256(path.read_bytes()).hexdigest() != meta["sha256"]):
        raise ValueError("FIRST50 manifest or data hash mismatch")
    raw = read_jsonl(path)
    _check_rows(raw, 690 if dataset == INTEGRATED_VERSION else 50)
    validated_r = validated_r or dataset == INTEGRATED_VERSION
    rows = tuple(to_reference(r, validated_r=validated_r, dataset=dataset) for r in raw)
    validate(rows)
    if dict(Counter(r["human_status"] for r in raw)) != meta["human_counts"]:
        raise ValueError("FIRST50 audit counts differ from the manifest")
    view = INTEGRATED_POLICY if dataset == INTEGRATED_VERSION else VALIDATED_POLICY if validated_r else SMOKE_POLICY
    return rows, {**meta, "reference_view": view}
