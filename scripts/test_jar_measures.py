"""A candle in a vessel (jar_measures.py, the row's `vessel` of 50003353; the owner 2026-12-09): offline."""
import transform
import jar_measures as J

BLOCK = transform._measures_row("50003353")["vessel"]


def test_the_vessel_is_read_from_the_words():
    cls = lambda t: J.vessel_class(BLOCK, [t])["class"]
    assert cls("르미에 라지자캔들 630g 블랙체리") == "thick_jar" and cls("르미에 캔들 570g 블랙체리") == "thick_jar"
    assert cls("르미에 홈캔들 365g 12종 택 1") == "glass" and cls("1+1 르미에 컵캔들 실내방향제") == "glass"
    assert cls("빅 캐니스터 소원 우드심지 캔들") == "tin" and cls("크리스마스 빈티지 틴케이스 캔들 소이 3온즈") == "tin"
    assert cls("도자기 캔들 핸드메이드 8컬러 에인디 시그니처 370g") == "ceramic"
    assert cls("에센셜 아로마 리얼 유칼립투스 캔들 460g") == "glass"                      # the default: a tumbler
    assert cls("틴트 컬러 캔들") == "glass"                                                # 틴 inside a word


def test_a_yankee_style_large_jar_weighs_as_the_published_one():
    """Yankee's 623 g Large Jar: 1.13-1.16 kg boxed, 10.7 x 10.7 x 16.8 cm (retailers' listings, 2026-12-09)."""
    got = J.package(BLOCK, 623, ["양키 라지자"], [], 0)
    assert 1100 <= got["weight_g"] <= 1160
    assert 100 <= got["parts"]["diameter_mm"] <= 112 and 160 <= got["parts"]["jar_height_mm"] <= 175


def test_ounces_and_a_jars_size_line():
    assert J.oz_grams("크리스마스 코르크 캔들 소이 6온즈") == 170 and J.oz_grams("4oz amber") == 113
    assert J.oz_grams("70Z | 30H") is None and J.oz_grams("3oz / 6oz") is None
    assert J.sizes(["빅캐니스터 캔들240g폭8.5cm | 높이7.5cm | 35hr"]) == [
        {"diameter_mm": 85, "height_mm": 75, "wax_g": 240}]
    assert J.sizes(["크기: 지름 6cm, 높이 6.5cm"]) == [{"diameter_mm": 60, "height_mm": 65}]
    assert J.sizes(["Ein.D | 높이 | 크기:가로7cmx높이13cm"]) == [{"diameter_mm": 70, "height_mm": 130}]
    assert J.sizes(["약 6.7*3.5cm"]) == [{"diameter_mm": 67, "height_mm": 35}]
    assert J.sizes(["종이봉투|종이쇼핑백 12 x 22 x 6cm 18 x 23 x 9cm", "12 x 22 x 6cm"]) == []    # a bag, a box
    two = ["155g 폭9cm | 높이12cm | 20h\n캐니스터 230g | 폭8.5cm | 높이7cm | 30h"]
    assert J.jar_size(two, 230, BLOCK["limits"]) == {"diameter_mm": 85, "height_mm": 70, "wax_g": 230}


def test_the_limits():
    """A wax outside 30-1500 g is not used; a size the wax cannot fit, or fills under a fifth, is not the jar's
    (the shape then); a package over 2.5 kg is kept and asks."""
    assert J.package(BLOCK, 20, [""], [], 100) is None and J.package(BLOCK, 2000, [""], [], 100) is None
    small = J.package(BLOCK, 460, ["캔들"], ["폭5cm 높이5cm"], 100)                   # 98 ml for 511 ml of wax
    assert small["parts"]["size_from"] == "shape"
    huge = J.package(BLOCK, 100, ["캔들"], ["지름 15cm 높이 20cm"], 100)              # 3.5 l for 111 ml
    assert huge["parts"]["size_from"] == "shape"
    own = J.package(BLOCK, 460, ["캔들"], ["크기:가로7cmx높이13cm"], 100)            # Ein.D's 460 g tumbler
    assert own["parts"]["size_from"] == "stated" and (own["length_mm"], own["width_mm"]) == (145, 85)
    assert J.package(BLOCK, 1500, ["라지자"], [], 150)["notes"] == ["jar_heavy: 2715 g"]


