"""A candle holder's package from the size its seller states (2026-12-12, the Candle Accessories pilot of 30's review).

Why: every holder of 50003354 sat on its kind's default box (category_measures.json, the row's kinds), whatever its
page said. Pepe Mood's 6 x 6 cm glass taper holder ("지름 6, 높이 6, 홀지름 2cm", 7522073621) was boxed 170 x 110 x 100 mm
at 380 g like a 15 cm iron candlestick, and sold $244 for twelve; its 23 cm "앤틱 롱 테이퍼 촛대" L (7522020353) did not
fit that box. The sellers state the holder's outer size in the description's text or images:
  - labelled sides: "지름8cm / 높이15.5cm / 홀지름2.15cm", "지름 약 5.5cm, 높이 약 6cm", "윗 지름9cm,높이8cm로,",
    "가로7.5/세로9/높이13" under a "사이즈(cm)" row, "너비9x높이11";
  - a triple: "16 x 16 x 5.5cm내경7.5cm", "약 9 x 5 x 7.3 홀지름 2.4" under "사이즈(cm)", "8 * 8 *14cm", "약 14*14*1.5cm";
  - a pair, diameter x height: "약 12cm*1.5cm", "약 6*7cm", "약 13*1.5cm" (a square "약 11*11cm": its two sides);
  - one number under a size label: "크기 약 13cm" (a round tray's diameter; its height stays the kind's).
Not the holder's, never read: an opening or an inner diameter (홀지름, 홀 입구, 입구, 안지름, 내경, 내부 지름, a size
named by the candle it takes: "티라이트 홀더 지름 약 4.5cm" / "테이퍼캔들 홀더 지름 약 2.3cm", Fantastic Moment
5737918531), a line of two triples (the seller's banner of parcel sizes "12 x 22 x 6cm 18 x 23 x 9cm" on every
listing of 100212142), a box, a bag or a parcel, a range ("사이즈랜덤(13cm~25cm)"), the candle's size
("초 지름이 촛대보다 클 때"), another item's ("우드코스터 L사이즈"), a tolerance note.

The box is the size's sides + WRAP_MM each (a jar's 15 mm, jar_measures), longest first; a side the page does not
state keeps the kind's default (a round tray's "크기 약 13cm": its height). The product weight follows the size: the
kind's central weight times (the size's surface / the kind's reference piece's surface) ** WEIGHT_EXP, the reference
piece the kind's default box less the wrap (a holder of glass, ceramic or metal is a shell: its weight grows with its
surface, a small one's walls relatively thicker: the exponent under 1), inside the kind's low-high; the package
weight that + the kind's packing (central package - central product). Only with all three sides stated; only over
category defaults (a seller's stated weight or box stays).

A "사이즈 (cm)" block (the Candle Accessories 100's review, 2026-12-12): the header's cm holds for the rows under it,
each item's rows one size (its widest footprint, its tallest height); an item starts at a name row or a row of a whole
size. A numbered OCR row of item names over the row of their sizes is read cell by cell (Pepe Mood's collections).

Several sizes on one page: bound to the variants by the item their option names (a block's name row, "A type / ...",
a numbered cell), else by their size letter when the counts agree (S / M / L, 소 / 중 / 대),
else the largest for every variant when they share one footprint (the same diameter, heights the OCR partly lost:
7522020353's 23 / 17 cm, its 12 cm read "이12cm"), else none (a listing of different holders, 5738924480).

The review of the 63 of 24 new sources (2026-12-12): sides by their letters ("(W) 15 (L) 15 (H) 6cm"), a base's
diameter (밑면, 밑지름), a total length (총길이) or thickness (두께) as the height, a length beside a width, a width on
the row under a whole size, a lone 너비 under the spec row 형태 원형; "size" / "[ 사이즈 ]" / "종류 / 사이즈(cm)" headers;
a cross-sell's rows left out; bound by a colour in a bracket, "선택N)", the option's first word, a named footprint, the
page's one unnamed size for a variant no name fits. A pair read as diameter x height is flagged ("pair"): a flat
piece's two sides when tall (transform.FLAT_PAIR_MM).

Pure functions, no file and no network.
"""
import difflib
import re
from typing import Any, Mapping, Sequence

WRAP_MM = 15
WEIGHT_EXP = 0.75
SAME_MM = 5                                   # two sizes this close on every side are one
HORIZONTAL_MM = (25, 450)                    # a footprint under 2.5 cm is an add-on's ("1.5 x 1cm", 6284248255)
HEIGHT_MM = (5, 500)

_NUM = r"(\d{1,3}(?:\.\d{1,2})?)"            # 3 digits: a mm value ("지름 85mm 높이 120mm")
_UNIT = r"\s*(?:cm|㎝|센치|센티|mm|㎜)?"
# a label's bracketed qualifier before its number: "외경 (테두리 포함) 9", "내경 (테두리 제외) 8.2" (4788416445)
_LEAD = r"\s*(?:[(（][^)）\d]{0,12}[)）]\s*)?[:：]?\s*(?:약\s*)?"
# an opening, an inner or a candle's diameter: removed from the line before it is read
# "오목한 곳 지름 5": a plate's hollow (4249052159)
_INNER = re.compile(r"(?:오목한?\s*(?:곳|부분)?\s*(?:지름|직경)|홀\s*(?:입구\s*)?(?:지름|직경)|홀\s*입구|입구\s*(?:지름|직경)|입구|"
                    r"(?i:\bhole\s*(?:size|diameter|dia\.?)|\binner\s*diameter)|(?:바닥\s*)?안(?:\s*쪽)?\s*(?:지름|직경)|내경|내부\s*지름|구멍\s*(?:지름|직경|크기)?|홀(?!더))"
                    + _LEAD + _NUM + _UNIT, re.I)
