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
    """A wax outside 30-1500 g is not used; a size the wax cannot fit, or fills under a quarter, is not the jar's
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
