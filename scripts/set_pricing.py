"""Sets made by us of one Naver product: a shop that sells with free delivery sells n pieces in one carton, so the
delivery is paid once (the owner, 2026-12-04, Choux Candles; PRICE.md "Sets").

Pure functions, no file and no network: the shop's numbers are shop_pricing.SetRule (`Delivered.sets`, by Naver leaf
id; a category without one is returned as it came, the same object). The price of a set is the shop's own
Policy.quote of a variant that costs n pieces and ships in the set's carton.

    product = set_pricing.expand(product, policy(shop), category_id)     # its variants are the sets

Which sets (`sizes`): the first ladder of the rule whose smallest set, largest set and largest parcel are inside its
limits, by the dearest variant: one choice for the whole product. A product already published keeps its sizes (`keep`,
the ledger's `sets`) until a limit is passed by more than KEEP_SLACK.
"""
import json
import math
import re
from decimal import Decimal
from typing import Any, Mapping, Sequence

from shop_pricing import SIDES, Policy, PriceError, SetRule, package_number

OPTION = "Set Size"
KEEP_SLACK = Decimal("1.10")
SHOPIFY_OPTIONS, SHOPIFY_VARIANTS = 3, 100
_EVERY = re.compile(r"(\d+)\s*개마다")                     # "1개마다 부과": the fee again for every n pieces
_FROM = re.compile(r"(\d+)개(?:~\d+개|\s*이상)\s*([\d,]+)원")           # "3개~4개 9,000원, 5개 이상 13,500원"
_FREE_FROM = re.compile(r"([\d,]+)\s*원\s*이상\s*구매\s*시\s*무료")      # "50,000원 이상 구매 시 무료"


# a seller's own set (the kind seller_set) is counted in sets: "2 Sets", never "Set of 2" after "... Candle Set" (the
# owner 2026-12-08: Siwolhyang 6010077500 "Christmas Tree and Snowman Sculptural Candle Set, Set of 2" read as one
# set of two candles while two sets of two ship)
def value(n: int, seller_set: bool = False) -> str:
    return "Single" if n == 1 else f"{n} Sets" if seller_set else f"Set of {n}"


def seller_set(product: Mapping[str, Any]) -> bool:
    """The product is the seller's own set (attributes.kind seller_set): its sets are counted in sets."""
    return ((product.get("attributes") or {}).get("kind") or {}).get("value") == "seller_set"


def korea_krw(delivery: Mapping[str, Any] | None, goods_krw: int, n: int) -> int:
    """The seller's delivery in Korea for n pieces bought at once. A rule whose text is not read is charged (a
    threshold taken as not reached, a fee per piece): the price never falls short of it."""
    d = delivery or {}
    fee, kind, text = int(d.get("base_fee") or 0), d.get("fee_type"), d.get("policy_text") or ""
    if kind == "FREE":
        return 0
    if kind == "UNIT_QUANTITY_PAID":
        every = _EVERY.search(text)
        return fee * math.ceil(n / max(1, int(every.group(1)) if every else 1))
    if kind == "CONDITIONAL_FREE":
        free = _FREE_FROM.search(text)
        return 0 if free and goods_krw >= int(free.group(1).replace(",", "")) else fee
    if kind == "RANGE_QUANTITY_PAID":
        steps = [int(krw.replace(",", "")) for start, krw in _FROM.findall(text) if n >= int(start)]
        return max([fee, *steps]) if _FROM.search(text) else fee * n
    return fee


def carton(package: Mapping[str, Any], n: int, rule: SetRule) -> dict[str, Any]:
    """The package fields of n pieces in one carton: the arrangement (a x b x layers, the piece upright) with the
    smallest volume, each piece wrapped, the carton's walls and weight added."""
    numbers = [package_number(package.get(f)) for f in SIDES + ("package_weight_g",)]
    if any(x is None for x in numbers):
        raise PriceError("no package box to price the delivery")
    length, width, height = (x + rule.wrap_mm for x in numbers[:3])
    fits = [(a * length, b * width, math.ceil(n / (a * b)) * height) for a in range(1, n + 1) for b in range(1, n + 1)]
    box = min(fits, key=lambda s: (s[0] * s[1] * s[2], max(s)))
    sides = sorted((s + 2 * rule.wall_mm for s in box), reverse=True)
    sure = min(int(package[f].get("confidence") or 1) for f in SIDES)
    out = {f: {"central": round(s), "confidence": sure, "source": "set_carton"} for f, s in zip(SIDES, sides)}
    out["package_weight_g"] = {"central": round(numbers[3] * n + rule.carton_g),
                               "confidence": int(package["package_weight_g"].get("confidence") or 1),
                               "source": "set_carton"}
    return out