# "긴막대초(지름3.5cm)": a candle the holder takes, named before its bracket (4800220385)
_CANDLE_SEGMENT = re.compile(r"티라이트|테이퍼|캔들|양초|(?<![가-힣])초(?![가-힣])|초\s*[(（]|심지")
# a candle's page (stated(candle=True), 2026-12-12, the Tapers pilot of 30): a segment naming a holder, a stand or a
# dish is not the candle's ("홀더 지름 6cm" beside a votive)
_HOLDER_SEGMENT = re.compile(r"홀더|촛대|받침|트레이|접시|돔|(?i:holder|stand|tray)")
_SKIP = re.compile(r"박스|상자|포장|택배|쇼핑\s*백|봉투|파우치|(?i:\bbag\b|\bbox\b|package|parcel)|랜덤|~|∼|오차|"
                   r"초\s*지름|[SMLX]\s*사이즈|(?<![가-힣])별도|추가\s*옵션|"
                   r"(?<![\w.])\d{1,3}(?:\.\d)?\s*(?:cm|㎝)?\s*-\s*\d")         # a range "지름 약 7-8cm" (4745688443)
_TRIPLE = re.compile(r"(?<![\d.])" + _NUM + _UNIT + r"\s*[x×*X]\s*(?:약\s*)?" + _NUM + _UNIT + r"\s*[x×*X]\s*(?:약\s*)?"
                     + _NUM + r"(?![\d.])", re.I)
_PAIR = re.compile(r"(?<![\d.x×*X])" + _NUM + _UNIT + r"\s*[x×*X]\s*(?:약\s*)?" + _NUM + r"(?![\d.])(?!\s*[x×*X])",
                   re.I)
# "총길이 10.5cm" (5430315812), "두께:0.5cm" (a coaster, 6284248255)
_HEIGHT = re.compile(r"(?:뚜껑\s*포함\s*)?(?:높이|총\s*길이|전체\s*길이|두께)" + _LEAD + _NUM, re.I)
# a base's diameter is a footprint ("밑면8cm", 9718261842; "밑지름7.5cm", 5430315812), "가로넓이10.5cm" a width
_HORIZONTAL = re.compile(r"(?:전체\s*|윗\s*)?(?:지름|직경)|외경|밑\s*(?:면|지름|직경)|바닥\s*(?:지름|직경)|"
                         r"(?:가로\s*)?넓이|너비|가로|세로|(?<![가-힣])폭|넓은\s*볼|윗\s*부분", re.I)
_ROUND = re.compile(r"지름|직경|외경|밑\s*면|넓은\s*볼|윗\s*부분")
# a side named by its letter: "(W) 15 (L) 15 (H) 6cm" (Honey Flamingo, 8868987945), "W8 x L8 x H12.5"
_LETTER_SIDE = re.compile(r"(?<![A-Za-z])\(?\s*([WLDH])\s*\)?(?![A-Za-z])\s*[:：]?\s*" + _NUM)
# a length beside a width is the other footprint side ("폭12cm,길이30cm", a long tray, 5423574387)
_LENGTH = re.compile(r"(?<![총체])(?<![총체]\s)길이" + _LEAD + _NUM)
_HORIZONTAL_NUM = re.compile("(" + _HORIZONTAL.pattern + ")" + _LEAD + _NUM, re.I)
_SIZE_LABEL = re.compile(r"크기|사이즈|(?i:\bsize\b)")
# a size label alone on its row: "사이즈 (cm)", "[ 사이즈 ]" (Dear My Candle), "size" (Allure Room), a column's
# label before it ("종류 / 사이즈(cm)", 4761040584)
_LABEL_ONLY = re.compile(r"^\s*(?:[가-힣]{1,4}\s*/\s*)?[\[【]?\s*(?:크기|사이즈|(?i:size))\s*(?:\((?:±\s*)?cm\))?\s*[\]】]?"
                         r"\s*[:：]?\s*$")
_CM_HEADER = re.compile(r"\((?:±\s*)?cm\)", re.I)
_ONE = re.compile(r"(?<![\d.x×*X])(?:약\s*)?" + _NUM + r"\s*(?:cm|㎝)(?![\d.x×*X])", re.I)
_LETTERS = (("S", "M", "L"), ("S", "M", "L", "XL"), ("소", "중", "대"), ("SMALL", "MEDIUM", "LARGE"))


_OWN_UNIT = re.compile(r"\s*(cm|㎝|센치|센티|mm|㎜)", re.I)
# a triple _TRIPLE cannot read ("120 x 85 x 60 mm" before 3 digits were read, "1,200 x ..."): no pair is read from it
_ANY_TRIPLE = re.compile(r"\d+(?:[.,]\d+)?" + _UNIT + r"\s*[x×*X]\s*(?:약\s*)?\d+(?:[.,]\d+)?" + _UNIT
                         + r"\s*[x×*X]\s*(?:약\s*)?\d", re.I)
