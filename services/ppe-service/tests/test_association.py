"""Association rule (P6): no torch, no weights."""

import pytest

from association import AssociationConfig, Detection, associate, assign, ioa, status_of

CFG = AssociationConfig(ppe_threshold=0.3, no_ppe_threshold=0.3, min_ioa=0.5)
P1 = (1, (100.0, 100.0, 200.0, 400.0))
P2 = (2, (300.0, 100.0, 400.0, 400.0))


def det(label, box, score=0.9):
    return Detection(label=label, box=tuple(float(v) for v in box), score=score)


def by_id(results):
    return {r.person_id: r for r in results}


def test_ppe_inside_person_is_compliant():
    res, unassigned = associate([det("PPE", (120, 100, 180, 150))], [P1], CFG)
    assert res[0].status == "compliant"
    assert [d.label for d in res[0].detections] == ["PPE"]
    assert unassigned == 0


def test_no_ppe_inside_person_is_non_compliant():
    res, _ = associate([det("No-PPE", (120, 100, 180, 150))], [P1], CFG)
    assert res[0].status == "non_compliant"


def test_detection_outside_every_person_is_dropped():
    res, unassigned = associate([det("No-PPE", (600, 600, 650, 650))], [P1, P2], CFG)
    assert [r.status for r in res] == ["to_verify", "to_verify"]
    assert all(not r.detections for r in res)
    assert unassigned == 1


def test_no_detection_is_to_verify():
    res, unassigned = associate([], [P1], CFG)
    assert res[0].status == "to_verify" and res[0].detections == [] and unassigned == 0


def test_no_ppe_wins_over_ppe_on_the_same_person():
    dets = [det("PPE", (120, 100, 180, 150), 0.95), det("No-PPE", (110, 200, 190, 300), 0.6)]
    res, _ = associate(dets, [P1], CFG)
    assert res[0].status == "non_compliant"
    assert {d.label for d in res[0].detections} == {"PPE", "No-PPE"}


def test_detection_overlapping_two_persons_goes_to_the_larger_share():
    persons = [(1, (100.0, 100.0, 200.0, 400.0)), (2, (180.0, 100.0, 300.0, 400.0))]
    d = det("No-PPE", (170, 120, 230, 160))          # 30 px inside P1's x-range, 50 px inside P2's
    res, _ = associate([d], persons, CFG)
    r = by_id(res)
    assert r[2].status == "non_compliant" and r[1].status == "to_verify"


def test_overlap_tie_goes_to_the_smaller_person_box():
    big = (1, (0.0, 0.0, 400.0, 400.0))
    small = (2, (100.0, 100.0, 200.0, 300.0))        # a closer person in front of the big box
    d = det("PPE", (120, 110, 180, 150))             # fully inside both
    assert assign(d, [big, small], 0.5) == 2


def test_each_detection_is_assigned_once():
    persons = [(1, (100.0, 100.0, 200.0, 400.0)), (2, (150.0, 100.0, 250.0, 400.0))]
    res, _ = associate([det("PPE", (160, 110, 190, 150))], persons, CFG)
    assert sum(len(r.detections) for r in res) == 1


def test_detection_under_threshold_is_ignored():
    res, unassigned = associate([det("No-PPE", (120, 100, 180, 150), 0.29)], [P1], CFG)
    assert res[0].status == "to_verify" and unassigned == 0


def test_class_thresholds_are_separate():
    cfg = AssociationConfig(ppe_threshold=0.8, no_ppe_threshold=0.2, min_ioa=0.5)
    res, _ = associate([det("PPE", (120, 100, 180, 150), 0.5), det("No-PPE", (120, 200, 180, 260), 0.25)],
                       [P1], cfg)
    assert res[0].status == "non_compliant" and [d.label for d in res[0].detections] == ["No-PPE"]


def test_box_mostly_outside_person_is_not_assigned():
    d = det("PPE", (180, 100, 260, 140))             # 20 / 80 px inside P1 -> IoA 0.25
    res, unassigned = associate([d], [P1], CFG)
    assert res[0].status == "to_verify" and unassigned == 1


def test_results_follow_person_order():
    res, _ = associate([], [P2, P1], CFG)
    assert [r.person_id for r in res] == [2, 1]


@pytest.mark.parametrize("box,expected", [((120, 100, 180, 150), 1.0), ((150, 100, 250, 150), 0.5),
                                          ((300, 300, 350, 350), 0.0), ((120, 100, 120, 150), 0.0)])
def test_ioa(box, expected):
    assert ioa(box, P1[1]) == pytest.approx(expected)


def test_status_of():
    assert status_of([]) == "to_verify"
    assert status_of([det("PPE", (0, 0, 1, 1))]) == "compliant"
    assert status_of([det("PPE", (0, 0, 1, 1)), det("No-PPE", (0, 0, 1, 1))]) == "non_compliant"


# ---- Model v2 (4 classes): detections carry the item (helmet / vest) and the required items count.

HEAD = (120, 100, 180, 150)
TORSO = (110, 160, 190, 280)


