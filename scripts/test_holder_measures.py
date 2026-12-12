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
])
def test_a_holders_stated_size(lines, sides):
    got, how = hm.bind(lines, [[]])
    assert got[0] is not None and got[0]["sides"] == sides, how


@pytest.mark.parametrize("lines", [
    ["12 x 22 x 6cm 18 x 23 x 9cm"],                       # the seller's banner of parcel sizes (100212142)
    ["티라이트 홀더 지름 약 4.5cm", "테이퍼캔들 홀더 지름 약 2.3cm", "높이 약 6cm"],   # the openings (5737918531)
    ["홀지름:2CM", "8.5CM", "10CM"],                         # a drawing's bare numbers (7562513447)
    ["사이즈랜덤(13cm~25cm)"],                               # a range (8872169207)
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