# a pair under a footprint's shape is its two sides, not a diameter x height ("육각형 약 11*10cm", 5738924480)
_SHAPE = re.compile(r"(?:직?사각|육각|팔각|오각|삼각)\s*형?|타원")
# a lone measure row: one of a drawing's bare numbers, never the one size of a label above it (7608297059's "13cm")
_BARE = re.compile(r"^\s*(?:약\s*)?\d{1,3}(?:\.\d{1,2})?\s*(?:cm|㎝|mm|㎜)\s*\|?\s*$", re.I)
_HEIGHT_WORD = re.compile(r"높이|두께")
_NAME_PREFIX = re.compile(r"^\s*([^\d/:：|]{1,20}?)\s*(?:[/:：]|\s[-–]\s)\s*(?=\S*.*\d)")   # "홀더 - 지름 ..."
# a size keyed by the option it describes: "선택1)가로3.5cm*높이11cm" (2391550531)
_CHOICE = re.compile(r"(?:선택|옵션)\s*(\d{1,2})\s*\)")
# a seller's cross-sell after the product ("함께 사용하기 좋은 추가 상품": a lace mat 30 x 20 cm, 9403605734): the
# rest of that image or text states other goods' sizes
_OTHER_GOODS = re.compile(r"함께\s*(?:사용하기\s*좋은|구매|쓰기\s*좋은)|추가\s*(?:구성\s*)?상품|(?i:add\s*option)")
# the product's spec row of its shape: a round one's lone 너비 is its diameter ("형태 원형", 4866240251)
_ROUND_SPEC = re.compile(r"^\s*형태\s*[:：]?\s*원형\s*$")
# a "사이즈 (cm)" block (2026-12-12, the Candle Accessories 100's review: Pepe Mood writes every size so, 13 of 38
# drafts on the default box): "사이즈 (cm) / 지름 9.5 / 높이 1.5 / 재질 / 유리" (4788433987), names or size letters
# between the items ("S / 지름 8 높이 8.5 홀지름 2.2 / M / ...", 7516764943; "롱 필라 / 지름 6 / 높이 29 / ...",
# 6220890543), the parts of one ("받침 : 지름 9.5 높이 1.2 / 뚜껑 : 지름 7.1 높이 8.5 / 제품 전체 높이 9", 4341026719).
# The header's cm holds for every row under it until a row of another label (재질, 무게, 컬러) or a long one.
_BLOCK_END = re.compile(r"^\s*[\[【]?\s*(?:재질|소재|컬러|색상|무게|중량|원산지|구성|제조|용량|주의|유의|원료|구매|배송|포장|"
                        r"(?i:material|colou?r|weight|detail))")
_BLOCK_ROWS = 30
_ITEM_CHARS = 30                              # a name row's most characters; a longer row without a number ends it
_NUMBERED_NAME = re.compile(r"^\s*\d{1,2}\s*\.\s*[가-힣]")     # "1.엣지 타원형 석고트레이 L size"
_NAME_CHARS = 20                              # a short row with no number names the size rows under it
_PART = re.compile(r"^\s*(?:받침|뚜껑|본체|몸체|유리\s*돔|글라스\s*돔|돔|덮개|손잡이|제품\s*)?\s*(?:받침|뚜껑|덮개|전체|총)")
# a numbered row of item names, its sizes on the row under it, cell by cell (Pepe Mood's collections, 5477685387:
# "5.별 유리 테이퍼 촛대 / 6.툴립 글라스 홀더" over "사이즈(cm)지름5높이 5.5 / 사이즈(cm)지름7높이6.5")
_NAME_CELL = re.compile(r"^\s*\d{1,2}\s*(?:\.?\s*[가-힣A-Za-z]|\.\s*\d\s*[구개])")       # "2.2구유리 촛대" (5407284996)
_MID_NUMBER = re.compile(r"(?<=[^\d\s./])(?=\d{1,2}\.\D)")


def _mm(text: str, m: "re.Match[str]", group: int, scale: float) -> float:
    """A number in mm by the unit written right after it, else the line's ("지름 6cm 높이 45mm": 60 and 45)."""
    unit = _OWN_UNIT.match(text, m.end(group))
    if unit:
        return float(m.group(group)) * (1.0 if unit.group(1).lower() in ("mm", "㎜") else 10.0)
    return float(m.group(group)) * scale


def _scale(line: str, above: str) -> float | None:
    """The line's unit in mm: cm (10) where the line says cm or the row above it is a "(cm)" label, mm (1) where
    only mm is said; None: no unit (a bare number is no size)."""
    low = line.lower()
    if re.search(r"cm|㎝|센치|센티", low) or _CM_HEADER.search(above) or _CM_HEADER.search(line):
        return 10.0
    if re.search(r"mm|㎜", low):
        return 1.0
    return None


def _name(line: str) -> str | None:
    """The item a size line names before its "/" or ":" ("A type / 지름 약 9cm", "S : 지름 8 높이 13"), else None."""
    choice = _CHOICE.search(line)
    if choice:
        return f"선택{choice.group(1)}"
    m = _NAME_PREFIX.match(line)
    if not m or _SIZE_LABEL.search(m.group(1)) or _HORIZONTAL.search(m.group(1)) or _HEIGHT_WORD.search(m.group(1)):
        return None
    return m.group(1).strip()


def _line_size(line: str, above: str, unit: float | None = None, round_: bool = False,
               candle: bool = False) -> dict[str, Any] | None:
    """One line's statement of the holder's outer size: {"sides": [a, b, c] mm (None for a side not stated),
    "quote", "name" (the item it names first, or None)}; None when the line states none. `unit`: the mm of a number
    with no unit of its own (a "사이즈 (cm)" block's rows), else such a line states none; `round_`: the product's
    shape is round (a lone 너비 is its diameter)."""
    if not line or _SKIP.search(line) or len(_TRIPLE.findall(line)) > 1:
        return None
    scale = _scale(line, above) or unit
    if scale is None:
        return None
    got = _line_sides(line, above, scale, round_, candle)
    if not got:
        return None
    name = _name(line)
    if candle and name is None:
        # a candle's row named by its words before the size: "가는 트위스트 약 1.9*19cm" / "굵은 트위스트 약
        # 1.9*18cm" (5832804604), bound by the option's first word
        lead = _LEAD_WORDS.match(line)
        name = lead.group(1).strip() if lead and not _SIZE_LABEL.search(lead.group(1)) \
            and not _HORIZONTAL.search(lead.group(1)) and not _HEIGHT_WORD.search(lead.group(1)) else None
    return {**got, "name": name}


