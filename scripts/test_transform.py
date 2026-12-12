"""Offline tests for the transform (transform.py, transform_shops.py, keep_run.py, run_transform.py).

fixtures/collected_fairwardgolf.jsonl: real collected lines, trimmed. 7583123963 is example_99's own output
(2026-11-05, photos and all); the other four were built offline from our API's real answers of 2026-11-05
(details, specs, selected reviews; variants with paid=True like the harvester, package from the category table;
gallery files stand-ins) for products the naver-harvester published, whose published values are asserted here.

    .venv/bin/python -m pytest scripts/test_transform.py -q
"""
import copy
import dataclasses
import json
import os
import stat

import pytest

import description_images
import keep_run
import package_measures
import run_transform
import spec_variants
import transform
from transform import prepare, sku, text_id, usd
from transform_shops import ShopRulesMissing, rules_for

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "collected_fairwardgolf.jsonl")
RULES_ON = rules_for("fairwardgolf")
# the description images' guess is tested on its own (test_image_measures_*): off here, as for a category without it
RULES = dataclasses.replace(RULES_ON, categories={k: dataclasses.replace(v, description_images=False)
                                                  for k, v in RULES_ON.categories.items()})


def lines():
    with open(FX, encoding="utf-8") as f:
        return {json.loads(x)["key"].split(":")[3]: json.loads(x) for x in f}


def prep(pid, change=None, rules=RULES):
    line = copy.deepcopy(lines()[pid])
    if change:
        change(line)
    return prepare(line, rules, "50002788-20261105T000000Z", 1)


def test_sku_and_price_as_published():
    assert sku("FW-", "fairwardgolf:naver:500186740:12945108653", 'observed:["풀세트"]') == "FW-9402af11868726eba5902af5"
    assert (usd(1970000, 1000), usd(12341, 1000), usd(12340, 1000), usd(1, 1000)) == ("1970.00", "12.35", "12.34", "0.01")


def test_one_variant_is_the_default_and_its_value_a_fact():
    p = prep("12945108653")                            # XXIO 13: published as 1 variant at $1,970.00
    [v] = p["product"]["variants"]
    assert p["status"] == "ready" and p["product"]["options"] == []
    assert (v["sku"], v["price_krw"], v["price_usd"]) == ("FW-9402af11868726eba5902af5", 1970000, "1970.00")
    assert p["product"]["facts"] == [{"label_ko": "", "value_ko": "풀세트"}]          # 선택사항 says nothing
    assert [n for n in p["notes"] if n["code"] != "reviews_cleaned"] == []   # the reviews' counts: review_clean
    gender = p["product"]["attributes"]["gender"]                          # no 성별 row: "여성" in the name
    assert gender["value"] == "womens" and [e["source"] for e in gender["evidence"]] == ["title"]


def test_observed_rows_three_axes_two_leaves():
    p = prep("8514409092")                             # GVTOUR: 69 rows of 3 axes, 남녀공용
    pr = p["product"]
    assert p["status"] == "ready" and len(pr["variants"]) == 69 and len(pr["options"]) == 3
    gender = pr["attributes"]["gender"]                    # the 성별 row 남녀공용, "(여성용)" on a third of the values
    assert gender["value"] == "mixed" and sorted(set(gender["variants"].values())) == ["mens", "womens"]
    base = pr["pricing"]["base_krw"]
    assert all(v["price_krw"] >= base and v["sku"].startswith("FW-") for v in pr["variants"])
    assert len({v["sku"] for v in pr["variants"]}) == 69
    assert all(len(v["options_ko"]) == 3 for v in pr["variants"])


def test_personalization_and_paid_addons():
    p = prep("12973087370")                            # XXIO 14: a name on the clubs, paid utility add-ons
    [field] = p["product"]["personalization"]
    assert field["required"] and field["max_length"] == 20 and "이름" in field["label_ko"]
    paid = p["product"]["addons"]                       # 50002788: paid_addons=True, offered with their price
    assert paid and all(a["price_krw"] > 0 and a["price_usd"] == usd(a["price_krw"], 1000) for a in paid)
    assert "paid_addons_left_out" not in {n["code"] for n in p["notes"]}
    off = dataclasses.replace(RULES.categories["50002788"], paid_addons=False)
    p = prep("12973087370", rules=dataclasses.replace(RULES, categories={"50002788": off}))
    assert p["product"]["addons"] == [] and "paid_addons_left_out" in {n["code"] for n in p["notes"]}


def test_free_addons_only():
    def gift(line):
        line["specs"]["options"]["supplements"] = [
            {"id": "1", "group": "사은품", "name": "장갑", "price": 0, "stock_quantity": 5, "status": "SALE"},
            {"id": "2", "group": "사은품", "name": "품절 장갑", "price": 0, "stock_quantity": 0, "status": "SALE"},
            {"id": "3", "group": "추가", "name": "우드", "price": 490000, "stock_quantity": 5, "status": "SALE"}]
    off = dataclasses.replace(RULES.categories["50002788"], paid_addons=False)
    assert prep("12973087370", gift, dataclasses.replace(RULES, categories={"50002788": off}))["product"]["addons"] == [
        {"group_ko": "사은품", "name_ko": "장갑", "required": False, "price_krw": 0, "price_usd": "0.00"}]
    assert [a["name_ko"] for a in prep("12973087370", gift)["product"]["addons"]] == ["장갑", "우드"]


def test_a_free_choice_of_a_paid_extra_is_no_addon():
    """2026-12-12, the Tapers pilot of 30 (Dear My Candle 10840740120): the free scents of a paid twist candle."""
    sold = {"price": 0, "stock_quantity": 5, "status": "SALE"}
    supplements = {"options": {"supplements": [
        {**sold, "id": "1", "group": "트위스트캔들[1]/컬러", "name": "[트위스트1]크림", "price": 7900},
        {**sold, "id": "2", "group": "트위스트캔들[1]/향", "name": "피오니"},
        {**sold, "id": "3", "group": "Satin리본", "name": "애플그린(Apple Green)"},
        {**sold, "id": "4", "group": "포장/쇼핑백", "name": "쇼핑백"}]}}
    assert [a["name_ko"] for a in transform.addons(supplements, 1400)] == ["애플그린(Apple Green)", "쇼핑백"]


def test_spec_rows_shown():
    rows = prep("12945108653")["product"]["specs"]
    labels = [r["label_ko"] for r in rows]
    assert "상품번호" not in labels and "제조일자" not in labels and "브랜드" in labels

    def promo(line):
        line["specs"]["specs"] += [{"label": "이벤트", "value": "포토리뷰 적립"}, {"label": "사은품", "value": "볼"},
                                   {"label": "색상", "value": "상세페이지 참조"}, {"label": "색상2", "value": "화이트"}]
    labels = [r["label_ko"] for r in prep("12945108653", promo)["product"]["specs"]]
    assert "이벤트" not in labels and "사은품" not in labels and "색상" not in labels and "색상2" in labels


def test_a_review_discount_axis_is_dropped():
    def review_axis(line):                             # the shape the harvester published as "Photo review discount"
        rows = []
        for r in line["specs"]["options"]["variants"]:
            for value, delta in (("리뷰 작성 O", -5000), ("리뷰 작성 X", 0)):
                rows.append({**r, "options": r["options"] + [value], "extra_price": r["extra_price"] + delta,
                             "id": f"{r['id']}{value[-1]}"})
        line["specs"]["options"]["variants"] = rows
        line["specs"]["options"]["option_groups"].append({"id": "9", "name": "포토리뷰 할인", "type": "COMBINATION"})
    p = prep("8357720534", review_axis)
    base = prep("8357720534")
    assert len(p["product"]["options"]) == len(base["product"]["options"])
    assert sorted(v["price_krw"] for v in p["product"]["variants"]) == \
        sorted(v["price_krw"] for v in base["product"]["variants"])          # the rows without the discount


@pytest.mark.parametrize("change, code", [
    (lambda l: l.update(specs=None), "collect_incomplete"),
    (lambda l: l["specs"].update(options=None), "collect_incomplete"),
    (lambda l: l["details"]["pricing"].update(discounted_price=None), "price_unknown"),
    (lambda l: l["photos"].update(files=[]), "no_images"),
    (lambda l: l["photos"].update(files=l["photos"]["files"] * 51), "images_over_50"),
    (lambda l: l["specs"]["options"].update(variants=[]), "no_variants"),
])
def test_held(change, code):
    p = prep("8514409092", change)
    assert p["status"] == "held" and code in [h["code"] for h in p["held"]]


def test_no_brand_takes_the_manufacturer():
    """The owner, 2026-11-08: no brand stated, at least the manufacturer; Naver's M0000000 and a pointer are none."""
    def maker(value):
        def change(line):
            line["specs"]["facts"].update(brand=None, manufacturer={"value": value,
                                                                    "source": "search_info.manufacturerName"})
        return change
    p = prep("8514409092", maker("혼마코리아"))
    assert p["product"]["brand_ko"] == "혼마코리아"
    assert p["product"]["brand_source"] == "manufacturer:search_info.manufacturerName"
    # a trading company is no maker (2026-11-11): PING's importer, a shop's name; brand_fallback goes on (the title)
    for none in ("M0000000", "상세정보참조", "(주)삼양인터내셔날", "세모물상점", "스퀘어홀딩"):
        p = prep("8514409092", maker(none))
        assert p["status"] == "ready" and p["product"]["brand_ko"] is None   # left to brand_fallback (run-level)


def test_brand_other_is_no_brand():
    """10697131625, 2026-11-11: a 브랜드 row of 기타 ("other") names no brand: the manufacturer next, then
    brand_fallback (the tenant's name at the end; the owner: Fairward Golf); a 제조사 of 기타 is none either."""
    def rows(brand, manufacturer):
        def change(line):
            line["specs"]["specs"] = [r for r in line["specs"]["specs"] if r["label"] not in ("브랜드", "제조사")] + [
                {"label": "브랜드", "value": brand}, {"label": "제조사", "value": manufacturer or "기타"}]
            line["specs"]["facts"].update(brand={"value": brand, "source": "specs:브랜드"},
                                          manufacturer=manufacturer and {"value": manufacturer,
                                                                         "source": "search_info.manufacturerName"})
        return change
    p = prep("8514409092", rows("기타", "테일러메이드코리아"))
    assert p["product"]["brand_ko"] == "테일러메이드코리아"
    assert p["product"]["brand_source"] == "manufacturer:search_info.manufacturerName"
    for maker in (None, "기타"):
        p = prep("8514409092", rows("기타", maker))
        assert p["status"] == "ready" and p["product"]["brand_ko"] is None   # left to brand_fallback (run-level)
    assert not [r for r in p["product"]["specs"] if r["label_ko"] in ("브랜드", "제조사")]      # "Brand: Other": none


def test_caps(monkeypatch):
    small = dataclasses.replace(RULES, variant_cap=10)
    # a product of three axes has no room for a Set Size option and keeps Shopify's 100 (2026-12-07, Cellarmoon
    # 7504199588): this fixture's three axes keep all 69 under a cap of 10 ...
    listed = prep("8514409092", rules=small)
    assert len(listed["product"]["variants"]) == 69 and "variants_capped" not in {n["code"] for n in listed["notes"]}
    monkeypatch.setattr(transform, "SHOPIFY_MAX_OPTIONS", 4)      # ... the shop's cap below, as for two axes
    full, p = prep("8514409092"), prep("8514409092", rules=small)
    assert p["status"] == "ready" and len(p["product"]["variants"]) == 10       # capped, not held
    assert {n["code"]: n["detail"] for n in p["notes"]}["variants_capped"] == "69 -> 10"
    assert {v["sku"] for v in p["product"]["variants"]} <= {v["sku"] for v in full["product"]["variants"]}
    for o in full["product"]["options"]:           # values kept in page order; with room, every one on sale
        kept = next(k for k in p["product"]["options"] if k["name_ko"] == o["name_ko"])
        assert kept["values_ko"] == [v for v in o["values_ko"] if v in kept["values_ko"]]
    roomy = prep("8514409092", rules=dataclasses.replace(RULES, variant_cap=sum(
        len(o["values_ko"]) for o in full["product"]["options"])))
    assert roomy["product"]["options"] == full["product"]["options"]

    def four_axes(line):
        line["specs"]["options"]["option_groups"].append({"id": "9", "name": "색상", "type": "COMBINATION"})
        for i, r in enumerate(line["specs"]["options"]["variants"]):
            r["options"] = r["options"] + [f"색{i % 2}"]
    assert "axes_over_3" in [h["code"] for h in prep("8514409092", four_axes)["held"]]


def test_texts_are_the_translation_worklist():
    a, b = prep("12973087370"), prep("8514409092")
    for p in (a, b):
        assert all(t["id"] == text_id(t["kind"], t["ko"]) for t in p["texts"])
        assert len({t["id"] for t in p["texts"]}) == len(p["texts"])
        kinds = {t["kind"] for t in p["texts"]}
        assert {"title", "brand", "option_name", "option_value", "spec_label", "spec_value"} <= kinds
    shared = {t["id"] for t in a["texts"]} & {t["id"] for t in b["texts"]}
    assert text_id("spec_label", "성별") in shared                         # the same Korean, the same id


def test_unknown_shop_or_category():
    with pytest.raises(ShopRulesMissing, match="skinsli: no transform rules"):
        rules_for("skinsli")
    with pytest.raises(ShopRulesMissing, match="Naver category 1 "):
        prep("8514409092", lambda l: l["specs"].update(category={"id": "1", "name": "x"}))


def test_keep_run_and_run_transform(tmp_path):
    src = tmp_path / "full-50002788"
    src.mkdir()
    (src / "products.jsonl").write_bytes(open(FX, "rb").read())
    for pid in ("7583123963", "999"):                                     # 999: an older run's product
        (src / "images" / pid).mkdir(parents=True)
        (src / "images" / pid / "a.webp").write_bytes(b"x")
    shops = tmp_path / "shops"
    target = keep_run.keep(str(src), str(shops))
    kept = os.path.join(target, "products.jsonl")
    assert open(kept, "rb").read() == open(FX, "rb").read() and not os.stat(kept).st_mode & stat.S_IWUSR
    assert sorted(os.listdir(os.path.join(target, "images"))) == ["7583123963"]
    with pytest.raises(keep_run.KeepError, match="already kept"):
        keep_run.keep(str(src), str(shops))
    first = run_transform.run("fairwardgolf", None, str(shops))
    out = os.path.join(first["out_dir"], "products.jsonl")
    once = open(out, "rb").read()
    run_transform.run("fairwardgolf", None, str(shops))
    assert open(out, "rb").read() == once                                  # the same input, the same bytes
    assert [p["status"] for p in first["prepared"]].count("ready") == 5
    assert first["report"][0].startswith("transform fairwardgolf: 5 products from 1 run(s): 5 ready, 0 held {}, notes")


def test_keep_run_refuses_mixed_shops(tmp_path):
    src = tmp_path / "run"
    src.mkdir()
    ls = list(lines().values())[:2]
    ls[1] = {**ls[1], "key": ls[1]["key"].replace("fairwardgolf", "skinsli")}
    (src / "products.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ls))
    with pytest.raises(keep_run.KeepError, match="one shop and one category"):
        keep_run.keep(str(src), str(tmp_path / "shops"))


def test_rows_that_do_not_fit_the_groups_are_held():
    def standard(line):                            # groups of another type: still the axes (not CUSTOM / SIMPLE)
        for g in line["specs"]["options"]["option_groups"]:
            g["type"] = "STANDARD"
    p = prep("8514409092", standard)
    assert p["status"] == "ready" and len(p["product"]["variants"]) == 69

    def unaligned(line):
        line["specs"]["options"]["option_groups"] = []
    p = prep("8514409092", unaligned)
    assert [h["code"] for h in p["held"]] == ["options_unaligned"] and p["product"]["variants"] == []


def test_runs_newest_wins_and_unfinished_copies_are_skipped(tmp_path):
    shops = tmp_path / "shops"
    first = dict(lines()["12945108653"])
    second = {**first, "details": {**first["details"], "name": first["details"]["name"] + " 신상"}}
    for i, line in enumerate((first, second)):
        src = tmp_path / f"run{i}"
        src.mkdir()
        (src / "products.jsonl").write_text(json.dumps(line, ensure_ascii=False) + "\n", encoding="utf-8")
        os.utime(src / "products.jsonl", (1_700_000_000 + i * 60, 1_700_000_000 + i * 60))
        keep_run.keep(str(src), str(shops))
    collected = shops / "fairwardgolf" / "collected"
    (collected / "50002788-29991231T000000Z.partial").mkdir()       # a stopped copy
    (collected / "stray.txt").write_text("x")
    assert len(run_transform.kept_runs("fairwardgolf", str(shops))) == 2
    [p] = run_transform.run("fairwardgolf", None, str(shops))["prepared"]
    assert p["product"]["title_ko"].endswith(" 신상") and p["source"]["line"] == 1      # the newer run's line


def test_run40_fixes():
    def delivery_note(line):                       # TaylorMade 10870655883: 선택사항 = 인기조합 / 배송메세지기입
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": "선택사항", "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": "a", "options": ["인기조합"]},
                                                {**base, "id": "b", "options": ["배송메세지기입"]}]
    p = prep("8514409092", delivery_note)
    assert len(p["product"]["variants"]) == 1 and p["product"]["facts"] == [{"label_ko": "", "value_ko": "인기조합"}]

    def legal_rows(line):
        line["specs"]["specs"] += [{"label": "인증정보", "value": "구매대행 상품으로 전기용품 안전관리법..."},
                                   {"label": "원산지", "value": "일본산(구매대행)"}]
    rows = {r["label_ko"]: r["value_ko"] for r in prep("12945108653", legal_rows)["product"]["specs"]}
    assert "인증정보" not in rows and rows["원산지"] == "일본산"

    def code_axis(line):                           # Callaway 13777887875: a one-value axis 상품번호 = '2109 cmix'
        line["specs"]["options"]["option_groups"][0]["name"] = "상품번호"
    assert prep("12945108653", code_axis)["product"]["facts"] == []

    label = prep("12973087370")["product"]["personalization"][0]["label_ko"]
    assert "★" not in label and "(필수)" not in label and "이름" in label

    def folded(line):
        line["specs"]["is_complete"] = False
    assert "specs_folded" in [h["code"] for h in prep("8514409092", folded)["held"]]

    def options_lost(line):                         # 2026-11-28, PGA TOUR 602882338: the details' 색상 group, the
        line["details"]["has_options"] = True       # page answer empty
        line["details"]["option_groups"] = [{"id": "850421834", "name": "색상", "type": "COMBINATION"}]
        line["specs"]["options"] = {"has_options": None, "option_groups": [], "variants": [], "simple_options": [],
                                    "text_options": [], "supplements": []}
    assert "options_lost" in [h["code"] for h in prep("8514409092", options_lost)["held"]]
    assert "options_lost" not in [h["code"] for h in prep("8514409092")["held"]]

    def overseas(line):
        line["specs"]["delivery"] = {"fee_type": "UNIT_QUANTITY_PAID", "base_fee": 99000, "is_overseas": True,
                                     "customs_tax_type": None}
    p = prep("8514409092", overseas)
    assert {"shipping_paid", "overseas_shipping"} <= {n["code"] for n in p["notes"]} and p["status"] == "ready"
    assert p["product"]["delivery"]["base_fee"] == 99000
    assert {"description_ko", "description_images"} <= set(p["product"])


def test_notes_for_vague_axis_names_and_paid_addons():
    def vague(line):
        line["specs"]["options"]["option_groups"][1]["name"] = "선택2"
    p = prep("8514409092", vague)
    assert {"code": "option_name_placeholder", "detail": "선택2"} in p["notes"]
    off = dataclasses.replace(RULES.categories["50002788"], paid_addons=False)
    p = prep("12973087370", rules=dataclasses.replace(RULES, categories={"50002788": off}))
    assert {"code": "paid_addons_left_out", "detail": "4 paid add-ons"} in p["notes"]   # XXIO 14: 4 paid utilities


def test_paid_variants_follow_the_category():
    pid = "8357720534"
    paid = {v["source_id"] for v in prep(pid)["product"]["variants"]}          # 50002788: paid_variants=True
    cat = dataclasses.replace(RULES.categories["50002788"], paid_variants=False)
    free = prep(pid, rules=dataclasses.replace(RULES, categories={"50002788": cat}))
    line = lines()[pid]
    priced = sum(1 for v in line["specs"]["options"]["variants"] if v["extra_price"])
    assert priced and len(paid) == len(line["specs"]["options"]["variants"])
    assert len(free["product"]["variants"]) == len(paid) - priced
    assert {"code": "paid_variants_left_out", "detail": f"{priced} variants change the price"} in free["notes"]
    assert "paid_variants_left_out" not in {n["code"] for n in prep(pid)["notes"]}


def test_pages40_fixes():
    def sets(line):                                # T2 / T8: 12종 in the title, 9종 sold too; doubled spaces
        line["details"]["name"] = "젝시오 12종 풀세트"
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": "옵션+아이언커버.하프백", "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": "a", "options": ["선택1  12종  카본"], "extra_price": 0},
                                                {**base, "id": "b", "options": ["선택2 9종 스틸"], "extra_price": 0}]
    p = prep("12945108653", sets)
    assert p["product"]["options"] == [{"name_ko": "옵션+아이언커버.하프백", "values_ko": ["12종 카본", "9종 스틸"]}]
    assert p["product"]["variants"][0]["options_ko"] == ["12종 카본"]
    assert p["product"]["variants"][0]["source_id"] == 'observed:["선택1  12종  카본"]'      # the SKU keeps the raw
    codes = {n["code"]: n["detail"] for n in p["notes"]}
    assert codes["title_names_one_variant"] == "12종" and codes["option_name_placeholder"] == "옵션+아이언커버.하프백"

    def mixed(line):                               # T4: no 성별 row, 남성 in the name, 여성 sets among the values
        line["specs"]["specs"] = [r for r in line["specs"]["specs"] if r["label"] != "성별"]
        line["details"]["name"] = "남성 풀세트"
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": "구성", "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": "a", "options": ["남성 R"], "extra_price": 0},
                                                {**base, "id": "b", "options": ["여성 L"], "extra_price": 0}]
    p = prep("8514409092", mixed)
    gender = p["product"]["attributes"]["gender"]
    assert gender["value"] == "mixed" and sorted(gender["variants"].values()) == ["mens", "womens"]

    def required_group(line):                      # T5: a free add-on group the buyer must choose from
        line["specs"]["options"]["supplements"] = [
            {"id": "1", "group": "유틸리티(필수선택)", "name": "유틸 4번", "price": 0, "stock_quantity": 3, "status": "SALE"}]
    assert prep("12973087370", required_group)["product"]["addons"] == [
        {"group_ko": "유틸리티", "name_ko": "유틸 4번", "required": True, "price_krw": 0, "price_usd": "0.00"}]

    def agency(line):                              # T6 / T7: the importer in brackets; a purchase-agency item
        line["specs"]["specs"] += [{"label": "원산지", "value": "일본(IRUGI SHOJI)"}]
        line["specs"]["delivery"] = {**(line["specs"].get("delivery") or {}), "policy_text": "해외 구매대행 상품",
                                     "extra_fee_text": "제주 도서산간 10,000"}
    p = prep("12945108653", agency)
    assert {r["label_ko"]: r["value_ko"] for r in p["product"]["specs"]}["원산지"] == "일본"
    assert "purchase_agency" in {n["code"] for n in p["notes"]}
    assert p["product"]["delivery"]["extra_fee_text"] == "제주 도서산간 10,000"


def test_reverify40_fixes():
    T = transform
    # title / spec rows true of part of the values (2026-11-06 re-run)
    opts = [{"name_ko": "구성", "values_ko": ["BM 풀세트 스틸 블랙 13PCS", "BM 풀세트 여성 실버 12PCS",
                                              "BM 풀세트 카본 골드 13PCS"]}]
    assert spec_variants.title_one_variant("지브이투어 BM 13 PCS 남성 여성 풀세트", opts) == ["13PCS"]
    flex = [{"name_ko": "선택", "values_ko": ["10.5도R 4번유틸", "10.5도SR 4번유틸", "9도S 4번유틸"]}]
    assert spec_variants.title_one_variant("스텔스2 드라이버10.5도R 4번유틸", flex) == ["10.5도R"]          # the title's own span
    pair = [{"name_ko": "세트", "values_ko": ["12종 스틸", "12종 카본", "9종 스틸", "9종 카본"]}]
    assert spec_variants.title_one_variant("PGM 풀세트 12종", pair) == ["12종"]
    assert spec_variants.title_one_variant("PGM 풀세트 스틸 카본 선택", pair) == []          # names the choice
    assert spec_variants.title_one_variant("PGM 풀세트", pair) == []
    # spec rows vs the variants: test_spec_variants.py
    # 원산지 with brackets inside brackets; numbering on add-ons; jump links
    assert T.spec_rows({"specs": [{"label": "원산지", "value": "중국산((주)위스트OEM)"}]}) == [
        {"label_ko": "원산지", "value_ko": "중국산"}]
    # a bracket hedging the country is the origin (OGIO 6316304324, the stand-bag 100 review, 2026-11-27)
    assert T.spec_rows({"specs": [{"label": "원산지", "value": "미국산(미국 외 제3국)"}]}) == [
        {"label_ko": "원산지", "value_ko": "미국 외 제3국"}]
    assert T.spec_rows({"specs": [{"label": "원산지", "value": "일본산(일본 또는 제 3국)"}]}) == [
        {"label_ko": "원산지", "value_ko": "일본 또는 제 3국"}]
    assert T._plain("1-1.남성 합피 장갑") == "남성 합피 장갑" and T._plain("6.쇼핑백") == "쇼핑백"
    assert T._plain("9.5도 드라이버") == "9.5도 드라이버"

    def numbered(line):                            # two values the same once 선택N is gone: kept, noted
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": "선택", "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": "a", "options": ["선택3 10.5 S"], "extra_price": 0},
                                                {**base, "id": "b", "options": ["선택6 10.5 S"], "extra_price": 0}]
        line["details"]["name"] = "남성 풀세트 [3PCS]"
        line["specs"]["delivery"] = {**(line["specs"].get("delivery") or {}), "extra_fee_area2": 3000,
                                     "extra_fee_text": "18000"}
        line["details"]["notice"] = {**(line["details"].get("notice") or {}), "terms": [
            {"label": "소비자가 부담하는 반품비용 등에 관한 정보", "value": "편도 18000원"}]}
    p = prep("12945108653", numbered)
    assert p["product"]["options"][0]["values_ko"] == ["선택3 10.5 S", "선택6 10.5 S"]
    codes = {n["code"]: n["detail"] for n in p["notes"]}
    assert codes["option_values_duplicate"] == "선택" and codes["few_pieces"] == "3PCS"
    assert p["product"]["delivery"]["extra_fee_text"] is None          # the return fee typed in the area field

    def other_number(line):                        # "7000" beside a 4,000 area fee: not the return fee, kept
        numbered(line)
        line["specs"]["delivery"]["extra_fee_text"] = "7000"
    assert prep("12945108653", other_number)["product"]["delivery"]["extra_fee_text"] == "7000"


def _fixture(pid):
    with open(os.path.join(os.path.dirname(FX), "collected", pid + ".json"), encoding="utf-8") as f:
        return json.load(f)


def test_pilot20_transform():
    # 2026-11-06 pilot on 20 more sets
    p = prepare(_fixture("8958060680"), RULES, "r", 1)               # "[당일출고]" on both values; only S ships today
    assert p["product"]["options"][0]["values_ko"] == ["스틸 샤프트 (S) SPEC", "카본 샤프트 (R) SPEC"]
    assert [v["today_dispatch"] for v in p["product"]["variants"]] == [True, False]
    assert p["product"]["variants"][0]["source_id"].startswith('observed:["[당일출고]')    # the SKU keeps the raw
    p = prepare(_fixture("13553116678"), RULES, "r", 1)              # "(선택)샤프트/드라이버/아이언"
    assert all(not o["name_ko"].startswith("(선택)") for o in p["product"]["options"])
    p = prepare(_fixture("13302492097"), RULES, "r", 1)              # 128 -> 100, 총클럽개수 3개
    codes = {n["code"]: n["detail"] for n in p["notes"]}
    assert codes["variants_capped"] == "128 -> 100" and codes["few_pieces"] == "3종"           # the title says it
    first = {}
    for v in p["product"]["variants"]:
        first[v["options_ko"][0]] = first.get(v["options_ko"][0], 0) + 1
    assert max(first.values()) - min(first.values()) <= 4             # shared out between the two drivers (was 64 / 36)
    p = prepare(_fixture("10816781893"), RULES, "r", 1)              # 사은품 오리지널커버 증정: a thing, hidden
    assert {n["code"]: n["detail"] for n in p["notes"]}["gift_hidden"] == "오리지널커버 증정"


def test_run40b_transform():
    # 2026-11-07, 40 more sets
    full = _fixture("12950788305")                                   # 497 combinations of 3 axes, cap 100
    p = prepare(full, RULES, "r", 1)
    assert len(p["product"]["variants"]) == 100
    sold = {tuple(v["options_ko"]) for v in p["product"]["variants"]}
    n = len(p["product"]["options"])
    pairs = lambda combos: {(a, x[a], b, x[b]) for x in combos for a in range(n) for b in range(a + 1, n)}
    every = {tuple(_tidy_all(r["options"])) for r in full["specs"]["options"]["variants"] if r.get("is_available")}
    assert pairs(every) <= pairs(sold)                                # every pair of values still buyable
    def few(pid):
        return {x["code"]: x["detail"] for x in prepare(_fixture(pid), RULES, "r", 1)["notes"]}.get("few_pieces")
    assert few("13058280430") == "3종" and few("10954221464") in ("5P", "하프세트") and few("13058200331") == "2종"
    assert few("11042680586") is None and few("13780241403") is None        # "10+1pcs"; a 12pc set (row 3개)
    origin = {r["label_ko"]: r["value_ko"] for r in prepare(_fixture("13026991307"), RULES, "r", 1)["product"]["specs"]}
    assert origin["원산지"] == "미국산(핑(미국) 미즈노(일본) 웨지퍼터(중국))"       # the parts' own countries
    p = prepare(_fixture("9168175809"), RULES, "r", 1)              # the only option is SIMPLE
    assert {"label_ko": "", "value_ko": "드라이버+우드+하이브리드/SR"} in p["product"]["facts"]
    p = prepare(_fixture("13462927626"), RULES, "r", 1)             # "[G192]01_미즈노 클럽 렌치"; 색상 = 세트 R / S
    assert p["product"]["addons"][0]["name_ko"] == "미즈노 클럽 렌치" and p["product"]["addons"][0]["group_ko"] == "렌치"
    assert "색상" in {x["code"]: x["detail"] for x in p["notes"]}["option_name_placeholder"]


def _tidy_all(values):
    return [transform._tidy(v) for v in values]


def test_few_pieces_not_when_a_variant_is_a_full_set():
    p = prepare(_fixture("6999516176"), RULES, "r", 1)              # title "4종 스틸", values 4종 / 12종 sets
    assert "few_pieces" not in {x["code"] for x in p["notes"]}


SIDECAR_ROWS = [["BM 캐디백 세트", "소재:PVC 코팅면/총무게:(캐디백+보스턴백)약4.95kg",
                 "사이즈:캐디백-91cm(세로)*31cm(폭)*40cm(가로),"],
                ["클럽중량(g) / 300g / 310g / 320g", "길이 / 45.5\""]]


def sidecar(rows=SIDECAR_ROWS, pid="7583123963"):
    links, _ = description_images.pick_links(lines()[pid]["details"].get("description") or {})
    return {"format": "description_images/1", "links_sha256": description_images.links_sha(links), "images": [
        {"link": f"https://shop-phinf.pstatic.net/{n}.jpg", "status": "read",
         "slices": [{"y0": 0, "y1": 100, "rows": [{"text": t, "conf": 0.99, "y": 0} for t in r]}]}
        for n, r in enumerate(rows)]}


def test_image_measures_switch_on_without_sidecar_is_a_note():
    pid = next(iter(lines()))
    p = prepare(copy.deepcopy(lines()[pid]), RULES_ON, "r", 1)
    assert {"code": "description_images_missing", "detail": "no sidecar: run description_images.py"} in p["notes"]
    assert p["status"] == prep(pid)["status"]                    # never holds


