"""Offline tests for the listing screen (listing_filter.py): the stop words as the harvester has them, the reason
order, the source key. Rows are the committed listing fixture's (a live listing, 2026-11-05).

    .venv/bin/python -m pytest scripts/test_listing_filter.py -q
"""
import json
import os

import pytest

from listing_filter import REASONS, Screen, load_exclusions, normalize, source_key, stop_word, title_rule, title_rules

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
RULES = load_exclusions()["universal"]["rules"]


def rows():
    with open(os.path.join(FX, "listing_products.json"), encoding="utf-8") as f:
        out = json.load(f)["results"]
    assert all(r["store"]["channel_no"].isdigit() for r in out)       # captured live 2026-11-05
    return out


@pytest.mark.parametrize("name", [
    "골프채 풀세트 대여", "렌탈 골프클럽", "골프채렌털", "랜탈 풀세트", "골프 랜털", "골프채 렌트", "풀세트 랜트",
    "렌터카 아님 렌터", "골프채 임대", "ゴルフ レンタル", "Golf Rental set", "RENTALS ok", "rent a club",
    "１일 렌탈",                                      # full-width digit: NFKC makes it 1
])
def test_rental_names(name):
    assert stop_word(name, RULES) == "rental"


@pytest.mark.parametrize("name", [
    "여성용 풀세트 대여성",        # 대여 followed by 성
    "다섯 대여섯개",               # followed by 섯
    "3대여 세트",                  # preceded by a digit
    "휴대여행 가방",               # 휴대 + 여행
    "무료대여 이벤트 아님",         # preceded by 무료
    "토렌트 브렌트 플렌트",         # 렌트 after 토 / 브 / 플
    "클라렌트 드라이버",            # after 클라
    "플랜트 그랜트",               # 랜트 after 플 / 그
    "플렌터 화분",                 # 렌터 after 플
    "게임대 타임대 레임대",          # 임대 after 게 / 타 / 레
    "parental control", "current", "rentable",       # latin words only
    "남성 골프채 풀세트",
])
def test_not_rental(name):
    assert stop_word(name, RULES) is None


def test_reason_order_and_counts():
    data = rows()
    base = next(r for r in data if not r["is_ad"] and r["category_id"] == "50002788")
    key = source_key(base, "fairwardgolf")
    assert key == f"fairwardgolf:naver:{base['store']['channel_no']}:{base['product_id']}"
    screen = Screen("50002788", "fairwardgolf", exclude_sponsored=True)
    assert screen.reason(base) is None
    cases = {
        "sponsored": {**base, "is_ad": True, "name": "렌탈"},             # the first reason wins
        "title_unavailable": {**base, "name": "  "},
        "rental": {**base, "name": base["name"] + " 렌탈", "category_id": "1"},
        "category_mismatch": {**base, "category_id": "50000029"},       # a parent category is not the leaf
        "key_unavailable": {**base, "store": {**base["store"], "channel_no": None}},
    }
    for code, row in cases.items():
        assert screen.reason(row) == code, code
    screen.set_published([key])
    assert screen.reason(base) == "already_published"
    screen.set_published([])
    screen.deferred = {key}
    assert screen.reason(base) == "deferred"
    assert set(screen.counts) <= set(REASONS) and sum(screen.counts.values()) == 7


def test_ads_kept_by_default():
    # the owner, 2026-11-06: an ad card is a product like the others, though the harvester file says exclude
    row = {**rows()[0], "is_ad": True, "category_id": "50002788"}
    assert load_exclusions()["universal"]["excludeSponsored"]
    assert Screen("50002788", "fairwardgolf").check(row) is None
    assert Screen("50002788", "fairwardgolf", exclude_sponsored=True).check(row) == "sponsored"
    assert Screen("50002788", "fairwardgolf").check({**row, "name": row["name"] + " 렌탈"}) == "rental"


def test_normalize():
    assert normalize("ＲＥＮＴＡＬ") == "rental"


def test_the_harvester_file_as_it_is():
    data = load_exclusions()
    assert data["schemaVersion"] == "fairwardgolf-listing-exclusions/v1" and data["universal"]["excludeSponsored"]
    [rule] = data["universal"]["rules"]
    assert rule["code"] == "rental" and len(rule["tokens"]) == 13


@pytest.mark.parametrize("name", [                     # live listing 2026-11-05, 여성 골프채 풀세트
    "마제스티 프레스티지오 로얄 시니어 신형 여성 골프채 풀세트 제주도 골프채 대여 렌탈",
    "[제주골프채대여,렌탈] 젝시오11 여성 풀세트",
])
def test_live_rental_names(name):
    assert stop_word(name, RULES) == "rental"


@pytest.mark.parametrize("category, title, code", [
    # the listings of 2026-11-11 (listing_title_rules.json): what the category's section does not sell
    ("50002787", "어린이골프채 아기골프채 안전인증 교구 아이언 퍼터 우드 클럽", "title:toy"),
    ("50002787", "키즈스포츠 KC안전 초등용 아이언 7번 스틱 골프 70cm 유아골프 신체운동", "title:toy"),
    ("50002787", "골프채 장난감 세트 실내 연습 야외 운동 abs 플라스틱", "title:toy"),
    ("50002787", "주니어 골프 전용 장갑 어린이 반양피 골프장갑 (왼손에착용)1장", "title:glove"),
    ("50002787", "[A GRIND]에이그라인드주니어 아이언 헤드", "title:parts"),
    ("50002787", "래핑차일드 핑 G440 MAX 드라이버 S, 9도", "title:adult"),
    ("50002787", "US키즈골프 RS3 스윙 스피드 트레이너", "title:training_aid"),
    ("50002788", "SMB 프리미엄 파크 골프 풀세트", "title:park_golf"),
    ("50002788", "2025 핑 G440 MAX 풀세트 3종세트 드라이버 우드 유틸 9도 3번R", "title:woods_only"),
    # what fits stays
    ("50002787", "어린이 골프채 7번+양손 장갑", None),                         # a club with a glove
    ("50002787", "주니어 골프 세트 골프풀 아이언 헤드커버", None),              # 헤드커버 is not a loose head
    ("50002787", "안전성시험통과 주니어골프채 퍼터 어린이 골프클럽 아동 초등학생", None),
    ("50002787", "캘러웨이 XJ 주니어 골프채 풀세트 2026", None),
    ("50002788", "테일러메이드 13종세트 남성 골프채 풀세트", None),             # 13종세트 is no 3종세트
    ("50002788", "남성 골프채 풀세트 초보", None),
    ("50002789", "어린이 장난감 골프", None),                                  # a category without rules
])
def test_category_title_rules(category, title, code):
    screen = Screen(category, namespace="fairwardgolf")
    row = {"name": title, "category_id": category, "product_id": "1", "store": {"channel_no": "2"}}
    assert screen.check(row) == code


