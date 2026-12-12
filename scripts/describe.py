"""The product's description for the shop: one model request per product, checked and rendered to HTML here.

    .venv/bin/python scripts/describe.py <shop> [--only REF] [--keys-file F] [--job ID [--event E]] [--limit N]
                                         [--published] [--force] [--packet] [--offline]

--only takes a key, a Naver product id, a handle or a link (shop_view.resolve; a full key as it is); --keys-file and
--job [--event] name more products (shop_view.selected_keys), each named product counting as --only does (a product
already in the shop too). A ref that names no product or several stops the command (exit 2) before anything is asked.

The owner, 2026-11-10: a minimalist English description in HTML for Shopify's own description field
(descriptionHtml), written by the model API from the product's title, the seller's typed text and the text read from
the seller's images; the script cleans the data before the request and checks the answer after it; one request and
one answer per product (no fix rounds); a product always gets a description, at the least one sentence from its
title.

Before the request (packet): what is sold first (the facts and the options of the variants we publish), the English
the shop already shows (title, brand, spec rows, option values), then the seller's Korean texts and, apart, the
tables read from the images (digits are lost in them, but the set's clubs are listed there), with this removed:
blocks about paid extras, gifts and buyers' reviews, and every line about the country of manufacture. The country is decided here (origin): stated when the sources name one
country, left out and reported when they disagree (the owner, 2026-11-10).

After the answer (settle): each sentence of the intro and each list item is checked alone (no Hangul, no link, phone
or price, no shop talk, no talk about the listing, every number is one the model was given, no country but the
decided one); a failing
highlight or intro sentence is dropped, a failing item of another list drops that list (half a list of what is in
the box misleads). An intro with nothing left is the title as one sentence. The HTML is built here from p, h3, ul,
li with the text escaped: the model never writes markup.

The answers are kept in <shop>/translation/descriptions.jsonl (append-only, the last row of a key stands). A
product with a row is not asked again; a row whose source changed is reported as stale and kept (--force asks
again). Products already in the shop are left alone unless --published or --only names them: a new description
changes the product's publish digest, and the next publish.py run sends it (ask the owner first, JOB_AGENT.md).
"""
import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
from typing import Any, Collection

import power
import shop_pricing
import shop_stores
import shopify_payload as sp
from shop_files import append_line, locked
from shop_view import add_ref_flags, keys_from_args, selection_asked
import translate
from translate import Chain, Model, ProviderDown, TranslateError
from translation_rules import HANGUL_RE

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SHOPS_ROOT = os.path.join(SCRIPTS, "output", "shops")
PROMPTS = os.path.join(SCRIPTS, "prompts")
FORMAT = "description/1"
STORE = "descriptions.jsonl"
REPORT = "descriptions_report.txt"

EFFORT, EFFORT_ENV = "high", "DESCRIBE_EFFORT"      # with thinking on: the answer needs the sources compared and
                                                    # the clubs counted. The translation's "low" without thinking
                                                    # made real errors. "medium" was as good on 35 easy products
                                                    # but left 16 of the 75 harder ones wrong; "high" then fixed 14
                                                    # of those (the owner, 2026-11-10: high, fewer errors)
INTRO_MAX, ITEM_MAX, TOTAL_MAX = 400, 220, 1500        # characters of text (Google reads the first 160-500)
OCR_MAX = 12000                                        # characters of image text sent (the longest of 105: 11,410)
TABLES_MAX = 8000                                      # characters of image tables sent

# A kind of product: the Naver leaf categories it covers, its lists (key, heading, most items) and its brief
# (prompts/describe/<name>.md: what each list holds, what a buyer of this kind of product must be told).
# A category with no profile gets `default`: an intro and highlights, nothing about what is in the box.
PROFILES: dict[str, dict[str, Any]] = {
    "golf_set": {"categories": ("50002788",),
                 "lists": (("included", "What's included", 12), ("highlights", "Highlights", 4))},
    "junior_clubs": {"categories": ("50002787",),         # single junior clubs and junior sets (2026-11-11)
                     "lists": (("included", "What's included", 10), ("highlights", "Highlights", 4))},
    "iron_set": {"categories": ("50002670",),             # women's iron sets (2026-11-14)
                 "lists": (("included", "What's included", 6), ("highlights", "Highlights", 4))},
    "wedge_set": {"categories": ("50002783",),            # wedge sets (2026-11-15)
                  "lists": (("included", "What's included", 6), ("highlights", "Highlights", 4)),
                  "set_count": True},                    # "a set of 3 wedges" from the title's lofts (C65)
    "chipper": {"categories": ("50002784",),             # chippers, one club (2026-11-18): no set profile fits
                "lists": (("included", "What's included", 3), ("highlights", "Highlights", 4))},
    "knit_cardigan": {"categories": ("50002797",),       # women's knit cardigans (the owner, 2026-11-19)
                      "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),
                      "no_measures": True,               # never a size or a measurement (the size chart is apart)
                      "imported": True},                 # "Imported." when no origin is decided (US textile rules)
    "windbreaker": {"categories": ("50002798", "50002799"),   # 재킷 2026-11-21, the same section         # women's golf windbreakers (2026-11-20, as the knits)
                    "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),
                    "no_measures": True,
                    "imported": True},
    "long_sleeve_top": {"categories": ("50002796",),     # women's fall long-sleeve golf tops (2026-11-21, as the knits)
                        "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),
                        "no_measures": True,
                        "imported": True},
    "pants": {"categories": ("50002801",),               # men's and women's golf pants (2026-11-23, as the skirts)
              "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),
              "no_measures": True,
              "imported": True},
    "rainwear": {"categories": ("50002816",),            # golf rain coats, suits, ponchos (2026-11-24, as the pants)
                 "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),
                 "no_measures": True,
                 "imported": True},
    "shoes": {"categories": ("50001740",),               # BOA spikeless golf shoes (2026-11-25, as the rainwear)
              "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),
              "no_measures": True,
              "imported": True},
    "stand_bag": {"categories": ("50002791",),           # lightweight golf stand bags (2026-11-26): the weight, the
                  "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),   # top and the
                  "imported": True,                                                  # dividers are its facts
                  # a purchase agency's 원산지 row is where it was bought: stated only with a made-in line (the
                  # stand-bag 100 review, 2026-11-27, 9423158191; describe.origin's `agency`)
                  "agency_origin": True},
    "travel_cover": {"categories": ("50002793",),        # golf travel covers (2026-11-28): the padding, the wheels,
                     "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),   # what it fits
                     "imported": True,
                     # a paid add-on's spec card (a carrier strap's "제조국 / 대한민국") is no origin of the cover
                     # (the pilot of 30, 2026-11-28, 6807596609; describe._another_item)
                     "addon_cards": True},
    "boston_bag": {"categories": ("50002790",),          # golf Boston bags with a shoe compartment (2026-11-29, as
                   "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),   # the stand
                   "imported": True,                                               # bags): the shoe space, the size
                   "agency_origin": True},
    "rangefinder": {"categories": ("50002814",),         # golf laser rangefinders (2026-11-29): what is in the box
                    "lists": (("included", "What's included", 8), ("highlights", "Highlights", 4)),   # (never the
                    "agency_origin": True},                                     # battery), range, slope, the power
    # included 8, not 6 (the pilot of 30 of 50002814, 2026-11-30: 6 of the 30 lost the whole list over the cap of 6,
    # a box of 7-8 real items: 10860179554 "본품, 전용 파우치, 실리콘 케이스, USB-C 충전 케이블, 카라비너 고리, 렌즈
    # 클리너, 사용 설명서"; the device comes first, so no partial list hides it; the brief leaves out the box and stickers)
    "headcover": {"categories": ("50002819",),           # character and novelty golf head covers (2026-12-01): the
                  "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),   # material, what
                  "imported": True},                                          # club it fits, the closure; a character
                                                                              # named as licensed only as a source says
    "skirt": {"categories": ("50002802",),               # women's golf skirts and culottes (2026-11-22, as the tops)
              "lists": (("materials", "Materials & care", 4), ("highlights", "Highlights", 4)),
              "no_measures": True,
              "imported": True},
    # Choux Candles' Home Scents, the six leaves of one section (2026-12-11): default's list with a brief of its own,
    # which carries the category brief's rules the description needs (prompts/categories/50003356.md reaches only the
    # translation): never for a car (sellers put 차량용 in titles and model names as a search word, the pilot of 30:
    # 18 of 25 drafts named cars, AN.J 12334073986), no health or pest claim, one piece described under sets
    "home_scent": {"categories": shop_pricing.CHOUX_HOME_SCENTS, "lists": (("highlights", "Highlights", 4),)},
    # Choux Candles' Candle Accessories (2026-12-11): default's list with a brief of its own: what candle it holds, the
    # material, no candle unless one comes with it, no matches or lighters, one piece described under sets, no candle
    # maker's boilerplate (Dear my candle's soy wax and making days on a holder's page)
    "candle_accessory": {"categories": ("50003354",), "lists": (("highlights", "Highlights", 4),)},
    "default": {"categories": (), "lists": (("highlights", "Highlights", 4),)},
}


class NoProvider(Exception):
    """No provider answered (all down): the product waits, the run stops (as the translation does)."""


def build_chain(keys: dict[str, str], env: Any = os.environ) -> Chain:
    """translate.py's providers and models (the same keys and .env names), at this stage's effort and with
    thinking on. DESCRIBE_EFFORT in .env changes the effort (low | medium | high | xhigh | max)."""
    effort = (env.get(EFFORT_ENV) or EFFORT).strip().lower()
    models: list[Model] = []
    # the descriptions keep Claude first unless TRANSLATE_PROVIDERS says otherwise (2026-11-18: the owner moved the
    # translation to gpt-6.1-terra first after a first-pass comparison of titles and reviews; no description was compared)
    if not env.get(translate.PROVIDERS_ENV):
        env = {**env, translate.PROVIDERS_ENV: "anthropic,openai"}
    for provider, name, _ in translate.settings(env):
        if provider == "anthropic" and keys.get(translate.ANTHROPIC_KEY):
            models.append(translate.AnthropicModel(keys[translate.ANTHROPIC_KEY], name, effort, thinking="adaptive"))
        elif provider == "openai" and keys.get(translate.OPENAI_KEY):
            models.append(translate.OpenAIModel(keys[translate.OPENAI_KEY], name, effort))
    if not models:
        raise TranslateError(f"no key in the key file for the providers of {translate.PROVIDERS_ENV}")
    return Chain(models)


