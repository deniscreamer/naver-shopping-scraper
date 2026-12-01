"""What powers a product: its batteries, a laser, a radio, mains-only 220 V (the owner 2026-11-28; the doc:
scripts/TRANSFORM.md "Power: batteries, lasers, radio, mains").

Pure, offline and shop-agnostic: no category data here (a category that sells a hold anyway names it in
transform_shops.CategoryRules.power_ok). The owner's rule (2026-11-28): a product whose batteries come out is sold,
the warehouse takes the batteries out before shipping and the description says they are not included ("сильно
категорично урезать такие товары не стоит"); a laser device, a radio device and a mains-only 220 V device are held.
Two kinds of battery (the owner 2026-11-28, "речь именно про батареи (которые типа пальчиковые), а не аккумуляторы";
ShopNShip's FAQ, read 2026-11-28: loose Li-ion cells are prohibited, new devices that contain them go by FedEx):
  - `removable`: a dry cell (건전지, AA, AAA, CR2032, LR44) or a loose battery packed with the product (a power bank
    in a set, a spare battery): the warehouse takes it out, the description says "Batteries not included";
  - `built_in` / `rechargeable`: an accumulator inside the device (a built-in word, or a rechargeable, lithium, mAh,
    USB-charging word): it ships inside the device, no note, no hold; the metafield tells the warehouse.
A product that has both a dry cell and an accumulator is `removable` (the dry cells come out).

Where a word counts (measured on fairwardgolf's 5,064 products, 2026-11-28): the title, the option values, the spec
rows, the notice rows (strong), and the description's "label | value" rows whose label is about power (weak). Prose
and the images' OCR never count: there a rangefinder is a pocket ("거리측정기 포켓", PING 100475938:4808380519), a
laser is the club's welding ("레이저 용접", 101435422:12769666975) and 충전 is a jacket's fill (충전재). One
exception (2026-11-30): a battery_required category whose texts state no battery reads the images' labelled cells
(image_battery, called by transform.prepare). Naver's battery picklist value loses to a charging row (screen), and
its accumulator to the images' dry cell (picklist_rebutted, 2026-11-30).

    screen(title, option_values, spec_rows, notice_rows, description) -> {
        "batteries": "removable" | "built_in" | "rechargeable", "laser": True, "radio": True,
        "mains": "220V", "battery_only": True, "evidence": [{"where", "text"}]} | None
(keys only when found; None when nothing is.)
"""
import re
from typing import Any, Iterable, Mapping

from shop_types import PreparedPower, PreparedPowerEvidence

# ---- the words ----

# Amazon's "배터리 포함 | 아니요" ("batteries included: no", 102175681:9892559800, 102086093:10036548809, 2026-11-28):
# a form field of every import, it says nothing; read out before the rest
_NOT_INCLUDED_RE = re.compile(r"(?:배터리|건전지|batter(?:y|ies))\s*(?:포함|included)\s*[:|]?\s*\u200e?\s*"
                              r"(?:아니요|아니오|no|없음|미포함)", re.I)
# a row's label and its value, joined "label:value" (spec, notice) or "label | value" (a description row): the review
# of 2026-11-28 found {배터리: 내장형}, {배터리 분리: 불가}, "Battery | Built-in" read as no built-in word
_SEP = r"\s*[:|]?\s*‎?\s*"
# a battery said not to come out: an accumulator inside the device, shipped with it (the owner 2026-11-28)
_BUILT_IN_RE = re.compile(
    r"(?:내장|일체)\s*(?:형|식)?\s*(?:충전\s*식?\s*)?(?:리튬\s*(?:이온|폴리머)?\s*)?(?:배터리|밧데리)"
    r"|(?:배터리|밧데리)(?:\s*(?:형태|타입|종류|방식|유형|사양))?" + _SEP + r"(?:내장|일체\s*(?:형|식))|충전식\s*내장"
    r"|(?:배터리|밧데리)\s*(?:분리|교체|탈착)(?:\s*(?:가능\s*)?여부)?" + _SEP
    + r"(?:불가|안\s*됨|안\s*됩니다|되지\s*않)"
    r"|built[- ]?in\s+(?:rechargeable\s+)?(?:lithium[- ]ion\s+|li-?ion\s+|lithium\s+)?batter"
    r"|batter(?:y|ies)(?:\s+type)?\s*[:|]\s*‎?\s*(?:built[- ]?in|non[- ]?(?:removable|replaceable)|integrated)"
    r"|non[- ]?(?:removable|replaceable)\s+(?:[\w-]+\s+){0,2}batter"
    r"|batter(?:y|ies)\s+(?:is|are)\s+not\s+(?:removable|replaceable)", re.I)