def _line_sides(line: str, above: str, scale: float, round_: bool = False,
                candle: bool = False) -> dict[str, Any] | None:
    if candle and _HOLDER_SEGMENT.search(line) and not _CANDLE_SEGMENT.search(line):
        return None                               # a holder's line on a candle's page, its height too
    if candle:
        # a weight times a count is no size ("[중량]13g*50P", 4178839085), nor a phone or a post code
        line = re.sub(r"\d+(?:\.\d)?\s*g\s*[x×*X]\s*\d+\s*(?:P|pcs|개|입)?|\(\d{5}\)|\d{2,3}-\d{3,4}-\d{4}", " ", line,
                      flags=re.I)
    text = _INNER.sub(" ", line)
    lettered = {m.group(1).upper(): _mm(text, m, 2, scale) for m in _LETTER_SIDE.finditer(text)}
    if len(lettered) >= 2 and {"W", "H"} & set(lettered):
        depth = lettered.get("L", lettered.get("D"))
        return {"sides": [lettered.get("W", depth), depth if "W" in lettered else None, lettered.get("H")],
                "quote": line}
    # a segment that names a candle ("티라이트 홀더 지름 약 4.5cm") is the opening it takes; a candle's own page
    # (`candle`) reads the candle, never a holder's segment
    text = " / ".join(s for s in re.split(r"[/,，]", text)
                      if not (_HOLDER_SEGMENT if candle else _CANDLE_SEGMENT).search(s))
    tri = _TRIPLE.search(text)
    if tri:
        a, b, c = (_mm(text, tri, i, scale) for i in (1, 2, 3))
        return {"sides": [a, b, c], "quote": line}
    if _ANY_TRIPLE.search(text):
        return None
    height = [_mm(text, m, 1, scale) for m in _HEIGHT.finditer(text)]
    found: dict[str, list[float]] = {}
    for m in _HORIZONTAL_NUM.finditer(text):
        label = "depth" if "세로" in m.group(1) else "round" if _ROUND.search(m.group(1)) else "across"
        found.setdefault(label, []).append(_mm(text, m, 2, scale))
    if height or found:
        if len(set(height)) > 1:
            return None
        h = height[0] if height else None
        w = max(found["across"]) if "across" in found else None
        dp = max(found["depth"]) if "depth" in found else None
        if w is not None and dp is None:
            length = [_mm(text, m, 1, scale) for m in _LENGTH.finditer(text)]
            dp = max(length) if length else None
        if "round" in found:                      # a diameter: a round footprint (a width beyond it: "가로 14 밑지름9")
            d = max(found["round"])
            return {"sides": [max(d, w or 0), d, h], "quote": line}
        if round_ and w is not None and dp is None:   # a round piece's 너비 (형태 원형)
            return {"sides": [w, w, h], "quote": line}
        # "가로 26, 높이 27cm" (a 3-arm candelabra, 7521215778): a width alone, its depth not stated; a depth alone
        # keeps its slot (a block's "가로 13.2 / 세로 13.5" rows merge, 5893643744): _lone moves it for one line
        return {"sides": [w, dp, h], "quote": line}
    pair = _PAIR.search(text)
    if pair:
        a, b = _mm(text, pair, 1, scale), _mm(text, pair, 2, scale)
        if a == b or _SHAPE.search(text):           # a footprint: "사각형 약 11*11cm", "육각형 약 11*10cm"
            return {"sides": [max(a, b), min(a, b), None], "quote": line}
        # "pair": read as diameter x height, a flat piece's two sides when tall (transform.FLAT_PAIR_MM)
        return {"sides": [a, a, b], "quote": line, "pair": True}
    one = list(_ONE.finditer(text))
    if len(one) == 1 and (_SIZE_LABEL.search(text) or _LABEL_ONLY.match(above)):
        a = _mm(text, one[0], 1, scale)
        return {"sides": [a, a, None], "quote": line}
    return None


CANDLE_MM = 10              # a candle's footprint from 1 cm (a 2 cm taper; a holder's from HORIZONTAL_MM)


def _plausible(sides: Sequence[float | None], candle: bool = False) -> bool:
    a, b, c = sides
    low = CANDLE_MM if candle else HORIZONTAL_MM[0]
    return all(x is None or low <= x <= HORIZONTAL_MM[1] for x in (a, b)) \
        and (c is None or HEIGHT_MM[0] <= c <= HEIGHT_MM[1]) and (a is not None or c is not None)


def _same(x: Sequence[float | None], y: Sequence[float | None]) -> bool:
    return all(p is None or q is None or abs(p - q) <= SAME_MM for p, q in zip(x, y))