def profile_of(category_id: Any) -> tuple[str, dict[str, Any]]:
    for name, p in PROFILES.items():
        if str(category_id or "") in p["categories"]:
            return name, p
    return "default", PROFILES["default"]


def system_prompt(profile: str) -> str:
    return translate._prompt("describe_system.md") + "\n\n" + translate._prompt(os.path.join("describe", f"{profile}.md"))


def schema(profile: dict[str, Any]) -> dict[str, Any]:
    """The answer: the points the sources disagree on (first: the model settles them before it writes), the intro,
    one array per list of the profile."""
    lists = {key: {"type": "array", "items": {"type": "string"}} for key, _, _ in profile["lists"]}
    props = {"conflicts": {"type": "array", "items": {"type": "string"}}, "intro": {"type": "string"}, **lists}
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


# ---- before the request: the packet ------------------------------------------------------------------------------

# the country of manufacture, as sellers and Naver's 원산지 row write it -> as the description says it
COUNTRIES = {"일본": "Japan", "중국": "China", "미국": "USA", "베트남": "Vietnam", "대만": "Taiwan", "타이완": "Taiwan",
             "한국": "Korea", "대한민국": "Korea", "태국": "Thailand", "인도네시아": "Indonesia", "멕시코": "Mexico",
             "말레이시아": "Malaysia", "홍콩": "Hong Kong", "japan": "Japan", "china": "China", "usa": "USA",
             "u.s.a": "USA", "vietnam": "Vietnam", "taiwan": "Taiwan", "korea": "Korea", "thailand": "Thailand",
             "indonesia": "Indonesia", "mexico": "Mexico", "malaysia": "Malaysia",
             # 2026-11-21 (the second windbreaker pilot: "미얀마" on a care table read as no country, the Origin row's
             # Japan stood alone and the description said "Made in Japan", Callaway 11092759396): garment countries
             "미얀마": "Myanmar", "방글라데시": "Bangladesh", "캄보디아": "Cambodia", "스리랑카": "Sri Lanka",
             "파키스탄": "Pakistan", "필리핀": "Philippines", "튀르키예": "Turkey",
             "myanmar": "Myanmar", "bangladesh": "Bangladesh", "cambodia": "Cambodia", "sri lanka": "Sri Lanka",
             "pakistan": "Pakistan", "philippines": "Philippines"}
# not 인도 (인도어, indoor) nor 터키 (터키블루, turquoise): words of golf texts (터키 as a whole row: _TURKEY_ROW_RE)
# "국산" / "국내산" / "국내생산" / "국내제조" (made in this country: Korea) only as a word's start, and never of a material
# ("국산원단 수입완제품": Korean fabric, an imported garment): 중국산, 외국산 and 수입국산 are not (the owner, 2026-11-19:
# 106 products with a 국산 origin row, 52 of them published, had lost "Made in Korea")
DOMESTIC = {"국산": "Korea", "국내산": "Korea", "국내생산": "Korea", "국내제조": "Korea"}
COUNTRIES.update(DOMESTIC)
_COUNTRY_RE = re.compile("(?<![가-힣])(?:" + "|".join(map(re.escape, DOMESTIC)) + r")(?!\s*(?:원단|원사|소재|부자재|자재|원료))|"
                         + "|".join(
    sorted(map(re.escape, set(COUNTRIES) - set(DOMESTIC)), key=len, reverse=True)), re.I)
_ORIGIN_RE = re.compile(r"제조국|원산지|원산국|생산국|made\s+in", re.I)
# Turkey, 2026-12-02 (the headcover pilot of 5 of 50002819: West Style's crochet poodle driver cover 8505137539, 원산지
# row "터키" and "Made in Turkey" in its text, said "origin not stated (hedged)"). 터키 is no word of COUNTRIES
# (터키블루, 터키색, 터키그린: turquoise; 터키석: the stone): read as Turkey only as the WHOLE value of a 원산지 / 제조국
# row ("터키", "터키산"), and the English "turkey" / "türkiye" only as the first word of a made-in / 제조국 window
_TURKEY_ROW_RE = re.compile(r"\s*터키\s*(?:산)?\s*")
_TURKEY_CELL_RE = re.compile(r"^[\s:：|/\-]*터키\s*(?:산)?(?![가-힣A-Za-z])")
_TURKEY_EN_RE = re.compile(r"^[\s:：|/\-]*(?:turkey|t[üu]rkiye)\b", re.I)     # the window's first word
_FOREIGN_RE = "|".join(sorted(map(re.escape, (k for k in COUNTRIES if HANGUL_RE.search(k) and k not in DOMESTIC)),
                              key=len, reverse=True))
_UNSURE_RE = re.compile(r"아닌|아님|아닙|변동|변경|상이|다를|기타|제\s*3\s*국|조립|등|외\s*\d+\s*(?:개\s*)?국|외\s*제"
                        rf"|(?:{_FOREIGN_RE})\s*(?:산\s*)?외(?![가-힣])")   # "not Japan",
# "may change", "and others"; "미국 외 3국" (the USA and 3 other countries: several, never "Made in USA";
# 2026-11-24, 4931116119). "일본 외 제 3국" (Japan or a third country) with its spaces, "미국외제3국", "X 외" (X and
# others): the stand-bag 100 review, 2026-11-27, 10150247633 (MARK&LONA "일본 외 제 3국" said "Made in Japan")
# a purchase agency's row ("미국구매대행": bought in the USA) names where the reseller buys, not where it was made; a
# seller's text on an import (수입사, 병행수입) contradicts a 국산 row: the stand-bag 100 review, 2026-11-27, 9423158191,
# 12134447554 (PXG "공식 수입사를 통해 입고" under a 국산 row)
_AGENCY_RE = re.compile(r"구매\s*대행")
# Not a material's import ("이태리 수입 냉감소재", "수입산 원단"), a notice's template label ("수입자명:", "제조원(수입원)")
# nor a policy line ("수입품의 경우"): 21 products of other categories had one beside a 국산 row (2026-11-27); nor
# a denial ("병행수입이 아닌 아디다스 코리아 상품", "병행수입품이 / 아닙니다", "정식 수입되지 않은": 11 products, the review of
# the stand-bag 100 review's rules, 2026-11-27, 10715964203)
_IMPORT_RE = re.compile(r"(?:병행\s*수입|(?:공식|정식)\s*수입|수입\s*사(?=를|가|에서|의|로|\s))"
                        r"(?![^\n.]{0,15}(?:아닌|아님|아닙|않))")
_PRODUCED_RE = re.compile(r"에서\s*생산")                                   # "베트남, 타이완, 중국에서생산됩니다"
# a 원산지 row "기타국가" / "기타" (another country) names none: the texts decide. 2026-11-28, the travel-cover pilot
# of 30, 10194285148 (row 기타국가, the images' "제조국 / 중국": the description said "Imported.")
_NO_COUNTRY_ROW_RE = re.compile(r"\s*기타\s*(?:국가|국)?\s*")
# a description image's spec card of another item: "제품명 / 캐리어스트랩" (a carrier strap) on a cover's page, its
# "제조국 / 대한민국" not the cover's. Read only in a profile with `addon_cards` (travel covers: a golf set's own club
# cards are OCR-misspelt, "테일러멘인드Qi1O", and would read as another item), when the listing has paid add-ons left
# out (the prepared note paid_addons_left_out), and only a name that shares no word with the Korean title. 2026-11-28, the travel-cover
# pilot of 30, 6807596609 (원산지 중국산, the cover's own card "제조국 / 중국 OEM"; "sources disagree: China, Korea")
_ITEM_NAME_RE = re.compile(r"(?:제품명|상품명)\s*[/:|]\s*([^/|\n]+)")
ORIGIN_LABEL = "원산지"
ORIGIN_WINDOW = 40
# a made-in about a part, not the product: a bare "made in" with a component named before it on its line, or one in a
# later cell of a table row of 3+ cells that is no origin cell (the pilot of 30 of 50002814, 2026-11-30: 8210800246
# R2G MATE PRO, 원산지 기타국가, the OCR row "디스플레이 화면 | 2 Color OLED (Red & Green) | MADE IN JAPAN" is the
# display's: the store said "It is made in Japan.", the maker is in Pyeongtaek, the laser report's lab in China). A
# 제조국 label stays the product's ("소재:폴리에스터90% | 제조국:중국 | 허리단면", 4410392617), and a made-in in a row's
# first cell stays (a club row "MADE IN JAPAN | #5 | 22°", 5182294301). On the shop's 5252 prepared products only
# 8210800246's origin changed (Japan -> none, hedged)
_PART_RE = re.compile(r"디스플레이|렌즈|패널|화면|센서|원단|소재|display|lens|panel", re.I)
_ORIGIN_CELL_RE = re.compile(r"제조국|원산지|원산국|생산국|origin", re.I)


def _about_a_part(text: str, m: re.Match[str]) -> bool:
    """The origin word `m` of `text` is a part's: see _PART_RE."""
    head = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
    if _ORIGIN_CELL_RE.match(m.group(0)):                              # a 제조국 / 원산지 label: the product's
        return False
    end = text.find("\n", m.start())
    cells = (head + text[m.start():len(text) if end < 0 else end]).split("|")
    at = head.count("|")
    if len(cells) > 2 and at > 0 and not _ORIGIN_CELL_RE.search(cells[at]):
        return True
    return bool(_PART_RE.search(head[-ORIGIN_WINDOW:]))

