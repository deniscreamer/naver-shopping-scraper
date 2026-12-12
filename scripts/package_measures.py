"""Five shipping fields per variant, from the seller's candidates (/products/specs `measures`) or the operator's
category averages (category_measures.json). The owner's rules, 2026-11-05:

  product_weight_g    net or unspecified weight, never a part's (component); in a set only the whole set's
                      (scope set); a weight per piece (scope unit) is not the product's
  package_weight_g    a weight with the package (kind packed) only
  package_length_mm   a size triple marked as the package (kind packed); a triple without that mark is not the
  package_width_mm    package (not_confirmed_packed). The three sides are taken longest first (length >= width >=
  package_height_mm   height), whatever order the seller wrote

A candidate belongs to a variant when its binding is `product`, or `variants` with that variant's id; `context`
lines are not values. So a set weight stated per composition ("중량: 약11.5kg / 4.7kg", bound by club count in
measures.py) is each variant's own. Candidates of one field that disagree (no common range, 2% allowed: 6.35 kg and
14 lb are one weight) are a contradiction: the field is not taken from the seller. Parts' weights (kind component)
are never added up into a set's (2026-11-06): the sums of the club spec tables leave out the bag, the head covers
and sometimes the putter, so they are not the product's weight, not even as a lower bound worth a field.
(description_measures.py does sum the clubs, plus the bag's weight, for a field the seller does not state: the
owner, 2026-11-10, a composition from the set's parts goes before the flat default; a value taken here is never
replaced by it.)

A field the seller does not give is filled from the category table (low / central / high, its version, who approved
it and its reliability level), `source: category_default`; a seller's value is never overwritten. A default package
weight below the seller's own product weight is flagged `below_stated_product` (the transform then keeps no product
weight above the package: description_measures.product_over_package, 2026-11-17). A row
may carry `plausible: {field: {min, max}}`, the operator's band: a stated value outside it is not taken
(contradiction, reason implausible_for_category) and the default fills the field; a box is one statement, so a
side out of its band refuses the other two as well (box_not_whole, 2026-11-17). No band is made up here: without
one, every stated value is taken. A row may also carry `baselines`, the operator's amounts for the parts of a set
of like items in a container (BASELINES: one item, the container, the carton, the longest item, the box's length
over it; BASELINE_SIDES: the box's width and height without the container and with it; approved_by, approved_at,
basis). With them description_measures.py composes a field the seller does not state from the set's parts, each
part from the product's own data when it is there and from the baseline when it is not; the flat default is then
the last resort. No amount is made up in code; a row without the block gets no composition. A row may also carry
`kinds` (the owner, 2026-11-11, 50002787 junior clubs: single clubs and sets in one category): [{kind, match,
alone, always, unless, strong, lofts, fields, basis}], a kind of product with its own low / central / high, taken by
default_kind() from the title and the variant's words; its defaults carry `kind`. `lofts` [min, max] (2026-11-17,
50002783 two_wedges / four_plus): a count kind, by the variant's own count or that many distinct lofts in its
value, else by the title's count when every variant names as many lofts. A row may also carry `compose_by_count`
(50002783, 2026-11-17; checked by _check_compose, read by description_measures.compose_by_count): a set's product
weight from its clubs' labelled weights; with it a stated weight is checked against the variant's count of clubs
(count_kind, count_band, off_count: 2026-11-17, the resend review D1). `reliability` today
has one level, `estimated_average` (the weakest: an average of estimates, not measured); delivery will apply its
own coefficient per level. A row may also carry `unit` (2026-11-28): "set" when its counts (N개, N팩, N개입) are
clubs of one set (the four club rows), else "piece" (the default): a multi-pack's count (pack_count) and its
package for n pieces in one carton (pack_of) read it.

No table row for the product's leaf category: CategoryDefaultsMissing. The run stops that category and asks the
operator for its values; they are never made up. Product sizes (not the package) are kept apart and optional.
Each field carries `confidence`, 1-5 (the owner, 2026-11-10; 1-3 from 2026-11-06 until then, and records written
before the change carry the old scale: its 3 is today's 5, its 2 today's 4):
  5  the seller states it and says what it is (a net weight, a weight with the package, the box's sides)
  4  the seller states it, a weaker reading: its kind left open (a plain "중량 11.5kg": with or without the box is
     not said), or bound to the variant by club count, or worked out (a per-piece weight times the count); in
     description_measures.py also a value read from an image
  3  composed wholly from the seller's own figures, plus the operator's carton / margin (description_measures.py)
  2  composed with a baseline or a weak part (description_measures.py)
  1  the flat category default
The evidence (source, quote, kind, scope, binding, flags, contradiction) travels with it.

    from package_measures import load_table, variant_measures
    fields = variant_measures(specs, load_table())      # [{variant_id, fields, product_size}]
"""
import json
import os
import re
from collections.abc import Mapping, Sequence
from typing import Any

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "category_measures.json")
RELIABILITY = ("estimated_average",)    # weakest first; a default's level travels with it (a shipping coefficient
                                        # per level comes later, the owner 2026-11-05)
FIELDS = ("product_weight_g", "package_weight_g", "package_length_mm", "package_width_mm", "package_height_mm")
SIDES = FIELDS[2:]
# a row's optional `baselines` block (description_measures.compose): one item of the set, its container, the box
# and its packing, the longest item, the box's length over it; the box's [width, height] without the container
# and with it
BASELINES = ("item_g", "container_g", "carton_g", "longest_item_mm", "length_margin_mm")
BASELINE_SIDES = ("sides_mm", "sides_with_container_mm")
# a row's optional `own_box` block (description_measures.own_box, 2026-11-27, 50002791): an item that is its own
# container (a stand bag). The box is the item's stated size + the margins, the package weight its weight + the
# carton; the bands say which size and weight are the item's ([min, max] each)
OWN_BOX = ("carton_g", "length_margin_mm", "side_margin_mm")
OWN_BOX_BANDS = ("long_mm", "side_mm", "weight_g")


class CategoryDefaultsMissing(Exception):
    """No category defaults for this leaf category: stop the category; the agent writes the row (ONBOARDING.md E1)."""

    def __init__(self, category_id: str | None, category_name: str | None = None):
        super().__init__(f"no package averages for category {category_id} ({category_name or '?'}) in "
                         f"category_measures.json: write its low / central / high (ONBOARDING.md E1) of {', '.join(FIELDS)}")
        self.category_id = category_id


class CategoryDefaultsInvalid(Exception):
    """A table row is incomplete or out of order (low <= central <= high)."""


def load_table(path: str = TABLE) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        table = json.load(f)
    for row in table.get("rows", []):
        check_row(row)
    return table


def row_version(table: Mapping[str, Any], row: Mapping[str, Any]) -> Any:
    """The version a default of this row carries (`table_version`): the row's `defaults_version`, else the table's.
    2026-11-18: a new row (50002784) raised the table to 8 and would have restamped 92 products of other rows from 7
    to 8 with no number changed (current_defaults stamps a default whose numbers moved since its collection); each row
    now names the version of its own defaults, raised only with its own fields or kinds. 2026-11-25 (the owner): a
    kind's words alone (50002816's suit, table version 20) move no number and keep it, as a band does: a raise would
    have restamped 37 rainwear products 19 -> 20 for the stamp alone (it travels in the package metafield)."""
    return row.get("defaults_version") or table["version"]