def _merged(name: str | None, rows: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """One item's size from its rows: the widest footprint ("윗 지름 5 / 밑 지름 5.8"), the tallest height ("제품
    전체 높이 9" over its lid's 8.5); None when no row states one or the result is not a holder's."""
    if not rows:
        return None
    sides = [max((r["sides"][i] for r in rows if r["sides"][i] is not None), default=None) for i in range(3)]
    if sides[0] is None and sides[1] is not None:
        sides = [sides[1], None, sides[2]]
    if not _plausible(sides):
        return None
    name = name or next((r["name"] for r in rows if r.get("name")), None)
    quote = " / ".join(dict.fromkeys(r["quote"] for r in rows))
    out = {"sides": sides, "quote": f"{name}: {quote}" if name and not quote.startswith(name) else quote, "name": name}
    if len(rows) == 1 and rows[0].get("pair"):
        out["pair"] = True
    return out


def _block(flat: Sequence[str], start: int, unit: float | None = 10.0,
           round_: bool = False) -> tuple[list[dict[str, Any]], int]:
    """A "사이즈 (cm)" block from the row after its header: (each item's size, the index after the block). An item
    starts at a name row (no number: "S", "롱 필라") or at a row stating a footprint once the item has a footprint
    and a height, or at a row naming its own item ("베이직 M : 지름 10", 5143168604); a part's row ("뚜껑 : ...",
    "제품 전체 높이 9") stays in its item. `unit`: the header's (a "size" or "[ 사이즈 ]" header without "(cm)": None,
    each row's own unit)."""
    items: list[tuple[str | None, list[dict[str, Any]]]] = [(None, [])]
    above, i = flat[start - 1], start
    while i < len(flat) and i - start < _BLOCK_ROWS:
        line = flat[i]
        if not line:
            i += 1
            continue
        if _BLOCK_END.match(line) or _LABEL_ONLY.match(line) or _NAME_CELL.match(line) and "/" in line:
            break
        if not re.search(r"\d", line) or _NAME_CELL.match(line) and "/" not in line \
                and _line_size(line, above, unit=unit) is None:     # "1. 클래식 촛대-라지" (4761040584)
            if len(line) > _ITEM_CHARS:
                break
            items.append((line, []))
        elif not (_BARE.match(line) and i + 1 < len(flat) and _BARE.match(flat[i + 1])):   # a drawing's column
            got = _line_size(line, above, unit=unit, round_=round_)
            if got is None and len(line) > _ITEM_CHARS:
                break
            if got:
                name, rows = items[-1]
                whole = rows and any(r["sides"][0] is not None for r in rows) \
                    and any(r["sides"][2] is not None for r in rows)
                if got["name"] and rows and not _PART.match(line):
                    items.append((got["name"], [got]))
                # a row of a whole size starts the next item; a footprint alone stays in this one (its widest)
                elif whole and got["sides"][0] is not None and got["sides"][2] is not None and not _PART.match(line):
                    items.append((None, [got]))
                else:
                    rows.append(got)
        above = line
        i += 1
    return [s for s in (_merged(n, rows) for n, rows in items) if s], i


def _cells(line: str, names: bool) -> list[str]:
    parts = re.split(r"\s*/\s*", line)
    if names:
        parts = [c for p in parts for c in _MID_NUMBER.split(p)]
    return [p.strip() for p in parts if p.strip()]


def _columns(flat: Sequence[str], i: int, round_: bool = False) -> tuple[list[dict[str, Any]], int] | None:
    """A numbered row of item names and the rows of their sizes under it, cell by cell: (each named size, the index
    after them), or None when the row is not one."""
    names = _cells(flat[i], True)
    if not names or not all(_NAME_CELL.match(c) and len(c) <= 40 and not _HORIZONTAL.search(c)
                            and not _HEIGHT_WORD.search(c) for c in names):
        return None
    rows: list[list[dict[str, Any]]] = [[] for _ in names]
    cm = [False] * len(names)                 # a column's own "사이즈(cm)" label row over its sizes (5407284996)
    j = i + 1
    while j < len(flat) and j - i <= 4:
        line = flat[j]
        if line and (_NAME_CELL.match(line) or _BLOCK_END.match(line)):
            break
        cells = _cells(line, False) if re.search(r"\d", line or "") else []
        labels = _cells(line, False) if line and not re.search(r"\d", line) else []
        if labels and len(labels) == len(names) and all(_LABEL_ONLY.match(c) and _CM_HEADER.search(c) for c in labels):
            cm = [True] * len(names)
        if line and cells and len(cells) != len(names):
            break
        for k, cell in enumerate(cells):
            got = _line_size(cell, cell, unit=10.0 if rows[k] or cm[k] else None, round_=round_)
            if got:
                rows[k].append(got)
        j += 1
    if not rows[0]:
        return None
    return [s for s in (_merged(n, r) for n, r in zip(names, rows)) if s], j


def stated(lines: Sequence[str], candle: bool = False) -> list[dict[str, Any]]:
    """The holder sizes the lines state, in order, one per line that states one (partial sides as None); the items
    of a "사이즈 (cm)" block and of a numbered row of names one each, named. `candle` (50003353's candles,
    2026-12-12): the candle's own size, never a holder's segment; a line listing several sizes after one label
    ("Dimensions / 7 x 13/7  x 20/7  x 25.5 cm", "M (2 x 11CM) /L (2 x 22CM)") one size each, in order."""
    out, above = [], ""
    pieces = [(n, part.strip()) for n, text in enumerate(lines) for part in (text or "").split("\n")]
    round_ = any(_ROUND_SPEC.match(p) for _, p in pieces)
    # a cross-sell's rows, from its header row to the next size label or numbered name alone on its row, are other
    # goods' (a note "해당 상품은 [추가상품]에서 구매하실 수 있습니다." is no header: 9224570494)
    flat, other = [], False
    for _, p in pieces:
        other = bool(_OTHER_GOODS.search(p)) and len(p) <= _NAME_CHARS + 5 \
            or other and not _LABEL_ONLY.match(p) and not _NUMBERED_NAME.match(p)
        flat.append("" if other else p)
    i, name_above, last = 0, None, -2
    while i < len(flat):
        line = flat[i]
        columns = _columns(flat, i, round_) if _NAME_CELL.match(line) else None
        if columns:
            out.extend(columns[0])
            i, above = columns[1], flat[columns[1] - 1]
            continue
        if _LABEL_ONLY.match(line):
            items, end = _block(flat, i + 1, 10.0 if _CM_HEADER.search(line) else None, round_)
            if items or _CM_HEADER.search(line):
                out.extend(items)
                i, above = end, line
                continue
        listed = _listed(line, above) if candle else None
        if listed:
            out.extend(listed)
            above, last, i = line, i, i + 1
            continue
        got = _line_size(line, above, round_=round_, candle=candle)
        if got and got["sides"][0] is None and got["sides"][1] is not None:       # a depth alone: one footprint side
            got = {**got, "sides": [got["sides"][1], None, got["sides"][2]]}
        if line and not re.search(r"\d", line) and len(line) <= _NAME_CHARS and not _LABEL_ONLY.match(line) \
                and not _BLOCK_END.match(line):
            name_above = line                     # "펌킨 캔들홀더" over its rows (9984426899)
        if got and not got["name"] and name_above:
            got = {**got, "name": name_above}
        if got and out and last == i - 1 and got["sides"][1] is None and got["sides"][2] is None \
                and None not in out[-1]["sides"]:
            # a width on the row under a whole size widens it ("밑면9cm" then "가로넓이10.5cm", 9984426899)
            prev = out[-1]
            out[-1] = {**prev, "sides": [max(prev["sides"][0], got["sides"][0]), *prev["sides"][1:]],
                       "quote": prev["quote"] + " / " + line}
            above, i = line, i + 1
            continue
        # a lone number a label row alone licenses, the next row another lone number: a drawing's column
        if got and _LABEL_ONLY.match(above) and not _SIZE_LABEL.search(line) and i + 1 < len(flat) \
                and _BARE.match(flat[i + 1]):
            got = None
        above = line or above
        if got and _plausible(got["sides"], candle):
            out.append(got)
            last = i
        i += 1
    return out


# a line listing two sizes or more, each a pair or a triple with or without its own unit, the unit at the end or
# after each: "Dimensions / 7 x 13/7  x 20/7  x 25.5 cm" (Vermeer 8581270654), "M (2 x 11CM) /L (2 x 22CM)"
# (Lyublyu 4542646701), "SIZE:소-58 x 58 x 168mm | 대 | 1-68 x 68 x 198mm" (2343650519)
_LISTED_SIZE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,2})?)\s*(?:cm|mm)?\s*[x×*X]\s*(\d{1,3}(?:\.\d{1,2})?)"
                          r"(?:\s*(?:cm|mm)?\s*[x×*X]\s*(\d{1,3}(?:\.\d{1,2})?))?(?![\d.])", re.I)


