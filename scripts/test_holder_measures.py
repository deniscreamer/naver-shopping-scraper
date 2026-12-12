"""holder_measures: a candle holder's stated size read from its page's lines (2026-12-12, the Candle Accessories pilot
of 30's review; every line below is a real seller's, its product id beside it)."""
import pytest

import holder_measures as hm

TAPER = {"product_weight_g": {"low": 80, "central": 250, "high": 900},
         "package_weight_g": {"low": 150, "central": 380, "high": 1200},
         "package_length_mm": {"central": 170}, "package_width_mm": {"central": 110},
         "package_height_mm": {"central": 100}}


@pytest.mark.parametrize("lines, sides", [
    (["지름8cm / 높이15.5cm / 홀지름2.15cm"], [80, 80, 155]),                       # 13818347074
    (["사이즈(±cm) / 지름8cm,높이 15cm,홀지름2.2"], [80, 80, 150]),                 # 11057891986
    (["사이즈(cm)", "지름 6, 높이 6, 홀지름 2cm"], [60, 60, 60]),                    # 7522073621
    (["지름 약 5.5cm, 높이 약 6cm", "(내부 지름 약 4cm)"], [55, 55, 60]),           # 10423486662
    (["지름 약 9.5cm, 안지름 약 7cm, 높이 약 1.5cm"], [95, 95, 15]),                # 6589144578
    (["윗 지름9cm,높이8cm로,"], [90, 90, 80]),                                      # 5410299632
    (["사이즈(cm)", ":가로7.5/세로9/높이13"], [75, 90, 130]),                        # 5995592171
    (["사이즈(cm) / 16 x 16 x 5.5cm내경7.5cm"], [160, 160, 55]),                    # 12694734470
    (["사이즈(cm) / 약 9 x 5 x 7.3 홀지름 2.4"], [90, 50, 73]),                      # 12528100982
    (["8 * 8 *14cm"], [80, 80, 140]),                                               # 7521569005
    (["약 14*14*1.5cm"], [140, 140, 15]),                                           # 5164834649
    (["약 12cm*1.5cm"], [120, 120, 15]),                                            # 10580138469
    (["약 6*7cm", "(바닥 안지름 약 4cm)"], [60, 60, 70]),                            # 6586784381
    (["크기", "지름 약 5.2cm", "높이 약 3.3cm"], [52, 52, 33]),                      # 5865956020: two lines
    (["크기", "약 12cm"], [120, 120, None]),                                         # 5737901296: a footprint
    (["가로 26, 높이 27cm"], [260, None, 270]),                                     # 7521215778: no depth
    # the review of 2026-12-12: mm values of 3 digits, units per number, a footprint's shape
    (["지름 85mm 높이 120mm"], [85, 85, 120]),
    (["SIZE : 68 X 68 X 125 mm"], [68, 68, 125]),
    (["지름 6cm 높이 45mm"], [60, 60, 45]),
    (["육각형 약 11*10cm"], [110, 100, None]),
    (["지름 8cm / 안쪽 지름 4cm / 높이 6cm"], [80, 80, 60]),
    # the Candle Accessories 100's review (2026-12-12): a "사이즈 (cm)" block's rows take its cm
    (["사이즈 (cm)", "지름 9.5", "높이 1.5", "재질", "유리"], [95, 95, 15]),                     # 4788433987
    (["사이즈 (cm)", "외경 (테두리 포함) 9", "내경 (테두리 제외) 8.2", "높이 1.2", "재질"], [90, 90, 12]),  # 4788416445
    (["사이즈 (cm)", "윗 지름 5", "내경 4.8", "밑 지름 5.8", "높이 10", "재질"], [58, 58, 100]),    # 4788255172
    (["사이즈 (cm)", "상단 지름 4.5", "하단 지름 5.7", "홀 지름 2.2", "높이 5.5", "재질"], [57, 57, 55]),  # 4737352136
    (["사이즈 (cm)", "바깥지름 15", "안지름 6.2", "높이 2", "무게", "195g"], [150, 150, 20]),       # 4683265862
    (["사이즈 (cm)", "받침 : 지름 9.5 높이 1.2", "안지름 7.3", "뚜껑 : 지름 7.1 높이 8.5",
      "손잡이 제외부분 6.5", "제품 전체 높이 9", "컬러"], [95, 95, 90]),                          # 4341026719: a cloche
    (["크기", "윗지름 약 6cm", "밑바닥 약 4.2cm", "높이 약 4.5cm",
      "판매중인 크레용캔들(지름3.2cm), 긴막대초(지름3.5cm)"], [60, 60, 45]),                       # 4800220385
    (["사이즈 (cm)", "지름 14.9 높이 1.5", "오목한 곳 지름 5", "재질"], [149, 149, 15]),           # 4249052159: its hollow
    (["지름 약 10cm 내외", "굴피나무 코스터는 지름이 7-8cm인 작은 사이즈로"], [100, 100, None]),   # 3370758683: a range
    # the review of the 63 of 24 new sources (2026-12-12): sides by their letters, a base's diameter, a total length,
    # an opening written 직경 or "Hole Size", a width under a whole size, a length beside a width, a cross-sell's sizes
    (["Size / Weight / Material", "(W) 15 (L) 15 (H) 6cm / 260g (±15g) / Clay, Glaze"], [150, 150, 60]),  # 8868987945
    (["(W) 8 (L) 8 (H) 12.5cm", "Hole Size 2.1cm", "120g"], [80, 80, 125]),                              # 8868907114
    (["사이즈 / 윗지름내경 4.5cm ×밑면8cm ×높이18.5cm", "중량 / 약115g"], [80, 80, 185]),                   # 9718261842
    (["사이즈는 / 윗지름3.5cm(내경2.2cm),밑지름7.5cm / 총길이 10.5cm입니다."], [75, 75, 105]),             # 5430315812
    (["총높이16.5cm×입구내경6cm×밑면9cm", "가로넓이10.5cm/중량약99g"], [105, 90, 165]),                   # 9984426899
    (["사이즈 / 가로:18cm,세로:16.5cm,두께:0.5cm", "1.5  x 1cm(1.8mm)"], [180, 165, 5]),                   # 6284248255
    (["사이즈(cm)", "가로 13.2", "세로 13.5", "높이 1", "재질", "유리"], [132, 135, 10]),                   # 5893643744
    (["사이즈", "16  x 25cm", "함께 사용하기 좋은 추가 상품", "클래식 레이스매트", "30  x 20 cm"], [160, 160, 250]),  # 9403605734
    (["가로 : 9cm 세로 : 4.5cm 높이 : 5.5cm", "홀더지름 : 약 4cm"], [90, 45, 55]),                          # 6953065171: its cup
])
def test_a_holders_stated_size(lines, sides):
    got, how = hm.bind(lines, [[]])
    assert got[0] is not None and got[0]["sides"] == sides, how


