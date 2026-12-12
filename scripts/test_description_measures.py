"""Offline tests for the package fields read from the description's text (description_measures.py): what the
seller states (guess), what the set's parts compose (compose), the merge and the confidence levels 1-5.

Two parts: the core (any category: stated packed / set / product values, no profile) and the golf_set profile
(clubs + the bag). The golf rows are RapidOCR rows of real fixture products (fixtures/description_images/,
OCR study 2026-11-07), quoted as read; the core's rows are how sellers of other categories write it. The last
part (2026-11-10) quotes OCR rows and typed description lines of the 120 collected sets, product id beside each.
The baselines are the operator's own (category_measures.json, row 50002788).

    .venv/bin/python -m pytest scripts/test_description_measures.py -q
"""
import json
import os
import re

import pytest

import description_measures as D
from package_measures import load_table

GOLF = D.GOLF_SET
BASE = load_table()["rows"][0]["baselines"]         # club 340 g, bag 3800 g, carton 2000 g, driver 1140 + 100 mm,
                                                    # sides 200 x 160 without a bag, 400 x 320 with one
DEFAULT = {"low": 4500, "central": 7000, "high": 11000, "source": "category_default", "confidence": 1}


def fields(**over):
    base = {"product_weight_g": {**DEFAULT, "central": 5700}, "package_weight_g": dict(DEFAULT),
            "package_length_mm": {**DEFAULT, "central": 1250}, "package_width_mm": {**DEFAULT, "central": 280},
            "package_height_mm": {**DEFAULT, "central": 230}}
    return {**base, **over}


def values(g):
    return {k: v["value"]["max"] for k, v in g.items()}


def made(facts, count, bag):
    """The composition with the operator's baselines."""
    return D.compose(facts, count, bag, GOLF, BASE)


def packed(facts, count, bag, **over):
    """One variant's fields: the statements and the composition merged over the defaults (or `over`)."""
    return D.package_for(fields(**over), facts, count, bag, None, GOLF, BASE)[0]


def brief(field):
    return field["value"]["max"], field["confidence"], field["how"]


# ---- the core: any category, no profile ---------------------------------------------------------------------

def test_core_chair_stated_weight_and_size():
    """A camping chair: "제품 무게 / 2.3kg", "사이즈 / 60 x 55 x 90cm". The weight is the product's; its size is read
    as a fact and is no field's (a product is not its box)."""
    f = D.read_rows([["모델명 / CX-200", "제품 무게 / 2.3kg", "사이즈 / 60 x 55 x 90cm", "소재 / 알루미늄"]])
    assert values(D.guess(f)) == {"product_weight_g": 2300} and f["product_sizes"][0]["mm"] == [900, 600, 550]


def test_core_plain_weight_row_and_product_size_label():
    f = D.read_rows([["무게 / 약 12.5kg", "제품 크기(가로x세로x높이) / 450 x 380 x 620 mm"]])
    g = D.guess(f)
    assert brief(g["product_weight_g"]) == (12500, 4, "stated weight") and f["product_sizes"][0]["mm"][0] == 620


def test_core_packed_box_from_an_image_is_4():
    """An image's reading is never a seller's typed value: a stated box or weight from OCR is 4, typed 5."""
    f = D.read_rows([["박스 사이즈 130 x 32 x 30 cm / 포장 무게 9.2kg", "풀세트 총 무게 약 7.8kg"]])
    g = D.guess(f)
    assert brief(g["package_weight_g"]) == (9200, 4, "stated packed weight")
    assert brief(g["product_weight_g"]) == (7800, 4, "stated set weight")
    assert [brief(g[n]) for n in D.FIELDS[2:]] == [(v, 4, "stated box size") for v in (1300, 320, 300)]


def test_core_packed_weight_under_the_sellers_product_weight_is_flagged():
    """A stated packed weight is the seller's word: taken, also under the product's weight. When that weight is
    the seller's own too (4-5) the two contradict: `flags: ["below_contents"]`, both kept (the operator decides).
    With a carton baseline the same: a statement goes before the composition (product + carton)."""
    f = D.read_rows([["제품 중량 / 5kg"], ["포장 무게 3kg"]])
    for base in (None, BASE):
        out, taken = D.merge_fields(fields(), D.guess(f), baselines=base)
        assert taken == ["product_weight_g", "package_weight_g"]
        assert brief(out["product_weight_g"]) == (5000, 4, "stated set weight")
        assert brief(out["package_weight_g"]) == (3000, 4, "stated packed weight")
        assert out["package_weight_g"]["flags"] == ["below_contents"]
        assert out["package_weight_g"]["compared"] == {"value": 7000, "source": "category_default", "confidence": 1}
    f = D.read_rows([["제품 중량 / 5kg"], ["포장 무게 6kg"]])                        # in order: no flag
    assert "flags" not in D.merge_fields(fields(), D.guess(f))[0]["package_weight_g"]


def test_core_never_reads_rules_people_prices_cross_sell():
    f = D.read_rows([["©상품의 무게가20kg가 초과하거나.택배 부피가 큰 경우 화물택배로인계될 수 있습니다",
                      "분유, 꿀: 5kg 이하 통관 가능", "체형 남성 · 182cm · 84kg", "무게 3.5kg 가격 150,000원"],
                     ["함께 구매하면 좋은 상품", "사이즈 10 x 7 x 126cm", "무게 2.5kg"]])
    assert D.guess(f) == {}


def test_core_has_no_parts_without_a_profile():
    """Club tables mean nothing to the core: no item sums, no container."""
    f = D.read_rows([["클럽 중량(g) / 310 / 306 / 304", "캐디백 무게 / 4.1kg", "45.5인치"]])
    assert not f["item_weights"] and not f["container_weights"] and not f["item_lengths"]
    assert D.guess(f) == {}                     # "캐디백 무게" is no product weight label


# ---- golf_set profile -----------------------------------------------------------------------------------------

def test_club_weights_from_labelled_rows_only():
    """10337644911: the club row counts, the shaft row (a part) does not."""
    f = D.read_rows([["클럽 중량(g) / 310 / 306 / 304 / 약318 / 316 / 313 / #3-약344 / 338 / 335",
                      "샤프트중량(g) / 58 / 56 / 54 / 58 / 56 / 54 / 68 / 64 / 60",
                      "헤드중량(g) / 252 / 259 / 266"]], GOLF)
    assert [x["g"] for x in f["item_weights"]] == [310, 306, 304, 318, 316, 313, 344, 338, 335]


def test_club_weight_glued_and_with_flex():
    f = D.read_rows([["클럽중량(g) / 약304g / 약301g / 약298g", "총 중량(g) / 밸런스 / 약 300g / D3 (ALTA J CB BLUE.SR.46인치)"]],
                    GOLF)
    assert [x["g"] for x in f["item_weights"]] == [304, 301, 298, 300]
    assert [x["mm"] for x in f["item_lengths"]] == [1168]           # 46" in the same row


def test_bag_triple_sets_three_sides():
    """13446843026: the PRGR caddie bag, sides after their units."""
    f = D.read_rows([["캐디백 PRGR", "사이즈:캐디백-91cm(세로)*31cm(폭)*40cm(가로),"]], GOLF)
    assert [x["mm"] for x in f["container_long"]] == [910]
    assert [x["mm"] for x in f["container_sides"]] == [[400, 310]]


def test_bag_weight_and_mouth_in_a_bag_table():
    """12696567111: the stand bag's own table."""
    f = D.read_rows([["XR 24 스탠드백", "사이즈 / 남성용9인치|무게 약 4.1kg |높이 약89cm"]], GOLF)
    assert [x["g"] for x in f["container_weights"]] == [4100] and not f["product_weights"]
    assert [x["mm"] for x in f["container_sides"]] == [[229, 229]]
    assert [x["mm"] for x in f["container_long"]] == [890]


def test_cross_sell_block_runs_to_the_end_of_the_image():
    """13369469193: the shop's cross-sell cards (half bag 10x7x126 cm) below 함께 구매."""
    f = D.read_rows([["함께 구매하면 좋은 상품", "미즈노 하프백", "-길이: 약10X7X126(CM)", "무게 2.5kg"],
                     ["캐디백 무게 / 3.5kg"]], GOLF)
    assert not f["container_long"] and [x["g"] for x in f["container_weights"]] == [3500]


def test_bag_words():
    f = D.read_rows([["※ 본 풀세트는 골프백 미포함 제품입니다"], ["12종+캐디백 포함"]], GOLF)
    assert len(f["container_no"]) == 1 and len(f["container_yes"]) == 1
    assert D.container_in("남성 풀세트 + 캐디백", GOLF) is True and D.container_in("골프백 미포함", GOLF) is False
    assert D.container_in("10PCS", GOLF) is None and D.container_in("캐디백 포함", None) is None


def test_bag_in_other_no_words():
    assert D.container_in("캐디백 별도구매", GOLF) is False and D.container_in("캐디백 없음", GOLF) is False
    assert D.container_in("XR26 풀세트 백포함", GOLF) is True


def test_image_count_most_frequent():
    f = D.read_rows([["11PCS 풀세트", "구성 11PCS", "드라이버 3PCS"]], GOLF)
    assert D.image_count(f) == 11


def test_compose_clubs_and_bag():
    """7583123963 (13 PCS, 백세트포함): 13 clubs and the bag set's own weight (캐디백+보스턴백 4.95 kg). Three weights
    read of 13 clubs are not the set: the baseline club."""
    f = D.read_rows([["헤드체적(cc) / 460cc"],
                     ["클럽중량(g) / 300g / 310g / 320g", "BM 캐디백 세트", "소재:PVC 코팅면/총무게:(캐디백+보스턴백)약4.95kg"]],
                    GOLF)
    g = made(f, 13, True)["product_weight_g"]
    assert brief(g) == (13 * 340 + 4950, 2, "clubs + bag")
    assert g["parts"] == [
        {"part": "clubs", "value": 4420, "from": "13 clubs x baseline club weight", "count_from": "listing"},
        {"part": "bag", "value": 4950, "from": "stated", "quote": "소재:PVC 코팅면/총무게:(캐디백+보스턴백)약4.95kg",
         "said_by": "listing"}]
    assert g["baseline"] == {"approved_by": "owner", "approved_at": "2026-11-10"}
    g = made(f, 13, False)["product_weight_g"]                                     # no bag in this variant
    assert brief(g) == (4420, 2, "clubs, no bag") and g["parts"][1]["from"] == "not in the set"


def test_compose_needs_a_count_for_the_weight():
    f = D.read_rows([["클럽중량(g) / 300g / 310g"]], GOLF)
    assert sorted(made(f, None, False)) == ["package_height_mm", "package_length_mm", "package_width_mm"]


def test_no_bag_takes_the_sides_without_one():
    """An image's sentence is the only word on the bag: a weak part, said so."""
    f = D.read_rows([["캐디백", "사이즈:캐디백-91cm(세로)*31cm(폭)*40cm(가로),"], ["골프백 미포함"],
                     ["길이 / 45.5\""]], GOLF)
    g = made(f, 10, None)
    assert values(g) == {"product_weight_g": 3400, "package_length_mm": 1256, "package_width_mm": 200,
                         "package_height_mm": 160}
    assert g["package_width_mm"]["parts"] == [{"part": "box side", "value": 200, "from": "baseline",
                                               "said_by": "description_image"}]
    assert values(made(f, 10, True))["package_width_mm"] == 400                   # the listing says a bag


def test_set_weight_near_a_bag_is_the_sets_not_the_bags():
    """Review 2026-11-07: "캐디백 포함 풀세트 무게 약 7.5kg" was taken as the bag and added to the clubs (11.2 kg)."""
    f = D.read_rows([["클럽 중량(g) / 300 / 310 / 320", "캐디백 사이즈 9인치", "캐디백 포함 풀세트 무게 약 7.5kg"]], GOLF)
    assert [x["g"] for x in f["set_weights"]] == [7500] and not f["container_weights"]
    assert brief(D.guess(f, GOLF)["product_weight_g"]) == (7500, 4, "stated set weight")
    assert packed(f, 12, True)["product_weight_g"]["how"] == "stated set weight"   # stated beats the composition


def test_composition_line_does_not_hide_the_club_table():
    """6630856593: "우드(1/3/5 하이브리드):4개 / 골프백:1개" above the woods' rows (45" driver)."""
    f = D.read_rows([["_12개 클럽+1개 골프가방", "우드(1/3/5 하이브리드):4개 / 골프백:1개",
                      "WOOD / #1 / 60 / 10.5 / 197 / 50 / 62 / 45\" / D1", "클럽 중량(g) / 300 / 310 / 320"]], GOLF)
    assert [x["mm"] for x in f["item_lengths"]] == [1143] and len(f["item_weights"]) == 3


def test_stated_packed_weight_beats_the_composition_also_under_it():
    """The check of 2026-11-10: a typed "패키지 무게 : 6.0kg" (the form of 13389271367's "패키지 무게 : 10.8kg") on
    ten clubs and a bag nobody weighs was refused as below_contents: under 10 x 340 + 3800 g, two baselines. A
    statement of the field goes before the composition whatever its size; the composed product weight is no
    seller's word, so nothing is flagged. Under the seller's own set weight (6630856593's "중량: 약11.5kg", 4) the
    packed weight is still taken, flagged below_contents."""
    f = D.read_rows([], GOLF, ["패키지 무게 : 6.0kg"])
    out = packed(f, 10, True)
    assert brief(out["product_weight_g"]) == (7200, 2, "clubs + bag")
    assert brief(out["package_weight_g"]) == (6000, 5, "stated packed weight")
    assert "flags" not in out["package_weight_g"] and "refused" not in out["package_weight_g"]
    assert out["package_weight_g"]["compared"] == {"value": 7000, **WAS}
    f = D.read_rows([["클럽 중량(g) / 400 / 410 / 420"], ["포장 무게 3kg"]], GOLF)      # read from an image: 4
    out = packed(f, 12, False)
    assert [brief(out[n])[:2] for n in D.FIELDS[:2]] == [(4080, 2), (3000, 4)]
    heavy = {"value": {"min": 11500, "max": 11500}, "source": "source_stated", "confidence": 4}
    out = packed(D.read_rows([], GOLF, ["패키지 무게 : 10.8kg"]), 12, True, product_weight_g=heavy)
    assert brief(out["package_weight_g"]) == (10800, 5, "stated packed weight")
    assert out["package_weight_g"]["flags"] == ["below_contents"]


def test_bare_lengths_under_a_unit_label():
    """13780241403 "클럽길이(inch) / 45.5", 13553116678 "길이(cm/inch) / 112.395/44.25"."""
    f = D.read_rows([["클럽길이(inch) / 45.5", "길이(cm/inch) / 112.395/44.25", "샤프트 길이 / 46"]], GOLF)
    assert sorted({x["mm"] for x in f["item_lengths"]}) == [1124, 1156]


# ---- the merge ------------------------------------------------------------------------------------------------

def test_merge_statement_in_place_of_the_default_and_compared_travels():
    """A statement takes the default's place whatever its size (the default travels as `compared`); nothing but a
    statement or a composition does."""
    g = {"package_weight_g": D._ev(4500, 4, "stated packed weight", [{"quote": "q"}])}
    out, taken = D.merge_fields(fields(), g)
    assert taken == ["package_weight_g"] and out["package_weight_g"]["source"] == "description_image"
    assert out["package_weight_g"]["compared"] == {"value": 7000, "source": "category_default", "confidence": 1}
    assert D.merge_fields(fields(), {}) == (fields(), [])


def test_merge_seller_value_is_never_replaced():
    """The server path's value beats everything: a smaller reading, a larger one, the composition."""
    stated = {"value": {"min": 9000, "max": 9500}, "source": "source_stated", "confidence": 5}
    for grams in (9200, 12000):
        g = {"package_weight_g": D._ev(grams, 4, "stated packed weight", [{"quote": "q"}])}
        out, taken = D.merge_fields(fields(package_weight_g=stated), g)
        assert not taken and out["package_weight_g"]["source"] == "source_stated"
        assert out["package_weight_g"]["compared"]["value"] == grams
    out = packed(D.read_rows([ELITE], GOLF), 11, False, product_weight_g=stated)
    assert out["product_weight_g"]["source"] == "source_stated"
    assert out["product_weight_g"]["compared"] == {"value": 3891, "source": "composed", "confidence": 3,
                                                   "how": "clubs, no bag"}


def test_merge_respects_the_plausible_band():
    g = {"package_weight_g": D._ev(40000, 2, "x", [{"quote": "q"}])}
    out, taken = D.merge_fields(fields(), g, {"package_weight_g": {"min": 3000, "max": 20000}})
    assert not taken and out["package_weight_g"]["compared"]["rejected"] == "implausible_for_category"


def test_merge_contradiction_without_value_takes_the_guess():
    g = {"product_weight_g": D._ev(3000, 2, "x", [{"quote": "q"}])}
    out, taken = D.merge_fields(fields(product_weight_g={"contradiction": []}), g)
    assert taken == ["product_weight_g"]


def test_core_axis_letter_sizes_and_a_split_label():
    """Live 2026-11-07, other categories: a camping chair (11236665331) "W53 X D38 X H62.5 cm"; a kettle (9809159942)
    "사이즈 / W100 × D170 × H170 mm" and "무 / 0.6kg" (OCR split 무게 into its letters)."""
    f = D.read_rows([["W53 X D38 X H62.5 cm"]])
    assert f["product_sizes"][0]["mm"] == [625, 530, 380] and D.guess(f) == {}
    f = D.read_rows([["모 / 델명 / AL-606G", "사이즈 / W100 × D170 × H170 mm", "무 / 0.6kg"]])
    assert values(D.guess(f)) == {"product_weight_g": 600} and f["product_sizes"][0]["mm"] == [170, 170, 100]


# ---- profiles by category, absurd values, an unknown container ----------------------------------------------

def test_profile_by_naver_category_id():
    assert D.profile_for("50002788") is GOLF and D.profile_for(50002788) is GOLF
    assert D.profile_for("50000830") is None and D.profile_for(None) is None


def test_absurd_guesses_are_never_taken():
    """A misread "45.5kg" (4.55 kg) or a 12 m side: outside the core / profile band, or 3x today's value."""
    g = {"product_weight_g": D._ev(45500, 2, "x", [{"quote": "q"}]),
         "package_length_mm": D._ev(12000, 2, "x", [{"quote": "q"}]),
         "package_width_mm": D._ev(900, 2, "x", [{"quote": "q"}])}
    out, taken = D.merge_fields(fields(), g)                         # no profile: the core band, then the ratio
    assert not taken
    assert out["product_weight_g"]["compared"]["rejected"] == "far_above_today"           # 45.5 > 3 x 5.7 kg
    assert out["package_length_mm"]["compared"]["rejected"] == "implausible_for_category"  # over 3 m
    assert out["package_width_mm"]["compared"]["rejected"] == "far_above_today"
    out, taken = D.merge_fields(fields(), {"package_width_mm": D._ev(750, 2, "x", [{"quote": "q"}])}, None, GOLF)
    assert out["package_width_mm"]["compared"]["rejected"] == "implausible_for_category"   # golf box: <= 700 mm


def test_unknown_container_is_assumed_unknown_count_leaves_the_default():
    """Nothing says whether the set has the bag: the owner (2026-11-11) takes the heavy side, the baseline bag (here
    the stated one), flagged container_assumed, 2 at most (it was the flat default, 1, on 64 of 300 sets). How many
    clubs it has, nobody says: the weight stays the default. The length needs neither."""
    f = D.read_rows([["클럽중량(g) / 300g / 310g / 320g", "캐디백 무게 / 4kg"]], GOLF)
    out = made(f, 12, None)
    assert sorted(out) == ["package_height_mm", "package_length_mm", "package_width_mm", "product_weight_g"]
    assert brief(out["product_weight_g"]) == (12 * 340 + 4000, 2, "clubs + bag")
    assert out["product_weight_g"]["flags"] == out["package_width_mm"]["flags"] == ["container_assumed"]
    assert out["product_weight_g"]["parts"][1]["said_by"] == "baseline"
    out, taken = D.package_for(fields(), f, None, True, None, GOLF, BASE)             # a bag, no count anywhere
    assert taken == list(D.FIELDS[2:]) and out["product_weight_g"] == fields()["product_weight_g"]
    assert out["package_weight_g"] == fields()["package_weight_g"]


def test_low_confidence_rows_give_no_single_value():
    """Review 2026-11-07: a statement stands in for the default, so a misread ("4.5kg" read "45kg") would get in;
    a row read below 0.9 gives no box, weight or size, only its share of the items' weights. An item's length
    is read at any confidence since 2026-11-10 (test_club_length_is_read_at_any_confidence)."""
    rows = [("포장 무게 45kg", 0.80), ("제품 사이즈 / 140 x 35 x 30cm", 0.85), ("클럽 중량(g) / 300 / 310", 0.80),
            ("길이 / 48.5\"", 0.70)]
    f = D.read_rows([rows], GOLF)
    assert not f["packed_weights"] and not f["product_sizes"]
    assert [x["g"] for x in f["item_weights"]] == [300, 310] and [x["mm"] for x in f["item_lengths"]] == [1232]
    f = D.read_rows([[("포장 무게 4.5kg", 0.99)]])
    assert [x["g"] for x in f["packed_weights"]] == [4500]


# ---- the typed text, the container's order of trust, accessories, the cross-sell cut (2026-11-10, 120 sets) --

def test_typed_text_is_one_more_block_and_says_so():
    """13389271367: the box and its weight are typed, not in an image; a typed value is the seller's own (5) and
    its evidence says `from` the text. 13495098284 has the same line in an image: 4, no `from`."""
    typed = ["제품 사양", "스틸: 퍼터", "패키지 크기 : L 20 x W 16 x H 121 cm", "패키지 무게 : 10.8kg",
             "크기 | 패키지: L 20 x W 16 x H 121 cm, 10.8kg"]
    f = D.read_rows([], GOLF, typed)
    assert {x["from"] for x in f["packed_weights"] + f["packed_boxes"]} == {"description_text"}
    g = D.guess(f, GOLF)
    assert values(g) == {"package_weight_g": 10800, "package_length_mm": 1210, "package_width_mm": 200,
                         "package_height_mm": 160}
    assert g["package_weight_g"]["confidence"] == 5 and g["package_weight_g"]["from"] == "description_text"
    assert g["package_weight_g"]["quote"] == "패키지 무게 : 10.8kg" and g["package_length_mm"]["confidence"] == 5
    g = D.guess(D.read_rows([[("-패키지무게:10.8kg", 0.966)]], GOLF), GOLF)
    assert g["package_weight_g"]["confidence"] == 4 and "from" not in g["package_weight_g"]
    seller = {"value": {"min": 1250, "max": 1250}, "source": "source_stated", "confidence": 5}
    out, _ = D.merge_fields(fields(package_length_mm=seller), D.guess(f, GOLF))
    assert out["package_length_mm"]["compared"] == {"value": 1210, "source": "description_image", "confidence": 5,
                                                    "how": "stated box size", "from": "description_text"}
    # the loser keeps where it came from; against the default the typed box is taken (5818229550)
    out, _ = D.merge_fields(fields(), D.guess(f, GOLF))
    assert (out["package_length_mm"]["value"]["max"], out["package_length_mm"]["from"]) == (1210, "description_text")


def test_typed_tables_split_on_bars():
    """8958060680: typed cells are joined by " | "; a cell holds both flexes ("R: 294 / S: 297": the first is
    read). 13657325637: "클럽 길이(in)" names the unit its own way."""
    f = D.read_rows([], GOLF, ["구분 | 1W | 5W | U4 | 퍼터", "길이(인치) | 45.25 | 42.5 | 39.5 | 34",
                               "클럽 무게(g) | R: 294 / S: 297 | R: 317 / S: 320 | R: 351 / S: 353 | 528",
                               "#7 클럽 무게(g) | R: 375 / S: 410"])
    assert [x["mm"] for x in f["item_lengths"]] == [1149, 1080, 1003, 864]
    assert [x["g"] for x in f["item_weights"]] == [294, 317, 351, 528, 375]
    f = D.read_rows([], GOLF, ["클럽 길이(in) | 43.5 | 40 | 38.5 | 37.5 | 36.625 | 36.125 | 35.5625 | 35.0625 | 34.875 | 33",
                               "클럽 총 무게(g) | 290 | 315 | 330 | 341 | 354 | 361 | 367 | 374 | 378 | 524"])
    assert max(x["mm"] for x in f["item_lengths"]) == 1105 and len(f["item_weights"]) == 10
    clubs = made(f, 10, False)["product_weight_g"]["parts"][0]                  # one typed row, one weight per club
    assert (clubs["value"], clubs["from"], clubs["quote"][:13]) == (3634, "sum of 10 club weights", "클럽 총 무게(g) | ")


def test_typed_bag_lines():
    """8958060680: the bag's block is typed; "47인치 대응" is the club length the bag takes, not a club.
    9775704002: one bullet."""
    f = D.read_rows([], GOLF, ["캐디백", "사이즈 : 9형 / 47인치 대응", "무게 : 약 3.8kg", "소재 : 합성피혁"])
    assert [x["g"] for x in f["container_weights"]] == [3800] and not f["product_weights"] and not f["item_lengths"]
    f = D.read_rows([], GOLF, ["·캐디백 (9.5형, 2.6kg, 폴리에스테르)"])
    assert [x["g"] for x in f["container_weights"]] == [2600]


