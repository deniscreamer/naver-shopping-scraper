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