@pytest.mark.parametrize("title, code", [
    ("주니어골프백(스탠드형) 어린이 골프가방", "title:bag_only"),           # 314400655, published then withdrawn
    ("록스프랜드 주니어 7번아이언 학교/단체 세트(10개) 아화", "title:group_pack"),   # 10348222504, withdrawn
    ("전선 케이블 망 메쉬 인입 풀링 그립 2눈 경량 중량 메쉬그립", "title:not_golf"),   # 13753814944
    ("주니어 골프채 단체용 7번 아이언 10개", "title:group_pack"),
    ("US키즈골프 UL7 주니어 스탠드 골프백", "title:bag_only"),
    ("재미있는 주니어 골프세트 스탠드 골프백 골프채 3종", None),           # a set with a bag stays
    ("어린이 골프채 3종 + 골프가방 세트 주니어 퍼터 아이언 드라이버 아동 캐디백", None),
    ("PGM 주니어 어린이 골프채 골프클럽 세트 가방포함", None),
])
def test_a_junior_bag_alone_is_left_out(title, code):
    screen = Screen("50002787", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002787", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # the junior scroll run, 2026-11-14/15: underwear, sneakers, a bag and a kit filed under junior clubs (withdrawn)
    ("주니어 스포츠브라 중학생 여아용 편안한 브라", "title:not_golf"),                       # 13726226449
    ("주니어 여아팬티 삼각 주니어속옷 초등학생 면스판 순면 편한 팬티 여아용", "title:not_golf"),  # 13734339115
    ("주니어 브라런닝 초등학생 런닝 주니어런닝 브라캐미솔 여아 인견 런닝나시", "title:not_golf"),  # 13727592833
    ("아디다스 그랜드코트 3.0 주니어 로우컷 캐주얼 운동화 (일본직배송)", "title:not_golf"),       # 13825101750
    ("학생 주니어 방과 후 취미 레슨 교육용 장비 자세 교정 기초", "title:not_golf"),              # 13829360410
    ("핑 Prodi G 주니어 가방 / 프로디 지", "title:bag_only"),                               # 12941462550
    ("브라운 주니어 골프채 세트 드라이버 아이언 퍼터", None),                               # brown stays
    ("PING 프로디지 주니어 아이언 7번", None),
    ("윌슨 주니어 프로파일 JGI 골프클럽 패키지 세트 스탠드백", None),
])
def test_junior_apparel_shoes_and_kits_are_left_out(title, code):
    screen = Screen("50002787", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002787", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # the owner, 2026-11-14 (50002788, lenient: only what is certainly not a set; the doubtful ones are published
    # and reviewed afterwards, review_suspects.py). Past titles of the category:
    ("IMIKEYA 미니 골프 카트: 다이 캐스트 메탈 모델 골프 카트 미니 1:20 스케일 카트 다이캐스트 모델 카트", "title:accessory"),
    ("어린이용 발광 피클볼 라켓 세트 야간용 초보자용 라켓 Type-C 충전", "title:accessory"),
    ("입문용 성인 골프채 접이식 실내 골프채 좌타 남성", "title:folding"),          # 13464713764, one club, 27,800 KRW
    ("접이식 성인용 골프채 가족 휴대용 골프채 남성 여성", "title:folding"),        # 13742222509, 풀세트구성 퍼터
    # made up: an accessory alone
    ("레이저 골프 거리측정기 고급형", "title:accessory"),
    ("투어 골프그립 교체용 남성", "title:accessory"),
    # what stays: junior sets (no other job collects them: the review lists them), balls (a set given with balls
    # may name no set word), a set that comes with an accessory or a folding item, an adult word, a used set
    ("캘러웨이 XJ3 주니어 골프채 풀세트 7개 캐디백 포함 어린이용", None),
    ("Tour Edge Hot Launch HLJ Junior Sets RIGHT HAND Kids GREEN SET Ages 710yrs", None),
    ("기가골프 R3 주니어 풀세트 골프백 포함 9~13세", None),
    ("골프공 3구 세 박스 비거리 골프볼", None),
    ("핑 G430 드라이버 우드 아이언 퍼터 + 골프공", None),
    ("혼마 남성 골프채 풀세트 + 접이식 카트 증정", None),
    ("노션몰 뛰어난접착력 고급 골프납테이프 훅 슬라이스 뜬볼 방지, 30개, 5 X 1.3, GL20 납테이프", None),  # to the review
    ("혼마 베레스 남성 골프채 풀세트 + 골프공 증정", None),
    ("젝시오 13 풀세트 거리측정기 사은품", None),
    ("테일러메이드 풀셋 캐디백 골프장갑 포함", None),
    ("중고 그립교체 완료 핑 G430 풀세트", None),
    ("AS가능/ 여성/ 왼손/ 테일러메이드/ 풀세트 골프채 좌타 여자 L강도 레프티 캐디백 레이디 골프 쥬니어 주니어", None),
    ("골프 퍼터, 남성용 투웨이 여성 오른손/왼손잡이, 어린이용 미니 클럽 세트, 골프공 2개", None),
    ("성인 및 주니어용가능 입문 골프채 풀세트", None),
    ("야마하 인프레스 남성 골프채 풀세트 10개", None),
])
def test_the_lenient_rules_of_full_sets(title, code):
    screen = Screen("50002788", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002788", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code


def test_published_full_set_titles_pass_the_screen():
    """2026-11-14: published 50002788 titles (a sample; the offline study: none left out but the three folding clubs)."""
    screen = Screen("50002788", namespace="fairwardgolf")
    for title in ("[클럽] 스크린 전용 1+1 남성용 야마모토 쇼군 풀세트 12피스 -연습용 라운딩 골프용품",
                  "요넥스 뉴 이존 3.0 엘리트+ PRGR 고반발 드라이버 조합 여성골프채풀세트",
                  "정품 요넥스 뉴 이존엘리트 3.0 여성 11개구성 여성 입문골프채풀세트"):
        assert screen.check({"name": title, "category_id": "50002788", "product_id": "1",
                             "store": {"channel_no": "2"}}) is None


@pytest.mark.parametrize("title, code", [
    # 50002670 irons, sold as women's iron sets (the owner, 2026-11-14): 338 titles of 6 searches that day, 86 out
    ("ITOBORI 이토보리 25 아이언 헤드 VR.4 4세대 아이언헤드", "title:parts"),
    ("ZESTAIM 라제스타임 THE 레이디스 아이언 헤드 6-PW,G(6i)", "title:parts"),
    ("던롭 젝시오 13 5번 아이언 단품 여성용", "title:single"),
    ("테일러메이드 P790 여성용 5번단품 아이언 투어AD 50L", "title:single"),
    ("온오프 레디 아이언 단품 여성 경량 LP-425I", "title:single"),              # 425I is a model, not 5 irons
    ("[정식대리점] 젝시오14 여성용 아이언 단품 5번 낱개", "title:single"),
    ("주문제작 포틴 TB3 포지드 카본 낱개아이언 여성용 블랙 새틴 PA TOUR AD 50", "title:single"),
    ("재고보유 당일출고가능 ALL-NEW PXG 0211 DC 7아이언세트 남성 병행수입", "title:mens"),
    ("던롭 젝시오 13 레이디스 아이언 7개 세트 2024년 여성용", None),
    ("다이와 온오프 LP 425 아이언 세트 2025년 여성용 병행 AS보증 6개", None),
    ("혼마 골프 베레스 08 아이즈 aizu 여성 아이언 7개세트 카본 샤프트", None),   # 샤프트 stays
    ("젝시오 XXIO 12 블루 아이언 레이디스 5개세트 MP1200L블루 L샤프트", None),
    ("미즈노 JPX925 포지드 아이언 8개 세트 2024년", None),                     # no gender: placement holds it
    ("남녀공용 경량 카본 아이언 7개 세트", None),
    ("7아이언세트 단품 여성 카본", None),
    ("[중고] 중고 로마로 레이 알파 여성용 7아이언세트 블루 투어 AD 40 L 유니스골프", "title:used"),   # 11658140244
    ("젝시오 13 여성 아이언 리퍼 7개 세트", "title:used"),
    ("초중고 여성 입문용 아이언 7개 세트", None),
    ("중고급자 여성 아이언 세트 7i", None),
])
def test_iron_sets_leave_heads_singles_and_mens_out(title, code):
    screen = Screen("50002670", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002670", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # 50002783 wedges, sold as wedge sets (the owner, 2026-11-15): 670 titles of 골프 웨지 세트 that day, 187 out
    ("[본사] 미라이골프 SUMMIT 웨지헤드 48도 52도 56도 60도", "title:parts"),
    ("단조 골프 웨지 세트 50 52 54 56 58 60도 헤드만", "title:parts"),
    ("발도 코르사 골프 웨지 세트 50 58도 단조 실버 샌드 (샤프트 미포함)", "title:parts"),
    ("골프웨지커버 웨지보호캡 골프가방 낱개골프채커버 골프채보호커버 쓱템", "title:accessory"),
    ("남녀공용 웨지 그루브 샤프너 골프 클럽 Blue", "title:accessory"),
    ("PGM 골프 클럽 세트 및 리그리핑 키트 웨지 Silver", "title:accessory"),
    ("골프 웨지 세트 초보자용 스키 팁 커넥터, 귀여운 감성 클립 훈련 보조기, 겨울 웨지", "title:accessory"),
    ("마쓰이 치퍼 701C 골프웨지 골프클럽", "title:chipper"),
    # 칩퍼 / Chipper (KVV 13162968497, review 2026-11-17); 칩 퍼터 / 칩 퍼팅 are other words
    ("골프 웨지 KVV 프리미엄 샌드 남녀용 455560도 피칭 및 칩퍼 - 토너먼트 경기 적합 숏게임 향상 3-Chipper Set",
     "title:chipper"),
    ("Golf Chipper Wedge 35 Degree", "title:chipper"),
    ("칩 퍼터 겸용 골프 웨지 세트 52 56", None),
    ("칩퍼팅 연습 웨지 세트 52 56 60", None),
    ("중고미즈노 JPX850 포지드 GS번 카본55R 웨지세트 (50088.85)", "title:used"),
    ("GUTE 에어 웨지 백 펌프 3팩 상업용 팽창식 도구", "title:not_golf"),
    ("스틸 해머 웨지 세트 목공용 클로 10개입", "title:not_golf"),
    ("미즈노 JPX925 핫메탈 프로 웨지 단품", "title:single"),
    ("타이틀리스트 보키 SM10 그라인드 골프 웨지 52도 12도 BV105 5212F", "title:single"),
    ("윅스 웨지 백스핀 잘먹는 비공인웨지 남성용", "title:single"),                 # 웨지백스핀 is no air wedge bag
    ("요이치 스틸 115S 525660도 웨지세트 커버없음", None),                         # 커버없음 is a set's word
    ("테일러메이드 MG5 웨지 SB 세트 3개 NS PRO 950 NEO S", None),
    ("1+1 [테일러메이드코리아] 밀드그라인드4 웨지 MG4 세트 (52도+56도) 남성 여성", None),
    ("커클랜드 시그니처 3피스 웨지 골프 세트", None),
    ("BYBOMYA 단조 골프 웨지 50 52 54 56 58 60 개별 또는 세트", None),
    ("미즈노골프 세트 왼손 미즈노 52도 56도 웨지 골프채 좌타 왼손잡이 단조헤드 샌드 갭", None),
])
def test_wedge_sets_leave_heads_accessories_and_singles_out(title, code):
    screen = Screen("50002783", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002783", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # 50002784 chippers (the owner, 2026-11-18): 1,260 titles of 골프 치퍼 and 치퍼 that day (price slices), 482 out,
    # every word measured on all of them with no chipper hit
    ("정원 분쇄기 치퍼 나이프 교체품 부품용", "title:not_golf"),
    ("포레스트 마스터 나뭇가지 파쇄기 FM6DD 우드치퍼 엔진작동", "title:not_golf"),
    ("NKS 후렉스치퍼 12mm F-2 31310221 Air Flux Chipper", "title:not_golf"),
    ("프라이 커터 다기능 야채 치퍼 스테인레스 스틸 감자 25/49 홀 블레이드 주방 도구", "title:not_golf"),
    ("포커칩 100개 19mm 포커 칩 카운트 빙고 게임 카드 게임용 플라스틱", "title:not_golf"),
    ("여성용 3cm 실리콘 키높이 깔창 쿠션 아치깔창 치퍼 실리콘깔창 뒤꿈치깔창", "title:not_golf"),
    ("g6662 CHIPPER 니트 WOMEN(M)", "title:apparel"),
    ("남성 가을 겨울 다운 패딩 치퍼 조끼 남자 빅사이즈 5XL 민소매 자켓 간절기 아우터", "title:apparel"),
    ("쟈크뮈스 드 님 플리퍼 데님 탑 SHW00577AD00072 TP460796065", "title:apparel"),
    ("스릭슨 아담스ADAMS 드라이빙 아이언 치퍼 헤드커버", "title:accessory"),
    ("골프 치퍼 페이스 방향 지시기 숏게임 훈련 도구", "title:accessory"),
    ("HD 제품 골프 치퍼 및 퍼터 스탠드 힌지 클럽 샤프트가 지면에 닿지 않도록", "title:accessory"),
    ("PGM 말렛 골프 퍼터 86.4cm 34인치 남녀공용 오른손용", "title:putter"),
    ("골프 양면 퍼터 남녀공용 양손잡이용 탄소강 스테인리스 스틸 샤프트 양손퍼터", "title:putter"),
    ("미즈노 프로 T-1 웨지 [DYNAMIC GOLD HT]", "title:wedge"),
    ("클리블랜드 골프 여자 CBZ 풀페이스 웨지", "title:wedge"),
    ("윌슨 다이나파워 남자 골프 아이언", "title:other_club"),
    ("오딧세이 우타 치퍼 오른손 오디세이 골프 화이트 핫 OG 퍼터 Left", "title:other_club"),
    ("캘러웨이 오른손 치퍼 잡이 캘러웨이골프 패러덤X개별 아이언 Right", "title:other_club"),
    # ... and the chippers the words must not touch (the near misses of that day)
    ("골프 치퍼 양면 왼손잡이 겸용 퍼터 뒤땅 방지 PGM 골프채 칩샷", None),           # a chipper-putter
    ("PGM 웨지 퍼터 결합 골프클럽 치퍼 Chipper 스텐샤프트 35도 양면형 TUG006", None),   # 웨지퍼터 is no zip
    ("SiMSPEC 37도 골프 컷 퍼터 컷과 퍼팅 모두 가능 리거스 클럽 순펑 택배", None),       # 37°: no putter
    ("데이비드 2세대 우디치퍼 치기쉬운 골프채 골프치퍼 칩퍼 어프로치 + 자석티", None),   # 우디치퍼 is no wood chipper
    ("NITRO 왼손잡이 치퍼 왼손 니트로골프 LH 익스트림40", None),                     # 니트로 is no knit
    ("치퍼 플립퍼 뒷땅NO 탑핑NO 완벽한 어프로치", None),                              # 탑핑 is no top
    ("골프치퍼 양면형 연습용 아이언 골프채", None),
    ("남 여 용 좌타 왼손 오른손 양방향 듀얼 양면 퍼팅 골프 채 아이언 클럽 롱 치퍼 칩퍼", None),
    ("무츠미혼마 골프 치퍼 러닝 어프로치 피치 앤 런 아이언형 카본 샤프트", None),
    ("마쓰이 골프채 치퍼 CHIPPER 어프로치 칩샷 웨지 숏게임 헤드커버 701C 34 35", None),  # a cover included
    ("핑 런닝 어프로치 칩W 스틸 치핑 웨지 남성용 Z-Z115", None),                      # a chipping wedge
    ("핑 CHIP W 스틸 웨지 [Z-Z115]", None),
    ("클리블랜드 골프 여자 스마트 솔 풀페이스 웨지", None),
    ("프로기어 R55 여성 웨지 카본 샤프트 55도", None),
    ("오디세이 골프 치퍼 퍼터 웨지 우측 37도 스틸 34.5인치 블랙", None),
    ("클리브랜드 우타 치퍼 오른손 Wmn 스마트솔 풀페이스 S58 GRRH", None),
    # 2026-11-18 review (2,558 titles of 18 queries): chippers the first words dropped ...
    ("PGM 골프채 35도 치퍼 어프로치 칩퍼터 A.TUG071-아이언그레이36", None),            # 아이언그레이 is a colour
    ("PGM 골프채 35도 치퍼 어프로치 칩퍼터 벙커 클럽 TUG071 - 아이언 그레이 양면 컷", None),
    ("PGM 남녀공용 골프 퍼터 950 스틸 클럽 샌드 웨지 큐 드라이버 피칭 치퍼 아이언 TUG019", None),
    ("무각인 치퍼 아이언 미드 그립 치핑웨지 일본 직배송", None),
    ("MAZEL 마젤 골프 칩퍼 36도 개별 5번 아이언 2개 묶음", None),
    ("월드이글 CH809 남성용 웨지 골프 38도 오른손 왼손", None),                       # 38°: no wedge
    ("PGM 골프 칩핑 퍼터 남녀 공용, 거리 및 방향을 제어할 수 있는 짧은 커팅 도구 TUG069", None),
    ("[아화골프]하이브리드 치퍼 GM 고블몬스터 양면 칩퍼 아화", None),                   # 하이브리드 치퍼
    ("오디세이 치퍼 남성 골프 유틸리티 그린 주변 어프로치용 ODYSSEY CHIPPER 2025", None),
    ("Extreme 5 Chipper 우타 치퍼 오른손 잡이 오른손잡이 쁘띠 여성용 410~5", None),     # the agency's own chipper
    ("Intech EZ 왼손잡이 치퍼 왼손 왼손잡이인텍 EZ롤 쁘띠여성용 410인치~53인치", None),
    ("Rife 우타 치퍼 오른손 잡이 RIFE RX5 여성 쁘띠 길이 37도 오른손잡이 뉴 레", None),
    ("투어 엣지 핫 런칭 4 남성 왼손 치퍼 33 Left", None),
    ("골프가방 벤세이어스 M5 치퍼 실버 골프채", None),                                   # a chipper with a bag
    # ... and the misfits it kept
    ("Tangkula 우타 치퍼 오른손 잡이 탕쿨라 910피스 남성 완전 골프채 세트 460c", "title:agency_club"),
    ("ACHETE 오른손 치퍼 잡이 525660도 골프 웨지 골프채 폴 오른손잡이 스틸 전문", "title:agency_club"),
    ("ACHETE 우타 치퍼 오른손 골프채 남여공용 퍼터 알로이 스틸 로드 실리콘 그립 5인치", "title:agency_club"),
    ("마제크 왼손잡이 치퍼 왼손 좌타 Golf 남성 SW 하이브리드 레귤러 플렉스 뉴 유틸리티", "title:agency_club"),
    ("Juggernaut Non Conforming Hi COR cc 티타늄 골프 드라이버 남성용 RO8RB", "title:other_club"),
    ("22735144 ODYSSEY 오디세이 CHIPPER 25 여성 그립 5720425 제조 업체 정품", "title:accessory"),
    ("빅티스 말렛 퍼터 커버 가죽 마그네틱 트 핫 #5 로시 투어 엣지 치퍼 호환", "title:accessory"),
    ("SquEqu 골프공 리트리버 클립 그래버, 골프 끝을 위한 퍼터 그립 피커 픽업 도구", "title:accessory"),
    ("리얼스프링 뒷마당 골프 클럽 세트 게임용 조절 가능한 플라스틱 치핑 공 야외 실내 훈련", "title:accessory"),
    ("랙앤본 여성 파이퍼 울 스커트 Piper Wool Skirt 5999619 161005363", "title:apparel"),
    ("(중고) 지브이골프코리아 치퍼 GV-60Y", "title:used"),
    ("초중고 골프 치퍼 35도", None),                                                  # 초중고 is no condition
    # the review of the 100-chipper scroll (2026-11-18): a loose head, as 50002670's parts
    ("Acer XK Chipper Head 골프 치퍼 헤드만 오른손", "title:parts"),                    # 12409532747
    ("골프 치퍼헤드 35도 단조 오른손", "title:parts"),
    ("PGM 골프치퍼 골프채 샤프트 치퍼 헤드 35도 양면형 TUG006", None),                 # 9291749263: a whole club
    ("마쓰이 치퍼 골프채 헤드커버 포함 어퍼로치 칩샷 치핑 피칭샷 런닝 어프로치 chipper", None),
])
def test_chippers_leave_not_golf_clothes_putters_wedges_and_other_clubs_out(title, code):
    screen = Screen("50002784", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002784", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # 2026-11-15, the visual lenses on 661 published junior sets: real titles of published misfits (left out now) ...
    ("F형 바 클램프 목공 고정 공구 DIY 작업 목재 접합 장비 바이스 12in", "title:not_golf"),
    ("집소 골프채 세트 놀이쿠션 유치원블록 어린이집블럭", "title:not_golf"),
    ("PGM 골프 주니어 플라스틱 교육용 연습용 클럽 골프채 조기 7번", "title:toy"),
    ("SDR - 골프채 어린이 소프트골프/안전한 실리콘", "title:toy"),
    ("SDR - 골프채 주니어용 드라이버/탄성, 반발력우수", "title:toy"),
    ("스포츠게임 어린이용 미니골프 클럽 골프채 체육시설 주니어용 체육센터 체육놀이", "title:toy"),
    ("키드짐 초등용 골프채 70cm 아이언 3번 클럽 어린이용", "title:toy"),
    ("어린이 골프채 초등용 70cm 퍼터1 공2개", "title:toy"),
    ("초등 아동 골프 59cm 유아 어린이 골프채 학생 어린이 골프 아동 골프채", "title:toy"),
    ("여성 골프클럽 풀세트 주니어겸용 경량 아이언 우드 드라이버 맞춤로고 가방포함", "title:adult"),
    ("골프 클럽 남성 풀세트 티타늄 합금 주니어 조합 중급자 골프채", "title:adult"),
    ("PGF 랩스 골드 TP BG77 남녀 골프 클럽 패키지 세트 14피스 플렉스 레귤러", "title:adult"),
    ("아스파이어 X1 여성용 완비 오른손잡이 골프 클럽 세트 일반 및 쁘띠 여성 Petite", "title:adult"),
    ("클리블랜드 골프 T 프레임 USA 70 퍼터 Right 35 Inches", "title:adult"),
    ("클리블랜드 골프 HB 소프트 밀드 퍼터", "title:adult"),
    ("Q 2세대 조절식 골프 클럽스틸 샤프트 - 내구성이 뛰어난 2부 여행 4 퍼터에서 60 Right", "title:adult"),
    # ... and real junior clubs the new words must not touch (the near misses measured that day)
    ("PGM 골프 클럽 어린이 아동 주니어 교육용 훈련용 연습용 입문용 조기 학습", None),
    ("여성용 핑크 세트 골프채 7번아이언 주니어골프채 연습용 카본 클럽 샤프트", None),
    ("주니어 골프클럽 세트 유치원 초등학생 입문용", None),
    ("스탠다드 주니어 골프 클럽 세트 3-5세", None),                 # sdr only as its own latin word
])
def test_junior_toys_adult_sets_and_not_golf_seen_on_the_sheets_are_left_out(title, code):
    screen = Screen("50002787", namespace="fairwardgolf")
    got = screen.check({"name": title, "category_id": "50002787", "product_id": "1",
                        "store": {"channel_no": "1"}})
    assert (got if got and got.startswith("title:") else None) == code