@pytest.mark.parametrize("lines", [
    ["12 x 22 x 6cm 18 x 23 x 9cm"],                       # the seller's banner of parcel sizes (100212142)
    ["티라이트 홀더 지름 약 4.5cm", "테이퍼캔들 홀더 지름 약 2.3cm", "높이 약 6cm"],   # the openings (5737918531)
    ["홀지름:2CM", "8.5CM", "10CM"],                         # a drawing's bare numbers (7562513447)
    ["사이즈랜덤(13cm~25cm)"],                               # a range (8872169207)
    ["지름 약 7-8cm 내외"],                                   # a range (4745688443)
    ["* 초 지름이 촛대보다 클 때:"],                          # the candle's
    ["(함께 연출한 우드코스터 L사이즈는 추가옵션에서,"],          # another item's
    ["-사이즈는 실제 측정 위치와 각도에 따라 0.5cm정도 오차가 발생할 수 있습니다."],
    ["BOX SIZE 15 x 15 x 10cm"],
    ["구멍 지름 2.2cm"],                                     # an opening
    ["크기: 안쪽 지름 4cm"],
    ["사이즈 1,200 x 25 x 30cm"],                             # a triple not read gives no pair either
    ["사이즈(cm)", "13cm", "2.5cm", "5cm"],                    # 7608297059: a drawing's column of numbers
])
def test_not_a_holders_size(lines):
    got, _ = hm.bind(lines, [[]])
    assert got == [None]


