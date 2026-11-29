"""What powers a product: its batteries, a laser, a radio, mains-only 220 V (the owner 2026-11-28; the doc:
scripts/TRANSFORM.md "Power: batteries, lasers, radio, mains").

Pure, offline and shop-agnostic: no category data here (a category that sells a hold anyway names it in
transform_shops.CategoryRules.power_ok). The owner's rule (2026-11-28): a product whose batteries come out is sold,
the warehouse takes the batteries out before shipping and the description says they are not included ("сильно
категорично урезать такие товары не стоит"); a built-in battery, a laser device, a radio device and a mains-only
220 V device are held. So only words that say a battery cannot come out hold it: a rechargeable product with no word
on removability is `rechargeable_unknown`, published with the note, for the warehouse to look at.

Where a word counts (measured on fairwardgolf's 5,064 products, 2026-11-28): the title, the option values, the spec
rows, the notice rows (strong), and the description's "label | value" rows whose label is about power (weak). Prose
and the images' OCR never count: there a rangefinder is a pocket ("거리측정기 포켓", PING 100475938:4808380519), a
laser is the club's welding ("레이저 용접", 101435422:12769666975) and 충전 is a jacket's fill (충전재).

    screen(title, option_values, spec_rows, notice_rows, description) -> {
        "batteries": "removable" | "rechargeable_unknown" | "built_in", "laser": True, "radio": True,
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
# a battery said not to come out: only these words hold battery_built_in (the owner 2026-11-28: not too categorical)
_BUILT_IN_RE = re.compile(
    r"(?:내장|일체)\s*(?:형|식)?\s*(?:충전식\s*)?(?:리튬\s*(?:이온|폴리머)?\s*)?(?:배터리|밧데리)"
    r"|(?:배터리|밧데리)\s*(?:내장|일체형)|충전식\s*내장"
    r"|(?:배터리|밧데리)\s*(?:분리|교체|탈착)\s*(?:불가|안\s*됨|안\s*됩니다|되지\s*않)"
    r"|built[- ]?in\s+(?:rechargeable\s+)?(?:lithium[- ]ion\s+|li-?ion\s+|lithium\s+)?batter"
    r"|non[- ]?(?:removable|replaceable)\s+(?:[\w-]+\s+){0,2}batter"
    r"|batter(?:y|ies)\s+(?:is|are)\s+not\s+(?:removable|replaceable)", re.I)
# a dry cell or a battery said to come out: published with the note
_REMOVABLE_RE = re.compile(
    r"건전지"
    r"|(?<![A-Za-z0-9])(?-i:AAA?|CR\d{1,4}A?|LR\d{2}|18650)\s*"
    r"(?:건전지|배터리|전지|batter(?:y|ies)|[x×]\s*\d|\d\s*(?:개|ea|pcs))"
    r"|(?:배터리|batter(?:y|ies))\s*[:(]?\s*\d?\s*[x×]?\s*(?-i:AAA?|CR\d{1,4}A?|LR\d{2})(?![A-Za-z0-9])"
    r"|(?:교체|분리|탈착)\s*(?:형|식|가능)?\s*(?:배터리|밧데리)|(?:배터리|밧데리)\s*(?:교체|분리|탈착)\s*(?:가능|형|식)"
    r"|보조\s*배터리|(?:replaceable|removable)\s+batter", re.I)
# a battery of unknown kind (a rechargeable cell, a bare "battery"): published with the note, the warehouse looks;
# never 충전재 (fill)
_CELL_RE = re.compile(r"배터리|밧데리|리튬\s*(?:이온|폴리머)|충전\s*(?:식|기|케이블|시간|단자|포트)|USB\s*충전|\d\s*mAh"
                      r"|lithium|li-?ion|batter(?:y|ies)|rechargeable", re.I)
# the same in a description row, whose label already speaks of power: the row must name the cell
_CELL_ROW_RE = re.compile(r"lithium|li-?ion|\d\s*mAh|batter(?:y|ies)\s*(?:type|powered)|배터리\s*(?:용량|타입|종류)"
                          r"|리튬|충전식", re.I)
# a case or a pocket for a rangefinder is no rangefinder (PING bags, "거리측정기 포켓", 2026-11-28)
_FOR_IT = (r"(?!\s*(?:용|전용|포켓|파우치|케이스|커버|홀더|수납|거치|주머니|가방|백|클립|마그넷|마그네틱|자석|스트랩|벨트"
           r"|보관|넣|pouch|case|holder|cover|pocket|strap|mount))")
# a laser device; a bare 레이저 never counts (welding, milling, PGM's bag named "레이저": 100249211:6502624011)
_LASER_RE = re.compile(r"(?:레이저\s*(?:거리\s*)?(?:측정기|포인터|레벨|빔|모듈|출력|등급|클래스)|거리\s*측정기"
                       r"|class\s*(?:[123][Ra]?|II|III)\s*laser"
                       r"|laser\s*(?:range\s*finder|rangefinder|pointer|class|product))"
                       + _FOR_IT, re.I)
_RADIO_RE = re.compile(r"(?:블루투스|bluetooth|와이파이|wi-?fi|2\.4\s*GHz|전파\s*인증|(?<![A-Z])(?:R-[RC]-|MSIP-|KCC-)"
                       r"|무선\s*(?:이어폰|스피커|충전|리모컨|마이크|연결))" + _FOR_IT, re.I)
# 220 V stated (not a 100-240 V range): mains_220v; a plug or a mains cord counts only on a product with no battery
_VOLT_220_RE = re.compile(r"(?<![\d.])(?:AC\s*)?220\s*(?:V|볼트)(?!\s*[~\-/]\s*240)", re.I)
_PLUG_RE = re.compile(r"콘센트|전원\s*(?:코드|플러그|케이블)", re.I)
_FREE_VOLT_RE = re.compile(r"100\s*[~\-]\s*240\s*V|110\s*V|프리\s*볼트|free\s*volt", re.I)
# the product is the battery itself: its title ends with the battery's noun (보조배터리, 배터리 팩, 건전지 4개)
_BATTERY_TITLE_RE = re.compile(r"(?:보조\s*배터리|배터리\s*팩|건전지|배터리|밧데리|batter(?:y|ies)|power\s*bank)"
                               r"\s*(?:\d+\s*mAh)?\s*(?:\d+\s*(?:개|입|알|ea|pcs|p|팩|세트|구)|세트|팩|묶음)?\s*$", re.I)
# a feature of another product at the title's end, not the product: "선풍기 충전식 내장 배터리"
_FEATURE_BEFORE_RE = re.compile(r"(?:내장|일체|충전식|포함|용량|대용량)\s*(?:형|식)?\s*$")
_TAIL_BRACKETS_RE = re.compile(r"\s*[(\[][^()\[\]]*[)\]]\s*$")
# a description row about power: "Power Source | Battery Powered", "- 배터리 포함 : 아니요", "정격전압: 220V"
_ROW_RE = re.compile(r"^\s*[-•·*]?\s*\u200e?(?:배터리[^|:\n]{0,10}|건전지[^|:\n]{0,6}|전원[^|:\n]{0,6}|사용\s*전원"
                     r"|충전\s*방식|정격\s*전압|power\s*source|batter(?:y|ies)[^|:\n]{0,20}|voltage)\s*[|:]\s*\u200e?.*$",
                     re.I | re.M)
# a gift or a prize beside the word: "+ 거리측정기 증정", "거리측정기(추첨)", "사은품: 블루투스 스피커"
_GIFT_AFTER_RE = re.compile(r"[^,/+|]{0,10}?(?:증정|사은품|추첨|경품|이벤트|무료\s*제공|gift|free)", re.I)
_GIFT_BEFORE_RE = re.compile(r"(?:증정|사은품|경품|gift)\s*[:)\]]?[^,/+|]{0,8}$", re.I)
# the spec rows of Naver's promotions: the gifts of a set ("사은품: ... 보이스캐디 거리측정기(추첨)", 젝시오14
# 101478380:13472156356, 2026-11-28), never the product (transform.HIDDEN_ROWS hides them too)
PROMO_ROWS = frozenset({"사은품", "이벤트"})
EVIDENCE_MAX = 80
REMOVED = ("removable", "rechargeable_unknown")      # the batteries the warehouse takes out (batteries_removed)


# ---- the screen ----

def rows(description: str | None) -> list[str]:
    """The description's power rows ("label | value" or "label : value", the label about power)."""
    return [m.group(0).strip() for m in _ROW_RE.finditer(description or "")]


