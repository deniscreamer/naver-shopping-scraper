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
