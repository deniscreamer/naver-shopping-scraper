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
    assert T.fits("chouxcandles", "jar-candles", "소이 캔들") is True
    _, = T.sources(T.parse(TSV), "chouxcandles", "jar-candles")[:1]
    assert all(s["whole"] for s in T.sources(T.parse(TSV), "chouxcandles", "jar-candles")[0])


def test_a_sections_own_category_that_mixes_year_round_goods_is_read_as_general():
    """2026-12-07, the full Christmas job: Pepe Mood's "X-mas" holds heart, cube, dome and crayon candles too."""
    pepe = next(iter(T.SECTION_MIXED[("chouxcandles", "christmas")]))
    tsv = "\n".join(["\t".join(HEAD), line(XMAS, "Pepe Mood", "X-mas", pepe), line(XMAS, "Cellarmoon", "♥ X-mas ♥", A)])
    ready, _ = T.sources(T.parse(tsv), "chouxcandles", "christmas")
    assert [(s["link"], s["whole"]) for s in ready] == [(pepe, False), (A, True)]