def test_the_code_reviews_jar_cases():
    """The code review 2026-12-09: 세로 is a depth beside 높이; a scent name (미니 자몽, 라지 자스민) is no jar size;
    a set's parts each in their own vessel."""
    assert J.sizes(["제품 크기 가로 9cm 세로 9cm 높이 12cm"]) == [{"diameter_mm": 90, "height_mm": 120}]
    assert J.sizes(["가로 7cm 세로 13cm"]) == [{"diameter_mm": 70, "height_mm": 130}]
    cls = lambda t: J.vessel_class(BLOCK, [t])["class"]
    assert cls("캔들 미니 자몽 200g") == "glass" and cls("라지 자스민 캔들") == "glass"
    assert cls("르미에 라지자캔들 630g") == "thick_jar" and cls("스몰자 캔들") == "thick_jar"
    one = J.package(BLOCK, 850, ["르미에 라지자캔들"], [], 150, [(630, "630g"), (70, "스몰자 70g"), (150, "컵캔들 150g")])
    assert one["parts"]["vessel_g"] == J.vessel_g(BLOCK["classes"][2], 630) + J.vessel_g(BLOCK["classes"][2], 70) \
        + J.vessel_g(BLOCK["classes"][3], 150)


def test_a_square_triple_is_the_jars_own_size():
    """2026-12-10, the Sculptural 100 review: M_OBJET.STORY (101704338) gives its jar as 가로*세로*높이, width equal
    to depth (8824386665, 11323404314), and labels the wax beside the whole candle ("확스중량": the OCR's 왁스);
    unequal sides, the shopping bag of the same pages, stay refused."""
    assert J.sizes(["사이즈/중량 / 가로*세로*높이 (8 x 8 x 6cm) / 180g (확스중량 100g)"]) == [
        {"diameter_mm": 80, "height_mm": 60, "wax_g": 100}]
    assert J.sizes(["사이즈/중량 / 가로*세로*높이(9 x 9 x 9cm)"]) == [{"diameter_mm": 90, "height_mm": 90}]
    assert J.sizes(["240g(용기포함) 왁스중량120g 9*9*9cm"]) == [{"diameter_mm": 90, "height_mm": 90, "wax_g": 120}]
    for line in ("크기 :27cm x 22cm x 10cm / _OBJET-STORY", "12cm x 10cm x 8cm", "(27 x 22 x 10cm) / M",
                 "(27*22*10cm)", "8 x 8 x 6cm 9 x 9 x 9cm", "종이봉투|종이쇼핑백 12 x 22 x 6cm 18 x 23 x 9cm"):
        assert J.sizes([line]) == [], line
    assert J.sizes(["180g 160g 폭8cm 높이6cm"]) == [{"diameter_mm": 80, "height_mm": 60}]   # no label: two weights
    # the plaster cup: 120 g of wax in a 9 cm cube's cylinder, about 23 % of it (a fifth at least, 2026-12-10)
    assert J.fits({"diameter_mm": 90, "height_mm": 90}, 120, BLOCK["limits"])
    assert not J.fits({"diameter_mm": 90, "height_mm": 90}, 90, BLOCK["limits"])            # 17 %: another jar's


def test_the_whole_candles_weight_beside_its_wax():
    """2026-12-10, the Sculptural 100 review, round 2: a line labelling the wax and stating the whole candle makes the
    product the whole, its vessel the whole less the wax; the estimated vessel only without one."""
    line = "사이즈/중량 / 가로*세로*높이 (8*8*6cm) / 180g (확스중량 100g)"
    assert J.stated_whole([line], 100) == (100, 180) and J.stated_whole([line], 180) == (100, 180)
    assert J.stated_whole(["240g(용기포함) 왁스중량120g"], 120) == (120, 240)
    assert J.stated_whole(["470g(용기포함)왁스중량250g"], 250) == (250, 470)
    got = J.package(BLOCK, 100, ["캔들"], [line], 100)
    assert got["weight_g"] == 280 and got["parts"]["vessel_g"] == 80 and got["parts"]["whole_g"] == 180
    got = J.package(BLOCK, 240, ["캔들"], ["240g(용기포함) 왁스중량120g", "가로*세로*높이(9*9*9cm)"], 100)
    assert (got["weight_g"], got["parts"]["wax_g"], got["parts"]["vessel_g"]) == (340, 120, 120)
    # negatives: no label, a whole under the wax, another weight, two weights beside the label, two different pairs
    assert J.stated_whole(["180g 100g"], 100) is None
    assert J.stated_whole(["80g (왁스중량 100g)"], 100) is None
    assert J.stated_whole([line], 150) is None
    assert J.stated_whole(["180g 200g (왁스중량 100g)"], 100) is None
    assert J.stated_whole([line, "200g (왁스중량 100g)"], 100) is None
    plain = J.package(BLOCK, 100, ["캔들"], ["왁스중량 100g"], 100)
    assert "whole_g" not in plain["parts"]
    assert plain["parts"]["vessel_g"] == J.vessel_g(J.vessel_class(BLOCK, ["캔들"]), 100)
    # a set's parts keep their own vessels
    one = J.package(BLOCK, 200, ["캔들"], [line], 100, [(100, "100g"), (100, "100g")])
    assert "whole_g" not in one["parts"]


