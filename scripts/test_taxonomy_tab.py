"""The owner's taxonomy tab (taxonomy_tab.py): a section's sources for job.py new --section. Offline."""
import pytest

import taxonomy_tab as T

HEAD = ["Меню №", "Раздел", "Shopify тег", "Магазин № (лист 1)", "Магазин", "ID категории продавца",
        "Категория продавца (оригинал)", "Ссылка на листинг категории", "Наблюдалось товаров раздела",
        "Готово к сбору", "Статус", "Почему не готово"]


def line(tag, store, name, link, ready="да", why=""):
    return "\t".join(["5", "Christmas & Holiday", tag, "1", store, "id", name, link, "1", ready, "старт", why])


XMAS = "chouxcandles:leaf:christmas"
A = "https://smartstore.naver.com/cellardoor/category/c3181e"
B = "https://smartstore.naver.com/dearmycandle/category/5b82c5"
TSV = "\n".join(["\t".join(HEAD),
                 line(XMAS, "Cellarmoon", "♥ X-mas ♥", A),
                 line(XMAS, "Dear my candle", "vintage", B),
                 line(XMAS, "Dear my candle", "vintage", B),                 # a repeated row: one source
                 line(XMAS, "Offord", "🎄Christmas", "https://smartstore.naver.com/offord/category/6134", "нет",
                      "сначала одна живая страница"),
                 line(XMAS, "Optatum", "홀리데이 선물", "https://optatum.co.kr/product/list.html?cate_no=130"),
                 line("chouxcandles:leaf:jar-candles", "Cellarmoon", "소이캔들", A.replace("c3181e", "193f63"))])


def test_the_export_link_is_the_tabs_tsv():
    assert T.export_url("https://docs.google.com/spreadsheets/d/AbC_1/edit?gid=618180734") == \
        "https://docs.google.com/spreadsheets/d/AbC_1/export?format=tsv&gid=618180734"
    assert T.export_url("https://docs.google.com/spreadsheets/d/AbC_1/edit#gid=5").endswith("gid=5")
    with pytest.raises(ValueError, match="NAVER_CATEGORY_SHEET_URL"):
        T.export_url("https://example.com/x")


def test_a_sections_sources_are_every_ready_row_and_the_rest_are_said():
    ready, left = T.sources(T.parse(TSV), "chouxcandles", "christmas")
    assert [s["link"] for s in ready] == [A, B]
    assert ready[0]["whole"] is True and ready[1]["whole"] is False        # an X-mas category vs a general one
    assert ready[0]["store"] == "Cellarmoon" and ready[0]["name"] == "♥ X-mas ♥"
    assert [(s["store"], s["why"]) for s in left] == [("Offord", "сначала одна живая страница"),
                                                       ("Optatum", "not a Naver store link")]


def test_an_unknown_section_names_the_known_ones():
    with pytest.raises(T.SectionMissing, match="christmas, jar-candles"):
        T.sources(T.parse(TSV), "chouxcandles", "gift")


@pytest.mark.parametrize("title,fits", [
    ("크리스마스 트리 오브제 캔들", True), ("𝑯𝒐𝒍𝒊𝒅𝒂𝒚 🎁", True), ("미니 눈사람캔들", True), ("Santa X-mas candle", True),
    ("카네이션 캔들 세트 어버이날", False), ("통통 트위스트 테이퍼 캔들", False),
    ("프레쉬 소이캔들 MERRY 3 캔들 세트 GOLD EDITION", True), ("메리고 데이지 캔들 유리 플라워 향초", False),
    ("뉴이어 캔들 미니 병오년 말띠 연말 새해", False), ("할로윈 유령캔들 고스트 호박바구니", False),
    ("[선물포장] 7월 탄생석 루비 팜캔들 감성 눈꽃 생일 원석 보석 인테리어 소품 오브제", False),   # 12043695994, 2026-12-07
    ("촛농 미니 답례품 캔들 대량주문 크리스마스 선물 크림 클린코튼", False),   # 7902487729: a keyword, 2026-12-07
    ("크리스마스 곰돌이캔들 블랑쉬 오브제 연말선물", True), ("크리스마스선물 미니 트리캔들", True),
    ("돔캔들 대용량 빅사이즈 오브제 필라 인테리어 돌상 테이블 집들이 크리스마스 소 피오니", False),   # 4794763037
    ("미니 테이퍼 캔들 향초 양초 인테리어 크리스마스 집들이 돌상 막대초 아로마", False),   # 4745629864
    ("녹지마 눈사람 캔들 선물 세트 (선물상자포장) / 향초 오브제 집들이 양초 크리스마스", True),
])
def test_a_general_categorys_product_needs_the_sections_word(title, fits):
    assert T.fits("chouxcandles", "christmas", title) is fits


