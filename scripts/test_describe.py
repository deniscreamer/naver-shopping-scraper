"""Offline tests for describe.py: the packet built before the request, the checks and the HTML after the answer,
the store, and the description's way into publication. A fake model, no network.

The inputs are real products, the first six of the first 105 (fixtures/describe/<Naver product id>.json: the prepared record
cut to what the packet reads, the English the shop shows, the cleaned OCR blocks):
  13627933340  PRGR Sweep M17: image text only, a non-conforming driver, one origin
  8974646004   Callaway X HOT: a long typed text, the buyer picks the shaft
  12434254421  Majesty Royal: almost nothing but the title and the spec rows
  7595182520   PING + TaylorMade mixed set: the origin row and the image text disagree
  12606747315  Majesty Sterna: a paid extra putter described in an image block
  11061911792  Callaway Warbird: an image of buyers' reviews of other products, a hedged origin
  8210800246   R2G MATE PRO (2026-11-30, the rangefinders' pilot of 30): a display's MADE IN JAPAN, 원산지 기타국가

    .venv/bin/python -m pytest scripts/test_describe.py -q
"""
import hashlib
import json
import os

import pytest

import describe as D
import publish as PB
import shopify_payload as sp
import translate
import shop_pricing
from shop_pricing import policy
from test_publish import FakeFiles, FakeProducts, IDS

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "describe")
GOLF = D.PROFILES["golf_set"]


def load(pid):
    with open(os.path.join(FIXTURES, f"{pid}.json"), encoding="utf-8") as f:
        return json.load(f)


def packet(pid):
    fx = load(pid)
    return D.packet(fx["prepared"], fx["translated"], fx["blocks"], None, "Fairward Golf")


class Fake:
    """A model that answers from a list: a dict (the JSON), a translate.Reply, or an exception to raise."""

    def __init__(self, answers, name="fake"):
        self.answers, self.name, self.calls = list(answers), name, []

    def send(self, system, messages, schema=None):
        self.calls.append({"system": system, "messages": messages, "schema": schema})
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        if isinstance(a, translate.Reply):
            return a
        return translate.Reply(None, json.dumps(a), "end_turn", {"input": 100, "output": 50})


GOOD = {"intro": "The PRGR Sweep M17 is an 11-club women's set for right-handed golfers. It comes with a caddie bag "
                 "and a Boston bag.",
        "included": ["Driver, 11.5°", "2 fairway woods", "Hybrid", "Irons: #7, #8, #9, PW, AW, SW", "Mallet putter",
                     "Caddie bag and Boston bag"],
        "highlights": ["The driver does not conform to USGA and R&A rules; for recreational play only.",
                       "Graphite iron shafts.", "Made in Japan."],
        "conflicts": []}


# ---- before the request -------------------------------------------------------------------------------------------

def test_packet_names_the_product_as_the_shop_does_and_puts_what_is_sold_first():
    m = packet("8974646004")["message"]
    assert m.startswith("# Product\nTitle: Callaway X HOT Men's Complete Golf Club Set, 11 Pieces with Caddie Bag\n"
                        "Brand: Callaway\n")
    assert "The buyer picks: X HOT Set with Caddie Bag: Steel Shaft (S) SPEC | Graphite Shaft (R) SPEC" in m
    assert "Driver Loft: 10.5°" in m and "Total Clubs: 11" in m          # the English rows the shop shows
    order = [m.index(h) for h in ("# Product", "# What is sold", "# Specifications", "# Seller's text")]
    assert order == sorted(order)
    assert "# Text read from the seller's images" not in m               # its only block is a table
    assert m.index("# Tables read from the seller's images") > m.index("# Seller's text")


def test_packet_says_one_configuration_when_there_is_nothing_to_pick():
    assert "One configuration, as the title says." in packet("13627933340")["message"]


def test_a_fact_without_a_label_and_the_listings_hints():
    m = packet("7595182520")["message"]
    assert "Fixed: Option 1 - Driver, Hybrid, 7 Irons, Putter" in m
    assert "only the one under \"What is sold\" is ours" in m           # paid_variants_left_out
    assert "paid extras: they are not part of this product" in packet("12606747315")["message"]


def test_tables_read_by_ocr_are_sent_apart_from_the_text():
    m = packet("13627933340")["message"]
    text, tables = m.split("# Tables read from the seller's images")
    assert "드라이버(#1 11.5°)" in text and "로프트각" not in text.split("# Text read from")[1]
    assert "로프트각() | 11.5 | 18 | 24 | 29" in tables and "2003년부터 | 쌓아온" not in tables   # words in columns: text
    assert packet("13627933340")["dropped"] == {}


@pytest.mark.parametrize("text, table", [
    ("NEW 2019 | 여성|카본10pcs | 클럽만", False),                      # 5479607864: "clubs only" must reach the model
    ("우드:1 | 아이언:7 | S | 퍼터:PT", False),
    ("제품구성 | 10PCS +골프백 | 제조자 | 캘러웨이", False),
    ("10.5 | 58.5 | H1 | 460 | 45.25 | Do | 298", True),
    ("중량(g) | 67 | 68 | 69\n토크() | 3.6 | 3.5 | 3.5", True),
    ("길이 | 43inch | 42inch", True),
    ("헤드 | 1W | 4W\n로프트각 | 11.5 | 18\n라이각 | 59.5 | 60", True),      # three rows: a table whatever the words
])
def test_words_in_columns_are_text_and_figures_are_a_table(text, table):
    block = {"id": "b1", "kind": "table", "image": 1, "text": text}
    assert D._is_table(block) is table
    sent, tables, dropped = D.image_text([block])
    assert (sent, tables) == (("", text) if table else (text, "")) and dropped == {}
    assert D._is_table({**block, "kind": "text"}) is False


def test_a_block_headed_by_a_paid_extra_is_not_sent():
    p = packet("12606747315")
    assert p["dropped"]["extra"] == 1 and "추가구매" not in p["message"] and "오디세이" not in p["message"]


def test_a_line_naming_an_extra_further_down_stays_with_its_label():
    blocks = [{"id": "b1", "kind": "text", "image": 1,
               "text": "제품 구성\n핑 G440 MAX 10.5도SR 드라이버\n테일러메이드 M4 경량스틸R 7아이언\n추가 주문 상품:5번 SR 페어웨이 우드"}]
    text, _, dropped = D.image_text(blocks)                               # 11635694901: the composition block
    assert dropped == {} and "드라이버" in text and "추가 주문 상품:5번" in text
    typed = D._lines_kept("5> 퍼터: MO-32 퍼터\n<골프백 별매 추가선택가능>\n테일러메이드 캐디백\n제조국 : 중국")
    assert "골프백 별매" in typed and "캐디백" in typed and "제조국" not in typed     # 9266336330: the label stays


def test_a_gift_fact_is_not_what_is_sold():
    from transform import text_id
    fx = load("13627933340")
    fx["prepared"]["product"]["facts"] = [{"label_ko": "사은품", "value_ko": "퍼터"},
                                          {"label_ko": "색상", "value_ko": "레드"}]
    fx["translated"]["en"].update({text_id("fact_label", "사은품"): "Free Gift", text_id("fact_value", "퍼터"): "Putter",
                                   text_id("fact_label", "색상"): "Color", text_id("fact_value", "레드"): "Red"})
    m = D.packet(fx["prepared"], fx["translated"], fx["blocks"], None, "Fairward Golf")["message"]
    assert "Fixed: Color: Red" in m and "Fixed: Free Gift" not in m
    assert "write that the product has no such item\nFree Gift: Putter" in m
    assert m.index("# Gifts of the seller") > m.index("Origin: ")


def test_an_image_of_buyers_reviews_is_not_sent():
    p = packet("11061911792")
    assert p["dropped"]["review"] == 19
    assert "kdse***" not in p["message"] and "입을수 있어서" not in p["message"]      # ids and the reviews by them


def test_long_image_text_is_cut_at_a_block():
    blocks = [{"id": f"b{i}", "kind": "text", "image": i, "text": "가" * 5000} for i in range(4)]
    text, tables, dropped = D.image_text(blocks)
    assert len(text) <= D.OCR_MAX + 10 and tables == "" and dropped == {"over": 2}
    rows = [{"id": f"t{i}", "kind": "table", "image": i, "text": "1 | 2 | 3\n" * 500} for i in range(3)]
    assert D.image_text(rows)[2] == {"over": 2}


@pytest.mark.parametrize("row, texts, country, why", [
    ("일본산", [], "Japan", None),
    ("중국산", ["제조국 : 중국 (일본 정식 유통제품)"], "China", None),          # the first country, not the bracket
    (None, ["※원산국- Made in JAPAN"], "Japan", None),
    (None, ["좋은 클럽입니다"], None, None),                                    # nobody names one
    ("미국산", ["제조국 / 베트남(변동될수 있음)"], None, "sources disagree"),
    ("일본산", ["제조국은 일본이 아닌 다른 국가일 수 있습니다"], None, "hedged"),
    ("일본 외 제3국", [], None, "hedged"),
    ("미국 외 3국", ["제조국 : 미국 외 3국"], None, "hedged"),                 # several countries (4931116119)
    ("중국산(중국, 홍콩) 등", [], None, "sources disagree"),
    ("일본산", ["헤드커버 ( Made in CHINA ) 포함"], None, "sources disagree"),  # a part's origin: silence is safe
    ("미국산", ["*테일러메이드공장일정에따라베트남, 타이완, 중국에서생산됩니다."], None, "sources disagree"),   # 11635694901
    ("일본산", ["제조국: 생산 시기에 따라 변동될 수 있음"], None, "hedged"),       # a hedge that names no country
    (None, ["원산지는 상이할 수 있습니다"], None, "hedged"),
    ("캄보디아산", ["헤드 커버(Made in CHINA ) 포함"], None, "sources disagree"),  # Cambodia known since 2026-11-21
    ("일본산", ["원산지 / 미얀마"], None, "sources disagree"),                  # Callaway 11092759396 (2026-11-21)
    ("일본산", ["인도어 연습장용"], "Japan", None),                             # 인도어 (indoor) is no India
    ("한국산", ["터키블루 / 네이비"], "Korea", None),                           # 터키블루 (turquoise) is no Turkey
    # 2026-12-02 (the headcover pilot of 5 of 50002819): West Style's crochet poodle driver cover 8505137539, row
    # "터키" and "Made in Turkey" in its text: Turkey. 터키 only as a whole row or 제조국 cell, never a colour or stone
    ("터키", [], "Turkey", None),
    ("터키", ["Made in Turkey\nHandmade\nMaterial: acrylic yarn"], "Turkey", None),
    (None, ["Made in Turkey\n\nMade in Turkey\nHandmade"], "Turkey", None),
    (None, ["MADE IN TÜRKIYE"], "Turkey", None),
    (None, ["제조국 : 터키"], "Turkey", None),
    ("중국산", ["색상: 터키블루 / 핑크"], "China", None),                       # must not match: the colour
    ("중국산", ["포인트 장식: 터키석 비즈"], "China", None),                     # must not match: the stone
    ("터키블루", [], None, "hedged"),                                          # a colour in the row is no country
    (None, ["제조국: 터키석 장식 / 중국"], "China", None),                       # the stone after a label
    (None, ["Made in Korea. Turkey design pom-pom"], "Korea", None),          # turkey only as the window's first word
])
def test_origin_is_stated_only_when_the_sources_name_one_country(row, texts, country, why):
    got, note = D.origin(row, texts)
    assert got == country
    assert (why in note) if why else note is None


