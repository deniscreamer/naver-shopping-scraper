"""The sets a shop makes of one Naver product (set_pricing.py; PRICE.md "Sets"): offline, pure functions.

fixtures/sets/candles.json: six kinds of candle of the owner's scheme (2026-12-04): the titles are real (the probe of
2026-12-03), the packages are assumed until the first candles are collected. `expected`: each set's price, strikethrough
price and parcel. After a deliberate change of the rule:
    UPDATE_GOLDEN=1 .venv/bin/python -m pytest scripts/test_set_pricing.py      (read the diff: R-TEST-5)
"""
import json
import os
from decimal import Decimal

import pytest

import set_pricing as S
import shopify_payload as sp
import sweep
from shop_pricing import CHOUX_HOME_SCENTS, PriceError, policy, pretty, set_rule
from test_publish import _product

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "sets", "candles.json")
LEAF, SHOP = "50003353", policy("chouxcandles")
RULE = set_rule("chouxcandles", LEAF)
with open(PATH, encoding="utf-8") as _f:
    CANDLES = json.load(_f)


def candle(krw=15000, grams=450, box=(120, 110, 110), **more):
    fields = dict(zip(("package_length_mm", "package_width_mm", "package_height_mm", "package_weight_g"), (*box, grams)))
    package = {k: {"central": v, "confidence": 1, "source": "category_default"} for k, v in fields.items()}
    return {"options": [], "delivery": {"fee_type": "PAID", "base_fee": 3000}, "variants": [
        {"sku": "CC-1", "price_krw": krw, "options_ko": [], "available": True, "package": package}], **more}


def sold(product, **kw):
    return [((v.get("set") or {"count": 1})["count"], SHOP.quote(v, product, LEAF).price)
            for v in S.expand(product, SHOP, LEAF, **kw)["variants"]]


@pytest.mark.parametrize("name", list(CANDLES))
def test_the_owners_examples(name):
    c = CANDLES[name]
    product = S.expand(candle(c["krw"], c["grams"], c["box"]), SHOP, LEAF)
    got = []
    for v in product["variants"]:
        q = SHOP.quote(v, product, LEAF)
        got.append({"set": (v.get("set") or {"count": 1})["count"], "price": q.price,
                    "compare_at": (v.get("set") or {}).get("compare_at"), "billable_kg": q.breakdown["box"]["billableKg"]})
    if os.environ.get("UPDATE_GOLDEN"):
        c["expected"] = got
        with open(PATH, "w", encoding="utf-8") as f:
            f.write(json.dumps(CANDLES, ensure_ascii=False, indent=1) + "\n")
    assert got == c["expected"]


@pytest.mark.parametrize("leaf", [LEAF, *CHOUX_HOME_SCENTS, "50003354"])
def test_every_set_earns_and_a_bigger_one_is_cheaper_a_piece(leaf):
    """The owner: no order under 30 USD, also when the parcel is one step of the tariff heavier (9.59 USD at most up
    to 8.5 kg, 10.39 over it). Every Choux leaf sold in sets: candles, home scents (a 50 g sachet too), accessories
    (their goods' floor of 8 %)."""
    for krw in range(3000, 80000, 3500):
        for grams, box in ((50, (100, 70, 10)), (100, (80, 70, 70)), (450, (120, 110, 110)), (1000, (170, 130, 130))):
            try:
                product = S.expand(candle(krw, grams, box), SHOP, leaf)
            except PriceError as e:
                assert "the owner decides" in str(e)
                continue
            each = []
            for v in product["variants"]:
                b = SHOP.quote(v, product, leaf).breakdown
                left = b["priceUsd"] * Decimal("0.97") - Decimal(b["costUsd"]) - Decimal(b["dutyUsd"]) - Decimal(b["gridUsd"])
                assert left >= 30 + Decimal("10.39")
                each.append(b["priceUsd"] / (v.get("set") or {"count": 1})["count"])
            assert each == sorted(each, reverse=True)


@pytest.mark.parametrize("delivery,n,krw", [
    ({"fee_type": "FREE", "base_fee": 0}, 3, 0),
    ({"fee_type": "PAID", "base_fee": 3000}, 3, 3000),
    ({"fee_type": "UNIT_QUANTITY_PAID", "base_fee": 3000, "policy_text": "1개마다 부과 / 제주,도서지역 추가 5,000원"}, 3, 9000),
    ({"fee_type": "UNIT_QUANTITY_PAID", "base_fee": 3000, "policy_text": "10개마다 부과"}, 12, 6000),
    ({"fee_type": "CONDITIONAL_FREE", "base_fee": 3000, "policy_text": "50,000원 이상 구매 시 무료 / 제주 추가 3,000원"}, 3, 3000),
    ({"fee_type": "CONDITIONAL_FREE", "base_fee": 3000, "policy_text": "50,000원 이상 구매 시 무료"}, 4, 0),
    ({"fee_type": "CONDITIONAL_FREE", "base_fee": 3000, "policy_text": None}, 9, 3000),
    ({"fee_type": "RANGE_QUANTITY_PAID", "base_fee": 4500,
      "policy_text": "3개~4개 9,000원, 5개 이상 13,500원 / 제주 추가 4,000원"}, 6, 13500),
    ({"fee_type": "RANGE_QUANTITY_PAID", "base_fee": 4500, "policy_text": "3개~4개 9,000원, 5개 이상 13,500원"}, 2, 4500),
    (None, 3, 0),
])
def test_the_delivery_in_korea_of_a_set(delivery, n, krw):
    assert S.korea_krw(delivery, 15000 * n, n) == krw


