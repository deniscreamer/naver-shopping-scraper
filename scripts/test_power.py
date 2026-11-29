"""power.screen on the shop's real strings (offline; the owner 2026-11-28: batteries that come out are sold with a
note, a built-in battery, a laser, a radio, mains-only 220 V and the battery itself held).

    .venv/bin/python -m pytest scripts/test_power.py -q
"""
import pytest

import power

KC = {"label": "KC 인증정보", "value": "전기용품 및 생활용품 안전관리법에 따른 안전인증·안전확인·공급자적합성확인대상 제품에 한함"}
AGENCY_KC = {"label": "인증정보", "value": "이 제품은 구매대행을 통하여 유통되는 제품이며 '전기용품 및 생활용품 안전관리법'에 따른 "
                                       "안전관리대상 제품입니다.판매자가 등록한 것으로 등록 정보에 대한 일체 책임은 판매자에게 있습니다."}


def _screen(title: str = "", options: tuple[str, ...] = (), specs: tuple[dict[str, str], ...] = (),
            notice: tuple[dict[str, str], ...] = (), description: str = "") -> dict | None:
    return power.screen(title, list(options), list(specs), list(notice), description)


# ---- the shop's products ----

def test_the_pumps_lithium_battery_is_rechargeable_unknown_not_held():
    # Flextail 1100152201:13548176584: Amazon's rows say a lithium battery, nothing says whether it comes out ->
    # published with the note, the warehouse looks (the owner 2026-11-28: not too categorical)
    got = _screen("플렉스테일기어 소형 펌프 3배 휴대용 공기 펌프 고급 저소음 설계 5모드 조명이 있는", specs=(AGENCY_KC,),
                  description="Power Source | Battery Powered\nBattery Type | Lithium-ion\nConnector Type | USB")
    assert got is not None and got["batteries"] == "rechargeable_unknown"
    assert got["evidence"] == [{"where": "description_row", "text": "Power Source | Battery Powered"}]
    assert power.holds(got) == [] and power.batteries_removed(got)


@pytest.mark.parametrize("title, description", [
    # Amazon's "batteries included: no" field (102175681:9892559800, 102086093:10036548809)
    ("캘러웨이 워버드 WARBIRD 남성 골프채 풀세트 초보 입문용 풀셋트", "배터리 포함 | ‎아니요"),
    ("남성 골프 클럽 세트 멀티컬러", "- 색상 : 여러 가지 빛깔의; - 손 위치 : 오른쪽; - 배터리 포함 : 아니요; - 상표 : 윌슨"),
    # a bag named 레이저 (PGM 100249211:6502624011), a club's laser welding in a row (마루망 101435422:12769666975)
    ("PGM 스탠드 경량 레이저 13구 골프가방", ""),
    ("마루망 여성 아이언 세트 카본 골프채 8개 NEW SG", "제조법 | 정밀 주조 + 레이저 용접"),
    # a rangefinder pocket in the prose (PING 100475938:4808380519, 100956497:8865393860)
    ("핑 후퍼 가벼운 경량 스탠드백(멀티캠)", "고객님의 거리측정기를 쉽게 꺼냈다"),
    ("PING 핑 후퍼 골프 스탠드백 경량 5분할 남자 캐주얼 가벼운 캐디백 미국 남성 골프가방", "* 자석 거리 측정기 포켓"),
    # a bra's cup size (101957240:13734339034)
    ("기모 스포츠브라 중학생 주니어 AA컵 브라 스포츠 편한 운동 언더웨어 학생 가슴패드", "에어로쿨 주니어 1단계 AA컵 스포츠 브라"),
])
def test_the_shops_false_positives_say_nothing(title, description):
    assert _screen(title, description=description) is None


