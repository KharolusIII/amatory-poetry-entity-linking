import json
from pathlib import Path
import pytest
from catulo_el.dummy_data import DEFAULT_DIR, STEM, file_sha256, load_dummy, require_context, require_publishable_gold, summarize, validate_dummy


EXPECTED_HASHES = {
    ".jsonl": "c279a81853e3a0494dd17a5f40b1f265505d1397f2cfa4d4334cb597149191fc",
    ".xlsx": "7853bcffd05674d47a056500e37cfdcad086199305879901ee05521e5226ef56",
    "_manifest.json": "23939916458f364bc4f375395961266cd634216b5f2e967d1d6bc22e6f3e5633",
}


private_fixture = pytest.mark.skipif(
    not (DEFAULT_DIR / (STEM + ".jsonl")).is_file(), reason="Private exploratory dataset"
)


@private_fixture
def test_read_counts_ids_and_original_bytes():
    rows, manifest, texts = load_dummy()
    assert len(rows) == len({r["record_id"] for r in rows}) == 96
    assert summarize(rows, manifest, texts)["subsets"] == {"estratificada_base": 72, "desafio_dirigido": 24}
    for suffix, digest in EXPECTED_HASHES.items():
        assert file_sha256(DEFAULT_DIR / (STEM + suffix)) == digest
    assert all(r["source"]["sha256"] == manifest["source_sha256"] for r in rows)


@private_fixture
def test_reject_duplicate_and_schema_change():
    rows, manifest, _ = load_dummy()
    duplicate = [dict(row) for row in rows]
    duplicate[1]["record_id"] = duplicate[0]["record_id"]
    with pytest.raises(ValueError):
        validate_dummy(duplicate, manifest)
    bad = [dict(row) for row in rows]
    bad[0]["gold_exact_qids"] = ["Q1"]
    with pytest.raises(ValueError):
        validate_dummy(bad, manifest)


@private_fixture
def test_provisional_labels_cannot_publish_or_supply_context():
    rows, _, _ = load_dummy()
    with pytest.raises(ValueError, match="human-validated"):
        require_publishable_gold(rows)
    with pytest.raises(ValueError, match="poem text"):
        require_context(rows[0])
    assert all(not r["nil_confirmed"] and not r["gold_exact_qids"] for r in rows)


@private_fixture
def test_poems_dir_adds_text_without_inventing_offsets(tmp_path):
    rows, _, _ = load_dummy()
    poem_id = rows[0]["poem_id"]
    (tmp_path / f"{poem_id}.txt").write_text("Synthetic supplied text", encoding="utf-8")
    loaded, _, texts = load_dummy(poems_dir=tmp_path)
    assert require_context(loaded[0], texts) == "Synthetic supplied text"
    assert loaded[0]["span"]["char_offsets"] is None
    assert loaded[0]["context_text"] is None


def test_separate_synthetic_gold_can_pass_publication_guard():
    fixture = json.loads((Path(__file__).parent / "fixtures" / "synthetic_gold.json").read_text(encoding="utf-8"))
    assert fixture["dataset"] == "synthetic_only"
    require_publishable_gold(fixture["records"])