# a block of image text (or a line of the seller's text) that is not about the product sold
_EXTRA_RE = re.compile(r"추가\s*구매|추가\s*주문|추가\s*선택|별도\s*구매|별도\s*선택|별도\s*판매|별매|사은품|증정|1\s*\+\s*1")
_REVIEW_RE = re.compile(r"리뷰|후기|REVIEW", re.I)
_MASKED_RE = re.compile(r"[A-Za-z0-9]{2,}\*{2,}")                       # a buyer's masked id in a review screenshot

# a size fact of one free size (사이즈: F / FREE / 프리) says nothing of a product that is not worn: the stand-bag 100
# review, 2026-11-27, 13767342130 (ANEW, "Size: F." its only highlight); a garment's profile keeps it
_SIZE_LABEL_RE = re.compile(r"사이즈|size", re.I)
_FREE_SIZE_RE = re.compile(r"^\s*(?:F|FREE|프리|프리\s*사이즈|free\s*size|one\s*size)\s*$", re.I)

# a prepared note -> one line for the model (the transform already knows this about the listing)
HINTS = {"paid_addons_left_out": "The seller's texts also offer paid extras: they are not part of this product.",
         "paid_variants_left_out": "The listing also sells other configurations at other prices: only the one under "
                                   "\"What is sold\" is ours.",
         "gift_hidden": "The seller's texts mention gifts: leave them out.",
         "description_covers_several_products": "The seller's texts describe several products: describe only the "
                                                "one in the title.",
         "title_names_one_variant": "The title names one configuration; the buyer's choices are under \"What is "
                                    "sold\".",
         # the warehouse takes the batteries out (power.py, the owner 2026-11-28); the payload adds the note itself
         "batteries_removed": "The batteries are taken out before shipping: never say they are included.",
         # matches and lighters never ship (fire_starters.py, the owner 2026-12-07); the payload adds the note itself
         "fire_starters_removed": "Matches and lighters are taken out before shipping: never say they are included "
                                  "or list them among the contents."}
# an accumulator ships inside the device (power.battery_ships, the owner 2026-11-28): a sentence saying the product
# comes with its battery is true then (packet's "battery_ships")


def _countries(text: str) -> set[str]:
    return {COUNTRIES[m.group(0).lower()] for m in _COUNTRY_RE.finditer(text or "")}


def origin(row: str | None, texts: list[str], agency: bool = False) -> tuple[str | None, str | None]:
    """(the country to state, why none is stated). One country named by the 원산지 row and by every "made in" /
    제조국 line of the texts: stated. Several, or a line that hedges ("may differ", "not Japan", "and others"): none,
    with the reason for the report. No source names one: (None, None). A row naming a purchase agency (구매대행)
    names no country; a product sold through one (`agency`: the prepared note purchase_agency) has its row's country
    stated only when a 제조국 / made-in line of the texts names it too, else "origin not stated (agency row)"; a 국산
    row beside a seller's text on an import (수입사, 병행수입): sources disagree (the stand-bag 100 review, 2026-11-27)."""
    found: dict[str, set[str]] = {}
    unsure = False
    agency_row = bool(row and _AGENCY_RE.search(row))                    # "미국구매대행": where it was bought
    if agency_row:
        row, agency = None, True
    other_row = bool(row and _NO_COUNTRY_ROW_RE.fullmatch(row))          # "기타국가" (10194285148)
    if other_row:
        row = None
    if row:
        found["row"] = _countries(row) or ({"Turkey"} if _TURKEY_ROW_RE.fullmatch(row) else set())   # 8505137539
        unsure = bool(_UNSURE_RE.search(row)) or not found["row"]         # a country this table does not know
    for text in texts:
        for m in _ORIGIN_RE.finditer(text or ""):
            if _about_a_part(text, m):                          # a display's "MADE IN JAPAN" (8210800246)
                continue
            window = text[m.end():m.end() + ORIGIN_WINDOW].split("\n\n")[0]
            got = _countries(window.split("(")[0]) or _countries(window)    # "중국 (일본 정식 유통제품)": China
            if _TURKEY_EN_RE.match(window) or (_ORIGIN_CELL_RE.match(m.group(0)) and _TURKEY_CELL_RE.match(window)):
                got = got | {"Turkey"}                                      # "Made in Turkey" (8505137539)
            if got:
                found.setdefault("text", set()).update(got)
            if got or re.search("변경|변동|상이", window):                  # "제조국: 변동될 수 있음": nobody knows
                unsure = unsure or bool(_UNSURE_RE.search(window))
        for line in (text or "").splitlines():                            # "... 베트남에서 생산됩니다" (11635694901)
            if _PRODUCED_RE.search(line):
                found.setdefault("text", set()).update(_countries(line))
    # 9423158191, 13488140075, 13454840028: the agency's row alone
    if agency and not unsure and (found.get("row") or agency_row) and not found.get("text"):
        return None, "origin not stated (agency row)"
    if row and found.get("row") == {"Korea"} and any(m.group(0) in DOMESTIC for m in _COUNTRY_RE.finditer(row)) \
            and any(_IMPORT_RE.search(t or "") for t in texts):          # 국산 and "수입사" (12134447554)
        return None, "origin not stated (sources disagree: row: Korea; text: an import)"
    named = set().union(*found.values()) if found else set()
    if not named:
        return None, ("origin not stated (hedged)" if unsure or other_row else None)
    if len(named) == 1 and not unsure:
        return next(iter(named)), None
    said = "; ".join(f"{k}: {', '.join(sorted(v)) or '-'}" for k, v in sorted(found.items()))
    return None, f"origin not stated ({'hedged' if len(named) == 1 else 'sources disagree'}: {said})"


# 2026-11-28, the review of the first round: the OCR writes a card's 제품명 unspaced, "루체골프오프형항공커버" on the
# cover's own page (4729754555, title "루체골프 경량 항공커버 트래블 골프백카바"), a header row "상품명 / 사이즈/무게 /
# 색상" (12736316938), and a slipper gift's "남녀공용 원케이 기내용 호텔용 여행용 슬리퍼" shares only "여행용" with
# 6807596609's title. So: the brand is taken off both (a same-brand glove, "세븐힐스손등토시", 5062407972, is still
# another item), then a 2+ syllable word of one inside the other, unspaced, makes the card the title's; a descriptor
# word (_CARD_GENERIC) proves nothing, a name of labels only (_CARD_LABELS) is no name
_CARD_LABELS = {"사이즈", "무게", "색상", "소재", "제조국", "원산지", "제조사", "제조자", "구성", "용도", "중량", "규격",
                "크기", "치수"}
_CARD_GENERIC = {"골프", "여행", "여행용", "트래블", "캐리어", "블랙", "화이트", "그레이", "네이비", "남녀공용", "공용",
                 "경량", "투명", "고급", "정품", "신상", "세트", "1ea"}
_CARD_WORD_RE = re.compile(r"[가-힣A-Za-z0-9]{2,}")


def _another_item(text: str, title_ko: str, brand_ko: str | None = None) -> bool:
    """The block is the spec card of an item other than the title's: its 제품명 / 상품명, the brand taken off, shares
    no word with the title ("캐리어스트랩" on "[로마지] 시스루 블랙 PVC 투명 여행용 골프 캐디백 항공커버", 6807596609)."""
    brand = re.sub(r"\s+", "", brand_ko or "").lower()

    def strip(s: str) -> str:
        s = s.lower()
        return s.replace(brand, " ") if len(brand) >= 2 else s

    title = strip(title_ko or "")
    title_flat = re.sub(r"\s+", "", title)
    title_words = {w for w in _CARD_WORD_RE.findall(title) if w not in _CARD_GENERIC}
    for m in _ITEM_NAME_RE.finditer(text or ""):
        name = strip(m.group(1))
        words = _CARD_WORD_RE.findall(name)
        if not words or all(w in _CARD_LABELS for w in words):           # "상품명 / 사이즈/무게": a header row
            continue
        if all(w in _CARD_LABELS or w in _CARD_GENERIC for w in words):  # "상품명: 블랙", "트래블 캐리어": undecided
            continue
        flat = re.sub(r"\s+", "", name)
        if not any(w in title_flat for w in words if w not in _CARD_GENERIC) \
                and not any(w in flat for w in title_words):              # "루체골프오프형항공커버" holds "항공커버"
            return True
    return False


def _lines_kept(text: str) -> str:
    """The seller's text without the lines on the country of manufacture (origin decides it). A line that marks an
    item as a paid extra or a gift stays: the item is often on the line under it (9266336330: "골프백 별매", then
    the bag), and the label is what tells the model to leave it out."""
    return "\n".join(x for x in (text or "").splitlines()
                     if not _ORIGIN_RE.search(x) and not _PRODUCED_RE.search(x)).strip()


def _is_table(block: dict[str, Any]) -> bool:
    """A table of figures (sent apart: OCR loses digits in them). One or two rows whose cells are mostly Korean
    words are text laid out in columns: "NEW 2019 | 여성 | 카본10pcs | 클럽만" (5479607864: clubs only, no bag),
    "우드:1 | 아이언:7 | S | 퍼터:PT"."""
    if block.get("kind") != "table":
        return False
    rows = (block.get("text") or "").strip().splitlines()
    cells = [c for row in rows for c in row.split("|") if c.strip()]
    return len(rows) > 2 or 2 * sum(1 for c in cells if HANGUL_RE.search(c)) <= len(cells)


