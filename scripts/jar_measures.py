"""A candle poured in a vessel (a glass jar, a tin, a ceramic cup): its package from the wax the seller states and
the vessel it is sold in (the owner, 2026-12-09: "отдельное правило для свечей с банкой, тк они тяжелее").

Why: a seller states the wax ("570g", "240g 폭8.5cm 높이7.5cm", "90g (용기 제외)"), never the jar; the package was
the wax + 100 g, so Lumie's 630 g large jar (a Yankee-style jar of thick glass with a glass lid: Yankee's 623 g Large
Jar weighs 1.13-1.16 kg boxed and measures 10.7 x 10.7 x 16.8 cm, its retailers' listings read 2026-12-09) billed
as 730 g instead of about 1.2 kg. The rows of category_measures.json (`vessel` of the row) give, per vessel class,
the vessel's weight as `base_g + per_wax * wax` (a jar's glass grows slower than its wax: Yankee's small jar of 104 g
about 150 g of glass, its large of 623 g about 480 g) and its shape; the class is read from the words (TITLE, the
variant, the spec rows): a tin (틴, 캐니스터 = Ohzeti's paint cans, 스틸), a ceramic (도자기), a thick jar (라지자 /
미듐자 / 스몰자, a glass lid), else a plain glass tumbler (Ein.D's, a wooden lid).

The seller's numbers read here, beyond the title's weight (transform._packed_from_piece): ounces ("3온즈", "4oz": the
wax's, x 28.35 g), and the jar's size from the description's text and images, in one line ("240g 폭8.5cm 높이7.5cm",
"크기: 지름 6cm, 높이 6.5cm", "가로7cmx높이13cm", "약 6*8cm / 약 150g", "DIMENSIONS 8.5 x 7.3 cm"): its diameter and
height. Limits (the row's `vessel.limits`): a wax outside wax_g is never used (the kind's default stays, the note
asks); a size outside diameter_mm / height_mm, or one the wax cannot fit in or would fill less than a quarter of
(the size of a bag, a box, another jar of the page), is never used, the size then comes from the wax by the class's
shape; a package over ask_package_g keeps its number and the note asks the owner.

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
# "6.7*3.5cm", "8.5 x 7.3 cm": diameter x height; three numbers are a box or a bag, never a jar
_PAIR = re.compile(r"(?<![\d.x×*])(\d{1,2}(?:\.\d)?)\s*(?:cm)?\s*[x×*]\s*(\d{1,2}(?:\.\d)?)\s*cm(?!\s*[x×*])", re.I)
# a line of a bag, a box, a shipping parcel: its size is not the jar's
_NOT_JAR = re.compile(r"쇼핑\s*백|봉투|종이\s*백|박스|상자|포장|택배|가방|파우치|(?i:bag|box)")
_THREE = re.compile(r"\d\s*[x×*]\s*\d+(?:\.\d+)?\s*(?:cm)?\s*[x×*]\s*\d")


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


def sizes(lines: Sequence[str]) -> list[dict[str, float]]:
    """The jar sizes the lines state: [{diameter_mm, height_mm, wax_g?}], a line's weight beside its size."""
    out = []
    for line in (part for text in lines for part in (text or "").split("\n")):
        if not line or _NOT_JAR.search(line) or _THREE.search(line):
            continue
        d, h = _DIAMETER.search(line), _HEIGHT.search(line) or _DEPTH.search(line)
        if d and h:
            diameter, height = float(d.group(1)), float(h.group(1))
        elif (p := _PAIR.search(line)) and not (d or h):
            diameter, height = float(p.group(1)), float(p.group(2))
        else:
            continue
        found = {float(g) for g in _G.findall(line)}
        out.append({"diameter_mm": diameter * 10, "height_mm": height * 10,
                    **({"wax_g": found.pop()} if len(found) == 1 else {})})
    return out


