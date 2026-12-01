"""power.screen on the shop's real strings (offline; the owner 2026-11-28: dry cells and loose batteries are taken
out and the product sold with a note, an accumulator ships inside the device, a laser, a radio, mains-only 220 V and
the battery itself held).

    .venv/bin/python -m pytest scripts/test_power.py -q
"""
import json
import os

import pytest

import power
from description_images import image_rows

KC = {"label": "KC 인증정보", "value": "전기용품 및 생활용품 안전관리법에 따른 안전인증·안전확인·공급자적합성확인대상 제품에 한함"}
AGENCY_KC = {"label": "인증정보", "value": "이 제품은 구매대행을 통하여 유통되는 제품이며 '전기용품 및 생활용품 안전관리법'에 따른 "
                                       "안전관리대상 제품입니다.판매자가 등록한 것으로 등록 정보에 대한 일체 책임은 판매자에게 있습니다."}


def _screen(title: str = "", options: tuple[str, ...] = (), specs: tuple[dict[str, str], ...] = (),
            notice: tuple[dict[str, str], ...] = (), description: str = "") -> dict | None:
    return power.screen(title, list(options), list(specs), list(notice), description)


# ---- the shop's products ----

def test_the_pumps_lithium_battery_ships_in_the_device():
    # Flextail 1100152201:13548176584: Amazon's rows say a lithium battery: an accumulator, it ships inside the pump
    # with no note (the owner 2026-11-28: "речь именно про батареи (которые типа пальчиковые), а не аккумуляторы")
    got = _screen("플렉스테일기어 소형 펌프 3배 휴대용 공기 펌프 고급 저소음 설계 5모드 조명이 있는", specs=(AGENCY_KC,),
                  description="Power Source | Battery Powered\nBattery Type | Lithium-ion\nConnector Type | USB")
    assert got is not None and got["batteries"] == "rechargeable"
    assert got["evidence"] == [{"where": "description_row", "text": "Power Source | Battery Powered"}]
    assert power.holds(got) == [] and not power.batteries_removed(got) and power.battery_ships(got)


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
    assert power.batteries_removed(got) and not power.battery_ships(got)
    # a dry cell beside an accumulator: the dry cells come out
    assert _screen("충전식 거리측정기 리모컨 AAA 건전지 포함")["batteries"] == "removable"


@pytest.mark.parametrize("text", ["충전식 내장 배터리", "내장 배터리", "일체형 배터리", "배터리 분리 불가",
                                  "built-in battery", "non-removable battery"])
def test_a_built_in_battery_ships_in_the_device(text):
    got = _screen(f"골프 핸드 워머 {text} 히터")
    assert got is not None and got["batteries"] == "built_in"
    assert power.holds(got) == [] and not power.batteries_removed(got) and power.battery_ships(got)


@pytest.mark.parametrize("title", ["충전식 USB 핫팩 골프 손난로 5000mAh", "교체형 배터리 골프 발열조끼",
                                   "18650 배터리 충전 손난로"])
def test_an_accumulator_ships_in_the_device(title):
    got = _screen(title)
    assert got is not None and got["batteries"] == "rechargeable" and power.holds(got) == [], title
    assert not power.batteries_removed(got)


@pytest.mark.parametrize("title", ["골프 발열조끼 + 보조배터리 세트", "충전식 손난로 여분 배터리 포함",
                                   "골프 카트 리모컨 알카라인 배터리 포함"])
def test_a_loose_battery_or_a_dry_cell_is_taken_out(title):
    got = _screen(title)
    assert got is not None and got["batteries"] == "removable" and power.batteries_removed(got), title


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


# ---- the review of 2026-11-28 (synthetic: none in the shop's 5,064 products) ----

@pytest.mark.parametrize("specs, description", [
    # the battery word in the label, the built-in word in the value (#11)
    (({"label": "배터리", "value": "내장형"},), ""),
    (({"label": "배터리 형태", "value": "일체형"},), ""),
    (({"label": "배터리 분리", "value": "불가"},), ""),
    (({"label": "배터리", "value": "내장 충전 배터리"},), ""),
    ((), "배터리 | 내장형"),
    ((), "Battery | Built-in"),
])
def test_a_built_in_battery_split_across_label_and_value_is_read(specs, description):
    got = _screen("골프 손난로", specs=specs, description=description)
    assert got is not None and got["batteries"] == "built_in", (specs, description)
    assert power.holds(got) == []


