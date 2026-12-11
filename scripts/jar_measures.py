"""A candle poured in a vessel (a glass jar, a tin, a ceramic cup): its package from the wax the seller states and
the vessel it is sold in (the owner, 2026-12-09: "отдельное правило для свечей с банкой, тк они тяжелее").

Why: a seller states the wax ("570g", "240g 폭8.5cm 높이7.5cm", "90g (용기 제외)"), never the jar; the package was
the wax + 100 g, so Lumie's 630 g large jar (a Yankee-style jar of thick glass with a glass lid: Yankee's 623 g Large
Jar weighs 1.13-1.16 kg boxed and measures 10.7 x 10.7 x 16.8 cm, its retailers' listings read 2026-12-09) billed
as 730 g instead of about 1.2 kg. The rows of category_measures.json (`vessel` of the row) give, per vessel class,
the vessel's weight as `base_g + per_wax * wax` (a jar's glass grows slower than its wax: Yankee's small jar of 104 g
about 150 g of glass, its large of 623 g about 480 g) and its shape; the class is read from the words (TITLE, the
variant, the spec rows when those two name none): a tin (틴, 틴캔, 캐니스터 = Ohzeti's paint cans, 스틸, 통조림 = PRESH's
steel tins, 2026-12-11), a ceramic (도자기), a thick jar (라지자 / 미듐자 / 스몰자, a glass lid), else a plain glass
tumbler (Ein.D's, a wooden lid).

The seller's numbers read here, beyond the title's weight (transform._packed_from_piece): ounces ("3온즈", "4oz": the
wax's, x 28.35 g), and the jar's size from the description's text and images, in one line ("240g 폭8.5cm 높이7.5cm",
"크기: 지름 6cm, 높이 6.5cm", "가로7cmx높이13cm", "약 6*8cm / 약 150g", "DIMENSIONS 8.5 x 7.3 cm", a square "가로*세로*높이 (8 x 8 x 6cm)"): its
diameter and height (a unit-less square "size ... 8*8*8" in cm), and the wax a line labels ("왁스중량120g"); the whole
candle's weight beside that wax ("240g(용기포함) 왁스중량120g") is the product's, its vessel the whole less the wax
(2026-12-10, the Sculptural 100 review), else the vessel is estimated. Limits (the row's `vessel.limits`): a wax outside wax_g is never used (the kind's default stays, the note
asks); a size outside diameter_mm / height_mm, or one the wax cannot fit in or would fill less than a fifth of
(the size of a bag, a box, another jar of the page), is never used, the size then comes from the wax by the class's
shape; a size labelled as the product's, the page's one, that the wax fills under a fifth but at least floor_fill of
(Pepe Mood's glass pumpkin box, 2026-12-11) bounds the box from below, its vessel weighed as that size's
(floor_size, held_wax); a package over ask_package_g keeps its number and the note asks the owner.

Pure functions, no file and no network.
"""
import math
import re
from typing import Any, Mapping, Sequence

OZ_G = 28.35
WAX_G_PER_ML = 0.9                   # soy and paraffin wax: about 0.86-0.93 g a ml

_OZ = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*(?:oz\b|온즈|온스)", re.I)
_G = re.compile(r"(?<![\d.,])(\d{2,4})\s*g(?![a-zA-Z])")
_CM = r"(\d{1,2}(?:\.\d{1,2})?)\s*(?:cm|센치|센티)"
_DIAMETER = re.compile(r"(?:폭|지름|직경|넓이|가로|너비|diameter|width)\s*[:：]?\s*(?:약\s*)?" + _CM, re.I)
_HEIGHT = re.compile(r"(?:높이|height)\s*[:：]?\s*(?:약\s*)?" + _CM, re.I)
_DEPTH = re.compile(r"세로\s*[:：]?\s*(?:약\s*)?" + _CM)     # a height only where no 높이 (가로 x 세로 x 높이: a depth)
# "6.7*3.5cm", "8.5 x 7.3 cm": diameter x height; three numbers are a box or a bag, except one square triple below
_PAIR = re.compile(r"(?<![\d.x×*])(\d{1,2}(?:\.\d)?)\s*(?:cm)?\s*[x×*]\s*(\d{1,2}(?:\.\d)?)\s*cm(?!\s*[x×*])", re.I)
# a line of a bag, a box, a shipping parcel: its size is not the jar's
_NOT_JAR = re.compile(r"쇼핑\s*백|봉투|종이\s*백|박스|상자|포장|택배|가방|파우치|(?i:bag|box)")
_THREE = re.compile(r"\d\s*[x×*]\s*\d+(?:\.\d+)?\s*(?:cm)?\s*[x×*]\s*\d")
# 2026-12-10, the Sculptural 100 review: a round or square vessel's own size reads a x a x b, width equal to depth
# (M_OBJET.STORY / 모카라공방, channel 101704338: "사이즈/중량 / 가로*세로*높이 (8 x 8 x 6cm)", "(9*9*9cm)"); one such
# triple on a line is the jar's diameter x height. Unequal sides ("(27*22*10cm)", "27cm x 22cm x 10cm", the shopping
# bag beside it) or two triples on a line stay a box or a bag; _TRIPLE also catches "12cm x 10cm x 8cm", a cm after
# the first number, which _THREE misses and _PAIR read as 100 x 80.
_TRIPLE = re.compile(r"(?<![\d.x×*])(\d{1,2}(?:\.\d)?)\s*(?:cm)?\s*[x×*]\s*(\d{1,2}(?:\.\d)?)\s*(?:cm)?\s*[x×*]\s*"
                     r"(\d{1,2}(?:\.\d)?)\s*cm(?!\s*[x×*])", re.I)