def test_the_carton_is_the_smallest_arrangement():
    box = S.carton(candle()["variants"][0]["package"], 6, RULE)
    assert [box[f]["central"] for f in S.SIDES] == [380, 260, 150] and box["package_weight_g"]["central"] == 2850


def test_the_sellers_limits_and_what_is_sold_as_listed():
    assert [n for n, _ in sold(candle())] == [3, 6, 9]
    assert [n for n, _ in sold(candle(buy_max=7))] == [3, 6]
    few = candle()
    few["variants"][0]["stock"] = 2
    assert [n for n, _ in sold(few)] == [2]                             # a smaller ladder, its sizes over the stock out
    for listed in (candle(30000, sizes={"values": []}), candle(30000, addons=[{"required": True}]),
                   candle(30000, options=[{"name_ko": x, "values_ko": ["a"]} for x in "abc"])):
        assert S.expand(listed, SHOP, LEAF)["options"] == listed["options"] and [n for n, _ in sold(listed)] == [1]


def packed(count, krw=30000, grams=900, box=(240, 120, 110), singles=0):
    product = candle(krw, grams, box)
    product["variants"][0]["pack"] = {"count": count, "from": "title 1+1"}
    for i in range(singles):                         # the seller's single pieces beside the pack
        product["variants"].append({**candle(krw // count + 2000)["variants"][0], "sku": f"CC-S{i}"})
    return product


def test_a_sellers_pack_is_sold_in_whole_packs():
    """The owner, 2026-12-09: "2개 уже не заюзаешь 3/6/9 ... значит 2/4/6": a 2-pack (570g 2개, 1+1) sells 2, 4 or 6
    pieces, one, two or three packs bought; a 3-pack (1+1+1, 630gX3개) 3, 6 or 9."""
    sets = S.expand(packed(2), SHOP, LEAF)
    assert [v["set"]["count"] for v in sets["variants"]] == [2, 4, 6]
    assert [(v["set"]["pack"], v["set"]["buy"], v["price_krw"]) for v in sets["variants"]] == [
        (2, 1, 30000), (2, 2, 60000), (2, 3, 90000)]
    assert sets["options"][0]["values_ko"] == ["Set of 2", "Set of 4", "Set of 6"]
    assert all(n % 3 == 0 for n, _ in sold(packed(3, 40000, 1300, (240, 240, 110))))
    assert S.ladders(RULE, 2)[:2] == [(6, 12, 18), (4, 8, 12)] and (3, 6, 9) not in S.ladders(RULE, 2)
    assert S.ladders(RULE, 5) == [(5, 10, 15), (5, 10), (10, 20, 30), (15, 30, 45), (20, 40, 60)]   # its own, then
                                                                    # its larger ones (a cheap pack, 2026-12-11)
    heavy = packed(6, 90000, 3600, (300, 250, 120))                # a six-pack over the limits: one pack, as listed
    assert S.sizes(heavy, SHOP, RULE, LEAF) == (6,) and "set" not in S.expand(heavy, SHOP, LEAF)["variants"][0]


def test_a_pack_beside_single_pieces_leaves_the_sets_to_the_singles():
    """4826013542 (2026-12-09): "460g", "570g" and "460g 2개" side by side; our sets of the 460 g single are the same
    jars, so the 2-pack is left out and the singles sell 3, 6, 9 (or the ladder that fits)."""
    sets = S.expand(packed(2, singles=2), SHOP, LEAF)
    assert {v["sku"].rsplit("-S", 1)[0] for v in sets["variants"]} == {"CC-S0", "CC-S1"}
    assert all("pack" not in v["set"] for v in sets["variants"])


def test_a_published_product_keeps_its_sizes_until_a_limit_is_passed_by_a_tenth():
    assert [n for n, _ in sold(candle(19000))] == [2, 4, 6]
    assert [n for n, _ in sold(candle(19000), keep=[3, 6, 9])] == [3, 6, 9]
    assert [n for n, _ in sold(candle(40000), keep=[3, 6, 9])] != [3, 6, 9]


def test_a_low_stock_takes_the_bigger_sets_off_only_until_it_is_back():
    def stocked(n):
        product = candle()
        product["variants"][0]["stock"] = n
        return product
    assert [n for n, _ in sold(stocked(5), keep=[3, 6, 9])] == [3]
    assert [n for n, _ in sold(stocked(18), keep=[3])] == [3, 6, 9]
    for left in (0, 2):                                     # under the smallest set: the sets stay, unavailable
        variants = S.expand(stocked(left), SHOP, LEAF, [3, 6, 9])["variants"]
        assert [v["set"]["count"] for v in variants] == [3, 6, 9] and not any(v["available"] for v in variants)


def test_the_transform_keeps_the_limits_only_where_sets_are_sold(monkeypatch):
    import transform
    from transform_shops import rules_for
    with open(os.path.join(os.path.dirname(PATH), "..", "collected", "11034385408.json"), encoding="utf-8") as f:
        line = json.load(f)
    line["specs"]["options"]["purchase_limit"] = 5
    plain = transform.prepare(line, rules_for("fairwardgolf"), "r", 1)["product"]
    monkeypatch.setattr(transform, "set_rule", lambda shop, category: RULE)
    product = transform.prepare(line, rules_for("fairwardgolf"), "r", 1)["product"]
    assert product["buy_max"] == 5 and all(v["stock"] == 18 for v in product["variants"])
    assert "buy_max" not in plain and "stock" not in plain["variants"][0]


def test_home_scents_and_accessories_have_their_own_ladders_beside_the_candles():
    """The owner, 2026-12-06: home scents start at 10/20/30; accessories (2026-12-11) take the candles' ladders."""
    sachet = candle(3000, 50, (100, 70, 10))
    assert [n for n, _ in sold(sachet)] == [6, 12, 18]
    scents = [(n, p) for n, p in (((v.get("set") or {"count": 1})["count"], SHOP.quote(v, x, "50003356").price)
                                  for x in [S.expand(sachet, SHOP, "50003356")] for v in x["variants"])]
    assert [n for n, _ in scents] == [10, 20, 30]
    tablets = S.expand(candle(7000, 150, (90, 90, 25)), SHOP, "50003357")
    assert [v["set"]["count"] for v in tablets["variants"]] == [6, 12, 24]
    # accessories: the candles' ladders and no floor (the owner 2026-12-11): a 3,000 KRW glass tealight holder
    # sells in fours, a 26,500 KRW ceramic one in twos; a $6 holder is no longer held
    tealight = S.expand(candle(3000, 300, (130, 120, 100)), SHOP, "50003354")
    assert [v["set"]["count"] for v in tealight["variants"]] == [4, 8, 12]
    ceramic = S.expand(candle(26500, 450, (150, 130, 80)), SHOP, "50003354")
    assert [v["set"]["count"] for v in ceramic["variants"]] == [2, 4, 6]        # $179 / $254 / $334
    assert S.expand(candle(6000, 300, (100, 100, 100)), SHOP, "50003354")["variants"]
    assert set_rule("chouxcandles", "50003354").min_goods_share == 0
    dear = S.expand(candle(150000, 1500, (250, 200, 200)), SHOP, "50003354")
    assert [v.get("set") for v in dear["variants"]] == [None]                  # $185 for one is passed: as listed
    assert set_rule("chouxcandles", "50003356") is set_rule("chouxcandles", "50000968")
    assert set_rule("chouxcandles", "50014980") is None and RULE.ladders[0] == (6, 12, 18)


def test_goods_too_small_a_part_of_the_price_wait_for_the_owner():
    with pytest.raises(PriceError, match="the owner decides"):
        S.expand(candle(3000, 1600, (200, 150, 150)), SHOP, "50003356")


def test_a_cheap_candle_is_sold_however_small_its_share():
    # the owner, 2026-12-07: cheap mini candles are sold, whatever they cost the customer delivered
    assert S.expand(candle(3000, 1600, (200, 150, 150)), SHOP, LEAF)["variants"]


def test_the_strikethrough_is_the_cheapest_way_to_buy_as_many():
    assert S.cheapest(12, {4: 159, 8: 214}) == 373 and S.cheapest(5, {2: 100}) is None


def test_a_shop_or_category_without_sets_is_untouched():
    product = candle()
    assert S.expand(product, policy("fairwardgolf"), LEAF) is product
    assert S.expand(product, SHOP, "50002788") is product and S.expand(product, policy("skinsli"), LEAF) is product
    assert pretty(Decimal("164.2")) == 169 and pretty(Decimal("160.2"), (4, 9)) == 164
    assert "sets" not in policy("fairwardgolf").describe("50002788") and SHOP.describe(LEAF)["sets"]["ladders"]


def _payload(**kw):
    prepared, translated, placement = _product(**kw)[:3]
    key = "chouxcandles:naver:100:555"
    prepared = {**prepared, "key": key, "source": {**prepared["source"], "category_id": LEAF}}
    unit = candle(9000, 250, (90, 90, 90))["variants"][0]
    prepared["product"] = {**prepared["product"], "delivery": {"fee_type": "PAID", "base_fee": 3000}, "variants": [
        {**v, "price_krw": 9000, "package": unit["package"]} for v in prepared["product"]["variants"]]}
    return sp.product_input(prepared, {**translated, "key": key}, placement, SHOP, "L", [], description_html="<p>Text.</p>")


def test_a_pack_in_the_payload_says_how_many_packs_to_buy():
    prepared, translated, placement = _product(extras=False, available=(True,))[:3]
    key = "chouxcandles:naver:100:556"
    prepared = {**prepared, "key": key, "source": {**prepared["source"], "category_id": LEAF}}
    unit = candle(18000, 500, (180, 90, 90))["variants"][0]
    prepared["product"] = {**prepared["product"], "delivery": {"fee_type": "PAID", "base_fee": 3000}, "variants": [
        {**v, "price_krw": 18000, "package": unit["package"], "pack": {"count": 2, "from": "title 1+1"}}
        for v in prepared["product"]["variants"]]}
    out = sp.product_input(prepared, {**translated, "key": key}, placement, SHOP, "L", [], description_html="<p>T.</p>")
    sources = [json.loads(m["value"]) for v in out["variants"] for m in v["metafields"] if m["key"] == "source"]
    assert sources and all(s["setPack"] == 2 and s["setCount"] == 2 * s["setBuy"] for s in sources)


def test_the_store_gets_the_sets_and_the_warehouse_what_to_buy():
    out = _payload(extras=False)
    assert out["productOptions"][0] == {"name": "Set Size", "values": [{"name": f"Set of {n}"} for n in (4, 8, 12)]}
    assert [o["name"] for o in out["productOptions"]] == ["Set Size", "Color", "Number"]
    assert len(out["variants"]) == 6 and len({v["sku"] for v in out["variants"]}) == 6
    small, large = out["variants"][0], out["variants"][4]
    assert small["sku"].endswith("-S4") and small["compareAtPrice"] is None
    assert float(large["compareAtPrice"]) > float(large["price"]) > float(small["price"])
    source = json.loads(large["metafields"][0]["value"])
    assert (source["setCount"], source["unitPriceKrw"], source["priceKrw"]) == (12, 9000, 108000)
    assert source["optionsKo"] == ["빨강", "1번"]                                          # the seller's own, no "Set of"
    # the page's SEO title is the title the page shows, its sets whole (2026-12-11: AN.J 11003045789's said "5-Pack")
    assert out["title"].endswith(", Set of 4, 8 or 12") and out["seo"]["title"] == out["title"]
    assert out["descriptionHtml"] == "<p>You receive 4, 8 or 12 pieces, as you choose under Set Size.</p><p>Text.</p>"
    assert S.sizes_of(out) == [4, 8, 12]
    assert sweep.text_of(out["descriptionHtml"]) == ["Text."]             # sweep judges the model's text alone


def test_a_sellers_own_set_is_counted_in_sets():
    """2026-12-07, the Christmas pilot of 30: 5958752195, a 4-piece gift set sold 2, 4 or 6, read "2, 4 or 6 pieces"."""
    assert S.note_html((2, 4, 6), seller_set=True) == ("<p>You receive 2, 4 or 6 of the sets described below, as you "
                                                       "choose under Set Size.</p>")
    assert sweep.text_of(S.note_html((2, 4), seller_set=True) + "<p>Text.</p>") == ["Text."]
    assert S.note_html((), seller_set=True) == ""
    assert S.note_html((2,), seller_set=True) == "<p>You receive 2 of the sets described below.</p>"   # 6010077500
    assert sweep.text_of(S.note_html((6,)) + "<p>Text.</p>") == ["Text."]


def test_a_sellers_own_set_is_sold_as_n_sets():
    """The owner 2026-12-08: Siwolhyang 6010077500 "... Candle Set, Set of 2" read as one set of two candles; a seller's
    set is counted in sets in the title and the option, a single set stays "Single"."""
    assert S.title("Christmas Tree and Snowman Candle Set", (2,), True) == "Christmas Tree and Snowman Candle Set, 2 Sets"
    assert S.title("Teddy Bear & Yarn Candle Set of 2", (2, 4, 6), True) == \
        "Teddy Bear & Yarn Candle 2-Piece Set, 2, 4 or 6 Sets"
    assert S.title("Candle Gift Set", (1, 2, 3), True) == "Candle Gift Set"
    product = candle(15000, 200, (130, 80, 80), attributes={"kind": {"value": "seller_set"}})
    sold_as = S.expand(product, SHOP, LEAF)
    names = sold_as["options"][0]["values_ko"]
    assert names and all(n == "Single" or n.endswith(" Sets") for n in names), names
    assert [v["options_ko"][0] for v in sold_as["variants"]] == names
    plain = S.expand(candle(15000, 200, (130, 80, 80)), SHOP, LEAF)["options"][0]["values_ko"]
    assert [n.replace("Set of ", "") for n in plain] == [n.replace(" Sets", "") for n in names]


def test_a_product_without_options_sells_the_set_size_alone():
    out = _payload(options=False, available=(True,), extras=False)
    assert [o["name"] for o in out["productOptions"]] == ["Set Size"] and len(out["variants"]) == 3
    assert json.loads(out["variants"][0]["metafields"][0]["value"])["optionsKo"] == []


def test_each_set_keeps_the_piece_it_was_made_from():
    """The owner, 2026-12-06: the piece's weight and box are the source; the set's carton is computed from them and
    the piece travels with the set, so a new ladder or a corrected piece is priced again from it."""
    product = candle(15000, 200, (130, 80, 80))
    piece = product["variants"][0]["package"]
    sets = [v for v in S.expand(product, SHOP, LEAF)["variants"] if v.get("set")]
    assert sets and all(v["set"]["unit_package"] == piece for v in sets)
    for v in sets:
        assert v["package"]["package_weight_g"]["central"] == 200 * v["set"]["count"] + RULE.carton_g
        assert S.carton(v["set"]["unit_package"], v["set"]["count"], RULE) == v["package"]


def test_a_sellers_own_set_count_reads_n_piece_set_before_ours():
    """2026-12-07, the full Christmas job: "... Candle Set of 2, Set of 2, 4 or 6" (12687102807)."""
    assert S.title("Pepe Mood Christmas Tree Candle Set of 2", (2, 4, 6)) == \
        "Pepe Mood Christmas Tree Candle 2-Piece Set, Set of 2, 4 or 6"
    assert S.title("Pepe Mood Christmas Tree Candle Set of 2", (1,)) == "Pepe Mood Christmas Tree Candle Set of 2"
    assert S.title("Pepe Mood Christmas Tree Candle", (3, 6, 9)) == "Pepe Mood Christmas Tree Candle, Set of 3, 6 or 9"


def test_many_free_choices_take_the_ladders_first_sizes_every_choice_kept():
    """2026-12-08 (transform.free_choice_rows): Siwolhyang 4801251021, 19 colours x 5 scents = 95 variants, keeps
    them all with one set size; 40 (7577680705) with two; 25 with the whole ladder; never over Shopify's 100."""
    for n, sizes in ((95, 1), (40, 2), (25, 3)):
        product = candle(9000, 120, (60, 60, 120))
        product["variants"] = [{**product["variants"][0], "sku": f"CC-{i}", "options_ko": [str(i)]} for i in range(n)]
        chosen = S.sizes(product, SHOP, RULE, LEAF)
        assert len(chosen) == sizes and chosen != (1,), (n, chosen)
        assert len(S.expand(product, SHOP, LEAF)["variants"]) == n * sizes <= S.SHOPIFY_VARIANTS


def test_many_free_choices_cut_the_ladder_the_product_gets_whole():
    """The code review 2026-12-08: the ladder was cut before the fit check, so (4,8,12) failing on 12 alone came
    before (2,4,6) and a heavy candle lost its Single; now the ladder of one variant, its first sizes."""
    for price, grams, box in ((15000, 1500, (120, 110, 110)), (3000, 100, (150, 150, 150))):
        product = candle(price, grams, box)
        whole = S.sizes(product, SHOP, RULE, LEAF)
        for n, room in ((40, 2), (95, 1)):
            many = {**product, "variants": [{**product["variants"][0], "sku": f"CC-{i}", "options_ko": [str(i)]}
                                            for i in range(n)]}
            assert S.sizes(many, SHOP, RULE, LEAF) == whole[:room], (price, n, whole)


def test_the_order_record_names_the_sellers_free_choice():
    """The owner picks the free scent / colour on Naver beside the variant: simpleKo, as the seller writes it."""
    prepared, translated, placement = _product(options=False, available=(True,), extras=False)[:3]
    key = "chouxcandles:naver:100:555"
    prepared = {**prepared, "key": key, "source": {**prepared["source"], "category_id": LEAF}}
    unit = candle(9000, 250, (90, 90, 90))["variants"][0]
    choice = [{"group": "향", "value": "피오니"}]
    prepared["product"] = {**prepared["product"], "delivery": {"fee_type": "PAID", "base_fee": 3000}, "variants": [
        {**v, "price_krw": 9000, "package": unit["package"], "simple_ko": choice}
        for v in prepared["product"]["variants"]]}
    out = sp.product_input(prepared, {**translated, "key": key}, placement, SHOP, "L", [], description_html="<p>T.</p>")
    assert all(json.loads(v["metafields"][0]["value"])["simpleKo"] == choice for v in out["variants"])
    assert "simpleKo" not in json.loads(_payload(extras=False)["variants"][0]["metafields"][0]["value"])


def test_a_packs_weight_written_once_a_piece_is_one_pieces_weight() -> None:
    got = S.title("Pray Light Natural Soy Jar Candles Medium 198 g+198 g 2 pcs", (2, 4, 6), pack=2)
    assert got == "Pray Light Natural Soy Jar Candles Medium 198 g, Set of 2, 4 or 6"


def test_a_pack_of_three_options_is_sold_as_listed() -> None:
    """9380774756 (2026-12-09): a 3-jar pack of three scent choices has no room for Set Size; it had got a fourth
    option and Shopify refused it."""
    p = packed(3)
    p["options"] = [{"name_ko": f"향 선택 0{i}", "values_ko": ["a", "b"]} for i in (1, 2, 3)]
    for v in p["variants"]:
        v["options_ko"] = ["a", "a", "b"]
    got = S.expand(p, SHOP, LEAF)
    assert [o["name_ko"] for o in got["options"]] == ["향 선택 01", "향 선택 02", "향 선택 03"]
    assert all("set" not in v for v in got["variants"])


def test_a_packs_option_value_left_out_with_the_pack() -> None:
    """4826013542 (2026-12-09): the 2-pack's value stayed in the option, no variant used it; Shopify drops it."""
    p = packed(2, singles=1)
    p["options"] = [{"name_ko": "캔들", "values_ko": ["460g 2개", "460g"]}]
    p["variants"][0]["options_ko"], p["variants"][1]["options_ko"] = ["460g 2개"], ["460g"]
    got = S.expand(p, SHOP, LEAF)
    assert got["options"][1]["values_ko"] == ["460g"]


def _mixed(*counts, krw=30000):
    product = packed(counts[0], krw)
    product["variants"][0]["options_ko"] = [f"{counts[0]}개"]
    for i, n in enumerate(counts[1:]):
        product["variants"].append({**product["variants"][0], "sku": f"CC-M{i}", "price_krw": krw * n // counts[0],
                                    "pack": {"count": n, "from": "variant"}, "options_ko": [f"{n}개"]})
    return product


def test_packs_of_several_counts_at_their_lcm_are_sets_with_a_record() -> None:
    """The code review 2026-12-09: a 1+1 and a 1+1+1 at a 6-set were left as listed at three packs' price."""
    got = S.expand(_mixed(2, 3), SHOP, LEAF)
    assert all(v["set"]["buy"] * v["set"]["pack"] == v["set"]["count"] for v in got["variants"])


def test_the_sellers_limit_counts_the_smallest_pack() -> None:
    """The code review 2026-12-09: a 2- and a 4-pack at buy_max 2: no set over 4 pieces (two 2-packs)."""
    p = _mixed(2, 4, krw=12000)
    p["buy_max"] = 2
    assert max(S.sizes(p, SHOP, RULE, LEAF)) <= 4


def test_a_packs_stock_cut_ladder_comes_back_with_the_stock() -> None:
    p = packed(2)
    assert S.sizes(p, SHOP, RULE, LEAF) == (2, 4, 6)
    assert S.sizes(p, SHOP, RULE, LEAF, keep=(2, 4)) == (2, 4, 6)


def test_a_gift_set_keeps_its_noun() -> None:
    assert S.title("Choux Jar Candle Gift Set", (2, 4, 6), pack=2) == "Choux Jar Candle Gift Set, Set of 2, 4 or 6"
    assert S.title("Snowman Candle 2 pcs Set", (2, 4, 6), pack=2) == "Snowman Candle, Set of 2, 4 or 6"


def test_a_pack_of_a_piece_not_sold_single_stays() -> None:
    """The code review 2026-12-09: "460g" beside "570g 2개": the 570 g is sold only in its pack, kept."""
    p = packed(2, singles=1)
    p["variants"][0]["options_ko"], p["variants"][1]["options_ko"] = ["캔들 570g 2개"], ["캔들 460g"]
    assert len(S.units(p)) == 2
    p["variants"][0]["options_ko"] = ["캔들 460g 2개"]
    assert len(S.units(p)) == 1
    p["variants"][0]["options_ko"], p["variants"][1]["options_ko"] = ["2개 세트(빈티지산타+해피홀리데이)"], ["빈티지 산타 단품"]
    assert len(S.units(p)) == 1


def test_a_cheap_packs_ladder_clears_the_goods_share():
    """2026-12-11, the Home Scents pilot of 30: Aronica 10759741529 "... 사쉐 시그니처코튼, 15g, 6개" (7,900 KRW for six
    sachets, 3,000 KRW delivery under 19,900 KRW) took (6, 12, 24) by the price caps alone, then expand held it: one
    pack at $114 is 6.9 % goods (the floor 15 %). The share is one of the ladder's limits: 18, 36 or 54 sachets."""
    leaf = "50002682"
    rule = set_rule("chouxcandles", leaf)
    product = candle(7900, 105, (130, 120, 90))
    product["delivery"] = {"fee_type": "CONDITIONAL_FREE", "base_fee": 3000,
                           "policy_text": "19,900원 이상 구매 시 무료 / 제주 추가 3,000원"}
    product["variants"][0].update(pack={"count": 6, "from": "title 15g, 6개"}, stock=30)
    assert S.sizes(product, SHOP, rule, leaf) == (18, 36, 54)
    sets = S.expand(product, SHOP, leaf)
    assert [(v["set"]["count"], v["set"]["buy"]) for v in sets["variants"]] == [(18, 3), (36, 6), (54, 9)]
    first = sets["variants"][0]
    assert Decimal(first["price_krw"]) / SHOP.krw_per_usd / SHOP.quote(first, sets, leaf).price >= rule.min_goods_share


def test_a_bare_pack_count_after_the_pieces_weight_leaves_the_title():
    """2026-12-11, the Home Scents pilot of 30: PRESH 11489761520 "Mini Scented Sachet 8gx5 5-Pack" went out "... 8gx5,
    Set of 10, 20 or 30", read as ten 5-packs."""
    assert S.title("PRESH Flower Shop Mini Scented Sachet 8gx5 5-Pack", (10, 20, 30), pack=5) == (
        "PRESH Flower Shop Mini Scented Sachet 8g, Set of 10, 20 or 30")
    assert S.title("Sachet 8 g x 5 Lavender", (10, 20, 30), pack=5) == "Sachet 8 g Lavender, Set of 10, 20 or 30"
    assert S.title("Sachet 8gx5cm", (10, 20, 30), pack=5) == "Sachet 8gx5cm, Set of 10, 20 or 30"     # no count
    assert S.title("Sachet 8gx50", (10, 20, 30), pack=5) == "Sachet 8gx50, Set of 10, 20 or 30"


def test_a_seller_set_with_no_kind_attribute_is_counted_in_sets():
    """2026-12-11, the Home Scents pilot of 30: NOO 3464370020 "모란도방향제 Set" (a gift box of two tablets, its
    package kind seller_set; the Home Scents leaves have no kind attribute) read "You receive 1, 2 or 3 pieces"."""
    def product(*kinds, attribute=None):
        return {"attributes": {"kind": {"value": attribute}} if attribute else {},
                "variants": [{"package": {"package_weight_g": {"central": 450, "kind": k}}} for k in kinds]}
    assert S.seller_set(product("seller_set", "seller_set"))
    assert not S.seller_set(product("seller_set", "sachet"))
    assert not S.seller_set(product("seller_set", attribute="container"))     # the attribute decides where there is one
    composed = {"variants": [{"package": {"package_weight_g": {"value": {"max": 470}, "parts": {"kind": "seller_set"}}}}]}
    assert S.seller_set(composed)
    assert S.note_html((1, 2, 3), S.seller_set(composed)) == (
        "<p>You receive 1, 2 or 3 of the sets described below, as you choose under Set Size.</p>")


def test_the_order_record_names_a_folded_options_choices():
    """2026-12-11 (transform.fold_free_options, the code review): a home scent's option folded into the buyer's text
    field names no one Naver variant; foldedKo lists what the buyer picks from, every set size carries it."""
    prepared, translated, placement = _product(options=False, available=(True,), extras=False)[:3]
    key = "chouxcandles:naver:100:557"
    prepared = {**prepared, "key": key, "source": {**prepared["source"], "category_id": LEAF}}
    unit = candle(9000, 250, (90, 90, 90))["variants"][0]
    folded = [{"group": "컬러", "values": ["베이지", "버터"]}]
    prepared["product"] = {**prepared["product"], "delivery": {"fee_type": "PAID", "base_fee": 3000}, "variants": [
        {**v, "price_krw": 9000, "package": unit["package"], "naver_variant_id": None, "folded_ko": folded}
        for v in prepared["product"]["variants"]]}
    out = sp.product_input(prepared, {**translated, "key": key}, placement, SHOP, "L", [], description_html="<p>T.</p>")
    sources = [json.loads(v["metafields"][0]["value"]) for v in out["variants"]]
    assert sources and all(s["foldedKo"] == folded and s["naverVariantId"] is None for s in sources)
    assert "foldedKo" not in json.loads(_payload(extras=False)["variants"][0]["metafields"][0]["value"])


@pytest.mark.parametrize("pack, intro, want", [
    # Aronica 8040609844, sold 10, 20 or 30: the sentence that counts the Naver unit goes
    (1, "Aronica Scented At Flower Market Wardrobe Sachet 18g is a hanging air freshener for wardrobes. The pack "
        "contains 1 sachet.", "Aronica Scented At Flower Market Wardrobe Sachet 18g is a hanging air freshener for "
        "wardrobes."),
    # Aronica 8040611055: "a single" piece under sets of 10, 20 or 30
    (1, "Aronica Cedarwood Scented Sachet 18g is a single scented sachet for closets and indoor spaces.",
        "Aronica Cedarwood Scented Sachet 18g is a scented sachet for closets and indoor spaces."),
    # AN.J 11003045789, a 5-pack sold 15, 30 or 45
    (5, "AN.J Large Cotton Scented Sachet 5-Pack contains 5 scented sachets for indoor spaces.",
        "AN.J Large Cotton Scented Sachet is a scented sachet for indoor spaces."),
    (5, "AN.J Cozy Perfumed Sachet is an indoor air freshener. Each pack holds 5 pieces.",
        "AN.J Cozy Perfumed Sachet is an indoor air freshener."),
    (5, "The PRESH Flower Shop Mini Scented Sachet 8gx5 5-Pack contains 5 mini scented sachets.",
        "The PRESH Flower Shop Mini Scented Sachet 8g is a mini scented sachet."),                # 11489761520
    (2, "Aronica Solid Wardrobe Deodorizer 40G 2-Pack is a solid deodorizing sachet. Each pack contains 2 pieces.",
        "Aronica Solid Wardrobe Deodorizer 40G is a solid deodorizing sachet."),                   # 12669131693
    (3, "PRESH Small Soy Scented Candles 60 g 3-Pack contains 3 candles per pack.",
        "PRESH Small Soy Scented Candles 60 g is a candle."),                                      # 7738242337
    (2, "PRESH Christmas Soy Candle Set is a set of two 60 g scented soy candles in small steel cans.",
        "PRESH Christmas Soy Candle Set is a 60 g scented soy candle in small steel cans."),        # 7738693152
    # the pack's count goes, what follows it stays (Pray 5866192445, Dear My Candle 13842313244)
    (2, "Pray Light Jar Candle is a jar candle. One pack holds 2 candles of 198 g each, and the scent is chosen for "
        "each candle.", "Pray Light Jar Candle is a jar candle. The scent is chosen for each candle."),
    (2, "Each candle comes in its own box, and one order brings 2 candles.", "Each candle comes in its own box."),
    # a count that is not the pack's stays: 6 sachets is not a pack of 15
    (15, "Each pack contains 6 sachets.", "Each pack contains 6 sachets."),
    (1, "It comes in three scents: Rose, Musk or Cotton.", "It comes in three scents: Rose, Musk or Cotton."),
])
def test_the_intro_under_sets_of_pieces_speaks_of_one_piece(pack, intro, want):
    """2026-12-11, the Home Scents pilot of 30: "You receive 15, 30 or 45 pieces" above "AN.J Large Cotton Scented
    Sachet 5-Pack contains 5 scented sachets" (11003045789), above "The pack contains 1 sachet." (8040609844) and "is a
    single scented sachet" (8040611055): the intro's own count of the Naver unit goes, the rest stays."""
    rest = "\n<h3>Highlights</h3>\n<ul>\n<li>Made in Korea.</li>\n</ul>"
    assert S.piece_intro(f"<p>{intro}</p>{rest}", pack) == f"<p>{want}</p>{rest}"


def test_an_intro_of_only_the_pack_count_goes_whole():
    assert S.piece_intro("<p>Each pack holds 5 pieces.</p>\n<h3>Highlights</h3>", 5) == "<h3>Highlights</h3>"
    assert S.piece_intro("", 5) == "" and S.piece_intro("<h3>H</h3>", 5) == "<h3>H</h3>"


def test_the_payload_under_sets_drops_the_packs_count_and_its_seo_title_has_the_sets():
    """Only a product sold in sets of pieces: its intro, and its SEO title from the final title (AN.J 11003045789's
    SEO title was "AN.J Large Cotton Scented Sachet 5-Pack, 9 Scents" above "..., Set of 15, 30 or 45")."""
    prepared, translated, placement = _product(extras=False)[:3]
    key = "chouxcandles:naver:100:557"
    prepared = {**prepared, "key": key, "source": {**prepared["source"], "category_id": "50003356"}}   # Home Scents
    unit = candle(9000, 250, (90, 90, 90))["variants"][0]
    prepared["product"] = {**prepared["product"], "delivery": {"fee_type": "PAID", "base_fee": 3000}, "variants": [
        {**v, "price_krw": 9000, "package": unit["package"]} for v in prepared["product"]["variants"]]}
    intro = "<p>The candle is a single scented candle. The pack contains 1 candle.</p>"
    out = sp.product_input(prepared, {**translated, "key": key}, placement, SHOP, "L", [], description_html=intro)
    assert out["descriptionHtml"] == ("<p>You receive 3, 6 or 9 pieces, as you choose under Set Size.</p>"
                                      "<p>The candle is a scented candle.</p>")
    assert out["seo"]["title"] == out["title"] and out["title"].endswith(", Set of 3, 6 or 9")
    # a candle (LEAF) keeps its intro: piece_intro reads only the home scents yet ("is a container candle. They are")
    candles = sp.product_input({**prepared, "source": {**prepared["source"], "category_id": LEAF}},
                               {**translated, "key": key}, placement, SHOP, "L", [], description_html=intro)
    assert candles["descriptionHtml"].endswith(intro) and candles["seo"]["title"] == candles["title"]
    # a long title: its own words are cut, the sets stay whole
    own, sets = S.title_parts("Very Long " * 12 + "Candle", (4, 8, 12))
    assert sets == ", Set of 4, 8 or 12" and own + sets == S.title("Very Long " * 12 + "Candle", (4, 8, 12))
    seo = sp.fit_title(own, sp.SEO_TITLE_MAX - len(sets)) + sets
    assert len(seo) <= sp.SEO_TITLE_MAX and seo.endswith(", Set of 4, 8 or 12")
    # a shop without sets: the description and the SEO title as before
    golf = sp.product_input(*_product(extras=False)[:3], policy("fairwardgolf"), "L", [], description_html=intro)
    assert golf["descriptionHtml"] == intro and golf["seo"]["title"] == sp.fit_title(golf["title"], sp.SEO_TITLE_MAX)