def test_the_origin_line_is_the_only_word_on_origin_in_the_packet():
    p = packet("13627933340")
    assert p["origin"] == "Japan" and "Origin: made in Japan" in p["message"]
    assert "Made in JAPAN" not in p["message"] and "Country of Origin" not in p["message"]
    p = packet("7595182520")
    assert p["origin"] is None and "sources disagree: row: USA; text: China, Taiwan, Vietnam" in p["origin_note"]
    assert "Origin: do not state" in p["message"] and "제조국" not in p["message"]
    assert "Country of Origin" not in p["message"] and "에서생산" not in p["message"]
    p = packet("8974646004")
    assert p["origin"] == "China" and "제조국" not in p["message"]


def test_the_answer_schema_follows_the_profile():
    s = D.schema(GOLF)
    assert s["required"] == ["conflicts", "intro", "included", "highlights"] and s["additionalProperties"] is False
    assert D.schema(D.PROFILES["default"])["required"] == ["conflicts", "intro", "highlights"]
    assert D.profile_of("50002788")[0] == "golf_set" and D.profile_of("50000167")[0] == "default"
    assert D.profile_of("50002787")[0] == "junior_clubs" and "junior golf clubs" in D.system_prompt("junior_clubs")
    assert D.profile_of("50002670")[0] == "iron_set" and "women's iron sets" in D.system_prompt("iron_set")
    assert D.profile_of("50002783")[0] == "wedge_set" and "wedge sets" in D.system_prompt("wedge_set")
    assert D.profile_of("50002784")[0] == "chipper" and "chippers" in D.system_prompt("chipper")
    assert D.schema(D.PROFILES["chipper"])["required"] == ["conflicts", "intro", "included", "highlights"]
    assert "golf club sets" in D.system_prompt("golf_set") and "`included`" not in D.system_prompt("default")


# ---- after the answer ---------------------------------------------------------------------------------------------

NUMBERS = D.allowed_numbers("Driver Loft: 10.5°\nTotal Clubs: 11\n#6, #7, #8, #9\n마제스티 23년 로얄\n9인치")


@pytest.mark.parametrize("text", [
    "Driver, 10.5°, with an adjustable hosel", "Irons: #6–#9, PW, AW, SW", "An 11-club men's set.",
    "The 2023 Royal line.",                                             # 23년 in the Korean
    "9-inch caddie bag and head covers", "Made in Japan.", "Japan-market model, made in Japan.",
    "Putter with two white alignment lines and a red dot.", "Two parallel alignment lines on the putter.",
    "7 irons: #6-#9, P/A/S", "Important for a slower swing.",
])
def test_a_plain_fact_passes(text):
    assert D.problems(text, NUMBERS, "Japan") == []


@pytest.mark.parametrize("text, why", [
    ("캘러웨이 드라이버", "not English"),
    ("ドライバー 10.5°", "not English"),
    ("See www.samsunggolf.co.kr for more.", "link"),
    ("Call 051-324-6360.", "phone"),
    ("Only $499 this week.", "price"),
    ("Costs 880,000 won.", "price"),
    ("<b>Forged</b> irons.", "markup"),
    ("A set for right-hand... women golfers.", "markup"),
    ("Free shipping on this set.", "shop talk: shipping"),
    ("3-year warranty included.", "shop talk: warranty"),
    ("100% genuine product.", "shop talk: 100% genuine"),
    ("Comes with a free gift.", "shop talk: gift"),
    ("A 1+1 offer.", "shop talk: 1+1"),
    ("Buyers' reviews praise the feel.", "shop talk: reviews"),
    ("Driver, 9.5°", "numbers not in the source: 9.5"),
    ("A 12-club set.", "numbers not in the source: 12"),
    ("Made in China.", "origin: China"),
    ("Forged in Korea.", "origin: Korea"),
    ("A product of China.", "origin: China"),
    ("Chinese-made heads with graphite shafts.", "origin: China"),
    ("Handmade in Vietnam.", "origin: Vietnam"),
    ("A genuine Callaway product.", "shop talk: genuine"),
    ("Officially imported by Callaway Golf.", "shop talk: Officially"),
    ("Not a grey-market import.", "shop talk: grey-market"),
    ("Free A/S for 3 years.", "shop talk: A/S"),
    ("Driver (10.5° loft per the specifications)", "about the listing: per the"),
    ("Hybrid, depending on the option chosen", "about the listing: depending on the option"),
    ("It is aimed at men who want a full set of 10 clubs.", "about the listing: who want"),
    ("The set is a parallel import.", "shop talk: parallel import"),
    ("Specs may differ slightly from the actual product.", "about the listing: may differ"),
    ("No putter is mentioned.", "about the listing: is mentioned"),
])
def test_what_cannot_be_shown(text, why):
    assert why in D.problems(text, NUMBERS, "Japan")


@pytest.mark.parametrize("text", ["A bear candle gift set in a ribbon-tied gift box.", "Made to give as a gift.",
                                  "Two gift sets to choose from.",
                                  # 6040874781 (2026-12-07): the contents line went for "gift-box ornament"
                                  "Includes 1 pinecone, 1 gift-box ornament and a gift bag.",
                                  "Each candle comes gift-wrapped."])
def test_a_products_own_gift_set_is_no_shop_talk(text):
    """2026-12-07, the Choux pilot: "Gift Set" is the product; a free gift the seller adds stays shop talk."""
    assert not [w for w in D.packet_free_problems(text) if w.startswith("shop talk")]


@pytest.mark.parametrize("text, cut", [
    ("Two AAA batteries are included.", True), ("Comes with a rechargeable battery and a USB cable.", True),
    ("Includes two CR2032 batteries.", True), ("Battery included for instant use.", True),
    ("Batteries not included.", False), ("Runs on two AAA batteries.", False),
    ("Sold without batteries; it takes two AAA cells.", False), ("A built-in light for night rounds.", False),
    # the review of 2026-11-28: a longer list, a "not" about something else, supplied with, the battery row's form
    ("Includes a USB cable and a rechargeable battery.", True),
    ("Comes with two AAA batteries, so you do not need to buy any.", True),
    ("Not waterproof; includes two AAA batteries.", True), ("Battery: CR2032, included", True),
    ("Supplied with 2 AA batteries.", True), ("2 x AAA batteries (included)", True),
    ("Includes a battery-free mechanical counter.", False), ("Does not include batteries.", False),
    ("Includes a case; batteries sold separately.", False), ("Comes with no batteries.", False),
])
def test_a_sentence_saying_batteries_are_included_is_cut(text, cut):
    """Dry cells never ship: the warehouse takes them out (power.py, the owner 2026-11-28), every product but one
    whose accumulator ships inside it (battery_ships, below)."""
    assert any(w.startswith("batteries included") for w in D.packet_free_problems(text)) is cut, text


@pytest.mark.parametrize("item, cut", [
    ("2 x AAA batteries", True), ("Rechargeable lithium-ion battery", True), ("CR2032 battery", True),
    ("Batteries not included", False), ("USB charging cable", False), ("Carry pouch", False),
])
def test_a_battery_in_whats_included_is_cut(item, cut):
    """The included list names what is in the box (the review of 2026-11-28): a battery there says it ships."""
    pkt = {"message": "Title: Golf Rangefinder", "title": "Golf Rangefinder", "origin": None}
    answer = {"intro": "Golf Rangefinder is a rangefinder.", "included": ["Rangefinder", item], "highlights": []}
    done = D.settle(answer, GOLF, pkt)
    assert (done["fields"]["included"] == []) is cut, done["dropped"]
    assert any(w.startswith("batteries included") for w in D.packet_free_problems(item, in_box=True)) is cut


def test_an_accumulator_that_ships_may_be_called_included():
    """An accumulator ships inside the device (power.battery_ships, the owner 2026-11-28): the sentence is true."""
    text = "Comes with a built-in rechargeable battery and a USB cable."
    assert any(w.startswith("batteries included") for w in D.packet_free_problems(text))
    assert D.packet_free_problems(text, battery_ships=True) == []
    pkt = {"message": "Title: Air Pump", "title": "Air Pump", "origin": None, "battery_ships": True}
    answer = {"intro": "Air Pump is a pump.", "included": ["Pump", "Rechargeable lithium-ion battery"], "highlights": []}
    assert D.settle(answer, GOLF, pkt)["fields"]["included"] == ["Pump", "Rechargeable lithium-ion battery"]
    fx = load("8974646004")
    prepared = {**fx["prepared"], "product": {**fx["prepared"]["product"], "power": {"batteries": "built_in"}}}
    assert D.packet(prepared, fx["translated"], fx["blocks"], None, "Fairward Golf")["battery_ships"] is True
    assert packet("8974646004")["battery_ships"] is False


def test_the_battery_hint_reaches_only_a_product_with_the_note():
    fx = load("8974646004")
    assert "never say they are included" not in packet("8974646004")["message"]
    prepared = {**fx["prepared"], "notes": list(fx["prepared"].get("notes") or []) + [
        {"code": "batteries_removed", "detail": "removable (spec: 전원:AAA 건전지 2개)"}]}
    m = D.packet(prepared, fx["translated"], fx["blocks"], None, "Fairward Golf")["message"]
    assert "The batteries are taken out before shipping: never say they are included." in m


def test_a_number_glued_by_ocr_is_still_the_models_to_use():
    numbers = D.allowed_numbers("페어웨이우드(#418°,#724°)\n유틸리티 (#629)")           # 13627933340, block b08
    assert D.problems("2 fairway woods (#4 at 18°, #7 at 24°)", numbers | {"2", "4", "7"}, None) == []
    assert D.problems("Fairway wood, 19°", numbers, None) == ["numbers not in the source: 19"]
    assert D.problems("8 irons", numbers, None) == ["numbers not in the source: 8"]    # one digit: as given only


def test_the_clubs_inside_a_range_are_the_models_to_name():
    numbers = D.allowed_numbers("12.5도 | 18도 | 5번,6번 | (7-9,P,S)\n아이언 #5~9")        # 13719960843
    assert D.problems("Irons and wedges: 7, 8, 9, P, S", numbers, None) == []
    assert D.problems("Irons: #5, #6, #7, #8, #9", numbers, None) == []
    assert D.problems("Irons: #4-#9", numbers, None) == ["numbers not in the source: 4"]
    assert "13" not in D.allowed_numbers("6-4 Ti, 2020-2026")                          # not a range of clubs