# 2026-12-10, the Sculptural 100 review: the wax a line labels wins over the candle's whole weight beside it
# ("180g (확스중량 100g)", 8824386665; 확스 is the OCR's 왁스; "240g(용기포함) 왁스중량120g"); a labelled wax closing
# its bracket is grams without its unit too (2026-12-10, M_OBJET.STORY 11751482064: "선인장_가로*세로*높이 10*10*10
# (확스 130)" under the succulent's "(확스 100g)"); "왁스 100%" or a number going on is none
_WAX_G = re.compile(r"(?:[왁확]스|와스)\s*(?:중량|무게)?\s*[:：]?\s*(\d{2,4})\s*(?:g|(?=\s*\)))")
# 2026-12-10, the Sculptural 100 review: a unit-less square triple on a line labelled as a size is the jar's in cm
# (M_OBJET.STORY 11751482064: "size/중량 / 다육이_가로*세로*높이 8*8*8 (확스 100g)", "선인장_가로*세로*높이 10*10*10");
# fits() then keeps it only inside the cm limits, the wax inside it
_SIZE_LABEL = re.compile(r"(?i:size)|사이즈|크기|가로\s*[x×*]\s*세로")
# 2026-12-10, the Sculptural 100 review (round 2): a range is never a height ("크기 / 14*14 * 22~31cm", a warmer
# lamp's adjustable stand, 5027937723); a triple of 가로*세로*폭 is a bag's ("※크기25*25*12 (가로*세로*폭/cm)",
# 4252818335), and one under a box's own label row is the box ("BOX SIZE" / "15cm x 15cm x 10cm", 12635194511)
_BARE_TRIPLE = re.compile(r"(?<![\d.x×*])(\d{1,2}(?:\.\d)?)\s*[x×*]\s*(\d{1,2}(?:\.\d)?)\s*[x×*]\s*(\d{1,2}(?:\.\d)?)"
                          r"(?![\d.~]|\s*(?:cm|mm|[x×*~]|[-–]\s*\d))", re.I)
_DEPTH_TRIPLE = re.compile(r"세로\s*[x×*]\s*폭")
_BOX_LABEL = re.compile(r"^[^\d]{0,20}$")       # a label row of no number ("BOX SIZE"), _NOT_JAR's word in it
# 2026-12-10, the Sculptural 100 review (round 2): a size row that names its design before "_" ("다육이_가로*세로*
# 높이 8*8*8 (확스 100g)" / "선인장_가로*세로*높이 10*10*10", M_OBJET.STORY 11751482064) is that design's jar only
_DESIGN = re.compile(r"(?:^|[\s/])([가-힣A-Za-z]{1,10})_\s*(?:가로|세로|높이|지름|폭|사이즈|크기|size|\d)", re.I)


def oz_grams(text: str | None) -> float | None:
    """The wax an ounce count states ("소이 3온즈", "4oz"), in grams; None without one, or with two different."""
    found = {float(m.group(1)) for m in _OZ.finditer(text or "")}
    return round(found.pop() * OZ_G) if len(found) == 1 and 1 <= next(iter(found)) <= 40 else None