@pytest.mark.parametrize("title, code", [
    # 50002797, women's golf knit cardigans (the owner, 2026-11-19): a women's word and a cardigan word required;
    # real titles of the listing 여성 골프 니트 가디건 (category 50002797, the scouts' sample of 2026-11-19)
    ("여자 골프 방풍 니트 가디건 자켓", None),
    ("레노마골프 여성 조직감 방풍 집업 니트 가디건 RWSCN8208", None),
    ("PXG 여성골프웨어 바시티 브이넥 스웨터 니트 가디건", None),              # 스웨터 with a cardigan word stays
    ("캘러웨이 여성 가을 V넥 방풍 가디건", None),                              # no 니트: 가디건 is the knit word
    ("[AK수원점] 테일러메이드  여성 방풍 집업 니트 가디건 TWSCM8131-199", None),
    ("가이거 여성 캐시미어 가디건", None),
    ("울시 여성 UV차단 브이넥 가디건", None),
    ("카멜브리즈 GQ 배색가디건 여성 골프가디건 골프웨어", None),
    ("왁 Cashmere Whole Garment Cardigan WWWAW25731", "title:not_womens"),   # no women's word
    ("캘러웨이 방풍 집업 가디건 CWSC25F401", "title:not_womens"),
    ("엠유스포츠 아이코닉 듀오 니트 가디건 2종", "title:not_womens"),
    ("까스텔바작 구스 숏패딩 점퍼 BGBWSJ704", "title:not_womens"),
    ("울시 여성 후드집업+풀오버 니트 2종", "title:not_cardigan"),              # a 2-piece set, no cardigan word
    ("[울시] 여성 소프트터치 컴포트 후드집업+니트 2종 세트", "title:not_cardigan"),
    ("그린퀸 루네스 여성골프 니트집업", "title:not_cardigan"),
    # made up from the owner's words: a women's top that is no knit, a vest, a pullover
    ("여성 골프 구스 다운 점퍼", "title:not_knit"),
    ("여성 골프 니트 조끼 베스트", "title:not_cardigan"),
    ("LADIES golf knit pullover", "title:not_cardigan"),
    ("Women's Golf Cable Cardigan", None),
    # 2026-11-20: a windbreaker that calls itself a cardigan (12228093693); knit zip-ups named 자켓 / 바람막이 stay
    ("여성 골프 바람막이 테일러메이드 방풍 자켓 간절기 가디건 스윙 골프웨어 CO-72PP44", "title:jacket_no_knit"),
    ("Women's golf windbreaker cardigan", "title:jacket_no_knit"),
    ("여성골프방풍니트 가디건 집업 점퍼 자켓 골프복 골프웨어", None),
    ("여자 골프 방풍 니트 가디건 자켓 바람막이 겨울 티셔츠 여성골프웨어", None),
    ("볼빅골프웨어 여성 골프 패딩 하이브리드 방풍 가디건", None),             # no jacket word: left to the review
])
def test_knit_cardigans_need_a_womens_word_and_a_cardigan_word(title, code):
    screen = Screen("50002797", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002797", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # 50002798, women's golf windbreakers (2026-11-20): real titles of the listing 여성 골프 바람막이 점퍼 (767 titles in
    # 8 price bands, the agent's sample of 2026-11-20)
    ("스윙서플라이 파스텔 여성 골프 바람막이 스윙 점퍼", None),
    ("레크레아 여성 골프 바스락 경량 허리셔링 크롭 바람막이 후드 자켓", None),
    ("다운블로우 여성 경량 스판 블루종 점퍼", None),                         # 다운블로우 is a brand
    ("클라터뮤젠 여성 베스트라 후드 자켓 집업 바람막이 블랙 507784", None),    # Vestra, a jacket
    ("여성 골프점퍼 바람막이 니트 방풍 자켓 여성골프웨어", "title:knit"),      # a knit is never a windbreaker
    ("티앤드 여성골프점퍼 골프가디건 바람막이 자켓 방풍 여자골프웨어", None),   # a cardigan word with a jacket word
    ("까스텔바작 여성골프 간절기 방풍 기모안감 후드 점퍼 BDFFJP502BK", None),
    ("밀라 라이트 쉴드 점퍼 MD262F0101JP", "title:not_womens"),
    ("남자골프잠바 바람막이", "title:not_womens"),
    ("스트링조절 여성 골프 조끼", "title:not_jacket"),
    ("고엑스오 웨얼이즈마이볼 여성 골프 카라 우븐 반팔집업", "title:not_jacket"),
    ("그리너리 여성 덕다운 경량 골프패딩 바람막이자켓 GWWOT1168 BK", "title:padded"),
    ("[ WAAC ] 여성 니블릭 다운 점퍼(WWUAW26800BKX)", "title:padded"),
    ("여성 골프 에센셜 마름모 튜브 구스 다운 경량 점퍼 WO992", "title:padded"),
    ("여성 골프 비옷 롱 레인코트 방수 방풍 우비 골프웨어 아우터 점퍼", "title:rainwear"),
    ("테일러메이드 어패럴 여성 골프웨어 3L 경량 스트레치 레인 점퍼 UO-Z1YY05", "title:rainwear"),
    ("여성 트레이닝 점퍼", None),                                          # 트레이닝 is no 레인
    ("여성 골프 레인지웨어 바람막이 점퍼", None),                            # range wear, 2026-11-20
    ("왁 골프 여성 반팔 바람막이 베스트 VAM2201BKX", "title:vest"),
    ("프아린 여성골프 니트 집업 가디건 여자간절기가디건 여성골프점퍼 니트점퍼", "title:knit"),
    ("데상트골프 여성 밑단 니트 하이브리드 점퍼", "title:knit"),
    ("여성 골프 가디건 점퍼", None),
    ("여성 골프 가디건 아우터 블루종", None),                                # 블루종 is a jacket word, 가디건 unless it
    ("여성 골프 집업 가디건", "title:not_jacket"),
    ("여성 골프 바람막이 상하세트", "title:two_piece_set"),
    ("프리덴 여성 골프 아노락 반바지 투피스 세트", "title:two_piece_set"),      # 10674911182 (2026-11-21)
    ("여성 골프 바람막이 셋업", "title:two_piece_set"),
    ("볼빅 여성 골프 부클 방풍 풀집업 점퍼 SOA11", "title:knit"),              # 13783173372, a bouclé (2026-11-21)
    # 2026-11-21 (the owner's decision: fleece, vests, light down and rainwear go to Rainwear & Midlayers): left out
    ("여성 골프 아노락 후리스 바람막이 점퍼 자켓 겨울 골프 골프복 연습복 할로", "title:fleece"),   # a 50002799 card
    ("여성 골프 플리스 집업 자켓", "title:fleece"),
    ("여성 골프 경량패딩 바람막이 점퍼", "title:padded"),                    # light down: midlayers
    ("여성 골프 하프 코트 자켓", "title:coat"),
    ("여성 골프 방수 방풍 바람막이 점퍼", None),                             # 방수 is a windbreaker's function
    ("여성 골프 기모 바람막이 점퍼", None),                                  # brushed lining: still a windbreaker
    ("WAAC 여성 에어홀 트리코트 점퍼 바람막이", None),                       # tricot is no coat (2026-11-21)
    ("여성 골프 레인코트 방수 점퍼", "title:rainwear"),                       # a rain coat is rainwear first
])
def test_windbreakers_need_a_womens_word_and_a_jacket_word_and_no_padding(title, code):
    screen = Screen("50002798", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002798", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code
    jackets = Screen("50002799", namespace="fairwardgolf")                # 재킷: the same rules (2026-11-21)
    assert jackets.check({"name": title, "category_id": "50002799", "product_id": "1",
                          "store": {"channel_no": "2"}}) == code


def test_a_windbreaker_job_takes_the_jackets_rows_too_by_their_own_rules(tmp_path):
    """2026-11-21, the owner: 점퍼 50002798 and 재킷 50002799 feed one section: a job of either takes the other's rows
    (`together`), each screened by its own category's rules; any other category is still a mismatch."""
    import listing_filter as LF
    assert LF.together("50002798") == ["50002799"] and LF.together("50002799") == ["50002798"]
    assert LF.together("50002797") == []
    row = {"name": "로로얼로이 여성골프점퍼 바람막이 아트레터링 후드", "product_id": "7045315598", "store": {"channel_no": "2"}}
    screen = Screen("50002798", namespace="fairwardgolf")
    assert screen.check({**row, "category_id": "50002799"}) is None and screen.takes("50002799")
    assert screen.check({**row, "category_id": "50002797"}) == "category_mismatch" and not screen.takes("50002797")
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({"categories": {"1": [], "2": [{"code": "only_two", "tokens": [{"text": "바람"}]}]},
                                "together": {"1": ["2"]}}), encoding="utf-8")
    assert LF.together("1", str(path)) == ["2"] and LF.title_rules("2", str(path))[0]["code"] == "only_two"