def test_a_wedge_sets_count_passes_only_in_a_count_phrase():
    """C65 (2026-11-17): the distinct lofts / wedge names of the title or a fixed fact are a count the model may
    write in "set of 3", "3-piece", "3 wedges"; nowhere else, and never a number of the buyer's picks."""
    msg = "Title: Bermuda Premium Men's Golf Wedge Set 52°/56°/60°\nBrand: Bermuda"           # 12919039491
    counts, numbers = D.set_counts(msg), D.allowed_numbers(msg)
    assert counts == {"3"}
    for text in ("Bermuda Premium Men's Golf Wedge Set is a set of 3 wedges with lofts of 52°, 56° and 60°.",
                 "Set of 3 wedges: 52°, 56° and 60°.", "A 3-piece set.", "3 wedges: 52°, 56° and 60°."):
        assert D.problems(text, numbers, None, counts) == [], text
        assert D.problems(text, numbers, None) == ["numbers not in the source: 3"]       # without the counts
    assert D.problems("Set of 2 wedges: 52° and 56°.", numbers, None, counts) == ["numbers not in the source: 2"]
    assert D.problems("The head weighs 3 kg.", numbers, None, counts) == ["numbers not in the source: 3"]
    names = "Title: ZESTAIM Ponytail AW SW Wedge Set Laboum 40L 1167"                           # 12748958315
    assert D.set_counts(names) == {"2"}
    assert D.set_counts("Title: X Wedge Set\nFixed: Loft: 50° | 54°") == {"2"}
    both = "Title: Majek Golf Men's Wedge Set 52°/56°/60° GW SW"                                  # 13312222110
    assert D.set_counts(both) == {"3"}                                                  # the lofts win over 2 names
    assert D.set_counts("Title: ZESTAIM Ponytail AW SW Wedge Set MI45 Magic Shaft Item No. 1106") == {"2"}  # 12748958116
    assert D.problems("Set of 2 wedges: GW and SW.", D.allowed_numbers(both), None, D.set_counts(both)) \
        == ["numbers not in the source: 2"]
    assert D.set_counts("Title: X Wedge\nThe buyer picks: Loft: 52° | 56° | 60°") == set()      # a choice, no set
    sixty_nine = ("Title: 69 Golf Unisex 3-Piece Wedge Set 54°/60°/69° 35 in Steel Shafts\n"
                  "Title in Korean: 골프 웨지 69도 골프의 남녀 세트546069 세트 로브 샌드 피칭")               # 13164548371
    assert D.set_counts(sixty_nine) == set()                                            # 69° is not counted: no 2
    assert D.problems("A set of 2 wedges.", D.allowed_numbers(sixty_nine), None, D.set_counts(sixty_nine))
    yamato = ("Title: Yamato Forged Left-Handed Wedge Set 52° 56° 60° 72° Gap Sand Lob\n"
              "Title in Korean: 야마토 왼손 골프 52도 56도 60도 72도 세트 52 60 degree (2PCS)")             # 13381114047
    assert D.set_counts(yamato) == set()
    assert D.problems("A set of 3 wedges.", D.allowed_numbers(yamato), None, D.set_counts(yamato))
    junior = "Title: PING Prodi G Junior Iron\nThe buyer picks: Height: Height 122 cm | Height 157 cm"  # 11228451487
    assert D.set_counts(junior) == set()
    assert D.problems("Size is chosen by height, in steps of 2 to 3 cm.", D.allowed_numbers(junior), None,
                      D.set_counts(junior)) == ["numbers not in the source: 2, 3"]


def _packet(product_id: str) -> str:
    with open(os.path.join(os.path.dirname(FIXTURES), "describe_packets", f"{product_id}.txt"), encoding="utf-8") as f:
        return f.read()


def test_a_set_or_single_menu_is_no_count():
    """The review of C65 (2026-11-17): a 'set or single' title lists the picker's menu of lofts, not the set.
    The real packets (describe.py --packet) of 13488668518 and 13016433540 gave {'6'} and let 'a set of 6' through;
    a Fixed line's lofts are the count, the menu none."""
    for pid in ("13488668518", "13016433540"):
        msg = _packet(pid)
        counts, numbers = D.set_counts(msg), D.allowed_numbers(msg)
        assert counts == {"3"}, pid                                           # "50 54 58 Degree Set", "52/56/60 …-3PCS"
        assert D.problems("It is a set of 6 wedges.", numbers, None, counts) == ["numbers not in the source: 6"], pid
        assert D.problems("It is a set of 3 wedges.", numbers, None, counts) == [], pid
    # the title and the Fixed line alone (no D3, no buyer's "3"): the 3 passes only through the Fixed lofts
    head = "\n".join(x for x in _packet("13488668518").split("\n") if x.startswith(("Title", "Fixed:")))
    for fixed, want in ((True, []), (False, ["numbers not in the source: 3"])):
        msg = head if fixed else "\n".join(x for x in head.split("\n") if not x.startswith("Fixed:"))
        assert D.problems("It is a set of 3 wedges.", D.allowed_numbers(msg), None, D.set_counts(msg)) == want
    menu = "Title: Yamato Milled Wedge Set or Single, Unisex, 50/52/54/56/58/60 Gap Sand"     # 13363853270
    assert D.set_counts(menu) == set()
    assert D.set_counts("Title: X Wedge Set 50/52/54/56/58/60\nTitle in Korean: X 웨지 세트 또는 개별") == set()
    assert D.set_counts("Title: BYBOMYA Wedge Set 50 52 54 56 58 60") == set()               # 5 lofts and more
    assert D.set_counts("Title: Mirai Skull Wedge Set 48°/52°/56° or 50°/54°/58°") == set()   # 10504295292
    assert D.set_counts("Title: PGM Black Forged Wedge Set 48°-60° Steel Shaft") == set()     # a range, 12178085899
    assert D.set_counts("Title: Majek Women's 3-Piece Wedge Set 52°/56°/60°\n"
                        "Title in Korean: 52-56-60도 여성용 웨지세트") == {"3"}                # a list, not a range
    assert D.set_counts("Title: Heo Seok Pro Wedge Set 48°/52°/56°, Single Length\n"
                        "Title in Korean: 허석프로 웨지 세트(48도,52도,56도) 싱글랭스") == {"3"}  # 12826584649
    assert D.set_counts("Title: Full Choice Wedge Set, 50-70° Gap Sand Lob\n"
                        "Fixed: Color: 52°/56°/60° Set") == {"3"}                             # 12178241251


def test_the_count_phrase_is_the_wedge_profiles_only():
    pkt = {"message": "Title: WENGH Golf Wedge Set 52°/56°/60°", "title": "WENGH Golf Wedge Set 52°/56°/60°",
           "origin": None}
    answer = {"intro": "WENGH Golf Wedge Set 52°/56°/60° is a set of 3 right-handed wedges.",
              "included": ["Wedges: 52°, 56°, 60°"], "highlights": []}
    done = D.settle(answer, D.PROFILES["wedge_set"], pkt)                                         # 13566627679
    assert done["status"] == "ok" and done["fields"]["intro"] == answer["intro"]
    done = D.settle(answer, GOLF, pkt)
    assert done["status"] == "fallback" and "numbers not in the source: 3" in done["dropped"][0]["why"]


def test_a_company_or_a_number_sign_does_not_end_a_sentence():
    """C65: "Detroit Golf Co. Premium ..." was cut after "Co." (13370268119), "No. 1112" after "No." (12748958768)."""
    split = [s for s in D._SENTENCE_RE.split("Detroit Golf Co. Premium Forged Wedge Set is a set of 3 wedges. "
                                             "Geotech No. 1112 is a set. Kirkland Ltd. Wedges. 2 wedges in all.") if s]
    assert split == ["Detroit Golf Co. Premium Forged Wedge Set is a set of 3 wedges.", "Geotech No. 1112 is a set.",
                     "Kirkland Ltd. Wedges.", "2 wedges in all."]


def test_the_stage_asks_at_its_own_effort_with_thinking_on():
    chain = D.build_chain({translate.ANTHROPIC_KEY: "k", translate.OPENAI_KEY: "o"}, {})
    assert [(m.name, m.effort) for m in chain.models] == [(translate.MODEL, "high"), (translate.OPENAI_MODEL, "high")]
    assert chain.models[0].thinking == "adaptive"
    one = D.build_chain({translate.ANTHROPIC_KEY: "k"}, {"DESCRIBE_EFFORT": "medium", "TRANSLATE_PROVIDERS": "anthropic"})
    assert [(m.name, m.effort) for m in one.models] == [(translate.MODEL, "medium")]
    with pytest.raises(translate.TranslateError):
        D.build_chain({}, {})


def test_no_origin_decided_means_no_origin_in_the_text():
    assert D.problems("Made in Japan.", NUMBERS, None) == ["origin: Japan"]
    assert D.problems("Japanese-made irons.", NUMBERS, None) == ["origin: Japan"]
    assert D.problems("Made in the USA.", NUMBERS, "USA") == []
    assert D.problems("Made in U.S.A. Steel shafts.", NUMBERS, "USA") == []


def test_a_market_version_is_not_an_origin():
    assert D.problems("Japan-market model, made in China.", NUMBERS, "China") == []
    assert D.problems("Japan-market model.", NUMBERS, None) == []
    assert D.problems("Japan spec shafts.", NUMBERS, "China") == []
    assert D.problems("Japan-market model, made in Japan.", NUMBERS, "China") == ["origin: Japan"]


def test_a_good_answer_is_rendered_as_it_is():
    done = D.settle(GOOD, GOLF, packet("13627933340"))
    assert done["status"] == "ok" and done["dropped"] == []
    assert done["html"] == (
        "<p>The PRGR Sweep M17 is an 11-club women's set for right-handed golfers. It comes with a caddie bag and a "
        "Boston bag.</p>\n"
        "<h3>What's included</h3>\n"
        "<ul>\n<li>Driver, 11.5°</li>\n<li>2 fairway woods</li>\n<li>Hybrid</li>\n"
        "<li>Irons: #7, #8, #9, PW, AW, SW</li>\n<li>Mallet putter</li>\n<li>Caddie bag and Boston bag</li>\n</ul>\n"
        "<h3>Highlights</h3>\n"
        "<ul>\n<li>The driver does not conform to USGA and R&amp;A rules; for recreational play only.</li>\n"
        "<li>Graphite iron shafts.</li>\n<li>Made in Japan.</li>\n</ul>")


def test_a_bad_highlight_goes_alone():
    answer = {**GOOD, "highlights": GOOD["highlights"] + ["Free shipping and a 3-year warranty."]}
    done = D.settle(answer, GOLF, packet("13627933340"))
    assert done["status"] == "trimmed" and done["fields"]["highlights"] == GOOD["highlights"]
    assert done["dropped"][0]["where"] == "highlights" and "shop talk: shipping" in done["dropped"][0]["why"]


def test_a_bad_item_takes_the_whole_included_list():
    answer = {**GOOD, "included": GOOD["included"] + ["5 wood, 19°"]}        # another listing's club
    done = D.settle(answer, GOLF, packet("13627933340"))
    assert done["fields"]["included"] == [] and "What's included" not in done["html"]
    assert done["fields"]["highlights"] == GOOD["highlights"] and done["status"] == "trimmed"


def test_an_intro_whose_naming_sentence_was_cut_still_names_the_product():
    answer = {**GOOD, "intro": "The PRGR Sweep M17 is a 99-club set. It combines a driver, woods and irons with a "
                               "mallet putter. No bag is included."}
    done = D.settle(answer, GOLF, packet("13627933340"))                 # 9266336330: "It combines ..." came first
    assert done["fields"]["intro"] == ("PRGR Sweep M17 Women's Complete Set 11-Piece with Caddie Bag combines a "
                                       "driver, woods and irons with a mallet putter. No bag is included.")


def test_a_bad_intro_sentence_goes_alone():
    answer = {**GOOD, "intro": GOOD["intro"] + " It ships with a 3-year warranty."}
    done = D.settle(answer, GOLF, packet("13627933340"))
    assert done["fields"]["intro"] == GOOD["intro"] and done["status"] == "trimmed"


@pytest.mark.parametrize("answer", [None, "sorry", [], {}, {"intro": "", "included": "x", "highlights": None},
                                    {"intro": "무료배송 이벤트!", "included": [], "highlights": [], "conflicts": []}])
