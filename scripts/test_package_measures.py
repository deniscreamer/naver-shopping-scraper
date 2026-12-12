"""Offline tests for the five shipping fields (package_measures.py). The table row here is a test row, not the
operator's values; the committed category_measures.json holds the operator's (50002788, checked here too).

    .venv/bin/python -m pytest scripts/test_package_measures.py -q
"""
import copy

import pytest

from package_measures import (BASELINE_SIDES, BASELINES, BOX_WALL_MM, FIELDS, CategoryDefaultsInvalid,
                              CategoryDefaultsMissing, PACK_MAX, check_row, current_bands, current_defaults,
                              default_field, default_kind, load_table, on_scale, pack_count, pack_of, row_version,
                              variant_measures)

HOME_SCENTS = ("50003356", "50000968", "50003357", "50002677", "50002682", "50006997")   # Choux Home Scents, 2026-12-11
ROW = {"category_id": "50002788", "category_name": "풀세트", "approved_by": "test", "approved_at": "2026-11-05",
       "reliability": "estimated_average",
       "fields": {name: {"low": 1, "central": 2, "high": 3} for name in FIELDS}}
TABLE = {"version": 7, "rows": [ROW]}
PRODUCT = {"scope": "product", "variant_ids": []}


def weight(grams, kind="unknown", scope="unknown", binding=PRODUCT, top=None):
    return {"value": {"min": grams, "max": top or grams}, "unit": "kg", "matched": "", "kind": kind, "scope": scope,
            "approximate": False, "quote": f"무게: {grams}", "source": "specs", "locator": {"block": "상품정보", "row": 0},
            "binding": binding, "origin": "source_stated"}


def box(values, kind="packed", flags=(), binding=PRODUCT):
    return {"values": values, "axes": None, "unit": "cm", "matched": "", "kind": kind, "state": None,
            "flags": list(flags), "quote": "크기", "source": "specs", "locator": {"block": "상품정보", "row": 1},
            "binding": binding, "origin": "source_stated"}


def specs(weights=(), dimensions=(), variants=(), is_set=False):
    return {"category": {"id": "50002788", "name": "풀세트"},
            "options": {"variants": [{"id": v} for v in variants]} if variants else None,
            "measures": {"is_set": is_set, "weights": list(weights), "dimensions": list(dimensions),
                         "references": [], "review": []}}


def test_committed_table_is_valid():
    table = load_table()
    assert isinstance(table["version"], int) and table["version"] >= 1
    [row] = [r for r in table["rows"] if r["category_id"] == "50002788"]
    assert row["reliability"] == "estimated_average" and row["fields"]["package_weight_g"]["central"] == 7000


def test_no_row_stops_the_category():
    with pytest.raises(CategoryDefaultsMissing, match="category 99999999 .그 외.*ONBOARDING.md E1"):
        variant_measures({**specs(), "category": {"id": "99999999", "name": "그 외"}}, load_table())
    with pytest.raises(CategoryDefaultsMissing, match="category 50002788"):
        variant_measures(specs(), {"version": 0, "rows": []})


def test_seller_values_first_then_defaults():
    [v] = variant_measures(specs([weight(9000), weight(12000, "packed")], [box([300, 1250, 350])]), TABLE)
    f = v["fields"]
    assert v["variant_id"] is None and f["product_weight_g"]["value"] == {"min": 9000, "max": 9000}
    assert f["package_weight_g"]["source"] == "source_stated" and f["package_weight_g"]["kind"] == "packed"
    assert [f[n]["value"]["min"] for n in FIELDS[2:]] == [1250, 350, 300]        # longest side first
    all_stated = variant_measures(specs([weight(9000), weight(12000, "packed")], [box([300, 1250, 350])]),
                                  {"version": 0, "rows": []})                     # no table needed
    assert all(x["source"] == "source_stated" for x in all_stated[0]["fields"].values())


def test_defaults_fill_only_missing_fields():
    [v] = variant_measures(specs([weight(9000)]), TABLE)
    f = v["fields"]
    assert f["product_weight_g"]["source"] == "source_stated"
    assert f["package_weight_g"] == {"low": 1, "central": 2, "high": 3, "source": "category_default", "confidence": 1,
                                     "reliability": "estimated_average", "table_version": 7, "approved_by": "test", "approved_at": "2026-11-05",
                                     "flags": ["below_stated_product"]}       # the test row's 2 g is under 9 kg


def test_what_is_not_a_product_or_package_value():
    out = variant_measures(specs([weight(300, "component"), weight(9000, scope="unit"), weight(8000)],
                                 [box([1, 2, 3], kind="unknown", flags=["not_confirmed_packed"])], is_set=True), TABLE)
    f = out[0]["fields"]
    assert all(f[n]["source"] == "category_default" for n in FIELDS)    # in a set only scope set is the product
    assert out[0]["product_size"][0]["values"] == [1, 2, 3]
    f = variant_measures(specs([weight(9500, scope="set")], is_set=True), TABLE)[0]["fields"]
    assert f["product_weight_g"]["value"]["min"] == 9500


def test_contradiction_falls_back_and_keeps_both():
    f = variant_measures(specs([weight(9000), weight(11000)]), TABLE)[0]["fields"]["product_weight_g"]
    assert f["source"] == "category_default" and len(f["contradiction"]) == 2
    f = variant_measures(specs([weight(9000, top=10000), weight(9500)]), TABLE)[0]["fields"]["product_weight_g"]
    assert f["source"] == "source_stated" and f["also"] == 1                       # overlapping ranges agree


def test_per_variant_binding():
    only_b = {"scope": "variants", "variant_ids": ["b"]}
    out = variant_measures(specs([weight(12000, "packed", binding=only_b),
                                  weight(1, binding={"scope": "context", "variant_ids": []})], variants=["a", "b"]),
                           TABLE)
    a, b = (x["fields"] for x in out)
    assert a["package_weight_g"]["source"] == "category_default" and b["package_weight_g"]["value"]["min"] == 12000
    assert a["product_weight_g"]["source"] == b["product_weight_g"]["source"] == "category_default"   # context


@pytest.mark.parametrize("change", [
    lambda r: r.pop("approved_by"),
    lambda r: r["fields"].pop("package_height_mm"),
    lambda r: r["fields"]["package_weight_g"].update(low=5),
    lambda r: r.pop("reliability"),
])
def test_bad_rows(change):
    row = copy.deepcopy(ROW)
    change(row)
    with pytest.raises(CategoryDefaultsInvalid):
        check_row(row)


def test_a_single_product_size_is_kept():
    club = {**box([1155.7], kind="product"), "axes": ["length"]}
    [v] = variant_measures(specs(dimensions=[club, box([1, 2, 3], kind="component")]), TABLE)
    assert [c["values"] for c in v["product_size"]] == [[1155.7]]


# ---- 2026-11-06: stated set weights per variant, the default's floor, an operator band ----------------------------

def test_the_same_weight_within_two_percent_agrees():
    f = variant_measures(specs([weight(6350), weight(6450)]), TABLE)[0]["fields"]["product_weight_g"]
    assert f["source"] == "source_stated" and f["also"] == 1
    f = variant_measures(specs([weight(6350), weight(6600)]), TABLE)[0]["fields"]["product_weight_g"]
    assert f["source"] == "category_default" and len(f["contradiction"]) == 2


def test_set_weight_per_variant_and_the_default_below_it():
    twelve = {"scope": "variants", "variant_ids": ["12s", "12c"]}
    four = {"scope": "variants", "variant_ids": ["4s"]}
    out = variant_measures(specs([weight(11500, scope="set", binding=twelve), weight(4700, scope="set", binding=four)],
                                 variants=["4s", "12s", "12c"], is_set=True), load_table())      # 6630856593
    by_id = {v["variant_id"]: v["fields"] for v in out}
    assert [by_id[i]["product_weight_g"]["value"]["min"] for i in ("4s", "12s", "12c")] == [4700, 11500, 11500]
    assert by_id["12s"]["package_weight_g"]["source"] == "category_default"
    assert by_id["12s"]["package_weight_g"]["flags"] == ["below_stated_product"]       # 7000 < 11500
    assert "flags" not in by_id["4s"]["package_weight_g"]


def test_flags_travel_with_the_evidence():
    w = {**weight(1000, scope="set"), "flags": ["multiplied"], "count": 2}
    f = variant_measures(specs([w]), TABLE)[0]["fields"]["product_weight_g"]
    assert f["source"] == "source_stated" and f["flags"] == ["multiplied"]


def test_parts_are_never_summed():
    parts = [weight(g, "component") for g in (318, 330, 416, 420, 424, 430, 436, 446, 455, 521)]   # 6774818843
    f = variant_measures(specs(parts, is_set=True), TABLE)[0]["fields"]
    assert f["product_weight_g"]["source"] == f["package_weight_g"]["source"] == "category_default"
    assert "flags" not in f["package_weight_g"]


BAND = {**ROW, "fields": {name: {"low": 1000, "central": 2000, "high": 3000} for name in FIELDS},
        "plausible": {"product_weight_g": {"min": 1750, "max": 19000}}}


def test_an_operator_band_rejects_an_implausible_stated_value():
    table = {"version": 8, "rows": [BAND]}
    f = variant_measures(specs([weight(332, scope="set")], is_set=True), table)[0]["fields"]["product_weight_g"]
    assert f["source"] == "category_default" and f["reason"] == "implausible_for_category"
    assert [c["value"]["min"] for c in f["contradiction"]] == [332]
    f = variant_measures(specs([weight(6350, scope="set")], is_set=True), table)[0]["fields"]["product_weight_g"]
    assert f["source"] == "source_stated"
    assert "plausible" not in load_table()["rows"][0]        # no band until the operator gives one


@pytest.mark.parametrize("band", [{"product_weight_g": {"min": 5, "max": 1}}, {"weight": {"min": 1, "max": 2}},
                                  {"product_weight_g": {"min": 1}}])
def test_bad_bands(band):
    with pytest.raises(CategoryDefaultsInvalid):
        check_row({**ROW, "plausible": band})


def test_confidence():
    # the owner, 2026-11-06: a stated weight whose kind is open is used; 2026-11-10: the scale is 1-5 (4 here, 2 before)
    twelve = {"scope": "variants", "variant_ids": ["12s"]}
    f = variant_measures(specs([{**weight(11500, scope="set", binding=twelve), "flags": ["bound_by_count_rank"]}],
                               variants=["12s"], is_set=True), TABLE)[0]["fields"]          # 6630856593
    assert (f["product_weight_g"]["source"], f["product_weight_g"]["confidence"]) == ("source_stated", 4)
    assert f["package_weight_g"]["confidence"] == 1                                       # the category default
    f = variant_measures(specs([weight(9000)]), TABLE)[0]["fields"]
    assert f["product_weight_g"]["confidence"] == 4                       # "무게 9kg": with the box or not?
    f = variant_measures(specs([weight(9000, kind="net"), weight(9500, kind="packed")], [box([30, 120, 25])]),
                         TABLE)[0]["fields"]
    assert [f[n]["confidence"] for n in FIELDS] == [5, 5, 5, 5, 5]        # stated with its kind (3 before)
    f = variant_measures(specs([weight(9000), weight(9000, kind="net")]), TABLE)[0]["fields"]["product_weight_g"]
    assert (f["kind"], f["confidence"], f["also"]) == ("net", 5, 1)        # the more certain of two that agree


def test_on_scale_puts_a_collected_line_on_todays_levels():
    """Lines collected before 2026-11-10 carry 1-3: a seller's value (and a contradiction's) is levelled again from
    its own kind and flags, so one prepared record never mixes the scales; a default is 1 on both."""
    f = variant_measures(specs([weight(9000, kind="net")], [box([30, 120, 25])]), TABLE)[0]["fields"]
    old = {n: {**v, "confidence": {5: 3, 4: 2}.get(v["confidence"], 1)} for n, v in f.items()}       # as collected then
    old["package_weight_g"] = {**old["package_weight_g"],                    # two packed weights that disagreed
                               "contradiction": [{**f["product_weight_g"], "kind": "packed", "confidence": 3}]}
    new = on_scale(old)
    assert [new[n]["confidence"] for n in FIELDS] == [5, 1, 5, 5, 5]
    assert new["package_weight_g"]["contradiction"][0]["confidence"] == 5 and on_scale(new) == new


# ---- 2026-11-10: the operator's baselines for the composition (an optional block of a row) ---------------------

BASE = {"item_g": 340, "container_g": 3800, "carton_g": 2000, "longest_item_mm": 1140, "length_margin_mm": 100,
        "sides_mm": [200, 160], "sides_with_container_mm": [400, 320], "basis": {"item_g": "the sellers' tables"},
        "approved_by": "owner", "approved_at": "2026-11-10"}


def test_baselines_block_is_optional_and_the_operators():
    """The owner's amounts of 2026-11-10 for 50002788, with where each comes from; the table's version rose."""
    table = load_table()
    block = table["rows"][0]["baselines"]
    assert {k: block[k] for k in BASE if k != "basis"} == {k: v for k, v in BASE.items() if k != "basis"}
    assert table["version"] == 50 and set(block["basis"]) >= {*BASELINES, *BASELINE_SIDES}
    check_row(ROW)                                                    # a row without the block: no composition
    check_row({**ROW, "baselines": BASE})


@pytest.mark.parametrize("block", [
    {k: v for k, v in BASE.items() if k != "approved_by"},            # nobody approved it
    {k: v for k, v in BASE.items() if k != "approved_at"},
    {k: v for k, v in BASE.items() if k != "basis"},                  # where the amounts come from
    {k: v for k, v in BASE.items() if k != "container_g"},            # whole or not at all
    {**BASE, "carton_g": "2kg"}, {**BASE, "length_margin_mm": -100}, {**BASE, "item_g": True}, {**BASE, "item_g": 0},
    {**BASE, "sides_mm": [200]}, {**BASE, "sides_mm": [160, 200]},    # [width, height], the wider first
    {**BASE, "sides_with_container_mm": 400}, {**BASE, "width_margin_mm": 50},
    [340, 3800], {},
])
def test_bad_baselines(block):
    with pytest.raises(CategoryDefaultsInvalid, match="baselines"):
        check_row({**ROW, "baselines": block})


JUNIOR = next(r for r in load_table()["rows"] if r["category_id"] == "50002787")