# a spare battery (여분 배터리, spare battery), also sold as an option (Nikon Coolshot 20i GII 5535728774, 2026-11-30:
# "Coolshot 20i 배터리추가" +30000 beside Naver's "배터리:내장배터리"; it takes a CR2): the cell comes out. The only
# "배터리추가" option among fairwardgolf's 5,377 products (2026-11-30)
_SPARE = r"(?:배터리|밧데리|건전지)\s*추가|(?:여분|예비|스페어)\s*(?:배터리|밧데리)|spare\s+batter"
# a dry cell, or a loose battery packed with the product: taken out at the warehouse, published with the note. A
# replaceable rechargeable pack or an 18650 cell is an accumulator in the device (_CELL_RE), not this (2026-11-28)
_REMOVABLE_RE = re.compile(
    r"건전지|알카라인|코인\s*(?:전지|배터리)|수은\s*전지|dry\s*cells?|alkaline"
    r"|(?<![A-Za-z0-9])(?-i:AAA?|CR\d{1,4}A?|LR\d{2})\s*"
    r"(?:건전지|배터리|전지|batter(?:y|ies)|[x×]\s*\d|\d\s*(?:개|ea|pcs))"
    r"|(?:배터리|batter(?:y|ies))\s*[:(]?\s*\d?\s*[x×]?\s*(?-i:AAA?|CR\d{1,4}A?|LR\d{2})(?![A-Za-z0-9])"
    r"|보조\s*배터리|power\s*bank|" + _SPARE +
    # a rangefinder's lithium coin and photo cells (the owner 2026-11-29: the laser rangefinders' CR2 comes out):
    # Naver's own attribute value "CR배터리", "CR2 3V", "CR-2", a power row's "전원: CR2"
    r"|(?<![A-Za-z0-9])(?-i:CR)\s*(?:배터리|밧데리|전지|타입)"
    r"|(?<![A-Za-z0-9])(?-i:CR)-?\d{1,4}A?\s*(?:\(?\s*3\s*V|리튬|lithium)"
    r"|(?:전원|전지|전원\s*방식|사용\s*전원)\s*[:|]?\s*\u200e?\s*(?-i:CR)-?\d{1,4}A?(?![A-Za-z0-9])", re.I)
# the spare battery alone, read in the option values a section left out (screen's left_out_options: 5535728774's
# "배터리추가" variants are off_section_variants_left_out, the device sold is the one that takes the cell)
_SPARE_RE = re.compile(_SPARE, re.I)
# an accumulator not said to be built in (a rechargeable cell, a bare "battery", a replaceable pack): it ships in
# the device (2026-11-28); never 충전재 (fill)
_CELL_RE = re.compile(r"배터리|밧데리|리튬\s*(?:이온|폴리머)|충전\s*(?:식|기|케이블|시간|단자|포트)|USB\s*충전|\d\s*mAh"
                      r"|(?:교체|분리|탈착)\s*(?:형|식|가능)?\s*(?:배터리|밧데리)|18650"
                      r"|lithium|li-?ion|batter(?:y|ies)|rechargeable", re.I)
# the same in a description row, whose label already speaks of power: the row must name the cell
_CELL_ROW_RE = re.compile(r"lithium|li-?ion|\d\s*mAh|batter(?:y|ies)\s*(?:type|powered)|배터리\s*(?:용량|타입|종류)"
                          r"|리튬|충전식", re.I)
# Naver's own battery attribute (the spec row "배터리", a picklist value the seller picks): its dry cell is wrong when
# another spec or notice row of the product states charging or a built-in battery (the pilot of 30 of 50002814,
# 2026-11-30: Bushnell A1 Slope 9984706070 "배터리:AAA배터리" vs the notice "전원 : USB-C타입 충전", AOFAR GX6
# 13199738963 "배터리:AAA배터리" vs 부가기능 "USB충전식"; both built in, 650 mAh / Rechargable Internal Battery)
PICKLIST_LABELS = frozenset({"배터리"})
# a charging statement strong enough to overrule that picklist value (never a bare 배터리, never 충전재)
_CHARGING_RE = re.compile(r"충전\s*식|(?:USB|타입|type)[-\s]*(?-i:C)?\s*(?:타입|type)?\s*충전|rechargea?ble"
                          r"|\d\s*mAh|리튬\s*(?:이온|폴리머)|li-?ion|lithium[- ]ion", re.I)