def test_no_usable_intro_is_the_title_as_one_sentence(answer):
    done = D.settle(answer, GOLF, packet("12434254421"))
    assert done["status"] == "fallback"
    assert done["html"] == "<p>Majesty 2023 Royal Men's Complete Set.</p>"


def test_the_wrong_country_never_reaches_the_page():
    answer = {**GOOD, "intro": "A men's set. Made in the USA.", "highlights": ["Made in USA."], "included": []}
    done = D.settle(answer, GOLF, packet("7595182520"))                   # origin: do not state
    assert done["fields"] == {"intro": "A men's set.", "included": [], "highlights": []}


def test_lists_and_length_are_capped():
    answer = {"intro": "A set. " + "It is light. " * 60, "included": [f"Item {c}" for c in "abcdefghij"],
              "highlights": ["Light.", "x" * 230, "Stable.", "Soft.", "Easy.", "Plain."], "conflicts": []}
    done = D.settle(answer, GOLF, packet("13627933340"))
    f = done["fields"]
    assert len(f["intro"]) <= D.INTRO_MAX and f["intro"].startswith("A set. It is light.")
    assert len(f["included"]) == 10 and f["highlights"] == ["Light.", "Stable.", "Soft.", "Easy."]
    why = [w for d in done["dropped"] for w in d["why"]]
    assert "too long" in why and "too many" in why and "intro too long" in why and done["status"] == "trimmed"


def test_a_list_of_the_box_over_its_cap_is_not_shown_in_part():
    answer = {**GOOD, "included": [f"Club {c}" for c in "abcdefghijklmn"]}     # 14 items: the last would be the bag
    done = D.settle(answer, GOLF, packet("13627933340"))
    assert done["fields"]["included"] == [] and done["status"] == "trimmed"


def test_an_intro_sentence_that_does_not_fit_is_reported():
    long = "It has a driver, woods, a hybrid, irons and a putter, " + "and more clubs, " * 14 + "all with covers."
    answer = {**GOOD, "intro": f"A women's set. {long} {long} No putter is included."}
    done = D.settle(answer, GOLF, packet("13627933340"))
    assert done["status"] == "trimmed" and len(done["fields"]["intro"]) <= D.INTRO_MAX
    assert any(d["why"] == ["intro too long"] for d in done["dropped"])


def test_the_whole_text_stays_under_the_cap():
    answer = {"intro": "A set.", "included": ["i" * 150] * 8, "highlights": ["h" * 150] * 4, "conflicts": []}
    f = D.settle(answer, GOLF, packet("13627933340"))["fields"]
    assert D._size(f, ["included", "highlights"]) <= D.TOTAL_MAX            # the last highlights go first
    assert len(f["highlights"]) == 1 and len(f["included"]) == 8


def test_text_is_escaped_and_a_profile_without_a_list_does_not_render_it():
    fields = {"intro": "Fit for <everyone> & more.", "highlights": ["USGA & R&A"], "included": ["Driver"]}
    assert D.render(fields, D.PROFILES["default"]) == (
        "<p>Fit for &lt;everyone&gt; &amp; more.</p>\n<h3>Highlights</h3>\n<ul>\n<li>USGA &amp; R&amp;A</li>\n</ul>")


def test_conflicts_go_to_the_row_not_to_the_page():
    done = D.settle({**GOOD, "conflicts": ["Title says 11 clubs, the row says 10."]}, GOLF, packet("13627933340"))
    assert done["conflicts"] == ["Title says 11 clubs, the row says 10."] and "row says" not in done["html"]


# ---- the request --------------------------------------------------------------------------------------------------

def test_one_request_with_the_profiles_schema():
    model, usage = Fake([GOOD]), {}
    answer, by = D.ask(model, "SYS", "MSG", D.schema(GOLF), usage)
    assert answer == GOOD and by == "fake" and usage == {"fake": {"input": 100, "output": 50}}
    assert model.calls == [{"system": "SYS", "messages": [{"role": "user", "content": "MSG"}],
                            "schema": D.schema(GOLF)}]


def test_a_provider_that_is_down_is_skipped_and_rested():
    a, b = Fake([translate.ProviderDown("529")], "a"), Fake([GOOD], "b")
    chain = translate.Chain([a, b], clock=lambda: 0.0)
    assert D.ask(chain, "S", "M", {}, {}) == (GOOD, "b")
    assert [m.name for m in chain.available()] == ["b"]


def test_nobody_answering_is_no_provider():
    chain = translate.Chain([Fake([translate.ProviderDown("x")], "a"), Fake([translate.ProviderDown("y")], "b")])
    with pytest.raises(D.NoProvider):
        D.ask(chain, "S", "M", {}, {})


@pytest.mark.parametrize("reply", [translate.Reply(None, "", "refusal", {}), translate.Reply(None, "{", "max_tokens", {}),
                                   translate.Reply(None, "not json", "end_turn", {})])
def test_a_refusal_a_cut_answer_or_broken_json_is_no_answer_and_no_second_request(reply):
    model = Fake([reply])
    assert D.ask(model, "S", "M", {}, {}) == (None, "fake")
    assert len(model.calls) == 1


# ---- the shop -----------------------------------------------------------------------------------------------------

PIDS = ("13627933340", "12434254421")


@pytest.fixture
def shop(tmp_path, monkeypatch):
    monkeypatch.setattr(PB, "vendor_spellings", lambda store, **kw: {})
    d = tmp_path / "fairwardgolf"
    (d / "prepared").mkdir(parents=True)
    (d / "translation").mkdir()
    prepared, translated = [], []
    for pid in PIDS:
        fx = load(pid)
        rel = f"translation/{pid}/description_images.ko.json"
        fx["prepared"]["product"]["description_images_text"] = {"state": "to_translate", "ko": rel}
        (d / rel).parent.mkdir(parents=True)
        (d / rel).write_text(json.dumps({"blocks": fx["blocks"]}, ensure_ascii=False))
        prepared.append(fx["prepared"])
        translated.append(fx["translated"])
    (d / "prepared/products.jsonl").write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in prepared))
    (d / "translation/translated.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n"
                                                              for t in translated))
    return str(tmp_path), [p["key"] for p in prepared]


THIN = {"intro": "A men's right-handed set from the Majesty Royal line with 11 clubs. No bag is included.",
        "included": [], "highlights": ["Made in Japan."], "conflicts": []}


def test_each_product_is_asked_once_and_kept(shop):
    root, keys = shop
    model = Fake([THIN, GOOD])                                           # sorted by key: 12434254421 first
    r = D.run("fairwardgolf", model, root)
    assert [x["status"] for x in r["rows"]] == ["ok", "ok"] and len(model.calls) == 2
    row = D.load_store(os.path.join(root, "fairwardgolf"))[keys[0]]
    assert row["html"].startswith("<p>The PRGR Sweep M17") and row["by"] == "fake" and row["origin"] == "Japan"
    assert row["generated"] == "model" and row["profile"] == "golf_set" and row["left_out"] == {}
    assert "golf club sets" in model.calls[0]["system"] and model.calls[0]["schema"] == D.schema(GOLF)
    again = D.run("fairwardgolf", Fake([]), root)                        # a model that would fail if asked
    assert again["rows"] == [] and again["stale"] == [] and "0 described" in again["report"][0]


def test_only_one_product_and_a_limit(shop):
    root, keys = shop
    model = Fake([GOOD])
    assert [x["key"] for x in D.run("fairwardgolf", model, root, only=keys[0])["rows"]] == [keys[0]]
    r = D.run("fairwardgolf", Fake([]), root, limit=0)
    assert r["rows"] == [] and r["waiting"] == [keys[1]]


def test_without_a_model_nothing_is_asked_or_written(shop):
    root, keys = shop
    r = D.run("fairwardgolf", None, root)
    assert sorted(r["waiting"]) == sorted(keys) and D.load_store(os.path.join(root, "fairwardgolf")) == {}


def test_a_changed_source_is_reported_stale_and_kept_until_forced(shop):
    root, keys = shop
    D.run("fairwardgolf", Fake([THIN, GOOD]), root)
    path = os.path.join(root, "fairwardgolf", "prepared", "products.jsonl")
    rows = [json.loads(x) for x in open(path, encoding="utf-8")]
    for p in rows:
        if p["key"] == keys[0]:
            p["product"]["description_ko"] = "새로운 설명입니다"
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in rows))
    r = D.run("fairwardgolf", Fake([]), root)
    assert r["stale"] == [keys[0]] and r["rows"] == []
    forced = D.run("fairwardgolf", Fake([GOOD]), root, only=keys[0], force=True)
    assert forced["rows"][0]["key"] == keys[0] and D.run("fairwardgolf", Fake([]), root)["stale"] == []


def test_products_already_in_the_shop_are_left_alone_unless_asked(shop):
    root, keys = shop
    ledger = os.path.join(root, "fairwardgolf", "publish", "published.jsonl")
    os.makedirs(os.path.dirname(ledger))
    with open(ledger, "w", encoding="utf-8") as f:
        f.write(json.dumps({"key": keys[0], "status": "published", "digest": "x"}) + "\n")
    model = Fake([THIN, GOOD])
    assert [x["key"] for x in D.run("fairwardgolf", model, root)["rows"]] == [keys[1]]
    assert [x["key"] for x in D.run("fairwardgolf", model, root, published=True)["rows"]] == [keys[0]]


def test_no_provider_stops_the_run_and_writes_nothing(shop):
    root, _ = shop
    with pytest.raises(D.NoProvider):
        D.run("fairwardgolf", translate.Chain([Fake([translate.ProviderDown("x")])]), root)
    assert D.load_store(os.path.join(root, "fairwardgolf")) == {}


def test_an_unusable_answer_still_gives_a_description(shop):
    root, keys = shop
    r = D.run("fairwardgolf", Fake([translate.Reply(None, "", "refusal", {})]), root, only=keys[1])
    row = r["rows"][0]
    assert row["status"] == "fallback" and row["html"] == "<p>Majesty 2023 Royal Men's Complete Set.</p>"
    assert "fallback" in r["report"][1] and "no usable answer" in r["report"][1]


def test_a_job_s_one_product_run_leaves_the_shops_report_alone(shop):
    root, keys = shop
    D.run("fairwardgolf", Fake([THIN]), root, limit=1)
    report = os.path.join(root, "fairwardgolf", "translation", D.REPORT)
    before = open(report, encoding="utf-8").read()
    D.run("fairwardgolf", Fake([GOOD]), root, only=keys[0])
    assert open(report, encoding="utf-8").read() == before


def test_the_cli_refuses_a_key_the_shop_does_not_have(shop, capsys):
    root, _ = shop
    with pytest.raises(SystemExit) as e:
        D.main(["fairwardgolf", "--shops-root", root, "--only", "fairwardgolf:naver:1:13627933340", "--offline"])
    assert e.value.code == 2 and "no such product key" in capsys.readouterr().err
    with pytest.raises(SystemExit) as e:                    # a product id the shop has not (shop_view.resolve)
        D.main(["fairwardgolf", "--shops-root", root, "--only", "999", "--offline"])
    assert e.value.code == 2 and "999: no product of fairwardgolf matches" in capsys.readouterr().err


def test_the_cli_takes_a_product_id_for_only(shop, capsys):
    root, keys = shop
    assert D.main(["fairwardgolf", "--shops-root", root, "--only", keys[0].split(":")[-1], "--offline"]) == 0
    assert "waiting 1" in capsys.readouterr().out


