"""Read-only imports and frozen, provenance-aware reference versions."""
from collections import defaultdict
import csv
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from ..contracts import Mention
from ..full_data import load_full, qids
from .storage import digest, read_json, read_jsonl, utc_now, write_json

VERSIONS = {
    "JAIIO_ORIGINAL", "SADIO_OPERATIONAL_V1", "SADIO_SENSITIVITY",
    "SADIO_HUMAN_REVIEWED_V2",
}
QID = re.compile(r"Q[1-9][0-9]*\Z")


@dataclass(frozen=True)
class Alternative:
    qid: str
    exact_qid: str
    relation: str
    rationale: str
    approved: bool = False


@dataclass(frozen=True)
class ReferenceRow:
    mention: Mention
    status: str
    source: str
    exact: tuple[str, ...] = ()
    accepted: tuple[str, ...] = ()
    proposed: tuple[str, ...] = ()
    relations: tuple[Alternative, ...] = ()
    groups: tuple[str, ...] = ()
    referent_id: str | None = None
    reviewed: bool = False
    occurrence_reviewed: bool = False


def accepted_targets(row, policy):
    """Return (status, QIDs). PENDING and unresolved target sets are ineligible."""
    if row.status in {"PENDING", "EXCLUDED"}:
        return None, ()
    require_review = policy["require_human"]
    if require_review and (not row.reviewed or row.source != "HUMAN"):
        return None, ()
    if row.status == "NIL":
        return "NIL", ()
    fields = policy["fields"]
    targets = {q for field in fields for q in getattr(row, field)}
    if policy.get("approved_relations"):
        targets.update(item.qid for item in row.relations
                       if item.approved and item.exact_qid in targets)
    return ("LINKED", tuple(sorted(targets))) if targets else (None, ())


def load_policies(path):
    rules = read_json(path)
    for name, policy in rules.items():
        if set(policy) - {"fields", "require_human", "approved_relations"}:
            raise ValueError(f"Unknown policy option in {name}")
        if not isinstance(policy["require_human"], bool) or not set(policy["fields"]) <= {
            "exact", "accepted", "proposed"
        }:
            raise ValueError(f"Invalid policy {name}")
        if "proposed" in policy["fields"] and name != "EXPERIMENTAL_SENSITIVITY":
            raise ValueError("Proposed QIDs are restricted to sensitivity analysis")
        if policy.get("approved_relations") and not policy["require_human"]:
            raise ValueError("Relational fallback requires human review")
    return rules


def _fields(value):
    if isinstance(value, (tuple, list)):
        return tuple(str(item).strip() for item in value)
    return tuple(piece.strip() for piece in re.split(r"[|;,]", str(value or "")) if piece.strip())


def _flag(value):
    if value in (False, None, "", 0, "false", "False", "0"):
        return False
    if value in (True, 1, "true", "True", "1"):
        return True
    raise ValueError(f"Expected an explicit boolean, got {value!r}")