def _set(variant: Mapping[str, Any], delivery: Mapping[str, Any] | None, n: int, rule: SetRule) -> dict[str, Any]:
    """The variant as a set of n: what Policy.quote prices."""
    krw = int(variant["price_krw"])
    return {**variant, "price_krw": krw * n, "korea_krw": korea_krw(delivery, krw * n, n),
            "package": carton(variant.get("package") or {}, n, rule)}


def _as_listed(product: Mapping[str, Any]) -> bool:
    """Sold one by one, as the seller lists it: his own multi-pack (never multiplied), an apparel size, a choice the
    site takes on a one-variant product only, or no room for one more option."""
    return bool(product.get("sizes") or any(v.get("pack") for v in product["variants"])
                or any(a.get("required") for a in product.get("addons") or [])
                or len(product.get("options") or []) >= SHOPIFY_OPTIONS)


def _most(product: Mapping[str, Any]) -> int | None:
    """How many pieces one order can hold: the seller's purchase limit and the best stocked variant (a sold-out product
    keeps its sets, unavailable)."""
    stocks = [v.get("stock") for v in product["variants"]]
    known = [s for s in stocks if s is not None]
    limits = [product.get("buy_max"), max(known) or None if known and len(known) == len(stocks) else None]
    return min((x for x in limits if x is not None), default=None)