def test_several_holders_of_one_listing_give_none():
    # 5738924480: a seller's listing of eight trays and holders, a size each
    got, how = hm.bind(["크기 약 13cm", "지름 약 6cm / 뚜껑포함 높이 약 9cm", "약 11*11cm"], [["a"], ["b"], ["c"]])
    assert got == [None, None, None] and how == "several"


def test_sizes_bound_by_their_letters():
    lines = ["S 지름 9cm 높이 12cm", "M 지름 9cm 높이 17cm", "L 지름 9cm 높이 23cm"]
    got, how = hm.bind(lines, [["화이트", "L"], ["화이트", "S"], ["골드", "M"]])
    assert how == "letters" and [g["sides"][2] for g in got] == [230, 120, 170]


def test_a_size_blocks_items_bound_by_their_names():
    # 6220890543: a name row over each design's rows, under one "사이즈 (cm)"
    lines = ["사이즈 (cm)", "롱 필라", "지름 6", "높이 29", "홀지름 6", "숏 테이퍼", "지름 9", "높이 8", "홀지름 2.3", "재질"]
    got, how = hm.bind(lines, [["숏 테이퍼"], ["롱 필라"]])
    assert how == "names" and [g["sides"] for g in got] == [[90, 90, 80], [60, 60, 290]]
    # 7516764943: size letters on their own rows; 6306516063: "S : 지름 8 높이 13" rows
    lines = ["사이즈(cm)", "S", "지름 8 높이 8.5 홀지름 2.2", "M", "지름 8 높이 11 홀지름 2.2", "L", "지름 8 높이 14 홀지름 2.2"]
    got, _ = hm.bind(lines, [["L"], ["S"], ["M"]])
    assert [g["sides"][2] for g in got] == [140, 85, 110]
    lines = ["사이즈 (cm)", "S : 지름 8 높이 13", "M : 지름 8 높이 18", "L : 지름 8 높이 23", "재질", "철"]
    got, _ = hm.bind(lines, [["실버", "M"], ["골드", "L"]])
    assert [g["sides"][2] for g in got] == [180, 230]


def test_sizes_bound_by_the_item_a_line_names():
    # 4799174136: "A type / ..." rows for the options A type / B type
    lines = ["크기", "A type / 지름 약 9cm, 높이 약 1.5cm", "B type / 지름 약 10cm, 높이 약 1.5cm"]
    got, how = hm.bind(lines, [["B type"], ["A type"]])
    assert how == "names" and [g["sides"] for g in got] == [[100, 100, 15], [90, 90, 15]]


def test_a_numbered_row_of_names_and_its_sizes_cell_by_cell():
    # 5477685387 / 5144244265: Pepe Mood's collections, OCR rows of two items each; an OCR misspelling (툴립 for 튤립)
    # bound by the same number, a missing number in the option ("12고베") by its words, a row the OCR lost: none
    lines = ["5.별 유리 테이퍼 촛대 / 6.툴립 글라스 홀더", "사이즈(cm)지름5높이 5.5 / 사이즈(cm)지름7높이6.5",
             "홀지름2.3 / 안지름5",
             "11.고베 타워 테이퍼 촛대(S) / 12.고베 타워 테이퍼 촛대(L)", "사이즈(cm)지름6.8높이 13 / 사이즈(cm)지름6.8높이 19.5",
             "17.미니 세라믹 테이퍼 촛대 / 18.미니 세라믹 테이퍼촛대", "사이즈(cm)지름 7.5(손잡이제외) / 사이즈(cm)지름 7.5(손잡이제외)",
             "높이 3홀지름2.2 / 높이3홀지름2.2"]
    got, how = hm.bind(lines, [["6.튤립 티라이트 글라스 홀더"], ["12고베 타워 테이퍼 촛대(L)"], ["5.별 유리 테이퍼 촛대"],
                               ["미니 세라믹 테이퍼 촛대 (그레이)"], ["8.스퀘어 다크 글라스 테이퍼 촛대"]])
    assert how == "names"
    assert [g and g["sides"] for g in got] == [[70, 70, 65], [68, 68, 195], [50, 50, 55], [75, 75, 30], None]