# a bare "충전식" ticked in Naver's 부가기능 list is too weak to overrule the picklist (MyCaddie Scope MS2 Black
# Edition 5643181343, 2026-11-30: "부가기능:방수, ..., 배터리잔량표시, 충전식, ..." beside "배터리:CR배터리"; its images say
# "배터리 / CR23V 건전지"); "USB충전식" (AOFAR GX6 13199738963) still is
_BARE_LIST_CHARGING_RE = re.compile(r"(?<=[:,])\s*충전\s*식\s*(?=,|$)")
# the description images' OCR, a battery_required category's fallback (the pilot of 30 of 50002814, 2026-11-30:
# Bushnell Tour V7 SHIFT 8468274357 "건전지유형: / 3볼트 리튬 건전지 (CR-2)", "CR2 배터리 1개"; Voice Caddie SL MINI
# 13278770181 "배터리 / 리튬 이온 USB-C 충전식배터리"): only a labelled cell's value counts, never the label (건전지유형
# + "Rechargable Internal Battery" is no dry cell, 9984706070) and never the prose (배터리 교체, 거리측정기 포켓)
_OCR_CELL_SPLIT_RE = re.compile(r"\s+[/|]\s+|\s*\|\s*")
# More labels from the review of the 92 published (2026-11-30): 전원공급 ('2000pro' 12529198305 "전원공급:Type-C
# 5V/2A900mAH"), 전력공급 (MyCaddie MH4 13650985373 "충전 / 전력공급 / 3.7V/520mAh,li-ion"), 전원및배터리 (Voice Caddie
# SL3 10849485365 "전원및배터리 / 5V/1A 이상, 3.7V Lithium-polymer"), 배터리용량 (UNI-T LM800 8425170916 "배터리용량 /
# 1500mAh리튬이온배터리"), Battery type (Mileseey PF210 7858513645 "Battery type / 3V,CR2 x 1")
_OCR_LABEL_RE = re.compile(r"^(?:배터리(?:\s*(?:유형|타입|종류|사양|방식|용량))?|건전지\s*(?:유형|타입|종류|사양)?"
                           r"|사용\s*전원|전원(?:\s*(?:방식|공급))?|전력\s*공급|전원\s*및\s*배터리|충전\s*방식"
                           r"|(?i:battery\s*type))\s*(?::\s*(?P<value>\S.*)|:?)$")
_OCR_BOX_LINE_RE = re.compile(r"^\s*[-•·*]?\s*(?:(?-i:CR)-?\d{1,4}A?|(?-i:AAA?|LR\d{2}))\s*(?:배터리|건전지|전지)"
                              r"\s*\d+\s*(?:개|ea|pcs)", re.I)
_OCR_CELL_NAME_RE = re.compile(r"(?<![A-Za-z0-9])(?:(?-i:CR)-?\d{1,4}A?|(?-i:AAA?|LR\d{2}))(?![A-Za-z0-9])")
_OCR_ACCUMULATOR_RE = re.compile(_CELL_ROW_RE.pattern + r"|rechargea?ble|internal\s+batter|충전|\d\s*mAh", re.I)
# the last two readings of the images, when no labelled cell states the battery and no cell anywhere names a dry cell
# (_OCR_DRY_RE: a CR2 is a lithium cell too, "리튬CR2(3V)" 6202633616, "3볼트 리튬 건전지 (CR-2)" 8468274357):
#   - a lithium accumulator named in a cell of its own and a capacity in mAh in the images (SNDWAY SW800B 2026-11-30:
#     10470206426 "Li-ion Polymer Battery" + "Rating: 3.7V—750mAh", 4977429739 "750mAh리튬"): rechargeable;
#   - a charging cable or charger in a cell of its own, a box list's item (Voice Caddie LASER FIT 2 13098555543
#     "LASER FIT 2 / 클리너 / 충전케이블 / 사용설명서"): rechargeable. A "USB케이블" never counts (a data cable too)
_OCR_DRY_RE = re.compile(r"건전지|알카라인|(?<![A-Za-z0-9])(?-i:CR)-?\d{1,4}A?|(?<![A-Za-z0-9])(?-i:AAA?|LR\d{2})(?![A-Za-z0-9])",
                         re.I)
