import csv
from hashlib import sha256
import json

from openpyxl import Workbook
import pytest

from catulo_el.contracts import Mention
from catulo_el.ejs2027.archive_replay import position_replay
from catulo_el.ejs2027.context import boundary_proposals
from catulo_el.ejs2027.entity_types import project_type
from catulo_el.ejs2027.first50 import HEADERS, export, extract, load, recover_reviewed_spans, resolve, to_reference
from catulo_el.ejs2027.metrics import evaluate_rows, shortlist_coverage, summarize
from catulo_el.ejs2027.ner import evaluate_end_to_end, evaluate_ner
from catulo_el.ejs2027.references import ReferenceRow
from catulo_el.ejs2027.retrieval import ArchivedWikidataB, ENDPOINT, read_snapshot, retrieve_snapshot
from catulo_el.ejs2027.storage import read_jsonl, write_json

POLICY = {"require_human": False, "fields": ["accepted"]}


def integrated_fixture(tmp_path, *, count=50):
    book = Workbook()
    sheet = book.active
    sheet.title = "COTEJO_690"
    sheet.append(["Title"])
    sheet.append(["Group"])
    header = [None] * 56
    for position, value in HEADERS.items():
        header[position] = value
    sheet.append(header)
    original = book.create_sheet("FUENTE_JAIIO")
    original.append(["poem_id", "mention", "start_token", "end_token", "type", "qid",
                     "wikidata_label_en", "Gentilicio", "Comments"])
    prepared = []
    for number in range(1, count + 1):
        row = [None] * 56
        mention = {49: "Parthos", 50: "Nilus"}.get(number, "Roma")
        stable = f"id-{number:02d}"
        row[:6] = [stable, "Carmen_001", mention, number + 1, "1", f"{mention} in context"]
        status = "VALIDADA" if number <= 42 else "EN REVISIÓN" if number <= 48 else "PENDIENTE"
        row[13] = status
        if status != "PENDIENTE":
            row[14:18] = ["VERIFICADO", "NORP;LOC", "ANY-OF", "Q3;Q4"]
        row[26], row[35], row[55] = "LOC", "Q1", "Comentario original"
        row[44] = "Q99999"  # A model output must stay outside the reference.
        sheet.append(row)
        original.append(["Carmen_001", mention, None, None, "LOC", "Q1", None, None, row[55]])
        prepared.append({"mention": {"id": stable, "poem_id": "Carmen_001", "surface": mention,
                                     "context": f"archived {mention}", "entity_type": "LOC", "provenance": "archive"},
                         "candidates": []})
    spreadsheet = tmp_path / "integrated.xlsx"
    book.save(spreadsheet)
    prepared_path = tmp_path / "prepared.json"
    write_json(prepared_path, prepared)
    (tmp_path / "Carmen_001.txt").write_text("Roma Parthos Nilus", encoding="utf-8")
    return spreadsheet, prepared_path