@pytest.mark.parametrize("title, variant, kind", [
    # the owner's two defaults of 2026-11-11 (titles of the 50002787 listing that day)
    ("안전성시험통과 주니어골프채 퍼터 어린이 골프클럽 아동 초등학생", None, "single_club"),
    ("아화 그린록 주니어 드라이버", "S(9-12세)", "single_club"),
    ("PGM 주니어 드라이버 하이브리드 골프클럽 카본파이버 샤프트", None, "single_club"),
    ("PGM 주니어골프클럽 풀세트6 핑크", "드라이버 단품", "single_club"),     # 단품 in the variant: alone
    ("3종세트 주니어 골프채 어린이 퍼터 아이언 드라이버 골프클럽", None, None),   # a set word: the set's box
    ("클리브랜드 주니어 라지 풀세트 7개 11~14세", None, None),
    ("US키즈골프 어린이 골프채 주니어 세트 가방포함 UL7 54사이즈 5클럽", None, None),
    ("어린이 골프채 3종 + 골프가방 세트 주니어 퍼터 아이언 드라이버 아동 캐디백", None, None),
    ("주니어 골프채 어린이", "드라이버+퍼터 2개", "two_clubs"),                # two clubs: a box for two (2026-11-11)
    ("PGM 주니어 골프 세트", "아이언", "single_club"),                        # the variant names one club
    ("키즈 어린이 주니어 골프채 퍼터 클럽 세트", "6-8세 아이언 6/7번", "single_club"),   # 5035551656
    ("키즈 어린이 주니어 골프채 퍼터 클럽 세트", "주니어 골프가방 블루", None),          # the bag: the larger box
    ("주니어골프채 연습용 어린이 초등학생골프채 퍼터 유아용 클럽", "6~8세 퍼터", "single_club"),  # 5447766140: not "클럽 6"
    ("3종세트 주니어 골프채 어린이 퍼터 아이언 드라이버", "5-8세 골프채 3종세트", None),     # 6232511226
    ("캘러웨이 XJ 주니어 골프채 풀세트 2026", "XJ2풀세트 (7개 구성)", None),              # 10573086064
    ("PGM 주니어 골프채 풀세트", "드라이버 10.5도", None),                    # a 풀세트's choice: the set's box
    ("어린이골프채 아기골프채 안전인증 교구 아이언 퍼터 우드 클럽", "퍼터 / 9호 / ORANGE", "single_club"),  # 4987660149
    ("엠유스포츠 밀키 주니어 골프채", None, None),                              # no club word: the set's box
    # 2026-11-12: an age, a height, a loft or a size after 클럽 is not a count of clubs (was the set's box, $709-729)
    ("[감씨]주니어 골프채 어린이 골프클럽 6~8세 드라이버", None, "single_club"),      # 5396141262
    ("어린이 주니어 골프채 아동 초등학생용 클럽 6-8세 퍼터", None, "single_club"),     # 4649618264
    ("어린이골프채 주니어 샌드 웨지 클럽 56도웨지 사용자 키 130-160cm", None, "single_club"),  # 6849582078
    ("주니어 UL7 단품 아이언 7번 아이언, 57 사이즈", None, "single_club"),
    ("US키즈골프 어린이 골프채 주니어 세트 가방포함 UL7 57사이즈 7클럽", None, None),  # the count stays
    ("캘러웨이 XJ2 주니어 풀세트 115CM-130CM (6개 세트) 2026", None, None),
    ("주니어 골프 세트 조절식 드라이버 3세 이상, Red", None, None),                # a set word: the set's box
])
def test_junior_single_club_or_set(title, variant, kind):
    found = default_kind(JUNIOR, title, variant)
    assert (found or {}).get("kind") == kind


def test_a_kind_fills_its_own_defaults_per_variant():
    s = {"name": "PGM 주니어골프클럽 풀세트6", "category": {"id": "50002787", "name": "주니어용클럽"},
         "options": {"variants": [{"id": "1", "name": "풀세트6 핑크"}, {"id": "2", "name": "드라이버 단품"}]},
         "measures": {"is_set": True, "weights": [], "dimensions": [], "references": [], "review": []}}
    by = {p["variant_id"]: p["fields"] for p in variant_measures(s, load_table())}
    assert by["1"]["package_length_mm"]["central"] == 1050 and "kind" not in by["1"]["package_length_mm"]
    assert by["2"]["package_length_mm"]["central"] == 900 and by["2"]["package_weight_g"]["kind"] == "single_club"
    assert by["2"]["package_weight_g"]["source"] == "category_default" and by["2"]["package_weight_g"]["confidence"] == 1


@pytest.mark.parametrize("kinds", [
    [{"kind": "x", "fields": ROW["fields"], "basis": "b"}],                                  # no match
    [{"kind": "x", "match": "(", "fields": ROW["fields"], "basis": "b"}],                    # not a regex
    [{"kind": "x", "match": "a", "fields": {}, "basis": "b"}],                               # no fields
    [{"kind": "x", "match": "a", "fields": ROW["fields"]}],                                  # no basis
    [{"kind": "x", "match": "a", "fields": ROW["fields"], "basis": "b", "size": 1}],         # unknown key
])
def test_bad_kinds(kinds):
    with pytest.raises(CategoryDefaultsInvalid, match="kind"):
        check_row({**ROW, "kinds": kinds})


def test_the_transform_takes_todays_default_and_keeps_the_rest():
    """5447766140 (2026-11-11): collected while "...클럽" + "6~8세" read as a count, its putter got the set's box;
    the kept run is never rewritten, so the transform takes today's default. A default already today's is kept as
    collected (its table_version too), and a seller's value is never touched."""
    s = {"name": "주니어골프채 연습용 어린이 초등학생골프채 퍼터 유아용 클럽", "category": {"id": "50002787"},
         "options": {"variants": [{"id": "1", "name": "6~8세 퍼터"}]}}
    table = load_table()
    old = {**JUNIOR["fields"]["package_length_mm"], "source": "category_default", "confidence": 1, "table_version": 1}
    seller = {"value": {"min": 1300, "max": 1300}, "source": "source_stated", "confidence": 5}
    got = current_defaults({"package_length_mm": old, "package_weight_g": seller}, s, "1", table)
    assert got["package_length_mm"]["central"] == 900 and got["package_length_mm"]["kind"] == "single_club"
    assert got["package_length_mm"]["table_version"] == JUNIOR["defaults_version"] and got["package_weight_g"] == seller
    same = {**JUNIOR["kinds"][0]["fields"]["package_length_mm"], "source": "category_default", "kind": "single_club",
            "table_version": 1}
    assert current_defaults({"package_length_mm": same}, s, "1", table)["package_length_mm"] == same


def test_a_restamped_default_carries_its_rows_version_not_the_tables():
    """2026-11-18: the row of 50002784 raised the table to 8; a default of another row restamped by the transform keeps
    its row's defaults_version (7), so a new row moves no other product; a row without one takes the table's. The same
    day the chipper row was measured (version 9): only its own defaults_version rose; its bands of version 10 kept
    defaults_version 9 (a band moves no default). 2026-11-19: the row of 50002797 (knit cardigans) raised it to 11, its
    own defaults_version 11; no other row moved. 2026-11-20: the row of 50002798 (windbreakers) raised it to 13;
    2026-11-21 the row of 50002799 (재킷, the same section) to 14. 2026-11-25 (the owner): 50002816's suit kind read
    narrower, the table 20; a kind's words only, no number moved, so its defaults_version stays 19 (as version 10's
    bands): no product is restamped for the version alone. 2026-11-25: the row of 50001740 (golf shoes) to 21, its own
    defaults_version 21. 2026-11-26: the row of 50002791 (lightweight stand bags) to 22. 2026-11-27: the shoes' `pair_of`
    block (no number moved) to 23, 50001740's defaults_version stays 21. 2026-11-27: the shoes' box from retail package
    sizes (37 x 23 x 14 cm) to 24, 50001740's defaults_version 24. 2026-11-28: the row of 50002793 (golf travel covers)
    to 25; its soft cover restamped on the pilot of 5 to 26; its wheeled kind restamped on the pilot of 30 to 27.
    2026-11-28 (the owner: ShopNShip ships in a box): the seven folded-garment rows boxed, the table 28, each of them
    28; 50002793 kept its numbers (only its basis word), so it stays 27. 2026-11-28 (the owner: multi-packs sold as
    listed): the row key `unit` on the four club rows, no number moved: the table 29, every defaults_version kept.
    2026-11-28 (the review of 28): the six folded-garment rows' package band max 1350 g, a band: the table 30, kept.
    2026-11-29: the row of 50002790 (golf Boston bags with a shoe compartment) to 31, its own defaults_version 31;
    its pilot of 5: the default box from the stated bodies and an own_box block, to 32. 2026-11-29: the row of
    50002814 (laser rangefinders) to 33, its own defaults_version 33. 2026-12-01: the row of 50002819 (character
    head covers) to 34, its own defaults_version 34; 2026-12-02 its pilot of 5: the driver box and kind small_cover,
    to 35; its pilot of 30: single iron covers, the alone small cover and kind plush, to 36; 2026-12-03 its pilot of
    100: the row's own box the plush one, kind flat_driver, to 37. 2026-12-06: the row of 50003353 (candles, one piece
    for a shared carton) to 38, its own defaults_version 38. 2026-12-11 (the Gifts pilot review): its vessel's tin words
    and floor_fill, no default moved, to 45, its defaults_version kept 43. 2026-12-11: the six rows of Choux's Home
    Scents (50003356, 50000968, 50003357, 50002677, 50002682, 50006997; the agent's, confidence 1) to 46, their own
    defaults_version 46. 2026-12-11: the row of 50003354 (candle accessories, one piece for a shared carton) to 47, its
    own defaults_version 47. 2026-12-12: its kind plate and incense_holder never a coaster, no other kind's number moved,
    to 48, its defaults_version kept 47. 2026-12-12: 50003353's kinds tealight and votive (the Tapers, Pillars &
    Tealights pilot), to 49, its defaults_version 49; the pilot of 30 to 50."""
    table = load_table()
    assert table["version"] == 50 and {r["category_id"]: r["defaults_version"] for r in table["rows"]} == {
        "50002788": 7, "50002787": 7, "50002670": 7, "50002783": 7, "50002784": 9, "50002797": 28, "50002798": 28,
        "50002799": 28, "50002796": 28, "50002802": 28, "50002801": 28, "50002816": 28,
        "50001740": 24, "50002791": 22, "50002793": 27, "50002790": 32,
        "50002814": 33, "50002819": 37, "50003353": 50,
        **{leaf: 46 for leaf in HOME_SCENTS}, "50003354": 47}
    assert row_version(table, JUNIOR) == 7 and row_version({"version": 9}, {k: v for k, v in JUNIOR.items()
                                                                            if k != "defaults_version"}) == 9
    for bad in (0, "7", 7.0, True):
        with pytest.raises(CategoryDefaultsInvalid, match="defaults_version"):
            check_row({**ROW, "defaults_version": bad})


@pytest.mark.parametrize("title, kind", [
    ("주니어 골프채2종세트 7번아이언 퍼터 어린이골프 아화골프", "two_clubs"),          # 8457258079: was the set's box
    ("주니어 7번아이언+어린이장갑 록스프랜드 2종세트", "two_clubs"),
    ("어린이 골프채 3종 + 골프가방 세트 주니어 퍼터 아이언 드라이버", None),
    ("캘러웨이 XT 주니어 풀세트 [10개+골프백]", None),
    ("주니어 2종 풀세트 가방포함", None),                                       # a bag: the set's box
])
def test_two_junior_clubs_get_a_box_for_two(title, kind):
    assert (default_kind(JUNIOR, title, None) or {}).get("kind") == kind


def test_iron_sets_take_the_sets_box_and_a_single_iron_its_own():
    """50002670 (the owner, 2026-11-14): a women's iron set 100 x 25 x 12 cm, 3.5 kg; an iron sold alone 98 x 11 x 8 cm,
    1 kg (the title screen leaves singles out; this is for one that slips through). In doubt, the set's box."""
    from package_measures import default_kind
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50002670")
    assert row["fields"]["package_length_mm"]["central"] == 1000 and row["fields"]["package_weight_g"]["central"] == 3500
    assert default_kind(row, "젝시오 13 여성 아이언 단품 5번", None)["kind"] == "single_club"
    assert default_kind(row, "젝시오 13 여성 아이언", "5번 단품")["kind"] == "single_club"
    for title in ("7아이언세트 단품 여성", "던롭 젝시오 13 레이디스 아이언 7개 세트", "포틴 TB5 6-P 단품"):
        assert default_kind(row, title, None) is None


def test_wedge_sets_take_the_sets_box_and_a_single_wedge_its_own():
    """50002783 (the owner, 2026-11-15): a set of 2-3 wedges 98 x 20 x 10 cm, 2.2 kg; one wedge 96 x 11 x 8 cm, 1 kg: a
    variant that sells one wedge of a set-or-single listing (단품, 개별, 싱글), or 단품 in a title with no set word."""
    from package_measures import default_kind
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50002783")
    assert row["fields"]["package_width_mm"]["central"] == 200 and row["fields"]["package_weight_g"]["central"] == 2200
    assert default_kind(row, "미즈노 JPX925 핫메탈 프로 웨지 단품", None)["kind"] == "single_club"
    assert default_kind(row, "BYBOMYA 단조 골프 웨지 개별 또는 세트", "개별 52도")["kind"] == "single_club"
    assert default_kind(row, "ALVO GOLF 웨지 세트 및 싱글", "싱글 56")["kind"] == "single_club"
    for title, variant in (("테일러메이드 MG5 웨지 SB 세트 3개", "52+56+60"), ("프로기아 웨지세트 단품", None),
                           ("BYBOMYA 단조 골프 웨지 개별 또는 세트", "세트 52/56/60"), ("웨지 3종 세트", "52도")):
        assert default_kind(row, title, variant) is None


WEDGES = next(r for r in load_table()["rows"] if r["category_id"] == "50002783")


@pytest.mark.parametrize("title, variant, siblings, kind", [
    ("미우라 포지드 웨지 2개세트", "2개 (52Y 56Y)", None, "two_wedges"),        # the variant's own count (11585678496)
    ("야마토 웨지 세트", "56 60 Degree Tarnish", None, "two_wedges"),          # two lofts in the value (13017295953)
    ("Mile High Life 웨지 세트", "Black Titanium Layer-50/56 Degrees", None, "two_wedges"),
    ("토호 웨지 2개 세트", "블랙", ["블랙", "실버"], "two_wedges"),              # the title's count, colours only
    ("웨지 4종 세트", "Black", None, "four_plus"),
    ("웨지 세트", "50/54/58/62", None, "four_plus"),
    ("웨지 세트", "G 52도 + S 56도 + L 60도", None, None),                       # three: the base box
    ("웨지 2개 세트", "52/56/60", ["52/56/60"], None),                         # the variant's own count first
    ("웨지 2개 세트", "블랙", ["52 56", "50 54 58"], None),                     # variants of other counts: in doubt
    ("PGM 웨지 48 50 52 54 56 58 60 62", "52 56 60 Set", None, None),          # never the title's lofts
    ("웨지 세트", "52-56", None, None),                                        # a range is no count
    ("웨지 52개 56개", "블랙", None, None),                                     # a loft read as a count
    ("웨지 2개 3개 세트", "블랙", None, None),                                  # 3+ anywhere
    ("웨지 2개 세트 캐디백", "블랙", None, None),
    ("BYBOMYA 웨지 개별 또는 세트", "개별 52도", None, "single_club"),          # single_club stays first
    # the W8 review (2026-11-17): three lofts before 세트 or after a model code's dash are three wedges, not two
    # (13830318407, 12918989466, 12178264810 took the two-wedge box); a lone shaft weight is no second loft
    ("밀리언 웨지 세트", "왼손 52 56 60 세트 1개", None, None),
    ("웨지 세트", "52 56 60세트", None, None),
    ("Mile High Life 웨지 세트", "LH01-52 56 60 Degree", None, None),
    ("웨지 세트", "50/56세트 / NSPRO 950 R", None, "two_wedges"),              # 10361963641
    ("웨지 세트", "50도 / Diamana 60 S", ["50도 / Diamana 60 S", "52도 / Diamana 60 S"], None),
    ("웨지 세트", "52도 Steelfiber 70", None, None),
    ("웨지 세트", "60 normal / 48°/52°/56°", None, None),                      # 13826807592: three, not four
])
def test_wedge_set_count_kinds(title, variant, siblings, kind):
    """C16 (the wedge-set review 2026-11-17, PACKAGE.md "Category defaults"): two wedges 98 x 15 x 10 cm, 1.7 kg; four to six the base box, 2.65 kg."""
    assert (default_kind(WEDGES, title, variant, siblings) or {}).get("kind") == kind