def named_class(block: Mapping[str, Any], texts: Sequence[str]) -> dict[str, Any] | None:
    """The vessel class the texts name (a class's words), None when none does."""
    joined = " / ".join(t for t in texts if t)
    return next((c for c in block["classes"] if c.get("match") and re.search(c["match"], joined)), None)


def vessel_class(block: Mapping[str, Any], texts: Sequence[str]) -> dict[str, Any]:
    """The vessel class of the first match over the texts (class order of the block), else the block's default."""
    return named_class(block, texts) or next(c for c in block["classes"] if c["class"] == block["default"])


def vessel_g(cls: Mapping[str, Any], wax_g: float) -> int:
    """The vessel's weight (with its lid) for this much wax."""
    return round(cls["base_g"] + cls["per_wax"] * wax_g)


def sizes(lines: Sequence[str]) -> list[dict[str, Any]]:
    """The jar sizes the lines state: [{diameter_mm, height_mm, wax_g?, design?}], a line's weight beside its size,
    the design a line names before "_"."""
    return [size for size, _ in _sized_lines(lines)]


def _sized_lines(lines: Sequence[str]) -> list[tuple[dict[str, Any], bool]]:
    """sizes(), each with whether its line, or the label row above it, labels it a size (_SIZE_LABEL)."""
    out, before = [], ""
    for line in (part for text in lines for part in (text or "").split("\n")):
        above, before = before, line or before
        if not line or _NOT_JAR.search(line):
            continue
        tri, triple = _TRIPLE.findall(line), _TRIPLE
        if not tri and _SIZE_LABEL.search(line) and len(bare := _BARE_TRIPLE.findall(line)) == 1:
            tri, triple = bare, _BARE_TRIPLE
        boxed = _DEPTH_TRIPLE.search(line) or (_NOT_JAR.search(above) and _BOX_LABEL.match(above))
        square = triple.search(line) if len(tri) == 1 and tri[0][0] == tri[0][1] and not boxed else None
        if (_THREE.search(line) or tri) and not square:
            continue
        d, h = _DIAMETER.search(line), _HEIGHT.search(line) or _DEPTH.search(line)
        if square:
            diameter, height = float(square.group(1)), float(square.group(3))
        elif d and h:
            diameter, height = float(d.group(1)), float(h.group(1))
        elif (p := _PAIR.search(line)) and not (d or h):
            diameter, height = float(p.group(1)), float(p.group(2))
        else:
            continue
        labelled = {float(g) for g in _WAX_G.findall(line)}
        found = labelled if len(labelled) == 1 else {float(g) for g in _G.findall(line)}
        design = _DESIGN.search(line)
        out.append(({"diameter_mm": diameter * 10, "height_mm": height * 10,
                     **({"wax_g": found.pop()} if len(found) == 1 else {}),
                     **({"design": design.group(1)} if design else {})},
                    bool(_SIZE_LABEL.search(line) or (_SIZE_LABEL.search(above) and _BOX_LABEL.match(above)))))
    return out


def stated_whole(lines: Sequence[str], g: float) -> tuple[int, int] | None:
    """(wax, whole) when a line labels the wax and states the whole candle beside it, one of the two `g`: "180g
    (확스중량 100g)", "240g(용기포함) 왁스중량120g" (2026-12-10, the Sculptural 100 review: the whole is the product's
    weight, its vessel the whole less the wax); None without one such pair, or with two different."""
    found = set()
    for line in (part for text in lines for part in (text or "").split("\n")):
        labelled = {int(w) for w in _WAX_G.findall(line)}
        rest = {int(w) for w in _G.findall(_WAX_G.sub(" ", line))}
        if len(labelled) == 1 and len(rest) == 1:
            wax, whole = labelled.pop(), rest.pop()
            if wax < whole and g in (wax, whole):
                found.add((wax, whole))
    return found.pop() if len(found) == 1 else None


def fits(size: Mapping[str, float], wax_g: float, limits: Mapping[str, Any]) -> bool:
    """The size can be the jar of this wax: inside the limits, the wax inside its volume and filling a fifth of it
    at least, unless the size's own line states this wax (2026-12-10, M_OBJET.STORY 11751482064: its plaster cactus
    "10*10*10 (확스 130)" stands above its pot, 130 g filling about 18 % of its outside cube: the row is that jar's)."""
    lo_d, hi_d = limits["diameter_mm"]
    lo_h, hi_h = limits["height_mm"]
    if not (lo_d <= size["diameter_mm"] <= hi_d and lo_h <= size["height_mm"] <= hi_h):
        return False
    volume_ml = math.pi * (size["diameter_mm"] / 20) ** 2 * (size["height_mm"] / 10)
    wax_ml = wax_g / WAX_G_PER_ML
    # a fifth, not a quarter (2026-12-10, the Sculptural 100 review): Mokara's thick plaster cup, 9 x 9 x 9 cm
    # outside, holds 120 g of wax (11323404314), about 23 % of its outside cylinder
    return volume_ml >= wax_ml * 0.9 and (wax_ml >= volume_ml * 0.2 or size.get("wax_g") == wax_g)