def image_text(blocks: list[dict[str, Any]]) -> tuple[str, str, dict[str, int]]:
    """(the image text to send, the image tables to send, what was left out: {extra, review, over}). Tables of
    figures go apart, with a warning: OCR loses digits in them, but they are where the seller lists the clubs of
    the set, and the Naver spec rows are often wrong about that (2026-11-10: "#5 ... SW" in the seller's table,
    "#6 ... AW" in the row). A block headed by an offer of an extra (its first two lines) goes whole; a block that
    names an extra further down stays, with that line: it often holds the set's composition too (11635694901). An
    image that shows buyers' reviews (masked ids with dates: "kdse***23.12.25.") goes whole, the reviews being in
    blocks of their own (11061911792)."""
    reviews = {b.get("image") for b in blocks if len(_MASKED_RE.findall(b.get("text") or "")) >= 2}
    out: dict[bool, list[str]] = {False: [], True: []}
    size = {False: 0, True: 0}
    dropped: dict[str, int] = {}
    for b in blocks:
        text, table = (b.get("text") or "").strip(), _is_table(b)
        why = ("extra" if _EXTRA_RE.search("\n".join(text.splitlines()[:2])) else
               "review" if _REVIEW_RE.search(text) or b.get("image") in reviews else None)
        if why is None:
            text = _lines_kept(text)
            if not text:
                continue
            if size[table] + len(text) > (TABLES_MAX if table else OCR_MAX):
                why = "over"
        if why:
            dropped[why] = dropped.get(why, 0) + 1
            continue
        out[table].append(text)
        size[table] += len(text)
    return "\n\n".join(out[False]), "\n\n".join(out[True]), dropped


def load_blocks(shop_dir: str, product: dict[str, Any]) -> list[dict[str, Any]]:
    """The cleaned OCR blocks of the product's description images (description_image_text.py wrote them)."""
    pointer = product.get("description_images_text") or {}
    if pointer.get("state") not in ("to_translate", "translated") or not pointer.get("ko"):
        return []
    path = os.path.join(shop_dir, pointer["ko"])
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f).get("blocks") or []


def packet(prepared: dict[str, Any], translated: dict[str, Any], blocks: list[dict[str, Any]],
           vendors: dict[str, str] | None = None, tenant: str | None = None) -> dict[str, Any]:
    """What the model is given: {message, title, brand, origin, origin_note, dropped, parts}. The English comes from the
    translation the shop already shows, so the description names the product as its title does."""
    en = sp.English(translated)
    product = sp._twins(prepared["product"], en)
    title, brand = sp.title_vendor(product, en, vendors, tenant)
    notes = {n["code"] for n in prepared.get("notes") or []}
    seller = product.get("description_ko") or ""
    prof = profile_of((prepared.get("source") or {}).get("category_id"))[1]
    addons_out = "paid_addons_left_out" in notes and bool(prof.get("addon_cards"))     # 6807596609
    raw_images = "\n\n".join((b.get("text") or "") for b in blocks
                             if not (addons_out and _another_item(b.get("text") or "", product.get("title_ko") or "",
                                                                   product.get("brand_ko"))))
    row = next((s["value_ko"] for s in product.get("specs") or [] if s["label_ko"] == ORIGIN_LABEL), None)
    agency = "purchase_agency" in notes and bool(prof.get("agency_origin"))
    country, origin_note = origin(row, [seller, raw_images], agency)

    sold: list[str] = []
    free: list[str] = []                                  # a gift fact or group is not what is sold (sp._single)
    apparel = prof.get("no_measures")
    for f in product.get("facts") or []:
        if not apparel and _SIZE_LABEL_RE.search(f.get("label_ko") or "") and _FREE_SIZE_RE.match(f["value_ko"]):
            continue                                       # "Size: F" says nothing of a bag (13767342130)
        line = ": ".join(x for x in (en("fact_label", f.get("label_ko")), en("fact_value", f["value_ko"])) if x)
        (free if sp._GIFT_RE.search((f.get("label_ko") or "") + f["value_ko"]) else sold).append(line)
    picks = [f"{o['name']}: " + " | ".join(v["name"] for v in o["values"])
             for o in (sp._options(product, en)[0] if product.get("options") else [])]
    groups: dict[tuple[str, bool], list[str]] = {}
    for a in product.get("addons") or []:
        gift = bool(sp._GIFT_RE.search((a.get("group_ko") or "") + a["name_ko"]))
        groups.setdefault((en("addon_group", a.get("group_ko")), gift), []).append(en("addon_name", a["name_ko"]))
    for (g, gift), names in groups.items():
        (free if gift else picks).append(f"{g or 'Selection'}: " + " | ".join(names))
    specs = [f"{en('spec_label', s['label_ko'])}: {en('spec_value', s['value_ko'])}"
             for s in product.get("specs") or [] if s["label_ko"] != ORIGIN_LABEL]
    # the fibre rows of the notice (transform.composition_rows, a category with CategoryRules.composition): the spec
    # rows are among the specs already (2026-11-19, knit cardigans)
    fibres = [f"{c['label_ko']}: {c['value_ko']}" for c in product.get("composition_ko") or []
              if c.get("source") == "notice"]
    images, tables, dropped = image_text(blocks)

    lines: list[str] = []
    parts: dict[str, list[str]] = {}            # the packet's parts by name (a row's "parts": why it went stale)

    def add(part: str | None, *xs: str) -> None:
        lines.extend(xs)
        if part:
            parts.setdefault(part, []).extend(xs)

    add(None, "# Product")
    add("title", f"Title: {title}")
    add("brand", f"Brand: {brand}")
    add("title", f"Title in Korean: {product['title_ko']}")
    add(None, "", "# What is sold")
    add("sold", *[f"Fixed: {x}" for x in sold])
    add("options", *[f"The buyer picks: {x}" for x in picks])
    if not sold and not picks:
        add("sold", "One configuration, as the title says.")
    if pack := product.get("pack"):                    # a multi-pack (2026-11-28, the owner: sold as listed)
        n = int(pack["count"])
        if shop_pricing.set_rule(str(prepared.get("shop") or ""), prepared["source"].get("category_id")):
            # 2026-12-10: a shop that sells a pack in sets of whole packs (set_pricing; Pray 5866192445 "One order
            # brings 2 jars" under "You receive 2, 4 or 6 pieces"): the store's line above says what one order brings
            # 2026-12-11 (the Home Scents pilot of 30): "AN.J ... 5-Pack contains 5 scented sachets" under "You receive
            # 15, 30 or 45 pieces" read as two counts; the intro describes one piece (set_pricing.piece_intro cuts a
            # count the model still writes)
            add("pack", f"One pack holds {n} pieces; the store sells the pieces in sets and states above the "
                "description how many one order brings. Describe one piece: never write how many pieces a pack or an "
                "order holds, and never call the product a pack or a single piece.")
        else:
            add("pack", f"Pieces per order: {n}. The buyer receives {n} of the item in one order: say so in the "
                f"intro, and list the {n} pieces in `included` when the lists have it.")
    add("origin", f"Origin: made in {country}" if country else "Origin: do not state")
    add("hints", *[HINTS[c] for c in HINTS if c in notes])
    if free:
        add(None, "", "# Gifts of the seller: the buyer gets these free. Never list or describe them, and never "
            "write that the product has no such item")
        add("gifts", *free)
    if specs:
        add(None, "", "# Specifications (rows typed by the seller)")
        add("specs", *specs)
    if fibres:
        add(None, "", "# Fiber content (Korean, the product notice's rows)")
        add("composition", *fibres)
    seller = _lines_kept(seller)
    if seller:
        add(None, "", "# Seller's text (Korean)")
        add("seller_text", seller)
    if images:
        add(None, "", "# Text read from the seller's images (Korean, OCR: letters and digits may be wrong)")
        add("images_text", images)
    if tables:
        add(None, "", "# Tables read from the seller's images (OCR: a digit or a cell may be lost; rows are cells "
            "\"a | b | c\")")
        add("image_tables", tables)
    return {"message": "\n".join(lines), "title": title, "brand": brand, "origin": country,
            "no_claims": str((prepared.get("source") or {}).get("category_id")) in shop_pricing.CHOUX_HOME_SCENTS,
            "option_names": option_names([v["name"] for o in (sp._options(product, en)[0] if product.get("options")
                                                             else []) for v in o["values"]]),
            "origin_note": origin_note, "dropped": dropped,
            "battery_ships": power.battery_ships(prepared["product"].get("power")),
            "batteries": (prepared["product"].get("power") or {}).get("batteries"),
            "parts": {k: "\n".join(v) for k, v in parts.items() if v}}


def part_hashes(pkt: dict[str, Any]) -> dict[str, str]:
    """{part: sha256 of its text} of a packet (a description row's "parts", 2026-11-19: sweep.py splits a stale
    count by the parts that differ; the row's source_sha256 stays the hash of the whole message)."""
    return {k: hashlib.sha256(v.encode()).hexdigest() for k, v in pkt["parts"].items()}


def message_sha256(pkt: dict[str, Any]) -> str:
    """The hash of a packet's whole message: a row's `source_sha256` (describe_product, source_sha256, sweep.py)."""
    return hashlib.sha256(pkt["message"].encode()).hexdigest()


# ---- after the answer: checks, trimming, the HTML ----------------------------------------------------------------

_CJK_RE = re.compile(r"[぀-ヿ㐀-䶿一-鿿]")                 # kana and han (Hangul: translation_rules.HANGUL_RE)
_SHAPES = (("link", re.compile(r"https?://|www\.|\b[\w-]+\.(?:com|net|kr|co|org|jp)\b", re.I)),
           ("phone", re.compile(r"\b\d{2,4}[-.\s]\d{3,4}[-.\s]\d{4}\b")),
           ("price", re.compile(r"[₩$€¥]|\bKRW\b|\bUSD\b|\bwon\b|\d\s*원", re.I)),
           ("markup", re.compile(r"<[a-zA-Z/][^>]*>|\*\*|^#+\s|\.\.\.|…", re.M)))    # tags, markdown, a trailing-off "..."