_SKIP_WORDS = re.compile(r"박스|상자|포장|택배|쇼핑\s*백|봉투|파우치|(?i:\bbag\b|\bbox\b|package|parcel)|홀더|촛대")


_LEAD_WORDS = re.compile(r"^\s*([가-힣A-Za-z][가-힣A-Za-z\s]{0,18}?)\s*(?:약\s*)?(?=\d)")


def _listed(line: str, above: str) -> list[dict[str, Any]] | None:
    """A candle line's list of sizes (_LISTED_SIZE), each a pair (diameter x height) or a triple, None: fewer than
    two, a box's or a parcel's line (_SKIP), or no unit."""
    if not line or _SKIP_WORDS.search(line):
        return None
    found = list(_LISTED_SIZE.finditer(line))
    scale = _scale(line, above)
    # each after a "/" or "|" (never the parcel banner's "12 x 22 x 6cm 18 x 23 x 9cm", sizes side by side)
    if len(found) < 2 or scale is None or any(not re.search(r"[/|]", line[x.end():y.start()])
                                              for x, y in zip(found, found[1:])):
        return None
    if re.search(r"mm", line, re.I) and not re.search(r"cm|㎝", line, re.I):
        scale = 1.0
    out = []
    for m in found:
        nums = [float(g) * scale for g in m.groups() if g is not None]
        sides: list[float | None] = [nums[0], nums[1], nums[2]] if len(nums) == 3 else [nums[0], nums[0], nums[1]]
        if not _plausible(sides, True):
            return None
        out.append({"sides": sides, "quote": line, "name": None})
    return out


