import csv
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from catulo_el.contracts import Mention
from catulo_el.ejs2027.context import occurrence_audit, window
from catulo_el.ejs2027.ner import evaluate_end_to_end, evaluate_ner, source_offsets
from catulo_el.ejs2027.references import (
    Alternative, ReferenceRow, accepted_targets, check_ids, freeze, load_policies, read_frozen,
    read_rows, validate,
)
from catulo_el.ejs2027.storage import json_bytes

POLICIES = load_policies(Path(__file__).resolve().parents[1] / "configs/ejs2027/policies.json")


def test_import_all_formats_and_freeze(tmp_path):
    sheet = {"mention_id": "m1", "poem_id": "P", "surface": "Roma", "entity_type": "LOC",
             "source": "HUMAN", "status": "LINKED", "start": 0, "end": 4, "exact": "Q1",
             "accepted": "Q2|Q3", "reviewed": True, "occurrence_reviewed": True}
    csv_path = tmp_path / "review.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, sheet.keys())
        writer.writeheader()
        writer.writerow(sheet)
    xlsx_path = tmp_path / "review.xlsx"
    import openpyxl
    book = openpyxl.Workbook()
    book.active.append(list(sheet))
    book.active.append(list(sheet.values()))
    book.save(xlsx_path)
    original = xlsx_path.read_bytes()
    csv_rows = read_rows(csv_path)
    jsonl_path = tmp_path / "review.jsonl"
    jsonl_path.write_bytes(b"".join(json_bytes(asdict(row)) for row in csv_rows))
    assert csv_rows == read_rows(xlsx_path) == read_rows(jsonl_path)
    out = tmp_path / "freeze.json"
    rows = [replace(csv_rows[0], proposed=("Q4",),
                    relations=(Alternative("Q5", "Q1", "historical_region", "Source text distinction", True),))]
    assert accepted_targets(rows[0], POLICIES["STRICT"]) == ("LINKED", ("Q1",))
    assert accepted_targets(rows[0], POLICIES["HUMAN_ANY_OF"])[1] == ("Q1", "Q2", "Q3")
    assert accepted_targets(rows[0], POLICIES["RELATIONAL_FALLBACK"])[1] == ("Q1", "Q2", "Q3", "Q5")
    assert accepted_targets(rows[0], POLICIES["EXPERIMENTAL_SENSITIVITY"])[1] == ("Q1", "Q2", "Q3", "Q4")
    status = freeze(out, rows, "SADIO_HUMAN_REVIEWED_V2", sources=[xlsx_path], texts={"P": "Roma"},
                    approval="Approval reference 1", baseline=csv_rows)
    assert status == "HUMAN_VALIDATED"
    assert read_frozen(out)[0] == tuple(rows)
    assert xlsx_path.read_bytes() == original
    with pytest.raises(FileExistsError):
        freeze(out, rows, "SADIO_HUMAN_REVIEWED_V2", sources=[xlsx_path])
    out.write_bytes(out.read_bytes().replace(b'"Q5"', b'"Q6"'))
    with pytest.raises(ValueError, match="hash"):
        read_frozen(out)
    with pytest.raises(ValueError, match="Stable ID"):
        check_ids([], csv_rows)
    with pytest.raises(ValueError, match="Duplicate mention"):
        validate([*rows, *rows])
    with pytest.raises(ValueError, match="Offset"):
        validate(rows, texts={"P": "Amor"})