def test_a_bare_square_triple_labelled_as_a_size():
    """11751482064: "size/중량 / 다육이_가로*세로*높이 8*8*8 (확스 100g)" is the jar 8 cm a side; no label, unequal
    sides, a unit after it or a size outside the cm limits are not."""
    assert J.sizes(["size/중량 / 다육이_가로*세로*높이 8*8*8 (확스 100g)"]) == [
        {"diameter_mm": 80, "height_mm": 80, "wax_g": 100, "design": "다육이"}]
    assert J.sizes(["선인장_가로*세로*높이 10*10*10 (확스 130)"]) == [            # the wax closing its bracket
        {"diameter_mm": 100, "height_mm": 100, "wax_g": 130, "design": "선인장"}]
    for line in ("8*8*8 (확스 100g)", "s_가로*세로*높이 (11.5*10*13) 손잡이제외", "m_가로*세로*높이 (27*10*22)",
                 "사이즈 8*8*8mm", "사이즈 8*8*8 / 9*9*9"):
        assert J.sizes([line]) == [], line
    assert J.jar_size(["size 50*50*50"], 100, BLOCK["limits"]) is None          # 50 cm: outside the limits
    lines = ["size/중량 / 다육이_가로*세로*높이 8*8*8 (확스 100g)", "선인장_가로*세로*높이 10*10*10 (확스 130)"]
    assert J.jar_size(lines, 100, BLOCK["limits"], "다육이1 / 가든스윗피") == {
        "diameter_mm": 80, "height_mm": 80, "wax_g": 100, "design": "다육이"}


def test_a_designs_size_row_is_that_designs_jar_only():
    """2026-12-10, the Sculptural 100 review, round 2: 11751482064's rows name their design before "_"; the cactus
    variants took the succulent's 8 cm jar (stated for 100 g) as the page's one size. A design's row binds the
    variant naming it; a variant naming no design takes none of them."""
    lines = ["size/중량 / 다육이_가로*세로*높이 8*8*8 (확스 100g)", "선인장_가로*세로*높이 10*10*10 (확스 130)"]
    lim = BLOCK["limits"]
    assert J.jar_size(lines, 100, lim, "선인장1 / 가든스윗피") is None
    assert J.jar_size(lines, 130, lim) is None                                  # no design named: no other wax's size
    assert J.jar_size(["약 6*8cm / 약 150g"], 170, lim) == {"diameter_mm": 60, "height_mm": 80, "wax_g": 150}
    assert J.jar_size(["사이즈 8*8*8"], 130, lim) == {"diameter_mm": 80, "height_mm": 80}
    got = J.package(BLOCK, 100, ["캔들"], lines, 100, variant="다육이2 / 가든스윗피")
    assert got["parts"]["size_from"] == "stated" and got["parts"]["diameter_mm"] == 80


def test_a_designs_size_row_gives_its_variants_its_own_wax():
    """2026-12-10: 11751482064's cactus row "선인장_가로*세로*높이 10*10*10 (확스 130)" labels its wax without a unit;
    the cactus variants, handed the page's one stated 100 g (the succulent's), take their row's 130 g and its 10 cm
    cube, although 130 g fills under a fifth of it (a plaster cactus standing above its pot: the row states both).
    The succulent keeps its 100 g and 8 cm; a variant naming no design, or a page of one design, keeps the wax
    handed in; "왁스 100%" or a number going on is no wax."""
    lines = ["size/중량 / 다육이_가로*세로*높이 8*8*8 (확스 100g)", "선인장_가로*세로*높이 10*10*10 (확스 130)"]
    lim = BLOCK["limits"]
    assert J.design_wax(lines, "선인장1 / 가든스윗피") == 130 and J.design_wax(lines, "다육이1 / 휘기에") == 100
    assert J.design_wax(lines, "집들이세트(추가상품에서 꼭 선택 해주세요!)") is None
    assert J.design_wax(lines[1:], "선인장1") is None                            # one design: the page's own rows
    assert J.jar_size(lines, 130, lim, "선인장2 / 가든스윗피") == {
        "diameter_mm": 100, "height_mm": 100, "wax_g": 130, "design": "선인장"}
    assert J.jar_size(["사이즈 10*10*10"], 130, lim) is None                     # no wax on its line: under a fifth
    got = J.package(BLOCK, 100, ["캔들"], lines, 100, variant="선인장1 / 가든스윗피")
    assert (got["parts"]["wax_g"], got["parts"]["size_from"], got["parts"]["diameter_mm"]) == (130, "stated", 100)
    assert (got["weight_g"], got["length_mm"], got["width_mm"], got["height_mm"]) == (348, 115, 115, 115)
    got = J.package(BLOCK, 100, ["캔들"], lines, 100, variant="집들이세트")
    assert (got["parts"]["wax_g"], got["parts"]["size_from"]) == (100, "shape")
    misread = [lines[0], "선인장_가로*세로*높이 10*10*10 (확스 9999)"]      # out of the limits: the wax handed in
    got = J.package(BLOCK, 100, ["캔들"], misread, 100, variant="선인장1")
    assert got is not None and got["parts"]["wax_g"] == 100
    for line in ("소이왁스100%/프리미엄프레그런스오일", "(왁스 100% 천연)", "(확스 130ml)"):
        assert J._WAX_G.findall(line) == [], line


