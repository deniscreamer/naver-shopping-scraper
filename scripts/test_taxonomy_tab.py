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


@pytest.mark.parametrize("title,fits", [                 # 2026-12-11, the Gifts screen (research/gifts-screen)
    # the Gifts pilot of 5 (job chouxcandles-50003353-20261211T062017Z): three gifts kept, a tester and a torso not
    ("5735 캔들 & 홀더 기프트세트 브라운에디션", True),                                       # 13394501396
    ("라넌큘러스 캔들 + 고블렛잔 세트 (선물 포장, 쇼핑백) 코랄 결혼 스승의날 감사 추석", True),     # 12437255725
    ("카네이션 소이왁스타블렛 가정의달 어버이날부모님이벤트 스승의날선물 어린이집행사 아카시아향", True),   # 8335173095
    ("골드 티라이트 캔들 / 테스터 향샘플 블랑쉬향 방향제 소이 캔들 향초", False),                  # 8322161800
    ("토르소캔들 비너스 조각상 오브제 인테리어소품 홈데코", False),                              # 6054257191
    # a seller's set, a wedding design, a luck / New Year word
    ("웨딩 곰돌이 신랑&신부+하트 보석함 세트 / 신혼집선물 프로포즈 신혼부부 선물 블랑쉬", True),
    ("복 주머니 캔들 - Blue", True), ("[무료포장] 뽀글곰+미니큐브 세트 곰돌이 오브제캔들 인테리어소품 홈데코 생일 집들이 선물", True),
    ("크리스마스 와인병 모자 목도리 티라이트 캔들 4인 선물세트 개별포장 카드포함 연말 마니또", True),
    ("행운 복캔들 오브제 병오년 말띠 연말 새해 신년 설 추석 이사 집들이 개업 답례품 피오니", True),
    ("에그 캔들 + 실버 고블렛 홀더 SET", True), ("청룡캔들 오브제 양초 미니캔들 용띠 애착 인형 임신 출산 선물", True),
    ("럭키참 캐니스터 우드심지 캔들 / GOOD LUCK C타입 향초 타닥타닥 집들이선물", True),
    ("카네이션 작은 곰돌이 캔들 가정의달 어버이날 스승의날 부모님 선생님 답례품 유칼립투스", True),
    # a gift word alone is the sellers' keyword: a wrap phrase, an occasion + 선물, a 답례품 run
    ("테디베어 곰돌이 캔들 향초 선물 오브제 캔들/ 클린코튼 향 이쁜 선물 포장", False),
    ("뽀글곰 곰돌이 귀여운 오브제캔들 인테리어소품 홈데코 생일 집들이 퇴사 선물", False),
    ("선물포장 뽀글곰 곰돌이 캔들 귀여운 인테리어 향초 답례품 선물 크림 클린코튼", False),
    # NOT: a multipack, a tealight pack, a used piece; a choice of designs; a candle wearing a hat; 선물세트 ending a run
    ("미니비숑 1+1 강아지캔들 오브제 향초 친구 커플 회사 답례품 선물 클린코튼", False),
    ("티라이트 소이 캔들 6구 세트 홈파티 테이블 선반 감성 무드 연출", False),
    ("[중고] [B급] 촬영샘플용 or 디피용 중고 캔들", False),
    ("[세트상품] 튤립캔들 튤립초 라넌큘러스캔들 오브제캔들 인테리어소품", False),
    ("크리스마스 스노우맨 캔들 + 모자 SET", False),
    ("블랙 조각상 오브제 캔들 모던 인테리어 집들이 선물 세트 방향제", False),
    ("트리 캔들 크리스마스 기본 조명소품 겨울 선물세트", False),
    # 답례품 선물 세트 in a run (the Gifts pilot review, 2026-12-11: Dear my candle 10486438966, one bear of "animal");
    # a real set beside a 답례품 run stays one (siwol_hyang)
    ("귀여운 곰돌이 베어 캔들 향초 집들이 퇴사 답례품 선물 세트 인테리어 소품 크림 클린코튼", False),
    ("곰돌이+데이지 캔들 선물세트 플라워 오브제 인테리어 집들이 개업 생일 이사 답례품 피오니", True),
    # the review of 2026-12-11 (all 2,002 survey titles): a jar and its lid, one design named "X&Y", a 라이트패키지
    ("[산타마리아노벨라] 26홀리데이 나탈레 그린 글라스 캔들 & 레드 리드 250g", False),
    ("Vermeer 버미어 크리스마스캔들 2025 호두까기인형 넛크래커 킹&솔져 캔들", False),
    ("[산타마리아노벨라]바뇨쉬우마 프리지아 라이트패키지 (바디워시) 250ml", False),
    ("도자기함 & 밀랍 캔들 세트", True), ("티라이트 캔들 & 미니성냥 세트", True),
])
def test_a_gift_is_a_set_a_wedding_or_luck_design_never_a_keyword(title, fits):
    assert T.fits("chouxcandles", "gifts", title) is fits


