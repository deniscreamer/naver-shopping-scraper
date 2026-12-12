"""Transform: one collected product (an example_99 line) -> a prepared product for one shop. Pure, offline,
deterministic: no AI, no network, no English. Korean stays Korean; `texts` lists every Korean text the
translation stage must translate. The collected line is never changed.

Why each rule (research 2026-11-05: 23 collected products, 13 of them compared one to one with what the
naver-harvester published, and its 60 published products):

  * prices: krw = the product's price + the variant's extra_price (the page's own answer); usd = KRW rounded up to
    the cent at the shop's rate (kept in the record; Shopify's cost and price are made at publication by
    shop_pricing); no compare-at, not taxable. Our extra_price gave the harvester's
    published price for 191 of 191 variants of 6 products, so option names are never parsed for money.
  * options: the option groups but CUSTOM / SIMPLE (COMBINATION here), the observed rows only (a GVTOUR set: 69 rows, not 360), sold-out rows kept
    (available false). An axis with one value across the rows becomes a fact; one row -> no options (one default
    variant) and its values become facts. An axis about writing a review / a coupon is a Naver price trick, not a
    product option: dropped, the rows without that discount kept (the harvester published one as "Photo review
    discount").
  * SKU: the harvester's recipe (391 of 391): sha256 of {schemaVersion, sourceId, tenantOfferKey} as compact JSON
    with sorted keys; sourceId "observed:" + the Korean option tuple as compact JSON, or the product id.
  * spec rows shown: all but 상품번호, 제조일자, 유효일자, Naver promotions (이벤트, 사은품: points, coupons; 11 of the 60 shop
    products showed them) and pointers ("상세페이지 참조": no value; 7 of 60).
  * variants: the category's choice (transform_shops paid_variants; off by default), made from the page's options.
  * attributes (attributes.py): what the seller states that a shop may split a category by (gender: the variants,
    the 성별 row, the title), with its evidence -> product.attributes; the shop's sections are not decided here
    (placement.py, the last stage before Shopify; the owner 2026-11-08).
  * brand: the 브랜드 row / brandName (never 기타, "other"), else the manufacturer (never Naver's M0000000 or a
    pointer); none ->
    run_transform's brand_fallback.
  * text fields (a name on a tag) -> personalization; add-ons on sale and in stock: free ones, paid ones too
    with the category's paid_addons (price in KRW and USD); a (필수) group is required.
  * held (not published, kept with codes): collect_incomplete, price_unknown, no_variants,
    options_unaligned, options_lost, axes_over_3, specs_folded, no_images, images_over_50, single_only, not_wedge_set, heads_only,
    variants_by_owner (2026-11-25); in every category (the owner 2026-11-28) random_design, knock_off,
    made_to_order (a variant left out instead: notes random_variants_left_out, made_to_order_left_out); in every
    category (the owner 2026-11-28, power.py) laser_device, radio_device, mains_220v, battery_only,
    each sold anyway in a category whose CategoryRules.power_ok names it (dry cells and loose batteries: note
    batteries_removed, the payload's BATTERY_NOTE; an accumulator ships in the device);
    run_transform adds agency_no_brand and knock_off (a brand + 스타일 / 느낌 / st) (all of them: scripts/TRANSFORM.md "Held codes"). More combinations than the shop's
    cap: the first ones are offered, every option value kept (note variants_capped).
  * notes (never block): shipping_paid, overseas_shipping (a shop with the price rule puts a PAID / UNIT_QUANTITY_PAID
    fee into the purchase: shop_pricing),
    brand_fallback (no brand and no manufacturer stated: run_transform takes one from the
    title, the origin's importer, the images' text, or 노브랜드; brand_fallback.py),
    option_name_placeholder (선택 / 선택2 / 옵션: named from the values in translation),
    paid_addons_left_out, paid_variants_left_out, title_names_one_variant, purchase_agency, price_name_mismatch,
    title_word_unproven (a seller's word on every title its page never backs: 단조 of 102454334; spec_variants),
    axes_repeated / slot_rows_merged (rows left out: an echoed axis, a picker's repeats and orders; 2026-11-17),
    no_choice_dropped (a "선택안함" / "없음" value is no version, an axis of it at +0 and the rest paid an add-on left
    out: CategoryRules.no_choice_out, 2026-11-19 / 2026-11-20),
    fire_starters_removed / fire_starter_variants_left_out (matches or a lighter come with the product / a variant
    adds them: taken out, the description says so; every shop, fire_starters.py, 2026-12-07),
    hand_from_description (Amazon's "Hand Orientation: Left": spec row 사용방향 왼손용),
    specs_by_owner / specs_by_owner_unused (run-level, run_transform.apply_specs_by_owner: the owner's row of one
    product from <shop>/specs_by_owner.json, 2026-11-18),
    variants_left_out_by_owner / variants_by_owner_unused (prepare's owner_variants: the owner's variants left out of
    one product from <shop>/variants_by_owner.json, 2026-11-25),
    sizes_by_owner / sizes_by_owner_unused (prepare's owner_sizes: the same entry's "sizes" block, the owner's word on
    how one product is sized: gender, read_as, same_as, size; 2026-11-25),
    photos_incomplete, reviews_none_chosen, reviews_cleaned (review_clean.py: kept, by grade, trimmed), measures_from_images / weights_bound / weights_unbound
    (the stated weights bound per variant / variants left at the heaviest: _bound_weights) / set_parts_sum (the
    variants whose set weighs its parts' sum, they leave weights_bound / _unbound: _summed_notes) / description_images_missing / _stale / _failed / _partial (the category's
    description_images switch: the package fields the description states or its parts compose, in place of the
    category default; description_measures.py).

    from transform import prepare
    from transform_shops import rules_for
    prepared = prepare(line, rules_for("fairwardgolf"), run="50002788-20261105T193000Z", line_no=1)
"""
import copy
import functools
import hashlib
import json
import os
import re
from collections import Counter
from typing import Any, Callable, Mapping, Sequence, TypedDict

import apparel_sizes
import attributes
import brand_fallback
import character_ip
import listing_filter
import fire_starters
import holder_measures
import jar_measures
import power
import shoe_sizes
from description_clean import body_notes, clean, clean_images, decode_line, picked_switches
from description_images import current, image_rows
from description_measures import (COMPOSED, FIELDS, KEYS, LONG_UNITS, NUMBER_CONF, OTHER_ITEMS, OWN_ITEM, PIECE_G,
                                  SOURCE, one_piece_weight,
                                  bands, bind_weights, check_pair_of, compose_by_count, composition_count, container_in,
                                  container_listed, distinct_weights, joined_lines, package_for, pair_weight,
                                  product_over_package, profile_for, read_rows, set_parts)
from naver_variants import choose_variants
from package_measures import (CategoryDefaultsInvalid, count_band, count_kind, current_bands, current_defaults,
                              default_field, default_kind, load_table, lofts, off_count, on_scale, pack_count, pack_of,
                              pack_max, package_kind, row_unit, row_version)
from spec_variants import (check_specs, hide_title_model_rows, title_cut, title_lofts_not_sold, title_one_variant,
                           title_variant_tail, title_word_unproven)
from review_clean import clean_reviews, cut_battery_in_box
from shop_pricing import CHOUX_HOME_SCENTS, set_rule
from shop_types import (CollectedLine, PreparedAddon, PreparedImage, PreparedPack, PreparedPersonalization,
                        PreparedProduct, PreparedRating, PreparedSource, PreparedVariant)
from transform_shops import CategoryRules, ShopRules

FORMAT = "prepared/5"           # 2 (2026-11-07): package fields may carry how / quote / flags / compared;
                                 # product.description_images_text (run_transform); 3 (2026-11-08): no shop
                                 # leaves, product.attributes instead (the shop's sections: placement.py);
                                 # 4 (2026-11-08): reviews sanitized (review_clean.py): text_ko cleaned,
                                 # text_original_ko, text_cut, text_grade, text_quality; every review kept
                                 # (its score) but sponsored ones; 5 (2026-11-10): package confidence 1-5 (1-3
                                 # before), a field may be `source: composed` with parts / baseline / refused
MAX_AXES = 3                       # Shopify options per product
MAX_IMAGES = 50
HIDDEN_ROWS = {"상품번호", "제조일자", "유효일자", "이벤트", "사은품", "인증정보"}   # 인증정보: purchase-agency / KC legal text
# 유효일자: a template's "2999.12.31." shown as "Expiration Date" (the stand-bag 100 review, 2026-11-27, 13720072989)
_AGENCY_RE = re.compile(r"\(?\s*(?:해외\s*)?구매\s*대행\s*\)?")             # 원산지 "일본산(구매대행)", "해외구매대행"
_DELIVERY_NOTE_RE = re.compile(r"배송\s*메[세시]지")                         # a row asking for a delivery note
# a seller's contact note, never a product (2026-11-15, the iron sets' review): a phone number or "(문의 ...)" in an
# option name ("샤프트 선택(문의010-7229-8779)"); an option value or add-on choice that only asks the buyer to call or
# write ("커스텀 오더는 톡톡 문의 부탁드립니다.", "특주주문시 연락주세요(02-2200-1633)"), its brackets aside
_PHONE_RE = re.compile(r"\(?\s*(?:문의|tel|☎)?\s*0\d{1,2}[-\s.]?\d{3,4}[-\s.]?\d{4}\s*\)?", re.I)
_CONTACT_PAREN_RE = re.compile(r"\([^()]*(?:문의|연락|톡톡)[^()]*\)")
_CONTACT_RE = re.compile(r"문의|연락\s*(?:주|바|부탁)|톡톡")


def _contact_only(text: str) -> bool:
    """An option value or add-on choice that is only a request to contact the seller."""
    core = _PHONE_RE.sub("", _CONTACT_PAREN_RE.sub("", text or "")).strip()
    if _CONTACT_RE.search(core):                   # ... and names nothing of the product (a club, a shaft, a count)
        return not re.search(r"아이언|샤프트|강도|플렉스|우드|드라이버|퍼터|웨지|\d", core)
    return bool(text and not core and _PHONE_RE.search(text))
_LABEL_DECOR_RE = re.compile(r"[★☆※]+|\(\s*필수\s*(?:선택)?\s*\)")             # "(필수)", "(필수선택)"
_REQUIRED_RE = re.compile(r"필수")
# "선택2", "옵션선택", "옵션+아이언커버.하프백" (2026-11-06): the name says nothing, the values do
# an axis named by the pack it sells, its values the scents (2026-12-11, the Home Scents expansion review: Aronica
# 12669131693 "40g 2P세트", 12727741503 "10gx3개" went out as option names beside "Set Size"): named from its values
_PACK_AXIS_NAME_RE = re.compile(r"^\s*\d+(?:\.\d+)?\s*(?:g|ml|ML|G)\s*(?:[x×*]?\s*\d+\s*(?:P|p|개입?|EA|ea|입))?\s*"
                                r"(?:세트|set|SET)?\s*$")
_PLACEHOLDER_NAME_RE = re.compile(r"^(?:선택|옵션)(?:사항|선택)?\s*\d*(?:\s*[+/].*)?$")
_BRACKETS_RE = re.compile(r"\s*[(\[][^()\[\]]*[)\]]")          # innermost: 원산지 "중국산((주)위스트OEM)"
_HEDGE_BRACKET_RE = re.compile(r"\(([^()]*제\s*3\s*국[^()]*)\)")    # 원산지 "미국산(미국 외 제3국)": the bracket hedges
_AGENCY_WORD_RE = re.compile(r"구매\s*대행")
# a seller's numbering in front of a shown value / add-on: "선택1 9도SR", "선택3) ...", "1-1.남성 장갑", "6.쇼핑백"
_NUMBERING_RE = re.compile(r"^(?:(?:선택|옵션|택)\s*\d+\s*[).:\-]?|\d+(?:-\d+)?[.)](?!\d))\s*")   # 택1 (2026-11-07)
# a seller's tag in front of every value ("[당일출고] 스틸 샤프트 (S) SPEC", 8958060680) or of an option name
# ("(선택)샤프트/드라이버/아이언", 13553116678): not part of what is chosen (2026-11-06)
_LEAD_TAG_RE = re.compile(r"^\s*([\[(【][^\])】]{1,12}[\])】])\s*")
# a seller's letter marker in front of every value ("A:그레이", "B:레드"; the stand-bag 100 review, 2026-11-27,
# 12276073493): one Latin letter and ":" or ")", only when every value of the axis carries one
_LETTER_MARK_RE = re.compile(r"^[A-Za-z]\s*[:)]\s*(?=\S)")
# the seller's item number in a value ("Navy/싱글 「3295」", "Navy/싱글 (3295)") under an option name that says so
# ("칼라/스트랩 「상품 번호」"; the stand-bag 100 review, 2026-11-27, 13454840028): the number goes from the shown value
# and the mark from the name
_ITEM_NO_NAME_RE = re.compile(r"상품\s*번호")
_ITEM_NO_MARK_RE = re.compile(r"\s*[「(\[]\s*상품\s*번호\s*[」)\]]\s*")
_ITEM_NO_VALUE_RE = re.compile(r"\s*(?:「\s*[A-Za-z0-9_\-]{1,12}\s*」|\(\s*\d{3,6}\s*\))\s*$")
_CHOOSE_TAG_RE = re.compile(r"^\s*[\[(]\s*(?:선택|필수|옵션)\s*[\])]\s*")
# a bracket about the packaging in an option name (2026-11-30, 13076632750 "색상 (쇼핑백 랜덤 출고)": a random shopping
# bag's colour, not the device's): out of the shown name; _random_said reads no random there either
_PACKAGING_WORD = r"쇼핑\s*백|포장지|선물\s*포장|봉투"
_PACKAGING_NOTE_RE = re.compile(r"\s*[(\[][^)\]]*(?:" + _PACKAGING_WORD + r")[^)\]]*[)\]]\s*")
# a seller's promotion in an option name (2026-12-11, the Home Scents pilot of 5: Raffineur 9455050849 "향기 선택 (2개
# 이상 구매시 할인)" shown as "Scent (Discount on 2+ pcs)"): the Naver store's multi-buy discount, which our store does not
# give, out of the shown name
_PROMO_NOTE_RE = re.compile(r"\s*[(\[][^)\]]*(?:할인|이상\s*구매|무료\s*배송|적립|쿠폰)[^)\]]*[)\]]\s*")
_COUNT_ROW_RE = re.compile(r"^\s*(\d{1,2})\s*개")                    # 총클럽개수 "3개"
_POINTS_RE = re.compile(r"포인트|적립|쿠폰|할인|페이|마일리지|캐시")     # a promotion, not a thing in the box
_AREA_WORD_RE = re.compile(r"제주|도서|산간|지역|섬")
# a club count in the title / 모델명: "[3PCS]", "(3종)", "하프세트(5P)", "12pc"; not the "1pcs" of "10+1pcs". A bare "P"
# glued to a model word is no count (2026-11-17, the wedge-set review C37: Yamato "D3P", Maruman "NX-1 P/A", the
# agency marker "db4P", "#8P", "J1P-S00"): a bare P after a Latin letter, "#" or "-" is not read ("NX-1 P/A"
# by its "-"); the other units are as before ("Degree-3PCS", "[11PCS/클럽만]", "[3P/클럽만]" stay counts)
_PIECES_RE = re.compile(r"(?<![\d.+])(?!(?<=[A-Za-z#\-])\d{1,2}\s*P(?![A-Za-z0-9]))"
                        r"(\d{1,2})\s*(?:PCS|Pcs|pcs|PC|pc|피스|종|P)(?![A-Za-z0-9])")
_HALF_SET_RE = re.compile(r"하프\s*세트")
# 2026-11-11 (300 sets): a club count in an option value ("4개 스틸 건백", "12개세트 카본 R", "10클럽", "12+볼백"), a
# typed numbered composition ("1> 드라이버"), set words that keep a listing a set, a women's set (its driver row)
_OPTION_COUNT_RE = re.compile(r"(?<![\d.+~])(\d{1,2})\s*(?:개(?![월입])|클럽|\+\s*(?:볼|캐디|골프|스탠드)\s*백)")
_NUMBERED_RE = re.compile(r"^\s*\d\s*[>)]\s*\S")
_KIND_RE = re.compile(r"드라이[버브]|우드|유틸|하이브리드|아이언|웨지|퍼터|\bIR\b|\bI\b|\d\s*[~\-]\s*(?:\d|[PAGS]W?\b)")
_SOFT_FLEX_RE = re.compile(r"(?<![A-Za-z])[LA](?![A-Za-z])|레이디")
_HARD_FLEX_RE = re.compile(r"(?<![A-Za-z])(?:R|S|SR|X)(?![A-Za-z])|남성")


def _closed_list(text: str, profile: Any) -> bool:
    """The clubs listed with no bag: three kinds or more down to the putter ("11.5L 5번유틸 7아이언 퍼터": 8437045488;
    "10.5R유틸4번R8아이언R퍼터": 10208717296), or two kinds or more with a count ("드라이버 10.5도 R, 아이언 6개":
    12999322418; the typed "드라이버+8개아이언 9개 구성": 12931412033; 2026-11-11)."""
    if not text or profile.container_word.search(text) or not profile.kind_word:
        return False
    kinds = {w for w in profile.kind_word.findall(text)}
    return len(kinds) >= 3 and "퍼터" in kinds \
        or len(kinds) >= 2 and composition_count(text, profile) is not None   # (the driver often a loft: "10.5R")


_SET_OPTION_RE = re.compile(r"세트|풀\s*세트|볼\s*백|캐디\s*백|골프\s*백|건\s*백|스탠드\s*백")
_CLOSED_TITLE_RE = re.compile(r"[\[(]\s*(?:드라이버|우드|유틸|아이언)[^\])]*\+[^\])]*[\])]")
_IRONS_RE = re.compile(r"^\s*(?:\d{1,2}|[PAGSW])(?:\s*,\s*(?:\d{1,2}|[PAGSW]|PW|AW|SW)){3,}\s*$")
_SET_RE = re.compile(r"세트|풀\s*세트|\d\s*(?:PCS|pcs|피스|개)")
_LADIES_RE = re.compile(r"여성|레이디|ladies|우먼|women", re.I)
_MENS_RE = re.compile(r"남성|남자|men'?s(?!.*women)|남녀", re.I)
# 원산지 brackets naming the parts' own countries ("미국산(핑(미국) 미즈노(일본) 웨지퍼터(중국))", 2026-11-07)
_COUNTRY_RE = re.compile(r"미국|일본|중국|한국|국산|대만|베트남|태국|인도네시아|말레이시아|홍콩|필리핀|멕시코|USA|Japan|China",
                         re.I)
# add-on codes of a seller's catalogue: "[G192]01_미즈노 클럽 렌치" (13462927626)
_ADDON_CODE_RE = re.compile(r"^\s*\[[A-Za-z]{0,3}\d{2,6}\]\s*(?:\d{1,3}[_.)]\s*)?")
# Amazon's own axis labels that name nothing ("Style Name" over "SILVER 50/54/58 Degree", 2026-11-17, the wedge
# pilot): named from the values in translation, as 선택 / 옵션
_AMAZON_AXIS_RE = re.compile(r"^(?:style|style name|pattern|pattern name)$", re.I)
# an axis named by the product's own noun ("캐디백" over 블랙 / 화이트 / 실버 / 오렌지, Bushnell 13822857342; the stand-bag
# 100 review, 2026-11-27: shown "Golf Bag: Black"): named from its values, as 선택 / 옵션. Per Naver category: in a full
# set (50002788) a 캐디백 axis is the set's bag, its name says what the colour is of
_PRODUCT_NOUN_AXES = {"50002791": re.compile(r"^\s*(?:캐디백|골프백|스탠드백|골프\s*가방)\s*$")}
# a colour axis whose values are all bare numbers or codes ("01" ... "06", PGM 6035160323; the stand-bag 100 review,
# 2026-11-27): held option_values_unnamed. Per Naver category (two of the shop's other categories have such an axis:
# a knit 11439587112 "072 / 474", pants 8116691038 "JE8293": left to the owner's word)
_UNNAMED_COLOUR_HELD = {"50002791"}
# a title naming both genders or 공용 over a one-gender 성별 row: unisex, and the row shown 남녀공용 (attributes.decide's
# title_unisex_over_row; the stand-bag 100 review, 2026-11-27: 10714810361, 10936503751). Per Naver category: the shop
# has 12 more such products in categories split by gender (shoes 50001740, rainwear 50002816, tees 50002796, a full
# set 50002788), where unisex changes the section or the sizes: the owner's word first
_UNISEX_TITLE_OVER_ROW = {"50002791"}
_BARE_CODE_RE = re.compile(r"^\s*[A-Za-z]{0,3}[-_ ]?\d{1,6}[A-Za-z]?\s*$")
_COLOUR_AXIS_RE = re.compile(r"^(?:색상|컬러|칼라|color|colour)$", re.I)
# a title offering N colours ("글로우캔들 - 4컬러") on a product with no option at all (2026-12-10, the Sculptural 100
# review: Honey Flamingo 10525455038, Naver takes no colour, only a message to the seller): held choice_in_text_only.
# The title and page title only: an OCR "6 color" row of a no-option product is a cross-sell (coasters 10394074368)
_COLOURS_UNOFFERED_RE = re.compile(r"(?<![\d.])(?:[2-9]|1\d)\s*(?:컬러|칼라|색상|colou?rs?(?![a-z]))", re.I)
_COLOUR_WORD_RE = re.compile(r"블랙|화이트|레드|블루|그레이|네이비|실버|골드|핑크|그린|옐로|오렌지|퍼플|브라운|베이지|민트|"
                             r"아이보리|카키|와인|black|white|red|blue|gray|grey|navy|silver|gold|pink|green", re.I)
# An Amazon axis label of one kind over values of another ("Shaft Material" over "TALL LENGTH (PLUS 1 INCH)",
# AGXGOLF 13390487313, 2026-11-18): a placeholder named from its values in translation. One value saying the name's
# kind keeps it ("Steel - 1 Inch Shorter", Ram 12079165169; "합금(Alloy Steel)", TaylorMade 9703030793; "Left" under
# "Hand Orientation", 13164548371). Name kinds only where the shop has a real Latin axis of that name (material,
# flex, hand); length and loft judge values only. The colour words whole words here: "red" is no colour in "Preferred".
_AXIS_NAME_KINDS = {
    "material": re.compile(r"\bmaterial\b", re.I),
    "flex": re.compile(r"^(?:club |shaft )?flex$", re.I),
    "hand": re.compile(r"\bhand(?:edness| orientation)?\b", re.I),
}
_AXIS_VALUE_KINDS = {
    "material": re.compile(r"\b(?:steel|graphite|carbon|alloy|titanium)\b|스틸|카본|탄소|합금|그라파이트|티타늄", re.I),
    "length": re.compile(r"\blength\b|\binch(?:es)?\b|인치|\d\s*cm\b", re.I),
    "flex": re.compile(r"(?<![A-Za-z])(?-i:L|A|R|SR|S|X|TX)(?![A-Za-z])|\b(?:regular|stiff|senior|ladies|lady)\b|강도",
                       re.I),
    "hand": re.compile(r"\b(?:left|right)\b|\b[LR]H\b|왼손|오른손|^\s*(?-i:[LR])\s*$", re.I),   # a bare L / R under a hand name
    "loft": re.compile(r"\d\s*(?:°|도|deg(?:ree)?s?\b)", re.I),
    "colour": re.compile(r"블랙|화이트|레드|블루|그레이|네이비|실버|골드|핑크|그린|옐로|오렌지|퍼플|브라운|베이지|민트|아이보리|카키|"
                         r"와인|\b(?:black|white|red|blue|gray|grey|navy|silver|gold|pink|green)\b", re.I),
}


def _axis_misnamed(name: str, values: list[str]) -> bool:
    """A Latin axis name of exactly one kind (_AXIS_NAME_KINDS) that no value says, while every value says one same
    other kind (_AXIS_VALUE_KINDS). A Hangul name is never judged (the model and the dictionary name it)."""
    if not values or re.search(r"[가-힣]", name):
        return False
    named = [k for k, rx in _AXIS_NAME_KINDS.items() if rx.search(name.strip())]
    if len(named) != 1 or any(_AXIS_VALUE_KINDS[named[0]].search(v) for v in values):
        return False
    return any(all(rx.search(v) for v in values) for k, rx in _AXIS_VALUE_KINDS.items() if k != named[0])


# an axis named by the product's model code (the pilot of 30 of 50002814, 2026-11-30: Dormie 11863876681's colour
# axis is "T200", its 품번 row "T200", 모델명 "T200 거리측정기"; the store showed "T200: White / Gray"): the name says
# nothing of the choice, so the translation names it from its values. A code equal (spacing and case aside) to the
# 품번 / 모델명 value or to that value's first word, or a bare Latin+digits code with no Hangul the title also writes
_MODEL_CODE_RE = re.compile(r"^(?=[^가-힣]*[A-Za-z])(?=[^가-힣]*\d)[A-Za-z0-9][A-Za-z0-9\-_.]{1,19}$")
_MODEL_CODE_ROWS = ("품번", "모델명")


def _model_code_axis(name: str, spec_rows: list[dict[str, Any]], title: str) -> bool:
    if re.search(r"[가-힣]", name or "") or not (name or "").strip():
        return False
    flat = re.sub(r"\s+", "", name).casefold()
    for r in spec_rows:
        value = (r.get("value") or "").strip()
        if r.get("label") in _MODEL_CODE_ROWS and value and flat in (re.sub(r"\s+", "", value).casefold(),
                                                                       value.split()[0].casefold()):
            return True
    return bool(_MODEL_CODE_RE.match(name.strip())) and flat in re.sub(r"\s+", "", title or "").casefold()


# The one value of an axis that is the model's name says no choice (2026-11-30, the review of the 92 published
# rangefinders: Voice Caddie L5 Star Wars 6202633616 "보이스캐디/L5 레이저 거리측정기 스타워즈", 모델명 "L5레이저거리측정기",
# its one 색상 value "(L5)": the store showed "Color: L5"): no fact, the product's one Standard variant. Under a colour
# name only (색상 / 컬러 / color: also "XJ3" 6580544648, "JP8387" 13642984160), by the test of an axis named by the
# model code (_model_code_axis), never a size ("3XL", "95", "M") nor a value with Hangul: a size or a type kept
# ("115-135cm" 13136672548, "7i" 10393592170, "G3 elfa full set" 10366049932).
# An axis named 모델 (model) whose every value is a colour (2026-11-30, the same review: 8262396351 "골프거리측정기 미니
# ... 핀더뷰플러스", 모델: "1.White" / "2.Grey", the store showed "Model: White / Grey") is named 컬러 like a colour axis
# under a product noun, never beside another colour axis. Every word of every value a colour ("화이트블랙", "라이트베이지",
# "아이보리 (크림화이트)"): not 모델 over models (Nikon 5535728774 "Coolshot 20i ..."), models named with a colour
# ("PF210(블루)" / "PF2E(화이트)" 7858513645, "레드컬러 EM-01" 5843929397, "IXG2000 PRO 블랙" 11619210063) nor a model
# word that starts with one ("블랙옵스+크롬 GEN7 풀세트 11개", Callaway Black Ops 10737373975).
_MODEL_AXIS_RE = re.compile(r"^(?:모델|모델명|모델\s*선택|model)$", re.I)
_COLOUR_END_RE = re.compile(r"(?:" + _COLOUR_WORD_RE.pattern + r")(?:우|색)?$", re.I)
_LATIN_COLOUR_RE = re.compile(r"black|white|red|blue|gr[ae]y|navy|silver|gold|pink|green|yellow|orange|purple|brown|"
                              r"beige|mint|ivory|khaki|wine", re.I)


def _colours_only(value: str) -> bool:
    words = re.findall(r"[가-힣]+|[A-Za-z]+|\d+", value or "")
    return bool(words) and all(_LATIN_COLOUR_RE.fullmatch(w) if w.isascii() and w.isalpha()
                               else bool(re.fullmatch(r"[가-힣]+", w)) and bool(_COLOUR_END_RE.search(w)) for w in words)


_SIZE_CODE_RE = re.compile(r"^\d*X{0,3}[SML]$|^\d+(?:\.\d+)?$", re.I)


def _model_code_value(value: str, spec_rows: list[dict[str, Any]], title: str) -> bool:
    return not _SIZE_CODE_RE.match((value or "").strip()) and _model_code_axis(value, spec_rows, title)


_GIFT_RE = re.compile(r"사은품|증정")
# a value that only points to the description (server/naver_shopping/parsers.py _SEE_DESCRIPTION_RE, 2026-11-01)
_POINTER_RE = re.compile(
    r"^[\[(]?\s*(?:상품|제품)?\s*상세\s*(?:페이지|설명|정보|이미지)?\s*(?:에|란)?\s*(?:별도\s*)?"
    r"(?:참조|참고|표기|표시|확인)\s*[\])]?\s*\.?$|^\S+\s*항목\s*(?:참조|참고)\s*\.?$")
_PROMO_AXIS_RE = re.compile(r"리뷰|후기|쿠폰|적립")       # 리뷰 작성 O / X: -5,000 KRW for a promised review


class Prepared(TypedDict):
    format: str
    key: str
    shop: str
    status: str                    # ready | held
    held: list[dict[str, str]]
    notes: list[dict[str, str]]
    source: PreparedSource
    product: PreparedProduct          # shop_types.py
    texts: list[dict[str, str]]


def text_id(kind: str, ko: str) -> str:
    """The same Korean text of the same kind has the same id in every product and every run."""
    return f"{kind}:{hashlib.sha256(ko.encode()).hexdigest()[:16]}"


def usd(krw: int, krw_per_usd: int) -> str:
    """KRW -> USD rounded up to the cent, as a string ("1970.00")."""
    cents = -(-krw * 100 // krw_per_usd)
    return f"{cents // 100}.{cents % 100:02d}"


def sku(prefix: str, key: str, source_id: str) -> str:
    canonical = json.dumps({"schemaVersion": "fairwardgolf-sku/v1", "sourceId": source_id, "tenantOfferKey": key},
                           ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return prefix + hashlib.sha256(canonical.encode()).hexdigest()[:24]


def _pointer(value: str | None) -> bool:
    parts = [p.strip() for p in (value or "").split("/")]
    return bool(parts) and all(_POINTER_RE.match(p) for p in parts)


SHOPIFY_MAX_VARIANTS = 100                         # set_pricing.SHOPIFY_VARIANTS: a product's variants
SHOPIFY_MAX_OPTIONS = 3                            # set_pricing.SHOPIFY_OPTIONS: a product's option axes


def _drop_promo_axes(names: list[str], rows: list[dict[str, Any]]) -> tuple[list[int], list[dict[str, Any]]]:
    """Axis indexes to keep, and the rows left once a review / coupon axis is gone (per remaining tuple, the row
    with the highest price: the one without the discount)."""
    promo = [i for i, n in enumerate(names)
             if _PROMO_AXIS_RE.search(n) or all(_PROMO_AXIS_RE.search(r["options"][i]) for r in rows)]
    keep = [i for i in range(len(names)) if i not in promo]
    if not promo:
        return keep, rows
    best: dict[tuple[str, ...], dict[str, Any]] = {}
    for r in rows:
        k = tuple(r["options"][i] for i in keep)
        if k not in best or (r["price"] or 0) > (best[k]["price"] or 0):
            best[k] = r
    return keep, list(best.values())


# a free gift chosen by the buyer, not a version of the product (2026-11-18, the chipper review: Missile 10421264752
# sold as 7 variants "휠라 양피장갑 왼손 19호 ... 25호 1장" under the axis 사은품, one price): where the category says so
# (CategoryRules.gift_axis_out: chippers) the axis is left out, one row per remaining tuple. The axis's name says gift
# (사은품 / 증정) and names no product choice (옵션 / 구성: "옵션+사은품 하프백" offers the set itself), or every value
# starts with the gift word; a gift priced apart is a choice and stays.
_GIFT_AXIS_RE = re.compile(r"사은품|증정|리뷰\s*이벤트")   # 리뷰이벤트: a review event's gift (7460229681, 2026-12-06)
_GIFT_VALUE_RE = re.compile(r"^\W*(?:\d+\s*[.)]\s*)?(?:사은품|증정)")
_PRODUCT_AXIS_RE = re.compile(r"옵션|구성")


def _drop_gift_axes(names: list[str], keep: list[int], rows: list[dict[str, Any]]) \
        -> tuple[list[int], list[dict[str, Any]], str | None]:
    """Axis indexes to keep, the rows left once a free-gift axis is gone (per remaining tuple its first row, whatever
    is in stock, so its source_id / SKU / variant id stay when one gift size sells out (the review of 569b77f);
    available when any row of the tuple is; every row of a tuple at one price, else nothing goes) and what went
    (note gift_axis_dropped)."""
    gift = [i for i in keep if len({r["options"][i] for r in rows}) > 1 and (
        _GIFT_AXIS_RE.search(names[i]) and not _PRODUCT_AXIS_RE.search(names[i])
        or all(_GIFT_VALUE_RE.search(r["options"][i]) for r in rows))]
    if not gift:
        return keep, rows, None
    rest = [i for i in keep if i not in gift]
    groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(tuple(r["options"][i] for i in rest), []).append(r)
    if any(len({r["price"] for r in g}) > 1 for g in groups.values()):
        return keep, rows, None
    kept = [{**g[0], "is_available": _any_in_stock(g)} for g in groups.values()]
    said = "; ".join(f"{_tidy(names[i])} ({len({r['options'][i] for r in rows})} values)" for i in gift)
    return rest, kept, f"{said}: a free gift, not a version; {len(rows)} -> {len(kept)} rows"


# Gift wrapping is never a version (2026-11-30, the review of the 92 published rangefinders of job
# fairwardgolf-50002814-20261130T102942Z): Voice Caddie L6 10164278170 "선물포장 선택": "선물포장 (세레니티 네이비)" ..
# "선물포장 안함" made 2 models 8 variants ("Gift Wrap (Serenity Navy)"); Bushnell A1 Slope 13720124429 "선물 포장: 선물
# 포장 O / X", Laser FIT 2 13095895709 "포장 선택: 선물 포장O / X", 13076632750 "포장선택: 포장 O / X"; Dormie 11206677153
# "선택 옵션": "골프거리측정기 단품(+0)" / "고급 쇼핑백+리본" at +1,000 KRW (a bag and a ribbon); a PXG Boston bag 11327161910
# "포장: 일반배송 / 쇼핑백". Where the category leaves a free gift out (CategoryRules.gift_axis_out) such an axis goes:
# every value wraps (선물포장, 쇼핑백, "포장 O" or a bare O under a wrapping name) or is the plain one (포장 X / 안함 /
# 없음, 미포장, 일반배송, 단품), one wraps at least; the rows of the plain value kept (the cheapest row of each remaining
# tuple when none is plain). Never a colour, a box set or a case: a value that is neither keeps the axis.
_WRAP_NAME_RE = re.compile(r"선물\s*포장|^\s*포장\s*(?:선택|여부|유무|방법)?\s*$|쇼핑\s*백")
_WRAP_VALUE_RE = re.compile(r"선물\s*포장|쇼핑\s*백|^\W*포장\s*[(\[]?\s*(?:O|ㅇ|함|있음)?\s*[)\]]?\W*$", re.I)
_NO_WRAP_RE = re.compile(r"포장\s*[(\[]?\s*(?:X(?![A-Za-z])|안\s*함|안\s*해|없음|불필요|필요\s*없|미\s*선택)|미\s*포장"
                         r"|일반\s*(?:배송|포장)|단품|본품\s*만"
                         # each piece wrapped on its own, the wrap's plain value (2026-12-07, Cellarmoon 9441117909
                         # "포장: 한개씩 포장 / 두개 함께 선물포장" sold as a Packaging option)
                         r"|한\s*개\s*씩\s*포장|하나\s*씩\s*포장|개별\s*포장", re.I)


def _wrap_kind(name: str, value: str) -> str | None:
    """"plain" (no wrapping), "wrap" or None (neither) for one value of the axis `name`."""
    v = _tidy(value)
    named = bool(_WRAP_NAME_RE.search(_tidy(name)))
    if _NO_WRAP_RE.search(v) or _NO_CHOICE_RE.match(v) or named and re.fullmatch(r"[Xx×]|안\s*함", v):
        return "plain"
    if _WRAP_VALUE_RE.search(v) or named and re.fullmatch(r"[Oo○ㅇ]|함", v):
        return "wrap"
    return None


def _drop_wrap_axes(names: list[str], keep: list[int], rows: list[dict[str, Any]]) \
        -> tuple[list[int], list[dict[str, Any]], str | None]:
    """Axis indexes to keep, the rows left once a gift-wrapping axis is gone (per remaining tuple the row of its
    plain value, else the cheapest) and what went (note gift_axis_dropped)."""
    said: list[str] = []
    before = len(rows)
    for i in list(keep):
        kinds = {_wrap_kind(names[i], r["options"][i]) for r in rows}
        if len({r["options"][i] for r in rows}) < 2 or None in kinds or "wrap" not in kinds:
            continue
        rest = [k for k in keep if k != i]
        values = list(dict.fromkeys(_tidy(r["options"][i]) for r in rows))
        groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for r in rows:
            groups.setdefault(tuple(r["options"][k] for k in rest), []).append(r)
        rows = [min(g, key=lambda r: (_wrap_kind(names[i], r["options"][i]) != "plain",
                                      r["price"] if r["price"] is not None else float("inf"))) for g in groups.values()]
        keep = rest
        said.append(f"{_tidy(names[i])}: gift wrapping ({', '.join(values)})"[:160])
    if not said:
        return keep, rows, None
    return keep, rows, f"{'; '.join(said)}, not a version; {before} -> {len(rows)} rows"


# A free gift crossed with the colours in one value (2026-11-30, the same review: Voice Caddie Laser FIT 2 13094821390
# "(26년신상)보이스캐디 Laser FIT2 ... 거리측정기+사은품", one axis 색상 of 6 values "미스티그레이_세인트나인볼",
# "미스티그레이_볼빅볼+아이체크프로1p", "미스티그레이_아이체크프로2p", "프로스트블루_..." at one price: the store showed
# "Misty Gray_Saintnine Golf Balls"). Where the category leaves a free gift out (gift_axis_out): an axis whose every
# value is "<colour>_<other>", the pairs every colour with every other part (two at least), all at one price per
# colour, while the title or an axis name says 사은품 / 증정 -> the colour alone, one row per colour (the first, in
# stock when any is), the raw tuple kept for the SKU.
_GIFT_JOIN = "_"
_GIFT_PART_RE = re.compile(r"[가-힣]{2,}")             # a gift is named in Hangul ("세인트나인볼", "아이체크프로2p")
# never a colour, a size or a hand ("블랙_M", "화이트_95", "블랙_왼손" are versions, crossed in one value)
_NOT_A_GIFT_RE = re.compile(r"블랙|화이트|레드|블루|그레이|네이비|실버|골드|핑크|그린|옐로|오렌지|퍼플|브라운|베이지|민트|아이보리|"
                            r"카키|와인|왼손|오른손|사이즈|^\s*(?:\d*X{0,3}[SML]|\d+(?:\.\d+)?\s*(?:호|cm|mm|인치)?)\s*$",
                            re.I)


def _split_gift_values(names: list[str], keep: list[int], rows: list[dict[str, Any]], title: str) \
        -> tuple[list[dict[str, Any]], str | None]:
    """The rows with a colour x gift axis cut to the colour, and what went (note gift_axis_dropped)."""
    if not (_GIFT_AXIS_RE.search(title or "") or any(_GIFT_AXIS_RE.search(n) for n in names)):
        return rows, None
    for i in keep:
        values = list(dict.fromkeys(r["options"][i] for r in rows))
        parts = [v.split(_GIFT_JOIN) for v in values]
        if len(values) < 2 or any(len(p) != 2 or not p[0].strip() or not p[1].strip() for p in parts):
            continue
        colours = list(dict.fromkeys(p[0].strip() for p in parts))
        gifts = list(dict.fromkeys(p[1].strip() for p in parts))
        if len(gifts) < 2 or len(values) != len(colours) * len(gifts) \
                or not all(_AXIS_VALUE_KINDS["colour"].search(c) for c in colours) \
                or not all(_GIFT_PART_RE.search(g) and not _NOT_A_GIFT_RE.search(g) for g in gifts):
            continue
        groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for r in rows:
            k = tuple(r["options"][j] if j != i else r["options"][i].split(_GIFT_JOIN)[0].strip() for j in keep)
            groups.setdefault(k, []).append(r)
        if any(len({r["price"] for r in g}) > 1 for g in groups.values()):
            continue
        out = []
        for g in groups.values():
            r = g[0]
            new = [*r["options"][:i], r["options"][i].split(_GIFT_JOIN)[0].strip(), *r["options"][i + 1:]]
            out.append({**r, "options": new, "raw_options": r.get("raw_options") or r["options"],
                        "is_available": _any_in_stock(g)})
        return out, (f"{_tidy(names[i])}: the free gift after '{_GIFT_JOIN}' ({', '.join(gifts)})"[:160]
                     + f", not a version; {len(rows)} -> {len(out)} rows")
    return rows, None


# a value that says "no choice" is not a version (the owner, 2026-11-19, knit cardigans: "선택안함" / "없음" next to
# the colours or sizes, CategoryRules.no_choice_out): its rows go; an axis whose every value says so goes, one row per
# remaining tuple. Off for the clubs (their published products and golden files stay as they are).
# An axis whose "no choice" value is the cheapest on every remaining tuple and whose other values all cost extra is
# a paid add-on sold through the options (2026-11-20, the knit lens review: DGB 10972881555 "면스판바지(2000추가할인)",
# "선택없음" at +0, trousers "베이지M(55)".."블랙XL(77)" at +31,900: the 3 cardigans went, 18 cardigan + trousers
# variants were published at 77,800 KRW, the cardigan alone 45,900). Paid add-ons off (knit cardigans): the
# no-choice rows stay and the axis goes, the product at its base price; on: the axis stays whole, "none" a choice.
_NO_CHOICE_RE = re.compile(r"^\W*(?:\d+\s*[.)]\s*)?(?:선택\s*안\s*함|선택\s*없음|미\s*선택|필요\s*없음|없음)\W*$")


def _drop_fire_starter_rows(keep: list[int], rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str | None]:
    """The rows left once a variant whose value adds matches or a lighter ("성냥 추가", "캔들+성냥") is gone, and what
    went (note fire_starter_variants_left_out); every row so: all kept, the note of fire_starters.screen says they are
    taken out (the owner 2026-12-07, every shop: they never ship)."""
    fire = [r for r in rows if any(fire_starters.items_in(str(r["options"][i] or "")) for i in keep)]
    if not fire or len(fire) == len(rows):
        return rows, None
    values = list(dict.fromkeys(_tidy(r["options"][i]) for r in fire for i in keep
                                if fire_starters.items_in(str(r["options"][i] or ""))))
    return [r for r in rows if r not in fire], f"{len(fire)} variants: {', '.join(values)}"[:200]


def _paid_addon_axis(keep: list[int], i: int, rows: list[dict[str, Any]], empty: list[dict[str, Any]]) -> bool:
    """Axis i offers something extra for money: every tuple of the other axes has one "no choice" row, and each of
    its other rows costs more than that row."""
    groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(tuple(r["options"][k] for k in keep if k != i), []).append(r)
    for g in groups.values():
        none = [r for r in g if any(r is e for e in empty)]
        rest = [r for r in g if not any(r is e for e in empty)]
        if len(none) != 1 or not rest or none[0]["price"] is None \
                or any(r["price"] is None or r["price"] <= none[0]["price"] for r in rest):
            return False
    return True


# 2026-12-11, the Home Scents pilot of 30: Honey Flamingo 10737900440's free "스탬핑서비스: 없음 / 있음 (베송메시지에
# 기입해주세요-상세페이지참고)", both +0 KRW, lost its 없음 rows (a version axis' rule), so every variant's order tuple
# asked for the stamping text in the delivery message. A free service axis (its name a service, each tuple one "no
# choice" row and the rest at its price) goes with the axis keeping its "no choice" rows, as a paid add-on's.
_SERVICE_AXIS_RE = re.compile(r"서비스|스탬핑|각인|레터링|이니셜|메[세시]지|포장|(?i:service|stamping|engraving)")


def _free_service_axis(name: str, keep: list[int], i: int, rows: list[dict[str, Any]],
                       empty: list[dict[str, Any]]) -> bool:
    """Axis i, named a service, offers it at no cost: every tuple of the other axes has one "no choice" row and each
    of its other rows the same price."""
    if not _SERVICE_AXIS_RE.search(name or ""):
        return False
    groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(tuple(r["options"][k] for k in keep if k != i), []).append(r)
    for g in groups.values():
        none = [r for r in g if any(r is e for e in empty)]
        rest = [r for r in g if not any(r is e for e in empty)]
        if len(none) != 1 or not rest or any(r["price"] != none[0]["price"] for r in rest):
            return False
    return True


# 2026-12-11, the owner ("Давай", the Home Scents pilot of 30): a home scent of three seller options fills Shopify's
# three, so it had no room for our Set Size option and sold one piece as listed (set_pricing._as_listed), its goods
# 3-6 % of the price (Ion 5200183412 design x scent x ribbon, Allure 12095064312 type 4 x colour 3 x scent 10). Its
# free axis (every value at one price for each tuple of the others) with the fewest values (a tie: the later axis, the
# seller's main choice comes first) becomes a required text field the buyer fills in, its name the label and its
# values listed in the placeholder; then, while the variants leave room for fewer than the ladder's three sizes (more
# than 100 // 3), the next one, so every pair stays and the ladder fits whole. Home Scents leaves only (`set_rule` and
# SCENT_PIECES; the candles and golf unchanged); options_and_variants keeps every pair of such a product (no cap) and
# prepare folds after shared_title_rules (a random or made-to-order value left out first). A folded variant names
# no one Naver variant (naver_variant_id None, its stock the page's) and says what the buyer picks from (folded_ko:
# the source metafield's foldedKo, the owner picks the buyer's on Naver; note axis_folded_to_text). The placeholder
# lists the values on sale (one sold out on every variant left out) while the Korean stays within
# FOLD_PLACEHOLDER_KO, then "외 N종" (translate.LIMITS text_placeholder is 80 in English, about twice the Korean;
# the code review 2026-12-11: Ion 5200183412's six ribbon bears were 53 Korean, about 110 English, never
# translated). Nothing folded, or still more than the cap: _capped as any product, every value kept.
FOLD_PLACEHOLDER_KO = 32
# Off (2026-12-11): a required text field shows no add-to-cart on the site yet (PUBLISH.md "personalization"), so a
# folded product could not be bought; on once the site carries the field to the cart (the owner's word)
FOLD_ON = False


def _fold_placeholder(values: Sequence[str]) -> str:
    """The values joined while the text stays within FOLD_PLACEHOLDER_KO, then "외 N종" for the rest."""
    shown: list[str] = []
    for k, v in enumerate(values):
        rest = len(values) - k - 1
        if len(" / ".join([*shown, v]) + (f" 외 {rest}종" if rest else "")) > FOLD_PLACEHOLDER_KO and shown:
            return " / ".join(shown) + f" 외 {len(values) - k}종"
        shown.append(v)
    return " / ".join(shown)
def _free_axis(variants: Sequence[Mapping[str, Any]], k: int) -> bool:
    """Option k costs nothing: for each tuple of the other options its variants are at one price."""
    prices: dict[tuple[str, ...], set[Any]] = {}
    for v in variants:
        opts = list(v.get("options_ko") or [])
        prices.setdefault(tuple(opts[:k] + opts[k + 1:]), set()).add(v.get("price_krw"))
    return all(len(p) == 1 for p in prices.values())


def fold_free_options(ov: dict[str, Any], rungs: int) -> list[PreparedPersonalization]:
    """A home scent's free options folded into required text fields (the comment above; `ov` in place: its options and
    variants, per remaining tuple its first variant, available when any of the tuple is) -> the fields, in the order
    folded. Run after shared_title_rules, so a random or made-to-order value is already left out (not listed)."""
    fields: list[PreparedPersonalization] = []
    while True:
        options, variants = ov["options"], ov["variants"]
        varying = [k for k, o in enumerate(options) if len(o.get("values_ko") or []) > 1]
        if not (len(varying) >= SHOPIFY_MAX_OPTIONS if not fields
                else len(variants) > SHOPIFY_MAX_VARIANTS // max(1, rungs)):
            return fields
        free = [k for k in varying if _free_axis(variants, k)]
        if not free:
            return fields
        k = min(free, key=lambda j: (len(options[j]["values_ko"]), -varying.index(j)))
        groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for v in variants:
            opts = list(v.get("options_ko") or [])
            groups.setdefault(tuple(opts[:k] + opts[k + 1:]), []).append(v)
        name = str(options[k]["name_ko"])
        on_sale = [str(x) for x in options[k]["values_ko"]
                   if any(v.get("available") is not False and list(v.get("options_ko") or [])[k] == x for v in variants)]
        on_sale = on_sale or [str(x) for x in options[k]["values_ko"]]

        def merged(t: tuple[str, ...], g: list[dict[str, Any]]) -> dict[str, Any]:
            values = [str(list(v.get("options_ko") or [])[k]) for v in g
                      if v.get("available") is not False] or [str(list(v.get("options_ko") or [])[k]) for v in g]
            return {**g[0], "options_ko": list(t), "available": any(v.get("available") for v in g),
                    "naver_variant_id": None if len(g) > 1 else g[0].get("naver_variant_id"),
                    "folded_ko": [*(g[0].get("folded_ko") or []), {"group": name, "values": list(dict.fromkeys(values))}]}
        ov["variants"] = [merged(t, g) for t, g in groups.items()]
        ov["options"] = options[:k] + options[k + 1:]
        fields.append({"label_ko": name, "required": True, "max_length": None,
                       "placeholder_ko": _fold_placeholder(on_sale)})


def _drop_no_choice(names: list[str], keep: list[int], rows: list[dict[str, Any]], paid_addons: bool = False) \
        -> tuple[list[int], list[dict[str, Any]], str | None]:
    """Axis indexes to keep, the rows left once the "no choice" values are gone, and what went (note
    no_choice_dropped). An axis of such values only goes whole (per remaining tuple its first row, available when any
    row of the tuple is); a paid add-on's axis (_paid_addon_axis) goes keeping its "no choice" rows, or stays whole
    where the category sells paid add-ons; otherwise the rows that carry one go."""
    said: list[str] = []
    before = len(rows)
    for i in list(keep):
        empty = [r for r in rows if _NO_CHOICE_RE.match(r["options"][i] or "")]
        if not empty:
            continue
        if len(empty) < len(rows) and _paid_addon_axis(keep, i, rows, empty):
            if paid_addons:
                continue
            keep = [k for k in keep if k != i]
            rows = empty
            said.append(f"{_tidy(names[i])}: a paid add-on (\"{_tidy(empty[0]['options'][i])}\" at no extra cost), "
                        f"left out with the axis")
            continue
        if len(empty) < len(rows) and _free_service_axis(names[i], keep, i, rows, empty):
            keep = [k for k in keep if k != i]
            rows = empty
            said.append(f"{_tidy(names[i])}: a free service (\"{_tidy(empty[0]['options'][i])}\" kept), left out "
                        f"with the axis")
            continue
        if len(empty) == len(rows):
            keep = [k for k in keep if k != i]
            groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
            for r in rows:
                groups.setdefault(tuple(r["options"][k] for k in keep), []).append(r)
            rows = [{**g[0], "is_available": _any_in_stock(g)} if len(g) > 1 else g[0] for g in groups.values()]
            said.append(f"{_tidy(names[i])}: no choice on every row, the axis")
        else:
            rows = [r for r in rows if r not in empty]
            said.append(f"{_tidy(names[i])}: {', '.join(sorted({_tidy(r['options'][i]) for r in empty}))}")
    if not said:
        return keep, rows, None
    return keep, rows, f"{'; '.join(said)}; {before} -> {len(rows)} rows"


def _any_in_stock(rows: list[dict[str, Any]]) -> bool | None:
    """True when a row is in stock, False when every row is out, else None (unknown)."""
    states = [r.get("is_available") for r in rows]
    return True if True in states else False if all(x is False for x in states) else None


def _tidy(text: str) -> str:
    """A seller's doubled spaces out of a shown name / value (the SKU keeps the raw tuple)."""
    return re.sub(r"\s+", " ", text or "").strip()


# a seller's note inside an option value, not a version (2026-11-15, the iron sets' review: "L/세금미포함" -> "L /
# Tax Not Included", "A(주문전문의)" -> "A (Custom Order)" were published): tax, "ask before ordering", dispatch today
_VALUE_NOTE_RE = re.compile(r"\s*[/,\-]?\s*[(\[]?\s*(?:세금\s*미\s*포함|부가세\s*(?:별도|미포함)|주문\s*전\s*문의|"
                            r"(?:오늘|당일|즉시)\s*(?:출발|출고|발송))\s*[)\]]?\s*")


# ... and a seller's pick or recommendation badge in brackets (2026-12-11, the Home Scents pilot of 30: OPTATUM
# 8719908880 / 9385718381 "화이트 선샤인(V's pick)" went out "White Sunshine (V's pick)", a celebrity's endorsement the
# title also carries, never the scent's name): "(V's pick)", "(MD pick)", "(MD추천)", "(추천)", "(BEST)", "(베스트)",
# "(인기)". Never a fit advice "(up추천)", "(66~77추천)" (fairwardgolf's sizes): a whole badge only
# ... and "(신제품)" / "(신상)" (2026-12-11, the Home Scents expansion review: Aronica 2354838725 "(신제품)18gx15P 앤티크로즈"
# went out "(New) 18gx15P Antique Rose")
_BADGE_NOTE_RE = re.compile(r"\s*[(\[【]\s*(?:(?:[A-Za-z]{1,10}'s\s*|MD\s*)?pick|(?:MD|강력|직원|사장님)?\s*추천|best|베스트|"
                            r"인기|신제품|신상품?)\s*[)\]】]\s*", re.I)


# a pack every value of a home scent's axis starts with, the title's own count (2026-12-11, the Home Scents expansion
# review: Aronica 2354838725 "18gx15P 앤티크로즈" beside "Set of 30" read as 30 packs of 15, 5123515410 "대10p-시더우드"):
# the pack is the title's ("18g x 15P", "18g 10개 세트"), the value is the scent
_PACK_HEAD_RE = re.compile(r"^\s*(?:[대중소]\s*)?(?:\d+(?:\.\d+)?\s*g\s*[x×*]\s*)?(\d{1,3})\s*(?:P|p|개입?|EA|ea|입)"
                           r"(?![가-힣A-Za-z])\s*[-:/]?\s*")


def _without_pack_head(values: list[str], title: str) -> list[str] | None:
    """The values without one pack every value starts with, when the title states that count (above); None else."""
    heads = [_PACK_HEAD_RE.match(v) for v in values]
    if not values or not all(heads) or len({re.sub(r"\s+", "", h.group(0)).strip("-:/") for h in heads if h}) != 1:
        return None
    n = heads[0].group(1) if heads[0] else ""
    if not re.search(rf"(?<!\d){n}\s*(?:P|p|개|EA|ea|입)|[x×*]\s*{n}(?!\d)", title or ""):
        return None
    out = [v[h.end():].strip() for v, h in zip(values, heads) if h]
    return out if all(out) and len(set(out)) == len(out) else None


def _without_notes(values: list[str]) -> list[str] | None:
    """The values without a seller's note or badge, when one carries it, none is left empty and they stay
    different."""
    out = [_BADGE_NOTE_RE.sub(" ", _VALUE_NOTE_RE.sub(" ", v)).strip(" /-") for v in values]
    if out == values or not all(out) or len(set(out)) != len(out):
        return None
    return out


def _unnumbered(values: list[str]) -> list[str] | None:
    """The values without the seller's numbering, or without one tag every value starts with ("[당일출고]"), when
    every one carries it and none is left empty; None else."""
    if not values:
        return None
    tags = {m.group(1) if m else None for m in map(_LEAD_TAG_RE.match, values)}
    if len(tags) == 1 and None not in tags:
        # ... and a doubled closing bracket left after it ("(ALL))아이언맨" went out as ")Iron Man": VOLVIK 10655682668,
        # the travel covers' pilot of 30, 2026-11-28)
        out = [_LEAD_TAG_RE.sub("", v, count=1).strip().lstrip(")]】").strip() for v in values]
    elif all(_NUMBERING_RE.match(v) for v in values):
        out = [_NUMBERING_RE.sub("", v).strip() for v in values]
    elif all(_LETTER_MARK_RE.match(v) for v in values) \
            and sorted(v.lstrip()[0].upper() for v in values) == [chr(65 + k) for k in range(len(values))]:
        # "A:그레이", "B:레드" (12276073493, 2026-11-27): the markers run A, B, C ... (never sizes "S: 90", "M: 95")
        out = [_LETTER_MARK_RE.sub("", v).strip() for v in values]
    else:
        return None
    return out if all(out) else None


# a value the seller wraps whole in brackets, "(블랙)" (Callaway 7868705192, the travel covers' pilot of 30, 2026-11-28:
# its colour went out as "(Black)", and so in 10 other sent payloads): the brackets go, the value stays
_WRAPPED_RE = re.compile(r"^\s*[(\[【]\s*([^()\[\]【】]+?)\s*[)\]】]\s*$")


def _unwrapped(value: str) -> str:
    """"(블랙)" -> "블랙"; a value with anything outside its brackets ("블랙(무광)") unchanged."""
    m = _WRAPPED_RE.match(value or "")
    return m.group(1) if m else value


def _unwrapped_all(values: list[str]) -> list[str] | None:
    """The values without brackets wrapping a whole value, when one is so and they stay different; None else."""
    out = [_unwrapped(v) for v in values]
    return out if out != values and len(set(out)) == len(out) else None


# Naver's price hint at the end of an option value, "(+0)", "(+5,000원)", "(-3000원)", "(+0원)" (the pilot of 30 of
# 50002814, 2026-11-30: Dormie 11863876681 / 13030227647 "골프거리측정기 단품(+0)" went out as "Golf Rangefinder Only
# (+0)"; the variant's own price says the difference): out of the shown value, so of the translation and its
# dictionary key; the SKU / source_id keep the raw tuple and naver_variants.price_in_name reads the raw name
_PRICE_HINT_RE = re.compile(r"\s*\(\s*[+\-]\s*[\d,]+\s*원?\s*\)\s*$")


def _without_price_hint(value: str) -> str:
    return _PRICE_HINT_RE.sub("", value or "").strip() or value


def _without_price_hints(values: list[str]) -> list[str] | None:
    """The values without a trailing price hint, when one carries it; a value that would then equal another keeps its
    hint ("단품(+0)" beside "단품"), so no two variants become one. None when nothing changes."""
    out = [_without_price_hint(v) for v in values]
    out = [v if o != v and out.count(o) > 1 else o for v, o in zip(values, out)]
    return out if out != values and len(set(out)) == len(out) else None


# a seller's brand and product name repeated in front of every colour ("글렌 항공커버 블랙" / "... 그린" / "... 그레이"
# under the name "글렌 남성용": Glen 9440018039 / 9440018045, the travel covers' pilot of 30, 2026-11-28, went out as
# "Glen Travel Cover Black" under "Men's"): the shared head goes when each of its words is a brand or product word of
# the title and every value left is a colour; the name then is 컬러 unless it already names a colour axis.
# Only those words (the review of the first fix, 2026-11-28): a size every value shares ("M 블랙" / "M 화이트") is no
# head; a number or code ("21102 백세트 그린", 13022246464) and a word naming another component of the product (백,
# 백세트, 골프백, 스탠드백, 캐디백: "스탠드백 바퀴형 블랙" under "골프백선택", 13527955870) say what the value sells and
# stay; never in a full set (_SHARED_HEAD_OFF: the set's bag is its own choice there, both products 50002788)
_HEAD_COLOUR_RE = re.compile(r"블랙|화이트|아이보리|네이비|그레이|회색|베이지|브라운|카키|그린|민트|블루|스카이|레드|와인|"
                             r"버건디|핑크|퍼플|옐로우|오렌지|차콜|크림|카멜|실버|골드|black|white|navy|gr[ae]y|"
                             r"beige|pink|blue|red|green", re.I)
_COLOUR_IN_NAME_RE = re.compile(r"색상|컬러|칼라|색깔|color|colour", re.I)
_HEAD_WORD_RE = re.compile(r"[가-힣]{2,}|[A-Za-z]{2,}")
_HEAD_COMPONENT_RE = re.compile(r"백(?:세트)?(?![가-힣])|bag", re.I)
_SHARED_HEAD_OFF = {"50002788"}                     # Naver leaf category ids: full sets


def _head_word(word: str, title: str) -> bool:
    """A word of a shared head that may go: Hangul or Latin letters only, 2 or more, written in the title (spaces
    aside, any case), not a size label ("XL", "FREE") and not another component's noun (백세트, 스탠드백)."""
    return bool(_HEAD_WORD_RE.fullmatch(word)) and word.casefold() in re.sub(r"\s+", "", title or "").casefold() \
        and apparel_sizes.parse_label(word) is None and not _HEAD_COMPONENT_RE.search(word)


def _without_shared_head(values: list[str], title: str, category_id: str | None = None) -> list[str] | None:
    """The values without the words every one starts with, when each of those words is a brand or product word of the
    title (_head_word), one word is left in each, every rest a colour word alone (no size, loft, age or bracket:
    "사계절 남성 그레이 2XL", "카르쉐 치퍼 골드 35도" stay) and they stay different; None else, and always in a full
    set's category (_SHARED_HEAD_OFF)."""
    if str(category_id) in _SHARED_HEAD_OFF:
        return None
    split = [_tidy(v).split(" ") for v in values]
    if len(split) < 2:
        return None
    n = 0
    while all(len(s) > n + 1 for s in split) and len({s[n] for s in split}) == 1:
        n += 1
    if not n or not all(_head_word(w, title) for w in split[0][:n]):
        return None
    out = [" ".join(s[n:]) for s in split]
    if len(set(out)) != len(out) or not all(_HEAD_COLOUR_RE.search(v) and re.fullmatch(r"[가-힣A-Za-z]+", v) for v in out):
        return None
    return out


def _without_item_numbers(values: list[str]) -> list[str] | None:
    """The values without the seller's item number at their end ("Navy/싱글 「3295」" -> "Navy/싱글"), when every one
    carries it and they stay different; None else."""
    out = [_ITEM_NO_VALUE_RE.sub("", v).strip() for v in values]
    if out == values or not all(out) or len(set(out)) != len(out) \
            or not all(_ITEM_NO_VALUE_RE.search(v) for v in values):
        return None
    return out


def _axis_name(name: str) -> str:
    """"(선택)샤프트/드라이버/아이언" -> "샤프트/드라이버/아이언"; "칼라/스트랩 「상품 번호」" -> "칼라/스트랩"."""
    name = _tidy(_PHONE_RE.sub("", _CONTACT_PAREN_RE.sub("", name or ""))) or _tidy(name)   # a phone note goes
    name = _tidy(_ITEM_NO_MARK_RE.sub(" ", name)) or name                 # the item number's mark (2026-11-27)
    name = _tidy(_PACKAGING_NOTE_RE.sub(" ", name)) or name              # "(쇼핑백 랜덤 출고)" (2026-11-30)
    name = _tidy(_PROMO_NOTE_RE.sub(" ", name)) or name                  # "(2개 이상 구매시 할인)" (2026-12-11)
    return _CHOOSE_TAG_RE.sub("", name) or name


def _capped_variants(variants: list[dict[str, Any]], cap: int, every_value: bool = True) -> list[dict[str, Any]]:
    """_capped over prepared variants (options_ko, price_krw, available), their order kept (fold_free_options)."""
    options = [[str(x) for x in v.get("options_ko") or []] for v in variants]
    rows: list[dict[str, Any]] = [{"options": o, "price": v.get("price_krw"), "is_available": v.get("available"),
                                   "_i": i} for i, (v, o) in enumerate(zip(variants, options))]
    width = max((len(o) for o in options), default=0)
    axes = [a for a in range(width) if len({_tidy(o[a]) for o in options}) > 1]
    keep = {r["_i"] for r in _capped(rows, axes, cap, every_value)}
    return [v for i, v in enumerate(variants) if i in keep]


def _capped(rows: list[dict[str, Any]], axes: list[int], cap: int,
            every_value: bool = True) -> list[dict[str, Any]]:
    """_pick_capped by new pairs; when that leaves a value of an axis out (and `every_value`: the shop's
    ShopRules.cap_every_value), by new values first (2026-12-10, the Sculptural 100 review: 9 cats x 8 scents of Dear My Candle 12129241184, all in
    stock, capped to 33 by new pairs gave the first 4 scents round the cats; Raon Mood, Lanotte, Pepe Mood the same).
    The pairs' pick stands wherever it offers every value."""
    kept = _pick_capped(rows, axes, cap, values_first=False)
    if not every_value:
        return kept
    offered = {(a, _tidy(r["options"][a])) for r in kept for a in axes}
    sold = {(a, _tidy(r["options"][a])) for r in rows if r.get("is_available") is not False for a in axes}
    return kept if offered >= sold else _pick_capped(rows, axes, cap, values_first=True)


def _pick_capped(rows: list[dict[str, Any]], axes: list[int], cap: int,
                 values_first: bool) -> list[dict[str, Any]]:
    """At most `cap` rows: in stock first, then the cheaper, then page order. First the rows that cover the most
    pairs of option values not offered yet (every value of one axis with every value of another), so no pair is
    left unbuyable while the cap allows (497 combinations of a TaylorMade set kept every value but sold each 5번
    wood with one driver only, 2026-11-07); with one axis, one row per value. Then the rest, in turn from each
    value of the first axis (128 -> 100 on a PING set gave the L driver 64 combinations and the A driver 36)."""
    order = sorted(range(len(rows)), key=lambda i: (rows[i].get("is_available") is False, rows[i]["price"] or 0, i))
    if axes:                                       # in turn from each value of the first axis
        queues: dict[str, list[int]] = {}
        for i in order:
            queues.setdefault(_tidy(rows[i]["options"][axes[0]]), []).append(i)
        order = []
        while any(queues.values()):
            for q in queues.values():
                if q:
                    order.append(q.pop(0))

    def units(i: int) -> set[tuple[Any, ...]]:
        vals = [(a, _tidy(rows[i]["options"][a])) for a in axes]
        return {(*x, *y) for k, x in enumerate(vals) for y in vals[k + 1:]} if len(vals) > 1 else set(vals)
    def singles(i: int) -> set[tuple[Any, ...]]:
        return {(a, _tidy(rows[i]["options"][a])) for a in axes}
    first = (lambda i: _tidy(rows[i]["options"][axes[0]])) if axes else (lambda i: "")
    count: dict[str, int] = {}
    picked: list[int] = []
    seen: set[tuple[Any, ...]] = set()
    seen_values: set[tuple[Any, ...]] = set()
    gain = {i: units(i) for i in order if rows[i].get("is_available") is not False}
    while len(picked) < cap:                       # (a value not offered yet,) most new pairs; of equals, the least
        best = max(gain, key=lambda i: (len(singles(i) - seen_values) if values_first else 0, len(gain[i] - seen),
                                        -count.get(first(i), 0)), default=None)
        if best is None or not gain[best] - seen:
            break
        picked.append(best)
        seen_values |= singles(best)
        seen |= gain.pop(best)
        count[first(best)] = count.get(first(best), 0) + 1
    rest = [i for i in order if i not in picked]
    while rest and len(picked) < cap:              # the next row from the first-axis value offered least
        i = min(rest, key=lambda r: (count.get(first(r), 0), rest.index(r)))
        rest.remove(i)
        picked.append(i)
        count[first(i)] = count.get(first(i), 0) + 1
    return [rows[i] for i in sorted(picked)]


# a one-value colour axis whose value is a set, not a colour ("Color: Wedge Set", "색상: 52/56/60도 세트", "컬러: 3종세트";
# 2026-11-17, the wedge-set review C51: 27 products of the shop): the fact stays, its label goes (as a placeholder
# name's). Not where a colour is written ("Orange/ 52 56 60 Degree S", "로열 블루 ... 8피스 세트", "54 58 Degree Tarnish")
_SET_FACT_RE = re.compile(r"(?i)세트|셋트|(?<![a-z])set(?![a-z])|(?<![0-9])\d{1,2}\s*(?:종|pcs?|pc|개|피스)(?![a-z])|"
                          r"(?<![0-9])(?:4[4-9]|5[0-9]|6[0-9]|7[0-2])\s*(?:°|도|degrees?)(?![a-z])")
_FACT_COLOUR_RE = re.compile(_COLOUR_WORD_RE.pattern + r"|orange|bronze|tarnish|chrome|rainbow|turquoise|purple|yellow|"
                             r"피치|크롬", re.I)


def _fact_label(label: str, value: str) -> str:
    """A one-value axis's label as a fact shows it: none for a placeholder name (선택, 옵션) or a colour name over a set
    (_SET_FACT_RE)."""
    if _PLACEHOLDER_NAME_RE.match(label) or _COLOUR_AXIS_RE.match(label) and _SET_FACT_RE.search(value) \
            and not _FACT_COLOUR_RE.search(value):
        return ""
    return label


# Amazon's two axes that say one thing twice (2026-11-17, the wedge-set review C56: Yamato 13754846756, Size "52 56
# Degree" x Style Name "Black 52 56 Degree": 266 rows, every pair of the two axes, 14 of them the same set; capped to
# 100 with 3 buyable): the second axis is the first with a leading word (a colour), "Set" aside. Only the rows where the
# two agree are kept (note axes_repeated); on the shop's 3,243 listings no other one changes.
_LEAD_WORD_RE = re.compile(r"^([^\d\s]+)\s+(.*\d.*)$")
_SET_TAIL_RE = re.compile(r"\s*(?:set|세트)$")


def _echo_axes(rows: list[dict[str, Any]], n: int) -> tuple[int, int] | None:
    """(a, b): axis b's values are axis a's with a leading word, both with two values or more; None else."""
    norm = [[re.sub(r"\s+", " ", (v or "").strip()).lower() for v in r["options"]] for r in rows]
    for a in range(n):
        for b in range(n):
            if a == b:
                continue
            first, second = {x[a] for x in norm}, {x[b] for x in norm}
            if len(first) < 2 or len(second) < 2:
                continue
            stems = {_SET_TAIL_RE.sub("", x) for x in first}
            if all(_echo_stem(x) in stems for x in second):
                return a, b
    return None


def _echo_stem(value: str) -> str | None:
    """"black 52 56 degree set" -> "52 56 degree" (lower-cased, spaces single): the value without its leading word
    and its "set"; None without a leading word."""
    m = _LEAD_WORD_RE.match(value)
    return _SET_TAIL_RE.sub("", m.group(2)) if m else None


def _echoes_agree(r: dict[str, Any], a: int, b: int) -> bool:
    stem = _echo_stem(re.sub(r"\s+", " ", (r["options"][b] or "").strip()).lower())
    first = re.sub(r"\s+", " ", (r["options"][a] or "").strip()).lower()
    return stem is not None and stem == _SET_TAIL_RE.sub("", first)


# One of two axes that only repeats the other (2026-11-17, the wedge pilot: Yamato 13391457160 Size "50/54/58
# Degree-3PCS" x Style Name "SILVER 50/54/58 Degree"; PGM 13401325702 Size "Black Right Handed" x Style Name "Black
# 52 56 60 Set"): the other axis decides its value on every row, and its words that change are in the other's value
# (its words the same on every row, "Right Handed", "Degree-3PCS", are the listing's facts, the title's). It is no
# choice: left out (the SKU keeps the raw tuple: no new variant rows on a resend). Of two such, the one with fewer words.
_TOKEN_RE = re.compile(r"[0-9a-z가-힣]+")
_NOISE_TOKEN_RE = re.compile(r"^(?:\d*(?:pcs?|pieces?|개|종)|degrees?|deg|도|set|세트|the|and|or)$")


def _tokens(value: str) -> set[str]:
    return {w for w in _TOKEN_RE.findall((value or "").lower()) if not _NOISE_TOKEN_RE.match(w)}


def _repeated_axis(cells: list[tuple[str, str]]) -> int | None:
    """Of two axes' values per row [(a, b)]: 0 or 1, the axis the other repeats; None when both choose."""
    found = []
    for x, y in ((0, 1), (1, 0)):
        decides: dict[str, set[str]] = {}
        for c in cells:
            decides.setdefault(c[y], set()).add(c[x])
        if any(len(v) > 1 for v in decides.values()):
            continue                                   # the other axis does not decide this one
        values = {c[x] for c in cells}
        same = set.intersection(*(_tokens(v) for v in values))
        if all((_tokens(c[x]) - same) and (_tokens(c[x]) - same) <= _tokens(c[y]) for c in cells):
            found.append(x)
    if not found:
        return None
    return min(found, key=lambda x: sum(len(_tokens(c[x])) for c in cells))


# Option values Naver cut at 25 characters (2026-11-17, the wedge-set review C52: Amazon imports "1 52 56 60 Degree Set
# Tar", "Black Titanium Layer-50/5", "CADET LENGTH (MINUS 1 INC"): the description's option list ("옵션 이미지" ...
# "상세 이미지", "Color : 1 52 56 60 Degree Set Tarnish") has the whole value. A value of exactly 25 characters is made
# whole where exactly one entry is longer and starts with it, and the rest of that entry holds no other value of the
# row. 48 values of 16 listings (13 wedge sets, 3 junior sets): 13391329066 is left with its singles held, 13377524996
# sells its two sets again. A shorter prefix is never read (the rejected "3 characters" form). The SKU keeps the raw
# tuple.
NAVER_VALUE_CUT = 25
_OPTION_LIST_SPLIT_RE = re.compile(r"\s+\|\s+|\s+/\s+|\n")
_OPTION_ENTRY_RE = re.compile(r"^\s*([A-Za-z][A-Za-z ]{1,20}?)\s*:\s*(.+?)\s*$")


def _option_list(line: dict[str, Any]) -> list[str]:
    """The entries of the description's option list (Amazon imports), or []."""
    text = ((line.get("details") or {}).get("description") or {}).get("text") or ""
    i = text.find("옵션 이미지")
    if i < 0:
        return []
    block = text[i + len("옵션 이미지"):]
    j = block.find("상세 이미지")
    block = block[:j] if j >= 0 else block
    out = []
    for part in _OPTION_LIST_SPLIT_RE.split(block):
        m = _OPTION_ENTRY_RE.match(part)
        entry = (m.group(2) if m else part).strip()
        if entry:
            out.append(entry)
    return out


def _uncut(rows: list[dict[str, Any]], entries: list[str]) -> list[dict[str, Any]]:
    """The rows with each value Naver cut at 25 characters made whole from the description's option list (the raw
    tuple kept as `raw_options` for the SKU)."""
    if not entries:
        return rows

    def whole(v: str, row: list[str]) -> str:
        if len(v) != NAVER_VALUE_CUT or v in entries:
            return v
        cut = _tidy(v)
        found = {e for e in entries if _tidy(e).startswith(cut) and len(_tidy(e)) > len(cut)}
        if len(found) != 1:
            return v
        new = found.pop()
        rest = _tidy(new)[len(cut):]
        return v if any(o != v and _tidy(o) and _tidy(o) in rest for o in row) else new
    out = []
    for r in rows:
        new = [whole(v, r["options"]) for v in r["options"]]
        out.append({**r, "options": new, "raw_options": r["options"]} if new != r["options"] else r)
    return out


def _spacing_merged(rows: list[dict[str, Any]], keep: list[int]) -> list[dict[str, Any]]:
    """The rows with an axis's values that are one value once whitespace is ignored spelled one way, the spaced
    spelling (2026-11-24, 6348591839: "C타입. 슬림일자블랙" on the XL row only, "C타입. 슬림일자 블랙" on the
    others; the store showed "Slim Straight-LegBlack" next to "Slim Straight-Leg Black"). The raw tuple is kept as
    `raw_options` for the SKU; a row that then repeats an earlier row is left out."""
    def bare(v: str) -> str:
        return re.sub(r"\s+", "", v)
    spelling: dict[int, dict[str, str]] = {}
    for i in keep:
        best: dict[str, str] = {}
        for r in rows:
            v = _tidy(r["options"][i])
            if bare(v) not in best or v.count(" ") > best[bare(v)].count(" "):
                best[bare(v)] = v
        spelling[i] = {v: best[bare(v)] for v in (_tidy(r["options"][i]) for r in rows) if best[bare(v)] != v}
    out, seen = [], set()
    for r in rows:
        new = [spelling[i].get(_tidy(v), v) if i in spelling else v for i, v in enumerate(r["options"])]
        tied = tuple(_tidy(v) for v in new)
        if tied in seen:                           # a merged spelling repeats a row before or after it
            continue
        seen.add(tied)
        out.append({**r, "options": new, "raw_options": r.get("raw_options") or r["options"]}
                   if new != r["options"] else r)
    return out


# Amazon's index in front of every value of an axis ("1 52 56 60 Degree Set Tarnish", "2 56 60 Degree Tarnish", "15
# Black Titanium Layer-50/56 Degrees"; the wedge-set review C52, 2026-11-17): shown without it in a wedge-sets category,
# once the cut values are whole, when every value of the axis has one and they stay different. Not a count or a club
# ("3 Wedges", "3 PCS", "2 Set", "7 Iron", "3 Wood"). The SKU keeps the raw tuple.
_AMAZON_INDEX_RE = re.compile(r"(?i)^(?:[1-9]|[12]\d) (?=(?:4[4-9]|[56]\d|7[0-2])(?!\d)|\[|(?!(?:pcs?|pieces?|sets?|wedges?|"
                              r"clubs?|packs?|pk|ea|degrees?|deg|inch|in|years?|ages?|irons?|woods?|hybrids?|utility|"
                              r"drivers?|putters?)(?![a-z]))[a-z])")


def _unindexed(values: list[str]) -> list[str] | None:
    if len(values) < 2 or not all(_AMAZON_INDEX_RE.match(v) for v in values):
        return None
    out = [_AMAZON_INDEX_RE.sub("", v, count=1).strip() for v in values]
    return out if all(out) and len(set(out)) == len(out) else None


# Club slots of a picker (2026-11-17, the wedge-set review C01, commit 23616ac; the owner's value: "56+56" is not sold):
# TaylorMade MG5 pickers ("옵션 1/2/3", "SB웨지1/2/3", "웨지 로프트 바운스 선택-1/-2/-3") are Naver's every product
# of the slots, a loft on two slots included ("56+56", "48도+48도+48도") and every order of one set. In 15 rows sold
# (stock below the template's) no repeat and two orders of one set ("48/56/52" and "48/52/56" of 12742411646): a row
# with a value repeated on two slots is no set, an order of a set already offered is that set. Only axes named alike
# but for a number (two slots or more; a shaft axis beside them stays: "샤프트(오늘출발)") and only a wedge-sets
# category: "axes that share lofts" would take full sets of 50002788 apart. 13 MG5 listings: 343 -> 35 rows, 216 ->
# 20, 84 -> 42 (98 raw rows), 49 -> 21, 36 -> 15. The merged slots are left out of the title / row word match
# (title_names_one_variant, specs_name_one_variant): a slot lacking a loft after the merge names no one variant.
def _slot_rows(names: list[str], keep: list[int],
               rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int, int, list[int]]:
    """(the rows without a repeated value on the slots and with one row per set, repeats, reorderings, the slots)."""
    groups: dict[str, list[int]] = {}
    for i in keep:
        groups.setdefault(re.sub(r"[\d\s\-_/.#]+$", "", re.sub(r"\d+", "#", names[i])).strip(), []).append(i)
    slots = next((g for g in groups.values() if len(g) > 1), None)
    if not slots:
        return rows, 0, 0, []
    others = [i for i in keep if i not in slots]
    sets: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    repeats = 0
    for r in rows:
        ids = [_tidy(r["options"][i]) for i in slots]
        if len(set(ids)) < len(ids):
            repeats += 1
            continue
        sets.setdefault((tuple(sorted(ids)), tuple(_tidy(r["options"][i]) for i in others)), []).append(r)
    out = [_slot_row(same, slots) for same in sets.values()]
    return out, repeats, len(rows) - repeats - len(out), slots


def _slot_row(same: list[dict[str, Any]], slots: list[int]) -> dict[str, Any]:
    """The row kept of one set's orders: the one whose slots go up by loft ("Chrome 48° / Chrome 52° / Chrome 58°")
    when it is buyable at the first buyable row's price, else the first buyable in Naver's order, else the first
    (2026-11-17, the resend review D3: a buyer picking the slots in ascending order met "unavailable" on the kept
    "52 / 58 / 48" of MG5 12742304001)."""
    first = next((r for r in same if r.get("is_available") is not False), same[0])

    def up(r: dict[str, Any]) -> bool:
        found = [_LOFT_RE.search(_tidy(r["options"][i])) for i in slots]
        degrees = [int(m.group(0)) for m in found if m]
        return len(degrees) == len(slots) and degrees == sorted(degrees)
    return next((r for r in same if up(r) and r.get("is_available") is not False and r.get("price") ==
                 first.get("price")), first)


def _sized_group(specs: dict[str, Any], group: str) -> bool:
    """A SIMPLE group whose values are mostly size labels ("55(S)", "66(M)")."""
    values = [_tidy(o.get("name") or "") for o in (specs.get("options") or {}).get("simple_options") or []
              if _tidy(o.get("group") or "") == group]
    return bool(values) and sum(1 for v in values if apparel_sizes.parse_label(v)) * 2 > len(values)


SIMPLE_TITLE_WORDS = frozenset({"50003353"})     # categories whose SIMPLE choices count for title_names_one_variant


def _simple_groups(specs: dict[str, Any]) -> list[dict[str, Any]]:
    """The SIMPLE option groups of several values as options ({name_ko, values_ko}), for title_one_variant."""
    groups: dict[str, list[str]] = {}
    for o in (specs.get("options") or {}).get("simple_options") or []:
        groups.setdefault(_tidy(o.get("group") or ""), []).append(_tidy(o.get("name") or ""))
    return [{"name_ko": n, "values_ko": vs} for n, values in groups.items()
            if len(vs := [v for v in dict.fromkeys(values) if v]) > 1]


def simple_choices(specs: dict[str, Any]) -> tuple[list[dict[str, str]], list[str]]:
    """SIMPLE option groups (a choice that is not a variant): one value -> a fact like a one-value axis
    ("선택: 드라이버+우드+하이브리드/SR", the set's only option, 9168175809, 2026-11-07); several -> their names, for a
    note (they are not sold as variants)."""
    groups: dict[str, list[str]] = {}
    for o in (specs.get("options") or {}).get("simple_options") or []:
        groups.setdefault(_tidy(o.get("group") or ""), []).append(_tidy(o.get("name") or ""))
    facts, left = [], []
    for name, values in groups.items():
        values = [v for v in dict.fromkeys(values) if v]
        if len(values) == 1:
            facts.append({"label_ko": _fact_label(_axis_name(name), values[0]), "value_ko": values[0]})
        elif values:
            left.append(name)
    return facts, left


def _simple_values(simple: Sequence[Mapping[str, Any]]) -> dict[str, list[str]]:
    """The SIMPLE groups' distinct values as the seller writes them, by group, in the page's order."""
    groups: dict[str, dict[str, str]] = {}
    for o in simple:
        name, value = _tidy(o.get("group") or ""), o.get("name") or ""
        if name and _tidy(value):
            groups.setdefault(name, {}).setdefault(_tidy(value), value)
    return {n: list(vs.values()) for n, vs in groups.items()}


def free_choice_groups(simple: Sequence[Mapping[str, Any]]) -> list[tuple[str, list[tuple[str, int]]]]:
    """The SIMPLE groups of several values as [(group, [(value, extra price), ...])], in the page's order, from
    naver_variants.choose_variants' simple_options (a paid value is there only where the category takes paid
    variants). A value written twice counts once."""
    groups: dict[str, dict[str, int]] = {}
    for o in simple:
        name, value = _tidy(o.get("group") or ""), o.get("name") or ""
        if name and _tidy(value):
            groups.setdefault(name, {}).setdefault(value, int(o.get("extra_price") or 0))
    return [(n, list(vs.items())) for n, vs in groups.items() if len({_tidy(v) for v in vs}) > 1]


def free_choice_rows(names: list[str], rows: list[dict[str, Any]], groups: list[tuple[str, list[tuple[str, int]]]],
                     base: int | None) -> tuple[list[str], list[dict[str, Any]], list[str]]:
    """The seller's SIMPLE choices as option axes (CategoryRules.free_choices; the owner 2026-12-08, Choux candles:
    47 live products sold Siwolhyang's 5 scents and its colours as a note only, the buyer could not pick one and the
    order said none): every row crossed with every value of each group, its extra price added, the value kept as the
    seller wrote it (the SKU's tuple, the order's optionsKo). A product without combinations crosses one row at the
    product's price. Never more option axes than Shopify's 3 (the combinations that vary, plus the groups): then
    nothing is crossed and the note simple_options_left_out stays. -> (names, rows, the groups crossed)."""
    if not groups or names and not rows:            # combinations none of which is chosen: no_variants holds
        return names, rows, []
    if any(len(r["options"]) != len(names) for r in rows):   # rows not of the groups: options_unaligned holds
        return names, rows, []
    varying = sum(1 for i in range(len(names)) if len({_tidy(r["options"][i]) for r in rows}) > 1)
    if varying + len(groups) > SHOPIFY_MAX_OPTIONS:
        return names, rows, []
    taken = {_axis_name(_tidy(n)) for n in names}   # the names shown ((선택)컬러 is 컬러)
    if any(_axis_name(_tidy(g)) in taken for g, _ in groups) \
            or len({_axis_name(_tidy(g)) for g, _ in groups}) < len(groups):
        return names, rows, []                      # a SIMPLE group named as another axis: Shopify's option names
                                                    # are unique, left as the note
    start = rows or [{"id": None, "options": [], "price": base, "is_available": True}]
    out: list[dict[str, Any]] = []
    for r in start:
        made = [r]
        for _, values in groups:
            made = [{**m, "options": [*m["options"], v],
                     "raw_options": [*(m.get("raw_options") or m["options"]), v],
                     "price": None if m.get("price") is None else m["price"] + extra}
                    for m in made for v, extra in values]
        out += made
    return [*names, *(g for g, _ in groups)], out, [g for g, _ in groups]


# a variant that sells one club of a set-or-single listing (sets_only, wedges 2026-11-15, the pilot's variants: "60
# Degree-1PC", "RH Black 52 Degree", "GRF539-52 degrees", "52 Degree Wedge / Silver"): a single word, or exactly one
# loft (44-72, a number of its own: "i60R" is a shaft) with no set word or count of two or more
_SINGLE_WORD_RE = re.compile(r"(?i)(?<![0-9])1\s*(?:pcs?|개|ea)(?![a-z])|단품|개별|싱글|single|낱개")
_SET_WORD_RE = re.compile(r"(?i)set|세트|셋트|(?<![0-9])[2-9]\s*(?:pcs?|개|종|피스|p)(?![a-z])")
_ONE_PIECE_RE = re.compile(r"(?i)(?<![0-9])1\s*(?:개|pcs?|ea)(?![a-z0-9])\s*[)\]]?\s*$")   # the title's end: one piece
_LOFT_RE = re.compile(r"(?<![0-9A-Za-z])(?:4[4-9]|5[0-9]|6[0-9]|7[0-2])(?![0-9A-Za-z])")   # "i60R" is a shaft


def _club_slots(names: list[str]) -> bool:
    """Option axes that each pick one club of the set: names equal but for a number ("옵션 1" / "옵션 2", "웨지 로프트
    바운스 선택-1" / "-2" / "-3", "SB웨지1" / "SB웨지2"): the same loft on two of them is two clubs."""
    return len(names) > 1 and len({re.sub(r"[\d\s\-_/.#]+$", "", re.sub(r"\d+", "#", n)).strip() for n in names}) == 1


# a loft glued to the letters before it, then a degree word: "LH0160 Degree" (13312155382), "left hand60 degree"
# (13312109978), Yamato left-hand wedges one loft a variant, published as sets (review 2026-11-17); read only where no
# loft of its own is written. The digits must follow a letter: "1056도", "SW56-10 Degree" stay unread. Over every
# collected line of the shop (2026-11-17) it reads those 2 listings and "PW50도" of a junior iron set (50002787, its
# other variants "7번36도": not every variant one club, no change).
_GLUED_LOFT_RE = re.compile(r"(?i)(?<=[a-z])\d{0,3}?(4[4-9]|5\d|6\d|7[0-2])(?=\s*(?:degrees?|deg|도|°))")
# a value that is one bare club name, "Sand Wedge" / "6 Iron" / "8 Iron" (KVV 13163034573, review 2026-11-17: one
# club a variant, published as a set): read only where the listing is no iron set or full set (bare=True)
_BARE_CLUB_RE = re.compile(r"(?i)\s*(?:(?:[3-9]|1[01])\s*(?:번\s*)?(?:iron|아이언)|(?:sand|gap|lob|pitching|approach)\s*wedge"
                           r"|(?:샌드|갭|로브|롭|피칭|어프로치)\s*웨지|[pagsl]w)\s*")
_A_CLUB_RE = re.compile(r"(?i)(?<![\d.])(?:[1-9]|1[01])\s*(?:번\s*)?(?:iron|아이언)(?![a-z])|(?:sand|gap|lob|pitching"
                        r"|approach|샌드|갭|로브|롭|피칭|어프로치)\s*(?:wedge|웨지)|(?<![a-z])[pagsl]w(?![a-z])")


def single_club(values: list[str], names: list[str] | tuple[str, ...] = (), bare: bool = False) -> bool:
    """The variant's own words say it sells one club (sets_only). A loft repeated on axes that describe one club
    ("Size: 56 Degree" + "Style Name: Black 56 Degree", Yamato 12951827729 / 12921931106, 2026-11-15: published as
    sets, every variant one wedge) counts once; on axes that are club slots (_club_slots: TaylorMade MG5 "52.09 SB" on
    옵션 1 and 옵션 2) each counts. A loft glued to letters ("LH0160 Degree") counts where no other is written; with
    bare, a value that is one bare club name ("Sand Wedge", "6 Iron") is one club too."""
    text = " ".join(values)
    if _SET_WORD_RE.search(text):
        return False
    lofts = _LOFT_RE.findall(text) or _GLUED_LOFT_RE.findall(text)
    if not _club_slots(list(names)):
        lofts = list(set(lofts))
    if bool(_SINGLE_WORD_RE.search(text)) or len(lofts) == 1:
        return True
    return bare and not _club_slots(list(names)) and len(lofts) <= 1 \
        and any(_BARE_CLUB_RE.fullmatch(v) for v in values) and len(_A_CLUB_RE.findall(text)) == 1


# a listing filed under wedge sets that sells an iron set or a full set (wedge_sets: 50002783, 2026-11-16, the
# overnight wedge scroll published 9 iron sets into the wedge-sets section: 13370424163 Cleveland ZipCore XL
# "Regular+4-PW", 13383002675 Callaway Apex "Regular+3 Iron- PW", 13385696985 TaylorMade Stealth "Stiff+5-P/A",
# 13370491895 Acer XV "( 5-9/ PW/ GW)" and "7피스 8피스", 13383404156 MAZEL "3456789피칭", 13603085795 MAZEL
# "123456789", 13377696273 Yamato "5 6 7 8 9 피윙", 13601554331 PGM "아이언 세트 59 PW SW"). Measured on the shop's 502
# listings of 50002783: no wedge set writes an iron run, a count of 6 to 16 clubs, or "아이언 세트" without "웨지 세트".
# An iron run: a start iron 3-7 ("#5", "5번", "4i", "4 Iron") to 9 / P / PW / AW / GW / SW, or a run of single
# digits ending at 9 written together ("3456789", "123456789") or apart ("5 6 7 8 9"). Not one (review 2026-11-16,
# wedge titles that could come): a day or age span ("7-9일", "3~9 days", "7-9 years"), a numbered option or a model
# number before a wedge and its loft ("1-AW 52도", "타입 2 - SW 56도", "RTX 6 - SW 56도": no start iron 1-2, no loft
# after the end), a spaced dash to a wedge with no iron word ("CBX 4 - AW/SW"); two-digit lofts ("52-56-60",
# "48-60도", "505254565860") never.
_IRON_RANGE_RE = re.compile(r"(?i)(?<![\d.a-z#])#?[3-7](?:\s*(?P<iron>번|iron|i|아이언))?(?P<sp1>\s*)[-~–](?P<sp2>\s*)"
                            r"(?:9(?![\d.])(?!\s*(?:years?|yrs?|세|살|일|days?|주|weeks?|개월|months?|시))"
                            r"|(?:pw?|피칭)(?![a-z])(?!\s*\d{2})|(?P<wedge>[ags]w)(?![a-z])(?!\s*\d{2}))")
_DIGIT_RUN_RE = re.compile(r"(?<![\d.])\d{4,9}(?![\d.])")
_SPACED_RUN_RE = re.compile(r"(?<![\d.])[1-7](?:\s*[ ,/]\s*\d(?![\d.])){3,}")
# a count of 6 to 16 clubs (a wedge set's is 2-4 in the 502 listings): "7피스", "9PCS", "11 PIECE", "12pcs" as they
# stand; "N개 / N본 / N자루" only before a set word ("10개 세트", "14본 구성"): "골프공 12개 증정", "헤드커버 10개",
# "10본 한정", "52개 샌드 56개" (a loft read as a count) and "6개월" are not one (review 2026-11-16). A count right after
# 웨지 counts wedges ("웨지 6개 세트 48 50 52 54 56 58", "웨지 6피스 세트"): a wedge set, not held.
_CLUB_COUNT_RE = re.compile(r"(?i)(?<![\d.])(\d{1,2})\s*(?:(?:피스|pcs?|pieces?)(?![a-z])"
                            r"|(?:개|본|자루)(?=\s*(?:풀\s*)?(?:세트|구성|set(?![a-z]))))")
_WEDGE_BEFORE_RE = re.compile(r"(?i)(?:웨지|wedges?)\s*$")
# also with a count between: "프로기어 04 아이언 5개 세트" (#7 #8 #9 PW AW, 10774881312, the overnight scroll 2026-11-16)
_IRON_SET_RE = re.compile(r"(?i)아이언\s*(?:\d{1,2}\s*(?:개|종|피스|pcs?|본)\s*)?세트|iron\s*set")
# "웨지 (아이언) 세트" (iron-type wedges), also with lofts, wedge letters or a count between: "웨지 AW SW 2개 세트",
# "웨지 50 56 2종 세트" (a wedge pair sold to match an iron set, review 2026-11-16)
_WEDGE_SET_RE = re.compile(r"(?i)웨지(?:\s*(?:\d{2}\s*(?:도|°)?|[agpsl]w(?![a-z])))*\s*(?:아이언\s*)?"
                           r"(?:\d{1,2}\s*(?:개|종|피스|pcs?)\s*)?세트|wedge\s*set")
# a value that is one club: KVV 13163034573 "골프 웨지 KVV 아이언 세트", variants 6 Iron / 8 Iron / Sand Wedge, one
# club a variant: not an iron set (2026-11-16; since 2026-11-17 held single_only, each value a bare club name:
# single_club bare); a single loft ("56 Degree", "56도") is one club too
_ONE_CLUB_RE = re.compile(r"(?i)\s*(?:\d{1,2}\s*(?:번\s*)?(?:iron|아이언)|(?:sand|pitching|gap|lob|approach)\s*wedge|"
                          r"(?:샌드|피칭|갭|로브|롭|어프로치)\s*웨지|[psagl]w|\d{2}\s*(?:도|°|degrees?))\s*")


# a full set, a wood set or a junior set filed under wedge sets with no iron run and under 6 clubs counted (2026-11-16,
# published the same night: 13469122120 "우드 골프 클럽 세트 3팩 드라이버 페어웨이", 13369466277 AGXGOLF "w드라이버
# 페어웨이", 12178193064 "골프클럽세트 우드 아이언 퍼터 웨지", 13312275044 PGM "III 18피스 클럽 드라이 460CC",
# 13312309860 "퍼터 ... 아이언 웨지 드라이버 ... 스탠드", 13383629001 Pro X "컴플리트 골프 세트", 13370403487 TaylorMade
# junior "4-6 years: 4 Piece Set", 13163081877 US Kids "Ages 6 to 8"). A club no wedge set holds (a driver, 460cc, a
# fairway wood, a wood, a hybrid, a utility) or a complete / full set is one in a title or a variant; not a cover or a
# grip for one ("우드 헤드커버", "드라이버 커버"), a utility wedge ("유틸리티 웨지", Olimar 4피스 웨지 세트), a "컴플리트
# 웨지 세트" (Mazek's wedge sets) or a "웨지 풀세트". A putter or a bag counts only with another club family or "클럽
# 세트" (a bag sold with a full set: World Eagle "클럽 세트 ... 11개 경량 캐디백"), never as a gift ("퍼터 증정"). A
# junior word or an age span with a set word holds unless a wedge set is written ("핑 프로디 G 주니어 골프 웨지 2종
# 세트"). Measured on the shop's 604 listings of 50002783, then 616 after the review (2026-11-16): 16 published held.
# Not a cover or a grip, also after a list of clubs ("드라이버 우드 커버 증정"); not a wedge or a sole of that kind
# ("하이브리드 웨지 세트", "유틸리티 샌드 웨지", "웨지 세트 하이브리드 솔": hybrid wedges exist); not a wood tee ("우드티
# 증정") nor a name ending in 우드 ("할리우드", "언더우드"). Review 2026-11-16, probe titles: none of them in the shop yet.
_CLUB_WORDS = r"드라이버|우드|유틸(?:리티)?|하이브리드|페어웨이|퍼터|driver|woods?|fairway|hybrid|utility|putter"
_GEAR_AFTER = (r"(?!(?:\s*(?:" + _CLUB_WORDS + r"|용|/|,|&|\+))*\s*(?:헤드\s*)?(?:커버|그립|cover|grip|headcover))")
_WEDGE_AFTER = (r"(?!\s*(?:(?:샌드|갭|롭|로브|피칭|어프로치|sand|gap|lob|pitching|approach)\s*)?"
                r"(?:웨지|wedges?|솔|soles?)(?![a-z]))")
_WOOD_RE = re.compile(r"(?i)(?:driver(?![a-z])|드라이버|460\s*cc|(?P<fairway>fairway|페어웨이)(?!\s*(?:우드|woods?))"
                      r"|fairway|페어웨이|(?<![a-z])woods?(?![a-z])(?!\s*tees?)|(?<!할리)(?<!언더)(?<!하드)(?<!로즈)우드"
                      r"(?!\s*티)|(?:hybrid|하이브리드|유틸리티|유틸(?!리티)|utility)" + _WEDGE_AFTER + r")" + _GEAR_AFTER)
# a complete / full set: not right after 웨지 ("웨지 3종 풀세트"), nor where a wedge set is written (_wedge_set_written);
# "완비" (PRECISE M3 "여성용 완비 ... 골프 클럽 세트" 13603361909), "이그제큐티브" / "골프 클럽 셋트" (AGXGOLF XLT
# Executive 13384214680), both published as wedge sets by the overnight scroll 2026-11-16
_COMPLETE_RE = re.compile(r"(?i)complete(?!\s*wedge)|컴플리트(?!\s*웨지)|풀\s*[세셋]트|풀셋|full\s*set|완비|이그제큐티브|"
                          r"executive|(?:클럽|골프채)\s*[세셋]트|club\s*set")
# a practice toy or one adjustable club, not a set of wedges ("골프 웨지 조절식 피칭 ... 퍼팅 연습 세트 연습용 폼 볼"
# 13163054038, "스포츠완구 골프 연습 세트" 13863445070, 2026-11-16)
_PRACTICE_RE = re.compile(r"(?i)조절식|조절\s*가능|adjustable|연습\s*(?:용\s*)?(?:세트|폼|볼)|practice\s*set|플라스틱|plastic")
# the listing's tail (after the 330th, 2026-11-17) holds what is not a wedge at all (stone splitters, golf pants, a
# putting ring, a chipping game, "Qi10") and single clubs (one wedge or iron, "단품"): a wedge-sets listing names a
# wedge (a word, a letter, a loft in degrees, "AS": PRGR egg M-40 AS 13063514605) and a set or two lofts in its title
_A_WEDGE_RE = re.compile(r"(?i)웨지|웻지|wedge|(?<![a-z])[agslp]w(?![a-z])|\d{2}\s*(?:도|°|degree)|(?-i:(?<![A-Za-z])AS(?![A-Za-z]))")
_WEDGE_RIGHT_BEFORE_RE = re.compile(r"(?i)(?:웨지|wedges?)\s*(?:\d{1,2}\s*(?:개|종|피스|pcs?)\s*)?$")
_WEDGE_LETTER_RE = re.compile(r"(?i)(?<![a-z])([agsl]w)(?![a-z])")
_LOFT_DEGREE_RE = re.compile(r"(\d{2})\s*(?:도|°)")
# a count of wedges written: "웨지 3종", "3 Wedges", "3-Piece Wedges" (Mazek "여성 컴플리트 세트 웨지 3종", probe)
_WEDGE_COUNT_RE = re.compile(r"(?i)웨지\s*\d{1,2}\s*(?:개|종|피스|pcs?|본)|(?<![\d.])\d{1,2}\s*(?:-?\s*(?:pcs?|pieces?)\s*)?"
                             r"wedges?(?![a-z])")
# a putter or a bag ("골프백", not "골프 백스핀": Roiko "맥스 백스핀용"), and the gift or the gear around one ("퍼터 증정",
# "무료 캐디백", "퍼터 헤드커버 포함", "캐디백 수납"): not a club of a set
_BAG = r"(?:캐디|스탠드|카트|골프)\s*백(?!\s*스핀)"    # glued words are a seller's: "경량 캐디백블랙" (13165737174)
_PUTTER_BAG_RE = re.compile(r"(?i)퍼터|putter|" + _BAG + r"|(?:caddie|caddy|stand|cart|golf)\s*bag(?![a-z])")
_GIFT_AFTER_RE = re.compile(r"(?i)^\s*(?:용\s*)?(?:증정|사은품|서비스|gift|free|케이스|case|(?:헤드\s*)?커버|cover|headcover|"
                            r"그립|grip|포함|수납|무료)")
_GIFT_BEFORE_RE = re.compile(r"(?i)(?:증정|사은품|무료|free|bonus|보너스)\s*$")
_WITH_CLUBS_RE = re.compile(r"(?i)아이언(?!\s*(?:형|타입)?\s*웨지)|iron(?![a-z])(?!\s*-?\s*type)|퍼터|putter|"
                            r"(?P<set>클럽\s*세트|골프채\s*세트|club\s*set)")
# a junior word, or an age span of a child ("4-6 years", "3-5세", "Ages 6"): not a loft span before 세트 ("웨지 52-56
# 세트", "50-54-58 세트") nor a grown-up's ("시니어 50~60세", review 2026-11-16)
_JUNIOR_RE = re.compile(r"(?i)주니어|junior|키즈|(?<![a-z])kids?(?![a-z])|아동|어린이|유소년|(?<![a-z])ages?\s*\d"
                        r"|(?<![\d.\-~–])(?:1[0-2]|[1-9])\s*(?:-|~|–|to)\s*(?:1[0-5]|[1-9])(?![\d.])\s*"
                        r"(?:years?|yrs?|세(?!트)|살)")
_SET_IN_RE = re.compile(r"(?i)세트|셋트|set(?![a-z])")
# a set of shafts filed under wedge sets by an agency that puts "골프 웨지" first ("골프 웨지 일본 N S 프로 모더스
# 샤프트 플렉스 선택 - 3개 세트" 13163052613, "골프 웨지 ... 스피너 샤프트 세트 3개" 13163054725, review 2026-11-17):
# held only where no wedge is named after that prefix and no two lofts are written ("조디아 WMS2 웨지 & ZNE 웨지 전용
# 샤프트 3개 세트" 13826837511, shafts for its wedges with 48°/52°/56° rows, is not touched)
_SHAFT_SET_RE = re.compile(r"샤프트\s*(?:플렉스\s*선택\s*[-–]?\s*)?(?:[2-9]\s*(?:개|종|피스|pcs?)\s*)?세트"
                           r"|(?i:shafts?\s*set|set\s*of\s*\d+\s*shafts)")
_AGENCY_WEDGE_PREFIX_RE = re.compile(r"^\s*골프\s*웨지\s+")
_WEDGE_WORD_RE = re.compile(r"(?i)웨지|wedge")
# tees of a material ("골프 웨지 가이즈 대나무 티 3-14인치 100개 250개 또는 1000개 세트" 13163078346, review
# 2026-11-17): a tee word with 대나무 / 목재 / bamboo / wooden, not a gift ("대나무 티 50개 증정", "+ bamboo tees") and
# not where the title writes a wedge set (bonus tees of a real set); "우드티", "블랙티" and "목재 티보다" are no tee pack
_TEES_RE = re.compile(r"(?i)(?:대나무|목재|bamboo|wooden?)\s*(?:골프\s*)?티(?![가-힣])"
                      r"|(?<![a-z])(?:bamboo|wooden?)\s+(?:golf\s+)?tees?(?![a-z])")
_TEE_GIFT_AFTER_RE = re.compile(r"(?i)^\s*(?:\d{1,4}\s*(?:개|pcs?|ea|p)\s*)?(?:용\s*)?(?:증정|사은품|서비스|gift|free|포함|"
                                r"무료|included)")
_TEE_GIFT_BEFORE_RE = re.compile(r"(?i)(?:증정|사은품|무료|free|bonus|보너스|\+|&|with|포함)\s*[:：]?\s*"
                                 r"(?:\d{1,4}\s*(?:개|pcs?)\s*)?$")


def _wedge_set_written(texts: list[str], joined: str) -> bool:
    """A wedge set written: "웨지 (lofts) 세트" / "wedge set", a wedge count ("웨지 3종", "3 Wedges"), or two distinct
    lofts or wedge letters (a loft with ° counted once: "56°" is one)."""
    if any(_WEDGE_SET_RE.search(t) for t in texts) or _WEDGE_COUNT_RE.search(joined):
        return True
    lofts = set(_LOFT_RE.findall(joined)) | set(_LOFT_DEGREE_RE.findall(joined))
    letters = {m.lower() for m in _WEDGE_LETTER_RE.findall(joined)}
    return len(lofts) + len(letters) >= 2


def _shaft_set(title: str, values: list[str]) -> str | None:
    """A set of shafts, no wedge (_SHAFT_SET_RE): the words, or None."""
    m = _SHAFT_SET_RE.search(title)
    if not m or _WEDGE_SET_RE.search(title) or _SET_WORD_RE.search(title[:m.start()]):
        return None   # the agency's wedge sets: "골프 웨지 세트 52 56 60도", "골프 웨지 ... 3피스 세트 KBS 샤프트 세트"
    rest = _AGENCY_WEDGE_PREFIX_RE.sub("", title)
    if _WEDGE_WORD_RE.search(rest) or _wedge_set_written([rest] + values, " | ".join([rest] + values)):
        return None
    return m.group(0)


def _tees(title: str, values: list[str]) -> str | None:
    """A pack of tees, no wedge set (_TEES_RE): the words, or None."""
    if _wedge_set_written([title], title):
        return None
    joined = " | ".join([title] + values)
    for m in _TEES_RE.finditer(joined):
        if not (_TEE_GIFT_AFTER_RE.search(joined[m.end():]) or _TEE_GIFT_BEFORE_RE.search(joined[:m.start()])):
            return m.group(0)
    return None


def _gift(joined: str, m: re.Match[str]) -> bool:
    """A gift, a case or the gear of the putter or bag at m ("퍼터 증정", "무료 캐디백", "퍼터 헤드커버"): not a club."""
    return bool(_GIFT_AFTER_RE.search(joined[m.end():]) or _GIFT_BEFORE_RE.search(joined[:m.start()]))


def _full_set(texts: list[str]) -> str | None:
    """The word that makes a listing of wedge sets a full set, a wood set or a junior set (_WOOD_RE, _COMPLETE_RE,
    _PUTTER_BAG_RE, _JUNIOR_RE)."""
    joined = " | ".join(texts)
    written = _wedge_set_written(texts, joined)
    for m in _WOOD_RE.finditer(joined):
        if not (m.group("fairway") and written):     # "페어웨이 벙커 러프 웨지 3종 세트": where a wedge is used
            return m.group(0)
    if not written:
        for text in texts:
            for m in _COMPLETE_RE.finditer(text):
                if not _WEDGE_RIGHT_BEFORE_RE.search(text[:m.start()]):
                    return m.group(0)
    for m in _PUTTER_BAG_RE.finditer(joined):
        if _gift(joined, m):
            continue
        others = [w for w in _WITH_CLUBS_RE.finditer(joined)
                  if w.span() != m.span() and not (w.group("set") and written)
                  and not (_PUTTER_BAG_RE.fullmatch(w.group(0)) and _gift(joined, w))]
        if others:
            return m.group(0)
    if not written:     # a bag with no wedge set written: "윌슨 여성 프로필 카트백 골프 세트" (13370640792, 2026-11-16)
        for m in _PUTTER_BAG_RE.finditer(joined):
            if not re.fullmatch(r"(?i)퍼터|putter", m.group(0)) and not _gift(joined, m):
                return m.group(0)
    if (junior := _JUNIOR_RE.search(joined)) and _SET_IN_RE.search(joined) \
            and not any(_WEDGE_SET_RE.search(t) for t in texts):
        return junior.group(0)
    return None


# a variant that is one numbered iron ("우측 22년형 스틸 실버 8번 아이언", "7 Iron"); a variant of one club otherwise:
# a named wedge ("피칭 웨지", "Sand Wedge") or "아이언 2종 (세트)" (MAZEL WM-X 13762637990, 2026-11-16)
_NUMBERED_IRON_RE = re.compile(r"(?i)(?<![\d.])(\d)\s*(?:번\s*)?(?:iron|아이언)(?![a-z])")
_ONE_WEDGE_RE = re.compile(r"(?i)(?:sand|pitching|gap|lob|approach|샌드|피칭|갭|로브|롭|어프로치)\s*(?:wedge|웨지)"
                           r"|(?<![a-z])[psagl]w(?![a-z])|아이언\s*\d\s*종")


def _numbered_irons(rows: list[list[str]]) -> list[int]:
    """The irons of a listing whose every variant is one club and three or more numbered irons are among them (one iron
    a variant, MAZEL WM-X "8번 아이언"); [] otherwise (KVV: 6 Iron / 8 Iron / Sand Wedge, two irons, stays)."""
    irons: set[int] = set()
    for r in rows:
        text = " ".join(r)
        found = {int(n) for n in _NUMBERED_IRON_RE.findall(text)}
        if len(found) > 1 or (not found and not _ONE_WEDGE_RE.search(text)) or (found and _LOFT_RE.search(text)):
            return []
        irons |= found
    return sorted(irons) if len(irons) >= 3 else []


def _iron_run(text: str) -> str | None:
    for m in _IRON_RANGE_RE.finditer(text):
        if m.group("wedge") and m.group("sp1") and m.group("sp2") and not m.group("iron"):
            continue                                    # "CBX 4 - AW/SW": a model number before the wedges
        return m.group(0)
    for m in _DIGIT_RUN_RE.finditer(text):
        d = m.group(0)
        if d.endswith("9") and all(int(b) - int(a) == 1 for a, b in zip(d, d[1:])):
            return d
    for m in _SPACED_RUN_RE.finditer(text):
        n = [int(x) for x in re.findall(r"\d", m.group(0))]
        if all(b - a == 1 for a, b in zip(n, n[1:])):
            return m.group(0)
    return None


def not_wedge_set(title: str, rows: list[list[str]]) -> str | None:
    """Why a listing of a wedge-sets category (wedge_sets) sells no wedge set: an iron run in the title or a variant's
    value, a count of 6 to 16 clubs ("7피스", "12 Piece"), a full set, a wood set or a junior set (_full_set: a driver,
    a wood, a hybrid, a complete set, a putter or a bag with other clubs, an age span), a practice set or an adjustable
    club (_PRACTICE_RE), a set of shafts (_shaft_set) or a pack of tees (_tees) with no wedge set, no wedge named, one
    club (no set and no two lofts in the title, or one loft and one wedge letter), every variant one club with three
    numbered irons or more (_numbered_irons), or "아이언 세트" in the title with no "웨지 세트" (unless each variant is
    one club: KVV). None: a wedge set as far as the words go."""
    for text in [title] + [v for r in rows for v in r]:
        if run := _iron_run(text):
            return f"an iron run ({run!r})"
        counts = [int(m.group(1)) for m in _CLUB_COUNT_RE.finditer(text)
                  if not _WEDGE_BEFORE_RE.search(text[:m.start()])]
        if many := [n for n in counts if 6 <= n <= 16]:
            return f"{max(many)} clubs ({text[:40]!r})"
    if word := _full_set([title] + [v for r in rows for v in r]):
        return f"a full set, a wood set or a junior set ({word!r})"
    if m := _PRACTICE_RE.search(" | ".join([title] + [v for r in rows for v in r])):
        return f"a practice set or an adjustable club ({m.group(0)!r})"
    if words := _shaft_set(title, [v for r in rows for v in r]):
        return f"a shaft set, no wedge ({words!r})"
    if words := _tees(title, [v for r in rows for v in r]):
        return f"tees, no wedge set ({words!r})"
    if not _A_WEDGE_RE.search(" | ".join([title] + [v for r in rows for v in r])):
        return "no wedge named"
    if not (_SET_WORD_RE.search(title) or _wedge_set_written([title], title)):
        return "one club: no set and no two lofts in the title"
    # one wedge letter and one loft are one club, not two ("요넥스 ... 로얄 이존 아이언 AW 로프트 49도" 13104702775,
    # review 2026-11-17: published as a set): no set word, no "웨지 세트" and no wedge count in the title
    if not _SET_WORD_RE.search(title) and not _WEDGE_SET_RE.search(title) and not _WEDGE_COUNT_RE.search(title) \
            and len(set(_LOFT_RE.findall(title)) | set(_LOFT_DEGREE_RE.findall(title))) == 1 \
            and len({m.lower() for m in _WEDGE_LETTER_RE.findall(title)}) == 1:
        return "one club: one loft and one letter"
    if irons := _numbered_irons(rows):
        return f"one numbered iron a variant ({', '.join(map(str, irons))})"
    if _IRON_SET_RE.search(title) and not _WEDGE_SET_RE.search(title) \
            and not (rows and all(any(_ONE_CLUB_RE.fullmatch(v) for v in r) for r in rows)):
        return "an iron set in the title, no wedge set"
    return None


# a title that sells a set or a single ("AS PREMIUM 남성용 또는 52 웨지 세트 싱글 페이스 웨지 CM 골프 밀드 50"
# 13312300055, review 2026-11-17: no option, published as a set) with no option to choose and no set named in the spec
# rows, the notice or the description (the title cut out of it): what is sold is not known (sets_only). Measured on
# the shop's collected lines 2026-11-17: 154 titles of 50002783 match the words, 1 of them with no option and no set
# named; the 50002787 junior "개인 클럽" titles match too but that category sells no sets only.
_SET_OR_SINGLE_RE = re.compile(r"(?i)세트\s*또는|또는\s*싱글|개별|개인|또는.*싱글|싱글.*또는|set\s*or\s*single|or\s*single")
_SET_NAMED_RE = re.compile(r"(?i)(?<![a-z])set(?![a-z])|세트|셋트|\b\d\s*/\s*\d\b|pcs|(?<![0-9])[2-9]\s*(?:개|종|피스|p)(?![a-z])")


def _set_or_single_unchosen(line: dict[str, Any]) -> bool:
    """The title says set or single (_SET_OR_SINGLE_RE), the page has no option group, and no spec row, notice row or
    description text (without the title) names a set (_SET_NAMED_RE)."""
    details, specs = line["details"], line.get("specs") or {}
    title = re.sub(r"\s+", " ", details.get("name") or "")
    groups = ((specs.get("options") or {}).get("option_groups")) or details.get("option_groups") or []
    if groups or not _SET_OR_SINGLE_RE.search(title):
        return False
    rows = [f"{r.get('label')} | {r.get('value')}" for r in specs.get("specs") or []]
    rows += [f"{r.get('label')} | {r.get('value')}" for r in (details.get("notice") or {}).get("items") or []]
    text = ((details.get("description") or {}).get("text") or "").replace(details.get("name") or "", "")
    return not (_SET_NAMED_RE.search(" ".join(rows)) or _SET_NAMED_RE.search(text))


# a choice of two loft sets written only in the text, no option group to pick one (Mirai Skull MW-23 10504295292,
# review 2026-11-17: title "(48도 52도 56도) (50도 54도 58도)", description "<48도 ,52도,56도>" / "<50도 54도 58도>
# 선택가능", one variant, published as one set at 3 x 280,000; the set is the buyer's message to the seller, which we
# cannot send). A group is (), <>, [], 【】 or ［］ holding only a run of 2+ lofts 44-72 (도 / ° optional, spaces,
# commas, "/" or "·" between); two runs joined by "or" / "또는" / "혹은" count too. Not a group: a loft range
# "(46도~52도)" (13278647591), one loft "(47도)" (11006400319). Measured read-only 2026-11-18 on the shop's 3,173
# latest lines: 1 hit (10504295292); a bare choice-word scan hits 306 boilerplate texts, so two groups are needed.
_LOFT_NUM = r"(?:4[4-9]|5\d|6\d|7[0-2])(?![0-9.])(?:\s*(?:도|°))?"
_LOFT_RUN = rf"{_LOFT_NUM}(?:\s*[,/·]\s*{_LOFT_NUM}|\s+{_LOFT_NUM})+"
_LOFT_GROUP_RE = re.compile(rf"[(<\[【［]\s*({_LOFT_RUN})\s*[)>\]】］]")
_LOFT_OR_RE = re.compile(rf"(?i)(?<![0-9A-Za-z.])({_LOFT_RUN})\s*(?:(?<![a-z])or(?![a-z])|또는|혹은)\s*({_LOFT_RUN})")
_CHOICE_WORD_RE = re.compile(r"선택\s*가능|택\s*1|중(?:에서)?\s*(?:택|선택)|골라")


def _loft_sets(text: str) -> list[tuple[int, ...]]:
    """The distinct loft sets of the bracketed groups and or-joined runs in text, in first-seen order (a set written
    twice, the "제품명:" line repeating the title, counts once)."""
    found: list[tuple[int, tuple[int, ...]]] = [(m.start(1), tuple(int(n) for n in re.findall(r"\d+", m.group(1))))
                                                 for m in _LOFT_GROUP_RE.finditer(text)]
    found += [(m.start(i), tuple(int(n) for n in re.findall(r"\d+", m.group(i))))
              for m in _LOFT_OR_RE.finditer(text) for i in (1, 2)]
    sets: list[tuple[int, ...]] = []
    for _, lofts in sorted(found):
        if not any(set(lofts) == set(s) for s in sets):
            sets.append(lofts)
    return sets


def _choice_in_text(title: str, description: str) -> str | None:
    """Two or more loft sets offered as alternatives in the title (bracketed groups or or-joined runs), or in a
    description line holding a choice word (선택가능, 택1, 중 택, 골라) together with the two lines before it -> the
    held detail, the sets in first-seen order; else None."""
    sets = _loft_sets(title)
    if len(sets) < 2:
        lines = description.splitlines()
        for i, text in enumerate(lines):
            if _CHOICE_WORD_RE.search(text) and len(sets := _loft_sets("\n".join(lines[max(0, i - 2):i + 1]))) > 1:
                break
        else:
            return None
    count = {2: "two", 3: "three"}.get(len(sets), str(len(sets)))
    return f"{count} loft sets offered in the text ({' | '.join('/'.join(map(str, s)) for s in sets)}), no option " \
           "chooses one"


def options_and_variants(line: dict[str, Any], rules: ShopRules, key: str, cat: CategoryRules,
                         leave_out_model: str | None = None,
                         owner_drop: Mapping[str, list[str]] | None = None,
                         contents_kind: str | None = None) -> dict[str, Any]:
    """-> {options, facts, variants, held, skipped_paid, duplicate_values, capped} in Korean. The variant choice is the category's
    (cat.paid_variants), made again from the page's options: the collected line's own choice may differ."""
    specs = line["specs"]
    base = line["details"]["pricing"]["discounted_price"]
    choice: dict[str, Any] = dict(choose_variants(specs["options"], base, paid=cat.paid_variants))
    groups = [g for g in (specs["options"] or {}).get("option_groups") or []     # the axes: what measures.bind
              if g.get("type") not in ("CUSTOM", "SIMPLE")]                     # and parse_page_options count
    names = [g.get("name") or "" for g in groups]
    rows = [r for r in choice.get("variants") or [] if r.get("options")]
    # a seller's "write a delivery message" row is not a version of the product (2026-11-05: 선택사항 = 인기조합 /
    # 배송메세지기입 on a TaylorMade set); a product of only such rows keeps them (nothing else to sell)
    real = [r for r in rows if not any(_DELIVERY_NOTE_RE.search(v) or _contact_only(v) for v in r["options"])]
    rows = real or rows
    rows = _uncut(rows, _option_list(line))        # values Naver cut at 25 characters, whole again (C52)
    free_crossed: list[str] = []
    if cat.free_choices:                           # the seller's free scent / colour: the buyer's option (2026-12-08)
        names, rows, free_crossed = free_choice_rows(names, rows, free_choice_groups(choice.get("simple_options") or []),
                                                base)
    repeated = None
    if rows and all(len(r["options"]) == len(names) for r in rows) and (echo := _echo_axes(rows, len(names))):
        agreeing = [r for r in rows if _echoes_agree(r, *echo)]
        if agreeing and len(agreeing) < len(rows):  # two axes saying one thing: the rows where they agree (C56)
            repeated = f"{_tidy(names[echo[1]])} repeats {_tidy(names[echo[0]])}: {len(rows)} -> {len(agreeing)} rows"
            rows = agreeing
    # an iron set or a full set filed under wedge sets (2026-11-16, the overnight wedge scroll), read on every row;
    # held after single_only, which stays the code of a listing of single wedges (12911658622 "아이언세트", by loft)
    why = not_wedge_set(re.sub(r"\s+", " ", line["details"].get("name") or ""), [r["options"] for r in rows]) \
        if cat.wedge_sets else None
    if cat.sets_only and _ONE_PIECE_RE.search(re.sub(r"\s+", " ", line["details"].get("name") or "")) \
            and not any(_SET_WORD_RE.search(" ".join(r["options"])) for r in rows):
        # "웨지 세트 52 56 60도 ... 실버 1개": the title sells one piece of the set (2026-11-15, the wedge pilot)
        return {"options": [], "facts": [], "variants": [], "held": [{"code": "single_only", "detail":
                "the title sells one piece (1개, 1pc)"}], "skipped_paid": 0, "duplicate_values": [], "capped": None}
    if cat.sets_only and not rows and _set_or_single_unchosen(line):
        return {"options": [], "facts": [], "variants": [], "held": [{"code": "single_only", "detail":
                "the title sells a set or a single, no option chooses it"}], "skipped_paid": 0,
                "duplicate_values": [], "capped": None}
    if cat.sets_only and rows:                   # a single club's variant is not sold; only such: held
        # a bare club name ("Sand Wedge", "6 Iron") is one club only where the listing is no iron set or full set:
        # those keep their not_wedge_set code (MAZEL WM-X "8번 아이언", review 2026-11-17)
        sets = [r for r in rows if not single_club(r["options"], names, bare=why is None)]
        if not sets:
            return {"options": [], "facts": [], "variants": [], "held": [{"code": "single_only", "detail":
                    f"{len(rows)} variants, each one club"}], "skipped_paid": 0, "duplicate_values": [], "capped": None}
        rows = sets
    if why:
        return {"options": [], "facts": [], "variants": [], "held": [{"code": "not_wedge_set", "detail": why}],
                "skipped_paid": 0, "duplicate_values": [], "capped": None}
    # two loft sets offered only in the text, no option group (Mirai 10504295292, 2026-11-18): after not_wedge_set
    if cat.wedge_sets and not rows and not ((specs["options"] or {}).get("option_groups")
                                            or line["details"].get("option_groups")) \
            and (offered := _choice_in_text(re.sub(r"\s+", " ", line["details"].get("name") or ""),
                                            (line["details"].get("description") or {}).get("text") or "")):
        return {"options": [], "facts": [], "variants": [], "held": [{"code": "choice_in_text_only",
                "detail": offered}], "skipped_paid": 0, "duplicate_values": [], "capped": None}
    if rows and any(len(r["options"]) != len(names) for r in rows):           # rows that do not fit the groups:
        return {"options": [], "facts": [], "variants": [], "held": [{             # never publish one of them alone
            "code": "options_unaligned", "detail": f"{len(names)} option groups, rows of "
            f"{sorted({len(r['options']) for r in rows})} values"}], "skipped_paid": 0, "duplicate_values": [],
            "capped": None}
    left_out = mixed = model_left_out = None
    by_owner = None
    if owner_drop and rows:                        # the owner's word on one product (variants_by_owner.json, 2026-11-25)
        rows, by_owner = _owner_dropped(names, rows, owner_drop)     # every row named: none left out, held below
    if leave_out_model and rows:                   # a women's model's rows in a men's product (prepare, 2026-11-25)
        code = re.sub(r"\s+", "", leave_out_model).upper()
        model_rows = [r for r in rows if any(code in re.sub(r"\s+", "", str(x)).upper() for x in r["options"])]
        if model_rows and len(model_rows) * 2 < len(rows):
            rows = [r for r in rows if r not in model_rows]
            model_left_out = f"{leave_out_model} ({len(model_rows)} variants)"
    left_out_values: list[str] = []
    if cat.variant_drop and rows:                  # a garment the section does not sell, sold as a design (2026-11-25)
        all_rows = rows
        rows, left_out, mixed = _drop_off_section(names, rows, cat.variant_drop,
                                                  str(((specs.get("category") or {}).get("id"))))
        # the left-out rows' option values for power.screen's left_out_options (2026-11-30, Nikon Coolshot 20i GII
        # 5535728774: "Coolshot 20i 배터리추가" (+30000) left out as off-section says its CR2 comes out, against
        # Naver's "배터리:내장배터리"); the note keeps its "N variants: values" text
        left_out_values = list(dict.fromkeys(_tidy(v) for r in all_rows if r not in rows for v in r["options"]))
    package = {p.get("variant_id"): p.get("fields") and current_defaults(
        current_bands(_notice_template(on_scale(p["fields"]), key, line.get("specs") or {}, p.get("variant_id")),
                      line.get("specs") or {}, p.get("variant_id"), _measures_table()),
        line.get("specs") or {}, p.get("variant_id"), _measures_table(), contents_kind,
        (line.get("listing") or {}).get("section"))
        for p in line.get("package") or []}
    product_id = line["details"]["id"]
    skipped = choice.get("skipped_paid") or 0
    facts: list[dict[str, str]] = []
    if not rows:                                   # no options: one default variant at the product's price
        return {"options": [], "facts": facts, "held": [] if not names else [{"code": "no_variants", "detail":
                f"{len(names)} option groups, no variant chosen (paid={choice.get('paid')})"}],
                "variants": [_variant(rules, key, product_id, [], base, None, True, package.get(None))],
                "skipped_paid": skipped, "duplicate_values": [], "capped": None}
    keep, rows = _drop_promo_axes(names, rows)
    wrapped = crossed = None
    if cat.gift_axis_out:                          # gift wrapping, a gift crossed with the colours (2026-11-30)
        keep, rows, wrapped = _drop_wrap_axes(names, keep, rows)
        rows, crossed = _split_gift_values(names, keep, rows, line["details"].get("name") or "")
    keep, rows, gifts = _drop_gift_axes(names, keep, rows) if cat.gift_axis_out else (keep, rows, None)
    gifts = "; ".join(x for x in (wrapped, crossed, gifts) if x) or None
    keep, rows, no_choice = _drop_no_choice(names, keep, rows, cat.paid_addons) if cat.no_choice_out \
        else (keep, rows, None)
    rows, fire_rows = _drop_fire_starter_rows(keep, rows)   # every shop: they never ship (2026-12-07)
    rows = _spacing_merged(rows, keep)
    slots: str | None = None
    slot_axes: list[int] = []
    if cat.wedge_sets:                             # a picker's slots: no repeated loft, one row per set (C01)
        before = len(rows)
        rows, repeats, orders, slot_axes = _slot_rows(names, keep, rows)
        if repeats or orders:
            slots = f"{before} -> {len(rows)} rows ({repeats} with a value repeated on two slots, {orders} reordered)"
        else:
            slot_axes = []
    capped = None
    page_order = {i: list(dict.fromkeys(_tidy(r["options"][i]) for r in rows)) for i in keep}
    varying = [i for i in keep if len({_tidy(r["options"][i]) for r in rows}) > 1]
    # a shop's cap leaves room for its set sizes (Choux: 33 x 3); a product of three option axes has no room for a Set
    # Size option, so it is sold as listed (set_pricing._as_listed) and keeps Shopify's 100 (2026-12-07, the full
    # Christmas job: Cellarmoon 7504199588's 80 scent x colour x wrapping rows went out as 33, in-stock pairs missing)
    cap = max(rules.variant_cap, SHOPIFY_MAX_VARIANTS) if len(varying) >= SHOPIFY_MAX_OPTIONS else rules.variant_cap
    if any(names[i] in free_crossed for i in varying):   # a free choice still an axis (not a wrapping dropped):
        cap = max(cap, SHOPIFY_MAX_VARIANTS)       # every pair kept up to Shopify's 100: such a product's sets are
                                                   # fewer sizes (set_pricing.sizes), never fewer choices
    category_id = str((specs.get("category") or {}).get("id"))
    fold_rungs, fold_cap = None, None
    if FOLD_ON and len(varying) >= SHOPIFY_MAX_OPTIONS and category_id in SCENT_PIECES \
            and (scent_sets := set_rule(rules.shop.value, category_id)) \
            and any(_free_axis([{"options_ko": [r["options"][i] for i in varying], "price_krw": r["price"]}
                                for r in rows], k) for k in range(len(varying))):
        # a home scent of three options with a free one: folded in prepare (fold_free_options, 2026-12-11), every
        # pair kept until then
        fold_rungs, fold_cap, cap = max(len(x) for x in scent_sets.ladders), cap, max(cap, len(rows))
    if len(rows) > cap:                            # more than the shop sells: the first ones, every value kept
        capped = f"{len(rows)} -> {cap}"
        rows = _capped(rows, varying, cap, rules.cap_every_value)
    values = {i: [v for v in page_order[i] if any(_tidy(r["options"][i]) == v for r in rows)] for i in keep}
    axes = [i for i in keep if len(values[i]) > 1]
    shown = {i: {v: v for v in values[i]} for i in keep}
    duplicate = []
    colour_named: set[int] = set()
    for i in axes:                                 # "선택1 9도SR" -> "9도SR"; kept when two values would then be one
        plain = _unnumbered(values[i])
        if plain and len(set(plain)) == len(plain):
            shown[i] = dict(zip(values[i], plain))
            values[i] = plain
        elif plain:
            duplicate.append(_tidy(names[i]))
        bare = _without_notes(values[i])          # "L/세금미포함" -> "L" (a note, not a version)
        if bare:
            shown[i] = {raw: dict(zip(values[i], bare))[v] for raw, v in shown[i].items()}
            values[i] = bare
        bare = _without_pack_head(values[i], line["details"].get("name") or "") \
            if category_id in SCENT_PIECES else None    # "18gx15P 앤티크로즈" -> "앤티크로즈" (2026-12-11)
        if bare:
            shown[i] = {raw: dict(zip(values[i], bare))[v] for raw, v in shown[i].items()}
            values[i] = bare
        plain = _without_price_hints(values[i])   # "골프거리측정기 단품(+0)" -> "골프거리측정기 단품" (11863876681)
        if plain:
            shown[i] = {raw: dict(zip(values[i], plain))[v] for raw, v in shown[i].items()}
            values[i] = plain
        plain = _without_item_numbers(values[i]) if _ITEM_NO_NAME_RE.search(names[i]) else None
        if plain:                                  # "Navy/싱글 「3295」" -> "Navy/싱글" (13454840028, 2026-11-27)
            shown[i] = {raw: dict(zip(values[i], plain))[v] for raw, v in shown[i].items()}
            values[i] = plain
        plain = _unindexed(values[i]) if cat.wedge_sets else None     # "1 52 56 60 Degree Set" (C52)
        if plain:
            shown[i] = {raw: dict(zip(values[i], plain))[v] for raw, v in shown[i].items()}
            values[i] = plain
        plain = _unwrapped_all(values[i])         # "(블랙)" -> "블랙" (7868705192, 2026-11-28)
        if plain:
            shown[i] = {raw: dict(zip(values[i], plain))[v] for raw, v in shown[i].items()}
            values[i] = plain
        plain = _without_shared_head(values[i], line["details"].get("name") or "",
                                     (specs.get("category") or {}).get("id"))
        if plain:                                  # "글렌 항공커버 블랙" -> "블랙" (9440018039, 2026-11-28)
            shown[i] = {raw: dict(zip(values[i], plain))[v] for raw, v in shown[i].items()}
            values[i] = plain
            if not _COLOUR_IN_NAME_RE.search(names[i]) and not any(
                    _COLOUR_IN_NAME_RE.search(n) for j, n in enumerate(names) if j != i):
                colour_named.add(i)                # "글렌 남성용" over colours: 컬러, never "Men's"; never a second
                # 컬러 axis beside one (the review of the second round, 2026-11-28: Shopify needs unique option names)
    for i in axes:                                 # "모델" over "1.White" / "2.Grey": 컬러 (8262396351, 2026-11-30)
        if _MODEL_AXIS_RE.match(_tidy(names[i])) and all(_colours_only(v) for v in values[i]) \
                and not any(_COLOUR_IN_NAME_RE.search(n) for j, n in enumerate(names) if j != i and j in axes) \
                and not colour_named - {i}:
            colour_named.add(i)
    if cat.wedge_sets and len(axes) == 2:          # one axis repeating the other: one axis (the wedge pilot; a full
        # set's iron axis repeating the driver's flex, 13318598728 / 11054109357, names the set's parts: both kept)
        drop = _repeated_axis([(shown[axes[0]][_tidy(r["options"][axes[0]])],
                                shown[axes[1]][_tidy(r["options"][axes[1]])]) for r in rows])
        if drop is not None:
            gone, kept = axes[drop], axes[1 - drop]
            said = f"{_tidy(names[gone])} said by {_tidy(names[kept])}: one axis"
            repeated = f"{repeated}; {said}" if repeated else said
            axes = [kept]
    for i in keep:
        if len(values[i]) == 1 and names[i] not in HIDDEN_ROWS:   # a one-value axis (not one left out above)
            label = _tidy(names[i])                            # "선택: 남성풀세트": the value says it all
            label = _axis_name(label)
            one = _unwrapped(_without_price_hint(values[i][0]))   # "(블랙)" (7868705192, 2026-11-28), "단품(+0)"
            if _COLOUR_IN_NAME_RE.search(label) and _model_code_value(one, specs.get("specs") or [],
                                                                      line["details"].get("name") or ""):
                continue                           # "(L5)" under 색상: the model's name, no choice (6202633616)
            facts.append({"label_ko": _fact_label(label, one), "value_ko": one})   # (11863876681, 2026-11-30)
    today = {v.get("id"): v.get("is_today_dispatch") for v in (specs["options"] or {}).get("variants") or []}
    variants = [_variant(rules, key, product_id, r.get("raw_options") or r["options"], r["price"], r.get("id"),
                         r.get("is_available"), package.get(r.get("id")),
                         [shown[i][_tidy(r["options"][i])] for i in axes], today.get(r.get("id"))) for r in rows]
    free_axes = [i for i in axes if names[i] in free_crossed]
    # what the owner picks on Naver beside the variant (2026-12-08): the crossed groups' values and a one-value
    # group's only value (Naver asks for it too: 11088527517's 꼬마눈사람 컬러 화이트), in the page's order
    fixed = {g: vs[0] for g, vs in _simple_values(choice.get("simple_options") or []).items() if len(vs) == 1} \
        if cat.free_choices else {}
    if free_axes or fixed:
        order = list(_simple_values(choice.get("simple_options") or []))
        for v, r in zip(variants, rows):
            picked = {_tidy(names[i]): r["options"][i] for i in free_axes} | fixed
            v["simple_ko"] = [{"group": g, "value": picked[g]} for g in order if g in picked]
    if not axes:
        variants = variants[:1]                    # one row (or only constant axes): the default variant
    held = []
    if len(axes) > MAX_AXES:
        held.append({"code": "axes_over_3", "detail": f"{len(axes)} option axes"})
    if by_owner and by_owner.get("all"):
        held.append({"code": "variants_by_owner", "detail": f"every variant named: {by_owner['all']}"[:200]})
    return {"options": [{"name_ko": "컬러" if i in colour_named else _axis_name(names[i]), "values_ko": values[i]}
                        for i in axes], "facts": facts,
            "variants": variants, "held": held, "skipped_paid": skipped, "duplicate_values": duplicate,
            "capped": capped, "axes_repeated": repeated, "slot_rows": slots, "gift_axes": gifts, "no_choice": no_choice,
            "free_choices": [_tidy(names[i]) for i in free_axes],
            "fire_rows": fire_rows, "fold_rungs": fold_rungs, "fold_cap": fold_cap,
            "slot_axes": [k for k, i in enumerate(axes) if i in slot_axes], "left_out": left_out,
            "left_out_values": left_out_values,
            "mixed_garments": mixed, "model_left_out": model_left_out, "by_owner": by_owner}


def _owner_dropped(names: list[str], rows: list[dict[str, Any]], drop: Mapping[str, list[str]]) \
        -> tuple[list[dict[str, Any]], dict[str, str] | None]:
    """The rows the owner leaves out of one product (run_transform.variants_by_owner: {option name or index: [values]},
    the owner 2026-11-25: 8191027841's basic joggers, 7455950253's 사선포켓 and 밀리터리 styles, 6033600342's fleece
    fabrics, each a style whose sizes the seller writes inconsistently), before the variant cap and the sizes. A value
    matches as written on Naver or without its numbering ("3-2. 밀리터리(일반)" = "밀리터리(일반)"), never a part of
    another ("사선포켓" is not "사선포켓Ver2"). -> (rows kept, {left_out: "N variants: option: values", unused:
    "option: values" the product does not show} or None); every row matching: the rows unchanged and {all: ...}."""
    def bare(text: str) -> str:
        return _NUMBERING_RE.sub("", _tidy(text)).strip()
    picks: list[tuple[int, set[str]]] = []
    unused: list[str] = []
    for opt, values in drop.items():
        i = next((k for k, n in enumerate(names) if _tidy(n) == _tidy(str(opt))), None)
        if i is None and str(opt).isdigit() and int(opt) < len(names):
            i = int(opt)
        if i is None:
            unused.append(f"{opt}: {', '.join(values)}")
            continue
        wanted = {_tidy(str(v)) for v in values}
        shown = {_tidy(r["options"][i]) for r in rows}
        missing = [v for v in values if not any(_tidy(str(v)) in (x, bare(x)) for x in shown)]
        if missing:
            unused.append(f"{_tidy(names[i])}: {', '.join(missing)}")
        picks.append((i, wanted))
    gone = [r for r in rows if any(_tidy(r["options"][i]) in wanted or bare(r["options"][i]) in wanted
                                   for i, wanted in picks)]
    out: dict[str, str] = {}
    if unused:
        out["unused"] = "; ".join(unused)
    if not gone:
        return rows, out or None
    said = "; ".join(f"{_tidy(names[i])}: {', '.join(dict.fromkeys(_tidy(r['options'][i]) for r in gone if _tidy(r['options'][i]) in wanted or bare(r['options'][i]) in wanted))}"
                     for i, wanted in picks)
    if len(gone) == len(rows):
        return rows, {**out, "all": said}
    return [r for r in rows if r not in gone], {**out, "left_out": f"{len(gone)} variants: {said}"}


# a design option's garment kind and maker, for the kept rows after _drop_off_section (2026-11-25): the first word
# that matches, the zip before the hood ("후드 집업"); the makers seen selling several garments in one listing
_GARMENT_KIND_RES = (("zip", re.compile(r"집업|zip", re.I)), ("hoodie", re.compile(r"후드|hood", re.I)),
                     ("sweatshirt", re.compile(r"맨투맨|스웻|sweat", re.I)),
                     ("trousers", re.compile(r"바지|팬츠|슬랙스|pants", re.I)),
                     ("outerwear", re.compile(r"자켓|재킷|점퍼|패딩|다운|jacket", re.I)),
                     ("knit", re.compile(r"니트|스웨터|knit", re.I)),
                     ("top", re.compile(r"폴로|카라|티셔츠|골프티|티(?![가-힣])|셔츠|polo|tee|shirt", re.I)))
_MAKER_RE = re.compile(r"볼빅|volvik|아디다스|adidas|나이키|nike|타이틀리스트|titleist|테일러메이드|taylormade|"
                       r"캘러웨이|callaway|푸마|puma|와이드앵글|wideangle", re.I)


def _garment_kind(value: str) -> str | None:
    return next((k for k, rx in _GARMENT_KIND_RES if rx.search(value)), None)


def _drop_off_section(names: list[str], rows: list[dict[str, Any]], codes: tuple[str, ...], category_id: str) \
        -> tuple[list[dict[str, Any]], str | None, str | None]:
    """The rows whose option value (never the size option's: one named a size, or most of its values sizes) carries
    a word of the codes' rules (listing_title_rules.json) left out: a top sold with trousers or a jacket as a design,
    a pants listing selling a polo or shorts (2026-11-25, the size_unmapped review: 13762280030, 5534297375). ->
    (rows kept, "N variants: values" or None, a note when the kept rows still name two garment kinds or two makers
    under that option, else None: one garment's size chart must not show for another). Every row matching: nothing
    left out (the product holds off_section_variant in prepare, as before)."""
    rules = [{k: r[k] for k in r if k != "requires"} for r in listing_filter.title_rules(category_id)
             if r.get("code") in codes]
    if not rules:
        return rows, None, None
    sized = set()
    for i, name in enumerate(names):
        values = list(dict.fromkeys(_tidy(r["options"][i]) for r in rows))
        if apparel_sizes.is_size_name(name) or sum(1 for v in values if apparel_sizes.parse_label(v)) * 2 > len(values):
            sized.add(i)
    hit = {i for i in range(len(names)) if i not in sized}
    off = [r for r in rows if any(listing_filter.title_rule(r["options"][i], rules) for i in hit)]
    if not off or len(off) == len(rows):
        return rows, None, None
    kept = [r for r in rows if r not in off]
    gone = list(dict.fromkeys(_tidy(r["options"][i]) for r in off for i in hit
                              if listing_filter.title_rule(r["options"][i], rules)))
    mixed = None
    for i in sorted(hit):
        if not any(listing_filter.title_rule(r["options"][i], rules) for r in off):
            continue
        values = list(dict.fromkeys(_tidy(r["options"][i]) for r in kept))
        kinds = {_garment_kind(v) for v in values}
        makers = {(m.group(0).casefold() if (m := _MAKER_RE.search(v)) else None) for v in values}
        makers = {{"volvik": "볼빅", "adidas": "아디다스", "nike": "나이키"}.get(m, m) if m else None for m in makers}
        if len(values) > 1 and (len(kinds) > 1 or len(makers) > 1):
            mixed = f"{_tidy(names[i])}: {', '.join(values[:6])}"
    return kept, f"{len(off)} variants: {', '.join(gone[:8])}", mixed


def _variant(rules: ShopRules, key: str, product_id: str, tuple_ko: list[str], krw: int | None,
             naver_id: str | None, available: bool | None, package: Any, shown: list[str] | None = None,
             today: bool | None = None) -> PreparedVariant:
    source_id = "observed:" + json.dumps(tuple_ko, ensure_ascii=False, separators=(",", ":")) if tuple_ko \
        else str(product_id)
    return {"source_id": source_id, "naver_variant_id": naver_id, "options_ko": shown or [],
            "price_krw": krw, "price_usd": None if krw is None else usd(krw, rules.krw_per_usd),
            "sku": sku(rules.sku_prefix, key, source_id), "available": available is not False, "package": package,
            "today_dispatch": today}   # the seller sends this variant the same day (todayDispatch; one of two, 8958060680)


# ---- the rest of the product --------------------------------------------------------------

# Naver's "no value" codes: a 제조사 of "M0000000" is its placeholder for no manufacturer (seen 2026-11-08,
# 13464713764: the page row and naverShoppingSearchInfo.manufacturerName both say it); never a spec or a hint
_PLACEHOLDER_CODE = re.compile(r"^[A-Z]0{6,}$")
# a 브랜드 row of "기타" ("other") names no brand (10697131625, 2026-11-11: a TaylorMade set; the model translated
# 기타 as TaylorMade once and the dictionary gave three no-name sets that brand): no brand, so the manufacturer and
# brand_fallback come next, and with nothing found the tenant's name (the owner, 2026-11-11: Fairward Golf)
NOT_A_BRAND = frozenset({"기타"})


def spec_rows(specs: dict[str, Any]) -> list[dict[str, str]]:
    out = []
    for r in specs.get("specs") or []:
        label, value = r.get("label"), r.get("value") or ""
        if label == "원산지":                       # the reseller's purchase agency / importer is not an origin
            value = _AGENCY_RE.sub("", value)
            # a bracket hedging the country is the origin: "미국산(미국 외 제3국)" -> "미국 외 제3국" (OGIO 6316304324
            # was "Made in USA"), "일본산(일본 또는 제 3국)" (the stand-bag 100 review, 2026-11-27)
            if hedge := _HEDGE_BRACKET_RE.search(value):
                value = hedge.group(1)
            inner = value[value.find("("):] if "(" in value else ""
            if len(set(_COUNTRY_RE.findall(inner))) < 2:   # brackets naming 2+ countries are the parts' origins
                while _BRACKETS_RE.search(value):
                    value = _BRACKETS_RE.sub("", value)
            value = re.sub(r"\s+", " ", value).strip()
        if label in ("브랜드", "제조사") and value.strip() in NOT_A_BRAND or label == "브랜드" \
                and brand_fallback.clean(value) is None \
                or label == "제조사" and brand_fallback.clean(value) is None and not brand_fallback.trade_name(value) \
                and not brand_fallback.contract_factory(value):     # "(주)위스트OEM" stays a fact (2026-11-21)
            # a shop's name in the brand row (세모물상점), an age (6~8세 퍼터); a 제조사 row naming an importer stays a
            # fact, one naming no firm goes ("협력업체", "중국": 13853234379, 2026-11-13)
            continue                                # "Brand: Other" says nothing (10697131625, 2026-11-11)
        if label == "브랜드":
            value = brand_fallback.clean(value) or value          # 코알라(200874), 던롭 던롭 (2026-11-12)
        if label not in HIDDEN_ROWS and value and not _pointer(value) and not _PLACEHOLDER_CODE.match(value.strip()):
            out.append({"label_ko": label, "value_ko": value})
    return out


# the rows that state a garment's fibres (2026-11-19, knit cardigans): the spec rows and the 상품정보제공고시 rows
# Naver shows ("소재", "혼용률", "재질", "섬유의 조성 또는 혼용률", "소재(혼용률)", "제품소재")
_COMPOSITION_LABEL_RE = re.compile(r"소재|혼용\s*[률율]|재질|섬유|조성|material|fabric|composition", re.I)


def composition_rows(specs: dict[str, Any], details: dict[str, Any]) -> list[dict[str, str]]:
    """The fibre composition rows, spec rows first, then the notice's: [{label_ko, value_ko, source}] (CategoryRules.
    composition: shop_pricing's duty by the chief fibre and describe.py's materials read them)."""
    out: list[dict[str, str]] = []
    for source, rows in (("spec", specs.get("specs") or []), ("notice", (details.get("notice") or {}).get("items") or [])):
        for r in rows:
            label, value = _tidy(str(r.get("label") or "")), _tidy(str(r.get("value") or ""))
            if label and value and _COMPOSITION_LABEL_RE.search(label) and not _pointer(value) \
                    and not r.get("is_see_description"):                   # "상세페이지 참조": states nothing
                out.append({"label_ko": label, "value_ko": value, "source": source})
    return out


def _relative(run: str, product_id: str, file: str | None) -> str | None:
    return f"collected/{run}/images/{product_id}/{os.path.basename(file)}" if file else None


def images(line: dict[str, Any], run: str) -> list[PreparedImage]:
    pid = line["details"]["id"]
    return [{"position": f["position"], "file": _relative(run, pid, f["file"]), "sha256": f["sha256"],
             "width": f["width"], "height": f["height"]} for f in (line.get("photos") or {}).get("files") or []]


def reviews(line: dict[str, Any], run: str) -> tuple[PreparedRating | None, list[dict[str, Any]]]:
    picked = line.get("reviews") or {}
    summary = picked.get("summary") or line["details"].get("reviews") or {}
    rating: PreparedRating | None = ({"value": summary.get("average_score"), "count": summary.get("count")}
              if summary.get("count") else None)
    pid = line["details"]["id"]
    media: dict[str, dict[str, Any]] = {}
    for f in (line.get("review_media") or {}).get("files") or []:
        m = media.setdefault(f["review_id"], {"photos": [], "avatar": None})
        if f["kind"] == "review-image":
            m["photos"].append(_relative(run, pid, f["file"]))
        else:
            m["avatar"] = _relative(run, pid, f["file"])
    out = []
    for r in picked.get("results") or []:
        m = media.get(r["id"], {"photos": [], "avatar": None})
        out.append({"id": r["id"], "score": r["score"], "text_ko": r["text"], "created_at": r["created_at"],
                    "writer": (r.get("writer") or {}).get("masked_id"), "photos": m["photos"],
                    "avatar": m["avatar"], "tier": r.get("tier"),
                    "likes": r.get("likes") if isinstance(r.get("likes"), int) else 0})   # Naver's "helpful" votes:
                                                                                          # the gallery's ranking
    return rating, out


def personalization(specs: dict[str, Any]) -> list[PreparedPersonalization]:
    return [{"label_ko": re.sub(r"\s+", " ", _LABEL_DECOR_RE.sub("", t.get("label") or t.get("name") or "")).strip(),
             "required": bool(t.get("required")),
             "max_length": t.get("max_length"), "placeholder_ko": t.get("placeholder")}
            for t in (specs.get("options") or {}).get("text_options") or []]


def _plain(text: str) -> str:
    """"1-1.남성 장갑" -> "남성 장갑": an add-on's numbering is the seller's list order, not its name."""
    return _NUMBERING_RE.sub("", _ADDON_CODE_RE.sub("", _tidy(text))).strip() or _tidy(text)


# A group of paid add-ons with free entries framed ▣◈■◆ (2026-11-17, the wedge-set review C57: Miura 11585678496,
# 11277694183, 11585620683, 6593061432, 11277707794, "웨지 샤프트": "▣ KBS ▣", "▣ PROJECT X ▣" free, the shafts
# themselves paid, and "◈ 헤드만 구매 ◈"): a framed free entry is the heading of the paid ones below it, not an add-on;
# "헤드만 / head only" there is the product itself sold without a shaft (heads_only). On the shop's 3,244 lines no other
# group has them; ★ and 【】 frame gifts and stay.
_FRAMED_RE = re.compile(r"^\s*[▣◈■◆].*[▣◈■◆]\s*$")
_HEADS_ONLY_RE = re.compile(r"(?i)헤드\s*만|head\s*only|헤드\s*단품")


def _paid_groups(supplements: list[dict[str, Any]]) -> set[str]:
    return {s.get("group") or "" for s in supplements if (s.get("price") or 0) > 0}


def heads_only(specs: dict[str, Any]) -> str | None:
    """"<group>: <the head-only entry>" when a group of paid add-ons offers the heads only (the price is the heads';
    a shaft is a paid add-on), else None."""
    supplements = (specs.get("options") or {}).get("supplements") or []
    paid = _paid_groups(supplements)
    return next((f"{_tidy(s.get('group') or '')}: {_tidy(s.get('name') or '')}" for s in supplements
                 if (s.get("group") or "") in paid and not (s.get("price") or 0)
                 and _HEADS_ONLY_RE.search(s.get("name") or "")), None)


# Amazon's "Hand Orientation: Left" in the description and nothing else saying which hand (2026-11-17, the wedge-set
# review C70: BombTech 13370297764, Orlimar 13312264217, left-handed sets published with no word of it): the spec row
# Naver's own pages use, 사용방향 왼손용. Left only (Right is the default a buyer assumes; and 17% of Amazon's tables
# disagree with the page), one variant or none, and no hand in the title, the options, the facts or the spec rows.
_HAND_ROW_RE = re.compile(r"(?im)^\s*[-*•·]?\s*hand(?:\s*orientation)?\s*[|:]\s*(left|right)\b")
_HAND_WORD_RE = re.compile(r"(?i)왼손|오른손|좌타|우타|좌손|우손|left|right|\bLH\b|\bRH\b|레프티|lefty")
_HAND_LABEL_RE = re.compile(r"(?i)사용방향|사용손|hand")


def _hand_from_description(text: str | None, title: str, ov: dict[str, Any],
                           specs: list[dict[str, Any]]) -> dict[str, str] | None:
    """{"label_ko": "사용방향", "value_ko": "왼손용"} when the description's table says Left only (_HAND_ROW_RE)."""
    said = {h.lower() for h in _HAND_ROW_RE.findall(text or "")}
    if said != {"left"} or len(ov["variants"]) > 1:
        return None
    named = " ".join([title, json.dumps(ov["options"], ensure_ascii=False), json.dumps(ov["variants"], ensure_ascii=False)]
                     + [f["value_ko"] for f in ov["facts"]])
    if _HAND_WORD_RE.search(named) or any(_HAND_LABEL_RE.search(s.get("label_ko") or "")
                                          or _HAND_WORD_RE.search(s.get("value_ko") or "") for s in specs):
        return None
    return {"label_ko": "사용방향", "value_ko": "왼손용"}


def _item_head(group: str) -> str | None:
    """An add-on group's item before its choice, "트위스트캔들[1]/컬러" -> "트위스트캔들[1]"; None: no "/" in it.
    2026-12-12, the Tapers pilot of 30: Dear My Candle 10840740120 sells a twist candle as a paid extra, its colour
    group paid ("트위스트캔들[1]/컬러", 7900 KRW), its scent group free ("트위스트캔들[1]/향"): the free scents of the
    extra left out were described as this taper's."""
    head, sep, _ = group.partition("/")
    return head.strip() or None if sep else None


def addons(specs: dict[str, Any], krw_per_usd: int, paid: bool = False) -> list[PreparedAddon]:
    """Add-ons on sale and in stock: free ones only, paid ones too with the category's `paid_addons`. A group
    named (필수) / (필수선택) must be chosen: `required`, the decoration dropped. In a group of paid ones a free entry
    framed ▣◈■◆ (a heading) or "헤드만" (the product itself: heads_only) is no add-on."""
    out: list[PreparedAddon] = []
    supplements = (specs.get("options") or {}).get("supplements") or []
    paid_groups = _paid_groups(supplements)
    paid_heads = {h for g in paid_groups if (h := _item_head(g))}
    for s in supplements:
        price = s.get("price") or 0
        if _contact_only(s.get("name") or ""):     # "특주주문시 연락주세요(02-...)": a note, not an add-on
            continue
        if not price and (s.get("group") or "") in paid_groups \
                and (_FRAMED_RE.match(s.get("name") or "") or _HEADS_ONLY_RE.search(s.get("name") or "")):
            continue                                # "▣ KBS ▣" over paid KBS shafts, "◈ 헤드만 구매 ◈" (C57)
        if not price and not paid and _item_head(s.get("group") or "") in paid_heads:
            continue                                # "트위스트캔들[1]/향": a free choice of a paid extra left out
        if (price == 0 or paid) and s.get("status") in (None, "SALE") and (s.get("stock_quantity") or 0) > 0:
            group = s.get("group") or ""
            out.append({"group_ko": _plain(_LABEL_DECOR_RE.sub("", group)), "name_ko": _plain(s.get("name") or ""),
                        "required": bool(_REQUIRED_RE.search(group)), "price_krw": price,
                        "price_usd": usd(price, krw_per_usd)})
    return out


def _texts(product: Mapping[str, Any]) -> list[dict[str, str]]:
    found: list[tuple[str, str | None]] = [("title", product["title_ko"]), ("brand", product["brand_ko"])]
    for o in product["options"]:
        found += [("option_name", o["name_ko"])] + [("option_value", v) for v in o["values_ko"]]
    for kind, rows in (("fact", product["facts"]), ("spec", product["specs"])):
        for r in rows:
            found += [(f"{kind}_label", r["label_ko"]), (f"{kind}_value", r["value_ko"])]
    found += [("text_label", p["label_ko"]) for p in product["personalization"]]
    found += [("text_placeholder", p["placeholder_ko"]) for p in product["personalization"]]
    for a in product["addons"]:
        found += [("addon_group", a["group_ko"]), ("addon_name", a["name_ko"])]
    found += [("review", r["text_ko"]) for r in product["reviews"]]
    out, seen = [], set()
    for kind, ko in found:
        if ko and (kind, ko) not in seen:
            seen.add((kind, ko))
            out.append({"id": text_id(kind, ko), "kind": kind, "ko": ko})
    return out


def _images_unread(sidecar: dict[str, Any] | None) -> list[dict[str, str]]:
    """The stage could not read this product (description_images_failed: its error; --force reads it again), or
    some of its images (description_images_partial: n of m, by status: failed = 5xx / network, read again next
    run; gone = 4xx / not an image; refused = a seller's host blocks hotlinks)."""
    if not sidecar:
        return []
    if sidecar.get("error"):
        return [{"code": "description_images_failed", "detail": str(sidecar["error"])[:200]}]
    images = sidecar.get("images") or []
    unread = Counter(i["status"] for i in images if i.get("status") in ("failed", "gone", "refused"))
    if not unread:
        return []
    return [{"code": "description_images_partial", "detail": f"{sum(unread.values())} of {len(images)} images not "
             f"read ({', '.join(f'{k} {v}' for k, v in sorted(unread.items()))})"}]


@functools.lru_cache(maxsize=1)
def _measures_table() -> dict[str, Any]:
    """The operator's table, its `pair_of` blocks checked on load (whole, never beside `baselines` or `own_box`:
    package_for would merge the other block's carton or box in; 2026-11-27, the reviewer), not mid-prepare."""
    table = load_table()
    for row in table.get("rows", []):
        check_pair_row(row)
    return table


# Sellers whose product information notice is a copied template, its weight row no product's own (2026-12-10, the
# Sculptural 100 review). AN.J (안제이, anj_artworks, channel 100242545) fills "생활화학제품에 관한 법률에 따른 표시사항
# (중량·용량·매수·크기)" with 20g or 100g on every listing, the same HB21-26-1508 and "데일리소이왁스 / 프래그런스 오일":
# 8079329522 (a 5.3x5.2x7.5 cm soy cat) said 20g; 8590981135's notice (20g) names another product ("빅 도트 튜브 캔들
# 오브제 향초") for an 8x8 cm "묵직한" cake; 9359711957's notice says 100g, a template too, its page states no weight
# (its [INFORMATION] block: colour, 6.5×8.4cm, scent; the "210g" of image 2 is a biscuit box, a prop of a styled
# photo, not the candle: round 2). Both went to
# the 60 g packing as an 80 g package. A notice weight of other sellers stands (101058047 6607234091: notice 20g, its
# page "3.5cm X 4.8cm/20g"); the description's statements of these sellers stand too: only the notice is dropped.
_NOTICE_TEMPLATE_CHANNELS = frozenset({"100242545"})


def _notice_template(fields: dict[str, Any], key: str, specs: Mapping[str, Any],
                     variant_id: str | None) -> dict[str, Any]:
    """The variant's notice weights (`from: notice`) of a seller in _NOTICE_TEMPLATE_CHANNELS put back to the category
    default of its row, the refused one in `contradiction` (`reason: notice_template`, as current_bands writes it);
    any other key, field or a category without a row: unchanged."""
    parts = key.split(":")
    if len(parts) < 4 or parts[2] not in _NOTICE_TEMPLATE_CHANNELS:
        return fields
    names = [n for n in ("product_weight_g", "package_weight_g") if (f := fields.get(n)) and f.get("source") == "source_stated"
             and f.get("from") == "notice"]
    table = _measures_table()
    category = str((specs.get("category") or {}).get("id"))
    row = next((r for r in table.get("rows", []) if str(r["category_id"]) == category), None)
    if not names or row is None:
        return fields
    name_of = {v.get("id"): v.get("name") for v in ((specs.get("options") or {}).get("variants") or [])}
    kind = default_kind(row, specs.get("name"), name_of.get(variant_id), list(name_of.values()), specs.get("specs"))
    out = dict(fields)
    for name in names:
        out[name] = {**default_field(row, kind, row_version(table, row), name),
                     "contradiction": [{k: v for k, v in fields[name].items() if k != "also"}],
                     "reason": "notice_template"}
    return out


# a contents line of the typed description that counts two or more candles: the seller's own set though its title says
# only "선물 세트" (the measures row's seller_set refuses a bare 선물세트, one candle in a gift box). 2026-12-07, the full
# Christmas job: Pepe Mood 5971861399 "구성 / 트리 캔들 2ea(레드, 그린) + 사용설명서 + ...", 5972841743 "틴케이스 캔들
# 2ea(레드, 그린) + ..." were counted in pieces ("You receive 2, 4 or 6 pieces": 4, 8 or 12 candles ship)
_CONTENTS_CANDLES = re.compile(r"(?:캔들|초)\s*[2-9]\s*(?:ea|개|p|pcs)(?![A-Za-z가-힣])\s*(?:\([^)]*\))?\s*\+"
                               # two different candles joined in one contents line, "핑쿠베어 캔들+트리 캔들+카드"
                               # (2026-12-07, the review of the full Christmas job: Pepe Mood 11222645358, a bear and
                               # a tree candle a unit, in the description images only, read 2 pieces where 4 ship)
                               r"|구성[^+]{0,40}?캔들\s*\+\s*[가-힣A-Za-z ]{1,15}캔들(?!\s*(?:설명|안내|사용|주의))"
                               # only under a contents word (구성): "단품 ... 트리캔들 + 곰돌이캔들 세트" names another
                               # listing (Siwolhyang 9484993479); never "캔들+캔들 설명서" (the candle and its
                               # leaflet: Pepe Mood 7607664923)
                               r"|구성(?:품)?\s*[:：/]?[ \t]*\n?[^+\n]{0,30}?(?:캔들|초)\s*([2-9])\s*종\s*[(（]([^()（）\n]+)[)）]"
                               r"(?!\s*(?:중|택))", re.I)
                               # a contents line counting N named candles, "구성 / 오브제캔들 3종(큐브, 오각뿔, 계단) +
                               # 빈티지 영문 페이퍼 2장 + 상자포장" (2026-12-10, the Sculptural 100 review: Raon Mood
                               # 6708429357, a gift set of three, was boxed as one figure); its N names listed
                               # (_contents_candles), never one to pick ("3종(...) 중 택1")

# a contents line another listing sells, named in this one's description (2026-12-10, the Sculptural 100 review: Pepe
# Mood 4566936876, single figures to pick one, ends "선물세트로 구성한 제품도 있습니다 / (오브제캔들 3p + 윅디퍼 + ...)":
# the set is its own listing 4564330932, whose "구성 / 오브제캔들 3p (...) + ..." stays a seller's set)
# the cross-sell meaning only (round 2): never the pet-candle seller's "함께 사용할 수 있는 제품도 있죠" (10013800474)
# nor an add-on purchase note ("캔들을 함께 구매 시 기본상자 안에 ...", 4826013542; "럭키캔들과 함께 구매하실 경우",
# 11555226632)
_OTHER_LISTING = re.compile(r"(?:세트|선물\s*세트)로\s*구성한\s*(?:제품|상품)도|(?:제품|상품)도\s*(?:있습니다|준비되어|판매)|"
                            r"(?:함께|같이)\s*(?:보면|구매\s*하면)\s*좋은|추천\s*상품|관련\s*상품")


def _contents_candles(text: str) -> re.Match[str] | None:
    """The first _CONTENTS_CANDLES match whose own line and the line above name no other listing (_OTHER_LISTING)
    and whose "N종(a, b, c)" names N; a refused match moves on to a real contents line further down."""
    for m in _CONTENTS_CANDLES.finditer(text):
        if m.group(1) and len([n for n in re.split(r"[,，/]", m.group(2)) if n.strip()]) != int(m.group(1)):
            continue                                # "3종(큐브, 오각뿔)": a count its names do not make
        end = text.find("\n", m.start())             # its own line whole, and the line above
        if not _OTHER_LISTING.search("\n".join(text[:end if end >= 0 else len(text)].split("\n")[-2:])):
            return m
    return None


def _measures_kind(category_id: str, title: str | None, spec_rows: list[dict[str, Any]],
                   variant_names: Sequence[str] = (), description: str | None = None) -> dict[str, Any] | None:
    """The product's kind by its measures row (package_measures.default_kind: the title's and the spec rows' words
    the owner approved for the measures, 2026-12-06), as a neutral attribute for placement (CategoryRules
    .kind_attribute: candles 50003353, the kind decides the menu section). None: no kind named (the row's own
    fields), the placement's `unresolved` decides. A title that names none takes the kind every variant names
    (2026-12-07, the pilot of 5: "[선물세트] 크리스마스캔들 빨간코 곰돌이" whose three variants are each a "캔들세트")."""
    row = next((r for r in _measures_table().get("rows", []) if str(r.get("category_id")) == category_id), None)
    if not row:
        return None
    kind = default_kind(row, title, None, variant_names or None, spec_rows=spec_rows)
    text = (title or "")[:80]
    if variant_names:
        # ... or every variant names one kind; a seller's set in every variant over the title's (2026-12-07: Dear My
        # Candle 6016596545 "크리스마스 미니 쁘띠세트", each variant "A타입/못난이눈사람(산타모자)+폼폼트리/S", read mini)
        kinds = [default_kind(row, None, v) for v in variant_names]
        if kinds[0] and all(k and k["kind"] == kinds[0]["kind"] for k in kinds) \
                and (not kind or kinds[0]["kind"] == "seller_set"):
            kind, text = kinds[0], f"every variant: {variant_names[0]}"[:80]
    seller_set = next((k for k in row.get("kinds") or [] if k.get("kind") == "seller_set"), None)
    if seller_set and (not kind or kind["kind"] != "seller_set") and description \
            and (m := _contents_candles(description)):
        kind, text = dict(seller_set), description[max(0, m.start() - 30):m.end()].strip()[:80]
    if not kind:
        return None
    out = {"value": kind["kind"], "variants": {}, "flags": [],
           "evidence": [{"source": "measures_kind", "value": kind["kind"], "text": text}]}
    if kind["kind"] == "seller_set" and (pieces := _pieces_kind(row, title, spec_rows, variant_names, text,
                                                                         description)):
        out["pieces"] = pieces["kind"]
        out["evidence"].append({"source": "measures_kind", "value": f"pieces {pieces['kind']}",
                                "text": pieces["text"]})
    return out


# a set's parts joined by "+" or "&": only the parts that name a candle say the pieces' form (2026-12-11, the owner: a
# set of sculptural candles shows in Sculptural Candles too): "라넌큘러스 캔들 + 글라스돔" (Pepe Mood 12426503876) is
# a figure under a glass dome, "도자기함 & 밀랍 캔들" (Honey Flamingo 12282463203) beeswax sticks with a ceramic box,
# never a jar; "산타+틴케이스 캔들" (9406377041) a tin candle
_SET_PART = re.compile(r"\s*[+&]\s*")
_CANDLE_PART = re.compile(r"캔들|향초|(?i:candle)")
_VESSEL_KINDS = frozenset({"container", "small_jar"})        # a vessel word read from the candle's parts only
# a contents line naming the set's pieces one by one, "구성 / 테라조 오각뿔 + 테라조 나선형 + 테라조 하트 3종 세트"
# (Raon Mood 4604741298, 2026-12-11): a title's 필라 is the seller's style word when that line names no pillar
_CONTENTS_PARTS = re.compile(r"구성(?:품)?\s*[:：/]?[ \t]*\n?([^\n]*\+[^\n]*)")


def _pieces_kind(row: Mapping[str, Any], title: str | None, spec_rows: list[dict[str, Any]],
                 variant_names: Sequence[str], contents: str, description: str | None) -> dict[str, Any] | None:
    """The form kind of a seller's set's pieces (2026-12-11, the owner: a set shows in Gifts and in its pieces' form
    section): the row's other kinds read as _measures_kind reads them, the set's own kind left out: the title and
    the spec rows ("PRESH 소이캔들 3P세트" 형태 컨테이너형: container; "촛대 + 미니 테이퍼 캔들": taper), a vessel
    only from the title's parts that name a candle (_SET_PART: "산타+틴케이스 캔들" a tin, "캔들 + 글라스돔" none),
    else every variant naming one kind, else the contents line that made the set ("틴케이스 캔들 2ea"). A pillar the
    set's contents line (_CONTENTS_PARTS) does not name is none. None: no form named (figures, objets), placement's
    `unresolved` decides (Sculptural Candles)."""
    forms = {**row, "kinds": [k for k in row.get("kinds") or [] if k.get("kind") != "seller_set"]}
    found = default_kind(forms, title, None, variant_names or None, spec_rows=spec_rows)
    parts = [p for p in _SET_PART.split(title or "") if _CANDLE_PART.search(p)]
    if found and found["kind"] in _VESSEL_KINDS and 0 < len(parts) < len(_SET_PART.split(title or "")):
        found = default_kind(forms, " ".join(parts), None, variant_names or None, spec_rows=spec_rows)
    listed = _CONTENTS_PARTS.search(description or "")
    if found and found["kind"] == "pillar" and listed and not re.search(found["match"], listed.group(1)):
        return None
    if found:
        return {"kind": found["kind"], "text": (title or "")[:80]}
    kinds = [default_kind(forms, None, v) for v in variant_names]
    if kinds and kinds[0] and all(k and k["kind"] == kinds[0]["kind"] for k in kinds):
        return {"kind": kinds[0]["kind"], "text": f"every variant: {variant_names[0]}"[:80]}
    if contents != (title or "")[:80] and (found := default_kind(forms, contents, None)):
        return {"kind": found["kind"], "text": contents}
    return None


def check_pair_row(row: Mapping[str, Any]) -> None:
    """A row's `pair_of` block (a pair of shoes): whole (check_pair_of), alone of the composing blocks."""
    if row.get("pair_of") is None:
        return
    where = f"category {row.get('category_id')}"
    try:
        check_pair_of(row["pair_of"])
    except ValueError as e:
        raise CategoryDefaultsInvalid(f"{where}: {e}") from None
    if row.get("baselines") is not None or row.get("own_box") is not None:
        raise CategoryDefaultsInvalid(f"{where}: pair_of never beside baselines or own_box")


def _model_pieces(title: str, spec_rows_raw: list[dict[str, Any]]) -> tuple[str, re.Match | None]:
    """The 모델명 row and the piece count the title or it states ("12pc"), as prepare and the measures' fixtures
    (test_measures_fixtures.py) hand them to _image_measures."""
    model = next((r.get("value") or "" for r in spec_rows_raw if r.get("label") == "모델명"), "")
    return model, _PIECES_RE.search(f"{title} {model}")


def _measures_row(category_id: str | None) -> dict[str, Any]:
    """The category's row of the operator's table; {}: none."""
    return next((r for r in _measures_table().get("rows", []) if str(r["category_id"]) == str(category_id)), {})


def _off_count(ov: dict[str, Any], row: dict[str, Any], title: str,
               texts: list[str]) -> dict[int, tuple[int, dict[str, Any] | None] | None]:
    """A weight the listing states once (the server's product-scope row), against the variant's count of clubs (D1,
    package_measures.count_kind / count_band / off_count): put back to the count's default when out of its band.
    -> {id(variant): its count} for the description's statements (merge_fields' `counted`) and _over_package."""
    counts = {id(v): count_kind(row, package_kind(row, v["package"], title, t, texts), t)
              for v, t in zip(ov["variants"], texts) if row and v.get("package")}
    for v in ov["variants"]:
        if clubs := counts.get(id(v)):
            v["package"], _ = off_count(v["package"], count_band(row, clubs), row, clubs[1],
                                        row_version(_measures_table(), row))
    return counts


# A piece category's package from the piece's stated weight (PIECE_G: candles 50003353, the owner 2026-12-08: "Вес
# упаковки"): 207 live Choux candles all carried the category's default package weight, a 20-50 g mini candle billed as
# 200 g and Santa Maria Novella's 540 g candle (13848389866) as 400 g. The packing added is the kind's own, the row's
# package central less its product central (the owner's approved row: a figure 60 g, a mini 30 g, a taper 15 g, a
# seller's set 150 g, a jar 100 g). A jar's or a seller's set's stated weight may be its wax or one of its parts, so
# it only raises the package, never lowers it; a small jar's too (2026-12-08: 프레이 스몰자 "165g" is its wax). A
# complete sum of a set's parts is no part: it lowers it too (_parts_sum, 2026-12-10, the Sculptural 100 review).
_RAISE_ONLY_KINDS = frozenset({"container", "small_jar", "seller_set"})
_OWN_G = re.compile(r"(?<![\d.,])(\d{2,4})\s*g(?![a-zA-Z])")    # a variant's "460g", "캔들570g" (glued to Hangul)
# a weight beside a gift or an add-on word is not the candle's ("왁스타블렛 30g 증정", "오일 10g 추가"; the review
# 2026-12-08)
_OWN_G_NOT = re.compile(r"증정|추가|사은|리필|오일|타블렛|샘플|[x×*]\s*\d", re.I)
# 2026-12-11, Choux Home Scents (shop_pricing.CHOUX_HOME_SCENTS, PIECE_G (2, 1500)): there a wax tablet and a refill
# are the product, never a candle's gift ("[산타마리아노벨라]1221 왁스 타블렛 - 프리지아", "포푸리 백 100g (리필용)"
# 8595938334, "리필용 사쉐"): their own grams count; a gift, an add-on, an oil, a sample or a count still do not
SCENT_PIECES = frozenset(CHOUX_HOME_SCENTS)
# 2026-12-11, the Home Scents pilot of 5 (the owner 2026-12-06: solid home fragrance only, PLAN.md section 0): a
# liquid or a gel whose title says it nowhere is held `not_solid` by what its labelled rows state. Aronica 12373884160
# ("[1+1] 화장실방향제 욕실방향제 고체 200g", 50002677): its images' safety label "제품명 / 아로니카센티드비즈방향제",
# "제 형 / 에멀션형(젤형)", water and ethanol in beads (drafted as "Solid"); Lemier 11697687030 ("르미에 디퓨저 스프링
# 가든 퍼퓸사쉐 향기 세트", 50003356): spec 구성 "디퓨저, 스틱", notice "디퓨저 500ml & 사쉐 15g", images "중량 /
# 디퓨저500ML/사쉐15G". Read are the spec and notice rows and the images' "label / value" rows, never prose (a
# sachet's page names the seller's diffuser and spray as other products: Aronica's FAQ, Lumie's line-up): a 제형 that
# says gel, emulsion or liquid and not solid (Ion's plaster comes with an oil vial: "고체, 오일" stays); a name,
# contents or weight row naming a bead or gel freshener, or a diffuser (not a paper, solid or perfume-tag one:
# Lumie's 종이디퓨저 sachet) with its volume in ml or its sticks / reeds.
_FORM_LABEL_RE = re.compile(r"제형")
_NOT_SOLID_FORM_RE = re.compile(r"젤|겔|에멀[션젼]|액상|액체|리퀴드|(?i:gel|liquid|emulsion)")
_PART_LABEL_RE = re.compile(r"제품명|품목|품명|구성|중량|용량|매수|크기")
_BEAD_GEL_RE = re.compile(r"비즈방향제|젤방향제|겔방향제|워터비즈|젤리방향제")
_DIFFUSER_RE = re.compile(r"(?<!종이)(?<!페이퍼)(?<!고체)디퓨[저져]")
_DIFFUSER_LIQUID_RE = re.compile(r"\d\s*ml(?!\s*\(\s*g)|스틱|리드|(?i:reed)", re.I)
_ML_OR_G_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*ml\s*\(\s*g\s*\)\s*$", re.I)   # 용량 "74ml(g)" (Naver's unit)
_IMAGE_LABEL_ROW_RE = re.compile(r"^\s*([가-힣·\s]{2,12}?)\s*[/|:：]\s*(.+)$")
# 2026-12-11, the owner ("Убираем из продажи такие товары", the nine withdrawn that day): a kit that ships a liquid is
# not sold, a free or included fragrance oil vial too (Toanne 9595899408 / 13165499970 / 13170703338 "제품 2개당 ... 5ml
# 오일 서비스 1개 제공", Ion 5200183412 / 4385365236 / 4949658506 "장미 방향제 + 5ml리필오일", "√5ml오일기본 구성으로",
# "동봉된 향 오일을 뿌려 사용합니다", Allure 12167547213 / 12095064312 "구성 : 석고방향제 + 송풍구클립 + 리필오일 5ml"),
# nor a car freshener (a vent or car clip in the kit: "구성 : 석고방향제 + 송풍구클립", Ion "+차량 클립"), nor dried
# plant material sold as the product (AN.J 4466842492 "벌레퇴치 시나몬스틱 계피 천연방향제", 13620763184's glass of
# 시나몬스틱). Read on the description's lines and the images' rows: an oil word with a volume and a kit word, or "동봉된
# (향 / 리필) 오일"; never an oil "미포함", a paid add-on ("리필오일 5ml (+1,900원)", "[추가구성]", "추가구매"), an ingredient
# ("라벤더 오일") or usage advice ("남은 향수나 리필 오일 등을", Noo's wax tablets: no volume, no kit word). The plant: in
# the title or a name row (모델명, 품명, 제품명) without a solid piece's word: dried flowers on a plaster or a wax tablet
# are the solid piece and stay sold. Measured on the 551 collected lines (2026-12-11): the eight oil kits above, no
# candle and no other home scent; a candle's "시나몬 스틱 인테리어소품" (6424753128) is no home scent.
_KIT_OIL_RE = re.compile(r"오일|리필액")
_KIT_VOLUME_RE = re.compile(r"\d+(?:\.\d+)?\s*m(?:l|ℓ)?(?![a-zA-Z])", re.I)    # "향오일5m": the OCR cut the l
_KIT_WORD_RE = re.compile(r"구성|동봉|증정|서비스|제공|포함|무료|\+")
_KIT_ENCLOSED_RE = re.compile(r"동봉(?:된|되어|해)?\s*(?:드리는\s*)?(?:향\s*|리필\s*)?오일")
_KIT_NOT_RE = re.compile(r"미포함|불포함|포함\s*(?:되지|안|X)|별도|추가\s*구성|추가\s*구매|추가\s*옵션|옵션\s*추가"
                         r"|\+\s*[\d,]+\s*원|구매\s*가능|판매")
_CAR_CLIP_RE = re.compile(r"송풍구\s*(?:용\s*)?클립|차량(?:용)?\s*클립")
_CAR_KIT_RE = re.compile(r"구성|\+")
_CAR_KIT_NOT_RE = re.compile(r"추가\s*구성|추가\s*구매|추가\s*옵션|\+\s*[\d,]+\s*원|별도")
_PLANT_RE = re.compile(r"시나몬\s*(?:스틱|망|묶음)|계피\s*(?:스틱|묶음)|통\s*계피|천연\s*계피")
_PLANT_NAME_LABEL_RE = re.compile(r"모델명|품명|제품명")
_SOLID_PIECE_RE = re.compile(r"석고|왁스|사쉐|샤쉐|사셰|타블렛|타블릿|퍼퓸택|캔들|향초")


# ... and a plaster's refill named in its 구성 row (2026-12-11, the Home Scents expansion review: Yeseoldam 13462037568
# "구성: 본품+리필" with the images' "향 오일은 석고 뒷면에 3~5방울", 12016934183 / 11978631729 / 12562453715 "구성: 리필"
# with "용량: 5ml"): a plaster's refill is its oil. A liquid only beside a volume in ml (a 용량 row) or an oil word on a
# description line or image row; never a solid refill ("리필 사쉐", "석고 리필").
_REFILL_RE = re.compile(r"리필")
_ML_ROW_RE = re.compile(r"\d\s*m(?:l|ℓ)\b", re.I)


def refill_said(spec_rows: Sequence[Mapping[str, Any]], notice_rows: Sequence[Mapping[str, Any]],
                text_lines: Sequence[str]) -> str | None:
    """A 구성 row naming a refill, with a volume in ml or an oil said beside it (above) -> "a liquid in the kit: ...",
    else None."""
    rows = [(where, str(r.get("label") or ""), str(r.get("value") or ""))
            for where, rows_ in (("spec", spec_rows), ("notice", notice_rows)) for r in rows_]
    refill = next((f"{where}: {label.strip()} {value.strip()}" for where, label, value in rows
                   if re.sub(r"\s+", "", label) == "구성" and _REFILL_RE.search(value)
                   and not _SOLID_PIECE_RE.search(value) and not _KIT_NOT_RE.search(value)), None)
    if not refill:
        return None
    ml = any(_ML_ROW_RE.search(value) for _, label, value in rows if re.sub(r"\s+", "", label) == "용량")
    oil = any(_KIT_OIL_RE.search(str(x)) and not _KIT_NOT_RE.search(str(x)) for x in text_lines)
    return f"a liquid in the kit: {refill}"[:200] if ml or oil else None


def kit_said(text_lines: Sequence[str]) -> str | None:
    """A home scent's description line or image row saying a liquid or a car clip ships in the kit (the owner
    2026-12-11, above) -> "a liquid in the kit: <line>" / "a car freshener: <line>", else None."""
    lines = [re.sub(r"\s+", " ", str(x)).strip() for x in text_lines]
    for line in lines:
        if not _KIT_NOT_RE.search(line) and (_KIT_ENCLOSED_RE.search(line) or _KIT_OIL_RE.search(line)
                                              and _KIT_VOLUME_RE.search(line) and _KIT_WORD_RE.search(line)):
            return f"a liquid in the kit: {line}"[:200]
    for line in lines:
        if _CAR_CLIP_RE.search(line) and _CAR_KIT_RE.search(line) and not _CAR_KIT_NOT_RE.search(line):
            return f"a car freshener: {line}"[:200]
    return None


def plant_said(name: str, spec_rows: Sequence[Mapping[str, Any]], notice_rows: Sequence[Mapping[str, Any]]) \
        -> str | None:
    """Dried plant material sold as the product (the owner 2026-12-11, above): the title or a name row naming
    cinnamon sticks without a solid piece's word -> "dried plant material: <text>", else None."""
    names = [("title", name or "")] + [(where, str(r.get("value") or "")) for where, rows in
                                       (("spec", spec_rows), ("notice", notice_rows)) for r in rows
                                       if _PLANT_NAME_LABEL_RE.search(re.sub(r"\s+", "", str(r.get("label") or "")))]
    for where, text in names:
        if _PLANT_RE.search(text) and not _SOLID_PIECE_RE.search(text):
            said = re.sub(r"\s+", " ", text).strip()
            return f"dried plant material: {where}: {said}"[:200]
    return None


def not_solid(spec_rows: Sequence[Mapping[str, Any]], notice_rows: Sequence[Mapping[str, Any]],
              image_lines: Sequence[str], text_lines: Sequence[str] = (), name: str = "") -> str | None:
    """A home scent's labelled rows that say it is a liquid or a gel (SCENT_PIECES; held `not_solid`) -> the row, else
    None. `image_lines`: the description images' rows ("제 형 / 에멀션형(젤형)"); `text_lines`: the description's lines
    and the images' rows, read for a liquid or a car clip in the kit (kit_said); `name`: the title, read with the name
    rows for dried plant material (plant_said; both the owner 2026-12-11)."""
    pairs = [(str(r.get("label") or ""), str(r.get("value") or ""), "spec") for r in spec_rows] \
        + [(str(r.get("label") or ""), str(r.get("value") or ""), "notice") for r in notice_rows] \
        + [(m.group(1), m.group(2), "image") for line in image_lines if (m := _IMAGE_LABEL_ROW_RE.match(str(line)))]
    for label, value, where in pairs:
        lab, val = re.sub(r"\s+", "", label), re.sub(r"\s+", "", value)
        # a solid with an oil beside it is a kit that ships a liquid (the owner 2026-12-11): "고체, 오일" held too
        if _FORM_LABEL_RE.search(lab) and (_NOT_SOLID_FORM_RE.search(val) and "고체" not in val
                                           or "고체" in val and re.search(r"오일|액체|액상|리퀴드", val)):
            return f"{where}: {label.strip()} {value.strip()}"[:200]
        if _PART_LABEL_RE.search(lab) and (_BEAD_GEL_RE.search(val)
                                           or _DIFFUSER_RE.search(val) and _DIFFUSER_LIQUID_RE.search(val)):
            return f"{where}: {label.strip()} {value.strip()}"[:200]
    return kit_said(text_lines) or refill_said(spec_rows, notice_rows, text_lines) \
        or plant_said(name, spec_rows, notice_rows)
_OWN_G_NOT_SCENT = re.compile(r"증정|추가|사은|오일|샘플|[x×*]\s*\d", re.I)
# a pack's piece: the weight the count follows ("570gx3개", "630gX3개", "570g 2개", "630g (6EA/BOX)"), or the one
# weight beside a count of its own ("630g ... 1+1+1 총3개", "1+1+1 ... 150g"); never a total ("총 150g") nor an
# add-on's (2026-12-09, the full Jar Candles job: Lumie's 3- and 6-jar sets carried one jar's package)
_PIECE_TIMES = re.compile(r"(?<![\d.,])(\d{2,4})\s*g\s*(?:[x×*]\s*\d|\d{1,2}\s*개|\s+\d{1,2}\s*개|\s*\(?\s*\d{1,2}\s*EA)",
                          re.I)
_PACK_TOTAL_G = re.compile(r"총\s*\d{2,4}\s*g|\d{2,4}\s*g\s*(?:총|합)")
_ADD_ON = re.compile(r"증정|추가|사은|리필|오일|타블렛|샘플")
_ADD_ON_SCENT = re.compile(r"증정|추가|사은|오일|샘플")             # a home scent's (SCENT_PIECES), as _OWN_G_NOT_SCENT
# 2026-12-11, the review: a home scent's piece may weigh one digit of grams (PIECE_G 2 g up: PRESH "(8gx5개)"
# 11489761520, Lumie's paper tags ", 3g, 5개" 12305565236), so its readers take \d{1,4}, the same guards
_OWN_G_SCENT = re.compile(r"(?<![\d.,])(\d{1,4})\s*g(?![a-zA-Z])")
_PIECE_TIMES_SCENT = re.compile(
    r"(?<![\d.,])(\d{1,4})\s*g\s*(?:[x×*]\s*\d|\d{1,2}\s*개|\s+\d{1,2}\s*개|\s*\(?\s*\d{1,2}\s*EA)", re.I)
_PACK_TOTAL_G_SCENT = re.compile(r"총\s*\d{1,4}\s*g|(?<![\d.,])\d{1,4}\s*g\s*(?:총|합)")
# a seller's set of named parts: "630g+스몰자 70g+컵캔들 150g" (9826059639) weighs their sum, never the first part
_SUM_G = re.compile(r"\d{2,4}\s*g(?:\s*\+\s*[^+\d]{0,12}\d{2,4}\s*g)+")


def _one_weight(text: str, lo: float, hi: float, scent: bool = False) -> float | None:
    """The one weight a text states (in the band, several equal ones count once), None: none or two; a home scent's
    (`scent`) from one digit of grams (_OWN_G_SCENT)."""
    found = {float(m.group(1)) for m in (_OWN_G_SCENT if scent else _OWN_G).finditer(text or "")
             if lo <= float(m.group(1)) <= hi}
    return found.pop() if len(found) == 1 else None


def _pack_piece_g(t: str, title: str, lo: float, hi: float, scent: bool = False) -> tuple[float, str] | None:
    """A multi-pack variant's piece weight -> (g, "variant_name" | "title"): the weight its count follows, else the
    text's one weight (the variant's first); None when a text states a total or an add-on (_PACK_TOTAL_G, _ADD_ON);
    a home scent's (`scent`, SCENT_PIECES) by its own readers (_ADD_ON_SCENT, one digit of grams)."""
    total, add_on, times = (_PACK_TOTAL_G_SCENT, _ADD_ON_SCENT, _PIECE_TIMES_SCENT) if scent \
        else (_PACK_TOTAL_G, _ADD_ON, _PIECE_TIMES)
    for text, where in ((t, "variant_name"), (title, "title")):
        if not text or total.search(text) or add_on.search(text):
            continue
        if (m := times.search(text)) and lo <= float(m.group(1)) <= hi:
            return float(m.group(1)), where
        if (g := _one_weight(text, lo, hi, scent)) is not None:
            return g, where
    return None


def _sum_weight(text: str, lo: float, hi: float) -> float | None:
    """A set's parts' weights summed ("630g+70g+150g" -> 850), None: no such chain or the sum outside the band."""
    m = _SUM_G.search(text or "")
    total = sum(float(g) for g in re.findall(r"(\d{2,4})\s*g", m.group(0))) if m else 0
    return total if m and lo <= total <= hi else None


def _jar_package(package: dict[str, Any], block: dict[str, Any], wax: float, words: list[str], lines: list[str],
                 packing: float, how: str, from_: str, limits: dict[str, tuple[float, float]],
                 pieces: Sequence[tuple[float, str]] = (), variant: str = "") -> dict[str, Any] | None:
    """The package of a candle in a vessel (jar_measures.package, the row's `vessel`, 2026-12-09): its weight, and its
    sides where they are the category's default; None when the wax is outside the block's limits or the package
    outside the row's band (the default stays)."""
    made = jar_measures.package(block, wax, words, lines, packing, pieces, variant)
    if made is None or not limits["package_weight_g"][0] <= made["weight_g"] <= limits["package_weight_g"][1]:
        return None
    pkg, prod = package.get("package_weight_g") or {}, package.get("product_weight_g") or {}
    parts = {**made["parts"], "piece_from": from_}
    # the candle in its jar: pack_of adds it per piece; the wax a line labels beside the whole candle's weight
    # (jar_measures.stated_whole, 2026-12-10, the Sculptural 100 review), else the one handed in
    jar_g = round(made["parts"]["wax_g"] + made["parts"]["vessel_g"])
    out = {**package, "product_weight_g": {
        "value": {"min": jar_g, "max": jar_g}, "source": COMPOSED, "confidence": 2, "parts": parts,
        "how": "the whole candle's stated weight (jar_measures)" if "whole_g" in parts
        else "the stated wax + its vessel (jar_measures)",
        "compared": {"value": (prod.get("value") or {}).get("max", prod.get("central")), "source": prod.get("source"),
                     "confidence": prod.get("confidence")}},
        "package_weight_g": {
        "value": {"min": made["weight_g"], "max": made["weight_g"]}, "source": COMPOSED, "confidence": 2,
        "parts": parts, "how": how, **({"flags": made["notes"]} if made["notes"] else {}),
        "compared": {"value": pkg.get("central"), "source": "category_default", "confidence": 1}}}
    for field, key in (("package_length_mm", "length_mm"), ("package_width_mm", "width_mm"),
                       ("package_height_mm", "height_mm")):
        side = package.get(field) or {}
        if side.get("source") == "category_default":
            # a stated size the jar's, or the floor under its shape (jar_measures.floor_size, 2026-12-11)
            out[field] = {"value": {"min": made[key], "max": made[key]}, "source": COMPOSED,
                          "confidence": 2 if parts["size_from"] in ("stated", "stated_floor") else 1, "parts": parts,
                          "how": {"stated": "the jar's stated size",
                                  "stated_floor": "the jar's shape from its wax, at least the product's stated size"}
                          .get(parts["size_from"], "the jar's shape from its wax") + " + the box's margin",
                          "compared": {"value": side.get("central"), "source": "category_default", "confidence": 1}}
    return out


def _wax_of(t: str, title: str, lines: list[str], lo: float, hi: float) -> tuple[float, str] | None:
    """A jar's wax no weight of the variant or the title states: an ounce count ("3온즈", "4oz"), else the one weight
    the page's jar-size lines state ("240g 폭8.5cm 높이7.5cm")."""
    for text, where in ((t, "variant_oz"), (title, "title_oz")):
        if (g := jar_measures.oz_grams(text)) and lo <= g <= hi:
            return g, where
    found = {s["wax_g"] for s in jar_measures.sizes(lines) if "wax_g" in s and lo <= s["wax_g"] <= hi}
    return (found.pop(), "jar_size_line") if len(found) == 1 else None


# A seller's set weighs the sum of the parts its page weighs (2026-12-10, the Sculptural 100 review): Raon Mood's
# "강아지+미니큐브 세트" over "무게(g) / • 강아지 ±90 / • 미니큐브 ±35" (7035020036) sat on the 400 g default, the pair
# of Lazyscents bears (11915493428) on one bear's 39 g, Yeseoldam's "하트 캔들 2종 세트" (13800128701) on its
# "개당54g". The parts a set holds (description_measures.set_parts' tables), from the first that names them: the
# variant's own "A+B" value, the title's "+" chain, a contents line ("구성 / 오브제캔들 3종(큐브, 오각뿔, 계단) +
# 빈티지 영문 페이퍼 2장 + 상자포장"); each named piece one part (its exact name first: "큐브" is not 미니큐브),
# accessories skipped, a candle named but not weighed: no sum (a source naming no part, "2pSET+바구니포장", is
# none). Without one, a seller's set alone: the table of
# the "N종 세트" / "2p SET" count, else, when the set counts none, every part when no variant names one and no two
# are sizes of one candle ("통통 트리캔들 소 / 대": 7300866710 picks one by its variant's "(소)"; Yeseoldam
# 12665392988's two figures, "[일하기 싫은 루돌프] / 가로.. / 무게-35g"), else "개당" x the count. The variants
# summed: notes set_parts_sum, and weights_bound / weights_unbound count only the others (_summed_notes).
_SET_ACCESSORY = re.compile(r"코스터|받침|포장|페이퍼|카드|쇼핑백|바구니|모자|증정|박스|상자|설명서|리본|스티커|엽서|"
                            r"택(?![가-힣])|머플러|성냥|라이터|심지|트레이|디퍼|도구")
_SET_NORM = re.compile(r"[\s•·*\[\]()（）<>{}.,!~\-_/]|캔들|세트|셋트|candles?|sets?", re.I)
_SET_COUNT = re.compile(r"(?<![\d+])([2-9])\s*(?:종|p|pcs|ea|개입?)\s*(?:구성\s*)?(?:세트|셋트|set)", re.I)
_SET_SIZE = re.compile(r"(?:(?<=[\s가-힣])|^)(?:소|중|대|미니|빅|[SML])$", re.I)
_SET_PLUS = re.compile(r"[가-힣A-Za-z)]\s*\+\s*[가-힣A-Za-z(]")
_SET_JARS = frozenset({"container", "small_jar"})


def _set_norm(text: str) -> str:
    return _SET_NORM.sub("", text or "").lower()


def _set_pieces(text: str) -> list[str]:
    """A "+" list's pieces, a "N종(a, b, c)" piece as its named ones."""
    out: list[str] = []
    for piece in text.split("+"):
        named = re.search(r"[(（]([^()（）]*,[^()（）]*)[)）]", piece)
        out += [n.strip() for n in named.group(1).split(",") if n.strip()] if named else [piece.strip()]
    return [p for p in out if p]


def _set_sources(title: str, t: str, lines: list[str]) -> list[list[str]]:
    """The pieces of each source naming them with a "+", in order: the variant's value, the title's chain (a piece
    its 14 characters beside the "+"), a contents line (on a 구성 row or under one)."""
    out: list[list[str]] = []
    value = next((o for o in t.split(" / ") if _SET_PLUS.search(o)), None)
    if value:
        value = re.sub(r"^[A-Za-z가-힣]{0,3}\s*타입\s*/|^\s*세트\s*[:：]|[(（][^()（）]*[)）]", " ", value)
        out.append(_set_pieces(value))
    if _SET_PLUS.search(title or ""):
        segs = title.split("+")
        out.append([segs[0][-14:], *segs[1:-1], segs[-1][:14]])
    for k, line in enumerate(lines):
        if _SET_PLUS.search(line) and ("구성" in line[:line.find("+")] or k and lines[k - 1].strip() == "구성"):
            text = line.split("구성", 1)[-1] if "구성" in line[:line.find("+")] else line
            # the whole chain in brackets after a head word: "구성 : 웨딩캔들 (신랑+신부+박스포장)" (11626285975, 2026-12-12)
            inner = re.search(r"[(（]([^()（）]*\+[^()（）]*)[)）]", text)
            if inner and "+" not in text[:inner.start()] + text[inner.end():]:
                text = inner.group(1)
            out.append(_set_pieces(text))
            break
    return out


def _set_match(piece: str, table: list[dict[str, Any]], t: str) -> dict[str, Any] | None | bool:
    """The table's part a piece names -> the part; True: an accessory (skipped); None: no part, no accessory. Its
    whole name exactly, else the one name inside the piece (or the piece inside one name: "곰돌이" of "곰돌이 S"; of
    two sizes the variant's: "통통 트리캔들 소" by "그린(소)"), else the one name's last word ("트리" of "레터링 트리
    캔들" in "트리 캔들 선물세트")."""
    p = _set_norm(piece)
    names = [(_set_norm(part["name"]), part) for part in table]
    if not p:
        return True
    exact = [part for n, part in names if n == p]
    if len(exact) == 1:
        return exact[0]
    inside = [(n, part) for n, part in names if len(n) >= 2 and n in p]
    inside = [(n, part) for n, part in inside if not any(n != m and n in m for m, _ in inside)]
    if len(inside) == 1:
        return inside[0][1]
    around = [(n, part) for n, part in names if len(p) >= 2 and p in n]
    if len(around) == 1:
        return around[0][1]
    sized = [part for n, part in around
             if (size := n.replace(p, "", 1)) and re.search(rf"(?<![가-힣A-Za-z]){re.escape(size)}(?![가-힣A-Za-z])",
                                                          t, re.I)]
    if len(sized) == 1:
        return sized[0]
    if not inside and not around:
        last = [part for part in table
                if len(w := ([_set_norm(x) for x in part["name"].split() if _set_norm(x)] or [""])[-1]) >= 2 and w in p]
        if len(last) == 1:
            return last[0]
        # a part named by the candle word alone ("캔들5*5*4.5cm/53g" beside "글라스돔 10*10*9.5cm/251g") is the
        # piece that names a candle no other part names ("라넌큘러스 캔들 + 글라스돔 세트": 12426503876, 2026-12-11)
        bare = [part for n, part in names if not n]
        if not last and len(bare) == 1 and re.search(r"캔들|candle", piece, re.I):
            return bare[0]
    return True if not inside and not around and _SET_ACCESSORY.search(piece) else None


def _sizes_of_one(table: list[dict[str, Any]]) -> bool:
    """Two parts are sizes of one candle ("통통 트리캔들 소" / "통통 트리캔들 대", "곰돌이 S" / "곰돌이 L")."""
    stems = [_SET_SIZE.sub("", part["name"].strip()).strip() for part in table if _SET_SIZE.search(part["name"].strip())]
    return len(stems) != len(set(stems)) or any(_set_norm(s) == _set_norm(part["name"]) for s in stems for part in table)


def _parts_sum(kind_name: str, title: str, t: str, texts: list[str], lines: list[str],
               found: dict[str, Any]) -> tuple[float, list[dict[str, Any]], str] | None:
    """A set's weight from its parts -> (g, the parts, how they were picked); None: no sum (see above)."""
    tables = found["tables"]
    for pieces in _set_sources(title, t, lines):        # the first source naming a part decides
        named = False
        for table in tables:
            got = [_set_match(p, table, t) for p in pieces]
            parts = [g for g in got if isinstance(g, dict)]
            named = named or bool(parts)
            if None not in got and len(parts) >= 2 and len({id(p) for p in parts}) == len(parts):
                return sum(p["g"] for p in parts), parts, "named"
        if named:
            return None
    if kind_name != "seller_set":
        return None
    named = any(_set_norm(part["name"]) in _set_norm(v) for table in tables for part in table for v in texts if v)
    count = next((int(m.group(1)) for text in [title, *lines] if (m := _SET_COUNT.search(text or ""))), None)
    if tables and not named:
        sized = [table for table in tables if count and len(table) == count]
        if sized:
            return sum(p["g"] for p in sized[0]), sized[0], "count"
        weights = {tuple(sorted(p["g"] for p in table)) for table in tables}
        # every part only when the set counts none: a "2종 세트" over a table of three is not those three (summed
        # only when the count matches the set, 2026-12-10, the Sculptural 100 review)
        if len(weights) == 1 and not _sizes_of_one(tables[0]) and not count:
            return sum(p["g"] for p in tables[0]), tables[0], "every_part"
    if not tables and count is None and len(found["each"]) == 1:
        # no "N종 세트": the contents line's candles ("구성" / "꼬마 눈사람캔들 + 동글 트리캔들 + 선물박스포장" under
        # "용량" / "캔들 각 약 60g": two, Siwolhyang 11088527517, 2026-12-12); every piece not an accessory names a candle
        lined = _set_sources("", "", lines)
        pieces = [p for p in (lined[0] if lined else []) if not _SET_ACCESSORY.search(p)]
        if len(pieces) >= 2 and all(re.search(r"캔들|candle", p, re.I) for p in pieces) \
                and len({_set_norm(p) for p in pieces}) == len(pieces):
            count = len(pieces)
    if not tables and count and len(found["each"]) == 1:
        g = found["each"][0]
        return g * count, [{"name": f"each of {count}", "g": g, "quote": f"개당{g:g}g"}] * count, "each"
    return None


SET_BOX_MARGIN_MM = 15


def _jar_set_rest(kind_name: str, block: dict[str, Any], title: str, t: str, texts: list[str], lines: list[str],
                  found: dict[str, Any] | None) -> tuple[float, list[dict[str, Any]], list[dict[str, Any]]] | None:
    """A seller's set of a jar and other candles, every part weighed (2026-12-11, the Gifts pilot review: 오제티캔들
    11457589242 "럭키참 캐니스터 우드심지 캔들+클로버 캔들 세트" over "미니 캐니스터 캔들(럭키참)90g 폭6cm" and
    "클로버 캔들 / 60g폭5cm" was packed as the 90 g canister alone) -> (the jar's wax, its other parts, every part);
    None: not such a set (no complete sum, or not exactly one part naming a vessel)."""
    if kind_name != "seller_set" or not found:
        return None
    summed = _parts_sum(kind_name, title, t, texts, lines, found)
    if not summed:
        return None
    parts = summed[1]
    jars = [p for p in parts if jar_measures.named_class(block, [p["name"]]) is not None]
    if len(jars) != 1:
        return None
    return jars[0]["g"], [p for p in parts if p is not jars[0]], parts


def _jar_set_package(boxed: dict[str, Any], package: dict[str, Any],
                     rest: tuple[float, list[dict[str, Any]], list[dict[str, Any]]],
                     limits: dict[str, tuple[float, float]]) -> dict[str, Any] | None:
    """The jar's package (_jar_package) with the set's other parts added to its weights; the box stays the seller's
    set's (the jar's own box holds the jar alone). None: outside the row's bands (the caller reads the jar as if no
    parts were found, from its stated piece, 2026-12-11)."""
    extra = sum(p["g"] for p in rest[1])
    extra = int(extra) if float(extra).is_integer() else extra
    prod, pkg = boxed["product_weight_g"], boxed["package_weight_g"]
    g, made = prod["value"]["max"] + extra, round(pkg["value"]["max"] + extra)
    if not (limits["product_weight_g"][0] <= g <= limits["product_weight_g"][1]
            and limits["package_weight_g"][0] <= made <= limits["package_weight_g"][1]):
        return None
    parts = {**pkg["parts"], "piece_g": g, "other_parts_g": extra, "picked_by": "jar_and_parts",
             "set_parts": [{"name": p["name"], "g": p["g"], "quote": p["quote"][:80]} for p in rest[2]]}
    out = {**boxed,
           "product_weight_g": {**prod, "value": {"min": g, "max": g}, "parts": parts,
                                "how": "the jar (its wax + its vessel, jar_measures) + the set's other parts"},
           "package_weight_g": {**pkg, "value": {"min": made, "max": made}, "parts": parts,
                                "how": "the jar + the set's other parts + a seller's set's packing"}}
    for f in ("package_length_mm", "package_width_mm", "package_height_mm"):
        if f in package:
            out[f] = package[f]
    return out


def _set_box_floor(v: dict[str, Any], parts: list[dict[str, Any]], margin: float) -> None:
    """A set's default box is at least its largest stated part + the box's margin on each side (2026-12-11, the Gifts
    pilot review: 12426503876's glass dome "10*10*9.5cm/251g" is 110 mm high in the seller's set's 100 mm box);
    only sides still the category default, raised, never lowered."""
    sized = [p["mm"] for p in parts if len(p.get("mm") or []) == 3]
    if not sized:
        return
    floor = [round(max(mm[k] for mm in sized) + margin) for k in range(3)]
    package = v["package"]
    fields = ("package_length_mm", "package_width_mm", "package_height_mm")
    sides = [package.get(f) or {} for f in fields]
    if any(s.get("source") != "category_default" or "central" not in s for s in sides):
        return
    order = sorted(range(3), key=lambda k: -sides[k]["central"])     # the longest side holds the longest part's
    for rank, k in enumerate(order):
        f, n, low = fields[k], sides[k]["central"], floor[rank]
        if low <= n:
            continue
        package[f] = {"value": {"min": low, "max": low}, "source": COMPOSED, "confidence": 2,
                      "how": "the set's default box, at least its largest stated part + the box's margin",
                      "parts": {"part_mm": max(sized, key=lambda mm: mm[0] * mm[1] * mm[2]), "margin_mm": margin},
                      "compared": {"value": n, "source": "category_default", "confidence": 1}}


def _packed_from_piece(ov: dict[str, Any], row: dict[str, Any], title: str, texts: list[str],
                       limits: dict[str, tuple[float, float]], lines: list[str] | None = None) -> None:
    """Each variant's default package weight -> the seller's weight plus the kind's packing (source composed): the
    variant's own product weight (the server's or the description's), else, raise only, the heaviest weight the
    page states that no variant took (a set's notice "중량: 540g", left unbound as the set's scope is unknown).
    A stated weight outside the row's product band (one the measures refused) is never used, a package outside its
    band never made, and a multi-pack variant is left to _packs (pack_of multiplies it: its count once, the code
    review 2026-12-08)."""
    version = row_version(_measures_table(), row)
    lo, hi = limits["product_weight_g"]
    loose = [w for w in ov.get("stated_g") or [] if w > 0 and lo <= w <= hi]
    block, lines = row.get("vessel") or {}, list(lines or [])
    scent = str(row.get("category_id")) in SCENT_PIECES       # a tablet or a refill is the product (2026-12-11)
    own_g_not, own_g = (_OWN_G_NOT_SCENT, _OWN_G_SCENT) if scent else (_OWN_G_NOT, _OWN_G)
    specs = [f"{r.get('label_ko') or ''} {r.get('value_ko') or ''}" for r in ov.get("specs") or [] if isinstance(r, dict)] \
        or list(ov.get("spec_words") or [])
    # a set's parts summed, packed as a seller's set (_parts_sum, 2026-12-10, the Sculptural 100 review)
    set_kind = next((k for k in row.get("kinds") or [] if k.get("kind") == "seller_set"), None)
    set_packing = float(default_field(row, set_kind, version, "package_weight_g")["central"]
                        - default_field(row, set_kind, version, "product_weight_g")["central"]) if set_kind else 0.0
    set_found = set_parts(lines, (lo, hi)) if set_kind and not _sum_weight(title, lo, hi) else None
    for v, t in zip(ov["variants"], texts):
        package = v.get("package") or {}
        pkg, prod = package.get("package_weight_g") or {}, package.get("product_weight_g") or {}
        if pkg.get("source") != "category_default" or "central" not in pkg:
            continue
        counted = pack_count(row, title, t, alone=len(texts) == 1)
        packed = bool(counted and counted[0] >= 2)  # _packs multiplies a piece's package: never a whole pack's weight
        kind = package_kind(row, package, title, t, texts)
        packing = default_field(row, kind, version, "package_weight_g")["central"] \
            - default_field(row, kind, version, "product_weight_g")["central"]
        # the spec rows only when the title and the variant name no vessel (2026-12-11, the Gifts pilot review: a
        # 브랜드 / 제조사 row "르미에" is no thick jar of Lemier's 컵캔들 / 홈캔들 its title names)
        words = [title, t] if block and jar_measures.named_class(block, [title, t]) is not None else [title, t, *specs]
        kind_name = str((kind or {}).get("kind") or "")
        jar = kind_name in (block.get("kinds") or {}) and (
            kind_name != "seller_set" or jar_measures.named_class(block, words) is not None)
        # a jar's packing alone, its vessel weighed apart (2026-12-09); the kind's packing when no jar package is made
        # (a wax outside the vessel's limits: the code review 2026-12-09)
        jar_packing = block["kinds"][kind_name] if jar else packing
        own = prod.get("source") in ("source_stated", SOURCE, COMPOSED) and "value" in prod
        if jar and kind_name == "seller_set" and set_found and (whole := _parts_sum(kind_name, title, t, texts, lines,
                                                                                    set_found)) \
                and whole[2] in ("count", "named") and not any(jar_measures.named_class(block, [p["name"]]) is not None
                                                               or _VESSEL_PART.search(p["name"]) for p in whole[1]):
            # every part weighed and none a vessel: no jar's set, whatever a set's colour name says ("세라믹 세트":
            # Siwolhyang 4847292423's four wax shapes, 2026-12-12)
            jar = False
        summed_set = _parts_sum(kind_name, title, t, texts, lines, set_found) \
            if set_found and not jar and kind_name not in _SET_JARS else None
        # a "4p 세트" of four different shapes, each weighed ("기하학 오브제캔들 4p 세트": 무지개 85 + 계단 100 + 원형 125
        # + 사각타원형 195, Siwolhyang 4847292423, 2026-12-12) is their sum; any other pack is its pieces' grid
        if packed and not (summed_set and summed_set[2] == "count" and counted and len(summed_set[1]) == counted[0]):
            summed_set = None
        if summed_set and lo <= summed_set[0] <= hi and (not own or summed_set[0] >= prod["value"]["max"]) \
                and limits["package_weight_g"][0] <= round(summed_set[0] + set_packing) \
                <= limits["package_weight_g"][1]:
            # a complete sum of the set's parts: its weight, lower than the default too (never one of its parts,
            # the reason a set's stated weight only raises its package)
            g, set_list, how = summed_set
            g = int(g) if float(g).is_integer() else g
            made = round(g + set_packing)
            sum_parts = {"piece_g": g, "packing_g": round(set_packing), "kind": kind_name or None,
                         "piece_from": "parts_sum",
                         "set_parts": [{"name": p["name"], "g": p["g"], "quote": p["quote"][:80]} for p in set_list],
                         "picked_by": how}
            v["package"] = {**package, "product_weight_g": {
                "value": {"min": g, "max": g}, "source": COMPOSED, "confidence": 2, "parts": sum_parts,
                "how": "the sum of the set's parts the page weighs",
                "compared": {"value": (prod.get("value") or {}).get("max", prod.get("central")),
                             "source": prod.get("source"), "confidence": prod.get("confidence")}},
                "package_weight_g": {
                "value": {"min": made, "max": made}, "source": COMPOSED, "confidence": 2, "parts": sum_parts,
                "how": "the set's parts summed + a seller's set's packing (the row's package less its product central)",
                "compared": {"value": pkg["central"], "source": "category_default", "confidence": 1}}}
            _set_box_floor(v, set_list, float(block.get("box_mm") or SET_BOX_MARGIN_MM))
            continue
        if packed and not own and (piece := _pack_piece_g(t, title, lo, hi, scent)
                                   or (_wax_of(t, title, lines, lo, hi) if jar else None)) and packing >= 0:
            # the piece's weight is the product's, so pack_of multiplies the piece and not the default (2026-12-09)
            g, where = piece
            made = round(g + packing)
            boxed = _jar_package(package, block, g, words, lines, jar_packing, "the pack's piece: its wax + its vessel + "
                                 "the kind's packing (jar_measures)", where, limits, variant=t) if jar else None
            if boxed:
                v["package"] = boxed
            elif limits["package_weight_g"][0] <= made <= limits["package_weight_g"][1]:
                parts = {"piece_g": g, "packing_g": packing, "kind": (kind or {}).get("kind"), "piece_from": where}
                v["package"] = {**package, "product_weight_g": {
                    "value": {"min": g, "max": g}, "source": COMPOSED, "confidence": 2, "parts": parts,
                    "how": "the pack's piece weight the listing states",
                    "compared": {"value": prod.get("central"), "source": "category_default", "confidence": 1}},
                    "package_weight_g": {
                    "value": {"min": made, "max": made}, "source": COMPOSED, "confidence": 2, "parts": parts,
                    "how": "the piece's stated weight + the kind's packing (the row's package less its product central)",
                    "compared": {"value": pkg["central"], "source": "category_default", "confidence": 1}}}
            continue
        if packed and (not own or "multiplied" in (prod.get("flags") or [])
                       or (prod.get("binding") or {}).get("scope") == "set"):
            continue
        # the variant's own words state its weight (2026-12-08, the Jar Candles pilot: 4826013542 "리얼 유칼립투스
        # 캔들570g(캔들단품)", no description row to bind it; a pack's weight is never a piece's: `packed` above)
        # one weight alone, never beside an add-on word; the page's unbound weight still raises it (the review:
        # the max of the two, so an add-on's weight never hides the candle's)
        found = [float(m.group(1)) for m in own_g.finditer(t) if lo <= float(m.group(1)) <= hi]
        said = found[0] if len(found) == 1 and not own_g_not.search(t) else None
        # the title's one weight when nothing else states one (2026-12-09: "아이엠캔들 600g" 7444407686, "르미에 캔들
        # 570g 블랙체리" 12304952365 sat on the 450 g default); a set's named parts, summed, raise its own
        titled = _one_weight(title, lo, hi, scent) if not packed and not own_g_not.search(title or "") else None
        # a home scent's 모델명 row stands for its title when the title weighs nothing (2026-12-11, the Home Scents
        # pilot of 30: OPTATUM 8719908880 "옵타움 향기 오브제 선샤인 사쉐 40g", its 40 g sachet packed as the 30 g default)
        model = next((w.split(" ", 1)[1] for w in specs if w.startswith("모델명 ")), "")     # "label value"
        modelled = _one_weight(model, lo, hi, scent) if scent and titled is None and not packed \
            and _one_weight(title, 0, float("inf"), scent) is None and not own_g_not.search(model) else None
        summed = _sum_weight(title, lo, hi) if (kind or {}).get("kind") in _RAISE_ONLY_KINDS else None
        best = max([*loose, *([said] if said is not None else []), *([summed] if summed else [])], default=None)
        if best is None and titled is not None:
            best = titled
        if best is None and modelled is not None:
            best = modelled
        waxed = _wax_of(t, title, lines, lo, hi) if jar and best is None and not own else None
        if waxed:                                   # ounces, a jar-size line's weight (2026-12-09)
            best = waxed[0]
        said = said if said is not None and best == said else None
        weight = max(prod["value"]["max"], summed or 0) if own else best
        if weight is None or packing < 0:
            continue
        made = round(weight + packing)
        name = (kind or {}).get("kind")
        from_ = "title_sum" if summed and weight == summed else prod.get("source") if own \
            else waxed[1] if waxed else "variant_name" if said is not None \
            else "title" if best == titled and not loose \
            else "model_name" if modelled is not None and best == modelled and not loose else "stated_unbound"
        if jar:                                     # a jar: its wax + its vessel, lower than the default too
            rest = _jar_set_rest(kind_name, block, title, t, texts, lines, set_found) if from_ != "title_sum" else None
            def jarred(w: float, src: str) -> dict[str, Any] | None:
                return _jar_package(package, block, w, words, lines, jar_packing, "the stated wax + its vessel + "
                                    "the kind's packing (jar_measures)", src, limits,
                                    [(float(g.group(1)), part) for part in m.group(0).split("+")
                                     if (g := re.search(r"(\d{2,4})\s*g", part))]
                                    if src == "title_sum" and (m := _SUM_G.search(title)) else (), t)
            boxed = None
            if rest:                                # 2026-12-11, the review: a set whose sum leaves the row's bands
                jar_g = int(rest[0]) if float(rest[0]).is_integer() else rest[0]    # is read as if no parts were
                boxed = jarred(jar_g, "parts_sum")                                  # found (its stated piece)
                boxed = _jar_set_package(boxed, package, rest, limits) if boxed else None
            if not boxed:
                boxed = jarred(weight, str(from_))
            if boxed:
                if boxed["package_weight_g"]["value"]["max"] != pkg["central"]:
                    v["package"] = boxed
                continue                            # no jar package (a wax outside the limits): the kind's own raise
        if made == pkg["central"] or made < pkg["central"] and (not own or name in _RAISE_ONLY_KINDS) \
                or not limits["package_weight_g"][0] <= made <= limits["package_weight_g"][1]:
            continue
        v["package"] = {**package, "package_weight_g": {
            "value": {"min": made, "max": made}, "source": COMPOSED, "confidence": 2,
            "parts": {"piece_g": weight, "packing_g": packing, "kind": name,
                      "piece_from": from_},
            "how": "the piece's stated weight + the kind's packing (the row's package less its product central)",
            "compared": {"value": pkg["central"], "source": "category_default", "confidence": 1}}}


# 2026-12-11, the Home Scents pilot of 30: PRESH 11489761520 "미니 사쉐 5종 세트 (8gx5개)", notice "8g x 5개입": the
# server's whole-pack weight (scope set, "multiplied", 40 g) was held against one sachet's 30 g default box before
# _packs counted the pack, refused above_package, and the 5 x 15 g default sold instead. A stated pack total whose count
# is the variant's pack count is that pack's: its piece (40 / 5 = 8 g) is the product weight _packs multiplies.
def _pack_total_to_piece(ov: dict[str, Any], row: dict[str, Any], title: str, texts: list[str]) -> None:
    """A home scent's (SCENT_PIECES) stated set-scope weight of n pieces, n its pack count -> the piece's weight."""
    for v, t in zip(ov["variants"], texts):
        prod = (v.get("package") or {}).get("product_weight_g") or {}
        if prod.get("source") != "source_stated" or "value" not in prod or not (
                "multiplied" in (prod.get("flags") or []) or prod.get("scope") == "set"):
            continue
        counted = pack_count(row, title, t, alone=len(texts) == 1)
        n = int(prod.get("count") or 0)
        if not counted or counted[0] < 2 or counted[0] != n:
            continue
        piece = round(prod["value"]["max"] / n, 1)
        piece = int(piece) if float(piece).is_integer() else piece
        v["package"] = {**v["package"], "product_weight_g": {
            **{k: x for k, x in prod.items() if k not in ("flags", "scope")}, "value": {"min": piece, "max": piece},
            "scope": "unit", "flags": [*(f for f in prod.get("flags") or [] if f != "multiplied"), "pack_total_per_piece"],
            "how": f"the pack's stated {prod['value']['max']:g} g over its {n} pieces"}}


def _over_package(ov: dict[str, Any], row: dict[str, Any], profile: Any, title: str, texts: list[str],
                  counts: dict[int, tuple[int, dict[str, Any] | None] | None], lines: list[str] | None = None) -> None:
    """No product weight above the package's (D2, description_measures.product_over_package), every variant; in a
    piece category (PIECE_G) the package is first made from the piece's stated weight (_packed_from_piece)."""
    if not row:
        return
    limits = bands(row.get("plausible"), profile)
    if str(row.get("category_id")) in SCENT_PIECES:
        _pack_total_to_piece(ov, row, title, texts)
    if str(row.get("category_id")) in PIECE_G:
        _packed_from_piece(ov, row, title, texts, limits, lines)
    limit = limits["package_weight_g"]
    for v, t in zip(ov["variants"], texts):
        if not v.get("package") or "product_weight_g" not in v["package"]:
            continue
        clubs = counts.get(id(v))
        kind = clubs[1] if clubs else package_kind(row, v["package"], title, t, texts)
        boxed = count_band(row, clubs).get("package_weight_g", limit)
        v["package"], _ = product_over_package(
            v["package"], default_field(row, kind, row_version(_measures_table(), row), "product_weight_g"),
            (max(limit[0], boxed[0]), min(limit[1], boxed[1])))


# A title's count word after a '+' that adds a gift counts the gift, not the product (2026-11-30, the review of the 92
# published rangefinders: Voice Caddie EL2 11498808771 "보이스캐디 EL2 초미니 레이저 거리측정기+12구골프공+파우치 + 나이키
# 골프모자+임팩트스티커 5매" was sold as a 5-pack: title, handle, description, package and price five times over). A '+'
# between two digits is a deal ("1+1": 12057712267, 12057643689, 7085629829 "TLC-S22 ... 거리측정기 1+1"), never a gift.
def _after_a_gift(title: str, said: str) -> bool:
    """`said` (a count word pack_count read in `title`, not an a+b) stands after the title's first gift '+' (one
    without a digit on both sides)."""
    text = title or ""
    at = text.find(said)
    if "+" in said or at < 0:
        return False
    for m in re.finditer(r"\+", text[:at]):
        before, after = text[:m.start()].rstrip()[-1:], text[m.end():].lstrip()[:1]
        if not (before.isdigit() and after.isdigit()):
            return True
    return False


# A title's "[4+1]" that the images call an order event, not a pack (2026-12-11, the Home Scents expansion review: AN.J's
# eight sachets "[4+1] ... 사쉐", one sachet a unit at 7,900 KRW, the images "4+1 EVENT", "4개 구매시,1개 무료증정
# 이벤트", "배송메세지에 원하시는 타입을 남겨주세요" went out as 5-packs, sets of 15 / 30 / 45 for 3 / 6 / 9 sachets): one
# unit is one piece; the deal's token leaves the title (note order_event). Only when a row says "N개 (이상) 구매 시
# M개 (무료) 증정" with the title's N and M; a "1+1" the images do not explain stays a pack (the owner 2026-11-28).
_EVENT_TITLE_RE = re.compile(r"[\[(【]?\s*(\d{1,2})\s*\+\s*(\d{1,2})\s*[\])】]?")
_EVENT_ROW_RE = re.compile(r"(\d{1,2})\s*개\s*(?:이상\s*)?구매\s*(?:시|하시면|하면)?\s*[,.]?\s*(\d{1,2})\s*개\s*"
                           r"(?:무료\s*|추가\s*|더\s*)?(?:증정|드립니다|무료|추가\s*증정)")


def order_event(title: str, rows: Sequence[str]) -> tuple[str, str] | None:
    """The title without its "[N+M]" when a row calls it an order event (above) -> (title, the row), else None."""
    for m in _EVENT_TITLE_RE.finditer(title or ""):
        n, extra = m.group(1), m.group(2)
        for row in rows:
            said = _EVENT_ROW_RE.search(re.sub(r"\s+", " ", str(row)))
            if said and (said.group(1), said.group(2)) == (n, extra):
                return _tidy(title[:m.start()] + " " + title[m.end():]), _tidy(said.group(0))
    return None


def _packs(ov: dict[str, Any], title: str, category_id: str | None) -> list[dict[str, str]]:
    """A multi-pack, sold as listed (the owner, 2026-11-28: "1+1 или набор из несколько штук ... не отбрасывать"):
    each variant's count (package_measures.pack_count) -> its `pack` {count, from} and, in a piece row, its package
    for n pieces in one carton (pack_of); in a set row (`unit: set`, the clubs) n sets ship as n boxes (`boxes`,
    shop_pricing.quote: 5684497984's "1+1" of two full sets). Never a hold: note multi_pack, multi_pack_large above
    PACK_MAX, or the row's own `pack.max` (pack_max; the package not multiplied). Runs after the measures, so the
    piece's package is the one multiplied."""
    row = _measures_row(category_id)
    most = pack_max(row)
    said: dict[str, int] = {}
    large: list[str] = []
    for v in ov["variants"]:
        got = pack_count(row, title, " / ".join(v.get("options_ko") or []), alone=len(ov["variants"]) == 1)
        if not got or got[0] < 2 or got[1].startswith("title ") and _after_a_gift(title, got[1][len("title "):]):
            continue
        n, where = got
        v["pack"] = {"count": n, "from": where, **({"boxes": n} if row_unit(row) == "set" and n <= most else {})}
        if n > most:
            large.append(f"{n} ({where})")
        elif v.get("package"):
            v["package"] = pack_of(v["package"], n, row)
        said[f"{n} ({where})"] = said.get(f"{n} ({where})", 0) + 1
    notes = [{"code": "multi_pack", "detail": ", ".join(
        f"{k}" + (f" x{c}" if c != len(ov["variants"]) else "") for k, c in said.items())[:200]}] if said else []
    if large:
        notes.append({"code": "multi_pack_large", "detail": f"over {most}, the package of one: "
                                                             + ", ".join(dict.fromkeys(large))[:150]})
    return notes


def product_pack(variants: Sequence[Mapping[str, Any]]) -> PreparedPack | None:
    """The product's `pack` when every variant sells the same count (the title then states it), else None."""
    packs = [v.get("pack") for v in variants]
    if not packs or any(not p for p in packs) or len({p["count"] for p in packs if p}) != 1:
        return None
    first = packs[0] or {}
    out: PreparedPack = {"count": first["count"], "from": first["from"]}
    if first.get("boxes"):
        out["boxes"] = first["boxes"]
    return out


def _stated_weights(ov: dict[str, Any], title: str, category_id: str | None, typed: str | None = None,
                    stated: list[str] | None = None) -> None:
    """The count check and the package check of the stated weights without the description's images (no sidecar,
    a stale one, a category that reads none): the server's statements are checked all the same (2026-11-17). A
    pair of shoes (`pair_of`) reads its pair from the typed text and the server's rows (_pair_of)."""
    row = _measures_row(category_id)
    texts = [" / ".join(v.get("options_ko") or []) for v in ov["variants"]]
    if row.get("pair_of"):
        typed_lines = [t.strip() for t in (typed or "").split("\n") if t.strip()]
        facts: dict[str, Any] = {**{k: [] for k in KEYS},
                                 "pair": _pair_of(ov, row, title, texts, [], typed_lines, stated)}
        for v in ov["variants"]:
            if v.get("package"):
                v["package"], _ = package_for(v["package"], facts, None, None, row.get("plausible"),
                                              pair=row["pair_of"])
    _over_package(ov, row, profile_for(category_id), title, texts, _off_count(ov, row, title, texts),
                  [t.strip() for t in (typed or "").split("\n") if t.strip()] + list(stated or []))


def _pair_of(ov: dict[str, Any], row: dict[str, Any], title: str, texts: list[str], images: list[list[Any]],
             typed_lines: list[str], stated: list[str] | None) -> dict[str, Any] | None:
    """A pair of shoes (the row's `pair_of` block, 2026-11-27, golf shoes 50001740): the server's product weight of a
    variant goes back to the category default (`compared` it, `rejected: one_shoe_on_a_size`: the server bound
    "무게 : 470g (27.5cm 외발)", one shoe, to the 275 variant of New Balance 13651508341 as the pair's, and Descente
    12153299165's "실측(240) ... 중량292g" to its three 240 variants; 7 products, 9 variants), and the pair's weight
    is read for the whole product (description_measures.pair_weight; `stated`: the server's weight rows) -> that
    fact for every variant, None: none read (every variant keeps the default)."""
    block = row["pair_of"]
    check_pair_of(block)
    version = row_version(_measures_table(), row)
    for v, t in zip(ov["variants"], texts):
        f = (v.get("package") or {}).get(FIELDS[0]) or {}
        if f.get("source") != "source_stated" or "value" not in f:
            continue
        kind = package_kind(row, v["package"], title, t, texts)
        brief = {k: f[k] for k in ("source", "confidence", "from", "quote") if k in f}
        v["package"] = {**v["package"], FIELDS[0]: {
            **default_field(row, kind, version, FIELDS[0]),
            "compared": {**brief, "value": f["value"]["max"], "rejected": "one_shoe_on_a_size"}}}
    return pair_weight(images, typed_lines, block, stated)


def _image_measures(ov: dict[str, Any], sidecar: dict[str, Any] | None, title: str, model: str,
                    pieces: re.Match | None, spec_rows_raw: list[dict[str, Any]], category_id: str | None,
                    typed: str | None = None, supplements: list[dict[str, Any]] | None = None) -> list[dict[str, str]]:
    """Merge the description's size and weight into each variant's package (description_measures): the rows of
    its images and the lines of its typed text (`typed`). A seller's value stays; in place of a category default
    goes the description's own statement of the field, else the composition from the set's parts when the
    category's row of the operator's table carries the `baselines` block.
    With the category's parts profile: the item count of a variant is its option values' ("스틸12P+캐디백": the
    variants of a listing are different sets), else the title / 모델명's ("12pc", then the profile's "클럽 10개"),
    else the profile's count row (총클럽개수: it disagrees with the title on 5 of 120 sets and the title is right on
    4), else the images' (the weakest: a page shows other sets); a full table of the items' weights goes before
    a count of pieces and gives the count nothing states (description_measures._items_total); the container, in
    the order of trust: its option values, else the title and the product's one-value facts, else the profile's
    상품정보 row (골프백포함여부), else a container sold as a paid add-on (the set has none), else the typed text's
    sentences, else the images'.
    ov["weight_rows"] (prepare): the server's weight rows (specs.measures weights' quotes), read by a pair of shoes'
    rule (_pair_of)."""
    stated = ov.get("weight_rows")
    if sidecar is None:
        _stated_weights(ov, title, category_id, typed, stated)
        return [{"code": "description_images_missing", "detail": "no sidecar: run description_images.py"}]
    profile = profile_for(category_id)               # by the Naver leaf category id; None: the core only
    images = image_rows(sidecar, with_conf=True)
    typed_lines = [t.strip() for t in (typed or "").split("\n") if t.strip()]
    row = _measures_row(category_id)
    own_box = row.get("own_box")                     # a stand bag: its own container (2026-11-27)
    facts: dict[str, Any] = read_rows(images, profile, typed_lines, long_units=str(category_id) in LONG_UNITS,
                                      own_g=tuple(own_box["weight_g"]) if own_box else None,
                                      # a travel cover's own weight in grams ("910g (±0.3g)" under "항공커버 중량":
                                      # 10613233219, the pilot of 30's review, 2026-11-28)
                                      own_item_g=OWN_ITEM.get(str(category_id)),
                                      # one piece's grams (a candle, 2026-12-06: the source of its sets)
                                      piece_g=PIECE_G.get(str(category_id)),
                                      # another item's rows: not this product's (2026-11-28, the owner's yes)
                                      other_item=OTHER_ITEMS.get(str(category_id)),
                                      # a flat home scent's "PACKAGE SIZE : 150 x 200 (mm)" (2026-12-11)
                                      two_sides=str(category_id) in SCENT_PIECES)
    pair = row.get("pair_of")                        # a pair of shoes: its pair's weight alone (2026-11-27)
    if pair:
        texts = [" / ".join(v.get("options_ko") or []) for v in ov["variants"]]
        facts = {**facts, "product_weights": [],
                 "pair": _pair_of(ov, row, title, texts, images, typed_lines, stated)}
    band = profile.count if profile else (0, 0)
    counted = [int(pieces.group(1))] if pieces else []
    if profile and profile.count_title:              # "야마하 cs HM+ 씨즈 10개 풀세트" with a 총클럽개수 row of
        counted += [int(g) for m in profile.count_title.finditer(f"{title} {model}")     # "3개" (10481094198)
                    for g in m.groups() if g]
    if profile and profile.count_row:
        counted += [int(m.group(1)) for r in spec_rows_raw if r.get("label") == profile.count_row
                    for m in [_COUNT_ROW_RE.match(r.get("value") or "")] if m]
    # 2026-11-11: the kinds the listing lists, after its own numbers: the 풀세트구성 row ("드라이버, 7아이언세트,
    # 유틸리티, 퍼터": 10), the typed numbered list ("1> 드라이버 ... 4> 아이언 6,7,8,9,P,S 5> 퍼터": 10, 9277462047)
    if profile and profile.composition_row:
        counted += [c for r in spec_rows_raw if r.get("label") == profile.composition_row
                    if (c := composition_count(r.get("value") or "", profile))]
    lines, numbered_lines = (typed or "").split("\n"), []  # type: list[str], list[str]
    for n, t in enumerate(lines):                    # "4> 아이언: ...", then its own line "6,7,8,9,P,S"
        if _NUMBERED_RE.match(t) or numbered_lines and n and _NUMBERED_RE.match(lines[n - 1]) and _IRONS_RE.match(t):
            numbered_lines.append(t)
    numbered = " ".join(numbered_lines)
    if profile and numbered and (c := composition_count(numbered, profile)):
        counted.append(c)
    product_count = next((c for c in counted if band[0] <= c <= band[1]), None)     # not a 2-club "set"
    product_text = " ".join([title, model] + [f["value_ko"] for f in ov["facts"]])
    options = [" ".join(v["options_ko"]) for v in ov["variants"] if v.get("options_ko")]
    single = bool(profile and (profile.single_item and profile.single_item.search(f"{title} {model}")
                               and not _SET_RE.search(f"{title} {model}")
                               or profile.single_option and product_count is None and options
                               and all(profile.single_option.match(o) for o in options)))   # one club: no bag
    listed = False if single else container_in(product_text, profile)
    if listed is True and profile and not profile.container_yes.search(product_text) and \
            any("from" in f for f in facts["container_no"]):
        listed = None          # a bare bag word in the title against the typed "<캐디백 별매>" (9266324198, 2026-11-11)
    if listed is None:
        listed = container_listed(spec_rows_raw, supplements or [], profile)
    first = " ".join((ov["variants"][0].get("options_ko") or []) if ov["variants"] else [])
    told = [t for t in (typed or "").split("\n") if "구성" in t]
    if listed is None and profile and (_CLOSED_TITLE_RE.search(title) or _closed_list(title, profile)
                                       or _closed_list(first, profile) or _closed_list(numbered, profile)
                                       or any(_closed_list(t, profile) for t in told)):
        listed = False       # "[드라이버+우드+유틸리티]", "(드라이버+아이언세트)": the title lists the clubs, no bag
                             # (13068838282, 6767889105; 2026-11-11)
    taken: dict[str, int] = {}
    texts = [" / ".join(v.get("options_ko") or []) for v in ov["variants"]]
    counts = _off_count(ov, row, title, texts)
    # a piece category's size words name its sizes ("소 : 170", "Small" over "중량 : 약 50g"; 2026-12-10, the Sculptural
    # 100 review): description_measures.bind_weights(sizes=True); golf's S / M / L never do
    if str(category_id) in CANDLE_SIZES:
        facts = _shapes_as_weights(facts, ov, typed_lines)
    binding, bind_notes = _bound_weights(ov, facts, profile, row, title, sizes=str(category_id) in PIECE_G)
    for k, v in enumerate(ov["variants"]):
        if not v.get("package"):
            continue
        b = binding[k] if binding else None
        facts_v = facts if not b or b["g"] is None else \
            {**facts, "product_weights": [{**b["fact"], "g": b["g"]}],
             "bound": {key: b[key] for key in ("by", "label", "weights", "confidence")}}
        if str(category_id) in PIECE_G and facts_v is facts:
            if str(category_id) in CANDLE_SIZES:     # a 10-19 g candle's weight (SMALL_PIECE_G)
                facts_v = _small_left(facts, (v.get("package") or {}).get("package_length_mm", {}).get("kind"))
            facts_v = one_piece_weight(facts_v)      # several weights not bound: parts, shapes, other sizes
        if str(category_id) in PIECE_G:
            facts_v = _pack_piece_facts(facts_v, row, title, v, alone=len(ov["variants"]) == 1)
        weight_band = count_band(row, counts.get(id(v)))
        text = " ".join(v["options_ko"])
        own = [int(m.group(1)) for m in _PIECES_RE.finditer(text) if band[0] <= int(m.group(1)) <= band[1]]
        # "4개 스틸 건백", "12+볼백" (2026-11-11): an option value that names no club kind; "아이언 9개", "8개구성
        # (6~S)", "IR 7개L" count the irons of a set picked over several options (13313940582, 13741964465)
        # (a variant picked over several options counts the set only where the value names the set or its bag:
        # "8개구성 NS820 (R)" beside the driver's and the wood's options is the irons, 13741704872)
        own += [int(m.group(1)) for o in v["options_ko"] if not _KIND_RE.search(o)
                and (len(v["options_ko"]) == 1 or _SET_OPTION_RE.search(o))
                for m in _OPTION_COUNT_RE.finditer(o) if band[0] <= int(m.group(1)) <= band[1]]
        has = container_in(text, profile)
        # the variant's own flex: an L / A (or 여성) variant takes its row; an R one keeps the longest (12965307704)
        ladies = bool(_SOFT_FLEX_RE.search(text) or _LADIES_RE.search(text)) and not _HARD_FLEX_RE.search(text)
        v["package"], names = package_for(v["package"], facts_v, 1 if single else max(own) if own else product_count,
                                          has if has is not None else listed,
                                          row.get("plausible"), profile, row.get("baselines"), ladies, weight_band,
                                          own_box, pair)
        for name in names:
            taken[name] = taken.get(name, 0) + 1
    block = row.get("compose_by_count")
    if block:                                        # a wedge set's weight from its clubs' (C17, 2026-11-17)
        lines = joined_lines(typed_lines) + [f"{r.get('label') or ''} {r.get('value') or ''}" for r in spec_rows_raw] \
            + [r if isinstance(r, str) else r[0] for rows in images for r in rows
               if isinstance(r, str) or r[1] >= NUMBER_CONF]
        counted_lofts = [lofts(t) for t in texts]
        for v, text, n in zip(ov["variants"], texts, counted_lofts):
            if not v.get("package") or "product_weight_g" not in v["package"]:
                continue
            made = compose_by_count(block, v["package"]["product_weight_g"], lines, title, text, n, lofts(title),
                                    counted_lofts, texts, bool(ov["held"]))
            if made:
                v["package"] = {**v["package"], "product_weight_g": made}
                taken["product_weight_g"] = taken.get("product_weight_g", 0) + 1
    if str(category_id) in SCENT_PIECES:
        _scent_size_floor(ov, facts)
    _over_package(ov, row, profile, title, texts, counts,
                  typed_lines + [f"{r.get('label') or ''} {r.get('value') or ''}" for r in spec_rows_raw]
                  + [r if isinstance(r, str) else r[0] for rows in images for r in rows
                     if isinstance(r, str) or r[1] >= NUMBER_CONF])
    # after _over_package: a weight it took from the title, the options or a notice row stays the seller's
    if str(category_id) in HOLDER_SIZES or str(category_id) in CANDLE_SIZES:
        _holder_size_box(ov, typed_lines + [f"{r.get('label') or ''} {r.get('value') or ''}" for r in spec_rows_raw]
                         + [r if isinstance(r, str) else r[0] for rows in images for r in rows
                            if isinstance(r, str) or r[1] >= NUMBER_CONF], candle=str(category_id) in CANDLE_SIZES,
                         packed=lambda v: (pack_count(row, title, " / ".join(v.get("options_ko") or []),
                                                      alone=len(ov["variants"]) == 1) or (1, ""))[0] >= 2)
    bind_notes = _summed_notes(ov, binding, _stated_said(facts, row) if bind_notes else "", bind_notes)
    # the note counts the fields as they now stand: a statement refused for the count or above the package is back
    taken = {name: n for name in FIELDS if (n := sum((v.get("package") or {}).get(name, {}).get("source")
                                                     in (SOURCE, COMPOSED) for v in ov["variants"]))}
    if not taken:
        return bind_notes
    return [{"code": "measures_from_images", "detail": ", ".join(
        f"{n} {c}/{len(ov['variants'])}" for n, c in sorted(taken.items()))}] + bind_notes


# a flat home scent's stated size bounds its box from below (2026-12-11, the Home Scents pilot of 5): Raffineur
# 9455050849's "본품 사이즈 | 100 x 140 mm" sachet sat in the sachet row's 130 x 90 mm default box, Honey Flamingo
# 12697926979's "SACHET SIZE : 130 x 125 (mm)" too (its "PACKAGE SIZE : 150 x 200 (mm)" bag is the box, read as a
# statement). One size stated (all its rows agree), two sides only: each default side at least that side + the wrap;
# the height stays the row's; never a seller's value nor a statement.
SCENT_WRAP_MM = 10


def _scent_size_floor(ov: dict[str, Any], facts: dict[str, Any]) -> None:
    sizes = {tuple(f["mm"][:2]) for f in facts.get("product_sizes") or [] if f.get("two_sides")}
    if len(sizes) != 1:
        return
    size = sizes.pop()
    quote = next(f for f in facts["product_sizes"] if f.get("two_sides"))
    for v in ov["variants"]:
        pkg = v.get("package") or {}
        for field, side in zip(("package_length_mm", "package_width_mm"), size):
            f = pkg.get(field) or {}
            floor = round(side + SCENT_WRAP_MM)
            if f.get("source") != "category_default" or "value" in f or floor <= (f.get("central") or 0):
                continue
            pkg[field] = {"value": {"min": floor, "max": floor}, "source": COMPOSED, "confidence": 2,
                          "how": "the product's stated size + the wrap (a home scent's floor)",
                          "parts": {"product_mm": side, "wrap_mm": SCENT_WRAP_MM},
                          "quote": quote["quote"],
                          "compared": {"value": f.get("central"), "source": "category_default", "confidence": 1}}
        if pkg:
            v["package"] = pkg


# a candle holder's box from the size its seller states (holder_measures, 2026-12-12, the Candle Accessories pilot of
# 30's review): Pepe Mood's 6 x 6 cm glass taper holder (7522073621) sat in the taper kind's 170 x 110 x 100 mm, 380 g
HOLDER_SIZES = frozenset({"50003354"})
_HOLDER_LENGTHS = ("package_length_mm", "package_width_mm", "package_height_mm")
_FLAT_KINDS = frozenset({"tray", "coaster", "mini_dish", "plaster_tray", "plate"})
FLAT_PAIR_MM = 50          # a flat holder's "height" this tall is its second footprint side ("18.5cm X 16.5cm")


# a candle's box from the size its seller states (2026-12-12, the Tapers pilot of 30's review: Vermeer's 25.5 cm Tall
# pillar sat in the pillar's 200 mm box, Lyublyu's 11 cm M taper in the taper's 230 mm one, Pie Day's and Dear My
# Candle's tapers in it whatever their 12 or 16 cm): the kinds whose default is one piece of wax; a jar has its own
# measures (jar_measures), a seller's set its parts
CANDLE_SIZES = frozenset({"50003353"})
CANDLE_SIZE_KINDS = frozenset({"taper", "pillar", "tealight", "votive", "mini"})
_CUBE = re.compile(r"큐브|(?i:cube)")                 # a solid cube candle fills its box (holder_measures.box)
_GRAMS = re.compile(r"(?<![\d.])\d{1,4}(?:\.\d)?\s*(?:g|그램)(?![a-zA-Z가-힣])", re.I)


def _holder_size_box(ov: dict[str, Any], lines: list[str], candle: bool = False,
                     packed: Any = None) -> None:
    """Each variant's default box and weights from its stated size (holder_measures.bind / box): only fields still
    the category default (a seller's weight stays, the sides still follow the size), never a seller_set's (its parts'
    sizes); a size stated in part only raises a side. `candle` (CANDLE_SIZES): a candle of CANDLE_SIZE_KINDS, its
    own size read (never a holder's), its weight by its volume."""
    sizes, how = holder_measures.bind(lines, [v.get("options_ko") or [] for v in ov["variants"]], candle=candle)
    grams_said = candle and any(_GRAMS.search(x or "") for x in lines)
    for v, size in zip(ov["variants"], sizes):
        pkg = v.get("package") or {}
        fields = {f: pkg.get(f) or {} for f in FIELDS}
        default = {f: fields[f].get("source") == "category_default" and "central" in fields[f] for f in FIELDS}
        kind = fields["package_length_mm"].get("kind")
        if size is None or not all(default[f] for f in _HOLDER_LENGTHS) or kind == "seller_set" \
                or candle and (kind not in CANDLE_SIZE_KINDS or any(fields[f].get("pack") for f in FIELDS)
                               or packed is not None and packed(v)):
            continue        # a pack's box is its pieces' grid (package_measures), a piece's wrap once, not each
        a, b, c = size["sides"]
        flat = not candle and kind in _FLAT_KINDS
        piece_h = float(fields["package_height_mm"]["central"]) - holder_measures.WRAP_MM
        if flat and size.get("pair") and c is not None and c >= FLAT_PAIR_MM:
            # a pair read as diameter x height is a flat piece's two sides: an acrylic plate's "18.5cm X 16.5cm"
            # (6364454499) was boxed 200 x 200 x 180 mm
            size = {**size, "sides": [a, c, piece_h]}
        elif c is None and a is not None and b is not None and flat:
            # a flat holder's diameter, or its two footprint sides ("가로17.5cm*세로9cm", 9224570494), is its whole
            # footprint, its height the kind's piece's (4789545981's 10.5 cm Royal Tray sat in the tray's 200 x 140)
            size = {**size, "sides": [a, b, piece_h]}
        weighed = default["product_weight_g"] and default["package_weight_g"]
        # a weight the seller states (the title's, an option's: _over_package) stays, and the sides still follow
        stand_in = {"central": 1, "low": 1, "high": 1}
        made, unstated = holder_measures.box(size["sides"], fields if weighed else
                                             {**fields, "product_weight_g": stand_in, "package_weight_g": stand_in},
                                             candle=(_CUBE.search(ov.get("title_ko") or "") and "cube" or kind)
                                             if candle else None)
        if candle and grams_said:
            # a weight the page states ("용량 약 10g", "[ 무게 ] 45g", "(70g)") that the weight reader left: the
            # candle's sides only, its weights stay the kind's until the reader takes it (the review, 2026-12-12)
            made = {f: x for f, x in made.items() if f in _HOLDER_LENGTHS}
        if not weighed:
            made = {k: x for k, x in made.items() if k in _HOLDER_LENGTHS}
        partial = None in size["sides"]
        what = "candle" if candle else "holder"
        for name, value in made.items():
            f = fields[name]
            if name in unstated:                       # a side the page does not state stays the default
                continue
            # some sides only ("지름9cm", the height the OCR lost: 7522020353's 23 cm L): its box is not known
            # whole, so a stated side only raises the default's (a floor), never lowers it
            if partial and value <= (f.get("central") or 0):
                continue
            stated = name in _HOLDER_LENGTHS
            pkg[name] = {"value": {"min": value, "max": value}, "source": COMPOSED, "confidence": 2 if stated else 1,
                         "kind": f.get("kind"),
                         "how": (f"a floor: the {what}'s stated side + the wrap" if partial
                                 else f"the {what}'s stated size + the wrap") if stated
                         else "the wax's weight by the candle's stated size" if candle
                         else "the kind's weight by the holder's stated size",
                         "parts": {"product_mm": [s for s in size["sides"]], "wrap_mm": holder_measures.WRAP_MM,
                                   "bound": how},
                         "quote": size["quote"][:200],
                         "compared": {"value": f.get("central"), "source": "category_default", "confidence": 1}}
        v["package"] = pkg


# a part named by its vessel, glued or not ("틴케이스캔들 / 약 75g": 9406377041's tin): its set stays a jar's set
_VESSEL_PART = re.compile(r"틴|케이스|컵|글라스|유리|도자기|세라믹|(?<![a-z])(?:tin|jar|glass|cup)(?![a-z])", re.I)


def _shapes_as_weights(facts: dict[str, Any], ov: dict[str, Any], typed_lines: list[str]) -> dict[str, Any]:
    """A table of shapes, each its sides and grams, whose names are the variants' choices: each shape's weight its
    variant's ("무지개 / 약 10.5*5.5*2.5cm / 약 85g" ... "사각타원형 / ... / 약 195g" over the options 무지개, 계단, 원형,
    사각타원형: Siwolhyang 4847281235, 2026-12-12, sat on the pillar's 550 g default). Only with no weight read."""
    if facts.get("product_weights"):
        return facts
    tables = set_parts(typed_lines, PIECE_G["50003353"])["tables"]
    values = {_set_norm(o) for v in ov["variants"] for o in v.get("options_ko") or []}
    named = [t for t in tables if len(t) >= 2 and all(_set_norm(p["name"]) in values for p in t)]
    if len(named) != 1:
        return facts
    return {**facts, "product_weights": [{"from": "description_text", "row": 0, "quote": p["quote"], "g": p["g"]}
                                         for p in named[0]]}


# a weight under 20 g (2026-12-12, the Tapers pilot's weights: PIECE_G's floor went from 20 to 10 for a mini candle's
# "약 10g", a tealight's "중량 : 약 15g") is the product's only when nothing heavier is stated beside it: "중량 : 약 50g"
# and a mini size's "약 10g" (7520296232), "신랑16g 신부73g" (12414681840) keep what the 20 g floor read; a seller's
# set's "중량 : 약 15g" (9755209294's two tealights, 13873792065's gift set) is one of its parts, never the set
SMALL_PIECE_G = 20


def _small_left(facts: dict[str, Any], kind: str | None) -> dict[str, Any]:
    weights = facts.get("product_weights") or []
    small = [f for f in weights if f["g"] < SMALL_PIECE_G]
    if not small or len(small) == len(weights) and kind != "seller_set":
        return facts
    return {**facts, "product_weights": [f for f in weights if f["g"] >= SMALL_PIECE_G]}


def _pack_piece_facts(facts: dict[str, Any], row: dict[str, Any], title: str, v: dict[str, Any],
                      alone: bool = False) -> dict[str, Any]:
    """A piece's "23g x 7" on a pack of 7 is the piece (2026-12-10, the Sculptural 100 review: Honey Flamingo
    8895581188 "5735 리필용 캔들 (7개입)", "중량:23gX7개입", was 161 g x 7 again in pack_of): when every stated
    product weight's count (`times`, read_rows) is the variant's pack count, each weight / its count. A "30g×7개입"
    without a pack count in the title or options (12282463203) keeps its 210."""
    weights = facts.get("product_weights") or []
    if not weights or not all(f.get("times") for f in weights):
        return facts
    got = pack_count(row, title, " / ".join(v.get("options_ko") or []), alone=alone)
    if not got or got[0] < 2 or got[1].startswith("title ") and _after_a_gift(title, got[1][len("title "):]) \
            or any(f["times"] != got[0] for f in weights):
        return facts
    return {**facts, "product_weights": [{**f, "g": f["g"] / f["times"]} for f in weights]}


def _bound_weights(ov: dict[str, Any], facts: dict[str, Any], profile: Any, row: dict[str, Any],
                   title: str, sizes: bool = False) -> tuple[list[dict[str, Any]] | None, list[dict[str, str]]]:
    """The stated weights bound to the variants (description_measures.bind_weights, 2026-11-27: Titleist 7115158598
    gave its six Players 5 bags the Sport bag's 2.6 kg) -> (per variant, notes). Only without a profile (a set's
    weight is composed), with two variants or more and two different stated weights in the field's band; a variant
    bound to none or to two keeps the heaviest (`weights_unbound`)."""
    # the category's own band only: the core's 10 g - 200 kg would let an apparel page's model ("Weight : 52kg",
    # 13756252058) open it (2026-11-27, the review of the weight binding)
    if profile is not None or len(ov["variants"]) < 2 or not (row.get("plausible") or {}).get("product_weight_g"):
        return None, []
    band = bands(row.get("plausible"), None)["product_weight_g"]
    stated = distinct_weights(facts, band)
    if len(stated) < 2:
        return None, []
    binding = bind_weights(facts, [v.get("options_ko") or [] for v in ov["variants"]], title, band, sizes)
    return binding, _binding_notes(binding, _stated_said(facts, row))


def _stated_said(facts: dict[str, Any], row: dict[str, Any]) -> str:
    """The distinct stated weights in the row's product band, as the binding notes say them ("55, 83")."""
    band = bands(row.get("plausible"), None)["product_weight_g"]
    return ", ".join(str(g) for g in distinct_weights(facts, band))


def _binding_notes(binding: list[dict[str, Any]] | None, said: str,
                   summed: frozenset[int] = frozenset()) -> list[dict[str, str]]:
    """The notes weights_bound / weights_unbound of a binding (None: none bound), the `summed` variants' (their set's
    parts summed, _summed_notes) left out; n stays every variant."""
    if binding is None:
        return [{"code": "weights_unbound", "detail": f"stated {said} g: none bound to a variant"}]
    n = len(binding)
    kept = [b for k, b in enumerate(binding) if k not in summed]
    got: dict[tuple[int, str], int] = {}
    for b in kept:
        if b["g"] is not None:
            got[(round(b["g"]), b["by"])] = got.get((round(b["g"]), b["by"]), 0) + 1
    notes = [{"code": "weights_bound", "detail": f"{sum(got.values())}/{n} variants: " + ", ".join(
        f"{g} x{c} {by}" for (g, by), c in got.items())}] if got or not summed else []
    left = [b["by"] for b in kept if b["g"] is None]
    if left:
        notes.append({"code": "weights_unbound", "detail": f"{len(left)}/{n} variants keep the heaviest of "
                      f"{said} g: " + ", ".join(f"{by} x{left.count(by)}" for by in dict.fromkeys(left))})
    return notes


def _summed_notes(ov: dict[str, Any], binding: list[dict[str, Any]] | None, said: str,
                  notes: list[dict[str, str]]) -> list[dict[str, str]]:
    """The notes as the values stand after _packed_from_piece (2026-12-10, the Sculptural 100 review: 7927964854 said
    "weights_bound 100/100 variants: 45 x72 title_model, 65 x28" over its 110 g sums): a variant whose set's parts
    were summed (`piece_from` parts_sum) leaves weights_bound / weights_unbound, and the note set_parts_sum says
    "N/M variants <sum> g (<picked_by>)" per sum."""
    sums: dict[tuple[float, str], int] = {}
    summed = set()
    for k, v in enumerate(ov["variants"]):
        parts = ((v.get("package") or {}).get("product_weight_g") or {}).get("parts")   # golf's: a list of clubs
        if isinstance(parts, dict) and parts.get("piece_from") == "parts_sum":
            summed.add(k)
            sums[(parts["piece_g"], str(parts.get("picked_by")))] = sums.get(
                (parts["piece_g"], str(parts.get("picked_by"))), 0) + 1
    if not summed:
        return notes
    n = len(ov["variants"])
    kept = [c for c in notes if c["code"] not in ("weights_bound", "weights_unbound")]
    bound = [c for c in notes if c["code"] in ("weights_bound", "weights_unbound")]
    # none bound ("stated 55, 83 g: none bound to a variant"): the note stays while a variant is not summed
    rebound = [] if not bound else _binding_notes(binding, said, frozenset(summed)) if binding is not None \
        else bound if len(summed) < n else []
    return kept + rebound + [{"code": "set_parts_sum", "detail": ", ".join(
        f"{c}/{n} variants {g:g} g ({how})" for (g, how), c in sums.items())}]


def _split_joined(ov: dict[str, Any], asian: bool = False) -> None:
    """An option joining a colour and a size in every value ("Ivory/085", "화이트_95", "모찌/S") split in two in place:
    the option keeps the rest (the colour), a new option 사이즈 at the end holds the size; each variant's pick split
    the same way (2026-11-22, the men's tops pilot: 20 apparel products were held size_unmapped for it, "splitting the
    value is not built"). Not when another option holds sizes already (two size axes)."""
    got = apparel_sizes.split_joined(ov["options"], asian)    # asian: the owner's adidas letters (2026-11-25)
    if got is None:
        return
    i, parts = got
    if any(apparel_sizes.is_size_name(o.get("name_ko")) for k, o in enumerate(ov["options"]) if k != i):
        return
    option = ov["options"][i]
    by_value = dict(zip([str(v) for v in option["values_ko"]], parts))
    if apparel_sizes.is_size_name(option.get("name_ko")) and len({r for r, _ in parts}) == 1 \
            and parts[0][0] in _SLEEVE_WORDS:
        # one sleeve word before every size of an option named a size, "사이즈: 긴팔55 / 긴팔66" (10968014964,
        # 2026-11-24): the sizes alone, no option of the word (a colour "베이지 S" still gets its own option)
        ov["options"][i] = {**option, "values_ko": list(dict.fromkeys(sz for _, sz in parts))}
        for v in ov["variants"]:
            picked = list(v.get("options_ko") or [])
            if len(picked) > i and picked[i] in by_value:
                picked[i] = by_value[picked[i]][1]
                v["options_ko"] = picked
        return
    # the rest keeps the option's name, or 컬러 when the seller named the joined option a size ("사이즈: 화이트/S",
    # 6334381845, 2026-11-22: the colours went out as "Size 2")
    name = "컬러" if apparel_sizes.is_size_name(option.get("name_ko")) else option.get("name_ko")
    # ... and 기장 (length) when the rest is a trousers' length ("9부 S": 9부 went out under "컬러", 10107163054, 2026-11-24)
    if all(apparel_sizes.length_word(r) for r, _ in parts):
        name = apparel_sizes.LENGTH_NAME
    ov["options"][i] = {**option, "name_ko": name, "values_ko": list(dict.fromkeys(r for r, _ in parts))}
    ov["options"].append({"name_ko": "사이즈", "values_ko": list(dict.fromkeys(sz for _, sz in parts))})
    for v in ov["variants"]:
        picked = list(v.get("options_ko") or [])
        if len(picked) > i and picked[i] in by_value:
            rest, size = by_value[picked[i]]
            picked[i] = rest
            v["options_ko"] = picked + [size]
    if name == apparel_sizes.LENGTH_NAME and len(ov["options"]) > MAX_OPTIONS:
        _fold_length(ov, i)


# Shared title and variant rules for every category (the owner 2026-11-28; research measured on the shop's 5,064
# prepared products: none of them held today, two live products lose a random variant).
# A random design or colour sent ("랜덤발송", "색상랜덤", "디자인 랜덤"): the buyer cannot choose what he gets. A title
# or an option name saying it holds the product (random_design); a variant value saying it is left out (note
# random_variants_left_out), the product held only when every variant says it: Honma D1 5543663553 "캐디백 색상
# 랜덤" beside four named colours, Tinkerbellu 9330242845 "...4구x스탠딩건백(건백 색상랜덤)" six of 13 values. A gift's
# random colour is never read: 증정 / 사은품 / 서비스 / 덤 in the same bracket, in the same clause (between , / + |)
# outside the brackets, or just before the random bracket ("골프공 증정(색상랜덤)", 14 descriptions "클러치백 증정
# (색상랜덤발송)"; the description is not read at all). A bracket is a clause of its own (review 2026-11-28: the whole
# title was read as one clause, and 24 prepared titles carry a gift word with no separator, 13651312197 "[사은품증정]
# 아디다스 ...": "[사은품증정] 골프 장갑 색상랜덤" holds). 덤 only as a word ("덤으로", "덤 증정", "(덤)"): never in 랜덤,
# 덤벨, the brand 스타덤 (5731972465 "카타나 스타덤골프"), 덤플링 (13762640879 "... 덤플링 웨지"), 프리덤, 킹덤. Nor the
# packaging's random colour (_PACKAGING_WORD: 쇼핑백, 포장지, 선물포장, 봉투; 2026-11-30, the rangefinders' review:
# 13076632750's option "색상 (쇼핑백 랜덤 출고)" over two named device colours was held random_design).
_RANDOM_RE = re.compile(r"랜덤|random", re.I)
_RANDOM_GIFT_RE = re.compile(r"증정|사은품|서비스|(?<![가-힣])덤(?:으로|이|을|도)?(?![가-힣])")
_CLAUSE_SEP_RE = re.compile(r"[,/+|]")
_OPENING, _CLOSING = "([{【<", ")]}】>"
# A knock-off's plain words (the brand + 스타일 / 느낌 / st rule is run-level: knock_off_after_brand). 가품 alone is
# no such word (25 descriptions promise "가품일 경우 100% 환불"), nor 풍 (방풍, windproof, in 30 live titles).
_KNOCKOFF_RE = re.compile(r"패러디|레플리카|미러급|정품\s*아님|이미테이션|짝퉁|replica", re.I)
# Engraving or printing to order: never the bare 커스텀 / 주문제작 / 커스텀오더 (a club built or fitted to order: PING
# Prodi G junior 11235349742, Zestaim "커스텀 주문제작 모듀스3" 11325739744, the shaft "SR-커스텀 오더" of 13226428596,
# the owner 2026-11-28), never a 자수 / 레터링 design ("b타입-자수 레터링(블랙)" 5859729036) and never the name-sticker
# text fields (personalization, 111 live products): not read here. A word of personalisation is needed (review
# 2026-11-28): a bare 이니셜 / 각인 / 새김 is a stock letter or a factory logo (an alphabet ball marker "이니셜 A", "로고
# 각인 퍼터 커버", the knit 7362267520 "이니셜로고" and the jacket 11748923863 "이니셜 패턴" in the shop's jobs).
_MADE_TO_ORDER_RE = re.compile(
    r"(?:이름|성함|문구|네임|사진|포토)\s*(?:각인|새김|인쇄|프린팅|자수)|이니셜\s*(?:각인|새김|입력|자수|인쇄|프린팅)"
    r"|(?:원하는|주문|개인|커스텀|맞춤)\s*(?:[가-힣a-z]{1,4}\s*)?(?:각인|새김)"
    r"|(?:각인|새김)\s*[(\[]?\s*(?:서비스|가능|추가|문의|신청|주문|제작|있음|o(?![a-z])|\+)"
    r"|(?:사진|포토)\s*인쇄|레이저\s*마킹"
    # a car's parking number plate, made with the buyer's phone number (2026-12-11, the Home Scents pilot of 30: Allure
    # 12167547213 "주차번호판(선첨)", the plate a paid add-on, the number asked in the delivery message)
    r"|주차\s*번호판", re.I)
# The usual no-engraving values, read out before _MADE_TO_ORDER_RE (review 2026-11-28: "각인(없음)" beside "각인 추가"
# held the whole product): 무각인 (13736756215) / 미각인 / 비각인 / 노각인, 각인 (선택 / 신청 / 여부) 없음 / 안 함 /
# 불가 / 불필요 / 필요없음 / X / NO, 각인없이, 이니셜 없음.
_NO_ENGRAVING_RE = re.compile(
    r"(?:무|미|비|노)\s*(?:각인|이니셜|새김)"
    r"|(?:각인|이니셜|새김)\s*(?:여부|선택|신청|서비스)?\s*[(\[:\-]?\s*"
    r"(?:없|안\s*(?:함|해|하)|불가|불필요|필요\s*없|미|x(?![a-z])|no(?![a-z]))[^)\]\s,/]*[)\]]?", re.I)


def _made_to_order(text: str | None) -> "re.Match[str] | None":
    """The words of `text` that engrave or print to order, its no-engraving values read out first -> the match."""
    return _MADE_TO_ORDER_RE.search(_NO_ENGRAVING_RE.sub(" ", text or ""))


def _segments(clause: str) -> list[tuple[int, int, bool]]:
    """`clause` cut into its outer brackets and the text between them -> [(start, end, bracketed)]; a bracket left
    open runs to the end."""
    out: list[tuple[int, int, bool]] = []
    depth, start = 0, 0
    for i, ch in enumerate(clause):
        if ch in _OPENING:
            if depth == 0:
                if i > start:
                    out.append((start, i, False))
                start = i
            depth += 1
        elif ch in _CLOSING and depth:
            depth -= 1
            if depth == 0:
                out.append((start, i + 1, True))
                start = i + 1
    if start < len(clause):
        out.append((start, len(clause), depth > 0))
    return out


def _random_said(text: str | None) -> str | None:
    """The clause of `text` (between , / + |) that sends a random design or colour, not a gift's -> that clause. The
    gift's words count in the same bracket, in the clause outside its brackets, or just before the random bracket."""
    text = text or ""
    cuts = [c.start() for c in _CLAUSE_SEP_RE.finditer(text)]
    for m in _RANDOM_RE.finditer(text):
        start = max([c + 1 for c in cuts if c < m.start()], default=0)
        end = min([c for c in cuts if c >= m.end()], default=len(text))
        clause = text[start:end]
        segments = _segments(clause)
        k = next(k for k, (a, b, _) in enumerate(segments) if a <= m.start() - start < b)
        a, b, bracketed = segments[k]
        if bracketed:
            before = next((clause[x:y] for x, y, _ in reversed(segments[:k]) if clause[x:y].strip()), "")
            context = clause[a:b] + " " + before
        else:
            context = " ".join(clause[x:y] for x, y, inside in segments if not inside)
        if not _RANDOM_GIFT_RE.search(context) and not re.search(_PACKAGING_WORD, context):
            return clause.strip()           # nor the packaging's: "(쇼핑백 랜덤 출고)" (13076632750, 2026-11-30)
    return None


# A brand followed by 스타일 / 느낌 or a glued st ("말본 스타일 골프모자", "타이틀리스트st 볼캡"): a look-alike sold on the
# brand's name (run-level: needs the brand dictionary and the shop's brands, run_transform). Not a brand of its own
# that goes on so (윈윈스타일 4925277442: a longer brand at the same place wins), not 스타일리시 nor a style number
# ("스타일 no.", "스타일 #3"), not a spaced or a capital ST (Callaway "로그ST 맥스" 6415415160, "[미즈노코리아] ST-MAX
# 230" 11528356176, "(ST)" for steel 11273550521), not a word before 스타일 or 느낌 that is no brand ("블레이드 스타일"
# STIX 13261490700, "탁월한 느낌" 13605472374). The shop had none on 2026-11-28 (914 dictionary + 527 shop brands).
_KNOCKOFF_AFTER_RE = re.compile(r"\s?스타일(?!리|\s*(?:no|넘버|번호|#|\d))|\s?느낌|(?-i:st)(?![A-Za-z0-9-])", re.I)


@functools.lru_cache(maxsize=4096)
def _brand_at(brand: str) -> "re.Pattern[str] | None":
    """Where `brand` stands in a title: a Korean one by brand_fallback's word-start rule, a Latin one by its words (the
    case aside), a glued st allowed after it. Compiled once a run."""
    if re.search(r"[가-힣]", brand):
        return brand_fallback._count_pattern(brand)
    words = re.findall(r"[a-z0-9]+", brand.casefold())
    if not words:
        return None
    return re.compile(r"(?<![a-z0-9])" + r"[\s.\-&']*".join(map(re.escape, words))
                      + r"(?:(?![a-z0-9])|(?=st(?![a-z0-9-])))", re.I)


def knock_off_after_brand(title: str | None, brands: list[str]) -> str | None:
    """The brand + 스타일 / 느낌 / st of `title` ("말본 스타일"), a brand where a word starts (brand_fallback's rule: 핑
    is never read in 핑크), no longer brand starting at the same place -> the words, else None."""
    text = title or ""
    found: list[tuple[int, int, str]] = []
    for b in brands:
        if (pattern := _brand_at(b)) is not None:
            found += [(m.start(), m.end(), b) for m in pattern.finditer(text)]
    for start, end, b in found:
        if any(s == start and e > end for s, e, _ in found):
            continue                                    # 윈윈스타일, not 윈윈 + 스타일
        if m := _KNOCKOFF_AFTER_RE.match(text, end):
            return text[start:m.end()].strip()
    return None


def _every_variant(ov: dict[str, Any], hit: "Callable[[str], Any]") -> bool:
    """Every variant has an option value `hit` says (the product sells nothing else)."""
    return bool(ov["variants"]) and all(any(hit(str(x)) for x in v.get("options_ko") or []) for v in ov["variants"])


def shared_title_rules(ov: dict[str, Any], title: str | None) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """The rules every category keeps (the owner 2026-11-28): a random design, a knock-off's words, engraving or
    printing to order, on the title, the option names (random only) and the variant values; the variants leave `ov`
    in place. -> (held, notes)."""
    held: list[dict[str, str]] = []
    notes: list[dict[str, str]] = []
    values = [str(x) for v in ov["variants"] for x in v.get("options_ko") or []]
    if m := _KNOCKOFF_RE.search(title or "") or next((m for x in values if (m := _KNOCKOFF_RE.search(x))), None):
        held.append({"code": "knock_off", "detail": f"a knock-off's word: {m.group(0)!r}"})
    if said := _random_said(title):
        held.append({"code": "random_design", "detail": f"the title: {said!r}"[:200]})
    elif name := next((str(o.get("name_ko")) for o in ov["options"] if _random_said(str(o.get("name_ko") or ""))), None):
        held.append({"code": "random_design", "detail": f"the option {name!r}"[:200]})
    elif _every_variant(ov, _random_said):
        held.append({"code": "random_design", "detail": f"every variant random: {next(x for x in values if _random_said(x))!r}"[:200]})
    elif gone := _drop_variants(ov, _random_said):
        notes.append({"code": "random_variants_left_out", "detail": gone})
    # a value is read with its option's name too ("각인": 없음 / 추가); the title's engraving offered as a variant beside
    # the plain one ("각인가능 볼마커": 각인(없음) / 각인 추가) is that variant left out, not the product held (#8)
    names: dict[str, list[str]] = {}
    for o in ov["options"]:
        for x in o.get("values_ko") or []:
            names.setdefault(str(x), []).append(str(o.get("name_ko") or ""))

    def engraved(x: str) -> "re.Match[str] | None":
        return _made_to_order(x) or next(filter(None, (_made_to_order(f"{n} {x}") for n in names.get(x, []))), None)

    m = _made_to_order(title)
    if _every_variant(ov, engraved):
        said = f"the title: {m.group(0)!r}" if m else \
            f"every variant made to order: {next(x for x in values if engraved(x))!r}"
        held.append({"code": "made_to_order", "detail": said[:200]})
    elif gone := _drop_variants(ov, engraved):
        notes.append({"code": "made_to_order_left_out", "detail": gone})
    elif m:
        held.append({"code": "made_to_order", "detail": f"the title: {m.group(0)!r}"})
    return held, notes


def _drop_variants(ov: dict[str, Any], rx: "re.Pattern[str] | Callable[[str], Any]" = shoe_sizes.SECONDS_RE) \
        -> str | None:
    """The variants whose option value sells a scratched, display or returned pair beside the sound ones, "스크래치 280"
    (MNX15 5402813627, 2026-11-25: its 280 went out twice), or (`rx` SPIKED_VALUE_RE) a spiked pair beside the
    spikeless one, or (every category, 2026-11-28) a random design or one engraved to order, left out; never every
    variant (_every_variant tells that one). `rx`: a pattern, or a function of the value. -> "N variants: values"."""
    hit = rx.search if isinstance(rx, re.Pattern) else rx
    off = [v for v in ov["variants"] if any(hit(str(x)) for x in v.get("options_ko") or [])]
    if not off or len(off) == len(ov["variants"]):
        return None
    gone = list(dict.fromkeys(str(x) for v in off for x in v.get("options_ko") or [] if hit(str(x))))
    ov["variants"] = [v for v in ov["variants"] if v not in off]
    for k, o in enumerate(ov["options"]):
        left = [x for x in o["values_ko"] if any(len(v["options_ko"]) > k and v["options_ko"][k] == x
                                                 for v in ov["variants"])]
        ov["options"][k] = {**o, "values_ko": left}
    return f"{len(off)} variants: {', '.join(gone)}"[:200]


def character_ip_rules(ov: dict[str, Any], rule: Mapping[str, Any], details: Mapping[str, Any],
                       specs: Mapping[str, Any], images_text: dict[str, Any] | None) \
        -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """A famous third party's character with no license on the page (Character & Novelty Headcovers 50002819,
    2026-12-01, the agent's IP policy on the owner's delegation; the words: listing_title_rules.json `character_ip`,
    read by character_ip.py; TRANSFORM.md "Character IP"). A license anywhere (the title's 정품 / 라이선스 / 공식 / 정식,
    a licensor or licensee in the brand or maker row, the page's 라이선스 / 정식 수입 / 공식 굿즈 / 정품 인증 스티커)
    sells it (note character_licensed). Without one: the title or a spec row naming a character holds the product;
    an option value naming one beside values that name none is left out (note character_ip_variants_left_out), every
    value naming one holds; the description or the images naming one, when no variant was left out for it, hold
    (the page sells what its title does not say). The variants leave `ov` in place. -> (held, notes)."""
    facts = specs.get("facts") or {}
    rows = [f"{r.get('label') or ''} {r.get('value') or ''}" for r in specs.get("specs") or []] + \
        [f"{r.get('label') or ''} {r.get('value') or ''}" for r in (details.get("notice") or {}).get("items") or []]
    texts = [str((details.get("description") or {}).get("text") or "")] + ["\n".join(map(str, img))
                                                                           for img in image_rows(images_text)]
    makers = [str((facts.get(k) or {}).get("value") or "") for k in ("brand", "manufacturer")] + \
        [str(r.get("value") or "") for r in [*(specs.get("specs") or []), *((details.get("notice") or {})
                                                                             .get("items") or [])]
         if re.search(r"브랜드|제조|수입|brand|manufacturer", str(r.get("label") or ""), re.I)]
    values = [str(x) for v in ov["variants"] for x in v.get("options_ko") or []]
    got = character_ip.screen(rule, details.get("name"), values, rows, texts, makers)
    held: list[dict[str, str]] = []
    notes: list[dict[str, str]] = []
    named = got["title"] or got["rows"] or (got["values"] or [None])[0] or got["text"]
    if not named:
        return held, notes
    if got["license"]:
        notes.append({"code": "character_licensed", "detail": f"{named!r}; {got['license']}"[:200]})
    elif got["title"] or got["rows"]:
        where = "the title" if got["title"] else "a spec row"
        held.append({"code": "character_license_unknown", "detail": f"{where} names {named!r}, no license on the "
                     "page"[:200]})
    elif got["values"]:
        hit = set(got["values"]).__contains__
        if _every_variant(ov, hit):
            held.append({"code": "character_license_unknown", "detail": f"every variant names a character "
                         f"({named!r}), no license on the page"[:200]})
        elif gone := _drop_variants(ov, hit):
            notes.append({"code": "character_ip_variants_left_out", "detail": gone})
    else:
        held.append({"code": "character_license_unknown", "detail": f"the description or its images name "
                     f"{named!r}, no license on the page"[:200]})
    return held, notes


def _split_joined_shoes(ov: dict[str, Any]) -> None:
    """A shoe option joining a colour or code and its mm size in every value ("JQ0993 화이트실버 245", "블랙(01001)_250":
    adidas SPW 13103847433, ECCO 9887518096, 2026-11-25, held "two Korean sizes on one US size") split in place: the
    option 컬러 keeps the rest, a new option 사이즈 holds the size; each variant keeps the seller's whole value as
    naver_options_ko and naver_size_ko (the value the owner orders on Naver)."""
    got = shoe_sizes.split_joined(ov["options"])
    if got is None or len(ov["options"]) >= MAX_OPTIONS:
        return
    i, parts = got
    option = ov["options"][i]
    by_value = dict(zip([str(v) for v in option["values_ko"]], parts))
    ov["options"][i] = {**option, "name_ko": "컬러", "values_ko": list(dict.fromkeys(r for r, _ in parts))}
    ov["options"].append({"name_ko": "사이즈", "values_ko": list(dict.fromkeys(sz for _, sz in parts))})
    for v in ov["variants"]:
        own = list(v.get("options_ko") or [])
        if len(own) > i and own[i] in by_value:
            rest, size = by_value[own[i]]
            v["options_ko"] = own[:i] + [rest] + own[i + 1:] + [size]
            v["naver_options_ko"] = v.get("naver_options_ko") or own
            v["naver_size_ko"] = own[i]


def _title_size_shoes(ov: dict[str, Any], title: str, listing_name: str | None) -> str | None:
    """A one-variant pair with no option whose title adds "<colour>, <mm size>" to its listing's name ("풋조이 퀀텀 우먼
    보아 골프화 화이트화이트그레이 97839W, 250" beside "풋조이 퀀텀 우먼 보아 골프화": FootJoy 13262570386, PRO SLX
    12071414928, adidas 11677620543, 2026-11-26, held "no size option"): the colour and the size become its options in
    place, the way title_size gives an apparel member its facts. -> "colour, size", or None (nothing changed)."""
    if ov.get("options") or len(ov.get("variants") or []) != 1 or not listing_name:
        return None
    title, name = str(title or "").strip(), str(listing_name).strip()
    m = re.match(r"^\s(?P<colour>[^,]+),\s*(?P<size>[^,\s]+)$", title[len(name):]) if title.startswith(name) else None
    if not m:
        return None
    colour, size = m.group("colour").strip(), m.group("size")
    if shoe_sizes.mm_span(size) is None or shoe_sizes.mm_span(colour) is not None:
        return None
    ov["options"] = [{"name_ko": "색상", "values_ko": [colour]}, {"name_ko": "사이즈", "values_ko": [size]}]
    ov["variants"][0]["options_ko"] = [colour, size]
    return f"{colour}, {size}"


def _gender_colour_split(ov: dict[str, Any]) -> None:
    """An option of "<남성용|여성용>-<colour><size>" values (Kasco 505840359, 2026-11-25, the owner: "Все рекомендации":
    "남성용-그레이L(100)" .. "여성용-핑크L(77)", held "not read as a size") split in place: the option 컬러 keeps the
    colour, a new option 사이즈 holds the size with its gender ("남성 L(100)"), sized per gender by
    _sizes_by_gender. Each variant keeps the seller's own value as naver_options_ko: the value the owner orders on
    Naver, and the one that held its size as naver_size_ko (sizeKo: never the split "남성 L(100)", a value Naver has
    not; the fixer, 2026-11-25). Not when another option holds sizes already."""
    got = apparel_sizes.gender_colour_split(ov["options"])
    if got is None:
        return
    i, parts = got
    if any(apparel_sizes.is_size_name(o.get("name_ko")) for k, o in enumerate(ov["options"]) if k != i):
        return
    option = ov["options"][i]
    by_value = dict(zip([str(v) for v in option["values_ko"]], parts))
    ov["options"][i] = {**option, "name_ko": "컬러", "values_ko": list(dict.fromkeys(c for c, _ in parts))}
    ov["options"].append({"name_ko": "사이즈", "values_ko": list(dict.fromkeys(sz for _, sz in parts))})
    for v in ov["variants"]:
        own = list(v.get("options_ko") or [])
        if len(own) > i and own[i] in by_value:
            colour, size = by_value[own[i]]
            v["options_ko"] = own[:i] + [colour] + own[i + 1:] + [size]
            v["naver_options_ko"] = v.get("naver_options_ko") or own
            v["naver_size_ko"] = own[i]


_SLEEVE_WORDS = ("긴팔", "반팔", "민소매")
MAX_OPTIONS = 3   # Shopify's limit of options per product (productSet refused 4: 10107163054, 2026-11-24)


def _fold_length(ov: dict[str, Any], i: int) -> None:
    """The length option `i` joined to the option before it (or after it, when first): Shopify takes three options at
    most (2026-11-24, 엔조이핏 10107163054: 스타일 / 기장 / 색상 / 사이즈 refused); "01_일자핏 봄가을" + "9부" ->
    "01_일자핏 봄가을 9부", a bare size's NO_LENGTH adds nothing."""
    j = i - 1 if i > 0 else 1
    for v in ov["variants"]:
        picked = list(v.get("options_ko") or [])
        if len(picked) > max(i, j):
            if picked[i] != apparel_sizes.NO_LENGTH:
                picked[j] = f"{picked[j]} {picked[i]}"
            del picked[i]
            v["options_ko"] = picked
    values = list(dict.fromkeys(v["options_ko"][j if j < i else j - 1] for v in ov["variants"]
                                if len(v.get("options_ko") or []) > (j if j < i else j - 1)))
    ov["options"][j] = {**ov["options"][j], "values_ko": values}
    del ov["options"][i]


_MODEL_NO_RE = re.compile(r"MODEL\s*NO\.?\s*[:：]?\s*([A-Z0-9][A-Z0-9-]{3,})", re.IGNORECASE)
_WOMENS_WORD_RE = re.compile(r"여성|여자|우먼|레이디|women|ladies", re.IGNORECASE)
_NOT_ONLY_WOMENS_RE = re.compile(r"남성|남자|남녀|공용|unisex|\bmen", re.IGNORECASE)
_MODEL_BLOCK_END_RE = re.compile(r"MODEL\s*NO|SIZE|\d\s*/?\s*원", re.IGNORECASE)


def womens_model_sold(variants: list[dict[str, Any]], ocr: list[list[str]]) -> str | None:
    """A model code the description images label women's ("화이트베어 여성용" / name / "MODEL NO : M2-0B053") that a
    variant's option value names ("M2-0B053_아이보리"), or None: a women's model sold inside a men's product (Master
    Bear 5489884876, 2026-11-24: its S went out as the men's waist W28-29). The label is one of the up to 3 rows
    before the MODEL NO row, back to the previous model's price, SIZE or MODEL NO row; a row naming men or unisex too
    is no women's label."""
    values = {re.sub(r"\s+", "", str(x)).upper() for v in variants for x in v.get("options_ko") or []}
    for rows in ocr:
        for i, row in enumerate(rows):
            m = _MODEL_NO_RE.search(row)
            if not m or not any(m.group(1).upper() in v for v in values):
                continue
            label = []
            for prev in reversed(rows[max(0, i - 3):i]):
                if _MODEL_BLOCK_END_RE.search(prev):
                    break
                label.append(prev)
            text = " ".join(label)
            if _WOMENS_WORD_RE.search(text) and not _NOT_ONLY_WOMENS_RE.search(text):
                return m.group(1).upper()
    return None


_TITLE_SIZE_RE = re.compile(r"^(?P<base>.+)\s(?P<colour>[^,]+),\s*(?P<size>[^,\s]+)$")


def title_size(ov: dict[str, Any], title: str, listing_name: str | None, model_name: str | None) \
        -> tuple[str, str] | None:
    """(colour, size) a one-variant product's title adds to its listing's name, "... 가디건 블랙, 105" beside the
    listing's "... 가디건": a Naver group product's member, its size in the title alone (베러투데이 13004790971,
    2026-11-24: held "no size option, the chart lists 95, 100, 105, 110"); None unless there is no option and no
    size fact, the listing's name is the title's base exactly, the size has a chest or a women's number (a letter
    alone is not taken: Nike 13660201494's chart is not paired) and the colour is no size. A model name ending in
    another size (12994831966: 95, the title 110) leaves it unread."""
    if ov.get("options") or len(ov.get("variants") or []) != 1 or not listing_name \
            or any(apparel_sizes.is_size_name(f.get("label_ko")) for f in ov.get("facts") or []):
        return None
    m = _TITLE_SIZE_RE.match(str(title or "").strip())
    if not m or m.group("base").strip() != str(listing_name).strip():
        return None
    label = apparel_sizes.parse_label(m.group("size"))
    if not label or label.free or not (label.chest or label.women) or apparel_sizes.parse_label(m.group("colour")):
        return None
    last = str(model_name or "").split()[-1:] or [""]
    if apparel_sizes.parse_label(last[0]) and last[0] != m.group("size"):
        return None
    return m.group("colour").strip(), m.group("size")


OWNER_GENDERS = {"men": "mens", "women": "womens"}
OWNER_SIZE_FIELDS = ("gender", "read_as", "same_as", "size")


def owner_size_facts(ov: dict[str, Any], size: str, title: str, listing_name: str | None) \
        -> list[dict[str, str]] | None:
    """The facts of the one size the owner says a product sells, where the page's fields disagree (<shop>/
    variants_by_owner.json "sizes": {"size": ...}, the owner 2026-11-25: 베러투데이 12994831966 sells the title's 110,
    its 모델명 ends 95; Nike 13660201494 the title's S, a letter title_size never takes): 사이즈 = the owner's size,
    and 색상 = the title's colour when the title is the listing's name plus "colour, size" with that size (title_size's
    shape, its guards yielding to the owner). None (unused) unless no option, one variant and no size fact."""
    if ov.get("options") or len(ov.get("variants") or []) != 1 \
            or any(apparel_sizes.is_size_name(f.get("label_ko")) for f in ov.get("facts") or []):
        return None
    facts = []
    m = _TITLE_SIZE_RE.match(str(title or "").strip())
    if m and listing_name and m.group("base").strip() == str(listing_name).strip() \
            and _tidy(m.group("size")) == _tidy(size) and not apparel_sizes.parse_label(m.group("colour")):
        facts.append({"label_ko": "색상", "value_ko": m.group("colour").strip()})
    return facts + [{"label_ko": "사이즈", "value_ko": size}]


def _owner_reading(ov: dict[str, Any], facts: list[dict[str, Any]], owner: Mapping[str, Any], profile: str,
                   said: list[str], unused: list[str]) -> tuple[dict[str, str], dict[str, str], list[dict[str, Any]]]:
    """The owner's word on how one product's size values read (<shop>/variants_by_owner.json "sizes", 2026-11-25):
    read_as {seller value: label}: the US size computed as if the seller had written the label, the seller's value kept
    as the Naver value the owner orders (WAAC 11814351207: 2 / 3 / 4 = S(90) / M(95) / L(100); Nike 13660201494's S
    sold as XS); same_as {value: another value of the size option}: one size written two ways, merged into the other,
    each variant keeping its own Naver value (아크나인 7496732129: the winter type's bare S..XL under the 간절기 type's
    S(25~26인치)..XL(31~32인치), the owner's option A), never where one choice of the other options sells both. A key
    the product does not show, a label another value already is: unused. -> (read_as, same_as applied, the options
    resolve reads)."""
    if not owner.get("read_as") and not owner.get("same_as"):
        return {}, {}, ov["options"]
    with apparel_sizes.waist_labels(apparel_sizes.waist_read(apparel_sizes.grids()["profiles"][profile])):
        i = apparel_sizes.size_option(ov["options"])      # as resolve finds it ("S(25~26인치)" a waist label)
    values = [str(v) for v in ov["options"][i]["values_ko"]] if i is not None else []
    shown = values + [str(f.get("value_ko")) for f in facts]
    labels = [str(x) for x in (owner.get("read_as") or {}).values()]
    read_as: dict[str, str] = {}
    for k, label in (owner.get("read_as") or {}).items():
        k, label = str(k), str(label)
        if k not in shown:
            unused.append(f"read_as {k}: not a size value of the product")
        elif label in shown or labels.count(label) > 1:
            unused.append(f"read_as {k}: {label} {'is a value already' if label in shown else 'twice'}")
        else:
            read_as[k] = label
            said.append(f"read_as {k} = {label}")
    same_as: dict[str, str] = {}
    for k, kept in (owner.get("same_as") or {}).items():
        k, kept = str(k), str(kept)
        groups: dict[tuple[str, ...], set[str]] = {}       # the size values sold under one choice of the others
        for v in ov["variants"]:
            picked = [str(x) for x in v.get("options_ko") or []]
            if i is not None and len(picked) > i:
                groups.setdefault(tuple(picked[:i] + picked[i + 1:]), set()).add(picked[i])
        if k not in values or kept not in values or k == kept or kept in (owner.get("same_as") or {}):
            unused.append(f"same_as {k}: {kept} (not two size values of the product)")
        elif any({k, kept} <= g for g in groups.values()):
            unused.append(f"same_as {k}: sold beside {kept} under one choice of the other options")
        else:
            same_as[k] = kept
            said.append(f"same_as {k} = {kept}")
    options = ov["options"]
    if i is not None and (read_as or same_as):
        options = [dict(o) for o in ov["options"]]
        options[i] = {**options[i], "values_ko": [read_as.get(v, v) for v in values if v not in same_as]}
    return read_as, same_as, options


def size_profile(cat: CategoryRules, gender: str | None) -> str:
    """The size profile of a product by the gender it states: men's tops (2026-11-21), unisex or mixed trousers sized
    as men's (Golf Pants, 2026-11-23), else the category's."""
    if cat.sizes_mens and gender == "mens":
        return cat.sizes_mens
    if cat.sizes_unisex and gender in ("unisex", "mixed"):
        return cat.sizes_unisex
    return str(cat.sizes)


def _sizes(ov: dict[str, Any], profile: str, text: str | None, ocr: list[list[str]], brand: str | None,
           title: str, owner: Mapping[str, Any] | None = None, owner_said: list[str] | None = None,
           owner_unused: list[str] | None = None) -> dict[str, Any]:
    """apparel_sizes.resolve on the product; the size option rewritten in place: one Korean size written twice
    ("M (66)", "M(66)": 11107936517) made one value (its rows merged: the buyable row kept; two prices hold the
    product), the values in size order. A size the transform kept as a fact (one value, "사이즈: FREE(44-66반)",
    5891366586) is resolved too: product.sizes.fact {ko, us} (2026-11-19 review: it reached the store in Korean).
    `owner`: the owner's read_as / same_as of this product (_owner_reading, 2026-11-25; what was applied appended to
    `owner_said`, what the product does not show to `owner_unused`): a value read as the owner's label keeps its own ko and
    carries "read_as"."""
    texts = (text or "").splitlines() + [r for rows in ocr for r in rows]
    with apparel_sizes.waist_labels(apparel_sizes.waist_read(apparel_sizes.grids()["profiles"][profile])):
        lettered = apparel_sizes.number_letter_split(ov["options"])
        _split_joined(ov, apparel_sizes.asian_letter_row(profile, brand, title))
    facts = [f for f in ov.get("facts") or [] if apparel_sizes.is_size_name(f.get("label_ko"))]
    joined = [f for f in ov.get("facts") or [] if f not in facts and apparel_sizes.joined_value(f.get("value_ko"))]
    # one variant whose one value joins a colour and a numbered size ("선택하기: Dark Navy/090", halfclub, 2026-11-24)
    # states its size: the chart's several sizes are then no unknown size (below)
    split = apparel_sizes.single_joined(joined[0].get("value_ko"), apparel_sizes.order_pairs(texts)) \
        if len(joined) == 1 and len(ov["variants"]) == 1 and not facts else None
    # the owner's reading of this product's values (variants_by_owner.json "sizes", 2026-11-25)
    read_as, same_as, options = _owner_reading(ov, facts, owner or {}, profile,
                                               owner_said if owner_said is not None else [],
                                               owner_unused if owner_unused is not None else [])
    seen_as = {**read_as, **same_as}
    out = apparel_sizes.resolve(options, texts, brand, title, profile, has_fact=bool(facts or split),
                                combos=[[seen_as.get(str(x), x) for x in v.get("options_ko") or []]
                                        for v in ov["variants"]])
    back = {label: k for k, label in read_as.items()}
    for v in out["values"]:                         # the seller's value again, the owner's label beside it
        if v["ko"] in back:
            v["read_as"], v["ko"] = v["ko"], back[v["ko"]]
    out["merged"] = {back.get(a, a): back.get(b, b) for a, b in out["merged"].items()}
    if out["held"]:
        return out
    if same_as and out["option"] is not None:      # the owner's one size written two ways: merged into the other
        for k, mate in same_as.items():
            out["merged"][k] = out["merged"].get(mate, mate)
    if lettered:
        # "오프화이트 85 XS": the number sizes it, the seller's letter must agree (10940191023, 2026-11-24)
        said = {num: letter for _, num, letter in lettered[1]}
        for v in out["values"]:
            if v["ko"] in said and v.get("letter") != said[v["ko"]]:
                out["held"] = f"{v['ko']!r}: the seller's letter {said[v['ko']]} disagrees with {v.get('letter')}"
                return out
    with apparel_sizes.waist_labels(apparel_sizes.waist_read(apparel_sizes.grids()["profiles"][profile])):
        second = apparel_sizes.split_joined(ov["options"])
        sized = second is not None and all((lab := apparel_sizes.parse_label(sz)) and not lab.free
                                           for _, sz in second[1]) \
            and not all(apparel_sizes.length_word(str(x))                       # "기장30" is a length (9918112671)
                        for x in ov["options"][second[0]].get("values_ko") or [])
    if out["option"] is not None and second is not None and second[0] != out["option"] and sized:
        # a second option joining a colour and a size after the split: two garments a variant, a set of two ("1+1":
        # 선택1 "크림M", 선택2 "베이지M", 내추럴모드 10821435743, 2026-11-24, went out as one pair, sizes unmapped);
        # a season code is no size ("S/S베이지", "F/W블랙(기모)": Volvik 10322266021 stays)
        out["held"] = (f"{ov['options'][second[0]].get('name_ko')!r}: a second colour and size "
                       f"({ov['options'][second[0]]['values_ko'][0]!r} ...): a set of two (1+1)")
        return out
    if out["option"] is None and not facts and joined:  # one value "선택하기: Black/090" (Hazzys 13684467368, 2026-11-20):
        # one variant whose one value joins a colour and a numbered size, "선택하기: Dark Navy/090" (halfclub's one
        # combination listings 12487907002, 13291281940, 13684467368, 2026-11-24): the size word is the fact's size;
        # a letter alone ("CW4742 화이트 L", adidas 5152708008) or several variants still hold
        one = apparel_sizes.resolve([{"name_ko": "사이즈", "values_ko": [split[1]]}], texts, brand, title, profile) \
            if split else None
        if one is None or one["held"] or not one["values"]:
            out["held"] = (f"{joined[0].get('label_ko')!r}: colour and size in one value "    # the Korean size would
                           f"({joined[0].get('value_ko')!r})")                     # reach the store as "Select"
            return out
        assert split is not None
        out["fact"] = {"label_ko": joined[0]["label_ko"], "ko": split[1], "us": one["values"][0]["us"]}
        out["chart"] = out["chart"] or one["chart"]
        out["brand_row"] = out.get("brand_row") or one.get("brand_row")     # adidas' Asian letter row (2026-11-25)
        return out
    if out["option"] is None and facts:
        value = str(facts[0]["value_ko"])
        # one size fact of a colour and the free word in brackets, "컬러/사이즈: 블랙(free)" (11492588480, 2026-11-24):
        # the free word is the size, the fact keeps the seller's value
        free = re.match(r"^[가-힣]+\s*[(（]\s*(FREE|F|프리)\s*[)）]$", value, re.I)
        one = apparel_sizes.resolve([{"name_ko": facts[0]["label_ko"], "values_ko": [
            read_as.get(value) or (free.group(1) if free else value)]}], texts, brand, title, profile)
        if one["held"] or not one["values"]:
            out["held"] = one["held"] or f"{facts[0]['value_ko']!r}: not read as a size"
            return out
        out["fact"] = {"label_ko": facts[0]["label_ko"], "ko": facts[0]["value_ko"], "us": one["values"][0]["us"]}
        if value in read_as:                        # the owner's label (13660201494's S read as XS, 2026-11-25)
            out["fact"]["read_as"] = read_as[value]
        out["chart"] = out["chart"] or one["chart"]
        return out
    i = out["option"]
    if i is None:
        return out
    merged, order = out["merged"], [v["ko"] for v in out["values"]]
    option = ov["options"][i]
    ov["options"][i] = {**option, "values_ko": order}
    rows: dict[tuple[str, ...], dict[str, Any]] = {}
    for v in ov["variants"]:
        own = list(v.get("options_ko") or [])
        picked = list(own)
        if len(picked) > i:
            picked[i] = merged.get(picked[i], picked[i])
        combo = tuple(picked)
        kept = rows.get(combo)
        # the variant's own Naver values stay with it (2026-11-25, the re-review: 7864006253, 9037071653, 5979440160
        # ordered a merged spelling their colour never sells): the owner orders naver_options_ko, the store shows picked
        # ... and a value split before (_gender_colour_split) keeps the seller's whole one
        native = {"naver_options_ko": v.get("naver_options_ko") or own} if own != picked else {}
        if kept is None:
            rows[combo] = {**v, "options_ko": picked, **native}
            continue
        if kept.get("price_krw") != v.get("price_krw"):
            out["held"] = (f"{'/'.join(combo)} written twice at two prices ({kept.get('price_krw')}, "
                           f"{v.get('price_krw')} KRW)")
            return out
        if v.get("available") and not kept.get("available"):     # the buyable row is the one to order
            rows[combo] = {**v, "options_ko": picked, **native}
    ov["variants"] = list(rows.values())
    return out


_BOTH_GENDERS_RE = (re.compile(r"여성|여자"), re.compile(r"남성|남자"))


def _drop_both_genders(ov: dict[str, Any], rows: list[dict[str, Any]], title: str, query: str | None) -> str | None:
    """A variant whose option value names both genders, "남성용 XXL (여성용 88)", left out of a product whose 성별 row and
    title state one gender (Pinkpang women's rain coat 5691897960, 2026-11-25: the one value made the product unisex,
    sized on the men's tops; to a US man "XL (US 16)" reads as a men's XL, the seller fits it to a chest of 100): the
    stated gender's sizes sold. -> "N variants: values" or None (in place: its values gone from the options, an option
    left with one value a fact). Never every variant, never a product the row or the title calls unisex or mixed."""
    both = [v for v in ov["variants"] if any(all(rx.search(str(x)) for rx in _BOTH_GENDERS_RE)
                                             for x in v.get("options_ko") or [])]
    if not both or len(both) == len(ov["variants"]):
        return None
    evidence = (attributes.extract([], rows, title, query).get("gender") or {}).get("evidence") or []
    row = {e["value"] for e in evidence if str(e.get("source", "")).startswith("row:")}
    said = {e["value"] for e in evidence if e.get("source") == "title"}
    if len(row) != 1 or row != said or not row <= {"womens", "mens"}:
        return None
    gone = [x for v in both for x in v.get("options_ko") or [] if all(rx.search(str(x)) for rx in _BOTH_GENDERS_RE)]
    ov["variants"] = [v for v in ov["variants"] if v not in both]
    for k in range(len(ov["options"]) - 1, -1, -1):
        left = [x for x in ov["options"][k]["values_ko"] if any(len(v["options_ko"]) > k and v["options_ko"][k] == x
                                                                 for v in ov["variants"])]
        if len(left) > 1:
            ov["options"][k] = {**ov["options"][k], "values_ko": left}
            continue
        ov["facts"] = list(ov.get("facts") or []) + [{"label_ko": _axis_name(_tidy(ov["options"][k]["name_ko"])),
                                                       "value_ko": left[0]}] if left else ov.get("facts")
        del ov["options"][k]
        for v in ov["variants"]:
            v["options_ko"] = [x for j, x in enumerate(v["options_ko"]) if j != k]
    return f"{len(both)} variants: {', '.join(dict.fromkeys(gone))}"


_VALUE_GENDER_RE = re.compile(r"^\s*(?:(?P<w>여성|여자|여)|(?P<m>남성|남자|남))(?:용)?\s*[_\-:]?\s*(?=[0-9SMLX(])", re.I)
GENDER_PREFIX = {"womens": "Women's ", "mens": "Men's "}


def _value_genders(ov: dict[str, Any], i: int, variant_gender: Mapping[str, str]) -> dict[str, str] | None:
    """{size value: womens | mens} when every value of the size option belongs to one gender: by its own prefix
    ("여성 55(M)", "남성(100)"), else by the gender of every variant that carries it; None when a value has none, two,
    or another (unisex), or when the values are not of both genders."""
    out: dict[str, str] = {}
    for value in ov["options"][i]["values_ko"]:
        m = _VALUE_GENDER_RE.match(str(value))
        if m:
            out[value] = "womens" if m.group("w") else "mens"
            continue
        said = {variant_gender.get(v["sku"]) for v in ov["variants"]
                if len(v.get("options_ko") or []) > i and v["options_ko"][i] == value}
        if len(said) != 1 or not said <= {"womens", "mens"}:
            return None
        out[value] = str(said.pop())
    return out if set(out.values()) == {"womens", "mens"} else None


def _gender_kinds(charts: list[Mapping[str, Any]]) -> dict[str, Any]:
    """The two genders' chart marks per field ("flat" laid flat, "circ" round, None no word) as one: the same mark
    kept, any disagreement "mixed", None included (2026-11-25, the correctness review: women's None with a round 92
    cm beside men's "flat" 53 made both flat, the women's chest doubled to 72.5 in; chart_html reads "mixed" by the
    number, as it reads None)."""
    out: dict[str, Any] = {}
    for kinds in charts:
        for field_, kind in kinds.items():
            out[field_] = kind if field_ not in out or out[field_] == kind else "mixed"
    return out


_GENDER_HEAD_RE = re.compile(r"^\s*[\[<(]?\s*(?:(?P<w>여성|여자)|(?P<m>남성|남자))\s*용?\s*(?:상세\s*)?(?:사이즈|size)?\s*"
                             r"(?:\(\s*cm\s*\))?\s*[\]>)]?\s*$", re.I)


def _gender_tables(text: str | None, ocr: list[list[str]]) -> dict[str, list[str]]:
    """{womens | mens: the lines under that gender's heading}: a line that is only a gender and maybe 사이즈 ("여성",
    "남성용", "여성용 상세 사이즈") starts the gender's table, up to the next such heading or the end of its block (the
    description text, or one image's OCR rows); lines before a block's first heading are no gender's (2026-11-25,
    8325761055: one image holds "남성용 / 95 / 100 / 105 / 110 ... 가슴둘레 / 125 ..." then "여성용 / 85 / 90 / 95 ...
    가슴둘레 / 103 / 108 / 113")."""
    out: dict[str, list[str]] = {}
    for block in [(text or "").splitlines()] + [list(rows) for rows in ocr]:
        gender = None
        for line in block:
            m = _GENDER_HEAD_RE.match(str(line))
            if m:
                gender = "womens" if m.group("w") else "mens"
                out.setdefault(gender, [])
                continue
            if gender:
                out[gender].append(str(line))
    return out


def _sizes_by_gender(ov: dict[str, Any], cat: CategoryRules, variant_gender: Mapping[str, str], text: str | None,
                     ocr: list[list[str]], brand: str | None, title: str) -> dict[str, Any] | None:
    """A mixed product's sizes per gender (2026-11-25, the size_unmapped review: Hallo 7266270685 sells 여성용 55 / 66 / 77
    beside 남성용 100 / 105 / 110, all sized as women's tops, so 77 and 100 were both L (US 12-14)): when every value of
    the size option belongs to one gender (_value_genders), the women's values are resolved on cat.sizes and the men's
    on cat.sizes_mens; the US labels say whose ("Women's S (US 4-6)", "Men's M"), each value keeps its gender and
    profile (apparel_sizes.chart_html reads them). None when the rule does not apply (no size option, one size only,
    one profile for both). A hold (detail in "held") when it applies but cannot size: a value of both genders or
    unisex, a joined option, one gender's values held, a category with no men's profile (2026-11-25, the Fable review: such a product is never sized on
    one gender's profile; prepare holds it where a mixed product would take the women's profile).
    The chart rows (2026-11-25, the correctness review: 8325761055's Women's M took the men's 95 row, chest 125 cm):
    each gender's only from its own table (_gender_tables), the values read again on that table alone and agreeing;
    tables that cannot be told apart: no chart ("chart_left_out")."""
    if not cat.sizes or cat.sizes == cat.sizes_mens:
        return None
    i = apparel_sizes.size_option(ov["options"])
    if i is None or all((lab := apparel_sizes.parse_label(str(v))) and lab.free for v in ov["options"][i]["values_ko"]):
        return None                                 # one size: no gender's grid in it
    held: dict[str, Any] = {"version": apparel_sizes.VERSION, "profile": str(cat.sizes), "option": i, "values": [],
                            "merged": {}, "brand_row": None, "chart": None}
    if not cat.sizes_mens:                          # windbreakers, cardigans: the women's profile only
        return {**held, "held": "a mixed product in a category with no men's size profile: the men's sizes unread"}
    if apparel_sizes.split_joined(ov["options"]) is not None:
        return {**held, "held": "a mixed product: its sizes joined with another option, whose they are unread"}
    genders = _value_genders(ov, i, variant_gender)
    if genders is None:
        return {**held, "held": "a mixed product whose size values are not each one gender's (a size of both or "
                                "unisex): men's or women's sizes cannot be told"}
    tables = _gender_tables(text, ocr)
    parts: dict[str, Any] = {}
    kept: list[dict[str, Any]] = []
    order: list[str] = []
    left_out = []
    for gender, profile in (("womens", str(cat.sizes)), ("mens", str(cat.sizes_mens))):
        values = [v for v in ov["options"][i]["values_ko"] if genders[v] == gender]
        sub = {**ov, "options": [{**o, "values_ko": values} if k == i else dict(o) for k, o in enumerate(ov["options"])],
               "variants": [dict(v) for v in ov["variants"] if v["options_ko"][i] in values]}
        own = copy.deepcopy(sub)
        got = _sizes(sub, profile, text, ocr, brand, title)
        if got["held"] or got.get("option") != i:
            return {**got, "held": f"{GENDER_PREFIX[gender].strip()} sizes: {got['held'] or 'no size option'}"}
        if any(v["us"] == "One Size" for v in got["values"]):
            return {**got, "held": f"{GENDER_PREFIX[gender].strip()} sizes: One Size beside sized values"}
        if got.get("chart_left_out"):
            left_out.append(f"{GENDER_PREFIX[gender].strip()}: {got.pop('chart_left_out')}")
        elif (got.get("chart") or {}).get("rows"):  # the rows again from this gender's own table, or none
            mine = _sizes(own, profile, None, [tables[gender]], brand, title) if gender in tables else None
            same = mine is not None and not mine["held"] and not mine.get("chart_left_out") \
                and [(v["ko"], v["us"]) for v in mine["values"]] == [(v["ko"], v["us"]) for v in got["values"]]
            got = {**got, "chart": mine.get("chart") if mine is not None and same else None}
            if not same:
                left_out.append(f"{GENDER_PREFIX[gender].strip()} chart rows not told apart from the other "
                                f"gender's table")
        parts[gender] = got
        kept += sub["variants"]
        order += sub["options"][i]["values_ko"]
    women, men = parts["womens"], parts["mens"]
    values = [{**v, "us": GENDER_PREFIX[g] + v["us"], "gender": g, "profile": parts[g]["profile"]}
              for g in ("womens", "mens") for v in parts[g]["values"]]
    rows = [{**r, "us": GENDER_PREFIX[g] + r["us"]} for g in ("womens", "mens")
            for r in ((parts[g].get("chart") or {}).get("rows") or [])]
    kinds = _gender_kinds([(parts[g].get("chart") or {}).get("kinds") or {} for g in ("womens", "mens")
                           if (parts[g].get("chart") or {}).get("rows")])
    ov["options"][i] = {**ov["options"][i], "values_ko": order}
    position = {v["sku"]: n for n, v in enumerate(ov["variants"])}
    ov["variants"] = sorted(kept, key=lambda v: position.get(v["sku"], 0))
    out = {**women, "values": values, "merged": {**women["merged"], **men["merged"]},
           "profiles": {"womens": women["profile"], "mens": men["profile"]},
           "chart": {"kinds": kinds, "rows": rows} if rows else None,
           "brand_row": women.get("brand_row") or men.get("brand_row")}
    if left_out:
        out["chart_left_out"] = "; ".join(left_out)
    if women.get("chart_conflicts") or men.get("chart_conflicts"):
        out["chart_conflicts"] = list(women.get("chart_conflicts") or []) + list(men.get("chart_conflicts") or [])
    return out


# a 브랜드 row 헤드 / HEAD is the brand only when the title names HEAD itself, not 헤드 of 헤드커버 (2026-12-02, the
# character headcovers' 30: two 4golf covers, 13675255720 and 13655732752, 브랜드 헤드 "(자체제작 상품)", maker
# 피앤피코리아; the row made 헤드 a shop brand, then the brand of covers and clubs by their titles and images)
_HEAD_ROW = re.compile(r"(?i)^\s*(?:헤드|head)\s*(?:\(.*\))?\s*$")   # "헤드(자체제작 상품)"
_HEAD_NAMED = re.compile(r"(?i)(?<![가-힣a-z])(?:헤드|head)(?![가-힣a-z])(?!\s*-?\s*(?:커버|카바|커바|덮개|cover))")


def prepare(collected: CollectedLine, rules: ShopRules, run: str, line_no: int,
            images_text: dict[str, Any] | None = None,
            owner_variants: Mapping[str, list[str]] | None = None,
            owner_sizes: Mapping[str, Any] | None = None) -> Prepared:
    """One collected line -> a prepared product (ready or held). `owner_variants`: the owner's variants to leave out
    of this product ({option name or index: [values]}, <shop>/variants_by_owner.json read by run_transform, 2026-11-25;
    in the prepare cache's signature): notes variants_left_out_by_owner / variants_by_owner_unused. `owner_sizes`: the
    same entry's "sizes" block, the owner's word on how this one product is sized (gender, read_as, same_as, size;
    2026-11-25, in the signature too): notes sizes_by_owner (what was applied) / sizes_by_owner_unused."""
    key = collected["key"]
    line = decode_line(collected)                  # "u2013" written out by the seller: the character (2026-11-15)
    details, specs = line.get("details"), line.get("specs")
    held: list[dict[str, str]] = []
    notes: list[dict[str, str]] = []
    source: PreparedSource = {"run": run, "line": line_no, "link": (details or {}).get("link"),
              "channel_no": key.split(":")[2], "product_id": key.split(":")[3],
              "category_id": ((specs or {}).get("category") or {}).get("id")}
    if (section := (collected.get("listing") or {}).get("section")):   # 2026-12-06: the tab's section (placement)
        source["section"] = str(section)
    if not details or not specs or specs.get("options") is None:
        return {"format": FORMAT, "key": key, "shop": rules.shop.value, "status": "held",
                "held": [{"code": "collect_incomplete", "detail": "no details / specs / options answer"}],
                "notes": notes, "source": source, "product": {}, "texts": []}
    category = specs.get("category") or {}
    cat = rules.category(category.get("id"), category.get("name"))
    # a title's "[4+1]" the images call an order event: one unit is one piece (order_event, 2026-12-11)
    if (event := order_event(details.get("name") or "", [r for rows in image_rows(
            images_text if current(images_text, line) else None) for r in rows]
            + ((details.get("description") or {}).get("text") or "").splitlines())):
        details, line = copy.copy(details), copy.copy(line)
        details["name"] = event[0]
        line["details"] = details
        notes.append({"code": "order_event", "detail": f"not a pack: {event[1]}"[:200]})
    # the typed description and the description images' text: a contents line naming a seller's set (_measures_kind)
    contents_text = "\n".join([(details.get("description") or {}).get("text") or ""]
                              + [r for rows in image_rows(images_text if current(images_text, line) else None)
                                 for r in rows])
    contents_kind = "seller_set" if cat.kind_attribute and _contents_candles(contents_text) else None
    ov = options_and_variants(line, rules, key, cat, owner_drop=owner_variants, contents_kind=contents_kind)
    if (ov.get("by_owner") or {}).get("left_out"):
        notes.append({"code": "variants_left_out_by_owner", "detail": ov["by_owner"]["left_out"][:300]})
    if (ov.get("by_owner") or {}).get("unused"):
        notes.append({"code": "variants_by_owner_unused", "detail": ov["by_owner"]["unused"][:300]})
    if cat.sizes and cat.sizes_mens:
        # a women's model a men's product sells (womens_model_sold): its rows left out before the variant cap, the
        # men's sold (Master Bear 5489884876, 2026-11-25: its S / M / L were the women's model M2-0B053's only);
        # never half the rows or more, never a product that is not men's
        code = womens_model_sold(ov["variants"], image_rows(images_text if current(images_text, line) else None))
        own = (attributes.extract([(v["sku"], list(v.get("options_ko") or [])) for v in ov["variants"]],
                                  specs.get("specs") or [], details.get("name"),
                                  (line.get("listing") or {}).get("query")).get("gender") or {}).get("value")
        if code and own == "mens" and (trial := options_and_variants(line, rules, key, cat, leave_out_model=code,
                                                                     owner_drop=owner_variants)) \
                .get("model_left_out"):
            ov = trial
            notes.append({"code": "womens_model_left_out", "detail": trial["model_left_out"]})
    held += ov["held"]
    if ov.get("left_out"):                          # a garment the section does not sell, left out (2026-11-25)
        notes.append({"code": "off_section_variants_left_out", "detail": ov["left_out"]})
    if cat.variant_screen or cat.variant_drop:      # a variant the section does not sell (2026-11-21, the tops pilot);
        # a drop code holds only when every variant had the word (nothing was left out, 2026-11-25)
        codes = cat.variant_screen + cat.variant_drop
        screen = [r for r in listing_filter.title_rules(str(category.get("id"))) if r.get("code") in codes]
        off = next((v for v in (str(x) for var in ov["variants"] for x in var.get("options_ko") or [])
                    if listing_filter.title_rule(v, [{k: r[k] for k in r if k != "requires"} for r in screen])), None)
        if off:
            held.append({"code": "off_section_variant", "detail": f"a variant the section does not sell: {off!r}"})
    shared_held, shared_notes = shared_title_rules(ov, details.get("name"))   # every category (2026-11-28)
    held += shared_held
    notes += shared_notes
    folded = fold_free_options(ov, ov["fold_rungs"]) if ov.get("fold_rungs") else []   # a home scent (2026-12-11)
    for field in folded:
        notes.append({"code": "axis_folded_to_text", "detail": f"{field['label_ko']}: {field['placeholder_ko']}"[:200]})
    fold_cap = min(int(ov.get("fold_cap") or SHOPIFY_MAX_VARIANTS), SHOPIFY_MAX_VARIANTS) if not folded \
        else SHOPIFY_MAX_VARIANTS                   # nothing folded: the cap options_and_variants left off
    if ov.get("fold_rungs") and len(ov["variants"]) > fold_cap:   # still too many: the shop's cap, every value kept
        notes.append({"code": "variants_capped", "detail": f"{len(ov['variants'])} -> {fold_cap}"})
        ov["variants"] = _capped_variants(ov["variants"], fold_cap, rules.cap_every_value)
    if cat.character_ip and (ip_rule := character_ip.rule_of(category.get("id"))):   # 50002819 (2026-12-01)
        ip_held, ip_notes = character_ip_rules(ov, ip_rule, details, specs, images_text if current(images_text, line)
                                               else None)
        held += ip_held
        notes += ip_notes
    simple_facts, simple_left = simple_choices(specs)
    sold_as_options = set(ov.get("free_choices") or [])    # CategoryRules.free_choices: the buyer's options now
    simple_left = [g for g in simple_left if g not in sold_as_options]
    ov["facts"] = ov["facts"] + simple_facts
    if simple_left:                                 # chosen at the order, not a variant: the operator decides
        notes.append({"code": "simple_options_left_out", "detail": ", ".join(simple_left)})
        sized = [g for g in simple_left if apparel_sizes.is_size_name(g) or _sized_group(specs, g)]
        if cat.sizes and sized:                     # apparel (2026-11-21, the long-sleeve tops pilot: PUMPING
            # 7512705748 went out as one variant, its sizes SIMPLE choices); a colour chosen so stays a note
            held.append({"code": "size_unmapped", "detail": f"sizes chosen at the order, not variants: {', '.join(sized)}"})
    if cat.sizes and (two := _drop_both_genders(ov, specs.get("specs") or [], details.get("name"),
                                                (line.get("listing") or {}).get("query"))):
        notes.append({"code": "both_genders_variant_left_out", "detail": two})
    # neutral attributes (the seller's gender, ...) with their evidence; the shop's sections are decided at the
    # last stage before Shopify from them (placement.py, the owner 2026-11-08), never here
    stated = attributes.extract([(v["sku"], list(v.get("options_ko") or [])) for v in ov["variants"]],
                                specs.get("specs") or [], details.get("name"),
                                (line.get("listing") or {}).get("query"),
                                title_unisex_over_row=str(category.get("id")) in _UNISEX_TITLE_OVER_ROW)
    if cat.kind_attribute and (kind := _measures_kind(str(category.get("id")), details.get("name"),
                                                      specs.get("specs") or [],
                                                      [" ".join(v.get("options_ko") or []) for v in ov["variants"]],
                                                      contents_text)):
        stated["kind"] = kind
    if details["pricing"].get("discounted_price") is None:
        held.append({"code": "price_unknown", "detail": "no product price"})
    facts = specs.get("facts") or {}
    brand = facts.get("brand") or {}
    raw_maker = str((facts.get("manufacturer") or {}).get("value") or "")
    shop = details.get("store")
    own_row = None
    if str(brand.get("value") or "").strip() not in NOT_A_BRAND \
            and brand_fallback.resellers_own(str(brand.get("value") or ""), raw_maker, shop):
        own_row = str(brand.get("value"))
    if str(brand.get("value") or "").strip() in NOT_A_BRAND or own_row \
            or _HEAD_ROW.match(str(brand.get("value") or "")) and not _HEAD_NAMED.search(str(details.get("name") or "")):
        brand = {}                                  # 기타; the reselling seller's own shop (재팬도코도코, 2026-11-12)
    elif brand.get("value"):                        # a shop's name (세모물상점, 2026-11-11), an age and a club,
        brand_value = brand_fallback.clean(str(brand["value"]))   # a code, a title (2026-11-12): brand_fallback.clean
        brand = {**brand, "value": brand_value} if brand_value else {}
    maker = dict(facts.get("manufacturer") or {})
    if maker.get("value"):                          # "X 협력사 / 협력 업체" (X's contract maker) names X (2026-11-11)
        maker["value"] = brand_fallback.clean(str(maker["value"])) or maker["value"]
    if brand_fallback.resellers_own(str(maker.get("value") or ""), raw_maker, shop):
        maker = {}                                  # "홈앤컴협력사" by the shop 홈앤컴: no maker named (2026-11-12)
    b_norm, m_norm = (re.sub(r"\s+", "", str(x.get("value") or "")).casefold() for x in (brand, maker))
    if b_norm and m_norm != b_norm and b_norm in m_norm and m_norm in re.sub(r"\s+", "", details["name"]).casefold() \
            and brand_fallback.clean(str(maker["value"])) and not brand_fallback.trade_name(str(maker["value"])) \
            and not re.search(r"코리아|한국|지점", str(maker["value"])):
        # the maker names a longer brand the title names too: 혼마 in the brand row, 무쯔미혼마 the maker, "무쯔미 혼마
        # 스페셜 2스타" the title (7186088743, 2026-11-15: a Mutsumi Honma set published as Honma)
        brand = {"value": maker["value"], "source": f"manufacturer:{maker.get('source')}"}
    if not brand.get("value") and maker.get("value") and brand_fallback.clean(str(maker["value"])) \
            and not _PLACEHOLDER_CODE.match(str(maker["value"]).strip()) \
            and not _pointer(str(maker["value"])) and str(maker["value"]).strip() not in NOT_A_BRAND \
            and not brand_fallback.trade_name(str(maker["value"])):
        # no brand: the manufacturer (the owner, 2026-11-08); still none: brand_fallback.py, run-level; its legal
        # form goes (the owner, 2026-12-09: "Decent Co., Ltd." from 디센트 주식회사; brand_fallback.firm_core)
        brand = {"value": brand_fallback.firm_core(maker["value"]), "source": f"manufacturer:{maker.get('source')}"}
    if not brand.get("value") and own_row and cat.own_brand_wordmark:   # the reseller's rule dropped a brand its
                                                    # shop shows as its own:
        own = brand_fallback.own_brand_shown(shop, str(((details.get("description") or {}).get("text")) or "")
                                             .splitlines() + [r for rows in image_rows(   # "GREHIP OFFICIAL SHOP",
                                                 images_text if current(images_text, line) else None) for r in rows])
        if own:                                     # "그레힙의 상표권" (13759750310, 2026-11-19)
            brand = {"value": brand_fallback.clean(own_row) or own, "source": "shop_wordmark"}
    imgs = images(line, run)
    if not imgs:
        held.append({"code": "no_images", "detail": "no gallery photo saved"})
    if len(imgs) > MAX_IMAGES:
        held.append({"code": "images_over_50", "detail": f"{len(imgs)} photos"})
    rating, chosen = reviews(line, run)
    if rating and rating["count"] and not chosen:
        notes.append({"code": "reviews_none_chosen", "detail": f"{rating['count']} reviews, none chosen"})
    picked, review_stats = clean_reviews(chosen, source["category_id"])
    if review_stats["in"]:
        grades = ", ".join(f"{k} {v}" for k, v in sorted(review_stats["grades"].items()))
        notes.append({"code": "reviews_cleaned", "detail": f"{review_stats['kept']} of {review_stats['in']} kept "
                      f"({grades}); {review_stats['trimmed']} trimmed"})
    if (line.get("variants") or {}).get("name_mismatches"):
        notes.append({"code": "price_name_mismatch", "detail": ",".join(line["variants"]["name_mismatches"])})
    if ov["skipped_paid"]:                          # a smaller set than the title may describe is sold
        notes.append({"code": "paid_variants_left_out", "detail": f"{ov['skipped_paid']} variants change the price"})
    # a merged picker's slots (C01) each pick one club: fewer values per slot is no title word naming one variant
    # ("52+56+60도" over slots without 60 in the first); the title's lofts vs the sets sold is title_lofts_not_sold's
    word_options = [o for k, o in enumerate(ov["options"]) if k not in set(ov.get("slot_axes") or [])]
    # ... and a SIMPLE choice of several values, left out of the variants (simple_options_left_out): the buyer gets
    # one the operator picks, so a title naming one of them names one choice (2026-12-07, the full Christmas job:
    # Siwolhyang's free scents 피오니 / 유칼립투스 / 화이트머스크 ...: 9345531174, 7853302622, 7485307546 went out
    # "... Peony ...", "... Eucalyptus ...", "... White Musk ..." as if the only scent). Candles only for now (the owner 2026-12-07: the other categories
    # untouched): golf 13830310368's SIMPLE colours would name 브론즈 too.
    if str(category.get("id")) in SIMPLE_TITLE_WORDS:
        word_options += [g for g in _simple_groups(specs) if g["name_ko"] not in sold_as_options]
    one = title_one_variant(details["name"], word_options, str(brand.get("value") or ""),     # 블랙이글 (2026-11-30)
                            next((r.get("value") for r in specs.get("specs") or [] if r.get("label") == "모델명"), None))
    tail = title_variant_tail(details["name"], (specs.get("options") or {}).get("variants") or [],
                              {str(v["naver_variant_id"]) for v in ov["variants"] if v.get("naver_variant_id")})
    if tail:                                        # an import title's appended option: one span, the words in it
        bare = tail.replace(" ", "")                # are not repeated ("12Black" in "Aged 9-12 Black"; 2026-11-16)
        one = [w for w in one if w.replace(" ", "") not in bare] + [tail]
    if one:                                         # the translation keeps the title to what every variant is
        notes.append({"code": "title_names_one_variant", "detail": ", ".join(one)})
    desc = details.get("description") or {}
    checked = check_specs(spec_rows(specs), ov["options"], ov["variants"], desc.get("text"), details["name"],
                          word_options)
    # a 모델명 row that only repeats the title goes, with its specs_name_one_variant entry (C71, 2026-11-17)
    checked = hide_title_model_rows(checked, details["name"])
    shown_specs = checked["specs"]                  # rows true of part of the variants: bound (for_ko) or dropped
    if any(e.get("text") == "the title's unisex over a one-gender row"
           for e in (stated.get("gender") or {}).get("evidence") or []):
        # the 성별 row the title overrules shows what the product is (10714810361, 2026-11-27): 남녀공용
        shown_specs = [{**r, "value_ko": "남녀공용"} if r.get("label_ko") == "성별" else r for r in shown_specs]
    if str(category.get("id")) in SCENT_PIECES:
        # Naver's picklist unit "ml(g)" on a solid home scent is its weight (2026-12-11, the Home Scents pilot of 5:
        # Raffineur 9455050849 용량 "74ml(g)", its label "중량 | 74g", a zeolite sachet, shown "Capacity: 74ml(g)")
        shown_specs = [{**r, "label_ko": "중량", "value_ko": m.group(1) + "g"}
                       if r.get("label_ko") == "용량" and (m := _ML_OR_G_RE.match(str(r.get("value_ko") or "")))
                       else r for r in shown_specs]
    notes += checked["notes"]
    if ov.get("axes_repeated"):                     # Amazon's two axes saying one thing: the agreeing rows (C56)
        notes.append({"code": "axes_repeated", "detail": ov["axes_repeated"]})
    if ov.get("gift_axes"):                         # a buyer's free gift was an axis: left out (10421264752)
        notes.append({"code": "gift_axis_dropped", "detail": ov["gift_axes"]})
    if ov.get("no_choice"):                         # "선택안함" / "없음" values were not versions (2026-11-19)
        notes.append({"code": "no_choice_dropped", "detail": ov["no_choice"]})
    if ov.get("fire_rows"):                         # a variant adding matches or a lighter (fire_starters.py)
        notes.append({"code": "fire_starter_variants_left_out", "detail": ov["fire_rows"]})
    if ov.get("slot_rows"):                         # a picker's "56+56" and reorderings left out (C01)
        notes.append({"code": "slot_rows_merged", "detail": ov["slot_rows"]})
    if ov["capped"]:                                # combinations past the shop's cap are not offered
        notes.append({"code": "variants_capped", "detail": ov["capped"]})
    if ov["duplicate_values"]:                      # "선택3 S" / "선택6 S": the numbering is the only difference
        notes.append({"code": "option_values_duplicate", "detail": ", ".join(ov["duplicate_values"])})
    model, pieces = _model_pieces(details["name"], specs.get("specs") or [])
    count = next((_COUNT_ROW_RE.match(r.get("value") or "") for r in specs.get("specs") or []
                  if r.get("label") == "총클럽개수"), None)
    bigger = any(int(m.group(1)) > 5 for o in ov["options"] for v in o["values_ko"]
                 for m in _PIECES_RE.finditer(v))   # values of 4종 and 12종 sets: the title names one (6999516176)
    if pieces:                                      # the title / 모델명 count wins: "(3종)" few, "12pc" a full set
        if int(pieces.group(1)) <= 5 and not bigger:   # even when its 총클럽개수 row says 3개 (13780241403)
            notes.append({"code": "few_pieces", "detail": pieces.group(0)})
    elif _HALF_SET_RE.search(details["name"]):      # "하프세트": a half set (10954221464)
        notes.append({"code": "few_pieces", "detail": "하프세트"})
    elif count and 0 < int(count.group(1)) <= 5:    # 총클럽개수 3개: driver + wood + hybrid (13302492097)
        notes.append({"code": "few_pieces", "detail": f"총클럽개수 {count.group(1)}개"})
    ov["weight_rows"] = [c.get("quote") or "" for c in (specs.get("measures") or {}).get("weights") or []]  # _pair_of
    # the 상품정보 rows, "label value", among the words a jar's vessel is read from (_packed_from_piece; 2026-12-11,
    # the Gifts pilot review: ov has no "specs" yet there, so PRESH 7738242337's "모델명 PRESH 통조림 캔들 향초 SMALL
    # 3P 세트" was never read and its steel tins weighed as glass)
    ov["spec_words"] = [f"{r.get('label') or ''} {r.get('value') or ''}" for r in specs.get("specs") or []
                        if isinstance(r, dict)]
    # the grams the page states of the whole product ("60g x 3p": its count's times, unless the server multiplied
    # them already): _packed_from_piece's floor (2026-12-08); a value of the context or of some variants is not
    ov["stated_g"] = [c["value"]["max"] * (c["count"] if c.get("count") and "multiplied" not in (c.get("flags") or [])
                                           else 1)
                      for c in (specs.get("measures") or {}).get("weights") or []
                      if isinstance((c.get("value") or {}).get("max"), (int, float)) and c.get("kind") != "packed"
                      and (c.get("binding") or {}).get("scope") == "product"]
    weight_rows = ov["weight_rows"]
    if cat.description_images:                      # the description's statements, the set's composition
        if images_text is not None and not current(images_text, line):
            notes.append({"code": "description_images_stale", "detail": "sidecar read from other links: run "
                          "description_images.py again"})
            _stated_weights(ov, details["name"], category.get("id"), desc.get("text"), weight_rows)
        else:
            notes += _image_measures(ov, images_text, details["name"], model, pieces, specs.get("specs") or [],
                                     category.get("id"), desc.get("text"),
                                     (specs.get("options") or {}).get("supplements"))
            notes += _images_unread(images_text)
    else:                                           # no description images read: the server's statements alone
        _stated_weights(ov, details["name"], category.get("id"), desc.get("text"), weight_rows)
    notes += _packs(ov, details["name"], category.get("id"))     # a multi-pack, sold as listed (2026-11-28)
    nouns = _PRODUCT_NOUN_AXES.get(str(category.get("id")))
    vague = [o["name_ko"] for o in ov["options"] if _PLACEHOLDER_NAME_RE.match(o["name_ko"])
             or _PACK_AXIS_NAME_RE.match(o["name_ko"])     # "40g 2P세트", "10gx3개" (2026-12-11)
             or nouns and nouns.match(o["name_ko"])
             or _AMAZON_AXIS_RE.match(o["name_ko"]) or _axis_misnamed(o["name_ko"], o["values_ko"])
             or _model_code_axis(o["name_ko"], specs.get("specs") or [], details["name"])   # "T200" (11863876681)
             or _COLOUR_AXIS_RE.match(o["name_ko"]) and not any(_COLOUR_WORD_RE.search(v) for v in o["values_ko"])]
    if vague:                                       # the translation names such an axis from its values
        notes.append({"code": "option_name_placeholder", "detail": ", ".join(vague)})
    blind = [o for o in ov["options"] if str(category.get("id")) in _UNNAMED_COLOUR_HELD
             and _COLOUR_AXIS_RE.match(o["name_ko"]) and all(_BARE_CODE_RE.match(v) for v in o["values_ko"])]
    if blind:                                       # a colour axis of bare numbers or codes ("컬러: 01 ... 06", PGM
        # 6035160323; the stand-bag 100 review, 2026-11-27): the buyer would choose blind; held
        held.append({"code": "option_values_unnamed", "detail": "; ".join(
            f"{o['name_ko']}: {', '.join(o['values_ko'][:6])}" for o in blind)[:200]})
    paid_addons = [s for s in (specs.get("options") or {}).get("supplements") or [] if (s.get("price") or 0) > 0]
    if paid_addons and not cat.paid_addons:
        notes.append({"code": "paid_addons_left_out", "detail": f"{len(paid_addons)} paid add-ons"})
    heads = heads_only(specs)                       # the price is the heads'; a shaft costs extra (C57, 2026-11-17)
    if heads and cat.paid_addons:                   # the shafts are offered: a note
        notes.append({"code": "heads_only", "detail": heads})
    elif heads:                                     # no shaft offered: the heads alone would be sold as the set
        held.append({"code": "heads_only", "detail": heads})
    lost = [g.get("name") for g in details.get("option_groups") or [] if g.get("name")]
    page_options = specs.get("options") or {}
    if lost and details.get("has_options") and not any(page_options.get(k) for k in ("option_groups", "variants",
                                                                                     "simple_options")):
        # the details name option groups the page answer has none of (2026-11-28, the travel covers' pilot of 5: PGA
        # TOUR 602882338's 색상 group of four colours, its page answer empty): the product would go out as one
        # "Standard" variant; held, to collect again
        held.append({"code": "options_lost", "detail": f"the details' option groups {', '.join(lost)[:120]}; the page "
                                                         "answer has none"})
    if cat.free_choices and not lost and not details.get("has_options") and not any(
            page_options.get(k) for k in ("option_groups", "variants", "simple_options", "text_options")) \
            and (offered := _COLOURS_UNOFFERED_RE.search(" ".join(filter(None, (details.get("name"),
                                                                              details.get("page_title")))))):
        # the title offers N colours, no option chooses one (2026-12-10, the Sculptural 100 review: Honey Flamingo
        # 10525455038 "글로우캔들 - 4컬러"): one variant would ship an unchosen colour; the choice is the buyer's
        # message to the seller, which we cannot send. Candles only (free_choices: the storefront's choices are the
        # variants); golf's "전 3색상" titles are not touched
        held.append({"code": "choice_in_text_only", "detail": f"the title offers {offered.group(0)!r}, no option "
                                                               "chooses one"})
    if not specs.get("is_complete", True):
        held.append({"code": "specs_folded", "detail": f"상품정보 left folded: {len(specs.get('specs') or [])} rows"})
    delivery = specs.get("delivery") or details.get("delivery") or {}
    if (delivery.get("base_fee") or 0) > 0:
        notes.append({"code": "shipping_paid", "detail": f"{delivery.get('fee_type')} {delivery.get('base_fee')} KRW"})
    if delivery.get("is_overseas"):
        notes.append({"code": "overseas_shipping", "detail": str(delivery.get("customs_tax_type") or "")})
    hidden_promo = [r for r in specs.get("specs") or [] if r.get("label") in ("이벤트", "사은품")]
    things = [r["value"] for r in hidden_promo if r.get("label") == "사은품" and r.get("value")
              and not _POINTS_RE.search(r["value"])]
    if things:                                      # "오리지널커버 증정": head covers in the box, not points; hidden
        notes.append({"code": "gift_hidden", "detail": "; ".join(things)})   # with the promotions: list or not?
    raw = desc.get("text") or ""
    if hidden_promo and _GIFT_RE.search(raw):       # the rows are hidden as Naver's promotions; the text still
        notes.append({"code": "description_mentions_gifts", "detail": ", ".join(        # promises them
            sorted({m.group(0) for m in _GIFT_RE.finditer(raw)}))})
    cleaned = clean(picked_switches(desc.get("text"), desc.get("html")),    # "헤드 커버 | 있음없음": the picked one
                    store_name=(details.get("store") or {}).get("name"),    # (C08, 2026-11-17)
                    promo_hidden=bool(hidden_promo), brand=details.get("brand"))
    notes += [{"code": n["code"], "detail": n["detail"]}
              for n in cleaned["notes"] + body_notes(desc.get("html"), desc.get("images"))]
    if hand := _hand_from_description(cleaned["text"], details["name"], ov, shown_specs):
        shown_specs = shown_specs + [hand]          # Amazon's "Hand Orientation: Left", said nowhere else (C70)
        notes.append({"code": "hand_from_description", "detail": f"{hand['label_ko']} {hand['value_ko']}"})
    pictures = clean_images(desc.get("images"), desc.get("html"))
    extra_text = delivery.get("extra_fee_text")
    number = re.sub(r"[,\s원]", "", extra_text or "")
    returns = " ".join(f"{r.get('label')} {r.get('value')}" for r in (details.get("notice") or {}).get("terms") or []
                       if "반품" in f"{r.get('label')}")
    if number.isdigit() and not _AREA_WORD_RE.search(extra_text or "") \
            and re.search(rf"(?<!\d){number}\s*원", returns.replace(",", "")):
        extra_text = None                           # "18000" = the return fee stated in the notice, typed there
    agency = json.dumps([specs.get("specs"), details.get("notice"), delivery.get("policy_text")], ensure_ascii=False)
    if _AGENCY_WORD_RE.search(agency):              # bought abroad for the buyer: returns / customs differ
        notes.append({"code": "purchase_agency", "detail": "구매대행 in the specs / notice / delivery policy"})
    unproven = title_word_unproven(details["name"], key.split(":")[2], [
        cleaned["text"] or "", "\n".join(r.get("value") or "" for r in specs.get("specs") or []),
        "\n".join(r for rows in image_rows(images_text if current(images_text, line) else None) for r in rows)])
    if unproven:                                    # a seller's 단조 on every title, its page silent (C67, 2026-11-17)
        notes.append({"code": "title_word_unproven", "detail": ", ".join(unproven)})
    if cat.wedge_sets:                              # the title vs the lofts sold (C46), Naver's cut (C48); 2026-11-17
        not_sold = title_lofts_not_sold(details["name"], ov["variants"], ov["facts"])
        if not_sold:
            notes.append({"code": "title_lofts_not_sold", "detail": not_sold})
        cut = title_cut(details["name"]) if any(n["code"] == "purchase_agency" for n in notes) else None
        if cut:
            notes.append({"code": "title_cut", "detail": f"'{cut['partial']}' cut, {cut['lofts']} lofts written"
                                                         + ("; a count written" if cut["count"] else "")})
    if not (line.get("photos") or {}).get("is_complete", True):
        notes.append({"code": "photos_incomplete", "detail": f"{len(imgs)} of {line['photos'].get('total')}"})
    # every category (the owner 2026-11-28): dry cells and loose batteries are taken out at the warehouse and the
    # product sold with a note, an accumulator ships in the device; a laser, a radio, mains-only 220 V and the battery itself held, unless
    # the category's power_ok sells it (power.py; the title, options, spec and notice rows, the description's rows)
    pw = power.screen(details["name"], [v for o in ov["options"] for v in o["values_ko"]], specs.get("specs") or [],
                      (details.get("notice") or {}).get("items") or [], cleaned["text"],
                      ov.get("left_out_values") or [])   # a spare battery left out off-section (5535728774)
    if was := power.overruled(pw):                  # Naver's picklist dry cell vs a charging row (2026-11-30, 9984706070)
        notes.append({"code": "battery_picklist_overruled",
                      "detail": f"{(pw or {}).get('batteries')}: spec {was} vs {(pw or {})['evidence'][0]['text']}"[:200]})
    # Naver's picklist accumulator vs the images' dry cell, nothing else (2026-11-30, Mileseey PF210 7858513645:
    # "배터리:내장배터리" vs its images' "Battery type / 3V,CR2 x 1"): removable, a battery_required category only
    if cat.battery_required and (rb := power.picklist_rebutted(pw, power.image_battery(
            image_rows(images_text if current(images_text, line) else None)))):
        pw = rb
        notes.append({"code": "battery_picklist_overruled",
                      "detail": f"removable: spec {power.overruled(rb)} vs {rb['evidence'][0]['text']}"[:200]})
    # a battery_required category (50002814): the description images' labelled cells when no text stated the battery
    # (the pilot of 30, 2026-11-30: Tour V7 SHIFT 8468274357 "건전지유형: / 3볼트 리튬 건전지 (CR-2)", SL MINI
    # 13278770181 "배터리 / 리튬 이온 USB-C 충전식배터리"); every other category never reads the images for power
    if cat.battery_required and not (pw or {}).get("batteries") and (
            img := power.image_battery(image_rows(images_text if current(images_text, line) else None))):
        pw = power.with_battery(pw, img[0], img[1])
        notes.append({"code": "battery_from_images", "detail": "; ".join(e["text"] for e in img[1])[:200]})
        if img[2]:                                  # a dry cell and an accumulator: several models, the owner decides
            held.append({"code": "battery_mixed", "detail": ("the images name a dry cell and an accumulator: "
                                                             + "; ".join(e["text"] for e in img[1]))[:200]})
    why = "; ".join(f"{e['where']}: {e['text']}" for e in (pw or {}).get("evidence") or [])[:200]
    for code, what in power.holds(pw):
        if code not in cat.power_ok:
            held.append({"code": code, "detail": f"{what} ({why})"[:200]})
    if cat.battery_required and not (pw or {}).get("batteries"):     # 50002814 (2026-11-29): which one, unknown
        held.append({"code": "battery_unknown", "detail": f"no text states the battery ({why or 'no power words'})"[:200]})
    # every shop (the owner 2026-12-07): matches and a lighter never ship abroad (ShopNShip); a product that is one
    # never reaches here (the title screen's fire_starter), one that comes with them is sold, they are taken out and
    # the description says so (fire_starters.py; the title, options, the content and name rows, a contents line of the
    # images or the description)
    fire = fire_starters.screen(details["name"], [v for o in ov["options"] for v in o["values_ko"]],
                                specs.get("specs") or [], (details.get("notice") or {}).get("items") or [],
                                [r for rows in image_rows(images_text if current(images_text, line) else None)
                                 for r in rows], (cleaned["text"] or "").splitlines())
    # a home scent that is a liquid or a gel by its rows (not_solid above; the Home Scents pilot of 5, 2026-12-11), a
    # kit shipping a liquid or a car clip, dried plant material (the owner 2026-12-11: kit_said, plant_said)
    scent_rows = [r for rows in image_rows(images_text if current(images_text, line) else None) for r in rows]
    if str(category.get("id")) in SCENT_PIECES and (solid_said := not_solid(
            specs.get("specs") or [], (details.get("notice") or {}).get("items") or [], scent_rows,
            ((details.get("description") or {}).get("text") or "").splitlines() + scent_rows,
            details.get("name") or "")):
        held.append({"code": "not_solid", "detail": solid_said})
    if fire:
        notes.append({"code": "fire_starters_removed", "detail": "; ".join(
            f"{e['where']}: {e['text']}" for e in fire["evidence"])[:200]})
    if power.batteries_removed(pw):
        notes.append({"code": "batteries_removed", "detail": f"{(pw or {}).get('batteries')} ({why})"[:200]})
        picked = cut_battery_in_box(picked)         # a review saying they come in the box (2026-11-29, 5540324002)
    sizes = None
    owner = dict(owner_sizes or {})
    said: list[str] = []
    unused = [f"{k}: not a field" for k in owner if k not in OWNER_SIZE_FIELDS]
    if owner and not cat.sizes:
        unused.append("the category has no sizes")
    if cat.sizes:                                   # apparel: US sizes from the product's own labels and chart
        gender = (stated.get("gender") or {}).get("value")
        if "gender" in owner:                       # the owner's word on whose sizes they are (2026-11-25: adidas
            by_owner = OWNER_GENDERS.get(str(owner["gender"]))   # 9069946345 states none, men's)
            if by_owner and (by_owner == "womens" or cat.sizes_mens):
                gender = by_owner
                said.append(f"gender {owner['gender']}")
            else:
                why = "the category has no men's size profile" if by_owner else "men or women"
                unused.append(f"gender {owner['gender']}: {why}")
        _gender_colour_split(ov)                    # "남성용-그레이L(100)": a colour, a gender's size (2026-11-25)
        profile = size_profile(cat, gender)
        ocr = image_rows(images_text if current(images_text, line) else None)
        if "size" in owner:                         # the owner's one size sold (2026-11-25, 12994831966: 110)
            if (own_facts := owner_size_facts(ov, str(owner["size"]), details["name"],
                                              (line.get("listing") or {}).get("name"))) is not None:
                ov["facts"] = list(ov.get("facts") or []) + own_facts
                said.append(f"size {owner['size']}")
            else:
                unused.append(f"size {owner['size']}: the product has a size option, a size fact or several variants")
        elif titled := title_size(ov, details["name"], (line.get("listing") or {}).get("name"),
                                  ((specs.get("facts") or {}).get("model_name") or {}).get("value")):
            ov["facts"] = list(ov.get("facts") or []) + [{"label_ko": "색상", "value_ko": titled[0]},
                                                         {"label_ko": "사이즈", "value_ko": titled[1]}]
        by_gender = _sizes_by_gender(ov, cat, (stated.get("gender") or {}).get("variants") or {}, cleaned["text"],
                                     ocr, brand.get("value"), details["name"]) if gender == "mixed" else None
        if by_gender and by_gender["held"] and cat.sizes_unisex:
            by_gender = None                        # mixed trousers sized as men's (the owner, 2026-11-23), as before
        # else a mixed product per gender held stays held: never sized on the women's profile alone (2026-11-25, the
        # Fable review: Dennis 11287527628's men's 110 sold as a women's XXL, Malbon 12375182812 unisex on womens_tops)
        if by_gender is not None:                   # the owner's reading is not per gender: name one first
            unused += [f"{k}: a mixed product sized per gender" for k in ("read_as", "same_as") if owner.get(k)]
        sizes = by_gender or _sizes(ov, profile, cleaned["text"], ocr, brand.get("value"), details["name"],
                                    owner, said, unused)
        if (left_out := sizes.pop("chart_left_out", None)) and not sizes["held"]:
            notes.append({"code": "size_chart_left_out", "detail": str(left_out)[:200]})
        if cat.sizes_unisex and not gender and not sizes["held"] \
                and any(v.get("us") != "One Size" for v in sizes["values"]):
            sizes["held"] = "no gender stated: men's or women's sizes cannot be told"    # Golf Pants (2026-11-23)
        womens = womens_model_sold(ov["variants"], ocr) if gender == "mens" and cat.sizes_mens else None
        if womens and not sizes["held"]:            # mixed gender (2026-11-24, 5489884876): sized as men's waists
            sizes["held"] = f"a women's model sold in a men's product: {womens} (여성 in the description images)"
        letters = [v["ko"] for v in sizes.get("values") or [] if v.get("basis") == "fallback_letters"]
        if ov.get("model_left_out") and letters and not sizes["held"]:  # its rows left out, a bare letter still sold
            sizes["held"] = f"a women's model left out ({ov['model_left_out']}), a bare letter left: {', '.join(letters)}"
        if ov.get("mixed_garments") and not sizes["held"] and sizes.get("chart"):
            # two garments or two makers kept under one design option (2026-11-25, 13762280030: a Volvik and an adidas
            # polo, one chart read for both): no chart rather than one garment's chart shown for the other
            sizes["chart"] = None
            notes.append({"code": "size_chart_left_out", "detail": f"two garments or makers kept: {ov['mixed_garments']}"[:200]})
        if sizes["held"]:
            held.append({"code": "size_unmapped", "detail": sizes["held"][:200]})
        elif sizes["merged"]:
            notes.append({"code": "size_values_merged", "detail": ", ".join(f"{k} = {v}"
                                                                            for k, v in sizes["merged"].items())})
    if cat.shoe_sizes:                              # shoes (50001740, the owner 2026-11-25): mm -> US, the section
        if whole := shoe_sizes.seconds_listing(ov["options"], details.get("name")):
            held.append({"code": "seconds", "detail": f"every pair a second: {whole}"})   # 4767184925 (2026-11-25)
        if seconds := _drop_variants(ov):
            notes.append({"code": "seconds_left_out", "detail": seconds})
        if spiked := _drop_variants(ov, shoe_sizes.SPIKED_VALUE_RE):
            notes.append({"code": "spiked_left_out", "detail": spiked})       # Eagle Eyed 11574034936 (2026-11-25)
        if laced := _drop_variants(ov, shoe_sizes.LACED_VALUE_RE):
            notes.append({"code": "laced_left_out", "detail": laced})         # Prito 6510500952 (2026-11-26)
        # spiked by its description only (Nike 13177571447, adidas 8103049334), BOA beside not-BOA values (ECCO
        # 4608236603): held for a look (2026-11-26, the survey of 50001740's 399 products)
        if spiked_said := shoe_sizes.spiked_text(cleaned["text"],
                                                 image_rows(images_text if current(images_text, line) else None)):
            held.append({"code": "spiked", "detail": spiked_said[:200]})
        if mixed_boa := shoe_sizes.boa_mixed(ov["options"]):
            held.append({"code": "boa_mixed_values", "detail": mixed_boa[:200]})
        if titled_pair := _title_size_shoes(ov, details["name"], (line.get("listing") or {}).get("name")):
            notes.append({"code": "size_from_title", "detail": titled_pair})
        _split_joined_shoes(ov)
        own = stated.get("gender") or {}
        # unisex said by the title only: a unisex 성별 row under a men's title stays men's (adidas 11677620543, the
        # common run's review 2026-11-26: title 남성, row 남녀공용, 250 mm went to the women's section)
        unisex_said = any(e.get("value") == "unisex" and e.get("source") == "title" for e in own.get("evidence") or [])
        # a unisex title over one gender's row ("남여" beside 성별 여성용, adidas 13439093166, the 100 pilot's review
        # 2026-11-26: sizes 220-295 in the women's section): placed by its sizes as a unisex pair, as it is labelled
        gender, why = shoe_sizes.section_gender("unisex" if unisex_said and own.get("value") in ("mens", "womens")
                                                else own.get("value"), shoe_sizes.sizes_mm(ov["options"]))
        # a mixed pair whose title and 성별 row name one gender and no other (Hello Birdie 9081244742, 2026-11-26: a
        # women's listing with two men's colours went to the men's section by its 275 mm): that gender's section
        named = {str(e.get("value")) for e in own.get("evidence") or []
                 if e.get("source") == "title" or str(e.get("source")).startswith("row:")}
        if own.get("value") == "mixed" and len(named) == 1 and named <= {"mens", "womens"}:
            gender, why = next(iter(named)), f"mixed, the title and row {next(iter(named))}"
        if gender != own.get("value") or own.get("variants"):
            # one section a pair (the owner): a unisex, mixed or unstated pair by its sizes, its variants not split
            stated["gender"] = {"value": gender, "variants": {},
                                "evidence": list(own.get("evidence") or []) + [{"source": "sizes", "value": gender,
                                                                                 "text": why}],
                                "flags": list(own.get("flags") or []) + ["by_sizes"]}
        size_at = shoe_sizes.size_option(ov["options"])
        by_value: dict[str, set[str]] = {}
        for sold in ov["variants"] if own.get("variants") else []:
            values_ko = list(sold.get("options_ko") or [])
            if size_at is not None and len(values_ko) > size_at:
                by_value.setdefault(str(values_ko[size_at]), set()).add(
                    str((own.get("variants") or {}).get(sold["sku"])))
        sizes = shoe_sizes.resolve(ov["options"], own.get("value"), by_value, unisex_said)
        if sizes["held"]:
            held.append({"code": "size_unmapped", "detail": sizes["held"][:200]})
        elif gender == "conflict":
            held.append({"code": "gender_vs_sizes", "detail": why})
        elif sizes["option"] is not None:
            ov["options"][sizes["option"]] = {**ov["options"][sizes["option"]],
                                              "values_ko": [v["ko"] for v in sizes["values"]]}
    if said:                                        # the owner's sizes block (variants_by_owner.json, 2026-11-25)
        notes.append({"code": "sizes_by_owner", "detail": "; ".join(said)[:300]})
    if unused:
        notes.append({"code": "sizes_by_owner_unused", "detail": "; ".join(unused)[:300]})
    product: PreparedProduct = {
        "title_ko": details["name"], "brand_ko": brand.get("value"), "brand_source": brand.get("source"),
        "attributes": stated, "options": ov["options"], "facts": ov["facts"], "variants": ov["variants"],
        "pricing": {"base_krw": details["pricing"].get("discounted_price"),
                    "original_krw": details["pricing"].get("sale_price"), "krw_per_usd": rules.krw_per_usd,
                    "rounding": "ceil-cent", "taxable": False, "compare_at": None},
        "specs": shown_specs, "personalization": personalization(specs) + folded,
        "addons": addons(specs, rules.krw_per_usd, cat.paid_addons),
        "rating": rating, "reviews": picked, "images": imgs,
        "delivery": {**{k: delivery.get(k) for k in ("scope", "fee_type", "base_fee", "is_overseas",
                                                     "customs_tax_type", "extra_fee_area2", "extra_fee_area3",
                                                     "policy_text", "lead_time")}, "extra_fee_text": extra_text},
        "description_ko": cleaned["text"],                                     # not in `texts` yet: a later
        "description_images": pictures["images"],                              # translation decision
        "description_dropped": [dict(d) for d in cleaned["dropped"]] + [            # the seller's boilerplate,
            {"rule": "banner_image", "text": d["link"]} for d in pictures["dropped"]],  # for audit
    }
    if cat.composition:                             # the fibre rows: the duty and the description (2026-11-19)
        product["composition_ko"] = composition_rows(specs, details)
    if sizes is not None:
        product["sizes"] = sizes
    if sets := set_rule(rules.shop.value, category.get("id")):      # what limits our sets (set_pricing.py); the stock up
        page = specs.get("options") or {}                           # to the largest set: its daily changes send nothing
        most = max(n for ladder in sets.ladders for n in ladder)
        stock = {str(v.get("id")): v.get("stock_quantity") for v in page.get("variants") or []}
        for v in ov["variants"]:
            left = stock.get(str(v.get("naver_variant_id")), page.get("stock_quantity"))
            v["stock"] = None if left is None else min(int(left), most)
        if page.get("purchase_limit"):
            product["buy_max"] = min(int(page["purchase_limit"]), most)
    if pack := product_pack(ov["variants"]):        # every variant one count: the title says it (2026-11-28)
        product["pack"] = pack
    if pw is not None:                              # power.screen's answer: the payload's note and metafield
        product["power"] = pw                       # (shopify_payload), only when a text said something of power
    if fire:                                        # fire_starters.screen's answer: the payload's note (2026-12-07)
        product["fire_starters"] = fire
    return {"format": FORMAT, "key": key, "shop": rules.shop.value, "status": "held" if held else "ready",
            "held": held, "notes": notes, "source": source, "product": product, "texts": _texts(product)}