def test_bag_weight_slips():
    """12089326778, 13242259238: the unit in brackets. 5543663553: "1.5 kg lighter" is no weight, the table row
    is. 11659201020: the bag is named 9 rows above its table. 13513786835: "(본체)" of the wheel bag, 6 rows
    under its name, is the bag's, never the product's."""
    f = D.read_rows([["사이즈 / 사이즈-가로×세로:약39 x 86(cm)/중량-약4.1 (kg) [캐디백기준]",
                      "사이즈 / 캐디백기준-입구사이즈8.5inch/중량:약4.8(kg)"]], GOLF)
    assert [x["g"] for x in f["container_weights"]] == [4100, 4800]
    f = D.read_rows([["D1풀세트 전용으로제작된캐디백이며,", "또한 기존의 9인치 남성 캐디백에 비해",
                      "약1.5kg경량화되어 가법게사용할수 있는", "최신형 남성 경량캐디백입니다. / HQNMA", "INFORMATION",
                      "브랜드 / 혼마", "모델명 / D1캐디백", "사이즈 / 9인치,2.9kg"]], GOLF)
    assert [x["g"] for x in f["container_weights"]] == [2900]
    f = D.read_rows([["남성용 풀세트 전용 캐디백입니다.", "베리티헤드커버 및 클럽들과잘어울리며,", "다양한수납공간이 마련되어 있어",
                      "용품 보관이 편리하고6구 클럽 포켓으로", "클럽간마찰을최소화했습니다.", "INFORMATION",
                      "브랜드 / 마루망 마제스티", "모델명 / maruman", "마루망 베리티 VGR(남성용)", "사이즈 / 9.0형/3.8kg"]], GOLF)
    assert [x["g"] for x in f["container_weights"]] == [3800]
    f = D.read_rows([["경량화실현한여성용골프백", "$", "품번 / 5LXC260301 /5LXC260305", "소재 / POLYESTER(폴리에스테르)",
                      "색상 / WHITE (01) / WHTE+GRAY (05)", "사이즈 / 8.5inch", "중량 / 약2.8Kg (본체)"]], GOLF)
    assert [x["g"] for x in f["container_weights"]] == [2800] and not f["product_weights"]


def test_accessory_block_is_nobodys():
    """13513786835 / 13734679551: the add-on Boston bag's table ("보스턴" without 백, 8 rows above its size) was
    the package's width and height (300 / 240). 11834433418: the bag set's row names both bags, the Boston
    bag's and the shoe bag's own rows are theirs."""
    boston = ["RB LADY BB", "5LXB260301", "여성용 경량 보스턴", "WHITE (O1)", "DETAIL",
              "폴리에스테르 소재로 무게감은 감소하고 전면 자석 포켓으로", "사용자의편의성은증가", "품번 / 5LXB260301",
              "소재 / POLYESTER (폴리에스테르)", "색상 / WHITE (O1)", "사이즈 / L48×W24×H30CM", "원산지 / 중국"]
    f = D.read_rows([boston], GOLF)
    assert not f["product_sizes"] and not f["container_sides"] and D.guess(f, GOLF) == {}
    assert D.read_rows([boston])["product_sizes"][0]["mm"] == [480, 300, 240]      # no profile: the core reads it
    f = D.read_rows([["제품구성 / 캐디백, 보스턴백 / 제조국 / 대한민국",
                      "크기(사이즈) / 입구사이즈약20.32cm(8인치),3.8kg / A/S책임자와전화번호 / AK골프/02-6674-7500",
                      "보스턴백36 x 23 x 51cm,2.3kg", "슈즈백31 x 20 x 15cm,230g"]], GOLF)
    assert [x["g"] for x in f["container_weights"]] == [3800] and not f["product_sizes"]
    f = D.read_rows([["BM 캐디백 세트", "소재:PVC 코팅면/총무게:(캐디백+보스턴백) 약4.95kg"]], GOLF)   # 7583123963
    assert [x["g"] for x in f["container_weights"]] == [4950]


def test_cross_sell_cut_is_a_heading_not_a_sentence():
    """One tall image is the whole description: 12606747315 lost 292 of 311 rows to an invitation to add a putter
    (row 19), 8319243173 its club table to a gift disclaimer (row 5). 12089326778: the returns text no longer
    cuts, the shop's shoe-box rule below it is still no size. 12965275150: a real heading still cuts."""
    f = D.read_rows([["퍼터 추가구매상품", "원하시는퍼터를함께구매하시어본인만의풀세트를완성하세요!", "길이 / 45 / 44.5 / 44",
                      "총중량(g)/밸런스 / 262/C5 / 259/C3 / 256/C0"]], GOLF)
    assert [x["mm"] for x in f["item_lengths"]] == [1143, 1130, 1118] and len(f["item_weights"]) == 3
    f = D.read_rows([["*사은품은 재고 소진시 다른 상품으로 대체 될수 있습니다*",
                      ("길이(inch) / 44.5 / 41.5 / 38.5 / 38 / 36.75 / 36.25 / 35.75 / 35.25 / 34.75 / 34.25 / 34.25 / 33", 0.91),
                      ("전체중량(g) / 258 / 280 / 306 / 310 / 324 / 329 / 335 / 341 / 350 / 359 / 361 / 517", 0.86)]], GOLF)
    assert max(x["mm"] for x in f["item_lengths"]) == 1130 and len(f["item_weights"]) == 12
    f = D.read_rows([["-유료배송:고객의 변심으로 인한 반품 또는 다른 상품으로 교환하는 경우",
                      "-택배비:왕복택배비 6천원,골프회박스 규격(가로X세로X높이 395 x 250 x 155)", "클럽 중량(g) / 300 / 310"]], GOLF)
    assert not f["packed_boxes"] and not f["product_sizes"] and len(f["item_weights"]) == 2
    f = D.read_rows([["추가 구성 상품", "젝시오14 풀세트와 함께 구성하기 좋은 베스트 추천 상품입니다.", "XXIO 14 우드",
                      "XXIO 레이디스 스포티 캐디백 (바퀴)", "무게 / 3.5kg"]], GOLF)
    assert not f["container_weights"] and not f["product_weights"]


def test_bag_words_of_the_120():
    """13446875008: "백세트제외" was read as a bag set. 13389271367, 13325799991, 9266336330 (typed), 11164222651
    (a fact), 5479607864 (an image): other ways to say no. 8958060680: "클럽만 따로 판매" is not one."""
    assert D.container_in("PRGR 스위프 Sweep M15 여성 풀세트 12pcs 백세트제외 프로기아한국지점", GOLF) is False
    assert D.container_in("PRGR 스위프 Sweep M15 여성풀세트12pc 백세트포함 프로기아한국지점", GOLF) is True      # 13446843026
    assert D.container_in("10개세트 클럽만", GOLF) is False
    f = D.read_rows([["NEW 2019 / 여성|카본10pcs / 클럽만"], ["캐디백까지 포함된"]], GOLF,
                    ["골프 가방 불포함 상품 입니다.", "캐디백은 포함되어 있지 않습니다.", "<골프백 별매 추가선택가능>",
                     "클럽만 따로 판매하거나", "캐디백과 분리해 판매하는 경우", "헤드커버 / 캐디백 포함"])
    assert [x["quote"] for x in f["container_no"]] == ["NEW 2019 / 여성|카본10pcs / 클럽만", "골프 가방 불포함 상품 입니다.",
                                                       "캐디백은 포함되어 있지 않습니다.", "<골프백 별매 추가선택가능>"]
    assert [x["quote"] for x in f["container_yes"]] == ["캐디백까지 포함된", "헤드커버 / 캐디백 포함"]


def test_container_listed_spec_row_then_paid_addon():
    """The 상품정보 row 골프백포함여부 (81 of 120 sets), then a bag sold as a paid add-on: the set has none."""
    def row(value):
        return [{"label": "총클럽개수", "value": "11개"}, {"label": "골프백포함여부", "value": value}]
    assert D.container_listed(row("미포함"), [], GOLF) is False                    # 10337644911
    assert D.container_listed(row("캐디백, 보스턴백"), [], GOLF) is True            # 13446843026
    assert D.container_listed(row("스탠드백"), [], GOLF) is True                   # 12679637072
    bag = [{"group": "젝시오14 우드 추가 구매", "name": "3번L", "price": 550000},
           {"group": "젝시오 골프백 추가 구매", "name": "바퀴형 - 핑크", "price": 350000}]            # 12965275150
    assert D.container_listed([{"label": "총클럽개수", "value": "9개"}], bag, GOLF) is False
    assert D.container_listed(row("캐디백"), bag, GOLF) is True                    # the row is asked first
    extras = [{"group": "RB LADY 여성용 보스턴백", "name": "화이트", "price": 46000},                # 13513786835
              {"group": "4. 골프백", "name": "4-2.럭셔리 신발가방 C24307 블랙 2.0", "price": 9900},    # 7583123963
              {"group": "4. 골프백", "name": "4-3.에나멜 골프 파우치 D34305 블랙", "price": 12900},
              {"group": "6.쇼핑백", "name": "대형", "price": 1000}]
    assert D.container_listed([], extras, GOLF) is None
    assert D.container_listed([], [{**bag[1], "price": 0}], GOLF) is None and D.container_listed(row("미포함"), [], None) is None


def test_unsaid_container_typed_sentences_then_the_images():
    """Nothing structured says it: the typed text's sentence (13389271367 "골프 가방 불포함 상품 입니다.") is asked
    before an image's (5684497984 "골프백포함"); the part says who said it. An image's sentence is a weak part."""
    rows = [["골프백포함", "클럽중량(g) / 300g / 310g / 320g", "캐디백 무게 / 4kg"]]
    g = made(D.read_rows(rows, GOLF, ["골프 가방 불포함 상품 입니다."]), 10, None)["product_weight_g"]
    assert g["value"]["max"] == 3400 and g["parts"][1]["said_by"] == "description_text"
    g = made(D.read_rows(rows, GOLF), 10, None)["product_weight_g"]
    assert brief(g) == (7400, 2, "clubs + bag") and g["parts"][1]["said_by"] == "description_image"


def test_inch_triple_and_the_same_line_read_twice():
    """10639350746 (typed): the box in inches. The server reads the same line as the seller's (215.9 mm): that
    value stays, the description's reading (216) travels as compared."""
    f = D.read_rows([], GOLF, ["Item Package Dimensions L x W x H | ‎48.2 x 12.7 x 8.5 inches"])
    g = D.guess(f, GOLF)
    assert [values(g)[n] for n in D.FIELDS[2:]] == [1224, 323, 216]
    stated = {"value": {"min": 215.9, "max": 215.9}, "source": "source_stated", "confidence": 5, "from": "description_table"}
    out, taken = D.merge_fields(fields(package_height_mm=stated), g)
    assert not taken and out["package_height_mm"]["source"] == "source_stated"


# ---- the clubs: the longest club is the driver, the count, the sum of a table (2026-11-10, 120 sets) ---------

def lengths(f):
    return [x["mm"] for x in f["item_lengths"]]


def test_club_length_is_read_at_any_confidence():
    """A row's confidence is its weakest cell, and the driver's short row is the one that fell under 0.9: an
    iron's or a putter's clean row stood as the longest club on 25 of 120 sets. 6732798115: the woods' row at
    0.87, the irons' at 0.96 (952 mm stood); 12863003091: the driver at 0.77, a gift putter at 0.93 (864 mm)."""
    f = D.read_rows([[("클럽길이(인치) / 45.25 / 42.5 / 39.5 / 34", 0.87),
                      ("클럼길이(인치):S / 37.5 / 37 / 36.5 / 36 / 35.75 / 35.5 / 35.25", 0.96)]], GOLF)
    assert D.longest_item(f, GOLF)["mm"] == 1149
    f = D.read_rows([[("OMG GP#3 34인치 퍼터 / (증정)", 0.93), ("라이각() / 58.5°", 0.93), ("길이c / 45.5\"", 0.77)]], GOLF)
    assert lengths(f) == [864, 1156]
    assert made(f, 11, False)["package_length_mm"]["parts"][0] == {"part": "longest club", "value": 1156,
                                                                 "from": "stated", "quote": "길이c / 45.5\""}


def test_longest_club_only_in_the_drivers_band():
    """The largest length stated is the longest club only in the driver's band (42.5-48.5 in): 11775161460 reads
    its driver row without the point ("445": not read) and its woods at 42 in: the baseline driver stands in,
    never the 1067 mm wood, the 972 mm iron or the 838 mm putter."""
    f = D.read_rows([[("길이(인처) / 445", 0.65), ("길이(인치) / 42 / 415", 0.81),
                      ("길이(inch) / 38.25 / 37.63 / 37 / 36.5 / 36 / 35.5 / 35.25", 0.95),
                      ("클럽길이(인치) / 33", 0.96)]], GOLF)
    assert max(lengths(f)) == 1067 and D.longest_item(f, GOLF) is None
    g = made(f, 10, False)["package_length_mm"]
    assert brief(g) == (1240, 2, "longest club + margin") and [x["from"] for x in g["parts"]] == ["baseline"] * 2
    assert GOLF.longest_mm == (1080, 1232)


def test_club_length_forms_of_the_120():
    """A label in a later cell and the next label ending its values (13302492097, 7583123963); cm and inches by
    their bands, no mark needed (13553116678, 12736318849); two cells glued (5543663553: 1160 stood for 1168);
    a cm value on its own row under the flex rows (12965275150: 1137 stood for 1149); the typed text (7166885441);
    OCR's 길이 (13462928946)."""
    f = D.read_rows([["길이(inch) / 45 / 토크(°) / 7.8 / 7.5", "헤드소재 / 6A-4TI / 길이 / 44.5인치"]], GOLF)
    assert lengths(f) == [1143, 1130]
    f = D.read_rows([["길이(cm/inch) / 112.395/44.25",
                      ("클럽길이(CM/INCH) / 115.57 / 109.22 / 1046 / 97.4725 / 95.885 / 94,2975 / 92.71", 0.59)]], GOLF)
    assert lengths(f) == [1124, 1156, 1092, 975, 959, 943, 927]
    f = D.read_rows([["길이 / 116.84107.32 / 97.79 / 96.52 / 95.25 / 93.98 / 92.71 / 91.44 / 90.17 / 86.36"]], GOLF)
    assert lengths(f)[:3] == [1168, 1073, 978]
    f = D.read_rows([["R / 45.25", "(114.935cm)", "클럽길이(inch) / A / 44.75", "60도법 / (113.665cm)", "L / 44.25"]], GOLF)
    assert lengths(f) == [1149, 1137, 1137]
    f = D.read_rows([[("길치(인치) / 44 / 41 / 38.5", 0.79)]], GOLF, ["드라이버의 길이는 44.5인치로"])
    assert lengths(f) == [1118, 1041, 978, 1130]


def test_club_table_under_a_header():
    """One club per row under a header naming the columns. 7674852369: the rows lost a cell the header has (벨런스):
    the length is the header's cell from the left or from the right, when only one of them is a length (PW: loft
    46 from the right is in the driver's band, 35.25 from the left is the length: neither is taken). The weight
    is counted from the end. 6763410768 (typed): four cells under four heads."""
    f = D.read_rows([[("구분 / 로스트각() / 길이(inch) / 라이각(\") / 벨런스 / 총중량(g)", 0.83),
                      ("드라이버 / 10.5 / 44.5 / 60 / 339", 0.91), "#3 / 15 / 43.5 / 58 / 349",
                      ("페이웨이우드 / Do", 0.67), "#7 / 34 / 36.75 / 62.5 / D1 / 440",
                      ("PW / 46 / 35.25 / 65 / D2 / 462", 0.82), "퍼터 / 4 / 35 / 71 / 538"]], GOLF)
    assert lengths(f) == [1130, 1105, 933, 895, 889]
    assert [x["g"] for x in f["item_weights"]] == [339, 349, 440, 462, 538]
    f = D.read_rows([], GOLF, ["번호 | 로프트각 | 샤프트 | 길이(Inch)", "1W | 10.5 | 카본S/R | 44.5"])
    assert lengths(f) == [1130] and f["item_lengths"][0]["from"] == D.TYPED


def test_shaft_makers_table_is_not_the_clubs():
    """12863003091: "R / 46 / 58.5 / ..." under a header with TIP / Butt 외경 is the uncut shaft (46 in); the club
    is 45.5 in."""
    f = D.read_rows([[("길이c / 45.5\"", 0.77),
                      ("모델 / 플렉스 / 길이(inch) / 충량(9) / 토크 / TIP외경 / Butt외경 / 익포인트", 0.67),
                      ("R / 46 / 58.5 / 3.7 / 8.50 / 15.45 / MID", 0.89),
                      ("24년형 VENTUS BLUE 5 / s / 46 / 58.5 / 3.5 / 8.50 / 15.45 / MID", 0.72)]], GOLF)
    assert lengths(f) == [1156] and not f["item_weights"]


SHOGUN = ["클럽넘 / 로프트 / 라이각 / 전체길이 / 스윙웨이트 / 플렉스 / 헤드중량 / 총중량",          # 5684497984, rows 63-79
          "1W / 10.5 / 58 / 45.25 inch / D0 / R / 197g / 320g", "1W / 10.5 / 58 / 45.25 inch / D1 / SR / 197g / 320g",
          "1W / 10.5 / 58 / 45.25 inch / D1 / s / 197g / 320g", "3W / 15 / 58.5 / 43 inch / D0 / R / 210g / 326g",
          "3W / 15 / 58.5 / 43 inch / D1 / SR / 210g / 326g", "4HYBRID / 21 / 61 / 40 inch / DO / R / 235g / 358g",
          "4HYBRID / 21 / 61 / 40 inch / D1 / SR / 235g / 358g", "IRON5 / 25 / 61 / 38 inch / D1 / STEELR / 256g / 416g",
          "IRON6 / 29 / 61.5 / 37.5inch / D1 / STEELR / 263g / 423g", "IRON7 / 33 / 62 / 37 inch / D1 / STEELR / 270g / 430g",
          "IRON8 / 37 / 63 / 36.5 inch / D1 / STEELR / 277g / 437g", "IRON9 / 41 / 63.5 / 36 inch / D1 / STEELR / 284g / 444g",
          "PW / 45 / 64 / 35.5 inch / D1 / STEELR / 292g / 452g", "AW / 52.5 / 64 / 35.25 inch / D3 / STEELR / 300g / 460g",
          "sW / 56 / 64 / 35.25 inch / D3 / STEELR / 300g / 460g", "PT / 3.5 / 72 / 34 inch / 325g / 495g"]


def test_club_weights_under_a_header_sum_when_one_per_club():
    """5684497984 (12피스): the total is the header's last column, never the head's weight beside it (197g); the
    SR and S rows of a club are the same club. Twelve weights for twelve clubs: their sum, 5021 g. Read with
    another count the table is not one weight per club: the count x the median."""
    f = D.read_rows([SHOGUN], GOLF)
    assert [x["g"] for x in f["item_weights"]] == [320, 326, 358, 416, 423, 430, 437, 444, 452, 460, 460, 495]
    assert D.longest_item(f, GOLF)["mm"] == 1149
    g = made(f, 12, False)["product_weight_g"]
    assert brief(g) == (5021, 3, "clubs, no bag") and "baseline" not in g
    assert g["parts"][0] == {"part": "clubs", "value": 5021, "from": "sum of 12 club weights", "quote": SHOGUN[1],
                             "count_from": "listing"}
    g = made(f, 11, False)["product_weight_g"]
    assert (g["value"]["max"], g["confidence"], g["parts"][0]["from"]) == \
        (round(11 * 433.5), 2, "11 clubs x median club weight")


def test_club_weights_sum_of_one_table_the_lightest_of_several():
    """11659201020 (클럽10개, R세트): the R and the S table, one row each: the lighter (3892 g; 10 x the median of
    the 20 values gave 3975). 13719960843: one table over five rows under one label. 13495098284: OCR's 클럼."""
    f = D.read_rows([["총중량(g) / 308 / 326 / 360 / 376 / 382 / 388 / 394 / 401 / 412 / 545",
                      "총중량(g) / 314 / 332 / 365 / 423 / 429 / 435 / 440 / 447 / 458 / 545"]], GOLF)
    out = packed(f, 10, False)
    assert out["product_weight_g"]["parts"][0]["from"] == "sum of 10 club weights"
    assert [brief(out[n]) for n in D.FIELDS[:2]] == [(3892, 3, "clubs, no bag"), (5892, 3, "product weight + carton")]
    f = D.read_rows([["클럽무게(g) / 290", "로프트 / 12.5", "클럽무게(g) / 315", "클럽무게(g) / 330 / 341",
                      "클럽무게(g) / 354 / 361 / 367 / 374 / 378", "클럽무게(g) / 524"]], GOLF)
    assert values(made(f, 10, False))["product_weight_g"] == 3634
    f = D.read_rows([[("클럼무게(g) / 307 / 313 / 352 / 352 / 358 / 364 / 370 / 375 / 386 / 502", 0.78)]], GOLF)
    assert values(made(f, 10, False))["product_weight_g"] == 3679


def test_club_weights_not_a_sum():
    """As many values as clubs is not always one per club. 13229172406 (클럽11개, a combination set): a driver by
    three shafts, a hybrid by three, two irons and a wood by three, each maker's table under its own label.
    12965394174 (8 clubs: the driver + 7 irons): one row of eight irons, no driver in it (the heaviest is not 1.25x
    the lightest)."""
    f = D.read_rows([["클럽 중량(g) / 306 / 302 / 300", "클럽중량(g) / 345 / 339 / 335", "중량(g) / 400 / 414",
                      "클럽 중량(g) / 316 / 313 / 310"]], GOLF)
    assert made(f, 11, False)["product_weight_g"]["parts"][0]["from"] == "11 clubs x median club weight"
    f = D.read_rows([["클럽중량(g) / L / 267"], ["클럽중량(g) / L / 317 / 322 / 327 / 333 / 338 / 344 / 347 / 347"]], GOLF)
    assert made(f, 8, False)["product_weight_g"]["parts"][0]["from"] == "8 clubs x median club weight"


def test_club_weight_labels_of_the_120():
    """6392093003: 스윙웨이트 beside the total is the balance, not a part (the row was dropped). 7583123963: a
    label in a later cell; a wood's head (198-233 g) is under the lightest club (252 g). 6655509590: OCR's 총.
    Parts as OCR spells them stay out (사프트중량, 허드중량)."""
    f = D.read_rows([[("총중량(g)/스윙웨이트 / 약316g/D1/#5·ALTA J CB SLATE·SR / 약319g/D2 / AITA J CB SLATE·S / 약 312g /DO", 0.85),
                      "헤드체적(cc) / 460cc / 총중량(g) / 296g", "중량(g) / 198 / 202 / 207 / 233",
                      "사프트중량(g) / 255 / 260", "허드중량 / 256g / 263g", "스윙웨이트 / D1 / D2"]], GOLF)
    assert [x["g"] for x in f["item_weights"]] == [316, 319, 312, 296]
    f = D.read_rows([["로프트 / 라이 / 길이 / 충중량(g)", "3 / 72 / 0 / 33 / 490"]], GOLF)
    assert [x["g"] for x in f["item_weights"]] == [490]


def test_a_heads_row_makes_its_label_a_parts():
    """7583123963: its summary tables give the heads' weights under a plain "중량(g)". The woods' row is under the
    lightest club (198-233 g), the irons' is not (257-297 g), and 22 such values made the median club of a
    13-club set 296 g. A row of the label with only weights under a club's makes the label a part's in that image,
    on its other rows too, whichever comes first; another label and another image stay."""
    f = D.read_rows([["총중량(g) / 319g±3 / 326g±3 / 헤드소재 / 17-4", "중량(g) / 198 / 202 / 207 / 233",
                      "중량(g) / 257 / 263 / 270 / 278 / 285 / 291 / 297 / 297"],
                     ["중량(g) / 263 / 270", "중량(g) / 192 / 207 / 233 / 234"],
                     ["중량(g) / 355 / 363 / 369 / 376 / 388 / 544.2"]], GOLF)
    assert [x["g"] for x in f["item_weights"]] == [319, 326, 355, 363, 369, 376, 388, 544.2]


def test_club_count_words():
    """The images: a head's make is not the set's count (12945108653 was a set of 4 clubs, 6540695739 read 4 too).
    The title's "N개" as the 120 write it; a part's count ("웨지2개", 7506388758) is under the band."""
    f = D.read_rows([["저중심 4피스 티타늄 페이스 설계", "SOLE:순TI(G4) 4PCS단조", "에필 풀세트 기본구성(총 10PCS,헤드커버 포함)"]], GOLF)
    assert [x["count"] for x in f["item_counts"]] == [10]

    def title(text):
        return [int(g) for m in GOLF.count_title.finditer(text) for g in m.groups() if g and _in_band(int(g))]

    def _in_band(n):
        return GOLF.count[0] <= n <= GOLF.count[1]
    assert title("야마하 cs HM+ 씨즈 10개 풀세트 여성용골프채 풀세트") == [10]                       # 10481094198
    assert title("캘러웨이 워버드 골프 클럽 10개 남성용 골프채 풀세트 2019년 모델 캐디백포함") == [10]      # 6763410768
    assert title("핑 G440 MAX 남성 풀세트 스틸 [11개]") == [11]                                      # 13753313321
    assert title("무쯔미 혼마 스페셜 3스타 여성용 고반발 골프채풀세트 (13개)") == [13]                  # 7125625445
    assert title("캘러웨이 레바 REVA 여성 풀세트 2025년 골프채 9개") == [9]                            # 13325799991
    assert title("삼양인터내셔날 핑 PING G430 남성골프채풀세트 11개 조합풀세트 택1 드라이버 10.5 유틸4번R 6아이언 "
                 "웨지2개퍼터") == [11]
    assert title("던롭코리아 젝시오13 여성 풀세트 (드라이버+유틸+7아이언세트)") == []                   # 12945108653


# ---- the owner, 2026-11-10: a statement, else the composition from the set's parts, the flat default last; levels 1-5

REVA = ["클럽번호 / 로프트(o) / 라이(o) / 길이(cm/inch) / 스윙웨이트 / 클럽무게(g)",                   # 13413924099
        "드라이버 / 12.5 / 62.5 / 110.49/43.5 / C1 / 약290", "우드 / 18.0 / 58.5 / 101.6/40.0 / C4 / 약315",
        "하이브리드(#5) / 23.0 / 61.0 / 97.79/38.5 / C5 / 약330", "하이브리드(#6) / 26.0 / 61.5 / 95.25/37.5 / C5 / 약341",
        "아이언(#7) / 33.0 / 62.5 / 93.028/36.625 / C7 / 약354", "아이언(#8) / 38.0 / 63.0 / 91.758/36.125 / C7 / 약361",
        "아이언(#9) / 43.0 / 63.5 / 90.327/35.562 / C7 / 약367", "PW / 48.0 / 64.0 / 89.057/35.062 / C7 / 약374",
        "SW / 56.0 / 64.0 / 88.583/34.875 / C8 / 약378", "퍼터(#7) / 3.0 / 70.0 / 83.82/33 / 약524"]
EDGE = [("-패키지크기:L20×W16×H121cm", 0.936), ("-패키지무게:10.8kg", 0.966),              # 13495098284, image 2
        ("클럽길이(cm) / 111.12 / 106.99 / 96.83 / 92.39 / 91.44 / 89.85 / 89.21 / 88.74 / 87.63 / 83.82", 0.975),
        ("클럼무게(g) / 307 / 313 / 352 / 352 / 358 / 364 / 370 / 375 / 386 / 502", 0.78)]