def test_a_gift_named_category_is_taken_whole_but_for_the_sections_not():
    """2026-12-11: "GIFT", "선물추천", "답례선물", "웨딩,집들이선물 BEST" name no set, yet are the seller's gifts: whole
    (SECTION_NAME), less a refill pack, a shopping bag sold alone, a 단품 (SECTION_NOT_WHOLE); a general category and a
    Christmas one ("X-mas") are screened."""
    gifts = "chouxcandles:leaf:gifts"
    names = ["선물추천", "GIFT", "답례선물", "웨딩,집들이선물 BEST", "캔들", "♥ X-mas ♥", "소이캔들,티라이트캔들"]
    tsv = "\n".join(["\t".join(HEAD), *(line(gifts, "s", n, f"{B}{i}") for i, n in enumerate(names))])
    ready, _ = T.sources(T.parse(tsv), "chouxcandles", "gifts")
    assert [s["whole"] for s in ready] == [True, True, True, True, False, False, False]
    assert T.keeps("chouxcandles", "gifts", "복 주머니 캔들 - Ivory", True)              # no set word: whole
    assert not T.keeps("chouxcandles", "gifts", "5735 리필용 캔들 (7개입) - 세 가지 향", True)
    assert not T.keeps("chouxcandles", "gifts", "허니플라밍고 쇼핑백", True)
    assert not T.keeps("chouxcandles", "gifts", "크리스마스 눈꽃 트리 오브제 캔들 우드세이지 씨솔트향 단품 겨울 홈데코", True)
    assert not T.keeps("chouxcandles", "gifts", "토르소캔들 비너스 조각상 오브제", False)   # general: the words
    # another section's whole source is never screened by its NOT (Christmas: a birthstone in an X-mas category)
    assert T.keeps("chouxcandles", "christmas", "7월 탄생석 루비 팜캔들 눈꽃", True)


@pytest.mark.parametrize("title, fits", [
    ("티라이트캔들 미니양초 미니캔들 티라이트양초 오일버너용 13g, 50개", True), ("긴초 심플 테이퍼 캔들 향초", True),
    ("[류블류샵] 핸드메이드 인테리어초 테이퍼초 소이캔들", True), ("르미에 600g 대용량 필라 캔들", True), ("팜필라 향초", True),
    ("양키캔들 보티브캔들 향초 핑크샌즈", True), ("파이데이 미니 청키캔들 캔디스틱 오브제", True),
    ("마블 티라이트 2구 홀더 (블루) + 티라이트", True),
    # siwol_hyang's figures by keyword, a holder alone, a jar, a figure, Pilates
    ("눈사람캔들 크리스마스 오브제 필라 향초", False), ("마블 티라이트 3구 홀더 (블랙)", False),
    ("양키캔들 라지자 자캔들(대)", False), ("곰돌이 캔들", False), ("필라테스 캔들", False),
])
def test_a_taper_pillar_or_tealight_title(title, fits):
    """2026-12-12, Tapers, Pillars & Tealights: the section's words over its general sources' titles."""
    assert T.fits("chouxcandles", "pillar-taper-candles", title) is fits


def test_a_taper_category_of_its_own_is_taken_whole():
    s = "chouxcandles:leaf:pillar-taper-candles"
    tsv = "\n".join(["\t".join(HEAD), line(s, "Pepe Mood", "CANDLE > 테이퍼 캔들", A), line(s, "Lumie Candle", "캔들", B)])
    ready, _ = T.sources(T.parse(tsv), "chouxcandles", "pillar-taper-candles")
    assert [r["whole"] for r in ready] == [True, False]
    assert T.keeps("chouxcandles", "pillar-taper-candles", "마블 티라이트 3구 홀더 (블랙)", True) is False


def test_a_section_takes_the_named_rows_not_marked_ready():
    """2026-12-12 (the owner: «Пометь их готовыми и тоже собирай», the tab never edited from here): a link of the
    section's own rows is read as ready; a link of no row of the section stops."""
    s = "chouxcandles:leaf:pillar-taper-candles"
    tsv = "\n".join(["\t".join(HEAD), line(s, "Pepe Mood", "CANDLE > 테이퍼 캔들", A, "нет", "сначала одна живая страница"),
                     line(s, "Lumie Candle", "캔들", B, "нет", "сначала одна живая страница")])
    ready, left = T.sources(T.parse(tsv), "chouxcandles", "pillar-taper-candles", also=[A])
    assert [r["link"] for r in ready] == [A] and ready[0]["whole"] and [r["link"] for r in left] == [B]
    with pytest.raises(T.SectionMissing):
        T.sources(T.parse(tsv), "chouxcandles", "pillar-taper-candles", also=[A + "x"])