def test_kc_boilerplate_and_prose_pockets_say_nothing():
    # 101730292:9169546352: the KC notice row and "거리측정기, 핸드폰 ... 다 넣" in the prose
    assert _screen("여성골프바지 와이드팬츠 밴딩 스판 기본 빅사이즈", notice=(KC,),
                   description="거리측정기, 핸드폰, 공, 티,장갑, 지폐, 귀중품...") is None
    assert _screen("소형 펌프", specs=(AGENCY_KC,)) is None


def test_a_down_jackets_fill_is_no_charging():
    # 102640631:13722416544: 충전재 (fill) in the notice
    row = {"label": "제품소재", "value": "겉감1: 아크릴 45 안감: 나일론 100 충전재: 솜털(거위) 80, 깃털(거위) 20"}
    assert _screen("[벤제프]여성 와이드카라 다운 가디건 BP5MWSC806", notice=(row,)) is None


def test_an_option_index_is_no_cell():
    # 102658447:12584340779: "AA. 하얀색", an option's index
    assert _screen("프로페셔널시리즈 남성용 웨지 빅앤톨 미드사이즈 세트", options=("AA. 하얀색",)) is None


def test_a_gift_rangefinder_is_not_the_product():
    # 젝시오14 101478380:13472156356: a set's 사은품 row, a rangefinder by lottery
    gift = {"label": "사은품", "value": "클리브랜드 퍼터+젝시오크루 웰컴키트+보이스캐디 거리측정기(추첨)"}
    assert _screen("젝시오14 여성용 화이트 풀세트 (드라이버/유틸리티)", specs=(gift,)) is None
    assert _screen("드라이버 + 거리측정기 증정") is None


# ---- synthetic positives (none in the shop) ----

def test_a_rangefinder_is_a_laser_device():
    got = _screen("레이저 골프 거리측정기 고급형")                     # test_listing_filter.py's title
    assert got is not None and got.get("laser") and power.holds(got)[0][0] == "laser_device"
    assert _screen("거리측정기 파우치") is None and _screen("레이저 거리측정기 케이스") is None


def test_dry_cells_are_removable():
    got = _screen("골프 스윙 연습기", specs=({"label": "전원", "value": "AAA 건전지 2개"},))
    assert got is not None and got["batteries"] == "removable" and power.holds(got) == []
    assert _screen("스코어 카운터", description="Batteries | 1 CR2032 batteries required")["batteries"] == "removable"


@pytest.mark.parametrize("text", ["충전식 내장 배터리", "내장 배터리", "일체형 배터리", "배터리 분리 불가",
                                  "built-in battery", "non-removable battery"])
def test_only_explicit_words_hold_a_built_in_battery(text):
    got = _screen(f"골프 핸드 워머 {text} 히터")
    assert got is not None and got["batteries"] == "built_in"
    assert [c for c, _ in power.holds(got)] == ["battery_built_in"] and not power.batteries_removed(got)


def test_a_rechargeable_word_alone_is_unknown():
    got = _screen("충전식 USB 핫팩 골프 손난로 5000mAh")
    assert got is not None and got["batteries"] == "rechargeable_unknown" and power.holds(got) == []


def test_radio_and_mains():
    assert [c for c, _ in power.holds(_screen("블루투스 스피커 골프 카트용"))] == ["radio_device"]
    got = _screen("골프공 세척기", specs=({"label": "정격전압", "value": "AC 220V"},))
    assert got is not None and got["mains"] == "220V" and [c for c, _ in power.holds(got)] == ["mains_220v"]
    assert _screen("골프공 세척기", specs=({"label": "정격전압", "value": "AC 100-240V"},)) is None
    # a plug alone on a battery product is its charger, not mains only
    assert "mains" not in (_screen("충전식 핫팩 콘센트 충전") or {})


def test_the_battery_itself():
    got = _screen("AAA 건전지 2개")
    assert got is not None and [c for c, _ in power.holds(got)] == ["battery_only"]
    assert not (_screen("미니 선풍기 충전식 배터리") or {}).get("battery_only")    # a feature of the fan