def _by_design(stated: list[dict[str, Any]], variant: str) -> list[dict[str, Any]]:
    """On a page whose size rows name two designs or more, the rows of no design and those of the design the variant
    names; else every row."""
    if len({s["design"] for s in stated if "design" in s}) >= 2:
        return [s for s in stated if "design" not in s or s["design"] in (variant or "")]
    return stated


def design_wax(lines: Sequence[str], variant: str) -> float | None:
    """The wax the size row of the variant's own design labels, on a page whose size rows name two designs or more
    (2026-12-10, M_OBJET.STORY 11751482064: "다육이_... (확스 100g)" / "선인장_... (확스 130)", the page's one
    stated weight 100 g handed to every variant); None when the variant names no such design, or its rows label no
    wax or two."""
    stated = sizes(lines)
    if len({s["design"] for s in stated if "design" in s}) < 2:
        return None
    found = {s["wax_g"] for s in stated if "wax_g" in s and s.get("design") and s["design"] in (variant or "")}
    return (int(g) if (g := found.pop()).is_integer() else g) if len(found) == 1 else None


def jar_size(lines: Sequence[str], wax_g: float, limits: Mapping[str, Any], variant: str = "") -> dict[str, Any] | None:
    """The stated size of this wax's jar: the one whose line states this wax, else the page's one size; None when no
    size fits (several sizes and none of this wax: another jar of the page). On a page whose size rows name two
    designs or more, a row is only the jar of the variant naming its design (2026-12-10, the Sculptural 100 review,
    round 2: 11751482064's cactus took the succulent's 8 cm jar stated for 100 g). A page's one size whose line
    states a near wax stays (시월향 9407559834: "약 6*8cm / 약 150g" for its 6온즈, 170 g)."""
    stated = _by_design(sizes(lines), variant)
    found = [s for s in stated if fits(s, wax_g, limits)]
    own = [s for s in found if s.get("wax_g") == wax_g]
    if own:
        return own[0]
    alone = {(s["diameter_mm"], s["height_mm"]) for s in found if "wax_g" not in s or len(found) == 1}
    return found[0] if len(alone) == 1 and len({(s["diameter_mm"], s["height_mm"]) for s in found}) == 1 else None


def floor_size(lines: Sequence[str], wax_g: float, limits: Mapping[str, Any], variant: str = "") -> dict[str, Any] | None:
    """The product's stated size that bounds the jar's box from below though it is no jar of this wax by fits()
    (2026-12-11, the Gifts pilot review: Pepe Mood 11864142184's glass pumpkin jewellery box with a lid, "사이즈(cm) |
    8.5 x 8.5 x 11.5" over "중량(g) | 95g", 95 g of wax filling 16 % of it, was boxed by the wax's shape, 97 x 73 x 73
    mm, smaller than the product): the page's one size inside the limits (of the variant's design), labelled a size
    (사이즈, 크기, size, on its line or the label row above), its line stating no other wax, the wax inside it and
    filling `floor_fill` of it at least (a tenth; "지름 15cm 높이 20cm" for 100 g, 3 %, stays no size of this jar)."""
    lo_d, hi_d = limits["diameter_mm"]
    lo_h, hi_h = limits["height_mm"]
    rows = [(s, labelled) for s, labelled in _sized_lines(lines)
            if lo_d <= s["diameter_mm"] <= hi_d and lo_h <= s["height_mm"] <= hi_h]
    kept = _by_design([s for s, _ in rows], variant)
    rows = [(s, labelled) for s, labelled in rows if any(s is k for k in kept)]
    if len({(s["diameter_mm"], s["height_mm"]) for s, _ in rows}) != 1:
        return None
    size, labelled = next((r for r in rows if r[1]), rows[0])
    if not labelled or size.get("wax_g", wax_g) != wax_g:
        return None
    volume_ml = math.pi * (size["diameter_mm"] / 20) ** 2 * (size["height_mm"] / 10)
    wax_ml = wax_g / WAX_G_PER_ML
    return size if volume_ml >= wax_ml * 0.9 and wax_ml >= volume_ml * limits["floor_fill"] else None