ELITE = ["클럽길이( inch)카본 / 44.5 / 41.75 / 39 / 37 / 36.5 / 36 / 35.5 / 35 / 34.75 / 34.5 / 33",         # 9199086110:
         "클럽 중량(g) / 273 / 292 / 317 / 337 / 343 / 348 / 353 / 361 / 366 / 372 / 529"]                # 11pcs, 미포함
WAS = {"source": "category_default", "confidence": 1}
BY = {"approved_by": "owner", "approved_at": "2026-11-10"}


def levels(out):
    return [out[n]["confidence"] for n in D.FIELDS]


def test_composition_only_with_the_operators_baselines():
    """9199086110 (11 clubs, 골프백포함여부 미포함): the clubs' sum 3891 g and the 44.5 in driver. A row without the
    `baselines` block composes nothing: the flat defaults stay. With it every field is built from the set's
    parts, says how, and carries the default it replaced."""
    f = D.read_rows([ELITE], GOLF)
    assert D.package_for(fields(), f, 11, False, None, GOLF) == (fields(), [])
    out, taken = D.package_for(fields(), f, 11, False, None, GOLF, BASE)
    assert taken == list(D.FIELDS) and all(out[n]["source"] == "composed" for n in D.FIELDS)
    assert [brief(out[n]) for n in D.FIELDS] == [
        (3891, 3, "clubs, no bag"), (5891, 3, "product weight + carton"), (1230, 3, "longest club + margin"),
        (200, 2, "box side, no bag"), (160, 2, "box side, no bag")]
    assert [out[n]["compared"] for n in D.FIELDS] == [{"value": v, **WAS} for v in (5700, 7000, 1250, 280, 230)]
    assert out["product_weight_g"]["parts"] == [
        {"part": "clubs", "value": 3891, "from": "sum of 11 club weights", "quote": ELITE[1], "count_from": "listing"},
        {"part": "bag", "value": 0, "from": "not in the set", "said_by": "listing"}]
    assert out["package_weight_g"]["parts"] == [{"part": "product", "value": 3891, "from": "product_weight_g"},
                                                {"part": "carton", "value": 2000, "from": "baseline"}]
    assert out["package_length_mm"]["parts"] == [
        {"part": "longest club", "value": 1130, "from": "stated", "quote": ELITE[0]},
        {"part": "margin", "value": 100, "from": "baseline"}]
    assert "baseline" not in out["product_weight_g"]                   # the seller's figures only
    assert [out[n]["baseline"] for n in D.FIELDS[1:]] == [BY] * 4


def test_composed_weight_is_3_only_from_the_sellers_own_figures():
    """13413924099 (10 clubs, "+골프백"): one weight per club, 3634 g. 3: the exact sum, the bag absent or its
    weight stated, the count and the bag's state from the listing or the typed text. 2: a baseline in it (the
    bag's weight nobody states) or a weak part (the count or the bag's state read in an image)."""
    f = D.read_rows([REVA], GOLF)
    assert D.longest_item(f, GOLF)["mm"] == 1105
    assert brief(made(f, 10, False)["product_weight_g"]) == (3634, 3, "clubs, no bag")
    g = made(f, 10, True)["product_weight_g"]
    assert brief(g) == (3634 + 3800, 2, "clubs + bag") and g["baseline"] == BY
    assert g["parts"][1] == {"part": "bag", "value": 3800, "from": "baseline", "said_by": "listing"}
    assert brief(made(D.read_rows([REVA, ["캐디백 무게 / 4kg"]], GOLF), 10, True)["product_weight_g"]) == \
        (7634, 3, "clubs + bag")
    g = made(D.read_rows([REVA, ["10PCS 여성용"]], GOLF), None, False)["product_weight_g"]     # 13495098284's row
    assert brief(g)[:2] == (3634, 2) and g["parts"][0]["count_from"] == "description_image"
    g = made(D.read_rows([REVA, ["※ 본 풀세트는 골프백 미포함 제품입니다"]], GOLF), 10, None)["product_weight_g"]
    assert brief(g)[:2] == (3634, 2) and g["parts"][1]["said_by"] == "description_image"
    g = made(D.read_rows([REVA], GOLF, ["골프 가방 불포함 상품 입니다."]), 10, None)["product_weight_g"]   # typed: 13389271367
    assert brief(g)[:2] == (3634, 3) and g["parts"][1]["said_by"] == "description_text"


def test_every_level():
    """5: typed with its kind (5818229550: the box and its weight). 4: the same lines read from an image
    (13495098284). 3: the seller's own figures + the carton / margin. 2: a baseline or a weak part. 1: the flat
    default, the composition unknown."""
    clubs = [EDGE[2:]]
    typed = D.read_rows(clubs, GOLF, ["패키지 크기 : L 20 x W 16 x H 121 cm", "패키지 무게 : 10.8kg"])
    assert levels(packed(typed, 10, False)) == [3, 5, 5, 5, 5]
    out = packed(D.read_rows([EDGE], GOLF), 10, False)
    assert levels(out) == [3, 4, 4, 4, 4] and values(out) == {
        "product_weight_g": 3679, "package_weight_g": 10800, "package_length_mm": 1210, "package_width_mm": 200,
        "package_height_mm": 160}
    out = packed(D.read_rows(clubs, GOLF), 10, False)
    assert levels(out) == [3, 3, 3, 2, 2] and values(out)["package_weight_g"] == 5679
    out = packed(D.read_rows(clubs, GOLF), 10, True)                   # a bag nobody weighs: its baseline
    assert levels(out) == [2, 2, 3, 2, 2] and values(out) == {
        "product_weight_g": 7479, "package_weight_g": 9479, "package_length_mm": 1211, "package_width_mm": 400,
        "package_height_mm": 320}
    assert levels(packed(D.read_rows(clubs, GOLF), 10, None)) == [2, 2, 3, 2, 2]      # the bag assumed (2026-11-11)
    out = packed(D.read_rows([["여성용 풀세트"]], GOLF), None, None)       # nothing read: the baseline driver
    assert levels(out) == [1, 1, 2, 1, 1] and out["package_length_mm"]["value"]["max"] == 1240


def test_a_statement_beats_the_default_whatever_its_size():
    """13495098284: the box "L20×W16×H121cm" read from an image lost to the default 1250 x 280 x 230 only because
    it is smaller. A statement of the field itself takes the place of a category default, and of the composition;
    a seller's value from the server path is never replaced."""
    f = D.read_rows([EDGE], GOLF)
    g = D.guess(f, GOLF)
    assert brief(g["package_weight_g"]) == (10800, 4, "stated packed weight") and "product_weight_g" not in g
    out, taken = D.merge_fields(fields(), g, None, GOLF)
    assert taken == ["package_weight_g", "package_length_mm", "package_width_mm", "package_height_mm"]
    assert [out[n]["value"]["max"] for n in D.FIELDS[2:]] == [1210, 200, 160]
    assert [out[n]["compared"] for n in D.FIELDS[2:]] == [{"value": v, **WAS} for v in (1250, 280, 230)]
    assert out["product_weight_g"] == fields()["product_weight_g"]     # no baselines: nothing is composed
    out = packed(f, 10, True)                                          # with them: what is stated stays stated
    assert [out[n]["how"] for n in D.FIELDS] == ["clubs + bag", "stated packed weight"] + ["stated box size"] * 3
    seller = {"value": {"min": 1250, "max": 1250}, "source": "source_stated", "confidence": 5}
    out, taken = D.merge_fields(fields(package_length_mm=seller), g, None, GOLF)
    assert taken == ["package_weight_g"] and out["package_length_mm"]["source"] == "source_stated"
    assert out["package_length_mm"]["compared"]["how"] == "stated box size"
    # the guards stay: a box under the band of a set's (the returns rule's shoe box, "골프화박스 규격(가로X세로X높이
    # 395X250X155)", 12089326778, were its row read) is refused, not taken because it is stated
    shoes = {"package_length_mm": D._ev(395, 4, "stated box size", [{"quote": "q"}])}
    out, taken = D.merge_fields(fields(), shoes, None, GOLF)
    assert not taken and out["package_length_mm"]["compared"]["rejected"] == "implausible_for_category"
    heavy = {"package_weight_g": D._ev(22000, 4, "stated packed weight", [{"quote": "q"}])}
    out, taken = D.merge_fields(fields(), heavy)
    assert not taken and out["package_weight_g"]["compared"]["rejected"] == "far_above_today"


def test_a_box_is_taken_whole_or_not_at_all():
    """The check of 2026-11-10: a gift's "증정 골프공 패키지 사이즈 30 x 20 x 10cm" on a set. Its 300 mm is refused as
    the length of a set's box, and 200 x 100 stayed as the width and height of a 1250 mm package. The three
    sides are one statement: all refused; the composition stands in and says what it refused."""
    f = D.read_rows([["증정 골프공 패키지 사이즈 30 x 20 x 10cm"] + ELITE], GOLF)
    assert f["packed_boxes"][0]["mm"] == [300, 200, 100]
    out, taken = D.merge_fields(fields(), D.guess(f, GOLF), None, GOLF)
    assert not taken and [out[n]["compared"]["rejected"] for n in D.FIELDS[2:]] == \
        ["implausible_for_category", "box_not_whole", "box_not_whole"]
    assert [out[n]["source"] for n in D.FIELDS[2:]] == ["category_default"] * 3
    out = packed(f, 11, True)
    assert [brief(out[n]) for n in D.FIELDS[2:]] == [
        (1230, 3, "longest club + margin"), (400, 2, "box side, with bag"), (320, 2, "box side, with bag")]
    assert out["package_height_mm"]["refused"] == {"value": 100, "source": "description_image", "confidence": 4,
                                                   "how": "stated box size", "rejected": "box_not_whole"}
    assert out["package_height_mm"]["compared"] == {"value": 230, **WAS}
    seller = {"value": {"min": 1250, "max": 1250}, "source": "source_stated", "confidence": 5}   # the server's box
    out, taken = D.merge_fields(fields(package_length_mm=seller), D.guess(D.read_rows([EDGE], GOLF), GOLF), None, GOLF)
    assert out["package_width_mm"]["compared"]["rejected"] == "box_not_whole"


def test_a_stated_weight_is_the_products_own_in_the_core_only():
    """No set of the 120 states its weight in the description, so the core's lines: "제품 무게 / 2.3kg" (a camping
    chair) and "무 / 0.6kg" (a kettle, 9809159942) are the product's weight, taken under a larger default; the
    package's stays the default (no carton baseline). In a set of parts a plain 무게 row may be one part's: not
    read as the set's."""
    for row, grams, how in (("제품 무게 / 2.3kg", 2300, "stated set weight"), ("무 / 0.6kg", 600, "stated weight")):
        out, taken = D.merge_fields(fields(), D.guess(D.read_rows([[row]])))
        assert taken == ["product_weight_g"] and brief(out["product_weight_g"]) == (grams, 4, how)
        assert out["package_weight_g"] == fields()["package_weight_g"]
    f = D.read_rows([["무게 / 3.5kg"]], GOLF)
    assert [x["g"] for x in f["product_weights"]] == [3500] and D.guess(f, GOLF) == {}


def test_median_only_when_the_weights_cover_half_the_clubs():
    """The check of 2026-11-10: the count x the median stood as the set's weight. 8029218821 (10개조합): 18 weights of
    a driver by nine shafts, two woods and a utility, 292-340 g, no iron and no putter: 10 x 309 = 3090 g for a
    set of about 3.8 kg. 13728931694 (9개): four weights, the driver's and the wood's, 2362 g for about 2.9 kg.
    Neither covers half the clubs (as many clubs as half the count, the heaviest 1.25x the lightest): the
    baseline club. test_club_weights_not_a_sum has the tables that do."""
    f = D.read_rows([["클럽 중량(g) / 298g / 300g / 302g / 302g / 311g / 305g / 313g / 304g / 311g",
                      "#3 클럼 중량(g) / 308g / 310g / 311g / 295g / 292g",
                      "#3 클럽 중량(g) / 333g / 340g / #4-324g / #4-322g"]], GOLF)
    assert len(f["item_weights"]) == 18
    g = made(f, 10, False)["product_weight_g"]
    assert brief(g) == (3400, 2, "clubs, no bag") and g["baseline"] == BY
    assert g["parts"][0] == {"part": "clubs", "value": 3400, "from": "10 clubs x baseline club weight",
                             "count_from": "listing"}
    f = D.read_rows([["클럽중량(g) / 약257 / 약260", "클럽 중량(g) / 약265 / 약270"]], GOLF)
    assert made(f, 9, False)["product_weight_g"]["parts"][0]["from"] == "9 clubs x baseline club weight"


def test_package_weight_is_the_fields_product_weight_and_the_carton():
    """6630856593: the seller's "중량: 약11.5kg" (4: with the box or not is not said) stood beside a default package
    of 7000 g, below its contents. The package is the product's weight as the field holds it + the carton; 3:
    the seller's own figure."""
    heavy = {"value": {"min": 11500, "max": 11500}, "source": "source_stated", "confidence": 4}
    out = packed(D.read_rows([ELITE], GOLF), 11, True, product_weight_g=heavy)
    assert out["product_weight_g"]["source"] == "source_stated"
    assert out["product_weight_g"]["compared"]["value"] == 3891 + 3800           # the composition, for the reader
    assert brief(out["package_weight_g"]) == (13500, 3, "product weight + carton")
    typed = {"value": {"min": 5000, "max": 5000}, "source": "source_stated", "confidence": 5}
    out = packed(D.read_rows([ELITE], GOLF), 11, False, package_weight_g=typed)   # the seller's packed weight stays
    assert out["package_weight_g"]["source"] == "source_stated" and out["package_weight_g"]["compared"]["value"] == 5891


def test_a_known_composition_is_kept_under_the_band():
    """13302492097 (총클럽개수 3개, 골프백포함여부 미포함): a driver, a wood and a hybrid. 3 x 340 g is under the
    band of a set (1500 g), and the composition was thrown away for it: 5700 / 7000 g, the flat default, for
    three clubs of 825 g. The count and the bag's state are known, so the composition stands. 12966969668: the
    same with the driver's, the woods' and the utilities' rows (a club by its lofts: under the spread of a set,
    the baseline club). The band still holds for what is read as a statement (an absurd value), and its upper
    side for everything."""
    three = [["총중량(g)/밸런스 / 약255g·C4 (ALTAJLE-L) / 킥 포인트 / Low"],
             ["총중량(g)/밸런스 / 약270g·C3 (#5·ALTAJLE·L) / 킥 포인트 / Low"],
             ["총중량(g)/밸런스 / 약300g·C2 (#5·ALTAJLE·L) / 킥 포인트 / Low"]]
    xxio = [["클럽중량(g) / L / 267"], ["클럽중량(g) / L / 268 / 271 / 275 / 279 / 283"],
            ["클럽중량(g) / L / 291 / 295 / 300 / 304 / 309"]]
    # 2026-11-11: a set of three needs a spread of 1.1 only (255-300 g: 1.18), so the three weights stand
    for rows, want, how in ((three, (825, 3), "sum of 3 club weights"), (xxio, (849, 2), "3 clubs x median club weight")):
        out, taken = D.package_for(fields(), D.read_rows(rows, GOLF), 3, False, None, GOLF, BASE)
        assert taken == list(D.FIELDS)
        assert [brief(out[n])[:2] for n in D.FIELDS[:2]] == [want, (want[0] + 2000, want[1])]
        assert out["product_weight_g"]["parts"][0]["from"] == how
        assert [out[n]["compared"] for n in D.FIELDS[:2]] == [{"value": 5700, **WAS}, {"value": 7000, **WAS}]
    f = D.read_rows(three + [["풀세트 무게 약 0.9kg"]], GOLF)                # a statement under the band: absurd
    out = packed(f, 3, False)
    assert brief(out["product_weight_g"]) == (825, 3, "clubs, no bag")
    assert out["product_weight_g"]["refused"] == {"value": 900, "source": "description_image", "confidence": 4,
                                                  "how": "stated set weight", "rejected": "implausible_for_category"}
    low = {"product_weight_g": {"min": 100, "max": 800}}                   # the operator's band: its upper side
    out, taken = D.package_for(fields(), D.read_rows(three, GOLF), 3, False, low, GOLF, BASE)
    assert "product_weight_g" not in taken and out["product_weight_g"]["compared"]["rejected"] == \
        "implausible_for_category"


# ---- the reader's slips the check of 2026-11-10 found

def test_a_shafts_model_number_is_not_a_club():
    """9321714669: "C1(ULT 250 J-L)" beside the weight is the shaft's name; three of seven "weights" were 250 g.
    A bare number after a name is not a weight ("DG 300": the check's example); after a flex mark or a club
    number it is (10649210920, 7202588289, 8958060680)."""
    f = D.read_rows([["총 중량(g)/밸런스 / 약256g / C1(ULT 250 J-L) / 익 포인트 / Low",
                      "총 중량(g)/밸런스 / 약269g / C1 (#5-ULT 250 J-L) / 킥 포인트 / Low",
                      "총 중량(g) /밸런스 / 약 323g / C3 (#7-ULT 250 JL) / 킥 포인트 / Low",
                      "클럽 중량(g) / 약 402g / MODUS3 TOUR 105 / DG 300"]], GOLF)
    assert [x["g"] for x in f["item_weights"]] == [256, 269, 323, 402]
    f = D.read_rows([["총중량(g)/ / SR / 343/D1 / 348/D1", "클럽중량(g) / 328(L:#7)"]], GOLF,
                    ["#7 클럽 무게(g) | R: 375 / S: 410"])
    assert [x["g"] for x in f["item_weights"]] == [343, 348, 328, 375]


def test_the_clubs_own_is_not_the_clubs_only_and_a_bags_cover_is_not_a_bag():
    """"클럽만의 기술력", "이 클럽만으로 충분" said the set has no bag; so did a paid add-on for the bag (a flight
    cover, a name tag). 11164222651's "[클럽만]" and 12965275150's bag sold apart still say it."""
    assert D.container_in("젝시오 클럽만의 기술력", GOLF) is None and D.container_in("이 클럽만으로 충분", GOLF) is None
    assert D.container_in("마루망 2W 풀세트 여성 [클럽만]", GOLF) is False
    for name in ("캐디백 항공커버", "캐디백 네임택"):
        assert D.container_listed([], [{"group": "추가상품", "name": name, "price": 15000}], GOLF) is None
    bag = [{"group": "젝시오 골프백 추가 구매", "name": "바퀴형 - 핑크", "price": 350000}]
    assert D.container_listed([], bag, GOLF) is False


def test_a_header_whose_first_cell_is_the_label():
    """Cell 0 was tested for truth, so a header starting with the length's label was no header (the check's
    rows; not seen on the 120)."""
    f = D.read_rows([["길이(inch) / 로프트 / 라이각 / 총중량", "45.5 / 10.5 / 58 / 300", "43 / 15 / 58.5 / 320"]], GOLF)
    assert lengths(f) == [1156, 1092] and [x["g"] for x in f["item_weights"]] == [300, 320]


def test_the_items_constants_are_the_profiles():
    """A second profile gets no golf: the shaft maker's table, the spread of a set, the rows under a header."""
    assert GOLF.set_spread == 1.25 and GOLF.column_rows == 18 and GOLF.part_table.search("TIP외경")
    assert not hasattr(D, "SET_SPREAD") and not hasattr(D, "_SHAFT_TABLE") and not hasattr(D, "COLUMN_ROWS")


# ---- the second check of 2026-11-10: the clubs' own table before the listing's pieces, clubs not values, typed first

STRATA = ["Mens 2019 Strata Mens 12-Piece Complete Set Product Specs",                               # 8053135821, image 3
          "Name / Loft / Availability / standard Length / Lie / swing Weight / Club Weight",
          'Driver / 10.5° / RH /LH / 45.00" / 56.00° / D2 / 336', '3-wood / 15.5° / RH /LH / 42.00" / 57.00° / D1 / 396',
          '5H / 26° / RH/LH / 37.75" / 60.50° / D1 / 431', '6-iron / 28° / RH/LH / 37.00" / 61.50° / D1 / 441',
          '7-iron / 32° / RH /LH / 36.50" / 62.00° / D1 / 445', '8-iron / 36° / RH/LH / 36.00" / 62.50° / D1 / 453',
          '9-iron / 40° / RH / LH / 35.50" / 63.00° / D1 / 459', 'PW / 44° / RH /LH / 35.00" / 64.00° / D1 / 462',
          'Putter / 3° / RH /LH / 35.00" / 72.00° / NA / 532']
REVA26 = "클럽 총 무게(g) | 290 | 315 | 330 | 341 | 354 | 361 | 367 | 374 | 378 | 524"                 # 13657325637, typed
D1 = ["번호 / 1W / 5W / #5 / #6 / #7 / #8 / #9 / PW / SW / PT",                                       # 5543663553
      "총중량(g) / 299 / 322 / 360 / 366 / 372 / 378 / 383 / 389 / 398 / 526",
      "총중량(g) / 301 / 324 / 407 / 413 / 419 / 426 / 434 / 442 / 451 / 526"]
BAZOOKA = ["구분 / 로스트각() / 길이(inch) / 라이각(\") / 벨런스 / 총중량(g)",                             # 7674852369, image 1
           "드라이버 / 10.5 / 44.5 / 60 / 339", "#3 / 15 / 43.5 / 58 / 349", "페이웨이우드 / Do", "#5 / 19 / 42.5 / 59 / 360",
           "하이브리드 / #4 / 24 / 38.75 / 60.5 / 400", "#5 / 27 / 37.75 / 61 / 432", "#6 / 30 / 37.25 / 61.5 / 437",
           "#7 / 34 / 36.75 / 62.5 / D1 / 440", "아이언 / #8 / 38 / 36.25 / 63.5 / 451", "#9 / 42 / 35.75 / 64 / 452",
           "PW / 46 / 35.25 / 65 / D2 / 462", "sW / 55 / 35.25 / 65 / D3 / 460", "퍼터 / 4 / 35 / 71 / 538"]
XHOT = ["총 무게(S세트) | 약 312g | 약 328g | 약 372g | 약 418g | 약 426g | 약 432g | 약 442g | 약 441g | 약 449g | 약 452g | -",
        "총 무게(R세트) | 약 311g | 약 327g | 약 371g | 약 382g | 약 388g | 약 395g | 약 405g | 약 408g | 약 411g | 약 415g | -"]


def clubs(facts, count, bag=False):
    part = made(facts, count, bag)["product_weight_g"]["parts"][0]
    return part["value"], part["from"], part["count_from"]


def test_the_clubs_own_table_before_the_listings_pieces():
    """8053135821: 총클럽개수 "12개" is the box's "12-Piece" (nine clubs, a stand bag, two head covers); the
    table lists the nine, 3955 g, where 12 x the median 445 g said 5340. 13657325637: "11피스" with the bag, ten
    typed weights, 3634 g (11 x 357.5 = 3932 before). A full table (one row or the rows under one header, nine
    weights and up, the last a putter's) is the set when the listing counts up to three more: its sum, its
    length the count. The count is then the table's, a weaker source than the title: 2, and the listing's count
    stays beside it."""
    f = D.read_rows([STRATA], GOLF)
    assert clubs(f, 12) == (3955, "sum of 9 club weights", "table")
    g = made(f, 12, True)["product_weight_g"]
    assert brief(g) == (3955 + 3800, 2, "clubs + bag") and g["parts"][0]["count_listed"] == 12
    assert brief(made(f, 12, False)["product_weight_g"])[:2] == (3955, 2)       # no bag: still the table's count
    g = made(f, 9, False)["product_weight_g"]                                  # the listing agrees: 3
    assert brief(g)[:2] == (3955, 3) and g["parts"][0]["count_from"] == "listing" and "count_listed" not in g["parts"][0]
    f = D.read_rows([], GOLF, [REVA26])
    assert clubs(f, 11) == (3634, "sum of 10 club weights", "table")
    assert values(packed(f, 11, True))["package_weight_g"] == 3634 + 3800 + 2000
    assert clubs(f, 13) == (3634, "sum of 10 club weights", "table")
    assert clubs(f, 14) == (3634 + 4 * 357.5, "10 club weights + 4 x their median", "listing")  # not pieces
    assert clubs(f, 8)[1:] == ("8 clubs x median club weight", "listing")      # a smaller set of the page's


def test_a_table_short_of_the_set_is_not_the_set():
    """The listing's count stays where the table is not the whole set. 8974646004 ("총 11개 클럽"): the ten typed
    weights end at the SW (452 g), the putter's cell is "-": 11 x the median, not ten clubs. 13446843026 ("12pc":
    "1드라이버 / 2페어웨이우드 / 2유틸리티 / 6아이언 / 1퍼터"): two rows under one label hold 11 of the 12, a putter
    among them; rows gathered under a label are not one table for this rule. 13627933340's row of seven (the
    irons and the putter of 11) is under nine weights: a listing of nine or ten would not be seven clubs."""
    f = D.read_rows([], GOLF, XHOT)                 # 2026-11-11: the ten stated + the baseline for the putter
    assert clubs(f, 11) == (4072 + 429, "10 club weights + 1 x their median", "listing")
    assert made(f, None, False).get("product_weight_g") is None                 # and gives no count
    f = D.read_rows([["총중량(g) / 262 / 278 / 293 / 302 / 313", "아이언,퍼터",
                      "총중량(g) / 332 / 337 / 343 / 350 / 356 / 520"]], GOLF)
    assert clubs(f, 12) == (3686 + 332, "11 club weights + 1 x their median", "listing")
    f = D.read_rows([["총중량(g) / 332 / 338 / 344 / 350 / 357 / 357 / 523"]], GOLF)     # the irons and the putter
    assert clubs(f, 9) == (2601 + 2 * 350, "7 club weights + 2 x their median", "listing")
    assert clubs(f, 10)[1:] == ("7 club weights + 3 x their median", "listing")


