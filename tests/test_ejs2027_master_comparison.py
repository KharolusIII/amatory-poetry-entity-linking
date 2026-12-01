from catulo_el.contracts import Mention
from catulo_el.ejs2027.master_comparison import BASELINES, EXTENDED, JAIIO, SADIO, compare_el, key_maps, status_of
from catulo_el.ejs2027.references import ReferenceRow


def entity(mid, start, qid):
    return ReferenceRow(Mention(mid, "C01", "Roma", "LOC", "test", start, start + 4),
                        "LINKED", "test", accepted=(qid,))


def test_supplement_shares_one_inference_per_position_but_keeps_each_gt():
    old_main = entity("old-main", 42, "Q1")
    old_extra = entity("old-extra", 62, "Q2")
    new_main = entity("new-main", 42, "Q3")
    new_extra = entity("new-extra", 62, "Q4")
    clean_main = entity("new-main", 33, "Q3")
    maps, supplemental = key_maps((old_main, old_extra), (new_main,), (new_main, new_extra), (clean_main,))
    assert maps[JAIIO] == {"new-main": old_main, "new-extra": old_extra}
    assert maps[EXTENDED] == {"new-main": new_main, "new-extra": new_extra}
    assert supplemental == (new_extra,)


def test_gt_delta_keeps_predictions_fixed_and_never_imputes_missing_outputs():
    old = entity("span", 42, "Q1")
    new = entity("span", 42, "Q2")
    maps = {JAIIO: {"span": old}, SADIO: {"span": new}, EXTENDED: {"span": new}}
    outputs = {BASELINES[0]: {"span": status_of("Q1")}, "hybrid": {"span": status_of("Q2")}, "pending": {}}
    rows, _ = compare_el(maps, ["span"], outputs)
    assert all(r["sistema"] != "pending" for r in rows)
    current = next(r for r in rows if r["GT"] == SADIO and r["sistema"] == "hybrid")
    assert current["exactitud"] == 1
    assert current["delta_pp_de_GT"] == 100
    assert current[f"delta_pp_vs_{BASELINES[0]}"] == 100
