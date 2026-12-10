"""Offline tests for brand_fallback.py: a brand for every prepared product. Cases are the 6 sets of the 100-run
check (2026-11-08) with no brand stated.

    .venv/bin/python -m pytest scripts/test_brand_fallback.py -q
"""
import pytest

import brand_fallback as B
from transform import _texts

BRANDS = ["무쯔미혼마", "테일러메이드", "캘러웨이", "젝시오", "야마하", "혼마", "핑"]


def test_shop_brands_are_the_stated_ones_longest_first():
    prepared = [{"product": {"brand_ko": b, "brand_source": s}} for b, s in [
        ("혼마", "specs:브랜드"), ("무쯔미혼마", "search_info.brandName"), ("(주)삼양", "manufacturer:x"), ("노브랜드", "none")]]
    assert B.shop_brands(prepared) == ["무쯔미혼마", "혼마"]


def test_title_first_brand_and_a_combination():
    assert B.decide("혼마코리아 비즐3 남성골프채풀세트", None, BRANDS, []) == ("혼마", "title", [])
    assert B.decide("던롭스포츠코리아 젝시오 12 야마하 남성 조합골프채", None, BRANDS, []) == ("젝시오", "title", ["야마하"])
    assert B.decide("TAYLORMADE 테일러메이드풀세트", None, BRANDS, [])[0] == "테일러메이드"
    assert B.in_title("무쯔미혼마 풀세트", BRANDS) == ["무쯔미혼마"]          # not also 혼마 inside it


def test_origin_importer_then_images():
    assert B.decide("골프 풀세트", "일본산(혼마코리아)", ["캘러웨이"], []) == ("혼마코리아", "origin", [])
    assert B.decide("골프 풀세트", "중국산(상세정보참조)", ["캘러웨이"], ["캘러웨이 정품", "캘러웨이"])[:2] == \
        ("캘러웨이", "images_text")
    rows = ["BEN SAYERS M15"] * 6 + ["Benny Ladies"]
    assert B.decide("초중급 남성 골프채 풀세트", "중국산(상세정보참조)", BRANDS, rows)[:2] == ("BEN SAYERS", "images_text_latin")
    assert B.decide("입문용 성인 골프채", "국내산", BRANDS, ["Golf1004"]) == (B.NO_BRAND, "none", [])


def test_korean_brand_only_where_a_word_starts():
    """13445783517, 2026-11-11: "쇼핑골프처음" (a shop's name) is not 핑 (Ping); the Latin brand the images repeat wins."""
    rows = ["믿을수있는브랜드골프전문쇼핑골프처음", "www.houma.co.kr / 안심"] + ["BEN SAYERS 2026"] * 6
    assert B.in_images(rows, ["핑", "핑골프", "HOUMA"]) == {}               # nor the retailer's web address
    assert B.decide("초중급 남성 골프채 풀세트", None, ["핑", "HOUMA"], rows)[:2] == ("BEN SAYERS", "images_text_latin")
    assert B.in_images(["핑 G430 정품", "정품 핑골프"], ["핑", "핑골프"]) == {"핑": 2, "핑골프": 1}
    assert B.in_images(["무쯔미혼마 정품"], ["혼마", "무쯔미혼마"]) == {"무쯔미혼마": 1}
    assert B.in_images(["정품캘러웨이", "CALLAWAY"], ["캘러웨이", "Callaway"]) == {"Callaway": 1}   # glued: missed
    assert B.in_images(["어프로치부터 / 치핑까지!", "핑크 그립", "핑거 가드"], ["핑"]) == {}    # 13625754692
    assert B.in_images(["테일러 메이드 정품", "펜타곤 야마모토"], ["테일러메이드", "펜타곤 야마모토"]) == \
        {"테일러메이드": 1, "펜타곤 야마모토": 1}
    assert B.in_images(["핑골프공식대리점www.pinggolf.co.kr"], ["핑골프"]) == {"핑골프": 1}  # only the address goes
    assert B.in_images(["T.M 5.5 정품"], ["T.M"]) == {"T.M": 1}


def test_other_is_not_a_shop_brand():
    """10697131625, 2026-11-11: transform drops a 브랜드 row of 기타, so it never becomes a shop brand the images'
    text could find (it had given three Ben Sayers sets the brand 기타 -> TaylorMade)."""
    other = {"key": "a", "notes": [], "product": {"brand_ko": None, "brand_source": None}}
    assert B.shop_brands([other]) == []


def test_fill_adds_the_brand_its_text_and_a_note():
    known = {"key": "a", "notes": [], "product": {"brand_ko": "혼마", "brand_source": "specs:브랜드"}}
    product = {"title_ko": "혼마코리아 비즐3", "brand_ko": None, "brand_source": None, "options": [], "facts": [],
               "specs": [], "personalization": [], "addons": [], "reviews": []}
    missing = {"key": "b", "notes": [], "product": product, "texts": []}
    assert B.fill([known, missing], lambda k: [], {"b": "일본산(혼마코리아)"}, _texts) == 1
    assert (product["brand_ko"], product["brand_source"]) == ("혼마", "title")
    assert missing["notes"] == [{"code": "brand_fallback", "detail": "title: 혼마"}]
    assert {"kind": "brand", "ko": "혼마"}.items() <= next(t for t in missing["texts"] if t["kind"] == "brand").items()


def test_the_stores_one_brand_before_a_slogan_its_images_repeat():
    """2026-12-07, the Christmas pilot of 30: An.j's 5958752195 went out as "COLOR YOUR LIFE" (its images' slogan)
    while the same store's 4722656856 states 안제이(AN.J) in its 브랜드 row."""
    sibling = {"key": "c:naver:100242545:4722656856", "notes": [],
               "product": {"brand_ko": "안제이(AN.J)", "brand_source": "specs:브랜드"}}
    product = {"title_ko": "4종 크리스마스 눈사람+소품 SET 인테리어 향초", "brand_ko": None, "brand_source": None,
               "options": [], "facts": [], "specs": [], "personalization": [], "addons": [], "reviews": []}
    missing = {"key": "c:naver:100242545:5958752195", "notes": [], "product": product, "texts": []}
    slogan = ["COLOR YOUR LIFE WITH US!"] * 6
    assert B.fill([sibling, missing], lambda k: slogan, {}, _texts) == 1
    assert (product["brand_ko"], product["brand_source"]) == ("안제이(AN.J)", "store_brand")
    other = {"key": "c:naver:999:1", "notes": [], "product": {**product, "brand_ko": None, "brand_source": None}}
    B.fill([sibling, other], lambda k: slogan, {}, _texts)                     # another store: the slogan still
    assert other["product"]["brand_source"] == "images_text_latin"


@pytest.mark.parametrize("name, trade", [
    # 2026-11-12, the junior clubs' first 30: a shop's or a supplier's name is no brand
    ("세모물상점", True), ("세모물상점 협력업체", True), ("스퀘어홀딩", True), ("(주)삼양인터내셔날", True),
    ("석교상사", True), ("내면무역", True), ("한국유통", True), ("삼양인터내셔널", True),
    ("혼마코리아", False), ("던롭코리아", False), ("스컬독", False), ("아화", False), ("PGM", False),
    ("유니코스 협력사", False), ("캘러웨이골프", False), ("", False),
])
def test_a_trading_name_is_no_brand(name, trade):
    assert B.trade_name(name) is trade


def test_a_trading_company_in_the_origin_is_no_distributor():
    assert B.distributors("중국산(세모물상점 협력업체)") == []
    assert B.distributors("중국(스퀘어홀딩)") == []
    assert B.distributors("일본산(혼마코리아)") == ["혼마코리아"]


def _rows(name):
    import json
    import os
    from description_images import image_rows
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "description_images", name + ".json")
    with open(path, encoding="utf-8") as f:
        return [r for img in image_rows(json.load(f)) for r in img]


@pytest.mark.parametrize("name, title, origin, brand", [
    # 2026-11-12: the shop's name (세모물상점) and a supplier (스퀘어홀딩) were the brands; the images name the maker
    ("9498347018", "주니어골프채 어린이골프채 초등학생 7번아이언 세트 아동", "중국(세모물상점 협력업체)", "인파로"),
    ("7151166811", "PMG 아동용 주니어 어린이 골프채 유아 초등학생 골프클럽세트", "중국(스퀘어홀딩)", "PGM"),
])
def test_the_images_name_the_maker_when_the_seller_names_a_trader(name, title, origin, brand):
    got, source, _ = B.decide(title, origin, ["인파로", "PGM", "스컬독", "아화"], _rows(name))
    assert (got, source) == (brand, "images_text")


@pytest.mark.parametrize("name, brand", [
    # 2026-11-12, junior clubs: what sellers write in the 브랜드 / 제조사 rows
    ("코알라(200874)", "코알라"), ("지브이골프코리아(자체제작 상품)", "지브이골프코리아"), ("던롭 던롭", "던롭"),
    ("(주)감씨", None), ("진월드스타 어린이용 주니어 골프 클럽 아이언 퍼터 드라이버", "진월드스타"),
    ("6~8세 퍼터", None), ("우리쇼핑하자 협력 업체", None), ("유무상회", None), ("건이네 만물상", None),
    ("상아네", None), ("세모물상점", None), ("유니코스 협력사", "유니코스"),
    ("GB", "GB"), ("핑", "핑"), ("아화골프", "아화골프"), ("U.S. Kids Golf", "U.S. Kids Golf"),
    ("혼마코리아", "혼마코리아"), ("US키즈골프", "US키즈골프"), ("", None),
    # 2026-11-13, the junior pilot: words that name no firm, the seller's shop
    ("주니어", None), ("주니어 어린이용 골프채 클럽", None), ("어린이용", None), ("키즈짐", "키즈짐"),
    ("별도표기", None), ("중국", None), ("중국 브랜드", None), ("중국 제조사", None), ("중국산", None),
    ("협력사", None), ("협력업체", None), ("막팔아스토어", None), ("보라잡화점", None), ("해외몰", None),
    ("빅토르몰 제휴", None), ("EVEN", "EVEN"), ("알수없음", None), ("미상", None),
])
def test_a_sellers_brand_row_cleaned(name, brand):
    assert B.clean(name) == brand