# a gift the seller adds is shop talk; the product's own gift set or gift box, and a product given as a gift, are not
# (2026-12-07, the Choux pilot: "Christmas Bear Candle Gift Set" fell back whole, its intro cut for "gift")
_BANNED_RE = re.compile(
    r"\b(?:warrant\w*|guarantee\w*|refund\w*|coupon\w*|discount\w*|shipping|delivery|customs|import dut\w+|"
    r"authentic\w*|100% genuine|genuine\w*|parallel[- ]import\w*|gr[ae]y[- ](?:import\w*|market)|"
    r"import(?:s|ed|er|ers)?|official\w*|authori[sz]ed|"
    r"(?<!as a )gifts?(?![\s-]+(?:sets?|box(?:es)?|bags?|wrap(?:ped|ping)?)\b)|giveaway|buy one|same[- ]day|in stock|sold out|limited[- ]time|on sale|sale price|after[- ]sales?|"
    r"naver|smartstore|kakao\w*|reviews?|reviewers?|contact us|call us)\b|1\s*\+\s*1|(?<![\w/])A/S(?![\w/])", re.I)
# talk about the listing instead of the product ("per the specifications", "depending on the option chosen")
_META_RE = re.compile(r"\b(?:listings?|sellers?|the title|specifications? (?:say|list|state|give)s?|per the|according to|"
                      r"(?:is|are|not) (?:mentioned|stated|listed|specified)|unclear|unknown|option chosen|"
                      r"depending on the option|as shown|the sources?|who wants?|looking for|"
                      r"may (?:differ|vary|change)|subject to change|actual product)\b", re.I)
# a sentence saying the product comes with its batteries: not true, the warehouse takes dry cells out (power.py, the
# owner 2026-11-28), every product but one whose accumulator ships inside it (`battery_ships`); one that says they are
# not included is the payload's own note's sense. Read per
# clause (". ; ! ?"), the negation only when it is about the batteries: "Not waterproof; includes two AAA batteries",
# "Comes with two AAA batteries, so you do not need to buy any" are claims (the review of 2026-11-28)
_BATTERY = (r"\bbatter(?:y|ies)\b(?!-?\s*(?:free|less|compartment|cover|door|indicator|life|level|powered|operated)\b)")
_BATTERIES_INCLUDED_RE = re.compile(
    _BATTERY + r"[^.;!?]{0,30}?\b(?:(?:is|are)\s+)?(?:included|supplied|provided)\b"
    r"|\b(?:includ\w*|comes?\s+with|supplied\s+with|shipped\s+with|packed\s+with|provided\s+with|bundled\s+with)\b"
    r"[^.;!?]{0,60}?" + _BATTERY, re.I)
# an item of "What's included" names what is in the box: a battery or a cell there says it ships
_BATTERY_IN_BOX_RE = re.compile(_BATTERY + r"|(?<![\w-])(?-i:AAA?|CR\d{4}|LR\d{2})(?![\w-])", re.I)
_NO_BATTERIES_RE = re.compile(
    r"\bbatter\w*\s+(?:(?:is|are)\s+)?(?:not|never)\b"
    r"|\b(?:without|no|excluding|excludes?|excluded)\s+(?:[\w-]+\s+){0,2}batter"
    r"|\bbatter\w*[^.;!?]{0,30}\b(?:sold\s+separately|purchased\s+separately|not\s+included|excluded|required)\b"
    r"|\b(?:not|never)\s+(?:includ\w*|come\s+with|supplied\s+with|ship\s+with)\b|n't\s+(?:includ\w*|come\s+with)\b",
    re.I)
_CLAUSE_RE = re.compile(r"[.;!?]+\s*")
# the battery said against the product's own power (power.py's "batteries", the review of the 92 published
# rangefinders, 2026-11-30): 5826453998 Mileseey PF260 is rechargeable (부가기능 충전식, USB충전식; '4.CVR2 배터리' in the
# box) but its description said "Takes one CR2 3V battery (not included)", read from the comparison table's other
# column ('모델 | PF260 | PF230', '전원 | CVR2충전 배터리 | CR2'). A device whose accumulator ships (built_in,
# rechargeable) names no dry cell and no battery left out; one whose dry cells come out (removable) is not
# rechargeable. CVR2 (a rechargeable cell of the CR2 size) is no dry cell.
_DRY_CELL_RE = re.compile(r"(?<![\w-])(?:CR-?\d{1,4}[A-Z]?|LR\d{2}|SR\d{2,3}|AAA?)(?![\w-])"
                          r"|\b(?:dry[- ]cells?|alkaline|coin[- ]cells?|button[- ]cells?)\b", re.I)
_BATTERY_LEFT_OUT_RE = re.compile(
    _BATTERY + r"[^.;!?]{0,40}?\b(?:not\s+included|not\s+supplied|sold\s+separately|purchased\s+separately|"
    r"bought\s+separately|excluded|removed|taken\s+out)\b"
    r"|\b(?:without|excluding|excludes?)\s+(?:(?:the|a|its|any)\s+)?(?:[\w-]+\s+){0,2}batter", re.I)
_RECHARGEABLE_RE = re.compile(r"\brecharge\w*|\bbuilt[- ]in\s+(?:[\w-]+\s+){0,2}batter\w*|\bUSB(?:-C)?\s+charg\w*"
                              r"|\bcharg(?:ing|er)\s+(?:cable|port)\b", re.I)


def battery_contradiction(text: str, batteries: str | None) -> str | None:
    """What in this sentence or list item says another power than the product's (power.py's "batteries"), or None."""
    if batteries in ("built_in", "rechargeable"):
        m = _DRY_CELL_RE.search(text) or _BATTERY_LEFT_OUT_RE.search(text)
    elif batteries == "removable":
        m = _RECHARGEABLE_RE.search(text)
    else:
        m = None
    return m.group(0) if m else None
_MADE_RE = re.compile(r"\b(?i:made|manufactured|produced|built|assembled|crafted)\s+(?i:in)\s+(?i:the\s+)?"
                      r"([A-Z][A-Za-z.]*(?:\s[A-Z][a-z]+)?)")
_ORIGIN_NAMES = {"USA": ("usa", "u.s", "u.s.a", "us", "united states", "america")}
# a country (or its adjective) named in any other way: "Japanese-made", "Forged in Japan", "a product of Japan".
# Not "Japan-market model" / "Japan spec": the version made for a market is a fact of its own (the brief).
_ADJECTIVES = {"Japan": "Japanese", "China": "Chinese", "Korea": "Korean", "Vietnam": "Vietnamese",
               "Taiwan": "Taiwanese", "USA": r"American|America|United States|U\.S\.A?\.?", "Thailand": "Thai",
               "Indonesia": "Indonesian", "Mexico": "Mexican", "Malaysia": "Malaysian"}
_NAMED_RE = {c: re.compile(rf"\b(?:{re.escape(c)}|{_ADJECTIVES.get(c, c)})\b(?![- ](?:market|spec))")
             for c in sorted(set(COUNTRIES.values()))}
# A country word inside a name of the product's own title is a name, not an origin: "Captain America" (2026-11-28,
# the travel-cover pilot of 30, 10655682668: "VOLVIK Marvel Captain America Travel Cover", both intro sentences cut
# as "origin: USA", the page fell back to the title), "VOLVIK Korea National Team Edition" (11178849743). Only the
# name shapes below: a country word with any capitalised neighbour also took the market and origin claims of the
# shop's titles as names ("Irons Japan Import" 13834776972 Majesty Prestigio, "Iron Set Japan Model" 10477725861
# Honma Beres Aizu, "Caddie Bag Japan Model" 12958742121 Callaway Warbird, "Chinese Brand" 8742181933; the review of
# the first round, 2026-11-28). A character or team before it ("Captain America", "Team USA"), "National (Team)"
# after it ("Korea National Team"), or a model code with a number after it ("T Frame USA 70", 13526342645); never
# after "in" / "of" / "from", never beside a market or product word (Import, Model, Spec, Set, Bag, Irons, Brand)
_NAME_BEFORE_RE = re.compile(r"\b(?:Captain|Team)\s+$")
_NAME_AFTER_RE = re.compile(r"^\s+National(?:\s+Team)?\b")
_MODEL_RE = re.compile(r"\b([A-Z][A-Za-z]*)\s+$")                    # "Frame " before "USA 70"
# a model number of 2+ digits, never a loft, a length or a flex ("Driver Japan 10.5 Degree", "Putter Japan 34 Inch",
# "Wood Japan 5 Flex R": the review of the second round, 2026-11-28)
_MODEL_NUMBER_RE = re.compile(r"^\s+\d{2,}\b(?![.,]\d)(?!\s*(?:inch|inches|in\b|degrees?|°|cm|mm|g\b|kg|flex))", re.I)
_NOT_NAME = {"Made", "In", "From", "Of", "The", "Product", "Import", "Imports", "Imported", "Model", "Models", "Spec",
             "Specs", "Version", "Edition", "Market", "Set", "Sets", "Bag", "Bags", "Iron", "Irons", "Golf", "Brand",
             "Club", "Clubs", "Genuine", "Original", "Domestic", "Direct", "Driver", "Drivers", "Wood", "Woods",
             "Putter", "Putters", "Wedge", "Wedges", "Hybrid", "Hybrids", "Utility", "Shaft", "Shafts", "Head", "Cover",
             "Travel", "Shoes", "Gloves", "Ball", "Balls"}


# ... and a scent or option name of the product's own holding one, "Type C (American Laundry)" (2026-12-11, the Home
# Scents pilot of 30: Ohzeti 10187184809's scents line "Type A Love Rum Pum Pum, Type C American Laundry, ..." was cut
# as "origin: USA"): the country word with the capitalised words beside it, two words at least
_CAPITALISED = r"(?:[A-Z][\w'&.-]*\s+){0,3}"


def option_names(values: list[str]) -> list[str]:
    """The phrases of the product's option values that hold a country word as part of a name (problems' `names`)."""
    out: list[str] = []
    for value in values:
        for rx in _NAMED_RE.values():
            for m in re.finditer(_CAPITALISED + rf"(?:{rx.pattern})" + r"(?:\s+[A-Z][\w'&.-]*){0,3}", value):
                if " " in m.group(0).strip() and not re.match(r"(?i)(?:made|product|from|in|of)\b", m.group(0)):
                    out.append(m.group(0).strip())
    return out