def check_row(row: dict[str, Any]) -> None:
    where = f"category {row.get('category_id')}"
    if row.get("unit", "piece") not in UNITS:
        raise CategoryDefaultsInvalid(f"{where}: unit must be one of {', '.join(UNITS)}")
    if "defaults_version" in row and not (type(row["defaults_version"]) is int and row["defaults_version"] >= 1):
        raise CategoryDefaultsInvalid(f"{where}: defaults_version must be a whole number >= 1")
    if not row.get("category_id") or not row.get("approved_by") or not row.get("approved_at"):
        raise CategoryDefaultsInvalid(f"{where}: category_id, approved_by and approved_at are required")
    if row.get("reliability") not in RELIABILITY:
        raise CategoryDefaultsInvalid(f"{where}: reliability must be one of {', '.join(RELIABILITY)}")
    for name, band in (row.get("plausible") or {}).items():
        try:
            if name not in FIELDS or not 0 < band["min"] < band["max"]:
                raise CategoryDefaultsInvalid(f"{where}: plausible {name} must be a field with 0 < min < max")
            if "max_ratio" in band and not (isinstance(band["max_ratio"], (int, float)) and band["max_ratio"] >= 1):
                raise CategoryDefaultsInvalid(f"{where}: plausible {name} max_ratio must be a number >= 1")
        except (KeyError, TypeError):
            raise CategoryDefaultsInvalid(f"{where}: plausible {name} needs numbers min, max") from None
    base = row.get("baselines")
    if base is not None:                      # whole or not at all: a composition never mixes in a made-up amount
        try:
            amounts = [base[k] for k in BASELINES] + [side for k in BASELINE_SIDES for side in base[k]]
            good = set(base) == {*BASELINES, *BASELINE_SIDES, "approved_by", "approved_at", "basis"} \
                and all(type(a) in (int, float) and a > 0 for a in amounts) and all(base.values()) \
                and all(len(base[k]) == 2 and base[k][0] >= base[k][1] for k in BASELINE_SIDES)
        except (KeyError, TypeError):
            good = False
        if not good:
            raise CategoryDefaultsInvalid(
                f"{where}: baselines needs {', '.join(BASELINES)} (numbers > 0), {', '.join(BASELINE_SIDES)} "
                "([width, height], width >= height > 0), approved_by, approved_at and basis, and nothing else")
    own = row.get("own_box")
    if own is not None:                       # the same rule as baselines: whole, approved and explained
        try:
            good = set(own) == {*OWN_BOX, *OWN_BOX_BANDS, "approved_by", "approved_at", "basis"} \
                and all(type(own[k]) in (int, float) and own[k] > 0 for k in OWN_BOX) and all(own.values()) \
                and all(len(own[k]) == 2 and 0 < own[k][0] < own[k][1] for k in OWN_BOX_BANDS)
        except (KeyError, TypeError):
            good = False
        if not good or base is not None:
            raise CategoryDefaultsInvalid(
                f"{where}: own_box needs {', '.join(OWN_BOX)} (numbers > 0), {', '.join(OWN_BOX_BANDS)} ([min, max], "
                "0 < min < max), approved_by, approved_at and basis, and nothing else; never beside baselines")
    pack = row.get("pack")
    if pack is not None and not (isinstance(pack, dict) and set(pack) <= {"max", "words", "grid", "basis"} and pack.get("basis")
                                 and pack.get("grid") in (None, True)
                                 and (pack.get("max") is None or type(pack["max"]) is int and pack["max"] >= 2)
                                 and set(pack.get("words") or ()) <= {*PACK_ROW_WORDS, *PACK_ALONE_WORDS}):
        raise CategoryDefaultsInvalid(f"{where}: pack needs basis, max (a whole number >= 2), words (of "
                                      f"{', '.join([*PACK_ROW_WORDS, *PACK_ALONE_WORDS])}) and grid (true), and "
                                      "nothing else")
    _check_fields(where, row.get("fields"))
    _check_compose(where, row.get("compose_by_count"))
    for kind in row.get("kinds") or []:
        named = f"{where} kind {kind.get('kind')}"
        if not kind.get("kind") or not kind.get("basis") or set(kind) - {"kind", "match", "alone", "unless",
                                                                          "strong", "always", "lofts", "fields",
                                                                          "basis", "spec", "pick_one", "light"}:
            raise CategoryDefaultsInvalid(f"{named}: needs kind, match, fields and basis (alone, unless, strong, "
                                          "always, lofts, spec, pick_one, light optional)")
        light = kind.get("light")
        if light is not None:
            if not (isinstance(light, dict) and set(light) == {"match", "fields"}):
                raise CategoryDefaultsInvalid(f"{named}: light must be {{match, fields}}")
            try:
                re.compile(light["match"])
            except (TypeError, re.error) as e:
                raise CategoryDefaultsInvalid(f"{named}: light match: {e}") from None
            _check_fields(f"{named} light", light["fields"])
        pick = kind.get("pick_one")
        if pick is not None and not (isinstance(pick, str) and re.compile(pick).groups >= 1):
            raise CategoryDefaultsInvalid(f"{named}: pick_one must be a regular expression with a count as group 1")
        spec = kind.get("spec")
        if spec is not None and not (isinstance(spec, dict) and spec and all(
                isinstance(k, str) and isinstance(v, str) for k, v in spec.items())):
            raise CategoryDefaultsInvalid(f"{named}: spec must be {{spec row label: regular expression}}")
        span = kind.get("lofts")
        if span is not None and not (isinstance(span, list) and len(span) == 2
                                     and all(type(n) is int for n in span) and 2 <= span[0] <= span[1]):
            raise CategoryDefaultsInvalid(f"{named}: lofts must be [min, max], whole numbers, 2 <= min <= max")
        try:
            for key in ("match", "alone", "unless", "strong", "always"):
                if kind.get(key) is not None:
                    re.compile(kind[key])
            for pattern in (kind.get("spec") or {}).values():
                re.compile(pattern)
            re.compile(kind["match"])
        except (KeyError, TypeError, re.error) as e:
            raise CategoryDefaultsInvalid(f"{named}: match / alone / unless must be regular expressions: {e}") \
                from None
        _check_fields(named, kind.get("fields"))


# the optional `compose_by_count` block (50002783, 2026-11-17; description_measures.compose_by_count reads it)
COMPOSE_KEYS = {"item_g", "writes", "confidence", "count_from", "skip", "approved_by", "approved_at", "basis"}
COMPOSE_CONFIDENCE = ("labelled_sum", "one_weight_times_count")
COMPOSE_COUNT_FROM = ("variant", "title_if_one_count")
COMPOSE_SKIPS = ("reference_club", "amazon_item_weight", "more_values_than_count", "mixed_gender",
                 "title_lofts_over_variant", "held", "single_club")


def _check_compose(where: str, block: Any) -> None:
    """The composition of a set's weight from its clubs' weights: the listed keys only, approved and explained; an
    item band 0 < min < max; it writes product_weight_g only (a box is never raised by it: PGM's 8 lofts x 462 g)."""
    if block is None:
        return
    try:
        good = set(block) == COMPOSE_KEYS and all(block[k] for k in ("approved_by", "approved_at", "basis")) \
            and 0 < block["item_g"]["min"] < block["item_g"]["max"] and block["writes"] == ["product_weight_g"] \
            and set(block["confidence"]) == set(COMPOSE_CONFIDENCE) \
            and all(type(c) is int and 1 <= c <= 3 for c in block["confidence"].values()) \
            and block["count_from"] and set(block["count_from"]) <= set(COMPOSE_COUNT_FROM) \
            and set(block["skip"]) <= set(COMPOSE_SKIPS)
    except (KeyError, TypeError):
        good = False
    if not good:
        raise CategoryDefaultsInvalid(
            f"{where}: compose_by_count needs {', '.join(sorted(COMPOSE_KEYS))} and nothing else: item_g {{min, max}} "
            f"(0 < min < max), writes [product_weight_g], confidence {{{', '.join(COMPOSE_CONFIDENCE)}}} (1-3), "
            f"count_from of {', '.join(COMPOSE_COUNT_FROM)}, skip of {', '.join(COMPOSE_SKIPS)}")