@pytest.mark.parametrize("title, code", [
    # a promo word of the title is no gift of the device (#12)
    ("부쉬넬 투어 V6 레이저 거리측정기 사은품증정", "laser_device"),
    ("보이스캐디 거리측정기 L6 정품 이벤트", "laser_device"),
    ("블루투스 골프 스피커 사은품 증정", "radio_device"),
    ("Bluetooth hands-free speaker", "radio_device"),
    # a feature word is no accessory
    ("니콘 쿨샷 레이저 거리측정기 마그네틱", "laser_device"),
    ("골프버디 거리측정기 자석 부착형", "laser_device"),
    ("보이스캐디 거리측정기 케이스 포함", "laser_device"),
    ("거리측정기 클립형", "laser_device"),
    ("블루투스 마그네틱 스피커", "radio_device"),
])
def test_a_device_with_a_promo_or_a_feature_word_is_held(title, code):
    assert code in [c for c, _ in power.holds(_screen(title))], title


@pytest.mark.parametrize("title", [
    "드라이버 + 거리측정기 증정", "젝시오 풀세트 + 보이스캐디 거리측정기(추첨)", "골프백 (사은품: 블루투스 스피커)",
    "드라이버 [거리측정기 증정]", "Driver + free gift Bluetooth speaker", "거리측정기 파우치", "레이저 거리측정기 케이스",
    "거리측정기 마그네틱 케이스", "부쉬넬 거리측정기 정품 케이스",
    # 젝시오14 101478380:13472156356's 사은품 row as a text of its own: still a prize
    "클리브랜드 퍼터+젝시오크루 웰컴키트+보이스캐디 거리측정기(추첨)",
])
def test_a_gift_in_its_own_clause_or_an_accessory_is_no_device(title):
    assert power.holds(_screen(title)) == [], title


@pytest.mark.parametrize("title", [
    # the product is the battery (#13)
    "듀라셀 알카라인 건전지 AA 20개", "에너자이저 건전지 8개입", "AAA 건전지 1+1", "보조배터리 10000mAh 2개입",
    "맥세이프 보조배터리 5000mAh 화이트", "보이스캐디 거리측정기 전용 배터리 CR2",
])
def test_the_battery_itself_with_a_size_a_count_or_a_colour(title):
    assert [c for c, _ in power.holds(_screen(title))] == ["battery_only"], title


def test_a_set_with_a_power_bank_is_not_the_battery():
    got = _screen("골프 발열조끼 + 보조배터리 세트")
    assert got is not None and not got.get("battery_only") and power.holds(got) == []
    assert power.batteries_removed(got)


@pytest.mark.parametrize("title, specs", [
    # USB / 5V and a cord band are no mains-only 220 V device (#14)
    ("LED 골프 퍼팅 연습기", ({"label": "전원", "value": "USB 전원 케이블 (5V)"},)),
    ("골프 스윙 연습기 USB 전원 케이블 포함", ()),
    ("골프 연습 네트", ({"label": "구성", "value": "네트, 고정 핀, 전원 코드 정리 밴드"},)),
    ("골프공 세척기", ({"label": "정격전압", "value": "AC 220V / USB 5V"},)),
])
def test_only_an_explicit_220v_holds_mains(title, specs):
    assert "mains_220v" not in [c for c, _ in power.holds(_screen(title, specs=specs))], (title, specs)


@pytest.mark.parametrize("title, specs", [
    ("골프공 세척기", ({"label": "정격전압", "value": "AC 220V"},)),
    ("골프 연습 매트 220V 전용", ()),
    ("퍼팅 연습기", ({"label": "사용 전원", "value": "220V"},)),
])
def test_an_explicit_220v_holds_mains(title, specs):
    assert [c for c, _ in power.holds(_screen(title, specs=specs))] == ["mains_220v"], (title, specs)


def test_the_agencys_one_line_rows_are_read():
    # Wilson 102086093:10036548809: GOODS SPECIFICS rows on one line joined by "; - " (#16)
    wilson = "- 색상 : 여러 가지 빛깔의; - 손 위치 : 오른쪽; - 배터리 포함 : 아니요; - 상표 : 윌슨"
    assert power.rows(wilson) == ["- 배터리 포함 : 아니요"]
    got = _screen("휴대용 공기 펌프", description="- 유형 : 펌프; - 배터리 종류 : 리튬 이온; - 전원 : 배터리 구동; - 상표 : 윌슨")
    assert got is not None and got["batteries"] == "rechargeable"