def test_a_range_a_bags_depth_or_a_box_row_is_no_jar():
    """Round 2: the warmers' "14*14 * 22~31cm" (a lamp's adjustable height, 5027937723), a bag's 가로*세로*폭
    (4252818335) and a triple under its "BOX SIZE" label row (12635194511) are not a jar."""
    for lines in (["크기 / 14*14 * 22~31cm"], ["크기 14.5* 14.5 * 27~34cm"], ["사이즈 14*14*22-31"],
                  ["※크기 18 x 23+9 (가로*세로*폭/cm) / ※크기25 x 25 x 12 (가로*세로*폭/cm) / A051R008-9001A"],
                  ["BOX SIZE", "15cm x 15cm x 10cm"], ["BOX SIZE", "", "15cm x 15cm x 10cm"]):
        assert J.sizes(lines) == [], lines
    assert J.sizes(["사이즈", "15cm x 15cm x 10cm"]) == [{"diameter_mm": 150, "height_mm": 100}]


def test_tin_words_and_a_stated_size_under_the_box():
    """2026-12-11, the Gifts pilot review: PRESH 7738242337's steel tins ("통조림 캔들" in its 모델명) are tins, and
    틴캔 too; Pepe Mood 11864142184's glass pumpkin box "사이즈(cm) | 8.5 x 8.5 x 11.5" over "중량(g) | 95g", 95 g
    filling 16 % of it, is a floor under the shape's 58 x 82 mm jar: the box 130 x 100 x 100 and the vessel the
    glass of what that size holds (211 g), not the 97 x 73 x 73 box and the 103 g of 95 g's tumbler."""
    cls = lambda t: J.vessel_class(BLOCK, [t])["class"]
    assert cls("모델명 PRESH 통조림 캔들 향초 SMALL 3P 세트") == "tin" and cls("틴캔 소이캔들") == "tin"
    assert cls("틴 캔 캔들") == "tin" and cls("틴트 컬러 캔들") == "glass"
    lim = BLOCK["limits"]
    pumpkin = ["사이즈(cm) | 8.5 x 8.5 x 11.5", "중량(g) | 95g"]
    assert J.jar_size(pumpkin, 95, lim) is None                                 # under a fifth: no jar of 95 g
    assert J.floor_size(pumpkin, 95, lim) == {"diameter_mm": 85, "height_mm": 115}
    got = J.package(BLOCK, 95, ["펌킨 소이 캔들"], pumpkin, 100)
    assert (got["parts"]["size_from"], got["parts"]["diameter_mm"], got["parts"]["jar_height_mm"]) == (
        "stated_floor", 85, 115)
    assert (got["weight_g"], got["parts"]["vessel_g"], got["length_mm"], got["width_mm"], got["height_mm"]) == (
        406, 211, 130, 100, 100)
    assert J.floor_size(["사이즈", "8.5 x 8.5 x 11.5cm"], 95, lim) is not None  # the label row above
    # no floor: an unlabelled size, a tenth not filled, another wax on its line, two sizes, a size the wax overflows
    assert J.floor_size(["지름 15cm 높이 20cm"], 100, lim) is None
    assert J.floor_size(["사이즈 15 x 15 x 20cm"], 100, lim) is None             # 3 %
    assert J.floor_size(["사이즈 8.5 x 8.5 x 11.5 / 200g"], 95, lim) is None
    assert J.floor_size(["사이즈(cm) | 8.5 x 8.5 x 11.5", "크기 지름 9cm 높이 12cm"], 95, lim) is None
    assert J.floor_size(["사이즈 5 x 5 x 5cm"], 460, lim) is None
    assert J.package(BLOCK, 100, ["캔들"], ["지름 15cm 높이 20cm"], 100)["parts"]["size_from"] == "shape"