def fits(size: Mapping[str, float], wax_g: float, limits: Mapping[str, Any]) -> bool:
    """The size can be the jar of this wax: inside the limits, the wax inside its volume and filling a quarter of it
    at least."""
    lo_d, hi_d = limits["diameter_mm"]
    lo_h, hi_h = limits["height_mm"]
    if not (lo_d <= size["diameter_mm"] <= hi_d and lo_h <= size["height_mm"] <= hi_h):
        return False
    volume_ml = math.pi * (size["diameter_mm"] / 20) ** 2 * (size["height_mm"] / 10)
    wax_ml = wax_g / WAX_G_PER_ML
    return volume_ml >= wax_ml * 0.9 and wax_ml >= volume_ml * 0.25


def jar_size(lines: Sequence[str], wax_g: float, limits: Mapping[str, Any]) -> dict[str, float] | None:
    """The stated size of this wax's jar: the one whose line states this wax, else the page's one size; None when no
    size fits (several sizes and none of this wax: another jar of the page)."""
    found = [s for s in sizes(lines) if fits(s, wax_g, limits)]
    own = [s for s in found if s.get("wax_g") == wax_g]
    if own:
        return own[0]
    alone = {(s["diameter_mm"], s["height_mm"]) for s in found if "wax_g" not in s or len(found) == 1}
    return found[0] if len(alone) == 1 and len({(s["diameter_mm"], s["height_mm"]) for s in found}) == 1 else None


def shaped(cls: Mapping[str, Any], wax_g: float) -> dict[str, float]:
    """The jar's outside size from its wax by the class's shape: the wax fills `fill` of the inside, a cylinder
    `aspect` times as high as wide, with walls and a lid."""
    inside_ml = wax_g / WAX_G_PER_ML / cls["fill"]
    diameter = (4 * inside_ml * 1000 / (math.pi * cls["aspect"])) ** (1 / 3)        # mm
    return {"diameter_mm": diameter + 2 * cls["wall_mm"], "height_mm": diameter * cls["aspect"] + cls["lid_mm"]}


def package(block: Mapping[str, Any], wax_g: float, texts: Sequence[str], lines: Sequence[str],
            packing_g: float, parts: Sequence[tuple[float, str]] = ()) -> dict[str, Any] | None:
    """The package of one jar of `wax_g` of wax: {weight_g, length_mm, width_mm, height_mm, parts, notes}; None when
    the wax is outside the limits (the kind's default stays). `packing_g`: the kind's own packing (a box, a wrap);
    `parts`: a seller's set of several jars ("630g+스몰자 70g+컵캔들 150g"): (wax, its words), each weighed as the
    vessel its own words name, else the set's class (the code review 2026-12-09: a 컵캔들 of a 라지자 set is glass)."""
    limits = block["limits"]
    lo, hi = limits["wax_g"]
    if not lo <= wax_g <= hi:
        return None
    cls = vessel_class(block, texts)
    glass = sum(vessel_g(named_class(block, [words]) or cls, g) for g, words in parts) if len(parts) > 1 \
        else vessel_g(cls, wax_g)
    stated = jar_size(lines, wax_g, limits)
    size = stated or shaped(cls, wax_g)
    box = block["box_mm"]
    side = round(size["diameter_mm"] + box)
    weight = round(wax_g + glass + packing_g)
    notes = []
    if weight > limits["ask_package_g"]:
        notes.append(f"jar_heavy: {weight} g")
    length, width, height = sorted((round(size["height_mm"] + box), side, side), reverse=True)
    return {"weight_g": weight, "length_mm": length, "width_mm": width, "height_mm": height,
            "parts": {"wax_g": wax_g, "vessel_g": glass, "packing_g": packing_g, "vessel": cls["class"],
                      "size_from": "stated" if stated else "shape", "diameter_mm": round(size["diameter_mm"]),
                      "jar_height_mm": round(size["height_mm"])},
            "notes": notes}
