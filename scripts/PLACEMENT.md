# Placement: one Naver category, several shop sections

How a shop's sections are chosen at the last stage before Shopify, and how to turn the same mechanism on for
another shop (tenant) or another category. The code: `attributes.py` (what the seller states), `placement_rules.py`
(each shop's profile, data), `placement.py` (the stage). Its place in the pipeline: after the transform and the
translation, right before publication ([PUBLISH.md](PUBLISH.md)).

## How to use

```sh
.venv/bin/python scripts/placement.py fairwardgolf [--shops-root DIR]  # -> shops/<shop>/placement/placements.jsonl, report.txt
.venv/bin/python -m pytest scripts/test_placement.py -q
```

No network, no Shopify write; `placements.jsonl` is rebuilt each run, sorted by key. Read `report.txt`: counts per
status and section, and every `unresolved` product with why. Per status:

- `placed`: its sections' tags, `product_type` and `start_variants`; publication reads them.
- `unresolved`: the attribute is unknown or in conflict (or no variant fits a section); held for the owner, its
  evidence in the report (5, below).
- `no_profile`: the Naver category has no placement in the shop's profile; add one (1, below).
- `held`: the transform held the product; placement does not place it. Or the owner keeps it off the store
  (`<shop>/held_by_owner.json`: `{"entries": {key: {"why": ..., "at": ...}}}`, a why required; reason
  `held_by_owner: <why>`; the owner 2026-12-07, two Choux pilot products that are no Christmas candles): publish.py
  never sends it while the entry stays; a product already in the store is withdrawn instead (`publish.py --withdraw`).

A profile change moves published products only when they are published again: `store_diff.py <shop>` lists them,
and re-sending them is the owner's word ([OWNER_RULES.md](OWNER_RULES.md) rule 1). One product in a wrong section:
skill `fix-a-product`.

| Task | Section |
|---|---|
| Why sections are decided here, from neutral attributes and a profile | [The idea](#the-idea) |
| Which files a case changes | [What to change, by case](#what-to-change-by-case) |
| A category with one section (`no_profile` in the report) | [1. A category with one section](#1-a-category-with-one-section) |
| A category split by gender; how gender is read | [2. A category split by gender](#2-a-category-split-by-gender-another-category-or-shop) |
| A new shop (tenant) | [3. Another shop (tenant)](#3-another-shop-tenant) |
| A split by another mark (function, size, material ...); how words match | [4. A split by a new kind of mark](#4-a-split-by-a-new-kind-of-mark) |
| `unresolved`: hold or a fallback section | [5. What an unresolved product does](#5-what-an-unresolved-product-does) |
| Tests for a new rule or profile | [Tests to add](#tests-to-add) |

## The idea

- **The transform states facts only.** It writes neutral `product.attributes` from the seller's own words, each
  with its value, the value of each variant, the evidence and flags (`attributes.py`). It never names a shop
  section.
- **Placement decides the shop's sections from the shop's profile.** It runs after the transform and the
  translation, right before publication. A profile can change at any time; running `placement.py` again applies
  it to the products already collected.
- **A product in several sections stays one Shopify product.** It carries the leaf tags of all its sections and
  is shown in each tag collection. When a section shows only part of the card, `start_variants` gives that
  collection a start variant.
- **Only a stated value places.** `unknown` and `conflict` are held (`unresolved`), or go to the profile's
  fallback section. A value is never guessed.

Why at the last stage (the owner, 2026-11-08): a shop is split into its sections there, from its own profile, not
while a job collects; one Naver category id can be several sections (50002788 풀세트: men's and women's sets), and
another shop may split other categories by other marks. The profile (`placement_rules.py`, data) maps a Naver
category id to its parent, the attribute that splits it, each value's section (collection handle, product type,
tags) and what an unresolved product does: `hold` or a fallback section. An attribute (`attributes.py`, data) is a
value's words, the 상품정보 rows that state it and what a value implies. A new split is a new attribute and a
profile entry; no code.

One product, several collections: the product's card, variants and stock are shared, never a second copy. Its
`tags` are the leaf tags of all its sections (fairwardgolf:leaf:mens-complete-sets and ...:womens-complete-sets),
shown by both tag collections; its `product_type` is the primary section's (the most variants, then the profile's
order). The start-variant hint is `start_variants` {leaf: sku}, for a metafield of start variants per collection
(from the men's collection the men's variant opens), never a removal of the other variants; publication does not
write it yet ([ONBOARDING.md](ONBOARDING.md) C11). A stated unisex goes to both sections; an unknown gender is not
unisex and goes nowhere (held).

## What to change, by case

| Case | Code? | Files |
|---|---|---|
| A category of a configured shop with no split (one section), like 50002787 junior clubs | no | `placement_rules.py` (and `transform_shops.py` if the transform has no rules for it yet) |
| A category of a configured shop that sells one side of a split only, like 50002670 irons (2026-11-14: `split_by="gender"`, the one leaf `womens`; men's and unknown are held) | no | `placement_rules.py` |
| A category of a configured shop with one section and no split, like 50002783 wedges (2026-11-15: `leaves={None: WEDGES}`, every gender to wedge-sets; singles are left out by the title screen) | no | `placement_rules.py` |
| The same, like 50002784 chippers (2026-11-18: `leaves={None: CHIPPERS}`, Leaf("chippers", "Chippers") under clubs, the store's collection fairwardgolf-chippers existed empty; putters, wedges and other clubs filed under it are left out by the title screen) | no | `placement_rules.py` |
| The same under another parent, like 50002797 women's knit cardigans (2026-11-19: `parent="apparel"`, `split_by="gender"`, the one leaf `womens` = Leaf("womens-knit-cardigans", "Women’s Golf Cardigans"); tags fairwardgolf:leaf:womens-knit-cardigans, fairwardgolf:parent:apparel, fairwardgolf:showcase; men's and unknown held; titles without a women's or a cardigan word are left out by the title screen) | no | `placement_rules.py` |
| One section and no split, like 50002802 Golf Skirts & Culottes (2026-11-22: `parent="apparel"`, `leaves={None: Leaf("womens-skirts-culottes", "Golf Skirts & Culottes")}`: a skirt is women's, the title screen leaves out men's and kids'; the store's collection fairwardgolf-womens-skirts-culottes existed empty) | no | `placement_rules.py`: the category's `CategoryPlacement` |
| One section and no split, men's and women's together, like 50002801 Golf Pants (2026-11-23, the owner: `parent="apparel"`, `leaves={None: Leaf("golf-pants", "Golf Pants")}`; the sizes follow the stated gender in `CategoryRules`, not the section; the collection fairwardgolf-golf-pants existed empty) | no | `placement_rules.py`: the category's `CategoryPlacement` |
| The same, like 50002798 women's golf windbreakers (2026-11-20: `parent="apparel"`, `split_by="gender"`, Leaf("womens-windbreakers", "Women’s Windbreakers"); the store's collection fairwardgolf-womens-windbreakers existed empty; padded and down jumpers, rainwear, vests, knit cardigans and titles without a women's or a jacket word are left out by the title screen); 50002799 재킷 into the same leaf (2026-11-21, the owner's decision; fleece and coats left out too); 50002796 티셔츠, Leaf("womens-fall-long-sleeve-tops", "Women’s Long-Sleeve Golf Tops") (2026-11-21, the store's collection fairwardgolf-womens-fall-long-sleeve-tops existed empty) and, split by gender, Leaf("mens-fall-long-sleeve-tops", "Men’s Long-Sleeve Golf Tops") (2026-11-22; unisex in both) | no | `placement_rules.py` |
| A category split by gender, like 50002788 | no | `placement_rules.py` |
| The same in another shop (tenant) | no | `shop_stores.py` (the shop), `transform_shops.py`, `placement_rules.py` |
| A split by a new kind of mark (function, size, material ...) | data only | `attributes.py` (a new `Attribute`), `placement_rules.py` |
| A split no word can state (needs a new evidence source) | yes | `attributes.decide` (a new source, its own tests) |

Every case adds tests (below) and updates this doc (no CHANGELOG entry: the owner, 2026-11-14).

## 1. A category with one section

Every Naver category a shop collects needs a placement: without it `job.py new` / `scroll` stop before collection
(the preflight, 2026-11-28: "missing A3", ONBOARDING.md A3), and products collected outside a job come out
`no_profile`.

```python
# placement_rules.py, in the shop's PlacementProfile.categories
"50002810": CategoryPlacement(parent="putting", leaves={None: Leaf("putting-mats", "Putting Mats")}),
```

The transform needs the category too (`transform_shops.py`: `"50002810": CategoryRules()`; without it the
transform stops with `ShopRulesMissing`).

## 2. A category split by gender (another category or shop)

The gender attribute already exists; a profile names it and maps its values:

```python
"50002796": CategoryPlacement(parent="apparel", split_by="gender",
                              leaves={"mens": Leaf("mens-fall-long-sleeve-tops", "Men’s Long Sleeve Tops"),
                                      "womens": Leaf("womens-fall-long-sleeve-tops", "Women’s Long Sleeve Tops")},
                              unresolved="hold"),
```

The values are `mens` / `womens`. `unisex` goes to both, because `GENDER.implies` says so, and `mixed` goes to
every section one of its variants fits. A title naming one gender beats a 남녀공용 (unisex) row: sellers fill the row
from a template (the owner's pilot, 2026-11-09: a "PGM 여성골프채풀세트" went to the men's section too). A category whose 상품정보 row is not named 성별 needs that label added to
`GENDER.rows`. A category whose sellers write other words needs those words added to `GENDER.words`. Both are data.
Men's words since 2026-11-22 (the men's tops pilot: "(MAN) 비스코스 캐시 라운드니트", 2SOM, row 남녀공용, went to the
women's knit cardigans): 맨즈, 멘즈 and "(MAN)" in brackets (a bare MAN is no word: HUMAN, MANSINGWEAR).
Since 2026-11-26 (the golf shoes' combined job: Hello Birdie 9081244742 "(남)보아_골프화 화이트" beside "(여)..."):
"(남)" a men's word and "(여)" a women's word, in brackets only.

How gender is read (50002788, fairwardgolf): each sold variant's option values first ("여성용-그라파이트": that
variant is women's; a set with both is `mixed` and goes to both sections, each with its own start variant; when the
seller marks only one gender's variants beside a unisex row, the unmarked ones are the other), else the 성별 row,
else the title (여성 / 레이디스 / LADIES, 남성 / MEN'S, 남녀공용 -> both). A row and a title naming opposite genders,
or every variant the opposite of the row: `conflict`; nothing says it: `unknown`; both are held (`unresolved`) for
the owner, never guessed from a flex, a colour or a model. The job's listing query is evidence only (flag
`listing_disagrees`).

## 3. Another shop (tenant)

1. **Register the shop.** `shop_stores.py`: its `StoreId`, domain, Shopify namespace, credentials env name
   ([SETUP.md](../SETUP.md)).
2. **Add its transform rules.** `transform_shops.py`: a `ShopRules` (SKU prefix, KRW per USD, variant cap) with a
   `CategoryRules` for each Naver category (paid variants / add-ons, description images).
3. **Add its placement profile.** `placement_rules.py`: a `PlacementProfile` with a `CategoryPlacement` for each
   category, as in 1 and 2. Its `tags` patterns default to `{shop}:leaf:{leaf}`, `{shop}:parent:{parent}` and
   `{shop}:showcase`. Set them to the shop's own tag scheme if it differs.
4. **Run the stage.**

   ```sh
   .venv/bin/python scripts/run_transform.py <shop>
   .venv/bin/python scripts/placement.py <shop>
   ```

   Then read `shops/<shop>/placement/report.txt`: counts per status and section, and every `unresolved` product
   with its evidence.

## 4. A split by a new kind of mark

Write the mark as an `Attribute` in `attributes.py` and add it to `ATTRIBUTES`. Example: Naver 50002814 holds
laser rangefinders and GPS devices.

```python
DEVICE = Attribute(
    "device",
    words={"both": ("레이저+GPS", "레이저 GPS"), "laser": ("레이저",), "gps": ("GPS", "위성")},
    rows=("측정방식",),                        # a 상품정보 row that states it, if sellers fill one
    implies={"both": ("laser", "gps")},        # a value that means several sections
    opposite={},                               # values that exclude each other; empty: no conflict check by pairs
)
ATTRIBUTES = {a.name: a for a in (GENDER, DEVICE)}
```

Then a profile entry: `CategoryPlacement(parent="gps", split_by="device", leaves={"laser": ..., "gps": ...})`.

**The order of evidence is fixed for every attribute.** The variants' option values come first: a variant that
names a value is that value, and a set naming several values is `mixed`. Then the attribute's 상품정보 rows, then
the title. The listing query is only checked against the result (the flag `listing_disagrees`). Two gender rules
put the title over the row (the evidence `rule`): a title naming one gender beats a 남녀공용 row (2026-11-09, every
category); and, where the transform asks for it per Naver category (`title_unisex_over_row`,
`transform._UNISEX_TITLE_OVER_ROW`: 50002791 stand bags, the 100 review, 2026-11-27), a title naming both genders or
공용 ("남성 여성", "남여공용") beats a one-gender row: unisex, and the transform shows the 성별 row as 남녀공용. Not in the
categories split by gender yet (shoes, rainwear, tees, full sets: 12 such products in fairwardgolf), where it would
move a product's section or sizes: the owner's word first.

**How the words match.**
- Longest first: a matched span is not matched again, so 남녀공용 is not also read as 남녀.
- Latin words match as whole words only, so MEN is not found inside WOMEN.
- A word that also appears in unrelated text is a risk: put the precise forms first, and add a test for the text
  it must not match.

## 5. What an unresolved product does

- `unresolved="hold"` is the default. The product is not placed, and the report lists it with its evidence. The
  owner, or the agent with the owner's word, decides.
- `unresolved="<a section handle of leaves>"` places unknown and conflict products in that section instead. Use
  this only where a wrong section costs little, for example a general section.

## 6. A shop fed by the taxonomy tab's sections

Choux Candles (2026-12-06) collects by menu section (`job.py new --section <section>`): the listing row and the
prepared product's `source.section` keep the section the product was collected for. A profile reads it two ways.

- **A theme section** (`source_leaves`, e.g. `christmas`, `gifts`) is added to the product's other sections: one
  Shopify product with both leaf tags. `jar-candles` is one too (2026-12-08): a product collected for Jar Candles
  (only jars pass its words, `taxonomy_tab.SECTION_WORDS`) is a jar there whatever its kind adds, a seller's 2-jar
  gift set in Gifts and Jar.
- **A section of the split's own** (one of `leaves`, by handle) decides only a value the attribute left unknown:
  a candle no kind word names, collected for `jar-candles`, is a jar. A value the attribute states wins (kinds
  `container` and `small_jar` go to Jar Candles).
- **A theme a value also reaches** (`theme_only`, 2026-12-11: `gifts`, which only a seller's set, kind `seller_set`,
  makes a form section) never decides an unknown value: a candle of unknown kind collected for Gifts falls to
  `unresolved` (Sculptural Candles) and gets Gifts as its theme, like a Christmas one. Before, the Gifts pilot of 5
  went to Gifts alone (`kind unknown: the source section gifts`). `jar-candles`, a form, still decides.
- **A seller's set is in its pieces' section too** (`pieces_of`, the owner's word 2026-12-11: sets of sculptural
  candles show in Sculptural Candles, not in Gifts alone): a value of `pieces_of` (`seller_set`) adds the section of
  the attribute's `pieces` (tins and jars Jar Candles, pillars and tapers Tapers, Pillars & Tealights, minis
  Sculptural); pieces no kind names (figures, objets) take the section collected for when a form, else `unresolved`
  (Sculptural Candles). Gifts stays the product type. Measured on the shop: 118 sets moved, none left a section (104
  + Sculptural, 9 + Jar, 5 + Tapers).

- **Home Scents** (2026-12-11, the owner's yes, research/home-scents PLAN.md Q2): the six leaves of solid home
  fragrance (50003356, 50000968, 50003357, 50002677, 50002682, 50006997) are one section, `home-scents` ("Home
  Scents", `CC_HOME_SCENTS`), no split (sachets and tablets together), its parent the section itself (the profile
  writes no parent tag); a home scent collected for the tab's `christmas` or `gifts` section goes there as well
  (`source_leaves`). The collection chouxcandles-home-scents existed, empty.
- **Candle Accessories** (2026-12-11, the agent's proposal under the owner's "Делай 1", research/candle-accessories
  PLAN.md): Naver 50003354 (촛대/홀더: holders, candlesticks, plates, trays, coasters, cloches) is one section,
  `candle-accessories` ("Candle Accessories", `CC_ACCESSORIES`), no split, its parent the section itself; a holder
  collected for the tab's `christmas` or `gifts` section goes there as well. The wick tools of 50003357 (a Home Scents
  leaf) are not routed here. The collection chouxcandles-candle-accessories existed, empty.

The candles split by `kind`, the measures row's kind (`package_measures.default_kind`, the words the owner approved
for the measures), written by the transform where `CategoryRules.kind_attribute` asks. `attributes.KIND` has no
words, so no other category states it. A seller's set every variant names wins over the title's kind ("크리스마스 미니
쁘띠세트", each variant "A+B": 6016596545), and a contents line of the typed description that counts two candles makes
one ("트리 캔들 2ea(레드, 그린) + ...", Pepe Mood 5971861399; `transform._CONTENTS_CANDLES`, 2026-12-07), and so does
a line after a contents word (구성) joining two different candles, in the typed description or the description images' OCR
("구성 / 핑쿠베어 캔들+트리 캔들+카드", Pepe Mood 11222645358; never "캔들+캔들 설명서", the leaflet; 2026-12-07), and
a contents line counting N >= 2 named candles ("구성 / 오브제캔들 3종(큐브, 오각뿔, 계단) + ...", Raon Mood 6708429357:
Sculptural Candles -> Gifts; its names N, never "중 택1"; 2026-12-10, the Sculptural 100 review, round 2).
A seller's set also states its pieces' kind (`pieces`, 2026-12-11, `transform._pieces_kind`): the row's other kinds
read from the title and the 형태 row, a vessel word only from the title's parts that name a candle ("라넌큘러스 캔들 +
글라스돔" no jar), a pillar only when the "구성" line naming the pieces says one; else every variant's kind, else the
contents line that made the set. SELLER_DATA.md "What a candle set's pieces are".

## Tests to add

All tests are offline and fast, in `test_placement.py`.

- **Cases of the rules.** Call `attributes.decide` with words from real sellers:
  - one value from a row, one from the title, one from a variant;
  - a conflict;
  - unknown, for text with no mark, such as a flex or a model name;
  - text the words must not match.
- **The profile.** Call `placement.place` with a small prepared product for:
  - each value;
  - mixed, checking the start variants;
  - unresolved;
  - a category with no split.
- **Real products.** If the category has fixture products (`fixtures/collected/`, made with
  `collected_fixtures.py`), add a table of the sections each one goes to, as `EXPECTED` does for 50002788.

When `attributes.py` changes, the prepared golden files change too
(`UPDATE_GOLDEN=1 .venv/bin/python -m pytest scripts/test_prepared_golden.py`): read the diff before committing
(R-TEST-5).

## History: checked (2026-11-08, fairwardgolf 50002788)

- **Trial sets:** 143 sets placed with no unresolved ones, 73 men's and 72 women's section memberships.
- **Fixtures:** the 50 fixture sets go to the same sections as before, when the transform still decided leaves.
- **The one change:** 13425122164, a men's listing with a women's variant, now goes to both sections (2 and 1 variants).
- **GVTOUR 8514409092:** 46 men's and 23 women's variants, each collection opening its own variant, as the
  harvester's live check found on 2026-09-26.