def test_a_wholesaler_or_a_store_in_the_rows_is_no_brand():
    """2026-11-19, the seller-vendor review: (주)감씨, the 공급사 of dozens of shops reselling Inparo, and 골드벙커, a
    store, in the 브랜드 / 제조사 rows: 40 live junior products went out as the vendors Gamssi and Gold Bunker. No brand
    there; the images name the maker (13826709716: "인파로만의 유니크한 컬러", "인파로 제품은 … PL 보험"). (주) inside the
    origin's brackets is no firm of its own ("중국산((주)감씨)" was read as the brand 주)."""
    for name in ("(주)감씨", "감씨", "㈜감씨", "골드벙커", "골드 벙커", "골프벙커", "Gold Bunker", "GAMSSI"):
        assert B.clean(name) is None, name
    assert B.distributors("중국산((주)감씨)") == [] and B.distributors("중국산(골드벙커)") == []
    assert B.distributors("일본산((주)혼마코리아)") == ["혼마코리아"]
    got, source, _ = B.decide("주니어 골프 클럽 9-12세 - 아이언/퍼터/드라이버", "중국산(골드벙커)",
                              ["인파로", "PGM", "GB"], _rows("13826709716"))      # the title without its Inparo JR.
    assert (got, source) == ("인파로", "images_text")


def test_a_latin_brand_is_read_as_whole_words_only():
    # 13425122164: the junior brand GB inside "golf bag" made a Ben Sayers set GB
    rows = ["BEN SAYERS golf bag included", "GOLF BAG", "Stand bag"]
    assert B.in_images(rows, ["GB", "PGM"]) == {}
    assert B.in_images(["GB Junior driver", "gb"], ["GB"]) == {"GB": 2}
    assert B.in_images(["US KIDS GOLF ultralight", "U.S.Kids Golf"], ["U.S. Kids Golf"]) == {"U.S. Kids Golf": 2}
    assert B.in_images(["PGM골프 정품"], ["PGM"]) == {"PGM": 1}           # a Korean word after it: still a word end


def test_the_origin_names_the_firm_not_the_making():
    assert B.distributors("중국산(중국 oem / 인파로)") == ["인파로"]       # 5859220164
    assert B.distributors("중국(OEM)") == []
    assert B.distributors("중국산(사입)") == []                             # bought wholesale, 4954391160


def test_a_brand_inside_a_korean_branch_name_comes_last():
    # 7202588289: "던롭스포츠코리아 젝시오 12" is an XXIO set, imported by Dunlop's Korean branch
    assert B.in_title("던롭스포츠코리아 젝시오 12 여성골프채", ["젝시오", "던롭"]) == ["젝시오", "던롭"]
    assert B.in_title("던롭 클리브랜드 골프 주니어 세트", ["클리브랜드", "던롭"]) == ["던롭", "클리브랜드"]
    assert B.in_title("캘러웨이코리아 정품 주니어", ["캘러웨이"]) == ["캘러웨이"]


@pytest.mark.parametrize("name, maker, store, own", [
    # 11674983361, 2026-11-12: the reselling shop's own name in the brand row, "<shop>협력사" as the maker
    ("재팬도코도코", "재팬도코도코협력사", {"name": "재팬 도코도코", "business": {"legal_name": "재팬도코도코"}}, True),
    ("홈앤컴", "홈앤컴협력사", {"name": "홈앤컴"}, True),
    ("굿세라", "굿세라 협력사", {"name": "굿세라"}, True),
    ("스컬독", "스컬독", {"name": "스컬독"}, False),                  # a shop selling its own brand: no 협력
    ("버디온", "B tree", {"name": "버디온"}, False),
    ("인파로", "모아와치협력사", {"name": "모아와치"}, False),          # the brand is another's: it stays
    ("유니코스", "유니코스 협력사", {"name": "골프마켓"}, False),       # a maker's contract maker, another shop
])
def test_a_reselling_shops_own_name_is_no_brand(name, maker, store, own):
    assert B.resellers_own(name, maker, store) is own


def test_a_known_brand_starting_the_title():
    # 13324651260: an import with no brand row, maker or importer; the title starts with the brand
    known = ["프랭클린 스포츠", "아화", "핑", "인파로"]
    assert B.leading("프랭클린 스포츠 조절 가능한 유소년 골프 세트 Red", known) == "프랭클린 스포츠"
    assert B.leading("주니어 골프채 프랭클린 스포츠", known) is None          # only where the title starts
    assert B.leading("핑크 주니어 골프채", known) is None                     # one syllable: never
    assert B.decide("프랭클린 스포츠 조절 가능한 유소년 골프 세트", None, [], [], known) == (
        "프랭클린 스포츠", "title_known", [])
    assert B.decide("프랭클린 스포츠 유소년 세트", None, [], [])[1] == "none"   # no dictionary: as before


def test_a_known_brand_as_a_word_of_its_own_anywhere_in_the_title():
    # 2026-11-15, the wedge pilot: agency imports held as agency_no_brand with the maker in the title
    known = ["라즈러스", "야마토", "버뮤다", "GoSports", "핑", "PGM"]
    assert B.as_word("남성 또는 개인용 라즈러스 프리미엄 단조 골프 웨지 세트", known) == "라즈러스"
    assert B.as_word("남성용 버뮤다 프리미엄 골프 웨지 세트 - 52 56 60도", known) == "버뮤다"
    assert B.as_word("GoSports Illegal Max Spin 골프 웨지 세트", known) == "GoSports"
    assert B.as_word("gosports 웨지", known) == "GoSports"                    # any case
    assert B.as_word("야마토골프 웨지", known) is None                          # inside a longer word: no
    assert B.as_word("핑크 웨지 세트", known) is None and B.as_word("핑 웨지", known) is None   # three letters at least
    assert B.as_word("XPGMX 웨지", known) is None
    assert B.decide("남성용 버뮤다 웨지 세트", None, [], [], known) == ("버뮤다", "title_word", [])


def test_the_cached_patterns_answer_each_text_anew():
    # 2026-11-15: the patterns are compiled once per brand (lru_cache); a second text must not reuse a first match
    known = ["라즈러스", "GoSports", "PGM"]
    for _ in range(2):
        assert B.as_word("남성용 라즈러스 웨지", known) == "라즈러스"
        assert B.as_word("남성용 웨지 세트", known) is None
        assert B.as_word("GOSPORTS 웨지", known) == "GoSports"
        assert B.in_images(["핑 G430", "핑 골프"], ["핑"]) == {"핑": 2}
        assert B.in_images(["쇼핑골프 치핑"], ["핑"]) == {}
        assert B.in_images(["golf bag"], ["GB"]) == {}
        assert B.in_images(["US KIDS GOLF 정품"], ["U.S. Kids Golf"]) == {"U.S. Kids Golf": 1}
    assert B._word_pattern("핑") is None and B._word_pattern("야마토") is not None
    assert B._word_pattern("주니어") is None                                    # not a firm
    assert B._count_pattern("T.M") is not None and B._count_pattern("혼마 코리아") is not None


def test_a_brand_row_of_the_description():
    # 2026-11-15: agency imports copy the spec table ("Brand | WENGH", 13468853832) where the images gave "EVEN"
    assert B.described("Golf Club Loft | 56 Degrees\nBrand | WENGH\nBrand Name | WENGH") == ["WENGH"]
    assert B.described("브랜드: pgm 품목 번호: MTG025") == ["pgm"]
    assert B.described("Brand | 69\nBrand | 69 Golf") == ["69 Golf"]                         # a bare number: no
    assert B.described("Brand | PGF LABS FORGING THE FUTURE OF GOLF\nBrand | PGF LAB") == ["PGF LAB"]
    assert B.described("Brand | 골프\nbrand new design") == []
    assert B.decide("골프 웨지 세트", None, [], ["EVEN EVEN EVEN"], [], "Brand | WENGH") == (
        "WENGH", "description_row", [])


def test_a_generic_word_is_never_a_shop_brand():
    # 2026-11-13: "주니어" in three brand rows became a shop brand, then the brand of 74 junior titles
    prepared = [{"product": {"brand_ko": B.clean("주니어"), "brand_source": "specs:브랜드"}},
                {"product": {"brand_ko": "인파로", "brand_source": "specs:브랜드"}}]
    assert B.shop_brands(prepared) == ["인파로"]
    assert B.decide("초등학생골프채 주니어 드라이버 퍼터", None, ["인파로"], [])[1] == "none"


@pytest.mark.parametrize("word", ["골프", "골프 용품", "골프클럽", "GOLF", "Golf", "스포츠", "남성용", "여성용", "남녀공용",
                                  "ㅊ", "정식수입정품 또는 정식제조정품", "브랜드없음", "제조자 미상",
                                  "UnKnown_ピン", "UnKnown_ヨネックス"])
