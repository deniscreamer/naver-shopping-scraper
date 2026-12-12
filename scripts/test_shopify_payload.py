"""shopify_payload's brand and title rules (2026-11-12, the junior clubs' first 30)."""


def test_one_brand_whatever_its_dots_and_spaces():
    """12552413383 / 12813088660 (2026-11-11): "US Kids Golf U.S.KIDSGOLF UL7-51" and "U.S. Kids Golf US Kids Golf
    UL7 45": the brand once, as the vendor spells it."""
    import shopify_payload as sp
    assert sp.brand_key("U.S.KIDSGOLF") == sp.brand_key("U.S. Kids Golf") == sp.brand_key("US Kids Golf")
    assert sp.vendor_name("U.S.KIDSGOLF", {"uskidsgolf": "U.S. Kids Golf"}) == "U.S. Kids Golf"
    assert sp._brand_in("US Kids Golf U.S.KIDSGOLF UL7-51 Junior Set", "U.S. Kids Golf") == "U.S. Kids Golf UL7-51 Junior Set"
    assert sp._brand_in("US Kids Golf UL7 45 Junior Set", "U.S. Kids Golf") == "U.S. Kids Golf UL7 45 Junior Set"
    assert sp._brand_in("Yonex Ezone Set with Yonex bag", "YONEX") == "YONEX Ezone Set with YONEX bag"


def test_a_brand_with_its_letters_swapped_is_the_brand():
    """7151166811 (2026-11-11): the images say PGM, the seller's title PMG: not "PGM PMG Kids' ..."."""
    import shopify_payload as sp
    product = {"title_ko": "t", "brand_ko": "b"}
    en = sp.English({"en": {sp.text_id("title", "t"): "PMG Kids' Junior Golf Club Set",
                            sp.text_id("brand", "b"): "PGM"}})
    assert sp.title_vendor(product, en)[0] == "PGM Kids' Junior Golf Club Set"


def test_a_title_made_under_the_shops_name_takes_the_brand_found_later():
    """2026-11-15: a title translated while the product was 노브랜드 began "Fairward Golf"; the description's Brand row
    later gave PGM: "PGM Men's ...", never "PGM Fairward Golf Men's ..."; with no brand the shop's name stays."""
    import shopify_payload as sp
    product = {"title_ko": "t", "brand_ko": "b"}
    en = sp.English({"en": {sp.text_id("title", "t"): "Fairward Golf Men's Complete Golf Club Set",
                            sp.text_id("brand", "b"): "PGM"}})
    assert sp.title_vendor(product, en, tenant="Fairward Golf") == ("PGM Men's Complete Golf Club Set", "PGM")
    en = sp.English({"en": {sp.text_id("title", "t"): "Fairward Golf Men's Complete Golf Club Set",
                            sp.text_id("brand", "b"): "Fairward Golf"}})
    assert sp.title_vendor(product, en, tenant="Fairward Golf")[0] == "Fairward Golf Men's Complete Golf Club Set"


def test_a_title_opening_with_the_brands_first_word_takes_the_whole_brand():
    """2026-12-02 (the headcover pilot, 13268697570): brand "Collis Golf", the model's title "Collis Bullis 11 ..."
    became "Collis Golf Collis Bullis 11 ..."; a one-word brand or a title opening with another word is untouched."""
    import shopify_payload as sp

    def tv(title, brand):
        en = sp.English({"en": {sp.text_id("title", "t"): title, sp.text_id("brand", "b"): brand}})
        return sp.title_vendor({"title_ko": "t", "brand_ko": "b"}, en)[0]
    assert tv("Collis Bullis 11 Character Driver Head Cover", "Collis Golf") == \
        "Collis Golf Bullis 11 Character Driver Head Cover"
    assert tv("Bullis 11 Character Driver Head Cover", "Collis Golf") == \
        "Collis Golf Bullis 11 Character Driver Head Cover"
    assert tv("Col Bullis Driver Cover", "Collis Golf") == "Collis Golf Col Bullis Driver Cover"     # no word match
    assert tv("Honma Golf Beres Driver", "Honma Golf") == "Honma Golf Beres Driver"
    assert tv("FILA SN Women's Golf Complete Set", "FILA Golf") == "FILA Golf SN Women's Golf Complete Set"
    assert tv("Golf Club Complete Set for Outdoor Activities", "GOLF BALL") == \
        "GOLF BALL Golf Club Complete Set for Outdoor Activities"                        # a generic word stays


