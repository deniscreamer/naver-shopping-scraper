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