def test_a_torn_last_line_of_the_store_is_ignored(shop):
    root, keys = shop
    D.run("fairwardgolf", Fake([GOOD]), root, only=keys[0])
    with open(os.path.join(root, "fairwardgolf", "translation", D.STORE), "a", encoding="utf-8") as f:
        f.write('{"key": "x", "html": ')
    assert list(D.load_store(os.path.join(root, "fairwardgolf"))) == [keys[0]]


# ---- the way into publication -------------------------------------------------------------------------------------

def test_the_digest_changes_only_for_a_product_that_has_a_description():
    from test_publish import _product
    prepared, translated, placement = _product()
    plain = PB.inputs_digest(prepared, translated, placement, "fairwardgolf", [])
    assert plain == sp.digest({"prepared": prepared, "en": translated.get("en"), "placement": placement,
                               "pricing": policy("fairwardgolf").describe(), "format": PB.FORMAT,
                               "payload": sp.VERSION, "gallery": []})       # as before describe.py: no new key
    assert PB.inputs_digest(prepared, translated, placement, "fairwardgolf", [], "") == plain
    assert PB.inputs_digest(prepared, translated, placement, "fairwardgolf", [], None) == plain
    assert PB.inputs_digest(prepared, translated, placement, "fairwardgolf", [], "<p>A set.</p>") != plain


def test_the_payload_body_is_the_description():
    from test_publish import _product
    prepared, translated, placement = _product()
    args = (prepared, translated, placement, policy("fairwardgolf"), "gid://shopify/Location/1", [])
    assert sp.product_input(*args)["descriptionHtml"] == ""
    assert sp.product_input(*args, description_html="<p>A set.</p>")["descriptionHtml"] == "<p>A set.</p>"


def test_publish_sends_the_stored_description_and_a_new_one_sends_the_product_again(tmp_path):
    from test_publish import KEY, _shop
    shop = _shop(tmp_path)
    products, files = FakeProducts(), FakeFiles()
    PB.publish_one(shop, KEY, products, files, IDS)
    assert products.sent[0][0]["descriptionHtml"] == ""
    assert PB.publish_one(shop, KEY, products, files, IDS)["status"] == "skipped"
    with open(os.path.join(shop.dir, "translation", D.STORE), "w", encoding="utf-8") as f:
        f.write(json.dumps({"key": KEY, "html": "<p>A set.</p>"}) + "\n")
    assert PB.publish_one(shop, KEY, products, files, IDS)["status"] == "published"
    assert products.sent[1][0]["descriptionHtml"] == "<p>A set.</p>"
    assert PB.publish_one(shop, KEY, products, files, IDS)["status"] == "skipped"


def test_packet_carries_the_owners_spec_row():
    """2026-11-18, LABOUM 12748958315: the golfup template's 성별 남성용 put "Gender: Men's" into the packet beside a
    Women's title. After the owner's row (run_transform.apply_specs_by_owner, then translate --offline: 여성용 is in
    the spec_value dictionary) the packet says Women's; the other rows stay in their order."""
    import run_transform
    from transform import prepare
    fx = os.path.join(os.path.dirname(FIXTURES), "collected", "12748958315.json")
    with open(fx, encoding="utf-8") as f:
        line = json.load(f)
    with open(os.path.join(os.path.dirname(FIXTURES), "description_images", "12748958315.json"), encoding="utf-8") as f:
        sidecar = json.load(f)
    p = prepare(line, run_transform.rules_for("fairwardgolf"), "fixtures", 1, sidecar)
    english = {("spec_label", "성별"): "Gender", ("spec_value", "남성용"): "Men's", ("spec_value", "여성용"): "Women's"}

    def specs_block(prepared):
        en = {t["id"]: english.get((t["kind"], t["ko"]), t["ko"]) for t in prepared["texts"]}
        m = D.packet(prepared, {"key": prepared["key"], "status": "translated", "en": en}, [], None,
                     "Fairward Golf")["message"]
        block = m.split("# Specifications (rows typed by the seller)\n", 1)[1].split("\n\n", 1)[0]
        return block.split("\n")

    before = specs_block(p)
    assert "Gender: Men's" in before
    run_transform.apply_specs_by_owner([p], {p["key"]: {"성별": "여성용"}}, {p["key"]: line})
    after = specs_block(p)
    assert "Gender: Women's" in after and "Gender: Men's" not in after
    assert [x for x in after if not x.startswith("Gender")] == [x for x in before if not x.startswith("Gender")]
    assert len(after) == len(before)


# ---- the packet's parts (2026-11-19): why a description went stale -------------------------------------------------

# the hash of the whole message as describe.py computed it before the parts existed: a row written then is not stale
SHA_BEFORE_PARTS = {"13627933340": "c565ddf7e52cfe1bd8916a137731009b49cd698e7ac3bf67813f969060ca3aef",
                    "7595182520": "e9875750f3900c615a5296d6928c9996266069efe6e4ccd05393a100d5263026"}


def test_the_parts_leave_the_message_and_its_hash_as_they_were():
    for pid, sha in SHA_BEFORE_PARTS.items():
        fx = load(pid)
        p = packet(pid)
        assert D.source_sha256(fx["prepared"], fx["translated"], fx["blocks"], None, "Fairward Golf") == sha
        lines = p["message"].split("\n")
        for name, text in p["parts"].items():              # each part is lines of the message, none empty
            assert text and all(x in lines for x in text.split("\n")), (pid, name)
    assert set(packet("13627933340")["parts"]) == {"title", "brand", "sold", "origin", "specs", "images_text",
                                                   "image_tables"}
    assert "gifts" not in packet("8974646004")["parts"] and "seller_text" in packet("8974646004")["parts"]
    parts = packet("13627933340")["parts"]                  # each line in its own part, pinned on one fixture
    assert parts["title"].split("\n") == [
        "Title: PRGR Sweep M17 Women's Complete Set 11-Piece with Caddie Bag",
        "Title in Korean: PRGR 스위프 SWEEP M17 여성 풀세트 11PC 백세트포함 피알지알 한국프로기아"]
    assert parts["brand"] == "Brand: PRGR" and parts["origin"] == "Origin: made in Japan"
    assert "Driver Loft: 11.5°" in parts["specs"].split("\n")
    assert all("Driver Loft" not in v for k, v in parts.items() if k != "specs")
    assert parts["image_tables"].startswith("PRGR | M-17") and "PRGR | M-17" not in parts["images_text"]


def test_a_new_row_carries_the_hash_of_each_part(shop):
    root, keys = shop
    D.run("fairwardgolf", Fake([THIN, GOOD]), root)
    shop_dir = os.path.join(root, "fairwardgolf")
    for key in keys:
        row = D.load_store(shop_dir)[key]
        p = D._jsonl(os.path.join(shop_dir, "prepared", "products.jsonl"))[key]
        t = D._jsonl(os.path.join(shop_dir, "translation", "translated.jsonl"))[key]
        pkt = D.packet(p, t, D.load_blocks(shop_dir, p["product"]), {}, "Fairward Golf")
        assert row["parts"] == D.part_hashes(pkt) and set(row["parts"]) == set(pkt["parts"])
        assert row["source_sha256"] == hashlib.sha256(pkt["message"].encode()).hexdigest() == D.message_sha256(pkt)


# ---- women's knit cardigans (knit_cardigan, the owner 2026-11-19) -----------------------------------------------

KNIT = D.PROFILES["knit_cardigan"]


def knit_packet():
    """A golf fixture dressed as a knit cardigan of 50002797: its fibre rows in the notice (transform.composition_rows)."""
    fx = load("7595182520")
    fx["prepared"]["source"]["category_id"] = "50002797"
    fx["prepared"]["product"]["composition_ko"] = [
        {"label_ko": "섬유의 조성 또는 혼용률", "value_ko": "아크릴 50%, 울 30%, 나일론 20%", "source": "notice"},
        {"label_ko": "소재", "value_ko": "울혼방", "source": "spec"}]
    return D.packet(fx["prepared"], fx["translated"], fx["blocks"], None, "Fairward Golf")


def test_the_knit_profile_has_materials_and_highlights_and_its_brief():
    assert D.profile_of("50002797")[0] == "knit_cardigan"
    assert D.schema(KNIT)["required"] == ["conflicts", "intro", "materials", "highlights"]
    brief = D.system_prompt("knit_cardigan")
    assert "Never state a size" in brief and "Imported." in brief and "혼용률" in brief


def test_the_windbreaker_profile_is_the_knits_lists_with_its_own_brief():
    """50002798 (2026-11-20): materials and highlights, never a size, "Imported."; its brief says jacket, never jumper."""
    name, prof = D.profile_of("50002798")
    assert name == "windbreaker" and {k: v for k, v in prof.items() if k != "categories"} == {
        k: v for k, v in KNIT.items() if k != "categories"}
    assert D.profile_of("50002799")[0] == "windbreaker"                     # 재킷, the same section (2026-11-21)
    brief = D.system_prompt("windbreaker")
    assert "Never state a size" in brief and "Imported." in brief and "never \"jumper\"" in brief


def test_the_notices_fibre_rows_reach_the_packet_and_their_numbers_are_allowed():
    pkt = knit_packet()
    assert "# Fiber content (Korean, the product notice's rows)\n섬유의 조성 또는 혼용률: 아크릴 50%, 울 30%, 나일론 20%" \
        in pkt["message"] and "울혼방" not in pkt["parts"]["composition"]    # a spec row is among the specs already
    answer = {"intro": "A women's knit cardigan for golf.", "conflicts": [],
              "materials": ["50% acrylic, 30% wool, 20% nylon", "Imported."], "highlights": ["Full zip"]}
    done = D.settle(answer, KNIT, pkt)
    assert done["fields"]["materials"] == ["50% acrylic, 30% wool, 20% nylon", "Imported."]
    assert "<h3>Materials &amp; care</h3>" in done["html"]


@pytest.mark.parametrize("text", ["Chest 52 cm, length 60 cm.", "Available in size 66.", "Sizes S to XL.",
                                  "One size fits most.", "Fits 55 (S) to 77 (L).", "Length 24 in."])
def test_a_size_or_a_measurement_never_reaches_a_knits_page(text):
    pkt = knit_packet()
    pkt = {**pkt, "message": pkt["message"] + "\n52 60 66 55 77 24"}       # numbers given: the measure rule alone
    answer = {"intro": "A women's knit cardigan.", "conflicts": [], "materials": [], "highlights": [text, "Full zip"]}
    done = D.settle(answer, KNIT, pkt)
    assert done["fields"]["highlights"] == ["Full zip"]
    assert any(d["why"][0].startswith("a size or a measurement") for d in done["dropped"])


@pytest.mark.parametrize("text", ["Choice of colors and sizes.", "Available in several sizes.",
                                  "A 2 in 1 layering piece.", "Fits true to size."])
def test_a_word_about_sizes_is_no_size(text):
    """The knit brief asks for "Choice of colors and sizes"; the measure rule cuts a size, not the word (2026-11-19)."""
    answer = {"intro": "A women's knit cardigan.", "conflicts": [], "materials": [], "highlights": [text, "Full zip"]}
    done = D.settle(answer, KNIT, knit_packet())
    assert done["fields"]["highlights"] == [text, "Full zip"], done["dropped"]


def test_the_clubs_profiles_keep_their_sizes():
    pkt = packet("13627933340")
    done = D.settle({**GOOD, "highlights": ["Driver, 11.5°"]}, GOLF, pkt)
    assert done["fields"]["highlights"] == ["Driver, 11.5°"]