def test_approved_el_exclusion_retains_the_ner_span(tmp_path):
    m = Mention("m1", "P", "Roma", "LOC", "test", 0, 4)
    pending = ReferenceRow(m, "PENDING", "OPERATIONAL", proposed=("Q1",))
    source = tmp_path / "source.jsonl"
    source.write_bytes(json_bytes(asdict(pending)))
    args = {"sources": [source], "approval": "Approved EL exclusion", "texts": {"P": "Roma"},
            "baseline": [pending]}
    destination = tmp_path / "frozen.json"
    with pytest.raises(ValueError, match="Human review missing"):
        freeze(destination, [pending], "SADIO_HUMAN_REVIEWED_V2", **args)
    with pytest.raises(ValueError, match="no accepted targets"):
        freeze(destination, [replace(pending, accepted=("Q1",))], "SADIO_HUMAN_REVIEWED_V2",
               approved_el_exclusions={"m1": "Unresolved identity"}, **args)
    freeze(destination, [pending], "SADIO_HUMAN_REVIEWED_V2",
           approved_el_exclusions={"m1": "Unresolved identity"}, **args)
    rows, metadata = read_frozen(destination)
    assert metadata["approved_el_exclusions"] == {"m1": "Unresolved identity"}
    assert metadata["checks"]["pending_validation"] == []
    assert accepted_targets(rows[0], POLICIES["HUMAN_ANY_OF"]) == (None, ())
    assert evaluate_ner(rows, [m])["metrics"]["typed_any_of"]["matches"] == 1


def test_nil_and_repeated_occurrences_keep_ids():
    t = {"P": "Hymen, o Hymen!\n\nHymenaee!"}
    m = Mention("x", "P", "Hymen", "PERSON", "test")
    row = ReferenceRow(m, "NIL", "OPERATIONAL")
    assert accepted_targets(row, POLICIES["FULL690_FALLBACK_ON"]) == ("NIL", ())
    assert accepted_targets(row, POLICIES["STRICT"]) == (None, ())
    assert occurrence_audit([row], t)[0]["unassigned_offsets"] == [(0, 5), (9, 14)]
    with pytest.raises(ValueError, match="adjudicated"):
        window(t["P"], m, "line")
    fixed = replace(m, start=9, end=14)
    context, a, b = window(t["P"], fixed, "stanza", mark=True)
    assert context == "Hymen, o <mention>Hymen</mention>!"
    assert context[a:b] == "Hymen"
    with pytest.raises(ValueError, match="status"):
        validate([replace(row, status="NO_CANDIDATE")])


def test_partial_ner_and_end_to_end_do_not_label_unmatched_as_false_positive():
    m = Mention("a", "P", "Roma", "LOC", "test", 0, 4)
    other = Mention("b", "P", "Tiberi", "LOC", "test", 6, 12)
    gold = [ReferenceRow(m, "LINKED", "OPERATIONAL", ("Q1",), ("Q1",)),
            ReferenceRow(other, "NIL", "OPERATIONAL")]
    pred = (replace(m, id="a1", entity_type="PERSON"),
            replace(other, id="b1", end=11), Mention("p3", "P", "Luna", "PERSON", "test", 16, 20))
    result = evaluate_ner(gold, pred)
    assert result["metrics"]["typed"]["matches"] == 0
    assert result["metrics"]["exact"]["matches"] == 1
    assert result["metrics"]["partial"]["matches"] == 2
    assert result["metrics"]["exact"]["precision"] is None
    assert result["unmatched_review"] == ["p3"]
    assert result["confusion"] == [{"reference": "LOC", "prediction": "PERSON", "count": 1}]
    outcomes = {"a1": {"status": "LINKED", "qid": "Q1", "retrieved": ["Q1"], "offered": ["Q1"]}}
    e2e = evaluate_end_to_end(gold, pred, outcomes, POLICIES["FULL690_FALLBACK_ON"])
    assert e2e["errors"] == {"type": 1, "detection": 1}
    assert e2e["metrics"]["precision"] is None
    assert source_offsets(" a\nb !\n", "a b !") == {0: 1, 2: 3, 4: 5}
    assert source_offsets("Venus\nvenit", "Uenus uenit", normalize_uv=True)[6] == 6
    with pytest.raises(ValueError, match="non-whitespace"):
        source_offsets("Roma.", "Roma")
