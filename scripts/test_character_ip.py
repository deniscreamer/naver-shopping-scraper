"""Character & Novelty Headcovers (50002819, 2026-12-01): famous characters sold only with a license on the page
(character_ip.py, transform.character_ip_rules, TRANSFORM.md "Character IP"). Offline.

Not measured on a probe (Naver's captcha stopped it on 2026-12-01): the lines are synthetic, a real collected line
(12945108653 of fixtures/collected_fairwardgolf.jsonl) filed under 50002819 with the leaf's saved titles or titles
built from them; the pilot of 5's pages become fixtures.

    .venv/bin/python -m pytest scripts/test_character_ip.py -q
"""
import copy

import pytest

import character_ip
from test_transform import RULES, lines
from transform import prepare

RULE = character_ip.rule_of("50002819")


def _line(title, values=None, desc=None, brand=None, rows=(), group="디자인"):
    line = copy.deepcopy(lines()["12945108653"])
    line["specs"]["category"] = {"id": "50002819", "name": "헤드커버", "path": [], "path_ids": []}
    line["details"]["name"] = title
    line["specs"]["specs"] = list(line["specs"].get("specs") or []) + [{"label": k, "value": v} for k, v in rows]
    if brand is not None:
        line["specs"].setdefault("facts", {})["brand"] = {"value": brand, "source": "spec"}
    if desc is not None:
        line["details"].setdefault("description", {})["text"] = desc
    if values:
        line["specs"]["options"]["option_groups"] = [{"id": "0", "name": group, "type": "COMBINATION"}]
        base = line["specs"]["options"]["variants"][0]
        line["specs"]["options"]["variants"] = [{**base, "id": f"v{k}", "name": v, "options": [v], "extra_price": 0}
                                                for k, v in enumerate(values)]
        line["details"].pop("option_groups", None)
        line["details"].pop("variants", None)
    return line


def _prep(*a, **k):
    return prepare(_line(*a, **k), RULES, "r", 1)


def _codes(p, key):
    return [x["code"] for x in p[key]]


def test_the_rule_is_one_place_and_the_category_reads_it():
    assert RULE is not None and RULE["tokens"] and RULE["page_evidence"] and RULE["licensors"]
    assert RULES.categories["50002819"].character_ip
    assert not any(c.character_ip for k, c in RULES.categories.items() if k != "50002819")
    assert character_ip.rule_of("50002814") is None


@pytest.mark.parametrize("text, hit", [
    ("이웃집 토토로 캐릭터 골프채 헤드 커버 케이스 캐릭터인형", "토토로"),        # the saved title of 50002820
    ("스타 워즈 요다 드라이버 커버", "스타워즈"),          # the first token of the rule
    ("디즈니 곰돌이 푸 헤드커버", "디즈니"),
    ("남성 아이언 맨즈 커버", None),                                  # 아이언맨즈, no Iron Man
    ("브라이언 골프 드라이버 커버", None),                              # 브라이언, no Ryan
    ("마블 패턴 헤드커버", None),                                      # a marble pattern
    ("브라운 컬러 고양이 드라이버 커버", None),                          # a colour
    ("스티치 포인트 퍼터 커버", None),                                  # stitching
    ("고양이 드라이버 클럽 동물 커버 여성 선물용 기념품", None),           # a saved title: a generic animal
])
def test_a_title_or_value_is_read_bare(text, hit):
    assert character_ip.bare_hit(RULE, text) == hit


def test_a_long_text_needs_a_word_start():
    assert character_ip.text_hit(RULE, "좋아요 다음에도 살게요") is None           # 해요다음 read bare holds 요다
    assert character_ip.text_hit(RULE, "스타워즈 요다 디자인") == "스타워즈"
    assert character_ip.text_hit(RULE, "Star Wars Yoda head cover") == "star wars"
    assert character_ip.text_hit(RULE, "카카오페이 결제 시 할인") is None
    # the review of 2026-12-01: a short name is read whole, 원피스 (also a dress) only in a title or a value
    assert character_ip.text_hit(RULE, "미니 언더 사이즈로 제작") is None
    assert character_ip.text_hit(RULE, "그 루트로 배송됩니다") is None
    assert character_ip.text_hit(RULE, "골프 원피스와 함께 코디하세요") is None
    assert character_ip.text_hit(RULE, "헬로 키티 디자인") == "헬로 키티"
    assert character_ip.bare_hit(RULE, "원피스 루피 드라이버 커버") == "원피스"