@pytest.mark.parametrize("row, country", [
    ("국산", "Korea"), ("국내산", "Korea"), ("국내생산", "Korea"), ("중국산", "China"), ("대한민국", "Korea"),
])
def test_domestic_is_korea(row, country):
    """The owner, 2026-11-19: "국산" (domestic) is Made in Korea; 7 knits and 99 clubs lost the origin line to it."""
    assert D.origin(row, []) == (country, None)


@pytest.mark.parametrize("text", ["외국산", "수입국산 원단"])
def test_foreign_words_are_no_country(text):
    assert D._countries(text) == set()


@pytest.mark.parametrize("row, answer", [
    ("국산원단 수입완제품", (None, "origin not stated (hedged)")), ("국산원단 사용", (None, "origin not stated (hedged)")),
    ("원산지 / 국산", ("Korea", None)), ("(국산)", ("Korea", None)), ("국내제조", ("Korea", None)),
])
def test_domestic_fabric_is_no_origin(row, answer):
    """The 2026-11-19 review: Korean fabric of an imported garment is no "Made in Korea"."""
    assert D.origin(row, []) == answer


def test_the_long_sleeve_top_profile_is_the_knits_lists_with_its_own_brief():
    """50002796 (2026-11-21): materials and highlights, never a size, "Imported."."""
    name, prof = D.profile_of("50002796")
    assert name == "long_sleeve_top" and {k: v for k, v in prof.items() if k != "categories"} == {
        k: v for k, v in KNIT.items() if k != "categories"}
    brief = D.system_prompt("long_sleeve_top")
    assert "Never state a size" in brief and "Imported." in brief and "base layer" in brief


# ---- the stand-bag 100 review, 2026-11-27 -------------------------------------------------------------------------

@pytest.mark.parametrize("row", ["일본 외 제 3국", "미국외제3국", "일본 외 제3국", "미국산 외", "중국 외"])
def test_a_third_country_with_its_spaces_is_a_hedge(row):
    """10150247633 (MARK&LONA, "일본 외 제 3국") said "Made in Japan"."""
    got, note = D.origin(row, [])
    assert got is None and "hedged" in note


def test_a_country_and_its_outer_shell_is_no_hedge():
    assert D.origin("일본산", ["제조국: 일본 외피: 나일론"]) == ("Japan", None)


def test_a_purchase_agency_row_names_no_country():
    """9423158191 (Nike, the notice's 제조국 "미국구매대행"): bought in the USA, not made there."""
    assert D.origin("미국구매대행", []) == (None, "origin not stated (agency row)")
    assert D.origin("미국 구매대행", ["제조국: 베트남"]) == ("Vietnam", None)


def test_an_agency_products_row_needs_a_made_in_line():
    """9423158191, 13488140075, 13454840028 (purchase_agency): the row's country alone is where it was bought."""
    assert D.origin("일본산", [], agency=True) == (None, "origin not stated (agency row)")
    assert D.origin("일본산", ["좋은 가방입니다"], agency=True) == (None, "origin not stated (agency row)")
    assert D.origin("일본산", ["제조국 : 일본"], agency=True) == ("Japan", None)
    assert D.origin("일본산", ["Made in CHINA"], agency=True)[0] is None
    assert D.origin("일본산", []) == ("Japan", None)                    # no agency: the row as before


def test_the_agency_note_reaches_origin_in_the_stand_bag_profile_only():
    fx = load("13627933340")
    notes = [*(fx["prepared"].get("notes") or []), {"code": "purchase_agency"}]
    clubs = {**fx["prepared"], "notes": notes}
    prepared = {**clubs, "source": {**(fx["prepared"].get("source") or {}), "category_id": "50002791"}}
    plain = D.packet(fx["prepared"], fx["translated"], fx["blocks"], None, "Fairward Golf")
    got = D.packet(prepared, fx["translated"], fx["blocks"], None, "Fairward Golf")
    assert plain["origin"] == "Japan" and got["origin"] == "Japan"      # its texts say "Made in JAPAN"
    fx["prepared"]["product"]["description_ko"] = ""
    got = D.packet(prepared, fx["translated"], [], None, "Fairward Golf")
    assert got["origin"] is None and got["origin_note"] == "origin not stated (agency row)"
    assert D.packet(clubs, fx["translated"], [], None, "Fairward Golf")["origin"] == "Japan"   # golf sets: as before


@pytest.mark.parametrize("text", ["상품은 PXG 공식 수입사를 통해 입고된 정품 제품입니다.", "정식 병행수입한 정품입니다", "정식 수입 제품"])
def test_a_domestic_row_beside_an_import_is_a_conflict(text):
    """12134447554 (PXG, 국산 row, "공식 수입사를 통해 입고")."""
    got, note = D.origin("국산", [text])
    assert got is None and "sources disagree" in note


@pytest.mark.parametrize("text", ["병행수입이 아닌 아디다스 코리아 상품입니다", "병행수입품이 / 아닙니다", "정식 수입되지 않은 제품의 경우",
                                  "병행수입은공식 수입상을 통하지 않는"])
def test_a_domestic_row_beside_a_denied_import_stays_korea(text):
    """10715964203 ("병행수입이 아닌 아디다스 코리아 상품"): a denial is no import."""
    assert D.origin("국산", [text]) == ("Korea", None)


@pytest.mark.parametrize("text", ["수입원단 사용", "국내 생산 제품입니다", "이태리 수입 냉감소재를 사용", "수입자명:(주)형지글로벌",
                                  "제조원(수입원) / 바른골프", "수입품의 경우 주문일로 부터 3주"])
def test_a_domestic_row_beside_imported_fabric_stays_korea(text):
    assert D.origin("국산", [text]) == ("Korea", None)


def test_an_ocr_o_for_a_zero_is_a_given_number():
    """5047779360: "1oo%" in the images' text; "100% polyester" was cut."""
    numbers = D.allowed_numbers("겉감: 폴리에스터 1oo%\n무게 2.o5kg 1O0 %")
    assert {"100", "2.05"} <= numbers
    assert D.problems("Polyester 100%.", numbers, None) == []
    assert D.allowed_numbers("10oz") == {"10"}                        # a unit after the digits is no zero
    assert D._ocr_zeros("10oz") == "10oz"


def _with_fact(fx, category, value):
    p = json.loads(json.dumps(fx["prepared"]))
    p["source"] = {**(p.get("source") or {}), "category_id": category}
    p["product"]["facts"] = [{"label_ko": "사이즈", "value_ko": value}]
    return D.packet(p, fx["translated"], fx["blocks"], None, "Fairward Golf")["message"]


@pytest.mark.parametrize("value", ["F", "FREE", "프리", "프리사이즈"])
def test_a_free_size_fact_is_noise_for_a_bag(value):
    """13767342130 (ANEW): "Size: F." was the only highlight."""
    fx = load("13627933340")
    m = _with_fact(fx, "50002791", value)
    assert "Fixed:" not in m and "One configuration, as the title says." in m


def test_a_garment_keeps_its_free_size_and_a_bag_its_real_size():
    fx = load("13627933340")
    assert "Fixed:" in _with_fact(fx, "50002796", "F")                  # long-sleeve tops: apparel
    assert "Fixed:" in _with_fact(fx, "50002791", "9형")


def test_the_stand_bag_brief_names_the_legs_the_top_and_the_frame():
    brief = D.system_prompt("stand_bag")
    assert "스탠드, 다리, 레그, stand" in brief and "a ticked feature row" in brief
    assert '"9-inch top", never "9-type"' in brief and "47인치" in brief
    assert "steel frame, never \"iron\"" in brief


# ---- the travel-cover pilot of 30, 2026-11-28 ----------------------------------------------------------------------

def test_a_row_of_another_country_leaves_the_origin_to_the_texts():
    """10194285148: 원산지 "기타국가", the images' "제조국 / 중국"; the description said "Imported."."""
    assert D.origin("기타국가", ["소재 / 겉감-폴리에스터 100%\n제조국 / 중국"]) == ("China", None)
    assert D.origin("기타", ["제조국 : 중국"]) == ("China", None)
    assert D.origin("기타국가", []) == (None, "origin not stated (hedged)")          # as before: nobody names one
    assert D.origin("기타국가", ["제조국 / 중국", "Made in VIETNAM"])[0] is None      # the texts still must agree
    assert D.origin("기타 아시아", [])[1] == "origin not stated (hedged)"             # a row with more: as before


# 6807596609 (로마지 PVC cover): the cover's own card and a paid add-on's (a carrier strap) on one page
_COVER_CARD = "제품정보\n사이즈 / 스탠드백,캐디백,투어백 사용 가능\n소재 / 고급PVC\n색상 / 시스루 블랙(블랙/화이트)\n제조국 / 중국 OEM\n제조자 / 로마지"
_STRAP_CARD = "폭50mm\n길이2.5m\n제품명 / 캐리어스트랩 / 제조국 / 대한민국\n소재 / 폴리에스터(70%)/폴리프로필렌(30%)"
_COVER_TITLE = "[로마지] 시스루 블랙 PVC 투명 여행용 골프 캐디백 항공커버 트래블커버"


def test_a_paid_add_ons_card_is_another_item():
    assert D._another_item(_STRAP_CARD, _COVER_TITLE)
    assert not D._another_item(_COVER_CARD, _COVER_TITLE)                        # no 제품명: the page's own
    assert not D._another_item("제품명 / 골프 항공커버\n제조국 / 중국", _COVER_TITLE)   # a word of the title


def test_a_card_name_is_read_unspaced_and_without_the_brand():
    """The review of the first round (2026-11-28): the OCR's names are unspaced compounds and share descriptors."""
    luce = "루체골프 경량 항공커버 트래블 골프백카바"                                   # 4729754555, its own card
    assert not D._another_item("제품명 / 루체골프오프형항공커버\n제조국 / 중국", luce, "루체골프")
    assert not D._another_item("제품명 / 루체골프오프형항공커버\n제조국 / 중국", luce)  # "항공커버" inside it
    assert not D._another_item("시스루블랙 후드커버\n제품명 / 시스루블랙 후드커버 소재:고급PVC 무게:580g",
                               _COVER_TITLE, "로마지")                                # 6807596609, the cover
    assert not D._another_item("Package Size : 약 35 x 25 x 5cm\n상품명 / 사이즈/무게 / 색상",
                               "테크스킨 경량 트레블 골프백 항공커버 네온오렌지", "테크스킨")  # 12736316938: a header row
    assert D._another_item("제품명 / 남녀공용 원케이 기내용 호텔용 여행용 슬리퍼", _COVER_TITLE, "로마지")  # "여행용" only
    assert D._another_item("제품명 / 캐리어스트랩 / 제조국 / 대한민국",
                           "[로마지] 바퀴 캐리어 항공커버", "로마지")                       # "캐리어" proves nothing
    assert D._another_item("제품명 / 세븐힐스손등토시(오른손착용)1ea",                   # 5062407972: the same brand's
                           "세븐힐스 에어커버 항공커버 골프채보호 골프여행 헤드보호", "세븐힐스")  # glove


def _cover(fx, notes, category="50002793"):
    p = json.loads(json.dumps(fx["prepared"]))
    p["source"] = {**(p.get("source") or {}), "category_id": category}
    p["notes"] = [{"code": c} for c in notes]
    p["product"].update(title_ko=_COVER_TITLE, description_ko="",
                        specs=[{"label_ko": "원산지", "value_ko": "중국산"}])
    blocks = [{"id": "b33", "kind": "text", "image": 3, "text": _STRAP_CARD},
              {"id": "b46", "kind": "text", "image": 5, "text": _COVER_CARD}]
    return D.packet(p, fx["translated"], blocks, None, "Fairward Golf")


