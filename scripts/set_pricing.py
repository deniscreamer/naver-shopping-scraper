"""Sets made by us of one Naver product: a shop that sells with free delivery sells n pieces in one carton, so the
delivery is paid once (the owner, 2026-12-04, Choux Candles; PRICE.md "Sets").

Pure functions, no file and no network: the shop's numbers are shop_pricing.SetRule (`Delivered.sets`, by Naver leaf
id; a category without one is returned as it came, the same object). The price of a set is the shop's own
Policy.quote of a variant that costs n pieces and ships in the set's carton.

    product = set_pricing.expand(product, policy(shop), category_id)     # its variants are the sets

A seller's multi-pack (a variant's `pack`, transform.py: "570g 2개", "1+1", "3+1") is the unit we buy (the owner,
2026-12-09: "2개 ... 2/4/6"): the ladders are counted in pieces and only those that are whole packs are tried, the
pack's own (p, 2p, 3p) last; a set of n pieces buys n / p packs. A product that lists single pieces too sells its
singles in sets and leaves its packs out (`units`: "460g" and "460g 2개" side by side, 4826013542).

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
    """The product is the seller's own set (attributes.kind seller_set): its sets are counted in sets. A category with
    no kind attribute (the Home Scents leaves, one section) by its packages: every variant's package kind seller_set
    (2026-12-11, the Home Scents pilot of 30: NOO 3464370020 "모란도방향제 Set", a gift box of two tablets, was sold
    "Single / Set of 2 / Set of 3" with "You receive 1, 2 or 3 pieces" while 2, 4 or 6 tablets ship)."""
    kind = (product.get("attributes") or {}).get("kind")
    if kind:
        return kind.get("value") == "seller_set"
    kinds = {_package_kind(v.get("package") or {}) for v in product.get("variants") or []}
    return kinds == {"seller_set"}


def _package_kind(package: Mapping[str, Any]) -> str | None:
    """The measures kind a variant's package weight was taken from (its default's, or its composed parts')."""
    weight = package.get("package_weight_g") or {}
    parts = weight.get("parts")
    return weight.get("kind") or (parts.get("kind") if isinstance(parts, dict) else None)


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


def pack(variant: Mapping[str, Any]) -> int:
    """How many pieces one unit of the variant is: the seller's multi-pack, else 1."""
    return max(1, int((variant.get("pack") or {}).get("count") or 1))


def step(product: Mapping[str, Any]) -> int:
    """The least set that buys whole units of every variant: the packs' least common multiple."""
    return math.lcm(*(pack(v) for v in product["variants"])) if product.get("variants") else 1


def pack_of(product: Mapping[str, Any]) -> int:
    """The pack our sets of the product are counted from (expand's variants): 1 for single pieces."""
    return max([int((v.get("set") or {}).get("pack") or 1) for v in product.get("variants") or []] or [1])


_GRAMS = re.compile(r"(?<![\d.])(\d{2,4})\s*g(?![a-zA-Z])", re.I)
_NAME = re.compile(r"[가-힣A-Za-z]{3,}")
_PACK_TEXT = re.compile(r"\d+\s*(?:개|팩|ea|pcs?)|세트|단품|캔들단품|원뿔딜|\d(?:\s*\+\s*\d)+", re.I)


def _twinned(packed: Mapping[str, Any], singles: Sequence[Mapping[str, Any]]) -> bool:
    """Is the pack's piece sold single too? Its weight when it states one ("460g 2개" beside "캔들 460g"), else a name
    of its ("2개 세트(빈티지산타+해피홀리데이)" beside "빈티지 산타 ... 단품")."""
    text = " ".join(packed.get("options_ko") or [])
    alone = " ".join(x for v in singles for x in v.get("options_ko") or [])
    if not text.strip():                                # nothing to tell them apart: the same piece
        return True
    grams = set(_GRAMS.findall(text))
    if grams:
        return bool(grams & set(_GRAMS.findall(alone)))
    flat = re.sub(r"\s+", "", alone)
    return any(w in flat for w in _NAME.findall(_PACK_TEXT.sub(" ", re.sub(r"\s+", "", text))) if w != "세트")