def title_names(title: str) -> list[str]:
    """The phrases of the title that hold a country word as part of a name (problems' `names`)."""
    title = title or ""
    out: list[str] = []
    for rx in _NAMED_RE.values():
        for m in rx.finditer(title):
            before, after = title[:m.start()], title[m.end():]
            if re.search(r"\b(?:in|of|from)\s*$", before, re.I):          # "Made in Japan": a claim
                continue
            if b := _NAME_BEFORE_RE.search(before):                        # "Captain America", "Team USA"
                out.append(title[b.start():m.end()])
            elif a := _NAME_AFTER_RE.match(after):                         # "Korea National Team"
                out.append(title[m.start():m.end() + a.end()])
            elif (w := _MODEL_RE.search(before)) and w.group(1) not in _NOT_NAME \
                    and (n := _MODEL_NUMBER_RE.match(after)):              # "Frame USA 70"
                out.append(title[w.start():m.end() + n.end()])
    return out


_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
# a size or a measurement in a garment's description (profile no_measures, knit cardigans 2026-11-19: the size chart
# is built apart, and a Korean size read as a US one misleads): "66 cm", "26 in", "size 55", "XL", "one size"
# "Choice of colors and sizes" and "2 in 1" are no measure: a size word needs a size after it, "in" no number after
# it (review 2026-11-19)
_MEASURE_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:cm|mm|in(?!\s*\d)|inch(?:es)?|kg|g|lbs?|oz)\b|\d\s*(?:\"|”|′′)"
                         r"|\bsizes?\s*\d+\b|\bsizes?\s+(?:xs|s|m|l|xl|free)\b|\b(?:xs|xl|xxl|[2-4]xl)\b|\b(?:one|free)[- ]size\b"
                         r"|\b(?:44|55|66|77|88|99)\s*\(", re.I)
_RANGE_RE = re.compile(r"(?<![\d.])#?(\d{1,2})\s*[-~–]\s*#?(\d{1,2})(?![\d.])")
_YEAR2_RE = re.compile(r"(?<!\d)(\d{2})\s*년")                         # 23년 -> 2023 is the same year
# a sentence ends at . ! ? before a capital, a quote or a digit; not after "Co." / "Inc." / "Ltd." / "Jr." (Detroit
# Golf Co. was cut off its own sentence, 13370268119) nor between "No." and its number ("No. 1112", 12748958768):
# 2026-11-17, the wedge-set review C65
_SENTENCE_RE = re.compile(r"(?<!\bCo\.)(?<!\bInc\.)(?<!\bLtd\.)(?<!\bJr\.)(?<=[.!?])\s+"
                          r"(?=[A-Z\"“']|(?<!\bNo\.\s)\d)")
# The count of a wedge set the title or a fixed fact names: its distinct lofts (52° 56° 60°) or wedge names (AW SW).
# 2026-11-17, the wedge-set review C65: "a set of 3 wedges" for a title of 52°/56°/60° was cut as "numbers not in the
# source: 3" (about 25 wedge sets). The count passes only inside a count phrase ("set of 3", "3-piece", "3 wedges");
# it is never one of the allowed numbers: that let "steps of 2 to 3 cm" through (11228451487)
_LOFT_RE = re.compile(r"(?<![\d.])(4[4-9]|5\d|6[0-4])(?:\s*(?:°|도|deg))?(?![\d.])")
# A wedge loft above 64 named in a title (69 Golf 54/60/69, Yamato 52/56/60/72, Alvo 52/56/60/70: 15 of the 906
# wedge-set packets, 2026-11-17): _LOFT_RE does not count it, so a title naming one gives no count (C65).
_HIGH_LOFT_RE = re.compile(r"(?<![\d.])(?:6[5-9]|7[0-4])\s*(?:°|도|deg)")
_WEDGE_NAME_RE = re.compile(r"\b(PW|AW|GW|SW|LW|UW)\b")
# A title that offers a set or a single club names the picker's menu of lofts, not the set: "세트 또는 개별
# 50/52/54/56/58/60" is sold as 3 wedges (13488668518 "Fixed: Size: 50 54 58 Degree Set", 13016433540 "52/56/60
# Degree-3PCS"), and counting the menu let "a set of 6 wedges" through on about 55 listings. 2026-11-17, the review
# of C65: a Fixed line's lofts are the count; else a menu word, a loft range ("50-70도", not "52-56-60도") or 5 and
# more lofts in the titles give no count
_MENU_RE = re.compile(r"\b(?:set|single|individual)\s+or\b|\bor\s+(?:set|single|individual)\b"
                      r"|\d\s*°?\s+or\s+\d|개별|개인|싱글\s*(?:또는|및)|(?:또는|및)\s*싱글", re.I)   # not 싱글랭스 (single length)
_LOFT_CHAIN_RE = re.compile(r"(?<![\d.])(?:4[4-9]|[56]\d|70)(?:\s*(?:°|도))?(?:\s*[-~–]\s*(?:4[4-9]|[56]\d|70)(?![\d.])"
                            r"(?:\s*(?:°|도))?)+")
_SPACES_RE = re.compile(r"\s+")


def _norm(number: str) -> str:
    return number.rstrip("0").rstrip(".") if "." in number else number.lstrip("0") or "0"


# OCR reads a 0 as o / O inside a number: "1oo%" is 100 % (the stand-bag 100 review, 2026-11-27, 5047779360: "100%
# polyester", the only material line, was cut as a number not in the source). An o between digits, or a run of them
# after a digit before "%"
_OCR_ZERO_RE = re.compile(r"(?:(?<=\d)|(?<=\d\.))[oO]+(?=\d|\s*%)")


def _ocr_zeros(text: str) -> str:
    return _OCR_ZERO_RE.sub(lambda m: "0" * len(m.group(0)), text)


def allowed_numbers(message: str) -> set[str]:
    """The numbers the model was given (as written, "10.50" as "10.5"), the club numbers inside a range it was
    given, and 20yy for a "yy년" of the Korean."""
    message = _ocr_zeros(message)
    out = {_norm(n) for n in _NUMBER_RE.findall(message)}
    for a, b in _RANGE_RE.findall(message):                    # "(7-9,P,S)", "#5~9": the clubs in between
        if int(a) < int(b) <= 13:
            out |= {str(n) for n in range(int(a), int(b) + 1)}
    return out | {f"20{yy}" for yy in _YEAR2_RE.findall(message)}


def set_counts(message: str) -> set[str]:
    """The piece count of a wedge set its title / fixed facts name, kept when 2 to 6 (C65): the distinct lofts of the
    Fixed lines when 2 or more ("50 54 58 Degree Set" under a menu title is 3, 13488668518); else none when a title
    offers a set or a single club or a loft range, names 5 lofts or more (a picker's menu, not the set) or a loft
    above 64 (69°, 72°: not counted, so the count would be low); else the distinct lofts of the title and the Fixed
    lines when 2 or more, else of the wedge names. The lofts win when both
    are written: "52°/56°/60° GW SW" is 3, not 2 (13312222110); one loft is no count ("MI45 … AW SW" is 2,
    12748958116). 2026-11-17."""
    lines = [x for x in message.split("\n") if x.startswith(("Title:", "Fixed:"))]
    fixed = {m for x in lines if x.startswith("Fixed:") for m in _LOFT_RE.findall(x)}
    if len(fixed) >= 2:
        return {str(len(fixed))} if len(fixed) <= 6 else set()
    titles = [x for x in message.split("\n") if x.startswith(("Title:", "Title in Korean:"))]
    ranges = [m.group(0) for x in titles for m in _LOFT_CHAIN_RE.finditer(x)]
    if any(_MENU_RE.search(x) or _HIGH_LOFT_RE.search(x) for x in titles) \
            or any(len(re.split(r"[-~–]", r)) == 2 for r in ranges) \
            or len({m for x in titles for m in _LOFT_RE.findall(x)}) >= 5:
        return set()
    lofts = {m for x in lines for m in _LOFT_RE.findall(x)}
    names = {m for x in lines for m in _WEDGE_NAME_RE.findall(x)}
    n = len(lofts) if len(lofts) >= 2 else len(names)
    return {str(n)} if 2 <= n <= 6 else set()


def _count_phrase(n: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:set|pack) of {n}\b|\b{n}[- ](?:piece|wedges?|clubs?|lofts?)\b")


def _given(number: str, numbers: set[str]) -> bool:
    """The number is one the model was given, or the end of a run OCR glued together ("#418°" is #4, 18°)."""
    return number in numbers or (len(number) >= 2 and any(n.endswith(number) for n in numbers if "." not in n))


def batteries_included(text: str, in_box: bool = False) -> str | None:
    """What says the batteries come with the product (not true but of an accumulator that ships: power.py), None when
    nothing does. `in_box`: an item of the "What's included" list, where a battery named at all is in the box."""
    for clause in _CLAUSE_RE.split(text):
        said = _BATTERIES_INCLUDED_RE.search(clause) or (_BATTERY_IN_BOX_RE.search(clause) if in_box else None)
        if said and not _NO_BATTERIES_RE.search(clause):
            return said.group(0)
    return None


# a pest or health claim, never a store's to make (2026-12-11, the Home Scents pilot of 30: AN.J 4466842492's highlight
# "Designed to repel insects, purify air and remove moisture.", copied from the seller's 벌레퇴치,공기정화,습기제거; the
# Home Scents briefs forbid insect or mosquito repelling, air purifying, dehumidifying, rhinitis, asthma). Read in the
# Home Scents leaves only (packet's `no_claims`): a golf towel "absorbs moisture", an insole is "antibacterial"
_CLAIM_RE = re.compile(
    r"\brepel\w*\b[^.;!?]{0,40}?\b(?:insects?|bugs?|mosquito\w*|moths?|flies|pests?|ticks?)\b"
    r"|\b(?:insect|bug|mosquito|moth|pest)s?[- ](?:repell\w*|control|killer)\b"
    r"|\bpurif(?:y|ies|ying|ication|iers?)\b[^.;!?]{0,20}?\bair\b|\bair[- ]purif\w*"
    r"|\bdehumidif\w*|\b(?:remov|absorb|eliminat)\w*\s+(?:excess\s+|the\s+)?(?:moisture|humidity)\b"
    r"|\b(?:rhinitis|asthma|allerg(?:y|ies|ens?)|antibacterial|anti-bacterial|antiviral|sterili[sz]\w*)\b", re.I)