def test_a_paid_add_ons_card_sets_no_origin_of_a_travel_cover():
    """6807596609: 원산지 중국산, "sources disagree: row: China; text: China, Korea" from the strap's 제조국."""
    fx = load("13627933340")
    got = _cover(fx, ["paid_addons_left_out"])
    assert (got["origin"], got["origin_note"]) == ("China", None)
    assert "Origin: made in China" in got["message"]
    assert _cover(fx, [])["origin"] is None                                    # no add-ons left out: as before
    assert _cover(fx, ["paid_addons_left_out"], "50002788")["origin"] is None  # golf sets: their club cards count


def test_a_country_word_in_the_titles_name_is_no_origin():
    """10655682668 (VOLVIK Marvel Captain America): both intro sentences cut as "origin: USA"; 11178849743 (VOLVIK
    Korea National Team Edition) lost its first sentence to "origin: Korea"."""
    names = D.title_names("VOLVIK Marvel Captain America Travel Cover")
    assert "Captain America" in names
    assert D.problems("It comes in Iron Man and Captain America designs.", NUMBERS, "China", None, names) == []
    assert D.problems("It comes in Iron Man and Captain America designs.", NUMBERS, "China") == ["origin: USA"]
    assert D.problems("An American-made cover.", NUMBERS, "China", None, names) == ["origin: USA"]
    assert D.problems("Made in America.", NUMBERS, "China", None, names) == ["origin: America"]
    korea = D.title_names("VOLVIK Korea National Team Edition Golf Travel Cover")
    assert D.problems("The VOLVIK Korea National Team Edition Golf Travel Cover carries a golf bag and clubs on a "
                      "trip.", NUMBERS, "China", None, korea) == []
    assert D.problems("A Korean-made cover.", NUMBERS, "China", None, korea) == ["origin: Korea"]
    assert D.title_names("Forged Irons Made in Japan") == []                    # a made-in claim is never a name


def test_a_market_or_origin_claim_in_the_title_is_no_name():
    """The first round took any capitalised neighbour (the review, 2026-11-28; the sweep of the shop's 4500 English
    titles kept only the three names below)."""
    for title in ("Majesty Prestigio 14 Men's Complete Set 2026 10 pcs Driver Woods 8 Irons Japan Import",   # 13834776972
                  "Honma Beres Aizu 3-Star Women's 7-Piece Iron Set Japan Model",                          # 10477725861
                  "Callaway Warbird Men's Complete Golf Club Set 10 Pcs with Caddie Bag Japan Model",      # 12958742121
                  "Callaway Reva Women's Complete Golf Set 9 Pcs with Caddie Bag, Japan Spec",             # 6763944638
                  "Chinese Brand Kids Junior Golf Putter for Elementary and Middle School Students",       # 8742181933
                  "Japan Iron Men's Golf Club Set 8 Clubs Pearl White",                                    # 13830323898
                  "Pron Japan Pro-Knees Men's Wedge Set, Conforming",                                      # 13367566438
                  "Bridgestone Golf Japan B-Jr 2024 Type 150 Kids' Junior Golf Club Set Ages 11-14 White"):  # 11809776926
        assert D.title_names(title) == [], title
    names = D.title_names("Majesty Prestigio 14 Men's Complete Set 2026 10 pcs Driver Woods 8 Irons Japan Import")
    assert D.problems("The 8 irons are a Japan model.", NUMBERS, "China", None, names) == ["origin: Japan"]
    assert D.title_names("VOLVIK Marvel Captain America Travel Cover") == ["Captain America"]       # 10655682668
    assert D.title_names("VOLVIK Korea National Team Edition Golf Travel Cover") == ["Korea National Team"]
    assert D.title_names("Cleveland Golf T Frame USA 70 Putter, Right-Handed, 35 Inches") == ["Frame USA 70"]
    assert D.title_names("Team USA Golf Travel Cover") == ["Team USA"]


def test_a_title_name_survives_settle():
    fx = load("13627933340")
    pkt = {**D.packet(fx["prepared"], fx["translated"], fx["blocks"], None, "Fairward Golf"),
           "title": "VOLVIK Marvel Captain America Travel Cover", "origin": "China"}
    done = D.settle({"conflicts": [], "intro": "It comes in Iron Man and Captain America designs.",
                     "materials": [], "highlights": []}, D.PROFILES["travel_cover"], pkt)
    assert done["fields"]["intro"] == "It comes in Iron Man and Captain America designs." and done["dropped"] == []


def test_the_travel_cover_brief_settles_its_disagreements():
    """The pilot of 30: material dropped on a disagreement (7271544323, 11178849743, 10949776892, 11090398440), the
    size-and-weight item lost, colours in the highlights (9440018045, 10337628864), 수납 일체형 as "built-in storage"
    (8644736263)."""
    brief = D.system_prompt("travel_cover")
    assert "Sources that name different materials are no reason to leave the material out" in brief
    assert "Sources that differ on the size or the weight never drop the item" in brief
    assert "Never spend a highlight on the colours" in brief
    assert '"folds into its own built-in pouch", never "built-in storage"' in brief
    assert '"water-resistant", never nothing' in brief


def test_a_loft_a_length_or_a_flex_after_a_country_is_no_model_name():
    # the review of the second round, 2026-11-28: the model-number shape took a loft, a length and a flex
    for title in ("Callaway Paradym Ai Smoke Driver Japan 10.5 Degree", "PING G430 Wood Japan 5 Flex R",
                  "Odyssey Putter Japan 34 Inch"):
        assert D.title_names(title) == [], title
    assert D.title_names("Cleveland Golf T Frame USA 70 Putter, Right-Handed, 35 Inches") == ["Frame USA 70"]


def test_a_card_name_of_descriptor_words_only_is_undecided():
    # 2026-11-28: "상품명: 블랙" names no item, so it is no other item's card (6807596609's title)
    title = "[로마지] 시스루 블랙 PVC 투명 여행용 골프 캐디백 항공커버"
    assert D._another_item("상품명: 블랙", title, "로마지") is False
    assert D._another_item("제품명 / 트래블 캐리어", title, "로마지") is False
    assert D._another_item("제품명 / 캐리어스트랩", title, "로마지") is True


def test_a_multi_pack_says_its_pieces_per_order():
    """2026-11-28 (the owner: 1+1 sold as listed): the packet says how many pieces one order brings (the digit for the
    numbers check, a part of its own so only a pack's description goes stale); "1+1" itself stays shop talk."""
    fx = load("13627933340")
    assert "Pieces per order" not in packet("13627933340")["message"]
    prepared = {**fx["prepared"], "product": {**fx["prepared"]["product"], "pack": {"count": 2, "from": "title 1+1"}}}
    pkt = D.packet(prepared, fx["translated"], fx["blocks"], None, "Fairward Golf")
    assert "Pieces per order: 2. The buyer receives 2 of the item in one order" in pkt["message"]
    assert pkt["parts"]["pack"].startswith("Pieces per order: 2") and "1+1" not in pkt["parts"]["pack"]


def test_a_pack_sold_in_sets_never_says_what_one_order_brings():
    """2026-12-10 (Pray 5866192445, "One order brings 2 jars" under the store's "You receive 2, 4 or 6 pieces"): in a
    shop that sells a pack in sets of whole packs the packet gives the pack's count, never an order's."""
    fx = load("13627933340")
    prepared = {**fx["prepared"], "shop": "chouxcandles", "source": {**fx["prepared"]["source"], "category_id": "50003353"},
                "product": {**fx["prepared"]["product"], "pack": {"count": 2, "from": "title 1+1"}}}
    pkt = D.packet(prepared, fx["translated"], fx["blocks"], None, "Choux Candles")
    assert pkt["parts"]["pack"].startswith("One pack holds 2 pieces") and "never write how many" in pkt["parts"]["pack"]
    assert "Pieces per order" not in pkt["message"]
    # 2026-12-11 (the Home Scents pilot of 30, AN.J 11003045789 "5-Pack contains 5 scented sachets" under "You receive
    # 15, 30 or 45 pieces"): one piece is described, the intro never says what a pack holds
    assert "Describe one piece" in pkt["parts"]["pack"] and "say so in the intro" not in pkt["parts"]["pack"]


# ---- the rangefinders' pilot of 30 (50002814), 2026-11-30 -----------------------------------------------------------

def test_a_rangefinder_box_of_eight_keeps_its_list():
    """6 of the 30 lost "What's included" over the cap of 6: 10860179554's "본품, 전용 파우치, 실리콘 케이스, USB-C TYPE
    충전 케이블, 카라비너 고리, 렌즈 클리너, 사용 설명서", 13199738963's 8. Over the cap the list still goes whole."""
    rf = D.PROFILES[D.profile_of("50002814")[0]]
    pkt = {"message": "Title: Golf Rangefinder", "title": "Golf Rangefinder", "origin": None}
    box = ["Laser rangefinder", "Carrying pouch", "Silicone case", "USB-C charging cable", "Carabiner",
           "Lens cleaning cloth", "User manual", "Hook"]
    done = D.settle({"intro": "Golf Rangefinder is a rangefinder.", "included": box, "highlights": []}, rf, pkt)
    assert done["fields"]["included"] == box and not done["dropped"]
    done = D.settle({"intro": "Golf Rangefinder is a rangefinder.", "included": box + ["Sticker"], "highlights": []},
                    rf, pkt)
    assert done["fields"]["included"] == [] and done["dropped"][0]["why"] == ["too many"]
    assert dict((k, n) for k, _, n in GOLF["lists"])["included"] == 12          # the other profiles as they were
    assert dict((k, n) for k, _, n in D.PROFILES["wedge_set"]["lists"])["included"] == 6


def test_the_rangefinder_brief_leaves_out_the_box_tournaments_and_names_the_cell():
    """The pilot of 30: a box and a sticker counted as items (13425239887 "제품박스 ... 스티커"); "can be turned off for
    tournaments" from a plain "슬로프 On/Off" (11563440666, 12088749121); a CR2 product told to fit new cells of a type
    it never named (7086020231)."""
    brief = D.system_prompt("rangefinder")
    assert "(박스 패키지, 제품박스) nor a sticker (스티커)" in brief and "never a promotion" in brief
    assert "turned off for tournaments" not in brief and "(대회, 토너먼트, 시합, 경기용)" in brief
    assert '"Takes one CR2 3V lithium battery (not included)"' in brief
    assert D.packet_free_problems("Takes one CR2 3V lithium battery (not included)") == []


_R2G_DISPLAY_ROW = "디스플레이 화면 | 2 Color OLED (Red & Green) | MADE IN JAPAN\n레이저레벨 | Class1, 905nm"