def test_the_sport_is_no_brand(word):
    # 10979283479, 2026-11-14: "골프" in the 브랜드 row became a shop brand, then the brand of every title saying 골프
    # (55 products published with the vendor "Golf"); a record prepared before, and the dictionary's "골프" -> "Golf"
    assert B.clean(word) is None
    prepared = [{"product": {"brand_ko": word, "brand_source": "specs:브랜드"}},
                {"product": {"brand_ko": "인파로", "brand_source": "specs:브랜드"}}]
    assert B.shop_brands(prepared) == ["인파로"]
    assert B.leading("골프 주니어 세트 인파로", [word, "인파로"]) is None
    assert B.clean("아화골프") == "아화골프" and B.clean("골프존") == "골프존"     # a name with the word stays
    assert B.clean("Artist Unknown") == "Artist Unknown"                    # C23: only Naver's "UnKnown_…" placeholder


def test_the_origin_names_no_partner_or_mall():
    assert B.distributors("중국(협력사)") == []
    assert B.distributors("중국(해외몰)") == []
    assert B.distributors("중국(새롭다 협력사)") == ["새롭다"]


def test_a_spec_tables_headings_are_no_latin_brand():
    rows = ["DEGREE LOFT"] * 6 + ["BEN SAYERS"] * 5                    # 13024208178
    assert B.decide("주니어 세트", None, [], rows)[:2] == ("BEN SAYERS", "images_text_latin")
    assert B.decide("주니어 세트", None, [], ["DEGREE LOFT"] * 6)[1] == "none"


def test_generic_is_no_brand():
    """2026-11-15: two Bermuda wedge sets (13370440703, 13099713088) went out under the vendor "Generic"."""
    import brand_fallback as bf
    assert bf.clean("Generic") is None and bf.clean("generic") is None and bf.clean("제네릭") is None
    assert bf.clean("Generic Golf Co") == "Generic Golf Co"                   # only the whole value


def test_other_brand_and_the_word_brand_are_no_brand():
    """2026-11-17: "기타 BRAND" went out as the vendor "Other BRAND" (12789751830) and "상표" as "Brand" (12619693409)."""
    import brand_fallback as bf
    for word in ("기타 BRAND", "기타 brand", "기타브랜드", "기타", "상표", "브랜드"):
        assert bf.clean(word) is None, word
    assert bf.clean("상표골프") == "상표골프" and bf.clean("기타스") == "기타스"         # only the whole value


def test_a_korean_brand_inside_a_longer_word_is_no_brand_of_the_title():
    """2026-11-15: 이디스 (Edis) was read in "시니어 레이디스" (ladies), a Majek K5 set (13469043292) went out as Edis;
    기가 in "성장기 가슴패드". A Korean brand counts where a word starts, as in the images."""
    import brand_fallback as bf
    brands = ["이디스", "기가", "야마토", "PRECISE"]
    assert bf.in_title("시니어 레이디스 골프 웨지 세트 52 56 60도", brands) == []
    assert bf.in_title("스포츠브라 주니어 성장기 가슴패드", brands) == []
    assert bf.in_title("이디스 주니어 골프 세트", brands) == ["이디스"]
    assert bf.in_title("[야마토] 웨지 세트", brands) == ["야마토"] and bf.in_title("야 마 토 웨지", brands) == ["야마토"]


def test_a_latin_brand_read_once_in_a_slogan_is_no_brand_of_the_images():
    """2026-11-15: "PRECISE AIMING FEEDBACK" in a description image made PRECISE (a real shop brand) the vendor of a
    XINGGM wedge set (13830322401). A lone logo row, or the brand twice, still counts."""
    import brand_fallback as bf
    brands = ["PRECISE", "XXIO"]
    assert not bf.in_images(["PRECISE AIMING FEEDBACK", "로프트 52 56"], brands)
    assert bf.in_images(["PRECISE", "로프트 52"], brands) == {"PRECISE": 1}
    assert bf.in_images(["PRECISE 정밀 웨지 세트"], brands) == {"PRECISE": 1}                 # Hangul in the row
    assert bf.in_images(["PRECISE AIMING FEEDBACK", "PRECISE GOLF"], brands) == {"PRECISE": 2}


def test_a_title_that_starts_with_a_golf_brands_stem():
    """C27 (2026-11-17, the wedge-set review): "Vice Golf" / "미스테리 골프" whose stem starts the title (13830312401
    "Vice Boost Plus 남성 골프 웨지 세트", 13000456333 "미스테리 R라인 웨지 세트") was not found: the shop brand is
    not in the title whole, the dictionary's name does not start it."""
    assert B.decide("Vice Boost Plus 남성 골프 웨지 세트", None, ["Vice Golf"], []) == ("Vice Golf", "title_stem", [])
    assert B.decide("미스테리 R라인 웨지 세트 52도,57도 골프채", None, [], [], ["미스테리 골프"]) == (
        "미스테리 골프", "title_stem", [])
    assert B.decide("VICE 프로 웨지", None, ["Vice Golf"], [])[1] == "title_stem"          # any case
    # a stem too short (Latin under four letters, Hangul under three), not at the start, inside a longer word
    assert B.decide("AGX 웨지 세트", None, ["AGXGOLF"], [])[1] == "none"
    assert B.decide("기가 웨지 세트", None, [], [], ["기가골프"])[1] == "none"
    assert B.decide("웨지 세트 Vice Boost", None, ["Vice Golf"], [])[1] == "none"
    assert B.decide("Vicex 웨지 세트", None, ["Vice Golf"], [])[1] == "none"
    assert B.decide("미스테리아 웨지 세트", None, [], [], ["미스테리 골프"])[1] == "none"
    # a step before it wins: the shop brand whole in the title
    assert B.decide("Vice Golf 웨지 세트", None, ["Vice Golf"], [])[:2] == ("Vice Golf", "title")


def test_a_generic_brand_row_takes_the_makers_row():
    """C31 (2026-11-17, the wedge-set review): Amazon's "Brand | Generic" with "Manufacturer | Alpha Golf" (13382512411)
    went out with no brand; the maker is taken as written when every Brand row names no firm."""
    desc = "Brand | Generic\nManufacturer | Alpha Golf\nBrand | Generic"
    assert B.described(desc) == ["Alpha Golf"]
    assert B.decide("골프 웨지 세트", None, [], [], [], desc) == ("Alpha Golf", "description_row", [])
    assert B.described("Brand Name | Generic\nManufacturer | Bermuda Golf Company") == ["Bermuda Golf Company"]
    # a factory or a trader is no brand; a real Brand row wins over the maker; no Brand row: the maker is not read
    assert B.described("Brand | Generic\nManufacturer | Shenzhen Golf Technology Co., Ltd.") == []
    assert B.described("Brand | Generic\nManufacturer | Xiamen Sports Trading") == []
    assert B.described("Brand | WENGH\nManufacturer | Alpha Golf") == ["WENGH"]
    assert B.described("Manufacturer | Alpha Golf") == []
    assert B.described("Brand | Generic\nManufacturer | Generic") == []


def test_the_release_row_names_the_brand_the_title_starts_with():
    """C03 (2026-11-17, the wedge-set review): agency 100217952 writes the brand in the notice's 동일 모델의 출시연월
    row ("USPA" for "(병행) USPA P200T 웨지세트", 13582215582); the last step before 노브랜드."""
    title = "(병행) USPA P200T 웨지세트 (Aw Sw) R WA3640999"
    assert B.decide(title, None, [], [], [], None, "USPA") == ("USPA", "release_row", [])
    assert B.decide("(병행) 페스트니스 웨지세트 50도 56도", None, [], [], [], None, "페스트니스")[:2] == (
        "페스트니스", "release_row")
    # a date, a page pointer, no firm, a word the title does not start with: no brand
    for value in ("2024.03", "상세설명참조", "매월생산", "BridgeStone", "골프", ""):
        assert B.decide("(병행) USPA P200T 웨지세트", None, [], [], [], None, value)[1] == "none", value
    assert B.release_brand("BridgeStone", "(병행) 브리지스톤 투어B 웨지세트") is None
    # a step before it wins: the description's Brand row
    assert B.decide(title, None, [], [], [], "Brand | Mystery", "USPA")[:2] == ("Mystery", "description_row")


def test_a_brand_that_is_the_sellers_shop_gives_way_to_the_titles_brand():
    """C02 (2026-11-17, the wedge-set review): the brand row 메가스피어 is the seller's shop (13245513614, "PGM 왼손 웨지
    골프채세트 …"); 제우스골프, the shop, as the maker of a 팀요시무라 set (10149539327). Exact equality with the shop's
    name, another brand in the title, no 조합 and no part's maker."""
    stores = {"m": {"메가스피어"}}
    assert B.store_named("메가스피어", "PGM 왼손 웨지 골프채세트 56도 60도", {"메가스피어"}, ["PGM"])
    assert not B.store_named("아화골프", "아화골프 주니어 세트", {"아화골프"}, ["아화골프", "PGM"])   # its own brand
    assert not B.store_named("US키즈골프", "주니어 골프 세트 7세", {"us키즈골프"}, ["PGM"])           # no other brand
    assert not B.store_named("메가스피어", "야마하 핑 조합 골프채", {"메가스피어"}, ["야마하"])        # a combination
    assert not B.store_named("메가스피어", "웨지 세트 다이나믹골드 S200", {"메가스피어"}, ["다이나믹골드"])  # a shaft
    assert not B.store_named("메가", "PGM 웨지 세트", {"메가스피어"}, ["PGM"])                      # not exact
    product = {"title_ko": "PGM 왼손 웨지 골프채세트 56도 60도", "brand_ko": "메가스피어", "brand_source": "specs:브랜드",
               "options": [], "facts": [], "specs": [], "personalization": [], "addons": [], "reviews": []}
    p = {"key": "m", "notes": [], "product": product, "texts": []}
    assert B.fill([p], lambda k: [], {}, _texts, ["PGM"], stores=stores) == 1
    assert (product["brand_ko"], product["brand_source"]) == ("PGM", "title_known")
    assert p["notes"][-1]["detail"] == "title_known: PGM; not the seller's shop 메가스피어"
    kept = {"key": "m", "notes": [], "product": {**product, "brand_ko": "메가스피어", "brand_source": "specs:브랜드"}}
    assert B.fill([kept], lambda k: [], {}, _texts, ["PGM"], {"m": "Megasphere"}, stores=stores) == 1   # the owner's
    assert kept["product"]["brand_ko"] == "Megasphere"