def test_image_measures_compose_per_variant():
    """The owner, 2026-11-10: a field the seller does not state is composed from the set's parts, the flat default
    is the last resort. 7583123963 ("13 PCS ... (백세트포함)"): three club weights are not the set, so 13 x the
    baseline 340 g (the women's 12PCS variants: 12 x) + the bag set's stated 4.95 kg; the package is that + the
    2 kg carton; the 45.5 in driver + 100 mm; a set with a bag: 400 x 320. Each carries the default it replaced."""
    pid = "7583123963"
    line = copy.deepcopy(lines()[pid])
    p = prepare(line, RULES_ON, "r", 1, sidecar())
    for v in p["product"]["variants"]:
        pk = v["package"]
        clubs = 12 if "12PCS" in " ".join(v["options_ko"]) else 13          # the variant's own count
        assert [(f["value"]["max"], f["confidence"], f["source"]) for f in pk.values()] == [
            (x, level, "composed") for x, level in ((clubs * 340 + 4950, 2), (clubs * 340 + 6950, 2), (1256, 3),
                                                    (400, 2), (320, 2))]
        assert [f["compared"] for f in pk.values()] == [{"value": x, "source": "category_default", "confidence": 1}
                                                        for x in (5700, 7000, 1250, 280, 230)]
        assert [x["from"] for x in pk["product_weight_g"]["parts"]] == [f"{clubs} clubs x baseline club weight", "stated"]
    note = next(n for n in p["notes"] if n["code"] == "measures_from_images")
    assert all(name in note["detail"] for name in pk)
    assert lines()[pid]["package"] == line["package"]            # the collected line is never changed


def test_image_measures_nothing_read_composes_what_the_listing_says():
    """Nothing in the images and no club count anywhere: the two weights stay the flat default. The length is the
    baseline driver + the margin, the sides those of the listing's bag state (the variants' "블랙백")."""
    pid = next(iter(lines()))
    p = prepare(copy.deepcopy(lines()[pid]), RULES_ON, "r", 1, sidecar([["좋은 클럽입니다"]], pid))
    for v, before in zip(p["product"]["variants"], prep(pid)["product"]["variants"]):
        pk = v["package"]
        assert [pk[n] for n in list(pk)[:2]] == [before["package"][n] for n in list(pk)[:2]]
        assert pk["product_weight_g"]["source"] == "category_default" and pk["product_weight_g"]["confidence"] == 1
        assert (pk["package_length_mm"]["value"]["max"], pk["package_length_mm"]["confidence"]) == (1240, 2)
        assert pk["package_width_mm"]["how"].startswith("box side, ")


def test_image_measures_stale_sidecar_is_a_note_and_not_used():
    """A sidecar read from other links (an older collection of the product) is not used."""
    pid = "7583123963"
    p = prepare(copy.deepcopy(lines()[pid]), RULES_ON, "r", 1, {**sidecar(), "links_sha256": "old"})
    assert any(n["code"] == "description_images_stale" for n in p["notes"])
    assert [v["package"] for v in p["product"]["variants"]] == [v["package"] for v in prep(pid)["product"]["variants"]]


def test_image_measures_without_a_profile_use_the_core_only(monkeypatch):
    """A category with the switch on and no parts profile (none mapped to its Naver id): club tables and bags mean
    nothing, and nothing is composed from parts; a stated product weight still counts (any category), and the
    package is that weight + the row's carton. A product's size is not its box."""
    import description_measures
    monkeypatch.setattr(description_measures, "CATEGORY_PROFILES", {})
    core = RULES_ON
    pid = "7583123963"
    p = prepare(copy.deepcopy(lines()[pid]), core, "r", 1, sidecar())
    assert all(f["source"] == "category_default" for v in p["product"]["variants"] for f in v["package"].values())
    p = prepare(copy.deepcopy(lines()[pid]), core, "r", 1,
                sidecar([["제품 무게 / 12kg", "제품 사이즈 / 140 x 35 x 30cm"]]))
    pk = p["product"]["variants"][0]["package"]
    assert (pk["product_weight_g"]["value"]["max"], pk["product_weight_g"]["confidence"]) == (12000, 4)
    assert (pk["package_weight_g"]["value"]["max"], pk["package_weight_g"]["confidence"]) == (14000, 3)
    assert pk["package_length_mm"]["source"] == "category_default"


def _images(pid):
    with open(os.path.join(os.path.dirname(FX), "description_images", pid + ".json"), encoding="utf-8") as f:
        return json.load(f)


def test_image_measures_read_the_typed_text():
    """8958060680: the bag's weight and the club table are typed, not in an image ("캐디백" / "무게 : 약 3.8kg",
    "클럽 무게(g) | R: 294 / S: 297 | R: 317 / S: 320 | R: 351 / S: 353 | 528"). Five weights of 11 clubs are not
    the set: 11 x the baseline club + the bag's own 3.8 kg."""
    pid = "8958060680"
    p = prepare(_fixture(pid), RULES_ON, "r", 1, _images(pid))
    for v in p["product"]["variants"]:
        w = v["package"]["product_weight_g"]
        assert (w["value"]["max"], w["how"], w["source"], w["confidence"]) == (11 * 340 + 3800, "clubs + bag", "composed", 2)
        assert w["parts"][1] == {"part": "bag", "value": 3800, "from": "stated", "quote": "무게 : 약 3.8kg",
                                 "said_by": "listing"}
        assert w["compared"] == {"value": 5700, "source": "category_default", "confidence": 1}
        assert v["package"]["package_length_mm"]["parts"][0]["value"] == 1149      # 45.25", not the bag's "47인치 대응"
    off = prepare(_fixture(pid), RULES_ON, "r", 1, {**_images(pid), "links_sha256": "old"})
    assert all(f["source"] == "category_default" for v in off["product"]["variants"] for f in v["package"].values())
    # read with the images or not at all: a stale sidecar is a note, the typed text waits for the next reading


def test_image_measures_the_spec_row_says_no_bag():
    """10337644911: 골프백포함여부 "미포함" (no bag word in the options, the title or the images): the clubs alone,
    in a box of a set without a bag."""
    pid = "10337644911"
    p = prepare(_fixture(pid), RULES_ON, "r", 1, _images(pid))
    for v in p["product"]["variants"]:
        w = v["package"]["product_weight_g"]
        assert w["how"] == "clubs, no bag" and w["parts"][0]["from"] == "11 clubs x median club weight"
        assert w["parts"][1] == {"part": "bag", "value": 0, "from": "not in the set", "said_by": "listing"}
        assert [v["package"][n]["value"]["max"] for n in ("package_width_mm", "package_height_mm")] == [200, 160]


def test_image_measures_compose_only_with_the_tables_block(monkeypatch):
    """10337644911 (11 clubs, 골프백포함여부 미포함): with the operator's `baselines` in the category's row, 11 x the
    median 326.5 g, that + the carton, the 45.25 in driver + the margin, the sides of a set without a bag. A row
    without the block composes nothing: the flat defaults, as before the block existed."""
    pid = "10337644911"
    p = prepare(_fixture(pid), RULES_ON, "r", 1, _images(pid))
    for v in p["product"]["variants"]:
        assert [(f["value"]["max"], f["how"], f["confidence"]) for f in v["package"].values()] == [
            (3592, "clubs, no bag", 2), (5592, "product weight + carton", 2), (1249, "longest club + margin", 3),
            (200, "box side, no bag", 2), (160, "box side, no bag", 2)]
        assert [f["compared"]["value"] for f in v["package"].values()] == [5700, 7000, 1250, 280, 230]
    assert {"code": "measures_from_images", "detail": "package_height_mm 4/4, package_length_mm 4/4, "
            "package_weight_g 4/4, package_width_mm 4/4, product_weight_g 4/4"} in p["notes"]
    table = copy.deepcopy(transform._measures_table())
    del table["rows"][0]["baselines"]
    monkeypatch.setattr(transform, "_measures_table", lambda: table)
    for v in prepare(_fixture(pid), RULES_ON, "r", 1, _images(pid))["product"]["variants"]:
        assert all(f["source"] == "category_default" and "compared" not in f for f in v["package"].values())


def test_image_measures_an_addon_boston_bag_is_not_the_package():
    """13734679551: "사이즈 / L48×W24×H30CM" is the Boston bag sold as an add-on ("RB LADY 보스턴 백" 46,000); it was
    the package's width and height (300 / 240). The set's own bag (title "캐디백 포함") states its weight, "약2.8Kg
    (본체)": the sides are the baseline's for a set with a bag."""
    pid = "13734679551"
    p = prepare(_fixture(pid), RULES_ON, "r", 1, _images(pid))
    for v in p["product"]["variants"]:
        pk = v["package"]
        assert [(pk[n]["value"]["max"], pk[n]["how"]) for n in ("package_width_mm", "package_height_mm")] == [
            (400, "box side, with bag"), (320, "box side, with bag")]
        assert pk["product_weight_g"]["value"]["max"] == 10 * 340 + 2800
        assert pk["product_weight_g"]["parts"][1]["quote"] == "중량 / 약2.8Kg (본체)"


def test_image_measures_a_collected_sellers_value_on_todays_scale():
    """6630856593 was collected with the 1-3 scale: its "중량: 약11.5kg / 4.7kg" (bound by club count) carries 2 in
    the line and 4 in the prepared record, with or without the description stage. The package, a default of
    7000 g below the 11.5 kg, is that weight + the carton: 3, the seller's own figure. Without the description
    stage no product weight stays above the package either (D2, 2026-11-17): the bare "중량" 11.5 kg over the
    default box is read as the box, the product weight is the default."""
    pid = "6630856593"
    assert {p["fields"]["product_weight_g"]["confidence"] for p in _fixture(pid)["package"]} == {2}
    p = prepare(_fixture(pid), RULES, "r", 1, _images(pid))
    for v in p["product"]["variants"]:
        weight, packed = v["package"]["product_weight_g"], v["package"]["package_weight_g"]
        if weight["source"] == "source_stated":
            assert (weight["value"]["max"], weight["confidence"], packed["source"]) == (4700, 4, "category_default")
        else:
            assert (weight["compared"]["value"], weight["compared"]["rejected"]) == (11500, "above_package")
            assert (packed["value"]["max"], packed["flags"]) == (11500, ["item_weight_as_packed"])
    p = prepare(_fixture(pid), RULES_ON, "r", 1, _images(pid))
    assert {v["package"]["product_weight_g"]["confidence"] for v in p["product"]["variants"]} == {4}
    for v in p["product"]["variants"]:
        weight, packed = v["package"]["product_weight_g"], v["package"]["package_weight_g"]
        assert weight["source"] == "source_stated" and weight["value"]["max"] in (4700, 11500)
        assert (packed["value"]["max"], packed["confidence"], packed["how"]) == \
            (weight["value"]["max"] + 2000, 3, "product weight + carton")


def test_image_measures_club_count_the_title_before_the_row():
    """The title's "N개" counts the clubs before the 총클럽개수 row and without one. 10481094198: the title's "10개
    풀세트" with a row of "3개" was a set of 3 clubs (846 g); shown on 13728190518 ("캘러웨이 워버드 골프채 세트 10개
    캐디백 포함", row "10개"), whose typed table gives the weights."""
    pid = "13728190518"
    for value in ("3개", None):
        line = _fixture(pid)
        rows = line["specs"]["specs"]
        assert [r["value"] for r in rows if r["label"] == "총클럽개수"] == ["10개"]
        line["specs"]["specs"] = [{**r, "value": value} if r["label"] == "총클럽개수" else r
                                  for r in rows if r["label"] != "총클럽개수" or value]
        p = prepare(line, RULES_ON, "r", 1, _images(pid))
        for v in p["product"]["variants"]:
            assert v["package"]["product_weight_g"]["parts"][0]["from"] == \
                "7 club weights + 3 x their median"                   # its table of seven (2026-11-11)


def test_naver_placeholder_manufacturer_is_not_a_spec():
    """13464713764, 2026-11-08: 제조사 "M0000000" is Naver's code for no manufacturer."""
    from transform import spec_rows
    rows = spec_rows({"specs": [{"label": "제조사", "value": "M0000000"}, {"label": "원산지", "value": "국내산"}]})
    assert rows == [{"label_ko": "원산지", "value_ko": "국내산"}]


def test_free_only_rules_turn_paid_off_for_every_category():
    from transform_shops import rules_for, without_paid
    free = without_paid(rules_for("fairwardgolf")).category("50002788")
    assert not free.paid_variants and not free.paid_addons and free.description_images
    assert rules_for("fairwardgolf").category("50002788").paid_addons          # the shop's own rule unchanged


def test_paid_variants_without_paid_addons():
    from transform_shops import rules_for, without_paid_addons
    rule = without_paid_addons(rules_for("fairwardgolf")).category("50002788")
    assert rule.paid_variants and not rule.paid_addons and rule.description_images


def test_measures_counts_and_single_clubs_2026_11_11():
    """The 300 sets of the fairwardgolf job: a club count in an option value ("4개 스틸 건백", "12+볼백"), a typed
    numbered composition, one club filed as a set (13743963823: a driving iron), a women's set."""
    from transform import _LADIES_RE, _MENS_RE, _NUMBERED_RE, _OPTION_COUNT_RE, _SET_RE
    from description_measures import GOLF_SET
    assert [int(m.group(1)) for m in _OPTION_COUNT_RE.finditer("4개 스틸 건백 / 12+볼백 / 10클럽 / 3개월")] == [4, 12, 10]
    assert _NUMBERED_RE.match("1> 드라이버: PXG 0211") and not _NUMBERED_RE.match("10.5도")
    title = "벤세이어스 RED LINE 드라이빙 아이언"
    assert GOLF_SET.single_item.search(title) and not _SET_RE.search(title)
    assert _SET_RE.search("접이식 실내 골프채 풀세트")                       # a set word keeps it a set
    assert _LADIES_RE.search("젝시오 14 여성 풀세트") and _MENS_RE.search("남녀공용 골프채")


def test_measures_option_counts_skip_the_irons_count_2026_11_11():
    """An option value that names a club kind counts the irons of a set picked over several options, not the set
    (13313940582 "드라이버 10.5도(R)+아이언 9개(R)", 13741964465 "8개구성(6~S)", 12211893510 "IR 7개L"); the title's
    closed list of clubs means no bag (13068838282)."""
    from transform import _CLOSED_TITLE_RE, _KIND_RE
    for o in ("드라이버 10.5도(R)+아이언 9개(R)", "8개구성(6~S)", "IR 7개L", "8개아이언", "7개(6-9+P+A+S)-L"):
        assert _KIND_RE.search(o), o
    for o in ("4개 스틸 건백", "12개세트 카본 R", "MTG040 12 스틸 로드+볼백"):
        assert not _KIND_RE.search(o), o
    assert _CLOSED_TITLE_RE.search("핑 G440K 드라이버 남성 골프채 조합세트 [드라이버+우드+유틸리티]")
    assert _CLOSED_TITLE_RE.search("야마하 Cs 여성용 클럽세트 (드라이버+아이언세트) 8I")
    assert not _CLOSED_TITLE_RE.search("테일러메이드 풀세트 [11개]")
    from transform import _SET_OPTION_RE
    assert not _SET_OPTION_RE.search("8개구성 NS820 (R)") and _SET_OPTION_RE.search("9개 스틸 스탠드백")


def test_measures_a_list_of_the_clubs_means_no_bag_2026_11_11():
    """The clubs listed with no bag: down to the putter (8437045488, 10208717296), or with a count (12999322418, the
    typed line of 12931412033); a bag word in the list keeps it open; a kind alone says nothing."""
    from transform import _closed_list
    from description_measures import GOLF_SET as G
    for text in ("11.5L 5번유틸 7아이언 퍼터", "10.5R유틸4번R8아이언R퍼터", "드라이버 10.5도 R, 아이언 6개",
                 "드라이버+8개아이언 9개 구성"):
        assert _closed_list(text, G), text
    for text in ("드라이버+우드+아이언+퍼터+캐디백", "카본 아이언 구성 11개", "10.5도 R"):
        assert not _closed_list(text, G), text


def test_a_sellers_contact_note_is_no_option_and_no_addon():
    """The iron sets' review (2026-11-15): a phone number in an option name (9707668123), a "contact us" variant
    (12198910588) and add-on (12219474816) were published."""
    from transform import _axis_name, _contact_only
    assert _axis_name("샤프트 선택(문의010-7229-8779)") == "샤프트 선택"
    assert _contact_only("커스텀 오더는 톡톡 문의 부탁드립니다.") and _contact_only("특주주문시 연락주세요(02-2200-1633)")
    assert not _contact_only("A(주문전문의)") and not _contact_only("7아이언세트 L") and not _contact_only("오른손(기본)")

    def contact_row(line):
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": "구성", "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": "a", "options": ["7아이언세트 L"]},
                                                {**base, "id": "b", "options": ["커스텀 오더는 톡톡 문의 부탁드립니다."]}]
    assert len(prep("8514409092", contact_row)["product"]["variants"]) == 1


def test_the_maker_naming_a_longer_brand_the_title_names_wins():
    """7186088743 (2026-11-15): 혼마 in the brand row, 무쯔미혼마 the maker, "무쯔미 혼마 스페셜 2스타" the title: a Mutsumi
    Honma set, not Honma. A Korean distributor's name (지브이골프코리아) never wins."""
    def mutsumi(line):
        line["details"]["name"] = "무쯔미 혼마 스페셜 2스타 여성 경량 아이언세트 (8개)"
        line["specs"]["facts"]["brand"] = {"value": "혼마", "source": "specs:브랜드"}
        line["specs"]["facts"]["manufacturer"] = {"value": "무쯔미혼마", "source": "specs:제조사"}
    assert prep("8514409092", mutsumi)["product"]["brand_ko"] == "무쯔미혼마"
    assert prep("8514409092")["product"]["brand_ko"] == "지브이투어"


def test_a_sellers_note_leaves_an_option_value():
    """2026-11-15: "L/세금미포함" (tax not included) and "A(주문전문의)" (ask before ordering) were published as values."""
    from transform import _without_notes
    assert _without_notes(["L/세금미포함", "A/세금미포함"]) == ["L", "A"]
    assert _without_notes(["A(주문전문의)", "L(주문전문의)"]) == ["A", "L"]
    assert _without_notes(["L", "L 당일출고"]) is None                  # two values would be one: kept
    assert _without_notes(["7아이언세트 L", "8아이언세트 L"]) is None      # no note


def test_sets_only_leaves_a_single_clubs_variant_out_and_holds_a_product_of_them():
    """Wedges (sets_only, the owner 2026-11-15): of a set-or-single listing only the set variants are sold
    (12710842654 "50도+56도 세트" kept, "50도" out); a listing whose every variant is one wedge is held."""
    from transform import single_club
    for single in (["60 Degree-1PC", "1 TARNISH 60 Degree"], ["Black Left Handed", "LH Black 52 Degree"],
                   ["GRF539-52 degrees"], ["52도 웨지 블랙 1개"], ["56도"], ["48 (Y그라인드)", "DG S200"]):
        assert single_club(single), single
    for kept in (["50/54/58 Degree-3PCS"], ["RH Black 52 56 60 Set"], ["52+56+60"], ["black"], ["Left"],
                 ["스틸파이버 i60R"], ["NS PRO 950 R"], ["50도+56도 세트", "NS PRO 950 R"]):   # i60R is a shaft
        assert not single_club(kept), kept
    cat = dataclasses.replace(RULES.categories["50002788"], sets_only=True)
    rules = dataclasses.replace(RULES, categories={"50002788": cat})

    def wedges(values):
        def edit(line):
            line["specs"]["options"]["option_groups"] = [{"id": "1", "name": "로프트", "type": "COMBINATION"}]
            base = line["specs"]["options"]["variants"][0]
            line["specs"]["options"]["variants"] = [{**base, "id": str(i), "options": [v], "extra_price": 0}
                                                    for i, v in enumerate(values)]
        return edit
    p = prep("12945108653", wedges(["50도+56도 세트", "50도", "56도"]), rules=rules)
    assert len(p["product"]["variants"]) == 1 and "세트" in p["product"]["variants"][0]["source_id"]
    held = prep("12945108653", wedges(["52도", "56도", "60도"]), rules=rules)
    assert held["status"] == "held" and "single_only" in {h["code"] for h in held["held"]}


def test_sets_only_holds_a_title_that_sells_one_piece():
    """2026-11-15, the wedge pilot: "골프 웨지 세트 52 56 60도 갭 샌드 로브 60도 웨지 실버 1개" sells one wedge."""
    from transform import _ONE_PIECE_RE
    for title in ("골프 웨지 세트 52 56 60도 갭 샌드 로브 60도 웨지 실버 1개", "BombTech 골프 웨지 세트 52 56 60도 실버 1개",
                  "남성용 단조 풀페이스 골프 웨지 세트 52 56 60도 CNC 밀링 블랙. 56° 1개"):
        assert _ONE_PIECE_RE.search(title), title
    for title in ("테일러메이드 MG5 웨지 SB 세트 3개", "웨지 3종 세트 11개", "골프 웨지 세트 1개 구성", "USC U-21 웨지 2개 세트"):
        assert not _ONE_PIECE_RE.search(title), title
    cat = dataclasses.replace(RULES.categories["50002788"], sets_only=True)
    rules = dataclasses.replace(RULES, categories={"50002788": cat})

    def one(line):
        line["details"]["name"] = "골프 웨지 세트 52 56 60도 갭 샌드 로브 60도 웨지 실버 1개"
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": "색상", "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": "a", "options": ["실버"], "extra_price": 0}]
    held = prep("12945108653", one, rules=rules)
    assert held["status"] == "held" and "single_only" in {h["code"] for h in held["held"]}


def test_a_loft_restated_on_a_second_axis_is_one_club_but_two_club_slots_are_two_clubs():
    """2026-11-15, the lenses: two Yamato 'set or single' imports published as sets (12951827729, 12921931106), every
    variant one wedge written on two axes ("Size: 56 Degree" + "Style Name: Black 56 Degree"); the TaylorMade MG5
    sets (12701183962, 13646379989) pick one club per axis and may pick one loft twice: kept."""
    from transform import _club_slots, single_club
    yamato = ["Size", "Style Name"]
    for values in (["1 56 Degree", "1 Black 56 Degree"], ["56 Degree", "Black 56 Degree"], ["60 Degree", "60 Degree"]):
        assert single_club(values, yamato), values
    for names, values in ((["옵션 1", "옵션 2"], ["52.09 SB", "52.09 SB"]),
                          (["웨지 로프트 바운스 선택-1", "웨지 로프트 바운스 선택-2", "웨지 로프트 바운스 선택-3"],
                           ["48도 09 바운스", "48도 09 바운스", "48도 09 바운스"]),
                          (["SB웨지1", "SB웨지2"], ["크롬56도(12도)", "크롬56도(12도)"])):
        assert _club_slots(names) and not single_club(values, names), (names, values)
    assert not _club_slots(["Size", "Style Name"]) and not _club_slots(["로프트"])
    assert not single_club(["52 Degree", "56 Degree"], yamato)                          # two lofts: two clubs


def test_written_out_escapes_are_decoded_before_the_title_is_read():
    """2026-11-15: 15 products carried "u2013" / "u2019" as text (13016883852 "개별 u2013 단조", 13209544038 "세트 u2013
    소년 u2019 & 소녀"); it reached the titles, the handles and dedupe's numbers."""
    from description_clean import decode_escapes, decode_line
    assert decode_escapes("세트 u2013 소년 u2019 & 소녀") == "세트 – 소년 ' & 소녀"
    assert decode_escapes("PGM 남성 u2019s 컴플리트 U2013 티타늄") == "PGM 남성 's 컴플리트 – 티타늄"
    for kept in ("clubface scuffed", "U2000X", "A11N db4P LH01-52", "u20", "abcu2013", "", None):
        assert decode_escapes(kept) == kept
    line = {"key": "k", "details": {"name": "웨지 u2013 단조", "description": {"text": "a u2019 b", "html": "x u2013"}},
            "listing": {"name": "웨지 u2013 단조"}, "specs": {}}
    out = decode_line(line)
    assert out["details"]["name"] == out["listing"]["name"] == "웨지 – 단조"
    assert out["details"]["description"] == {"text": "a ' b", "html": "x u2013"}            # the html as it is
    assert line["details"]["name"] == "웨지 u2013 단조"                                       # the line not changed


def test_the_four_live_categories_are_reviewed_and_a_new_one_is_not():
    """2026-11-16, draft first: the categories live before it publish ACTIVE as before; a new category is DRAFT
    until the owner marks it reviewed. The free-only and no-add-on variants of the rules keep the mark."""
    from transform_shops import CategoryRules, reviewed, rules_for, without_paid, without_paid_addons
    live = ("50002788", "50002787", "50002670", "50002783")
    assert all(reviewed("fairwardgolf", c) for c in live) and CategoryRules().reviewed is False
    for variant in (without_paid, without_paid_addons):
        assert all(variant(rules_for("fairwardgolf")).category(c).reviewed for c in live)
    assert not reviewed("fairwardgolf", "999") and not reviewed("nosuchshop", "1") and not reviewed("fairwardgolf", None)
    # 50002784 chippers (the owner, 2026-11-18): paid variants yes, paid add-ons no; DRAFT first until the owner
    # activated the 90 drafts after the lens review and marked it reviewed (2026-11-19)
    chippers = rules_for("fairwardgolf").category("50002784")
    assert reviewed("fairwardgolf", "50002784") and chippers.paid_variants and not chippers.paid_addons
    assert chippers.description_images and not chippers.sets_only and not chippers.wedge_sets


def test_stated_weights_checked_without_the_description_images():
    """D2 (2026-11-17) for every product, not only one with a current sidecar: 6630856593's server "중량: 약11.5kg"
    of the 12-club sets over the 7000 g default box, with no sidecar and with a stale one, never goes out as a
    product weight above the package."""
    pid = "6630856593"
    stale = {**_images(pid), "links_sha256": "0" * 64}
    for images in (None, stale):
        p = prepare(_fixture(pid), RULES_ON, "r", 1, images)
        codes = {n["code"] for n in p["notes"]}
        assert codes & {"description_images_missing", "description_images_stale"}
        for v in p["product"]["variants"]:
            weight, packed = v["package"]["product_weight_g"], v["package"]["package_weight_g"]
            assert (weight.get("value") or {}).get("max", weight.get("central")) <= \
                (packed.get("value") or {}).get("max", packed.get("central"))


# ---- a free gift as an option axis (2026-11-18, the chipper review) ------------------------------------------------

def _chipper(pid):
    with open(os.path.join(os.path.dirname(FX), "collected", pid + ".json"), encoding="utf-8") as f:
        return json.load(f)


def test_a_free_gifts_sizes_are_not_versions_of_the_chipper():
    """Missile Black Eagle 10421264752 (2026-11-18): the club has no option; its 7 variants were the free FILA glove's
    sizes ("휠라 양피장갑 왼손 19호 ... 25호 1장", axis 사은품, extra_price 0). Chippers (gift_axis_out): one variant,
    the first row's SKU kept (in stock or not), a note; another category's rules keep the 7 (its sets' gifts are a bag set, a putter,
    a club the buyer picks: the owner's word)."""
    line = _chipper("10421264752")
    p = json.loads(json.dumps(prepare(copy.deepcopy(line), RULES_ON, "50002784-test", 1)))
    [v] = p["product"]["variants"]
    assert p["product"]["options"] == [] and v["options_ko"] == [] and v["price_krw"] == 89000
    assert v["source_id"] == 'observed:["35인치","휠라 양피장갑 왼손 19호 1장"]'
    assert {"code": "gift_axis_dropped", "detail": "사은품 (7 values): a free gift, not a version; 7 -> 1 rows"} \
        in p["notes"]
    assert not [t for t in p["texts"] if "양피장갑" in t["ko"]]           # nothing of the gift left to translate
    off = dataclasses.replace(RULES_ON, categories={**RULES_ON.categories, "50002784": dataclasses.replace(
        RULES_ON.categories["50002784"], gift_axis_out=False)})
    kept = prepare(copy.deepcopy(line), off, "50002784-test", 1)
    assert len(kept["product"]["variants"]) == 7 and kept["product"]["options"][0]["name_ko"] == "사은품"


@pytest.mark.parametrize("names, rows, kept", [
    # a gift priced apart is a choice: stays
    (["사은품"], [("장갑 S", 100), ("장갑 L", 120)], ([0], 2)),
    # the set itself with a gift ("옵션+사은품 하프백", 13457270622): a product choice, stays
    (["옵션+사은품 아이언커버"], [("레바26 민트", 100), ("레바26 블랙", 100)], ([0], 2)),
    # every value only adds a gift to a product choice ("3세대흑백95-115cm클럽커버증정", 13824501696): stays
    (["옵션"], [("흑백95-115cm클럽커버증정", 100), ("흑황95-115cm클럽커버증정", 100)], ([0], 2)),
    # every value is the gift ("[사은품] 장갑 22호"): goes
    (["선택"], [("[사은품] 장갑 22호", 100), ("[사은품] 장갑 23호", 100)], ([], 1)),
    # a gift beside the club's own axis: one row per loft, its first row (in stock when any row is)
    (["로프트", "증정 장갑"], [("35도", "S", 100, False), ("35도", "M", 100), ("45도", "S", 110), ("45도", "M", 110)],
     ([0], 2)),
    # a review event's gift (Ohzeti 7460229681, 2026-12-06: 참여(산타모자 증정) / 미참여(모자 미증정)): goes
    (["향", "리뷰이벤트"], [("C타입", "참여(산타모자 증정)", 100), ("C타입", "미참여(모자 미증정)", 100)], ([0], 1)),
])
def test_which_gift_axes_go(names, rows, kept):
    rows = [{"options": list(r[:len(names)]), "price": r[len(names)],
             "is_available": r[len(names) + 1] if len(r) > len(names) + 1 else True} for r in rows]
    keep, left, said = transform._drop_gift_axes(names, list(range(len(names))), rows)
    assert (keep, len(left)) == kept and (said is None) == (len(left) == len(rows))
    if names[0] == "로프트":
        assert [(r["options"], r["is_available"]) for r in left] == [(["35도", "S"], True), (["45도", "S"], True)]


def test_a_gift_size_sold_out_keeps_the_variant():
    """The review of 569b77f: the row kept for a dropped gift axis is the tuple's first, not its first in stock, so a
    glove size selling out moves no source_id / SKU / variant id of a published chipper (10421264752: 19호 first)."""
    line = _chipper("10421264752")
    before = prepare(copy.deepcopy(line), RULES_ON, "50002784-test", 1)["product"]["variants"]
    sold = copy.deepcopy(line)
    sold["specs"]["options"]["variants"][0].update(stock_quantity=0, is_available=False)    # the page's row: 19호 out
    after = prepare(sold, RULES_ON, "50002784-test", 1)["product"]["variants"]
    assert [(v["source_id"], v["sku"], v["naver_variant_id"]) for v in after] \
        == [(v["source_id"], v["sku"], v["naver_variant_id"]) for v in before]
    assert "19호" in after[0]["source_id"] and after[0]["available"] is True


def test_a_dropped_gifts_tuple_is_out_only_when_every_row_is():
    rows = [{"options": ["35도", g], "price": 100, "is_available": a} for g, a in (("S", False), ("M", False))]
    assert [r["is_available"] for r in transform._drop_gift_axes(["로프트", "사은품"], [0, 1], rows)[1]] == [False]
    rows[1]["is_available"] = None
    assert [r["is_available"] for r in transform._drop_gift_axes(["로프트", "사은품"], [0, 1], rows)[1]] == [None]


# ---- women's knit cardigans 50002797 (the owner, 2026-11-19) ------------------------------------------------------

def _knit(groups, variants, notice=(), specs=()):
    """The chipper fixture as a knit cardigan of 50002797: its options, notice and spec rows replaced."""
    line = copy.deepcopy(_chipper("10421264752"))
    line["specs"]["category"] = {"id": "50002797", "name": "니트",
                                 "path": ["스포츠/레저", "골프", "골프의류", "니트"]}
    line["details"]["name"] = "[현대백화점] 레노마골프 여성 조직감 방풍 집업 니트 가디건 RWSCN8208"
    line["specs"]["options"]["option_groups"] = [{"id": str(i), "name": n, "type": "COMBINATION"}
                                                 for i, n in enumerate(groups)]
    line["specs"]["options"]["variants"] = [
        {"id": str(900 + i), "name": " / ".join(v), "options": list(v), "extra_price": extra, "stock_quantity": 9,
         "is_available": True, "is_today_dispatch": None} for i, (v, extra) in enumerate(variants)]
    line["details"]["notice"] = {"type": "WEAR", "items": [
        {"label": label, "value": value, "is_see_description": see} for label, value, see in notice]}
    line["specs"]["specs"] = [{"label": label, "value": value} for label, value in specs]
    return line


def test_the_knit_rules_are_the_owners():
    knit = rules_for("fairwardgolf").category("50002797")
    assert knit.paid_variants and not knit.paid_addons and knit.description_images and knit.gift_axis_out
    assert knit.no_choice_out and knit.composition and knit.reviewed   # the owner 2026-11-20: live after wave 1
    assert not knit.sets_only and not knit.wedge_sets and not knit.agency_needs_brand
    assert not any(c.no_choice_out or c.composition for k, c in rules_for("fairwardgolf").categories.items()
                   if k not in ("50002796", "50002797", "50002798", "50002799", "50002802", "50002801", "50002816",
                                 "50001740", "50002791", "50002793", "50002790", "50002814", "50002819"))
                                 # the clubs' stay