def test_a_full_table_gives_the_count_nothing_states():
    """5543663553 and 7674852369 state no count (no title word, no 총클럽개수 row, none in the images) and stayed
    at the flat 5700 / 7000 g beside a whole table: two rows of ten (the R and the S set: the lighter, as
    everywhere), twelve clubs under one header. The table's length is the count, 2. Tables of two lengths are
    two sets: no count. The images' count is weaker than the table as well."""
    f = D.read_rows([D1 + ["모델명 / D1캐디백", "사이즈 / 9인치,2.9kg"]], GOLF)
    assert f["container_weights"][0]["g"] == 2900
    out = packed(f, None, True)
    assert [brief(out[n]) for n in D.FIELDS[:2]] == [(3793 + 2900, 2, "clubs + bag"), (8693, 2, "product weight + carton")]
    assert out["product_weight_g"]["parts"][0] == {"part": "clubs", "value": 3793, "from": "sum of 10 club weights",
                                                   "quote": D1[1], "count_from": "table"}
    f = D.read_rows([BAZOOKA], GOLF)
    assert clubs(f, None, True) == (5120, "sum of 12 club weights", "table")
    assert levels(packed(f, None, True))[:2] == [2, 2] and levels(packed(f, None, None))[:2] == [2, 2]  # assumed
    assert "product_weight_g" not in made(D.read_rows([BAZOOKA, D1], GOLF), None, True)       # 12 or 10?
    f = D.read_rows([BAZOOKA, ["13PCS 구성"]], GOLF)                             # an image's count: pieces too
    assert D.image_count(f) == 13 and clubs(f, None, True) == (5120, "sum of 12 club weights", "table")


def test_coverage_counts_clubs_not_values():
    """10816781893 (총클럽개수 9개: the driver, seven irons, a utility): the page weighs the driver, the utility and
    the #7 iron, each by flex (L / A). Six values, three clubs of nine: 9 x the median 296 g stood, 2664 g. Weights
    within 2 % of each other are one club's: under half the clubs, the baseline club. 10649210920 (12pcs): nine
    irons and three woods; an iron's step is about 2 % as well, so the twelve count as seven: still half."""
    glory = [[("클럽 중량(g) / 약252 / 약255", 0.787)], [("클럽 중량(g) / 약292 / 약296", 0.876)],
             [("클럽 중량(g) / #7약320g (L). 약321g (A)", 0.867), ("클럽 중량(g) / 약320g / 약321g", 0.889)]]
    f = D.read_rows(glory, GOLF)
    assert sorted({x["g"] for x in f["item_weights"]}) == [252, 255, 292, 296, 320, 321]
    # 2026-11-11: "#7약320g" is the reference iron's, for the clubs its own image does not weigh (the page's other
    # images may show other lineups)
    assert clubs(f, 9) == (9 * 320, "0 club weights + reference club weight x 9", "listing")
    f = D.read_rows([["총중량(g)/ / SR / 343/D1 / 348/D1 / 354/D1 / 359/D1 / 366/D1 / 372/D1",
                      "총중량(g)/ / SR / 381/D2 / 388/D3 / 390/D4"],
                     ["총중량(g)/밸런스 / SR / 293/D1 / 296/D1 / (300/D1)"]], GOLF)
    assert clubs(f, 12) == (12 * 356.5, "12 clubs x median club weight", "listing")


def test_typed_statement_before_the_images_reading_of_it():
    """The check of 2026-11-10: the same box and packed weight as an image's rows and as typed lines (the lines
    of 13495098284's image and of 13389271367's text) came out 4, the image's, read first. The typed one is
    kept: 5, `from: description_text`. A larger value read only in an image still wins (it is another
    statement)."""
    typed = ["패키지 크기 : L 20 x W 16 x H 121 cm", "패키지 무게 : 10.8kg"]
    out = packed(D.read_rows([EDGE], GOLF, typed), 10, False)
    assert levels(out) == [3, 5, 5, 5, 5]
    assert all(out[n]["from"] == "description_text" for n in D.FIELDS[1:])
    assert out["package_weight_g"]["quote"] == typed[1] and out["package_length_mm"]["quote"] == typed[0]
    out = packed(D.read_rows([EDGE], GOLF, ["패키지 무게 : 9.8kg"]), 10, False)
    assert brief(out["package_weight_g"])[:2] == (10800, 4) and "from" not in out["package_weight_g"]


# ---- 2026-11-11: the 300 sets of the fairwardgolf job (core first, then the golf-set profile) ----------------

def test_core_rows_never_read():
    """A shipping rule, a buyer's height and weight, the returns' shoe box: never a value (8822855547 and others)."""
    for row in ("5kg내외:4만원", "2kg까지는 기본요금", "세변합이160cm이상", "무게가10kg 이상이면", "175cm, 77~79kg",
                "182cm- 84kg", "골프화박스 규격 395 x 250 x 155"):
        f = D.read_rows([[row]])
        assert not any(f[k] for k in ("packed_weights", "packed_boxes", "product_weights", "product_sizes")), row


def test_core_set_package_and_notice_weight():
    """"풀세트 패키지" is the set, not its box; the notice's "크기,중량 1230mm/10kg" is the product's weight."""
    assert D.read_rows([["풀세트 패키지 무게 4kg"]])["packed_weights"] == []
    assert [f["g"] for f in D.read_rows([["크기,중량 1230mm/10kg"]], GOLF)["set_weights"]] == [10000]


def test_bag_words_machine_translated_and_gift_bags():
    """13024139837 ("볼 가방용"), 13842637863 ("공 봉투 크기"): the bag. 12979780461's "레디백": a gift's."""
    assert D.container_in("오른손 + 볼 가방용 12 장", GOLF) is True
    assert D.container_in("MTG040 12 스틸 로드+볼백", GOLF) is True
    f = D.read_rows([["젝시오 크루 고급 레디백", "무게 / 1.2kg"]], GOLF)
    assert f["container_weights"] == []
    f = D.read_rows([["크기 / 9형", "중량(g) / 약4kg"]], GOLF)                 # 9626476348: no bag word in reach
    assert [x["g"] for x in f["container_weights"]] == [4000]


def test_bag_in_the_composition_and_a_closed_composition():
    """8822855547: the bag as an item of the set. 11658240481-like: a closed list of clubs, no bag (weak)."""
    f = D.read_rows([["드라이버 / 아이언세트(6~S) / 퍼터(33\") / 골프백"]], GOLF)
    assert f["container_yes"] and not f["container_closed"]
    f = D.read_rows([["1드라이버+1우드+2유틸리티+7아이언+1퍼터(12pcs)"]], GOLF)
    assert f["container_closed"] and not f["container_yes"]
    assert "with bag" not in made(f, 12, None)["package_width_mm"]["how"]        # no bag, not assumed
    f = D.read_rows([["1드라이버+1우드+2유틸리티+7아이언+1퍼터(12pcs)", "캐디백 포함"]], GOLF)
    assert made(f, 12, None)["package_width_mm"]["how"] == "box side, with bag"     # a yes beats the closed list


def test_composition_count():
    assert D.composition_count("드라이버 1개/페어웨이우드2개/유틸리티 1개/아이언8개/퍼터 1개", GOLF) == 13
    assert D.composition_count("드라이버, 7아이언세트, 유틸리티, 퍼터", GOLF) == 10
    assert D.composition_count("1> 드라이버: PXG 0211 2> 우드 3> 유틸 4> 아이언 6,7,8,9,P,S 5> 퍼터", GOLF) == 10
    assert D.composition_count("드라이버, 우드, 유틸리티, 퍼터", GOLF) is None          # no number: no count
    assert D.composition_count("1드라이버+1우드+2유틸리티+7아이언+1퍼터(12pcs)", GOLF) == 12
    assert D.composition_count("구성 / Qi4D 드라이버·우드·유틸리티 +P8CB 아이언(총 11개)", GOLF) == 11
    assert D.composition_count("XXI014 드라이버 / XXI014 아이언 / XXIO 스텐드백", GOLF) is None   # model numbers
    assert D.composition_count("하이브리드 / 7아이언/8아이언", GOLF) is None                       # a choice
    assert D.composition_count("헤드커버5개 / 아이언커버8개 / 퍼터 커버 1개", GOLF) is None          # covers
    assert D.composition_count("8아이언세트, 2페어웨이, 유틸리티, 퍼터, 7아이언세트, 드라이버", GOLF) is None
    assert D.composition_count("1> 드라이버 2> 우드 3> 유틸 4> 아이언 6,7,8,9,P,S 5> 퍼터: MO-32 퍼터", GOLF) == 10
    f = D.read_rows([["드라이버 1개/페어웨이우드2개", "유틸리티 1개/아이언8개", "퍼터 1개/캐디백 세트"]], GOLF)
    assert D.image_count(f) is None or D.image_count(f) != 2                         # rows apart: no 2-club count


def test_club_weight_labels_as_ocr_spells_them():
    rows = ["총 종량(L기준) / 약259g", "클럽 증량(g) / 약252 / 약255", "무계(g) / 400g", "Club중량(g) / 282 / 286",
            "클립 무게(g) / 307", "T/W(g) / 268 / 295 / 324"]
    f = D.read_rows([rows], GOLF)
    assert sorted({x["g"] for x in f["item_weights"]}) == [252, 255, 259, 268, 282, 286, 295, 307, 324, 400]
    assert D.read_rows([["무게 10g 증량 / 300"]], GOLF)["item_weights"] == []      # a weight gain, not a label


def test_reference_iron_stands_for_the_rest():
    """12049132531: "무게(g) | 297 | 320 | 353 | 410(#7) | 528" of 11 clubs: four stated, seven at the #7's."""
    f = D.read_rows([], GOLF, ["무게(g) | 297 | 320 | 353 | 410(#7) | 528"])
    assert [x.get("ref", False) for x in f["item_weights"]] == [False, False, False, True, False]
    assert clubs(f, 11) == (297 + 320 + 353 + 528 + 7 * 410, "4 club weights + reference club weight x 7", "listing")
    f = D.read_rows([["클럽 중량(g) / 333g / 340g / #4-324g / #4-322g"]], GOLF)     # the #4's own weight: no reference
    assert not any(x.get("ref") for x in f["item_weights"])


def test_part_columns_sum_to_a_club():
    """12391346892 (PGM): head + shaft + grip, no total column."""
    f = D.read_rows([["TYPE / No. / LIE / LOFT / Head(g) / Shaft(g) / Grip(g) / Len",
                      "WOOD / #1 / 56 / 10.5 / 198 / 65 / 50 / 45\" / D1",
                      "PUTTER / #PT / 71 / 3 / 350 / 113 / 105 / 34\""]], GOLF)
    assert sorted(x["g"] for x in f["item_weights"]) == [313, 568]


def test_weight_in_its_label_cell_a_row_up_and_a_glued_index():
    f = D.read_rows([["드라이버(L기준)총 중량 약 305g / 킥포인트"]], GOLF)
    assert [x["g"] for x in f["item_weights"]] == [305]
    f = D.read_rows([["310 / 320 / 330 / 340", "총중량(g) / C9 / D0 / D0 / D1"]], GOLF)         # OCR moved the values up
    assert [x["g"] for x in f["item_weights"]] == [310, 320, 330, 340]
    f = D.read_rows([["클럽중량(g) / 1378(S:#7) / 2403(R:7)"]], GOLF)                          # 6728937165
    assert [x["g"] for x in f["item_weights"]] == [378, 403]


def test_lengths_that_are_not_a_clubs():
    f = D.read_rows([["대응 클럽 길이: 45인치"], ["9형 / 47 Inch 지원"]], GOLF)                  # a bag's (8958623680)
    assert f["item_lengths"] == []
    f = D.read_rows([["Flex / Weight / CPM / Torque / Kick Point / inch", "RS / 55g / 230 / 3.8 / Mid / 46inch"]], GOLF)
    assert f["item_lengths"] == []                                                         # 10954221464: uncut shaft
    f = D.read_rows([["드라이버 / 47인치"], ["길이 / 45.5인치"]], GOLF)                       # one noisy row over 46.5 in
    assert D.longest_item(f, GOLF)["mm"] == round(45.5 * 25.4)


def test_length_labels_as_ocr_spells_them_and_a_lost_dot():
    f = D.read_rows([["립같이(inch) / 43.75"], ["길 / 이 / 44.5"], ["클럽길이 / 4375"], ["45인츠"]], GOLF)
    assert sorted({x["mm"] for x in f["item_lengths"]}) == [1111, 1130, 1143]


def test_a_womens_set_takes_the_womens_driver():
    """XXIO 14: the driver by flex, R 45.5 in, L 44.5 in; a women's set takes the L row."""
    f = D.read_rows([["드라이버 R / 45.5인치", "드라이버 L / 44.5인치"]], GOLF)
    assert D.longest_item(f, GOLF)["mm"] == 1156 and D.longest_item(f, GOLF, ladies=True)["mm"] == 1130


def test_review_cases_2026_11_11():
    """The review of the new rules on the 300 sets: the #7's weight in a cell that names the #5 first (9343324012);
    the driver row without a flex mark stays the longest of a women's set (13022225490); a lone 48.25 in row
    dropped leaves the baseline, never the 3-wood (11578482349); a composition split over rows gives no count
    (13409110111); a grip's 구경 is not a bag's mouth."""
    f = D.read_rows([["무게(g)/델 / R / #5 365g #7 376g/C9"]], GOLF)
    assert [(x["g"], x.get("ref", False)) for x in f["item_weights"]] == [(376, True)]
    f = D.read_rows([["DRVER / 11.5 / 61 / 44.5\" / C1 / 186", "F/W / 15 / 59 / 42.5\" / C1 / L / 204"]], GOLF)
    assert D.longest_item(f, GOLF, ladies=True)["mm"] == 1130
    f = D.read_rows([["길이 / 48.25 / 43.78"]], GOLF)
    assert D.longest_item(f, GOLF) is None
    f = D.read_rows([["드라이버 1개/페어웨이우드2개", "유틸리티 1개/아이언8개", "퍼터 1개/캐디백 세트"]], GOLF)
    assert D.image_count(f) is None
    f = D.read_rows([["(구경 60/중량27g)", "무게 / 3.5kg"]], GOLF)
    assert f["container_weights"] == []


# ---- wedge sets, 2026-11-17 (C10, C11, C15 typed half, C17): category 50002783 ---------------------------------

WEDGE_ROW = next(r for r in load_table()["rows"] if r["category_id"] == "50002783")
WEDGE_FIELDS = {name: {**WEDGE_ROW["fields"][name], "source": "category_default", "confidence": 1}
                for name in D.FIELDS}


def wedge(rows, long_units=True):
    """One wedge set's fields merged with the typed rows, under the row's plausible band."""
    facts = D.read_rows([], None, rows, long_units=long_units)
    return D.package_for(dict(WEDGE_FIELDS), facts, None, None, WEDGE_ROW["plausible"])


def test_wedge_rows_band_is_the_owners_choice():
    # the wedge-set review 2026-11-17 (PACKAGE.md "The five fields"): product 800-3500 g, package 1000-4000 g, box height 40-400 mm
    assert WEDGE_ROW["plausible"] == {"product_weight_g": {"min": 800, "max": 3500},
                                      "package_weight_g": {"min": 1000, "max": 4000},
                                      "package_height_mm": {"min": 40, "max": 400}}
    junior = next(r for r in load_table()["rows"] if r["category_id"] == "50002787")
    assert junior["plausible"] == {"product_weight_g": {"min": 150, "max": 8000},
                                   "package_weight_g": {"min": 300, "max": 10000}}


@pytest.mark.parametrize("row, grams", [
    ("- Package Weight : 1.45 Kilograms", [1450]),           # BombTech 13370297764
    ("Item Weight: 3.2 Pounds", [1451.5]),
    ("포장 무게 2.5 파운드", [1134.0]),
    ("크기 30 x 20cm,10.8kg", [10800]),                     # the old guard "(?<![\\d.,])" lost this one
    ("Item Weight : 0.454 Kilograms", []),                   # not 454 kg: no number glued after a dot
    ("4.5 lbs / 2.04 kg", [2041.2, 2040]),
])
def test_long_units_reader(row, grams):
    assert [round(g, 1) for g in D._kilograms(row, True)] == grams


def test_long_units_only_where_asked():
    assert D._kilograms("- Package Weight : 1.45 Kilograms", False) == []
    facts = D.read_rows([], None, ["- Package Weight : 1.45 Kilograms"])
    assert facts["packed_weights"] == []


def test_wedge_package_weight_read_and_banded():
    out, taken = wedge(["- Package Weight : 1.45 Kilograms"])
    assert out["package_weight_g"]["value"]["max"] == 1450 and taken == ["package_weight_g"]
    # one club's box on a set's page (13377524996: 0.45 kg; 13162968497: 1.04 lb): refused, the default stays
    out, taken = wedge(["- Package Weight : 0.45 Kilograms", "- Item Weight : 1.04 Pounds"])
    assert not taken
    assert out["package_weight_g"]["compared"]["rejected"] == "implausible_for_category"
    assert out["product_weight_g"]["compared"]["rejected"] == "implausible_for_category"


def test_wedge_box_height_band():
    # C11: a single wedge's box on a set's page, 36.5 x 4 x 0.5 inches (13377524996): 13 mm high, the whole box
    # refused; a real 3-wedge box 1.8 in high (46 mm, 13372276089) stands
    out, taken = wedge(["Package Dimensions : 36.5 x 4 x 0.5 inches"])
    assert not taken and [out[n]["compared"]["rejected"] for n in D.SIDES] == \
        ["box_not_whole", "box_not_whole", "implausible_for_category"]
    out, taken = wedge(["Package Dimensions : 39.4 x 4.5 x 1.8 inches"])
    assert sorted(taken) == sorted(D.SIDES) and out["package_height_mm"]["value"]["max"] == 46


@pytest.mark.parametrize("lines, joined", [
    (["무게", "1.4kg"], ["무게 | 1.4kg"]),
    (["포장 박스 크기", "38 x 4.5 x 4 inches"], ["포장 박스 크기 | 38 x 4.5 x 4 inches"]),
    (["Item Weight", "0.45 Kilograms"], ["Item Weight", "0.45 Kilograms"]),     # one club's, often: not joined
    (["품목 무게", "1.43킬로그램"], ["품목 무게", "1.43킬로그램"]),
    (["무게 2개", "1.4kg"], ["무게 2개", "1.4kg"]),                             # a digit in the label
    (["무게", "1.4kg 입니다"], ["무게", "1.4kg 입니다"]),                       # more than a value
])
def test_typed_label_and_value_lines(lines, joined):
    assert D.joined_lines(lines) == joined


def test_typed_label_line_gives_the_box():
    out, taken = wedge(["포장 박스 크기", "38 x 4.5 x 4 inches"])
    assert sorted(taken) == sorted(D.SIDES) and out["package_length_mm"]["value"]["max"] == 965


def test_typed_label_lines_joined_only_with_long_units():
    """The W8 review (2026-11-17): the join is 50002783's (LONG_UNITS); in 50002787 it gave two published junior PGM
    clubs (10259486834, 10259500908) the box "패키지 치수" / "100*12.5*12.5cm", a price change outside the decision."""
    lines = ["패키지 치수", "100*12.5*12.5cm"]
    assert not D.read_rows([], None, lines)["packed_boxes"]
    assert D.read_rows([], None, lines, long_units=True)["packed_boxes"]


# C17: a set's weight from its clubs' labelled weights (the row's compose_by_count block)
BLOCK = WEDGE_ROW["compose_by_count"]
PW = {**WEDGE_ROW["fields"]["product_weight_g"], "source": "category_default", "confidence": 1}


def by_count(lines, title="PRGR 웨지 세트", variant="", vl=0, tl=0, all_lofts=None, texts=None, held=False,
             field=None):
    return D.compose_by_count(BLOCK, field or PW, lines, title, variant, vl, tl, all_lofts or [vl],
                              texts or [variant], held)


def test_labelled_weights_summed_when_they_count_the_set():
    # USPA 414 + 412 (13582215582): confidence 3
    got = by_count(["클럽 중량 AW 414g / SW 412g"], variant="52도+58도", vl=2)
    assert (got["value"]["max"], got["confidence"], got["count_from"]) == (826, 3, "variant")
    assert got["source"] == "composed" and got["compared"]["value"] == 1400


def test_one_labelled_weight_times_the_count():
    # PRGR 448 g (12482346595), two in the variant; Toho 460 g x 2 from the title
    got = by_count(["중량", "448g"], variant="2개 (52 58)", vl=2)
    assert (got["value"]["max"], got["confidence"]) == (896, 2)
    got = by_count(["무게 460g"], title="토호 장인 웨지 2개 세트", variant="블랙")
    assert (got["value"]["max"], got["count_from"]) == (920, "title")


def test_unisex_title_is_not_mixed_gender():
    # PGM 13261483119 "남성 및 여성용 ... 52/56/60도", 462 g a club
    got = by_count(["클럽 무게 462g"], title="남성 및 여성용 PGM 골프 웨지 세트 - 52/56/60도", variant="Black 52 56 60 Set",
                   vl=3)
    assert (got["value"]["max"], got["confidence"]) == (1386, 2)


@pytest.mark.parametrize("over", [
    {"lines": ["무게 #7 기준 448g"]},                                   # a reference club (Yamaha RMX)
    {"lines": ["클럼무게 / [7]약413g"]},                                # 13414959468
    {"lines": ["중량 460g"], "texts": ["남성 52 58", "여성 52 58"]},       # men's and women's variants
    {"lines": ["클럽중량(g) / 약395 / 약403"], "texts": ["크롬 52+56 (2개세트)", "크롬 (여성용) 50+56 (2개세트)"]},
    {"lines": ["Item Weight : 424 Grams"]},                            # Amazon's Item Weight (GoSports)
    {"lines": ["중량 441g 449g 455g 467g"]},                            # more weights than clubs (MG5 table)
    {"lines": ["중량 남성 468g 여성 395g"], "texts": ["남성 52 58", "여성 52 58"]},    # mixed gender
    {"title": "PGM 웨지 48 50 52 54 56 58 60 62", "tl": 8},             # the title lists more lofts (13017332771)
    {"held": True},
    {"field": {**PW, "kind": "single_club"}},
    {"field": {"value": {"min": 1500, "max": 1500}, "source": "source_stated", "confidence": 4}},
    {"lines": ["431 Stainless Steel 무게"]},                           # a steel, not 431 g (13163057497)
    {"variant": "블랙", "vl": 0, "title": "웨지 세트"},                  # no count
])
def test_compose_by_count_skips(over):
    args = {"lines": ["중량 448g"], "variant": "52 58", "vl": 2, **over}
    lines = args.pop("lines")
    assert by_count(lines, **args) is None


# ---- D2 (2026-11-17, the resend review): no product weight above the package's ------------------------------------

def _said(grams, quote, source="description_image"):
    return {"value": {"min": grams, "max": grams}, "source": source, "confidence": 4, "quote": quote,
            "from": "description_text", "how": "stated set weight"}


_DEFAULT_PRODUCT = {"low": 900, "central": 1400, "high": 2800, "source": "category_default", "confidence": 1}
_DEFAULT_PACKAGE = {"low": 1500, "central": 2200, "high": 3800, "source": "category_default", "confidence": 1}


def test_item_weight_over_a_default_package_is_the_package():
    """69 Golf 13480790720: "Item Weight | 2.84 Kilograms" above the 2200 g default; its siblings 13370257430 /
    13164548371 state 2.84 / 2.79 kg as "Package Weight": read as the package's weight, the product the default."""
    from description_measures import product_over_package
    fields = {"product_weight_g": _said(2840, "Item Weight | 2.84 Kilograms"), "package_weight_g": _DEFAULT_PACKAGE}
    out, names = product_over_package(fields, _DEFAULT_PRODUCT, (1140, 3800))
    assert names == ["product_weight_g", "package_weight_g"]
    assert out["package_weight_g"]["value"]["max"] == 2840 and out["package_weight_g"]["confidence"] == 4
    assert out["package_weight_g"]["flags"] == ["item_weight_as_packed"]
    assert out["product_weight_g"]["central"] == 1400
    assert out["product_weight_g"]["compared"]["rejected"] == "above_package"
    # out of the package's band: not the package; the product the default all the same
    out, names = product_over_package(fields, _DEFAULT_PRODUCT, (1140, 2500))
    assert names == ["product_weight_g"] and out["package_weight_g"] is _DEFAULT_PACKAGE


def test_a_bare_weight_label_over_a_default_package_is_the_package():
    """13024454637 (50002787 junior set with its bag): "무게 : 약 5kg" says neither product nor box, above the 4500 g
    default box and inside its band (2500-8000): read as the package's weight; a labelled product weight
    ("제품 무게") is not, it gives way to the default."""
    from description_measures import product_over_package
    box = {"low": 2500, "central": 4500, "high": 8000, "source": "category_default", "confidence": 1}
    junior = {"low": 1500, "central": 3500, "high": 6500, "source": "category_default", "confidence": 1}
    out, names = product_over_package({"product_weight_g": _said(5000, "무게 : 약 5kg"), "package_weight_g": box},
                                      junior, (2500, 8000))
    assert names == ["product_weight_g", "package_weight_g"]
    assert (out["package_weight_g"]["value"]["max"], out["package_weight_g"]["flags"]) == (5000, ["item_weight_as_packed"])
    assert out["product_weight_g"]["central"] == 3500
    out, names = product_over_package({"product_weight_g": _said(5000, "제품 무게 : 약 5kg"), "package_weight_g": box},
                                      junior, (2500, 8000))
    assert names == ["product_weight_g"] and out["package_weight_g"] is box


def test_product_above_a_stated_package_gives_way():
    """Detroit 13370268119: "Item Weight : 3.2 Pounds" (1451 g) beside "Package Weight : 1.45 Kilograms": the
    product the default (1400), the package's below_contents flag goes with it; a weight not above stays."""
    from description_measures import product_over_package
    package = {**_said(1450, "- Package Weight : 1.45 Kilograms"), "how": "stated packed weight", "confidence": 5,
               "flags": ["below_contents"]}
    out, names = product_over_package({"product_weight_g": _said(1451, "- Item Weight : 3.2 Pounds"),
                                       "package_weight_g": package}, _DEFAULT_PRODUCT, (1140, 3800))
    assert names == ["product_weight_g"] and out["product_weight_g"]["central"] == 1400
    assert "flags" not in out["package_weight_g"] and out["package_weight_g"]["value"]["max"] == 1450
    same = {"product_weight_g": _said(1400, "x"), "package_weight_g": package}
    assert product_over_package(same, _DEFAULT_PRODUCT, (1140, 3800)) == (same, [])
    # a default product above a stated box is not the seller's: left (13372006463, the owner's decision)
    left = {"product_weight_g": _DEFAULT_PRODUCT, "package_weight_g": {**package, "value": {"min": 1290, "max": 1290}}}
    assert product_over_package(left, _DEFAULT_PRODUCT, (1140, 3800)) == (left, [])