def _check_fields(where: str, fields: Any) -> None:
    for name in FIELDS:
        v = (fields or {}).get(name) or {}
        try:
            if not 0 < v["low"] <= v["central"] <= v["high"]:
                raise CategoryDefaultsInvalid(f"{where}: {name} must be 0 < low <= central <= high")
        except (KeyError, TypeError):
            raise CategoryDefaultsInvalid(f"{where}: {name} needs numbers low, central, high") from None


# an age, a height, a size, a loft or a year next to a club word is not a count of clubs (2026-11-12, junior clubs:
# "골프클럽 6~8세 드라이버" read as "클럽 6", three single GB clubs of 21-34,000 KRW took the set's box, $709-719;
# "웨지 클럽 56도웨지" the same, $729): taken out of the words before the kinds are read
_MEASURE = re.compile(r"\d+\s*(?:[~\-]\s*\d+\s*)?(?:세(?:\s*이상|\s*부터)?|cm|센치|mm|도|°|사이즈|size|년)"
                      r"|(?<!\d)20\d\d(?!\d)", re.I)


def _measure_words(text: str | None) -> str:
    return _MEASURE.sub(" ", text or "")


# A wedge's loft in a variant's value (44-72): "52 56 degree (2PCS)", "G 52도 + S 56도 + L 60도", "Black Set (52 56
# 60)", "Layer-50/56". Not a range ("52-56", "50~54": no count), a count or a size ("52개", "56cm", "60g"), nor
# glued ("5256"). 2026-11-17 (the W8 review, 50002783): "세" is an age ("6~8세"), never "세트" ("왼손 52 56 60 세트",
# "52/56세트" read 2 and 1); a dash after a model code is no range ("LH01-52 56 60 Degree" read 2): the range guard
# wants a number of one or two digits with no letter before it. A loft counts when it carries 도 / ° / degree or
# stands in a run of lofts (only separators and a letter or two between them, "52Y 56Y"): a lone bare number is a
# shaft's weight or flex ("50도 / Diamana 60 S", "52도 / 스틸파이버 / i70 A", "60 normal / 48°/52°/56°").
_LOFT = re.compile(r"(?<![\d.])(?<!(?<![A-Za-z])\d\d[~\-])(?<!(?<![A-Za-z\d])\d[~\-])(?<!\d\s[~\-])"
                   r"(4[4-9]|[56]\d|7[0-2])(?![\d.])(?!\s*[~\-]\s*\d)"
                   r"(?!\s*(?:g(?![a-z])|그램|개|종|cm|mm|kg|세(?!트)|%|원|만|p(?![a-z])|pcs|피스|자루|본|인치|inch|\"))", re.I)
_LOFT_MARK = re.compile(r"\s*(?:도|°|˚|deg)", re.I)
_LOFT_GAP = re.compile(r"[A-Za-z]{0,2}\s*(?:도|°|˚|deg(?:ree)?s?)?\s*[/,+&\-·\s]*\s*[A-Za-z]{0,2}\s*", re.I)


def lofts(text: str | None) -> int:
    """How many distinct lofts a variant's value names (read before _measure_words, which drops "52도"): a number
    marked as a loft, or a bare one next to another loft (_LOFT's comment)."""
    text = text or ""
    found = list(_LOFT.finditer(text))
    out: set[str] = set()
    for i, m in enumerate(found):
        gaps = ([text[found[i - 1].end():m.start()]] if i else []) + \
               ([text[m.end():found[i + 1].start()]] if i + 1 < len(found) else [])
        if _LOFT_MARK.match(text, m.end()) or any(_LOFT_GAP.fullmatch(g) for g in gaps):
            out.add(m.group(1))
    return len(out)


def default_kind(row: Mapping[str, Any], title: str | None, variant_name: str | None,
                 siblings: Sequence[str | None] | None = None,
                 spec_rows: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any] | None:
    """The row's kind of product (`kinds`) a variant is, for its defaults; None: the row's own fields. The title and
    the variant's words are read apart (glued, "...클럽" + "6~8세" read as "클럽 6", a count). A kind is taken when
`always` is in the variant's own words (단품: sold alone, whatever the title says); when
    `alone` is in the variant's own words, `unless` is not, and the title has no `strong` word (a variant that names
    one club of a "퍼터 클럽 세트" listing is that club; of a 풀세트 it is the set's choice); or when `match` is in the
    title or the variant and `unless` in neither (the owner, 2026-11-11: a single junior club gets a single club's
    box, a set the set's; in doubt the set's, the larger, box).
    A kind with `lofts` [min, max] counts a set (50002783 two_wedges / four_plus, 2026-11-17): the variant's own
    count first, its `match` or that many distinct lofts in its value (lofts()); a variant naming two or more lofts
    of another count is never the title's. Else the title's `match`, only when the listing has one variant or every
    variant (`siblings`: all the variants' values; None: not known) names as many lofts. `unless` in either blocks.
    2026-11-25 (the owner, 50002816 rainwear): `unless` is searched in the title and in the variant apart, so a `^`
    look-ahead reads one whole text ("names one coat or cape and no second garment": 레인슈트 typed as a search keyword
    on a coat is no suit), and a `match` may refuse a word by what stands before it (선물세트, 웨이스트백 세트).
    2026-12-06 (50003353, the owner's yes): a kind's `spec` {label: pattern} takes it as `match` does, from the
    product's spec rows (`spec_rows`, /products/specs `specs`): a jar titled '소이캔들 특 대용량 1000ml' says
    형태: 컨테이너형 there only; `unless` still blocks it."""
    t, v = _measure_words(title), _measure_words(variant_name)
    own_lofts = lofts(variant_name)

    def has(key: str, text: str) -> bool:
        return bool(kind.get(key)) and re.search(kind[key], text) is not None
    for kind in row.get("kinds") or []:
        if has("always", v) or has("alone", v) and not has("unless", v) and not has("strong", t):
            return dict(kind)
        blocked = has("unless", t) or has("unless", v)
        span = kind.get("lofts")
        if span:
            if blocked:
                continue
            if has("match", v) or span[0] <= own_lofts <= span[1]:
                return dict(kind)
            alike = siblings is None or len(siblings) <= 1 or len({lofts(s) for s in siblings}) == 1
            if has("match", t) and own_lofts < 2 and alike:
                return dict(kind)
            continue
        if _picks_one(kind, t, v, siblings):
            continue
        if (has("match", t) or has("match", v) or _spec_says(kind, spec_rows)) and not blocked:
            return _lightened(kind, t, v)
    return None


def _lightened(kind: Mapping[str, Any], title: str, variant: str) -> dict[str, Any]:
    """The kind, with its `light` fields when its `light.match` is in the title or the variant (2026-12-12, the
    Tapers pilot of 30: a seller's set of two tealights in a pulp box, Allure Room 9755209294 "2025 새해 티라이트
    캔들세트", took the set's 400 g default; the kind's name stays, placement reads it)."""
    light = kind.get("light")
    if light and (re.search(light["match"], title) or re.search(light["match"], variant)):
        return {**{k: v for k, v in kind.items() if k != "light"}, "fields": light["fields"]}
    return dict(kind)


def _picks_one(kind: Mapping[str, Any], title: str, variant: str, siblings: Sequence[str | None] | None) -> bool:
    """The kind's `pick_one` (a pattern whose group 1 is a count, 2026-12-10, 50003353 seller_set "[2-9]종") is all
    the title's `match` says and the listing has exactly that many distinct variants: N designs to choose one of,
    not a set of N (Lemier 12172901116 "같이살 개 6종", one dog of 6 by its option, went to Gifts at a set's 250 g).
    Never with a set's word in the title (세트, 선물세트, set) or a `match` in the variant's own words."""
    pattern, match = kind.get("pick_one"), kind.get("match")
    if not pattern or not match or not siblings or re.search(match, variant or ""):
        return False
    found = re.search(pattern, title or "")
    if not found or re.search(r"세트|셋트|(?i:set)", title or ""):
        return False
    rest = re.sub(pattern, " ", title or "")
    n = int(found.group(1))
    # or N designs by the first option, each in a second one ("석고트레이 7종": 7 shapes x painted / unpainted, 14
    # variants, 7528712042, 2026-12-12)
    return re.search(match, rest) is None and n in (len({s for s in siblings if s}),
                                                    len({s.split(" / ")[0] for s in siblings if s}))