def _prepared_fixture(pid):
    """A real collected chipper (fixtures/collected/<pid>.json) through transform.prepare, as run_transform does."""
    import json
    import os

    from transform import prepare
    from transform_shops import rules_for
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "fixtures", "collected", pid + ".json"), encoding="utf-8") as f:
        return json.loads(json.dumps(prepare(json.load(f), rules_for("fairwardgolf"), "50002784-fixtures", 1),
                                     ensure_ascii=False))


@pytest.mark.parametrize("word", ["brand", "Brand", "BRAND", "브랜드.", "brand.", "치퍼", "칩퍼", "Chipper", "CHIPPER", "치퍼 CEAF"])
def test_the_word_brand_and_the_chipper_are_no_brand(word):
    """2026-11-18, the chipper review: rakuraku00 writes 브랜드=brand and 제조사=brand (9991649397, 9993129226,
    9993149923 went out as the vendor "brand", "brand CH809 Left-Handed Chipper"); 11158899277's rows say 치퍼, which
    became a shop brand and then the vendor "Chipper" of every title saying 치퍼 (MAZEL 10179980640, Pinemeadow
    13478213249, 7518807949, CHIPPER Lab 11664750138)."""
    assert B.clean(word) is None
    prepared = [{"product": {"brand_ko": word, "brand_source": "specs:브랜드"}},
                {"product": {"brand_ko": "월드이글", "brand_source": "specs:브랜드"}}]
    assert B.shop_brands(prepared) == ["월드이글"]                    # a record prepared before the rule
    assert B.decide("치퍼 칩퍼 어프로치웨지 시니어 칩퍼터 37도 CHIPPER", None, B.shop_brands(prepared), [],
                    [word])[1] == "none"                             # nor the dictionary's 치퍼 -> Chipper


def test_a_name_with_the_word_stays():
    assert B.clean("CHIPPER Lab") == "CHIPPER Lab" and B.clean("치퍼랩") == "치퍼랩"   # the maker of 11664750138
    assert B.clean("MAZEL 치퍼") == "MAZEL" and B.clean("Brandon") == "Brandon" and B.clean("브랜드명") == "브랜드명"
    # the chipper words end at a word (the review of 569b77f): a maker's 치퍼랩 is not cut mid-word, nor "치퍼 랩" lost
    assert B.clean("XYZ 치퍼랩") == "XYZ 치퍼랩" and B.clean("치퍼 랩") == "치퍼 랩"
    assert B.clean("XYZ 치퍼용") == "XYZ" and B.clean("XYZ 칩퍼터") == "XYZ" and B.clean("칩퍼터") is None


@pytest.mark.parametrize("pid", ["9991649397", "11158899277"])
def test_a_placeholder_row_leaves_the_brand_to_the_fallback(pid):
    """The real lines: neither the 브랜드 nor the 제조사 row ("brand" / "치퍼") is the brand or a spec row; the fallback
    takes the title's maker (월드 이글 CH809, as the shop's World Eagle) or none (일본 골프 치퍼: 노브랜드)."""
    p = _prepared_fixture(pid)
    assert p["product"]["brand_ko"] is None
    assert not [r for r in p["product"]["specs"] or [] if r["label_ko"] in ("브랜드", "제조사")]
    B.fill([p], lambda key: [], {}, _texts, known=["월드이글"])
    want = {"9991649397": ("월드이글", "title_known"), "11158899277": (B.NO_BRAND, "none")}[pid]
    assert (p["product"]["brand_ko"], p["product"]["brand_source"]) == want


def test_a_one_syllable_brand_ends_its_word_in_the_title():
    """2026-11-18, the chipper review: the shop brand 핑 (PING) was read in 핑크 (pink): 15 Intech EZ Roll / Extreme 5
    chippers (13241334423, 13762752610, ...) and the junior set 13848307900, published as PING. The real titles."""
    shop = ["무쯔미혼마", "마젤", "온오프", "핑"]
    for title in ["여성용 핑크 세트 골프채 7번아이언 주니어골프채 연습용 카본 클럽 샤프트",
                  "인텍 이지 롤 시니어 여성 오른손 핑크 골프 치퍼 - 33 인치",
                  "여성용 익스트림 5 골프 치퍼 36도 유틸리티 웨지 핑크 그래파이트 샤프트"]:
        assert B.in_title(title, shop) == []
    assert B.in_title("핑 PING 여성 G LE 3 골프채", shop) == ["핑"]             # 13110012279, a real PING
    assert B.in_title("핑골프 치퍼", shop) == ["핑"] and B.in_title("핑(골프) 치퍼", shop) == ["핑"]
    assert B.in_title("핑크 그립 핑 치퍼", shop) == ["핑"]                          # the word, not the colour
    assert B.in_title("SW 마젤치퍼 골프치퍼", shop) == ["마젤"]                     # two syllables: a word start only
    assert B.in_title("시니어 레이디스 세트", ["이디스"]) == []                       # as before (13469043292)
    assert B.in_title("핑크 무쯔미혼마 치퍼", ["무쯔미혼마", "혼마", "핑"]) == ["무쯔미혼마"]   # 혼마 not inside it


def test_a_brand_row_keeps_the_name_without_the_chipper():
    """2026-11-18, the chipper review: "Brand Name | Money Club Chipper" made 18 chippers the vendor "Money Club
    Chipper" (13551974523, 13552012620), 2 others "Money Club"; a Korean name the cut would shorten stays whole."""
    assert B.described("Brand Name | Money Club Chipper\nManufacturer | Money Club") == ["Money Club"]
    assert B.described("브랜드 | 머니 클럽") == ["머니 클럽"]
    assert B.described("Brand | MAZEL 치퍼") == ["MAZEL"]
    assert B.described("Brand | CHIPPER Lab") == ["CHIPPER Lab"]


def test_a_sellers_shop_glued_to_the_chipper_gives_way():
    """2026-11-18, the chipper review: MAZEL C9 went out as the sellers' shops 스완굿즈 / 옐로스완 / 옐로래빗
    (13861214656, 12896056499, 13393153836): the title glues the maker to 치퍼 ("SW 마젤치퍼 골프치퍼")."""
    known = ["마젤", "MAZEL", "스완굿즈"]
    assert B.store_named("스완굿즈", "SW 마젤치퍼 골프치퍼", {"스완굿즈", "블랙스완"}, known)
    assert B.store_named("옐로스완", "YS 마젤치퍼 골프치퍼 골프용품 남성골프채", {"옐로스완"}, known)
    assert not B.store_named("옐로스완", "YS 골프치퍼 골프용품", {"옐로스완"}, known)        # no other brand
    assert not B.store_named("옐로스완", "YS 치마젤 치퍼", {"옐로스완"}, known)              # not a word start


@pytest.mark.parametrize("name", ["수수협력사 co.", "수수랜드협력사.co.", "수수 협력사 Co", "수수협력사"])
def test_a_partner_phrase_with_co(name):
    """2026-11-18, the chipper review: the shop 수수 writes "수수협력사 co." in 브랜드, 제조사 and 원산지's brackets
    (13800679830 went out as the vendor "Susu Partner Co."; 13841633023 "수수랜드협력사.co.")."""
    store = {"name": "글로벌수수", "business": {"legal_name": "수수"}}
    assert B.clean(name) in ("수수", "수수랜드")
    assert B.resellers_own(name, name, store) is (B.clean(name) == "수수")
    assert B.clean("Golf Co.") == "Golf Co."                                          # a firm's Co. stays


def test_the_sellers_own_shop_is_no_importer():
    """2026-11-18: 원산지 "중국산(수수협력사 co.)" by the shop 수수, "중국산(프롬 조이 협력사)" by the shop 조이프롬
    (12657977112): the images' maker comes next (벤세이어스, read 9 times on 13800679830's images)."""
    rows = ["벤세이어스M5치퍼", "벤세이어스 정품", "BEN SAYERS"]
    assert B.decide("M5 골프 치퍼 라운딩 주변 어프로치 연습 골프채 그린 실버", "중국산(수수협력사 co.)", ["벤세이어스"],
                    rows, store={"글로벌수수", "수수"})[:2] == ("벤세이어스", "images_text")
    assert B.decide("주니어아이언", "중국산(프롬 조이 협력사)", [], [], store={"조이프롬"})[:2] == (B.NO_BRAND, "none")
    assert B.decide("주니어아이언", "일본산(혼마코리아)", [], [], store={"조이프롬"})[:2] == ("혼마코리아", "origin")