def _offset(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not re.fullmatch(r"\d+", str(value)):
        raise ValueError(f"Invalid character offset: {value!r}")
    return int(value)


def _canonical(raw):
    values = raw.get("mention")
    if isinstance(values, dict):
        mention = Mention(**values)
    else:
        mention = Mention(str(raw.get("mention_id") or raw.get("record_id") or ""),
                          str(raw.get("poem_id") or ""), str(raw.get("surface") or values or ""),
                          str(raw.get("entity_type") or "UNKNOWN"),
                          str(raw.get("provenance") or raw.get("source") or ""),
                          _offset(raw.get("start")), _offset(raw.get("end")),
                          lemma=raw.get("lemma") or None)
    alternatives = raw.get("relations") or []
    if isinstance(alternatives, str):
        alternatives = json.loads(alternatives)
    relations = tuple(Alternative(qid=r["qid"], exact_qid=r["exact_qid"], relation=r["relation"],
                                  rationale=r["rationale"], approved=_flag(r.get("approved")))
                      for r in alternatives)
    return ReferenceRow(mention, str(raw["status"]), str(raw["source"]),
                        _fields(raw.get("exact")), _fields(raw.get("accepted")),
                        _fields(raw.get("proposed")), relations, _fields(raw.get("groups")),
                        raw.get("referent_id") or None, _flag(raw.get("reviewed")),
                        _flag(raw.get("occurrence_reviewed")))


def read_rows(path, *, sheet=None):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        raw = read_jsonl(path)
    elif suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            raw = list(csv.DictReader(stream))
    elif suffix == ".xlsx":
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            if sheet is None and len(book.sheetnames) != 1:
                raise ValueError("Select the worksheet containing canonical reference columns")
            values = iter(book[sheet or book.sheetnames[0]].values)
            columns = next(values)
            names = [name for name in columns if name]
            if len(names) != len(set(names)):
                raise ValueError("Duplicate worksheet columns")
            raw = [dict(zip(columns, row)) for row in values if any(v is not None for v in row)]
        finally:
            book.close()
    else:
        raise ValueError("Supported reference formats: .jsonl, .csv, .xlsx")
    return tuple(_canonical(row) for row in raw)


def validate(rows, *, texts=None, final=False, approved_el_exclusions=None):
    if not rows:
        raise ValueError("Empty reference")
    exclusions = approved_el_exclusions if approved_el_exclusions is not None else {}
    if (not isinstance(exclusions, dict)
            or exclusions and (not final or any(not isinstance(reason, str) or not reason.strip()
                                                for reason in exclusions.values()))):
        raise ValueError("EL exclusions require a final reference and explicit reasons")
    ids, spans, unresolved = set(), defaultdict(list), []
    for row in rows:
        mention = row.mention
        mid = mention.id
        if mid in ids:
            raise ValueError(f"Duplicate mention ID: {mid}")
        if not re.fullmatch(r"[\w.-]+", mid) or not re.fullmatch(r"[\w.-]+", mention.poem_id):
            raise ValueError(f"Invalid stable identifier: {mid}")
        ids.add(mid)
        if row.source not in {"ORIGINAL", "AI", "OPERATIONAL", "HUMAN"}:
            raise ValueError(f"Invalid source for {mid}: {row.source}")
        if row.status not in {"LINKED", "NIL", "PENDING", "EXCLUDED"}:
            raise ValueError(f"Invalid reference status for {mid}: {row.status}")
        if row.reviewed != (row.source == "HUMAN") or (row.reviewed and row.status == "PENDING"):
            raise ValueError(f"Inconsistent human review fields for {mid}")
        for group in (row.exact, row.accepted, row.proposed):
            if len(group) != len(set(group)) or any(not QID.fullmatch(qid) for qid in group):
                raise ValueError(f"Invalid QID set for {mid}")
        if row.status in {"NIL", "EXCLUDED"} and (row.exact or row.accepted or row.relations):
            raise ValueError(f"{row.status} reference has accepted QIDs for {mid}")
        if row.status == "LINKED" and not (row.exact or row.accepted):
            raise ValueError(f"Linked reference lacks QIDs for {mid}")
        for relation in row.relations:
            if (relation.exact_qid not in row.exact or not QID.fullmatch(relation.qid)
                    or relation.qid == relation.exact_qid or not relation.relation.strip()
                    or not relation.rationale.strip() or (relation.approved and not row.reviewed)):
                raise ValueError(f"Invalid QID relation for {mid}")
        if mid in exclusions and (row.status != "PENDING" or row.exact or row.accepted or row.relations):
            raise ValueError(f"An approved EL exclusion must be pending with no accepted targets: {mid}")
        if final and not row.reviewed and mid not in exclusions:
            raise ValueError(f"Human review missing for {mid}")
        if texts is not None and mention.poem_id not in texts:
            raise ValueError(f"Missing poem for {mid}")
        if mention.start is None:
            unresolved.append(mid)
            if row.occurrence_reviewed:
                raise ValueError(f"Reviewed occurrence missing character offsets for {mid}")
            continue
        if texts is not None and texts[mention.poem_id][mention.start:mention.end] != mention.surface:
            raise ValueError(f"Offset does not match poem for {mid}")
        spans[(mention.poem_id, mention.start, mention.end)].append(mid)
    duplicates = [mids for mids in spans.values() if len(mids) > 1]
    if final and duplicates:
        raise ValueError(f"Duplicate reviewed occurrences: {duplicates}")
    if exclusions.keys() - ids:
        raise ValueError("Approved EL exclusion refers to an unknown mention")
    return {"rows": len(ids), "missing_offsets": unresolved, "duplicate_spans": duplicates,
            "pending_validation": [r.mention.id for r in rows if not r.reviewed and r.mention.id not in exclusions]}


def check_ids(rows, baseline):
    """Keep stable IDs and their poem identities through human adjudication."""
    expected = {row.mention.id: row.mention.poem_id for row in baseline}
    observed = {row.mention.id: row.mention.poem_id for row in rows}
    if observed != expected:
        raise ValueError(f"Stable ID mismatch: {len(expected.keys() - observed.keys())} missing, "
                         f"{len(observed.keys() - expected.keys())} new, "
                         f"{sum(expected[mid] != observed[mid] for mid in expected.keys() & observed.keys())} moved")


def freeze(path, rows, version, *, sources, approval=None, texts=None, baseline=None, approved_el_exclusions=None):
    if version not in VERSIONS:
        raise ValueError(f"Unknown reference version: {version}")
    final = version == "SADIO_HUMAN_REVIEWED_V2" and bool(approval and approval.strip())
    if final and (texts is None or baseline is None):
        raise ValueError("Approved V2 requires the poem texts and operational stable IDs")
    if baseline is not None:
        check_ids(rows, baseline)
    checks = validate(rows, texts=texts, final=final, approved_el_exclusions=approved_el_exclusions)
    status = "HUMAN_VALIDATED" if final else "FROZEN_HISTORICAL" if version == "JAIIO_ORIGINAL" else "PROVISIONAL"
    data = {"version": version, "REFERENCE_STATUS": status, "approval": approval if final else None,
            "created_utc": utc_now(), "checks": checks, "schema_version": 1,
            "sources": {Path(p).name: sha256(Path(p).read_bytes()).hexdigest() for p in sources},
            "rows": [asdict(row) for row in rows]}
    if approved_el_exclusions:
        data["approved_el_exclusions"] = approved_el_exclusions
    write_json(path, {"sha256": digest(data), **data})
    return status


def read_frozen(path):
    document = read_json(path)
    checksum = document.pop("sha256")
    if document.get("schema_version") != 1 or digest(document) != checksum:
        raise ValueError("Reference version or content hash is invalid")
    rows = tuple(_canonical(row) for row in document.pop("rows"))
    final = document["REFERENCE_STATUS"] == "HUMAN_VALIDATED"
    exclusions = document.get("approved_el_exclusions")
    if exclusions and not (isinstance(document.get("approval"), str) and document["approval"].strip()):
        raise ValueError("Approved EL exclusions require a recorded approval")
    validate(rows, final=final, approved_el_exclusions=exclusions)
    return rows, {"sha256": checksum, **document}


def operational_rows(dataset, prepared, *, original=False):
    records, manifest = load_full(dataset)
    items = read_json(prepared)
    mentions = {item["mention"]["id"]: Mention(**item["mention"]) for item in items}
    if len(mentions) != len(items) or mentions.keys() != {r["record_id"] for r in records}:
        raise ValueError("Full reference and prepared snapshot have different IDs")
    result = []
    for row, item in zip(records, items):
        if item["reference_sha256"] != manifest["derived_sha256"]:
            raise ValueError("Historical snapshot was created against another reference")
        audit = row["audit_original"]
        mention = mentions[row["record_id"]]
        if mention.poem_id != row["poem_id"] or mention.surface != row["mention"]:
            raise ValueError(f"Historical occurrence mismatch: {mention.id}")
        groups = [label for label, key in (("gentilicio", "is_gentilicio"),
                                          ("geographic_adjective", "is_geographic_adjective"),
                                          ("multiple_original", "had_multiple_original_qids")) if row[key]]
        original_qids = tuple(qids(audit["qid_original"]))
        if original:
            mention = Mention(mention.id, mention.poem_id, mention.surface,
                              audit.get("type_original") or "UNKNOWN", "JAIIO_ORIGINAL",
                              mention.start, mention.end, mention.context, mention.lemma)
        exact = original_qids if original else tuple(row["exact_qids"])
        accepted = original_qids if original else tuple(row["accepted_qids"])
        result.append(ReferenceRow(mention, "LINKED" if accepted else "NIL",
                                   "ORIGINAL" if original else "OPERATIONAL", exact, accepted,
                                   tuple(qids(audit["qid_candidato_IA_NO_VALIDADO"])), groups=tuple(groups)))
    validate(result)
    return tuple(result)