def test_the_windbreaker_rules_are_the_knits_and_it_is_reviewed():
    """50002798 (2026-11-20, the owner delegated the values): the knit cardigans' apparel choices; a new category goes
    DRAFT (reviewed False) until the lens review and the owner's activation."""
    knit, wind = (rules_for("fairwardgolf").category(c) for c in ("50002797", "50002798"))
    assert dataclasses.replace(knit, sizes_mens=None) == wind and wind.reviewed
    assert knit.sizes_mens == "mens_tops" and knit.draft_leaves == ()      # men's knits, reviewed 2026-11-22
    assert wind.sizes == "womens_tops"


def test_the_jacket_rules_are_the_windbreakers():
    """50002799 재킷 (2026-11-21, the owner's decision: the same section as 50002798): the same rules, not reviewed."""
    wind, jacket = (rules_for("fairwardgolf").category(c) for c in ("50002798", "50002799"))
    assert dataclasses.replace(jacket, reviewed=True) == wind and not jacket.reviewed   # 재킷: drafts first


def test_no_choice_values_are_not_versions_of_the_cardigan():
    """"선택안함" on the 사이즈 axis is a row of nothing: it goes; an axis of nothing but "없음" goes whole; a plus size
    at +5,000 KRW stays (paid variants)."""
    rows = [(("블랙", "55", "없음"), 0), (("블랙", "66", "없음"), 0), (("블랙", "선택안함", "없음"), 0),
            (("아이보리", "55", "없음"), 0), (("아이보리", "88", "없음"), 5000), (("아이보리", "선택 안함", "없음"), 0)]
    p = prepare(_knit(["색상", "사이즈", "추가"], rows), RULES_ON, "50002797-test", 1)
    assert [(o["name_ko"], o["values_ko"]) for o in p["product"]["options"]] == [
        ("색상", ["블랙", "아이보리"]), ("사이즈", ["55", "66", "88"])]
    assert sorted(v["price_krw"] for v in p["product"]["variants"]) == [89000, 89000, 89000, 94000]
    note = next(n for n in p["notes"] if n["code"] == "no_choice_dropped")
    assert note["detail"] == "사이즈: 선택 안함, 선택안함; 추가: no choice on every row, the axis; 6 -> 4 rows"


@pytest.mark.parametrize("names, rows, kept, said", [
    (["색상"], ["블랙", "선택안함"], ([0], 1), True),
    (["색상"], ["블랙", "그레이"], ([0], 2), False),
    (["색상", "옵션"], [("블랙", "필요없음"), ("그레이", "필요 없음")], ([0], 2), True),
    (["색상"], ["1. 선택없음", "블랙"], ([0], 1), True),
    (["색상"], ["없음 표시 블랙"], ([0], 1), False),                       # a word inside a value is no "no choice"
])
def test_which_no_choice_values_go(names, rows, kept, said):
    rows = [{"options": list(r) if isinstance(r, tuple) else [r], "price": 100, "is_available": True} for r in rows]
    keep, left, note = transform._drop_no_choice(names, list(range(len(names))), rows)
    assert (keep, len(left)) == kept and (note is not None) == said


def test_a_variant_adding_matches_or_a_lighter_goes_when_another_remains():
    """The owner 2026-12-07 (fire_starters.py): they never ship; every variant with them stays, the note says so."""
    rows = [{"options": [v], "price": 100, "is_available": True} for v in ("캔들 단품", "캔들+성냥", "라이터추가")]
    left, note = transform._drop_fire_starter_rows([0], rows)
    assert [r["options"][0] for r in left] == ["캔들 단품"] and note == "2 variants: 캔들+성냥, 라이터추가"
    both = [{"options": [v], "price": 100, "is_available": True} for v in ("성냥 포함 A", "성냥 포함 B")]
    assert transform._drop_fire_starter_rows([0], both) == (both, None)
    assert transform._drop_fire_starter_rows([0], rows[:1]) == (rows[:1], None)


_DGB_TROUSERS = ["베이지M(55)", "베이지L(66)", "베이지XL(77)", "블랙M(55)", "블랙L(66)", "블랙XL(77)"]


def _dgb_rows():
    """DGB 10972881555 (the knit lens review, 2026-11-20): a cardigan in 3 colours, trousers offered at +31,900."""
    return [((colour, pants), 31900) for colour in ("아이보리", "그레이", "블랙") for pants in _DGB_TROUSERS] \
        + [((colour, "선택없음"), 0) for colour in ("아이보리", "그레이", "블랙")]


def test_a_paid_add_on_axis_leaves_the_cardigan_at_its_price():
    """"선택없음" at +0 and every other value at extra cost: an add-on (trousers), not a version of the cardigan. Paid
    add-ons off (50002797): the 3 cardigans stay at the base price, the trousers' axis goes."""
    p = prepare(_knit(["로토토 블루종 가디건 색상", "면스판바지(2000추가할인)"], _dgb_rows()), RULES_ON, "50002797-test", 1)
    assert [(o["name_ko"], o["values_ko"]) for o in p["product"]["options"]] == [
        ("로토토 블루종 가디건 색상", ["아이보리", "그레이", "블랙"])]
    assert [v["price_krw"] for v in p["product"]["variants"]] == [89000, 89000, 89000]
    assert ["선택없음" in v["source_id"] for v in p["product"]["variants"]] == [True, True, True]
    note = next(n for n in p["notes"] if n["code"] == "no_choice_dropped")
    assert note["detail"] == ('면스판바지(2000추가할인): a paid add-on ("선택없음" at no extra cost), left out with the axis; '
                              '21 -> 3 rows')


def test_a_paid_add_on_axis_stays_whole_where_paid_add_ons_are_sold():
    on = dataclasses.replace(RULES_ON, categories={**RULES_ON.categories, "50002797": dataclasses.replace(
        RULES_ON.categories["50002797"], paid_addons=True)})
    p = prepare(_knit(["로토토 블루종 가디건 색상", "면스판바지(2000추가할인)"], _dgb_rows()), on, "50002797-test", 1)
    assert p["product"]["options"][1]["values_ko"] == _DGB_TROUSERS + ["선택없음"] and len(p["product"]["variants"]) == 21
    assert "no_choice_dropped" not in {n["code"] for n in p["notes"]}


@pytest.mark.parametrize("rows, left, said", [
    ([("블랙", "선택없음", 100), ("블랙", "바지", 200), ("그레이", "선택없음", 100), ("그레이", "바지", 200)],
     2, "바지: a paid add-on"),                                          # the add-on's axis goes, its rows stay
    ([("블랙", "미선택", 100), ("블랙", "모자", 105)], 1, "바지: a paid add-on"),   # 미선택 says it too
    ([("블랙", "선택없음", 100), ("블랙", "바지", 100)], 1, "바지: 선택없음"),    # at one price: the old rule
    ([("블랙", "선택없음", 100), ("블랙", "바지", 200), ("그레이", "바지", 200)], 2, "바지: 선택없음"),  # not on every colour
])
def test_which_no_choice_axes_are_paid_add_ons(rows, left, said):
    rows = [{"options": [c, v], "price": price, "is_available": True} for c, v, price in rows]
    keep, kept, note = transform._drop_no_choice(["색상", "바지"], [0, 1], rows)
    assert len(kept) == left and note.startswith(said)
    assert keep == ([0] if "add-on" in said else [0, 1])


def test_the_clubs_keep_a_no_choice_value():
    rows = [(("35인치", "선택안함"), 0), (("35인치", "헤드커버"), 0)]
    line = _knit(["길이", "추가"], rows)
    line["specs"]["category"] = {"id": "50002784", "name": "치퍼"}
    p = prepare(line, RULES_ON, "50002784-test", 1)
    assert p["product"]["options"][0]["values_ko"] == ["선택안함", "헤드커버"] and "composition_ko" not in p["product"]


def test_the_composition_rows_are_kept_for_the_duty_and_the_description():
    line = _knit(["색상"], [(("블랙",), 0), (("그레이",), 0)],
                 notice=[("제품소재", "상세페이지 참조", True), ("섬유의 조성 또는 혼용률", "아크릴 50%, 울 30%, 나일론 20%", False),
                         ("색상", "블랙, 그레이", False)],
                 specs=[("소재", "울혼방"), ("브랜드", "레노마골프")])
    p = prepare(line, RULES_ON, "50002797-test", 1)
    assert p["product"]["composition_ko"] == [
        {"label_ko": "소재", "value_ko": "울혼방", "source": "spec"},
        {"label_ko": "섬유의 조성 또는 혼용률", "value_ko": "아크릴 50%, 울 30%, 나일론 20%", "source": "notice"}]
    from shop_pricing import policy
    box = {f: {"central": n, "confidence": 1} for f, n in (("package_length_mm", 280), ("package_width_mm", 220),
                                                           ("package_height_mm", 40), ("package_weight_g", 400))}
    variant = {**p["product"]["variants"][0], "package": box}       # the fixture's package rows are the chipper's
    b = policy("fairwardgolf").quote(variant, p["product"], "50002797").breakdown
    assert b is not None and b["dutyRate"] == "0.125" and b["dutyBasis"]["byFibre"] == "0.32" and b["dutyBasis"]["fibre"] == "man-made" \
        and b["dutyBasis"]["source"] == "notice" and b["coefficient"] == "1.10"


def test_the_long_sleeve_top_rules_are_the_windbreakers_and_reviewed():
    """50002796 (2026-11-21, the owner's section): the windbreakers' apparel rules; DRAFT first."""
    wind, tops = (rules_for("fairwardgolf").category(c) for c in ("50002798", "50002796"))
    assert dataclasses.replace(tops, variant_screen=(), variant_drop=(), sizes_mens=None) == wind and tops.reviewed
    assert tops.sizes_mens == "mens_tops" and tops.draft_leaves == ()      # the men's section reviewed 2026-11-22
    import transform_shops
    assert not transform_shops.draft_leaf("fairwardgolf", "50002796", ["mens-fall-long-sleeve-tops"])
    assert not transform_shops.draft_leaf("fairwardgolf", "50002796", ["womens-fall-long-sleeve-tops"])
    assert tops.variant_screen == ("short_sleeve", "cardigan", "vest")   # no 반팔 variant (2026-11-21)
    assert tops.variant_drop == ("trousers", "outerwear", "cooling")     # left out, the tops sold (2026-11-25)


def test_values_one_once_spaces_are_ignored_are_one_value():
    """6348591839 (2026-11-24): the seller wrote "C타입. 슬림일자블랙" on the XL row only and "C타입. 슬림일자 블랙"
    on the others; the store had "Slim Straight-LegBlack" next to "Slim Straight-Leg Black". One value, spaced; the
    raw tuple stays the SKU's."""
    rows = [{"options": [c, s], "price": 100} for c, s in (
        ("C타입. 슬림일자 블랙", "55（S）"), ("C타입. 슬림일자 블랙", "77（L）"), ("C타입. 슬림일자블랙", "88（XL）"),
        ("C타입. 슬림일자베이지", "55（S）"), ("C타입. 슬림일자 베이지", "66（M）"), ("A타입. 일자 블랙", "55（S）"))]
    out = transform._spacing_merged(rows, [0, 1])
    assert [r["options"][0] for r in out] == ["C타입. 슬림일자 블랙"] * 3 + ["C타입. 슬림일자 베이지"] * 2 \
        + ["A타입. 일자 블랙"]
    assert out[2]["raw_options"] == ["C타입. 슬림일자블랙", "88（XL）"] and "raw_options" not in out[0]
    twice = rows[:1] + [{"options": ["C타입. 슬림일자블랙", "55（S）"], "price": 100}]   # the same row once merged
    assert [r["options"] for r in transform._spacing_merged(twice, [0, 1])] == [["C타입. 슬림일자 블랙", "55（S）"]]


def test_spacing_merge_drops_a_repeat_in_either_order():
    """The fix review 2026-11-24: the run-together spelling first, the spaced one after, became two equal rows."""
    rows = [{"options": ["슬림일자블랙", "55"]}, {"options": ["슬림일자 블랙", "55"]}, {"options": ["슬림일자 블랙", "66"]}]
    out = transform._spacing_merged(rows, [0, 1])
    assert [r["options"] for r in out] == [["슬림일자 블랙", "55"], ["슬림일자 블랙", "66"]]


# ---- the owner's sizes block (variants_by_owner.json "sizes", 2026-11-25) -----------------------------------------

def _owned(pid, sizes, rules=RULES_ON):
    sidecar = os.path.join(os.path.dirname(FX), "description_images", pid + ".json")
    with open(sidecar, encoding="utf-8") as f:
        images_text = json.load(f)
    return prepare(_fixture(pid), rules, "r", 1, images_text, None, sizes)


def test_the_owners_gender_sizes_on_that_profile():
    """adidas 9069946345 states no gender (Golf Pants hold such a product): the owner says men's, so its cm waists
    are sized on mens_bottoms (the women's grid made 85 and 88 one US size); "women" takes the women's profile, a
    word that is neither is unused, and nothing else of the product moves."""
    plain = _owned("9069946345", None)
    assert plain["held"][0]["code"] == "size_unmapped" and plain["product"]["sizes"]["profile"] == "womens_pants"
    men = _owned("9069946345", {"gender": "men"})
    assert men["status"] == "ready" and men["product"]["sizes"]["profile"] == "mens_bottoms"
    assert [(v["ko"], v["us"]) for v in men["product"]["sizes"]["values"]] == [
        ("76", "W30"), ("79", "W31"), ("82", "W32"), ("85", "W33"), ("88", "W34"), ("92", "W36")]
    assert {"code": "sizes_by_owner", "detail": "gender men"} in men["notes"]
    assert men["product"]["attributes"] == plain["product"]["attributes"]           # the sizes only
    assert men["product"]["variants"] == plain["product"]["variants"]
    women = _owned("9069946345", {"gender": "women"})
    assert women["product"]["sizes"]["profile"] == "womens_pants" and women["held"]   # still two sizes on one
    odd = _owned("9069946345", {"gender": "unisex"})
    assert {"code": "sizes_by_owner_unused", "detail": "gender unisex: men or women"} in odd["notes"]
    # a category without a men's profile (windbreakers): unused, the women's profile kept
    wind = _owned("11814351207", {"gender": "men", "read_as": {"2": "S(90)", "3": "M(95)", "4": "L(100)"}})
    assert wind["product"]["sizes"]["profile"] == "womens_tops"
    assert {"code": "sizes_by_owner_unused", "detail": "gender men: the category has no men's size profile"} \
        in wind["notes"]


def test_the_owners_size_yields_the_title_guard():
    """12994831966's title ends "핑크, 110" and its 모델명 "... 95": title_size leaves it unread (held). The owner's
    size 110 is the one sold: 사이즈 110 and 색상 핑크 facts, XXL (US 18); a size beside a size option is unused."""
    assert _owned("12994831966", None)["held"][0]["code"] == "size_unmapped"
    p = _owned("12994831966", {"size": "110"})
    assert p["status"] == "ready" and p["product"]["sizes"]["fact"] == {"label_ko": "사이즈", "ko": "110",
                                                                       "us": "XXL (US 18)"}
    assert {"label_ko": "색상", "value_ko": "핑크"} in p["product"]["facts"]
    other = _owned("12994831966", {"size": "105"})     # not the title's size: the size fact alone, no colour taken
    assert other["product"]["sizes"]["fact"]["ko"] == "105" and not any(
        f["label_ko"] == "색상" for f in other["product"]["facts"])
    sized = _owned("11814351207", {"size": "2"})
    assert {"code": "sizes_by_owner_unused", "detail": "size 2: the product has a size option, a size fact or "
            "several variants"} in sized["notes"] and sized["held"]


def test_the_owners_read_as_keeps_the_value_ordered():
    """WAAC 11814351207 sells 2 / 3 / 4, read by no rule: the owner's S(90) / M(95) / L(100) size them, the variants
    keep 2 / 3 / 4 (the value ordered on Naver, sizeKo); Nike 13660201494's title S read as XS (US 0-2), its fact S."""
    p = _owned("11814351207", {"read_as": {"2": "S(90)", "3": "M(95)", "4": "L(100)", "9": "XL"}})
    assert p["status"] == "ready"
    assert [(v["ko"], v["us"], v["read_as"]) for v in p["product"]["sizes"]["values"]] == [
        ("2", "S (US 4-6)", "S(90)"), ("3", "M (US 8-10)", "M(95)"), ("4", "L (US 12-14)", "L(100)")]
    assert [v["options_ko"] for v in p["product"]["variants"]] == [["2"], ["3"], ["4"]]
    assert not any("naver_options_ko" in v for v in p["product"]["variants"])
    assert p["product"]["options"] == [{"name_ko": "사이즈", "values_ko": ["2", "3", "4"]}]
    assert {"code": "sizes_by_owner_unused", "detail": "read_as 9: not a size value of the product"} in p["notes"]
    nike = _owned("13660201494", {"size": "S", "read_as": {"S": "XS"}})
    assert nike["status"] == "ready" and nike["product"]["sizes"]["fact"] == {
        "label_ko": "사이즈", "ko": "S", "us": "XS (US 0-2)", "read_as": "XS"}
    assert {"code": "sizes_by_owner", "detail": "size S; read_as S = XS"} in nike["notes"]
    alone = _owned("13660201494", {"size": "S"})       # the letter as written: the profile's S
    assert alone["product"]["sizes"]["fact"]["us"] == "S (US 4-6)"


def test_the_owners_same_as_accepts_one_collision():
    """아크나인 7496732129: the winter type's bare S..XL and the 간절기 type's S(25~26인치)..XXL(33~34인치) land on
    one US size each (held). The owner's option A: the bare letters are the inch letters' sizes, merged into them,
    each variant keeping its own Naver value; the variants and their count unchanged."""
    plain = _owned("7496732129", None)
    assert plain["held"][0]["detail"].startswith("two Korean sizes on one US size")
    same = {"S": "S(25~26인치)", "M": "M(27~28인치)", "L": "L(29~30인치)", "XL": "XL(31~32인치)"}
    p = _owned("7496732129", {"same_as": same})
    assert p["status"] == "ready" and p["product"]["sizes"]["merged"] == same
    assert p["product"]["options"][2]["values_ko"] == ["S(25~26인치)", "M(27~28인치)", "L(29~30인치)", "XL(31~32인치)",
                                                       "XXL(33~34인치)"]
    assert len(p["product"]["variants"]) == len(plain["product"]["variants"])
    winter = [v for v in p["product"]["variants"] if v["options_ko"][0].startswith("A타입")]
    assert winter and all(v["naver_options_ko"][2] in same and same[v["naver_options_ko"][2]] == v["options_ko"][2]
                          for v in winter)
    assert all("naver_options_ko" not in v for v in p["product"]["variants"] if v not in winter)
    half = _owned("7496732129", {"same_as": {"S": "S(25~26인치)"}})      # one pair only: the others still collide
    assert half["held"][0]["code"] == "size_unmapped"
    odd = _owned("7496732129", {"same_as": {"S": "XS"}})
    assert {"code": "sizes_by_owner_unused", "detail": "same_as S: XS (not two size values of the product)"} \
        in odd["notes"]


def test_a_pointer_with_a_closing_period_states_nothing():
    # 2026-11-27: Bridgestone stand bag 11962029819, 제조자(사) "상세 이미지 참조." became the vendor
    assert transform._pointer("상세 이미지 참조.") and transform._pointer("상세페이지 참조") and transform._pointer("크기 항목 참조.")
    assert not transform._pointer("브리지스톤.") and not transform._pointer("상세정보 참조, 중국")


# ---- the stand-bag 100 review (2026-11-27, 50002791) -------------------------------------------------------------

def _stand_bag(name, values, title="경량 스탠드백 캐디백", rows=None):
    """12945108653's line as a stand bag (50002791) with one option `name` of `values`, its 성별 / extra rows."""
    def change(line):
        line["specs"]["category"] = {"id": "50002791", "name": "캐디백", "path": [], "path_ids": []}
        line["details"]["name"] = title
        line["specs"]["specs"] = [r for r in line["specs"]["specs"] if r["label"] != "모델명"] + (rows or [])
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": name, "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": f"v{k}", "name": v, "options": [v], "extra_price": 0}
                                                for k, v in enumerate(values)]
        line["details"].pop("option_groups", None)
        line["details"].pop("variants", None)
    return prep("12945108653", change)


def test_stand_bag_expiration_date_row_hidden():         # 13720072989: 유효일자 "2999.12.31." was "Expiration Date"
    p = _stand_bag("색상", ["블랙", "화이트"], rows=[{"label": "유효일자", "value": "2999.12.31."}])
    assert "유효일자" in transform.HIDDEN_ROWS
    assert not any(r["label_ko"] in ("유효일자", "제조일자") for r in p["product"]["specs"])


def test_stand_bag_letter_markers_stripped():             # 12276073493: "A:그레이", "B:레드"
    p = _stand_bag("옵션", ["A:그레이", "B:레드"])
    assert p["product"]["options"] == [{"name_ko": "옵션", "values_ko": ["그레이", "레드"]}]
    assert transform._unnumbered(["A) 그레이", "B) 레드"]) == ["그레이", "레드"]
    assert transform._unnumbered(["A:그레이", "레드"]) is None          # only when every value has one
    assert transform._unnumbered(["S", "M"]) is None
    assert transform._unnumbered(["S:90", "M:95", "L:100"]) is None     # sizes, not markers: they do not run A, B ...
    assert transform._unnumbered(["B) 레드", "A) 그레이", "C) 블랙"]) == ["레드", "그레이", "블랙"]


def test_stand_bag_product_noun_axis_is_a_placeholder():  # 13822857342: "캐디백" over colours, "Golf Bag: Black"
    p = _stand_bag("캐디백", ["블랙", "화이트", "실버", "오렌지"])
    assert {"code": "option_name_placeholder", "detail": "캐디백"} in p["notes"]
    def full_set(line):                                   # a full set's 캐디백 axis is the set's bag: named so
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": "캐디백", "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": f"v{k}", "options": [v], "extra_price": 0}
                                                for k, v in enumerate(["블랙", "화이트"])]
    assert "option_name_placeholder" not in {n["code"] for n in prep("12945108653", full_set)["notes"]}


def test_stand_bag_item_numbers_out_of_the_values():      # 13454840028: "Navy/싱글 「3295」", name 「상품 번호」
    p = _stand_bag("칼라/스트랩 「상품 번호」", ["Navy/싱글 「3295」", "Navy/더블 「32912」", "Black/싱글 「3292」"])
    assert p["product"]["options"] == [{"name_ko": "칼라/스트랩", "values_ko": ["Navy/싱글", "Navy/더블", "Black/싱글"]}]
    assert p["product"]["variants"][0]["source_id"] == 'observed:["Navy/싱글 「3295」"]'     # the SKU keeps the raw
    p = _stand_bag("색상(상품번호)", ["네이비 (3295)", "블랙 (3296)"])
    assert p["product"]["options"][0]["values_ko"] == ["네이비", "블랙"]
    p = _stand_bag("색상", ["네이비 (3295)", "블랙 (3296)"])            # no 상품 번호 in the name: kept
    assert p["product"]["options"][0]["values_ko"] == ["네이비 (3295)", "블랙 (3296)"]


def test_stand_bag_colour_codes_only_held():              # 6035160323: 컬러 01 .. 06, a blind choice
    p = _stand_bag("컬러", ["01", "02", "03"])
    assert p["status"] == "held" and {"code": "option_values_unnamed", "detail": "컬러: 01, 02, 03"} in p["held"]
    assert "option_values_unnamed" not in {h["code"] for h in _stand_bag("컬러", ["블랙 01", "화이트 02"])["held"]}


def test_stand_bag_unisex_title_over_a_one_gender_row():  # 10714810361 "남성 여성", 10936503751 "남여공용", row 여성용
    for title in ("PGM 14구 경량 스탠드백 남성 여성", "레노마골프 경량 스탠드 골프백 남여공용"):
        p = _stand_bag("색상", ["블랙", "네이비"], title=title, rows=[{"label": "성별", "value": "여성용"}])
        gender = p["product"]["attributes"]["gender"]
        assert gender["value"] == "unisex" and gender["evidence"][2]["source"] == "rule"
        assert {"label_ko": "성별", "value_ko": "남녀공용"} in p["product"]["specs"]
    p = _stand_bag("색상", ["블랙", "네이비"], title="경량 스탠드백 여성", rows=[{"label": "성별", "value": "여성용"}])
    assert p["product"]["attributes"]["gender"]["value"] == "womens"
    assert {"label_ko": "성별", "value_ko": "여성용"} in p["product"]["specs"]


# ---- Golf Travel Covers' option values (50002793, the pilot of 30's review, 2026-11-28) --------------------------

def _travel_cover(name, values, title="골프 여행용 항공커버"):
    """12945108653's line as a travel cover (50002793) with one option `name` of `values`."""
    def change(line):
        line["specs"]["category"] = {"id": "50002793", "name": "골프백커버", "path": [], "path_ids": []}
        line["details"]["name"] = title
        line["specs"]["specs"] = [r for r in line["specs"]["specs"] if r["label"] != "모델명"]
        line["specs"]["options"]["option_groups"] = [{"id": "1", "name": name, "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": f"v{k}", "name": v, "options": [v], "extra_price": 0}
                                                for k, v in enumerate(values)]
        line["details"].pop("option_groups", None)
        line["details"].pop("variants", None)
    return prep("12945108653", change)


def test_travel_cover_value_wrapped_in_brackets():        # Callaway 7868705192: "(블랙)" went out as "(Black)"
    p = _travel_cover("색상", ["(블랙)"], title="캘러웨이/트래블 항공커버")
    assert p["product"]["facts"] == [{"label_ko": "색상", "value_ko": "블랙"}]
    p = _travel_cover("색상", ["(블랙)", "(네이비)"])
    assert p["product"]["options"] == [{"name_ko": "색상", "values_ko": ["블랙", "네이비"]}]
    assert p["product"]["variants"][0]["source_id"] == 'observed:["(블랙)"]'           # the SKU keeps the raw
    assert transform._unwrapped("블랙(무광)") == "블랙(무광)"                       # a bracket inside: kept
    assert transform._unwrapped_all(["(블랙)", "블랙"]) is None                      # two values would be one


def test_travel_cover_doubled_bracket_after_a_shared_tag():   # VOLVIK 10655682668: "(ALL))아이언맨" -> ")Iron Man"
    assert transform._unnumbered(["(ALL))아이언맨", "(ALL)캡틴아메리카"]) == ["아이언맨", "캡틴아메리카"]
    p = _travel_cover("항공커버", ["(ALL))아이언맨", "(ALL)캡틴아메리카"],
                      title="볼빅 VOLVIK 캡틴 아메리카 마블 아이언맨 여행 항공커버")
    assert p["product"]["options"] == [{"name_ko": "항공커버", "values_ko": ["아이언맨", "캡틴아메리카"]}]
    assert "title_names_one_variant" not in {n["code"] for n in p["notes"]}     # the title names both designs


def test_travel_cover_brand_and_name_out_of_colour_values():  # Glen 9440018039 / 9440018045: "Men's: Glen Travel ..."
    title = "글렌 Glen 골프 여행용 항공커버 초경량 항공가방 트래블커버"
    values = ["글렌 항공커버 블랙", "글렌 항공커버 그린", "글렌 항공커버 그레이"]
    for name in ("글렌 남성용", "글렌 항공커버 블랙"):
        p = _travel_cover(name, values, title=title)
        assert p["product"]["options"] == [{"name_ko": "컬러", "values_ko": ["블랙", "그린", "그레이"]}]
        assert p["product"]["variants"][0]["source_id"] == 'observed:["글렌 항공커버 블랙"]'
    p = _travel_cover("색상", values, title=title)                                # a colour name stays
    assert p["product"]["options"][0]["name_ko"] == "색상"
    assert transform._without_shared_head(values, "골프 여행용 항공커버") is None    # 글렌 not in the title
    assert transform._without_shared_head(["카르쉐 치퍼 골드 35도", "카르쉐 치퍼 블랙 35도"], "카르쉐 치퍼") is None
    assert transform._without_shared_head(["사계절 남성 그레이 2XL", "사계절 남성 네이비 2XL"], "사계절 남성") is None


@pytest.mark.parametrize("values, title, category_id", [
    (["M 블랙", "M 화이트"], "M 골프 항공커버", "50002793"),                    # a size every value shares
    (["XL 블랙", "XL 화이트"], "골프 항공커버 XL", "50002793"),
    (["21102 백세트 그린", "21102 백세트 브라운"],                                  # 13022246464: a code, the bag set
     "엠유스포츠 디바X 여성 풀세트 골프클럽 힐크릭 21102 백세트 포함", "50002793"),
    (["스탠드백 바퀴형 블랙", "스탠드백 바퀴형 네이비", "스탠드백 바퀴형 그레이"],         # 13527955870: the set's bag
     "마루망 2W 풀세트 여성 10개세트 마제스티코리아 바퀴형스탠드백포함", "50002793"),
    (["글렌 항공커버 블랙", "글렌 항공커버 그린"], "글렌 Glen 골프 여행용 항공커버", "50002788"),   # never in full sets
])
def test_shared_head_only_brand_and_product_words(values, title, category_id):
    # the review of the first fix (2026-11-28): the head went on sizes, codes and the full sets' bag choice too
    # ("골프백선택: 스탠드백 바퀴형 블랙" -> "컬러: 블랙", 13527955870; "옵션: 21102 백세트 그린", 13022246464)
    assert transform._without_shared_head(values, title, category_id) is None


def test_shared_head_kept_on_a_bag_choice():            # 13527955870's values: the bag's choice, as sold
    p = _travel_cover("골프백선택", ["스탠드백 바퀴형 블랙", "스탠드백 바퀴형 네이비", "스탠드백 바퀴형 그레이"],
                      title="마루망 2W 풀세트 여성 10개세트 마제스티코리아 바퀴형스탠드백포함")
    assert p["product"]["options"][0]["values_ko"] == ["스탠드백 바퀴형 블랙", "스탠드백 바퀴형 네이비",
                                                       "스탠드백 바퀴형 그레이"]
    assert transform._without_shared_head(["글렌 항공커버 블랙", "글렌 항공커버 그린"],
                                          "글렌 Glen 골프 여행용 항공커버", "50002793") == ["블랙", "그린"]


def test_travel_cover_refurbished_variants_left_out_by_the_shop_rules():   # MacKulty 13156779017, 2026-11-28
    assert "refurbished" in RULES_ON.category("50002793").variant_drop
    p = _travel_cover("색상", ["퍼시픽 블루", "썬셋 오렌지 (리퍼브제품)", "하이랜드 그린", "모로코 핑크 (리퍼브제품)"],
                      title="맥컬티 골프백 항공커버")
    assert p["product"]["options"] == [{"name_ko": "색상", "values_ko": ["퍼시픽 블루", "하이랜드 그린"]}]
    assert {"code": "off_section_variants_left_out",
            "detail": "2 variants: 썬셋 오렌지 (리퍼브제품), 모로코 핑크 (리퍼브제품)"} in p["notes"]


def test_travel_cover_refurbished_variants_left_out():    # MacKulty 13156779017: "썬셋 오렌지 (리퍼브제품)" at $249
    names = ["색상"]
    rows = [{"options": [v]} for v in ("퍼시픽 블루", "썬셋 오렌지 (리퍼브제품)", "하이랜드 그린", "모로코 핑크 (리퍼브제품)")]
    kept, left_out, mixed = transform._drop_off_section(names, rows, ("refurbished",), "50002793")
    assert [r["options"] for r in kept] == [["퍼시픽 블루"], ["하이랜드 그린"]]
    assert left_out == "2 variants: 썬셋 오렌지 (리퍼브제품), 모로코 핑크 (리퍼브제품)" and mixed is None


# ---- stated weights bound to the variants (2026-11-27, description_measures.bind_weights) ------------------------