def _spec_says(kind: Mapping[str, Any], spec_rows: Sequence[Mapping[str, Any]] | None) -> bool:
    """One of the kind's `spec` patterns found in the value of the product's spec row of its label."""
    wanted = kind.get("spec") or {}
    return any(r.get("label") in wanted and re.search(wanted[r["label"]], str(r.get("value") or "")) is not None
               for r in spec_rows or [])


def current_defaults(fields: dict[str, Any], specs: Mapping[str, Any], variant_id: str | None,
                     table: dict[str, Any], contents_kind: str | None = None,
                     section: str | None = None) -> dict[str, Any]:
    """A collected variant's fields with each category default as today's table gives it (the transform, 2026-11-11):
    a kept run is never rewritten, so a row changed after the collection (a new `kinds` entry, other low / central /
    high) reaches the product when it is prepared again. A default whose numbers and kind are today's is kept as it
    was collected (its table_version too: nothing changes for a product the change does not touch); a seller's value
    is never touched. `contents_kind`: the kind the product's contents line names (transform._CONTENTS_CANDLES, a
    seller's set of two candles), over the title's and the variant's (2026-12-07, the full Christmas job: Pepe Mood
    11222645358 and 5971861399 were seller sets in their notes but boxed as one figural candle, 200 g a set).
    `section`: the menu section the product was collected for; the row's `section_kinds` names the kind of a
    product no word names (2026-12-08, the Jar Candles pilot: Aronica 6205838094 "커피 캔들 500g 대용량", a jar
    collected for Jar Candles, was boxed as a 140 g figure and its stated 500 g refused as far above it)."""
    category = specs.get("category") or {}
    row = next((r for r in table.get("rows", []) if str(r["category_id"]) == str(category.get("id"))), None)
    if row is None:
        return fields
    name_of = {v.get("id"): v.get("name") for v in ((specs.get("options") or {}).get("variants") or [])}
    kind = default_kind(row, specs.get("name"), name_of.get(variant_id), list(name_of.values()), specs.get("specs"))
    if contents_kind and (not kind or kind["kind"] != contents_kind):
        kind = next((dict(k) for k in row.get("kinds") or [] if k.get("kind") == contents_kind), kind)
    if not kind and section and (named := (row.get("section_kinds") or {}).get(section)):
        kind = next((dict(k) for k in row.get("kinds") or [] if k.get("kind") == named), None)
    defaults = kind["fields"] if kind else row["fields"]
    out = dict(fields)
    for name, f in fields.items():
        if not isinstance(f, dict) or f.get("source") != "category_default" or name not in defaults:
            continue
        today = defaults[name]
        if all(f.get(k) == today[k] for k in ("low", "central", "high")) and f.get("kind") == (kind or {}).get("kind"):
            continue
        out[name] = {**{k: v for k, v in f.items() if k != "kind"}, **today,
                     **({"kind": kind["kind"]} if kind else {}), "table_version": row_version(table, row),
                     "approved_by": row["approved_by"], "approved_at": row["approved_at"]}
    return out


def current_bands(fields: dict[str, Any], specs: Mapping[str, Any], variant_id: str | None,
                  table: dict[str, Any]) -> dict[str, Any]:
    """A collected variant's seller values against today's band of its row (`plausible`), as variant_measures checks
    them at collection: a value outside is not taken (`contradiction`, `reason: implausible_for_category`; one side of
    a box out refuses the three, `box_not_whole`) and today's default fills the field. 2026-11-18, the chipper row's
    band came after its 59 collections: 7004743758's notice "중량: 962g" (an import's shipping weight) stayed the
    product weight; a band, like a default (current_defaults), reaches the product when it is prepared again. A value
    inside the band, a row without one: unchanged."""
    category = specs.get("category") or {}
    row = next((r for r in table.get("rows", []) if str(r["category_id"]) == str(category.get("id"))), None)
    bands = (row or {}).get("plausible") or {}
    out_of = [name for name, band in bands.items() if (f := fields.get(name)) and f.get("source") == "source_stated"
              and "value" in f and not band["min"] <= f["value"]["min"] <= f["value"]["max"] <= band["max"]]
    if not out_of or row is None:
        return fields
    reasons = {name: "implausible_for_category" for name in out_of}
    if any(name in SIDES for name in out_of):
        reasons.update({name: "box_not_whole" for name in SIDES if name not in reasons
                        and (fields.get(name) or {}).get("source") == "source_stated"})
    name_of = {v.get("id"): v.get("name") for v in ((specs.get("options") or {}).get("variants") or [])}
    kind = default_kind(row, specs.get("name"), name_of.get(variant_id), list(name_of.values()), specs.get("specs"))
    out = dict(fields)
    for name, reason in reasons.items():
        out[name] = {**default_field(row, kind, row_version(table, row), name),
                     "contradiction": [{k: v for k, v in fields[name].items() if k != "also"}], "reason": reason}
    return out


# ---- a weight the listing states once, against the variant's count of clubs (2026-11-17, the resend review D1) ----
# A weight written once for the whole listing (a product-scope row of the server, a line of the description) lands
# on every variant; on a set-or-pair listing it is one count's figure: Yamato 13164555233's "Package Weight : 1.13
# Kilograms" (a pair's) on its 3-wedge sets, Mile High Life 12178280377's 1610 g (its 3-wedge set's) on its pairs,
# Majek 13383747280's "Item Weight : 4 Pounds" (1814 g, its 3-piece's: 13312228253, 13468925033) on a 2-piece. On a
# row with count kinds (`lofts`) and `compose_by_count`, a stated weight of n clubs is plausible from n x the club's
# lowest weight (item_g.min, 380 g: 760 for two, 1140 for three) to the count's kind's high (the base row's for the
# count no kind spans, 3: two_wedges 1100 / 2200, base 2800 / 3800, four_plus 2800 / 3600), or up to n + 1 clubs'
# lowest when that is more (Yamato's 2-packs state 1.11 and 1.13 kg: 13406052242, 13372272290; two_wedges' product
# band 760-1140). The count: the kind's
# (`lofts` [min, ...]; the variant's own when inside it); for the base row the variant's own (that many lofts, one
# count word); not known: no band. Never the title's: agency titles are cut ("마제크 ... 컴플리트 세트 52° 갭
# 웨지GW 56° 샌드", 13383747280, is the 3-piece of UPC 792713116504 with 13312228253 / 13468925033, its 1814 g right;
# Ram 13386317152 "스핀3 웨지세트 - 52° 간격 56° 모래 6") or list a menu ("52 56 60 72도 세트", 13372037781).
WEIGHTS = ("product_weight_g", "package_weight_g")
_COUNT_WORD = re.compile(r"(?i)(?<![0-9])([2-9])\s*(?:개|종|pcs?|p(?![a-z])|피스|자루|본|piece|wedges?)")


def _own_count(text: str | None) -> int:
    """The clubs a text counts: its distinct lofts when two or more, else its one count word ("3PCS", "2개"); 0."""
    n = lofts(text)
    words = {int(m.group(1)) for m in _COUNT_WORD.finditer(_measure_words(text))}
    return n if n >= 2 else words.pop() if len(words) == 1 else 0


