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

Several sizes on one page: bound to the variants by their size letter when the counts agree (S / M / L, 소 / 중 / 대),
else the largest for every variant when they share one footprint (the same diameter, heights the OCR partly lost:
7522020353's 23 / 17 cm, its 12 cm read "이12cm"), else none (a listing of different holders, 5738924480).

Pure functions, no file and no network.
"""
import re
from typing import Any, Mapping, Sequence

WRAP_MM = 15
WEIGHT_EXP = 0.75
SAME_MM = 5                                   # two sizes this close on every side are one
HORIZONTAL_MM = (15, 450)
HEIGHT_MM = (5, 500)

_NUM = r"(\d{1,3}(?:\.\d{1,2})?)"            # 3 digits: a mm value ("지름 85mm 높이 120mm")
_UNIT = r"\s*(?:cm|㎝|센치|센티|mm|㎜)?"
_LEAD = r"\s*[:：]?\s*(?:약\s*)?"
# an opening, an inner or a candle's diameter: removed from the line before it is read
_INNER = re.compile(r"(?:홀\s*(?:입구\s*)?지름|홀\s*입구|입구\s*지름|입구|(?:바닥\s*)?안(?:\s*쪽)?\s*(?:지름|직경)|내경|내부\s*지름|구멍\s*(?:지름|직경|크기)?|홀(?!더))"
                    + _LEAD + _NUM + _UNIT, re.I)
_CANDLE_SEGMENT = re.compile(r"티라이트|테이퍼|캔들|양초|(?<![가-힣])초(?![가-힣])|심지")
_SKIP = re.compile(r"박스|상자|포장|택배|쇼핑\s*백|봉투|파우치|(?i:\bbag\b|\bbox\b|package|parcel)|랜덤|~|∼|오차|"
                   r"초\s*지름|[SMLX]\s*사이즈|(?<![가-힣])별도|추가\s*옵션")
_TRIPLE = re.compile(r"(?<![\d.])" + _NUM + _UNIT + r"\s*[x×*X]\s*(?:약\s*)?" + _NUM + _UNIT + r"\s*[x×*X]\s*(?:약\s*)?"
                     + _NUM + r"(?![\d.])", re.I)
_PAIR = re.compile(r"(?<![\d.x×*X])" + _NUM + _UNIT + r"\s*[x×*X]\s*(?:약\s*)?" + _NUM + r"(?![\d.])(?!\s*[x×*X])",
                   re.I)
_HEIGHT = re.compile(r"(?:뚜껑\s*포함\s*)?높이" + _LEAD + _NUM, re.I)
_HORIZONTAL = re.compile(r"(?:전체\s*|윗\s*)?(?:지름|직경)|너비|가로|세로|(?<![가-힣])폭|넓은\s*볼|윗\s*부분", re.I)
_ROUND = re.compile(r"지름|직경|넓은\s*볼|윗\s*부분")
_HORIZONTAL_NUM = re.compile("(" + _HORIZONTAL.pattern + ")" + _LEAD + _NUM, re.I)
_SIZE_LABEL = re.compile(r"크기|사이즈|(?i:\bsize\b)")
_LABEL_ONLY = re.compile(r"^\s*(?:크기|사이즈|(?i:size))\s*(?:\((?:±\s*)?cm\))?\s*[:：]?\s*$")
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


def _line_size(line: str, above: str) -> dict[str, Any] | None:
    """One line's statement of the holder's outer size: {"sides": [a, b, c] mm (None for a side not stated),
    "quote"}; None when the line states none."""
    if not line or _SKIP.search(line) or len(_TRIPLE.findall(line)) > 1:
        return None
    scale = _scale(line, above)
    if scale is None:
        return None
    text = _INNER.sub(" ", line)
    # a segment that names a candle ("티라이트 홀더 지름 약 4.5cm") is the opening it takes
    text = " / ".join(s for s in re.split(r"[/,，]", text) if not _CANDLE_SEGMENT.search(s))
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
        if "round" in found:                      # a diameter: a round footprint
            d = max(found["round"])
            return {"sides": [d, d, h], "quote": line}
        # "가로 26, 높이 27cm" (a 3-arm candelabra, 7521215778): a width alone, its depth not stated
        w = max(found["across"]) if "across" in found else None
        dp = max(found["depth"]) if "depth" in found else None
        return {"sides": [w, dp, h] if w is not None or dp is None else [dp, None, h], "quote": line}
    pair = _PAIR.search(text)
    if pair:
        a, b = _mm(text, pair, 1, scale), _mm(text, pair, 2, scale)
        if a == b or _SHAPE.search(text):           # a footprint: "사각형 약 11*11cm", "육각형 약 11*10cm"
            return {"sides": [max(a, b), min(a, b), None], "quote": line}
        return {"sides": [a, a, b], "quote": line}
    one = list(_ONE.finditer(text))
    if len(one) == 1 and (_SIZE_LABEL.search(text) or _LABEL_ONLY.match(above)):
        a = _mm(text, one[0], 1, scale)
        return {"sides": [a, a, None], "quote": line}
    return None


def _plausible(sides: Sequence[float | None]) -> bool:
    a, b, c = sides
    return all(x is None or HORIZONTAL_MM[0] <= x <= HORIZONTAL_MM[1] for x in (a, b)) \
        and (c is None or HEIGHT_MM[0] <= c <= HEIGHT_MM[1]) and (a is not None or c is not None)


def _same(x: Sequence[float | None], y: Sequence[float | None]) -> bool:
    return all(p is None or q is None or abs(p - q) <= SAME_MM for p, q in zip(x, y))


def stated(lines: Sequence[str]) -> list[dict[str, Any]]:
    """The holder sizes the lines state, in order, one per line that states one (partial sides as None)."""
    out, above = [], ""
    flat = [part.strip() for text in lines for part in (text or "").split("\n")]
    for i, line in enumerate(flat):
        got = _line_size(line, above)
        # a lone number a label row alone licenses, the next row another lone number: a drawing's column
        if got and _LABEL_ONLY.match(above) and not _SIZE_LABEL.search(line) and i + 1 < len(flat) \
                and _BARE.match(flat[i + 1]):
            got = None
        above = line or above
        if got and _plausible(got["sides"]):
            out.append(got)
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


def bind(lines: Sequence[str], variants: Sequence[Sequence[str]]) -> tuple[list[dict[str, Any] | None], str]:
    """Each variant's stated size ({"sides", "quote"}, or None) from the lines, and how they were bound: "one" (one
    size), "letters" (S / M / L in the order of size), "largest" (one footprint, several heights), "partial" (some
    sides only, all agreeing), "several" / "height_only" (none bound), "" (none stated)."""
    sizes = stated(lines)
    if not sizes:
        return [None] * len(variants), ""
    whole = _whole(sizes)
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
    if all(_same(s["sides"][:2], whole[0]["sides"][:2]) for s in whole):
        return [by_volume[-1]] * len(variants), "largest"
    return [None] * len(variants), "several"


def _surface(a: float, b: float, c: float) -> float:
    return 2 * (a * b + a * c + b * c)


def box(sides: Sequence[float | None], default: Mapping[str, Mapping[str, Any]]) -> tuple[dict[str, float], set[str]]:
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
    ratio = _surface(*(x for x, _ in filled)) / _surface(*ref)
    grams = min(max(float(product["central"]) * ratio ** WEIGHT_EXP, float(product["low"])), float(product["high"]))
    packing = float(default["package_weight_g"]["central"]) - float(product["central"])
    out["product_weight_g"] = round(grams)
    out["package_weight_g"] = round(grams + packing)
    return out, unstated