_OCR_LITHIUM_CELL_RE = re.compile(r"^\d[\d,.]*\s*mAh\s*(?:리튬|li-?ion|lithium)"
                                  r"|^(?:리튬\s*(?:이온|폴리머)?|li-?ion|lithium(?:[- ]ion)?)(?:\s*polymer)?\s*"
                                  r"(?:배터리|batter(?:y|ies))$", re.I)
_OCR_CAPACITY_RE = re.compile(r"\d\s*mAh", re.I)
_OCR_CHARGER_ITEM_RE = re.compile(r"^(?:USB\s*)?(?:(?-i:C)\s*타입\s*|type[-\s]?(?-i:C)\s*)?충전\s*(?:케이블|기|선)$", re.I)
# a case or a pocket for a rangefinder is no rangefinder (PING bags, "거리측정기 포켓", 2026-11-28); a feature word
# between them is skipped, and alone it is the device's ("거리측정기 마그네틱", "자석 부착형", "클립형", "케이스 포함":
# the review of 2026-11-28)
_FEATURES = r"(?:(?:정품|마그넷|마그네틱|자석|슬로프)\s*){0,2}"
_FOR_IT = (r"(?!\s*" + _FEATURES + r"(?:용|전용|포켓|파우치|케이스(?!\s*(?:포함|증정|구성|제공))|커버|홀더|수납|거치"
           r"|주머니|가방|백|클립(?!\s*형)|스트랩|벨트|보관|넣|pouch|case(?!\s+included)|holder|cover|pocket|strap"
           r"|mount))")
# a laser device ("레이저 거리 속도 측정기": Twohim TB-01 5015011468, the rangefinders' pilot of 5, 2026-11-29); a bare
# 레이저 never counts (welding, milling, PGM's bag named "레이저": 100249211:6502624011)
_LASER_RE = re.compile(r"(?:레이저\s*(?:거리\s*)?(?:속도\s*)?(?:측정기|포인터|레벨|빔|모듈|출력|등급|클래스)|거리\s*측정기"
                       # Naver's own attribute values, an item of a spec row's list: "종류:레이저형", "부가기능:충전식,
                       # 레이저사용, ..." (the rangefinders' pilot of 5, 2026-11-29)
                       r"|(?<=[:,])\s*레이저\s*(?:형|사용)\s*(?=,|$)"
                       r"|class\s*(?:[123][Ra]?|II|III|1M)\s*laser"
                       r"|laser\s*(?:range\s*finder|rangefinder|pointer|class|product))"
                       + _FOR_IT, re.I)
_RADIO_RE = re.compile(r"(?:블루투스|bluetooth|와이파이|wi-?fi|2\.4\s*GHz|전파\s*인증|(?<![A-Z])(?:R-[RC]-|MSIP-|KCC-)"
                       r"|무선\s*(?:이어폰|스피커|충전|리모컨|마이크|연결))" + _FOR_IT, re.I)
# 220 V stated (AC 220V, 220V 전용, 정격전압 220V): mains_220v, unless any text names another supply (100-240 V,
# 110 V, free volt, USB, 5 V). A plug or a cord word alone never holds (the review of 2026-11-28: "USB 전원 케이블
# (5V)", a net's "전원 코드 정리 밴드" were held)
_VOLT_220_RE = re.compile(r"(?<![\d.])(?:AC\s*)?220\s*(?:V|볼트)(?!\s*[~\-/]\s*240)", re.I)
_NOT_220_ONLY_RE = re.compile(r"100\s*[~\-]\s*240\s*V|110\s*V|프리\s*볼트|free\s*volt|USB|(?<![\d.])5\s*V(?![A-Za-z])",
                              re.I)