def package_kind(row: Mapping[str, Any], fields: Mapping[str, Any], title: str | None, variant_name: str | None,
                 siblings: Sequence[str | None] | None = None) -> dict[str, Any] | None:
    """The kind whose defaults the variant's package carries (a category default's `kind`; none: the base row),
    else default_kind() when no field is a default."""
    named = [f.get("kind") for f in fields.values() if isinstance(f, dict) and f.get("source") == "category_default"]
    if named:
        return next((dict(k) for k in row.get("kinds") or [] if k["kind"] == named[0]), None)
    return default_kind(row, title, variant_name, siblings)


def count_kind(row: Mapping[str, Any], kind: Mapping[str, Any] | None,
               variant_name: str | None) -> tuple[int, dict[str, Any] | None] | None:
    """(n clubs, the variant's kind: None for the base row) of a variant of `kind` (package_kind), for count_band;
    None: the row counts no clubs, the kind is no count (single_club) or the base row's count is not named."""
    spans = [k for k in row.get("kinds") or [] if k.get("lofts")]
    if not spans or not row.get("compose_by_count"):
        return None
    own = _own_count(variant_name)
    if kind is not None:
        if not kind.get("lofts"):
            return None
        return (own if kind["lofts"][0] <= own <= kind["lofts"][1] else kind["lofts"][0]), dict(kind)
    covered = {c for k in spans for c in range(k["lofts"][0], k["lofts"][1] + 1)}
    base = {c for c in range(2, max(k["lofts"][1] for k in spans) + 1) if c not in covered}     # {3}
    return (own, None) if own in base else None


def count_band(row: Mapping[str, Any], counted: tuple[int, dict[str, Any] | None] | None
               ) -> dict[str, tuple[float, float]]:
    """{weight field: (low, high)} plausible for that many clubs (the comment above); {}: no count."""
    if not counted:
        return {}
    n, kind = counted
    fields = (kind or row)["fields"]
    club = row["compose_by_count"]["item_g"]["min"]
    return {name: (n * club, max(fields[name]["high"], (n + 1) * club)) for name in WEIGHTS if name in fields}


# ---- a multi-pack: one item sold n times in one order (the owner, 2026-11-28: "в корее очень часто предлагают 1+1
# или набор из несколько штук ... продавать так же, не отбрасывать") ----
# The count stands as its own token: "[1+1] 힐크릭 ... 항공커버" (11146858238), "1+1 봄 여름 가을 골프 바지 ... (M7OPSP05)"
# (13094035472), "... 드라이버 (1+1)" (13375788729); never "7+9+PW" (11243408048), "5 +1인치" (13390495395),
# "52도+56도" or "11.5+3+U4+7개" (12737115491). A count word (N개입, N팩, N개 세트 / 묶음 / 구성, N장, N매, N벌,
# N켤레, N족; a bare N개 in a variant's value) is read only in a row whose unit is a piece: in a club row
# (`unit: set`) "N개 / N팩 / N개입" count clubs ("웨지 3개입 팩", 13468741368; "골프클럽세트 10개입", 11562353672), so
# only the a+b token counts there. "pcs" is never read: "땀패드 3PCS 패킹 에디션" (11716939714) is a gift.
# 2026-11-28 (the review): the token may be followed by Hangul and stand after or before a bracket or a star
# ("1+1기획/ PRGR ... 웨지" 7825655039, "[특가]1+1", "1+1이벤트", "골프바지 1+1특가", "★1+1★"); never after a digit,
# a letter (a model name: "비키3 + 0001캐디백" 13022254513), "." or "+", nor before a digit, a Latin letter, "+",
# 인치, 도 or 번 ("7+9+PW", "5 +1인치", "52도+56도", "12+볼백", "11.5+3+U4", "선택1+3번우드" 6655509590).
# What it counts (_plus): in a club row only "1+1" ("로마로 ... 아이언 7+1 세트" 13673389621 / "(7+1)세트"
# 13673399741 is seven irons and a wedge, one set); in a piece row a promotion, b <= a <= 4 ("1+1", "2+1", "3+1",
# "2+2"): every a+b in the shop's piece rows' titles is a 1+1 (read 2026-11-28), and a count past 4 or a b above
# a reads as parts or sizes, not a deal.
UNITS = ("piece", "set")
PACK_PLUS = re.compile(r"(?<![\dA-Za-z가-힣.+])([1-9])\s*\+\s*([1-9])(?![\dA-Za-z.%]|\s*(?:\+|인치|도|번|°))")
PROMO_MAX = 4                       # a piece row's a+b reads as a promotion up to 4+4 (b <= a)
PACK_WORD = re.compile(r"(?<![\d.])(\d{1,3})\s*(?:개입|팩|packs?|개\s*(?:세트|묶음|구성)|장|매|벌|켤레|족)"
                       r"(?![가-힣A-Za-z])", re.I)
# a buy-n offer: "2+1 ... 2개구매시1개더드림", "2개 구매 시 1개 증정" (Dear my candle 6008038510, 2026-12-06): one order
# is one piece, the offer is on several orders; the title's a+b is no pack then
PACK_OFFER = re.compile(r"\d+\s*개\s*(?:이상\s*)?구매\s*시\s*\d+\s*개\s*(?:더|추가|증정|무료|서비스)")
PACK_WON = re.compile(r"원\s*플\s*원")
PACK_BARE = re.compile(r"(?<![\d.])(\d{1,3})\s*개(?![가-힣A-Za-z])")        # a variant's value only
# 단품 sells one, never a candle's "캔들단품" (2026-12-08, the Jar Candles pilot: 4826013542 "리얼 유칼립투스 460g
# 2개(캔들단품)", two candles without the warmer the listing also sells, was read as one)
PACK_ONE = re.compile(r"(?<![\d.])1\s*(?:개입|개|장|매|벌|켤레|족|팩)(?![가-힣A-Za-z])|(?<!캔들)(?<!캔들\s)단품|낱개")
PACK_MAX = 10                       # above it the package is not multiplied (a note multi_pack_large for the review)
# a piece row's count beside its weight or as a total (2026-12-09, the full Jar Candles job: Lumie's "630gX3개",
# "570gx2개", "570g 2개", "총 3개", "630g (6EA/BOX)" and "1+1+1" were read as one jar): the weight's own count, "총 N개",
# "N EA", a chain of 1s ("1+1+1": PACK_PLUS refuses a third term)
PACK_TIMES = re.compile(r"(?<![\d.,])\d{2,4}(?:\.\d+)?\s*(?:g|ml)\s*(?:[x×*]\s*(\d{1,2})(?!\d)\s*(?:개|ea|pcs?)?"
                        r"|\s*(\d{1,2})\s*개(?![가-힣A-Za-z]))", re.I)