def test_wedge_count_kinds_values():
    two, four = (next(k for k in WEDGES["kinds"] if k["kind"] == n) for n in ("two_wedges", "four_plus"))
    assert [two["fields"][n]["central"] for n in FIELDS] == [920, 1700, 980, 150, 100] and two["lofts"] == [2, 2]
    assert [four["fields"][n]["central"] for n in FIELDS] == [1840, 2650, 980, 200, 100] and four["lofts"] == [4, 6]
    assert [k["kind"] for k in WEDGES["kinds"]] == ["single_club", "two_wedges", "four_plus"]


def test_loft_count():
    from package_measures import lofts
    assert [lofts(t) for t in ("52 56 degree (2PCS)", "Black Set (52 56 60)", "52-56", "50~54", "5256", "56cm 60g",
                               "LH01-56 Degree", "Silver / RH/50/54/58 Degrees Set")] == [2, 3, 0, 0, 0, 0, 1, 3]


@pytest.mark.parametrize("text, n", [
    # the W8 review (2026-11-17, 50002783 variant values): 세트 after a loft is no age, a model code's dash no range
    ("왼손 52 56 60 세트", 3), ("52 56 60세트", 3), ("52/56/60 세트", 3), ("50/56세트 / NSPRO 950 R", 2),
    ("LH01-52 56 60 Degree", 3), ("50 54 60세", 2), ("2개 (52Y 56Y)", 2),
    # a lone bare number is a shaft's weight or flex, not a loft
    ("50도 / Diamana 60 S", 1), ("52도 Steelfiber 70", 1), ("52도 / 스틸파이버 / i70 A", 1),
    ("60 normal / 48°/52°/56°", 3), ("크롬 / 52도09바운스+56도12바운스 (2개세트) / DIAMANA TM50 (L)", 2),
])
def test_loft_count_review(text, n):
    from package_measures import lofts
    assert lofts(text) == n


@pytest.mark.parametrize("lofts", [[1, 2], [3, 2], "2", [2.0, 2], [2]])
def test_kind_lofts_must_be_a_span(lofts):
    row = copy.deepcopy(WEDGES)
    row["kinds"][1]["lofts"] = lofts
    with pytest.raises(CategoryDefaultsInvalid):
        check_row(row)


@pytest.mark.parametrize("change", [
    lambda b: b.pop("basis"), lambda b: b.update(writes=["package_weight_g"]), lambda b: b.update(extra=1),
    lambda b: b.update(item_g={"min": 520, "max": 380}), lambda b: b.update(skip=["anything"]),
    lambda b: b.update(confidence={"labelled_sum": 4, "one_weight_times_count": 2}),
    lambda b: b.update(count_from=[]),
])
def test_compose_by_count_block_is_checked(change):
    row = copy.deepcopy(WEDGES)
    change(row["compose_by_count"])
    with pytest.raises(CategoryDefaultsInvalid):
        check_row(row)


def test_wedge_band_refuses_a_one_club_server_weight():
    """The band on the server path (variant_measures): a set page's 0.45 kg box is one wedge's; the default fills."""
    specs = {"category": {"id": "50002783"}, "name": "웨지 세트 52 56 60", "options": {"variants": []},
             "measures": {"is_set": True, "dimensions": [], "weights": [
                 {"value": {"min": 450, "max": 450}, "kind": "packed", "scope": "unknown", "quote": "Package Weight 0.45 kg",
                  "source": "description", "locator": {}, "binding": PRODUCT, "flags": []}]}}
    [v] = variant_measures(specs, load_table())
    f = v["fields"]["package_weight_g"]
    assert (f["source"], f["central"], f["reason"]) == ("category_default", 2200, "implausible_for_category")


def test_chipper_row_measured_and_its_band_refuses_a_shipping_weight():
    """2026-11-18, the chipper review: 33 of 59 chippers state the club's total, median 465 g, 358-548 g: the row's
    product weight is 380 / 470 / 560 and a stated weight outside 300-650 g is not the club (7004743758's notice
    "중량: 962g", an import's shipping weight); 12798869426's "중량: 457G" is still taken."""
    [row] = [r for r in load_table()["rows"] if r["category_id"] == "50002784"]
    assert [row["fields"]["product_weight_g"][k] for k in ("low", "central", "high")] == [380, 470, 560]
    assert row["fields"]["package_length_mm"]["low"] == 920 and row["defaults_version"] == 9
    assert row["plausible"]["product_weight_g"] == {"min": 350, "max": 600}                  # version 10, below

    def chipper(grams):
        s = specs([{**weight(grams), "unit": "g", "quote": f"중량: {grams}g", "source": "notice"}])
        return variant_measures({**s, "category": {"id": "50002784", "name": "치퍼"}}, load_table())[0]["fields"]
    f = chipper(962)["product_weight_g"]
    assert (f["source"], f["central"], f["reason"], f["table_version"]) == \
        ("category_default", 470, "implausible_for_category", 9)
    f = chipper(457)["product_weight_g"]
    assert (f["source"], f["value"]) == ("source_stated", {"min": 457, "max": 457})


def test_chipper_bands_refuse_a_small_parcel_and_a_head_weight():
    """2026-11-18, the review of the 100-chipper scroll (bands only, table version 10, defaults_version 9): the
    shortest stated club is 32 in (813 mm), the lightest 358 g, the 51 stated club totals 358-582.5 g. rockible
    13261416672's Amazon "Item Package Dimensions 13.77 x 5.9 x 2.75 inches" / "Package Weight 0.3 Pounds" (350 x 150
    x 70 mm, 136 g) cannot hold its 90 cm club: the box is refused whole and the weight, the defaults fill ($139 -> $259
    on the default box). MYKUJA 13551983071's "Item Weight 330 Grams" is the head (MAZEL 11775287147 types 헤드 무게
    330g): refused, the 470 g default."""
    import json
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    table = load_table()
    [row] = [r for r in table["rows"] if r["category_id"] == "50002784"]
    assert row["plausible"] == {"product_weight_g": {"min": 350, "max": 600}, "package_weight_g": {"min": 350,
                                "max": 5000}, "package_length_mm": {"min": 850, "max": 1500}}
    assert row["defaults_version"] == 9 and table["version"] >= 10
    before = copy.deepcopy(table)
    for r in before["rows"]:
        if r["category_id"] == "50002784":
            r["plausible"] = {"product_weight_g": {"min": 300, "max": 650}}      # version 9's band

    def collected(pid):
        with open(os.path.join(here, "fixtures", "collected", f"{pid}.json"), encoding="utf-8") as f:
            return json.load(f)["specs"]
    specs_r = collected("13261416672")
    [old] = variant_measures(specs_r, before)
    assert [round(old["fields"][n]["value"]["max"]) for n in FIELDS[1:]] == [136, 350, 150, 70]
    got = current_bands(on_scale(old["fields"]), specs_r, old["variant_id"], table)
    assert [(n, got[n]["source"], got[n]["central"], got[n]["reason"], got[n]["table_version"]) for n in FIELDS[1:]] \
        == [("package_weight_g", "category_default", 1000, "implausible_for_category", 9),
            ("package_length_mm", "category_default", 960, "implausible_for_category", 9),
            ("package_width_mm", "category_default", 110, "box_not_whole", 9),
            ("package_height_mm", "category_default", 80, "box_not_whole", 9)]
    assert [v["fields"]["package_length_mm"]["reason"] for v in variant_measures(specs_r, table)] == \
        ["implausible_for_category"]                                       # collected today: the same
    specs_m = collected("13551983071")
    for v in variant_measures(specs_m, before):
        assert v["fields"]["product_weight_g"]["value"]["max"] == 330
        f = current_bands(on_scale(v["fields"]), specs_m, v["variant_id"], table)["product_weight_g"]
        assert (f["source"], f["central"], f["reason"]) == ("category_default", 470, "implausible_for_category")


def test_server_box_out_of_band_is_refused_whole():
    """C11 on the server path: 13372006463's one-wedge box 37.2 x 2 x 1 in (25 mm high) on a set's page; the three
    sides go to the default together (box_not_whole), never 945 x 51 mm beside a default height."""
    specs = {"category": {"id": "50002783"}, "name": "웨지 세트 52 56 60", "options": {"variants": []},
             "measures": {"is_set": True, "weights": [], "dimensions": [
                 {"values": [944.88, 50.8, 25.4], "kind": "packed", "quote": "- Item Package Dimensions L x W x H : "
                  "37.2 x 2 x 1 inches", "source": "description", "locator": {}, "binding": PRODUCT, "flags": []}]}}
    [v] = variant_measures(specs, load_table())
    assert [(v["fields"][n]["central"], v["fields"][n]["reason"]) for n in FIELDS[2:]] == \
        [(980, "box_not_whole"), (200, "box_not_whole"), (100, "implausible_for_category")]


# ---- D1 (2026-11-17, the resend review): a weight the listing states once, against the variant's count ----------

def test_count_kind_and_band():
    """A stated weight of n wedges is plausible from n x 380 g (compose_by_count item_g.min) to the count kind's
    high, or n + 1 clubs' lowest when more: two 760-1140 / 760-2200 (Yamato's 2-packs state 1.11 and 1.13 kg),
    three (the base row) 1140-2800 / 1140-3800, four+ 1520-2800 / 1520-3600."""
    from package_measures import count_band, count_kind
    two, four, single = (next(k for k in WEDGES["kinds"] if k["kind"] == n)
                         for n in ("two_wedges", "four_plus", "single_club"))
    assert count_band(WEDGES, count_kind(WEDGES, two, "50 56 Degree")) == {
        "product_weight_g": (760, 1140), "package_weight_g": (760, 2200)}
    assert count_band(WEDGES, count_kind(WEDGES, None, "50 54 58 Degree Set")) == {
        "product_weight_g": (1140, 2800), "package_weight_g": (1140, 3800)}
    assert count_kind(WEDGES, four, "4개 세트")[0] == 4 and count_kind(WEDGES, four, "48 52 56 60 64")[0] == 5
    assert count_kind(WEDGES, None, "3PCS") == (3, None)
    # the base row's count not named (a colour, a shaft, a title's lofts): no band; a single club: none
    assert count_kind(WEDGES, None, "Black") is None and count_kind(WEDGES, None, "") is None
    assert count_kind(WEDGES, single, "52도 단품") is None
    other = next(r for r in load_table()["rows"] if r["category_id"] == "50002788")
    assert count_kind(other, None, "52 56 60") is None


def test_off_count_puts_a_product_scope_weight_back():
    """The server's product-scope weight outside the count's band goes back to the default; one bound to the variant
    stays (13312228253's "Item Weight: 4 Pounds" is the 3-piece's 1814 g: on a pair it would be refused)."""
    from package_measures import off_count
    stated = {"value": {"min": 1814, "max": 1814}, "source": "source_stated", "confidence": 4, "kind": "unknown",
              "quote": "Item Weight: 4 Pounds", "from": "description_table", "binding": {"scope": "product"}}
    two = next(k for k in WEDGES["kinds"] if k["kind"] == "two_wedges")
    band = {"product_weight_g": (760, 1140)}
    out, back = off_count({"product_weight_g": stated}, band, WEDGES, two, 7)
    assert back == ["product_weight_g"] and out["product_weight_g"]["central"] == 920
    assert out["product_weight_g"]["kind"] == "two_wedges"
    assert out["product_weight_g"]["compared"]["rejected"] == "implausible_for_count"
    bound = {**stated, "binding": {"scope": "variants", "variant_ids": ["1"]}}
    assert off_count({"product_weight_g": bound}, band, WEDGES, two, 7) == ({"product_weight_g": bound}, [])


def test_a_band_added_after_the_collection_reaches_the_product():
    """7004743758 (Ben Sayers XF, an import), 2026-11-18: collected before the chipper row had a band, its notice's
    "중량: 962g" (the shipping weight) was the product weight. Prepared again, today's band refuses it as collection
    would now (current_bands), the default fills; a value inside the band and a row without one stay."""
    import json
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "fixtures", "collected", "7004743758.json"), encoding="utf-8") as f:
        specs = json.load(f)["specs"]
    table = load_table()
    before = copy.deepcopy(table)
    for r in before["rows"]:
        r.pop("plausible", None) if r["category_id"] == "50002784" else None
    [old] = variant_measures(specs, before)                               # as collected that day
    assert old["fields"]["product_weight_g"]["quote"] == "중량: 962g"
    got = current_bands(on_scale(old["fields"]), specs, old["variant_id"], table)
    f = got["product_weight_g"]
    assert (f["source"], f["central"], f["reason"], f["table_version"]) == \
        ("category_default", 470, "implausible_for_category", 9)
    assert [c["value"]["max"] for c in f["contradiction"]] == [962]
    assert got == current_defaults(got, specs, old["variant_id"], table)   # today's default: nothing restamped
    assert {n: got[n] for n in FIELDS[1:]} == {n: on_scale(old["fields"])[n] for n in FIELDS[1:]}
    assert current_bands(on_scale(old["fields"]), specs, old["variant_id"], before) == on_scale(old["fields"])
    inside = {**old["fields"], "product_weight_g": {**old["fields"]["product_weight_g"],
                                                    "value": {"min": 457.0, "max": 457.0}}}
    assert current_bands(inside, specs, old["variant_id"], table) == inside