def test_a_long_trays_length_beside_its_width():
    # 5423574387: "폭12cm,길이30cm"; a total length is a height ("총길이 10.5cm" above), never this footprint side
    got, how = hm.bind(["원목 롱트레이 입니다. / 폭12cm,길이30cm의 넉넉한사이즈로"], [[]])
    assert how == "partial" and got[0]["sides"] == [120, 300, None]


def test_a_round_products_width_is_its_diameter():
    # 4866240251: "너비5.5 / 높이6" under its spec row 형태 원형; without the row a width stays one side
    lines = ["사이즈(cm)", "너비5.5 / 높이6"]
    assert hm.bind(lines + ["형태 원형"], [[]])[0][0]["sides"] == [55, 55, 60]
    assert hm.bind(lines, [[]])[0][0]["sides"] == [55, None, 60]


def test_a_flat_pieces_pair_is_flagged():
    # 6364454499's "18.5cm X 16.5cm": a pair read as diameter x height, which transform reads as a flat piece's sides
    got, _ = hm.bind(["[ 소재 ]", "아크릴", "[ 사이즈 ]", "18.5cm X 16.5cm"], [[]])
    assert got[0]["sides"] == [185, 185, 165] and got[0].get("pair")


def test_named_footprints_colour_brackets_and_choices():
    # 9224570494: a numbered name row over each plaster tray's two footprint sides
    lines = ["1.엣지 타원형 석고트레이 L size", "가로17.5cm*세로9cm", "2.라운드 타원형 석고트레이 L size",
             "가로16.5cm *세로11.8cm"]
    got, how = hm.bind(lines, [["라운드 타원형 석고트레이 L size"], ["엣지 타원형 석고트레이 L size"]])
    assert how == "names" and [g["sides"] for g in got] == [[165, 118, None], [175, 90, None]]
    # 10563218369: the holder's own size, then each colour's in a bracket; a colour no bracket names takes the own one
    lines = ["사이즈(cm)", "지름10.7", "높이16", "1.버섯 티라이트 홀더(레드) / 2.버섯 티라이트 홀더(핑크)",
             "사이즈(cm)지름10높이 17.5 / 사이즈(cm)지름10높이 16"]
    got, how = hm.bind(lines, [["투명"], ["핑크"]])
    assert how == "names" and [g["sides"] for g in got] == [[107, 107, 160], [100, 100, 160]]
    # 2391550531: "선택1) ... 선택2)" in the options' order
    lines = ["사이즈:선택1)가로3.5cm*높이11cm*홀지름2.5cm", "선택2)가로4.5cm*높이9cm*홀지름3cm"]
    got, how = hm.bind(lines, [["월넛 촛대(톨)"], ["월넛 촛대(와이드)"]])
    assert how == "names" and [g["sides"] for g in got] == [[35, None, 110], [45, None, 90]]