def _bound_bag(groups, picks, images, typed=None, title="경량 스탠드백 캐디백", cat=("50002791", "캐디백")):
    """12945108653's line as a stand bag (50002791; or the Naver category `cat`) with option `groups` and the variants'
    `picks`, its description's images read as `images` (a current sidecar) and its typed text `typed`, prepared with
    the images on."""
    line = copy.deepcopy(lines()["12945108653"])
    line["specs"]["category"] = {"id": cat[0], "name": cat[1], "path": [], "path_ids": []}
    line["details"]["name"] = title
    line["specs"]["specs"] = [r for r in line["specs"]["specs"] if r["label"] != "모델명"]
    line["specs"]["options"]["option_groups"] = [{"id": str(k), "name": g, "type": "COMBINATION"}
                                                 for k, g in enumerate(groups)]
    base = line["specs"]["options"]["variants"][0]
    line["specs"]["options"]["variants"] = [{**base, "id": f"v{k}", "name": " / ".join(p), "options": list(p),
                                             "extra_price": 0} for k, p in enumerate(picks)]
    line["details"].pop("option_groups", None)
    line["details"].pop("variants", None)
    line["package"] = package_measures.variant_measures(      # the server path's fields: the 50002791 defaults
        {"category": line["specs"]["category"], "measures": {}, "name": title,
         "options": {"variants": [{"id": v["id"], "name": v["name"]} for v in line["specs"]["options"]["variants"]]}},
        package_measures.load_table())
    line["details"]["description"] = {**(line["details"].get("description") or {}), "text": "\n".join(typed or [])}
    links, _ = description_images.pick_links(line["details"]["description"])
    side = {"format": "description_images/1", "links_sha256": description_images.links_sha(links), "images": [
        {"link": f"https://shop-phinf.pstatic.net/{n}.jpg", "status": "read",
         "slices": [{"y0": 0, "y1": 100, "rows": [{"text": t, "conf": 0.99, "y": 0} for t in r]}]}
        for n, r in enumerate(images)]}
    return prepare(line, RULES_ON, "r", 1, side)


@pytest.mark.parametrize("case, groups, picks, images, typed, want, note", [
    ("10647003177", ["색상"], [["블랙 그레이"], ["블랙 레드"]],
     [[">> / PGM충격 방지방수골프백(블랙그레이)", "컬러:블랙그레이", "재질:폴리에스테르PU", "중량:3.12kg"],
      [">> / PGM충격방지방수 / 골프백(블랙레드)", "컬러:블랙레드", "재질:폴리에스테르 PU", "내부재질:PE", "중량:3.94kg"]], None,
     [(3120, 4), (3940, 4)], "2/2 variants: 3120 x1 label_above, 3940 x1 label_above"),
    ("13454840028", ["칼라/스트랩"], [["Navy/싱글"], ["Black/더블"], ["DXR_Black/싱글"], ["DXR_Black/더블"]],
     [["무게 / 약 3.8kg (DXR Black 약 3.4kg)"]], None,
     [(3800, 4), (3800, 4), (3400, 4), (3400, 4)], "4/4 variants: 3800 x2 row_default, 3400 x2 same_row"),
    ("7115158598", ["모델", "색상"], [["플레이어스5 스탠드백", "블랙/레드"], ["플레이어스5 스탠드백", "샌드"],
                                    ["스포츠 스탠드백", "화이트/라임"]],
     [["Top Cuff / 5 / Pockets / 7", "Weight (kg) / 1.95kg / Strap / Premium Double"], ["Top Cuff / 5", "Weight (kg) / 2.6kg"]],
     ["플레이어스5 스탠드백", "[색상]", "블랙/레드", "샌드", "무게 - 1.95KG"],
     [(1950, 4), (1950, 4), (2600, 3)], "3/3 variants: 1950 x2 typed_label, 2600 x1 two_models"),
])
def test_image_measures_bind_weights_per_variant(case, groups, picks, images, typed, want, note):
    """Each variant's own stated weight (description_measures.bind_weights); the package is it + the 1 kg carton, the
    default it replaced travels as `compared`, and no product weight stands above its package."""
    p = _bound_bag(groups, picks, images, typed)
    got = [v["package"] for v in p["product"]["variants"]]
    assert [(pk["product_weight_g"]["value"]["max"], pk["product_weight_g"]["confidence"]) for pk in got] == want
    for pk in got:
        product, package = pk["product_weight_g"], pk["package_weight_g"]
        assert product["how"] == "stated weight, bound to the variant" and product["bound"]["weights"]
        assert package["value"]["max"] == product["value"]["max"] + 1000 and package["source"] == "composed"
        assert product["compared"] == {"value": 2300, "source": "category_default", "confidence": 1}
    assert {"code": "weights_bound", "detail": note} in p["notes"]


def test_travel_cover_own_weight_in_grams():
    """A travel cover's own weight in grams (description_measures.OWN_ITEM, the pilot of 30's review, 2026-11-28):
    "항공커버 중량" over "910g (±0.3g)" (10613233219) is read in 50002793 and nowhere else. 910 g is above the row's
    default package (850 g): product_over_package refuses it (`rejected: above_package`) and the default 550 g
    stays; a weight under the package ("무게:약624g", 8311105370) is the product weight."""
    cover = ("50002793", "골프백커버")
    p = _bound_bag(["색상"], [["블랙"], ["네이비"]], [["항공커버 중량", "910g (±0.3g)"]], title="골프 여행용 항공커버",
                   cat=cover)
    for v in p["product"]["variants"]:
        product = v["package"]["product_weight_g"]
        assert (product["source"], product["central"]) == ("category_default", 550)
        assert product["compared"] == {"value": 910, "source": "description_image", "confidence": 4,
                                       "how": "stated weight", "rejected": "above_package"}
        assert v["package"]["package_weight_g"]["central"] == 850
    p = _bound_bag(["색상"], [["블랙"], ["네이비"]], [["무게:약624g"]], title="골프 여행용 항공커버", cat=cover)
    product = p["product"]["variants"][0]["package"]["product_weight_g"]
    assert (product["source"], product["value"], product["quote"]) == ("description_image", {"min": 624, "max": 624},
                                                                      "무게:약624g")
    p = _bound_bag(["색상"], [["블랙"], ["네이비"]], [["항공커버 중량", "910g (±0.3g)"]])     # a stand bag: not read
    product = p["product"]["variants"][0]["package"]["product_weight_g"]
    assert product["source"] == "category_default" and "compared" not in product


def test_image_measures_weights_unbound_keep_the_heaviest():
    """Two stated weights that name no variant (WinWin 5941086854's model headings under its bags' specs): every
    variant keeps the heaviest, as before, and the note says so."""
    p = _bound_bag(["색상"], [["CB-103 ROSE"], ["CB-947 BL"]],
                   [["WINWIN LUCKY BUG", "크기9인치", "무게2.4Kg"], ["for fashionable golfers.", "WINWIN FLOWER", "무게 / 2.5Kg"]])
    assert [v["package"]["product_weight_g"]["value"]["max"] for v in p["product"]["variants"]] == [2500, 2500]
    assert "bound" not in p["product"]["variants"][0]["package"]["product_weight_g"]
    assert {"code": "weights_unbound", "detail": "stated 2400, 2500 g: none bound to a variant"} in p["notes"]


def test_bound_weights_only_without_a_profile():
    """A set's weight is composed from its parts (a profile): nothing is bound, whatever the rows say."""
    import description_measures as D
    facts = D.read_rows([["블랙", "무게 / 2.3kg"], ["화이트", "무게 / 2.6kg"]])
    ov = {"variants": [{"options_ko": ["블랙"]}, {"options_ko": ["화이트"]}]}
    row = transform._measures_row("50002791")
    assert transform._bound_weights(ov, facts, None, row, "경량 스탠드백")[0] is not None
    assert transform._bound_weights(ov, facts, D.GOLF_SET, row, "경량 스탠드백") == (None, [])
    assert transform._bound_weights({"variants": ov["variants"][:1]}, facts, None, row, "경량 스탠드백") == (None, [])


def test_bound_weights_only_with_the_categorys_own_band():
    """A category row without a `plausible` block (apparel 50000836) binds nothing: the core band let a model's
    "Weight : 52kg" (13756252058) open the binding (2026-11-27, the review of the binding)."""
    import description_measures as D
    facts = D.read_rows([["블랙", "무게 / 47kg"], ["화이트", "무게 / 52kg"]])
    ov = {"variants": [{"options_ko": ["블랙"]}, {"options_ko": ["화이트"]}]}
    row = transform._measures_row("50000836")
    assert not (row.get("plausible") or {}).get("product_weight_g")
    assert transform._bound_weights(ov, facts, None, row, "남성 티셔츠") == (None, [])


# ---- a pair of shoes (2026-11-27, golf shoes 50001740: the row's `pair_of`) ---------------------------------------
SHOES = {"id": "50001740", "name": "골프화"}


def _shoe(sizes, weights, images=(), typed=(), sidecar=True):
    """A golf shoe's variants (one per size) with the server path's fields (`weights`: specs.measures weights, as
    variant_measures binds them), then the transform's hook over its description -> (each variant's package, notes)."""
    variants = [{"id": f"v{k}", "name": s} for k, s in enumerate(sizes)]
    specs = {"category": SHOES, "measures": {"weights": weights}, "name": "골프화", "options": {"variants": variants}}
    package = {p["variant_id"]: package_measures.on_scale(p["fields"])
               for p in package_measures.variant_measures(specs, package_measures.load_table())}
    ov = {"facts": [], "held": [], "weight_rows": [w["quote"] for w in weights],     # as prepare sets them
          "variants": [{"options_ko": [s], "package": package[f"v{k}"]} for k, s in enumerate(sizes)]}
    side = {"images": [{"status": "read", "slices": [{"rows": [{"text": t, "conf": 0.99} for t in rows]}]}
                       for rows in images]} if sidecar else None
    notes = transform._image_measures(ov, side, "골프화", "", None, [], "50001740", "\n".join(typed), [])
    return [v["package"] for v in ov["variants"]], notes


def test_a_pair_of_block_is_checked_when_the_table_loads(monkeypatch):
    """A broken `pair_of` block, or one beside `own_box` / `baselines`, is refused on load, not mid-prepare."""
    row = next(r for r in package_measures.load_table()["rows"] if r["category_id"] == "50001740")
    transform.check_pair_row(row)
    for bad in ({**row, "pair_of": {**row["pair_of"], "carton_g": 0}},
                {**row, "own_box": {"carton_g": 500}}, {**row, "baselines": {"carton_g": 500}}):
        with pytest.raises(package_measures.CategoryDefaultsInvalid, match="pair_of"):
            transform.check_pair_row(bad)
    table = package_measures.load_table()
    table["rows"] = [{**r, "pair_of": {**r["pair_of"], "pair_g": [1100, 600]}} if r["category_id"] == "50001740"
                     else r for r in table["rows"]]
    monkeypatch.setattr(transform, "load_table", lambda: table)
    transform._measures_table.cache_clear()
    try:
        with pytest.raises(package_measures.CategoryDefaultsInvalid, match="50001740"):
            transform._measures_table()
    finally:
        transform._measures_table.cache_clear()


def _server_weight(g, quote, variant_ids, scope="variants"):
    return {"value": {"min": g, "max": g}, "unit": "g", "kind": "unknown", "scope": "unknown", "approximate": False,
            "flags": [], "quote": quote, "source": "description", "locator": {}, "origin": "source_stated",
            "binding": {"scope": scope, "variant_ids": variant_ids}}


def test_a_shoes_one_shoe_weight_is_the_pair_for_every_size():
    """New Balance 13651508341: the server bound "● 무게 : 470g (27.5cm 외발)" (one shoe) to its 275 variant as the
    pair's, the other sizes kept 800 g; now every size has the pair, 940 g, the package 1440 g, the server's 470 g
    under `compared` (one_shoe_on_a_size)."""
    quote = "● 무게 : 470g (27.5cm 외발)"
    got, notes = _shoe(["26.5cm", "27.0cm", "27.5cm"], [_server_weight(470, quote, ["v2"])], typed=[quote])
    assert [(p["product_weight_g"]["value"]["max"], p["product_weight_g"]["confidence"],
             p["package_weight_g"]["value"]["max"]) for p in got] == [(940, 5, 1440)] * 3
    assert got[2]["product_weight_g"]["compared"] == {"value": 800, "source": "category_default", "confidence": 1}
    assert {"code": "measures_from_images", "detail": "package_weight_g 3/3, product_weight_g 3/3"} in notes


def test_a_shoes_server_weight_on_a_size_goes_back_when_nothing_reads_a_pair():
    """Mizuno 13765972613's "한쪽 기준 약 325g" bound to its 250 variant: with no pair read (here: the quote's value
    out of the one-shoe band) the variant goes back to the category default, as its other sizes."""
    quote = "※ 중량은 25.0cm 한쪽 기준 약 125g"
    got, _ = _shoe(["245", "250"], [_server_weight(125, quote, ["v1"])])
    assert [(p["product_weight_g"]["source"], p["product_weight_g"]["central"]) for p in got] == \
        [("category_default", 800)] * 2
    assert got[1]["product_weight_g"]["compared"]["rejected"] == "one_shoe_on_a_size"
    assert all(p["package_weight_g"]["source"] == "category_default" for p in got)


def test_a_shoes_pair_from_the_notice_and_without_the_images():
    """adidas 10650252456's notice "중량: 255mm / 약425g (1pcs)" (the server's, bound to nothing): 850 g on every
    variant, also with no description images read (no sidecar)."""
    weights = [_server_weight(425, "중량: 255mm / 약425g (1pcs)", [], "context")]
    for sidecar in (True, False):
        got, notes = _shoe(["250", "255"], weights, sidecar=sidecar)
        assert [(p["product_weight_g"]["value"]["max"], p["package_weight_g"]["value"]["max"]) for p in got] == \
            [(850, 1350)] * 2
    assert {"code": "description_images_missing", "detail": "no sidecar: run description_images.py"} in notes


@pytest.mark.parametrize("images, typed, pair", [
    ([["소재 / 제품무게(260기준) / 제조사 / 제조국", "폴리에스터/합성가죽 / 738 g / FOURSENSE / CHINA"]], [], 738),  # 4873054855
    ([["치수 / 220~250mm/중량약220g"]], [], 440),                                           # FootJoy 2533527296
    ([], ["(일반 깔창 약 21g / 라텍스 깔창 약 58g)"], None),                                     # 8752851422: insoles
    ([["125g 초미니사이즈,포켓 속나만의캐디"]], [], None),                                       # 6520680652: a rangefinder
])
def test_a_shoes_pair_or_the_default(images, typed, pair):
    got, _ = _shoe(["240", "250"], [], images, typed)
    if pair is None:
        assert all(p["product_weight_g"]["source"] == "category_default" and
                   p["package_weight_g"]["central"] == 1300 for p in got)
    else:
        assert [(p["product_weight_g"]["value"]["max"], p["package_weight_g"]["value"]["max"]) for p in got] == \
            [(pair, pair + 500)] * 2


# ---- shared title and variant rules, every category (the owner 2026-11-28) ---------------------------------------

def _value(index, value):
    """The fixture's first variant row's value of axis `index` replaced (8514409092: 3 axes, 69 rows)."""
    def change(line):
        rows = line["specs"]["options"]["variants"]
        old = rows[0]["options"][index]
        for r in rows:
            if r["options"][index] == old:
                r["options"] = [*r["options"][:index], value, *r["options"][index + 1:]]
    return change


def _named(line, title):
    line["details"]["name"] = title


@pytest.mark.parametrize("change, code", [
    (lambda l: _named(l, l["details"]["name"] + " 색상랜덤"), "random_design"),
    (lambda l: l["specs"]["options"]["option_groups"][2].update(name="골프백(랜덤발송)"), "random_design"),
    (lambda l: _named(l, "말본 레플리카 골프모자"), "knock_off"),
    (lambda l: _named(l, "미러급 이미테이션 드라이버"), "knock_off"),
    (lambda l: _named(l, "이니셜 각인 볼마커 골프공 세트"), "made_to_order"),
    (lambda l: _named(l, "골프공 사진인쇄 주문"), "made_to_order"),
])
def test_shared_rules_hold(change, code):
    p = prep("8514409092", change)
    assert p["status"] == "held" and code in [h["code"] for h in p["held"]]


def test_a_random_or_engraved_variant_is_left_out():
    """Honma D1 5543663553 "캐디백 색상 랜덤" beside four named colours: the random one left out, the product kept;
    "각인 추가" beside "각인 안함" the same; a gift's random colour stays."""
    base = prep("8514409092")
    old = base["product"]["options"][2]["values_ko"][0]
    gone = sum(v["options_ko"][2] == old for v in base["product"]["variants"])
    p = prep("8514409092", _value(2, "캐디백 색상 랜덤"))
    assert p["status"] == "ready"
    assert [n["detail"] for n in p["notes"] if n["code"] == "random_variants_left_out"] == [
        f"{gone} variants: 캐디백 색상 랜덤"]
    assert len(p["product"]["variants"]) == len(base["product"]["variants"]) - gone
    assert "캐디백 색상 랜덤" not in p["product"]["options"][2]["values_ko"]
    p = prep("8514409092", _value(2, "각인 추가"))
    assert p["status"] == "ready" and "made_to_order_left_out" in [n["code"] for n in p["notes"]]
    assert len(p["product"]["variants"]) == len(base["product"]["variants"]) - gone
    for kept in ("골프공 증정(색상랜덤)", "각인 안함", "SR-커스텀 오더", "b타입-자수 레터링(블랙)", "무각인"):
        p = prep("8514409092", _value(2, kept))
        assert p["status"] == "ready" and len(p["product"]["variants"]) == len(base["product"]["variants"]), kept
        assert not {"random_variants_left_out", "made_to_order_left_out"} & {n["code"] for n in p["notes"]}, kept


def test_every_variant_random_holds_the_product():
    def every(line):
        for r in line["specs"]["options"]["variants"]:
            r["options"] = [*r["options"][:2], r["options"][2] + "(색상랜덤)"]
    p = prep("8514409092", every)
    assert p["status"] == "held" and "random_design" in [h["code"] for h in p["held"]]


@pytest.mark.parametrize("title", [
    "삼양 핑 프로디 G 주니어 커스텀 드라이버 커스텀 주문제작",                                       # 11235349742
    "제스타임 라제스타임 웨지 공인 50/56도 세트 커스텀 주문제작 모듀스3 웨지 전용샤프트",              # 11325739744
    "일본 무각인 치퍼 MUC-01 아이언형 웨지 미드그립 로프트 어프로치 돌핀 DW-119",                    # 13736756215
    "STIX 골프 웨지 세트 – 3피스 블레이드 스타일 웨지(52 , 56 , 60 ) 밀드 페이스 스테인리스 스틸 샤프트",  # 13261490700
    "디트로이트 골프 프리미엄 단조 웨지 세트 - 52 56 60도 밀링 페이스 탁월한 느낌 정확성 일관성을 위해",  # 13605472374
    "구입시 클러치백 증정 (색상랜덤발송) 골프 풀세트",
])
def test_shared_rules_leave_real_titles_alone(title):
    p = prep("8514409092", lambda l: _named(l, title))
    assert not {"random_design", "knock_off", "made_to_order"} & {h["code"] for h in p["held"]}, title


def _values(index, new):
    """Axis `index`'s values renamed by `new` (old -> new) in every variant row (8514409092)."""
    def change(line):
        for r in line["specs"]["options"]["variants"]:
            if r["options"][index] in new:
                r["options"] = [*r["options"][:index], new[r["options"][index]], *r["options"][index + 1:]]
    return change


@pytest.mark.parametrize("plain", ["각인(없음)", "각인 선택 안함", "미각인", "각인 필요없음", "각인 X", "각인없이",
                                   "각인 안 함", "각인 : 없음", "각인 불필요"])
def test_a_no_engraving_value_is_sold_and_the_engraved_one_left_out(plain):
    """Review 2026-11-28 #8: the usual no-engraving values beside "각인 추가" are the plain variant, sold; only the
    engraved one is left out (before: the plain value also read as engraving, the whole product held)."""
    base = prep("8514409092")
    gone = sum(v["options_ko"][2] == "A 블랙백" for v in base["product"]["variants"])
    p = prep("8514409092", _values(2, {"0. 그레이트 블랙백": plain, "A 블랙백": "각인 추가"}))
    assert p["status"] == "ready", p["held"]
    assert [n["detail"] for n in p["notes"] if n["code"] == "made_to_order_left_out"] == [f"{gone} variants: 각인 추가"]
    assert plain in p["product"]["options"][2]["values_ko"]
    assert len(p["product"]["variants"]) == len(base["product"]["variants"]) - gone


@pytest.mark.parametrize("engraved", ["각인 추가", "각인 O", "각인 있음", "각인(+3000원)", "이니셜 각인", "이름 새김",
                                      "커스텀 각인", "각인 서비스"])
def test_an_engraving_variant_beside_none_is_left_out(engraved):
    ov = {"options": [{"name_ko": "각인", "values_ko": ["각인 선택 안함", engraved]}],
          "variants": [{"options_ko": ["각인 선택 안함"]}, {"options_ko": [engraved]}]}
    held, notes = transform.shared_title_rules(ov, "자석 볼마커")
    assert held == [] and notes == [{"code": "made_to_order_left_out", "detail": f"1 variants: {engraved}"}]
    assert ov["variants"] == [{"options_ko": ["각인 선택 안함"]}]


def test_an_engraving_option_reads_its_name_with_the_value():
    """An option named 각인 with the values 없음 / 추가: "추가" is the engraved one."""
    ov = {"options": [{"name_ko": "각인", "values_ko": ["없음", "추가"]}],
          "variants": [{"options_ko": ["없음"]}, {"options_ko": ["추가"]}]}
    held, notes = transform.shared_title_rules(ov, "자석 볼마커")
    assert held == [] and [n["code"] for n in notes] == ["made_to_order_left_out"]
    assert ov["variants"] == [{"options_ko": ["없음"]}]


@pytest.mark.parametrize("title", [
    "[사은품증정] 골프 장갑 색상랜덤", "(슈즈백증정) 골프화 색상랜덤 발송", "스타덤 골프 장갑 색상랜덤",
    "덤플링 웨지 색상랜덤", "프리덤 골프공 랜덤발송", "킹덤 볼마커 디자인 랜덤", "[사은품증정] 장갑 (색상랜덤)",
])
def test_a_gift_word_elsewhere_in_the_title_leaves_a_random_title_held(title):
    """Review 2026-11-28 #9: a gift word neutralises a random word only in the same bracket or the same separated
    clause (a bracket after the gift's words belongs to them), 덤 only as a word (not 스타덤 / 덤플링 / 프리덤 / 킹덤)."""
    p = prep("8514409092", lambda l: _named(l, title))
    assert "random_design" in [h["code"] for h in p["held"]], title


@pytest.mark.parametrize("text", ["골프공 증정(색상랜덤)", "구입시 클러치백 증정 (색상랜덤발송) 골프 풀세트",
                                  "볼마커 덤 증정 (색상랜덤)", "덤으로 골프공 (색상랜덤)", "골프공 3구 (덤) (색상랜덤)",
                                  "비거리아이언 사은품랜덤증정", "사은품 장갑 색상랜덤"])
def test_a_gifts_random_colour_is_not_read(text):
    assert transform._random_said(text) is None, text


@pytest.mark.parametrize("title", [
    "알파벳 이니셜 볼마커 A", "로고 각인 퍼터 커버",
    "투솜 여성골프니트 이니셜로고 라운드니트 남녀공용 커플",                                        # 7362267520
    "여성 이니셜 패턴 후드 풀집업 점퍼 바람막이 간절기자켓",                                        # 11748923863
])
def test_a_stock_initial_or_logo_is_not_engraving_to_order(title):
    """Review 2026-11-28 #10: bare 이니셜 / 각인 / 새김 is a stock letter or a factory logo; to order needs a word of
    personalisation (이름, 문구, 원하는, 커스텀 각인, 각인 서비스, 이니셜 각인, ...)."""
    p = prep("8514409092", lambda l: _named(l, title))
    assert "made_to_order" not in [h["code"] for h in p["held"]], title
    ov = {"options": [{"name_ko": "이니셜", "values_ko": ["A", "B", "C"]}],
          "variants": [{"options_ko": ["이니셜 A"]}, {"options_ko": ["이니셜 B"]}, {"options_ko": ["이니셜 C"]}]}
    assert transform.shared_title_rules(ov, "자석 볼마커") == ([], [])


@pytest.mark.parametrize("title", ["원하는 문구 각인 볼마커", "이름각인 퍼터커버", "각인서비스 가능 골프공",
                                   "개인 각인 볼마커", "이니셜 새김 가죽 볼마커", "주문 각인 네임택"])
def test_engraving_to_order_still_holds(title):
    p = prep("8514409092", lambda l: _named(l, title))
    assert "made_to_order" in [h["code"] for h in p["held"]], title


def test_a_titles_engraving_offered_as_a_variant_is_left_out():
    """The title says engraving can be had ("각인가능") and the option sells the plain one beside it: the engraved
    variant left out, the plain one sold (#8)."""
    ov = {"options": [{"name_ko": "각인", "values_ko": ["각인(없음)", "각인 추가"]}],
          "variants": [{"options_ko": ["각인(없음)"]}, {"options_ko": ["각인 추가"]}]}
    held, notes = transform.shared_title_rules(ov, "각인가능 자석 볼마커")
    assert held == [] and [n["code"] for n in notes] == ["made_to_order_left_out"]


def test_a_brand_style_word_is_a_knock_off_but_not_a_longer_brand():
    brands = ["말본", "타이틀리스트", "윈윈스타일", "윈윈", "미즈노", "캘러웨이", "핑", "Titleist", "STIX"]
    said = transform.knock_off_after_brand
    assert said("말본 스타일 골프모자", brands) == "말본 스타일"
    assert said("말본느낌 볼캡", brands) == "말본느낌"
    assert said("titleistst 볼캡", brands) == "titleistst"
    for title in ("윈윈스타일 NEW 캐디백 여성 남성 경량 골프 스탠드백 (7컬러)",                    # 4925277442
                  "캘러웨이/로그ST 맥스 FAST 아이언(여성/7i)",                                     # 6415415160
                  "[미즈노코리아] ST-MAX 230 드우유 남성 풀세트 [3PCS]",                           # 11528356176
                  "STIX 골프 웨지 세트 – 3피스 블레이드 스타일 웨지",                               # 13261490700
                  "말본 스타일리시 모자", "말본 스타일 No.3 모자", "핑크 스타일 장갑", "Titleist ST 230"):
        assert said(title, brands) is None, title


# ---- power: batteries, lasers, radio, mains (every category, the owner 2026-11-28; power.py) ----

def _spec(label, value):
    def change(line):
        line["specs"]["specs"] = list(line["specs"].get("specs") or []) + [{"label": label, "value": value}]
    return change


def test_a_built_in_battery_ships_in_the_device():
    # an accumulator ships inside the device (the owner 2026-11-28; ShopNShip: new devices with Li-ion go by FedEx)
    p = prep("12945108653", _spec("배터리", "내장 리튬이온 배터리 3.7V"))
    assert p["status"] == "ready" and p["product"]["power"]["batteries"] == "built_in"
    assert "batteries_removed" not in [n["code"] for n in p["notes"]]


def test_power_ok_lets_a_category_sell_lasers():
    rules = dataclasses.replace(RULES, categories={k: dataclasses.replace(v, power_ok=("laser_device",))
                                                   for k, v in RULES.categories.items()})
    laser = lambda l: _named(l, "레이저 골프 거리측정기 고급형")             # test_listing_filter.py's title
    assert "laser_device" in [h["code"] for h in prep("12945108653", laser)["held"]]
    p = prep("12945108653", laser, rules=rules)
    assert p["status"] == "ready" and p["product"]["power"]["laser"] is True


def test_removable_batteries_note_and_field():
    p = prep("12945108653", _spec("전원", "AAA 건전지 2개"))
    assert p["status"] == "ready"
    assert [n["detail"] for n in p["notes"] if n["code"] == "batteries_removed"] == ["removable (spec: 전원:AAA 건전지 2개)"]
    assert p["product"]["power"] == {"batteries": "removable", "evidence": [{"where": "spec", "text": "전원:AAA 건전지 2개"}]}


def test_a_rechargeable_product_ships_without_the_note():
    # an accumulator (the pump 1100152201:13548176584's rows): not held, no note, it ships in the device
    p = prep("12945108653", _spec("배터리 종류", "Lithium-ion"))
    assert p["status"] == "ready" and p["product"]["power"]["batteries"] == "rechargeable"
    assert "batteries_removed" not in [n["code"] for n in p["notes"]]


def test_no_power_field_without_evidence():
    p = prep("12945108653")                            # XXIO 13: nothing of power
    assert "power" not in p["product"]
    assert not {"laser_device", "radio_device", "mains_220v", "battery_only"} & \
        {h["code"] for h in p["held"]}


# ---- multi-packs (2026-11-28, the owner: sold as listed, never held) ----------------------------------------------

def _pack_ov(values: list[str]) -> dict:
    default = {n: {"low": 1, "central": 2, "high": 3, "source": "category_default", "confidence": 1}
               for n in package_measures.FIELDS}
    return {"variants": [{"options_ko": [v], "package": copy.deepcopy(default)} for v in values]}


def test_a_set_rows_one_plus_one_ships_two_boxes():
    """5684497984 "[클럽] 스크린 전용 1+1 ... 풀세트 12피스": two full sets, each its own box; the package one set's."""
    ov = _pack_ov(["드라이버SR/우드SR/유틸리티SR", "드라이버S/우드SR/유틸리티SR"])
    before = copy.deepcopy(ov["variants"][0]["package"])
    notes = transform._packs(ov, "[클럽] 스크린 전용 1+1 남성용 야마모토 쇼군 풀세트 12피스", "50002788")
    assert notes == [{"code": "multi_pack", "detail": "2 (title 1+1)"}]
    assert ov["variants"][0]["pack"] == {"count": 2, "from": "title 1+1", "boxes": 2}
    assert ov["variants"][0]["package"] == before
    assert transform.product_pack(ov["variants"]) == {"count": 2, "from": "title 1+1", "boxes": 2}


def test_a_pack_over_the_cap_is_a_note_and_counts_differ_per_variant():
    ov = _pack_ov(["블랙 2개", "블랙 1개", "화이트 12개"])
    notes = transform._packs(ov, "골프 이너웨어", "50002796")
    assert [n["code"] for n in notes] == ["multi_pack", "multi_pack_large"]
    assert ov["variants"][0]["package"]["product_weight_g"]["central"] == 4 and "pack" not in ov["variants"][1]
    assert ov["variants"][2]["package"]["product_weight_g"]["central"] == 2       # 12: not multiplied
    assert transform.product_pack(ov["variants"]) is None                        # the title states no count


def test_a_rangefinder_whose_battery_no_text_states_is_held():
    """50002814 (2026-11-29): every rangefinder runs on a battery; unstated, the warehouse cannot be told."""
    cat = RULES.categories["50002814"]
    assert cat.battery_required and set(cat.power_ok) == {"laser_device", "radio_device"}
    rules = dataclasses.replace(RULES, categories={k: dataclasses.replace(v, battery_required=True, power_ok=(
        "laser_device",)) for k, v in RULES.categories.items()})
    laser = lambda l: _named(l, "레이저 골프 거리측정기 고급형")
    assert "battery_unknown" in [h["code"] for h in prep("12945108653", laser, rules=rules)["held"]]
    both = lambda l: (laser(l), _spec("배터리", "CR배터리")(l))
    p = prep("12945108653", both, rules=rules)
    assert p["status"] == "ready" and p["product"]["power"]["batteries"] == "removable"


def test_the_images_battery_cell_is_read_only_in_a_battery_required_category():
    """Bushnell Tour V7 SHIFT 8468274357 (the pilot of 30 of 50002814, 2026-11-30): no row states the battery, the
    images' box list "CR2 배터리 1개" and spec table do; read there for battery_required only, never elsewhere."""
    line = copy.deepcopy(lines()["12945108653"])
    _named(line, "부쉬넬 투어 V7 시프트 레이저 골프 거리측정기")
    side = sidecar([["CR2 배터리 1개"], ["너비: / 1.6*/4.06cm / 건전지유형: / 3볼트 리튬 건전지 (CR-2)"]], "12945108653")
    required = dataclasses.replace(RULES, categories={k: dataclasses.replace(v, battery_required=True, power_ok=(
        "laser_device",)) for k, v in RULES.categories.items()})
    p = prepare(copy.deepcopy(line), required, "r", 1, side)
    assert p["status"] == "ready" and p["product"]["power"]["batteries"] == "removable"
    assert {"where": "description_image", "text": "CR2 배터리 1개"} in p["product"]["power"]["evidence"]
    codes = [n["code"] for n in p["notes"]]
    assert "battery_from_images" in codes and "batteries_removed" in codes
    other = dataclasses.replace(required, categories={k: dataclasses.replace(v, battery_required=False)
                                                      for k, v in required.categories.items()})
    p = prepare(copy.deepcopy(line), other, "r", 1, side)
    assert "batteries" not in p["product"]["power"] and "battery_from_images" not in [n["code"] for n in p["notes"]]


def test_a_picklist_dry_cell_overruled_is_a_note_and_no_battery_note():
    """AOFAR GX6 13199738963 (2026-11-30): 배터리 "AAA배터리" vs 부가기능 "USB충전식": rechargeable, said in a note."""
    p = prep("12945108653", lambda l: (_spec("부가기능", "졸트(진동)기능, USB충전식, 레이저사용")(l),
                                       _spec("배터리", "AAA배터리")(l)))
    assert p["product"]["power"]["batteries"] == "rechargeable"
    codes = [n["code"] for n in p["notes"]]
    assert "battery_picklist_overruled" in codes and "batteries_removed" not in codes