def item(label, it, box, score=0.9):
    return Detection(label=label, box=tuple(float(v) for v in box), score=score, item=it)


def test_v2_helmet_and_vest_worn_is_compliant():
    res, _ = associate([item("PPE", "helmet", HEAD), item("PPE", "vest", TORSO)], [P1], CFG)
    assert res[0].status == "compliant"


def test_v2_helmet_without_visible_vest_is_to_verify():
    """v1 would say compliant here: a v2 model knows the vest was never seen."""
    res, _ = associate([item("PPE", "helmet", HEAD)], [P1], CFG)
    assert res[0].status == "to_verify"


def test_v2_missing_vest_is_non_compliant_even_with_a_helmet():
    res, _ = associate([item("PPE", "helmet", HEAD), item("No-PPE", "vest", TORSO)], [P1], CFG)
    assert res[0].status == "non_compliant"


def test_v2_missing_item_that_is_not_required_is_ignored():
    cfg = AssociationConfig(ppe_threshold=0.3, no_ppe_threshold=0.3, min_ioa=0.5, required=("helmet",))
    res, _ = associate([item("PPE", "helmet", HEAD), item("No-PPE", "vest", TORSO)], [P1], cfg)
    assert res[0].status == "compliant"


def test_v2_helmet_only_rule():
    cfg = AssociationConfig(ppe_threshold=0.3, no_ppe_threshold=0.3, min_ioa=0.5, required=("helmet",))
    assert associate([item("No-PPE", "helmet", HEAD)], [P1], cfg)[0][0].status == "non_compliant"
    assert associate([item("PPE", "vest", TORSO)], [P1], cfg)[0][0].status == "to_verify"


def test_v1_detections_keep_the_v1_rule():
    """No item (2-class model): one PPE box is enough, whatever PPE_REQUIRED says."""
    cfg = AssociationConfig(ppe_threshold=0.3, no_ppe_threshold=0.3, min_ioa=0.5, required=("helmet", "vest"))
    assert associate([det("PPE", HEAD)], [P1], cfg)[0][0].status == "compliant"


HANDS = (100, 220, 130, 250)


def test_v3_missing_required_gloves_is_non_compliant():
    cfg = AssociationConfig(ppe_threshold=0.3, no_ppe_threshold=0.3, min_ioa=0.5, required=("helmet", "gloves"))
    res, _ = associate([item("PPE", "helmet", HEAD), item("No-PPE", "gloves", HANDS)], [P1], cfg)
    assert res[0].status == "non_compliant"


def test_v3_every_required_item_worn_is_compliant():
    cfg = AssociationConfig(ppe_threshold=0.3, no_ppe_threshold=0.3, min_ioa=0.5,
                            required=("helmet", "vest", "gloves"))
    dets = [item("PPE", "helmet", HEAD), item("PPE", "vest", TORSO), item("PPE", "gloves", HANDS)]
    assert associate(dets, [P1], cfg)[0][0].status == "compliant"
    assert associate(dets[:2], [P1], cfg)[0][0].status == "to_verify"     # gloves not seen


def test_threshold_per_item_falls_back_to_the_label_threshold():
    cfg = AssociationConfig(ppe_threshold=0.3, no_ppe_threshold=0.3, item_thresholds={("No-PPE", "vest"): 0.6})
    box = (120.0, 100.0, 180.0, 150.0)
    vest, helmet = (Detection("No-PPE", box, 0.5, item=i) for i in ("vest", "helmet"))
    assert associate([vest], [P1], cfg)[0][0].detections == []
    assert associate([helmet], [P1], cfg)[0][0].status == "non_compliant"
    assert cfg.min_threshold == 0.3
    assert AssociationConfig(item_thresholds={("No-PPE", "vest"): 0.15}).min_threshold == 0.15


def item_det(label, item, box=(120, 100, 180, 150), score=0.9):
    return Detection(label=label, box=tuple(float(v) for v in box), score=score, item=item)


def test_missing_lists_the_required_items_seen_missing():
    res, _ = associate([item_det("No-PPE", "helmet"), item_det("PPE", "vest", (110, 160, 190, 300))], [P1], CFG)
    assert res[0].status == "non_compliant"
    assert res[0].missing == ["helmet"]
    assert res[0].not_seen == []


def test_not_seen_explains_to_verify():
    res, _ = associate([item_det("PPE", "helmet")], [P1], CFG)
    assert res[0].status == "to_verify"
    assert res[0].missing == []
    assert res[0].not_seen == ["vest"]


def test_missing_item_not_required_is_ignored():
    cfg = AssociationConfig(min_ioa=0.5, required=("helmet",))
    res, _ = associate([item_det("PPE", "helmet"), item_det("No-PPE", "gloves", (110, 300, 140, 330))], [P1], cfg)
    assert res[0].status == "compliant"
    assert res[0].missing == [] and res[0].not_seen == []


def test_two_class_boxes_give_no_item_lists():
    res, _ = associate([det("No-PPE", (120, 100, 180, 150))], [P1], CFG)
    assert res[0].status == "non_compliant"
    assert res[0].missing == [] and res[0].not_seen == []