def test_blocks_without_cm_name_rows_and_columns():
    # 7400837114 (Allure Room): a "size" header, each type's name row over its rows of their own units
    lines = ["size", "동글동글", "가로 : 19cm 세로 : 18.5cm 높이 : 2cm", "내부지름 : 14cm, 15cm", "길쭉",
             "가로 : 24cm 세로 : 17cm 높이 : 2cm"]
    got, how = hm.bind(lines, [["길쭉", "채색"], ["동글동글", "채색안함"]])
    assert how == "names" and [g["sides"] for g in got] == [[240, 170, 20], [190, 185, 20]]
    # 4761040584: "종류 / 사이즈(cm)", numbered name rows
    lines = ["종류 / 사이즈(cm)", "1. 클래식 촛대-라지", "홀 지름 2.2 밑지름 8.5 높이 16.5", "2. 클래식 촛대-스몰",
             "홀 지름 2.2 밑지름 7.5 높이 13"]
    got, how = hm.bind(lines, [["A 네츄럴", "클래식 촛대-스몰"], ["A 네츄럴", "클래식 촛대-라지"]])
    assert how == "names" and [g["sides"] for g in got] == [[75, 75, 130], [85, 85, 165]]
    # 5407284996: each column's "사이즈(cm)" label row over its sizes; "2.2구유리 촛대" a name
    lines = ["1.버블글라스 / 2.2구유리 촛대", "사이즈(cm) / 사이즈(cm)", "전체 지름8.5홀지름5.7높이9.5 / 가로 14 높이 12밑지름9"]
    got, how = hm.bind(lines, [["버블 글라스"], ["2구 유리 촛대"]])
    assert how == "names" and [g["sides"] for g in got] == [[85, 85, 95], [140, 90, 120]]
    # 9984426899: a short name row over its rows, bound by the option's first word
    lines = ["펌킨 캔들홀더", "총높이16.5cm×입구내경6cm×밑면9cm", "가로넓이10.5cm/중량약99g", "브라운 / 핑크",
             "테이퍼 캔들홀더", "총높이5.5cm ×입구내경4.8cm ×밑면7cm", "가로넓이10cm/중량약34g"]
    got, how = hm.bind(lines, [["펌킨-브라운"], ["테이퍼-핑크"]])
    assert how == "names" and [g["sides"] for g in got] == [[105, 90, 165], [100, 70, 55]]


def test_one_footprint_several_heights_take_the_largest():
    got, how = hm.bind(["지름9cm / 지름9cm / 지름9cm", "높이23cm", "높이17cm"], [["S"], ["M"], ["L"]])
    assert how == "largest" and {tuple(g["sides"]) for g in got} == {(90, 90, 230)}


def test_the_box_and_weight_of_a_small_glass_holder():
    # 7522073621: 6 x 6 x 6 cm, was 170 x 110 x 100 mm at 380 g (250 g product)
    assert hm.box([60, 60, 60], TAPER) == ({"package_length_mm": 75, "package_width_mm": 75, "package_height_mm": 75,
                                           "product_weight_g": 101, "package_weight_g": 231}, set())


def test_a_partial_size_keeps_the_kinds_weight_and_the_other_sides():
    assert hm.box([260, None, 270], TAPER) == ({"package_length_mm": 285, "package_width_mm": 275,
                                               "package_height_mm": 110}, {"package_height_mm"})
    assert hm.box([120, 120, None], TAPER) == ({"package_length_mm": 135, "package_width_mm": 135,
                                               "package_height_mm": 100}, {"package_height_mm"})


def test_the_weight_stays_inside_the_kinds_band():
    assert hm.box([20, 20, 20], TAPER)[0]["product_weight_g"] == 80               # the kind's low
    assert hm.box([400, 400, 450], TAPER)[0]["product_weight_g"] == 900           # the kind's high


# ---- a candle's own size (candle=True, 2026-12-12, the Tapers pilot of 30's review) ------------------------------