# a car as a use of a home scent (2026-12-11, the Home Scents pilot of 30: 18 of 25 drafts, "an air freshener for
# closets, cars, bathrooms and kitchens", AN.J 12334073986, its model name 차량용): the shop sells no car freshener (the
# category brief 50003356.md, the listing filter's car_freshener). Read in the Home Scents leaves only (`no_claims`): a
# golf travel cover fits "in a car boot"
_CAR_RE = re.compile(r"\b(?:cars?|vehicles?|automobiles?|automotive|dashboards?|air vents?|rear-?view mirrors?)\b",
                     re.I)
# ... never a warning ("not suitable for vehicles": a wax's melting point, 3464370020), and a car that is one item of a
# list of places leaves the list, the sentence stays ("an air freshener for closets, cars, bathrooms and kitchens"):
# uncar() before the check (2026-12-11, the review of the car check)
_CAR_WORDS = r"(?:car\s+interiors?|cars?|vehicles?)"
_CAR_WARNING_RE = re.compile(
    rf"\bnot\s+(?:suitable|recommended|made|meant|intended)\s+(?:for\s+use\s+)?(?:for|in)\s+(?:a\s+|the\s+)?{_CAR_WORDS}"
    rf"|\bkeep\s+(?:it\s+|them\s+)?(?:away\s+from|out\s+of)\s+(?:a\s+|the\s+|hot\s+|parked\s+)*{_CAR_WORDS}"
    rf"|\b(?:do\s+not|don't|never)\s+(?:leave|use|hang|place|keep|store)\b[^.;]{{0,40}}?\b{_CAR_WORDS}", re.I)
_CAR_ITEM_RE = re.compile(
    rf",\s*(?:the\s+|a\s+|your\s+)?{_CAR_WORDS}(?=\s*(?:,|\band\b|\bor\b))"
    rf"|,?\s+(?:and|or)\s+(?:in\s+)?(?:the\s+|a\s+|your\s+)?{_CAR_WORDS}\b"
    rf"|\b{_CAR_WORDS}\s*,\s*(?=\w)", re.I)


def uncar(text: str) -> str:
    """A home scent's sentence without a car named as one place of a list (above); the rest as it was."""
    out = _CAR_ITEM_RE.sub("", text)
    return re.sub(r"\s{2,}", " ", out) if out != text else text


def packet_free_problems(text: str, in_box: bool = False, battery_ships: bool = False,
                         batteries: str | None = None) -> list[str]:
    """The part of problems() that needs nothing the model was given: not English, a link / phone / price / markup
    shape, shop talk, talk about the listing (sweep.py runs it on stored descriptions, 2026-11-19). `in_box`: an item
    of the "What's included" list (batteries_included). `battery_ships`: the product's accumulator ships inside it
    (power.battery_ships), so a sentence saying the battery is included is true. `batteries`: the product's power
    ("removable" | "built_in" | "rechargeable", power.py; None: not checked), battery_contradiction."""
    out = []
    if HANGUL_RE.search(text) or _CJK_RE.search(text):
        out.append("not English")
    out += [name for name, rx in _SHAPES if rx.search(text)]
    banned = _BANNED_RE.search(text)
    if banned:
        out.append(f"shop talk: {banned.group(0)}")
    meta = _META_RE.search(text)
    if meta:
        out.append(f"about the listing: {meta.group(0)}")
    if not battery_ships and (said := batteries_included(text, in_box)):
        out.append(f"batteries included: {said}")      # dry cells never ship (2026-11-28)
    if said := battery_contradiction(text, batteries):
        out.append(f"battery against the product's power ({batteries}): {said}")      # 5826453998 (2026-11-30)
    return out


def problems(text: str, numbers: set[str], country: str | None, counts: set[str] | None = None,
             names: list[str] | None = None, in_box: bool = False, battery_ships: bool = False,
             batteries: str | None = None, no_claims: bool = False) -> list[str]:
    """Why this sentence or list item cannot be shown ([]: it can). `counts` (set_counts): a set's piece count,
    given only inside a count phrase. `names` (title_names): the title's names that hold a country word. `in_box`:
    an item of the "What's included" list. `battery_ships`, `batteries`: packet_free_problems. `no_claims`: a health
    or pest claim and a car as a use are cut (_CLAIM_RE, _CAR_RE, the Home Scents leaves)."""
    out = packet_free_problems(text, in_box, battery_ships, batteries)
    if no_claims and (claim := _CLAIM_RE.search(text)):
        out.append(f"health or pest claim: {claim.group(0)}")                         # 4466842492 (2026-12-11)
    if no_claims and (car := _CAR_RE.search(_CAR_WARNING_RE.sub(" ", text))):
        out.append(f"for a car: {car.group(0)}")                                      # 12334073986 (2026-12-11)
    counted = text
    for n in counts or ():
        counted = _count_phrase(n).sub(" ", counted)
    strange = sorted({n for n in _NUMBER_RE.findall(counted) if not _given(_norm(n), numbers)})
    if strange:
        out.append("numbers not in the source: " + ", ".join(strange))
    for m in _MADE_RE.finditer(text):
        said = m.group(1).split(". ")[0].strip(". ")
        if not country or said.lower() not in (country.lower(), *_ORIGIN_NAMES.get(country, ())):
            out.append(f"origin: {said}")
    if not any(x.startswith("origin: ") for x in out):
        named = text
        for name in names or ():
            named = named.replace(name, " ")                               # "Captain America" (10655682668)
        out += [f"origin: {c}" for c, rx in _NAMED_RE.items() if c != country and rx.search(named)]
    return out


def _clean(value: Any) -> str:
    return _SPACES_RE.sub(" ", value).strip() if isinstance(value, str) else ""


def settle(answer: Any, profile: dict[str, Any], pkt: dict[str, Any]) -> dict[str, Any]:
    """The model's answer -> {status, fields, html, dropped, conflicts}: what is shown and what was cut.
    status: ok (as answered) | trimmed (something cut) | fallback (the intro is the title)."""
    answer = answer if isinstance(answer, dict) else {}
    numbers, country = allowed_numbers(pkt["message"]), pkt["origin"]
    counts = set_counts(pkt["message"]) if profile.get("set_count") else set()
    names = title_names(pkt["title"]) + list(pkt.get("option_names") or [])
    dropped: list[dict[str, Any]] = []

    def bad(where: str, text: str) -> bool:
        if profile.get("imported") and not country and text.strip().rstrip(".").lower() == "imported":
            return False                            # the origin line of a garment whose country is not decided
        why = problems(text, numbers, country, counts, names, in_box=where == "included",
                       battery_ships=bool(pkt.get("battery_ships")), batteries=pkt.get("batteries"),
                       no_claims=bool(pkt.get("no_claims"))) or (
            ["too long"] if len(text) > (INTRO_MAX if where == "intro" else ITEM_MAX) else [])
        if not why and profile.get("no_measures") and (m := _MEASURE_RE.search(text)):
            why = [f"a size or a measurement: {m.group(0)}"]
        if why:
            dropped.append({"where": where, "text": text[:200], "why": why})
        return bool(why)

    intro: list[str] = []
    sentences = [s for s in _SENTENCE_RE.split(_clean(answer.get("intro"))) if s]
    if pkt.get("no_claims"):                        # a car as one place of a list leaves it (uncar, 2026-12-11)
        sentences = [uncar(s) for s in sentences]
    for s in sentences:
        if bad("intro", s):
            continue
        if len(" ".join(intro + [s])) > INTRO_MAX:
            dropped.append({"where": "intro", "text": s[:200], "why": ["intro too long"]})
            continue
        intro.append(s)
    if intro and intro[0] is not sentences[0] and intro[0].startswith("It "):
        intro[0] = pkt["title"].rstrip(".") + intro[0][2:]         # the sentence that named the product was cut
    status = "ok"
    fields: dict[str, Any] = {"intro": " ".join(intro)}
    if not fields["intro"]:
        fields["intro"], status = pkt["title"].rstrip(".") + ".", "fallback"
    for key, _, most in profile["lists"]:
        raw = answer.get(key)
        items = [x for x in map(_clean, raw if isinstance(raw, list) else []) if x]
        items = [uncar(x) for x in items] if pkt.get("no_claims") else items
        if key == "highlights":
            kept = [x for x in items if not bad(key, x)]
        else:                                       # one bad item: the list is not shown (a partial list misleads)
            kept = [] if any([bad(key, x) for x in items]) else items
        if len(kept) > most:
            dropped.append({"where": key, "text": f"{len(kept)} items, {most} at most", "why": ["too many"]})
            kept = kept[:most] if key == "highlights" else []       # the first 12 of 14 would hide the putter
        fields[key] = kept
    order = [key for key, _, _ in profile["lists"]]
    while _size(fields, order) > TOTAL_MAX and any(fields[k] for k in order):
        last = next(k for k in reversed(order) if fields[k])
        dropped.append({"where": last, "text": fields[last].pop()[:200], "why": ["description too long"]})
    if dropped and status == "ok":
        status = "trimmed"
    conflicts = [x for x in map(_clean, answer.get("conflicts") if isinstance(answer.get("conflicts"), list) else [])
                 if x][:10]
    return {"status": status, "fields": fields, "html": render(fields, profile), "dropped": dropped,
            "conflicts": conflicts}


def _size(fields: dict[str, Any], order: list[str]) -> int:
    return len(fields["intro"]) + sum(len(x) for k in order for x in fields[k])