def test_a_title_naming_a_character_without_a_license_is_held():
    p = _prep("스누피 캐릭터 드라이버 헤드커버 골프 선물")
    assert p["status"] == "held" and "character_license_unknown" in _codes(p, "held")


@pytest.mark.parametrize("kw, where", [
    ({"title": "[정품] 스누피 캐릭터 드라이버 헤드커버"}, "title: 정품"),
    ({"title": "산리오 쿠로미 캐릭터 헤드커버", "brand": "산리오"}, "brand or maker row: 산리오"),
    ({"title": "스누피 캐릭터 드라이버 헤드커버", "rows": [("제조사", "대원미디어")]}, "brand or maker row: 대원미디어"),
    ({"title": "스누피 캐릭터 드라이버 헤드커버", "desc": "피너츠 정식 라이선스 제품입니다."}, "page: 라이선스"),
    ({"title": "디즈니 미키 캐릭터 헤드커버", "desc": "정품 인증 홀로그램 스티커 부착"}, "page: 정품 인증"),
])
def test_a_license_on_the_page_sells_it_with_a_note(kw, where):
    p = _prep(**kw)
    assert "character_license_unknown" not in _codes(p, "held")
    [note] = [n for n in p["notes"] if n["code"] == "character_licensed"]
    assert where in note["detail"]


def test_a_licensee_brand_in_the_title_alone_is_no_license():
    """The screen lets 'Titleist ... Star Wars' through; a no-name seller writes the brand in a title too: the brand
    or maker row must say it."""
    title = "타이틀리스트 스타워즈 캐릭터 드라이버 헤드커버"
    assert _prep(title)["status"] == "held"
    assert "character_licensed" in _codes(_prep(title, brand="타이틀리스트"), "notes")


def test_a_bare_jungpum_in_the_description_is_boilerplate():
    p = _prep("미키마우스 캐릭터 드라이버 헤드커버", desc="100% 정품만 취급합니다")
    assert p["status"] == "held" and "character_license_unknown" in _codes(p, "held")


def test_a_company_trademark_is_held_like_a_character():
    """2026-12-02 (the pilot of 5's review): 13703999627 of 첫잔마켓, '스타벅스 골프 드라이버 헤드 커버 우드커버 테디베어
    캐릭터', brand and maker rows 스타벅스, only the seller's own line on genuineness: held, not sold."""
    p = _prep("스타벅스 골프 드라이버 헤드 커버 우드커버 테디베어 캐릭터", brand="스타벅스",
              desc="첫잔마켓은 국내 공식 매장에서 판매하는 100% 정품만 판매합니다")
    assert p["status"] == "held" and "character_license_unknown" in _codes(p, "held")
    assert character_ip.bare_hit(RULE, "베어리스타 캐릭터 퍼터 커버") == "베어리스타"
    assert character_ip.bare_hit(RULE, "테디베어 캐릭터 드라이버 헤드커버") is None          # a plain teddy bear sells


def test_a_character_option_beside_plain_ones_is_left_out():
    p = _prep("귀여운 동물 캐릭터 드라이버 헤드커버", values=["곰돌이", "피카츄", "토끼"])
    assert "character_license_unknown" not in _codes(p, "held")
    assert {"code": "character_ip_variants_left_out", "detail": "1 variants: 피카츄"} in p["notes"]
    assert [v["options_ko"] for v in p["product"]["variants"]] == [["곰돌이"], ["토끼"]]


def test_every_option_a_character_holds():
    p = _prep("귀여운 캐릭터 드라이버 헤드커버", values=["피카츄", "잠만보"])
    assert p["status"] == "held" and "character_license_unknown" in _codes(p, "held")


def test_the_description_naming_one_holds_a_plain_title():
    p = _prep("귀여운 캐릭터 드라이버 헤드커버", desc="디즈니 미키마우스 디자인의 드라이버 커버입니다")
    assert p["status"] == "held" and "character_license_unknown" in _codes(p, "held")


def test_a_generic_novelty_cover_is_untouched():
    p = _prep("고양이 드라이버 클럽 동물 커버 여성 선물용 기념품 커플용 주니어 답례품 골프채덮개",
              desc="좋아요 다음에도 또 구매할게요. 100% 정품")
    assert not [c for c in _codes(p, "held") + _codes(p, "notes") if c.startswith("character")]


def test_another_category_never_reads_the_rule():
    line = _line("스누피 캐릭터 드라이버 헤드커버")
    line["specs"]["category"] = {"id": "50002814", "name": "거리측정기", "path": [], "path_ids": []}
    p = prepare(line, RULES, "r", 1)
    assert "character_license_unknown" not in _codes(p, "held")