def test_a_section_without_words_takes_every_product():
    home = "chouxcandles:leaf:home-scents"
    tsv = "\n".join(["\t".join(HEAD), line(home, "Aronica", "홈퍼퓸", B)])
    assert T.fits("chouxcandles", "home-scents", "석고 방향제") is True
    assert all(s["whole"] for s in T.sources(T.parse(tsv), "chouxcandles", "home-scents")[0])


@pytest.mark.parametrize("title,fits", [                 # 2026-12-08, the Jar Candles sources' cards
    ("하리보캔들 스몰자 체리 콜라 (팜왁스)", True), ("프레이 소이캔들 스탠다드 라지자 향초 480g", True),
    ("하리보 캔들 텀블러 향초 컵캔들 트로피칼 펀", True), ("갈색병 소이캔들 / 감성캔들 4온즈 워머 겸용 캔들 플로럴", True),
    ("메르시앤코 1+1 포즈 우드심지 캔들 100ml플라워마켓 향초 소이캔들 방향제 집들이선물", True),
    ("비염 호흡기에 도움이 되는 에센셜 아로마 유칼립투스 460g 심지캔들", True),
    ("선인장 소이캔들 미드센츄리모던 스틸라운드 시나몬 벌레기피향 소이 캔들 페이지 A type", True),
    ("도자기 소이 캔들 8컬러 핸드메이드 370g 시그니처 레몬라벤더 옐로우 캔들", True),
    ("핸드메이드 워머전용 향초 가든파티280g 심지없는 캔들", True), ("양키캔들 라지자 자캔들(대) 아로마 향초 623g, 1개", True),
    ("포근한 곰돌이 캔들 오브제 선물", False), ("미니 눈사람캔들 크리스마스", False), ("통통 트위스트 테이퍼 캔들", False),
    ("국내산 타이머 튤립 워머 블랙+호흡기에 도움주는 리얼 유칼립투스 460g 캔들세트", False),   # a mains warmer lamp
    ("르미에 스몰자캔들 70g + 디퓨져 100ml 세트", False), ("르미에 라지자캔들 버닝캡 캔들토퍼 일루마 리드 15종", False),
    ("르미에 라지자 캔들+필라 향초+스몰자 선물 세트 방향제 아로마 양초", False),
    ("럭키참 캐니스터 우드심지 캔들+클로버 캔들 세트 / GOOD LUCK C타입 그린 화이트", False),
    ("골드 티라이트 캔들 / 테스터 향샘플 블랑쉬향 방향제 소이 캔들 향초", False),
    # the review of the words (2026-12-08): accessories, a mist, an oil, a jewellery box, a height-set warmer lamp
    ("르미에 화이어건 롱라이터 자캔들 액세서리", False), ("필로우미스트 숙면 100ml & 샤쉐 선물세트", False),
    ("프레이 아로마 에센셜 오일 10ml", False), ("펌킨 유리 보석함 미니 유골함", False),
    ("캔들백화점 크리스탈 높이조절 일반+소이 캔들 가든파티 150g 세트", False),
    ("피자 캔들 오브제", False), ("모자캔들 산타", False), ("스틸캔들 레터링", False),
    ("하리보캔들 라지자 2종 향초 선물세트 베스트향A+쇼핑백", True),   # a seller's set of jars: Gifts and Jar
])
def test_a_jar_candles_product_names_its_vessel_volume_or_weight(title, fits):
    assert T.fits("chouxcandles", "jar-candles", title) is fits


