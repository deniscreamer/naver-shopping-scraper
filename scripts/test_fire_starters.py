"""fire_starters.py: matches and lighters never ship abroad (the owner 2026-12-07); the titles of the Christmas probe
chouxcandles-christmas-20261206 and the candle catalog survey."""
import pytest

import fire_starters as fs


@pytest.mark.parametrize("text,items", [
    ("눈사람 캔들 세트 (카드,엽서,성냥 포함) / C타입 아메리칸런드리 연말 선물 크리스마스", ["matches"]),
    ("PRESH 소이캔들 X-MAS 캔들매치세트 (향초 60g 2개+성냥 180개비)", ["matches"]),
    ("보틀 캔들 성냥개비 라이터 케이스", ["matches", "lighter"]),
    ("크리스마스 에디션 빅 캐니스터 캔들 빈티지 산타 캔들라이터 연말 선물", ["lighter"]),
    ("Candle gift set with a matchbox", ["matches"]),
    ("[류블류샵] 캔들 티라이터 홀더 빈티지 우드 네츄럴 촛대", []),        # a tealight misspelt
    ("타이틀리스트 남성 드라이터치 반바지 TSMP2272", []),                   # dry-touch fabric
    ("형광 하이라이터 세트", []),
    ("MATCHA LINE", []),
    ("Well-Matched soy candle", []),
    ("A lighter driver head", []),                                            # golf: a weight, not a lighter
    ("르미에 라지자 캔들 570g 2개 아로마 향초 선물세트 ( 패키지박스+화이어건+디퍼 구성 )", ["lighter"]),   # 9824649512
    ("캔들 파이어건 증정", ["lighter"]),
])
def test_which_texts_name_matches_or_a_lighter(text, items):
    assert fs.items_in(text) == items


def test_screen_reads_the_title_options_and_content_rows_never_a_caution_row():
    caution = [{"label": "취급시 주의사항", "value": "라이터나 성냥으로 심지에 불을 붙여 주세요"}]
    assert fs.screen("소이캔들 300g", ["화이트", "블랙"], caution, caution) is None
    out = fs.screen("소이캔들 300g", [], [], [{"label": "구성품", "value": "캔들 1개, 성냥 1갑"}])
    assert out == {"items": ["matches"], "evidence": [{"where": "notice", "text": "구성품:캔들 1개, 성냥 1갑"}]}
    out = fs.screen("소이캔들 300g", ["캔들 단품", "캔들+라이터"], [], [])
    assert out is not None and out["items"] == ["lighter"] and out["evidence"][0]["where"] == "option"
    assert fs.removed(out) and not fs.removed(None)


@pytest.mark.parametrize("line,named", [
    ("누덴 트리캔들1p+테이퍼초(레드)1p+성냥5p+솔방울1p+", True),       # Ryublyu 6040874781 (2026-12-07)
    ("미니 성냥 1개", True),                                             # Ohzeti 5224132664's 제품 구성
    ("본 상품을 구매하면 / 엽서+캔들라이터+카드+선물포장 / 을", True),
    ("성냥이나 라이터로 불을 붙여주세요", False),                        # care text
    ("미니 성냥의 재고 소진시 캔들라이터 또는 다른 디자인의 성냥으로 대체될 수 있습니다.", False),
    ("박스8.5 x 3.5cm,성냥길이 7.5cm,성냥 45개", False),                # the seller's own matches, sold apart
    ("티라이터 1개", False),
])
def test_an_images_contents_line_names_them_a_care_line_never(line, named):
    """2026-12-07, the Christmas pilot of 30: two sets named their matches only in the description images."""
    out = fs.screen("크리스마스 트리 캔들 세트", [], [], [], [line])
    assert (out is not None) is named
    if named:
        assert out["evidence"][0]["where"] == "image"


def test_a_descriptions_contents_line_names_them_its_care_text_never():
    """2026-12-07, the full Christmas job: Pepe Mood 5972841743 named its matches only in the typed description."""
    lines = ["구성", "크리스마스 틴케이스 캔들 2ea(레드, 그린) + 사용설명서 + 크리스마스 카드 + 성냥 + 선물포장",
             "성냥이나 라이터로 불을 붙여주세요"]
    out = fs.screen("크리스마스 틴케이스 캔들 선물 세트", [], [], [], [], lines)
    assert out is not None and out["items"] == ["matches"] and out["evidence"][0]["where"] == "description"
    assert fs.screen("크리스마스 틴케이스 캔들 선물 세트", [], [], [], [], lines[2:]) is None