PACK_TOTAL = re.compile(r"총\s*(\d{1,2})\s*개(?![가-힣A-Za-z])")
PACK_EA = re.compile(r"(?<![\d.A-Za-z])(\d{1,2})\s*EA(?![A-Za-z])", re.I)
# the same weight added up, one a piece ("라이트 미듐자 2개 198g+198g", Pray 5866192445, 2026-12-09: two jars of the
# scents chosen, priced as one jar of 396 g)
# scents chosen, priced as one jar of 396 g); the whole run only (never "100g+100g+50g", a set of three: the code
# review 2026-12-09), never a gift's ("미니캔들 30g+30g 증정", "샘플 10g+10g")
PACK_SAME_G = re.compile(r"(?<![\d.,])(?<!\+)(?<!\+\s)(\d{2,4})\s*g(?:\s*\+\s*\1\s*g(?![a-zA-Z]))+(?!\s*\+)", re.I)
PACK_SAME_GIFT = re.compile(r"증정|사은품|샘플|서비스|덤|(?i:gift|free|sample)")
PACK_CHAIN = re.compile(r"(?<![\d+])1(?:\s*\+\s*1){2,4}(?![\d+])")
# a row's own count words (its optional `pack` block, `words`; 2026-12-11, Choux Home Scents: the sellers of sachets,
# tags and tablets write the count as the candles' sellers do not): light_g a one-digit weight's count ("8gx5개" Presh
# 11489761520, "3g, 5개" Lumie 12305565236), comma_g a comma between the weight and its count (", 15g, 6개" Aronica
# 9031140868; the owner 2026-12-11: Aronica's "15g, 6개" is six sachets a unit, 10759741529 / 9031139890 / 9031139591
# sold by the pack of 6, sets of 18 / 36 / 54), p a count in P ("40G 2P세트" 12669131693, "15P"; never "2PSET", "3Pcs", "2PM": a letter after the P)
PACK_ROW_WORDS: dict[str, re.Pattern[str]] = {
    "light_g": re.compile(r"(?<![\d.,])\d(?:\.\d+)?\s*(?:g|ml)\s*(?:[x×*]\s*(\d{1,2})(?!\d)\s*(?:개|ea|pcs?|p(?![a-z]))?"
                          r"|,?\s*(\d{1,2})\s*개(?![가-힣A-Za-z]))", re.I),
    "comma_g": re.compile(r"(?<![\d.,])\d{1,4}(?:\.\d+)?\s*(?:g|ml)\s*,\s*(\d{1,2})\s*개(?![가-힣A-Za-z])", re.I),
    "p": re.compile(r"(?<![\d.A-Za-z])(\d{1,2})\s*p(?![a-z])", re.I),
    # 2026-12-12, the Tapers pilot of 30: candle_n a tealight's or votive's count after its word ("티라이트 4구"
    # Allure Room 6953458857, "티라이트 소이 캔들 6구 세트" Pepe Mood 4587999717, "보티브캔들 3개 홀더 세트" 9204095173,
    # its holder's 개 counted, "3개 홀더 세트"), never a holder's slots ("티라이트 2구 홀더" 2013945742) nor across a
    # holder's word, nor a set's kinds ("보티브4종 선물세트A": the set's own default holds them);
    # times_n a count after an x at a word's end ("레몬 라벤더 X5", Yankee 13891575531), never a size's "5 x 5"
    "candle_n": re.compile(r"(?:보티브|티\s*라이트)(?:(?!홀더|촛대)[가-힣\s]){0,8}?(\d{1,2})\s*"
                           r"(?:(?:개입|개)(?![가-힣A-Za-z]|\s*(?:이상|구매|중|택))"
                           r"|구(?![가-힣A-Za-z]|\s*(?:홀더|촛대|캔들\s*홀더)))", re.I),
    "times_n": re.compile(r"(?:(?<=[가-힣])|(?<=[가-힣]\s))[xX×]\s*(\d{1,2})(?![\d가-힣A-Za-z.]|\s*(?:\d|cm|mm))"),
}
# a row's count word read in the title only when the product sells one variant and that variant names no count
# (2026-12-11, the Home Scents probe: Lumie 11659514170 "르미에 아이엠퍼퓸택 종이 방향제 2개 ...", one variant
# "아이엠퍼퓸택", sells two tags; "Set of 10" shipped 20): title_bare a bare N개 right after the piece's own word
# (방향제, 디퓨저, 사쉐, 택, 타블렛, 오너먼트), never after another noun ("할로겐전구 2개 선물 워머세트" 3861528975: two
# bulbs of one warmer; "답례품 2개+2개" 9811556961), never before +, 이상, 구매, 주문, 부터, 까지 or 중
PACK_ALONE_WORDS: dict[str, re.Pattern[str]] = {
    "title_bare": re.compile(r"(?:방향제|디퓨저|사쉐|사셰|샤쉐|(?<!선)택|타블렛|타블릿|오너먼트)\s*(\d{1,2})\s*개"
                             r"(?![가-힣A-Za-z]|\s*(?:\+|이상|이하|구매|주문|부터|까지|중))"),
}


def row_unit(row: Mapping[str, Any] | None) -> str:
    """The row's optional `unit` (2026-11-28): "set" for a club row, whose counts are clubs; else "piece"."""
    return str((row or {}).get("unit") or "piece")


def _plus(a: int, b: int, unit: str) -> bool:
    """An a+b token counts a pack (the comment above PACK_PLUS): a club row's "1+1" only; a piece row's promotion."""
    return (a, b) == (1, 1) if unit == "set" else b <= a <= PROMO_MAX


def pack_words(row: Mapping[str, Any] | None) -> tuple[str, ...]:
    """The row's own count words (its `pack` block's `words`, PACK_ROW_WORDS), () without the block."""
    return tuple((((row or {}).get("pack") or {}).get("words")) or ())


def pack_max(row: Mapping[str, Any] | None) -> int:
    """The most pieces one carton multiplies for this row: its `pack` block's `max` (2026-12-11, home scents 24),
    else PACK_MAX."""
    return int(((row or {}).get("pack") or {}).get("max") or PACK_MAX)


def _pack_in(text: str, unit: str, variant: bool, words: Sequence[str] = ()) -> tuple[int, str] | None:
    """(n, the words) one text counts as a pack, None: it counts none. "1개" / 단품 in a variant: (1, ...). `words`:
    the row's own count words (PACK_ROW_WORDS), read after the shared weight counts."""
    plus = next((m for m in PACK_PLUS.finditer(text) if _plus(int(m.group(1)), int(m.group(2)), unit)), None)
    if plus:
        return int(plus.group(1)) + int(plus.group(2)), plus.group(0).strip()
    if one_plus_one := PACK_WON.search(text):           # "원플원" is a 1+1 written out (2026-12-08, Haribo jars)
        return 2, one_plus_one.group(0)
    if unit != "piece":
        return None
    if chain := PACK_CHAIN.search(text):
        return chain.group(0).count("1"), chain.group(0).strip()
    if (same := PACK_SAME_G.search(text)) and not PACK_SAME_GIFT.search(
            text[max(0, same.start() - 12):same.start()] + " " + text[same.end():same.end() + 12]):
        return same.group(0).count("+") + 1, same.group(0).strip()
    for counted in (PACK_TIMES, PACK_TOTAL, PACK_EA, *(PACK_ROW_WORDS[w] for w in words if w in PACK_ROW_WORDS)):
        if (m := counted.search(text)) and (n := int(next(g for g in m.groups() if g))) >= 1:
            return n, m.group(0).strip()
    if variant and (one := PACK_ONE.search(text)):
        return 1, one.group(0)
    word = PACK_WORD.search(text) or (PACK_BARE.search(text) if variant else None)
    if word and int(word.group(1)) >= 1:
        return int(word.group(1)), word.group(0).strip()
    return None


# a holder's option counting the candles that come with it is no pack of holders (2026-12-12, the Candle
# Accessories review: Dear My Candle 5888042117 "티라이트SET구매(티라이트4개/향X)", one lamp holder and four tealights,
# was boxed and priced as four holders)
PACK_NOT_CONSUMABLES = frozenset({"50003354"})
PACK_CONSUMABLE = re.compile(r"(?:티라이트|양초|캔들|심지|(?<![가-힣])초)\s*\d{1,3}\s*(?:개입|개|ea|p)", re.I)