def held_wax(cls: Mapping[str, Any], size: Mapping[str, float]) -> float:
    """The wax a vessel of this outside size holds by the class's shape (its walls, its lid, its fill): the wax its
    vessel weighs as (2026-12-11: a glass box's weight grows with its size, not with the little wax poured in it)."""
    inside_d = max(size["diameter_mm"] - 2 * cls["wall_mm"], 0) / 10
    inside_h = max(size["height_mm"] - cls["lid_mm"], 0) / 10
    return math.pi * (inside_d / 2) ** 2 * inside_h * cls["fill"] * WAX_G_PER_ML


def shaped(cls: Mapping[str, Any], wax_g: float) -> dict[str, float]:
    """The jar's outside size from its wax by the class's shape: the wax fills `fill` of the inside, a cylinder
    `aspect` times as high as wide, with walls and a lid."""
    inside_ml = wax_g / WAX_G_PER_ML / cls["fill"]
    diameter = (4 * inside_ml * 1000 / (math.pi * cls["aspect"])) ** (1 / 3)        # mm
    return {"diameter_mm": diameter + 2 * cls["wall_mm"], "height_mm": diameter * cls["aspect"] + cls["lid_mm"]}


def package(block: Mapping[str, Any], wax_g: float, texts: Sequence[str], lines: Sequence[str],
            packing_g: float, parts: Sequence[tuple[float, str]] = (), variant: str = "") -> dict[str, Any] | None:
    """The package of one jar of `wax_g` of wax: {weight_g, length_mm, width_mm, height_mm, parts, notes}; None when
    the wax is outside the limits (the kind's default stays). `packing_g`: the kind's own packing (a box, a wrap);
    `parts`: a seller's set of several jars ("630g+스몰자 70g+컵캔들 150g"): (wax, its words), each weighed as the
    vessel its own words name, else the set's class (the code review 2026-12-09: a 컵캔들 of a 라지자 set is glass);
    `variant`: the variant's own words, which bind a design's size row (jar_size) and the wax it labels (design_wax)."""
    limits = block["limits"]
    lo, hi = limits["wax_g"]
    if len(parts) <= 1 and (own := design_wax(lines, variant)) is not None and lo <= own <= hi:
        wax_g = own                  # the variant's design labels its own wax (2026-12-10); a misread out of the
        #                              limits keeps the wax handed in, never drops the jar's package
    whole = stated_whole(lines, wax_g) if len(parts) <= 1 else None
    if whole:                    # the line's labelled wax, whatever weight was handed in (2026-12-10)
        wax_g = whole[0]
    if not lo <= wax_g <= hi:
        return None
    cls = vessel_class(block, texts)
    glass = sum(vessel_g(named_class(block, [words]) or cls, g) for g, words in parts) if len(parts) > 1 \
        else round(whole[1] - wax_g) if whole else vessel_g(cls, wax_g)
    stated = jar_size(lines, wax_g, limits, variant)
    size = stated or shaped(cls, wax_g)
    # a stated product size no jar of this wax by fits(), the box at least that size and the vessel weighing as one
    # (floor_size, 2026-12-11, the Gifts pilot review); a stated whole or a set's parts keep their vessel
    floor = None if stated or len(parts) > 1 else floor_size(lines, wax_g, limits, variant)
    if floor:
        size = {"diameter_mm": max(size["diameter_mm"], floor["diameter_mm"]),
                "height_mm": max(size["height_mm"], floor["height_mm"])}
        if not whole:
            glass = max(glass, vessel_g(cls, held_wax(cls, floor)))
    box = block["box_mm"]
    side = round(size["diameter_mm"] + box)
    weight = round(wax_g + glass + packing_g)
    notes = []
    if weight > limits["ask_package_g"]:
        notes.append(f"jar_heavy: {weight} g")
    length, width, height = sorted((round(size["height_mm"] + box), side, side), reverse=True)
    return {"weight_g": weight, "length_mm": length, "width_mm": width, "height_mm": height,
            "parts": {"wax_g": wax_g, "vessel_g": glass, "packing_g": packing_g, "vessel": cls["class"],
                      "size_from": "stated" if stated else "stated_floor" if floor else "shape", "diameter_mm": round(size["diameter_mm"]),
                      "jar_height_mm": round(size["height_mm"]), **({"whole_g": whole[1]} if whole else {})},
            "notes": notes}