def _dormie(groups, rows, title="도미 (Dormie) 골프거리측정기, 미니골프거리측정기, T200 삼각측정, 졸트"):
    """12945108653's line as Dormie T200 11863876681 (50002814, the pilot of 30, 2026-11-30): its 모델명 / 품번 rows,
    its option groups `groups` and variant rows `rows` [(options, extra_price)]."""
    def change(line):
        line["specs"]["category"] = {"id": "50002814", "name": "거리측정기", "path": [], "path_ids": []}
        line["details"]["name"] = title
        line["specs"]["specs"] = [r for r in line["specs"]["specs"] if r["label"] not in ("모델명", "품번")] + [
            {"label": "모델명", "value": "T200 거리측정기"}, {"label": "품번", "value": "T200"}]
        line["specs"]["options"]["option_groups"] = [{"id": str(k), "name": n, "type": "COMBINATION"}
                                                     for k, n in enumerate(groups)]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": f"v{k}", "name": " / ".join(o), "options": list(o),
                                                 "extra_price": x} for k, (o, x) in enumerate(rows)]
        line["details"].pop("option_groups", None)
        line["details"].pop("variants", None)
    return prep("12945108653", change)


# the second axis a paid choice of the device (the real one, "고급 쇼핑백+리본" at +1,000 KRW, is gift wrapping and goes:
# test_gift_wrapping_is_never_an_axis, 2026-11-30)
_DORMIE_ROWS = [(["화이트", "골프거리측정기 단품(+0)"], 0), (["화이트", "하드케이스 세트"], 10000),
                (["그레이", "골프거리측정기 단품(+0)"], 0), (["그레이", "하드케이스 세트"], 10000)]


def test_a_price_hint_leaves_the_option_value():
    """Dormie 11863876681 / 13030227647: "골프거리측정기 단품(+0)" went out as "Golf Rangefinder Only (+0)"."""
    p = _dormie(["T200", "선택 옵션"], _DORMIE_ROWS)
    assert p["product"]["options"][1]["values_ko"] == ["골프거리측정기 단품", "하드케이스 세트"]
    assert p["product"]["variants"][0]["options_ko"] == ["화이트", "골프거리측정기 단품"]
    assert p["product"]["variants"][0]["source_id"] == 'observed:["화이트","골프거리측정기 단품(+0)"]'   # the raw
    assert transform._without_price_hints(["화이트 (+5,000원)", "블랙(-3000원)", "레드(+0원)"]) == ["화이트", "블랙", "레드"]
    assert transform._without_price_hints(["단품(+0)", "단품"]) is None                 # two would be one: kept
    assert transform._without_price_hints(["단품(+0)", "단품(+5,000원)", "세트(+0)"]) == ["단품(+0)", "단품(+5,000원)",
                                                                                    "세트"]
    assert transform._without_price_hints(["(+0)", "세트"]) is None                     # nothing left: kept
    assert transform._without_price_hints(["9도(SR)", "10.5도(S)"]) is None             # no price hint
    p = _dormie(["선택 옵션"], [(["골프거리측정기 단품(+0)"], 0)])                       # one value: a fact
    assert [f["value_ko"] for f in p["product"]["facts"]] == ["골프거리측정기 단품"]


def test_an_axis_named_by_the_model_code_is_a_placeholder():
    """Dormie 11863876681: the colour axis named "T200" (its 품번) showed "T200: White / Gray" in the store."""
    p = _dormie(["T200", "선택 옵션"], _DORMIE_ROWS)
    assert {"code": "option_name_placeholder", "detail": "T200"} in p["notes"]
    rows = [{"label": "모델명", "value": "T200 거리측정기"}, {"label": "품번", "value": "T200"}]
    assert transform._model_code_axis("t 200", rows, "")                                # spacing and case aside
    assert transform._model_code_axis("RV9", [{"label": "모델명", "value": "RV9_FULL"}],
                                      "미즈노 RV9 11개 풀세트 남성용 2025년 스틸 병행")       # in the title (13747912659)
    assert not transform._model_code_axis("컬러", rows, "T200")                          # a Hangul name
    assert not transform._model_code_axis("SIZE", rows, "SIZE T200")                    # no digit
    assert not transform._model_code_axis("X200", rows, "도미 T200")                     # another code


# ---- the review of the 92 published rangefinders (job fairwardgolf-50002814-20261130T102942Z, 2026-11-30): variants,
# packs and title notes; real collected lines in fixtures/collected/<id>.json -------------------------------------

def _real(pid):
    return prepare(_fixture(pid), RULES, "r", 1)


def _gift_notes(p):
    return [n["detail"] for n in p["notes"] if n["code"] == "gift_axis_dropped"]


@pytest.mark.parametrize("pid, options, plain", [
    # Voice Caddie L6: 2 models x 4 wrappings were 8 variants ("Gift Wrap (Serenity Navy)")
    ("10164278170", [("옵션선택", ["L6 (블랙)", "L6 PLUS (베이지)"])], "선물포장 안함"),
    ("13720124429", [], "선물 포장 X"),                        # Bushnell A1 Slope: 선물 포장 O / X its only axis
    ("13095895709", [("칼라 선택", ["프로스트 블루", "미스트 그레이"])], "선물 포장X"),   # Laser FIT 2, + a gift pouch
    ("13076632750", [("색상", ["미스트 그레이(민트)", "프로스트 블루(핑크)"])], "포장 X"),
    ("11206677153", [], "골프거리측정기 단품(+0)"),                # Dormie: "고급 쇼핑백+리본" at +1,000 KRW
    ("11327161910", [("색상", ["BLACK", "BK/WH COMBINATION"])], "일반배송"),   # a PXG Boston bag (50002790): 쇼핑백
])
def test_gift_wrapping_is_never_an_axis(pid, options, plain):
    p = _real(pid)
    assert [(o["name_ko"], o["values_ko"]) for o in p["product"]["options"]] == options
    assert len(p["product"]["variants"]) == max(1, len(options and options[0][1]))
    assert all(plain in v["source_id"] for v in p["product"]["variants"])          # the plain row is the one sold
    assert any("gift wrapping" in d for d in _gift_notes(p))
    assert all(v["price_krw"] == p["product"]["pricing"]["base_krw"] for v in p["product"]["variants"])  # no +1,000


def test_each_wrapped_or_two_wrapped_together_is_no_axis():
    """2026-12-07, the Christmas pilot of 30: Cellarmoon 9441117909 sold "Individually Wrapped" / "Two Gift-Wrapped
    Together" as a Packaging option, one candle either way."""
    rows = [{"options": [c, w], "price": 9400, "is_available": True}
            for c in ("Red", "Green") for w in ("한개씩 포장", "두개 함께 선물포장")]
    keep, left, said = transform._drop_wrap_axes(["컬러", "포장"], [0, 1], rows)
    assert keep == [0] and [r["options"] for r in left] == [["Red", "한개씩 포장"], ["Green", "한개씩 포장"]]
    assert said and "gift wrapping" in said


@pytest.mark.parametrize("name, values", [
    ("구성", ["골프거리측정기 단품", "하드케이스 세트"]),            # a case sold with the device: a version
    ("구성", ["선물박스 세트", "단품"]),                           # a ball set's gift box: not wrapping
    ("색상", ["블랙", "화이트"]),
    ("포장", ["단품", "2개 묶음"]),
])
def test_an_axis_that_is_not_gift_wrapping_stays(name, values):
    rows = [{"options": [v], "price": 1000 * k, "is_available": True} for k, v in enumerate(values)]
    assert transform._drop_wrap_axes([name], [0], rows) == ([0], rows, None)


def test_a_packaging_random_colour_is_no_random_design():
    """13076632750: "색상 (쇼핑백 랜덤 출고)", a random shopping bag over two named device colours, was held."""
    assert transform._random_said("색상 (쇼핑백 랜덤 출고)") is None
    assert transform._axis_name("색상 (쇼핑백 랜덤 출고)") == "색상"
    p = _real("13076632750")
    assert "random_design" not in [h["code"] for h in p["held"]]
    for said in ("골프백(랜덤발송)", "캐디백 색상 랜덤", "볼마커 색상랜덤"):       # the product's own random: still read
        assert transform._random_said(said), said
    assert transform._axis_name("골프백(랜덤발송)") == "골프백(랜덤발송)"


def test_a_gift_crossed_with_the_colours_is_cut_to_the_colour():
    """Laser FIT 2 13094821390 "...거리측정기+사은품": 색상 "미스티그레이_세인트나인볼" x 3 gifts x 2 colours."""
    p = _real("13094821390")
    assert p["product"]["options"] == [{"name_ko": "색상", "values_ko": ["미스티그레이", "프로스트블루"]}]
    assert [v["source_id"] for v in p["product"]["variants"]] == ['observed:["미스티그레이_세인트나인볼"]',
                                                                  'observed:["프로스트블루_세인트나인볼"]']   # raw
    assert _gift_notes(p) == ["색상: the free gift after '_' (세인트나인볼, 볼빅볼+아이체크프로1p, 아이체크프로2p), "
                              "not a version; 6 -> 2 rows"]
    rows = lambda values: [{"options": [v], "price": 0, "is_available": True} for v in values]
    cross = rows(["블랙_세인트나인볼", "블랙_아이체크프로2p", "화이트_세인트나인볼", "화이트_아이체크프로2p"])
    assert transform._split_gift_values(["색상"], [0], cross, "레이저 거리측정기")[1] is None      # no gift word
    for versions in (["블랙_M", "블랙_L", "화이트_M", "화이트_L"], ["블랙_왼손", "블랙_오른손", "화이트_왼손", "화이트_오른손"],
                     ["블랙_화이트", "블랙_네이비", "레드_화이트", "레드_네이비"]):
        assert transform._split_gift_values(["색상"], [0], rows(versions), "장갑+사은품")[1] is None, versions


def test_a_count_after_a_gift_plus_is_no_pack():
    """Voice Caddie EL2 11498808771 "... 거리측정기+12구골프공+파우치 + 나이키 골프모자+임팩트스티커 5매" was a 5-pack."""
    p = _real("11498808771")
    assert p["product"].get("pack") is None and "multi_pack" not in [n["code"] for n in p["notes"]]
    for pid in ("12057643689", "7085629829"):                     # "1+1" (TLC-S22 "... 거리측정기 1+1"): two units
        assert _real(pid)["product"]["pack"] == {"count": 2, "from": "title 1+1"}, pid
    assert transform._after_a_gift("거리측정기+임팩트스티커 5매", "5매")
    assert not transform._after_a_gift("골프장갑 3장 + 볼마커", "3장")
    assert not transform._after_a_gift("[1+1] 골프장갑 3장", "3장")                  # a deal's '+', no gift


def test_a_model_name_value_is_no_colour_fact():
    """Voice Caddie L5 Star Wars 6202633616: its one 색상 value "(L5)" showed "Color: L5"."""
    p = _real("6202633616")
    assert p["product"]["facts"] == [] and [v["options_ko"] for v in p["product"]["variants"]] == [[]]

    def renamed(line):                                            # under another name a model value stays a fact
        line["specs"]["options"]["option_groups"][0]["name"] = "제품"
    line = _fixture("6202633616")
    renamed(line)
    assert prepare(line, RULES, "r", 1)["product"]["facts"] == [{"label_ko": "제품", "value_ko": "L5"}]
    rows = [{"label": "모델명", "value": "L5레이저거리측정기"}]
    assert transform._model_code_value("L5", rows, "보이스캐디/L5 레이저 거리측정기")
    for kept in ("3XL", "95", "M", "블랙"):
        assert not transform._model_code_value(kept, rows, f"보이스캐디 {kept} L5"), kept


def test_a_model_axis_of_colours_is_named_colour():
    """8262396351: 모델 over "1.White" / "2.Grey" showed "Model: White / Grey"."""
    assert _real("8262396351")["product"]["options"] == [{"name_ko": "컬러", "values_ko": ["White", "Grey"]}]
    assert _real("7858513645")["product"]["options"][0]["name_ko"] == "모델"          # "PF210(블루)": models
    assert _real("5535728774")["product"]["options"][0]["name_ko"] == "모델"          # Coolshot 20i / 20
    for v in ("화이트블랙", "라이트베이지", "아이보리 (크림화이트)", "옐로우", "Grey"):
        assert transform._colours_only(v), v
    for v in ("블랙옵스+크롬 GEN7 풀세트 11개", "레드컬러 EM-01", "IXG2000 PRO 블랙", "Preferred"):
        assert not transform._colours_only(v), v


def test_a_model_suffix_letter_names_no_one_variant():
    """Nikon 5535728774: "i" of "Coolshot 20i" made the title "Nikon Coolshot 20 GII" (two of three variants 20i)."""
    p = _real("5535728774")
    assert not {"title_names_one_variant", "specs_name_one_variant"} & {n["code"] for n in p["notes"]}
    opts = [{"name_ko": "모델", "values_ko": ["Coolshot 20i 케이스추가", "Coolshot 20 케이스추가", "Coolshot 20i"]}]
    assert spec_variants.title_one_variant("니콘 쿨샷 20i Nikon Coolshot 20i GII", opts) == []
    one = [{"name_ko": "모델", "values_ko": ["Coolshot 20i", "Coolshot 30"]}]       # no bare 20 sold: the model named
    assert spec_variants.title_one_variant("니콘 쿨샷 20i Nikon Coolshot 20i GII", one) == ["20i"]
    assert not spec_variants._model_suffix("i", ["Coolshot 20i"], ["Coolshot 30"])
    assert not spec_variants._model_suffix("R", ["10.5R"], ["10.5"])                     # a flex letter: a word


def test_a_colour_inside_the_model_name_names_no_one_variant():
    """Welsense 13430456197 "웰센스 블랙이글 메탈 미니 ...": 블랙 of 블랙이글 (모델명 "블랙이글 메탈 미니") is no
    colour; 13719864286 / 11158564401 (블랙이글 프로 / 메탈) the same."""
    p = _real("13430456197")
    assert "title_names_one_variant" not in [n["code"] for n in p["notes"]]
    colours = [{"name_ko": "색상", "values_ko": ["페어웨이 블루", "드라이브 블랙", "플래그 화이트", "블러쉬 핑크"]}]
    model = "블랙이글 메탈 미니"
    assert spec_variants.title_one_variant("웰센스 블랙이글 메탈 미니 레이저", colours, "웰센스", model) == []
    assert spec_variants.title_one_variant("웰센스 블랙이글 메탈 블랙 레이저", colours, "웰센스", model) == ["블랙"]
    assert spec_variants.title_one_variant("웰센스 블랙이글 메탈 미니 레이저", colours, "웰센스", None) == ["블랙"]
    title = "웰센스 블랙이글 메탈 미니 레이저"                       # a 모델명 that repeats the title hides nothing
    assert spec_variants.title_one_variant(title, colours, "웰센스", title) == ["블랙"]


# ---- a spare battery left out off-section reaches power.screen (2026-11-30, transform.options_and_variants) -----

def test_a_spare_battery_variant_left_out_makes_the_cell_removable():
    """Nikon Coolshot 20i GII 5535728774: "Coolshot 20i 배터리추가" (+30000) and "Coolshot 20 배터리추가" left out
    (spare_battery, off_section_variants_left_out) beside Naver's "배터리:내장배터리"; the device takes a CR2. prepare
    read the kept values only (built_in): the left-out values now reach power.screen's left_out_options."""
    import power
    p = prepare(_fixture("5535728774"), RULES, "r", 1)
    assert {"code": "off_section_variants_left_out",
            "detail": "2 variants: Coolshot 20i 배터리추가, Coolshot 20 배터리추가"} in p["notes"]   # the note as it was
    assert p["product"]["options"] == [{"name_ko": "모델", "values_ko": [
        "Coolshot 20i 케이스추가", "Coolshot 20 케이스추가", "Coolshot 20i"]}]                    # still left out
    pw = p["product"]["power"]
    assert pw["batteries"] == "removable" and power.batteries_removed(pw) and power.overruled(pw) is None
    assert pw["evidence"][0] == {"where": "option", "text": "Coolshot 20i 배터리추가"}
    assert "batteries_removed" in {n["code"] for n in p["notes"]} and p["status"] == "ready"


def test_a_used_variant_left_out_keeps_the_picklist_battery():
    """must not: the same line with its two spare-battery variants named as used units (중고, the category's `used`
    drop) leaves them out and says nothing of the cell: Naver's 배터리:내장배터리 stands (built_in), no battery note."""
    line = _fixture("5535728774")
    for v in line["specs"]["options"]["variants"]:
        v["options"] = [o.replace("배터리추가", "중고") for o in v["options"]]
        v["name"] = v["name"].replace("배터리추가", "중고")
    p = prepare(line, RULES, "r", 1)
    assert any(n["code"] == "off_section_variants_left_out" and "중고" in n["detail"] for n in p["notes"])
    assert p["product"]["power"]["batteries"] == "built_in"
    assert "batteries_removed" not in {n["code"] for n in p["notes"]}


def test_a_head_brand_row_counts_only_when_the_title_names_head():
    """2026-12-02, the character headcovers' 30: 4golf's 브랜드 row 헤드 on covers whose titles say 헤드 only in 헤드커버 /
    헤드 카바 (13675255720, 13655732752): no brand; a title naming HEAD keeps it."""
    from transform import _HEAD_NAMED, _HEAD_ROW
    assert _HEAD_ROW.match("헤드(자체제작 상품)") and _HEAD_ROW.match(" HEAD ") and not _HEAD_ROW.match("헤드라인")
    assert not _HEAD_NAMED.search("골프용품 캐릭터 헤드 카바 선물용 골프 드라이버 커버 할리퀸")
    assert not _HEAD_NAMED.search("핑크 몬스터 드라이버 헤드커버") and not _HEAD_NAMED.search("헤드스피드 드라이버")
    assert _HEAD_NAMED.search("헤드 골프백 캐디백") and _HEAD_NAMED.search("HEAD 스피드 골프 드라이버")


# ---- chouxcandles placement inputs (B5 + A3, 2026-12-06): the candle's kind and the taxonomy tab's section

@pytest.mark.parametrize("title, spec_rows, kind", [
    ("Ein.D 퍼퓸 캔들 대용량 우드심지 유리병 300g", [], "container"),
    ("캔들백화점 소이캔들 특 대용량 향초 1000ml", [{"label": "형태", "value": "컨테이너형"}], "container"),
    ("Vermeer 데코 필라캔들 (Decor Pillar Candle)", [], "pillar"),
    ("크리스마스 테이퍼 캔들 2개입", [], "taper"),
    ("미니 트리 캔들", [], "mini"),
    ("크리스마스 트리 캔들 2종 세트", [], "seller_set"),
    ("곰돌이 산타 캔들", [], None),                       # a figure: no kind, placement's unresolved decides
    # 2026-12-08, the Jar Candles sources: a jar's size word, a tumbler, an amber bottle, a steel tin, a ceramic
    # vessel, a volume (measures table version 40); a "70ml 미니" jar is a container, not a mini candle
    ("하리보캔들 스몰자 체리 콜라 (팜왁스)", [], "small_jar"), ("프레이 소이캔들 스탠다드 라지자 향초 480g", [], "container"),
    ("하리보 캔들 텀블러 향초 컵캔들 트로피칼 펀", [], "container"), ("갈색병 소이캔들 / 감성캔들 4온즈", [], "small_jar"),
    ("선인장 소이캔들 스틸라운드 시나몬", [], "container"), ("도자기 소이 캔들 8컬러 핸드메이드 370g", [], "container"),
    ("메르시앤코 1+1 네이처 캔들 소이캔들 70ml 미니 천연 향초", [], "small_jar"),   # v41: a small jar, 250 g packed
    ("메르시앤코 1+1 네이처 캔들 소이캔들 260ml 미니 천연 향초", [], "container"),
    ("미니안개 디자인 소이캔들 워머전용 베이 300g 선물 답례품", [], None),   # baby's-breath decor, no mini candle
    ("하리보캔들 라지자 자캔들 원플원 피치파라다이스+코코넛라임", [], "container"),   # a 1+1, no seller's set
    ("르미에 홈캔들 365g 12종 택 1", [], None),                               # a scent to choose, no set
    ("하리보캔들 라지자 2종 향초 선물세트 베스트향A+쇼핑백", [], "seller_set"),
    ("피자 캔들 오브제", [], None), ("모자캔들 산타", [], None), ("스틸캔들 레터링", [], None),   # no jar inside a word
    ("Martin candle", [], None),
    ("Yankee 8oz soy candle", [], "container"),
    ("수제 소이캔들 향초 선물 가든파티280g(심지) 포장상자", [], None),   # by weight alone: no kind here (the section's)
    ("미니 스틸레토 캔들", [], "mini"),                    # 스틸 only before 라운드 / 캔 / 틴 / 케이스 / 용기: a steel tin
])
def test_a_candle_states_its_kind_for_placement(title, spec_rows, kind):
    got = transform._measures_kind("50003353", title, spec_rows)
    assert (got or {}).get("value") == kind
    if got:
        assert got["evidence"][0]["source"] == "measures_kind" and got["variants"] == {}


def test_only_categories_that_ask_state_a_kind():
    assert rules_for("chouxcandles").category("50003353").kind_attribute
    assert not any(c.kind_attribute for c in rules_for("fairwardgolf").categories.values())


@pytest.mark.parametrize("description, kind", [
    ("구성\n트리 캔들 2ea(레드, 그린) + 사용설명서 + 크리스마스 카드", "seller_set"),    # 5971861399
    ("구성\n핑쿠베어 캔들+트리 캔들+크리스마스 카드\n+캔들 설명서+상자포장", "seller_set"),  # 11222645358, an image
    ("기본구성 로꾸꺼 눈사람 캔들 + 캔들 설명서 + 카드", None),                      # the candle and its leaflet
    ("크리스마스 캔들 단품 기본 포장\n동글 크림 트리캔들 + 작은 곰돌이캔들 세트", None),  # another listing, no 구성
    # 2026-12-10, the Sculptural 100 review: Pepe Mood 4566936876 names its other listing's set (4564330932)
    ("인기 있는 3가지 모양을 초이스해서 선물세트로 구성한 제품도 있습니다\n"
     "(오브제캔들 3p + 윅디퍼 + 빈티지영문페이퍼2p + 선물포장 + 쇼핑백)", None),
    ("구성\n오브제캔들 3p (큐브, 오각뿔, 계단) + 윅디퍼 + 빈티지영문페이퍼 2p + 선물포장 + 쇼핑백", "seller_set"),
    ("선물세트로 구성한 제품도 있습니다\n(오브제캔들 3p + 윅디퍼)\n\n구성\n트리 캔들 2ea(레드, 그린) + 카드",
     "seller_set"),                                     # a refused match moves on to the real contents line
    ("함께 구매하면 좋은 상품\n트리 캔들 2ea + 카드", None),                      # a cross-sell head
    ("제품 소개\n오브제캔들 3p + 윅디퍼 + 쇼핑백", "seller_set"),               # "제품" alone names no other listing
])
def test_a_contents_line_of_two_candles_makes_a_seller_set(description, kind):
    got = transform._measures_kind("50003353", "크리스마스 캔들", [], (), description)
    assert (got or {}).get("value") == kind


# 2026-12-11 (the owner): a seller's set shows in Gifts and in its pieces' form section: the set's `pieces`, real
# chouxcandles titles and their 형태 rows
_CONTAINER_ROW = [{"label": "형태", "value": "컨테이너형"}]


@pytest.mark.parametrize("title, spec_rows, variants, description, pieces", [
    ("PRESH 소이캔들 향초 스몰(60g) 3P세트 (60g x 3개입) 선물포장", _CONTAINER_ROW,                         # 7738242337
     ("1 RELAXING SET 릴랙싱 캔들세트", "2 DELICIOUS SET 딜리셔스 캔들세트"), None, "container"),
    ("크리스마스 산타+틴케이스 캔들 세트 연말 선물 집들이 개업 이사 대량주문 답례품 피오니", _CONTAINER_ROW, (), None,
     "container"),                                                                                     # 9406377041
    ("나팔꽃 유리 촛대 + 테이퍼 캔들 레드 그린 2종 세트 (선물포장) 연말 선물 크리스마스",
     [{"label": "형태", "value": "필라형"}], (), None, "taper"),                                        # 12699755492
    ("[비현] 미니 눈사람&트리 캔들 세트", [], (), None, "mini"),                                      # 12684638724
    ("[나만의 오브제 캔들] 알파벳 캔들 세트", [], (), None, None),                                    # 11812002200
    ("웨딩 부부 캔들 세트 신혼부부 브라이덜샤워 포토테이블 웨딩촬영 집들이 오브제", [], (), None, None),  # 12414681840
    ("에그 캔들 + 실버 고블렛 홀더 SET", [], (), None, None),                                       # 13263963796
    # a glass dome over a figure, a ceramic box with beeswax sticks: the candle's part decides, no jar
    ("라넌큘러스 캔들 + 글라스돔 세트 (선물 포장, 쇼핑백) 코랄 결혼 스승의날 감사 추석",
     [{"label": "형태", "value": "필라형"}], (), None, None),                                          # 12426503876
    ("도자기함 & 밀랍 캔들 세트", [{"label": "형태", "value": "보티브형"}], (), None, None),          # 12282463203
    # Raon Mood terrazzo: 필라 a style word when the contents line names a pyramid, a spiral and a heart
    ("테라조 캔들 선물 3종 세트 청키 캔들 천연 소이 필라 정크 캔들", [{"label": "형태", "value": "필라형"}], (),
     "구성\n테라조 오각뿔 + 테라조 나선형 + 테라조 하트 3종 세트", None),                             # 4604741298
    ("테라조 캔들 선물 3종 세트 청키 캔들 천연 소이 필라 정크 캔들", [], (), None, "pillar"),
    # the contents line that made the set names the tin (5972841743)
    ("크리스마스 캔들 선물", [], (), "구성\n크리스마스 틴케이스 캔들 2ea(레드, 그린) + 사용설명서 + 카드", "container"),
])
def test_a_seller_set_states_its_pieces_kind(title, spec_rows, variants, description, pieces):
    got = transform._measures_kind("50003353", title, spec_rows, variants, description)
    assert got["value"] == "seller_set" and got.get("pieces") == pieces
    assert [e["value"] for e in got["evidence"]][1:] == ([f"pieces {pieces}"] if pieces else [])


def test_only_a_seller_set_states_pieces():
    assert "pieces" not in transform._measures_kind("50003353", "PRESH 틴 캔들 60g", _CONTAINER_ROW)


def test_the_tabs_section_rides_in_the_prepared_source():
    line = {"key": "cc:naver:100:200", "listing": {"section": "christmas"}, "details": None, "specs": None}
    got = prepare(line, rules_for("chouxcandles"), "run", 1)
    assert got["source"]["section"] == "christmas"
    assert "section" not in prepare({**line, "listing": {}}, rules_for("chouxcandles"), "run", 1)["source"]


# ---- the seller's free choices as the buyer's options (CategoryRules.free_choices, the owner 2026-12-08)

def _simple(group, *values, extra=0):
    return [{"id": None, "group": group, "name": v, "extra_price": extra} for v in values]


SCENTS = ("유칼립투스", "라임바질만다린", "잉글리쉬페어앤프리지아", "피오니", "화이트머스크")


def _choux_line(simple, groups=(), variants=()):
    """A Siwolhyang-like line: no combinations, SIMPLE colour and scent groups at 0 KRW (10105777441)."""
    return {"key": "chouxcandles:naver:100212142:10105777441",
            "details": {"id": "10105777441", "name": "잠자는 산타곰돌이 캔들", "pricing": {"discounted_price": 15000},
                        "option_groups": []},
            "specs": {"options": {"has_options": True, "option_groups": list(groups), "variants": list(variants),
                                  "simple_options": simple, "text_options": [], "supplements": []}, "specs": []},
            "package": []}


def test_free_choices_cross_into_options_and_the_order_says_which():
    rules = rules_for("chouxcandles")
    cat = rules.category("50003353")
    assert cat.free_choices and not any(c.free_choices for c in rules_for("fairwardgolf").categories.values())
    line = _choux_line(_simple("컬러", "화이트", "크림", "베이지", "레몬", "핑크베이지") + _simple("향", *SCENTS))
    ov = transform.options_and_variants(line, rules, line["key"], cat)
    assert [(o["name_ko"], len(o["values_ko"])) for o in ov["options"]] == [("컬러", 5), ("향", 5)]
    assert len(ov["variants"]) == 25 and len({v["sku"] for v in ov["variants"]}) == 25
    assert ov["free_choices"] == ["컬러", "향"] and ov["held"] == []
    first = ov["variants"][0]
    assert first["options_ko"] == ["화이트", "유칼립투스"] and first["price_krw"] == 15000
    assert first["simple_ko"] == [{"group": "컬러", "value": "화이트"}, {"group": "향", "value": "유칼립투스"}]
    assert first["source_id"] == 'observed:["화이트","유칼립투스"]'
    one = _choux_line(_simple("꼬마눈사람 컬러", "화이트") + _simple("향", *SCENTS))   # 11088527517: Naver asks it too
    ov = transform.options_and_variants(one, rules, one["key"], cat)
    assert ov["variants"][1]["simple_ko"] == [{"group": "꼬마눈사람 컬러", "value": "화이트"},
                                             {"group": "향", "value": "라임바질만다린"}]
    off = dataclasses.replace(cat, free_choices=False)          # the other shops: one variant, the note
    ov = transform.options_and_variants(line, rules, line["key"], off)
    assert ov["options"] == [] and len(ov["variants"]) == 1 and not ov.get("free_choices")


def test_three_free_choices_fill_shopifys_options_and_keep_every_pair():
    """4688327844: 산타캔들 컬러 2 x 트리캔들(5단) 컬러 11 x 향 5 = 110 combinations: three axes, no room for a Set Size
    (sold as listed), capped at Shopify's 100 with every pair of values kept."""
    rules = rules_for("chouxcandles")
    trees = ("그린", "스노우그린", "화이트", "레드", "스노우레드", "옐로우", "스노우옐로우", "라임올리브", "스노우라임올리브",
             "빈티지핑크", "스노우빈티지핑크")
    line = _choux_line(_simple("산타캔들 컬러", "화이트", "베이지") + _simple("트리캔들(5단) 컬러", *trees)
                       + _simple("향", *SCENTS))
    ov = transform.options_and_variants(line, rules, line["key"], rules.category("50003353"))
    assert [len(o["values_ko"]) for o in ov["options"]] == [2, 11, 5] and len(ov["variants"]) == 100
    assert ov["capped"] == "110 -> 100"
    pairs = {(a, b) for v in ov["variants"] for a, b in [(v["options_ko"][0], v["options_ko"][1]),
                                                          (v["options_ko"][1], v["options_ko"][2])]}
    assert len(pairs) == 2 * 11 + 11 * 5


def test_free_choices_never_make_a_fourth_option_nor_a_one_value_axis():
    groups = [("컬러", [("화이트", 0), ("크림", 0)]), ("향", [(s, 0) for s in SCENTS])]
    rows = [{"id": "1", "options": [a, b], "price": 1000, "is_available": True}
            for a in ("S", "M") for b in ("레드", "블루")]
    names, out, crossed = transform.free_choice_rows(["사이즈", "색상"], rows, groups, 1000)
    assert (names, out, crossed) == (["사이즈", "색상"], rows, [])       # 2 + 2 > 3: left as the note
    sizes = [{"id": "1", "options": [a], "price": 1000, "is_available": True} for a in ("S", "M")]
    names, out, crossed = transform.free_choice_rows(["사이즈"], sizes, groups[:1], 1000)
    assert crossed == ["컬러"] and names == ["사이즈", "컬러"] and len(out) == 4
    assert out[0]["options"] == out[0]["raw_options"] == ["S", "화이트"]
    assert transform.free_choice_groups(_simple("미니눈사람 컬러", "화이트") + _simple("향", "피오니", "피오니")) == []
    paid = transform.free_choice_groups(_simple("향", "피오니") + _simple("향", "라튤립", extra=2000))
    names, out, _ = transform.free_choice_rows([], [], paid, 15000)
    assert [(r["options"], r["price"]) for r in out] == [(["피오니"], 15000), (["라튤립"], 17000)]


def _colours(*values):
    groups = [{"id": "g1", "name": "컬러", "type": "COMBINATION"}]
    return groups, [{"id": str(1000 + i), "name": c, "options": [c], "extra_price": 0, "stock_quantity": 5,
                     "is_available": True} for i, c in enumerate(values)]