# the product is the battery itself: its title ends with the battery's noun, then only its cell size, capacity,
# count, a pack (1+1) or a colour (보조배터리 10000mAh 2개입, 건전지 AA 20개, 배터리 CR2: the review of 2026-11-28)
_BATTERY_TAIL = (r"(?:\s*(?:(?-i:AAA?|CR\d{1,4}A?|LR\d{2}|18650)|\d+\s*mAh|\d+\s*(?:개입|개|입|알|ea|pcs|p|팩|세트|구)"
                 r"|\d+\s*\+\s*\d+|세트|팩|묶음|화이트|블랙|그레이|실버|핑크|블루|네이비|레드|그린|베이지"
                 r"|white|black|gr[ae]y|silver|pink|blue|navy|red|green)){0,4}\s*$")
_BATTERY_TITLE_RE = re.compile(r"(?:보조\s*배터리|배터리\s*팩|건전지|배터리|밧데리|batter(?:y|ies)|power\s*bank)"
                               + _BATTERY_TAIL, re.I)
# another item joined before the battery: a set, the battery comes out and the rest is sold ("발열조끼 + 보조배터리 세트")
_JOINED_BEFORE_RE = re.compile(r"(?<!\d)\s*[+&]\s*(?!\d)")
# a feature of another product at the title's end, not the product: "선풍기 충전식 내장 배터리"
_FEATURE_BEFORE_RE = re.compile(r"(?:내장|일체|충전식|포함|용량|대용량)\s*(?:형|식)?\s*$")
_TAIL_BRACKETS_RE = re.compile(r"\s*[(\[][^()\[\]]*[)\]]\s*$")
# a description row about power: "Power Source | Battery Powered", "- 배터리 포함 : 아니요", "정격전압: 220V", a bare
# "Power | 3.7V Li-ion battery 1500mAh" (UNI-T LM800 8425170916's own spec table, 2026-11-30)
_ROW_RE = re.compile(r"^\s*[-•·*]?\s*\u200e?(?:배터리[^|:\n]{0,10}|건전지[^|:\n]{0,6}|전원[^|:\n]{0,6}|사용\s*전원"
                     r"|충전\s*방식|정격\s*전압|power(?:\s*(?:source|supply))?|batter(?:y|ies)[^|:\n]{0,20}|voltage)\s*[|:]\s*\u200e?.*$",
                     re.I | re.M)
# Agency 102086093's GOODS SPECIFICS rows on one line, joined by "; - " (Wilson 10036548809, 2026-11-28): one row each
_ONE_LINE_ROWS_RE = re.compile(r";\s*(?=[-•·*]\s)")
# a gift or a prize: the word names one only inside the gift's own bracket or clause ("+ 거리측정기 증정",
# "거리측정기(추첨)", "(사은품: 블루투스 스피커)", "[거리측정기 증정]"); a promo word of the product's own title is
# the shop's gift, not the device ("... 레이저 거리측정기 사은품증정", "... L6 정품 이벤트", "hands-free": the review
# of 2026-11-28)
_GIFT_WORD_RE = re.compile(r"증정|사은품|추첨|경품|이벤트|무료\s*제공|free\s+gift|for\s+free|\bgifts?\b", re.I)
# right after the device, one word between at most (not 사은품: "사은품 증정" is the shop's gift beside it)
_GIFT_NEXT_RE = re.compile(r"(?:\s+(?!사은품)[^\s+,/|()\[\]【】]{1,6})?\s*[(\[【]?\s*"
                           r"(?:증정|추첨|경품|무료\s*제공|free\s+gift|for\s+free|gift)", re.I)
_GIFT_LEAD_RE = re.compile(r"(?:사은품|증정품|경품|gift)\s*:", re.I)        # "사은품: 블루투스 스피커"
_CLAUSE_SEP_RE = re.compile(r"[+,/|]")
_OPEN, _CLOSE = "([【", ")]】"
# the spec rows of Naver's promotions: the gifts of a set ("사은품: ... 보이스캐디 거리측정기(추첨)", 젝시오14
# 101478380:13472156356, 2026-11-28), never the product (transform.HIDDEN_ROWS hides them too)
PROMO_ROWS = frozenset({"사은품", "이벤트"})
EVIDENCE_MAX = 80
REMOVED = ("removable",)                # the batteries the warehouse takes out (batteries_removed)


# ---- the screen ----

def rows(description: str | None) -> list[str]:
    """The description's power rows ("label | value" or "label : value", the label about power)."""
    return [m.group(0).strip() for m in _ROW_RE.finditer(_ONE_LINE_ROWS_RE.sub("\n", description or ""))]