def _whole(sizes: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The distinct sizes with three sides: whole ones, and partial ones filled from the others (a line of the
    diameter and a line of the height, "지름 약 5.2cm" / "높이 약 3.3cm", 5865956020); a partial one agreeing with a
    whole one adds nothing."""
    whole = [s for s in sizes if None not in s["sides"]]
    partial = [s for s in sizes if None in s["sides"]]
    distinct: list[dict[str, Any]] = []
    for s in whole:
        if not any(_same(s["sides"], d["sides"]) for d in distinct):
            distinct.append(s)
    rest = [p for p in partial if not any(_same(p["sides"], d["sides"]) for d in distinct)]
    feet = {(p["sides"][0], p["sides"][1]) for p in rest if p["sides"][0] is not None}
    heights = sorted({p["sides"][2] for p in rest if p["sides"][2] is not None})
    if len(feet) == 1 and heights and not any(p["sides"][0] is not None and p["sides"][2] is not None for p in rest):
        a, b = feet.pop()
        b = a if b is None else b                # one footprint side ("가로 5cm"): a round or square piece
        quote = " / ".join(dict.fromkeys(p["quote"] for p in rest))
        for h in heights:
            distinct.append({"sides": [a, b, h], "quote": quote})
    elif distinct and heights and not feet and all(_same(d["sides"][:2], distinct[0]["sides"][:2]) for d in distinct):
        a, b = distinct[0]["sides"][:2]
        for h in heights:
            if not any(_same([a, b, h], d["sides"]) for d in distinct):
                distinct.append({"sides": [a, b, h], "quote": " / ".join(p["quote"] for p in rest)})
    return distinct


def _letter(options: Sequence[str]) -> str | None:
    words = {w.strip().upper() for o in options for w in re.split(r"[\s/()\[\]]+", o or "") if w.strip()}
    found = {w for letters in _LETTERS for w in letters if w in words}
    return found.pop() if len(found) == 1 else None


def _norm(text: str) -> str:
    return re.sub(r"[\s\[\]()（）._\-·,]+", "", re.sub(r"^\s*\d{1,2}\s*\.?\s*", "", text or "")).lower()


def _number(text: str) -> str | None:
    m = re.match(r"^\s*(\d{1,2})\s*(?:\.|(?=[가-힣]))", text or "")
    return m.group(1) if m else None


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


# how an option names a stated item, the surest first: the same words; the same number and alike words (the OCR's
# "6.툴립 글라스 홀더" for "6.튤립 티라이트 글라스 홀더"); one inside the other ("아기사슴 테이퍼 촛대 (브라운)"); alike
def _first(text: str) -> str:
    words = re.split(r"[\s\-–/()（）\[\]]+", re.sub(r"^\s*\d{1,2}\s*\.?\s*", "", text or "").strip())
    return words[0].lower() if words else ""


_CHOICE_NAME = re.compile(r"^선택(\d{1,2})$")


def _brackets(text: str) -> list[str]:
    return re.findall(r"[(（]([^)）]{1,12})[)）]", text or "")


_NAME_TIERS = (
    lambda o, n: _norm(o) == _norm(n),
    # a colour option named in the item's bracket: "핑크" -> "2.버섯 티라이트 홀더(핑크)" (10563218369)
    lambda o, n: any(_norm(o) == _norm(b) for b in _brackets(n)),
    lambda o, n: _number(o) is not None and _number(o) == _number(n) and _ratio(_norm(o), _norm(n)) >= 0.5,
    lambda o, n: min(len(_norm(o)), len(_norm(n))) >= 3 and (_norm(n) in _norm(o) or _norm(o) in _norm(n)),
    lambda o, n: min(len(_norm(o)), len(_norm(n))) >= 4 and _ratio(_norm(o), _norm(n)) >= 0.8,
    # the same first word: "펌킨-브라운" -> "펌킨 캔들홀더" (9984426899)
    lambda o, n: len(_first(o)) >= 2 and _first(o) == _first(n),
)


def _by_names(sizes: Sequence[dict[str, Any]], variants: Sequence[Sequence[str]]) -> list[dict[str, Any] | None] | None:
    """Each variant's size by the item its option names ("A type" -> "A type / 지름 약 9cm, 높이 약 1.5cm"), the
    surest tier that finds any, one distinct size or none; None when two named sizes are not there or no variant is
    named. A named size is whole or its whole footprint (a plaster tray's "가로17.5cm*세로9cm" under its name,
    9224570494: its height the kind's); a variant no name fits takes the one unnamed whole size when the page
    states one first (the mushroom holder's own "지름10.7 / 높이16" over its other colours' rows, 10563218369)."""
    named = [s for s in sizes if s.get("name") and s["sides"][0] is not None
             and (s["sides"][1] is not None or s["sides"][2] is not None)]
    if len({tuple(s["sides"]) for s in named}) < 2:
        return None
    choices = [c for c in (_CHOICE_NAME.match(s["name"]) for s in named) if c]
    if len(choices) == len(named) and sorted(int(c.group(1)) for c in choices) == list(range(1, len(variants) + 1)) \
            and len(variants) > 1:
        # "선택1) ... 선택4)": the options in their order (2391550531's four wooden holders)
        by_number = {int(c.group(1)): s for c, s in zip(choices, named)}
        return [by_number[k + 1] for k in range(len(variants))]
    # the page's own size, stated first and unnamed, over its items' (never one in the middle of a listing of items)
    fallback = sizes[0] if not sizes[0].get("name") and None not in sizes[0]["sides"] \
        and sum(1 for s in sizes if not s.get("name") and None not in s["sides"]) == 1 else None
    out: list[dict[str, Any] | None] = []
    for options in variants:
        pick = None
        for tier in _NAME_TIERS:
            hits: list[dict[str, Any]] = []
            for s in named:
                if any(tier(o, s["name"]) for o in options if o) \
                        and not any(_same(s["sides"], h["sides"]) for h in hits):
                    hits.append(s)
            if hits:
                pick = hits[0] if len(hits) == 1 else None
                break
        out.append(pick)
    if not any(out):
        return None
    return [s if s is not None else fallback for s in out]


def bind(lines: Sequence[str], variants: Sequence[Sequence[str]],
         candle: bool = False) -> tuple[list[dict[str, Any] | None], str]:
    """Each variant's stated size ({"sides", "quote"}, or None) from the lines, and how they were bound: "names"
    (by the item its option names; a variant named by none keeps None), "one" (one size), "letters" (S / M / L in
    the order of size), "largest" (one footprint, several heights), "partial" (some sides only, all agreeing),
    "several" / "height_only" (none bound), "" (none stated)."""
    sizes = stated(lines, candle)
    if not sizes:
        return [None] * len(variants), ""
    by_name = _by_names(sizes, variants)
    if by_name:
        return by_name, "names"
    whole = _whole(sizes)
    if len(whole) == 1:
        # a diameter alone, narrower than the one whole size, is a part of it ("홀더 지름 : 약 4cm" under "지름 : 9.5cm
        # 높이 : 13cm": the cup that takes the tealight, 6975152813)
        foot = min(whole[0]["sides"][:2])
        sizes = [s for s in sizes if not (s["sides"][2] is None and s["sides"][0] is not None
                                          and max(x for x in s["sides"][:2] if x is not None) < foot)]
    if not whole:
        # sides stated in part ("크기 약 13cm", "가로 26, 높이 27cm"), all agreeing: those sides, the rest the kind's
        if not all(_same(x["sides"], y["sides"]) for x in sizes for y in sizes):
            return [None] * len(variants), "several"
        merged = [next((x["sides"][i] for x in sizes if x["sides"][i] is not None), None) for i in range(3)]
        if merged[0] is None and merged[1] is None:
            return [None] * len(variants), "height_only"
        part = {"sides": merged, "quote": " / ".join(dict.fromkeys(x["quote"] for x in sizes))}
        return [part] * len(variants), "partial"
    # a size stated in part that no whole one explains is another holder's (5738924480's listing of eight)
    if any(None in s["sides"] and not any(_same(s["sides"], w["sides"]) for w in whole) for s in sizes):
        return [None] * len(variants), "several"
    if len(whole) == 1:
        return [whole[0]] * len(variants), "one"
    by_volume = sorted(whole, key=lambda s: s["sides"][0] * s["sides"][1] * s["sides"][2])
    letters = [_letter(v) for v in variants]
    for order in _LETTERS:
        used = [x for x in order if x in letters]
        if all(x is not None and x in order for x in letters) and len(used) == len(by_volume):
            return [by_volume[used.index(x)] for x in letters], "letters"  # type: ignore[arg-type]
    if candle:
        # the sizes' words in order (Small / Medium / Tall, 스몰 / 미디움 / 톨: Vermeer 8581270654): as many as the
        # sizes, the k-th smallest to the k-th; a variant of no size word (a 세트) none
        ranks = [_rank(v) for v in variants]
        known = sorted({r for r in ranks if r is not None})
        if len(known) == len(by_volume) >= 2:
            return [by_volume[known.index(r)] if r is not None else None for r in ranks], "size_words"
        large = _RANKS.index(_RANKS[3])
        if len(by_volume) == 2 and known == [large] and None in ranks:
            # "Decor Pillar & Tall Decor Pillar / 7 x 19/6.5 x 26 cm" (Vermeer 8581331332): the tall one the
            # larger, the plain one the smaller
            return [by_volume[1] if r == large else by_volume[0] for r in ranks], "size_words"
        return [None] * len(variants), "several"     # never the largest for every candle
    if all(_same(s["sides"][:2], whole[0]["sides"][:2]) for s in whole):
        return [by_volume[-1]] * len(variants), "largest"
    return [None] * len(variants), "several"


_RANKS = (r"(?i:\bxs\b)|엑스\s*스몰", r"(?i:\bs\b|small)|스몰|(?<![가-힣])소(?![가-힣])",
          r"(?i:\bm\b|medium)|미디움|미디엄|(?<![가-힣])중(?![가-힣])",
          r"(?i:\bl\b|large|tall)|라지|(?<![가-힣])톨(?![가-힣])|(?<![가-힣])대(?![가-힣])", r"(?i:\bxl\b)|엑스\s*라지")


def _rank(options: Sequence[str]) -> int | None:
    """A variant's place among the sizes by its options' size words (_RANKS); None: none, or two places."""
    text = " ".join(o or "" for o in options)
    hits = {k for k, pattern in enumerate(_RANKS) if re.search(pattern, text)}
    return hits.pop() if len(hits) == 1 else None


def _surface(a: float, b: float, c: float) -> float:
    return 2 * (a * b + a * c + b * c)


WAX_G_CM3 = 0.85            # paraffin and soy wax (candle mode)
CANDLE_FILL = 0.785         # a candle fills a round prism's pi / 4 of its box (a cylinder); a figure less
FIGURE_FILL = 0.5


def box(sides: Sequence[float | None], default: Mapping[str, Mapping[str, Any]],
        candle: str | None = None) -> tuple[dict[str, float], set[str]]:
    """The package's sides (length >= width >= height as the defaults are) and weights from a stated size and the
    variant's default fields ({field: {central, low, high}}) -> (the fields, those of a side not stated): sides
    stated + WRAP_MM, a side not stated the reference piece's on its axis (the default's again); weights only when
    all three sides are stated."""
    lengths = ("package_length_mm", "package_width_mm", "package_height_mm")
    ref = [float(default[f]["central"]) - WRAP_MM for f in lengths]
    # a side not stated: the reference piece's on that axis (a tray's height, a candelabra's depth)
    filled = [(float(x), True) if x is not None else (r, False) for x, r in zip(sides, ref)]
    if sides[1] is None and sides[0] is not None and sides[2] is None:
        filled[1] = (float(sides[0]), True)        # one footprint side: a round or square tray
    ordered = sorted(((round(x + WRAP_MM), said) for x, said in filled), key=lambda t: -t[0])
    out: dict[str, float] = {f: x for f, (x, _) in zip(lengths, ordered)}
    unstated = {f for f, (_, said) in zip(lengths, ordered) if not said}
    if None in sides:
        return out, unstated
    product = default["product_weight_g"]
    if candle:
        # a candle is solid wax: its weight by its volume (candle: the kind; a mini figure fills less of its box)
        a, b, c = (x for x, _ in filled)
        # a cube ("큐브캔들", 4608428582) fills its box; a round candle pi / 4 of it; a mini figure about half
        fill = 1.0 if candle == "cube" else FIGURE_FILL if candle == "mini" else CANDLE_FILL
        raw = a * b * c / 1000 * fill * WAX_G_CM3
    else:
        raw = float(product["central"]) * (_surface(*(x for x, _ in filled)) / _surface(*ref)) ** WEIGHT_EXP
    grams = min(max(raw, float(product["low"])), float(product["high"]))
    packing = float(default["package_weight_g"]["central"]) - float(product["central"])
    out["product_weight_g"] = round(grams)
    out["package_weight_g"] = round(grams + packing)
    return out, unstated