def test_free_choices_left_out_when_the_rows_or_names_disagree():
    """The code review 2026-12-08: rows not of the groups crashed before options_unaligned held them; a SIMPLE
    (선택)컬러 beside a 컬러 axis made two options named 컬러; a wrapping crossed, then dropped, still lifted the cap."""
    groups = [("향", [(s, 0) for s in SCENTS])]
    short = [{"id": "1", "options": ["S"], "price": 1000, "is_available": True}]
    assert transform.free_choice_rows(["사이즈", "색상"], short, groups, 1000) == (["사이즈", "색상"], short, [])
    rules = rules_for("chouxcandles")
    cat = rules.category("50003353")
    line = _choux_line(_simple("(선택)컬러", "화이트", "레드"), *_colours("블루", "그린"))
    line["details"]["option_groups"] = line["specs"]["options"]["option_groups"]
    ov = transform.options_and_variants(line, rules, line["key"], cat)
    assert [o["name_ko"] for o in ov["options"]] == ["컬러"] and not ov["free_choices"]
    line = _choux_line(_simple("포장", "선물포장", "포장 안함"), *_colours(*(f"색상{i}" for i in range(40))))
    ov = transform.options_and_variants(line, rules, line["key"], cat)
    assert len(ov["variants"]) == 33 and ov["capped"] == "40 -> 33" and not ov["free_choices"]


def test_free_choices_and_a_title_naming_one_of_them():
    """The title words check counts a crossed group once (its options), the note simple_options_left_out goes."""
    rules = rules_for("chouxcandles")
    line = _choux_line(_simple("향", *SCENTS))
    line["details"]["name"] = "크리스마스 눈사람 캔들 피오니"
    ov = transform.options_and_variants(line, rules, line["key"], rules.category("50003353"))
    assert ov["options"] == [{"name_ko": "향", "values_ko": list(SCENTS)}]


def _piece(product_g=None, source="source_stated", kind=None):
    """A Choux variant's package: category defaults (the base row or a kind), the product weight stated or not."""
    row = transform._measures_row("50003353")
    k = next((x for x in row.get("kinds") or [] if x["kind"] == kind), None) if kind else None
    version = package_measures.row_version(transform._measures_table(), row)
    fields = {n: package_measures.default_field(row, k, version, n) for n in transform.FIELDS}
    if product_g is not None:
        fields["product_weight_g"] = {"value": {"min": product_g, "max": product_g}, "source": source, "confidence": 4}
    return row, {"variants": [{"options_ko": [], "package": fields}]}


def piece_package(ov, row, title, texts):
    transform._packed_from_piece(ov, row, title, texts, transform.bands(row.get("plausible"), None))