def units(product: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The variants we make sets of: a product listing single pieces too leaves out the multi-packs of those pieces
    (our sets of the single are the same pieces); a pack of a piece not sold single stays (the code review
    2026-12-09: "460g" beside "570g 2개" keeps the 570 g); every variant a pack: all of them."""
    variants = list(product["variants"])
    singles = [v for v in variants if pack(v) == 1]
    if not singles or len(singles) == len(variants):
        return variants
    return [v for v in variants if pack(v) == 1 or not _twinned(v, singles)]


def _set(variant: Mapping[str, Any], delivery: Mapping[str, Any] | None, n: int, rule: SetRule) -> dict[str, Any]:
    """The variant as a set of n pieces (n / pack units bought): what Policy.quote prices."""
    krw, k = int(variant["price_krw"]), max(1, n // pack(variant))
    return {**variant, "price_krw": krw * k, "korea_krw": korea_krw(delivery, krw * k, k),
            "package": carton(variant.get("package") or {}, k, rule)}


def _as_listed(product: Mapping[str, Any]) -> bool:
    """Sold one by one, as the seller lists it: an apparel size, a choice the site takes on a one-variant product only,
    or no room for one more option. A multi-pack is no longer one of them (2026-12-09): its sets are whole packs."""
    return bool(product.get("sizes") or any(a.get("required") for a in product.get("addons") or [])
                or len(product.get("options") or []) >= SHOPIFY_OPTIONS)


def ladders(rule: SetRule, every: int) -> list[tuple[int, ...]]:
    """The rule's ladders whose sets are whole multiples of `every` (a pack of 2: (2, 4, 6) and (6, 12, 18), not
    (3, 6, 9)), then the pack's own (p, 2p, 3p) and (p, 2p), then its larger ones (2p, 4p, 6p), (3p, 6p, 9p), (4p, 8p,
    12p): a cheap pack whose smaller sets are too little goods (sizes' `fits`, 2026-12-11)."""
    if every == 1:
        return list(rule.ladders)
    own = [x for x in rule.ladders if all(n % every == 0 for n in x)]
    more = [(every, 2 * every, 3 * every), (every, 2 * every),
            *((k * every, 2 * k * every, 3 * k * every) for k in (2, 3, 4))]
    return own + [x for i, x in enumerate(more) if x not in own and x not in more[:i]]


def _most(product: Mapping[str, Any]) -> int | None:
    """How many pieces one order can hold: the seller's purchase limit and the best stocked variant (a sold-out product
    keeps its sets, unavailable)."""
    stocks = [None if v.get("stock") is None else v["stock"] * pack(v) for v in product["variants"]]    # in pieces
    known = [s for s in stocks if s is not None]
    # the seller's limit is in units: a set needs n / pack of the smallest pack (the code review 2026-12-09: a 2- and a
    # 4-pack at buy_max 2 had a set of 8 that buys four 2-packs)
    least = min((pack(v) for v in product["variants"]), default=1)
    limits = [None if product.get("buy_max") is None else product["buy_max"] * least,
              max(known) or None if known and len(known) == len(stocks) else None]
    return min((x for x in limits if x is not None), default=None)


def sizes(product: Mapping[str, Any], pricing: Policy, rule: SetRule, category_id: str | None,
          keep: Sequence[int] | None = None) -> tuple[int, ...]:
    """The product's set sizes in pieces, (1,) when it is sold one by one (a pack sold alone: (p,))."""
    if _as_listed(product):
        return (1,)
    product = {**product, "variants": units(product)}
    every = step(product)
    most, delivery = _most(product), product.get("delivery")

    def worst(n: int) -> tuple[int, Decimal, Decimal]:
        """The dearest variant's price, the heaviest parcel and the goods' least share of a price, for sets of n."""
        made = [_set(v, delivery, n, rule) for v in product["variants"]]
        quotes = [pricing.quote(m, dict(product), category_id) for m in made]
        return (max(q.price for q in quotes), max(Decimal((q.breakdown or {})["box"]["billableKg"]) for q in quotes),
                min(Decimal(m["price_krw"]) / pricing.krw_per_usd / q.price for m, q in zip(made, quotes)))

    def fits(ladder: Sequence[int], slack: Decimal) -> bool:
        try:
            (first, _, share), (top, kg, _) = worst(ladder[0]), worst(ladder[-1])
        except PriceError:                              # a parcel over the tariff: the next ladder
            return False
        # the goods' share of the smallest set is a limit too (2026-12-11, the Home Scents pilot of 30: Aronica's
        # 6-sachet pack of 7,900 KRW 10759741529 / 9031139890 / 9031139591 took (6, 12, 24) by the price caps, then
        # expand held it, one pack of 6 at $114 being 6.9 % goods): a pack's larger ladders come next (`ladders`)
        return (first <= rule.smallest_max_usd * slack and top <= rule.largest_max_usd * slack
                and kg <= rule.max_parcel_kg * slack and share >= rule.min_goods_share)

    # the ledger's sizes may be a ladder a low stock cut: the whole ladder is kept, its sets come back with the stock
    kept = tuple(keep or ())
    tried = ladders(rule, every)
    # (a pack's own (p, 2p) is no ladder of the rule: a stock cut of (p, 2p, 3p), the code review 2026-12-09)
    if kept and (kept not in rule.ladders or any(n % every for n in kept)):
        kept = next((x for x in tried if x[:len(kept)] == kept), () if any(n % every for n in kept) else kept)
    # Shopify's 100 variants: a product of many choices (a seller's free colour x scent, transform.free_choice_rows,
    # 2026-12-08: 19 x 5 = 95) gets the ladder's first sizes only, every choice kept
    room = max(1, SHOPIFY_VARIANTS // max(1, len(product["variants"])))
    for ladder, slack in [(kept, KEEP_SLACK), *((x, Decimal(1)) for x in tried)]:
        ladder = tuple(n for n in ladder if most is None or n <= most) or (kept if ladder is kept else ())
        if ladder and fits(ladder, slack):         # the ladder chosen whole, then cut (the code review 2026-12-08:
            return ladder[:room]                   # cut first, (4,8,12) failing on 12 alone came before (2,4,6))
    return (every,)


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
    if chosen != (1,):
        product = {**product, "variants": units(product)}          # a product's singles leave its packs out
    # one size, every variant's own unit: as listed (a pack of three options: (1,), 9380774756 2026-12-09); packs of
    # several counts at their lcm are sets (the code review 2026-12-09: a 1+1 sold at a 6-set's price as listed)
    alone = chosen == (1,) or all(pack(v) == chosen[0] for v in product["variants"]) and len(chosen) == 1
    # a seller's set sold by the pack ("570g 2개 ... 선물세트"): our sets count its pieces, not its sets
    delivery, rows, sets = product.get("delivery"), [], seller_set(product) and step(product) == 1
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
            if alone:
                rows.append(made)
                continue
            rows.append({**made, "sku": f"{v['sku']}-S{n}", "options_ko": [value(n, sets), *(v.get("options_ko") or [])],
                         "naver_options_ko": v.get("naver_options_ko") or v.get("options_ko") or [],
                         "available": bool(v.get("available")) and (v.get("stock") is None or v["stock"] * pack(v) >= n),
                         "set": {"count": n, "unit_krw": int(v["price_krw"]), "unit_package": v.get("package"),
                                 "compare_at": compare if compare and compare > price else None,
                                 **({"pack": pack(v), "buy": n // pack(v)} if pack(v) > 1 else {})}})
    if len(rows) > SHOPIFY_VARIANTS:
        raise PriceError(f"{len(rows)} variants with the sets, over Shopify's {SHOPIFY_VARIANTS}: a lower variant_cap")
    if alone:
        return {**product, "variants": rows}
    option = {"name_ko": OPTION, "values_ko": [value(n, sets) for n in chosen], "english": True}
    # the packs left out (`units`) leave their values unused: Shopify drops an unused value (4826013542, 2026-12-09)
    used = [{(v.get("options_ko") or [])[i] for v in product["variants"] if len(v.get("options_ko") or []) > i}
            for i in range(len(product.get("options") or []))]
    own = [{**o, "values_ko": [x for x in o.get("values_ko") or [] if x in used[i]] or o.get("values_ko")}
           for i, o in enumerate(product.get("options") or [])]
    return {**product, "options": [option, *own], "variants": rows}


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


# the seller's pack count in a title we sell in sets of pieces (2026-12-09): "Christmas Snowman Scented Candle 2-Pack,
# Set of 2, 4 or 6" would read as two packs; "630gX3 pcs", "570 g 2 pcs", "1+1+1, 3 pcs", "6EA/BOX", "Set of 3"
def _pack_words(pack: int) -> re.Pattern[str]:
    n = str(pack)
    return re.compile(rf"(?i)(?:,\s*|\s+)?(?:\b1(?:\s*\+\s*1){{{pack - 1}}}\b(?!\s*\+)"
                      rf"|(?<=\dg)\s*[x×]\s*{n}\s*(?:pcs|pieces|ea)\b|(?<=\d g)\s*[x×]\s*{n}\s*(?:pcs|pieces|ea)\b"
                      # a bare count after the piece's weight, "Mini Scented Sachet 8gx5 5-Pack" (2026-12-11, the
                      # Home Scents pilot of 30: PRESH 11489761520 went out "... 8gx5, Set of 10, 20 or 30")
                      rf"|(?<=\dg)\s*[x×]\s*{n}(?![\d.,A-Za-z])|(?<=\d g)\s*[x×]\s*{n}(?![\d.,A-Za-z])"
                      rf"|\b{n}\s*-?\s*(?:pack|pcs|pieces|ea(?:\s*/\s*box)?|count|ct)\b\.?|\bset of {n}\b)")


def title(text: str, chosen: Sequence[int], seller_set: bool = False, pack: int = 1) -> str:
    """The title says it is a set when no single piece is sold; the seller's own "Set of N" then reads "N-Piece Set";
    a seller's own set is counted in sets ("..., 2, 4 or 6 Sets"). Sets of a seller's pack (`pack` pieces) drop the
    title's pack count: the sets name the pieces."""
    own, sets = title_parts(text, chosen, seller_set, pack)
    return own + sets


def title_parts(text: str, chosen: Sequence[int], seller_set: bool = False, pack: int = 1) -> tuple[str, str]:
    """title() in two parts: (the product's own words, our sets: ", Set of 10, 20 or 30" | ", 2, 4 or 6 Sets" | "").
    The page's SEO title fits the own words and keeps the sets whole (shopify_payload.product_input, 2026-12-11)."""
    if not (chosen and chosen[0] > 1):
        return text, ""
    if pack > 1:
        # the same weight written once a piece ("198 g+198 g", Pray 5866192445): one piece's weight
        text = re.sub(r"(?i)\b(\d+(?:\.\d+)?\s*g)(?:\s*\+\s*\1\b){%d}" % (pack - 1), r"\1", text)
        # a noun right after the seller's count goes with it ("2 pcs Set"); a "Gift Set" of its own stays (the code
        # review 2026-12-09)
        words = _pack_words(pack).pattern.removeprefix("(?i)")
        text = re.sub(rf"(?i)(?:{words})\s+(?:set|pack)\s*$", "", text)
        bare = re.sub(r"\s*,\s*,", ",", _pack_words(pack).sub("", text)).strip(" ,")
        text = bare or text
    own = _OWN_SET_RE.sub(lambda m: f'{m.group(1)}-Piece Set', text)
    return own, f", {_counts(chosen)} Sets" if seller_set else f", Set of {_counts(chosen)}"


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


# The description's intro under sets of pieces (2026-12-11, the Home Scents pilot of 30): describe.py writes the
# Naver unit's count ("The pack contains 1 sachet.", "AN.J Large Cotton Scented Sachet 5-Pack contains 5 scented
# sachets", "Each pack holds 5 pieces.") and note_html says above it "You receive 15, 30 or 45 pieces": two counts of
# one order (Aronica 8040609844, 8040611055 "is a single scented sachet", AN.J 11003045789). Under sets the intro
# speaks of one piece: a sentence that only counts the pack goes, the pack count in the product's name goes, "N-Pack
# contains N sachets" and "a set of N candles" read "a sachet", "a candle", "a single" reads "a". Only the seller's
# own pack count (`pack`) is touched: a count of anything else stays.
_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
          "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty")
_INTRO_RE = re.compile(r"^<p>(.*?)</p>", re.S)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
_HOLDS = r"(?:contains?|holds?|includes?|has|brings?|comes with)"
_UNIT = r"(?:pack|set|box|bag|order|pouch)"
_AFTER_NOUN = r"(?=\s+(?:for|in|to|with|from|made|that|which|of|per)\b|[,.;]|$)"


def _count(n: int) -> str:
    words = [str(n)] + ([_WORDS[n]] if n < len(_WORDS) else []) + (["a single"] if n == 1 else [])
    return "(?:" + "|".join(words) + ")"


def _one(noun_phrase: str) -> str:
    """"5 scented sachets" -> "a scented sachet": the last word singular, an article in front."""
    *head, last = noun_phrase.split()
    if re.search(r"(?:ch|sh|x|ss)es$", last):
        last = last[:-2]
    elif last.endswith("ies") and len(last) > 4:
        last = last[:-3] + "y"
    elif last.endswith("s") and not last.endswith("ss"):
        last = last[:-1]
    words = " ".join([*head, last])
    return ("an " if words[:1].lower() in "aeiou" else "a ") + words


def piece_intro(description_html: str, pack: int = 1) -> str:
    """The description's first paragraph (describe.py's intro) of a product sold in sets of pieces, its pack count
    taken out (above). Nothing else of the description changes; an intro with nothing left goes."""
    m = _INTRO_RE.match(description_html)
    if not m:
        return description_html
    n = _count(pack)
    only_count = re.compile(rf"(?i)^(?:each|the|one|this|every|a|per)\s+{_UNIT}\s+{_HOLDS}\s+{n}\b"
                            rf"(?:(?!,\s+and\s)[^.!?])*(?:,\s+and\s+(?P<rest>[^.!?]+))?[.!?]$")
    count_clause = re.compile(rf"(?i),?\s+(?:and|so)\s+(?:each|the|one|this|every)\s+{_UNIT}\s+{_HOLDS}\s+{n}\b"
                              rf"[^.!?]*(?=[.!?]$)")
    contains = re.compile(rf"(?i)\s+(?:{pack}-Pack|Pack of {pack}|Set of {n}|{pack}-Piece Set|{pack} Pack)\s+"
                          rf"{_HOLDS}\s+{n}\s+(?P<np>[^.,;]+?){_AFTER_NOUN}")
    set_of = re.compile(rf"(?i)\b(?:is|are) an? (?:set|pack) of {n}\s+(?P<np>[^.,;]+?){_AFTER_NOUN}")
    name_count = re.compile(rf"(?i)\s+(?:{pack}-Pack|Pack of {pack})(?=\s+(?:is|are|contains?|holds?|includes?)\b)")
    kept = []
    for s in _SENTENCE_END.split(m.group(1).strip()):
        if m_only := only_count.match(s):           # "One pack holds 2 candles, and the scent is chosen ..." (Pray)
            if m_only.group("rest"):
                kept.append(m_only.group("rest")[0].upper() + m_only.group("rest")[1:] + s[-1])
            continue
        s = count_clause.sub("", s)                 # "..., and one order brings 2 candles." (Dear My Candle)
        s = contains.sub(lambda x: f" is {_one(x.group('np'))}", s)
        s = set_of.sub(lambda x: f"is {_one(x.group('np'))}", s)
        s = name_count.sub("", s)
        if pack > 1:                               # "8gx5 is ..." (the name's count after the piece's weight)
            s = re.sub(rf"(?i)(?<=\dg)\s*[x×]\s*{pack}(?=\s+(?:is|are)\b)", "", s)
        s = re.sub(r"(?i)\b(is|are) a single\s+", r"\1 a ", s)
        s = re.sub(r"(?i)\s+per pack(?=[.!?]$)", "", s)
        kept.append(s)
    intro, rest = " ".join(kept), description_html[m.end():]
    return f"<p>{intro}</p>{rest}" if intro else rest.lstrip("\n")