def test_a_parts_made_in_is_no_origin_of_the_product():
    """8210800246 (R2G MATE PRO): 원산지 기타국가, the OCR spec row of the display "MADE IN JAPAN"; the store said "It
    is made in Japan."."""
    assert D.origin("기타국가", ["R2G는 일본의 광학 기술력을 선택했습니다.", _R2G_DISPLAY_ROW]) == \
        (None, "origin not stated (hedged)")
    assert D.origin("중국", ["렌즈 MADE IN JAPAN"]) == ("China", None)                    # a lens's, the row stands
    assert D.origin("기타국가", ["제품명 | MATE PRO | 원산지 : 중국"]) == ("China", None)      # an origin cell
    assert D.origin("기타국가", ["제조국 | 중국"]) == ("China", None)
    # a 제조국 label after a material stays the product's (4410392617, 6818506441: as before)
    assert D.origin("중국산", ["소재:폴리에스터90%, 스판10% | 제조국:중국(판매원_마스터베어) | 허리단면"]) == ("China", None)
    assert D.origin("중국", ["소재:폴리에스터95%, 스판5%제조국:중국"]) == ("China", None)
    # a made-in in a row's first cell stays (a club row, 5182294301: as before)
    assert D.origin("미국산", ['MADE IN JAPAN | #5 | 22° | 40.5" | R | C9'])[0] is None


def test_the_r2g_display_made_in_japan_gives_no_origin_on_the_real_packet():
    """8210800246 (R2G MATE PRO, fixtures/describe): the shop's real blocks, whose spec cell of the OLED display says
    "MADE IN JAPAN" (b39), and the 원산지 row 기타국가: no country in the packet; the image text alone names none."""
    fx = load("8210800246")
    assert any("MADE IN JAPAN" in b["text"] for b in fx["blocks"])
    p = packet("8210800246")
    assert p["origin"] is None and p["origin_note"] == "origin not stated (hedged)"
    assert "Origin: do not state" in p["message"] and "Japan" not in p["message"]
    assert D.origin(None, [b["text"] for b in fx["blocks"]]) == (None, None)


def test_the_mileseey_pf260_battery_line_against_its_power_on_the_real_packet():
    """5826453998 (Mileseey PF260, fixtures/describe, the review of the 92 published rangefinders, 2026-11-30): the
    device is rechargeable (부가기능 충전식, USB충전식; '4.CVR2 배터리' in the box), but the model read the CR2 from the
    comparison table's other column ('모델 | PF260 | PF230', '전원 | CVR2충전 배터리 | CR2'). The model's real answer
    (the shop's description row) loses that highlight; the charging cable and the other points stay."""
    fx = load("5826453998")
    assert fx["prepared"]["product"]["power"]["batteries"] == "rechargeable"
    assert any("CVR2충전 배터리 | CR2" in b["text"] for b in fx["blocks"])
    p = packet("5826453998")
    assert p["batteries"] == "rechargeable" and p["battery_ships"]
    answer = {"intro": "The Mileseey PF260 is a golf laser rangefinder with a magnetic mount. It has slope and "
                       "non-slope modes.",
              "included": ["Laser rangefinder", "Carrying pouch", "Charging cable", "User manual"],
              "highlights": ["Range 600 m", "6X magnification", "Flag lock with vibration alert",
                             "Takes one CR2 3V battery (not included)"]}
    done = D.settle(answer, D.PROFILES["rangefinder"], p)
    assert done["fields"]["highlights"] == ["Range 600 m", "6X magnification", "Flag lock with vibration alert"]
    assert done["fields"]["included"] == answer["included"] and done["status"] == "trimmed"
    assert done["dropped"] == [{"where": "highlights", "text": "Takes one CR2 3V battery (not included)",
                                "why": ["battery against the product's power (rechargeable): CR2"]}]
    # a CR2 rangefinder (removable) keeps the line as written (8468274357 Tour V7 SHIFT, 5015011468: the shop's rows)
    for line in ("Takes one CR2 3V lithium battery (not included)", "Takes a CR2 3V lithium battery (not included)"):
        assert D.battery_contradiction(line, "removable") is None
    # a built-in battery is said for a built-in one (11803151529 EENOUR VM1's row); never for a removable one
    line = "128g, with a built-in rechargeable battery and Type-C charging."
    assert D.battery_contradiction(line, "built_in") is None
    assert D.battery_contradiction(line, "removable") == "built-in rechargeable battery"
    # CVR2 is a rechargeable cell of the CR2 size, no dry cell; a battery left out of a built-in device is wrong
    assert D.battery_contradiction("Rechargeable CVR2 battery", "rechargeable") is None
    assert D.battery_contradiction("Battery sold separately", "built_in") == "Battery sold separately"
    # no power known: nothing is checked
    assert D.battery_contradiction("Takes one CR2 3V battery (not included)", None) is None


def test_a_country_word_in_an_option_name_is_no_origin():
    """2026-12-11, the Home Scents pilot of 30: Ohzeti 10187184809 (made in Korea) "Scents: Type A Love Rum Pum Pum,
    Type C American Laundry, Type F Sleepless or Type I." was cut as "origin: USA": American Laundry is its scent
    (option "Type C (American Laundry)"), never where it is made."""
    line = "Scents: Type A Love Rum Pum Pum, Type C American Laundry, Type F Sleepless or Type I."
    names = D.option_names(["Type A (Love Rum Pum Pum)", "Type C (American Laundry)"])
    assert names == ["American Laundry"]
    assert D.problems(line, set(), "Korea", names=names) == []
    assert D.problems(line, set(), "Korea") == ["origin: USA"]
    assert D.problems("Made in the USA.", set(), "Korea", names=names) == ["origin: USA"]
    assert D.option_names(["USA", "Japan"]) == []                    # a bare country stays a claim


@pytest.mark.parametrize("text, said", [
    ("Designed to repel insects, purify air and remove moisture.", "repel insects"),     # AN.J 4466842492
    ("Mosquito-repellent cinnamon sticks.", "Mosquito-repellent"),
    ("A natural insect repellent for closets.", "insect repellent"),
    ("Helps purify the air in small rooms.", "purify the air"),
    ("Works as a dehumidifier in the closet.", "dehumidifier"),
    ("A soft cinnamon scent for closets, kitchens and living rooms.", None),
])
def test_a_home_scents_health_or_pest_claim_is_cut(text, said):
    """2026-12-11, the Home Scents pilot of 30: AN.J 4466842492's highlight "Designed to repel insects, purify air and
    remove moisture." (the seller's 벌레퇴치, 공기정화, 습기제거) went to the store; the Home Scents briefs forbid it. Only
    there (`no_claims`): a golf towel's "absorbs moisture" stays."""
    got = [w for w in D.problems(text, set(), None, no_claims=True) if w.startswith("health or pest claim")]
    assert got == ([f"health or pest claim: {said}"] if said else [])
    assert not [w for w in D.problems(text, set(), None) if w.startswith("health")]


@pytest.mark.parametrize("text, said", [
    ("The AN.J Lace Cotton Scented Sachet is an air freshener for closets, cars, bathrooms and kitchens.", "cars"),
    ("It can also be used in car interiors.", "car"),                                    # Aronica 8040611055
    ("It is a fragrance set for gifting or use in indoor spaces and vehicles.", "vehicles"),
    ("Choose Magnet, Short Car Clip or Long Car Clip.", "Car"),
    ("Hangs from a rear-view mirror or an air vent.", "rear-view mirror"),
    ("A scented sachet for closets, wardrobes and shoe cabinets.", None),
    ("Careful hand-made carving, with a card for caring notes.", None),                  # car- inside a word
])
def test_a_home_scent_is_never_for_a_car(text, said):
    """2026-12-11, the Home Scents pilot of 30: 18 of 25 drafts named a car as a use (AN.J 12334073986, 차량용 in its
    model name: "an air freshener for closets, cars, bathrooms and kitchens"); the shop sells no car freshener. Only in
    the Home Scents leaves (`no_claims`): a golf travel cover fits in a car."""
    got = [w for w in D.problems(text, set(), None, no_claims=True) if w.startswith("for a car")]
    assert got == ([f"for a car: {said}"] if said else [])
    assert not [w for w in D.problems(text, set(), None) if w.startswith("for a car")]


def test_a_home_scents_car_sentence_is_cut_from_the_answer():
    """settle cuts the car sentence and keeps the rest (Aronica 8040611055's intro)."""
    profile = D.PROFILES["home_scent"]
    pkt = {"message": "Title: Aronica Cedarwood Scented Sachet 18g", "title": "Aronica Cedarwood Scented Sachet 18g",
           "origin": None, "no_claims": True}
    answer = {"intro": "Aronica Cedarwood Scented Sachet 18g is a scented sachet for closets. It can also be used in car "
                       "interiors.", "highlights": ["Cedar base note.", "For wardrobes and cars."], "conflicts": []}
    done = D.settle(answer, profile, pkt)
    assert done["fields"] == {"intro": "Aronica Cedarwood Scented Sachet 18g is a scented sachet for closets.",
                              "highlights": ["Cedar base note.", "For wardrobes."]}   # a car of a list leaves it
    assert [d["why"] for d in done["dropped"]] == [["for a car: car"]]


@pytest.mark.parametrize("text, kept", [
    ("The AN.J Lace Cotton Scented Sachet is an air freshener for closets, cars, bathrooms and kitchens.",
     "The AN.J Lace Cotton Scented Sachet is an air freshener for closets, bathrooms and kitchens."),
    ("Suitable for cars, closets and bathrooms.", "Suitable for closets and bathrooms."),
    ("Hang it in closets and cars.", "Hang it in closets."),
    ("It can also be used in car interiors.", "It can also be used in car interiors."),   # the whole sentence: cut
])
def test_uncar_takes_a_car_out_of_a_list_of_places(text, kept):
    """2026-12-11, the review of the car check: 22 intros named the product and listed a car among its places; the
    sentence stays without the car."""
    assert D.uncar(text) == kept


def test_a_warning_about_a_car_is_no_car_use():
    """3464370020 (50000968): "not suitable for vehicles", a wax's melting point, stays."""
    for text in ("Wax may melt in heat; not suitable for vehicles.", "Keep out of hot cars.",
                 "Do not leave it in a parked car."):
        assert not [w for w in D.problems(text, set(), None, no_claims=True) if w.startswith("for a car")]


def test_the_home_scents_leaves_have_their_own_brief():
    """2026-12-11: the category brief (prompts/categories/50003356.md: never a car air freshener, no health or pest
    claim) reaches the translation only; the description of the six leaves gets the same rules from its own brief."""
    assert set(D.PROFILES["home_scent"]["categories"]) == {"50003356", "50000968", "50003357", "50002677", "50002682",
                                                           "50006997"} == set(shop_pricing.CHOUX_HOME_SCENTS)
    for leaf in shop_pricing.CHOUX_HOME_SCENTS:
        assert D.profile_of(leaf)[0] == "home_scent"
    brief = D.system_prompt("home_scent")
    assert "Never present it for a car" in brief and "Never a health or pest claim" in brief
    assert "Describe one piece" in brief
    assert D.PROFILES["home_scent"]["lists"] == D.PROFILES["default"]["lists"]
    assert D.profile_of("50002788")[0] == "golf_set" and D.profile_of("50000167")[0] == "default"


def test_the_candle_accessories_have_their_own_brief():
    """2026-12-11: holders, plates and trays of 50003354: one piece described, no candle unless one comes with it, no
    matches or lighters, no candle maker's boilerplate."""
    assert D.PROFILES["candle_accessory"]["categories"] == ("50003354",)
    assert D.profile_of("50003354")[0] == "candle_accessory"
    brief = D.system_prompt("candle_accessory")
    assert "Describe one piece" in brief and "Matches and lighters are never included" in brief
    assert "The candle is not included unless" in brief
    assert D.PROFILES["candle_accessory"]["lists"] == D.PROFILES["default"]["lists"]