def test_a_candles_package_is_its_stated_weight_and_its_kinds_packing():
    """2026-12-08 (the owner: "Вес упаковки"): a 50 g figure candle was billed as the 200 g default; Santa Maria
    Novella 13848389866's 540 g (a set's notice weight, bound to no variant) as a set's 400 g."""
    row, ov = _piece(50)
    piece_package(ov, row, "크리스마스 눈사람 캔들", [""])
    got = ov["variants"][0]["package"]["package_weight_g"]
    assert got["value"] == {"min": 110, "max": 110} and got["source"] == transform.COMPOSED and got["confidence"] == 2
    assert got["parts"] == {"piece_g": 50, "packing_g": 60, "kind": None, "piece_from": "source_stated"}
    assert got["compared"]["value"] == 200
    row, ov = _piece(250, kind="container")                     # a jar's stated wax + its vessel (2026-12-09: a
    piece_package(ov, row, "캔들 유리 자 캔들 250g", [""])      # plain glass 60 + 0.45 x 250 g), lower than the
    got = ov["variants"][0]["package"]                          # 750 g default too
    assert got["package_weight_g"]["value"]["max"] == 522 and got["package_weight_g"]["parts"]["vessel"] == "glass"
    assert got["product_weight_g"]["value"]["max"] == 422 and got["package_length_mm"]["source"] == transform.COMPOSED
    row, ov = _piece(165, kind="small_jar")                     # 2026-12-08: 프레이 스몰자 "165g" is its wax; a thick
    piece_package(ov, row, "프레이 소이캔들 스탠다드 스몰자 향초 165g", [""])     # jar's 197 g of glass, 70 g packing
    assert ov["variants"][0]["package"]["package_weight_g"]["value"]["max"] == 432
    row, ov = _piece(kind="container")                          # 2026-12-08 (4826013542): the variant states its own
    piece_package(ov, row, "리얼 유칼립투스 캔들 460g 캔들단품", ["리얼 유칼립투스 캔들570g(캔들단품)"])
    got = ov["variants"][0]["package"]["package_weight_g"]
    assert got["value"]["max"] == 986 and got["parts"]["piece_from"] == "variant_name"
    for text in ("왁스타블렛 30g 증정", "오일 10g 추가 / 캔들 600g", "캔들 1,500g"):   # the review: never an add-on's
        row, ov = _piece(kind="container")                                         # nor a thousands' tail
        piece_package(ov, row, "소이 캔들", [text])
        assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default", text
    row, ov = _piece(kind="container")                          # the weight a count follows is the piece's
    piece_package(ov, row, "리얼 유칼립투스 캔들", ["리얼 유칼립투스 460g 2개(캔들단품)"])   # (2026-12-09): pack_of x 2
    got = ov["variants"][0]["package"]
    assert got["package_weight_g"]["value"]["max"] == 827 and got["product_weight_g"]["value"]["max"] == 727
    row, ov = _piece(kind="container")                          # a pack's total is never a piece's
    piece_package(ov, row, "미니 캔들 3개입 총 150g", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"
    row, ov = _piece(kind="seller_set")                          # a set's unbound notice weight raises it
    ov["stated_g"] = [540.0]
    piece_package(ov, row, "[산타마리아노벨라] 나탈레 캔들 & 골든 림 홀더 세트 540g", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["value"]["max"] == 690
    row, ov = _piece()                                           # ... and never lowers a figure's default
    ov["stated_g"] = [40.0]
    piece_package(ov, row, "트리 캔들", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"


def test_a_candles_package_never_from_a_refused_weight_nor_a_packs_count_twice():
    """The code review 2026-12-08: a notice's 5 kg (outside the product band) left a 5 kg package; a 3-pack's
    whole weight + packing was then multiplied again by _packs (pack_of)."""
    row, ov = _piece(kind="seller_set")
    ov["stated_g"] = [5000.0]
    piece_package(ov, row, "캔들 세트", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"
    row, ov = _piece(kind="seller_set")
    ov["stated_g"] = [2990.0]                                    # in the product band, the package above its own
    lim = transform.bands(row.get("plausible"), None)
    transform._packed_from_piece(ov, row, "캔들 세트", [""], {**lim, "package_weight_g": (20, 3000)})
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"
    row, ov = _piece()                                           # a 3-pack's whole 180 g: left to pack_of
    ov["stated_g"] = [180.0]
    piece_package(ov, row, "티라이트 캔들 3개입", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"
    row, ov = _piece(60)
    ov["variants"][0]["package"]["product_weight_g"]["flags"] = ["multiplied"]
    piece_package(ov, row, "트리 캔들", ["3개"])
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"
    row, ov = _piece(20)                                         # 13842313244 "1+1": one 20 g piece, then pack_of
    piece_package(ov, row, "1+1 크리스마스 눈사람 캔들", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["value"]["max"] == 80


def test_a_sets_package_from_its_piece_its_title_weight_and_its_parts():
    """2026-12-09, the full Jar Candles job: Lumie's 3-jar pack sat on the 450 g default x 3 (1450 g, under its
    1710 g of wax), "아이엠캔들 600g" on the default, the 630 g + 70 g + 150 g set on its first part."""
    row, ov = _piece(kind="container")                           # 13648029778: the piece, then pack_of x 3
    piece_package(ov, row, "[50%]르미에 뚜껑없는 라지자 570g 총 3개 아로마 향초 양초", ["블랙체리 570gx3개"])
    got = ov["variants"][0]["package"]
    assert got["product_weight_g"]["value"]["max"] == 1030 and got["package_weight_g"]["value"]["max"] == 1130
    packed = package_measures.pack_of(got, 3, row)                # three jars of thick glass (2026-12-09)
    assert packed["product_weight_g"]["value"]["max"] == 3090 and packed["package_weight_g"]["value"]["max"] == 3190
    row, ov = _piece(kind="container")                           # 7444407686: the title's one weight
    piece_package(ov, row, "아이엠캔들 600g 라지자 캔들 제뉴어리 12달 향초", ["01-제뉴어리"])
    got = ov["variants"][0]["package"]["package_weight_g"]
    assert got["value"]["max"] == 1180 and got["parts"]["piece_from"] == "title"
    row, ov = _piece(630, source="description_image", kind="seller_set")      # 9826059639: the parts summed
    piece_package(ov, row, "르미에 라지자캔들 630g+스몰자 70g+컵캔들 150g 3종 아로마 향초 선물세트", ["블랙체리"])
    got = ov["variants"][0]["package"]["package_weight_g"]
    assert got["value"]["max"] == 1764 and got["parts"]["piece_from"] == "title_sum"
    row, ov = _piece(kind="container")                           # two weights in the title: neither
    piece_package(ov, row, "캔들 300g / 430g", ["베이"])
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"


def test_a_small_jar_candle_word_is_a_small_jar():
    """2026-12-09 (6329070411 "르미에 70g 스몰자캔들 12종" boxed as a large jar): 스몰자 before 캔들 is a small jar."""
    import re
    row = transform._measures_row("50003353")
    kinds = {k["kind"]: re.compile(k["match"]) for k in row["kinds"]}
    assert kinds["small_jar"].search("르미에 70g 스몰자캔들 12종")
    assert kinds["small_jar"].search("프레이 소이캔들 스탠다드 스몰자 향초 165g")
    assert not kinds["small_jar"].search("스몰자석 홀더")


def test_a_jar_wax_outside_the_limits_keeps_the_kinds_own_raise():
    """The code review 2026-12-09: a 2 kg candle (over the vessel's 1500 g) stayed at the 750 g default; a 20 g
    piece of a 6-pack got a jar's 100 g packing without its jar."""
    row, ov = _piece(kind="container")
    piece_package(ov, row, "대형 캔들 2000g", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["value"]["max"] > 2000
    row, ov = _piece(kind="container")
    piece_package(ov, row, "미니 캔들 20g 6개", [""])
    got = ov["variants"][0]["package"]["package_weight_g"]
    assert got.get("source") == "category_default" or got["parts"]["packing_g"] != 100


def test_choux_candles_reviewed_but_the_unpiloted_sections_draft():
    """50003353 (the owner 2026-12-10): reviewed after Christmas and Jar Candles; a product placed only in a section
    without a pilot yet is DRAFT, one also in a reviewed section is not (Christmas candles sit in two sections)."""
    import transform_shops
    candles = rules_for("chouxcandles").category("50003353")
    assert candles.reviewed and transform_shops.reviewed("chouxcandles", "50003353")
    # the owner 2026-12-11 ("Делай 3"): Sculptural Candles reviewed; 2026-12-12: Pillar & Taper too, Gifts stays DRAFT
    assert candles.draft_leaves == ("gifts",)
    draft = lambda *leaves: transform_shops.draft_leaf("chouxcandles", "50003353", list(leaves))   # noqa: E731
    assert not draft("sculptural-candles") and draft("gifts") and not draft("pillar-taper-candles", "gifts")
    assert not draft("pillar-taper-candles")
    assert not draft("jar-candles") and not draft("christmas")
    assert not draft("christmas", "sculptural-candles") and not draft("gifts", "jar-candles")
    assert not draft() and not draft(None)


def test_the_cap_offers_every_value_of_every_axis_first():
    """9 cats x 8 scents, all in stock, cap 33 (Dear My Candle 12129241184, the Sculptural 100 review 2026-12-10):
    new pairs alone gave the first 4 scents round the cats; every scent and every cat is offered."""
    rows = [{"options": [f"cat{a}", f"scent{b}"], "price": 6500, "is_available": True}
            for a in range(9) for b in range(8)]
    kept = transform._capped(rows, [0, 1], 33)
    assert len(kept) == 33
    assert {r["options"][0] for r in kept} == {f"cat{a}" for a in range(9)}
    assert {r["options"][1] for r in kept} == {f"scent{b}" for b in range(8)}


# ---- a seller's set weighs the sum of its parts (2026-12-10, the Sculptural 100 review): real collected lines of
# Choux candles in fixtures/candle_collected/<id>.json, their sidecars in fixtures/candle_ocr/<id>.json -----------

def _choux_real(pid, paid=False):
    """prepare() of the real line as run_transform hands it on: the free rules, or the paid ones (`paid`)."""
    from transform_shops import without_paid
    here = os.path.dirname(FX)
    with open(os.path.join(here, "candle_collected", pid + ".json"), encoding="utf-8") as f:
        line = json.load(f)
    with open(os.path.join(here, "candle_ocr", pid + ".json"), encoding="utf-8") as f:
        sidecar = json.load(f)
    rules = rules_for("chouxcandles")
    return prepare(line, rules if paid else without_paid(rules), "r", 1, sidecar)


def _weights(p):
    """{(product g, package g, how the parts were picked or the package's source): [option words, ...]}"""
    out = {}
    for v in p["product"]["variants"]:
        pk = v["package"]
        prod, pack = pk["product_weight_g"], pk["package_weight_g"]
        key = ((prod.get("value") or {}).get("max", prod.get("central")),
               (pack.get("value") or {}).get("max", pack.get("central")),
               (pack.get("parts") or {}).get("picked_by") if pack.get("source") == transform.COMPOSED else pack["source"])
        out.setdefault(key, []).append(" / ".join(v["options_ko"]))
    return out


@pytest.mark.parametrize("pid, weights", [
    ("7035020036", {(125, 275, "named")}),          # the title's "강아지+미니큐브" over "• 강아지 ±90 / • 미니큐브 ±35"
    ("10189893297", {(85, 235, "named")}),          # "러브 곰돌이+미니 큐브캔들" over "용량 / 러브 곰돌이 캔들 / 약 50g ..."
    ("6708429357", {(395, 545, "named")}),          # "구성 / 오브제캔들 3종(큐브, 오각뿔, 계단) + ... 쇼핑백"
    ("4564330932", {(435, 585, "named")}),          # "오브제캔들 3p (큐브, 오각뿔, 계단) + 윅디퍼 + ...": raised
    ("7927964854", {(110, 260, "count")}),          # "VINTAGE CANDLE 2p SET": 45 + 65 g, the notice's 110 g; not
                                                    # the 45 / 65 g one part each variant was bound to
    ("11915493428", {(73, 223, "every_part")}),     # a duo of bears, 39 + 34 g; not 39 or 34
    ("13800128701", {(108, 258, "each")}),          # "하트 캔들 2종 세트", "무게 -개당54g"
    ("12256725771", {(260, 410, "count")}),         # "2pSET+바구니포장": the "+" names no part, the count does
    # 2026-12-10, the Sculptural 100 review, round 2: 비현's "눈사람+산타(화이트)" over "크기 :산타 캔들 지름 ±5 x
    # 9.5/55g" / "눈사람 캔들 지름 ±4 x 11/83g" (was the 250 / 400 g default); Yeseoldam's two figures, each
    # "[name] / 가로..cm / 무게-35g", a set counting none (was 250 / 400 g); 비현's "세트:트리+산타(화이트)"
    ("10941377559", {(138, 288, "named")}),
    ("12665392988", {(100, 250, "every_part")}),
    ("5178881915", {(140, 290, "named")}),
])
def test_a_sets_weight_is_the_sum_of_its_parts(pid, weights):
    p = _choux_real(pid)
    assert set(_weights(p)) == weights
    pk = p["product"]["variants"][0]["package"]
    assert pk["package_weight_g"]["parts"]["piece_from"] == "parts_sum"
    assert pk["package_weight_g"]["parts"]["packing_g"] == 150                       # a seller's set's packing
    assert pk["package_weight_g"]["parts"]["kind"] == "seller_set"
    assert pk["product_weight_g"]["source"] == transform.COMPOSED
    # the box is a seller's set's (2026-12-10, round 2: 6708429357's "3종(큐브, 오각뿔, 계단)" contents line made it
    # one; it was boxed 130 x 80 x 80 as one figure, 545 g in it) and the product a seller_set, placed in Gifts
    assert p["product"]["attributes"]["kind"]["value"] == "seller_set"
    for v in p["product"]["variants"]:
        box = v["package"]
        assert [(box[f]["central"], box[f]["kind"]) for f in ("package_length_mm", "package_width_mm",
                                                               "package_height_mm")] == [
            (170, "seller_set"), (150, "seller_set"), (100, "seller_set")]


def test_a_sets_parts_by_the_variants_own_pieces():
    """6219024868 "곰돌이+미니큐브" / "큐브+미니큐브" over a table of three: each variant its two; "큐브" is the
    cube's 130 g, never 미니큐브's 35 g (the exact name before a name inside another)."""
    got = _weights(_choux_real("6219024868"))
    assert {k: {v.split(" / ")[0] for v in vs} for k, vs in got.items()} == {
        (115, 265, "named"): {"곰돌이+미니큐브"}, (165, 315, "named"): {"큐브+미니큐브"}}


def test_two_sizes_of_one_part_are_the_variants_pick_never_both():
    """7300866710: "곰돌이캔들 / 약 85g", "통통 트리캔들 소 / 약 45g", "통통 트리캔들 대 / 약 100g", a bear and a
    tree of the variant's size ("그린(소)"; the large tree a paid choice); never all three (230 g)."""
    got = _weights(_choux_real("7300866710", paid=True))
    assert set(got) == {(130, 280, "named"), (185, 335, "named")}
    assert all("(소)" in v for v in got[(130, 280, "named")]) and all("(대)" in v for v in got[(185, 335, "named")])


# ---- a title offering N colours no option chooses (2026-12-10, the Sculptural 100 review): Honey Flamingo
# 10525455038 "글로우캔들 - 4컬러", no option on Naver; its real line and sidecar --------------------------------------

def _honey(change=None, rules=None):
    from transform_shops import without_paid
    here = os.path.dirname(FX)
    with open(os.path.join(here, "candle_collected", "10525455038.json"), encoding="utf-8") as f:
        line = json.load(f)
    with open(os.path.join(here, "candle_ocr", "10525455038.json"), encoding="utf-8") as f:
        sidecar = json.load(f)
    if change:
        change(line)
    return prepare(line, rules or without_paid(rules_for("chouxcandles")), "r", 1, sidecar)


def test_a_title_of_n_colours_with_no_option_is_held():
    """The buyer would get an unchosen colour: held choice_in_text_only, one variant, no invented colours; the
    piece still weighs its 200 g from "중량200g,높이 215x넓이97 (mm)"."""
    p = _honey()
    assert p["status"] == "held"
    assert p["held"] == [{"code": "choice_in_text_only", "detail": "the title offers '4컬러', no option chooses one"}]
    assert p["product"]["options"] == [] and len(p["product"]["variants"]) == 1
    pk = p["product"]["variants"][0]["package"]
    assert pk["package_weight_g"]["parts"]["piece_g"] == 200
    assert pk["package_weight_g"]["parts"]["piece_from"] == "description_image"


def _colour_options(line):
    line["details"]["has_options"] = True
    line["specs"]["options"]["has_options"] = True
    line["specs"]["options"]["simple_options"] = _simple("컬러", "딥그린", "아이보리", "골든", "브라운")


def _plain_title(line):
    line["details"]["name"] = line["details"]["page_title"] = "글로우캔들"


@pytest.mark.parametrize("change, variants", [
    (_colour_options, 4),        # an option chooses the colour: the buyer's options (free_choices)
    (_plain_title, 1),           # no "N컬러" in the title: one candle, ready
])
def test_n_colours_with_an_option_or_no_colour_word_is_not_held(change, variants):
    p = _honey(change)
    assert p["status"] != "held" and p["held"] == []
    assert len(p["product"]["variants"]) == variants


def test_n_colours_held_only_where_free_choices_rules():
    """The boundary: a category without free_choices (every golf one) is not held by the rule; nor is golf's own
    line emptied of its options and titled "... 전 3색상"."""
    from transform_shops import without_paid
    rules = without_paid(rules_for("chouxcandles"))
    off = dataclasses.replace(rules, categories={k: dataclasses.replace(v, free_choices=False)
                                                 for k, v in rules.categories.items()})
    assert "choice_in_text_only" not in {h["code"] for h in _honey(rules=off)["held"]}

    def no_options(line):
        line["details"].update(has_options=False, option_groups=None, variants=None,
                               name=line["details"]["name"] + " 전 3색상")
        line["specs"]["options"].update(has_options=False, option_groups=[], variants=[], simple_options=[],
                                        text_options=[])
        line["variants"].update(variants=[], simple_options=[], text_options=[])
    p = prep("8514409092", no_options)
    assert "choice_in_text_only" not in {h["code"] for h in p["held"]}


def test_one_shape_per_variant_is_no_set_to_sum():
    """Raon Mood 8472675746: six shapes weighed in one table (뽀글곰 155, 곰돌이 S 80, 곰돌이 L 145, ...), one sold
    per variant: no sum, the packages as they were."""
    p = _choux_real("8472675746")
    assert all((v["package"]["package_weight_g"].get("parts") or {}).get("piece_from") != "parts_sum"
               for v in p["product"]["variants"])


@pytest.mark.parametrize("pid, note, gone", [
    ("7927964854", "100/100 variants 110 g (count)", {"weights_bound"}),      # was "100/100 variants: 45 x72 ..."
    ("11915493428", "2/2 variants 73 g (every_part)", {"weights_bound"}),     # was "39 x1 label_above, 34 x1 ..."
    ("5178881915", "3/3 variants 140 g (named)", {"weights_bound", "weights_unbound"}),   # paid: its 3 variants
    ("10941377559", "2/2 variants 138 g (named)", {"weights_unbound"}),       # was "stated 55, 83 g: none bound"
])
def test_a_summed_set_leaves_the_binding_notes(pid, note, gone):
    """The notes match the values (2026-12-10, the Sculptural 100 review, round 2): a variant whose set's parts were
    summed leaves weights_bound / weights_unbound, set_parts_sum says how many and what."""
    p = _choux_real(pid, paid=pid == "5178881915")
    notes = {n["code"]: n["detail"] for n in p["notes"]}
    assert notes["set_parts_sum"] == note
    assert not gone & set(notes)


def test_summed_notes_count_only_the_variants_not_summed():
    """One variant of three summed: weights_bound counts the other two (of 3), weights_unbound none; a binding to
    none keeps its note while a variant is not summed, and goes when every one is."""
    summed = {"package": {"product_weight_g": {"parts": {"piece_from": "parts_sum", "piece_g": 125,
                                                         "picked_by": "named"}}}}
    plain = {"package": {"product_weight_g": {}}}
    binding = [{"g": 45.0, "by": "typed_label"}, {"g": 65.0, "by": "typed_label"}, {"g": None, "by": "unbound"}]
    notes = transform._binding_notes(binding, "45, 65")
    assert [n["code"] for n in notes] == ["weights_bound", "weights_unbound"]
    got = transform._summed_notes({"variants": [plain, plain, summed]}, binding, "45, 65", notes)
    assert got == [{"code": "weights_bound", "detail": "2/3 variants: 45 x1 typed_label, 65 x1 typed_label"},
                   {"code": "set_parts_sum", "detail": "1/3 variants 125 g (named)"}]
    none = [{"code": "weights_unbound", "detail": "stated 45, 65 g: none bound to a variant"}]
    assert transform._summed_notes({"variants": [plain, summed]}, None, "45, 65", none)[0] == none[0]
    assert transform._summed_notes({"variants": [summed, summed]}, None, "45, 65", none) == [
        {"code": "set_parts_sum", "detail": "2/2 variants 125 g (named)"}]
    assert transform._summed_notes({"variants": [plain, plain]}, binding[:2], "45, 65", notes) == notes   # none


def test_a_set_whose_parts_the_page_does_not_all_weigh_or_no_set_sums_nothing():
    """Negatives (2026-12-10, round 2): 비현 10940773692 sells the santa or the snowman alone (its OCR read the
    snowman's "83g" as "839": one part, no table; a set of two would still be no listing's "+"), Yeseoldam
    11048116656's set holds a plaster stand sized and not weighed and a 14 g campfire: the 250 / 400 g default."""
    for pid in ("10940773692", "11048116656"):
        p = _choux_real(pid)
        assert all((v["package"]["product_weight_g"].get("parts") or {}).get("piece_from") != "parts_sum"
                   for v in p["product"]["variants"]), pid
        assert "set_parts_sum" not in {n["code"] for n in p["notes"]}
    table = [{"name": "산타 캔들", "g": 55.0, "quote": ""}, {"name": "눈사람 캔들", "g": 83.0, "quote": ""}]
    found = {"tables": [table], "each": []}
    assert transform._parts_sum("", "[비현] 눈사람 캔들/ 산타 캔들", "눈사람", ["산타(화이트)", "눈사람"], [], found) \
        is None                                                     # one figure a variant: no "+", no seller's set
    assert transform._parts_sum("seller_set", "캔들 2종 세트", "", [""], [], found)[0] == 138      # its count
    three = {"tables": [[*table, {"name": "모닥불", "g": 24.0, "quote": ""}]], "each": []}
    assert transform._parts_sum("seller_set", "캔들 2종 세트", "", [""], [], three) is None     # 2종 is not 3
    assert transform._parts_sum("seller_set", "캔들 세트", "", [""], [], three)[0] == 162       # counts none


@pytest.mark.parametrize("text, counted", [
    ("구성\n오브제캔들 3종(큐브, 오각뿔, 계단) + 빈티지 영문 페이퍼 2장 + 상자포장 + 쇼핑백", True),   # 6708429357
    ("구성 : 캔들 2종(산타, 눈사람) + 쇼핑백", True),
    ("구성\n오브제캔들 3종(큐브, 오각뿔) + 쇼핑백", False),          # three counted, two named
    ("구성\n오브제캔들 3종(큐브, 오각뿔, 계단) 중 택1", False),       # one to pick
    ("오브제캔들 3종(큐브, 오각뿔, 계단)", False),                     # no contents word
    ("구성\n향 3종(블랑쉬, 라튤립, 웜코튼) + 캔들 1개", False),        # three scents, no candle counted
    ("선물세트로 구성한 제품도 있습니다\n구성 / 오브제캔들 3종(큐브, 오각뿔, 계단)", False),   # another listing's
    # round 2: boilerplate that names no other listing keeps the contents line below it (10013800474, 4826013542,
    # 11555226632)
    ("소중한 반려동물들과 함께 사용할 수 있는 제품도 있죠.\n구성 / 오브제캔들 3종(큐브, 오각뿔, 계단)", True),
    ("캔들을 함께 구매 시 기본상자 안에 캔들을 넣어 배송됩니다.\n구성 / 오브제캔들 3종(큐브, 오각뿔, 계단)", True),
    ("럭키캔들과 함께 구매하실 경우 코스터 10% 할인\n구성 / 오브제캔들 3종(큐브, 오각뿔, 계단)", True),
    ("함께 구매하면 좋은 상품\n구성 / 오브제캔들 3종(큐브, 오각뿔, 계단)", False),
])
def test_a_contents_line_of_n_named_candles_is_a_sellers_set(text, counted):
    """2026-12-10, the Sculptural 100 review, round 2: "N종(a, b, c)" with N >= 2 names in a 구성 line."""
    assert bool(transform._contents_candles(text)) is counted


def test_a_jar_set_is_never_its_parts_sum():
    """Round 2: a jar or container set weighs its wax + its vessels in jar_measures (PACKAGE.md, the sets of named
    parts), never the sum of a wax-only table as the whole set: a container kind, and a seller's set whose words name
    a thick jar (라지자), keep the jar package."""
    for kind, title, lines in (
            ("container", "강아지+미니큐브 세트", ["무게(g)", "• 강아지 ±90", "• 미니큐브 ±35", "소재"]),
            ("seller_set", "르미에 라지자캔들+스몰자캔들 세트", ["무게(g)", "• 라지자캔들 ±570", "• 스몰자캔들 ±70", "소재"])):
        row, ov = _piece(None, kind=kind)
        transform._packed_from_piece(ov, row, title, [""], transform.bands(row.get("plausible"), None), lines)
        pk = ov["variants"][0]["package"]
        assert all(((pk.get(f) or {}).get("parts") or {}).get("piece_from") != "parts_sum" for f in pk), kind


def test_set_match_by_the_exact_name_alone():
    """A one-syllable part ("곰") beside "곰돌이": only the exact name decides (a name inside the piece, the piece
    inside a name and the last word all want two characters)."""
    table = [{"name": "곰", "g": 50.0, "quote": ""}, {"name": "곰돌이", "g": 80.0, "quote": ""}]
    assert transform._set_match("곰", table, "") is table[0]
    assert transform._set_match("곰 캔들", table, "") is table[0]          # 캔들 normalised away
    assert transform._parts_sum("seller_set", "곰+곰돌이 세트", "", [""], [], {"tables": [table], "each": []})[0] == 130


def test_a_stated_weight_above_the_parts_sum_is_kept():
    """_packed_from_piece takes the sum only over a lower or no stated product weight: a set stating 300 g over
    parts of 90 + 35 g keeps its 300 (+ 150 g packing); one stating 100 g takes the 125 g sum."""
    lines = ["무게(g)", "• 강아지 ±90", "• 미니큐브 ±35", "소재"]
    for stated, product, package, how in ((300, 300, 450, "source_stated"), (100, 125, 275, "parts_sum")):
        row, ov = _piece(stated, kind="seller_set")
        transform._packed_from_piece(ov, row, "강아지+미니큐브 세트", [""], transform.bands(row.get("plausible"), None),
                                     lines)
        pk = ov["variants"][0]["package"]
        assert pk["product_weight_g"]["value"]["max"] == product, stated
        assert pk["package_weight_g"]["value"]["max"] == package, stated
        assert pk["package_weight_g"]["parts"]["piece_from"] == how, stated


def test_a_gifts_count_never_divides_the_pieces_weight():
    """_pack_piece_facts: "23gX7" on "(7개입)" is a 23 g piece; a "7개입" after a gift's "+" ("... + 심지 증정
    7개입") counts the gift, so the 161 g stays."""
    row = transform._measures_row("50003353")
    facts = {"product_weights": [{"g": 161.0, "times": 7, "quote": "중량:23gX7개입"}]}
    got = transform._pack_piece_facts(facts, row, "5735 리필용 캔들 (7개입)", {"options_ko": []})
    assert got["product_weights"][0]["g"] == 23
    for title in ("리필용 캔들 + 심지 증정 7개입", "리필용 캔들"):
        assert transform._pack_piece_facts(facts, row, title, {"options_ko": []}) is facts, title
    # round 2: the count must be the pack's: "23gX7" on a 2-pack or a 10-pack keeps its 161 g
    for title, options in (("리필용 캔들 (2개입)", []), ("리필용 캔들", ["10개입"]), ("리필용 캔들", ["2개입"])):
        assert transform._pack_piece_facts(facts, row, title, {"options_ko": options}) is facts, (title, options)
    assert transform._pack_piece_facts(facts, row, "리필용 캔들", {"options_ko": ["7개입"]})["product_weights"][0]["g"] \
        == 23


def test_parts_sum_needs_every_named_candle():
    """A "+" naming a candle the table does not weigh: no sum; an accessory is skipped; two sizes the variant does
    not pick: none."""
    table = [{"name": "강아지", "g": 90.0, "quote": ""}, {"name": "미니큐브", "g": 35.0, "quote": ""}]
    found = {"tables": [table], "each": []}
    assert transform._parts_sum("seller_set", "강아지+트리 세트", "", [""], [], found) is None
    assert transform._parts_sum("seller_set", "강아지+미니큐브+우드코스터 세트", "", [""], [], found)[0] == 125
    sized = {"tables": [[{"name": "트리 소", "g": 45.0, "quote": ""}, {"name": "트리 대", "g": 100.0, "quote": ""},
                         {"name": "곰", "g": 85.0, "quote": ""}]], "each": []}
    assert transform._parts_sum("seller_set", "곰돌이 트리 세트", "레드", [""], ["구성", "곰 + 트리"], sized) is None
    assert transform._parts_sum("seller_set", "트리 세트", "레드", ["레드"], [], sized) is None     # sizes: no sum
    assert transform._parts_sum(None, "큐브 캔들", "", [""], [], found) is None      # no set, no "+": no sum


def test_a_grid_of_designs_gives_each_variant_its_column():
    """Lemier 12172901116 "같이살 개 6종" (2026-12-10, the Sculptural 100 review): a grid "001골든리트리버 /
    002코커스패니얼 / 003비글" over "중량:±44g / 중량:±38g / 중량:±22g" binds each dog its own weight; before, none
    bound and every variant stayed on the 140 g default."""
    p = _choux_real("12172901116", paid=True)
    pks = [v["package"]["product_weight_g"] for v in p["product"]["variants"]]
    assert [v["options_ko"][0] for v in p["product"]["variants"]] == [
        "골든리트리버", "코커스패니얼", "비글", "프렌치불도그", "퍼그", "멍부바"]
    assert [pk["value"]["max"] for pk in pks] == [44, 38, 22, 23, 28, 107]
    assert all(pk["source"] == "description_image" and pk["bound"]["by"] == "same_row" for pk in pks)
    codes = {n["code"] for n in p["notes"]}
    assert "weights_bound" in codes and "weights_unbound" not in codes


def test_a_set_another_listing_sells_makes_no_seller_set():
    """Pepe Mood 4566936876 (2026-12-10, the Sculptural 100 review): one figure per order, its description ends
    "선물세트로 구성한 제품도 있습니다 / (오브제캔들 3p + ...)", the contents of its other listing 4564330932. No
    seller_set kind (it was boxed 400 g, 170x150x100 and placed in Gifts): the row's own box. The set itself stays one."""
    p = _choux_real("4566936876")
    assert "kind" not in p["product"]["attributes"]
    for v in p["product"]["variants"]:
        pk = v["package"]
        assert all((f.get("kind") if isinstance(f, dict) else None) != "seller_set" for f in pk.values())
        assert pk["package_weight_g"]["source"] == "category_default"
        assert pk["package_weight_g"]["central"] == 200
    s = _choux_real("4564330932")
    assert s["product"]["attributes"]["kind"]["value"] == "seller_set"
    assert all(v["package"]["package_weight_g"]["parts"]["kind"] == "seller_set" for v in s["product"]["variants"])


@pytest.mark.parametrize("pid, want, note", [
    # Honey Flamingo: "[SINGLE WICK] / [MULTI WICK]" over "410g / 520g" (both were 140 / 200)
    ("8890681880", {"싱글심지": (410, 470), "멀티심지": (520, 580)},
     "2/2 variants: 410 x1 same_row, 520 x1 row_default"),
    # Pepe Mood: "캔들 중량 (±g)" / "소 : 170" / "중 : 290" / "대 : 385" in the typed text (were 140 / 200)
    ("5142957966", {"소 (7x9cm)": (170, 230), "중 (7x13cm)": (290, 350), "대 (7x16cm)": (385, 445)},
     "3/3 variants: 170 x1 same_row, 290 x1 same_row, 385 x1 same_row"),
    # Siwolhyang: "용량 / 크기" / "소 / 약 75g / 약 3.2*12cm" ... (were 55 / 70)
    ("3869193072", {"소": (75, 90), "중": (125, 140), "대": (135, 150)},
     "45/45 variants: 135 x15 same_row, 125 x15 same_row, 75 x15 same_row"),
    # "Small" over "중량 : 약 50g", "Large" over "중량 : 약 130g"; the colour captions above bind nothing (L was 50)
    ("7579669680", {"S": (50, 110), "L": (130, 190)}, "78/78 variants: 50 x39 typed_label, 130 x39 typed_label"),
])
def test_a_candle_sizes_stated_weight_is_bound_to_each_size(pid, want, note):
    """The real lines (2026-12-10, the Sculptural 100 review), the paid rules (every size kept): each size (or wick)
    its own stated weight; before, the weights went unread or unbound and every variant stayed on a default."""
    p = _choux_real(pid, paid=True)
    got = {}
    for v in p["product"]["variants"]:
        pk = v["package"]
        assert pk["product_weight_g"]["how"] == "stated weight, bound to the variant"
        got.setdefault(v["options_ko"][0], set()).add((pk["product_weight_g"]["value"]["max"],
                                                       pk["package_weight_g"]["value"]["max"]))
    assert got == {k: {w} for k, w in want.items()}
    assert {"code": "weights_bound", "detail": note} in p["notes"]
    assert "weights_unbound" not in {n["code"] for n in p["notes"]}


def test_a_size_list_binds_each_size_from_10_g():
    """5868798497: "용량" / "소 / 약 18g" / "대 / 약 35g": under the old 20 g floor the list was read not at all and
    every variant kept the default; from 10 g (2026-12-12) each size takes its own (소 never takes 대's 35 g)."""
    p = _choux_real("5868798497", paid=True)
    got = {(v["options_ko"][0], v["package"]["product_weight_g"]["value"]["min"]) for v in p["product"]["variants"]}
    assert got == {("소", 18), ("대", 35)}
    assert "weights_bound" in {n["code"] for n in p["notes"]}


# ---- a seller's notice that is a template (2026-12-10, the Sculptural 100 review): AN.J (channel 100242545) writes
# the same "생활화학제품에 관한 법률에 따른 표시사항(중량·용량·매수·크기)" 20g / 100g on every listing ------------------

@pytest.mark.parametrize("pid, stated", [
    ("8079329522", 20),     # a 5.3x5.2x7.5 cm soy cat, three colours; was 20 g + 60 g packing = 80 g
    ("8590981135", 20),     # an 8x8 cm cake, its notice names another product; was 80 g
    ("9359711957", 100),    # a wax tablet; was 100 + 60 = 160 g. Its page's "210g" is a biscuit box in a styled
                            # photo, no weight of the tablet (round 2; test_description_measures)
])
def test_anj_notice_weight_is_a_template(pid, stated):
    p = _choux_real(pid)
    assert p["product"]["variants"]
    for v in p["product"]["variants"]:
        prod, pack = v["package"]["product_weight_g"], v["package"]["package_weight_g"]
        assert prod["source"] == "category_default" and prod["central"] == 140
        assert prod["reason"] == "notice_template"
        assert prod["contradiction"][0]["value"]["max"] == stated
        assert prod["contradiction"][0]["from"] == "notice"
        assert pack["source"] == "category_default" and pack["central"] == 200
        assert "parts" not in pack
    assert "measures_from_images" not in {n["code"] for n in p["notes"]}


def test_a_notice_weight_of_another_seller_stands():
    """101058047 6607234091: the same notice row "20g", its page "3.5cm X 4.8cm/20g": the mini's 20 g and its
    package composed 20 + 30 g, as before."""
    p = _choux_real("6607234091")
    for v in p["product"]["variants"]:
        prod, pack = v["package"]["product_weight_g"], v["package"]["package_weight_g"]
        assert prod["source"] == "source_stated" and prod["from"] == "notice" and prod["value"]["max"] == 20
        assert "reason" not in prod
        assert pack["source"] == transform.COMPOSED and pack["value"]["max"] == 50
        assert pack["parts"]["piece_g"] == 20 and pack["parts"]["packing_g"] == 30


def test_notice_template_keeps_a_description_weight_and_other_channels():
    """Only the notice is dropped: a description's statement of the same seller stays; another channel: unchanged."""
    specs = {"category": {"id": "50003353"}, "name": "캔들"}
    notice = {"value": {"min": 20.0, "max": 20.0}, "source": "source_stated", "from": "notice", "confidence": 4}
    page = {"value": {"min": 210.0, "max": 210.0}, "source": "description_image", "confidence": 3}
    fields = {"product_weight_g": page, "package_weight_g": notice}
    got = transform._notice_template(fields, "chouxcandles:naver:100242545:1", specs, None)
    assert got["product_weight_g"] is page
    assert got["package_weight_g"]["source"] == "category_default"
    assert got["package_weight_g"]["reason"] == "notice_template"
    assert transform._notice_template(fields, "chouxcandles:naver:101058047:1", specs, None) is fields


# ---- a square triple is the jar's own size, a labelled wax its wax (2026-12-10, the Sculptural 100 review):
# M_OBJET.STORY / 모카라공방 (101704338), "사이즈/중량 / 가로*세로*높이 (8 x 8 x 6cm) / 180g (확스중량 100g)" ---------

# The whole candle's weight on the wax's line is the product's (2026-12-10, the Sculptural 100 review, round 2): its
# vessel the whole less the wax, the package the whole + the class's 100 g packing (was the wax + an estimated
# vessel: 205 / 305, 234 / 334, 422 / 522).
@pytest.mark.parametrize("pid, n, weights, sides, wax, piece_from", [
    ("8824386665", 4, (180, 280), (95, 95, 75), 100, "jar_size_line"),    # "180g (확스중량 100g)"
    ("11323404314", 8, (240, 340), (105, 105, 105), 120, "description_image"),  # "240g(용기포함) 왁스중량120g"
    ("11323486384", 8, (470, 570), (105, 105, 95), 250, "description_image"),   # "470g(용기포함)왁스중량250g"
])
def test_mokara_jar_takes_its_stated_triple(pid, n, weights, sides, wax, piece_from):
    p = _choux_real(pid)
    assert len(p["product"]["variants"]) == n
    for v in p["product"]["variants"]:
        pk = v["package"]
        got = lambda f: pk[f]["value"]["max"]
        assert (got("product_weight_g"), got("package_weight_g")) == weights
        assert (got("package_length_mm"), got("package_width_mm"), got("package_height_mm")) == sides
        parts = pk["package_weight_g"]["parts"]
        assert (parts["wax_g"], parts["size_from"], parts["piece_from"]) == (wax, "stated", piece_from)
        assert (parts["whole_g"], parts["vessel_g"], parts["packing_g"]) == (weights[0], weights[0] - wax, 100)
        assert pk["product_weight_g"]["how"] == "the whole candle's stated weight (jar_measures)"   # round 2


def test_a_bare_square_triple_labelled_as_a_size_is_the_jars():
    """M_OBJET.STORY 11751482064 "size/중량 / 다육이_가로*세로*높이 8*8*8 (확스 100g)": the 다육이 jar 8 cm a side (was the
    shape's 59 x 84 mm); the 선인장's own row "선인장_가로*세로*높이 10*10*10 (확스 130)" binds the 선인장 variants only
    (round 2: they took the 다육이's 8 cm jar), and with it the wax it labels, "확스 130" without its unit (2026-12-10:
    they carried the page's 100 g and the shape's 59 x 84 mm jar, 205 / 305 in a 99 x 74 x 74 box): 130 g + its
    vessel, 248 / 348 in a 115 mm cube; the 집들이세트 stays on the default."""
    p = _choux_real("11751482064", paid=True)
    assert len(p["product"]["variants"]) == 20
    got = _weights(p)
    assert set(got) == {(205, 305, None), (248, 348, None), (100, 400, "category_default")}
    assert all(v.startswith("선인장") for v in got[(248, 348, None)]) and len(got[(248, 348, None)]) == 8
    for v in p["product"]["variants"]:
        pk = v["package"]
        if v["options_ko"][0].startswith("다육이"):
            parts = pk["package_weight_g"]["parts"]
            assert (parts["size_from"], parts["diameter_mm"], parts["jar_height_mm"]) == ("stated", 80, 80)
            assert "whole_g" not in parts
            assert [pk[f]["value"]["max"] for f in ("package_length_mm", "package_width_mm", "package_height_mm")] \
                == [95, 95, 95]
        elif v["options_ko"][0].startswith("선인장"):
            parts = pk["package_weight_g"]["parts"]
            assert (parts["wax_g"], parts["size_from"], parts["diameter_mm"], parts["jar_height_mm"]) \
                == (130, "stated", 100, 100)
            assert pk["product_weight_g"]["how"] == "the stated wax + its vessel (jar_measures)"
            assert [pk[f]["value"]["max"] for f in ("package_length_mm", "package_width_mm", "package_height_mm")] \
                == [115, 115, 115]


# ---- an axis of weights and a pack's "23gX7" (2026-12-10, the Sculptural 100 review): real lines and sidecars ------

def test_a_weight_axis_gives_each_jar_its_own_wax():
    """Ein.D 7630803789 (its paid choice, 24 variants): every 100g variant its 100 g wax (205 / 305), every 200g
    one its 200 g (350 / 450), whatever the scent; the "LEMON LAVENDER" caption no longer binds the lavenders."""
    p = _choux_real("7630803789", paid=True)
    got = _weights(p)
    assert set(got) == {(205, 305, None), (350, 450, None)}
    assert all(v.startswith("100g / ") for v in got[(205, 305, None)]) and len(got[(205, 305, None)]) == 12
    assert all(v.startswith("200g / ") for v in got[(350, 450, None)]) and len(got[(350, 450, None)]) == 12
    assert {"code": "weights_bound", "detail": "24/24 variants: 100 x12 option_value, 200 x12 option_value"} \
        in p["notes"]


def test_a_packs_times_count_is_its_piece():
    """Honey Flamingo 8895581188 "(7개입)", "중량:23gX7개입": the 23 g piece, 7 x 23 = 161 g, the package 23 + 60 +
    6 x 23 = 221 g (was 980 / 1040 from the default piece, and 1127 once the regex read 161 x 7 again)."""
    p = _choux_real("8895581188")
    assert _weights(p) == {(161, 221, None): ["Fig", "In the forest", "Morning grass"]}
    for v in p["product"]["variants"]:
        assert v["pack"] == {"count": 7, "from": "title 7개입"}
        assert v["package"]["package_weight_g"]["parts"]["piece_g"] == 23


_SIDES = ("package_length_mm", "package_width_mm", "package_height_mm")


@pytest.mark.parametrize("pid, sides", [
    ("8895581188", (138, 81, 40)),      # the pack of 7's own box: kept whole, not 40 x 7 = 280 mm (was 440 x 130 x 80)
    ("13762507811", (105, 105, 77)),    # was the default 130 x 80 x 80
])
def test_a_box_under_its_package_label_is_every_variants_package(pid, sides):
    """Honey Flamingo "PACKAGE" over "138  x 81  x 40 (mm)" (2026-12-10, the Sculptural 100 review): the package's
    three sides for every variant, from the description image, its weight unchanged."""
    p = _choux_real(pid)
    assert p["product"]["variants"]
    for v in p["product"]["variants"]:
        pk = v["package"]
        assert tuple(pk[f]["value"]["max"] for f in _SIDES) == sides
        assert {(pk[f]["source"], pk[f]["kind"], pk[f]["how"]) for f in _SIDES} == {
            ("description_image", "packed", "stated box size")}
        assert "pack" not in pk["package_length_mm"]
    if pid == "8895581188":
        assert _weights(p) == {(161, 221, None): ["Fig", "In the forest", "Morning grass"]}


def test_a_box_row_read_under_the_doubt_line_is_every_variants_package_at_confidence_3():
    """13762515233 (Blue), the sibling of 13762507811 (Ivory): the same "PACKAGE" / "105 × 105 × 77 (mm)", its box row
    read at 0.895 (under NUMBER_CONF, over BOX_CONF): 105 x 105 x 77 at confidence 3 (was the default 130 x 80 x 80),
    its weights unchanged (220 g, 280 g)."""
    p = _choux_real("13762515233")
    assert p["product"]["variants"]
    for v in p["product"]["variants"]:
        pk = v["package"]
        assert tuple(pk[f]["value"]["max"] for f in _SIDES) == (105, 105, 77)
        assert {(pk[f]["source"], pk[f]["kind"], pk[f]["confidence"]) for f in _SIDES} == {
            ("description_image", "packed", 3)}
        assert (pk["product_weight_g"]["value"]["max"], pk["package_weight_g"]["value"]["max"]) == (220, 280)


def test_a_times_count_without_a_pack_keeps_the_total():
    """12282463203 "도자기함 & 밀랍 캔들 세트", "30g×7개입" and no pack count: the 210 g wax stays (458 / 608)."""
    p = _choux_real("12282463203")
    assert _weights(p) == {(458, 608, None): [""]}
    assert p["product"]["variants"][0]["package"]["product_weight_g"]["parts"]["wax_g"] == 210


# ---- the Gifts pilot review (2026-12-11): a tin named only by its 모델명, a product size over its wax's jar ---------

def test_a_tin_its_model_row_names_and_a_stated_size_under_the_box():
    """PRESH 7738242337 "소이캔들 향초 스몰(60g) 3P세트", 모델명 "PRESH 통조림 캔들 향초 SMALL 3P 세트" (steel tins):
    three 60 g candles in tins, 94 g each (was glass, 147 g each: 441 / 541); its title names no vessel, so the spec
    rows are read. Pepe Mood 11864142184's glass pumpkin box, "사이즈(cm) | 8.5 x 8.5 x 11.5" over "중량(g) | 95g":
    the box at least that size, 130 x 100 x 100, the vessel the glass of that size (was 97 x 73 x 73, 198 / 298)."""
    for pid, weights, sides, vessel, size_from in (
            ("7738242337", (282, 382), (195, 68, 68), ("tin", 34), "shape"),
            ("11864142184", (306, 406), (130, 100, 100), ("glass", 211), "stated_floor")):
        p = _choux_real(pid)
        for v in p["product"]["variants"]:
            pk = v["package"]
            got = lambda f: pk[f]["value"]["max"]
            assert (got("product_weight_g"), got("package_weight_g")) == weights, pid
            assert (got("package_length_mm"), got("package_width_mm"), got("package_height_mm")) == sides, pid
            parts = pk["package_weight_g"]["parts"]
            assert ((parts["vessel"], parts["vessel_g"]), parts["size_from"]) == (vessel, size_from), pid
    pk = _choux_real("11864142184")["product"]["variants"][0]["package"]
    assert pk["package_length_mm"]["confidence"] == 2
    assert pk["package_length_mm"]["how"] == \
        "the jar's shape from its wax, at least the product's stated size + the box's margin"


def test_a_brand_row_names_no_vessel_over_the_titles():
    """Lemier 6310231485 "르미에 홈캔들 365g": its 브랜드 / 제조사 rows "르미에" are no thick jar; the title's 홈캔들 is
    glass (the spec rows are read only when the title and the variant name no vessel)."""
    for v in _choux_real("6310231485")["product"]["variants"]:
        assert v["package"]["package_weight_g"]["parts"]["vessel"] == "glass"


# ---- stated weights and sets (2026-12-11, the Gifts pilot review): real lines and sidecars in candle_collected /
# candle_ocr ------------------------------------------------------------------------------------------------------

def test_a_volume_label_over_its_grams_is_the_pieces_weight():
    """Siwolhyang 11635666303's typed block "용량" over "약 45g" (each label on its own line over its value): the
    rabbit weighs 45 g, packed 105 g (was the figure's 140 / 200 g default)."""
    p = _choux_real("11635666303")
    assert set(_weights(p)) == {(45, 105, None)} and len(p["product"]["variants"]) == 20
    pk = p["product"]["variants"][0]["package"]
    assert pk["package_weight_g"]["parts"]["piece_from"] == "description_image"


@pytest.mark.parametrize("pid, weights", [
    ("12426503876", {(304, 454, "named")}),       # "사이즈/용량 캔들5*5*4.5cm/53g 글라스돔 10*10*9.5cm/251g", one row
    ("12437255725", {(208, 358, "named")}),       # the same seller's "캔들 ... /53g 고블렛잔7*7*11cm/155g"
    ("9430649140", {(260, 410, "every_part")}),   # "Teddy bear candle" ... "Weight. / 140g", "Cube candle" ... 120g
    ("13912888123", {(95, 245, "named")}),        # "크리스마스 트리 캔들 45g / 폭.." + "햄스터 캔들50g 폭 .."
    ("11147543281", {(110, 260, "every_part")}),  # two mini snowmen, "...캔들55g폭5.2cm" each
])
def test_a_sets_stated_parts_are_summed(pid, weights):
    p = _choux_real(pid)
    assert set(_weights(p)) == weights
    assert not [n for n in p["notes"] if n["code"] in ("weights_bound", "weights_unbound")]
    assert [n["code"] for n in p["notes"]].count("set_parts_sum") == 1


def test_a_sets_box_holds_its_largest_stated_part():
    """12426503876's glass dome 10 x 10 x 9.5 cm: the seller's set's 100 mm high box is 110 mm (+ 15 mm), the
    other sides stay the default's 170 x 150."""
    pk = _choux_real("12426503876")["product"]["variants"][0]["package"]
    assert pk["package_height_mm"]["value"]["max"] == 110 and pk["package_height_mm"]["source"] == transform.COMPOSED
    assert [(pk[f]["central"], pk[f]["source"]) for f in ("package_length_mm", "package_width_mm")] == [
        (170, "category_default"), (150, "category_default")]


def test_a_jar_in_a_set_weighs_with_the_sets_other_parts():
    """오제티캔들 11457589242 "럭키참 캐니스터 우드심지 캔들+클로버 캔들 세트": the tin's 90 g wax + its 38 g tin + the
    clover candle's 60 g (was the canister alone, 128 / 278 g in a 75 mm jar's box); the seller's set's box."""
    p = _choux_real("11457589242")
    assert set(_weights(p)) == {(188, 338, "jar_and_parts")}
    pk = p["product"]["variants"][0]["package"]
    parts = pk["package_weight_g"]["parts"]
    assert (parts["wax_g"], parts["vessel_g"], parts["other_parts_g"], parts["vessel"]) == (90, 38, 60, "tin")
    assert [pk[f]["central"] for f in ("package_length_mm", "package_width_mm", "package_height_mm")] == [170, 150, 100]
    assert all(pk[f]["source"] == "category_default" for f in ("package_length_mm", "package_width_mm",
                                                                 "package_height_mm"))


def test_a_gift_packages_stated_box_is_the_package():
    """Honey Flamingo 10899136809 "4.선물패키지" / "고급스러운 선물용 패키지입니다." / "가로22×세로17.5x높이7(cm)": the
    package's sides, as sent (was the seller's set's 170 x 150 x 100 default); the candle's 133 g stays its weight."""
    pk = _choux_real("10899136809")["product"]["variants"][0]["package"]
    assert [pk[f]["value"]["max"] for f in ("package_length_mm", "package_width_mm", "package_height_mm")] == [
        220, 175, 70]
    assert pk["package_length_mm"]["kind"] == "packed" and pk["package_length_mm"]["confidence"] == 4
    assert pk["product_weight_g"]["value"]["max"] == 133


def test_a_jar_set_outside_the_bands_is_read_as_before_the_set_rule(monkeypatch):
    """2026-12-11, the review of the jar-and-parts rule: when the set's sum leaves the row's bands (_jar_set_package
    None) the jar is read as if no parts were found: 오제티캔들 11457589242 is its tin's 90 g wax + 38 g tin from its
    stated piece (128 / 278 g, as before the rule), never the jar part's wax plus the plain packing as "parts_sum"."""
    monkeypatch.setattr(transform, "_jar_set_package", lambda *a, **k: None)
    p = _choux_real("11457589242")
    assert set(_weights(p)) == {(128, 278, None)}
    for v in p["product"]["variants"]:
        parts = v["package"]["package_weight_g"]["parts"]
        assert (parts["wax_g"], parts["vessel_g"], parts["vessel"]) == (90, 38, "tin")
        assert parts["piece_from"] != "parts_sum" and "other_parts_g" not in parts


def _scent(leaf="50003356", kind=None):
    """A Choux Home Scents variant's default package (2026-12-11, table version 46)."""
    row = transform._measures_row(leaf)
    k = next((x for x in row.get("kinds") or [] if x["kind"] == kind), None) if kind else None
    version = package_measures.row_version(transform._measures_table(), row)
    return row, {"variants": [{"options_ko": [], "package": {
        n: package_measures.default_field(row, k, version, n) for n in transform.FIELDS}}]}


def test_a_home_scents_tablet_and_refill_weigh_their_own_grams():
    """2026-12-11 (Home Scents, PIECE_G (2, 1500)): a wax tablet's and a refill's grams are the product's there, never
    a candle's gift (transform._OWN_G_NOT_SCENT); a gift, an oil or a count still are not; the candles unchanged."""
    row, ov = _scent(kind="potpourri")                          # a title's weight raises the default only (as a
    piece_package(ov, row, "[산타마리아노벨라]포푸리 백 300g (리필용)", [""])        # candle's)
    got = ov["variants"][0]["package"]["package_weight_g"]
    assert got["value"]["max"] == 400 and got["parts"]["piece_from"] == "title"      # 300 g + the kind's 100 g
    row, ov = _scent(kind="potpourri")
    piece_package(ov, row, "[산타마리아노벨라]포푸리 백 100g (리필용)", [""])        # under the 150 g default: kept
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"
    row, ov = _scent("50003357", kind="wax_tablet")
    piece_package(ov, row, "AN.J 빈티지 크리스마스 왁스 타블렛 100g", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["value"]["max"] == 140    # 100 g + 40 g
    for title in ("석고방향제 250g 증정", "프래그런스 오일 300g 추가"):
        row, ov = _scent()
        piece_package(ov, row, title, [""])
        assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default", title
    row, ov = _piece()                                           # a candle's tablet stays its gift
    piece_package(ov, row, "트리 캔들 왁스 타블렛 300g", [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"


@pytest.mark.parametrize("leaf, kind, title, piece, made", [
    # one digit of grams (2026-12-11, the review: _OWN_G_SCENT / _PIECE_TIMES_SCENT): a pack's 8 g sachet, a 3 g tag
    ("50002677", "sachet", "PRESH 플라워샵 미니 사쉐 5종 세트 (8gx5개) 옷장 차량용 방향제", 8, 23),       # 11489761520
    ("50003356", "perfume_tag",
     "[선물세트] 르미에 블랙 페이퍼 방향제 포맨 차량용·옷장용 종이 디퓨저 우드앤허브, 3g, 5개", 3, 11),  # 12305565236
    # a pack of tablets: the tablet is the product (_ADD_ON_SCENT), never a candle's gift
    ("50003357", "wax_tablet", "왁스 타블렛 30gx4개", 30, 70),
])
def test_a_home_scents_packs_piece_is_its_own_grams(leaf, kind, title, piece, made):
    """2026-12-11 (Home Scents, PIECE_G (2, 1500)): a multi-pack's piece from its stated grams, one digit too, plus the
    kind's packing (pack_of multiplies it later), not the kind's default piece; the candles' row skips them."""
    row, ov = _scent(leaf, kind=kind)
    piece_package(ov, row, title, [""])
    got = ov["variants"][0]["package"]["package_weight_g"]
    assert (got["parts"]["piece_g"], got["parts"]["piece_from"], got["value"]["max"]) == (piece, "title", made)
    row, ov = _piece()
    piece_package(ov, row, title, [""])
    assert ov["variants"][0]["package"]["package_weight_g"]["source"] == "category_default"


def test_a_one_variant_home_scent_counts_its_titles_bare_pack():
    """The probe's trap (2026-12-11): Lumie 11659514170 '르미에 아이엠퍼퓸택 종이 방향제 2개 ...', one variant
    '아이엠퍼퓸택', is two tags in one carton (pack 2), not one tag a piece; with a second variant the title's 2개 is
    not read."""
    title = "르미에 아이엠퍼퓸택 종이 방향제 2개 실내용 차량용 걸이형 냄새제거 페이퍼 디퓨저"
    row, ov = _scent(kind="perfume_tag")
    ov["variants"][0]["options_ko"] = ["아이엠퍼퓸택"]
    transform._packs(ov, title, "50003356")
    v = ov["variants"][0]
    assert v["pack"] == {"count": 2, "from": "title 2개"} and v["package"]["product_weight_g"]["central"] == 20
    row, ov = _scent(kind="perfume_tag")
    ov["variants"] = [{**ov["variants"][0], "options_ko": [name]} for name in ("아이엠퍼퓸택", "블랙체리")]
    transform._packs(ov, title, "50003356")
    assert not any(v.get("pack") for v in ov["variants"])


def test_a_home_scents_pack_is_multiplied_up_to_the_rows_own_max():
    """2026-12-11: _packs reads the row's `pack.max` (24 on the home-scent rows, PACK_MAX 10 elsewhere): a 15-pack of
    18 g sachets is fifteen in one carton, no multi_pack_large; a 25-pack keeps one piece's package, noted over 24."""
    row, ov = _scent(kind="sachet")
    notes = transform._packs(ov, "사쉐방향제 샤쉐방향제 18g x 15P 샤쉐 옷장디퓨저", "50003356")
    v = ov["variants"][0]
    assert v["pack"]["count"] == 15 and [n["code"] for n in notes] == ["multi_pack"]
    assert v["package"]["product_weight_g"]["central"] == 15 * 15       # the kind's 15 g piece (the probe 2026-12-11)
    row, ov = _scent(kind="sachet")
    notes = transform._packs(ov, "사쉐방향제 18g x 25P 샤쉐", "50003356")
    assert [n["code"] for n in notes] == ["multi_pack", "multi_pack_large"] and "over 24" in notes[1]["detail"]
    assert ov["variants"][0]["package"]["product_weight_g"]["central"] == 15


# ---- the Home Scents pilot of 5 (2026-12-11, job chouxcandles-50003356-20261211T100430Z): the real lines in
# fixtures/candle_collected/, their sidecars in fixtures/candle_ocr/ -----------------------------------------------

@pytest.mark.parametrize("pid, said", [
    # Lemier's reed diffuser + sachet (50003356): spec 구성 "디퓨저, 스틱", notice "디퓨저 500ml & 사쉐 15g"
    ("11697687030", "spec: 구성 디퓨저, 스틱"),
    # Aronica's scented-bead jar (50002677), titled "고체 200g": its images' "제품명 / 아로니카센티드비즈방향제",
    # "제 형 / 에멀션형(젤형)"
    ("12373884160", "image: 제품명 아로니카센티드비즈방향제"),
])
def test_a_home_scent_that_is_a_liquid_or_gel_by_its_rows_is_held(pid, said):
    """2026-12-11, the pilot's review: both were drafted in Home Scents (the owner 2026-12-06: solid only)."""
    p = _choux_real(pid, paid=True)
    assert p["status"] == "held"
    assert {"code": "not_solid", "detail": said} in p["held"]


@pytest.mark.parametrize("pid", ["9455050849", "12697926979"])
def test_a_solid_sachet_naming_a_diffuser_or_ml_g_is_not_held(pid):
    """Raffineur's kraft sachet ("... 종이방향제 사쉐 ... 디퓨저", 용량 "74ml(g)"), Honey Flamingo's heart sachet."""
    assert _choux_real(pid, paid=True)["status"] == "ready"


@pytest.mark.parametrize("spec, notice, image, said", [
    ([], [], ["제 형 / 에멀션형(젤형)"], "image: 제 형 에멀션형(젤형)"),
    ([], [{"label": "표시사항(용도 및 제형)", "value": "실내용, 액체형"}], [], "notice: 표시사항(용도 및 제형) 실내용, 액체형"),
    ([], [{"label": "표시사항(중량·용량·매수·크기)", "value": "디퓨저 500ml & 사쉐 15g"}], [],
     "notice: 표시사항(중량·용량·매수·크기) 디퓨저 500ml & 사쉐 15g"),
    ([], [], ["중량 / 디퓨저500ML/사쉐15G"], "image: 중량 디퓨저500ML/사쉐15G"),
    # a plaster's oil vial beside its solid form: a kit that ships a liquid (the owner 2026-12-11), held
    ([], [], ["제형 / 고체, 오일"], "image: 제형 고체, 오일"),
    # kept: a paper diffuser, a picklist ml(g), the seller's other products in prose
    ([{"label": "구성", "value": "퍼퓸 사쉐, 종이디퓨저 스틱"}], [], [], None),
    ([{"label": "용량", "value": "74ml(g)"}], [], [], None),
    ([], [], ["더 강한 발향을 원하신다면 센티드 디퓨저,스프레이 등"], None),
])
def test_not_solid_reads_labelled_rows_only(spec, notice, image, said):
    assert transform.not_solid(spec, notice, image) == said


# ---- the owner 2026-12-11 ("Убираем из продажи такие товары", the nine withdrawn that day): a kit that ships a
# liquid, a car freshener, dried plant material are not sold (transform.kit_said, plant_said through not_solid) ----

@pytest.mark.parametrize("pid, said", [
    # Toanne's plaster (50003356): a free 5 ml oil vial for every two pieces
    ("9595899408", "a liquid in the kit: 해당제품은 제품 2개당 (한제품당 7,000원이상제품) 5ml 오일 서비스 1개 제공되며,"),
    # Ion's plaster (50003356): "기본 구성 / 장미 방향제 + 5ml리필오일"
    ("4949658506", "a liquid in the kit: 장미 방향제 + 5ml리필오일"),
    # Allure's plasters (50003356): a vent clip and a 5 ml refill oil, "동봉된 리필오일을 뒷면에 뿌려"
    ("12095064312", "a liquid in the kit: 동봉된 리필오일을 뒷면에 뿌려"),
    ("12167547213", "a liquid in the kit: 동봉된 리필오일을 뒷면에 뿌려"),
    # AN.J's cinnamon stick garland (50000968)
    ("4466842492", "dried plant material: title: 벌레퇴치 시나몬스틱 계피 천연방향제 모기기피 가랜드 실내 방향제"),
])
def test_a_home_scent_kit_with_a_liquid_a_car_clip_or_plant_material_is_held(pid, said):
    p = _choux_real(pid, paid=True)
    assert p["status"] == "held" and {"code": "not_solid", "detail": said} in p["held"]


@pytest.mark.parametrize("lines, said", [
    (["구성 : 석고방향제 + 송풍구클립 + 리필오일 5ml"], "a liquid in the kit: 구성 : 석고방향제 + 송풍구클립 + 리필오일 5ml"),
    (["√5ml오일기본 구성으로,"], "a liquid in the kit: √5ml오일기본 구성으로,"),
    (["석고방향제+향오일5m+차량&실내용 클립"], "a liquid in the kit: 석고방향제+향오일5m+차량&실내용 클립"),
    (["동봉된 향 오일을 뿌려 사용합니다."], "a liquid in the kit: 동봉된 향 오일을 뿌려 사용합니다."),
    (["구성 : 석고방향제 + 송풍구클립 (리필오일 미포함)"], "a car freshener: 구성 : 석고방향제 + 송풍구클립 (리필오일 미포함)"),
    (["+차량 클립(방향 가로 세로 상관없이 모두 가능)"], "a car freshener: +차량 클립(방향 가로 세로 상관없이 모두 가능)"),
    # kept: a paid add-on, an oil not included, usage advice (Noo's wax tablets), an ingredient, the sachet's stone,
    # a car named as a place to hang it, a vent named without a clip in the kit
    (["리필오일 5ml (+1,900원)", "[추가구성]", "•5ml리필오일 / •15ml리필오일"], None),
    (["(리필오일 미포함)", "구성 : 주차번호판 + 미끄럼방지 실리콘패드"], None),
    (["- 방향제의 발향력이 약해졌을 경우,남은 향수나 리필 오일 등을"], None),
    (["*향 성분: 라벤더 오일(천연 에센셜오일)", "NOPE / 사쉐스톤이머금고있는오일이"], None),
    (["*A타입(러브럼평펌),차량 헤드레스트에 걸어 풍부한 발향을 경험해보세요."], None),
    (["송풍구가 두껍고 깊은 차종의 경우", "추가구매 -> 송풍구 클립"], None),
])
def test_kit_said_reads_a_liquid_or_a_car_clip_in_the_kit(lines, said):
    assert transform.kit_said(lines) == said


@pytest.mark.parametrize("name, spec, said", [
    ("벌레퇴치 시나몬스틱 계피 천연방향제", [], "dried plant material: title: 벌레퇴치 시나몬스틱 계피 천연방향제"),
    ("벌레퇴치 시나몬 가든 글라스 SET 천연 계피", [], "dried plant material: title: 벌레퇴치 시나몬 가든 글라스 SET 천연 계피"),
    ("글라스 세트", [{"label": "모델명", "value": "시나몬스틱"}], "dried plant material: spec: 시나몬스틱"),
    # kept: a solid piece decorated with dried plants, a cinnamon scent
    ("시나몬스틱 장식 석고방향제", [], None),
    ("드라이플라워 왁스타블렛 시나몬향", [], None),
])
def test_plant_said_reads_the_title_and_the_name_rows(name, spec, said):
    assert transform.plant_said(name, spec, []) == said


# ---- the Home Scents expansion review (2026-12-11): a plaster's refill, an order event, the pack in an option ----

@pytest.mark.parametrize("pid, said", [
    # Yeseoldam's plasters: "구성: 본품+리필" with the images' "향 오일 ... 3~5방울"; "구성: 리필" with "용량: 5ml"
    ("13462037568", "a liquid in the kit: spec: 구성 본품+리필"),
    ("12016934183", "a liquid in the kit: spec: 구성 리필"),
])
def test_a_plasters_refill_in_its_contents_row_is_a_liquid_in_the_kit(pid, said):
    p = _choux_real(pid, paid=True)
    assert p["status"] == "held" and {"code": "not_solid", "detail": said} in p["held"]


@pytest.mark.parametrize("spec, lines, said", [
    ([{"label": "구성", "value": "리필"}, {"label": "용량", "value": "5ml"}], [], "a liquid in the kit: spec: 구성 리필"),
    ([{"label": "구성", "value": "본품+리필"}], ["향 오일은 석고 뒷면에 3~5방울"], "a liquid in the kit: spec: 구성 본품+리필"),
    # kept: a refill without a volume or an oil said, a solid refill, a refill not included
    ([{"label": "구성", "value": "본품+리필"}], ["옷장에 걸어 사용하세요"], None),
    ([{"label": "구성", "value": "리필 사쉐 3개"}, {"label": "용량", "value": "5ml"}], ["오일"], None),
    ([{"label": "구성", "value": "본품 (리필 미포함)"}, {"label": "용량", "value": "5ml"}], [], None),
])
def test_refill_said_reads_the_contents_row(spec, lines, said):
    assert transform.refill_said(spec, [], lines) == said


def test_a_titles_order_event_is_not_a_pack():
    """2026-12-11, AN.J 11003045789 "[4+1]친환경 대용량 면 사쉐": the images say "4개 구매시,1개 무료증정 이벤트"; one unit
    is one sachet at 7,900 KRW, sold as a 5-pack (sets of 15 / 30 / 45 for 3 / 6 / 9 sachets) before."""
    p = _choux_real("11003045789", paid=True)
    assert p["status"] == "ready" and p["product"].get("pack") is None
    assert not p["product"]["title_ko"].startswith("[4+1]")
    assert {"code": "order_event", "detail": "not a pack: 4개 구매시,1개 무료증정"} in p["notes"]
    assert transform.order_event("[4+1] 사쉐", ["4개 구매시, 1개 무료 증정"]) == ("사쉐", "4개 구매시, 1개 무료 증정")
    assert transform.order_event("[1+1] 사쉐", ["1+1 이벤트"]) is None             # a 1+1 the images do not explain
    assert transform.order_event("[4+1] 사쉐", ["2개 구매시 1개 증정"]) is None        # another deal


@pytest.mark.parametrize("pid, name, values", [
    # "(신제품)18gx15P 앤티크로즈" beside "Set of 30": the badge and the title's pack out of the scent
    ("2354838725", "향기", ["앤티크로즈", "체리쥬빌레", "엣플라워마켓", "시더우드"]),
    # "대10p-시더우드", the title "18g 10개 세트"
    ("5123515410", "향선택", ["시더우드", "엣플라워마켓", "앤티크로즈", "체리쥬빌레"]),
])
def test_a_home_scents_values_lose_the_pack_the_title_states(pid, name, values):
    p = _choux_real(pid, paid=True)
    assert [(o["name_ko"], o["values_ko"]) for o in p["product"]["options"]] == [(name, values)]
    assert p["product"]["pack"]["count"] in (10, 15)


def test_an_axis_named_by_its_pack_is_named_from_its_values():
    """Aronica 12669131693: the scent axis "40g 2P세트" went out as an option name beside "Set Size"."""
    p = _choux_real("12669131693", paid=True)
    assert {"code": "option_name_placeholder", "detail": "40g 2P세트"} in p["notes"]
    assert [bool(transform._PACK_AXIS_NAME_RE.match(x)) for x in ["40g 2P세트", "10gx3개", "향기", "색상", "S"]] \
        == [True, True, False, False, False]
    assert transform._without_pack_head(["10개 블랙", "10개 화이트"], "블랙 화이트 세트") is None   # no count in the title


def test_a_home_scent_of_three_options_folds_a_free_one_into_a_text_field(monkeypatch):
    monkeypatch.setattr(transform, "FOLD_ON", True)   # off until the site carries the field (2026-12-11)
    """2026-12-11, the owner ("Давай"): Allure 12095064312 (type 4 x colour 3 x scent 10, every value +0) filled
    Shopify's three options, so it sold one piece as listed, 6 % goods at $109. Its 주차번호판 type is left out first
    (made to order), then the colour (3 values; the type's 3 too, a tie: the later axis) a required text field: 30
    variants, room for the whole ladder (6, 12, 24). Held anyway: its kit ships a refill oil (the test above)."""
    import set_pricing
    from shop_pricing import policy
    p = _choux_real("12095064312", paid=True)
    product = p["product"]
    assert [o["name_ko"] for o in product["options"]] == ["타입", "향"] and len(product["variants"]) == 30
    assert product["personalization"] == [{"label_ko": "컬러", "required": True, "max_length": None,
                                           "placeholder_ko": "베이지 / 버터 / 골드"}]
    assert {"code": "axis_folded_to_text", "detail": "컬러: 베이지 / 버터 / 골드"} in p["notes"]
    v = product["variants"][0]                         # no one colour's Naver variant: the buyer's answer
    assert v["naver_variant_id"] is None and v["folded_ko"] == [{"group": "컬러", "values": ["베이지", "버터", "골드"]}]
    assert {"code": "made_to_order_left_out", "detail": "30 variants: 주차번호판(선첨)"} in p["notes"]
    shop, leaf = policy("chouxcandles"), p["source"]["category_id"]
    sets = set_pricing.expand(product, shop, leaf)
    assert sets["options"][0]["name_ko"] == set_pricing.OPTION
    assert sorted({v["set"]["count"] for v in sets["variants"]}) == [6, 12, 24] and len(sets["variants"]) == 90


def test_a_home_scent_folds_until_the_ladder_fits_and_keeps_every_pair(monkeypatch):
    monkeypatch.setattr(transform, "FOLD_ON", True)   # off until the site carries the field (2026-12-11)
    """Ion 4949658506 (design x scent x ribbon, all +0, random values left out): the design (2 values) folded; 9 x 3
    = 27 variants leave room for three sizes, so the ribbon stays an option. Every scent x ribbon pair kept (no cap
    before the fold)."""
    import set_pricing
    from shop_pricing import policy
    p = _choux_real("4949658506", paid=True)
    product = p["product"]
    assert [o["name_ko"] for o in product["options"]] == ["향 선택", "박스 포장 리본 선택"]
    assert len(product["variants"]) == 27 == len({tuple(v["options_ko"]) for v in product["variants"]})
    assert product["personalization"][-1] == {"label_ko": "디자인 선택", "required": True, "max_length": None,
                                              "placeholder_ko": "블랙리본장미 / 화이트리본장미"}
    sets = set_pricing.expand(product, policy("chouxcandles"), p["source"]["category_id"])
    assert sorted({v["set"]["count"] for v in sets["variants"]}) == [10, 20, 30]


def test_fold_free_options_folds_the_fewest_free_one_and_more_while_the_ladder_does_not_fit():
    """A paid axis never folds; past 33 variants (100 // 3) a second free one goes."""
    def ov(sizes, paid=None):
        import itertools
        opts = [{"name_ko": f"a{k}", "values_ko": [f"v{k}{j}" for j in range(n)]} for k, n in enumerate(sizes)]
        variants = [{"options_ko": list(t), "price_krw": 1000 + (100 * int(t[paid][-1]) if paid is not None else 0),
                     "available": True} for t in itertools.product(*(o["values_ko"] for o in opts))]
        return {"options": opts, "variants": variants}
    one = ov((4, 3, 2))                                      # 24 variants: the 2-value axis, then 12 fit
    assert [f["label_ko"] for f in transform.fold_free_options(one, 3)] == ["a2"] and len(one["variants"]) == 12
    two = ov((6, 9, 3))                                      # 162 -> 54 (a2) -> 9 (a0)
    assert [f["label_ko"] for f in transform.fold_free_options(two, 3)] == ["a2", "a0"]
    assert [o["name_ko"] for o in two["options"]] == ["a1"]
    paid = ov((4, 3, 2), paid=2)                             # a2 priced: a1 (3 values) goes
    assert [f["label_ko"] for f in transform.fold_free_options(paid, 3)] == ["a1"]
    flat = ov((4, 3))                                        # two options: nothing to fold
    assert transform.fold_free_options(flat, 3) == [] and len(flat["variants"]) == 12


def test_a_folded_placeholder_stays_within_the_translation_limit_and_lists_what_is_on_sale():
    """The code review 2026-12-11: Ion 5200183412's six ribbon bears joined were 53 Korean characters, about 110 in
    English, over translate.LIMITS text_placeholder (80): never translated, the product stuck Untranslated. The
    placeholder lists values while within FOLD_PLACEHOLDER_KO, then "외 N종"; a value sold out everywhere is left out;
    a folded variant names no one Naver variant and says what the buyer picks from (folded_ko)."""
    import translate
    bears = ["핑크리본베어", "레드리본베어", "네이비리본베어", "블루리본베어", "연보라리본베어", "블랙리본베어"]
    text = transform._fold_placeholder(bears)
    assert text == "핑크리본베어 / 레드리본베어 / 네이비리본베어 외 3종"
    assert len(text) <= transform.FOLD_PLACEHOLDER_KO and 2 * len(text) <= translate.LIMITS["text_placeholder"]
    assert transform._fold_placeholder(["베이지", "버터", "골드"]) == "베이지 / 버터 / 골드"
    opts = [{"name_ko": "향", "values_ko": [f"s{j}" for j in range(4)]},
            {"name_ko": "타입", "values_ko": ["t0", "t1", "t2"]},
            {"name_ko": "리본", "values_ko": ["r0", "r1"]}]
    variants = [{"options_ko": [a, b, c], "price_krw": 1000, "naver_variant_id": f"{a}{b}{c}",
                 "available": not (c == "r1" or (a, b) == ("s0", "t0") and c == "r0")}
                for a in opts[0]["values_ko"] for b in opts[1]["values_ko"] for c in opts[2]["values_ko"]]
    ov = {"options": opts, "variants": variants}
    fields = transform.fold_free_options(ov, 3)
    assert fields == [{"label_ko": "리본", "required": True, "max_length": None, "placeholder_ko": "r0"}]
    first = ov["variants"][0]
    assert first["naver_variant_id"] is None and first["available"] is False
    assert first["folded_ko"] == [{"group": "리본", "values": ["r0", "r1"]}]       # none on sale: every value named
    assert ov["variants"][1]["folded_ko"] == [{"group": "리본", "values": ["r0"]}]


def test_a_fold_that_cannot_bring_the_variants_down_caps_with_every_value_kept():
    """The code review 2026-12-11: a home scent past 100 variants after the fold (or with nothing to fold, a third
    option gone before it) is capped as any product (_capped, every value kept), never sliced: scent 20 x a priced
    size 6 = 120 keeps all 20 scents and 6 sizes in 100."""
    variants = [{"options_ko": [f"향{a:02d}", f"{b}호"], "price_krw": 1000 + 100 * b, "available": True}
                for a in range(20) for b in range(6)]
    kept = transform._capped_variants(variants, 100)
    assert len(kept) == 100 and {v["options_ko"][0] for v in kept} == {f"향{a:02d}" for a in range(20)}
    assert {v["options_ko"][1] for v in kept} == {f"{b}호" for b in range(6)}
    assert kept == [v for v in variants if v in kept]                          # page order kept
    two = {"options": [{"name_ko": "향", "values_ko": ["a", "b"]}, {"name_ko": "타입", "values_ko": ["x", "y"]}],
           "variants": [{"options_ko": [a, b], "price_krw": 1000, "available": True} for a in "ab" for b in "xy"]}
    assert transform.fold_free_options(two, 3) == []                           # two options left: nothing folds


def test_aronicas_15g_6_is_six_sachets_a_unit():
    """The owner 2026-12-11: Aronica's "15g, 6개" is six sachets a unit (package_measures comma_g): sold by the pack
    of 6, sets of 18, 36 and 54 sachets (three, six and nine packs)."""
    import set_pricing
    from shop_pricing import policy
    p = _choux_real("10759741529", paid=True)
    assert p["status"] == "ready"
    assert [v["pack"] for v in p["product"]["variants"]] == [{"count": 6, "from": "title 15g, 6개"}]
    sets = set_pricing.expand(p["product"], policy("chouxcandles"), p["source"]["category_id"])
    assert [(v["set"]["count"], v["set"]["buy"]) for v in sets["variants"]] == [(18, 3), (36, 6), (54, 9)]


def test_a_sellers_discount_note_leaves_the_option_name():
    """Raffineur 9455050849 "향기 선택 (2개 이상 구매시 할인)" was shown "Scent (Discount on 2+ pcs)": the Naver store's
    multi-buy discount, not ours (2026-12-11)."""
    p = _choux_real("9455050849", paid=True)
    assert [o["name_ko"] for o in p["product"]["options"]] == ["향기 선택"]
    assert transform._axis_name("컬러 (무료배송)") == "컬러"
    assert transform._axis_name("사이즈 (S/M/L)") == "사이즈 (S/M/L)"


def test_a_solid_home_scents_ml_g_row_is_its_weight():
    """Raffineur 9455050849 용량 "74ml(g)" (Naver's picklist unit), its label "중량 | 74g": shown 중량 74g, not
    "Capacity: 74ml(g)" on a zeolite sachet (2026-12-11)."""
    rows = [(r["label_ko"], r["value_ko"]) for r in _choux_real("9455050849", paid=True)["product"]["specs"]]
    assert ("중량", "74g") in rows and not [r for r in rows if r[0] == "용량"]


@pytest.mark.parametrize("pid, sides, source", [
    # "PACKAGE SIZE : 150  x 200 (mm)", its zipper bag: the box (was the sachet row's 130 x 90)
    ("12697926979", (200, 150, 20), "description_image"),
    # "본품 사이즈 | 100  x 140 mm": the default box raised to the sachet + 10 mm wrap, the height the row's
    ("9455050849", (150, 110, 20), transform.COMPOSED),
])
def test_a_flat_home_scents_stated_size_sets_its_box(pid, sides, source):
    """2026-12-11, the Home Scents pilot of 5: two sides read under a size or package word (read_rows two_sides)."""
    for v in _choux_real(pid, paid=True)["product"]["variants"]:
        pk = v["package"]
        got = tuple((pk[f].get("value") or {}).get("max", pk[f].get("central"))
                    for f in ("package_length_mm", "package_width_mm", "package_height_mm"))
        assert got == sides
        assert pk["package_length_mm"]["source"] == source
        assert pk["package_height_mm"]["source"] == "category_default"


# ---- the Home Scents pilot of 30 (2026-12-11, job chouxcandles-50003356-20261211T103850Z): the real lines in
# fixtures/candle_collected/, their sidecars in fixtures/candle_ocr/ -----------------------------------------------

def _sides_of(v):
    pk = v["package"]
    return tuple((pk[f].get("value") or {}).get("max", pk[f].get("central"))
                 for f in ("package_length_mm", "package_width_mm", "package_height_mm"))


def test_a_sellers_pick_badge_leaves_the_option_value():
    """OPTATUM 8719908880 "화이트 선샤인(V's pick)" went out "White Sunshine (V's pick)": a celebrity's endorsement,
    never the scent's name; the order tuple keeps the raw value."""
    p = _choux_real("8719908880", paid=True)
    assert p["product"]["options"][0]["values_ko"] == ["화이트 선샤인", "해피니스 부스터"]
    assert "V's pick" in p["product"]["variants"][0]["source_id"]
    assert transform._without_notes(["S(up추천)", "M(up추천)"]) is None          # a fit advice stays (5611833883)
    assert transform._without_notes(["레드 (MD추천)", "블루 [BEST]"]) == ["레드", "블루"]


def test_a_home_scents_model_name_weighs_the_piece_when_the_title_does_not():
    """OPTATUM 8719908880: 모델명 "옵타움 향기 오브제 선샤인 사쉐 40g", its title no grams: packed as the 30 g default."""
    for v in _choux_real("8719908880", paid=True)["product"]["variants"]:
        pkg = v["package"]["package_weight_g"]
        assert pkg["value"]["max"] == 55 and pkg["parts"]["piece_from"] == "model_name"


@pytest.mark.parametrize("pid, sides, source", [
    # FAQ "1.용량 및 사이즈가 어떻게 되나요?" / "30g/115 x 160(mm)입니다.": the size word on the question's row
    ("12085305882", (170, 125, 20), transform.COMPOSED),
    # "15g | 폭10cm | 높이13cm | 2-3 month": two labelled cells (was the 130 x 90 default, narrower than the sachet)
    ("10187184809", (140, 110, 20), transform.COMPOSED),
    # "PACKAGE SIZE : 125  x 130  x 30 (mm)": the bracketed unit read (was 1300 x 1250 x 300, its height refused)
    ("8895664535", (130, 125, 30), "description_image"),
])
def test_a_home_scents_stated_size_in_other_shapes_sets_its_box(pid, sides, source):
    for v in _choux_real(pid, paid=True)["product"]["variants"]:
        assert _sides_of(v) == sides
        assert v["package"]["package_length_mm"]["source"] == source


def test_a_packs_stated_total_is_its_pieces_weight():
    """PRESH 11489761520 "미니 사쉐 5종 세트 (8gx5개)", notice "8g x 5개입": the server's 40 g (scope set, multiplied)
    was refused above one sachet's 30 g box before _packs counted the pack; the 5 x 15 g default went out."""
    v = _choux_real("11489761520", paid=True)["product"]["variants"][0]
    prod, pkg = v["package"]["product_weight_g"], v["package"]["package_weight_g"]
    assert v["pack"]["count"] == 5
    assert prod["value"]["max"] == 40 and prod["source"] == "source_stated" and "pack_total_per_piece" in prod["flags"]
    assert pkg["value"]["max"] == 55


def test_a_parking_number_plate_variant_is_made_to_order():
    """Allure 12167547213 "주차번호판(선첨)": the plate a paid add-on left out, the buyer's phone number asked in the
    delivery message; the plain 선첨 / 후첨 / 마그넷 kept. Held since the owner's word of 2026-12-11 by its kit's refill
    oil (not_solid), never made_to_order."""
    p = _choux_real("12167547213", paid=True)
    assert [h["code"] for h in p["held"]] == ["not_solid"]
    assert {"code": "made_to_order_left_out", "detail": "8 variants: 주차번호판(선첨)"} in p["notes"]
    assert {v["options_ko"][0] for v in p["product"]["variants"]} == {"선첨", "후첨", "마그넷(후첨)"}


def test_a_free_service_axis_keeps_its_no_choice_rows():
    """Honey Flamingo 10737900440 "스탬핑서비스: 없음 / 있음 (베송메시지에기입해주세요-상세페이지참고)", both +0 KRW: every
    order tuple named the stamping (the 없음 rows dropped as a version axis' are)."""
    p = _choux_real("10737900440", paid=True)
    assert all(v["source_id"].endswith('"없음"]') for v in p["product"]["variants"])
    assert not [f for f in p["product"].get("facts") or [] if f["label_ko"] == "스탬핑서비스"]
    rows = [{"options": [s, x], "price": 9000, "is_available": True} for s in ("A", "B") for x in ("없음", "있음")]
    keep, left, said = transform._drop_no_choice(["향", "스탬핑서비스"], [0, 1], rows)
    assert keep == [0] and [r["options"][1] for r in left] == ["없음", "없음"] and "a free service" in said
    keep, left, _ = transform._drop_no_choice(["버전", "용량"], [0, 1], [{**r, "options": [r["options"][0], r["options"][1]]}
                                                                    for r in rows])
    assert keep == [0, 1] and [r["options"][1] for r in left] == ["있음", "있음"]   # not a service: the version's rule


def test_the_fold_is_off_until_the_site_carries_a_required_field_to_the_cart():
    # 2026-12-11: a required text field shows no add-to-cart (PUBLISH.md), so a folded product could not be bought
    assert transform.FOLD_ON is False


@pytest.mark.parametrize("pid, kind, box", [
    # the Candle Accessories pilots (2026-12-11/12, real lines), each box from the holder's stated size + 15 mm
    # (holder_measures, 2026-12-12): a 16 x 16 x 5.5 cm wreath ("16 x 16 x 5.5cm내경7.5cm"), a 15 cm iron holder
    # whose only taper word is its spec row 형태: 테이퍼 ("지름8cm,높이 15cm,홀지름2.2"), a 7.5 cm mini dish ("약
    # 7.5*7*2cm", not the seller's banner "12 x 22 x 6cm 18 x 23 x 9cm"), a 6 x 6 cm glass taper holder (it sat in
    # the taper kind's 170 x 110 x 100 mm at 380 g), a diameter and a height on two lines, a 3-arm candelabra's width
    # and height (its depth the kind's, its weight the kind's)
    ("12694734470", "wreath", (175, 175, 70, 120, 220)),
    ("11057891986", "taper_holder", (165, 95, 95, 220, 350)),
    ("4887881558", "mini_dish", (90, 85, 35, 60, 130)),
    ("7522073621", "taper_holder", (75, 75, 75, 101, 231)),
    ("5865956020", None, (67, 67, 48, 60, 160)),
    ("7521215778", "taper_holder", (285, 275, 100, 250, 380)),
    # the Candle Accessories 100's review (2026-12-12): rows under a "사이즈 (cm)" header ("지름 9.5 / 높이 1.5", a
    # plate that sat in 130 x 120 x 100 mm at 300 g), a cloche's base, lid and overall height, a flat tray's
    # diameter as its whole footprint (its height the tray's: it sat in 200 x 140 mm)
    ("4788433987", None, (110, 110, 30, 98, 198)),
    ("4341026719", "cloche", (110, 110, 105, 150, 350)),
    ("4789545981", "tray", (120, 120, 30, 109, 189)),
    # the review of the 63 of 24 new sources (2026-12-12): sides by their letters ("(W) 15 (L) 15 (H) 6cm", a plate
    # that sat in 150 x 130 x 100 mm), a tray's pair as its two sides and a cross-sell's sizes left out, an acrylic
    # plate's "18.5cm X 16.5cm" (it was boxed 200 x 200 x 180 mm), a coaster no longer an incense holder, a glass
    # plate's diameter as its footprint (the ceramic holder's 100 mm height before), a round glass cup's 너비
    ("8868987945", "plate", (165, 165, 75, 260, 390)),
    ("9403605734", "tray", (265, 175, 30, 263, 343)),
    ("6364454499", "coaster", (200, 180, 20, 96, 126)),
    ("6284248255", "coaster", (195, 180, 20, 95, 125)),
    ("5435188093", "plate", (165, 165, 45, 250, 380)),
    ("5152737142", None, (73, 73, 68, 83, 183)),
])
def test_a_candle_accessorys_box_is_its_stated_size(pid, kind, box):
    from shop_pricing import package_number
    p = _choux_real(pid, paid=True)
    assert p["status"] == "ready" and p["source"]["category_id"] == "50003354"
    for v in p["product"]["variants"]:
        pk = v["package"]
        # a weight the seller states (8868987945's "260g") carries no kind
        assert pk["package_length_mm"].get("kind") == kind
        assert pk["package_weight_g"].get("kind") in (kind, None)
        assert tuple(package_number(pk[f]) for f in ("package_length_mm", "package_width_mm", "package_height_mm",
                                                      "product_weight_g", "package_weight_g")) == box
        assert pk["package_length_mm"]["source"] == transform.COMPOSED


@pytest.mark.parametrize("pid, boxes", [
    # 6220890543: five designs named over their rows (its 29 cm Long Pillar sat in the taper kind's 170 mm box)
    ("6220890543", {"롱 필라": (305, 75, 75), "숏 테이퍼": (105, 105, 95), "빅 라운드": (230, 125, 125)}),
    # 5477685387: the OCR's numbered rows, cell by cell; 8 (its OCR row lost the depth) keeps the kind's
    ("5477685387", {"5.별 유리 테이퍼 촛대": (70, 65, 65), "6.튤립 티라이트 글라스 홀더": (85, 85, 80),
                    "12고베 타워 테이퍼 촛대(L)": (210, 83, 83), "8.스퀘어 다크 글라스 테이퍼 촛대": (170, 110, 100)}),
    # the review of the 63 (2026-12-12): plaster trays named over their two footprint sides (the XL oval's OCR lost
    # its 가로: the kind's box); the mushroom holder's own size for the colours no bracket names; "석고트레이 7종",
    # one shape of seven (not a seller's set of seven) named in a "size" block; "종류 / 사이즈(cm)" with numbered
    # rows; a column's "사이즈(cm)" row; a name row over its sizes, bound by the option's first word
    ("9224570494", {"엣지 타원형 석고트레이 L size": (190, 105, 50), "물결 원형 석고트레이 XL size": (200, 195, 50),
                    "물결 타원형 석고트레이 XL size": (230, 160, 50)}),
    ("10563218369", {"투명": (175, 122, 122), "핑크": (175, 115, 115)}),
    ("7528712042", {"타원 / 채색": (195, 110, 31), "하트 / 채색안함": (134, 130, 32), "앤틱-앤틱 / 채색": (145, 145, 35)}),
    ("4761040584", {"A 네츄럴 / 클래식 촛대-라지": (180, 100, 100), "B 브라운 / 공 티라이트-스몰": (100, 100, 90),
                    "A 네츄럴 / A 라인 촛대": (170, 110, 100)}),
    ("5407284996", {"버블 글라스": (110, 100, 100), "2구 유리 촛대": (155, 135, 105)}),
    ("9984426899", {"펌킨-브라운": (180, 120, 105), "테이퍼-핑크": (115, 85, 70)}),
])
def test_a_holders_variants_take_the_size_their_option_names(pid, boxes):
    from shop_pricing import package_number
    p = _choux_real(pid, paid=True)
    got = {" / ".join(v["options_ko"]): tuple(package_number(v["package"][f]) for f in _HOLDER_SIDES)
           for v in p["product"]["variants"]}
    assert {k: got[k] for k in boxes} == boxes


_HOLDER_SIDES = ("package_length_mm", "package_width_mm", "package_height_mm")


def test_a_holders_diameter_alone_never_shrinks_its_box():
    """7522020353, Pepe Mood's 3-size long taper holder: "지름9cm" read, its heights 23 / 17 / 12 cm on OCR rows
    under 0.9 (2026-12-12): its box is not known whole, so the taper kind's 170 x 110 x 100 mm stays (a 105 mm
    footprint would have left the 23 cm L lying in a 105 mm box)."""
    from shop_pricing import package_number
    p = _choux_real("7522020353", paid=True)
    for v in p["product"]["variants"]:
        pk = v["package"]
        assert [package_number(pk[f]) for f in ("package_length_mm", "package_width_mm", "package_height_mm",
                                                 "package_weight_g")] == [170, 110, 100, 380]


def test_a_small_candle_weight_counts_alone_never_beside_a_heavier_one_nor_in_a_set():
    """2026-12-12: from 10 g (PIECE_G), a 10-19 g weight is the product's only when nothing heavier is stated
    beside it, and never a seller's set's (one of its parts)."""
    w = lambda *gs: {"product_weights": [{"g": g, "quote": f"{g}g"} for g in gs]}
    assert [f["g"] for f in transform._small_left(w(10, 50), "tree")["product_weights"]] == [50]
    assert [f["g"] for f in transform._small_left(w(15), "tealight")["product_weights"]] == [15]
    assert transform._small_left(w(15), "seller_set")["product_weights"] == []
    assert [f["g"] for f in transform._small_left(w(16, 73), "seller_set")["product_weights"]] == [73]
    assert [f["g"] for f in transform._small_left(w(45), "taper")["product_weights"]] == [45]


def test_a_set_s_parts_from_its_contents_line():
    """2026-12-12: "캔들 각 약 60g" x the contents line's two candles; a chain in brackets after a head word."""
    found = {"tables": [], "each": [60.0]}
    lines = ["구성", "꼬마 눈사람캔들 + 동글 트리캔들 + 선물박스포장"]
    got = transform._parts_sum("seller_set", "트리캔들 세트", "그린 / 피오니", ["그린 / 피오니"], lines, found)
    assert got and got[0] == 120 and got[2] == "each"
    assert transform._parts_sum("seller_set", "트리캔들 세트", "", [""], ["구성", "트리캔들 + 글라스돔"], found) is None
    assert transform._set_sources("", "", ["구성 : 웨딩캔들 (신랑+신부+박스포장)"]) == [["신랑", "신부", "박스포장"]]
    assert transform._set_sources("", "", ["구성 : 캔들 (대) + 받침"]) == [[": 캔들 (대)", "받침"]]   # unchanged


def test_a_table_of_shapes_binds_each_shape_s_weight_to_its_variant():
    """Siwolhyang 4847281235 (2026-12-12): "무지개 / 약 10.5*5.5*2.5cm / 약 85g" ... over the options 무지개, 계단,
    원형, 사각타원형: each shape its own weight (was the pillar's 450 g default)."""
    p = _choux_real("4847281235", paid=True)
    got = {(v["options_ko"][0], v["package"]["product_weight_g"]["value"]["max"]) for v in p["product"]["variants"]}
    assert got == {("무지개", 85), ("계단", 100), ("원형", 125), ("사각타원형", 195)}


def test_a_4p_set_of_four_weighed_shapes_is_their_sum_whatever_its_colour_name():
    """Siwolhyang 4847292423 (2026-12-12): "기하학 오브제캔들 4p 세트" of the four shapes, 85 + 100 + 125 + 195 g;
    its "세라믹 세트" is a colour, no ceramic vessel."""
    p = _choux_real("4847292423", paid=True)
    assert {v["package"]["product_weight_g"]["value"]["max"] for v in p["product"]["variants"]} == {505}
    assert transform._VESSEL_PART.search("틴케이스캔들") and not transform._VESSEL_PART.search("사각타원형")