def pack_count(row: Mapping[str, Any] | None, title: str | None,
               variant_name: str | None, alone: bool = False) -> tuple[int, str] | None:
    """How many of the item one order of this variant sells -> (n, "title 1+1" | "variant 2개입"), None: no count
    (one). The variant's own count first; the title's when the variant counts nothing itself, and in a set row only
    when the variant names no clubs (_own_count 0, fewer than two lofts: 13699940318's "52도... +56도... (2개세트)" is
    two wedges, not two of its 1+1). (1, ...): a variant naming one piece of a 1+1 listing sells one. `alone`: the
    product sells this one variant only; then the row's PACK_ALONE_WORDS read the title too (2026-12-11, home scents:
    "종이 방향제 2개")."""
    unit, words = row_unit(row), pack_words(row)
    if row is not None and str(row.get("category_id")) in PACK_NOT_CONSUMABLES:
        variant_name = PACK_CONSUMABLE.sub(" ", variant_name or "")
    own = _pack_in(variant_name or "", unit, True, words)
    if own:
        return own[0], f"variant {own[1]}"
    if unit == "set" and (_own_count(variant_name) or lofts(variant_name) >= 2):
        return None
    if PACK_OFFER.search(title or ""):
        return None
    said = _pack_in(title or "", unit, False, words)
    if said and said[0] >= 2:
        return said[0], f"title {said[1]}"
    for word in (w for w in words if alone and unit == "piece" and w in PACK_ALONE_WORDS):
        if (m := PACK_ALONE_WORDS[word].search(title or "")) and int(m.group(1)) >= 2:
            return int(m.group(1)), f"title {(title or '')[m.start(1):m.end()].strip()}"
    return None


def _times(f: Mapping[str, Any], n: float, plus: float = 0) -> dict[str, Any]:
    """A field's numbers times n (plus a constant): a default's low / central / high, a value's min / max."""
    if "central" in f:
        return {**f, **{k: round(f[k] * n + plus) for k in ("low", "central", "high") if k in f}}
    value = f.get("value") or {}
    return {**f, "value": {k: round(value[k] * n + plus) for k in ("min", "max") if k in value}}


def _one(f: Mapping[str, Any]) -> Any:
    return f["central"] if "central" in f else (f.get("value") or {}).get("max")


def _packed(f: Mapping[str, Any] | None) -> bool:
    """The seller's own packed figure (a weight with the package, a box): the shipment as he sends it, kept. A box
    read in the description is one only under its "PACKAGE" label (description_measures._labelled_box, candles;
    2026-12-10, the Sculptural 100 review): his other description boxes stack per piece as before."""
    return f is not None and f.get("source") in ("source_stated", "description_image") and f.get("kind") == "packed"


# A category default's box since table version 28 (the owner 2026-11-28, ShopNShip ships a soft item in a box) is the
# item as folded plus about 1 cm of wall on each side (category_measures.json "Version 28"): n pieces stack inside one
# set of walls, the shortest side n x (side - 2 walls) + 2 walls (the review 2026-11-28: 13331021498's 1+1 of a
# 31 x 26 x 5 cm top is 31 x 26 x 8 cm, not 10). A default of an older version (the travel covers' 27, the shoes' maker
# box 24, the stand bag's carton 22) and a composed or stated side carry no such wall: the side x n.
BOX_WALL_MM = 10
WALLED_SINCE = 28


def _walled(f: Mapping[str, Any]) -> bool:
    """A category default's side whose box carries BOX_WALL_MM a side (its table_version WALLED_SINCE or later)."""
    try:
        return f.get("source") == "category_default" and int(f.get("table_version") or 0) >= WALLED_SINCE
    except (TypeError, ValueError):
        return False


GRID_MM = 300        # a block's longest side at most this (or the piece's own longest side)


