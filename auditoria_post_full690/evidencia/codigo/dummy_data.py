"""Strict offline loading of the unvalidated 96-row engineering sample."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

STEM = "Catulo_SADIO_dummy_estratificado_96"
DEFAULT_DIR = Path(__file__).resolve().parents[2] / "data" / "dummy"
FIELDS = frozenset((
    "record_id", "subset", "source", "poem_id", "mention", "span",
    "entity_type_original", "qid_original_raw", "qid_original_list", "qid_status",
    "smoke_expected_qid_UNVERIFIED", "gold_exact_qids", "gold_validation_status",
    "nil_confirmed", "context_text", "context_status", "candidates",
    "gentilicio_marker_original", "morphological_class_ai_proposal",
    "related_geographic_qid_ai_proposal", "fallback_admissible_ai_proposal",
    "audit_priority", "human_review_status", "comments_original",
))
SUBSETS = {"estratificada_base": 72, "desafio_dirigido": 24}


def _read_json(path: Path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def load_dummy(directory: Path = DEFAULT_DIR, poems_dir: Path | None = None):
    directory = Path(directory)
    manifest = _read_json(directory / f"{STEM}_manifest.json")
    rows = []
    with (directory / f"{STEM}.jsonl").open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL line {line_number}") from exc
            if not isinstance(row, dict) or set(row) != FIELDS:
                raise ValueError(f"Schema mismatch at line {line_number}")
            rows.append(row)
    validate_dummy(rows, manifest)
    poem_texts = {}
    if poems_dir is not None:
        root = Path(poems_dir)
        for poem_id in {row["poem_id"] for row in rows}:
            if Path(poem_id).name != poem_id:
                raise ValueError("Unsafe poem_id")
            path = root / f"{poem_id}.txt"
            if path.is_file():
                poem_texts[poem_id] = path.read_text(encoding="utf-8")
    return rows, manifest, poem_texts


def validate_dummy(rows, manifest):
    if len(rows) != 96 or manifest["selected_n"] != 96 or manifest["original_n"] != 690:
        raise ValueError("Unexpected sample/source size")
    if dict(Counter(row["subset"] for row in rows)) != SUBSETS:
        raise ValueError("Unexpected subset distribution")
    ids = [row["record_id"] for row in rows]
    if len(ids) != len(set(ids)) or set(ids) != set(manifest["record_ids"]):
        raise ValueError("Duplicate or mismatched record IDs")
    if manifest["core_n"] != 72 or manifest["challenge_n"] != 24:
        raise ValueError("Manifest subset mismatch")
    for row in rows:
        source, span = row["source"], row["span"]
        if set(source) != {"filename", "sha256", "original_excel_row", "audit_status"}:
            raise ValueError("Invalid source provenance")
        if source["sha256"] != manifest["source_sha256"] or source["audit_status"] != "AI_AUDITED_NOT_HUMAN_VALIDATED":
            raise ValueError("Source provenance mismatch")
        if set(span) != {"start_token_original", "end_token_original", "tokenization_verified", "char_offsets"}:
            raise ValueError("Invalid span schema")
        if span["tokenization_verified"] is not False or span["char_offsets"] is not None:
            raise ValueError("Unverified offsets must remain unverified")
        if not isinstance(row["qid_original_list"], list) or not isinstance(row["gold_exact_qids"], list):
            raise ValueError("QID fields must be lists")
        if row["gold_exact_qids"] or row["gold_validation_status"] != "PENDING_HUMAN_VALIDATION":
            raise ValueError("Dummy cannot contain validated gold")
        if row["nil_confirmed"] is not False or row["context_text"] is not None:
            raise ValueError("Dummy has no confirmed NIL or text context")
        if row["qid_status"] not in {"QID_UNICO", "QID_MULTIPLE", "SIN_QID"}:
            raise ValueError("Invalid QID status")
        if len(row["qid_original_list"]) != {"QID_UNICO": 1, "QID_MULTIPLE": 2, "SIN_QID": 0}[row["qid_status"]] and not (row["qid_status"] == "QID_MULTIPLE" and len(row["qid_original_list"]) > 1):
            raise ValueError("QID status/count mismatch")
        expected = row["smoke_expected_qid_UNVERIFIED"]
        if expected is not None and (row["qid_status"] != "QID_UNICO" or expected != row["qid_original_list"][0]):
            raise ValueError("Invalid smoke expectation")
    return True


def summarize(rows, manifest, poem_texts=None):
    return {"dataset": "dummy_96", "records": len(rows), "subsets": dict(Counter(r["subset"] for r in rows)),
            "source_audit_records_declared": manifest["original_n"], "gold_validated": False,
            "poems_with_text": len(poem_texts or {})}


def require_publishable_gold(rows):
    if not rows or any(r["gold_validation_status"] != "HUMAN_VALIDATED" for r in rows):
        raise ValueError("Publication metrics require human-validated gold")
    for row in rows:
        if not row["gold_exact_qids"] and row["nil_confirmed"] is not True:
            raise ValueError("Missing QID is not confirmed NIL")


def require_context(row, poem_texts=None):
    text = row["context_text"] or (poem_texts or {}).get(row["poem_id"])
    if not text:
        raise ValueError("Contextual inference requires poem text")
    return text


def file_sha256(path: Path):
    return sha256(Path(path).read_bytes()).hexdigest()