def test_a_candles_listed_sizes_bound_by_size_words():
    """Vermeer 8581270654 "Dimensions / 7 x 13/7 x 20/7 x 25.5 cm" over Small / Medium / Tall and a set; Lyublyu
    4542646701 "M (2 x 11CM) /L (2 x 22CM)"; 2343650519 "소-58 x 58 x 168mm | 대 | 1-68 x 68 x 198mm"."""
    sizes, how = hm.bind(["Dimensions / 7 x 13/7  x 20/7  x 25.5 cm"],
                        [["스몰 클래식 필라 (Small)"], ["미디움 클래식 필라 (Medium)"], ["톨 클래식필라 (Tall)"], ["세트 (SET)"]],
                        candle=True)
    assert how == "size_words" and [s and s["sides"] for s in sizes] == [[70, 70, 130], [70, 70, 200], [70, 70, 255], None]
    sizes, how = hm.bind(["SIZE | M (2 x 11CM) /L (2 x 22CM)"], [["M", "화이트"], ["L", "화이트"]], candle=True)
    assert how == "letters" and [s["sides"] for s in sizes] == [[20, 20, 110], [20, 20, 220]]
    sizes, _ = hm.bind(["* SIZE:소-58 x 58 x 168mm | 대 | 1-68 x 68 x 198mm"], [["소"], ["대"]], candle=True)
    assert [s["sides"] for s in sizes] == [[58, 58, 168], [68, 68, 198]]


def test_a_candles_size_never_a_holders_nor_the_parcel_banner():
    assert hm.stated(["12 x 22 x 6cm 18 x 23 x 9cm"], candle=True) == []
    assert hm.stated(["홀더 지름 6cm, 높이 8cm"], candle=True) == []
    assert [s["sides"] for s in hm.stated(["사이즈 : 지름 4.3cm 높이 16.3cm"], candle=True)] == [[43, 43, 163]]
    assert hm.stated(["Approximately 75g and 3.2*12cm"], candle=True)[0]["sides"] == [32, 32, 120]


def test_a_candles_weight_by_its_wax():
    """No stated weight: wax 0.85 g/cm3 in pi / 4 of the box (a cylinder), half for a mini figure."""
    default = {"product_weight_g": {"central": 55, "low": 30, "high": 90}, "package_weight_g": {"central": 70},
               "package_length_mm": {"central": 230}, "package_width_mm": {"central": 30},
               "package_height_mm": {"central": 30}}
    made, _ = hm.box([20, 20, 110], default, candle="taper")
    assert made["package_length_mm"] == 125 and made["product_weight_g"] == 30     # 29 g, the kind's low
    made, _ = hm.box([20, 20, 220], default, candle="taper")
    assert made["product_weight_g"] == 59 and made["package_weight_g"] == 74


def test_a_candles_rows_by_their_words_and_a_tall_one():
    """5832804604 "가는 트위스트 약 1.9*19cm" / "굵은 트위스트 약 1.9*18cm" by the option's first word; Vermeer
    8581331332 "7 x 19/6.5 x 26 cm" over Decor and Tall Decor: the tall one the larger."""
    sizes, how = hm.bind(["가는 트위스트 약 1.9*19cm", "굵은 트위스트 약 1.9*18cm"], [["굵은", "레드"], ["가는", "레드"]],
                         candle=True)
    assert how == "names" and [s["sides"][2] for s in sizes] == [180, 190]
    sizes, _ = hm.bind(["Dimensions / 7 x 19/6.5 x 26 cm"], [["데코 필라 (Decor Pillar)"], ["톨 데코 필라 (Tall)"]],
                       candle=True)
    assert [s["sides"] for s in sizes] == [[70, 70, 190], [65, 65, 260]]
    # several sizes no word binds: none, never the largest for all
    assert hm.bind(["가 약 2*10cm", "나 약 2*12cm"], [["레드"], ["블루"]], candle=True)[0] == [None, None]


def test_a_weight_times_a_count_and_an_address_are_no_candle_size():
    assert hm.stated(["[중량]13g*50P [수입자, 주소,연락처](주)허브, (27651)충청북도 20, 02-6481-9378"], candle=True) == []


def test_a_cube_candle_fills_its_box():
    default = {"product_weight_g": {"central": 50, "low": 20, "high": 80}, "package_weight_g": {"central": 80},
               "package_length_mm": {"central": 80}, "package_width_mm": {"central": 70},
               "package_height_mm": {"central": 60}}
    assert hm.box([40, 40, 40], default, candle="cube")[0]["product_weight_g"] == 54
    assert hm.box([40, 40, 40], default, candle="mini")[0]["product_weight_g"] == 27