def _grid(fields: Mapping[str, Any], n: int) -> list[tuple[dict[str, Any], int]] | None:
    """n pieces laid in a block (a row's `pack.grid`, 2026-12-12, the Tapers pilot of 5: a bag of 50 tealights, 42 x
    42 x 18 mm each, stacked on its short side made a 90 cm tube): k pieces along each side of the piece, the block's
    least volume (no empty place, or the fewest) whose longest side is at most GRID_MM or the piece's own, then the
    shortest longest side -> [(side's field, k)], longest side first; None: a side without a number. A short stack
    stays a stack (three tins 195 x 68 x 68)."""
    sides = sorted((dict(fields[k]) for k in SIDES), key=lambda f: -(_one(f) or 0))
    mm = [_one(f) for f in sides]
    if not all(isinstance(x, (int, float)) and x > 0 for x in mm):
        return None
    best: tuple[float, float, tuple[int, int, int]] | None = None
    for a in range(1, n + 1):
        for b in range(1, n // a + 2):
            c = -(-n // (a * b))
            dims = (a * mm[0], b * mm[1], c * mm[2])
            if max(dims) > max(GRID_MM, mm[0]):
                continue
            key = (dims[0] * dims[1] * dims[2], max(dims), (a, b, c))
            best = key if best is None or key[:2] < best[:2] else best
    if best is None:
        return None
    laid = sorted(zip(sides, best[2]), key=lambda fk: -((_one(fk[0]) or 0) * fk[1]))
    return laid


def pack_of(fields: dict[str, Any], n: int, row: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One variant's five fields for n pieces in one carton (2026-11-28): the product weight n x the piece's; the
    package weight n pieces plus one piece's carton overhead (package + (n - 1) x product); the box's shortest side x
    n (a walled default: the contents x n inside one set of walls, BOX_WALL_MM), the sides sorted longest first
    again. A seller's own packed weight is kept, raised to at least n x the product; his packed box is kept. Each
    changed field carries `pack` {count, one: the piece's number}. A set row (`unit: set`), n <= 1 or n > PACK_MAX:
    unchanged (a set ships as n boxes: shop_pricing.quote); the row's own `pack.max` for PACK_MAX (pack_max)."""
    if n <= 1 or n > pack_max(row) or row_unit(row) == "set" or not all(fields.get(k) for k in FIELDS):
        return fields
    out = dict(fields)
    product, package = fields[FIELDS[0]], fields[FIELDS[1]]
    if "contradiction" in product and "value" not in product and "central" not in product:
        return fields
    out[FIELDS[0]] = {**_times(product, n), "pack": {"count": n, "one": _one(product)}}
    one_g = _one(product) or 0
    if _packed(package):
        if (_one(package) or 0) < n * one_g:
            out[FIELDS[1]] = {**_times(package, 1, (n * one_g) - (_one(package) or 0)),
                              "pack": {"count": n, "one": _one(package)}}
    elif "central" in package and "central" in product:
        out[FIELDS[1]] = {**package, **{k: round(package[k] + (n - 1) * product[k]) for k in ("low", "central", "high")},
                          "pack": {"count": n, "one": _one(package)}}
    else:
        out[FIELDS[1]] = {**_times(package, 1, (n - 1) * one_g), "pack": {"count": n, "one": _one(package)}}
    if not any(_packed(fields[k]) for k in SIDES) and ((row or {}).get("pack") or {}).get("grid") \
            and (grid := _grid(fields, n)) is not None:
        for name, (f, k) in zip(SIDES, grid):
            out[name] = {**_times(f, k), "pack": {"count": n, "one": _one(f)}} if k > 1 else f
    elif not any(_packed(fields[k]) for k in SIDES):
        sides = [dict(fields[k]) for k in SIDES]
        low = min(range(len(sides)), key=lambda i: (_one(sides[i]) or 0, -i))     # the shortest, the last of equals
        # a side no thicker than its two walls holds no contents to stack (2026-12-11, home scents: a 20 mm sachet
        # or an 8 mm paper tag): its pieces stack whole
        walls = -(n - 1) * 2 * BOX_WALL_MM if _walled(sides[low]) and (_one(sides[low]) or 0) > 2 * BOX_WALL_MM else 0
        sides[low] = {**_times(sides[low], n, walls), "pack": {"count": n, "one": _one(sides[low])}}
        for name, f in zip(SIDES, sorted(sides, key=lambda s: -(_one(s) or 0))):
            out[name] = f
    return out


def default_field(row: Mapping[str, Any], kind: Mapping[str, Any] | None, version: Any, name: str) -> dict[str, Any]:
    """One field's category default as variant_measures writes it (the kind's numbers when a kind is given)."""
    defaults = kind["fields"] if kind else row["fields"]
    return {**defaults[name], "source": "category_default", "confidence": 1, **({"kind": kind["kind"]} if kind else {}),
            "reliability": row["reliability"], "table_version": version,
            "approved_by": row["approved_by"], "approved_at": row["approved_at"]}


def off_count(fields: dict[str, Any], band: Mapping[str, tuple[float, float]], row: Mapping[str, Any],
              kind: Mapping[str, Any] | None, version: Any) -> tuple[dict[str, Any], list[str]]:
    """The seller's product-scope weights (binding `product`: the listing's one statement) outside the count's band
    put back to the category default (`compared` the refused one, `rejected: implausible_for_count`) -> (fields,
    the names put back). A weight bound to the variant stays."""
    out, back = dict(fields), []
    for name, (low, high) in band.items():
        f = fields.get(name) or {}
        if f.get("source") != "source_stated" or (f.get("binding") or {}).get("scope") != "product" \
                or low <= f["value"]["max"] <= high:
            continue
        brief = {k: f[k] for k in ("source", "confidence", "from", "quote") if k in f}
        out[name] = {**default_field(row, kind, version, name),
                     "compared": {**brief, "value": f["value"]["max"], "rejected": "implausible_for_count"}}
        back.append(name)
    return out, back


def _belongs(candidate: dict[str, Any], variant_id: str | None) -> bool:
    binding = candidate.get("binding") or {}
    return binding.get("scope") == "product" or (binding.get("scope") == "variants"
                                                 and variant_id in binding.get("variant_ids", []))


INFERRED = {"bound_by_count_rank", "multiplied"}        # the value is stated, its binding / total worked out
OWN_KIND = {"product_weight_g": "net", "package_weight_g": "packed"}   # the sides come from packed boxes only


def confidence(field: str, c: dict[str, Any]) -> int:
    """5: stated with its kind; 4: stated, kind left open or the binding / total worked out (the scale is 1-5
    since 2026-11-10: the module's docstring)."""
    if INFERRED & set(c.get("flags") or []):
        return 4
    return 5 if c.get("kind") == OWN_KIND.get(field, "packed") else 4


def on_scale(fields: dict[str, Any]) -> dict[str, Any]:
    """A collected line's fields on today's scale: a seller's value (a contradiction's too) gets the confidence
    its own kind and flags give now. Lines collected before 2026-11-10 carry 1-3, and a prepared record must not
    mix the two scales (13389271367's typed box: 3 then, 5 now); a default is 1 on both, also on a line collected
    before the fields carried a confidence (2026-11-06)."""
    def level(name: str, f: dict[str, Any]) -> dict[str, Any]:
        f = {**f, "contradiction": [level(name, c) for c in f["contradiction"]]} if "contradiction" in f else f
        return {**f, "confidence": confidence(name, f)} if f.get("source") == "source_stated" else \
            {**f, "confidence": 1} if f.get("source") == "category_default" else f
    return {name: level(name, f) for name, f in fields.items()}


def _evidence(c: dict[str, Any], value: dict[str, float], field: str = "") -> dict[str, Any]:
    return {"value": value, "source": "source_stated", "confidence": confidence(field, c), "quote": c["quote"],
            "from": c["source"],
            "locator": c["locator"], "kind": c["kind"], "scope": c.get("scope"),
            "approximate": c.get("approximate", False), "flags": c.get("flags", []), "binding": c["binding"],
            **({"count": c["count"]} if c.get("count") else {})}


def _agree(values: list[dict[str, float]]) -> bool:
    return max(v["min"] for v in values) <= min(v["max"] for v in values) * 1.02      # 6.35 kg = 14 lb (6350.3 g)


def _pick(field: str, found: list[tuple[dict[str, Any], dict[str, float]]]) -> dict[str, Any] | None:
    """The first candidate (the most certain one first), or a contradiction note when they disagree."""
    if not found:
        return None
    if not _agree([v for _, v in found]):
        return {"contradiction": [_evidence(c, v, field) for c, v in found]}
    c, v = max(found, key=lambda f: confidence(field, f[0]))    # max keeps the first of equals
    return {**_evidence(c, v, field), "also": len(found) - 1}


def stated(measures: Mapping[str, Any], variant_id: str | None) -> dict[str, dict[str, Any]]:
    """The seller's values of the five fields for one variant (fields with none are left out)."""
    weights = [c for c in measures.get("weights", []) if _belongs(c, variant_id)]
    sizes = [c for c in measures.get("dimensions", []) if _belongs(c, variant_id)]
    product = [(c, c["value"]) for c in weights if c["kind"] in ("net", "unknown") and c["scope"] != "unit"
               and (c["scope"] == "set" or not measures.get("is_set"))]
    found = {"product_weight_g": product,
             "package_weight_g": [(c, c["value"]) for c in weights if c["kind"] == "packed"]}
    boxes = [c for c in sizes if c["kind"] == "packed" and len(c["values"]) == 3]
    for i, name in enumerate(SIDES):
        found[name] = [(c, {"min": s, "max": s}) for c in boxes for s in [sorted(c["values"], reverse=True)[i]]]
    return {name: picked for name, picked in ((n, _pick(n, f)) for n, f in found.items()) if picked}


def variant_measures(specs: Mapping[str, Any], table: dict[str, Any]) -> list[dict[str, Any]]:
    """[{variant_id, fields: {name: seller evidence | category default}, product_size}] per variant (one entry with
    variant_id null for a product without variants). Raises CategoryDefaultsMissing when a field needs the table and
    the leaf category has no row."""
    measures = specs.get("measures") or {}
    variants = [v.get("id") for v in ((specs.get("options") or {}).get("variants") or [])] or [None]
    category = specs.get("category") or {}
    row = next((r for r in table.get("rows", []) if str(r["category_id"]) == str(category.get("id"))), None)
    out = []
    names = {v.get("id"): v.get("name") for v in ((specs.get("options") or {}).get("variants") or [])}
    for variant_id in variants:
        kind = default_kind(row, specs.get("name"), names.get(variant_id), list(names.values()),
                            specs.get("specs")) if row else None
        fields: dict[str, Any] = stated(measures, variant_id)
        for name, band in ((row or {}).get("plausible") or {}).items():
            f = fields.get(name)
            if f and "value" in f and not band["min"] <= f["value"]["min"] <= f["value"]["max"] <= band["max"]:
                fields[name] = {"contradiction": [{k: v for k, v in f.items() if k != "also"}],
                                "reason": "implausible_for_category"}
        # a box is one statement: one side out of its band refuses the three (as description_measures.merge_fields;
        # 13372006463's one-wedge box 37.2 x 2 x 1 in on a set's page must not leave 945 x 51 mm beside a default)
        if any(fields.get(name, {}).get("reason") == "implausible_for_category" for name in SIDES):
            for name in SIDES:
                f = fields.get(name)
                if f and "value" in f:
                    fields[name] = {"contradiction": [{k: v for k, v in f.items() if k != "also"}],
                                    "reason": "box_not_whole"}
        for name in FIELDS:
            if name in fields and "contradiction" not in fields[name]:
                continue
            if row is None:
                raise CategoryDefaultsMissing(category.get("id"), category.get("name"))
            fields[name] = {**default_field(row, kind, row_version(table, row), name),
                            **({k: fields[name][k] for k in ("contradiction", "reason") if k in fields[name]}
                               if name in fields else {})}
        product, package = fields["product_weight_g"], fields["package_weight_g"]
        if product["source"] == "source_stated" and package["source"] == "category_default" \
                and package["central"] < product["value"]["max"]:
            package["flags"] = ["below_stated_product"]      # 6630856593: 7000 g default, 11.5 kg stated
        product_size = [c for c in measures.get("dimensions", []) if _belongs(c, variant_id)
                        and c["kind"] in ("product", "unknown")]          # sizes not marked as the package
        out.append({"variant_id": variant_id, "fields": {n: fields[n] for n in FIELDS}, "product_size": product_size})
    return out