def test_product_capped_when_the_default_is_above_the_box_too():
    """Fingerprints F38 13388597147 (50002787, one junior club): 363 g stated over a stated 360 g box; the default
    (3500 g) is above it too: the product the box's own weight, flagged capped_to_package."""
    from description_measures import product_over_package
    package = {**_said(360, "Package Weight: 360 g", "source_stated"), "kind": "packed"}
    out, _ = product_over_package({"product_weight_g": _said(363, "Item Weight: 363 g", "source_stated"),
                                   "package_weight_g": package}, {**_DEFAULT_PRODUCT, "central": 3500}, (10, 200000))
    assert out["product_weight_g"]["value"] == {"min": 360, "max": 360}
    assert out["product_weight_g"]["flags"] == ["capped_to_package"]


# ---- an item that is its own container: a stand bag (own_box, 2026-11-27, the 50002791 pilot of 30) ----------
OWN = next(r for r in load_table()["rows"] if r["category_id"] == "50002791")["own_box"]
OWN_G = tuple(OWN["weight_g"])
BAG_OTHER = D.OTHER_ITEMS["50002791"]          # the stand bags' other-item words, as transform passes them


@pytest.mark.parametrize("rows, grams", [
    (["-무게3.7kg"], 3700),                                   # 7223000254
    (["•무게:2kg / ·소재:나일론"], 2000),                          # 11012444977
    (["본체 무게:2.3 kg"], 2300),
    (["다양한 포켓 구성 / 무게 / 1.4 kg"], 1400),                   # 11582625387: the label not first
    (["중량 / 2220g"], 2220),                                   # 11760236679: grams
    (["약 2.6kg (스트랩 무게 포함)"], 2600),                          # 11962405738: the value before its label
    (["크기 / 9.0인치/2.5kg/6구"], 2500),                          # 6817963449: one weight on a size row
    (["치수 / 9인치/5구 (약3.1 kg)"], 3100),                        # 5433087603
    (["H : 88cm W : 24cm D : 36cm/2.2kg"], 2200),               # 13643783678
    (["너비 / 깊이 / 높이(후드포함) / 중량", "22cm / 33cm / 128cm / 2.4kg"], 2400),   # 6926739253: under a 중량 head
])
def test_an_own_items_weight_in_more_places(rows, grams):
    facts = D.read_rows([rows], None, None, own_g=OWN_G)
    assert [f["g"] for f in facts["product_weights"]] == [grams]
    assert D.read_rows([rows])["product_weights"] == [] or rows == ["본체 무게:2.3 kg"]   # without the block: as before


def test_a_typed_weight_row_with_its_unit_in_the_label():
    facts = D.read_rows([], None, ["Weight (kg) | 2.8kg"], own_g=OWN_G)            # 12360655718
    assert [f["g"] for f in facts["product_weights"]] == [2800]


@pytest.mark.parametrize("rows", [
    ["2.3kg 초경량"],                          # a bare headline: a comparison graphic beside it (4859779345)
    ["보스턴백 무게 1.2kg"],                       # another item's
    ["사이즈 / 2.3kg 대비 0.9kg 가벼운"],          # two weights on a size row: neither
    ["무게 / 2.3kg", "파우치 / 무게 / 0.9kg"],      # the pouch's is not the bag's: only 2300
])
def test_not_an_own_items_weight(rows):
    facts = D.read_rows([rows], None, None, own_g=OWN_G, other_item=BAG_OTHER)
    assert [f["g"] for f in facts["product_weights"]] in ([], [2300])
    assert 900 not in [f["g"] for f in facts["product_weights"]] and 1200 not in [f["g"] for f in facts["product_weights"]]


def test_the_box_is_the_bags_body_and_margins():
    facts = D.read_rows([["사이즈 : 38x30x90cm", "무게 : 2.3kg"]], None, None, own_g=OWN_G)     # 4424531670
    fields = {name: {"central": c, "source": "category_default"} for name, c in
              zip(D.FIELDS, (2300, 3300, 950, 350, 300))}
    out, taken = D.package_for(fields, facts, None, None, None, None, None, own=OWN)
    got = {name: out[name]["value"]["max"] for name in D.FIELDS}
    assert got == {"product_weight_g": 2300, "package_weight_g": 3300, "package_length_mm": 950,
                   "package_width_mm": 400, "package_height_mm": 320}
    assert out["package_length_mm"]["how"] == "item size + margin" and out["package_length_mm"]["confidence"] == 3
    assert set(taken) == set(D.FIELDS)


@pytest.mark.parametrize("rows", [
    ["W 35 X H 127 X D 21 cm"],                       # 5433087603: the height with the hood up, not the body
    ["사이즈 / 87 x 15.5 x 35cm"],                      # 10556770499: laid flat (a side under 20 cm)
    ["사이즈 : 38x30x90cm", "사이즈 : 42x28x82cm"],        # two bags of one listing: none
    ["여성용 경량 보스턴", "사이즈 / L48×W24×H30CM"],          # a Boston bag's
])
def test_no_box_from_a_size_that_is_not_the_bodys(rows):
    facts = D.read_rows([rows], None, None, own_g=OWN_G, other_item=BAG_OTHER)
    assert D.own_box(facts, OWN) == {}


# 5564175351 (a 14-slot caddie bag, description image 13): the cross-sold half bag's spec block under its headings
HALF_BAG_BLOCK = ["SPECIFICATION", "골프 스탠딩 하프백", "색상:골프 스텐딩 하프백 HB-1OWH(실버)",
                  "골프스텐딩하프백 HB-10BK(블랙)", "재질:나일론 / 크기:전체120cm / 무게:1.02kg"]


@pytest.mark.parametrize("rows", [
    ["파우치", "무게 / 0.9kg"],                  # the core's kg row under another item's name (review 2026-11-28)
    ["보스턴백", "무게 / 1.2kg"],
    ["보스턴백", "무게:1.2kg"],
    ["무게 / 1.2kg (보스턴백)"],                  # the name after the value
    ["보스턴백 중량", "1.2kg"],                    # _OWN_HEAD's label row names the Boston bag
    HALF_BAG_BLOCK,                              # 5564175351: the name 1-3 rows above the weight row
])
def test_another_items_weight_on_any_path_is_not_the_bags(rows):
    """Every own-weight path (the core's kg row, _own_weights) takes one window: the row and the 3 rows above."""
    facts = D.read_rows([rows], None, None, own_g=OWN_G, other_item=BAG_OTHER)
    assert facts["product_weights"] == []
    if rows != HALF_BAG_BLOCK:                   # no other_item (a category not listed): read as before
        assert D.read_rows([rows], None, None, own_g=OWN_G)["product_weights"] != []


def test_the_bags_own_weight_past_the_window_stands():
    """Another item named 4 rows up is outside the window: the bag's own weight is read."""
    rows = ["보스턴백 별도 판매", "소재 / 나일론", "색상 / 블랙", "구성 / 본체", "무게 / 2.3kg"]
    facts = D.read_rows([rows], None, None, own_g=OWN_G, other_item=BAG_OTHER)
    assert [f["g"] for f in facts["product_weights"]] == [2300]


def test_a_category_with_no_other_items_keeps_its_own_nouns():
    """No other_item (a future Boston-bag category leaves out its own nouns): its Boston bag's size is its own."""
    facts = D.read_rows([["여성용 경량 보스턴", "사이즈 / L48×W24×H30CM"]], None, None, own_g=OWN_G)
    assert [f["mm"] for f in facts["product_sizes"]] == [[480, 300, 240]]


def test_the_stand_bags_other_items_are_as_before():
    """50002791's words byte for byte as the single list was before it went per category (2026-11-28)."""
    assert BAG_OTHER is not None and BAG_OTHER.flags & re.I
    assert BAG_OTHER.pattern == r"보스턴|파우치|더플|슈즈\s*백|신발\s*가방|하프\s*백|토트|pouch|boston|duffel"


def test_other_items_never_name_the_categorys_own_item():
    """A category's other-item words never match its own item: the leaf of its row's category_name, and the
    travel covers' own words (a copy of the stand bags' list into a Boston-bag row would fail here)."""
    rows = {r["category_id"]: r for r in load_table()["rows"]}
    own_words = {"50002793": ["항공커버", "트래블커버", "항공커버파우치", "파우치", "pouch"]}
    for category, pattern in D.OTHER_ITEMS.items():
        if pattern is None:
            continue
        leaf = re.split(r"\s*>\s*", rows[category]["category_name"])[-1]
        for word in [leaf] + own_words.get(category, []):
            assert not pattern.search(word), (category, word)


def test_every_own_item_category_decides_its_other_items():
    """Every own_box row and every OWN_ITEM category is a key of OTHER_ITEMS (None is a decision too)."""
    own = {r["category_id"] for r in load_table()["rows"] if r.get("own_box")} | set(D.OWN_ITEM)
    assert own <= set(D.OTHER_ITEMS), own - set(D.OTHER_ITEMS)


def test_a_stated_bag_weight_goes_into_the_package_with_its_carton():
    # 10738681809 "중량 / 3.45 kg": above the default 3.3 kg package, it was refused (above_package); with the
    # carton the package is 4.45 kg and the bag's weight stands
    facts = D.read_rows([["중량 / 3.45 kg"]], None, None, own_g=OWN_G)
    fields = {name: {"central": c, "source": "category_default"} for name, c in
              zip(D.FIELDS, (2300, 3300, 950, 350, 300))}
    out, _ = D.package_for(fields, facts, None, None, None, None, None, own=OWN)
    assert (out["product_weight_g"]["value"]["max"], out["package_weight_g"]["value"]["max"]) == (3450, 4450)
    assert out["package_length_mm"].get("source") == "category_default"


# ---- the stand-bag 100 review (2026-11-27): stated values the own_box reader missed ---------------------------
def test_the_box_size_wins_on_a_row_that_states_the_product_size_too():
    """Biseek (제핏 비.시크) 7073215624, the rangefinders' review 2026-11-30: its OCR row "제품 규격 / 98 x 67 x 36mm /
    박스규격 / 150 x 97 x 59mm" gave the device's 98 x 67 x 36 mm as the package (shipping understated). The real
    sidecar (fixtures/description_images/7073215624.json), with its OCR confidences."""
    from description_images import image_rows
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "description_images", "7073215624.json")
    with open(path, encoding="utf-8") as f:
        images = image_rows(json.load(f), with_conf=True)
    facts = D.read_rows(images)
    assert [f["mm"] for f in facts["packed_boxes"]] == [[150, 97, 59]]
    assert facts["packed_boxes"][0]["quote"] == "제품 규격 / 98 x 67 x 36mm / 박스규격 / 150 x 97 x 59mm"
    assert [values(D.guess(facts))[n] for n in D.FIELDS[2:]] == [150, 97, 59]
    # the other orders of the same row, and a row of one triple as before
    for row in ("박스규격 / 150 x 97 x 59mm / 제품 규격 / 98 x 67 x 36mm", "제품 98x67x36mm / 150x97x59mm 박스"):
        assert D.read_rows([[row]])["packed_boxes"][0]["mm"] == [150, 97, 59], row
    assert D.read_rows([["박스 포함 / 제품 규격 98 x 67 x 36mm"]])["packed_boxes"][0]["mm"] == [98, 67, 36]


def test_a_packing_size_is_the_carton_not_the_body():
    # 9145583325 (PGM): "패킹사이즈" is the carton; read as the body it gave 104 x 42 x 31 cm with the margins
    facts = D.read_rows([["무게 / 3.12kg", "패킹사이즈 / 40cm x 29cm x 99cm"]], None, None, own_g=OWN_G)
    assert [f["mm"] for f in facts["packed_boxes"]] == [[990, 400, 290]] and facts["product_sizes"] == []
    assert D.own_box(facts, OWN) == {}
    assert D.guess(facts)["package_length_mm"]["value"]["max"] == 990


def test_inches_after_each_number_and_pounds_typed_under_their_labels():
    # 6316304324 (OGIO), typed: "치수" over "15.00인치 x 16.00인치 x 34.00인치", "무게" over "6.5파운드"
    typed = ["치수", "15.00인치 x 16.00인치 x 34.00인치", "무게", "6.5파운드", "재료"]
    facts = D.read_rows([], None, typed, own_g=OWN_G)
    assert [round(f["g"]) for f in facts["product_weights"]] == [2948]
    assert [[round(v) for v in f["mm"]] for f in facts["product_sizes"]] == [[864, 406, 381]]
    box = D.own_box(facts, OWN)
    assert [box[n]["value"]["max"] for n in D.SIDES] == [914, 426, 401]
    assert D.read_rows([], None, typed)["product_weights"] == []           # without the block: as before


def test_an_inch_mark_and_an_axis_after_each_number():
    facts = D.read_rows([], None, ['* 37" H x 9.5" W x 13" D'], own_g=OWN_G)     # 8865393860
    assert [[round(v) for v in f["mm"]] for f in facts["product_sizes"]] == [[940, 330, 241]]
    facts = D.read_rows([], None, ['사이즈 "30 x 40 x 90"'], own_g=OWN_G)        # a quotation mark, not inches
    assert [f["mm"] for f in facts["product_sizes"]] == [[900, 400, 300]]


def test_an_axis_in_parentheses_after_each_number_and_the_side_floor_of_18_cm():
    # 13770094271: a 7.5 in top bag is 19 cm deep (side_mm 180, was 200)
    facts = D.read_rows([], None, ["사이즈: F 24.5(가로) x 86(세로) x 19(폭) (cm)"], own_g=OWN_G)
    assert [f["mm"] for f in facts["product_sizes"]] == [[860, 245, 190]]
    box = D.own_box(facts, OWN)
    assert [box[n]["value"]["max"] for n in D.SIDES] == [910, 265, 210]
    assert OWN["side_mm"][0] == 180


def test_centimetres_marked_mm_are_the_body():
    # 10326037559: "사이즈 / 7.5인치 (29 x 90 x 19mm)", a 9 cm bag as written
    facts = D.read_rows([["사이즈 / 7.5인치 (29 x 90 x 19mm)", "중량 / 약2kg"]], None, None, own_g=OWN_G)
    box = D.own_box(facts, OWN)
    assert [box[n]["value"]["max"] for n in D.SIDES] == [950, 310, 210]
    facts = D.read_rows([["사이즈 / 2.9 x 9 x 1.9cm"]], None, None, own_g=OWN_G)   # a 9 cm size in cm: no box
    assert D.own_box(facts, OWN) == {}


@pytest.mark.parametrize("line, grams", [
    ("무게는 2 KG 입니다.", 2000),                                              # 4814816290: a particle
    ("무게가 2kg(4.5파운드)에 불과한 나이키 에어 맥스 라이트 백은", 2000),            # 12978104960
    ("- 무게: 5.35파운드", 2427),                                              # 9046967363: pounds after the label
    ("*5.5lbs,약 2.49kg", 2490),                                              # 8865393860: the kg of its pounds
    ("단 3.5lbs(약 1.6kg)의 무게로 설계된 초경량 골프 스탠드백입니다.", 1600),        # 11882634830
    ("5분할/7포켓/2.8kg", 2800),                                               # 13393176274 (Titleist): a spec line
    ("14분할/9포켓/3.5kg", 3500),                                              # 13393280210
])
def test_more_forms_of_an_own_items_weight(line, grams):
    facts = D.read_rows([], None, [line], own_g=OWN_G)
    assert [round(f["g"]) for f in facts["product_weights"]] == [grams]
    assert D.read_rows([], None, [line])["product_weights"] == []           # without the block: as before


@pytest.mark.parametrize("line", [
    "2.3Kg 경량14구 넉넉한 수납",           # 4859779345: a headline beside a comparison graphic, though it says 14구
    "#투톤컬러 / #9인치 / #2.2kg초경량",     # 12868164785: the kg is not a cell of its own
    "무게가 1kg 가벼워진 5분할",              # the difference, not the weight
    "*5.5lbs,약 3.49kg",                    # a kg that is not its pounds'
    "무게가 2kg 더 가벼워진 스탠드백",         # a difference with a word between
    "무게는 1.5kg 이상 줄였습니다",
])
def test_not_more_forms_of_an_own_items_weight(line):
    assert D.read_rows([], None, [line], own_g=OWN_G)["product_weights"] == []


# ---- stated weights bound to the variants (2026-11-27, Lightweight Stand Bags: bind_weights) ----------------------
# OCR rows and typed lines of the real listings, product id beside each; a variant's options are its options_ko.

BAND = (800, 4500)                                   # 50002791's product weight band (plausible)


def bind(images, options, title="경량 스탠드백", typed=None, band=BAND, own_g=OWN_G):
    return D.bind_weights(D.read_rows(images, None, typed, own_g=own_g), [o.split(" / ") for o in options], title,
                          band)


def per(binding):
    return [(round(b["g"]) if b["g"] else None, b["by"]) for b in binding]


def field_of(images, options, k, typed=None, title="경량 스탠드백"):
    """Variant k's product weight as the transform's hook gives it: its bound fact, else today's facts."""
    facts = D.read_rows(images, None, typed, own_g=OWN_G)
    b = D.bind_weights(facts, [o.split(" / ") for o in options], title, BAND)[k]
    if b["g"] is not None:
        facts = {**facts, "product_weights": [{**b["fact"], "g": b["g"]}],
                 "bound": {key: b[key] for key in ("by", "label", "weights", "confidence")}}
    return D.guess(facts)["product_weight_g"]


PGM = [[">> / PGM충격 방지방수골프백(블랙그레이)", "컬러:블랙그레이", "재질:폴리에스테르PU", "중량:3.12kg"],    # 10647003177
       [">> / PGM충격방지방수 / 골프백(블랙레드)", "컬러:블랙레드", "재질:폴리에스테르 PU", "내부재질:PE", "중량:3.94kg"]]


def test_bound_by_the_label_above():
    assert per(bind(PGM, ["블랙 그레이", "블랙 레드"])) == [(3120, "label_above"), (3940, "label_above")]
    f = field_of(PGM, ["블랙 그레이", "블랙 레드"], 0)
    assert (f["value"]["max"], f["confidence"], f["how"]) == (3120, 4, "stated weight, bound to the variant")
    assert f["bound"] == {"by": "label_above", "label": "컬러:블랙그레이", "weights": [3120, 3940]}
    assert f["quote"] == "중량:3.12kg"


VESSEL = ["Navy/싱글", "Navy/더블", "Black/싱글", "Black/더블", "DXR_Black/싱글", "DXR_Black/더블", "Nightfire/더블"]


def test_bound_on_the_same_row():
    """13454840028 "무게 / 약 3.8kg (DXR Black 약 3.4kg)": DXR_Black's 3.4 kg (Black lies inside it), the row's other
    value every other variant's (row_default)."""
    got = per(bind([["무게 / 약 3.8kg (DXR Black 약 3.4kg)"]], VESSEL))
    assert got == [(3800, "row_default")] * 4 + [(3400, "same_row")] * 2 + [(3800, "row_default")]
    assert field_of([["무게 / 약 3.8kg (DXR Black 약 3.4kg)"]], VESSEL, 4)["confidence"] == 4
    # the name after its value, in a bracket of its own
    assert per(bind([["무게 / 2.5kg (블랙) / 2.3kg (화이트)"]], ["블랙", "화이트"])) == [(2500, "same_row"),
                                                                                    (2300, "same_row")]


TITLEIST = ["플레이어스5 스탠드백 / 블랙/레드", "플레이어스5 스탠드백 / 블랙/블랙", "플레이어스5 스탠드백 / 유칼립투스",
            "플레이어스5 스탠드백 / 샌드", "플레이어스5 스탠드백 / 화이트/유칼립투스", "플레이어스5 스탠드백 / 블루버드",
            "스포츠 스탠드백 / 화이트/라임"]


def test_bound_by_a_typed_heading_and_the_other_model():
    """7115158598: the typed Players 5 block (its colour list, then "무게 - 1.95KG") binds its six; the Sport bag's
    "Weight (kg) / 2.6kg" names nothing and is the other of two models (two_models, 3). Today all were 2600."""
    typed = ["플레이어스5 스탠드백", "[색상]", "블랙/레드", "블랙/블랙", "유칼립투스", "샌드", "화이트/유칼립투스", "블루버드",
             "무게 - 1.95KG"]
    images = [["Top Cuff / 5 / Pockets / 7", "Weight (kg) / 1.95kg / Strap / Premium Double"],
              ["Top Cuff / 5", "Weight (kg) / 2.6kg"]]
    options = [o.split(" / ", 1) for o in TITLEIST]
    facts = D.read_rows(images, None, typed, own_g=OWN_G)
    got = D.bind_weights(facts, options, "타이틀리스트 캐디백 플레이어스4 스탠드백 투어 경량", BAND)
    assert per(got) == [(1950, "typed_label")] * 6 + [(2600, "two_models")]
    assert got[0]["fact"]["from"] == D.TYPED and got[0]["confidence"] == 4 and got[6]["confidence"] == 3
    assert D.guess(facts)["product_weight_g"]["value"]["max"] == 2600          # unbound: today's heaviest


NIKE = [["품명및모델명 / 나이키골프스포츠 라이트 경량 스탠드백 CV1304", "소재 / 폴리에스터 100%",       # 10121431552
         "사이즈 / L12.6 X W10.63 X H36.22 INCHES", "무게 / 2.01 kg"],
        ["Product Info", "제품정보", "상세스펙", "모델 / 나이키에어맥스라이트GB스탠드백",
         "색상 / 블랙/화이트, 레드/화이트, 네이비/화이트(택7)", "사이즈 / 가로30×세로26 ×높이88cm(후드포함124cm)", "무게 / 2.3kg"]]


def test_bound_by_model_words_and_the_title_model():
    options = ["블랙", "카키", "에어맥스 블랙/화이트", "에어맥스 레드/화이트", "에어맥스 네이비/화이트"]
    got = D.bind_weights(D.read_rows(NIKE, None, None, own_g=OWN_G), [[o] for o in options],
                         "나이키 골프 캐디백 스포츠 라이트 투어 경량 스탠드백", BAND)
    assert per(got) == [(2010, "title_model")] * 2 + [(2300, "label_above")] * 3
    assert got[2]["label"].startswith("색상 / 블랙/화이트") and got[0]["confidence"] == 4
    # no title words in the left weight's label: nothing fills 블랙 and 카키
    got = D.bind_weights(D.read_rows(NIKE, None, None, own_g=OWN_G), [[o] for o in options], "경량 스탠드백", BAND)
    assert per(got)[:2] == [(None, "unbound")] * 2


WINWIN = [  # 10046033303: each weight 8 rows under its English heading
    ["Arranged and finished in a bag full of happiness.", "AOL", "winwinstyle.com", "WINWIN MULTI ICON CAMO",
     "LIGHT WEIGHT STAND BAG", "소재 / 폴리에스테르", "디자인 / 원원로고패턴&에나멜스마일빅로고", "크 / 기 / 9인치", "무 / 게 / 2.5 Kg"],
    ["loin / Win Uin", "STA", "WINWIN", "WINWIN SMILE NEON", "LIGHT WEIGHT STAND BAG", "소재 / 폴리에스테르",
     "디자인 / 것버디 카모 패턴&에나멜과자수", "크 / 9인치", "무 / 게 / 3Kg"],
    ["F / FIGHT!", "GO", "4FIGHT!", "GO FIGHT! / NEON", "LIGHT WEIGHT STAND BAG", "소 / 재 / 폴리에스테르",
     "디자인 / 것버디 카모 패턴&에나멜과 자수", "크 / 기 / 9인치", "무 / 게 / 2.9Kg"],
    ["AOO", "GETX", "BIRDIET'", "GET BIRDIE! CAMO", "MULTI COLOR STAND BAG", "소 / 재 / 폴리에스테르",
     "디자인 / 것버디 카모 패턴&에나멜과 자수", "크 / 기 / 9인치", "무 / 게 / 3Kg"]]


def test_bound_by_transliteration():
    options = ["멀티 아이콘 카모 (CB-137)", "스마일 네온 (CB-124 YW)", "스마일 네온 (CB-122 BK)", "고파이트 네온 (CB-127)",
               "겟버디 카모 (CB-134 PK)", "겟버디 카모 (CB-135 OR)", "겟버디 카모 (CB-136 BL)"]
    got = per(bind(WINWIN, options))
    assert got == [(2500, "label_above"), (3000, "label_above"), (3000, "label_above"), (2900, "label_above")] + \
        [(3000, "label_above")] * 3
    assert D.names_value("고파이트 네온 (CB-127)", "GO FIGHT! / NEON") == "translit"


def test_bound_by_a_model_code_in_a_rows_segments():
    """12952984359 (YONEX junior, 50002787: no own_box): "무게: (J135)1.8kg, / ,(j120)1.7kg"."""
    options = ["블루 J135", "블루 J120", "화이트(핑크) J135", "화이트(핑크) J120", "(좌용) 블루 J135"]
    got = bind([["무게: (J135)1.8kg, / ,(j120)1.7kg"]], options, band=(150, 8000), own_g=None)
    assert per(got) == [(1800, "same_row"), (1700, "same_row"), (1800, "same_row"), (1700, "same_row"),
                        (1800, "same_row")]


def test_a_label_after_its_weight_takes_the_text_after_the_value():
    """2026-11-27, the review of the binding: "무게 / 2.5kg 블랙 / 2.3kg 화이트" gave 블랙 the 2.3 kg (the text before)."""
    assert per(bind([["무게 / 2.5kg 블랙 / 2.3kg 화이트"]], ["블랙", "화이트"])) == [(2500, "same_row"), (2300, "same_row")]


def test_a_row_naming_words_before_and_after_its_weights_gives_one_fact():
    """Both readings name words ("블랙 2.5kg / 화이트 2.3kg 네이비"): no segments, the heaviest alone."""
    facts = D.read_rows([["무게 / 블랙 2.5kg / 화이트 2.3kg 네이비"]], None, None, own_g=OWN_G)
    assert [(f["g"], "segment" in f) for f in facts["product_weights"]] == [(2500, False)]