def test_a_band_added_later_refuses_a_whole_box():
    """current_bands as variant_measures: one side of a stated box out of the row's band refuses the three (C11's
    13372006463, 37.2 x 2 x 1 in on a wedge set's page, had it been collected before 50002783's band)."""
    table = load_table()
    before = copy.deepcopy(table)
    for r in before["rows"]:
        r.pop("plausible", None)
    s = {**specs(dimensions=[box([94.488, 5.08, 2.54])], is_set=True), "category": {"id": "50002783"},
         "name": "웨지 세트 52 56 60"}
    [old] = variant_measures(s, before)
    assert old["fields"]["package_height_mm"]["source"] == "source_stated"
    got = current_bands(on_scale(old["fields"]), s, None, table)
    assert [(got[n]["source"], got[n]["reason"]) for n in FIELDS[2:]] == [
        ("category_default", "box_not_whole"), ("category_default", "box_not_whole"),
        ("category_default", "implausible_for_category")]


def test_the_knit_cardigan_row_is_the_owners():
    """50002797 (the owner, 2026-11-19): a folded knit; the parcel never under 300 g (plausible min). 2026-11-28 (the
    owner: ShopNShip ships in a box): the central box 31 x 26 x 8 cm (was a 28 x 22 x 4 cm mailer), the package + 150 g
    of carton, the knit's own weight unchanged."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50002797")
    check_row(row)
    got = {f: (v["low"], v["central"], v["high"]) for f, v in row["fields"].items()}
    assert got == {"product_weight_g": (250, 400, 800), "package_weight_g": (450, 550, 1050),
                   "package_length_mm": (280, 310, 380), "package_width_mm": (240, 260, 290),
                   "package_height_mm": (70, 80, 120)}
    assert row["plausible"] == {"package_weight_g": {"min": 300, "max": 1350}}   # 1350 since 2026-11-28
    assert (row["approved_by"], row["approved_at"], row["defaults_version"]) == ("owner", "2026-11-19", 28)
    assert "baselines" not in row and [k["kind"] for k in row["kinds"]] == ["insulated"]


def test_the_windbreaker_row_is_the_knits_values():
    """50002798 (2026-11-20, the owner gave the section and delegated the rest): a folded windbreaker in the knit's
    box, the parcel never under 300 g; a lined, quilted or fleece jumper the knit's insulated box. Appended last
    (ONBOARDING A1). 2026-11-28: the knit's box, 31 x 26 x 8 cm (was the 28 x 22 x 4 cm mailer)."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50002798")
    check_row(row)
    got = {f: (v["low"], v["central"], v["high"]) for f, v in row["fields"].items()}
    assert got == {"product_weight_g": (150, 350, 800), "package_weight_g": (450, 550, 1050),
                   "package_length_mm": (280, 310, 380), "package_width_mm": (240, 260, 290),
                   "package_height_mm": (70, 80, 120)}
    assert row["plausible"] == {"package_weight_g": {"min": 300, "max": 1350}}
    assert (row["approved_by"], row["approved_at"], row["defaults_version"]) == ("owner", "2026-11-20", 28)
    # the six Home Scents rows (2026-12-11) after the candles, then the accessories' row
    assert [r["category_id"] for r in load_table()["rows"]][-20:-7] == ["50002798", "50002799", "50002796", "50002802",
                                                                      "50002801", "50002816", "50001740", "50002791",
                                                                      "50002793", "50002790", "50002814", "50002819",
                                                                      "50003353"]
    assert (default_kind(row, "여성 골프 기모 방한 바람막이 점퍼", "블랙 / M") or {}).get("kind") == "insulated"
    assert default_kind(row, "여성 골프 바람막이 경량 아노락", "블랙 / M") is None