def test_a_pages_section_heading_is_no_latin_brand():
    # 13848307900, 2026-11-18: "DETAILED DESIGN" read 10 times once 핑크 no longer gave the junior set PING
    assert B.decide("여성용 핑크 세트 골프채 7번아이언", "기타/해외", ["핑"], ["DETAILED DESIGN"] * 10)[:2] == (
        B.NO_BRAND, "none")


def test_a_reselling_shops_partner_phrase_on_the_real_line():
    """13800679830 (the real line): 브랜드 and 제조사 "수수협력사 co." by the shop 수수 name no brand; the fallback
    reads the images (here: a few of its OCR rows)."""
    p = _prepared_fixture("13800679830")
    assert p["product"]["brand_ko"] is None
    other = {"key": "b", "notes": [], "product": {"brand_ko": "벤세이어스", "brand_source": "specs:브랜드"}}
    B.fill([p, other], lambda key: ["벤세이어스M5치퍼", "BEN SAYERS"], {p["key"]: "중국산(수수협력사 co.)"}, _texts,
           stores={p["key"]: {"글로벌수수", "수수"}})
    assert (p["product"]["brand_ko"], p["product"]["brand_source"]) == ("벤세이어스", "images_text")


# 2026-11-19, the knit cardigan pilot: the shop's own brand, from its own texts (OCR rows as read)
GREHIP = {"name": "그레힙", "slug": "grehip", "business": {"legal_name": "주식회사 단아한뷰"}}
TEE_AND = {"name": "티앤드 골프", "slug": "tee_and", "business": {"legal_name": "티앤드"}}


def test_a_shop_whose_slug_its_images_repeat_sells_its_own_brand():
    rows = ["grehip / 본판매처는그레힘에서직접운영하는공식정품판매처입니다.", "grehip", "GREHIP OFFICIAL SHOP",
            "grehip / grehip / grehip / grehip"]
    assert B.own_brand_shown(GREHIP, rows) == "그레힙"


def test_a_shop_that_calls_itself_a_brand():
    rows = ["골프웨어 브랜드 티앤드입니다.", "EVER YDAY", "EVER YDAY", "EVER YDAY", "EVER YDAY", "EVER YDAY"]
    assert B.own_brand_shown(TEE_AND, rows) == "티앤드 골프"
    # before the slogan the images repeat (images_text_latin): 11519647149 went out as the vendor "EVER YDAY"
    assert B.decide("여성골프니트집업 가디건 간절기 점퍼", None, [], rows, [], None, None, set(), TEE_AND)[:2] == (
        "티앤드 골프", "shop_wordmark")


def test_a_shop_that_does_not_show_its_name_is_no_brand():
    assert B.own_brand_shown(GREHIP, ["여성 니트 가디건", "grehip"]) is None            # once is not a wordmark
    assert B.own_brand_shown({"name": "골프아울렛", "slug": "golf_outlet"}, ["golf outlet"] * 5) is None  # filler slug
    assert B.own_brand_shown(None, ["브랜드 그레힙"]) is None


def test_a_stronger_step_wins_over_the_shops_wordmark():
    """Placed first, the step took 8 clubs' brands (TaylorMade read in the images, a Kirkland description row): it
    comes after them."""
    rows = ["TaylorMade", "TaylorMade", "bluenotion", "bluenotion", "bluenotion"]
    shop = {"name": "블노션", "slug": "bluenotion"}
    assert B.decide("드라이버 헤드커버", None, ["TaylorMade"], rows, [], None, None, set(), shop)[:2] == (
        "TaylorMade", "images_text")


def test_a_resellers_address_and_notice_are_no_wordmark():
    """The 2026-11-19 review: 56 club resellers' banners repeat their slugs in URLs, mails and Kakao ids."""
    shop = {"name": "렉스골프", "slug": "rexgolf"}
    assert B.own_brand_shown(shop, ["www.rexgolf.co.kr", "rexgolf@naver.com", "카톡 rexgolf16", "rexgolf.com"]) is None
    tokyo = {"name": "도쿄피아", "slug": "tokyopia"}
    assert B.own_brand_shown(tokyo, ["도쿄피아는 미즈노 공식 판매처입니다", "도쿄피아 100% 정품만 취급"]) is None
    assert B.own_brand_shown(GREHIP, ["그레힙 공식 스토어"]) == "그레힙"


# 2026-11-20, the knit cardigan review: an address in 원산지's brackets is no importer
@pytest.mark.parametrize("origin", ["국산(서울특별시 동대문구)", "국산(인천광역시 서구)",      # 8212382236, 5932679597
                                    "국산(서울특별시 강남구)", "국산(대전광역시 서구)", "국산(부산광역시 사상구)",
                                    "국산(경기도 안양시)", "중국(홍콩)", "중국산(인도네시아 등)"])
def test_an_address_or_a_country_in_the_origin_is_no_distributor(origin):
    assert B.distributors(origin) == []


def test_a_firm_in_the_origin_stays_beside_the_address_rule():
    assert B.distributors("중국산(DGB)") == ["DGB"]                                  # 10972881555
    assert B.distributors("중국산(지아이엘)") == ["지아이엘"]                          # 7518807949
    assert B.distributors("일본산(THE SIXTY NINERS JAPAN)") == ["THE SIXTY NINERS JAPAN"]   # 3807654657
    assert B.distributors("중국산(비트리)") == ["비트리"]                             # one word ending in 리: a firm
    assert B.distributors("일본산(이토보리)") == ["이토보리"]


def test_the_camel_breeze_cardigan_with_an_address_origin_is_the_shops_label():
    """8212382236 went out as the vendor "Dongdaemun-gu, Seoul": its 브랜드 row "카멜브리즈 협력업체" was dropped; never the
    address. 2026-11-21 (the owner: fix the brands): in apparel the title starting with the shop's name is its label."""
    assert B.decide("카멜브리즈 GQ 여성 배색 골프 가디건", "국산(서울특별시 동대문구)", [], [], [], None, None,
                    {"카멜브리즈", "올라운드"}, {"name": "카멜브리즈", "slug": "camelbreeze"})[:2] == ("카멜브리즈",
                                                                                        "shop_label")


CAMEL = {"name": "카멜브리즈", "slug": "camelbreeze", "business": {"legal_name": "올라운드"}}
NATURAL = {"name": "내추럴모드", "slug": "naturalmode", "business": {"legal_name": "내추럴드레스"}}


def test_a_slogan_is_no_brand_when_the_shops_own_label_row_was_dropped():
    """11573884405 (브랜드 카멜브리즈, 제조사 "카멜브리즈 협력업체") went out as "EVER YDAY", 11442719270 (내추럴모드,
    "내추럴모드협력사") as "WHITE TEE": the OCR rows as read. Their own label row was dropped (resellers_own)."""
    camel = ["EVERYDAY", "EVER YDAY", "EVER YDAY", "EVER YOAY", "EVER YOAY", "EVER YDAY", "EVER YDAY", "EVER YDAY"]
    assert B.resellers_own("카멜브리즈", "카멜브리즈 협력업체", CAMEL)
    # 2026-11-22 (the men's tops pilot): 자체브랜드 (our own brand) is the shop's own label too: 케간지골프's sweatshirts
    kgang = {"name": "케간지골프", "business": {"legal_name": "케간지골프"}}
    assert B.resellers_own("자체브랜드", "", kgang) and B.resellers_own("자체 브랜드", None, None)
    assert B.decide("남성 라운드넥 긴팔 골프 맨투맨 블랙 로고 패턴 케간지골프", "중국(광저우)", [], [], [], None, None,
                    set(), kgang, own_row=True)[:2] == ("케간지골프", "shop_label")
    assert B.distributors("중국(광저우)") == [] and B.distributors("중국(중국 광저우 / 청도시)") == []
    assert B.distributors("중국산(인파로)") == ["인파로"]
    # 2026-11-21 (the second windbreaker pilot, the owner: fix the brands): the dropped row is the shop's own label in
    # apparel (a contract factory sews it), never the slogan
    assert B.decide("[카멜브리즈]썸씽 골프집업 여성골프 니트집업 가디건", "국산", [], camel, [], None, None,
                    {"카멜브리즈", "올라운드"}, CAMEL, own_row=True)[:2] == ("카멜브리즈", "shop_label")
    natural = ["White Tee"] * 6 + ["EVER YOAY", "EVER YDAY", "EVER YOAY", "EVERYDAY", "EVER YOAY"]
    assert B.resellers_own("내추럴모드", "내추럴모드협력사", NATURAL)
    assert B.decide("여성골프가디건 여자골프니트 빅사이즈골프웨어 집업", "중국산(중국산)", [], natural, [], None, None,
                    {"내추럴모드", "내추럴드레스"}, NATURAL, own_row=True)[:2] == ("내추럴모드", "shop_label")
    # without the dropped row the Latin step is as before (BEN SAYERS on 13425122164)
    assert B.decide("여성골프가디건", None, [], natural, [], None, None, set(), NATURAL)[:2] == (
        "WHITE TEE", "images_text_latin")


def test_fill_passes_the_dropped_own_row_to_decide():
    rows = ["EVER YDAY"] * 6
    prepared = [{"key": k, "product": {"brand_ko": None, "brand_source": None, "title_ko": "여성 니트 가디건"},
                 "notes": [], "texts": []} for k in ("a", "b")]
    B.fill(prepared, lambda key: rows, {}, lambda product: [], own_rows={"a"})
    assert [(p["product"]["brand_ko"], p["product"]["brand_source"]) for p in prepared] == [
        (B.NO_BRAND, "none"), ("EVER YDAY", "images_text_latin")]