def _snippet(text: str, m: "re.Match[str]") -> str:
    return text[max(0, m.start() - 20):m.end() + 40].strip()[:EVIDENCE_MAX]


def _gift(text: str, m: "re.Match[str]") -> bool:
    """The word names a gift or a prize, not the product ("보이스캐디 거리측정기(추첨)" in a set's title)."""
    return bool(_GIFT_AFTER_RE.match(text[m.end():m.end() + 16])
                or _GIFT_BEFORE_RE.search(text[max(0, m.start() - 12):m.start()]))


def _first(rx: "re.Pattern[str]", texts: list[tuple[str, str]]) -> PreparedPowerEvidence | None:
    for where, text in texts:
        if m := next((m for m in rx.finditer(text) if not _gift(text, m)), None):
            return {"where": where, "text": _snippet(text, m)}
    return None


def screen(title: str | None, option_values: Iterable[str], spec_rows: Iterable[Mapping[str, Any]],
           notice_rows: Iterable[Mapping[str, Any]], description: str | None) -> PreparedPower | None:
    """The product's power answer (the module docstring), None when no text says anything of power. `spec_rows` and
    `notice_rows`: {label, value} as collected (the specs answer's rows, details.notice.items)."""
    strong = [("title", title or "")] + [("option", str(v)) for v in option_values] \
        + [("spec", f"{r.get('label') or ''}:{r.get('value') or ''}") for r in spec_rows
           if str(r.get("label") or "").strip() not in PROMO_ROWS] \
        + [("notice", f"{r.get('label') or ''}:{r.get('value') or ''}") for r in notice_rows]
    weak = [("description_row", r) for r in rows(description)]
    strong = [(w, _NOT_INCLUDED_RE.sub(" ", t)) for w, t in strong if t.strip(": ")]
    weak = [(w, _NOT_INCLUDED_RE.sub(" ", t)) for w, t in weak]
    every = strong + weak
    out: PreparedPower = {}
    evidence: list[PreparedPowerEvidence] = []
    for value, found in (("built_in", lambda: _first(_BUILT_IN_RE, every)),
                         ("removable", lambda: _first(_REMOVABLE_RE, every)),
                         ("rechargeable_unknown", lambda: _first(_CELL_RE, strong) or _first(_CELL_ROW_RE, weak))):
        if hit := found():
            out["batteries"] = value
            evidence.append(hit)
            break
    if hit := _first(_LASER_RE, every):
        out["laser"] = True
        evidence.append(hit)
    if hit := _first(_RADIO_RE, every):
        out["radio"] = True
        evidence.append(hit)
    if not any(_FREE_VOLT_RE.search(t) for _, t in every):
        if (hit := _first(_VOLT_220_RE, every)) or "batteries" not in out and (hit := _first(_PLUG_RE, every)):
            out["mains"] = "220V"
            evidence.append(hit)
    if "batteries" in out:
        bare = title or ""
        while _TAIL_BRACKETS_RE.search(bare):
            bare = _TAIL_BRACKETS_RE.sub("", bare)
        if (m := _BATTERY_TITLE_RE.search(bare)) and not _FEATURE_BEFORE_RE.search(bare[:m.start()]):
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
    if power.get("batteries") == "built_in":
        out.append(("battery_built_in", "a battery that does not come out"))
    if power.get("laser"):
        out.append(("laser_device", "a laser device (FDA)"))
    if power.get("radio"):
        out.append(("radio_device", "a radio device: Bluetooth, Wi-Fi, a Korean radio certificate (FCC)"))
    if power.get("mains"):
        out.append(("mains_220v", "mains power at 220 V only"))
    return out


def batteries_removed(power: Mapping[str, Any] | None) -> bool:
    """The warehouse takes the batteries out and the description says so (shopify_payload.BATTERY_NOTE): batteries
    that come out, or of a kind no text tells (the warehouse looks)."""
    return (power or {}).get("batteries") in REMOVED