def _snippet(text: str, m: "re.Match[str]") -> str:
    return text[max(0, m.start() - 20):m.end() + 40].strip()[:EVIDENCE_MAX]


def _bracket(text: str, start: int, end: int) -> str | None:
    """The content of the bracket the span sits in, None outside any."""
    depth, i = 0, start - 1
    while i >= 0:
        if text[i] in _CLOSE:
            depth += 1
        elif text[i] in _OPEN:
            if depth == 0:
                break
            depth -= 1
        i -= 1
    if i < 0:
        return None
    j = end
    depth = 0
    while j < len(text):
        if text[j] in _OPEN:
            depth += 1
        elif text[j] in _CLOSE:
            if depth == 0:
                return text[i + 1:j]
            depth -= 1
        j += 1
    return text[i + 1:]


def _gift(text: str, m: "re.Match[str]") -> bool:
    """The word names a gift or a prize, not the product: inside a bracket that is a gift ("[거리측정기 증정]"), a gift
    word right after it ("거리측정기(추첨)", "거리측정기 증정"), a clause led by "사은품:", or a clause after the first
    (a set's "+ ...") that names a gift."""
    if (inside := _bracket(text, m.start(), m.end())) is not None and _GIFT_WORD_RE.search(inside):
        return True
    if _GIFT_NEXT_RE.match(text, m.end()):
        return True
    seps = [s.end() for s in _CLAUSE_SEP_RE.finditer(text, 0, m.start())]
    head = seps[-1] if seps else 0
    nxt = _CLAUSE_SEP_RE.search(text, m.end())
    clause = text[head:nxt.start() if nxt else len(text)]
    return bool(_GIFT_LEAD_RE.search(text[head:m.start()]) or seps and _GIFT_WORD_RE.search(clause))


def _first(rx: "re.Pattern[str]", texts: list[tuple[str, str]]) -> PreparedPowerEvidence | None:
    for where, text in texts:
        if m := next((m for m in rx.finditer(text) if not _gift(text, m)), None):
            return {"where": where, "text": _snippet(text, m)}
    return None


def _picklist_overruled(every: list[tuple[str, str]]) -> tuple[str, PreparedPowerEvidence] | None:
    """(built_in | rechargeable, the row's evidence) when the only dry cell is Naver's battery attribute value (spec
    "배터리:AAA배터리") and another spec or notice row states a built-in battery or charging; None otherwise (a dry
    cell named in the title, an option, another row or a description row keeps "removable": both ship, the dry cells
    come out)."""
    def picklist(where: str, text: str) -> bool:
        return where == "spec" and text.split(":", 1)[0].strip() in PICKLIST_LABELS
    rest = [(w, t) for w, t in every if not picklist(w, t)]
    if _first(_REMOVABLE_RE, rest):
        return None
    rows = [(w, t) for w, t in rest if w in ("spec", "notice")]
    if hit := _first(_BUILT_IN_RE, rows):
        return "built_in", hit
    if hit := _first(_CHARGING_RE, [(w, _BARE_LIST_CHARGING_RE.sub(" ", t)) for w, t in rows]):
        return "rechargeable", hit
    return None


def overruled(power: Mapping[str, Any] | None) -> str | None:
    """The picklist dry cell screen() overruled (its evidence text), None when none was."""
    return next((e["text"] for e in (power or {}).get("evidence") or [] if e.get("where") == "spec_overruled"), None)