@pytest.mark.parametrize("label, value, batteries", [
    # the laser rangefinders (the owner 2026-11-29: the CR2 comes out at the warehouse): Naver's attribute values and
    # the sellers' power rows
    ("전원방식", "CR배터리", "removable"),
    ("배터리", "CR2", "removable"),
    ("전원", "CR2 3V", "removable"),
    ("전원", "CR-2", "removable"),
    ("배터리종류", "내장배터리", "built_in"),
    ("배터리", "리튬이온 충전식", "rechargeable"),
])
def test_a_rangefinders_cr2_comes_out_and_its_built_in_battery_ships(label, value, batteries):
    got = _screen("부쉬넬 A1 슬로프 거리측정기", specs=({"label": label, "value": value},))
    assert got is not None and got["batteries"] == batteries and got["laser"] is True
    assert power.batteries_removed(got) == (batteries == "removable")


def test_a_cr_inside_another_word_is_no_dry_cell():
    # "OCR배터리" (a word ending in CR), "MCR2"; the lookbehind keeps them off the CR cells
    for value in ("OCR배터리 표시", "MCR2 3V"):
        assert (_screen("골프 카운터", specs=({"label": "기능", "value": value},)) or {}).get("batteries") != "removable"


def test_a_laser_distance_and_speed_meter_is_a_laser():
    # Twohim TB-01 5015011468 (the rangefinders' pilot of 5, 2026-11-29): its laser was not read
    assert _screen("투힘 버디버디 TB-01 골프 레이저 거리 속도 측정기")["laser"] is True


def test_navers_laser_attribute_values_are_a_laser():
    for spec in ({"label": "종류", "value": "레이저형"}, {"label": "부가기능", "value": "충전식, 레이저사용, 졸트(진동)기능"}):
        assert _screen("버디버디 TB-01", specs=(spec,))["laser"] is True
    assert _screen("골프 퍼터", specs=({"label": "가공", "value": "레이저 사용 각인"},)) is None


# ---- Naver's picklist dry cell against a charging row (the pilot of 30 of 50002814, 2026-11-30) ----

A1_NOTICE = {"label": "상품별 세부사양", "value": "확대 : 6배율 / 측정 범위 : 최대 5~1,300야드(+- 1yd) / 방수가능 : IPX6 / "
                                            "전원 : USB-C타입 충전 / 디스플레이 : LCD / 보증 : 2년"}
GX6_FEATURES = {"label": "부가기능", "value": "비거리측정, 거리보정기능, 졸트(진동)기능, USB충전식, 레이저사용, 측정단위변환기능(m/yb)"}
AAA_PICKLIST = {"label": "배터리", "value": "AAA배터리"}


def test_a_picklist_aaa_loses_to_the_notices_usb_c_charging():
    # Bushnell A1 Slope 9984706070: "배터리:AAA배터리" was removable and the store body said "Batteries not included";
    # its notice says "전원 : USB-C타입 충전", the images "Rechargable Internal Battery"
    got = _screen("[케이스 증정] 카네 부쉬넬 A1 SLOPE 슬로프 레이저 골프 거리측정기", specs=(AAA_PICKLIST,), notice=(A1_NOTICE,))
    assert got is not None and got["batteries"] == "rechargeable" and power.battery_ships(got)
    assert got["evidence"][0]["where"] == "notice" and "USB-C타입 충전" in got["evidence"][0]["text"]
    assert {"where": "spec_overruled", "text": "배터리:AAA배터리"} in got["evidence"]
    assert power.overruled(got) == "배터리:AAA배터리"


def test_a_picklist_aaa_loses_to_navers_usb_charging_feature():
    # AOFAR GX6 13199738963: "배터리:AAA배터리" beside 부가기능 "USB충전식" (650 mAh, Type-C in the images)
    got = _screen("[포토리뷰 포인트 지급] 오파 AOFAR GX6 레이저 골프 거리측정기", specs=(GX6_FEATURES, AAA_PICKLIST))
    assert got is not None and got["batteries"] == "rechargeable" and not power.batteries_removed(got)
    assert power.overruled(got) == "배터리:AAA배터리"


def test_a_dry_cell_named_outside_the_picklist_still_comes_out():
    # both ship, the dry cells come out (the module's rule): a dry cell in the title, an option, another row
    assert _screen("거리측정기 AAA 건전지 2개 포함", specs=(GX6_FEATURES, AAA_PICKLIST))["batteries"] == "removable"
    assert _screen("거리측정기", options=("CR2 배터리 1개",), specs=(GX6_FEATURES, AAA_PICKLIST))["batteries"] == "removable"
    assert _screen("거리측정기", specs=(GX6_FEATURES, AAA_PICKLIST),
                   description="전원 | AAA 건전지 2개")["batteries"] == "removable"
    alone = _screen("거리측정기", specs=(AAA_PICKLIST,))                 # no charging row: the picklist stands
    assert alone["batteries"] == "removable" and power.overruled(alone) is None