def test_a_general_category_of_jars_alone_is_taken_whole():
    """2026-12-08: 247 candle's "CANDLE" holds 7 tin candles whose titles name no vessel; Lumie's "캔들" is general."""
    tins = next(iter(T.SECTION_WHOLE[("chouxcandles", "jar-candles")]))
    lumie = "https://smartstore.naver.com/lumiecandle/category/97a10d"
    jar = "chouxcandles:leaf:jar-candles"
    tsv = "\n".join(["\t".join(HEAD), line(jar, "247 candle", "CANDLE", tins), line(jar, "Lumie Candle", "캔들", lumie)])
    ready, _ = T.sources(T.parse(tsv), "chouxcandles", "jar-candles")
    assert [(s["link"], s["whole"]) for s in ready] == [(tins, True), (lumie, False)]


def test_a_sections_own_category_that_mixes_year_round_goods_is_read_as_general():
    """2026-12-07, the full Christmas job: Pepe Mood's "X-mas" holds heart, cube, dome and crayon candles too."""
    pepe = next(iter(T.SECTION_MIXED[("chouxcandles", "christmas")]))
    tsv = "\n".join(["\t".join(HEAD), line(XMAS, "Pepe Mood", "X-mas", pepe), line(XMAS, "Cellarmoon", "♥ X-mas ♥", A)])
    ready, _ = T.sources(T.parse(tsv), "chouxcandles", "christmas")
    assert [(s["link"], s["whole"]) for s in ready] == [(pepe, False), (A, True)]


@pytest.mark.parametrize("title,fits", [                 # 2026-12-10, the Sculptural Candles screen
    ("포근한 곰돌이 캔들 오브제 선물", True), ("미니 눈사람캔들 크리스마스", True), ("피자 캔들 오브제", True),
    ("케이크 캔들 생일 디저트 향초", True), ("튤립 꽃 캔들 3송이 부케", True), ("도자기형태 향초 화이트", True),
    ("비너스 조각상 캔들 석상 오브제", True), ("필라테스 곰 캔들", True), ("향수병캔들인테리어소품오브제 실내방향제", True),
    ("석고상캔들인테리어소품오브제 천연향초 아카시아향", True), ("크리스마스 트리+햄스터 캔들 세트 소이캔들", True),
    ("르미에 캔들 570g 레몬라벤더 아로마 향초", False), ("팩토리노멀 타닥타닥 우드심지 캔들 소형", False),
    ("[산타마리아노벨라] 26홀리데이 포푸리 박스 150g", False), ("양키캔들 보티브캔들 향초 핑크샌즈", False),
    ("크리스마스 틴케이스 캔들 5인 선물세트", False), ("Vermeer 렛잇샤인 컬렉션 - 프렌치 캔들스틱", False),
    ("하리보캔들 스몰자 체리 콜라", False), ("양키캔들 라지자 자캔들(대)", False), ("텀블러 향초 컵캔들", False),
    ("갈색병 소이캔들 4온즈", False), ("메르시앤코 우드심지 캔들 100ml", False),
    ("통통 트위스트 테이퍼 캔들", False), ("롱 막대초 2P", False), ("르미에 필라 향초 600g", False),
    ("무향 티라이트 50개입", False), ("tea light 12p", False),
    ("타이머 튤립 워머 블랙", False), ("시나몬 스틱 인테리어소품", False), ("5735 리필용 캔들 (7개입) - 세 가지 향", False),
    ("에그초 오브제", True), ("Teddy bear candle", True), ("디퓨저 리필 200ml", False), ("석고방향제 곰돌이", False),
    ("촛대 황동 캔들홀더", False), ("USB 캔들라이터", False), ("캔들 몰드 실리콘", False), ("곰돌이 캔들 만들기 DIY 키트", False),
])
def test_a_sculptural_title_is_any_but_a_jar_a_taper_or_no_candle(title, fits):
    assert T.fits("chouxcandles", "sculptural-candles", title) is fits


def test_a_section_with_only_a_not_screens_every_source():
    """2026-12-10: Sculptural Candles has no words but a NOT: no source is taken whole, every title is screened."""
    s = "chouxcandles:leaf:sculptural-candles"
    tsv = "\n".join(["\t".join(HEAD), line(s, "Lumie Candle", "캔들", B), line(s, "Cellarmoon", "곰돌이 오브제", A)])
    ready, _ = T.sources(T.parse(tsv), "chouxcandles", "sculptural-candles")
    assert [s["whole"] for s in ready] == [False, False]
