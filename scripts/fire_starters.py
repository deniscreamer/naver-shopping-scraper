"""Matches and lighters: never shipped abroad (the owner, 2026-12-07; ShopNShip's prohibited list, read 2026-12-06:
matches and lighters, research/candle-catalog shipping-restrictions.md). The doc: scripts/TRANSFORM.md "Matches and
lighters".

Two cases, as with the dry cells of power.py (the owner: "по аналогии как мы делали с батарейками"):
  - the product IS matches or a lighter: never taken; the category's title screen leaves it out
    (listing_title_rules.json, code fire_starter), so its page is never read;
  - matches or a lighter come WITH the product (a candle set "카드,엽서,성냥 포함", "향초 60g 2개+성냥 180개비"): the
    product is sold, the warehouse takes them out, the description says they are not included
    (shopify_payload.FIRE_STARTER_NOTE) and the model never says they are (describe HINTS "fire_starters_removed").
    A variant whose option value adds them ("성냥 추가", "캔들+성냥") is left out when other variants remain
    (transform._drop_fire_starter_rows).

Pure, offline and shop-agnostic: every shop (the ban is the forwarder's). Read in the title, the option values and the
spec and notice rows of the parcel's content or the product's name (_CONTENT_LABEL_RE), never a caution row or the
description prose (a candle's care text says to light it with a lighter or matches). The description images' OCR
lines and the description's typed lines only as a contents line (_IMAGE_CONTENT_RE: the word counted, "미니 성냥 1개", "성냥5p", or joined by "+" to
another item, "엽서+캔들라이터+카드"): 2026-12-07, the Christmas pilot of 30, two sets named their matches only there
(Ryublyu 6040874781 "...테이퍼초(레드)1p+성냥5p+솔방울1p+...", Ohzeti 5224132664 "제품 구성 ... 미니 성냥 1개").

    screen(title, option_values, spec_rows, notice_rows, image_lines, text_lines) -> {"items": [...], "evidence": [...]} | None
"""
import re
from typing import Any, Iterable, Mapping

from shop_types import PreparedFireStarters, PreparedPowerEvidence

EVIDENCE_MAX = 80

# matches: 성냥 (성냥개비, 미니성냥, 캔들매치), the English word (never "matched", "matcha")
_MATCHES_RE = re.compile(r"성냥|캔들\s*매치|(?<![a-z])match(?:es|box(?:es)?)(?![a-z])", re.I)
# a lighter: 라이터 (캔들라이터, 롱라이터), 점화기; never a tealight's misspelling "티라이터" (류블류샵's "캔들 티라이터 홀더",
# 2026-12-06), a highlighter (하이라이터) or a dry-touch fabric (드라이터치, 타이틀리스트 TSMP2272); the English word only as a candle or gas lighter ("lighter" alone is a
# weight in golf titles); a gas torch lighter, 화이어건 / 파이어건 (Lumie 9824649512's gift set "패키지박스+화이어건+디퍼",
# 2026-12-09)
_LIGHTER_RE = re.compile(r"(?<!티)(?<!하이)(?<!드)라이터|점화기|[화파]이어\s*건|(?:candle|gas|arc|electric|usb)[\s-]*lighters?(?![a-z])", re.I)


# the spec and notice rows read: what the parcel holds or what the product is named; never a caution row (a candle's
# notice says "light it with a lighter or matches": "취급시 주의사항", "사용방법")
_CONTENT_LABEL_RE = re.compile(r"구성|포함|내용물|세트|품목|품명|제품명|상품명|모델명")


# an OCR line of the description images that lists them as contents: the word with a count after it ("성냥5p", "미니
# 성냥 1개", "성냥 180개비") or "+" right beside it ("+성냥", "캔들라이터+카드"); a care line ("성냥이나 라이터로 불을
# 붙여") has neither
_FIRE_WORD = r"(?:성냥|캔들\s*매치|(?<!티)(?<!하이)(?<!드)라이터|점화기|[화파]이어\s*건)"
_IMAGE_CONTENT_RE = re.compile(rf"{_FIRE_WORD}[가-힣]{{0,2}}\s*\d+\s*(?:p|ea|개비|개|입|ps|pcs)?(?![\d])|\+\s*[가-힣 ]{{0,6}}"
                               rf"{_FIRE_WORD}|{_FIRE_WORD}\s*\+", re.I)

# ... never the matches the seller sells on their own, a spec line of its other goods (Ryublyu 5178380680's images list
# its coasters, postcards and "애프터글로우 성냥 / 박스8.5 x 3.5cm,성냥길이 7.5cm,성냥 45개")
_IMAGE_SOLD_ALONE_RE = re.compile(r"성냥\s*길이")


def _snippet(text: str, m: "re.Match[str]") -> str:
    return text[max(0, m.start() - 20):m.end() + 40].strip()[:EVIDENCE_MAX]


def items_in(text: str | None) -> list[str]:
    """The kinds named in one text: "matches", "lighter", in that order."""
    t = text or ""
    return [k for k, rx in (("matches", _MATCHES_RE), ("lighter", _LIGHTER_RE)) if rx.search(t)]


def screen(title: str | None, option_values: Iterable[str], spec_rows: Iterable[Mapping[str, Any]],
           notice_rows: Iterable[Mapping[str, Any]], image_lines: Iterable[str] = (),
           text_lines: Iterable[str] = ()) -> PreparedFireStarters | None:
    """What fire starters the product comes with ({"items", "evidence"}), None when no text names any. `text_lines`:
    the description's typed lines, read as the images' are, a contents line only (2026-12-07, the full Christmas job:
    Pepe Mood 5972841743 "크리스마스 틴케이스 캔들 2ea(레드, 그린) + 사용설명서 + 크리스마스 카드 + 성냥 + 선물포장"
    went out with no note)."""
    texts = [("title", title or "")] + [("option", str(v)) for v in option_values] \
        + [("spec", f"{r.get('label') or ''}:{r.get('value') or ''}") for r in spec_rows
           if _CONTENT_LABEL_RE.search(str(r.get("label") or ""))] \
        + [("notice", f"{r.get('label') or ''}:{r.get('value') or ''}") for r in notice_rows
           if _CONTENT_LABEL_RE.search(str(r.get("label") or ""))] \
        + [(where, str(line)) for where, lines in (("image", image_lines), ("description", text_lines)) for line in lines
           if _IMAGE_CONTENT_RE.search(str(line)) and not _IMAGE_SOLD_ALONE_RE.search(str(line))]
    found: dict[str, PreparedPowerEvidence] = {}
    for kind, rx in (("matches", _MATCHES_RE), ("lighter", _LIGHTER_RE)):
        for where, text in texts:
            if m := rx.search(text):
                found[kind] = {"where": where, "text": _snippet(text, m)}
                break
    if not found:
        return None
    return {"items": list(found), "evidence": list(found.values())}


def removed(fire: Mapping[str, Any] | None) -> bool:
    """The warehouse takes matches or a lighter out and the description says so."""
    return bool((fire or {}).get("items"))