# ---- the description images' labelled cells (a battery_required category's fallback, 2026-11-30) ----

@pytest.mark.parametrize("rows, batteries, text", [
    # Bushnell Tour V7 SHIFT 8468274357: the box list and the spec table
    ([["CR2 배터리 1개"]], "removable", "CR2 배터리 1개"),
    ([["너비: / 1.6*/4.06cm / 건전지유형: / 3볼트 리튬 건전지 (CR-2)"]], "removable", "3볼트 리튬 건전지 (CR-2)"),
    # Voice Caddie SL MINI 13278770181
    ([["구성 / 본품, 전용 파우치, 충전 케이블, 클리너, 사용설명서", "배터리 / 리튬 이온 USB-C 충전식배터리"]], "rechargeable",
     "리튬 이온 USB-C 충전식배터리"),
    # Bushnell A1 Slope 9984706070: the label 건전지유형 is no dry cell, only its value counts
    ([["건전지유형 / Rechargable Internal Battery"]], "rechargeable", "Rechargable Internal Battery"),
])
def test_the_images_labelled_battery_cell(rows, batteries, text):
    got = power.image_battery(rows)
    assert got == (batteries, [{"where": "description_image", "text": text}], False)


@pytest.mark.parametrize("rows", [
    [["배터리 하나로"]],                                     # MyCaddie 5959799571's prose
    [["거리측정기 포켓 / 배터리 수납"]],                      # a bag's pocket
    [["전원 버튼을 길게 눌러 스캔 모드 진입합니다."]],          # the power button
    [["배터리 교체는 이제 그만.가장 편리한C타입 충전"]],         # AOFAR GX6 13199738963's prose
])
def test_the_images_prose_states_no_battery(rows):
    assert power.image_battery(rows) is None


def test_the_images_of_several_models_name_a_dry_cell_and_an_accumulator():
    # MyCaddie 5959799571 sells MS2 (CR2) beside MG2 mini plus / MS3 (Li-ion): removable and mixed
    got = power.image_battery([["전원 / 3.7V / 700mAH / Li-ion Battery"], ["배터리 / CR23V 건전지"],
                               ["배터리 / 리튬폴리머 / 정격 전압 / DC5V"]])
    assert got == ("removable", [{"where": "description_image", "text": "CR23V 건전지"},
                                 {"where": "description_image", "text": "리튬폴리머"}], True)


def test_with_battery_keeps_the_rest_of_the_answer():
    laser = _screen("디 SL MINI 오토핀 레이저 골프거리측정기")
    got = power.with_battery(laser, "rechargeable", [{"where": "description_image", "text": "리튬 이온 USB-C 충전식배터리"}])
    assert got["laser"] is True and got["batteries"] == "rechargeable"
    assert got["evidence"][-1] == {"where": "description_image", "text": "리튬 이온 USB-C 충전식배터리"}
    assert "batteries" not in laser                                  # not changed in place


# ---- the review of the 92 published rangefinders (50002814, 2026-11-30), on their fixtures ----

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def _line(pid: str) -> dict:
    with open(os.path.join(FIXTURES, "collected", pid + ".json"), encoding="utf-8") as f:
        return json.load(f)


def _ocr(pid: str) -> list[list[str]]:
    """The fixture's OCR rows, [] with no sidecar (5015011468, 9834121913), as transform.prepare reads None."""
    path = os.path.join(FIXTURES, "description_images", pid + ".json")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return image_rows(json.load(f))


def _screen_line(pid: str, keep=lambda v: True) -> tuple[dict | None, list[str]]:
    """power.screen on the fixture's line: (the answer, the option values `keep` left out)."""
    line = _line(pid)
    d, sp = line["details"], line["specs"]
    values = [o for v in (sp.get("options") or {}).get("variants") or [] for o in v.get("options") or []]
    return (power.screen(d["name"], [v for v in values if keep(v)], sp.get("specs") or [],
                         (d.get("notice") or {}).get("items") or [], d["description"]["text"],
                         [v for v in values if not keep(v)]), [v for v in values if not keep(v)])