@pytest.mark.parametrize("title, variant, kind", [
    ("레노마골프 여성 조직감 방풍 집업 니트 블랙 가디건 RWSCN8208", "블랙 / 90", "insulated"),     # windproof-lined
    ("[벤제프]여성 와이드카라 다운 가디건 BP5MWSC806", "90", "insulated"),                         # goose down
    ("여성 골프가디건 꽈베기 니트 가디건 여자골프복", "그린 / L(55-66)", None),                     # a plain knit
    ("[울시] 여성 라이트웨이트 데일리 가디건 4종 택1", "네이비 / 90", None),
])
def test_an_insulated_knit_gets_the_bigger_box(title, variant, kind):
    """2026-11-20, the owner's word on the pilot report: a lined, down or padded knit cardigan ships in a bigger box
    than a plain knit. 2026-11-28 (ShopNShip ships in a box): 33 x 27 x 10 cm at 0.85 kg (was 30 x 24 x 6, 0.7 kg), a
    plain knit 31 x 26 x 8 cm at 0.55 kg."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50002797")
    got = default_kind(row, title, variant)
    assert (got or {}).get("kind") == kind
    if got:
        assert got["fields"]["package_weight_g"]["central"] == 850 and got["fields"]["package_height_mm"]["central"] == 100


def test_the_jacket_row_is_the_windbreakers():
    """50002799 재킷 (2026-11-21, the owner's decision: the same section as 50002798): the windbreaker row, its own
    defaults_version 14, appended last; boxed with it 2026-11-28, defaults_version 28."""
    rows = {r["category_id"]: r for r in load_table()["rows"]}
    row, wind = rows["50002799"], rows["50002798"]
    check_row(row)
    assert row["fields"] == wind["fields"] and row["plausible"] == wind["plausible"] and row["kinds"] == wind["kinds"]
    assert (row["approved_at"], row["defaults_version"]) == ("2026-11-21", 28)
    assert load_table()["rows"][-19]["category_id"] == "50002799"


def test_the_long_sleeve_top_row_is_a_lighter_windbreakers():
    """50002796 (2026-11-21, the owner gave the section, the values on his delegation): the windbreakers' kind, a
    lighter top (250 g central), the parcel never under 300 g, appended last. 2026-11-28 (ShopNShip ships in a box): a
    folded top's own box, 31 x 26 x 5 cm (a top folds thinner than a jumper's 8 cm), the package + 150 g of carton;
    its defaults_version 28."""
    rows = {r["category_id"]: r for r in load_table()["rows"]}
    row, wind = rows["50002796"], rows["50002798"]
    check_row(row)
    got = {f: (v["low"], v["central"], v["high"]) for f, v in row["fields"].items()}
    assert got["product_weight_g"] == (120, 250, 600) and got["package_weight_g"] == (450, 500, 950)
    assert {f: v for f, v in got.items() if "weight" not in f} == {
        "package_length_mm": (280, 310, 380), "package_width_mm": (240, 260, 290), "package_height_mm": (40, 50, 90)}
    assert row["kinds"] == wind["kinds"] and (row["approved_at"], row["defaults_version"]) == ("2026-11-21", 28)
    assert load_table()["rows"][-18]["category_id"] == "50002796"


def test_the_skirt_row_is_the_tops_box_with_a_lighter_garment():
    """50002802 (2026-11-22, Golf Skirts & Culottes): the tops' box and kind insulated, a skirt 120 / 200 / 500 g,
    appended last; boxed with the tops 2026-11-28 (31 x 26 x 5 cm), its defaults_version 28."""
    rows = {r["category_id"]: r for r in load_table()["rows"]}
    row, top = rows["50002802"], rows["50002796"]
    assert row["fields"]["product_weight_g"] == {"low": 120, "central": 200, "high": 500}
    assert {k: v for k, v in row["fields"].items() if k != "product_weight_g"} == \
        {k: v for k, v in top["fields"].items() if k != "product_weight_g"}
    assert row["kinds"][0]["fields"] == top["kinds"][0]["fields"] and row["defaults_version"] == 28
    assert load_table()["rows"][-17]["category_id"] == "50002802"


def test_the_pants_row_is_the_skirts_box_with_a_heavier_pair():
    """50002801 (2026-11-23, Golf Pants): a pair 250 / 380 / 700 g, the skirts' kind insulated, appended last.
    2026-11-28 (ShopNShip ships in a box): a folded pair's box, 31 x 26 x 6 cm (was a 30 x 24 x 5 cm mailer), the
    package + 150 g of carton; its defaults_version 28."""
    rows = {r["category_id"]: r for r in load_table()["rows"]}
    row, skirt = rows["50002801"], rows["50002802"]
    check_row(row)
    assert row["fields"]["product_weight_g"] == {"low": 250, "central": 380, "high": 700}
    assert row["fields"]["package_weight_g"] == {"low": 500, "central": 630, "high": 1050}
    assert [row["fields"][f]["central"] for f in ("package_length_mm", "package_width_mm", "package_height_mm")] == [
        310, 260, 60]
    assert row["kinds"][0]["fields"] == skirt["kinds"][0]["fields"] and row["defaults_version"] == 28
    assert (default_kind(row, "남성 골프 기모 바지 겨울", "블랙 / 32") or {}).get("kind") == "insulated"
    assert load_table()["rows"][-16]["category_id"] == "50002801"


def test_the_rainwear_row_and_its_suit_and_light_kinds():
    """50002816 (2026-11-24, Rainwear & Midlayers; reviewed on the 30 pilot drafts 2026-11-25): one rain coat 200 / 350 /
    700 g in a 28 x 22 x 5 cm mailer, a rain suit the heavier box, a poncho, cape or rain skirt the lighter one; its own
    defaults_version 19 (the 2026-11-25 review restamps its drafts; the suit kind's words narrowed the same day, table
    version 20, moved no number), appended last. 2026-11-28 (ShopNShip ships in a box): the coat 31 x 26 x 6 cm, 600
    g; the suit 33 x 27 x 10 cm, 1000 g; the light kind 26 x 21 x 5 cm, 430 g; defaults_version 28."""
    row = {r["category_id"]: r for r in load_table()["rows"]}["50002816"]
    check_row(row)
    assert row["fields"]["product_weight_g"] == {"low": 200, "central": 350, "high": 700}
    assert row["fields"]["package_weight_g"] == {"low": 450, "central": 600, "high": 1050}
    assert [row["fields"][f]["central"] for f in ("package_length_mm", "package_width_mm", "package_height_mm")] == [
        310, 260, 60]
    centrals = {k["kind"]: [k["fields"][f]["central"] for f in FIELDS[1:]] for k in row["kinds"]}
    assert centrals == {"suit": [1000, 330, 270, 100], "light": [430, 260, 210, 50]}
    assert (row["approved_at"], row["defaults_version"]) == ("2026-11-25", 28)
    assert (default_kind(row, "남성 골프 비옷 우의 상하세트 레인슈트", "블랙 / L") or {}).get("kind") == "suit"
    assert (default_kind(row, "골프비옷 여성골프우비 판초 캐디우비", "카키 / FREE") or {}).get("kind") == "light"
    assert (default_kind(row, "레인스커트 비치마 방수", None) or {}).get("kind") == "light"
    assert default_kind(row, "여성 골프 레인코트 롱 후드", "네이비 / M") is None
    assert load_table()["rows"][-15]["category_id"] == "50002816"


@pytest.mark.parametrize("title, variant, kind", [
    # 2026-11-25 (the owner: "Все рекомендации"): a seller's search keyword is no suit
    ("골프 비치마 1개 남녀공용 레인스커트 골프선물세트 골프악세사리", None, "light"),             # 9595746260: a gift set
    ("골프레인슈트 여성골프우비 레인코트 판초우의 케이프 필드가", "핑크 / 선택안함", "light"),      # 10603405721: a cape
    ("골프레인슈트 여성골프우비 레인코트 판초우의 케이프 필드가", "네이비 / 치마선택", "light"),    # its cape + skirt
    ("남성 골프우비 골프비옷 레인슈트 레인코트", "블랙", None),                                   # 13415919469: a long coat
    ("골프레인스커트 골프비치마 방수 우비치마 골프비옷 남녀 빅사이즈 필드가", "레인슈트 미선택+비치마", "light"),  # 10608961987
    ("남성 골프 레인 자켓 우비 빅사이즈 방수 방풍 바람막이 웨이스트백 세트 라이트베이지, XL", None, None),  # 11428436186
    ("남녀공용 골프 필드 비옷 우비 레인코트 레인슈트 세트 스포츠 라운딩 캐디 바람막이", "2.우비 레인코트 / 블랙 / L",
     None),                                                                                    # 8785829126's coat
    # unmoved: a suit + skirt, a real suit, a two-piece of light shells
    ("골프레인스커트 골프비치마 방수 우비치마 골프비옷 남녀 빅사이즈 필드가", "핑크 레인슈트+비치마", "suit"),
    ("남녀공용 골프 필드 비옷 우비 레인코트 레인슈트 세트 스포츠 라운딩 캐디 바람막이", "1.우비 상하의세트 / 블랙 / L",
     "suit"),
    ("남성 골프 우비 골프비옷 우의 레인슈트 레인코트 상하세트", "H18비옷세트(화이트) XL", "suit"),       # 11892432250
    ("레인슈트 고급 골프비옷 우의 상하세트 우비 바지 휴대용 남자 남성 공용 판초방수배달사계절", None, "suit"),  # 11224910780
    ("스컬독 남녀공용 판초우의 비치마 투피스 세트 초경량 레인코트 우비 비옷 레인슈트 바람막이", "CC 판초상의 + 비치마 블랙",
     "suit"),                                                                                  # 12182231084
    ("여름 골프비옷 세트 판초형 레인후드 스커트 남녀공용 방수 우비 핑크팡", "베이지셋트", "suit"),     # 10436091287
    ("타이틀리스트 남성 골프 2WAY 기능성 레인웨어 비옷상하의세트 전용수납백포함 화이트/블랙", None, "suit"),  # 13017338819
    ("선덜랜드 남성 필드 골프 비옷 레인코트/비옷세트 9종 택1", "01_16151RC41_차콜 / 95", "suit"),     # 5505177592
    # the variant's own two garments win over a title naming one coat or poncho (the fixer, 2026-11-25)
    ("골프 우비 레인코트 남녀공용", "상하세트 / 블랙 / L", "suit"),
    ("골프 레인코트 우의", "레인슈트(상하) / L", "suit"),
    ("골프 레인 판초", "판초+바지 세트", "suit"),
    ("레인 코트 상하세트", "코트", None),                                     # the variant names the coat alone
    ("골프 레인코트", "상하 미선택", None),                                    # the suit deselected
])
def test_a_rainwear_search_keyword_is_no_suit(title, variant, kind):
    """2026-11-25 (the owner: "Все рекомендации"): 레인슈트 and 세트 are search keywords on rain skirts, capes, coats and
    a coat with a waist bag; they took the suit's 850 g box and a higher price. A 세트 after 선물 / a bag / 파우치 is no
    suit word; the suit is not taken where the text names one coat, poncho, cape or cloak and no second garment, or
    where the suit is deselected (레인슈트 미선택). A real suit, a suit + skirt and a two-piece set stay suit; a variant
    naming the two garments ("상하세트", "판초+바지") is the suit whatever its title names (`always`)."""
    row = {r["category_id"]: r for r in load_table()["rows"]}["50002816"]
    assert (default_kind(row, title, variant) or {}).get("kind") == kind


def test_the_golf_shoes_row():
    """50001740 (2026-11-25, BOA spikeless golf shoes; the owner: yes to the agent's box, reviewed after the pilot): one
    pair in the maker's shoe box, 1.3 kg with the box. Appended last (ONBOARDING A1). The box 2026-11-27 from six retail
    package sizes (the owner had none to measure): 37 x 23 x 14 cm, was 34 x 23 x 13."""
    row = load_table()["rows"][-14]
    assert row["category_id"] == "50001740"
    check_row(row)
    got = {f: (v["low"], v["central"], v["high"]) for f, v in row["fields"].items()}
    assert got == {"product_weight_g": (600, 800, 1100), "package_weight_g": (1000, 1300, 1600),
                   "package_length_mm": (340, 370, 390), "package_width_mm": (200, 230, 280),
                   "package_height_mm": (120, 140, 150)}
    assert (row["approved_by"], row["approved_at"], row["defaults_version"]) == ("owner", "2026-11-25", 24)
    assert "kinds" not in row and "baselines" not in row


def test_the_lightweight_stand_bags_row():
    """50002791 (2026-11-26, the agent's, ONBOARDING.md E1): one stand bag in a carton fitted to its body, 95 x 35 x 30
    cm, 3.3 kg; the bag 2.3 kg (the OCR of 7 sellers' images: 1.4-2.7 kg, body 87-88 cm). Appended last."""
    row = load_table()["rows"][-13]
    assert row["category_id"] == "50002791"
    check_row(row)
    got = {f: (v["low"], v["central"], v["high"]) for f, v in row["fields"].items()}
    assert got == {"product_weight_g": (1400, 2300, 2900), "package_weight_g": (2400, 3300, 4200),
                   "package_length_mm": (900, 950, 1250), "package_width_mm": (300, 350, 380),
                   "package_height_mm": (250, 300, 330)}
    assert (row["approved_by"], row["approved_at"], row["defaults_version"]) == ("agent", "2026-11-26", 22)


def test_the_golf_travel_covers_row_and_its_wheeled_kind():
    """50002793 (2026-11-28, the agent's, ONBOARDING.md E1): a soft cover folded in a mailer, restamped on the pilot of
    5 from the covers' stated weights (350-950 g, median 500) and package (35 x 25 x 5 cm) to 38 x 28 x 8 cm, 850 g.
    The pilot of 30: the Korean wheeled covers state 1.28 kg (6476278408) and 1.5 kg (7820920688) on a 35 x 20-21 cm
    wheel base, so the kind wheeled is 40 x 25 x 25 cm, 1.8 kg (was a padded cover's 56 x 46 x 24 cm, 4 kg, billed
    12.36 kg); the padded box stays for Bag Boy's T-series (kind wheeled_padded, read first). Appended last."""
    row = load_table()["rows"][-12]
    assert row["category_id"] == "50002793"
    check_row(row)
    got = {f: (v["low"], v["central"], v["high"]) for f, v in row["fields"].items()}
    assert got == {"product_weight_g": (300, 550, 1000), "package_weight_g": (500, 850, 1400),
                   "package_length_mm": (250, 380, 500), "package_width_mm": (200, 280, 400),
                   "package_height_mm": (50, 80, 150)}
    assert (row["approved_by"], row["approved_at"], row["defaults_version"]) == ("agent", "2026-11-28", 27)
    assert [k["kind"] for k in row["kinds"]] == ["wheeled_padded", "wheeled"]
    padded, wheeled = row["kinds"]
    assert {f: v["central"] for f, v in padded["fields"].items()} == {
        "product_weight_g": 3300, "package_weight_g": 4000, "package_length_mm": 560, "package_width_mm": 460,
        "package_height_mm": 240}
    assert {f: (v["low"], v["central"], v["high"]) for f, v in wheeled["fields"].items()} == {
        "product_weight_g": (1000, 1400, 2500), "package_weight_g": (1300, 1800, 3000),
        "package_length_mm": (350, 400, 560), "package_width_mm": (210, 250, 460),
        "package_height_mm": (150, 250, 300)}
    for title in ("케이로 PGM 골프백 항공커버 바퀴형 이동 고급 폴딩식", "피스탑 골프투어 이동바퀴 골프가방 항공커버 블랙",
                  "트래블 골프 백 항공 커버 이동식 골프 캐디 백 커버", "골프 항공커버 여행 가방 클럽 트래블백 - 롤링 골프백",
                  "커터앤벅 보호쿠션 바퀴달린항공백 / 항공커버 / 여행필수 CBU3AAC377"):
        assert (default_kind(row, title, None) or {}).get("kind") == "wheeled", title
    for title in ("테크스킨 경량 트레블 골프백 항공커버", "핑 골프백 항공커버 골프가방 커버 파우치 일체형 일반형 바퀴형 스탠드백 호환"):
        assert default_kind(row, title, None) is None, title


def test_no_soft_row_prices_a_mailer():
    """2026-11-28 (the owner: ShopNShip ships in a box, "отправляет в коробке"; ShopNShip trims the arriving box to
    the contents and takes no packing instructions): a soft item's default box is the item as folded + walls, never a
    flat mailer. Every row whose basis says "folded", and each of its kinds, has a central box at least 5 cm high
    billing at least 0.5 kg by volume (FedEx's divisor 5000). The garments' mailers failed it (28 x 22 x 4 cm, 0.49 kg);
    the lightest box today is the rain poncho's 26 x 21 x 5 cm, 0.546 kg. A new soft category's row is caught here."""
    table = load_table()
    folded = [r for r in table["rows"] if "folded" in r["basis"]]
    assert {"50002797", "50002798", "50002799", "50002796", "50002802", "50002801", "50002816",
            "50002793"} <= {r["category_id"] for r in folded}
    for row in folded:
        for name, fields in [(None, row["fields"])] + [(k["kind"], k["fields"]) for k in row.get("kinds") or []]:
            length, width, height = (fields[f]["central"] for f in FIELDS[2:])
            where = (row["category_id"], name, (length, width, height))
            assert height >= 50, where
            assert length * width * height / 1000 / 5000 >= 0.5, where


@pytest.mark.parametrize("title, kind", [
    ("신형 백보이 골프 T500 항공백 트래블커버 항공커버", "wheeled_padded"),   # 6255992132: sent on the soft box, $329
    ("백 보이 T750 항공 트래블 커버", "wheeled_padded"),                      # 7640257416 (the probe)
    ("Bag Boy T-10 Hard Top Travel Cover", "wheeled_padded"),
    ("[1+1] 힐크릭 골프 항공커버 트래블커버 레터링디자인", None),             # 11146858238: '바퀴백&일반캐디백&스탠드백'
    ("볼빅 항공커버 국가대표 코리아 에디션 골프 트래블커버 항공백", None),     # 11178849743: 형태 ticks 바퀴형커버 too
    ("로사센 잘보이는 골프백 항공 커버 T50", None),                           # 보이는: no Bag Boy
    ("골프 캐디백 보이 항공커버 T10", None),                                  # made up: 캐디백 + 보이, no Bag Boy
    ("백보이 항공커버 ST100 수납백", None),                                   # made up: ST100 is no T model code
    ("백보이 항공커버 T500B", None),                                          # made up: no T code glued to a letter
    ("BagBoy t-750 travel cover", "wheeled_padded"),                         # made up: the brand glued, a lower t
])
def test_a_bag_boy_t_cover_is_padded_and_on_wheels(title, kind):
    """2026-11-28, the travel covers' pilot of 30: Bag Boy T500 6255992132 rolls on wheels its title never names (the
    description: '부드럽게 굴러가는 롤링휠'; its spec row 형태 says 소프트커버), so the model is the word. The
    description and 형태 are not read: Hillcreek 11146858238's images say '바퀴백&일반캐디백&스탠드백' and
    '*항공커버에 바퀴와 손잡이가 달려 있지 않습니다' (it fits a wheeled bag, it has no wheels), and 형태 is a search filter
    soft covers tick 바퀴형커버 in (Volvik 11178849743 '소프트커버, 방수커버, 바퀴형커버')."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50002793")
    assert (default_kind(row, title, None) or {}).get("kind") == kind


def test_a_wheeled_cover_collected_on_version_26_takes_the_light_box():
    """2026-11-28, the pilot of 30: PISTOP 6476278408 (collected on version 26: 56 x 46 x 24 cm, 4 kg, billed 12.36 kg,
    $319 at W24,000) is prepared again on the kind wheeled's 40 x 25 x 25 cm, 1.8 kg (5.0 kg, $189); a soft cover's
    default of version 26 stays as collected (the soft numbers did not move)."""
    table = load_table()
    row = next(r for r in table["rows"] if r["category_id"] == "50002793")
    old = {"package_length_mm": {"low": 500, "central": 560, "high": 700, "source": "category_default",
                                 "confidence": 1, "kind": "wheeled", "table_version": 26}}
    specs = {"name": "피스탑 골프투어 이동바퀴 골프가방 항공커버 블랙", "category": {"id": "50002793"},
             "options": {"variants": [{"id": "1", "name": "블랙"}, {"id": "2", "name": "레드"}]}}
    got = current_defaults(old, specs, "1", table)["package_length_mm"]
    assert (got["central"], got["kind"], got["table_version"]) == (400, "wheeled", 27)
    soft = {"package_length_mm": {**row["fields"]["package_length_mm"], "source": "category_default", "confidence": 1,
                                  "table_version": 26}}
    specs = {**specs, "name": "테크스킨 경량 트레블 골프백 항공커버 네온오렌지"}
    assert current_defaults(soft, specs, "1", table) == soft


def test_a_bag_boy_cover_collected_on_the_soft_box_takes_the_padded_one():
    """2026-11-28, the pilot of 30: Bag Boy T500 6255992132 was collected on version 26 with the soft default (38 x 28 x
    8 cm, 850 g: W159,200 $329), its title naming no wheels; prepared again it takes the kind wheeled_padded's 56 x 46 x
    24 cm, 4 kg, table version 27."""
    table = load_table()
    row = next(r for r in table["rows"] if r["category_id"] == "50002793")
    old = {name: {**row["fields"][name], "source": "category_default", "confidence": 1, "table_version": 26}
           for name in ("package_length_mm", "package_weight_g")}
    specs = {"name": "신형 백보이 골프 T500 항공백 트래블커버 항공커버", "category": {"id": "50002793"},
             "options": {"variants": [{"id": "1", "name": None}]}}
    got = current_defaults(old, specs, "1", table)
    assert [(got[f]["central"], got[f]["kind"], got[f]["table_version"])
            for f in ("package_length_mm", "package_weight_g")] == [(560, "wheeled_padded", 27),
                                                                    (4000, "wheeled_padded", 27)]


def test_the_stand_bags_own_box_block():
    """2026-11-27, the pilot of 30: the box from the bag's stated body + margins, the package the bag + 1 kg of
    carton (description_measures.own_box); whole, approved, never beside baselines."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50002791")
    own = row["own_box"]
    assert (own["carton_g"], own["length_margin_mm"], own["side_margin_mm"]) == (1000, 50, 20)
    assert (own["long_mm"], own["side_mm"], own["weight_g"]) == ([800, 1000], [180, 450], [800, 4500])   # side 180: the stand-bag 100 review, 2026-11-27
    assert row["plausible"]["product_weight_g"] == {"min": 800, "max": 4500}
    for bad in ({k: v for k, v in own.items() if k != "carton_g"}, {**own, "extra": 1}, {**own, "long_mm": [1000, 800]},
                {**own, "carton_g": 0}):
        with pytest.raises(CategoryDefaultsInvalid, match="own_box"):
            check_row({**row, "own_box": bad})
    with pytest.raises(CategoryDefaultsInvalid, match="baselines|own_box"):
        check_row({**row, "baselines": {}, "own_box": own})


# ---- multi-packs (2026-11-28, the owner: "1+1 или набор из несколько штук ... продавать так же, не отбрасывать") ----

def _row(category_id: str) -> dict:
    return next(r for r in load_table()["rows"] if r["category_id"] == category_id)


@pytest.mark.parametrize("category, title, variant, expected", [
    ("50002793", "[1+1] 힐크릭 골프 항공커버 트래블커버 레터링디자인", "레드+레드", (2, "title 1+1")),     # 11146858238
    ("50002801", "1+1 봄 여름 가을 골프 바지 남자 골프웨어 필드 스윙 팬츠 남자 밴딩(M7OPSP05)", "베이지+베이지 / 30",
     (2, "title 1+1")),                                                                             # 13094035472
    ("50002787", "주니어골프 9 12세 주니어골프채 아이언 퍼터 드라이버 (1+1)", "9-12세 퍼터", (2, "title 1+1")),   # 13375788729
    ("50002788", "[클럽] 스크린 전용 1+1 남성용 야마모토 쇼군 풀세트 12피스 -연습용 라운딩 골프용품",
     "드라이버SR/우드SR/유틸리티SR / 드라이버S/우드SR/유틸리티SR", (2, "title 1+1")),                   # 5684497984
    ("50002796", "2+1 여성 골프 이너웨어", "블랙", (3, "title 2+1")),
    # the variant's two wedges are the 1+1 (13699940318): no pack
    ("50002783", "1+1 [테일러메이드코리아] 밀드그라인드4 웨지 MG4 세트 (52도+56도) 남성 여성",
     "크롬 / 52도09바운스+56도12바운스 (2개세트) / 다골 EX 투어이슈 (S200)", None),
    ("50002670", "미즈노 아이언 7+9+PW 3개", "R", None),                                            # 11243408048
    ("50002783", "웨지 5 +1인치 롱", "52도", None),                                                  # 13390495395
    ("50002788", "11.5+3+U4+7개+PT 풀세트", "R", None),                                             # 12737115491
    ("50002788", "골프클럽세트 10개입", "R", None),                                                  # 11562353672: clubs
    ("50002783", "웨지 3개입 팩", "52도", None),                                                     # 13468741368: clubs
    ("50001740", "남성 골프화 2켤레", "260", (2, "title 2켤레")),                                    # made up
    ("50002793", "[1+1] 힐크릭 골프 항공커버", "레드 1개", (1, "variant 1개")),   # made up: one cover of a 1+1
    ("50002796", "땀패드 3PCS 패킹 에디션 골프 티셔츠", "블랙", None),       # 11716939714: pcs is a gift, never read
    ("50002796", "골프 이너웨어 3장 세트", "블랙", (3, "title 3장")),
    ("50002796", "골프 이너웨어", "블랙 2개", (2, "variant 2개")),
    ("50002796", "골프 이너웨어 12개월 보증", "블랙", None),
    # 2026-12-08, the Jar Candles sources: "원플원" is a 1+1 written out (Haribo 9984075180)
    ("50003353", "하리보캔들 라지자 자캔들 원플원 피치파라다이스+코코넛라임", "기본", (2, "title 원플원")),
    ("50003353", "하리보 캔들 텀블러 향초 컵캔들 원플원 레몬프루츠+트로피칼펀", "기본", (2, "title 원플원")),
    # 2026-12-08, the Jar Candles pilot (4826013542): 캔들단품 is "the candle without the warmer", never one piece
    ("50003353", "에센셜 아로마 리얼 유칼립투스 캔들 460g 캔들단품", "리얼 유칼립투스 460g 2개(캔들단품)",
     (2, "variant 460g 2개")),
    ("50003353", "에센셜 아로마 리얼 유칼립투스 캔들 460g 캔들단품", "리얼 유칼립투스 캔들 460g(캔들단품)", None),
    ("50003353", "소이캔들 1+1", "단품", (1, "variant 단품")),
    # 2026-12-09, the full Jar Candles job: Lumie's sets were read as one jar
    ("50003353", "르미에 라지자 캔들 프리미엄 3종 630gX3개 향초 양초 아로마 방향제", "러블리카멜리아", (3, "title 630gX3개")),
    ("50003353", "[50%]르미에 뚜껑없는 라지자 570g 총 3개 아로마 향초 양초", "블랙체리 570gx3개", (3, "variant 570gx3개")),
    ("50003353", "르미에 라지자 캔들 570g 2개 아로마 향초 선물세트 ( 패키지박스+화이어건+디퍼 구성 )", "블랙체리",
     (2, "title 570g 2개")),
    ("50003353", "르미에 대용량 라지자 캔들 630g (6EA/BOX) 개별포장 아로마 향초 방향제", "랜덤", (6, "title 6EA")),
    ("50003353", "르미에 630g 라지자 캔들 1+1+1 총3개 21종 아로마 향초", "블랙체리", (3, "title 1+1+1")),
    ("50003353", "1+1+1 은은하게 퍼지는 고급스런 숲의 향 르미에 컵 캔들 허브 포레스트 150g", "기본", (3, "title 1+1+1")),
    ("50003353", "르미에 글라스 캔들 150g 6개 향초 양초 선물세트", "기본", (6, "title 150g 6개")),
    ("50003353", "르미에 70g 스몰자캔들 12종", "01-블랙체리", None),               # 12종: scents to choose
    ("50003353", "아이엠캔들 600g 라지자 캔들 제뉴어리 12달 향초", "01-제뉴어리", None),
])
def test_pack_count(category, title, variant, expected):
    assert pack_count(_row(category), title, variant) == expected


@pytest.mark.parametrize("category, title, variant, expected", [
    # the review 2026-11-28: seven irons and a wedge are one set, never an 8-pack (13673389621, 13673399741)
    ("50002670", "로마로 여성RD 투어 C102 아이언 7+1 세트 아르코바사웨지 LA GOLF Pink", "핑크 / L", None),
    ("50002670", "로마로 여성 아이언 RD 투어 C102 (7+1)세트 ASA웨지 LA GOLF 핑크", "R", None),
    ("50002788", "마제스티 21년 로얄 여성 11+1 풀세트 마제스티코리아100%", "R", None),                 # 9056979090
    ("50002783", "2+1 웨지 세트", "52도", None),                     # made up: a club row counts only 1+1
    ("50002787", "주니어골프 9 12세 주니어골프채 아이언 퍼터 드라이버 (1+1)", "9-12세 퍼터", (2, "title 1+1")),
    # a piece row's a+b is a promotion, b <= a <= 4
    ("50002796", "3+1 여성 골프 이너웨어", "블랙", (4, "title 3+1")),
    ("50002796", "7+1 여성 골프 이너웨어", "블랙", None),
    ("50002796", "1+2 여성 골프 이너웨어", "블랙", None),
])
def test_an_a_plus_b_counts_a_pack_only_as_a_promotion(category, title, variant, expected):
    assert pack_count(_row(category), title, variant) == expected


@pytest.mark.parametrize("category, title, variant, expected", [
    # the review 2026-11-28: a 1+1 glued to Hangul or a bracket (7825655039, the finding's forms)
    ("50002783", "1+1기획/ PRGR 프로기아 NEW RS 포지드 다이나믹골드 120 웨지 비거리 단조 웻지", "52도",
     (2, "title 1+1")),
    ("50002801", "[특가]1+1 골프 바지", "블랙 / 30", (2, "title 1+1")),
    ("50002801", "★1+1★ 골프 바지", "블랙 / 30", (2, "title 1+1")),
    ("50002801", "1+1이벤트 골프 바지", "블랙 / 30", (2, "title 1+1")),
    ("50002801", "골프바지 1+1특가", "블랙 / 30", (2, "title 1+1")),
    ("50002798", "[한번더 1+1 Event ] 프릴 숏 후드 점퍼, 골프 점퍼", "블랙 / M", (2, "title 1+1")),  # 8643564529
    # still never a pack
    ("50002783", "Extreme X5 +1인치 Over Big & Tall 시니어 남성 웨지 세트 52°", "52도", None),     # 13390495395
    ("50002796", "웨지 5 +1인치 롱", "블랙", None),
    ("50002796", "52도+56도 세트", "블랙", None),
    ("50002796", "골프공 12+볼백", "블랙", None),
    ("50002796", "11.5+3+U4 풀세트", "블랙", None),
    ("50002796", "선택1+3번우드 추가", "블랙", None),                                               # 6655509590
    ("50002796", "비키3 + 1캐디백", "블랙", None),                    # made up from 13022254513: a model's number
    ("50002787", "핑 프로디 G 주니어 골프 아이언 웨지 4개세트 prodi g 7+9+PW+58H 122cm", "R", None),  # 11243408048
])
def test_a_plus_b_glued_to_hangul_or_a_bracket(category, title, variant, expected):
    assert pack_count(_row(category), title, variant) == expected


def _stamped(category: str, kind: str | None = None) -> dict:
    """The fields as variant_measures writes the row's (or its kind's) defaults at the row's defaults_version."""
    row = _row(category)
    found = next((k for k in row.get("kinds") or [] if k["kind"] == kind), None)
    return {n: default_field(row, found, row["defaults_version"], n) for n in FIELDS}


def test_pack_of_stacks_a_walled_box_inside_one_set_of_walls():
    """The review 2026-11-28: 13331021498 '[1+1][울시] 여성 간절기 링클프리 소로나 카라셔츠' on 50002796's version-28
    box, 31 x 26 x 5 cm (the top as folded plus BOX_WALL_MM a side): two tops 31 x 26 x 8 cm, not 10; three 11."""
    out = pack_of(_stamped("50002796"), 2, _row("50002796"))
    assert [out[n]["central"] for n in FIELDS[2:]] == [310, 260, 80]
    assert out["package_height_mm"]["pack"] == {"count": 2, "one": 50}
    assert [pack_of(_stamped("50002796"), 3, _row("50002796"))[n]["central"] for n in FIELDS[2:]] == [310, 260, 110]
    insulated = pack_of(_stamped("50002796", "insulated"), 2, _row("50002796"))        # 5627070774's 33 x 27 x 10
    assert [insulated[n]["central"] for n in FIELDS[2:]] == [330, 270, 180]
    assert (insulated["package_height_mm"]["low"], insulated["package_height_mm"]["high"]) == tuple(
        2 * _row("50002796")["kinds"][0]["fields"]["package_height_mm"][k] - 2 * BOX_WALL_MM for k in ("low", "high"))


def test_pack_of_multiplies_an_older_default_box():
    """A travel cover's version-27 box carries no BOX_WALL_MM (11146858238: 38 x 28 x 16 cm, as before)."""
    out = pack_of(_stamped("50002793"), 2, _row("50002793"))
    assert [out[n]["central"] for n in FIELDS[2:]] == [380, 280, 160]


def _soft(category: str = "50002793") -> dict:
    return {n: {**f, "source": "category_default", "confidence": 1} for n, f in _row(category)["fields"].items()}


def test_pack_of_two_travel_covers_in_one_carton():
    """Heal Creek 11146858238's soft cover default (550 / 850 g, 38 x 28 x 8 cm): two covers 1100 / 1400 g, 38 x 28
    x 16 cm, the piece's numbers kept under `pack`."""
    out = pack_of(_soft(), 2, _row("50002793"))
    got = {n: out[n]["central"] for n in FIELDS}
    assert got == {"product_weight_g": 1100, "package_weight_g": 1400, "package_length_mm": 380,
                   "package_width_mm": 280, "package_height_mm": 160}
    assert out["package_height_mm"]["pack"] == {"count": 2, "one": 80} and "pack" not in out["package_length_mm"]
    assert out["package_weight_g"]["low"] == 500 + 300 and out["package_weight_g"]["high"] == 1400 + 1000


def test_pack_of_keeps_the_sellers_packed_figures():
    fields = _soft()
    box = {"value": {"min": 400, "max": 400}, "source": "source_stated", "kind": "packed", "confidence": 5}
    fields.update({"package_weight_g": {**box, "value": {"min": 1500, "max": 1500}},
                   "package_length_mm": box, "package_width_mm": {**box, "value": {"min": 300, "max": 300}},
                   "package_height_mm": {**box, "value": {"min": 200, "max": 200}}})
    out = pack_of(fields, 2, _row("50002793"))
    assert out["package_weight_g"] == fields["package_weight_g"]                 # above 2 x 550: the shipment
    assert [out[n] for n in FIELDS[2:]] == [fields[n] for n in FIELDS[2:]]
    light = {**fields, "package_weight_g": {**box, "value": {"min": 900, "max": 900}}}
    assert pack_of(light, 2, _row("50002793"))["package_weight_g"]["value"] == {"min": 1100, "max": 1100}


def test_pack_of_keeps_a_labelled_description_box_and_stacks_an_unlabelled_one():
    """A description box under its "PACKAGE" label carries kind packed (description_measures.guess; 2026-12-10, the
    Sculptural 100 review): kept whole. Any other description box (no kind) stacks per piece as before."""
    fields = _soft()
    box = {"value": {"min": 138, "max": 138}, "source": "description_image", "confidence": 4, "how": "stated box size"}
    sides = [box, {**box, "value": {"min": 81, "max": 81}}, {**box, "value": {"min": 40, "max": 40}}]
    labelled = {**fields, **{n: {**s, "kind": "packed"} for n, s in zip(FIELDS[2:], sides)}}
    out = pack_of(labelled, 7, _row("50002793"))
    assert [out[n] for n in FIELDS[2:]] == [labelled[n] for n in FIELDS[2:]]
    plain = {**fields, **dict(zip(FIELDS[2:], sides))}
    assert [pack_of(plain, 7, _row("50002793"))[n]["value"]["max"] for n in FIELDS[2:]] == [280, 138, 81]


def test_pack_of_leaves_a_set_row_and_a_large_count_alone():
    """A set row ships n boxes (shop_pricing.quote), n above PACK_MAX is the review's (multi_pack_large)."""
    clubs = _soft("50002788")
    assert pack_of(clubs, 2, _row("50002788")) == clubs
    assert pack_of(_soft(), PACK_MAX + 1, _row("50002793")) == _soft() and pack_of(_soft(), 1) == _soft()


def test_the_unit_row_key():
    # 50002819 (2026-12-01, the character head covers): a "10p" / "9개 세트" counts the covers of one set, never 9
    # packs of a driver cover's box (its kinds iron_set and set give the set's box)
    assert {r["category_id"] for r in load_table()["rows"] if r.get("unit") == "set"} == {
        "50002788", "50002670", "50002783", "50002787", "50002819"}
    check_row({**ROW, "unit": "piece"})
    with pytest.raises(CategoryDefaultsInvalid, match="unit"):
        check_row({**ROW, "unit": "pair"})


def test_the_laser_rangefinders_row():
    """50002814 (2026-11-29, the agent's, ONBOARDING.md E1; to review on the pilots of 5 and 30): one laser
    rangefinder in its retail box with a case, 18 x 13 x 8 cm, 450 g (the device about 170 g; 0.37 kg by volume, the
    first 0.5 kg step); its own weight read in grams (OWN_ITEM 40-600 g). Appended last."""
    row = load_table()["rows"][-10]
    assert row["category_id"] == "50002814"
    check_row(row)
    got = {f: (v["low"], v["central"], v["high"]) for f, v in row["fields"].items()}
    assert got == {"product_weight_g": (70, 170, 400), "package_weight_g": (250, 450, 900),
                   "package_length_mm": (140, 180, 240), "package_width_mm": (100, 130, 170),
                   "package_height_mm": (60, 80, 110)}
    assert (row["approved_by"], row["approved_at"], row["defaults_version"]) == ("agent", "2026-11-29", 33)


def test_the_character_headcovers_row_and_its_set_kinds():
    """50002819 (2026-12-01, the agent's on the owner's delegation, ONBOARDING.md E1; low confidence, no page read: a
    captcha stopped the probe; to review on the pilots of 5 and 30): one plush or knit driver cover in a box trimmed to
    it, 27 x 18 x 10 cm, 350 g (0.97 kg by volume, the 1 kg step); unit set (a '10p' or 'N개 세트' counts the covers of
    one set); kinds iron_set (9-12 small iron covers) read first, then set (2-4 covers, 3종 / 세트), a variant naming
    one club of a set listing keeps one cover. Appended last."""
    row = load_table()["rows"][-9]
    assert row["category_id"] == "50002819"
    check_row(row)
    got = {f: (v["low"], v["central"], v["high"]) for f, v in row["fields"].items()}
    # 2026-12-03 (the pilot of 100): the row's own box is the plush one (a character driver cover is mostly plush);
    # the old 33 x 16 x 9 cm box is kind flat_driver (knit, leather, neoprene named)
    assert got == {"product_weight_g": (100, 220, 450), "package_weight_g": (250, 450, 800),
                   "package_length_mm": (260, 300, 360), "package_width_mm": (180, 220, 280),
                   "package_height_mm": (100, 150, 220)}
    flat = next(k for k in row["kinds"] if k["kind"] == "flat_driver")
    assert {f: (v["low"], v["central"], v["high"]) for f, v in flat["fields"].items()} == {
        "product_weight_g": (60, 180, 400), "package_weight_g": (150, 350, 700),
        "package_length_mm": (180, 330, 380), "package_width_mm": (120, 160, 280), "package_height_mm": (60, 90, 180)}
    assert (row["approved_by"], row["approved_at"], row["defaults_version"], row["unit"]) == \
        ("agent", "2026-12-03", 37, "set")
    set_title = "캐릭터 헤드커버 드라이버 우드 유틸 3종 세트"
    assert (default_kind(row, set_title, "3종 세트") or {}).get("kind") == "set"
    assert (default_kind(row, set_title, "블랙") or {}).get("kind") == "set"
    assert default_kind(row, set_title, "드라이버 커버") is None            # one club of the set: one cover
    assert (default_kind(row, "동물 캐릭터 아이언 커버 9개 세트", None) or {}).get("kind") == "iron_set"
    assert default_kind(row, "고양이 드라이버 클럽 동물 커버 여성 선물용 기념품", None) is None
    # 2026-12-02, the pilot of 5's pages: a driver cover is 32 cm long (Collys 13268697570): 33 x 16 x 9 cm; a wood,
    # hybrid or putter cover alone a smaller box; a driver word anywhere keeps the driver's
    small = "ADOONGA 아둥가 캐릭터 우드/유틸 헤드커버"
    assert (default_kind(row, small, "지퍼후드_레드") or {}).get("kind") == "small_cover"
    assert (default_kind(row, "콜리스 유틸리티커버 불리스11 캐릭터 헤드커버", "네이비") or {}).get("kind") == "small_cover"
    assert default_kind(row, "콜리스 드라이버커버 불리스11 캐릭터 헤드커버", "네이비") is None
    assert (default_kind(row, "웨스트스타일 푸들 골프 드라이버 커버 유틸리티 우드 클럽 캐릭터 강아지 인형 헤드커버",
                         "푸들 드라이버커버(브라운)") or {}).get("kind") == "plush"
    # 2026-12-02, the pilot of 30: a single iron or wedge cover is a small one (5892317060), a wood / hybrid option of
    # a driver listing the small box (11751741734), a plush driver cover the plush box (6242738961, 26 x 20 x 20 cm)
    assert (default_kind(row, "헤드 위너 블랙캣 웨지/아이언 헤드커버", "낱개-1개") or {}).get("kind") == "small_cover"
    assert (default_kind(row, "아이언커버 동물 캐릭터 9개 세트", "A") or {}).get("kind") == "iron_set"
    baronti = "인형우드커버 유틸 인형드라이버커버 캐릭터 곰돌이 곰인형"
    assert (default_kind(row, baronti, "유틸커버 (단품)") or {}).get("kind") == "small_cover"
    assert (default_kind(row, baronti, "드라이버커버 (단품)") or {}).get("kind") == "plush"
    assert (default_kind(row, "햄스터 드라이버커버 골프채 골프 헤드 인형 커버 캐릭터", "골드오렌지") or {}).get("kind") == "plush"
    assert [k["kind"] for k in row["kinds"]] == ["iron_set", "set", "small_cover", "plush", "flat_driver"]
    # 2026-12-03, the pilot of 100's review
    assert default_kind(row, "곰 캐릭터 골프 드라이버 헤드커버 곰, 브라운", None) is None       # 13807921358: plush, the row's box
    for title in ("손뜨개 캐릭터 드라이버커버", "청키칠리 기린 캐릭터 손뜨개 니트 드라이버 골프채 커버",
                  "골프잇 일본수입정품 해피페이스 드라이버커버 가죽 캐릭터 골프 헤드커버 H470"):
        assert (default_kind(row, title, None) or {}).get("kind") == "flat_driver", title
    assert (default_kind(row, "웨스트스타일 푸들 골프 드라이버 커버 니트 인형", None) or {}).get("kind") == "plush"
    assert (default_kind(row, "손뜨개 캐릭터 우드커버", None) or {}).get("kind") == "small_cover"
    assert (default_kind(row, "골드래빗 강아지 캐릭터 자석 아이언 헤드 커버", "화이트") or {}).get("kind") == "iron_set"
    gaenga = "가엔가 5종 캐릭터 빅넘버 아이언커버세트 골프클럽커버 웨지커버 10매세트"
    assert (default_kind(row, gaenga, "컬러빅넘버 / 화이트블랙넘버-MSBH03") or {}).get("kind") == "iron_set"
    assert (default_kind(row, gaenga, "스페이스 / 말렛퍼터커버-MSBJ02") or {}).get("kind") == "small_cover"
    panda = "팬더 캐릭터 헤드커버 드라이버 우드 유틸리티 커버 1번 3번 5번 여성용 초보"
    assert (default_kind(row, panda, "3개(드라이버1개 우드2개)") or {}).get("kind") == "set"
    assert (default_kind(row, panda, "4개(드라이버1개 우드2 유틸1)") or {}).get("kind") == "set"
    assert default_kind(row, panda, "드라이버커버") is None
    assert (default_kind(row, panda, "우드3번커버") or {}).get("kind") == "small_cover"
    esr = "캐릭터 골프채 커버 세트 드라이버 우드 유틸리티 헤드커버"
    assert (default_kind(row, esr, "블레이드커버") or {}).get("kind") == "small_cover"
    assert (default_kind(row, "캐릭터 골프커버 드라이버커버 우드 유틸리티 골프 선물", "블레이드커버") or {}).get("kind") \
        == "small_cover"
    assert (default_kind(row, "캐릭터 가죽 골프 헤드커버 페어웨이, 페어웨이", None) or {}).get("kind") == "small_cover"
    assert (default_kind(row, "캐릭터 헤드커버 드라이버 우드 유틸 3종 세트", None) or {}).get("kind") == "set"


def test_a_kind_is_read_from_the_products_spec_row_too():
    """2026-12-06 (50003353, the jar and pillar probe): a jar titled with no vessel word ('소이캔들 특 대용량 1000ml',
    4508672223; '대왕 캔들 1000g', 7053390012) says it in Naver's spec row 형태: 컨테이너형. A kind's `spec` {label:
    pattern} is matched against the product's spec rows; `unless` still blocks it, and a kind before it still wins."""
    row = [r for r in load_table()["rows"] if r["category_id"] == "50003353"][0]
    jar = [{"label": "형태", "value": "컨테이너형"}, {"label": "소재", "value": "소이왁스"}]
    pillar = [{"label": "형태", "value": "필라형"}]
    kind = lambda title, rows=None, variant=None: (default_kind(row, title, variant, spec_rows=rows) or {}).get("kind")
    assert kind("캔들백화점 소이캔들 특 대용량 향초 선물 라벤더 1000ml 캔디 캔들", jar) == "container"
    assert kind("캔들백화점 소이캔들 특 대용량 향초 선물 라벤더 1000ml 캔디 캔들") == "container"   # its volume, v40
    assert kind("수제 핸드메이드 특 대왕 캔들 베이 1000g 대용량 향초") is None                   # by weight: no kind
    assert kind("수제 핸드메이드 특 대왕 캔들 베이 1000g 대용량 향초", jar) == "container"
    assert kind("크리스마스 곰돌이캔들 블랑쉬 오브제", pillar) is None
    assert kind("크리스마스 트리캔들+산타캔들 세트", jar) == "seller_set"          # an earlier kind wins
    assert kind("나팔꽃 유리 촛대 + 테이퍼 캔들", jar) == "seller_set"
    with pytest.raises(CategoryDefaultsInvalid):
        check_row({**row, "kinds": [{**row["kinds"][0], "spec": {"형태": 3}}]})
    specs = {"name": "수제 핸드메이드 특 대왕 캔들 베이 1000g 대용량 향초", "category": {"id": "50003353"},
             "specs": jar, "measures": {}, "options": {}}
    got = variant_measures(specs, load_table())[0]["fields"]["package_length_mm"]
    assert got["kind"] == "container" and got["central"] == 140                 # v43: a 400 g tumbler


def test_a_buy_n_get_one_promotion_is_no_pack():
    """2026-12-06 (Dear my candle 6008038510 '크리스마스 2+1 미니 트리 ... 2개구매시1개더드림'): '2+1' with 'buy 2 and
    one more is given' is an offer on two orders, one order is one tree; a plain 1+1 is still two in one order."""
    row = [r for r in load_table()["rows"] if r["category_id"] == "50003353"][0]
    title = "크리스마스 2+1 미니 트리 연말 캔들 선물 답례품 클린코튼 2개구매시1개더드림"
    assert pack_count(row, title, None) is None
    assert pack_count(row, "크리스마스 2+1 미니 트리 2개 구매 시 1개 증정", None) is None
    assert pack_count(row, "1+1 크리스마스 연말 눈사람 캔들 향초", None) == (2, "title 1+1")
    assert pack_count(row, title, "3개") == (3, "variant 3개")


@pytest.mark.parametrize("variant, kind", [
    ("5단트리(방울 종X) / 쁘띠쉐리", None),             # 13834456182 (2026-12-07): the scent Petite Chérie, no mini
    ("쁘띠 눈사람", "mini"),
])
def test_a_scent_named_petite_is_no_mini_candle(variant, kind):
    row = next(r for r in load_table()["rows"] if str(r["category_id"]) == "50003353")
    assert (default_kind(row, "크리스마스 트리캔들 오브제", variant) or {}).get("kind") == kind


def test_a_kindless_candle_collected_for_jar_candles_is_boxed_as_a_jar():
    """2026-12-08, the Jar Candles pilot: Aronica 6205838094 "향초캔들 커피 캔들 커피향 초 500g 대용량", a jar no word
    names, took the figure's 140 g and its stated 500 g was refused as far above it; the row's section_kinds boxes it
    as the section's kind. A kind a word names wins; another section changes nothing."""
    table = load_table()
    row = next(r for r in table["rows"] if r["category_id"] == "50003353")
    plain = {"product_weight_g": {**row["fields"]["product_weight_g"], "source": "category_default", "confidence": 1}}
    jar = next(k for k in row["kinds"] if k["kind"] == "container")
    specs = {"name": "향초캔들 커피 캔들 커피향 초 500g 대용량", "category": {"id": "50003353"}, "options": {"variants": []}}
    got = current_defaults(plain, specs, None, table, section="jar-candles")["product_weight_g"]
    assert (got["central"], got["kind"]) == (jar["fields"]["product_weight_g"]["central"], "container")
    assert current_defaults(plain, specs, None, table, section="christmas") == plain
    mini = {**specs, "name": "미니 캔들 커피향"}
    assert current_defaults(plain, mini, None, table, section="jar-candles")["product_weight_g"]["kind"] == "mini"


def test_a_contents_line_boxes_a_candle_as_the_sellers_set():
    """2026-12-07, the full Christmas job: Pepe Mood 11222645358 ("구성 / 핑쿠베어 캔들+트리 캔들+카드", a bear and a tree
    candle a unit) took the figural default (200 g a set) while its note counted sets; the contents line's kind is the
    package's too, and nothing changes without one."""
    table = load_table()
    row = next(r for r in table["rows"] if r["category_id"] == "50003353")
    plain = {"package_weight_g": {**row["fields"]["package_weight_g"], "source": "category_default", "confidence": 1}}
    specs = {"name": "핑쿠 베어 트리 캔들", "category": {"id": "50003353"}, "options": {"variants": []}}
    got = current_defaults(plain, specs, None, table, "seller_set")["package_weight_g"]
    seller_set = next(k for k in row["kinds"] if k["kind"] == "seller_set")
    assert (got["central"], got["kind"]) == (seller_set["fields"]["package_weight_g"]["central"], "seller_set")
    assert current_defaults(plain, specs, None, table)["package_weight_g"]["central"] == \
        row["fields"]["package_weight_g"]["central"]


def test_a_repeated_weight_is_a_pack_only_alone_and_never_a_gifts():
    """The code review 2026-12-09 (PACK_SAME_G, Pray 5866192445's 198g+198g)."""
    from package_measures import pack_count
    assert pack_count(None, "프레이 라이트 미듐자 2개 198g+198g", None) == (2, "title 198g+198g")
    assert pack_count(None, "소이캔들 400g + 미니캔들 30g+30g 증정", None) is None
    assert pack_count(None, "본품 400g 샘플 10g+10g", None) is None
    assert pack_count(None, "캔들 100g+100g+50g 세트", None) is None
    assert pack_count(None, "캔들 50g+100g+100g", None) is None


def test_a_pick_of_n_designs_is_no_seller_set_and_2pset_is_one():
    """2026-12-10 (the Sculptural 100 review, version 44): "같이살 개 6종" over its 6 dogs is one dog to choose (Lemier
    12172901116), not a set; with a set's word, another count of variants or no siblings known it stays a set;
    "2PSET" is a set (Dear My Candle 12253799863)."""
    row = _row("50003353")
    dogs = ["골든리트리버", "코커스패니얼", "비글", "프렌치불도그", "퍼그", "멍부바"]
    title = "르미에 오브제 캔들 같이살 개 6종 무향 감성굿즈 강아지인테리어 귀여운 개 동물모양캔들"
    assert (default_kind(row, title, None, dogs) or {}).get("kind") != "seller_set"
    assert default_kind(row, title, None)["kind"] == "seller_set"
    assert default_kind(row, title, None, dogs[:3])["kind"] == "seller_set"
    assert default_kind(row, "하리보캔들 라지자 2종 향초 선물세트 베스트향A+쇼핑백", None, ["A", "B"])["kind"] == "seller_set"
    assert default_kind(row, "디어마이캔들 화분 형제 캔들 2PSET", None)["kind"] == "seller_set"


# ---- Choux Home Scents (2026-12-11, table version 46): six rows of one piece, the agent's, confidence 1

def test_the_home_scent_rows_are_one_piece_each_the_same_numbers():
    """The six leaves mix the same goods: one row each (CategoryDefaultsMissing is per leaf), the same numbers and
    kinds, unit piece, the agent's (restamped from the live probe of 2026-12-11, still confidence 1), the leaves
    shop_pricing's."""
    from shop_pricing import CHOUX_HOME_SCENTS
    assert set(HOME_SCENTS) == set(CHOUX_HOME_SCENTS)
    rows = [_row(leaf) for leaf in HOME_SCENTS]
    strip = [{k: v for k, v in r.items() if k not in ("category_id", "category_name")} for r in rows]
    assert all(r == strip[0] for r in strip)
    first = rows[0]
    assert (first["approved_by"], first["approved_at"], row_unit_of(first)) == ("agent", "2026-12-11", "piece")
    assert [k["kind"] for k in first["kinds"]] == ["seller_set", "sachet", "perfume_tag", "solid", "potpourri",
                                                    "wax_tablet"]
    assert {n: first["fields"][n]["central"] for n in FIELDS} == {
        "product_weight_g": 60, "package_weight_g": 100, "package_length_mm": 120, "package_width_mm": 90,
        "package_height_mm": 40}
    # the probe's centrals (research/home-scents/a1_from_probe.json): solid and potpourri unchanged, no page read
    kinds = {k["kind"]: tuple(k["fields"][n]["central"] for n in FIELDS) for k in first["kinds"]}
    assert kinds == {"seller_set": (150, 300, 200, 150, 90), "sachet": (15, 30, 130, 90, 20),
                     "perfume_tag": (10, 18, 120, 70, 8), "solid": (50, 90, 100, 80, 45),
                     "potpourri": (150, 250, 180, 130, 70), "wax_tablet": (70, 110, 120, 80, 30)}
    assert first["defaults_version"] == 46
    assert first["pack"]["max"] == 24 and first["plausible"]["product_weight_g"]["min"] == 2


def row_unit_of(row: dict) -> str:
    from package_measures import row_unit
    return row_unit(row)


@pytest.mark.parametrize("title, kind", [
    ("걸이용 액막이 명태 강아지 반려견 석고방향제 클린코튼 결혼 개업선물 답례품", None),          # the row's own: plaster
    ("[산타마리아노벨라]1221 왁스 타블렛 - 프리지아", "wax_tablet"),
    ("[산타마리아노벨라] 26홀리데이 피렌체 1221 왁스 타블렛 세트 (30g4)", "seller_set"),
    ("[산타마리아노벨라]포푸리 인 오르치오 디 테라코타 (중) 70g", "potpourri"),
    ("PRESH 플라워샵 미니 사쉐 5종 세트 (8gx5개) 옷장 차량용 방향제", "sachet"),    # a count: a pack, never a set
    ("옷장방향제 옷장탈취제 걸이형방향제 사쉐 클린코튼, 15g, 6개", "sachet"),
    # a sachet before the tag (2026-12-11): its keywords' 종이디퓨저 make no paper tag
    ("르미에 에테르 퍼퓸 사쉐 옷장 차량용 방향제 종이디퓨저 선물 향기 8종 15g 2개", "sachet"),
    ("르미에 퍼퓸택 함께살고양 귀여운 고양이 캐릭터 방향제 퍼퓸택 차량/실내용", "perfume_tag"),
    ("[50%]르미에 더 라운지 러버퍼퓸 _오브제 고체 디퓨저 방향제(20gX2개)", "solid"),
    ("옷장탈취제 옷장방향제 40G 2P세트 고체 방향제 냄새제거 고체 탈취제 실내 화장실", "solid"),
    ("화접도 왁스방향제", "wax_tablet"),
    ("모란도방향제 Set", "seller_set"),
])
def test_a_home_scents_kind_by_its_words(title, kind):
    """research/home-scents/a1_draft.json kind_check_offline, the saved titles of the six leaves."""
    for leaf in ("50003356", "50002682"):
        assert (default_kind(_row(leaf), title, None) or {}).get("kind") == kind


@pytest.mark.parametrize("title, variant, expected", [
    ("PRESH 플라워샵 미니 사쉐 5종 세트 (8gx5개) 옷장 차량용 방향제", None, (5, "title 8gx5개")),
    ("[선물세트] 르미에 블랙 페이퍼 방향제 포맨 차량용·옷장용 종이 디퓨저 우드앤허브, 3g, 5개", None, (5, "title 3g, 5개")),
    ("옷장방향제 옷장탈취제 걸이형방향제 사쉐 클린코튼, 15g, 6개", None, (6, "title 15g, 6개")),
    ("옷장탈취제 옷장방향제 40G 2P세트 고체 방향제 냄새제거 고체 탈취제 실내 화장실", None, (2, "title 2P")),
    ("사쉐방향제 샤쉐방향제 18g x 15P 샤쉐 옷장디퓨저 탈취제 냄새제거", None, (15, "title 18g x 15")),
    ("하트사쉐 2컬러, 세 가지 향", None, None),
    ("[산타마리아노벨라]1221 왁스 타블렛 - 프리지아", None, None),
    ("석고방향제 2PSET", None, None),                  # a letter after the P: no count (2026-12-11, the review)
    ("석고방향제 3Pcs", None, None),
])
def test_a_home_scents_pack_as_its_sellers_write_it(title, variant, expected):
    """The row's `pack.words` (2026-12-11, a1_draft.json pack_count_gaps_offline): a one-digit weight's count, a comma
    before the count, N P; the candles' row reads none of them but the comma (comma_g, 2026-12-12: a bag of 50
    tealights, "13g, 50개")."""
    assert pack_count(_row("50003356"), title, variant) == expected
    if expected and expected[0] != 15:
        assert pack_count(_row("50003353"), title, variant) == (expected if ", " in expected[1] else None)


LUMIE_TAG = "르미에 아이엠퍼퓸택 종이 방향제 2개 실내용 차량용 걸이형 냄새제거 페이퍼 디퓨저"


def test_a_home_scent_title_bare_count_is_the_pack_of_a_one_variant_product():
    """The probe's trap (2026-12-11, research/home-scents/probe.md): Lumie 11659514170 sells two tags under one
    variant '아이엠퍼퓸택' and its title's bare '2개' was no count, so a Set of 10 shipped 20. The row's title_bare reads
    it when the product has one variant naming no count; never with several variants, never in the candles' row,
    never after another noun or before a '+'."""
    row = _row("50003356")
    assert pack_count(row, LUMIE_TAG, "아이엠퍼퓸택", alone=True) == (2, "title 2개")
    assert pack_count(row, LUMIE_TAG, None, alone=True) == (2, "title 2개")
    assert pack_count(row, LUMIE_TAG, "아이엠퍼퓸택") is None                      # several variants: unread
    assert pack_count(row, LUMIE_TAG, "4개", alone=True) == (4, "variant 4개")     # the variant's own count first
    assert pack_count(_row("50003353"), LUMIE_TAG, "아이엠퍼퓸택", alone=True) is None
    for title in ("양키캔들 소이 라지자 할로겐전구 2개 선물 워머세트",           # two bulbs of one warmer (3861528975)
                  "복들어오는 복주머니 석고방향제 답례품 2개+2개",                # 9811556961: no bare count after 답례품
                  "석고방향제 2개+1개 증정", "종이 방향제 10개 이상 구매시 할인", "디퓨저 옵션 선택 2개"):
        assert pack_count(row, title, None, alone=True) is None, title


def test_a_home_scents_pack_multiplies_up_to_its_own_max():
    """`pack.max` 24 (PACK_MAX 10 elsewhere): a 15-pack of sachets is fifteen in one carton; a 48-pack one piece."""
    sachet = _stamped("50003356", "sachet")
    fifteen = pack_of(sachet, 15, _row("50003356"))
    assert fifteen["product_weight_g"]["central"] == 15 * 15
    assert pack_of(sachet, 48, _row("50003356")) == sachet
    assert pack_of(_stamped("50003353"), 61, _row("50003353")) == _stamped("50003353")   # its pack.max 60


def test_a_side_no_thicker_than_its_walls_stacks_whole():
    """2026-12-11: a walled default side of 20 mm or less (a sachet's 20 mm, a paper tag's 8 mm) holds no contents
    between its walls: its pieces stack whole (5 tags 40 mm, never a negative side); a thicker side keeps the walls."""
    tag = pack_of(_stamped("50003356", "perfume_tag"), 5, _row("50003356"))
    assert sorted(tag[n]["central"] for n in FIELDS[2:]) == [40, 70, 120]
    sachet = pack_of(_stamped("50003356", "sachet"), 3, _row("50003356"))
    assert sorted(sachet[n]["central"] for n in FIELDS[2:]) == [60, 90, 130]
    plaster = pack_of(_stamped("50003356"), 3, _row("50003356"))     # 40 mm: 3 x 20 mm inside + 2 walls
    assert sorted(plaster[n]["central"] for n in FIELDS[2:]) == [80, 90, 120]


def test_a_rows_pack_block_is_checked():
    for bad in ({"max": 1, "basis": "x"}, {"words": ["kg"], "basis": "x"}, {"max": 24}, {"max": 24, "basis": "x",
                                                                                         "other": 1}):
        with pytest.raises(CategoryDefaultsInvalid, match="pack"):
            check_row({**ROW, "pack": bad})
    check_row({**ROW, "pack": {"max": 24, "words": ["p"], "basis": "x"}})


def test_the_candle_accessories_row_reads_its_kinds():
    """50003354 (2026-12-11): a candle wreath is no glass holder (the pilot of 5: Pepe Mood 12694734470 took a 13 cm
    box for a 16 cm wreath); 크리스마스 and 스테인리스 hold no wreath."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50003354")
    kind = lambda title: (default_kind(row, title, "") or {}).get("kind")
    assert kind("크리스마스 캔들 리스 골드 엘레강스 촛대 홀더") == "wreath"
    assert kind("크리스마스 루돌프 유리 티라이트 캔들홀더") is None
    assert kind("실버 스테인리스 쥬얼리 악세사리 캔들 트레이 받침 접시") == "tray"
    assert kind("크림 도자기 세라믹 받침 캔들홀더") == "ceramic"
    assert kind("페페무드 노엘 트리 글라스 테이퍼 홀더") == "taper_holder"
    assert kind("석고 트레이 엣지 타원형") == "plaster_tray"


def test_the_candle_accessories_kinds_after_the_pilot_of_30():
    """2026-12-12, the pilot of 30: a taper holder by its spec row 형태: 테이퍼 (Pepe Mood 11057891986, 15 cm, no
    taper word in its title), a mini ceramic dish (4887881558) not the plate's 300 g, the ceramic box 100 mm high."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50003354")
    kind = lambda title, rows=None: (default_kind(row, title, "", spec_rows=rows) or {}).get("kind")
    assert kind("크리스마스 골드 스노우플레이크 캔들홀더", [{"label": "형태", "value": "테이퍼"}]) == "taper_holder"
    assert kind("크리스마스 골드 스노우플레이크 캔들홀더") is None
    assert kind("미니 조개 도자기 세라믹 트레이 캔들 받침") == "mini_dish"
    assert kind("유리 티라이트 홀더 미니 캔들 받침 촛대") is None
    assert kind("크림 세라믹 테이퍼 촛대 캔들홀더 받침 미니 도자기") == "taper_holder"
    ceramic = next(k for k in row["kinds"] if k["kind"] == "ceramic")
    assert ceramic["fields"]["package_height_mm"]["central"] == 100


def test_a_holders_option_counting_its_tealights_is_no_pack():
    """5888042117 (2026-12-12): "티라이트SET구매(티라이트4개/향X)" is one holder with four tealights; a candle row
    (50003353) still counts its tealights."""
    from package_measures import load_table, pack_count
    rows = {r["category_id"]: r for r in load_table()["rows"]}
    assert pack_count(rows["50003354"], "티라이트 램프캔들홀더", "화이트 / 티라이트SET구매(티라이트4개/향X)") is None
    assert pack_count(rows["50003354"], "캔들 홀더", "캔들 홀더 2개 세트") == (2, "variant 2개 세트")
    assert pack_count(rows["50003353"], "티라이트 캔들", "티라이트 4개입")[0] == 4


@pytest.mark.parametrize("title, kind", [
    ("티라이트캔들 미니양초 미니캔들 티라이트양초 오일버너용 13g, 50개", "tealight"),   # Aronica 4178839085
    ("티라이트 소이 캔들 6구 세트 홈파티 테이블", "tealight"),                        # Pepe Mood 4587999717
    ("양키캔들 보티브캔들 향초 핑크샌즈", "votive"),                                # Haribo's Yankee votive
    ("통통 트위스트 테이퍼 캔들 막대초", "taper"), ("르미에 600g 대용량 필라 캔들", "pillar"),
    ("티라이트Set (라벤더+캐모마일)", "seller_set"),                               # Noo: two scents, a set
])
def test_a_tealight_and_a_votive_are_kinds_of_their_own(title, kind):
    """2026-12-12, the Tapers, Pillars & Tealights pilot: a tealight or a votive was boxed as the row's 140 g figure."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50003353")
    assert default_kind(row, title, None, None)["kind"] == kind


def test_a_candle_pack_after_a_comma_up_to_sixty():
    """2026-12-12, the Tapers pilot of 5: Aronica 4178839085 "... 13g, 50개", a bag of 50 tealights boxed as one."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50003353")
    assert pack_count(row, "티라이트캔들 미니양초 미니캔들 티라이트양초 오일버너용 13g, 50개", None) == (50, "title 13g, 50개")
    assert pack_count(row, "르미에 600g 대용량 필라 캔들 아로마 향초", None) is None


def test_a_candle_pack_is_laid_in_a_block():
    """2026-12-12 (pack.grid): 50 tealights of 42 x 42 x 18 mm a block of no empty place under 30 cm, never a 90 cm
    tube; six 2 x 3 x 1, no longer than their stack."""
    fifty = pack_of(_stamped("50003353", "tealight"), 50, _row("50003353"))
    sides = [fifty[n]["central"] for n in FIELDS[2:]]
    assert max(sides) <= 300 and sides[0] * sides[1] * sides[2] == 50 * 42 * 42 * 18 and fifty[FIELDS[0]]["central"] == 700
    six = pack_of(_stamped("50003353", "tealight"), 6, _row("50003353"))
    assert [six[n]["central"] for n in FIELDS[2:]] == [84, 54, 42]          # 2 x 3 x 1, as small as the stack


@pytest.mark.parametrize("title, kind", [
    ("Vermeer 버미어 선물용 천연향초 인테리어캔들 - 아워글라스 (Hourglass) 세트 SET", "seller_set"),
    ("Vermeer 버미어 천연향초 아워글라스 캔들", None),                 # an hourglass is no glass jar
    ("파이데이 미니 청키캔들 캔디스틱 오브제 웨딩 개업 답례품", "mini"),    # Pie Day 9113182965: four shapes
    ("긴초 심플 캔들 향초", "taper"), ("글라스 캔들 200g", "container"),
])
def test_an_hourglass_is_no_glass_and_a_long_candle_a_taper(title, kind):
    """2026-12-12, the Tapers pilot of 30: Vermeer 8581279308's 아워글라스 set went to Jar Candles; 긴초 is a taper,
    Pie Day's mini shapes with one 캔디스틱 among them stay minis."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50003353")
    assert (default_kind(row, title, None, None) or {}).get("kind") == kind


@pytest.mark.parametrize("title, variant, n", [
    ("티라이트 소이 캔들 6구 세트 홈파티", None, 6), ("티라이트 4구 인테리어소품 집꾸미기", None, 4),
    ("양키캔들 보티브캔들 3개 홀더 세트 블랙체리", None, 3), ("양키캔들 보티브캔들 향초 레몬라벤더 5개", "레몬 라벤더 X5", 5),
    ("마블 티라이트 2구 홀더 (블루) + 티라이트", None, None), ("캔들 선물세트 A 홀더", "보티브4종 선물세트A", None),
    ("필라 캔들 5 x 5 cm", None, None),
])
def test_a_tealight_or_votive_count(title, variant, n):
    """2026-12-12, the Tapers pilot of 30 (pack words candle_n, times_n): Pepe Mood 4587999717, Allure Room
    6953458857, Yankee 9204095173 and 13891575531 were boxed and priced as one candle; a holder's slots and a set's
    kinds are no count."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50003353")
    assert (pack_count(row, title, variant) or (None,))[0] == n


def test_a_sellers_tealight_set_is_light():
    """2026-12-12 (seller_set light): Allure Room 9755209294, two tealights in a pulp box, took a set's 400 g."""
    row = next(r for r in load_table()["rows"] if r["category_id"] == "50003353")
    light = default_kind(row, "2025 새해 티라이트 캔들세트 신년 복", None)
    votives = default_kind(row, "양키캔들 보티브캔들 선물세트 A 홀더", "보티브4종 선물세트A")
    assert light["kind"] == votives["kind"] == "seller_set" and "light" not in light
    assert light["fields"]["package_weight_g"]["central"] == 110 and votives["fields"]["package_weight_g"]["central"] == 400