@pytest.mark.parametrize("name, want", [
    ("자체제작 상품", None), ("자체 제작", None), ("자체제작", None),                     # 7309508576 (2026-11-21)
    ("자체브랜드", None), ("자체 브랜드", None),                                         # 9723948321 (2026-11-22)
    ("Y", None), ("N", None),                                                           # 5850493575 (2026-11-22)
    ("필드가OEM", "필드가"), ("주식회사 더살림oem", None), ("(주)대한ODM", None),          # 10780424641, 10669638240
    ("벤시아 협력업체(PG골프클럽)", "벤시아"),                                               # 11174080985
    ("PXG", "PXG"), ("루이까스텔", "루이까스텔"),
    ("901MOEM", "901MOEM"), ("POEM", "POEM"), ("진월드스타 OEM", "진월드스타"),             # OEM never inside a name
    ("현대백화점", None), ("하프클럽mall", None),                                             # a store is no label
])
def test_in_house_oem_and_a_partners_factory_are_no_brand(name, want):
    """2026-11-21, the second windbreaker pilot: vendors "In-House Product", "Fieldga OEM", "The Sallim OEM" and
    "Bensia Partner (PG Golf Club)" reached the drafts."""
    assert B.clean(name) == want


def test_the_title_starting_with_the_shops_name_is_its_label_only_in_apparel():
    """락골프 8643564529 and 수아무아 10669638240 (2026-11-21): no brand row, the title starts with the shop's name: the
    shop's label where `shop` is given (a category with own_brand_wordmark); a club shop (no `shop`) stays none."""
    rak = {"name": "락골프", "slug": "rakgolf"}
    assert B.decide("락골프 여성 프릴 후드 점퍼 바람막이", "국산", [], [], [], None, None, {"락골프"}, rak)[:2] == (
        "락골프", "shop_label")
    assert B.decide("[락골프] 여성 프릴 후드 점퍼", "국산", [], [], [], None, None, {"락골프"}, rak)[:2] == (
        "락골프", "shop_label")
    assert B.decide("락골프 여성 프릴 후드 점퍼 바람막이", "국산", [], [], [], None, None, {"락골프"}, None)[:2] == (
        B.NO_BRAND, "none")
    assert B.decide("여성 프릴 후드 점퍼 락골프", "국산", [], [], [], None, None, {"락골프"}, rak)[:2] == (B.NO_BRAND, "none")


def test_the_shops_own_label_comes_before_a_brand_its_photos_show():
    """봉선댁 6465420393 (2026-11-21): its 브랜드 row (the shop) dropped, "Volvik" on a prop in 3 photos became the vendor."""
    shop = {"name": "봉선댁", "slug": "bongseondaek"}
    assert B.decide("여성 골프 맨투맨", "국산", ["볼빅"], ["Volvik 볼빅"], ["볼빅"], None, None, {"봉선댁"}, shop,
                    own_row=True)[:2] == ("봉선댁", "shop_label")


def test_a_company_form_is_no_part_of_the_shops_legal_name():
    """김영주골프's store, legal name "(주) 한앤코" (6521205918, 2026-11-21): its maker "한앤코 협력업체" is its own."""
    store = {"name": "김영주골프", "business": {"legal_name": "(주) 한앤코"}}
    assert B.resellers_own("김영주골프", "한앤코 협력업체", store) and B.resellers_own("한앤코", "한앤코 협력업체", store)


@pytest.mark.parametrize("origin", ["중국산(사입)", "중국산(수입)", "국산(국내제작)", "국산(국내 제작)", "중국(OEM)"])
def test_how_the_goods_were_sourced_is_no_brand(origin):
    """promore 4954391160 (2026-11-24, Golf Pants): 원산지 "중국산(사입)" (wholesale-bought) became the brand 사입."""
    assert B.distributors(origin) == []
    assert B.distributors("중국산(사입/프로모어)") == ["프로모어"]
    assert B.clean("사입") is None and B.clean("국내제작") is None


def test_a_season_phrase_names_no_firm():
    """The stand-bag 100 review, 2026-11-27, 13488140075: 26년신상 ("new for 2026") in the 브랜드 and 제조사 rows went out as
    the vendor "New for 26"; no firm there, the title's maker 테일러메이드 is the brand."""
    for v in ("26년신상", "26년 신상", "2026년형 신상품", "신상", "신제품", "NEW", "New Arrivals", "26년신상."):
        assert B.clean(v) is None, v
    assert B.clean("Newton") == "Newton" and B.clean("뉴발란스") == "뉴발란스"
    prepared = [{"product": {"brand_ko": b, "brand_source": "specs:브랜드"}} for b in ("26년신상", "테일러메이드")]
    brands = B.shop_brands(prepared)
    assert brands == ["테일러메이드"]
    assert B.decide("26년신상 테일러메이드 프로 TF531 골프 스탠드백 경량 캐디백", None, brands, []) == \
        ("테일러메이드", "title", [])


def test_a_warranty_phrase_names_no_brand():
    """The stand-bag 100 review, 2026-11-27, 13454840028: the shop brand 월드 read in the AS notice's "월드 워런티" (world
    warranty) made a VESSEL Player 5.0 World Eagle; a brand followed by 워런티 still counts."""
    rows = ["[AS 및 배송 안내]", "해외직구 상품은 국내 AS가 불가하며, 월드 워런티 적용 상품에 한해 예외 적용됩니다.",
            "VVESSEL", "VESSEL"]
    assert B.in_images(rows, ["월드"]) == {}
    assert B.in_images(["World Warranty included"], ["World"]) == {}
    assert B.decide("베젤 VESSEL 플레이어 5.0 스탠드백", None, ["월드"], rows) != ("월드", "images_text", [])
    assert B.in_images(["월드 정품", "타이틀리스트 워런티"], ["월드", "타이틀리스트"]) == {"월드": 1, "타이틀리스트": 1}


@pytest.mark.parametrize("row", ["구매대행", "해외 구매대행", "병행수입", "2색 체크보스턴백 골프백 수영가방 운동가방 여행가방 스포츠백"])
def test_an_agency_or_a_title_in_the_brand_row_is_no_brand(row):
    # 2026-11-29, the Boston bags' pilot of 30: 8860143985 "구매대행" and 8308979505's title went out as vendors
    assert B.clean(row) is None


@pytest.mark.parametrize("row", ["2XU", "PXG", "제이버니"])
def test_a_brand_starting_with_a_digit_stays(row):
    assert B.clean(row) == row


@pytest.mark.parametrize("row", ["UnKnown", "UnKnown ルコックスポルティフゴルフ", "UnKnown_ピン", "le", "The"])
def test_naver_unknown_and_a_lone_article_are_no_brand(row):
    # 2026-11-29, the Boston bags' 100: vendors "UnKnown", "UnKnown ルコック..." and "le"
    assert B.clean(row) is None


@pytest.mark.parametrize("row", ["Artist Unknown", "Le Coq Sportif", "Lecoq"])
def test_a_name_with_those_words_stays(row):
    assert B.clean(row) == row


@pytest.mark.parametrize("row", ["자사", "해외브랜드", "두줄라인 보스턴백 골프백 운동 여행 캠핑 등산 테니스 방수 가벼운 보조 가방"])
def test_own_company_overseas_brand_and_a_title_are_no_brand(row):
    # 2026-11-29, the Boston bags' 100: vendors "Own Brand", "Overseas Brand", "Two-Stripe Boston Bag"
    assert B.clean(row) is None


@pytest.mark.parametrize("row", ["Golf Bag Co", "가방의 신"])
def test_short_names_with_those_words_stay(row):
    assert B.clean(row) == row


def test_polo_is_never_found_in_a_title():
    # 2026-11-29: 폴로 (a shop brand from a Boston bag's brand row) read in polo-shirt titles
    assert B.in_title("남성 골프웨어 스판 카라 긴팔 티셔츠 폴로티 기능성 피케", ["폴로", "타이틀리스트"]) == []
    assert B.in_title("POLO shirt golf", ["Polo"]) == []


def test_head_is_never_found_in_a_title_or_the_images():
    # 2026-12-02, the character headcovers' 30: 헤드 (a shop brand from two covers' 브랜드 row) read in 헤드커버 titles
    # and in "드라이버 헤드" of junior clubs' images
    assert B.in_title("케이로 동물 드라이버 우드 유틸리티 헤드 커버 다양한 애니멀 캐릭터", ["헤드", "케이로"]) == ["케이로"]
    assert B.in_title("곰돌이 캐릭터 드라이버 헤드커버", ["헤드", "HEAD"]) == []
    assert B.leading("헤드커버 곰 캐릭터", ["헤드"]) is None
    assert not B.in_images(["드라이버 헤드 소재", "HEAD COVER", "헤드 헤드 헤드"], ["헤드", "HEAD"])
    assert B.in_images(["인파로 헤드 인파로"], ["헤드", "인파로"]) == {"인파로": 2}


def test_a_product_held_for_a_license_gives_no_shop_brand():
    # 2026-12-02: 13703999627 (brand row 스타벅스, held character_license_unknown) made a raincoat Starbucks
    held = {"product": {"brand_ko": "스타벅스", "brand_source": "specs:브랜드"},
            "held": [{"code": "character_license_unknown", "detail": "x"}]}
    kept = {"product": {"brand_ko": "볼빅", "brand_source": "specs:브랜드"}, "held": [{"code": "price_unknown"}]}
    assert B.shop_brands([held, kept]) == ["볼빅"]