def test_a_spare_battery_option_left_out_says_the_cell_comes_out():
    # Nikon Coolshot 20i GII 5535728774: Naver's "배터리:내장배터리", the variants "Coolshot 20i 배터리추가" (+30000)
    # and "Coolshot 20 배터리추가" left out (off_section_variants_left_out); it takes a CR2
    got, left = _screen_line("5535728774", keep=lambda v: "배터리추가" not in v)
    assert sorted(left) == ["Coolshot 20 배터리추가", "Coolshot 20i 배터리추가"]
    assert got["batteries"] == "removable" and power.batteries_removed(got) and power.overruled(got) is None
    assert got["evidence"][0]["where"] == "option" and "배터리추가" in got["evidence"][0]["text"]
    assert _screen_line("5535728774")[0]["batteries"] == "removable"            # kept as an option: the same
    # must not: without the spare the picklist stands; a left-out case or radio word is read for nothing
    assert _screen("니콘 쿨샷 20i", specs=({"label": "배터리", "value": "내장배터리"},))["batteries"] == "built_in"
    case, _ = _screen_line("5535728774", keep=lambda v: "케이스추가" not in v)
    assert case["batteries"] == "removable"                                    # its kept 배터리추가 options
    radio = power.screen("니콘 쿨샷 20i", [], [{"label": "배터리", "value": "내장배터리"}], [], "",
                         ["Coolshot 20i 케이스추가", "블루투스 스피커 세트"])
    assert radio["batteries"] == "built_in" and "radio" not in radio


def test_a_bare_charging_tick_does_not_overrule_the_cr_picklist():
    # MyCaddie Scope MS2 Black Edition 5643181343: "배터리:CR배터리" was overruled by 부가기능 "..., 충전식, ..." and
    # read rechargeable; its images say "배터리 / CR23V 건전지": a CR2, taken out
    got, _ = _screen_line("5643181343")
    assert got["batteries"] == "removable" and power.overruled(got) is None
    assert got["evidence"][0] == {"where": "spec", "text": "배터리:CR배터리"}
    assert power.image_battery(_ocr("5643181343"))[0] == "removable"
    # must not: "USB충전식" (AOFAR GX6 13199738963) and the notice's "USB-C타입 충전" (9984706070) still overrule
    for pid in ("13199738963", "9984706070"):
        got, _ = _screen_line(pid)
        assert got["batteries"] == "rechargeable" and power.overruled(got) == "배터리:AAA배터리", pid


@pytest.mark.parametrize("pid, batteries, text", [
    ("12529198305", "rechargeable", "Type-C 5V/2A900mAH"),                      # 전원공급:Type-C 5V/2A900mAH
    ("13650985373", "rechargeable", "3.7V/520mAh,li-ion"),                      # 충전 / 전력공급 / 3.7V/520mAh,li-ion
    ("10849485365", "rechargeable", "5V/1A 이상, 3.7V Lithium-polymer 1,00omAh"),  # 전원및배터리 / ...
    ("8425170916", "rechargeable", "1500mAh리튬이온배터리"),                      # 배터리용량 / 1500mAh리튬이온배터리
    ("7858513645", "removable", "3V,CR2 x 1"),                                  # Battery type / 3V,CR2 x 1
])
def test_the_images_new_battery_labels(pid, batteries, text):
    got = power.image_battery(_ocr(pid))
    assert got is not None and got[0] == batteries and got[1][0] == {"where": "description_image", "text": text}
    assert got[2] is False


def test_the_lm800s_own_power_row_is_read():
    # UNI-T LM800 8425170916: its description's spec table "Power | 3.7V Li-ion battery 1500mAh" (a bare Power label)
    got, _ = _screen_line("8425170916")
    assert got["batteries"] == "rechargeable" and power.battery_ships(got)
    assert {"where": "description_row", "text": "Power | 3.7V Li-ion battery 1500mAh"} in got["evidence"]
    assert power.rows("Silent operation | Auto power off system\nPower | 3.7V") == ["Power | 3.7V"]
    assert _screen("드라이버", description="Power | High launch") is None             # must not: a club's power


@pytest.mark.parametrize("pid, text", [
    ("10470206426", "Li-ion Polymer Battery"),       # SNDWAY SW800B: + "Rating: 3.7V—750mAh", no label
    ("4977429739", "750mAh리튬"),                    # SNDWAY SW800B: "+ / 750mAh리튬 / 배터리"
    ("13098555543", "충전케이블"),                    # Voice Caddie LASER FIT 2: "LASER FIT 2 / 클리너 / 충전케이블 / ..."
])
def test_the_images_unlabelled_accumulator(pid, text):
    assert power.image_battery(_ocr(pid)) == ("rechargeable", [{"where": "description_image", "text": text}], False)