def test_first50_roundtrip_order_and_source_integrity(tmp_path):
    workbook, prepared = integrated_fixture(tmp_path)
    content = workbook.read_bytes()
    rows, source_sha = extract(workbook, prepared, tmp_path)
    assert (rows, source_sha) == extract(workbook, prepared, tmp_path)
    assert workbook.read_bytes() == content
    assert source_sha == sha256(content).hexdigest()
    path = tmp_path / "first50.jsonl"
    export(path, rows, source_sha, code_version="test", source_name=workbook.name, csv_export=True)
    references, meta = load(path)
    assert len(references) == 50
    assert [r.mention.id for r in references] == [f"id-{n:02d}" for n in range(1, 51)]
    assert meta["human_counts"] == {"VALIDADA": 42, "EN REVISIÓN": 6, "PENDIENTE": 2}
    assert [r.mention.surface for r in references[-2:]] == ["Parthos", "Nilus"]
    assert references[-1].accepted == ("Q1",)
    assert references[-1].source == "ORIGINAL"
    assert references[42].source == "OPERATIONAL"
    assert references[0].accepted == ("Q3", "Q4")
    assert references[0].mention.entity_type == "NORP;LOC"
    assert references[0].mention.context == "archived Roma"
    saved = read_jsonl(path)
    with path.with_suffix(".csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_values = [{k: json.loads(v) for k, v in row.items()} for row in csv.DictReader(stream)]
    assert saved == csv_values
    assert all(row["original_jaiio_comment"] == "Comentario original" for row in saved)
    with pytest.raises(FileExistsError):
        export(path, rows, source_sha, code_version="test", source_name=workbook.name, csv_export=True)
    before = path.read_bytes()
    export(path, rows, source_sha, code_version="test", source_name=workbook.name, csv_export=True, replace=True)
    assert path.read_bytes() == before
    path.write_bytes(before + b"\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        load(path)


def test_adjudicated_spans_require_exact_poem_and_distinct_offsets(tmp_path):
    workbook, prepared = integrated_fixture(tmp_path)
    rows, source_sha = extract(workbook, prepared, tmp_path)
    quote = 'La ocurrencia adjudicada tiene offsets [0,4).'
    for row in rows[:2]:
        row['philological_justification'] = quote
    reference = tmp_path / 'original.jsonl'
    export(reference, rows, source_sha, code_version='test', source_name=workbook.name)
    initial = reference.read_bytes()
    decision = {'mention_id':rows[0]['stable_id'], 'start':0, 'end':4, 'evidence':quote}
    selections = tmp_path / 'adjudications.json'
    write_json(selections, [decision], immutable=False)
    recovered, parent, manifest = recover_reviewed_spans(reference, selections, tmp_path)
    new = to_reference(recovered[0], validated_r=True)
    assert (new.mention.start, new.mention.end, new.mention.surface) == (0,4,'Roma')
    assert new.occurrence_reviewed and new.accepted == ('Q3','Q4')
    assert recovered[0]['offset_evidence'] == quote and recovered[0]['offset_source'] == 'HUMAN_JUSTIFICATION'
    assert manifest['parent_sha256'] == parent['sha256'] and manifest['recovered_ids'] == [new.mention.id]
    assert reference.read_bytes() == initial

    write_json(selections, [{**decision, 'end':3}], immutable=False)
    with pytest.raises(ValueError, match='absent from the adjudication evidence'):
        recover_reviewed_spans(reference, selections, tmp_path)
    write_json(selections, [decision, {**decision, 'mention_id': rows[1]['stable_id']}], immutable=False)
    with pytest.raises(ValueError, match='duplicate a reference occurrence'):
        recover_reviewed_spans(reference, selections, tmp_path)


@pytest.mark.parametrize(("state", "decision", "human", "original", "result", "target"), [
    ("PENDIENTE", None, (), (), "PENDING", ()),
    ("PENDIENTE", None, (), ("Q1",), "LINKED", ("Q1",)),
    ("EN REVISIÓN", "NIL", (), ("Q1",), "NIL", ()),
    ("VALIDADA", "EXCLUIR", (), ("Q1",), "EXCLUDED", ()),
    ("EN REVISIÓN", "NO_CANDIDATE", (), ("Q1",), "LINKED", ("Q1",)),
    ("EN REVISIÓN", "NO_CANDIDATE", (), (), "PENDING", ()),
    ("VALIDADA", "CONSERVAR", (), ("Q1",), "LINKED", ("Q1",)),
    ("EN REVISIÓN", "REEMPLAZAR", (), ("Q1",), "PENDING", ()),
    ("VALIDADA", "REEMPLAZAR", ("Q2", "Q1"), ("Q1",), "LINKED", ("Q2", "Q1")),
    ("EN REVISIÓN", "ANY-OF", ("Q2", "Q3"), ("Q1",), "LINKED", ("Q2", "Q3")),
])
def test_decision_precedence(state, decision, human, original, result, target):
    kind, targets, status, provenance = resolve(state, "LOC", original, "PERSON;LOC", decision, human, ())
    assert (kind, targets, status) == ("PERSON;LOC", target, result)
    assert provenance["type"] == ("HUMAN_CONFIRMED" if state == "VALIDADA" else "HUMAN_PROVISIONAL")


def test_compound_ner_metrics_and_excluded_el(tmp_path):
    workbook, prepared = integrated_fixture(tmp_path)
    rows, _ = extract(workbook, prepared, tmp_path)
    first = {**rows[0], "mention": "Roma", "start": 0, "end": 4}
    r = to_reference(first)
    assert project_type(r.mention.entity_type, "literal") == "NORP"
    assert project_type(r.mention.entity_type, "contextual") == "LOC"
    p = Mention("p", r.mention.poem_id, "Roma", "LOC", "test", 0, 4)
    evaluation = evaluate_ner((r,), (p,))
    assert evaluation["metrics"]["typed"]["matches"] == 0
    assert evaluation["metrics"]["typed_any_of"]["matches"] == 1
    assert evaluation["metrics"]["typed_literal"]["matches"] == 0
    assert evaluation["metrics"]["typed_contextual"]["matches"] == 1
    excluded = to_reference({**rows[1], "reference_status": "EXCLUDED", "reference_qids": ()})
    outcome = {"retrieved": ["Q3", "Q4"], "ranked": ["Q3", "Q4"], "offered": ["Q3", "Q4"],
               "status": "LINKED", "qid": "Q4"}
    for label in ("NORP", "LOC"):
        predicted = Mention("p", r.mention.poem_id, "Roma", label, "test", 0, 4)
        e2e = evaluate_end_to_end((r,), (predicted,), {"p": outcome}, POLICY)
        assert e2e["metrics"]["matches"] == 1
    strict = evaluate_end_to_end((r,), (p,), {"p": outcome}, POLICY, type_view="exact")
    assert strict["errors"] == {"type": 1}
    wrong_qid = evaluate_end_to_end((r,), (p,), {"p": {**outcome, "qid": "Q5"}}, POLICY)
    assert wrong_qid["errors"] == {"disambiguation": 1}
    summary = summarize(evaluate_rows((r, excluded), {r.mention.id: outcome}, POLICY))
    assert summary["all"]["requested"] == 2 and summary["all"]["excluded"] == 1
    assert summary["all"]["correct"] == 1 and summary["sensitivity"]["validated_only"]["requested"] == 2


def test_partial_archive_is_distinguished_from_empty_search(tmp_path):
    _, prepared = integrated_fixture(tmp_path)
    cache = tmp_path / "cache"
    params = {"action": "wbsearchentities", "search": "roma", "language": "la", "limit": 15, "format": "json"}
    key = sha256(json.dumps([ENDPOINT, params], sort_keys=True).encode()).hexdigest()
    write_json(cache / f"{key}.json", {"search": [{"id": "Q1", "label": "Roma"}]})
    retriever = ArchivedWikidataB({"per_query": 15, "languages": ["la", "en"], "orthography": [],
                                   "morphology": False}, {}, cache, prepared)
    mention = Mention("id-01", "Carmen_001", "Roma", "LOC", "test")
    destination = retrieve_snapshot((mention,), retriever, tmp_path / "replay", tag="archive_replay")
    items = json.loads(destination.read_bytes())["items"]
    assert [q["response_source"] for q in items[0]["queries"]] == ["archive_hit", "archive_miss"]
    pools, _ = read_snapshot(destination, mentions=(mention,))
    assert pools[mention.id][0].qid == "Q1"


def test_validated_r_is_authoritative_and_distinct_from_smoke(tmp_path):
    workbook, prepared = integrated_fixture(tmp_path)
    rows, source_sha = extract(workbook, prepared, tmp_path)
    rows[0].update(accepted_qids=(), qid_decision="CONSERVAR", reference_qids=("Q1",))
    rows[1].update(accepted_qids=(), qid_decision="NIL", reference_qids=(), reference_status="NIL")
    rows[2]["reference_qids"] = ("Q999",)
    path = tmp_path / "first50.jsonl"
    export(path, rows, source_sha, code_version="test", source_name=workbook.name)
    strict, meta = load(path, validated_r=True)
    smoke, _ = load(path)
    assert len(strict) == len(smoke) == 50
    assert meta["reference_view"] == "FIRST50_VALIDATED_R"
    assert strict[0].status == "PENDING" and smoke[0].accepted == ("Q1",)
    assert strict[1].status == "NIL" and strict[1].accepted == ()
    assert strict[2].accepted == ("Q3", "Q4") and smoke[2].accepted == ("Q999",)
    assert strict[42].status == "PENDING" and smoke[42].accepted == ("Q3", "Q4")
    assert strict[-1].status == "PENDING" and smoke[-1].accepted == ("Q1",)


def test_shortlist_counts_use_linkable_denominator_and_show_new_targets():
    reports = [{"mention_id": mid, "gold": gold, "rank": rank, "candidate_rank": rank,
                "rank_evaluable": True, "scored": True}
               for mid, gold, rank in (("first", "LINKED", 1), ("late", "LINKED", 8),
                                       ("missing", "LINKED", None), ("nil", "NIL", None))]
    summary = shortlist_coverage(reports, (15, 5, 10))
    assert summary["5"]["n"] == 3
    assert summary["5"]["lost_from_candidates"] == 1 and summary["5"]["in_shortlist"] == 1
    assert summary["10"]["additional_ids"] == ["late"] and summary["15"]["additional_ids"] == []


def test_positional_replay_checks_actual_candidate_order():
    original = {mid: {"payload_group": "a", "offered": ["Q1", "Q2"], "status": "LINKED", "qid": "Q1"}
                for mid in ("different_set", "reverse", "repeated", "primary")}
    alternative = {
        "different_set": dict(original["different_set"], offered=["Q1", "Q3"], payload_group="b"),
        "reverse": dict(original["reverse"], offered=["Q2", "Q1"], payload_group="c", qid="Q2"),
        "repeated": dict(original["repeated"]),
        "primary": dict(original["primary"], payload_group=None),
    }
    assert position_replay(original, alternative) == {
        "different_candidate_sets": 1, "effective_permutations": 1, "decision_changes_on_permutations": 1,
        "identical_payloads": 1, "decision_changes_on_identical_payloads": 0, "without_two_decider_payloads": 1,
    }


def test_boundary_proposals_preserve_original_characters_and_offsets():
    assert boundary_proposals("Flavi, Sacas.", "Flaui", []) == [
        {"start": 0, "end": 5, "observed": "Flavi", "line": 1, "transformations": ["u_v"]},
    ]
    assert boundary_proposals("Flavi, Sacas.", "Sacas ", []) == [
        {"start": 7, "end": 12, "observed": "Sacas", "line": 1, "transformations": ["trimmed_boundaries"]},
    ]


def test_end_to_end_separates_nil_error_and_missing_reference():
    rows = (
        ReferenceRow(Mention("g", "P", "Flavi", "PERSON", "test", 0, 5), "NIL", "HUMAN", reviewed=True),
        ReferenceRow(Mention("u", "P", "Roma", "LOC", "test", 7, 11), "PENDING", "ORIGINAL"),
        ReferenceRow(Mention("m", "P", "Lesbia", "PERSON", "test"), "NIL", "HUMAN", reviewed=True),
    )
    predicted = (Mention("p", "P", "Flavi", "PERSON", "test", 0, 5),)
    evaluation = evaluate_end_to_end(rows, predicted, {"p": {"status": "NO_CANDIDATE", "qid": None}}, POLICY)
    assert evaluation["errors"] == {"nil": 1}
    assert evaluation["unscorable_reference"] == 1
    assert evaluation["missing_offsets_with_target"] == 1
    assert evaluation["metrics"]["gold"] == 1


def test_integrated_import_preserves_all_690_rows_and_pending_state(tmp_path):
    workbook, prepared = integrated_fixture(tmp_path, count=690)
    rows, source_sha = extract(workbook, prepared, tmp_path, integrated=True)
    assert len(rows) == 690 and rows[-1]["source_excel_row"] == 693
    path = tmp_path / "integrated.jsonl"
    export(path, rows, source_sha, code_version="test", source_name=workbook.name,
           dataset="SADIO_690_WORKING")
    ref, meta = load(path)
    assert meta["reference_view"] == "SADIO_690_VALIDATED_R"
    assert ref[0].accepted == ("Q3", "Q4") and ref[-1].status == "PENDING"
    assert len({r.mention.id for r in ref}) == 690