# ---- the rangefinders' review (2026-11-30): the importer, a unit label and the title's own brand -------------------
def _line(pid):
    """A real collected line (fixtures/collected/<id>.json): its title and its 원산지 as the page states it."""
    import json
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "collected", pid + ".json")
    with open(path, encoding="utf-8") as f:
        line = json.load(f)
    origin = (((line.get("specs") or {}).get("facts") or {}).get("origin") or {}).get("value")
    return line["details"]["name"], origin


RANGEFINDER_BRANDS = ["UNI-T", "부쉬넬", "니콘", "보이스캐디", "캐디톡", "TUSITA", "EENOUR", "DUKA", "PGM", "GYMAX",
                      "인파로", "inpa.ro"]


def test_an_importer_in_the_origin_gives_way_to_the_latin_brand_leading_the_title():
    """4977429739: "SNDWAY 골프 터치스크린 레이저 측정기 SW800B", origin "중국산(kongpupanda)" (the importer, the shop's
    slug kongpupanda2017) went out as the brand kongpupanda; every option names SNDWAY."""
    title, origin = _line("4977429739")
    assert origin == "중국산(kongpupanda)"
    assert B.decide(title, origin, RANGEFINDER_BRANDS, _rows("4977429739")) == ("SNDWAY", "title_lead", [])


def test_a_latin_brand_leading_the_title_before_no_brand():
    """7851370145: "CNJ 레이저 골프 거리측정기 핏 실속형 ...", origin "중국산(워너비씨엔제이)" (the seller's own shop, no
    importer): 노브랜드, and the store printed the house vendor Fairward Golf in the title."""
    title, origin = _line("7851370145")
    assert B.decide(title, origin, RANGEFINDER_BRANDS, _rows("7851370145"), [], None, None, {"워너비씨엔제이"}) == (
        "CNJ", "title_lead", [])


@pytest.mark.parametrize("title, lead", [
    ("SNDWAY 골프 터치스크린 레이저 측정기 SW800B", "SNDWAY"),                          # 4977429739
    ("[이벤트] CNJ 레이저 골프 거리측정기", "CNJ"),                                       # a bracket tag first
    ("FINCHLEY 남녀공용 단조 골프 웨지 세트 52 56 60도", "FINCHLEY"),                    # 13830310368 (none before)
    # must not: a model, a tour, a spec or sales word, an English title, a word too short, a mixed-case word
    ("SW800B 골프 레이저 측정기", None), ("KPGA 권동현프로 발볼편한골프화 국산 mnx15", None),   # 4813923922
    ("PGA 투어 주니어 골프 클럽 세트 8-12세", None),                                     # 13830317073
    ("LCD 골프 거리측정기", None), ("GPS 골프 거리측정기", None), ("NEW 골프 레이저 거리측정기", None),
    ("GOLF 레이저 거리측정기", None), ("GOLF LASER RANGEFINDER 600M", None), ("JX 골프 거리측정기", None),
    ("MiLESEEY 골프거리 레이저 측정기 PF260", None), ("골프 레이저 측정기 터치스크린 SW800B", None),
    ("SNDWAY", None),
])
def test_the_latin_brand_leading_a_title(title, lead):
    assert B.latin_lead(title) == lead


def test_a_lead_the_images_contradict_is_a_line_not_the_brand():
    """11674983361 "UTIMATE 주니어 골프클럽 세트 4종" (its images: GYMAX) and 7151166811 "PMG 아동용 주니어 ..." (its
    images: PGM): the shop brand the images name stays."""
    assert B.decide("UTIMATE 주니어 골프클럽 세트 4종 5~7세용 가방 포함", None, RANGEFINDER_BRANDS,
                    _rows("11674983361"))[:2] == ("GYMAX", "images_text")
    assert B.decide("PMG 아동용 주니어 어린이 골프채 유아 초등학생 골프클럽세트", "중국(스퀘어홀딩)", RANGEFINDER_BRANDS,
                    _rows("7151166811"))[:2] == ("PGM", "images_text")


def _description_text(pid):
    import json
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "collected", pid + ".json")
    with open(path, encoding="utf-8") as f:
        return ((json.load(f)["details"].get("description") or {}).get("text")) or ""


@pytest.mark.parametrize("brands", [[], RANGEFINDER_BRANDS])
def test_a_title_lead_does_not_depend_on_the_other_products_of_the_run(brands):
    """2026-11-30: the guard of 3f read the shop's brands (the other products of the run), so 11674983361 "UTIMATE
    주니어 골프클럽 세트 4종 ..." went out as UTIMATE in a run without the product stating GYMAX (test_run_transform's
    junior agency imports). Its own texts refuse the lead, with the shop's brands or with none."""
    utimate = "UTIMATE 주니어 골프클럽 세트 4종 5~7세용 가방 포함"
    rows = _rows("11674983361")
    assert "브랜드명 / GYMAX" in rows
    assert B.contradicted_lead("UTIMATE", utimate, rows, None, []) == "GYMAX"                  # its images' 브랜드 row
    description = _description_text("11674983361")
    assert "GYMAX 주니어 골프클럽 세트 4종 5~7세용 가방 포함" in description
    assert B.contradicted_lead("UTIMATE", utimate, [], description, []) == "GYMAX"             # its description
    assert B.decide(utimate, None, brands, [], description=description)[1] != "title_lead"
    assert B.decide(utimate, None, brands, rows)[1] != "title_lead"
    pmg = "PMG 아동용 주니어 어린이 골프채 유아 초등학생 골프클럽세트"                                 # "PGM GOLF" 26 times
    assert B.contradicted_lead("PMG", pmg, _rows("7151166811"), None, []) == "PGM GOLF"
    assert B.decide(pmg, "중국(스퀘어홀딩)", brands, _rows("7151166811"))[1] != "title_lead"
    wooah = "WOOAH 주니어 풀세트 골프 가방 골프채 3종+JB19SK 6~8세"                                # 11723634037
    assert B.contradicted_lead("WOOAH", wooah, _rows("11723634037"), None, ["Challenger", "Inparo"]) == "Challenger"
    assert B.decide(wooah, None, brands, _rows("11723634037"), ["Challenger", "Inparo"])[1] != "title_lead"
    # must still match, with the shop's brands or with none: CNJ (its images say POINT 10, LASER RANGEFINDER twice),
    # SNDWAY (its images misread it SNWAY), FINCHLEY (its images: WEDGES SET, GOLF CLUB SET once each)
    for pid, title, origin in [("7851370145", *_line("7851370145")), ("4977429739", *_line("4977429739")),
                               ("13830310368", "FINCHLEY 남녀공용 단조 골프 웨지 세트 52 56 60도 밀드 페이스 오른손 브론즈 1개",
                                None)]:
        lead = B.latin_lead(title)
        assert lead and B.contradicted_lead(lead, title, _rows(pid), None, ["Challenger", "Inparo", "PGM"]) is None
        assert B.decide(title, origin, brands, _rows(pid), [], None, None, {"워너비씨엔제이"})[:2] == (lead, "title_lead")
    # the lead read in its own images is never contradicted (the images' other brand does not outvote it)
    assert B.contradicted_lead("SNDWAY", "SNDWAY 골프 레이저 측정기", ["SNDWAY", "브랜드 / UNI-T"], None, ["UNI-T"]) is None


def test_a_unit_label_is_no_hyphenated_brand():
    """10470206426 (an SNDWAY SW800B): the shop brand UNI-T was read in the OCR cell "unit M/Y" (a unit selector); its
    images say SNDWAY 4 times, the brand another title of the shop leads with (4977429739)."""
    title, origin = _line("10470206426")
    rows = _rows("10470206426")
    assert "unit M/Y" in rows
    assert B.in_images(rows, ["UNI-T"]) == {}
    assert B.in_images(rows, ["UNI-T", "SNDWAY"]) == {"SNDWAY": 4}
    assert B.decide(title, origin, RANGEFINDER_BRANDS, rows) == (B.NO_BRAND, "none", [])
    assert B.decide(title, origin, RANGEFINDER_BRANDS, rows, leads=["SNDWAY", "CNJ"]) == ("SNDWAY", "images_text", [])
    # must still match: the brand as written, with a space or a dot, and a hyphenated brand of longer words glued
    assert B.in_images(["UNI-T UT390B", "uni t 정품", "UNI.T"], ["UNI-T"]) == {"UNI-T": 3}
    assert B.in_images(["unity", "units", "H one", "hone"], ["UNI-T", "H-one"]) == {"H-one": 1}
    assert B.in_images(["FLITBOX 정품", "flit-box"], ["FLIT-BOX"]) == {"FLIT-BOX": 2}