@pytest.mark.parametrize("rows", [
    [["Li-ion Polymer Battery"]],                                 # no capacity anywhere
    [["750mAh리튬"], ["CR2 3V"]],                                 # a dry cell named elsewhere: CR2 is lithium too
    [["리튬CR2(3V)"], ["1000mAh"]],
    [["구성품"], ["본체 / 파우치 / USB케이블 / 사용설명서"]],      # a USB cable may be a data cable
    [["구성품"], ["본체 / 충전케이블 / CR2 건전지"]],               # the charger of a CR2 device's cells
    [["리튬 / 배터리"], ["750 / mAh"]],                            # a bare 리튬 cell
    [["간편 충전"], ["하면 돼서 배터리 걱정 없어요"]],               # LASER FIT 2 13099453814's prose
])
def test_the_images_unlabelled_readings_need_both_and_no_dry_cell(rows):
    assert power.image_battery(rows) is None


def test_a_picklist_accumulator_loses_to_the_images_dry_cell():
    # Mileseey PF210 7858513645: "배터리:내장배터리" and 부가기능 "USB충전식" ticked; its images' spec table says
    # "Battery type / 3V,CR2 x 1" ("배터리함 / CR2-3V"): a CR2, taken out
    got, _ = _screen_line("7858513645")
    assert got["batteries"] == "built_in"
    rebutted = power.picklist_rebutted(got, power.image_battery(_ocr("7858513645")))
    assert rebutted["batteries"] == "removable" and power.batteries_removed(rebutted) and rebutted["laser"] is True
    assert rebutted["evidence"][:2] == [{"where": "description_image", "text": "3V,CR2 x 1"},
                                        {"where": "spec_overruled", "text": "배터리:내장배터리"}]
    assert power.overruled(rebutted) == "배터리:내장배터리" and got["batteries"] == "built_in"


# the battery each rangefinder fixture reads, in transform.prepare's order (screen, picklist_rebutted, then the
# images when no text states it): the regression table of the review of 2026-11-30. Changed by it: 10470206426,
# 10849485365, 12529198305, 13098555543, 13650985373, 4977429739 (None: battery_unknown before), 8425170916 (None),
# 5535728774 and 7858513645 (built_in), 5643181343 (rechargeable); every other row read the same before
TABLE = {
    "10164278170": "removable", "10296004705": "built_in", "10470206426": "rechargeable",
    "10849485365": "rechargeable", "10861906460": None, "11206677153": "removable",
    "11498808771": "rechargeable", "11785036199": "built_in", "11803151529": "built_in",
    "11863876681": "built_in", "12057643689": "built_in", "12291358609": "built_in",
    "12529198305": "rechargeable", "13076632750": "built_in", "13086232982": "removable",
    "13094821390": "rechargeable", "13098555543": "rechargeable", "13199738963": "rechargeable",
    "13278770181": "rechargeable", "13430456197": "built_in", "13636083289": "built_in",
    "13650985373": "rechargeable", "13720124429": "rechargeable", "13869072690": "rechargeable",
    "4975293319": "removable", "4977429739": "rechargeable", "5015011468": "removable",
    "5449895381": "rechargeable", "5535728774": "removable", "5643181343": "removable",
    "5697589841": None, "5826453998": "rechargeable", "5941843503": None, "6202633616": "removable",
    "7073215624": "built_in", "7085629829": "removable", "7214192075": "built_in", "7851370145": "removable",
    "7858513645": "removable", "8262396351": "built_in", "8425170916": "rechargeable",
    "8468274357": "removable", "8702320235": "removable", "9834121913": "built_in", "9984706070": "rechargeable",
}


@pytest.mark.parametrize("pid", sorted(TABLE))
def test_every_rangefinder_fixture_reads_its_battery(pid):
    got, _ = _screen_line(pid)
    images = power.image_battery(_ocr(pid))
    got = power.picklist_rebutted(got, images) or got
    batteries = (got or {}).get("batteries") or (images and images[0])
    assert batteries == TABLE[pid] and not (images and images[2])


def test_the_sincon_srf_1000_stays_unknown():
    # Sincon SRF-1000 10861906460: no title, row, description or image cell states its battery: battery_unknown
    got, _ = _screen_line("10861906460")
    assert "batteries" not in (got or {}) and power.image_battery(_ocr("10861906460")) is None