def image_battery(ocr_rows: Iterable[Iterable[str]]) -> tuple[str, list[PreparedPowerEvidence], bool] | None:
    """The battery the description images' labelled cells state (the OCR fallback of a battery_required category,
    transform.prepare): (removable | built_in | rechargeable, evidence where="description_image", mixed) or None. A
    row splits into cells on " / ", " | "; a label cell (배터리, 배터리 유형 / 용량, 건전지유형, 사용 전원, 전원, 전원공급,
    전력공급, 전원및배터리, 충전 방식, Battery type) makes the next cell its value ("건전지유형: 3볼트 ..." in one cell
    too), and a box-list line "CR2 배터리 1개" is a value. The regexes read the values only. mixed: the values name a
    dry cell and an accumulator (several models in one listing, 5959799571): removable, as screen() reads both. No
    labelled value: _image_accumulator's two unlabelled readings (a lithium cell with a capacity, a charging cable in
    the box), only when no cell names a dry cell."""
    values: list[str] = []
    every: list[str] = []                          # every cell, for the unlabelled readings (_OCR_DRY_RE)
    for row in (r for rows in ocr_rows for r in rows):
        cells = [c.strip() for c in _OCR_CELL_SPLIT_RE.split(str(row)) if c.strip()]
        every.extend(cells)
        for i, cell in enumerate(cells):
            if _OCR_BOX_LINE_RE.match(cell):
                values.append(cell)
            elif m := _OCR_LABEL_RE.match(cell):
                if m.group("value"):
                    values.append(m.group("value").strip())
                elif i + 1 < len(cells) and not _OCR_LABEL_RE.match(cells[i + 1]):
                    values.append(cells[i + 1])
    found: dict[str, PreparedPowerEvidence] = {}
    for v in values:                               # each value its first kind ("3볼트 리튬 건전지": a dry cell)
        for value, rx in (("removable", _REMOVABLE_RE), ("removable", _OCR_CELL_NAME_RE), ("built_in", _BUILT_IN_RE),
                          ("rechargeable", _OCR_ACCUMULATOR_RE)):
            if m := rx.search(v):
                found.setdefault(value, {"where": "description_image", "text": _snippet(v, m)})
                break
    if not found:
        return _image_accumulator(every)
    value = next(v for v in ("removable", "built_in", "rechargeable") if v in found)
    return value, list(found.values()), "removable" in found and len(found) > 1


def _image_accumulator(cells: list[str]) -> tuple[str, list[PreparedPowerEvidence], bool] | None:
    """image_battery's unlabelled readings (_OCR_LITHIUM_CELL_RE, _OCR_CHARGER_ITEM_RE): rechargeable, or None when
    any cell names a dry cell or nothing is read."""
    if any(_OCR_DRY_RE.search(c) for c in cells):
        return None
    if any(_OCR_CAPACITY_RE.search(c) for c in cells) and (
            lithium := next((c for c in cells if _OCR_LITHIUM_CELL_RE.search(c)), None)):
        return "rechargeable", [{"where": "description_image", "text": lithium[:EVIDENCE_MAX]}], False
    items = (i.strip() for c in cells for i in c.split(","))
    if charger := next((i for i in items if _OCR_CHARGER_ITEM_RE.match(i)), None):
        return "rechargeable", [{"where": "description_image", "text": charger}], False
    return None


def picklist_rebutted(power: PreparedPower | None,
                      image: tuple[str, list[PreparedPowerEvidence], bool] | None) -> PreparedPower | None:
    """The answer with the images' dry cell when screen() read an accumulator from Naver's battery picklist alone
    (its first evidence the spec row "배터리:내장배터리") and image_battery names a dry cell and nothing else; None
    otherwise. Mileseey PF210 7858513645 (the review of the 92 published, 2026-11-30): "배터리:내장배터리" and
    부가기능 "USB충전식" ticked, its images' spec table "Battery type / 3V,CR2 x 1" and "배터리함 / CR2-3V": a CR2,
    taken out. The picklist's evidence moves to "spec_overruled" (overruled() reads it). Called by transform.prepare
    for a battery_required category only; among fairwardgolf's 164 rangefinders it changes this one product."""
    ev = (power or {}).get("evidence") or []
    if not power or power.get("batteries") not in ("built_in", "rechargeable") or not ev or ev[0]["where"] != "spec" \
            or ev[0]["text"].split(":", 1)[0].strip() not in PICKLIST_LABELS:
        return None
    if not image or image[0] != "removable" or image[2]:
        return None
    out: PreparedPower = {**power}
    out["batteries"] = "removable"
    out["evidence"] = [*image[1], {"where": "spec_overruled", "text": ev[0]["text"]}, *ev[1:]]
    return out


def with_battery(power: PreparedPower | None, batteries: str,
                 evidence: list[PreparedPowerEvidence]) -> PreparedPower:
    """The answer with a battery found elsewhere (image_battery) and its evidence after the rest."""
    out: PreparedPower = {**(power or {})}
    out["batteries"] = batteries
    out["evidence"] = [*(out.get("evidence") or []), *evidence]
    return out