def sizes(product: Mapping[str, Any], pricing: Policy, rule: SetRule, category_id: str | None,
          keep: Sequence[int] | None = None) -> tuple[int, ...]:
    """The product's set sizes, (1,) when it is sold one by one."""
    if _as_listed(product):
        return (1,)
    most, delivery = _most(product), product.get("delivery")

    def worst(n: int) -> tuple[int, Decimal]:
        quotes = [pricing.quote(_set(v, delivery, n, rule), dict(product), category_id) for v in product["variants"]]
        return (max(q.price for q in quotes), max(Decimal((q.breakdown or {})["box"]["billableKg"]) for q in quotes))

    def fits(ladder: Sequence[int], slack: Decimal) -> bool:
        try:
            first, (top, kg) = worst(ladder[0])[0], worst(ladder[-1])
        except PriceError:                              # a parcel over the tariff: the next ladder
            return False
        return (first <= rule.smallest_max_usd * slack and top <= rule.largest_max_usd * slack
                and kg <= rule.max_parcel_kg * slack)

    # the ledger's sizes may be a ladder a low stock cut: the whole ladder is kept, its sets come back with the stock
    kept = tuple(keep or ())
    if kept and kept not in rule.ladders:
        kept = next((x for x in rule.ladders if x[:len(kept)] == kept), kept)
    # Shopify's 100 variants: a product of many choices (a seller's free colour x scent, transform.free_choice_rows,
    # 2026-12-08: 19 x 5 = 95) gets the ladder's first sizes only, every choice kept
    room = max(1, SHOPIFY_VARIANTS // max(1, len(product["variants"])))
    for ladder, slack in [(kept, KEEP_SLACK), *((x, Decimal(1)) for x in rule.ladders)]:
        ladder = tuple(n for n in ladder if most is None or n <= most) or (kept if ladder is kept else ())
        if ladder and fits(ladder, slack):         # the ladder chosen whole, then cut (the code review 2026-12-08:
            return ladder[:room]                   # cut first, (4,8,12) failing on 12 alone came before (2,4,6))
    return (1,)


def cheapest(n: int, prices: Mapping[int, int]) -> int | None:
    """The least that buys exactly n pieces as the sets in `prices` (size -> price); None when they cannot."""
    best: list[int | None] = [0] + [None] * n
    for k in range(1, n + 1):
        ways = [before + p for size, p in prices.items() if size <= k and (before := best[k - size]) is not None]
        best[k] = min(ways, default=None)
    return best[n]


def expand(product: dict[str, Any], pricing: Policy, category_id: str | None,
           keep: Sequence[int] | None = None) -> dict[str, Any]:
    """The product with its sets as variants, and the option that names them; the same object in a category without
    a SetRule. Each variant carries `set`: {count, unit_krw, unit_package, compare_at}; unit_package is the one piece's
    five fields the set's carton was made from (the source, the owner 2026-12-06: a set's weight, box and price come from
    the piece; kept so a new ladder or a corrected piece is computed again from it); compare_at is what the same number of pieces
    costs as the smaller sets on the page, None for the smallest. PriceError: no price, or the goods are too small a
    part of it (the owner decides)."""
    rule = pricing.delivered.sets.get(str(category_id)) if pricing.delivered else None
    if rule is None or not product.get("variants"):
        return product
    chosen = sizes(product, pricing, rule, category_id, keep)
    delivery, rows, sets = product.get("delivery"), [], seller_set(product)
    by_variant: list[dict[int, int]] = [{} for _ in product["variants"]]
    for n in chosen:
        for v, prices in zip(product["variants"], by_variant):
            made = _set(v, delivery, n, rule)
            price = pricing.quote(made, product, category_id).price
            share = Decimal(made["price_krw"]) / pricing.krw_per_usd / price
            if n == chosen[0] and share < rule.min_goods_share:
                raise PriceError(f"the goods are {share:.0%} of the price ${price} ({value(n)}): the owner decides")
            compare = cheapest(n, prices)
            prices[n] = price
            if chosen == (1,):
                rows.append(made)
                continue
            rows.append({**made, "sku": f"{v['sku']}-S{n}", "options_ko": [value(n, sets), *(v.get("options_ko") or [])],
                         "naver_options_ko": v.get("naver_options_ko") or v.get("options_ko") or [],
                         "available": bool(v.get("available")) and (v.get("stock") is None or v["stock"] >= n),
                         "set": {"count": n, "unit_krw": int(v["price_krw"]), "unit_package": v.get("package"),
                                 "compare_at": compare if compare and compare > price else None}})
    if len(rows) > SHOPIFY_VARIANTS:
        raise PriceError(f"{len(rows)} variants with the sets, over Shopify's {SHOPIFY_VARIANTS}: a lower variant_cap")
    if chosen == (1,):
        return {**product, "variants": rows}
    option = {"name_ko": OPTION, "values_ko": [value(n, sets) for n in chosen], "english": True}
    return {**product, "options": [option, *(product.get("options") or [])], "variants": rows}


def sizes_of(payload: Mapping[str, Any]) -> list[int]:
    """The set sizes a payload sells, [] without sets: the ledger keeps them for `keep`. Read from the variants' own
    `source` metafield (setCount), never from an option's name: a seller may have a "Set Size" too."""
    sources = [json.loads(m["value"]) for v in payload["variants"] for m in v["metafields"] if m["key"] == "source"]
    return sorted({s["setCount"] for s in sources if "setCount" in s})


def _counts(chosen: Sequence[int]) -> str:
    *head, last = map(str, chosen)
    return f"{', '.join(head)} or {last}" if head else last


# a seller's own count in the title ("... Candle Set of 2", "... Set of 4"): written "2-Piece Set" before our sets, so
# the page never says "Set of 2, Set of 2, 4 or 6" (2026-12-07, the full Christmas job: 12687102807, 12699755492,
# 13810279757, 5958729046, 9485099472 read as one confusing count)
_OWN_SET_RE = re.compile(r"(?i)\bSet of (\d{1,2})\b")


def title(text: str, chosen: Sequence[int], seller_set: bool = False) -> str:
    """The title says it is a set when no single piece is sold; the seller's own "Set of N" then reads "N-Piece Set";
    a seller's own set is counted in sets ("..., 2, 4 or 6 Sets")."""
    if not (chosen and chosen[0] > 1):
        return text
    own = _OWN_SET_RE.sub(lambda m: f'{m.group(1)}-Piece Set', text)
    return f"{own}, {_counts(chosen)} Sets" if seller_set else f"{own}, Set of {_counts(chosen)}"


NOTE_RE = re.compile(rf"^<p>You receive [^<]* (?:pieces|of the sets? described below)(?:, as you choose under "
                     rf"{OPTION})?\.</p>")                                                        # sweep.py leaves it out


def note_html(chosen: Sequence[int], seller_set: bool = False) -> str:
    """The description's first line. A seller's own set (the kind seller_set) is counted in sets, never pieces
    (2026-12-07, the Christmas pilot of 30: 5958752195, a 4-piece gift set sold 2, 4 or 6, read "You receive 2, 4 or 6
    pieces" while 8, 16 or 24 pieces ship)."""
    if not chosen:
        return ""
    what = "of the sets described below" if seller_set else "pieces"
    choose = f", as you choose under {OPTION}" if len(chosen) > 1 else ""      # one size: no choice to name (2026-12-08)
    return f"<p>You receive {_counts(chosen)} {what}{choose}.</p>"