def test_fill_counts_the_latin_leads_of_products_with_no_brand_in_the_images():
    """The pool of leads: titles of the shop's products with no brand of their own; a product with its 브랜드 row
    gives none (BURDION / 버디온, 5817400265: its images say BURDION more often than 버디온, a spelling change)."""
    def item(key, title, brand=None):
        return {"key": key, "notes": [], "texts": [], "product": {
            "title_ko": title, "brand_ko": brand, "brand_source": "specs:브랜드" if brand else None}}
    prepared = [item("lead", "SNDWAY 골프 터치스크린 레이저 측정기 SW800B"),
                item("photo", "골프 레이저 측정기 터치스크린 SW800B"),
                item("own", "BURDION 주니어 골프채", "버디온"),
                item("other", "주니어 아이언 블랙 골프채 3-7세용")]
    rows = {"photo": ["SNDWAY", "unit M/Y"], "other": ["BURDION", "BURDION", "버디온"]}
    B.fill(prepared, lambda key: rows.get(key, []), {"lead": "중국산(kongpupanda)"}, lambda product: [])
    assert [(p["product"]["brand_ko"], p["product"]["brand_source"]) for p in prepared] == [
        ("SNDWAY", "title_lead"), ("SNDWAY", "images_text"), ("버디온", "specs:브랜드"), ("버디온", "images_text")]


def test_the_images_brand_row_the_title_names_before_the_origins_maker():
    """7085629829 "[이벤트] 티맥스 레이저캐디 TLC-S22 ...": origin "중국산(매트로)" (the images' "제조사/제조국 / (주)매트로/
    중국") went out as the vendor Matro; the images' spec table says "브랜드 / 티맥스"."""
    title, origin = _line("7085629829")
    rows = _rows("7085629829")
    assert "브랜드 / 티맥스" in rows and origin == "중국산(매트로)"
    assert B.images_row(rows, title) == "티맥스"
    assert B.decide(title, origin, RANGEFINDER_BRANDS, rows) == ("티맥스", "images_row", [])


@pytest.mark.parametrize("rows, title", [
    (["브랜드 / 티맥스"], "골프 레이저 거리측정기 1+1"),                                    # the title does not name it
    (["브랜드 / 기타 BRAND"], "(병행) USPA P200T 웨지세트"),                               # 13582215582: no firm
    (["브랜드 / 비전품질론 역량을 강화하여 PGM을 전 세계 고객"], "머스코 PGM 남성 골프 클럽 풀세트"),   # 12979037187: a slogan
    (["브랜드이름 / 다른사람들"], "경량 골프 클럽 풀세트"),                                   # 13024206977: "others"
    (["제조사/제조국 / (주)매트로/ 중국"], "매트로 골프 거리측정기"),                          # the maker's row is no 브랜드 row
])
def test_these_images_rows_name_no_brand_of_the_title(rows, title):
    assert B.images_row(rows, title) is None


# 2026-12-03, the character headcovers' pilot of 100 (real OCR rows, trimmed)
HANSA_ROWS = ["HANSA의 디자이너는 10cm에서 7m에 이르는 제품들의 실제동물들을 모두 장시간", "WHY HANSA GOLF",
              "보호하기위한튼튼한밴딩으로한사토이의장인이한땅한땅정성들여", "HANSA GOLF / HANSA GOLF / HANSA GCLF",
              "제조원 / HANSA CREATION INC.", "1.제조시공정현황에따라소재변동이있을수있습니다"]
DAPHNE_ROWS = ["DAPHNE'S", "DAPHNE'S / HEADCOVERS", "Titleist'", "미국의 동물 헤드커버 전문 브랜드 입니다.",
               "제조사:DAPHNE'S HDEADCOVERS(미국)", "온(Onco)는 국 Daphne's Headcovers의 한국 공식 총판사입니다."]


def test_the_images_maker_row_names_the_maker_as_far_as_the_other_rows_show_it():
    assert B.images_maker(HANSA_ROWS) == "HANSA"
    assert B.images_maker(DAPHNE_ROWS) == "DAPHNE'S"
    # before a shop brand the photos show once (Titleist: a club in a lifestyle photo, 13872519021)
    assert B.decide("동물 캐릭터 드라이버 페어웨이 헤드커버", None, ["타이틀리스트", "Titleist", "장인"], DAPHNE_ROWS) == \
        ("DAPHNE'S", "images_maker", [])
    # 장인 (craftsman) is no brand found in the images (12793832315)
    assert B.decide("골린이 선물 허스키 유틸 헤드커버", None, ["장인"], HANSA_ROWS)[:2] == ("HANSA", "images_maker")
    assert B.in_images(["한사토이의 장인이 한땀한땀"], ["장인"]) == {}


@pytest.mark.parametrize("rows", [
    ["제조원 / HANSA CREATION INC."],                                   # no other row shows it
    ["제조사 / Shenzhen Hansa Technology Co., Ltd.", "Shenzhen Hansa"],  # a factory
    ["제조사 / 한사토이", "한사토이"],                                       # a Korean name: other steps
    ["제조사의 사정으로 제품포장이 변경될 수 있습니다"],                      # no row
])
def test_these_images_maker_rows_name_no_maker(rows):
    assert B.images_maker(rows) is None


def test_a_sound_spelt_country_and_an_agency_typo_in_the_origin_name_no_firm():
    assert B.distributors("중국산(차이나)") == []                           # 10154007662, 10041682447
    assert B.distributors("중국산(해외구매대랭)") == []                      # 11106717712
    assert B.distributors("중국산(인파로)") == ["인파로"]


def test_an_animal_brand_counts_only_before_its_model_number():
    assert B.in_title("동물 캐릭터 골프 헤드커버 우드, 코알라", ["코알라"]) == []    # 13805552706
    assert B.as_word("동물 캐릭터 골프 헤드커버 우드, 코알라", ["코알라"]) is None
    assert B.in_images(["당나귀 / 판다 코알라 / 브라운 타이거"], ["코알라"]) == {}    # 13798701258
    assert B.in_images(["코알라801 7/8 아이언"], ["코알라"]) == {"코알라": 1}      # 13411571283, a junior maker
    assert B.in_images(["코알라 / 8017/8 아이언"], ["코알라"]) == {"코알라": 1}    # 12646586665
    assert B.in_title("코알라 801 주니어 아이언", ["코알라"]) == ["코알라"]


@pytest.mark.parametrize("name, core", [("디센트 주식회사", "디센트"), ("디센트(주)", "디센트"), ("디센트주식회사", "디센트"),
                                        ("(주)아이엠캔들", "아이엠캔들"), ("Fingerprints Golf LLC", "Fingerprints Golf"),
                                        ("Decent Co., Ltd.", "Decent"), ("주식회사", "주식회사"), ("Golf Co.", "Golf Co.")])
def test_a_firms_legal_form_is_no_part_of_its_brand(name, core):
    """The owner, 2026-12-09: "Decent Co., Ltd." went out as the vendor of Ein.D candles (디센트 주식회사)."""
    assert B.firm_core(name) == core


def _maker_product(key, brand, source, maker):
    return {"key": key, "notes": [], "product": {"brand_ko": brand, "brand_source": source, "title_ko": "캔들 460g",
                                                 "specs": [{"label_ko": "제조사", "value_ko": maker}]}}


def test_a_product_whose_brand_is_only_its_maker_takes_the_makers_brand():
    """2026-12-09 (the owner: "use Ein.D for them always"): horong1's candles state only 제조사 디센트 주식회사; the
    Ein.D store's products state 브랜드 에인디 with the same maker. A maker that is a brand itself (인파로) or the
    brand's own spelling (아디다스골프 / 아디다스) maps to nothing; one product is not enough."""
    prepared = [_maker_product("s:naver:1:1", "에인디", "specs:브랜드", "디센트 주식회사"),
                _maker_product("s:naver:1:2", "에인디", "specs:브랜드", "디센트(주)"),
                _maker_product("s:naver:2:3", "디센트", "manufacturer:specs:제조사", "디센트 주식회사"),
                _maker_product("s:naver:3:4", "호쿠호니", "specs:브랜드", "인파로"),
                _maker_product("s:naver:3:5", "호쿠호니", "specs:브랜드", "인파로"),
                _maker_product("s:naver:3:6", "인파로", "specs:브랜드", "인파로"),
                _maker_product("s:naver:4:7", "아디다스", "specs:브랜드", "아디다스골프"),
                _maker_product("s:naver:4:8", "아디다스", "specs:브랜드", "아디다스골프"),
                _maker_product("s:naver:5:9", "핑 hoofer stand bag", "specs:브랜드", "핑")]
    assert B.maker_brands(prepared) == {"디센트": "에인디"}
    off = [_maker_product("s:naver:2:3", "디센트", "manufacturer:specs:제조사", "디센트 주식회사")]
    B.fill(prepared[:2] + off, lambda k: [], {}, lambda p: [])           # no category with maker_brand: none moves
    assert off[0]["product"]["brand_source"] == "manufacturer:specs:제조사"
    B.fill(prepared, lambda k: [], {}, lambda p: [], maker_keys={"s:naver:2:3"})
    assert (prepared[2]["product"]["brand_ko"], prepared[2]["product"]["brand_source"]) == ("에인디", "maker_brand")


def test_an_agent_or_a_factory_named_as_maker_gives_no_brand() -> None:
    """The code review 2026-12-09 (the golf shop): 중국메이커 -> PGM, 일본구매대행 -> 뉴발란스, OEM factories."""
    prepared = [_maker_product(f"s:naver:1:{i}", "PGM", "specs:브랜드", m)
                for i, m in enumerate(["중국메이커", "중국메이커", "위스트OEM", "위스트OEM", "캔들백화점", "캔들백화점"])]
    assert B.maker_brands(prepared) == {}


@pytest.mark.parametrize("name", ["Zinc", "Unlimited", "Datacorp", "ACEINC"])
def test_a_legal_form_inside_a_word_is_no_legal_form(name: str) -> None:
    assert B.firm_core(name) == name