def screen(title: str | None, option_values: Iterable[str], spec_rows: Iterable[Mapping[str, Any]],
           notice_rows: Iterable[Mapping[str, Any]], description: str | None,
           left_out_options: Iterable[str] = ()) -> PreparedPower | None:
    """The product's power answer (the module docstring), None when no text says anything of power. `spec_rows` and
    `notice_rows`: {label, value} as collected (the specs answer's rows, details.notice.items). `left_out_options`:
    the option values of variants left out of the product (off-section), read only for a spare battery (_SPARE_RE,
    where "option"): the spare sold beside it says the device's cell comes out (5535728774, 2026-11-30)."""
    strong = [("title", title or "")] + [("option", str(v)) for v in option_values] \
        + [("spec", f"{r.get('label') or ''}:{r.get('value') or ''}") for r in spec_rows
           if str(r.get("label") or "").strip() not in PROMO_ROWS] \
        + [("notice", f"{r.get('label') or ''}:{r.get('value') or ''}") for r in notice_rows]
    weak = [("description_row", r) for r in rows(description)]
    strong = [(w, _NOT_INCLUDED_RE.sub(" ", t)) for w, t in strong if t.strip(": ")]
    weak = [(w, _NOT_INCLUDED_RE.sub(" ", t)) for w, t in weak]
    every = strong + weak
    spare = [("option", str(v)) for v in left_out_options]
    out: PreparedPower = {}
    evidence: list[PreparedPowerEvidence] = []
    for value, found in (("removable", lambda: _first(_REMOVABLE_RE, every) or _first(_SPARE_RE, spare)),
                         ("built_in", lambda: _first(_BUILT_IN_RE, every)),
                         ("rechargeable", lambda: _first(_CELL_RE, strong) or _first(_CELL_ROW_RE, weak))):
        if hit := found():
            out["batteries"] = value
            evidence.append(hit)
            break
    if out.get("batteries") == "removable" and not _first(_SPARE_RE, spare) and (
            overruled := _picklist_overruled(every)):
        out["batteries"], hit = overruled          # PICKLIST_LABELS: Naver's dry cell against a charging row
        evidence = [hit, {"where": "spec_overruled", "text": evidence[0]["text"]}]
    if hit := _first(_LASER_RE, every):
        out["laser"] = True
        evidence.append(hit)
    if hit := _first(_RADIO_RE, every):
        out["radio"] = True
        evidence.append(hit)
    if not any(_NOT_220_ONLY_RE.search(t) for _, t in every) and (hit := _first(_VOLT_220_RE, every)):
        out["mains"] = "220V"
        evidence.append(hit)
    if "batteries" in out:
        bare = title or ""
        while _TAIL_BRACKETS_RE.search(bare):
            bare = _TAIL_BRACKETS_RE.sub("", bare)
        if (m := _BATTERY_TITLE_RE.search(bare)) and not _FEATURE_BEFORE_RE.search(bare[:m.start()]) \
                and not _JOINED_BEFORE_RE.search(bare[:m.start()]):
            out["battery_only"] = True
            evidence.append({"where": "title", "text": _snippet(bare, m)})
    if not out:
        return None
    out["evidence"] = list({(e["where"], e["text"]): e for e in evidence}.values())
    return out


# the hold of each finding (transform.prepare; a category's CategoryRules.power_ok sells it anyway)
def holds(power: PreparedPower | None) -> list[tuple[str, str]]:
    """[(code, what)] the power answer holds, before the category's power_ok."""
    if not power:
        return []
    out = []
    if power.get("battery_only"):
        out.append(("battery_only", "the product is the battery itself: taken out, nothing is left to sell"))
    if power.get("laser"):
        out.append(("laser_device", "a laser device (FDA)"))
    if power.get("radio"):
        out.append(("radio_device", "a radio device: Bluetooth, Wi-Fi, a Korean radio certificate (FCC)"))
    if power.get("mains"):
        out.append(("mains_220v", "mains power at 220 V only"))
    return out


def batteries_removed(power: Mapping[str, Any] | None) -> bool:
    """The warehouse takes the batteries out and the description says so (shopify_payload.BATTERY_NOTE): dry cells
    or a loose battery; an accumulator in the device ships with it (2026-11-28)."""
    return (power or {}).get("batteries") in REMOVED


def battery_ships(power: Mapping[str, Any] | None) -> bool:
    """An accumulator ships inside the device (built_in, rechargeable): the description may say it is included."""
    return (power or {}).get("batteries") in ("built_in", "rechargeable")