def render(fields: dict[str, Any], profile: dict[str, Any]) -> str:
    """p, h3, ul, li; the text escaped; a line break between blocks (Google gets the text with the tags removed)."""
    out = [f"<p>{html.escape(fields['intro'], quote=False)}</p>"]
    for key, heading, _ in profile["lists"]:
        if fields.get(key):
            out.append(f"<h3>{html.escape(heading, quote=False)}</h3>")
            out.append("<ul>\n" + "\n".join(f"<li>{html.escape(x, quote=False)}</li>" for x in fields[key])
                       + "\n</ul>")
    return "\n".join(out)


# ---- the request -------------------------------------------------------------------------------------------------

def ask(model: "Model | Chain", system: str, message: str, answer_schema: dict[str, Any],
        usage: dict[str, dict[str, int]]) -> tuple[Any, str | None]:
    """One request -> (the parsed answer or None, the model that answered). A provider that is down is skipped (the
    chain rests it); a refusal, a cut answer or broken JSON from the last one is None: the caller's fallback.
    NoProvider: nobody answered at all."""
    providers: list[Model] = model.available() if isinstance(model, Chain) else [model]
    answered: str | None = None
    for n, m in enumerate(providers):
        try:
            reply = m.send(system, [{"role": "user", "content": message}], answer_schema)
        except ProviderDown as e:
            if isinstance(model, Chain):
                model.mark_down(m, str(e))
            continue
        answered = m.name
        mine = usage.setdefault(m.name, {})
        for k, v in reply.usage.items():
            mine[k] = mine.get(k, 0) + v
        if reply.stop_reason in ("refusal", "max_tokens"):
            continue                                 # the next provider tries
        try:
            return json.loads(reply.text), m.name
        except ValueError:
            continue
    if answered is None:
        raise NoProvider("no provider answered")
    return None, answered


# ---- the shop ----------------------------------------------------------------------------------------------------

def load_store(shop_dir: str) -> dict[str, dict[str, Any]]:
    """{key: its last description row}."""
    return _jsonl(os.path.join(shop_dir, "translation", STORE))


def _jsonl(path: str) -> dict[str, dict[str, Any]]:
    """{key: the last row of a .jsonl}; a torn last line (a run killed while writing) is ignored."""
    out: dict[str, dict[str, Any]] = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                    out[row["key"]] = row
                except (ValueError, KeyError, TypeError):
                    continue
    return out


def source_sha256(prepared: dict[str, Any], translated: dict[str, Any], blocks: list[dict[str, Any]],
                  vendors: dict[str, str] | None, tenant: str | None) -> str:
    """The hash of the packet a description is written from (a row's `source_sha256`; another one now: stale)."""
    return message_sha256(packet(prepared, translated, blocks, vendors, tenant))


def describe_product(prepared: dict[str, Any], translated: dict[str, Any], blocks: list[dict[str, Any]],
                     model: "Model | Chain", tenant: str | None, vendors: dict[str, str] | None, now: str,
                     usage: dict[str, dict[str, int]]) -> dict[str, Any]:
    """One product -> its description row (the model is asked once)."""
    name, profile = profile_of((prepared.get("source") or {}).get("category_id"))
    pkt = packet(prepared, translated, blocks, vendors, tenant)
    answer, by = ask(model, system_prompt(name), pkt["message"], schema(profile), usage)
    done = settle(answer, profile, pkt)
    if answer is None:
        done["dropped"].append({"where": "answer", "text": "", "why": ["no usable answer"]})
    return {"format": FORMAT, "key": prepared["key"], "status": done["status"], "profile": name,
            "source_sha256": message_sha256(pkt), "parts": part_hashes(pkt),
            "fields": done["fields"],
            "html": done["html"], "dropped": done["dropped"], "conflicts": done["conflicts"],
            "origin": pkt["origin"], "origin_note": pkt["origin_note"], "left_out": pkt["dropped"],
            "by": by, "generated": "model", "at": now}


def run(shop: str, model: "Model | Chain | None", shops_root: str = SHOPS_ROOT,
        only: str | Collection[str] | None = None,
        limit: int | None = None, published: bool = False, force: bool = False,
        clock: Any = time.gmtime) -> dict[str, Any]:
    """Describe the shop's products that are ready and translated and have no description yet. `only`: this key
    (a product already in the shop too: naming it is the go-ahead). Without it, products already in the shop are
    left alone unless `published`. `model` None: nothing is asked, the report says what would be. `only` may be
    several keys (each named: the go-ahead for it)."""
    wanted = {only} if isinstance(only, str) else set(only or ())
    import publish
    tenant = shop_stores.STORES[shop_stores.StoreId(shop)].publisher
    shop_dir = os.path.join(shops_root, shop)
    prepared = _jsonl(os.path.join(shop_dir, "prepared", "products.jsonl"))
    translated = _jsonl(os.path.join(shop_dir, "translation", "translated.jsonl"))
    store = load_store(shop_dir)
    in_shop = set(publish.Shop(shop, shops_root).ledger())
    vendors = publish.vendor_spellings({}, shop=shop)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", clock())
    usage: dict[str, dict[str, int]] = {}
    rows: list[dict[str, Any]] = []
    stale: list[str] = []
    waiting: list[str] = []
    for key in sorted(prepared):
        p, t = prepared[key], translated.get(key) or {}
        if wanted and key not in wanted:
            continue
        if p.get("status") != "ready" or t.get("status") != "translated":
            continue
        if key in in_shop and not (published or only):
            continue
        blocks = load_blocks(shop_dir, p["product"])
        have = store.get(key)
        if have and not force:
            if have.get("source_sha256") != source_sha256(p, t, blocks, vendors, tenant):
                stale.append(key)
            continue
        if model is None or (limit is not None and len(rows) >= limit):
            waiting.append(key)
            continue
        row = describe_product(p, t, blocks, model, tenant, vendors, now, usage)
        os.makedirs(os.path.join(shop_dir, "translation"), exist_ok=True)
        append_line(os.path.join(shop_dir, "translation", STORE), json.dumps(row, ensure_ascii=False, sort_keys=True))
        rows.append(row)
    status: dict[str, int] = {}
    for r in rows:
        status[r["status"]] = status.get(r["status"], 0) + 1
    usage = {name: u for name, u in usage.items() if any(u.values())}
    dollars, unpriced = translate.cost(usage)
    lines = [f"describe {shop}: {len(rows)} described: {status or 'none'}; waiting {len(waiting)}; "
             f"stale (source changed, kept) {len(stale)}; tokens {usage or 0}, cost ${dollars:.4f}"
             + (f" (+ {', '.join(unpriced)}: no price set)" if unpriced else "")]
    for r in rows:
        if r["status"] != "ok" or r["origin_note"] or r["conflicts"]:
            lines.append(f"  {r['key']}: {r['status']}"
                         + "".join(f"; cut {d['where']}: {', '.join(d['why'])}" for d in r["dropped"][:4])
                         + (f"; {r['origin_note']}" if r["origin_note"] else "")
                         + (f"; conflicts: {' | '.join(r['conflicts'][:3])}" if r["conflicts"] else ""))
    lines += [f"  stale {k}" for k in stale[:20]]
    if isinstance(model, Chain):
        lines += [f"  {e}" for e in model.events]
    if not only:                                     # a job's one-product run: its event carries this
        with open(os.path.join(shop_dir, "translation", REPORT), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return {"rows": rows, "report": lines, "usage": usage, "waiting": waiting, "stale": stale}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write the shop's product descriptions (one model request a product).")
    ap.add_argument("shop")
    ap.add_argument("--shops-root", default=SHOPS_ROOT)
    ap.add_argument("--only", help="this product only (a product already in the shop too): its key, Naver product id, "
                    "handle or link")
    ap.add_argument("--limit", type=int, help="ask the model for at most N products")
    ap.add_argument("--published", action="store_true", help="products already in the shop too (the next publish.py "
                    "run then sends them: the owner's go-ahead first)")
    ap.add_argument("--force", action="store_true", help="ask again for a product that has a description")
    ap.add_argument("--offline", action="store_true", help="ask nothing: report what would be asked")
    ap.add_argument("--packet", action="store_true", help="with --only: print what the model would be given")
    add_ref_flags(ap)
    args = ap.parse_args(argv)
    shop_dir = os.path.join(args.shops_root, args.shop)
    prepared = _jsonl(os.path.join(shop_dir, "prepared", "products.jsonl"))
    only: list[str] | None = None
    if args.only or selection_asked(args):            # refs -> keys; --only's comes first
        only = keys_from_args(ap, args, args.shop, [args.only] if args.only else [], args.shops_root)
        args.only = only[0] if args.only else None
    if args.only and args.only not in prepared:
        ap.error(f"--only {args.only}: no such product key in {args.shop} (the whole key, shop:source:channel:id)")
    if args.packet:
        if not args.only:
            ap.error("--packet needs --only KEY")
        import publish
        p = prepared[args.only]
        t = _jsonl(os.path.join(shop_dir, "translation", "translated.jsonl")).get(args.only) or {}
        tenant = shop_stores.STORES[shop_stores.StoreId(args.shop)].publisher
        print(packet(p, t, load_blocks(shop_dir, p["product"]), publish.vendor_spellings({}, shop=args.shop), tenant)["message"])
        return 0

    def body() -> int:
        try:
            model = None if args.offline else build_chain(translate.keys_from_env())
            r = run(args.shop, model, args.shops_root, only=only, limit=args.limit, published=args.published,
                    force=args.force)
        except (TranslateError, NoProvider) as e:
            print(f"describe: {e}", file=sys.stderr)
            return 2
        print("\n".join(r["report"]))
        return 0
    if args.offline:                                 # asks nothing, writes nothing but its report: no lock
        return body()
    return locked(args.shops_root, args.shop, "describe.py", body, "describe")         # not while a job runs


if __name__ == "__main__":
    sys.exit(main())