def test_a_comparison_row_binds_the_old_model_known_limit():
    """A known limit (the docstring's "Known limits", 2026-11-27): "(기존 블랙 모델 2.8kg)" names the old model, yet 블랙
    takes its 2.8 kg and the rest the row's other value. A change that reads it right changes this pin."""
    assert per(bind([["무게 / 2.3kg (기존 블랙 모델 2.8kg)"]], ["블랙", "화이트"])) == \
        [(2800, "same_row"), (2300, "row_default")]


def test_bound_to_the_model_its_colour_list_belongs_to():
    """11012444977 (Keiro): "네이비 / 블랙 / 그레이" is the 7분할 bag's list (no 14분할 네이비 or 그레이): 블랙 there is
    the 7분할's; the 14분할 bags keep image 3's 2.4 kg as the other of two models."""
    images = [["무게:2.4kg"], ["경량 7분할 골프백", "제품정보", "—30cm— / —33cm—", "네이비 / 블랙 / 그레이",
                              "•무게:2kg / ·소재:나일론"]]
    options = ["14분할 블랙", "14분할 블랙화이트", "14분할 블랙레드", "7분할 블랙", "7분할 그레이", "7분할 네이비"]
    assert per(bind(images, options)) == [(2400, "two_models")] * 3 + [(2000, "label_above")] * 3


def test_a_spec_header_ends_a_label():
    """6817963449 (Kolon VWX): three "상세스펙" blocks in one image; without the stop each label held the model above."""
    rows = ["상세스펙", "모델명 / VWX토고(TOGO)스탠드백", "크기 / 9.0인/2.5kg/6구", "색상 / 크림,엘로우,민트,퍼플",
            "재질 / POLY URETHANE", "상세스펙", "모델명 / VWX스포티(SPORTY)스텐드백", "크기 / 9.0인치 /2.5kg/6구",
            "색상 / 화이트카모, 블랙카모, 민트&화이트, 블랙&레드", "POLY URETHANE + THERMOPLASTIC POLY URETHANE",
            "재질 / (화이트카모,블랙카모)", "POLY URETHANE(민트&화이트, 블랙&레드)", "상세스펙", "모델명 / VWX시그니처(SIGNATURE)스탠드백",
            "크기 / 9.0인치/2.3kg/6구"]
    options = ["토고 퍼플", "토고 옐로우", "스포티 화이트카모", "스포티 블랙레드", "시그니처 레인보우카모"]
    assert per(bind([rows], options)) == [(2500, "label_above")] * 4 + [(2300, "label_above")]
    assert D.read_rows([rows], None, None, own_g=OWN_G)["product_weights"][2]["label"][0] == "상세스펙"


PXG_FILLER = ["-맞춤형 몰드 베이스", "-패딩 처리된 등판", "-외부 펜 슬롯", "-단열 물병 주머니", "-극세사 라인 귀중품 포켓",
              "-외부 우산 보관", "-스냅온 레인후드", "- 35\" H x 9\" W x 12\" D"]


def test_bound_by_an_images_heading_and_the_rest_unbound():
    """7223000254 (PXG): the Fairway Camo bag's "-무게:4.6파운드" under its image's heading "3.페어웨이 카모 / 캐리
    스탠드백", the Hybrid's "-무게3.7kg" under "4. / PXG / 하이브리드"; the Carry and Jacquard bags (4 models: no
    elimination) keep the heaviest."""
    images = [["7 x 9", "3.페어웨이 카모", "캐리 스탠드백", "FAIRWAY / CAMO", "CARRY . / STAND / BAG", "x"] + PXG_FILLER
              + ["-무게:4.6파운드(캐리 스트랩 포함)"],
              ["PXT", "4. / PXG / 하이브리드", "스탠드백", "HYBRID / STAND / BAG", "1.블랙&화이트", "x"] + PXG_FILLER
              + ["-무게3.7kg"]]
    options = ["PXG 골프백 경량 캐리 스탠드백 / 블랙&화이트", "PXG 골프백 경량 캐리 스탠드백 / 블랙",
               "자카드 우븐 페어웨이 카모 스탠드백 / 블랙", "페어웨이 카모 캐리 스탠드백 / 블랙",
               "페어웨이 카모 캐리 스탠드백 / 그레이 카모", "하이브리드 스탠드백 / 블랙&화이트", "하이브리드 스탠드백 / 블랙"]
    got = bind(images, options)
    assert per(got) == [(None, "unbound")] * 3 + [(2087, "image_heading")] * 2 + [(3700, "image_heading")] * 2
    assert got[3]["confidence"] == 3


@pytest.mark.parametrize("images, options", [
    ([[">> / PGM충격방지방수 / 골프백(블랙레드)", "컬러:블랙레드", "중량:3.94kg"]], ["블랙 레드", "블랙 그레이"]),   # 11308744141
    ([["색상 / 블랙, 화이트", "무게 / 2.3kg"], ["무게 / 2.5kg"]], ["블랙", "화이트"]),     # a list naming every variant
    ([["블랙", "무게 / 2.3kg"], ["블랙", "무게 / 2.6kg"]], ["블랙", "화이트"]),            # a conflict, nothing else
    ([["WINWIN LUCKY BUG", "LGHTWEIGHT STAND BAG", "소 재폴리에스테르100%", "크기9인치", "무게2.4Kg"],     # 5941086854:
      ["for fashionable golfers.", "WINWIN FLOWER", "LIGHT WEIGHT STAND BAG", "무게 / 2.5Kg"]],       # BL in fashionaBLe
     ["CB-103 ROSE", "CB-105 NV", "CB-947 BL", "CB-962 WH"]),
    (PGM, ["블랙 그레이"]),                                                                 # a single variant
    ([["Model Size", "Height: / 173cm", "Weight : 52kg"], ["Model Size", "Height: 165cm", "Weight:47kg"]],
     ["아이보리", "블랙"]),                                         # 13756252058: the model's body weight
])
def test_nothing_bound(images, options):
    facts = D.read_rows(images, None, None, own_g=OWN_G)
    assert D.bind_weights(facts, [[o] for o in options], "경량 스탠드백", None) is None


def test_a_conflict_keeps_the_heaviest():
    got = bind([["블랙", "무게 / 2.3kg"], ["블랙", "무게 / 2.6kg"], ["화이트", "무게 / 2.0kg"]], ["블랙", "화이트", "네이비"])
    assert per(got) == [(None, "conflict"), (2000, "label_above"), (None, "unbound")]


@pytest.mark.parametrize("hangul, latin", [
    ("멀티 아이콘 카모", "MULTI ICON CAMO"), ("고파이트 네온", "GO FIGHT! NEON"), ("겟버디 카모", "GET BIRDIE! CAMO"),
    ("스마일 네온", "SMILE NEON")])
def test_consonant_skeletons_meet(hangul, latin):
    assert len(D.hskel(hangul)) >= 4 and D.hskel(hangul) in D.lskel(latin)
    assert D.names_value(hangul, latin) == "translit"


@pytest.mark.parametrize("hangul, latin, skeletons", [
    ("카모", "COME", ("KM", "KM")),                  # under 4 consonants: never
    ("에어맥스", "AIR MAX", ("MKS", "MKS")),          # 3: the Nike and Titleist models bind by their Hangul text
    ("플레이어스", "PLAYERS", ("PLLS", "PLS")),        # Korean doubles the l (플레): no meeting
])
def test_a_short_or_unlike_skeleton_never_matches(hangul, latin, skeletons):
    assert (D.hskel(hangul), D.lskel(latin)) == skeletons and D.names_value(hangul, latin) is None


def test_a_row_of_two_weights_gives_one_fact_each():
    facts = D.read_rows([["무게 / 약 3.8kg (DXR Black 약 3.4kg)"]], None, None, own_g=OWN_G)
    assert [(f["g"], f["segment"]) for f in facts["product_weights"]] == [(3800, "무게 / 약 "), (3400, " (DXR Black 약 ")]
    assert D.guess(facts)["product_weight_g"]["value"]["max"] == 3800           # nothing bound: the heaviest, as before
    facts = D.read_rows([["중량:약1.7kg / 중량:약1.8kg"]])                         # no block: the same (PING Prodi G)
    assert [f["g"] for f in facts["product_weights"]] == [1700, 1800] and D.guess(facts)["product_weight_g"][
        "value"]["max"] == 1800
    facts = D.read_rows([["사이즈 / 2.3kg 대비 0.9kg 가벼운"]], None, None, own_g=OWN_G)   # the difference: no fact
    assert [(f["g"], "segment" in f) for f in facts["product_weights"]] == [(2300, False)]


# ---- a pair of shoes (2026-11-27, golf shoes 50001740: the review of 223 live shoes; the row's `pair_of`) ---------
PAIR = next(r for r in load_table()["rows"] if r["category_id"] == "50001740")["pair_of"]


def test_the_shoe_rows_pair_of_block():
    """The 50001740 row's block: one shoe 200-500 g, a pair 600-1100 g, a 500 g carton; a block not whole is refused."""
    D.check_pair_of(PAIR)
    assert (PAIR["item"], PAIR["carton_g"], PAIR["one_g"], PAIR["pair_g"]) == ("shoe", 500, [200, 500], [600, 1100])
    for bad in ({**PAIR, "carton_g": 0}, {k: v for k, v in PAIR.items() if k != "basis"}, {**PAIR, "one_g": [200, 700]},
                {**PAIR, "box": 1}):
        with pytest.raises(ValueError, match="pair_of"):
            D.check_pair_of(bad)


@pytest.mark.parametrize("images, typed, pair, confidence", [
    ([], ["무게 : 약 425g(한쪽발 25.5cm)"], 850, 5),                          # adidas 10608981549 (P1)
    ([], ["● 무게 : 470g (27.5cm 외발)"], 940, 5),                            # New Balance 13651508341
    ([], ["※ 중량은 25.0cm 한쪽 기준 약 325g이며, 사이즈에 따라 차이가 발생할 수 있습니다."], 650, 5),   # 13765972613 (P2)
    ([], ["25.5cm 기준 중량 : 약 430g"], 860, 4),                             # 13559414510: no word, by its value
    ([[("무게 / WEIGHT / 260기준/396(g)", 0.99)]], [], 792, 4),               # 11027563718 (P3)
    ([[("중량 / 269~296g (사이즈별차이가 있습니다.)", 0.96)]], [], 565, 4),       # 11573797493: a range's middle
    ([[("* 무게 (1쪽 기준): 약 330g (260mm기준)", 0.912)]], [], 660, 4),        # 5114581014 (P4)
    ([[("중량(한쪽발) / 약 420g(25.5cm)", 0.95)]], [], 840, 4),                # 13741240466
    ([[("소재 / 제품무게(260기준) / 제조사 / 제조국", 0.95),                       # 4873054855 (P5): a pair by value
       ("폴리에스터/합성가죽 / 738 g / FOURSENSE / CHINA", 0.935)]], [], 738, 4),
    ([[("소재 / 제품무게 (260한결레 기준) / 제조사 / 제조국", 0.95),                  # 5048576222: OCR's 한결레
       ("천연가죽+인조가죽 / 726 g / EVERLAST / 대한민국", 0.921)]], [], 726, 4),
    ([[("사이즈(mm) / 발볼 / 굽높이 / 전체높이 / 전체길이 / 무게", 0.99),              # 7336604566
       ("300mm기준 / 11.2cm / 3.2cm / 11.2cm / 33.2cm / 440g", 0.993)]], [], 880, 4),
    ([[("280g / 35mm / 95mm", 0.913), ("한쪽당무게 / 굽높이 / 발볼넓이", 0.95)]], [], 560, 4),   # PAYNTR 10795776210 (P6)
    ([], ["【중량】", "약 385g (한쪽, 25.5cm 기준)"], 770, 5),                    # 11677620543 (P7)
    ([[("치수 / 실측(240) 사이즈(cm)-급높이3.5 중량292g", 0.97)]], [], 584, 4),   # Descente 12153299165 (P8)
    ([[("치수 / 220~250mm/중량약220g", 0.95)]], [], 440, 4),                  # FootJoy 2533527296
    ([], ["무게 : 약 616.8g"], 617, 4),                                        # 7905293156: a pair by its value
    ([], ["중량: 800g 내외"], 800, 4),                                         # 9172681706: an approximation's word
    ([], ["무게 : 약 425g 내외 (한쪽)"], 850, 5),
    ([[("무게 / 약 425g(한쪽발) 오차가 있을 수 있습니다", 0.95)]], [], 850, 4),
    ([], ["무게 : 1,020g (한켤레)"], 1020, 5),                                   # a pair's four digits
    ([], ["중량 1020g"], 1020, 4),
])
def test_a_shoes_stated_weight_is_the_pairs(images, typed, pair, confidence):
    got = D.pair_weight(images, typed, PAIR)
    assert (got["g"], got["confidence"]) == (pair, confidence)


def test_the_servers_weight_rows_are_read_as_typed_lines():
    # 10650252456: the notice's "중량: 255mm / 약425g (1pcs)" is in no typed line; a server quote over lines
    got = D.pair_weight([], [], PAIR, ["중량: 255mm / 약425g (1pcs)", "리페티터 기술\r\n\r\n무게: 329.2g\r\n\r\n상품 색상"])
    assert (got["g"], got["how"], got["from"]) == (850, "stated weight, one shoe x2", D.TYPED)
    got = D.pair_weight([], ["함께 구매하면 좋은 상품"], PAIR, ["중량: 860 g"])     # a typed cross-sell cuts its block only
    assert (got["g"], got["how"]) == (860, "stated weight, a pair (by its value)")


def test_the_heaviest_pair_of_two_reference_sizes():
    # 10072588490: "무게 / 240기준/285(g)" and "WEIGHT / 260기준/318(g)": no scaling by size, the heavier pair
    assert D.pair_weight([[("무게 / 240기준/285(g)", 0.95), ("WEIGHT / 260기준/318(g)", 0.95)]], [], PAIR)["g"] == 636


@pytest.mark.parametrize("images, typed", [
    ([], ["(일반 깔창 약 21g / 라텍스 깔창 약 58g)"]),                           # 8752851422: insoles
    ([], ["인솔 무게 : 약 58g"]),
    ([[("125g 초미니사이즈,포켓 속나만의캐디", 0.98)]], []),                       # 6520680652: a rangefinder ad
    ([[("가볍고 튼튼한 태니스 타켓 255g 만족합니다", 0.97)]], []),                    # 12670513142: a review, no label
    ([[("775", 0.99)]], []),                                                # 5114581014: a scale photo
    ([[("3809 / 30mm / 100mm", 0.895), ("한쪽당무게 / 굽높이 / 발볼넓이", 0.95)]], []),  # 11630957847: under NUMBER_CONF
    ([[("소재 / 제품무게 (260한컬레기준) / 제조사 / 제조국", 0.95),                     # 4978188842: the value row 0.824
       ("Synthetic Leather / 720 g / KIMYOUNGJOO / CHINA", 0.824)]], []),
    ([], ["제품 사양: 약 300g 이하 (25.0cm 단일화 기준)"]),                        # 12415931375: an upper bound
    ([], ["중량 / 250~320g"]),                                                # a range wider than 15 %
    ([], ["무게 : 약 550g"]),                                                 # between one shoe and a pair
    ([], ["무게 : 약 650g (한쪽발)"]),                                         # one shoe out of its band
    ([], ["무게 : 약 350g (한켤레 기준)"]),                                      # a pair out of its band
    ([[("매우 가벼운 무게를 자랑합니다. 500g대인 보통 골프화와 비교했을 때", 0.97)]], []),   # 11886292855: prose
    ([[("사이즈/중량 / 230,235,240,245,250,255,260,265,270,275,280 /500g미|만", 0.958)]], []),   # 5959162459
    ([], ["슈즈백 무게 : 약 300g"]),                                            # a shoe bag's
    ([], ["무게감 / 가벼움 / 보통 / 무거움"]),                                     # 8752851422: a feel scale
    ([], ["다른 상품으로 교환 / 함께 구매하면 좋은 상품", "무게 : 약 425g(한쪽발 25.5cm)"]),   # a cross-sell block's
    ([], ["WEIGHT", "기존 모델 450g", "신모델 330g"]),                          # a comparison chart under a bare label
    ([], ["무게", "타사 제품 대비 30% 가벼운 330g"]),
    ([], ["무게 : 약 300g 내외 이하"]),                                          # the bound still skips
    ([], ["무게 : 0.85kg"]),                                                   # kg: not read (PACKAGE.md)
    ([], ["무게 : 1200g"]),                                                    # four digits over pair_g
])
def test_not_a_shoes_weight(images, typed):
    assert D.pair_weight(images, typed, PAIR) is None


def test_the_pair_goes_into_the_package_with_its_carton():
    """The pair (facts["pair"]) is the product's weight, its other stated weights not; the package the pair + 500 g."""
    facts = {**D.read_rows([["무게 / 1.2kg"]]), "product_weights": [],
             "pair": D.pair_weight([], ["무게 : 약 425g(한쪽발 25.5cm)"], PAIR)}
    fields = {name: {"central": c, "source": "category_default"} for name, c in
              zip(D.FIELDS, (800, 1300, 340, 230, 130))}
    out, taken = D.package_for(fields, facts, None, None, None, None, None, pair=PAIR)
    product, package = out["product_weight_g"], out["package_weight_g"]
    assert (product["value"]["max"], product["confidence"], product["how"], product["from"]) == \
        (850, 5, "stated weight, one shoe x2", D.TYPED)
    assert (package["value"]["max"], package["source"], package["how"]) == (1350, D.COMPOSED, "product weight + carton")
    assert [p["value"] for p in package["parts"]] == [850, 500] and taken == ["product_weight_g", "package_weight_g"]
    assert out["package_length_mm"]["source"] == "category_default"
    facts["pair"] = None                                      # none read: the defaults stay
    assert D.package_for(fields, facts, None, None, None, None, None, pair=PAIR) == (fields, [])


# ---- a travel cover's own weight (OWN_ITEM, 2026-11-28, Golf Travel Covers 50002793, the pilot of 30) -------------
# RapidOCR rows of the real listings as read (scripts/output/shops/fairwardgolf/description_images/<id>.json)
COVER = D.OWN_ITEM["50002793"]


def test_the_covers_band_is_its_rows_plausible_weight():
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50002793")
    band = row["plausible"]["product_weight_g"]
    assert COVER == (band["min"], band["max"])


@pytest.mark.parametrize("rows, grams", [
    (["•색상:카키/네이비", "사이즈:약W31xH127×D20cm", "무게:약624g"], 624),            # 8311105370: the colon form
    (["컬러 / 콤비(레드&블루),레드,블루,블랙", "중량 / 640g"], 640),                    # 11178849743
    (["사이즈 / 50cm(W) × 130cm(H)", "무 / 게 / 775g"], 775),                         # 10655682668: the label split
    (["브랜드: / 루체골프 / 크기:가로50cm×세로23cm×높이130cm", "제조사: / (주)케이리딩스 / 중량:403g"], 403),
                                                                                    # 4729754555: a later cell
    (["접었을때 사이즈", "33cm(가로) x 26.5cm(세로)", "항공커버 중량", "910g (±0.3g)"], 910),   # 10613233219
    (["Details", "•55.9cm(W) × 132.1cm(H)", "0.6kg", "3가지색상"], 600),               # 5034331094: a spec header
    (["사이즈 / 가로50×세로129×폭25cm/870g"], 870),                                    # 10337628864: after the size
    (["테크스킨 경량 트레블 항공커버 / 132.5cm x 47cm x 22cm/950g / 핑크,네온그린,네온오렌지"], 950),   # 12736316938
    (["무게감을 최소화 하기 위해 초경량(520g)으로 가볍지만 견고하게 제작하였고"], 520),        # 9440018039
    (["제품명 / 맥컬티 포에버 뉴 항공커버", "무 게 약1kg (±20g)"], 1000),                 # 13156779017: 무 게 spaced
])
def test_a_covers_own_weight(rows, grams):
    facts = D.read_rows([rows], None, None, own_item_g=COVER)
    assert {f["g"] for f in facts["product_weights"]} == {grams}
    if grams != 1000:                         # "무 게 약1kg" is a kg on a 무게 row: the core's in any category
        assert D.read_rows([rows])["product_weights"] == []           # without the band: as before


@pytest.mark.parametrize("rows", [
    ["√ / 가벼운무게감으로투어시에부담이덜합니다"],                 # a word, no value
    ["국내산방수원단 / 가벼운중량"],                               # 8311105370: 중량 inside a word
    ["비행기 탑승시 예민한 무게제한으로부터"],
    ["• / 크기/중량 / FREE(가로26 X 세로 27cm)/ 약24g"],            # a mask on the same page: under the band
    ["원단 / 중량 / 180g/㎡"],                                    # a fabric's weight
    ["무게 / 기존 대비 200g 가벼워진"],                             # a difference
    ["무게 / 200g 가벼워진"],
    ["기존 모델 대비 초경량(300g)"],                                # a comparison
    ["Details", "•55.9cm(W)", "3가지색상", "골프백 수납", "0.6kg"],   # a value more than 3 rows under the header
    ["910g (±0.3g)"],                                           # a value alone with no label nor header above
    ["약0.8kg / 약1kg / 약1.1kg"],                                # 13156779017: the models' comparison table
    ["보스턴백 / 무게 / 1.2kg"],                                   # an add-on Boston bag's (OTHER_ITEMS)
    ["보스턴백 중량", "1.2kg"],                                    # its label row above the value
    ["보스턴백", "무게 / 1.2kg"],                                  # the core's kg row under its name (review 2026-11-28)
    ["무게 / 1.2kg (보스턴백)"],                                   # the name after the value
    ["보스턴백", "Details", "•55.9cm(W)", "0.6kg"],                 # the name 3 rows above a value under a header
    ["보스턴백 사양", "중량", "800g"],                               # the name above the label row
])
def test_not_a_covers_own_weight(rows):
    facts = D.read_rows([rows], None, None, own_item_g=COVER, other_item=D.OTHER_ITEMS["50002793"])
    assert facts["product_weights"] == []


def test_a_covers_own_pouch_is_its_own():
    """9440018039: the pouch the cover folds into is the cover's; the stand bags' words would drop its size."""
    rows = ["항공커버파우치사이즈:30cm(세로)x20cm(가로)x5cm(폭)"]
    facts = D.read_rows([rows], None, None, own_item_g=COVER, other_item=D.OTHER_ITEMS["50002793"])
    assert [f["mm"] for f in facts["product_sizes"]] == [[300, 200, 50]]
    facts = D.read_rows([rows], None, None, own_item_g=COVER, other_item=D.OTHER_ITEMS["50002791"])
    assert facts["product_sizes"] == []


def test_a_covers_weight_replaces_the_default():
    """10613233219: the stated 910 g in place of the soft cover's default 550 g; the package is not this reader's."""
    facts = D.read_rows([["항공커버 중량", "910g (±0.3g)"]], None, None, own_item_g=COVER)
    fields = {name: {"central": c, "source": "category_default"} for name, c in
              zip(D.FIELDS, (550, 850, 380, 280, 80))}
    out, taken = D.package_for(fields, facts, None, None, {"product_weight_g": {"min": 300, "max": 6000}})
    assert (out["product_weight_g"]["value"]["max"], out["product_weight_g"]["source"]) == (910, D.SOURCE)
    assert taken == ["product_weight_g"] and out["package_length_mm"]["source"] == "category_default"


# ---- a folded garment's box (the review of 2026-11-28): another product's packed weight on a top's page -----------
GARMENT_BOXED = ("50002797", "50002798", "50002799", "50002796", "50002802", "50002801")


def _ball_box_lines() -> list[str]:
    """13762280030 (50002796, a long-sleeve top): its typed description with the cross-sold golf balls' notice."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "collected", "13762280030.json")
    with open(path, encoding="utf-8") as f:
        text = json.load(f)["details"]["description"]["text"]
    return [t.strip() for t in text.split("\n") if t.strip()]


@pytest.mark.parametrize("category_id", GARMENT_BOXED)
def test_a_golf_ball_box_is_no_folded_garments_package(category_id):
    """"크기: 패키지: W21 x L15 x H10cm, 1.4kg" (24 Kirkland balls under '합배송이 가능한 추가 구매 상품'): 1400 g is
    above every garment row's band (its max the insulated kind's high, 1350 g), so the default stays; it passed
    far_above_today once the tops' central rose to 500 g (3 x 500 = 1500, table version 28)."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == category_id)
    facts = D.read_rows([], None, _ball_box_lines())
    assert [f["g"] for f in facts["packed_weights"]] == [1400]
    fields = {name: {"central": row["fields"][name]["central"], "source": "category_default"} for name in D.FIELDS}
    out, taken = D.package_for(fields, facts, None, None, row.get("plausible"), None, None)
    assert "package_weight_g" not in taken and "value" not in out["package_weight_g"]
    assert out["package_weight_g"]["compared"]["rejected"] == "implausible_for_category"