def test_a_sellers_delivery_date_field_is_no_personalization():
    """2026-12-07, the full Christmas job: Cellarmoon 5979540595's required "희망도착일(최소 4일이후/주말&공휴일제외)"."""
    import shopify_payload as P
    prepared = {"key": "chouxcandles:naver:1:1", "product": {"personalization": [
        {"label_ko": "희망도착일(최소 4일이후/주말&공휴일제외)", "required": True, "placeholder_ko": "입력해주세요"},
        {"label_ko": "각인 문구", "required": False, "max_length": 10}]}}
    out = P.personalization(prepared, lambda kind, ko: {"각인 문구": "Engraving Text"}.get(ko or "", "Preferred date"))
    assert [f["label"] for f in out["fields"]] == ["Engraving Text"]
    assert P.personalization({"key": "k", "product": {"personalization": prepared["product"]["personalization"][:1]}},
                             lambda kind, ko: "x") is None


def test_a_sellers_review_event_is_no_personalization():
    """2026-12-11, the chouxcandles Gifts pilot: store ohzeti 11457589242's required "리뷰 작성 이벤트 (참여시 캔들라이터
    증정)" (its real line and sidecar, fixtures/candle_collected/, candle_ocr/) went out as a required text field; a
    golf seller's gift field ("사은품 장갑사이즈", the size of a glove that ships with the order) stays."""
    import json, os
    import shopify_payload as P
    from transform import prepare
    from transform_shops import rules_for, without_paid
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
    with open(os.path.join(here, "candle_collected", "11457589242.json"), encoding="utf-8") as f:
        line = json.load(f)
    with open(os.path.join(here, "candle_ocr", "11457589242.json"), encoding="utf-8") as f:
        sidecar = json.load(f)
    prepared = prepare(line, without_paid(rules_for("chouxcandles")), "r", 1, sidecar)
    assert [t["label_ko"] for t in prepared["product"]["personalization"]] == ["리뷰 작성 이벤트 (참여시 캔들라이터 증정)"]
    assert P.personalization(prepared, lambda kind, ko: "Review Event (Candle Lighter Gift)") is None
    for label in ("포토후기 작성시 적립금 증정", "후기 이벤트 참여 여부"):
        assert P.personalization({"key": "k", "product": {"personalization": [
            {"label_ko": label, "required": True}]}}, lambda kind, ko: "x") is None
    kept = [{"label_ko": "사은품 장갑사이즈(18~21)", "required": True}, {"label_ko": "사은품 보스턴백 (블루/핑크) 색상기재",
                                                                    "required": True},
            {"label_ko": "레터링 한줄or두줄(' / '로 표기해주세요)", "required": True}]
    out = P.personalization({"key": "k", "product": {"personalization": kept}}, lambda kind, ko: ko)
    assert [f["label"] for f in out["fields"]] == [t["label_ko"] for t in kept]


def test_a_sellers_lowercase_latin_option_name_is_capitalised():
    """2026-12-07, the full Christmas job: AN.J's option "color" went out lowercase beside every other "Color"."""
    import shopify_payload as P
    product = {"options": [{"name_ko": "color", "values_ko": ["레드", "그린"]}]}
    out, _ = P._options(product, lambda kind, ko: {"레드": "Red", "그린": "Green"}.get(ko, ko))
    assert out[0]["name"] == "Color"


def test_a_sellers_step_number_is_no_part_of_the_option_name():
    """2026-12-12, the Tapers pilot of 5: Lumie 5569649053's "01.향 선택" went out as "01. Scent"; two numbered
    steps of one word stay two options."""
    import shopify_payload as P
    product = {"options": [{"name_ko": "01.향 선택", "values_ko": ["라벤더"]}, {"name_ko": "02.향 선택", "values_ko": ["자스민"]}]}
    names = {"01.향 선택": "01. Scent", "02.향 선택": "02. Scent", "라벤더": "Lavender", "자스민": "Jasmine"}
    out, _ = P._options(product, lambda kind, ko: names.get(ko, ko))
    assert [o["name"] for o in out] == ["Scent", "Scent 2"]
    one = {"options": [{"name_ko": "3구 홀더", "values_ko": ["블랙"]}]}
    assert P._options(one, lambda kind, ko: {"3구 홀더": "3-Hole Holder"}.get(ko, ko))[0][0]["name"] == "3-Hole Holder"