def test_requires_is_all_of_the_groups_any_word_of_each_and_unless_still_wins():
    rules = [{"code": "x", "requires": [["a", "b"], ["c"]], "unless": ["zz"]}]
    assert title_rule("a c", rules) is None and title_rule("B C", rules) is None
    assert title_rule("a", rules) == "title:x" and title_rule("c", rules) == "title:x"
    assert title_rule("zz", rules) is None                                  # an unless word: the rule is off


def test_the_jackets_title_rules_are_the_windbreakers():
    """2026-11-21, the owner: 점퍼 50002798 and 재킷 50002799 feed one section; their title rules stay the same (only
    `why` differs)."""
    import listing_filter as LF
    strip = lambda rules: [{k: v for k, v in r.items() if k != "why"} for r in rules]   # noqa: E731
    assert strip(LF.title_rules("50002799")) == strip(LF.title_rules("50002798"))


@pytest.mark.parametrize("title, code", [
    # 50002796 women's fall long-sleeve golf tops (2026-11-21): real titles of the listing 여성 골프 가을 긴팔 티셔츠
    ("루이까스텔 여성 FW베이직 모크넥 티셔츠 7LOTS907 6컬러", None),
    ("PXG 골프긴팔티 KQF PKFPW4112-05 여성 하프 지퍼 하이넥 스웨터", None),           # a knit sweater is a top
    ("PUMPING 여성 골프이너웨어 발열기모 기능성티셔츠 국내생산", None),                 # a base layer
    ("말본 PXG골프긴팔티 GQT PJWCW4116-01 WOMEN WINTER WINDPROOF NEW HIGH NECK SWEATER", None),
    ("김영주골프 겨울기모 골프이너웨어 남성 봄가을 소프트 이너티셔츠 KMSMTS21", "title:not_womens"),
    ("와이드앵글 여성 골프 니트 가디건 스커트 세트", "title:cardigan"),
    ("와이드앵글 여성 골프 카라넥 니트 스커트 상하의 세트", "title:bottoms_or_set"),
    ("[골든베어] 여성 퀄팅 스웻 긴팔 티셔츠 + 와이드 롱팬츠 2종 택1", "title:bottoms_or_set"),
    ("파사디골프 여성 가을 가오리핏 뒤판 우븐배색 패딩 티베스트 P25FTV146X", "title:vest"),
    ("PXG 골프긴팔 KQF PKWPW4319-21 여성 사이드 오픈 우븐 하이브리드 다운 자켓", "title:outerwear"),
    ("여성 골프웨어 아이스 이너웨어 냉감 긴팔 골프 티셔츠", "title:cooling"),
    ("여성 볼레로토시 이너웨어", "title:arm_sleeves"),
    ("여성 골프 반팔 티셔츠", "title:short_sleeve"),
    ("여성 베스트셀러 긴팔 카라 티셔츠", None),                                   # best seller is no vest
    ("WAAC 여성 트리코트 긴팔 티셔츠", None),                                     # tricot is no coat
    ("말본골프 긴팔티 PQS M6322PKO13 스타디움 테리 풀오버 (WOMAN)", None),          # WOMAN (2026-11-21)
    ("말본 우먼스 하이넥 스웨터", None),
    ("말본 여성 컬러블록 피스테 긴팔 티셔츠", "title:outerwear"),                     # a piste (2026-11-21)
])
def test_long_sleeve_tops_need_a_womens_word_and_no_other_garment(title, code):
    screen = Screen("50002796", namespace="fairwardgolf")
    assert screen.check({"name": title, "category_id": "50002796", "product_id": "1",
                         "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, mens, womens", [
    # 2026-11-21: 50002796 feeds two sections, each job its own required words (--leaf); the women's job names none
    ("타이틀리스트 남성 골프 긴팔 티셔츠", None, "title:not_womens"),
    ("PXG MEN'S 긴팔 폴로", None, "title:not_womens"),
    ("PXG WOMEN 긴팔 티셔츠", "title:not_mens", None),                  # "men" inside "women" is no men's word
    ("남성 골프 반팔 티셔츠", "title:not_long_sleeve", "title:not_womens"),
    ("남성 골프 반팔 카라 티셔츠", "title:not_long_sleeve", "title:not_womens"),
    ("기모 남성 골프맨투맨 남자골프티셔츠", None, "title:not_womens"),          # a sweatshirt is long-sleeved (11-22)
    ("[국내매장판] 나이키 골프 남성 쿼터 집업 탑 써마 핏 빅토리 DN1948", None, "title:not_womens"),
    ("말본골프 긴팔 PQS M6321PKT07NVY M 캐시 혼방 크루넥 니트스웨터 NAVY (MAN)", None, "title:not_womens"),
    ("푸마 남성 골프 카라티 티셔츠 골프웨어", "title:not_long_sleeve", "title:not_womens"),   # a polo: sleeve unsaid
    ("람다골프 남성골프웨어 윈드브레이커 V넥 풀오버", "title:outerwear", "title:not_womens"),
    ("남성 여름 골프 냉감 이너웨어 긴팔 쿨티셔츠", "title:cooling", "title:not_womens"),
    ("남성 골프 긴팔 카라 티셔츠 가디건", "title:cardigan", "title:not_womens"),  # the shared rules bind both
    ("레디스 긴팔 garment dyed 폴로", "title:not_mens", "title:not_womens"),     # garment is no men's word (11-22)
    ("멘즈 골프 긴팔 티셔츠", None, "title:not_womens"),
])
def test_each_section_of_the_long_sleeve_tops_has_its_own_required_words(title, mens, womens):
    row = {"name": title, "category_id": "50002796", "product_id": "1", "store": {"channel_no": "2"}}
    assert Screen("50002796", namespace="fairwardgolf", leaf="mens-fall-long-sleeve-tops").check(row) == mens
    assert Screen("50002796", namespace="fairwardgolf").check(row) == womens


def test_a_job_may_name_only_a_known_section():
    import listing_filter as LF
    assert LF.leaves_of("50002796") == {"womens-fall-long-sleeve-tops", "mens-fall-long-sleeve-tops"}
    assert LF.leaves_of("50002788") == set()


def test_the_mens_tops_job_takes_the_mens_knits_and_the_womens_jobs_do_not():
    """2026-11-22: together_leaf: a job of 50002796 for the men's section takes 50002797 rows, screened by its men's
    rules; the women's tops job and the knit cardigans' job keep their own."""
    import listing_filter as LF
    assert LF.together("50002796", leaf="mens-fall-long-sleeve-tops") == ["50002797"]
    assert LF.together("50002796") == [] and LF.together("50002797") == []
    men = Screen("50002796", namespace="fairwardgolf", leaf="mens-fall-long-sleeve-tops")
    row = {"name": "캘러웨이 남성 골프 니트 반집업 스웨터", "category_id": "50002797", "product_id": "1",
           "store": {"channel_no": "2"}}
    assert men.check(row) is None
    assert men.check({**row, "name": "남성 골프 니트 가디건"}) == "title:cardigan"
    assert men.check({**row, "name": "여성 골프 니트 가디건"}) == "title:not_mens"
    # the probe of 남성 골프 니트 (2026-11-22): a season's best seller is no vest, a summer cool knit is no fall top
    assert men.check({**row, "name": "(시즌베스트입고)제이린드버그골프 남성 투어 메리노울 반집업 니트"}) is None
    assert men.check({**row, "name": "남성 골프 니트 베스트"}) == "title:vest"
    assert men.check({**row, "name": "애플라인드 26SS 남성 인견 썸머 쿨니트 3종"}) == "title:cooling"
    # the men's pilot review (2026-11-22): down-filled pullovers, a cooling stretch polo and summer tops
    tee = {**row, "category_id": "50002796"}
    assert men.check({**tee, "name": "마스터베어 오리털 티셔츠 W 0401 골프 긴팔티 골프웨어 남성용"}) == "title:outerwear"
    assert men.check({**tee, "name": "테일러메이드 어패럴 남성 골프웨어 골프 티셔츠 카라 긴팔 기본 쿨 스판 26-P1741C"}) == "title:cooling"
    assert men.check({**tee, "name": "남자 골프 티셔츠 여름 긴팔 카라티 기능성 셔츠 빅사이즈"}) == "title:summer"
    assert men.check({**tee, "name": "김영주골프 남성 골프웨어 긴팔 카라 티셔츠 기능성 봄 여름 가을 골프복 상의(M7ST57)"}) is None
    assert men.check({**row, "name": "남성 여름 골프 니트 스웨터"}) == "title:summer"
    assert Screen("50002796", namespace="fairwardgolf").check({**row, "name": "여성 골프 니트 스웨터"}) == "category_mismatch"
    knits = Screen("50002797", namespace="fairwardgolf")                    # the cardigans' job: as before
    assert knits.check({**row, "name": "여성 골프 니트 가디건"}) is None
    assert knits.check(row) == "title:not_womens"


@pytest.mark.parametrize("title, code", [
    # 50002802, Golf Skirts & Culottes (2026-11-22): the probe's cards, 480 of 490 kept
    ("여성 골프스커트 앞뒤 언발란스 플리츠 골프치마 여자골프웨어", None),
    ("왁 골프 플리츠 큐롯스커트 KCM22401BUX", None),                       # no women's word: a skirt is women's
    ("클래식 테니스스커트 주름스커트 보에르", None),
    ("DAYSILY GOLF 여성 골프웨어 플레인 주름치마 골프스커트 여자골프복 연습복 필드룩", None),   # 플레인 is no rain
    ("[카파 공식몰] 골프 포켓 스커트팬츠 여성 3컬러", None),
    ("J2M골프 비치마 주머니가 달려 편리한 레인스커트", "title:rain"),
    ("골프 비치마 주머니있는 레인스커트 남녀공용 방수 우비치마", "title:rain"),
    ("화이트베어 허리밴딩 스판 여성 골프바지 9부 부츠컷 반바지 치마 스커트 플리츠 큐롯", "title:trousers"),
    ("수이골프 만능 담요 치마 바지위 치마위 착용 무릎 스포츠 여성 학생 사무실 겨울", "title:not_garment"),
    ("여성 골프 반바지 숏팬츠", "title:not_skirt"),
    ("남성 골프 스커트", "title:mens"),
])
def test_skirts_need_a_skirt_word_and_leave_out_rain_and_trousers(title, code):
    assert Screen("50002802", namespace="fairwardgolf").check(
        {"name": title, "category_id": "50002802", "product_id": "1", "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # 50002801, Golf Pants (2026-11-23): the probe's cards, the owner's words; a golf maker needs no golf word
    ("Alkans 가을 겨울 남성 골프바지 남자 골프웨어 조거 팬츠 SM F085", None),
    ("여성 골프바지 밴딩 여성골프웨어 블랙 슬림일자 숏", None),                    # 숏: a short inseam, no shorts
    ("티앤드 여성골프바지 골프웨어 간절기 부츠컷핏 9부 숏", None),
    ("커터앤벅 남성 스탠다드 솔리드 바지 - CBM3MPT331", None),                     # a golf maker (the owner)
    ("제이린드버그 경량 타이트핏 팬츠", None),
    ("[울시] 남성 신축성 좋은 링클프리 팬츠 3종 택1", "title:not_golf"),           # casual slacks, no golf maker
    ("텐셀 여성 골프 보정속옥 이너웨어 기능성 복부 보정 슬리밍 팬티", "title:not_pants"),
    ("나이키 골프 남성반바지 드라이 핏 빅토리 10.5인치 골프쇼츠 CU9741 010", "title:shorts"),
    ("여성 골프 반바지 4부 스판 골프웨어 빅사이즈 88까지", "title:shorts"),
    ("면 3부 골프 속바지 여성 골프웨어 헬로버디 국산 골프이너", "title:shorts"),
    ("골프 속바지 가벼운 착용감 골프치마", "title:shorts"),
    ("남성 골프바지 + 긴팔 폴로티 세트", "title:other_item"),                       # a set (the pilot's review)
    # the brand probe (14 queries, 2026-11-23)
    ("[온라인단독] 남성 포켓스티치 사이드밴드 팬츠 2종 택1_BGFMPT401 (정상가 150,000원)", None),   # Castelbajac's code
    ("다니골프 부츠컷 슬랙스", None),                                                # slacks are trousers
    ("[현대백화점][와이드앵글] WWU23371 WG 카고 버뮤다 팬츠 WWU23371", "title:shorts"),
    ("키즈 주니어 골프 슬랙스", "title:kids"),
    ("남성 골프바지 바지 볼링 당구 유니폼 남자 작업복 겨울 기모 골프웨어GLBLU1M502", "title:not_golf_use"),
    ("파리게이츠 잭 바니 여성 골프 레인웨어 바지 4컬러", "title:rain"),
    ("남성 골프 바지 드라이빙레인지 웨어", None),                                    # 레인 alone is no rain
    # the drafts' review (2026-11-24): a top or tactical work pants in a title too
    ("남성 골프바지 + 기모 긴소매 세트", "title:other_item"),
    ("언더아머 골프 택티컬 팬츠", "title:not_golf_use"),
])


def test_golf_pants_need_a_trousers_word_and_leave_out_shorts(title, code):
    assert Screen("50002801", namespace="fairwardgolf").check(
        {"name": title, "category_id": "50002801", "product_id": "1", "store": {"channel_no": "2"}}) == code


def test_a_makers_own_store_needs_no_golf_word():
    """Callaway's store (callawaygolf_korea, 2026-11-23): its titles name neither the maker nor golf."""
    row = {"name": "T/T 남성 기모 슬림핏 팬츠", "category_id": "50002801", "product_id": "1",
           "store": {"channel_no": "2", "slug": "callawaygolf_korea"}}
    screen = Screen("50002801", namespace="fairwardgolf")
    assert screen.check(row) is None
    assert screen.check({**row, "store": {"channel_no": "2", "slug": "other"}}) == "title:not_golf"


@pytest.mark.parametrize("title, code", [
    # 50002793, Golf Travel Covers (2026-11-28): the probe's cards (cards.json), the owner's words widened
    ("테크스킨 경량 트레블 골프백 항공커버", None),
    ("말본골프 트래블 캐디백 커버 GREEN M6143PAC03GRN", None),                       # 트래블, no 항공 / 여행
    ("바퀴 달린 항공사용 골프 여행 가방 - 남녀용 1680D 카트 큰 포켓 여행용 에어 태그", None),   # 가방
    ("케이로 PGM 골프백 항공커버 바퀴형 이동 고급 폴딩식", None),                     # wheeled: kept (the owner)
    ("리젠시 골프백 ABS 항공커버 보호패드포함 하드케이스 캐디백 휠 바퀴 항공카바", "title:hard_case"),
    ("내일은버디 골프항공백 하드쉘 골프백 골프채 하드케이스 항공커버", "title:hard_case"),
    ("GOLF 트래블 하드 케이스 네이비", "title:hard_case"),
    ("테크스킨 퓨어커버 골프백 투명 후드커버", "title:not_travel_cover"),            # a hood for the bag's top
    ("리젠시 골프백 후드커버 똑딱이 버튼형 캐디백 방수 헤드커버 나일론 TPU", "title:not_travel_cover"),
    ("심스펙 골프클럽 보호패드 골프 항공커버 항공백", "title:club_protector"),
    ("골프채 골프 캐리어 보호 장비 골프 트래블 백 보호대 운반", "title:club_protector"),
    ("여행준비SET 캐리어파우치6종+캐리어밴딩끈 휴가 캠핑 짐싸기 가방정리", "title:packing_pouch"),
    ("세븐힐스 에어커버 항공커버 골프채보호 골프여행 헤드보호", "title:club_protector"),    # an inflatable (pilot of 5)
    ("absolute 골프 항공커버", None),                                                # abs inside a word
    # the pilot of 30's review (2026-11-28): a refurbished second (MacKulty 13156779017's values, as a title)
    ("맥컬티 골프백 항공커버 썬셋 오렌지 (리퍼브제품)", "title:refurbished"),
    ("골프 항공커버 B급 전시상품", "title:refurbished"),
    ("맥컬티 골프백 항공커버 캐디 가방 포에버 뉴 트래블 카바", None),
    ("중고등용 골프 항공커버 페리퍼플", None),                                  # 중고 and 리퍼 inside words
])
def test_golf_travel_covers_need_a_travel_and_a_cover_word_and_leave_out_hard_cases(title, code):
    assert Screen("50002793", namespace="fairwardgolf").check(
        {"name": title, "category_id": "50002793", "product_id": "1", "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # 50002790, Golf Duffel Bags with Shoe Compartments (2026-11-29): the probe's titles, the owner's words widened
    ("타이틀리스트 코어 에센셜 보스턴백 신발수납 가능 TA22CEBBK", None),
    ("브리지스톤 골프 코듀라 원단 슈즈포켓 골프 보스턴백 BBG370", None),                 # 슈즈, no 신발
    ("다미겨미 대용량보스톤백 신발분리 운동가방 여행용 출장가방", None),                   # 보스톤
    ("나이키 골프 더플백 보스턴백 옷가방 골프화 아카데미 S 골프용품", None),               # 골프화
    ("무클 골프보스턴백 남성 여성 신발보관 캐리어결합 대용량 골프가방", None),              # 캐리어결합: no wheels
    ("PGA 투어 솔리드 클래식 보스턴백 골프 가방", "title:not_boston_shoe_bag"),          # no shoe word
    ("볼빅 VBAB 오로라 여성 골프가방 바퀴형 보스턴 캐리어+홀로그램 신발주머니 포함", "title:wheeled"),
    ("말본 골프백 케리어 바퀴형 경량 보스턴백 캐디 휠 골프화수납 방수 스탠드 라운딩 골프가방", "title:wheeled"),
])
def test_golf_boston_bags_need_a_boston_and_a_shoe_word_and_leave_out_wheels(title, code):
    assert Screen("50002790", namespace="fairwardgolf").check(
        {"name": title, "category_id": "50002790", "product_id": "1", "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # 50002814, Laser Rangefinders (2026-11-29): the probe's titles, the owner's words widened
    ("알투지 메이트 미니 삼각측정 레이저 골프 거리측정기 R2G MATE MINI", None),
    ("부쉬넬 A1 SLOPE A1 슬로프 거리측정기", None),                                       # no 레이저: a laser
    ("투힘 버디버디 TB-01 골프 레이저 거리 속도 측정기", None),                             # 거리 ... 측정기 apart
    ("니콘 쿨샷 COOLSHOT 20G II 골프용 거리계", None),                                    # 거리계
    ("알투지 메이트 하이브리드 레이저 GPS 지자기 골프 거리측정기 R2G MATE HYBRID", None),       # a hybrid stays
    ("파인캐디 UPL9 mini 골프 거리측정기 스캔기능 삼각측량 초소형 초경량 레이저", None),          # 삼각측량, not 측량
    ("[카네정품]부쉬넬 PRO XM 레이저 거리측정기 (전용 케이스 포함)", None),                    # its case included
    ("부쉬넬 A1 슬로프 골프 거리측정기 전용케이스 포함", None),
    ("캐디톡 미니온 미니온플러스 거리측정기 듀오팩 1+1세트", None),                           # a pack: sold as is
    ("[증정] 보이스캐디 T9 시계형 골프거리측정기 + 시계파우치", "title:gps_device"),
    ("[골프공 증정] 2026 보이스캐디 T13 PRO 골프거리측정기 + Npay 1만", "title:gps_device"),   # a GPS watch's code
    ("도미 DORMIE 골프 레이저 거리측정기 T200 풀메탈 삼각측정", None),                        # T200, not T20
    ("보이스캐디 VC4 음성형 충전식 골프거리측정기", "title:gps_device"),
    ("[슈퍼적립] PRGR 블랙 포켓 런치모니터 골프 속도 거리측정기", "title:launch_monitor"),
    ("보이스캐디 레이저FIT 거리측정기 케이스", "title:accessory"),
    ("볼빅 투어퍼펙트 골프거리측정기 프리미엄 전용케이스", "title:accessory"),
    ("파나소닉 리튬 CR2 골프 거리측정기 부쉬넬 니콘 건전지 배터리", "title:spare_battery"),
    ("니콘정품 FORESTRY PRO ll 레이저 거리측정기 포레스트리 프로 2 신제품", "title:not_golf_laser"),
    ("삼성전자 갤럭시 워치8 골프에디션 40mm (스마트캐디 3년 이용권 포함)", "title:not_laser_rangefinder"),
    ("[대여] 골프 거리측정기 대여 파인캐디 UPL5 미니 레이저 단기 렌탈 5일기준", "rental"),
])
def test_laser_rangefinders_keep_the_lasers_and_leave_out_gps_accessories_and_batteries(title, code):
    assert Screen("50002814", namespace="fairwardgolf").check(
        {"name": title, "category_id": "50002814", "product_id": "1", "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title, code", [
    # 50002814, the review of the 92 published by fairwardgolf-50002814-20261130T102942Z (2026-11-30): real titles
    ("[보쉬] 레이저 거리 측정기 GLM-40", "title:not_golf_laser"),                          # 4975293319, Bosch
    ("머레이 레이저 거리측정기 L-40 휴대용 방수 방진 길이 부피 높이 면적 거리 측정 USB충전",
     "title:not_golf_laser"),                                                             # 5604850183, Murray
    ("레이저 거리측정기 BOSCH GLM 50 C", "title:not_golf_laser"),                          # latin spelling
    ("TUSITA 부쉬넬 투어 V5 슬로프 쉬프트 골프 거리 측정기 커버 케이스", "title:accessory"),   # 5941843503
    ("Bushnell Tour V2 V3 V4 V5 Pro X2 Pro XE 용 골프 레이저 거리계 거리 측정기 호환용 하드쉘 운반 케이스 거리계 커버",
     "title:accessory"),                                                                  # 5697589841, JAWEGOLF
    ("[보상판매] 보이스캐디 LASERPRO (레이저프로) 손떨림캔슬링 레이저 골프거리측정기", "title:trade_in"),  # 13869072690
    # must not match: rangefinders sold with their case, a pack, the words' neighbours (all real titles)
    ("캐논 파워샷 PowerShot 골프 거리측정기+하드쉘케이스+프리미엄 자석 케이스", None),        # 12291358609
    ("[제핏] 비시크 골프거리측정기 + 하드케이스포함", None),                                  # 7073215624
    ("[카네정품]부쉬넬 투어 V7 SHIFT 레이저 거리측정기 (전용 케이스 포함)+투어스테이지 골프공 3구", None),
    ("볼빅 V2 디즈니 레인지파인더 골프 거리측정기 가죽케이스 포함", None),
    ("캐디톡 미니온 99g 초경량 레이저 골프 거리측정기 듀오팩 1+1세트", None),
    ("웰센스 골프거리측정기 블랙이글 제로 WS801 슬로프 삼각 측정 핀사커 졸트 미터 야드", None),
    ("적외선 레이저 거리측정기 휴대용 골프거리측정기", None),   # 5449895381 Murray BD-40: no title word (known gap)
    ("보이스캐디 레이저 골프거리측정기 + 실리콘커버 증정", None),                              # a gift cover
])
def test_laser_rangefinders_leave_out_builders_meters_covers_and_trade_ins(title, code):
    assert Screen("50002814", namespace="fairwardgolf").check(
        {"name": title, "category_id": "50002814", "product_id": "1", "store": {"channel_no": "2"}}) == code


def _collected(pid):
    with open(os.path.join(FX, "collected", f"{pid}.json"), encoding="utf-8") as f:
        return json.load(f)


def test_the_page_title_is_screened_like_the_listing_row():
    """2026-11-30, 13086232982 (fixtures/collected): '[중고]' only in the page's name: the row passes, the page not."""
    screen = Screen("50002814", namespace="fairwardgolf")
    line = _collected("13086232982")
    assert screen.check({**line["listing"], "key": line["key"]}) in (None, "already_published")
    assert screen.page_title_hit(line) == ("title:used", "[중고] 당일출고 [카네] 2026 부쉬넬 투어 V7 쉬프트 거리측정기")
    assert not screen.counts                                       # the job counts it as its not_taken event


@pytest.mark.parametrize("pid, code", [
    ("4975293319", "title:not_golf_laser"), ("5941843503", "title:accessory"), ("5697589841", "title:accessory"),
    ("13869072690", "title:trade_in"),
    ("12291358609", None), ("7073215624", None), ("12057643689", None), ("13098555543", None), ("10849485365", None),
])
def test_the_reviews_real_pages_through_the_page_title_screen(pid, code):
    hit = Screen("50002814", namespace="fairwardgolf").page_title_hit(_collected(pid))
    assert (hit and hit[0]) == code


def test_the_page_title_screen_keeps_the_listings_store_and_stop_word_behaviour():
    line = {"listing": {"category_id": "1", "store": {"slug": "makerstore"}},
            "details": {"name": "드라이버 렌탈", "page_title": "중고 골프 : 중고샵"}, "specs": {"name": "드라이버"}}
    rule = [{"code": "no_golf", "requires": [["골프"]], "tokens": [], "unless_stores": ["makerstore"]}]
    screen = Screen("1", namespace="x", category_rules=rule, exclusions=load_exclusions())
    assert screen.page_title_hit(line) == ("rental", "드라이버 렌탈")                  # the stop word, as a row's
    line["details"]["name"] = "드라이버"
    assert screen.page_title_hit(line) is None            # the maker's own store: as check(); page_title not read
    line["listing"]["store"]["slug"] = "other"
    assert screen.page_title_hit(line) == ("title:no_golf", "드라이버")
    assert screen.check({"name": "드라이버", "category_id": "1", "store": {"slug": "other"}}) == "title:no_golf"


@pytest.mark.parametrize("title, code", [
    # 50002819, Character & Novelty Headcovers (2026-12-01): the leaf's saved titles (listings of 2026-11-02 and
    # 2026-11-12; the probe stopped at a captcha); the owner's literal 캐릭터 + 헤드커버 (narrowed back 2026-12-01), a club's cover too (2026-12-02)
    ("캐릭터 드라이버 클럽커버 불리스13 선물용 충격보호 답례품 주니어 케이스 스크래치방지 골프채 퍼터보관", None),
    ("동물 캐릭터 클럽 유틸리티커버 여성 주니어 흰토끼 골프채 여친 선물", None),
    ("고양이 드라이버 클럽 동물 커버 여성 선물용 기념품 커플용 주니어 답례품 골프채덮개 포인트 악세사리", "title:not_character"),
    ("귀여운 강아지 드라이버 커버 부드러운 골프채 헤드 커버 골프 인형", "title:not_character"),
    ("코지온 골프 클럽 커버, 재미있는 프렌치 불독/슬롯 헤드 남성, 여성 및 어린이용 플러시 애니멀 드라이버 커버", "title:not_character"),
    ("소렌토로 HE-507 고양이 퍼터 커버", "title:not_character"),
    ("한사골프 8188 사자 동물 드라이버 골프채 커버", "title:not_character"),
    # 악세사리 퍼터보관 read bare is 악세사리퍼터: no 리퍼
    ("캐릭터 유틸리티 클럽커버 불리스13 답례품 골프입문 선물 악세사리 퍼터보관 캐디백 주니어 케이스 커플용", None),
    ("캐릭터 유틸리티 헤드커버 답례품 골프입문 선물 악세사리 퍼터보관 캐디백 주니어 케이스 커플용", None),
    ("네오프렌 골프 아이언 커버 9개세트 스포츠 골프채 헤드 커버 보호", "title:not_character"),     # plain covers
    ("마그네틱 골프 퍼터 커버 인조 골프채 헤드 커버 가죽 용품", "title:not_character"),
    ("디자인펌프 어린이 썬캡 핑크라마 외부활동 머리둘레조절가능", "title:not_character"),
    ("산리오 캐릭터 골프 항공커버 스포츠 골프백 트래블 3335020700", "title:not_headcover"),      # 50002793's
    ("이웃집 토토로 캐릭터 골프채 헤드 커버 케이스 캐릭터인형", "title:character_ip"),            # 50002820's
    ("스누피 캐릭터 드라이버 헤드커버 골프 선물", "title:character_ip"),
    ("스타벅스 골프 드라이버 헤드커버 우드커버 테디베어 캐릭터", "title:character_ip"),          # 2026-12-02, 13703999627
    ("콜리스 드라이버커버 불리스11 캐릭터 헤드커버", "title:no_online_resale"),   # 2026-12-03: Collys, no online resale
    ("[정품] 스누피 캐릭터 드라이버 헤드커버", None),                                           # read, held unless
    ("타이틀리스트 스타워즈 캐릭터 헤드커버", None),                                             # the page says so
    ("남성 아이언 맨즈 동물 캐릭터 헤드커버", None),
    ("귀여운 곰 캐릭터 드라이버 헤드 커버", None),                                              # 헤드 커버 read bare
    ("캐릭터 헤드커버 키링 미니 골프 인형", "title:not_a_headcover"),
    ("캐릭터 드라이버 헤드커버 볼마커 증정", None),                                              # a gift with it
    ("시나모롤 캐릭터 골프 장난감 헤드커버 세트", "title:character_ip"),
    ("귀여운 캐릭터 골프 장난감 헤드커버 세트", "title:kids_toy"),
    ("[중고] 캐릭터 드라이버 헤드커버", "title:used"),
    # 2026-12-02, the owner ("Да, расширить"): a cover named by its club is a headcover too (the pilot's first batch)
    ("캐릭터 일자형 퍼터커버 골프 블레이드 커버", None),                                         # 8966573270
    ("골프 귀엽고 세련된 여성용 아이언커버 동물 캐릭터 9개 세트", None),                           # 13336879662
    ("햄스터 드라이버커버 골프채 골프 헤드 인형 커버 캐릭터", None),                               # 6242738961
    ("골드래빗 강아지 캐릭터 블레이드 일자형 퍼터 커버", None),                                   # 9091331871
    ("라인프렌즈 캐릭터 드라이버 커버 V2 2종 택1", "title:character_ip"),                        # 13850964191
    ("스누피 유틸리티 하이브리드 커버 귀여운 캐릭터 골프채 헤드 카바", "title:character_ip"),       # 10849445909
    ("콜리스 파일럿 베어 캐릭터커버 드라이버/우드/유틸", "title:not_headcover"),                  # no club word joined
    ("포포베 캐릭터 퍼터키퍼 커버 분실방지 12종", "title:not_headcover"),                         # a putter keeper
    # 2026-12-02, the pilot of 30's review: characters that passed, and park golf
    ("골프 캐릭터 헤드커버 드라이버용 테드 TED", "title:character_ip"),                          # 2828696703
    ("뽀빠이드라이버커버 올리브 골프채 헤드커버 캐릭터 인형", "title:character_ip"),               # 10533469000
    ("골프용품 캐릭터 헤드 카바 선물용 남성 여성 골프채 골프 드라이버 커버 할리퀸", "title:character_ip"),   # 13655732752
    ("골프 캐릭터 헤드커버 드라이버용 케어베어 귀여운 클럽커버 골프선물 H-235", "title:character_ip"),     # 5797283800
    ("[스팍스]남성 캐릭터 파크골프 헤드커버 SO3MAV001", "title:park_golf"),                        # 12484125096
    ("캐릭터 스테드 드라이버 헤드커버", None),                                                    # not Ted
    # 2026-12-03, the pilot of 100's review: characters that passed, and Collys (no online resale)
    ("골프 캐릭터 헤드커버 드라이버용 못말리는 어린 양 숀 라이트 LITE H-379 클럽커버", "title:character_ip"),  # 5680559983
    ("라바 일자 캐릭터 퍼터커버", "title:character_ip"),                                          # 11535988108
    ("NEW 라바 캐릭터 드라이버 헤드커버", "title:character_ip"),                                  # 10272454195
    ("슈퍼소닉 드라이버커버 인형 캐릭터 골프 헤드커버", "title:character_ip"),                     # 11639018504
    ("골프 선물 캐릭터 인형 헤드카바 남자여자 선물용 골프 커버 드라이버 카바 코카콜라 뚜껑", "title:character_ip"),  # 13686714252
    ("골프 캐릭터 헤드커버 드라이버용 츄츄캣 고양이 귀여운 클럽커버 H-353", "title:character_ip"),   # 5682857855
    ("골프잇 일본정식수입 츄츄캣 드라이버커버 인형 캐릭터 골프 헤드커버 H353", None),               # 11034385408: 정식
    ("콜리스 우드커버 불리스11 캐릭터 헤드커버", "title:no_online_resale"),                       # 13273201437
    ("캐릭터 고무라바 퍼터커버", None),                                                           # rubber, not Larva
])
def test_character_headcovers_need_a_character_and_a_cover_word_and_leave_out_unlicensed_ip(title, code):
    assert Screen("50002819", namespace="fairwardgolf").check(
        {"name": title, "category_id": "50002819", "product_id": "1", "store": {"channel_no": "2"}}) == code


@pytest.mark.parametrize("title,code", [
    ("오브제 캔들 큐브 블랙베리 앤 베이 양초 인테리어 선물", None),
    ("미니안개 디자인 소이캔들 워머전용 베이 300g 선물 답례품", None),          # a candle made for a warmer
    ("테이퍼 캔들 / 테이퍼초 촛대캔들 긴초 인테리어", None),
    # 2026-12-06, the Christmas sources: a candle that names its holder stays, a tealight holder does not
    ("나팔꽃 유리 촛대 + 테이퍼 캔들 레드 그린 2종 세트 (선물포장) 연말 선물 크리스마스", None),
    ("크리스마스 노엘 와인 테이블 홈파티 선물세트 루돌프 와인병 장식 테이퍼 캔들 유리 촛대", None),
    ("크리스마스 테이퍼 오브제 캔들 2color 인테리어 촛대 향초 실내 방향제 홈파티 집들이", None),
    ("촛대 캔들 오브제 인테리어 미드센추리 집들이 답레품 선물 크림 클린코튼", None),
    ("감성 엔틱 클래식 오브제 크리스탈 촛대 티라이트 무드 캔들 인테리어 집들이선물", "title:not_a_candle"),
    ("하모니캔들워머 엔틱미니 양키캔들선물세트 (밝기조절)", "title:not_a_candle"),
    ("글라스 유리 양초 LED 심지 흔들리는 캔들", "title:not_a_candle"),
    ("소이캔들 만들기세트 DIY", "title:craft_kit"),
    ("[한개부터 맞춤라벨]3oz소이캔들 답례품(90ml)", "title:made_to_order"),
    # 2026-12-07, the owner: matches and lighters never ship; one sold alone is not taken, a candle set with them is
    ("허니플라밍고 미니성냥", "title:fire_starter"),
    ("프레쉬 Well-Matched Matches 성냥", "title:fire_starter"),
    ("캔들라이터 향초 양초 점화기 긴 라이터 캔들 불붙이는 도구 랜덤 컬러", "title:fire_starter"),
    ("캔들라이터", "title:fire_starter"),
    ("보틀 캔들 성냥개비 라이터 케이스", "title:fire_starter"),
    ("PRESH 소이캔들 X-MAS 캔들매치세트 (향초 60g 2개+성냥 180개비)", None),
    ("눈사람 캔들 세트 (카드,엽서,성냥 포함) / C타입 아메리칸런드리 연말 선물 크리스마스", None),
    ("프레시 빅 캐니스터 캔들 / 토마토리프 THANK YOU 캔들라이터 소이캔들 우드심지", None),
    ("베이비 포니 캔들+키링 세트 / 화이트 브라운 베이지 캔들라이터", None),
    ("[류블류샵] 캔들 티라이터 홀더 빈티지 우드 네츄럴 촛대", None),
])
def test_candles_leave_out_warmers_kits_and_made_to_order(title, code):
    """Choux Candles, the probe of 2026-12-03."""
    assert title_rule(title, title_rules("50003353")) == code


# ---- Choux Home Scents (2026-12-11): solid home fragrance only, the six leaves together, one screen

HOME_SCENTS = ("50003356", "50000968", "50003357", "50002677", "50002682", "50006997")


@pytest.mark.parametrize("category, title, code", [
    # kept: plaster, wax tablets, sachets, paper tags, potpourri, solids, whose keywords may name a diffuser or a car
    ("50003356", "르미에 에테르 퍼퓸 사쉐 옷장 차량용 방향제 종이디퓨저 선물 향기 8종 15g 2개", None),
    ("50003356", "르미에 아이엠퍼퓸택 종이 방향제 2개 실내용 차량용 걸이형 냄새제거 페이퍼 디퓨저", None),
    ("50003356", "[10+1] 사쉐방향제 샤쉐 퍼퓸샤쉐 방향제 향수 향 15g 18g 신발장 서랍장", None),
    ("50003356", "[산타마리아노벨라]포푸리 백 100g (리필용)", None),
    ("50003356", "태권도 체육관 답례품 도복 베어 태권도장 단체선물 개업 오픈", None),     # no word needed in 50003356
    ("50002677", "[50%]르미에 더 라운지 러버퍼퓸 _오브제 고체 디퓨저 방향제(20gX2개)", None),
    ("50002682", "옷장방향제 옷장탈취제 걸이형방향제 사쉐 클린코튼, 15g, 6개", None),
    ("50000968", "화접도 왁스방향제", None),
    ("50003357", "걸이용 액막이 명태 석고방향 클린코튼 결혼 개업선물 답례품 신혼부부", None),
    ("50003357", "[산타마리아노벨라] 26홀리데이 나탈레 왁스 오너먼트 30gx4 4개입", None),
    ("50006997", "X-mas 베어 윈터 에디션 석고방향제 답례품", None),
    ("50003356", "르미에 퍼퓸택 함께살고양 귀여운 고양이 캐릭터 방향제 퍼퓸택 차량/실내용", None),  # 11979671259
    # each rule's exception (2026-12-11, the review; no saved title has these shapes, so written to the rule):
    ("50003356", "석고방향제 실내 차량용", None),                    # car_freshener: the room as well
    ("50003357", "캔들워머용 왁스 타블렛 석고방향제", None),          # warmer_lamp: 워머용, a melt for a warmer
    ("50003356", "캔들샵 석고방향제 곰돌이", None),                   # candle: a solid word beside 캔들
    ("50000968", "사쉐 + 성냥 세트", None),                          # fire_starter: a sachet with matches
    # left out: liquids, car-only, warmers and lamps, candles, matches, incense, tools and decor
    ("50003356", "메르시앤코 프래그런스 오일 10ml 디퓨저 아로마 석고 실내 방향제 플라워마켓", "title:liquid"),
    ("50003356", "[30%]르미에 텐저린 제주 맨도롱 청귤 에디션 (룸스프레이 100mL 2개+종이택 1개)", "title:liquid"),
    ("50003356", "[산타마리아노벨라]프로퓨모 뻬르 앰비엔테 프리지아 250ml", "title:liquid"),
    ("50003356", "허니플라밍고 홈 프래그런스 미스트 (룸&패브릭 스프레이)- 네 가지 향", "title:liquid"),
    ("50003356", "카프레쉬너 차량용 종이방향제 6g, 12개", "title:car_freshener"),
    # a plaster or solid for the car only (2026-12-11, the review; Naver's car leaf 50014980): 석고 names no place,
    # 자동차 실내 is the car's inside
    ("50003356", "미니 헬로얼굴고양이 차량용석고방향제 클린코튼", "title:car_freshener"),               # 5326708874
    ("50003356", "눈사람 석고방향제 차량용방향제 클린코튼 퇴사 개업 연말선물 크리스마스답례품", "title:car_freshener"),  # 13907753327
    ("50003356", "[1+1] 차량용고체방향제 차량고체방향제 200g 자동차 실내용 냄새제거", "title:car_freshener"),  # 12662963535
    ("50003356", "차량용 석고방향제 송풍구 클립", "title:car_freshener"),
    # a car decoration (the owner 2026-12-11: Allure 12167547213 withdrawn, its plasters ship with a vent clip)
    ("50003356", "충성곰돌이 커플 석고방향제 군인선물 답례품 신차 주차번호판 디퓨저 무료선물포장 진급 승진",
     "title:car_freshener"),                                                                       # 11554783328
    ("50003356", "액막이 명태 북어 석고방향제 차꾸미기 주차번호판 신차선물 답례품 돌잔치 결혼식 퇴사", "title:car_freshener"),
    # dried plant material sold as the product (the owner 2026-12-11: AN.J 4466842492 withdrawn); decorated solids stay
    ("50000968", "벌레퇴치 시나몬스틱 계피 천연방향제 모기기피 가랜드 실내 방향제", "title:dried_plant"),      # 4466842492
    ("50003356", "벌레퇴치 시나몬 가든 글라스 SET 천연 계피 실내 방향제 습기제거 공기정화 집들이 선물", "title:dried_plant"),
    ("50003356", "시나몬스틱 장식 석고방향제", None),
    ("50003357", "캔들워머 왁스 타블렛", "title:warmer_lamp"),
    ("50003357", "프레이 캔들워머용 할로겐전구 5개 220V 35W", "title:warmer_lamp"),
    ("50003357", "에인디 아르볼 캔들워머 블랙 우드 타이머 100% 아로마 리얼 유칼립투스 캔들460g 세트", "title:warmer_lamp"),
    ("50003357", "프레이 소이캔들 라이트 라지자 향초 623g PY01", "title:candle"),
    ("50000968", "청자상감운학모란국화문매병 향초", "title:candle"),
    ("50000968", "허니플라밍고 미니성냥", "title:fire_starter"),
    ("50003356", "메르시앤코 포즈 인센스스틱 홀더세트", "title:not_a_scent"),
    ("50003356", "[LONG] 이오난사 스프링 식물 SET 플랜트 공기정화 모스트레이 화분 오브제 소품", "title:not_a_scent"),
    ("50000968", "B급 할인 상품 모음 / 가짜책 모형책 잡지책 카페 인테리어 소품", "title:not_a_scent"),
    ("50000968", "류블류샵 망고나무 우드 트리  인테리어 크리스마스 소품", "title:not_a_scent"),
    ("50006997", "돌잔치 답례품 수건 세트", "title:no_scent_word"),
])
def test_home_scents_take_solid_home_fragrance_only(category, title, code):
    """Read on the 193 saved titles of the six leaves (research/home-scents): 74 kept, 119 out, no fit out. The
    owner's word of 2026-12-11 (car decoration, dried plants): 6 more of the 129 saved titles found again out, Allure's
    four plasters and AN.J's two cinnamon sets."""
    assert title_rule(title, title_rules(category)) == code


@pytest.mark.parametrize("category, title, code", [
    # the pilot's own (2026-12-11): a reed diffuser with a sachet, saved by liquid's 사쉐 exception (11697687030)
    ("50003356", "르미에 디퓨저 스프링 가든 퍼퓸사쉐 향기 세트 (+35cm 블랙섬유리드 추가증정)", "title:not_solid"),
    ("50002677", "아로니카 센티드 비즈방향제 고체 200g", "title:not_solid"),        # the bead jar's own name
    ("50002677", "젤형 고체 방향제 사쉐", "title:not_solid"),
    ("50003356", "퍼퓸 사쉐 + 리필 오일 10ml", "title:not_solid"),                 # a volume beside a sachet word
    # kept: Naver's picklist "ml(g)", a reed word inside another (그리드, 브리드), the pilot's sachets
    ("50002677", "라피네르 크라프트 퍼퓸 샤쉐 실내 종이방향제 사쉐 실내 방향제 디퓨저 집들이선물", None),   # 9455050849
    ("50003356", "하트사쉐 2컬러, 세 가지 향", None),                                                       # 12697926979
    ("50003356", "사쉐 74ml(g) 우디피그", None),
    ("50003356", "그리드 패턴 석고방향제", None),
])
def test_home_scents_leave_out_a_liquid_or_gel_whatever_solid_word(category, title, code):
    """2026-12-11, the Home Scents pilot of 5: Lemier's diffuser + sachet set went to the drafts through liquid's
    사쉐 exception; not_solid has none. Measured on the 195 saved titles of the six leaves: one more out (that set)."""
    assert title_rule(title, title_rules(category)) == code


def test_the_six_home_scent_leaves_are_one_job():
    """`together` both ways (the owner 2026-12-11, PLAN.md Q4), the candles not joined; the same rules, the decor and
    favour leaves requiring a home-scent word."""
    from listing_filter import together
    for leaf in HOME_SCENTS:
        assert sorted([leaf, *together(leaf)]) == sorted(HOME_SCENTS)
        assert "50003353" not in together(leaf)
        codes = [r["code"] for r in title_rules(leaf)]
        assert codes[:8] == ["liquid", "not_solid", "car_freshener", "warmer_lamp", "candle", "fire_starter",
                             "not_a_scent", "dried_plant"]
        assert (codes[8:] == ["no_scent_word"]) == (leaf in ("50000968", "50003357", "50006997"))
    assert together("50003353") == []


@pytest.mark.parametrize("title, code", [
    # read on the 157 titles of 50003354 in the section's 29 seller categories (research/candle-accessories,
    # 2026-12-11): 143 kept, 14 out, every holder kept
    ("크리스마스 루돌프 유리 티라이트 캔들홀더 촛대 연말 테이블 연출", None),
    ("캔들받침 유리 원형 플레이트 인센스 디퓨저 트레이 받침대", None),          # a candle plate naming its other uses
    ("무드등 티라이트 촛대 유리 캔들홀더", None),                               # 6406854478: no lamp
    ("티라이터 홀더 글라스 보티브", None),                                     # 티라이터 is no lighter
    ("캔들 성냥 홀더 세트", None),                                             # a holder with matches: sold with the note
    ("우드 원목 향꽂이 인센스 스틱 홀더  향받침대", "title:incense_only"),        # 5808624995
    ("브라스 테이퍼 촛대 미세하자 상품 골드 빈티지 식탁 테이블 선반 감성 연출", "title:used"),   # 10486013903
    ("B급 할인 상품 / 인테리어 우드 캔들받침대 향받침대 인센스트레이 티코스터", "title:used"),  # 9057482433
    ("그로밋 악세사리 캔들 홀더", "title:character_ip"),                          # 9707576858
    ("정품 라이선스 그로밋 캔들 홀더", None),                                    # a license word: read, page decides
    ("캔들워머 전구 할로겐 램프", "title:warmer_lamp"),
    ("롱 라이터 점화기", "title:fire_starter"),
    ("리드스틱 디퓨저 리필액 200ml", "title:liquid"),
    ("주얼리 보석함 소품", "title:no_accessory_word"),
])
def test_candle_accessories_take_holders_plates_and_trays(title, code):
    assert title_rule(title, title_rules("50003354")) == code