@pytest.mark.parametrize("category_id", GARMENT_BOXED)
def test_a_garment_rows_band_holds_its_heaviest_box(category_id):
    """The band's max is the heaviest box the row itself prices, its insulated kind's high: a padded garment's
    stated 1350 g box is taken."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == category_id)
    highs = [row["fields"]["package_weight_g"]["high"]] + [k["fields"]["package_weight_g"]["high"]
                                                            for k in row.get("kinds") or []]
    assert row["plausible"]["package_weight_g"] == {"min": 300, "max": max(highs)} and max(highs) == 1350


# ---- candles, one piece (50003353, Choux Candles; the owner 2026-12-06: the piece's weight is the source of its sets)
CANDLE_FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "candle_ocr")   # sidecars of
# the candles read by a click (no collected line yet: kept apart from fixtures/description_images)


def candle(product_id):
    """The real sidecar of a candle read by a click (probe chouxcandles-christmas-20261206), with its confidences."""
    from description_images import image_rows
    with open(os.path.join(CANDLE_FIXTURES, f"{product_id}.json"), encoding="utf-8") as f:
        return D.read_rows(image_rows(json.load(f), with_conf=True), piece_g=D.PIECE_G["50003353"])


@pytest.mark.parametrize("product_id, grams, row", [
    ("12641124305", 80, "무게-80g"),                                    # Yeseoldam tree
    ("4508672223", 1000, None),                                         # Candle Department 1000 g jar
    ("4745663574", 53, "용량 / 약53g"),                                  # Pepe Mood taper
    ("5224132664", 45, "S size 45g / 폭5.5cm높이8cm / 30min"),            # Ohzeti small tree
    ("5569649053", 600, None),                                          # Lumie pillar
    ("7053390012", 1000, None),                                         # Ein.D jar
    ("7460229681", 150, "150g / 폭5cm / 높이9.5cm / 3h"),                 # Ohzeti snowman
    ("8581360018", 351, "Weight / 351 / 8"),                            # Vermeer Pearl: the serif "g" read "8"
    ("8581326666", 460, "Weight / 460 / 8"),                            # Vermeer Coral (row conf 0.568)
])
def test_a_candles_own_weight_is_read_from_its_images(product_id, grams, row):
    facts = candle(product_id)
    assert D.distinct_weights(facts) == [grams]
    assert values(D.guess(facts))["product_weight_g"] == grams
    if row:
        assert row in [f["quote"] for f in facts["product_weights"]]


def test_a_colour_list_on_the_page_is_no_set_and_no_weight():
    """Honey Flamingo 10525455038 (2026-12-10, the Sculptural 100 review; a title "4컬러", no option): the piece's
    200 g from "중량200g,높이 215x넓이97 (mm)"; its "4COLORS" row and the four colour-scent rows ("DEEP GREEN-MYSTIC
    DUSK ...") weigh nothing and count no set (the product is held choice_in_text_only in transform)."""
    facts = candle("10525455038")
    assert D.distinct_weights(facts) == [200]
    assert "중량200g,높이 215x넓이97 (mm)" in [f["quote"] for f in facts["product_weights"]]
    assert values(D.guess(D.one_piece_weight(facts)))["product_weight_g"] == 200
    assert not any(v for k, v in facts.items() if k != "product_weights")          # no set, count, box or vessel
    rows = candle_rows("10525455038")
    colours = [r for r in rows if r == "4COLORS" or r.startswith(("DEEP GREEN-", "IVORY-", "GOLDEN-", "BROWN-"))]
    assert len(colours) == 5
    assert D.set_parts(rows, D.PIECE_G["50003353"]) == {"tables": [], "each": []}
    assert D.read_rows([colours], piece_g=D.PIECE_G["50003353"])["product_weights"] == []


@pytest.mark.parametrize("product_id, many", [
    ("9455177194", True),       # a set's figures, "SIZE 5.5cm X 8cm X 5.5cm/110g" ... /45g: parts, never the set
    ("6016596545", True),       # its two minis "5cm X 5cm /55g", "6cm X 8.5cm /45g"
    ("8581331332", True),       # "Weight / 425/518 g": two pillars
    ("7738693152", False),      # "용량 / 60g / 220g / 600g" (the brand's sizes), "용량 / 60g x 2": read at 0.899 and
                                # 0.875, under NUMBER_CONF: no value (the notice's "60g x 2p" is the server's)
    ("5325038294", False),      # "VOLUME / 9.50z | 270g" read at 0.888 ("9.50z" for 9.5oz): no value
    ("4801251021", False),      # its shopping bags "12*22*6cm 18*23*9cm", the notice's "중량:상세페이지참고"
    ("6044778046", False), ("7522456471", False), ("7644215491", False), ("9441646283", False), ("5958752195", False),
])
def test_a_candle_page_of_several_weights_or_none_gives_no_piece_weight(product_id, many):
    """Several weights a page does not bind to the variants are parts or other products: the piece keeps its
    default (D.one_piece_weight); none read is none (the notice's "중량 1~1000g" range, a wick's 5mm)."""
    facts = candle(product_id)
    assert (len(D.distinct_weights(facts)) > 1) is many
    assert "product_weight_g" not in D.guess(D.one_piece_weight(facts))


def test_the_ohzeti_notice_range_and_a_label_weight_are_no_piece():
    rows = [["중량 1~1000g 제조년월 별도표기 제조원 및 제조국 오제티캔들,대한민국", "Marmalade / ET WT 0.95 02(27g)",
             "별도표기 중량:상세페이지참고 제조자,주소,연락처:시월향"]]
    assert D.read_rows(rows, piece_g=D.PIECE_G["50003353"])["product_weights"] == []


@pytest.mark.parametrize("product_id, box", [("6016596545", [170, 110, 70]), ("9455177194", [150, 150, 100])])
def test_a_box_size_in_english_is_the_package(product_id, box):
    """'BOX SIZE 17cm X 11cm X 7cm' (Dear my candle): the seller's box, any category (the core's packed words)."""
    facts = candle(product_id)
    assert facts["packed_boxes"][0]["mm"] == box
    assert [values(D.guess(facts))[n] for n in D.FIELDS[2:]] == box


# ---- a box under its "PACKAGE" label (2026-12-10, the Sculptural 100 review): Honey Flamingo's real sidecars -------

def candle_rows_conf(product_id):
    """The (row, confidence) of each image of a candle's real sidecar (fixtures/candle_ocr), every row."""
    from description_images import image_rows
    with open(os.path.join(CANDLE_FIXTURES, f"{product_id}.json"), encoding="utf-8") as f:
        return [[tuple(r) for r in rows] for rows in image_rows(json.load(f), with_conf=True)]


@pytest.mark.parametrize("product_id, box, quote", [
    ("8895581188", [138, 81, 40], "PACKAGE / 138  x 81  x 40 (mm)"),      # the 7-piece refill's box
    ("13762507811", [105, 105, 77], "PACKAGE / 105  x 105  x 77 (mm)"),
])
def test_a_box_under_its_package_label_is_the_package(product_id, box, quote):
    facts = candle(product_id)
    assert [(f["mm"], f["quote"]) for f in facts["packed_boxes"]] == [(box, quote)]
    got = D.guess(facts)
    assert [values(got)[n] for n in D.FIELDS[2:]] == box
    assert {got[n]["kind"] for n in D.FIELDS[2:]} == {"packed"}           # the shipment as sent: pack_of keeps it


def test_a_box_row_read_under_the_doubt_line_is_the_package_at_confidence_3():
    """The sibling 13762515233's box row is 13762507811's, read at 0.895 (under NUMBER_CONF, over BOX_CONF) under its
    "PACKAGE" read at 0.999: the package at confidence 3, not 4. Under BOX_CONF, or under a doubtful label, nothing;
    a sure box goes before a weak one, whatever their sides."""
    band = D.PIECE_G["50003353"]
    assert ("105  x 105  x 77 (mm)", 0.895) in [r for rows in candle_rows_conf("13762515233") for r in rows]
    facts = candle("13762515233")
    assert [(f["mm"], f["quote"], f.get("weak")) for f in facts["packed_boxes"]] == \
        [([105, 105, 77], "PACKAGE / 105  x 105  x 77 (mm)", True)]
    got = D.guess(facts)
    assert [values(got)[n] for n in D.FIELDS[2:]] == [105, 105, 77]
    assert {(got[n]["confidence"], got[n]["kind"]) for n in D.FIELDS[2:]} == {(3, "packed")}
    for rows in ([("PACKAGE", 0.999), ("105 x 105 x 77 (mm)", 0.84)], [("PACKAGE", 0.89), ("105 x 105 x 77 (mm)", 0.895)],
                 [("PACKAGE", 0.999), ("105 x 105 x 77", 0.895)]):
        assert D.read_rows([rows], piece_g=band)["packed_boxes"] == [], rows
    facts = D.read_rows([[("PACKAGE", 0.999), ("205 x 105 x 77 (mm)", 0.895)],
                         [("PACKAGE", 0.999), ("105 x 105 x 77 (mm)", 0.95)]], piece_g=band)
    assert values(D.guess(facts))["package_length_mm"] == 105                # the sure box, not the longer weak one
    assert D.read_rows([[("PACKAGE", 0.999), ("105 x 105 x 77 (mm)", 0.895)]])["packed_boxes"] == []   # golf: never


def test_a_package_label_over_anything_else_gives_no_box():
    """The same seller's "PACKAGE" over "기본패키지" (13762507811's image 3), a box row with no unit, a label with more
    words, golf (no PIECE_G)."""
    band = D.PIECE_G["50003353"]
    facts = candle("13762507811")
    assert [f["image"] for f in facts["packed_boxes"]] == [1]                # not image 3's "PACKAGE" / "기본패키지"
    for rows in (["PACKAGE", "138 x 81 x 40"], ["PACKAGE SIZE", "138 x 81 x 40 (mm)"],
                 ["PACKAGE", "기본패키지"], ["Weight", "138 x 81 x 40 (mm)"], ["PACKAGE", "케이스 138 x 81 x 40 (mm)"]):
        assert D.read_rows([rows], piece_g=band)["packed_boxes"] == [], rows
    assert D.read_rows([["PACKAGE", "138 x 81 x 40 (mm)"]])["packed_boxes"] == []          # golf: never
    assert D.read_rows([["PACKAGE", "13.8 x 8.1 x 4 (cm)"]], piece_g=band)["packed_boxes"][0]["mm"] == [138, 81, 40]
    assert "kind" not in D.guess(candle("6016596545"))["package_length_mm"]      # "BOX SIZE ...": as before


def test_anj_210g_in_a_styled_photo_is_no_weight():
    """AN.J 9359711957 (2026-12-10, the Sculptural 100 review, round 2): its "210g" (image 2) is the label of a
    Praeventia biscuit box in a styled photo ("raeventia" / "MINI BISCUITS" above it), not the wax tablet's (its
    [INFORMATION] block states colour, "6.5×8.4cm" and scent only): no weight is read; the piece keeps its default."""
    facts = candle("9359711957")
    assert D.distinct_weights(facts) == []
    assert "product_weight_g" not in D.guess(D.one_piece_weight(facts))
    rows = [r for rows in candle_rows_conf("9359711957") for r, _ in rows]
    assert "210g" in rows and "MINI BISCUITS" in rows[rows.index("210g") - 3:rows.index("210g")]


def test_a_weight_times_its_count_and_a_list_of_weights():
    assert [f["g"] for f in D.read_rows([["용량 / 60g x 2"]], piece_g=(20, 3000))["product_weights"]] == [120]
    assert D.distinct_weights(D.read_rows([["용량 / 60g / 220g / 600g"]], piece_g=(20, 3000))) == [60, 220, 600]
    assert D.distinct_weights(D.read_rows([["VOLUME / 9.5oz | 270g"]], piece_g=(20, 3000))) == [270]


def test_a_candle_weight_under_its_label_row():
    """A weight's label alone over its value (the Sculptural pilot, 2026-12-10): "Weight" over "320g 내외" (NOO
    416710467: 내외 after grams is no shipping rule), the table head "무게(g)" over "• 뽀글곰 ±155" (Raon Mood
    8483705288); a shipping rule "5kg내외:4만원" stays skipped."""
    def grams(rows):
        return [f["g"] for f in D.read_rows([rows], piece_g=D.PIECE_G["50003353"])["product_weights"]]
    assert grams([("Size", 0.9), ("85 x 85 x 100 mm", 0.97), ("Weight", 0.91), ("320g 내외", 0.99)]) == [320]
    assert grams(["사이즈(cm)", "• 뽀글곰 가로 6, 세로 7, 높이 10", "무게(g)", "• 뽀글곰 ±155"]) == [155]
    assert grams(["무게", "5kg내외:4만원"]) == []
    assert grams(["사이즈", "155"]) == []
    assert grams(["중량", "행운곰 / 약 50g", "행운부적 / 약 70g", "크기"]) == []     # a set's two parts (11282571442)


def test_a_weight_is_bound_by_the_name_nearest_it_not_by_a_list_above():
    """Allure Room 5939619006: "type(앉은곰, 누운곰, 빙하(...))" heads the first weight's label; each weight is the
    option its nearest name row names, the sets stay unbound."""
    lines = ["type(앉은곰, 누운곰, 빙하(핑크, 스카이블루, 라임))", "귀여운 북극곰 2종류", "앉은곰",
             "가로 : 4 cm 세로 : 4.3 cm 높이 : 6 cm", "중량 : 약 35g", "누운곰", "가로 : 4 cm 세로 : 8 cm 높이 : 3 cm",
             "중량 : 약 30g", "빙하캔들", "지름 :7.5cm 높이 : 7cm", "중량 : 85g"]
    facts = D.read_rows([], None, lines, piece_g=D.PIECE_G["50003353"])
    options = [[v, s] for v in ("앉은곰", "누운곰", "빙하(핑크)", "세트A") for s in ("끌로에", "일랑일랑")]
    got = [(o[0], b["g"]) for o, b in zip(options, D.bind_weights(facts, options, "북극곰 빙하캔들", (20, 3000)))]
    assert dict(got) == {"앉은곰": 35, "누운곰": 30, "빙하(핑크)": 85, "세트A": None}


def test_a_candle_weight_bare_under_its_size_row_and_after_a_name():
    """The Sculptural 100 review (2026-12-10): a weight with no unit under the size row ("Dimensions / 10 x 10 x 9 cm"
    over "Weight / 635", Vermeer 8581301025), a name before the weight ("마멋캔들 52g 폭3.5cm" 10865693947, no slash),
    a "Size:" row's sides before it (11678253813), a head "(±g)" (Pepe Mood 4251049694). Not a golf shaft's "중량 / 95"
    under no size row, a set's weight before its size, a range."""
    band = D.PIECE_G["50003353"]
    assert D._piece_grams("Weight / 635", band, "Dimensions / 10  x 10  x 9 cm") == [635]
    assert D._piece_grams("중량 / 95", band, "강도 / WEDGE FLEX") == []
    assert D._piece_grams("마멋캔들 52g 폭3.5cm", band) == [52]
    assert D._piece_grams("고양이캔들85g 폭5cm", band) == [85]
    assert D._piece_grams("150g / 폭5cm / 높이9.5cm", band) == [150]
    assert D._piece_grams("Size:±밑지름위6.5아래5*높이8/125g", band) == [125]
    assert D._piece_grams("66", band, "캔들 중량 (±g)") == [66]
    assert D._piece_grams("세트 300g 폭8cm", band) == [] and D._piece_grams("SET 300g 높이8", band) == []
    assert D._piece_grams("Size: 10x10cm / 2개 / 150g", band) == [] and D._piece_grams("중량 1~1000g", band) == []


def test_a_vermeer_weight_whose_serif_g_reads_8():
    """The Sculptural 100 review (2026-12-10): Vermeer's serif "g" is a cell of its own read as "8" ("Weight / 351 / 8"
    under "Dimensions / 9 x 12 cm", 8581360018; "Weight / 460 / 8", 8581326666), the row's confidence that weak "8"
    (0.781, 0.568). That shape alone, under a size row, passes the confidence gate; any other weak row still gives
    nothing; not under a name, not a golf shaft's "중량 / 95 / 8", not two digits."""
    band = D.PIECE_G["50003353"]
    size = "Dimensions / 9 x 12 cm"
    assert D._piece_grams("Weight / 351 / 8", band, size) == [351]
    assert D._piece_grams("Weight / 351 / 8", band, "Pearl") == []
    assert D._piece_grams("중량 / 95 / 8", band, size) == []
    assert D._piece_grams("Weight / 35 / 8", band, size) == []
    assert D._piece_grams("Weight / 351 / 9", band, size) == []
    weak = D.read_rows([[("Coral", 1.0), (size, 0.889), ("Weight / 460 / 8", 0.568)]], piece_g=band)
    assert [(f["g"], f["quote"]) for f in weak["product_weights"]] == [(460, "Weight / 460 / 8")]
    assert D.read_rows([[(size, 0.889), ("Weight / 635", 0.6)]], piece_g=band)["product_weights"] == []
    assert D.read_rows([[(size, 0.889), ("Weight / 460 / 8", 0.568)]])["product_weights"] == []    # no PIECE_G
    for pid, g in (("8581360018", 351), ("8581326666", 460)):
        facts = candle(pid)
        assert [(f["image"], f["g"]) for f in facts["product_weights"]] == [(16, g)]


def test_a_candles_row_takes_a_stated_weight_up_to_its_own_ratio():
    """50003353's plausible product_weight_g max_ratio 5 (2026-12-10): Vermeer's 603 g rose over the 140 g default is
    taken (3x refused it); 750 g still refused; a row without the key keeps MAX_RATIO."""
    candles = next(r for r in load_table()["rows"] if r["category_id"] == "50003353")
    default = {"central": 140, "low": 80, "high": 250, "source": "category_default"}
    fields = {"product_weight_g": dict(default)}

    def stated(g):
        return {"product_weight_g": {"value": {"min": g, "max": g}, "source": "description_image", "confidence": 4}}
    out, taken = D.merge_fields(fields, stated(603), candles["plausible"])
    assert taken == ["product_weight_g"] and out["product_weight_g"]["value"]["max"] == 603
    out, taken = D.merge_fields(fields, stated(750), candles["plausible"])
    assert not taken and out["product_weight_g"]["compared"]["rejected"] == "far_above_today"
    out, taken = D.merge_fields(fields, stated(603), {"product_weight_g": {"min": 10, "max": 3000}})
    assert not taken


# ---- a seller's set of named parts (2026-12-10, the Sculptural 100 review): description_measures.set_parts --------

def _parts(lines):
    return [[(p["name"], p["g"]) for p in t] for t in D.set_parts(lines, D.PIECE_G["50003353"])["tables"]]


def candle_rows(product_id):
    """The rows of a candle's real sidecar (fixtures/candle_ocr) as the transform hands them on (NUMBER_CONF)."""
    from description_images import image_rows
    with open(os.path.join(CANDLE_FIXTURES, f"{product_id}.json"), encoding="utf-8") as f:
        images = image_rows(json.load(f), with_conf=True)
    return [r if isinstance(r, str) else r[0] for rows in images for r in rows
            if isinstance(r, str) or r[1] >= D.NUMBER_CONF]


def test_set_parts_from_a_weight_table():
    """A weight head over a part per row (Raon Mood 6708429357), a part's name and value on one row (Siwolhyang
    11282571442) or two (10189893297's layout); one_piece_weight still reads none of them as the piece."""
    assert _parts(["무게(g)", "• 큐브 ±130", "• 오각뿔 ±135", "• 계단 ±130", "소재"]) == [
        [("큐브", 130), ("오각뿔", 135), ("계단", 130)]]
    assert _parts(["용량", "러브 곰돌이 캔들", "약 50g", "미니 큐브 캔들", "약 35g", "크기"]) == [
        [("러브 곰돌이 캔들", 50), ("미니 큐브 캔들", 35)]]
    assert _parts(["중량", "행운곰 / 약 50g", "행운부적 / 약 70g", "크기"]) == [[("행운곰", 50), ("행운부적", 70)]]
    assert D._piece_grams("행운곰 / 약 50g", D.PIECE_G["50003353"], "중량", "행운부적 / 약 70g") == []


def test_set_parts_never_one_part_a_size_row_nor_a_repeated_name():
    assert _parts(["용량", "약53g", "크기"]) == []                                  # one piece (4745663574)
    assert _parts(["무게(g)", "• 큐브 ±130", "크기", "• 큐브 6cm"]) == []           # one part
    assert _parts(["중량", "곰 / 50g", "곰 / 50g"]) == []                           # one name twice
    assert _parts(["크기", "러브 곰돌이 캔들 / 약 6*5*3cm", "미니 큐브 캔들 / 약 4*4*3.5cm"]) == []   # sides
    assert _parts(["무게(g)", "• 큐브 ±5000", "• 오각뿔 ±135"]) == []              # outside the band


def test_set_parts_from_the_real_pages():
    """Lazyscents 11915493428's two bears (the notice's misread copy agrees), Kasa's carrot and mushroom
    12256725771, Dear My Candle 7927964854's two figures under their headings, Yeseoldam 13800128701's 개당."""
    band = D.PIECE_G["50003353"]
    got = D.set_parts(candle_rows("11915493428"), band)
    assert [(p["name"], p["g"]) for p in got["tables"][0]] == [("만세곰", 39), ("가면곰", 34)]
    assert {tuple(sorted(p["g"] for p in t)) for t in got["tables"]} == {(34, 39)}
    assert _parts(candle_rows("12256725771")) == [[("carrot", 140), ("mushroom", 120)]]
    with open(os.path.join(os.path.dirname(CANDLE_FIXTURES), "candle_collected", "7927964854.json"),
              encoding="utf-8") as f:
        typed = [t.strip() for t in json.load(f)["details"]["description"]["text"].split("\n") if t.strip()]
    assert _parts(typed) == [[("미니 여인조각상", 45), ("납작조각캔들", 65)]]
    each = D.set_parts(candle_rows("13800128701"), band)
    assert each == {"tables": [], "each": [54]}
    assert D.set_parts(candle_rows("4566936876"), band) == {"tables": [], "each": []}   # 15 shapes, one picked


def test_set_parts_from_a_sized_row_and_a_bare_weight_row():
    """2026-12-10, the Sculptural 100 review, round 2: 비현 10941377559's "크기 :산타 캔들 지름 ±5 x 9.5/55g" /
    "눈사람 캔들 지름 ±4 x 11/83g" (a name, its sides, "/" its weight) and Yeseoldam 12665392988's "[일하기 싫은
    루돌프]" / "가로7.5cm세로4cm높이 3.5cm" / "무게-35g" (a heading, its size row, its weight row)."""
    assert _parts(candle_rows("10941377559")) == [[("산타 캔들", 55), ("눈사람 캔들", 83)]]
    assert _parts(candle_rows("12665392988")) == [[("일하기 싫은 루돌프", 35), ("루돌프가 한심한 눈사람", 65)]]
    assert _parts(["크기 :산타 캔들 지름 ±5 x 9.5/55g", "눈사람 캔들 지름 ±4 x 11/83g"]) == [
        [("산타 캔들", 55), ("눈사람 캔들", 83)]]
    assert _parts(["[곰]", "가로5cm세로5cm높이7cm", "무게-65g", "[트리]", "4cm세로4cm높이6cm", "무게 : 59g"]) == [
        [("곰", 65), ("트리", 59)]]


def test_set_parts_never_from_an_unweighed_part_nor_a_misread_gram():
    """Negatives: 비현 10940773692's snowman read "11/839" (no gram: one part, no table); Yeseoldam 11048116656's set
    of two snowmen, a 14 g campfire (outside the band) and a plaster stand sized and not weighed: no table, nor
    with the campfire in the band while the stand stays unweighed; a size row alone ("지름 ±5 x 9.5") weighs nothing."""
    band = D.PIECE_G["50003353"]
    assert D.set_parts(candle_rows("10940773692"), band) == {"tables": [], "each": []}
    assert D.set_parts(candle_rows("11048116656"), band) == {"tables": [], "each": []}
    snowmen = ["[초록 목도리 눈사람]", "5cm세로5cm높이7.5cm", "무게-99g", "[빨간 목도리 눈사람]", "4cm세로4cm높이6cm",
               "무게-59g", "[모닥불]", "5cm세로5cm높이 2cm", "무게-24g"]
    assert _parts(snowmen + ["[석고받침]", "12.5cm세로13cm높이 3cm", "※ 약간의 오차"]) == []
    assert _parts(snowmen + ["※ 약간의 오차"]) == [[("초록 목도리 눈사람", 99), ("빨간 목도리 눈사람", 59), ("모닥불", 24)]]
    assert _parts(["크기 :산타 캔들 지름 ±5 x 9.5", "눈사람 캔들 지름 ±4 x 11"]) == []


# ---- a grid of designs side by side, one weight per column (2026-12-10, the Sculptural 100 review) ---------------
_GRIDS = {
    "12172498315": ("르미에 오브제 캔들 같이살 고양이 15종",       # Lemier cats: "001소냥-1호 / 002소냥-2호 / 003소냥-3호"
                    ["소냥-1호", "소냥-2호", "소냥-3호", "맞냥", "펀치냥", "공손냥", "길쭉냥", "라인냥", "앉냥",
                     "젤리냥발", "오세냥", "털찐냥", "뭘보냥", "뚱냥(M)", "뚱냥(L)"],
                    [23, 32, 32, 34, 38, 62, 52, 45, 73, 43, 68, 113, 47, 100, 153]),
    "12172901116": ("르미에 오브제 캔들 같이살 개 6종",             # Lemier dogs
                    ["골든리트리버", "코커스패니얼", "비글", "프렌치불도그", "퍼그", "멍부바"],
                    [44, 38, 22, 23, 28, 107]),
    "12172930680": ("르미에 오브제 캔들 펫프렌즈 11종",             # Lemier pets
                    ["선토끼", "앉은토끼", "버니", "여우", "펭귄", "돌고래", "코끼리", "부엉이", "티라노사우르스",
                     "트리케라톱스", "스테고사우르스"],
                    [23, 44, 45, 65, 126, 53, 82, 45, 89, 97, 63]),
}


@pytest.mark.parametrize("product_id", sorted(_GRIDS))
def test_a_grid_of_designs_binds_each_column(product_id):
    """Name row over size row over "중량:±23g / 중량:±32g / 중량:±32g": each weight its column's design (before:
    every weight labelled by the whole name row, none bound, all on the 140 g default)."""
    title, values_, grams = _GRIDS[product_id]
    facts = candle(product_id)
    assert facts["product_weights"] and all(f.get("segment") and f.get("column") for f in facts["product_weights"])
    got = D.bind_weights(facts, [[v] for v in values_], title, D.PIECE_G["50003353"])
    assert got is not None
    assert [o["g"] for o in got] == grams
    assert all(o["by"] == "same_row" and o["confidence"] == 4 for o in got)


def test_a_grid_column_keeps_its_own_cells():
    facts = candle("12172498315")
    seg = {f["g"]: f["segment"] for f in facts["product_weights"]}
    assert seg[23].startswith("001소냥-1호") and seg[23].endswith("23g")
    assert "014뚱냥(M)" in seg[100] and "015" not in seg[100]


def test_named_prefers_the_whole_bracket():
    assert D._named("014뚱냥(M) 사이즈:45 x 40 x 92mm 중량:±100g", {"뚱냥(M)", "뚱냥(L)"}) == {"뚱냥(M)": "text"}
    # no bracket in the text: both stay (nothing tells them apart)
    assert set(D._named("뚱냥 중량:±100g", {"뚱냥(M)", "뚱냥(L)"})) == {"뚱냥(M)", "뚱냥(L)"}


def test_one_syllable_ocr_slip_in_a_grid():
    """"012털찍냥" binds 털찐냥 and "013월보냥" 뭘보냥, only in a grid's column."""
    title, values_, _ = _GRIDS["12172498315"]
    got = D.bind_weights(candle("12172498315"), [[v] for v in values_], title, D.PIECE_G["50003353"])
    assert got[values_.index("털찐냥")]["g"] == 113 and got[values_.index("뭘보냥")]["g"] == 47
    assert D._one_off("털찐냥", "012털찍냥") and not D._one_off("털찐냥", "012털찍놈") and not D._one_off("앉냥", "앉녕")
    # a plain label (no column) one syllable off stays unbound
    facts = {k: [] for k in D.KEYS}
    facts["product_weights"] = [
        {"image": 0, "row": 1, "quote": "중량:±113g", "g": 113, "label": ["012털찍냥", "중량:±113g"]},
        {"image": 0, "row": 3, "quote": "중량:±47g", "g": 47, "label": ["013뭘보냥", "중량:±47g"]}]
    got = D.bind_weights(facts, [["털찐냥"], ["뭘보냥"], ["펀치냥"]], "", D.PIECE_G["50003353"])
    assert got is not None and got[0]["by"] == "unbound" and got[1]["g"] == 47


def test_a_single_value_candle_row_is_no_column():
    facts = candle("12641124305")                              # "무게-80g": one value, labelled as before
    assert facts["product_weights"] and not any(f.get("column") or f.get("segment") for f in facts["product_weights"])
    rows = ["001곰 / 002토끼", "중량:±23g / 중량:±32g / 중량:±40g"]     # cells above do not match the weight row's
    got = D.read_rows([rows], piece_g=D.PIECE_G["50003353"])
    assert not any(f.get("column") for f in got["product_weights"])


# ---- a size's weight (2026-12-10, the Sculptural 100 review): a size list, a "Small" label, a column table ----------

def test_a_candles_column_table_binds_each_wick():
    """Honey Flamingo 8890681880's real sidecar: "[SINGLE WICK] / [MULTI WICK]" over "410g / 520g", a junk OCR row
    "C / {" (0.52) between them; 싱글심지 is SINGLE WICK by its lead 싱글, 멀티심지 takes the other weight. Before,
    the notice's "중량:410g520g" alone: none bound, both on the 140 g default."""
    facts = candle("8890681880")
    cols = [(f["segment"], f["g"], f["quote"]) for f in facts["product_weights"] if f.get("column")]
    assert cols == [("[SINGLE WICK]", 410, "410g / 520g"), ("[MULTI WICK]", 520, "410g / 520g")]
    got = D.bind_weights(facts, [["싱글심지"], ["멀티심지"]], "튜브스틱캔들 - 그린 / 싱글심지, 멀티심지", (20, 3000))
    assert [(b["g"], b["by"]) for b in got] == [(410, "same_row"), (520, "row_default")]
    assert D.names_value("싱글심지", "[SINGLE WICK]", short=True) == "translit"
    assert D.names_value("싱글심지", "[SINGLE WICK]") is None             # a column's head cell only
    assert D.names_value("멀티심지", "[SINGLE WICK]", short=True) is None


def test_gram_cells_need_a_confident_head_of_words():
    band = D.PIECE_G["50003353"]
    rows = [("[SINGLE WICK] / [MULTI WICK]", 0.96), ("C / {", 0.52), ("410g / 520g", 0.94)]
    assert [(f["segment"], f["g"]) for f in D.read_rows([rows], piece_g=band)["product_weights"]] == [
        ("[SINGLE WICK]", 410), ("[MULTI WICK]", 520)]
    for heads in ([("[SINGLE WICK] / [MULTI WICK]", 0.6), ("410g / 520g", 0.94)],        # an OCR doubt
                  [("가 / 나 / 다", 0.96), ("410g / 520g", 0.94)],                       # three cells over two
                  [("100g / 200g", 0.96), ("410g / 520g", 0.94)],                         # a weight row, no head
                  [("SINGLE / MULTI", 0.96), ("이벤트", 0.96), ("안내", 0.96), ("410g / 520g", 0.94)]):  # 3 rows up
        assert D.read_rows([heads], piece_g=band)["product_weights"] == []
    assert D.read_rows([rows])["product_weights"] == []                     # no piece category: not read


_SIZE_LISTS = {
    # Pepe Mood 5142957966 (5972901517 the same page): a head, then each size's grams with no unit
    "5142957966": (["캔들 중량 (±g)", "소 : 170", "중 : 290", "대 : 385"], ["소 (7x9cm)", "중 (7x13cm)", "대 (7x16cm)"],
                   [170, 290, 385]),
    "7911822648": (["중량 (±g)", "S : 65", "L : 180"], ["S", "L"], [65, 180]),
    # Siwolhyang 3869193072: "용량 / 크기" is no head, each row has its unit
    "3869193072": (["용량 / 크기", "소 / 약 75g / 약 3.2*12cm", "중 / 약125g / 약 4*13cm", "대 / 약 135g / 약 3.5*19cm"],
                   ["소", "중", "대"], [75, 125, 135]),
    # 4794763037: the size rows read by their sides before the grams (_PIECE_BY_SIZE), named by the size word
    "4794763037": (["사이즈", "베이직 / 약 6*12cm / 250g", "소 / 약 8*10cm / 285g", "중 / 약 8*13cm / 410g",
                    "대 / 약 8*16cm / 535g"], ["소", "중", "대", "베이직"], [285, 410, 535, 250]),
}


@pytest.mark.parametrize("pid", sorted(_SIZE_LISTS))
def test_a_candles_size_list_binds_each_size(pid):
    lines, sizes, want = _SIZE_LISTS[pid]
    facts = D.read_rows([], None, lines, piece_g=D.PIECE_G["50003353"])
    options = [[s, scent] for s in sizes for scent in ("피오니", "블랑쉬")]
    got = D.bind_weights(facts, options, "캔들", (20, 3000), sizes=True)
    assert [b["g"] for b in got] == [g for g in want for _ in range(2)]
    assert all(b["by"] in ("same_row", "typed_label") for b in got)
    plain = D.bind_weights(facts, options, "캔들", (20, 3000))           # without sizes (golf): no size is named
    assert plain is None or any(b["g"] is None for b in plain)


def test_a_small_large_label_binds_the_size_not_the_colour_captions():
    """7579669680's typed text: the photo captions "레드" / "화이트" sit in the window over "Small"; every S takes
    50 g, every L 130 g (before: L 레드 and L 화이트 50 g, the green ones unbound)."""
    lines = ["레드", "화이트", "화이트", "모던하고 심플한 디자인이", "size", "Small", "지름 : 6.3cm 높이 : 8cm",
             "중량 : 약 50g", "Large", "지름 : 9cm 높이 : 11.5cm", "중량 : 약 130g"]
    facts = D.read_rows([], None, lines, piece_g=D.PIECE_G["50003353"])
    options = [[s, c, "끌로에"] for s in ("S", "L") for c in ("레드", "그린", "화이트")]
    got = D.bind_weights(facts, options, "심플 트리캔들", (20, 3000), sizes=True)
    assert [b["g"] for b in got] == [50, 50, 50, 130, 130, 130]
    assert {b["label"] for b in got} == {"Small", "Large"}


def test_a_size_list_reads_nothing_it_should_not():
    band = D.PIECE_G["50003353"]

    def grams(lines):
        return [(f["g"], f.get("segment")) for f in D.read_rows([], None, lines, piece_g=band)["product_weights"]]
    # 5868798497: 18 g was out of the old 20 g floor (2026-12-12: from 10 g, each size its own)
    assert grams(["용량", "소 / 약 18g", "대 / 약 35g"]) == [(18, "소"), (35, "대")]
    assert grams(["S : 1시간 이내", "소 : 지름 7 높이 9"]) == []
    assert grams(["사이즈", "소 : 170", "중 : 290"]) == []                     # no unit and no weight head
    assert grams(["캔들 중량 (±g)", "소 : 170", "안내", "중 : 290"]) == [(170, "소")]   # the list ends at "안내"
    assert D.read_rows([], None, ["중량 (±g)", "S : 65"])["product_weights"] == []   # no piece category
    # the guard for a set's parts stays (Siwolhyang 11282571442)
    assert D._piece_grams("행운곰 / 약 50g", band, "중량", "행운부적 / 약 70g") == []


def test_a_size_word_is_named_only_standing_alone():
    assert D.size_word("소 (7x9cm)") == "소" and D.size_word("S사이즈") == "s" and D.size_word("XL") == "xl"
    assert D.size_word("소나무") is None and D.size_word("Large") is None
    assert D.names_value("중", "캔들 중량 (±g)", sizes=True) is None
    assert D.names_value("대", "대한민국", sizes=True) is None
    assert D.names_value("S", "S사이즈", sizes=True) == "size"
    assert D.names_value("L", "Large", sizes=True) == "size"
    assert D.names_value("소 (7x9cm)", "소 : 170", sizes=True) == "size"
    assert D.names_value("S", "size", sizes=True) is None
    assert D.names_value("L", "Large") is None                             # without sizes: as before


@pytest.mark.parametrize("value, text", [
    ("중", "배송 중 마찰로 인해 일부 채색이 벗겨지거나"), ("중", "·연소 중 용기가 뜨거워질 수 있으니"), ("중", "연소 중"),
    ("중", "2중 포장"), ("중", "파손을 최소화 하기 위해 2중포장을"), ("S", "SOY WAX'S"), ("S", "WAX' S"),
    ("M", "100% M"), ("M", "100%M"), ("M", "SOY 100% M / x"), ("대", "대한민국"), ("중", "캔들 중량 (±g)"),
    ("S", "size")])
def test_a_size_word_in_running_text_names_nothing(value, text):
    """A short size word names its value only as a row or cell of its own or followed by ":", "/", "(", 사이즈,
    size or a number with its unit (2026-12-10, the Sculptural 100 review)."""
    assert D.names_value(value, text, sizes=True) is None


@pytest.mark.parametrize("value, text", [
    ("중", "중"), ("중", "중 : 290"), ("소 (7x9cm)", "소 (7x9cm)"), ("소", "소 / 약 75g"), ("S", "S사이즈"),
    ("S", "S size 45g"), ("S", "S 65g"), ("대", "· 대"), ("S", "[S]"), ("S", "a / S / b"), ("L", "Large"),
    ("M", "M(90)"), ("중", "캔들 중량 (±g) \n 중")])
def test_a_size_word_standing_as_a_size_names_its_value(value, text):
    assert D.names_value(value, text, sizes=True) == "size"


@pytest.mark.parametrize("product_id", ["12665392988", "10091863282"])
def test_a_real_pages_notice_names_no_size(product_id):
    """Real sidecars (배송 중 마찰로, 연소 중 용기가, 2중포장을): no row names 소 / 중 / 대 / S / M / L / XL."""
    from description_images import image_rows
    with open(os.path.join(CANDLE_FIXTURES, f"{product_id}.json"), encoding="utf-8") as f:
        rows = [t for img in image_rows(json.load(f)) for t in img]
    assert any(re.search(r"배송 중|연소 중|2중", t) for t in rows)
    assert not [t for t in rows for v in ("소", "중", "대", "S", "M", "L", "XL") if D.names_value(v, t, sizes=True)]


def test_mokaras_whole_candle_and_wax_bind_no_weight():
    """8824386665's "180g (확스중량 100g)": two weights bound to no variant, so the wax comes from the jar line
    (jar_measures.sizes' labelled wax, 2026-12-10, the Sculptural 100 review)."""
    assert D.distinct_weights(candle("8824386665")) == [100, 180]


# ---- an axis of weights binds each variant by its own value; "23gX7" keeps its count (2026-12-10, the Sculptural
# 100 review): Ein.D 7630803789, Honey Flamingo 8895581188, the guard 12282463203 -----------------------------------
_EIND_SCENTS = ["나그참파", "그린화이트티", "다우니에이프릴", "라벤더", "레몬라벤더", "블랙체리", "일랑일랑", "제주비자",
                "칵투스", "파인유칼립투스", "피톤치드", "하와이안피치"]
_EIND_TITLE = "에인디 우드 심지 캔들 감성 소이캔들 향초 선물세트 나그참파 100g"


def test_a_weight_axis_binds_each_variant_by_its_own_value():
    """7630803789: a caption "LEMON LAVENDER" over "100g / 200g" in the 200 g row's label bound the 100 g lavenders
    to 200 and the other scents' 200 g to the notice's 100; the size axis's own value is each variant's weight."""
    options = [[s, sc] for s in ("100g", "200g") for sc in _EIND_SCENTS]
    got = D.bind_weights(candle("7630803789"), options, _EIND_TITLE, (20, 3000), sizes=True)
    assert got is not None
    assert {(o[0], b["g"], b["by"]) for o, b in zip(options, got)} == {("100g", 100, "option_value"),
                                                                       ("200g", 200, "option_value")}
    assert got[options.index(["100g", "라벤더"])]["g"] == 100 and got[options.index(["200g", "나그참파"])]["g"] == 200
    # golf (no sizes): the old path, the lavender caption still binds as before
    old = D.bind_weights(candle("7630803789"), options, _EIND_TITLE, (20, 3000))
    assert old is not None and all(b["by"] != "option_value" for b in old)


def test_a_weight_axis_the_page_does_not_state_binds_nothing_by_value():
    """A "300g" value no stated weight matches (synthetic facts): no option_value, the labels bind as before."""
    facts = D.read_rows([], None, ["용량 / 100g / 200g"], piece_g=D.PIECE_G["50003353"])
    assert D.distinct_weights(facts) == [100, 200]
    options = [["100g", "a"], ["300g", "a"], ["100g", "b"], ["300g", "b"]]
    got = D.bind_weights(facts, options, "캔들", (20, 3000), sizes=True)
    assert got is None or all(b["by"] != "option_value" for b in got)
    ok = D.bind_weights(facts, [["100g", "a"], ["200g", "a"], ["100g", "b"], ["200g", "b"]], "캔들", (20, 3000),
                        sizes=True)                       # the same facts, every value stated: bound by value
    assert ok is not None and [b["g"] for b in ok] == [100, 200, 100, 200] and ok[0]["by"] == "option_value"
    one = [["100g", "a"], ["100g", "b"]]                  # one weight value: not an axis that varies
    got = D.bind_weights(facts, one, "캔들", (20, 3000), sizes=True)
    assert got is None or all(b["by"] != "option_value" for b in got)


def test_piece_times_count_read_after_g_x():
    """8895581188 "중량:23gX7개입" (three scents side by side): 161 g with its count 7 (transform: the 23 g piece of
    a pack of 7); 12282463203's "30g×7개입" keeps its 210 and its count."""
    ws = candle("8895581188")["product_weights"]
    assert ws and all(f["g"] == 161 and f["times"] == 7 for f in ws)
    assert any("중량:23gX7개입" in f["quote"] for f in ws)
    assert {(f["g"], f.get("times")) for f in candle("12282463203")["product_weights"]} == {(210, 7)}


def test_piece_grams_times_after_g():
    band = D.PIECE_G["50003353"]
    assert D._piece_grams("중량:23gX7개입", band) == [161]
    assert D._piece_grams("중량:23gx7", band) == [161]
    assert D._piece_grams_times("중량:23gX7개입", band) == [(161, 7)]
    assert D._piece_grams("용량 / 60g x 2", band) == [120]                          # unchanged
    assert D._piece_grams_times("무게-80g", band) == [(80, 1)]
    assert D._piece_grams("중량:23gram", band) == [] and D._piece_grams("중량:230gxl", band) == []


# ---- stated parts and boxes (2026-12-11, the Gifts pilot review) -----------------------------------------------

def test_set_parts_with_their_sides_and_before_their_sizes():
    """Parts with their sides on one row (12426503876) or a row each (11626285975), each keeping its sides; parts
    named before their grams and sizes (11457589242); a heading "brand / name" over "Size." and "Weight." (9430649140)."""
    band = D.PIECE_G["50003353"]
    t = D.set_parts(["사이즈/용량 캔들5*5*4.5cm/53g 글라스돔 10*10*9.5cm/251g"], band)["tables"]
    assert [[(p["name"], p["g"], p["mm"]) for p in x] for x in t] == [
        [("캔들", 53, [50, 50, 45]), ("글라스돔", 251, [100, 100, 95])]]
    assert _parts(["SIZE", "신부님 4.0cm X 3cm X 5.6cm / 28g", "신랑님 4.3cm X 2.9cm X 5.8cm / 25g"]) == [
        [("신부님", 28), ("신랑님", 25)]]
    assert _parts(["미니 캐니스터 캔들(럭키참)90g 폭6cm / 높이6cm / 20hr", "클로버 캔들 / 60g폭5cm / 높이5cm / 1.5hr"]) == [
        [("미니 캐니스터 캔들", 90), ("클로버 캔들", 60)]]
    assert _parts(["cellarmoon / Teddy bear candle", "candle / Size. / W 6.5cm * H 9.5cm", "Weight. / 140g",
                   "Color. / White", "Cube candle", "Size. / W 5.8cm * H 5.5cm", "Weight. / 120g"]) == [
        [("Teddy bear candle", 140), ("Cube candle", 120)]]
    assert _parts(["세트 300g 폭8cm", "곰돌이 캔들 50g 폭5cm"]) == []           # a set's own row is no part
    assert _parts(["캔들 세트 5*5*5cm/300g 글라스돔 10*10*9.5cm/251g"]) == []
    # a variant's choices or its packaging are no set's parts (2026-12-11, the review of the sided rule)
    assert _parts(["캔들 단품 8x8x9cm/200g 선물 박스 포함 10x10x12cm/350g"]) == []
    assert _parts(["향 A 7x7x8cm/200g 향 B 7x7x8cm/200g"]) == []
    assert D.set_parts(["향 A 7x7x8cm/200g", "향 B 7x7x8cm/200g"], band) == {"tables": [], "each": []}


def test_a_volume_label_over_grams_is_the_piece_but_never_millilitres():
    band = D.PIECE_G["50003353"]
    assert D._piece_grams("약 45g", band, "용량", "크기") == [45]
    assert D._piece_grams("약 200ml", band, "용량", "크기") == []
    assert D._piece_grams("200", band, "용량", "크기") == []
    assert D._piece_grams("약 45g", band, "용량", "약 60g") == []                 # two values: a set's parts


def test_a_box_under_a_gift_package_heading():
    rows = ["4.선물패키지", "고급스러운 선물용 패키지입니다.", "가로22×세로17.5x높이7(cm)"]
    assert D._labelled_box(rows, 2) == [220, 175, 70]
    assert D._labelled_box(["4.선물패키지", "2개 구성", "가로22×세로17.5x높이7(cm)"], 2) is None   # a digit between
    assert D._labelled_box(["3.성냥", "성냥이 들어있습니다.", "가로5.5×세로3.5x높이3.5 (cm)"], 2) is None


def test_a_flat_pieces_two_sides_are_read_under_a_size_word_only():
    """2026-12-11, the Home Scents pilot of 5 (read_rows two_sides: transform's SCENT_PIECES): Honey Flamingo
    12697926979 "SACHET SIZE : 130  x 125 (mm)" / "PACKAGE SIZE : 150  x 200 (mm)", Raffineur 9455050849 "본품 사이즈 |
    100  x 140 mm"; a bare "70mm x 85mm" (Aronica's jar, no size word) and the off default give nothing."""
    rows = [["SACHET SIZE : 130  x 125 (mm)", "PACKAGE SIZE : 150  x 200 (mm)", "본품 사이즈 | 100  x 140 mm",
             "CLEAN | 8.5cm | 비즈방향제 | 70mm x 85mm", "사이즈 12 x 9 cm"]]
    f = D.read_rows(rows, two_sides=True)
    assert [b["mm"] for b in f["packed_boxes"]] == [[200, 150]]
    assert [s["mm"] for s in f["product_sizes"]] == [[130, 125], [140, 100], [120, 90]]
    assert D.guess(f)["package_length_mm"]["value"]["max"] == 200 and "package_height_mm" not in D.guess(f)
    off = D.read_rows(rows)
    assert not off["packed_boxes"] and not off["product_sizes"]


def test_a_flat_pieces_size_in_a_faq_answer_labelled_cells_or_a_bracketed_unit():
    """2026-12-11, the Home Scents pilot of 30: Mildstone 12085305882's FAQ "1.용량 및 사이즈가 어떻게 되나요?" /
    "30g/115 x 160(mm)입니다.", Ohzeti 10187184809 "15g | 폭10cm | 높이13cm | 2-3 month", Honey Flamingo 8895664535
    "PACKAGE SIZE : 125  x 130  x 30 (mm)" (read 1300 x 1250 x 300: the "(mm)" was missed after the last side)."""
    f = D.read_rows([["1.용량 및 사이즈가 어떻게 되나요?", "30g/115 x 160(mm)입니다.", "15g | 폭10cm | 높이13cm | 2-3 month",
                      "PACKAGE SIZE : 125  x 130  x 30 (mm)"]], two_sides=True)
    assert [s["mm"] for s in f["product_sizes"]] == [[160, 115], [130, 100]]
    assert [b["mm"] for b in f["packed_boxes"]] == [[130, 125, 30]]
    off = D.read_rows([["1.용량 및 사이즈가 어떻게 되나요?", "30g/115 x 160(mm)입니다.", "15g | 폭10cm | 높이13cm"]])
    assert not off["product_sizes"]
    # a question with its own numbers, or three axes, is no such row
    assert not D.read_rows([["사이즈 30 x 40 cm 가능?", "115 x 160(mm)"]], two_sides=True)["product_sizes"][1:]
    assert not D.read_rows([["가로 10cm 세로 13cm 높이 3cm"]], two_sides=True)["product_sizes"]


def test_a_weight_head_with_its_first_part_on_its_line():
    """2026-12-12, the Tapers pilot of 5: Offord 11114691382 "·중량:머랭트리 약25g / 눈사람약20g", a tree and a
    snowman, read as the tree's 25 g."""
    got = D.set_parts(["·구성:캔들+선물포장", "·사이즈:머랭트리 약4 x 4 x 5", "·중량:머랭트리 약25g", "눈사람약20g"],
                      (10, 3000))
    assert [(p["name"], p["g"]) for p in got["tables"][0]] == [("머랭트리", 25.0), ("눈사람", 20.0)]
    assert D.set_parts(["·중량:머랭트리 약25g", "포장 후 발송"], (10, 3000))["tables"] == []   # one part: no table


def test_a_weight_list_bound_by_the_sizes_order():
    """2026-12-12, the Tapers pilot of 30 (size_order): Vermeer 8581270654's "Weight / 348 /579 /733 g" over its
    Small / Medium / Tall pillars and a set, 2343650519's "WEIGHT : 350g /550g" over 소 / 대."""
    rows = ["Classic Pillar", "Dimensions / 7 x 13/7  x 20/7  x 25.5 cm", "Weight / 348 /579 /733 g"]
    options = ["스몰 클래식 필라 (Small) / 무향", "미디움 클래식 필라 (Medium) / 무향", "톨 클래식필라 (Tall) / 무향",
               "세트 (SET) / 무향", "톨 클래식필라 (Tall) / 라벤더 솝"]
    def bind_candle(images, opts, title):
        facts = D.read_rows(images, piece_g=D.PIECE_G["50003353"])
        return D.bind_weights(facts, [o.split(" / ") for o in opts], title, (20, 3000), sizes=True)
    got = bind_candle([rows], options, "Vermeer 클래식 필라캔들")
    assert per(got) == [(348, "size_order"), (579, "size_order"), (733, "size_order"), (None, "unbound"),
                        (733, "size_order")]
    two = bind_candle([["* SIZE:소-58 x 58 x 168mm | 대 | 1-68 x 68 x 198mm", "* WEIGHT : 350g /550g"]],
                      ["소 / 골드", "대 / 골드", "소 / 브라운"], "팜필라 향초")
    assert per(two) == [(350, "size_order"), (550, "size_order"), (350, "size_order")]


def test_a_candle_weight_from_10_g_in_brackets_and_with_a_note():
    """2026-12-12, the Tapers pilot's weights: a 10-19 g candle, a bracketed label, a note after the value."""
    band = D.PIECE_G["50003353"]

    def grams(lines):
        return [f["g"] for f in D.read_rows([], None, lines, piece_g=band)["product_weights"]]
    assert grams(["용량", "약 10g", "크기", "약 3*3.5cm"]) == [10]           # Siwolhyang 11084084220
    assert grams(["중량 : 약 15g"]) == [15]                                 # a tealight, 9755209294
    assert grams(["[ 무게 ]", "45g", "(약간의 차이는 발생할 수 있습니다)"]) == [45]   # Dear My Candle 10840740120
    assert grams(["무게", "약 15g (1구,용기제외)"]) == [15]                  # one tealight of six, 4587999717
    assert grams(["무게", "약 8g"]) == []                                   # under the 10 g floor
    assert grams(["[ 무게 ]", "45g", "60g"]) == []                          # two values: a set's parts
    assert grams(["[ 무게 ]", "상세페이지 참고"]) == []
    assert grams(["용량", "약 10ml"]) == []                                 # a volume without its g


def test_a_tolerance_in_brackets_is_no_weight_and_a_bare_plus_minus_is():
    band = D.PIECE_G["50003353"]
    assert D._piece_grams("지름5.8cm,높이10cm, 중량210g (±10g)", band) == [210]      # Honey Flamingo 13229236151
    assert D._piece_grams("중량:±23g / 중량:±32g / 중량:±32g", band) == [23, 32, 32]   # Lemier 12172498315


def test_a_set_part_s_qualifier_in_brackets_and_each_after_the_candle_word():
    """2026-12-12, the Tapers pilot's sets (Siwolhyang 4688327844, 11088527517)."""
    band = D.PIECE_G["50003353"]
    got = D.set_parts(["용량", "산타캔들 / 약 45g", "트리캔들(5단) / 약 40g", "크기"], band)["tables"]
    assert [[(p["name"], p["g"]) for p in t] for t in got] == [[("산타캔들", 45), ("트리캔들", 40)]]
    for row in ("통통 트리캔들(소) / 50g", "캔들(2개) / 80g", "캔들 (100g) / 90g", "트리캔들(5단) / 약 40ml"):
        assert D._PART_ROW.match(row) is None, row          # a size, a count, a unit, ml
    assert D.set_parts(["용량", "캔들 각 약 60g", "크기"], band)["each"] == [60]
    assert D.set_parts(["캔들 각 약 60g"], band)["each"] == []                 # no weight label above
    assert D.set_parts(["용량", "사각 캔들 각 60g"], band)["each"] == []
    assert D.set_parts(["용량", "캔들 각 약 10~15g"], band)["each"] == []
