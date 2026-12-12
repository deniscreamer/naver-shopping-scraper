# The price

The price rule per shop (delivery, duty and margin inside the price), the delivery tariff and repricing products already in the store; split from scripts/README.md on 2026-11-16 (history: `git log --follow scripts/README.md`).

## Why is this product priced X (how to use)

A shop whose buyers pay no delivery carries everything in the variant's price: today fairwardgolf, and chouxcandles
with its own numbers and [sets](#sets-set_pricingpy-the-owner-2026-12-04)
(`shop_pricing.POLICIES`). A shop not there keeps `krw-cost/1`: cost = price = the Naver KRW at 1 000 KRW = 1 USD,
up to a whole dollar. The rule is `landed/2` (`shop_pricing.VERSION_DELIVERED`, raised on a change of its
arithmetic). Per variant, `Policy.quote(variant, product)` gives the cost per item, the price and the breakdown, in
USD:

```
purchase  = (the variant's Naver price + the seller's delivery in Korea) / 1000, up to a whole dollar
            the delivery in Korea: the listing's base fee when its fee type is PAID or UNIT_QUANTITY_PAID, else 0
cost      = purchase + 3 (ShopNShip's commission)            -> Shopify's cost per item
duty      = 12.5 % of the purchase, up to a cent             US import duty, always prepaid (PDD): in the price,
                                                             not in the cost per item
grid      = the tariff's price for the variant's box         (delivery_tariff.py, see The tariff)
inside    = 32.36 when the box is billed over 25 kg (the tariff holds the dimension fee there), else 0
level     = the lowest confidence of the box's three sides   (the package fields, 5 ... 1)
delivery  = (grid - inside) x coefficient(level) + inside
fee       = FedEx's dimension fee, KRW 35,600 = 35.60, when the box crosses its lines and inside is 0
base      = cost + duty + delivery + fee
margin    = 25 + 11 % of the base, never under 30
keep      = base + margin                                    what stays with the shop
price     = the first pretty number not under keep / 0.97: ending in 9 under 1000, in 99 from 1000
surplus   = price - 3 % of it - keep                         a reserve, kept by the shop
```

**Where each input comes from:**

| Input | From |
|---|---|
| Naver price | the variant's `price_krw` in `shops/<shop>/prepared/products.jsonl` (the transform), as Naver showed it at collection, the discount included |
| Delivery in Korea | the product's `delivery` there: `base_fee` when `fee_type` is PAID or UNIT_QUANTITY_PAID, else 0 |
| The box and its level | the variant's `package` fields (sides in mm, packed weight in g, each with its `confidence`): the transform, [PACKAGE.md](PACKAGE.md) "The five fields" |
| Commission, duty rate, coefficients, margin, payment share | `shop_pricing.FAIRWARDGOLF` (the owner's numbers, dated in its `decided`) |
| Grid, inside, fee | `delivery_tariffs.json` through `delivery_tariff.box_cost` (The tariff, below) |

**Commands** (nothing sent, no state file changes, no credentials read; the dry run writes its payload to
`publish/payloads/<id>.json`, `reprice.py` its table to `publish/reprice-<UTC stamp>.tsv`):

```sh
grep '<product id>' scripts/output/shops/<shop>/publish/published.jsonl | tail -1   # what the store has
.venv/bin/python scripts/reprice.py <shop> --only <key>                             # what the rule gives now
.venv/bin/python scripts/publish.py <shop> --only <key> --dry-run                    # every number, per variant
```

- The ledger row: `prices_usd` [lowest, highest] and `pricing` (the rule's version) of the last publication; a
  row from before 2026-11-11 has neither.
- `reprice.py --only` (a product published and still ready): `<key>  <handle>  level <levels> x<coefficients>
  <old> -> <new>  <change>`, or `held: <why>  (stays at <old>)`; the old prices marked "(plain rule)" when the
  ledger has none.
- `publish.py --dry-run --only` (a product ready, translated, placed and not withdrawn) writes
  `shops/<shop>/publish/payloads/<product id>.json`: each variant's metafield `fairwardgolf.price` holds every line
  of the formula above (`naverKrw`, `koreaDeliveryKrw`, `box`, `level`, `coefficient`, `gridUsd`, `insideUsd`,
  `deliveryUsd`, `fees`, `baseUsd`, `marginUsd`, `priceUsd`, `surplusUsd` ...; the fields: [PUBLISH.md](PUBLISH.md)
  "Metafields"). The published variant carries the same metafield in the store.

**What to do on each result:**

- **Held** (`no package box to price the delivery`, `a box side without a readable confidence`, `the package box:
  ...`): the variant's `package` fields are missing or unreadable; fix them at the transform. Nothing was sent.
- **Held, `over the tariff's last step: no price (needs a quote)`**: the box is billed over 50 kg; no price
  until the owner decides.
- **Level 1 (x2.50)**: the category's flat default box; a box from the seller's figures or the operator's answer
  about the bag lowers the price (skill `fix-a-product`).
- **The new price differs from the ledger's**: the rule, the tariff or the inputs changed since the publication;
  the `reprice.py` table goes to the owner, `--apply` only on the owner's word
  ([OWNER_RULES.md](OWNER_RULES.md) rule 1).
- **The price looks high**: read `fees` (the dimension fee), `insideUsd` and the coefficient in the breakdown, then
  "Accepted as they are" below.

## The price: delivery, duty and margin inside it (`shop_pricing.py`, the owner 2026-11-11)

The box is the variant's `package` fields (sides in mm, the packed weight in g): a category default's central
value, else the larger end of a range. The duty (the owner, 2026-11-11): every parcel leaves Korea through
ShopNShip with the duty prepaid, 12.5 % of the purchase whatever the country of manufacture; it goes into the base
the price is made from, as a line of its own, and never into Shopify's cost per item (the owner, 2026-11-11: it is
not a purchase price). Shopify's cost per item is the purchase and the commission: its profit report (price - cost)
is therefore not the margin, it holds the duty, the delivery, the fee, the payment share and the surplus too.

The margin (the owner, 2026-11-11): 25 USD for each order plus 11 % of the base, and never under 30. The fixed part
pays the work an order takes whatever it costs; the share grows with every dollar, as the risks do (a dearer set
loses more on a refund, the payment share included). It is 36 at a base of 100, 80 at 500, 135 at 1 000, 190 at
1 500, 355 at 3 000, 575 at 5 000 (36 % to 11.5 % of the base). The rule before it: History, below.

The delivery in Korea: a fee type other than PAID and UNIT_QUANTITY_PAID is free (CONDITIONAL_FREE too; the owner,
2026-11-11). A variant without a box, or with a box over the tariff's last step, has no price
(`PriceError`): the product is held, nothing is sent.

**The coefficients** (the owner, 2026-11-11: one a level, on the grid's price; the fee is not multiplied):

| Level | Coefficient | The box | What it covers (golf sets, 50002788) |
|---:|---:|---|---|
| 5 | 1.00 | stated by the seller | the tariff as it is |
| 4 | 1.10 | the seller's, a weaker reading (an image) | a box 1.5 cm wider and higher with a bag, 0.5 cm without |
| 3 | 1.20 | composed from the seller's own figures | 3.5 cm with a bag, 1.5 cm without |
| 2 | 1.40 | composed with the operator's baselines | 7 cm with a bag; 3.5 cm without, or up to 11.5 kg |
| 1 | 2.50 | the category's flat default | whether the set has a bag is unknown |

Level 1 is 2.50 so the margin stays whole when the set does have a bag: the category's average box (about 124 x 28
x 23 cm) is 232-259 USD by the grid, a set with a bag 523-546, and under 2.33 the difference would come out of the
margin; without a bag the price carries 444-511 USD the delivery does not need, kept for the risks. 2.50 was derived
for 50002788: a new category in the shop needs its own check of level 1 (the coefficients are one table per shop,
`shop_pricing.FAIRWARDGOLF`). 50002787 junior clubs (the owner, 2026-11-11), 50002670 women's iron sets
(2026-11-14), 50002783 wedge sets (2026-11-15) and 50002784 chippers (the owner, 2026-11-18: the shop's general rule,
no override; one chipper's box, $259 for a 35,000 KRW chipper) keep them as they are, to be measured
on its first shipments like the sets; 50002797 has its own rule (below). These five are listed in
`Delivered.shop_rule` (2026-11-28, the owner's "да делай" for the preflight), each with its dated word: the shop's
rule on purpose. A new category needs its own rule (`Delivered.categories`) or an entry there on the owner's dated
word, else `job.py new` / `scroll` stop before collection ("missing A5", ONBOARDING.md A5). `shop_rule` is read by
`shop_pricing.priced()` for that preflight only, never by `quote` or `describe`: no price or pricing digest moved
(`test_shop_pricing.test_shop_rule_moves_no_price_or_digest`). All five club categories on the shop's coefficients are starting estimates: no
set had shipped yet. After the first 10-20 sets
shipped, compare each invoice with the variant's `fairwardgolf.price` (the box FedEx measured, the billable kg,
every fee line) and replace them with measured ones; check the first invoice of a set without a bag for FedEx's
18 kg minimum (the switch below). Where they come from: 1-6 cm more on the two short sides raises the grid's price
by up to x1.12-1.60 without a bag and x1.06-1.34 with one; the one real check, the Callaway Edge box the seller
states (121 x 20 x 16 cm, 10.8 kg, 183.30 USD), is passed by 1.40 with a step to spare (1.35 by 0.46 USD).

**A category's own rule** (`Delivered.categories`, keyed by the Naver leaf id; the owner, 2026-11-19, women's golf
knit cardigans 50002797, the first apparel). The coefficients and the duty are the category's; everything else
(service, margin, payment share, tariff, rounding) stays the shop's. A category without one is priced and described
byte for byte as before (`test_shop_pricing.test_the_clubs_are_priced_byte_for_byte_as_before`), so no club product
is sent again. 50002798 women's golf windbreakers (2026-11-20, the owner delegated the values): the knits' rule, x1.10
at every level and the flat 12.5 % duty; its rate by fibre is kept under US HTS 6202 (woven women's windbreakers:
wool 16 %, cotton 8.9 %, man-made or unknown 27.7 %) for the day the TODO switches it on. 50002799 재킷 (2026-11-21,
the same section): 50002798's rule. 50002796 women's long-sleeve tops (2026-11-21): the same apparel rule; its rate by
fibre under US HTS 6109 (cotton 16.5 %, man-made or unknown 32 %). 50002802 women's golf skirts (2026-11-22): the same
apparel rule; its rate by fibre under US HTS 6204.5 (wool 14 %, cotton 8.3 %, man-made or unknown 16 %). 50002801
golf pants (2026-11-23): the same apparel rule; its rate by fibre under US HTS 6203.4 / 6204.6 (men's / women's
trousers, the higher of the two: wool 13.6 %, cotton 16.6 %, man-made or unknown 28.6 %).
- Delivery x1.10 at every level: a garment's box is predictable, and the clubs' 2.50 for a default box (a bag or
  none) does not apply. The category's default box (`category_measures.json`, table version 28, 2026-11-28, the
  owner: ShopNShip ships in a box, trimmed to the contents, never a mailer; PACKAGE.md "Category defaults") is 31 x
  26 x 8 cm and 550 g, 1.29 kg volumetric: the 1.5 kg step, 58.10 x 1.10 = 63.91 USD (it was a 28 x 22 x 4 cm mailer,
  0.49 kg, the 0.5 kg step, 46.74 USD: +20 USD on the price). The other garments' boxes: a top or a skirt 31 x 26 x 5
  cm (0.81 kg, the 1 kg step), a pair of trousers or a rain coat 31 x 26 x 6 (0.97 kg, 1 kg), an insulated garment
  or a rain suit 33 x 27 x 10 (1.78 kg, 2 kg), a poncho or rain skirt 26 x 21 x 5 (0.55 kg, 1 kg). Estimates: to
  restamp from the first apparel invoices.
- **For now a flat 12.5 %** (the owner, 2026-11-19, second word: his wish, not the customs rate;
  `CategoryPrice.duty_flat`, a TODO in `shop_pricing.py` to switch on the rule below once the composition is read from
  the description and the OCR). The fibre is still read: the breakdown's `dutyBasis` carries it, with `flat: true`
  and `byFibre` (the rate the rule below would take). The rule kept for that day:
- The duty by the chief fibre (US HTS 6110, knitted cardigans): wool 16 %, cotton 16.5 %, cashmere 4 % (when it is
  the chief fibre), man-made fibres (acrylic, polyester, nylon, polyamide, rayon / viscose, spandex / polyurethane,
  modal, lyocell, acetate) 32 %, another fibre (alpaca, mohair, silk, linen) or a composition not read 32 %.
  `shop_pricing.chief_fibre`: the first row that states a composition among the product's `composition_ko`
  (`transform.composition_rows`: the spec rows, then the notice's rows 소재 / 혼용률 / 재질 / 섬유의 조성; "상세페이지
  참조" states none), its pairs in order until they make 100 % (the shell before the lining; 99-101 for a seller's
  rounding), the largest share summed by kind ("아크릴 50%, 울 30%, 나일론 20%" is man-made 70); a tie takes the
  dearer duty. A row naming only some fibres ("캐시미어 10% 함유", "울 30%, 기타 70%") or how the knit feels ("100% 울
  터치감 아크릴") states no composition: the next row is read, else the unknown 32 % (review 2026-11-19). Sellers'
  spellings 순모, 나이론, 카시미어, 아크릴릭 and a 섬유 suffix ("아크릴섬유") are read.
  Open for the owner (2026-11-19): man-made fibres are summed as one material, as customs does ("울 40% 아크릴 30%
  나일론 30%" is man-made 60, 32 %; his "the largest percentage" read literally is wool 40, 16 %), wool and cashmere
  are not summed with each other, and fine animal hair (alpaca, mohair, angora: HTS 6110.19, 16 %) takes the unknown
  32 %; each is the dearer reading until he decides. The breakdown carries
  `category`, `dutyRate` and `dutyBasis` {hts, fibre, percent, row, source, text}; `describe(category)` adds the
  category's coefficients and rates under `category` in the `fairwardgolf.pricing` metafield and the publish digest.
- Examples (the default box, 31 x 26 x 8 cm, free delivery in Korea; USD), **today, at the flat 12.5 %**, every
  fibre: 46,900 KRW 169, 139,000 KRW 289, 498,000 KRW 749 (149, 269, 729 in the old mailer); the shop's rule (x2.50,
  12.5 %) would give 259, 379 and 839.
  With the rule by fibre switched on (the TODO): 46,900 KRW: wool 169, acrylic-led or unknown 179; 139,000 KRW: wool
  289, cotton 289, acrylic-led or unknown 319; 498,000 KRW: cashmere 699, wool 769, acrylic-led or unknown 859 (dearer
  than the shop's rule for a man-made knit at 498,000 KRW: its 32 % duty outweighs the cheaper delivery).

**The fee, once per box.** FedEx's Additional Handling Surcharge - Dimension (its 2026 rates for Korea; the owner,
2026-11-10): KRW 35,600 on a box whose longest side is over 121 cm, or the second over 76 cm, or length + girth
over 266 cm, or the volume over 169,901 cm3 (strict lines: 121 cm pays nothing), at 1 000 KRW = 1 USD. FedEx bills
it once per box. The partner's table already holds it over 25 kg of billable weight: every step from 26 kg is 32.36
USD over the per-kilogram line (25 -> 26 kg: +48.77 against +16.41 a kilogram; the same for Japan, the UK, Germany
and Canada), KRW 35,600 at the partner's 1 100. So a box billed over 25 kg (every set with a bag) does not pay it
again, and the part inside is not multiplied by the coefficient (the owner, 2026-11-11). The tariff names it
`included_surcharge`. Sources: https://www.fedex.com/content/dam/fedex/international/rates/fedex-rates-sur-en-kr-2026.pdf
and https://www.fedex.com/en-kr/shipping/surcharges/other-surcharges.html (fedex.com refuses plain HTTP requests:
open them in a browser). Read there too (2026-11-11): FedEx measures the box itself and may bill afterwards; an
outside that is not a cardboard box (a bag case, handles, straps) pays the same KRW 35,600 at any length, so the
price assumes cardboard; only the largest handling fee is billed per box; the amount is before tax and before any
contract discount; the Oversize charge (KRW 86,000: over 243 cm, length + girth over 330 cm, or 283,168 cm3) is
not reached by a set.

**Not counted, on purpose** (the owner, 2026-11-11):
- fuel and insurance: inside ShopNShip's tariff;
- FedEx's 18 kg minimum billable weight for a box that pays the dimension fee: not seen on real invoices of long
  boxes. The switch is the fee's `min_billable_kg` in `delivery_tariffs.json`: null is off, 18 bills such a box at
  18 kg at least (a new tariff version). A set without a bag would cost 133-139 USD more to ship: switch it on
  when an invoice shows it;
- FedEx's demand surcharges, the residential and inbound fees, remote areas (the tariff's `not_included`);
- the fuel percent FedEx puts on the dimension fee (52.25 % in the week of 2026-11-09: KRW 35,600 would be about
  54,200);
- the market rate: 1 000 KRW = 1 USD is the owner's constant (the market was about 1 335 on 2026-11-10: the
  constant hides a reserve larger than the whole margin on the catalogue, uneven, 4-18 % of a price, and zero if
  the won reaches 1 000);
- the 10 % Korean VAT inside Naver's price (no export refund counted) and the seller's extra fee for Jeju and the
  islands (ShopNShip's warehouse is on the mainland);
- the duty by country: every parcel pays it since the US de minimis ended (2025-08-29), and the owner's flat 12.5 %
  of the purchase is used instead of the per-country rates a search found (about 24 % for China);
- US sales tax: the variants are sent not taxable; a sales-tax duty would come out of the price;
- a change of Naver's price: the price is taken as Naver shows it, the discount included; a sync is a later stage;
- a dearer payment: 3 % is the payment system's average share, the rest is paid from the margin.

**Accepted as they are** (the owner, 2026-11-11, after a review of the rule on the 120 products):
- Level 1 sits between the two outcomes: 400-600 USD over the same set without a bag at level 2, up to 200 under
  one with a bag. An operator's answer about the bag moves the price either way.
- The coefficient's reserve is part of the base, so it earns margin and the 3 % too.
- The seam at 1000: no price between 999 and 1099; a keep just over the line takes the next hundred.
- The surplus is a reserve only on average: 0.59 to 96.70 USD a product, under 10 on 15 of the 125.
- Prices well above US retail for sets of US brands, and the bag's box adds 500-700 USD: the source is Korea's
  market, with delivery and the shop's margin.
- A bag sold as a paid add-on would ride in a box priced without it (390-400 USD of delivery not in the price):
  paid add-ons stay off for this rule (the site sells free choices only) until a box is priced per add-on. A paid
  variant is priced by its own box; on the 120 products each listing has one price (7583123963's variants have two
  gross weights in the same step).
- Prices move when a product is sent again: each send prices it anew (a new collection, a better box, a new
  tariff or rule version); level 1 to level 2 without a bag is 400-600 USD less.
- A set row's multi-pack (`pack.boxes`, 2026-11-28: PACKAGE.md "A multi-pack") is priced as n boxes of one set,
  each box's delivery and fees counted (the breakdown's `box.boxes`): 5684497984's "1+1" of two sets is $2,899 (was
  $2,099 as one box) once prepared again. Three level-2 sets whose "no bag" is
  read from an image only (5479607864, 13753313321, 13741767690) lose money if they do have one.

### The tariff (`delivery_tariff.py`, `delivery_tariffs.json`)

The partner's prices are data: `delivery_tariffs.json`, one tariff per partner, carrier, service and route,
approved by the owner and traced to a dated capture of the partner's calculator; no amount is made up or
extrapolated in code. Which shops carry delivery in the price is `shop_pricing.POLICIES` (a `Delivered` rule names
its tariff); the file's `shops` map is the calculator's lookup and must agree with it (a test): today
`fairwardgolf` -> `shopnship-fedex-ip-kr-us` (ShopNShip, FedEx International Priority, Korea -> US, captured
2026-11-11, file version 1). A box's price, checked against the captures:

1. volumetric weight = L x W x H / 5000 (cm; the sides as they are, a fraction of a centimetre kept);
2. billable weight = the larger of the gross and the volumetric weight, rounded to hundredths (half up);
3. the price is the row of the first step not under it: 0.5 kg steps to 20.5 kg, whole kilograms from 21 to 50 kg,
   71 steps (0.5 kg 42.49 USD, 8 kg 136.12, 16 kg 232.01, 16.5 kg 258.78, 31 kg 523.48, 50 kg 809.67);
4. over 50 kg the calculator gives no FedEx price: the answer is `needs_quote`, and the variant has no price.

```python
from delivery_tariff import Box, load, box_cost
tariff = load().for_shop("fairwardgolf")          # None: no tariff named for this shop
box_cost(tariff, Box(124, 20, 16, 6), krw_per_usd=1000)
# base_usd "136.12", surcharges [fedex_ahs_dimension "35.60"], included None, total_usd "171.72"
```

```sh
.venv/bin/python scripts/shopnship_rates.py quote 124 20 16 6                      # one box: every carrier
.venv/bin/python scripts/shopnship_rates.py capture --out scripts/output/shopnship  # the grid, about 5 min
.venv/bin/python scripts/shopnship_rates.py compare scripts/output/shopnship/shopnship-us-<time>.json
                                                    # against the recorded table: the differences, exit 1 if any
```

The review is by hand (the owner, 2026-11-11), with versions and the captures kept to compare. Capture and compare
at least when FedEx publishes its 2027 rates for Korea (the fee's amount and lines are of the 2026 document), a week
after a capture (FedEx's fuel moves on Mondays: does the grid?), and after an invoice that differs; a grid 6 %
dearer moves 41 of the 125 prices, 40 by 100 USD.

Adopting a capture that differs: copy it to `scripts/fixtures/shopnship/` (the earlier captures stay: they are the
backups a later capture is compared with); in `delivery_tariffs.json` put its `table`, `source` and `checked_at`,
raise `version` and add a `history` line (version, date, tariff, source, what changed); fix the expected prices in
`test_delivery_tariff.py` (they are written out on purpose) and rewrite the pricing fixtures with `UPDATE_GOLDEN=1`
after reading the diff; the owner approves. Every price records its tariff: `tariff` {id, checkedAt, version, sha256} in
the variant's `fairwardgolf.price` and in the product's `pricing`; the sha256 is the tariff row's fingerprint, so
any edit (a step, a fee, the 18 kg switch) moves it even without a new version, and with it the publish digest:
after a change, run `reprice.py` (dry) and ask the owner before anything is sent. A new tariff id also changes
`shop_pricing.FAIRWARDGOLF.tariff`.

Where the table comes from: ShopNShip's public calculator (https://shopnship.co.kr/en/help/shipping_calculator.php;
no login, cookie or key; one line of five USD prices: DHL / FedEx / EMS / EMS Premium / ShopNShip Standard).
`shopnship_rates.py capture` asks the grid one box at a time with a pause, keeps each request with its raw answer,
and stops after three rows in a row without an answer. On the page itself, for a check by hand: a blank or zero
side prices by the gross weight only, and a comma cuts the weight ("9,5" is 9 kg); use the `quote` command, which
sends neither. The captures and what they showed: History, below.

### In the flow, and products already in the store (`reprice.py`)

New products: `job.py new ... --publish [--describe]` prices each product in its payload. The done line shows the
price (`published <handle> $1099 <admin link>`, `$<min>-<max>` when the variants differ); the job's `published`
event and the ledger row keep `prices_usd` [min, max], the row also `pricing` (the rule's version). A product that
cannot be priced is not sent: `publish held: variant <sku>: <why>` in a job, `held` with the reason in `publish.py`.

Products already in the store (published before the rule, or before a new rule or tariff version):

```sh
.venv/bin/python scripts/reprice.py fairwardgolf [--only KEY] [--apply] [--shops-root DIR]   # --only: repeat for several
```

A dry run by default, nothing sent: one line per product published and still ready (key, handle, the levels and
coefficients, the old prices min-max, the new min-max, the change), then a summary; the old prices are the ledger's
`prices_usd`, else what the plain rule (krw-cost/1) gives from the prepared record, marked "plain rule"; a
published product no longer ready is named on stderr; the same table goes to
`<shops_root>/<shop>/publish/reprice-<UTC time>.tsv`. A product that cannot be priced is shown held and the run
goes on. `--apply` sends the products that are not held through `publish.publish_one` (a product whose digest did
not change is skipped). The rule "ask the owner before touching published products" ([OWNER_RULES.md](OWNER_RULES.md) rule 1) holds:
`--apply` runs on the owner's word, after the table was read. The runs done so far: History, below.

## Sets (`set_pricing.py`, the owner 2026-12-04)

A shop with free delivery may sell a product in sets we make: n pieces in one carton, so FedEx is paid once. On for a
Naver leaf with a `SetRule` in the shop's `Delivered.sets`; off everywhere else, where nothing changes. Chouxcandles
(the owner 2026-12-04 candles, 2026-12-06 home scents and accessories, 2026-12-11 accessories in the candles' ladders; the same price rule and caps):

| Section | Naver leaves | Ladders, tried in order | Goods' least share |
|---|---|---|---|
| Candles | 50003353 | 6/12/18, 4/8/12, 3/6/9, 2/4/6, 1/2/3, 1/2 | none: a cheap mini is sold whatever it costs delivered (the owner 2026-12-07) |
| Home scents (wax tablets, sachets, solid concentrates) | 50003356, 50003357, 50002677, 50002682, 50000968, 50006997 (`CHOUX_HOME_SCENTS`) | 10/20/30, 6/12/24, 3/6/9, 2/4/6, 1/2/3, 1/2 | 15 % |
| Accessories (holders, trays) | 50003354 | 6/12/18, 4/8/12, 3/6/9, 2/4/6, 1/2/3, 1/2 (the owner 2026-12-11; 1/2 at 8 % before) | none, as the candles (the owner 2026-12-11: a 3,000 KRW tealight holder sells as 4 / 8 / 12) |

Left out on purpose, so job.py's preflight stops them: 50000314 (perfume, a liquid), 50001069 (dolls), 50014980 (car
fresheners, mostly liquid). The table below shows the candles' numbers.

| Step | Rule (chouxcandles) |
|---|---|
| The sizes | the first of 6/12/18, 4/8/12, 3/6/9, 2/4/6, 1/2/3, 1/2 whose smallest set is <= $185, largest <= $400, largest parcel <= 8.5 kg, and (home scents) whose smallest set's goods are at least the section's share (2026-12-11, Aronica's 6-sachet pack 10759741529: (6, 12, 24) fitted the caps, then was held at 6.9 %); else one piece. Sizes over the seller's purchase limit or stock are left out first. One choice a product, by its dearest variant |
| The carton | the smallest a x b x layers, 1 cm of wrap a side of a piece, 1 cm of wall, 150 g (`carton`) |
| The price | `Policy.quote` of n pieces: (purchase + delivery in Korea for n pieces + 12.5 % duty + $3 + FedEx x1.10 + profit) / 0.97, ending in 4 or 9; profit $40 + 5 % of the purchase |
| The strikethrough (`compareAtPrice`) | what as many pieces cost as the smaller sets on the page; none on the smallest. The site must label it "bought as separate sets", never "was": it is no former price |
| Held | never for candles (the owner 2026-12-07) and accessories (2026-12-11). Home scents: the goods under 15 % of the smallest set's price, for any one variant (a small and a large jar on one page): the owner decides |
| Sold as listed, one by one | an apparel size, a required choice, three options already (a home scent folds one first, below) |
| A seller's multi-pack (the owner 2026-12-09: "2개 ... 2/4/6") | the pack is the unit bought: only ladders of whole packs (a 2-pack 6/12/18, 4/8/12, 2/4/6; a 3-pack 6/12/18, 3/6/9), then the pack's own p/2p/3p, p/2p, then 2p/4p/6p, 3p/6p/9p, 4p/8p/12p (a cheap pack whose small sets are too little goods: Aronica's 7,900 KRW six sachets sell 18, 36 or 54 at $149, $189, $239, the goods 15.9 % of the smallest, 2026-12-11); none fits: the pack alone, as listed. A set of n pieces buys n / p packs (`set.pack`, `set.buy`; the metafield `setPack`, `setBuy`). The title drops the seller's pack count ("2-Pack", "630gX3 pcs", "1+1+1, 3 pcs", "6EA/BOX", a bare "8gx5" after the piece's weight: PRESH 11489761520, 2026-12-11) before our ", Set of 2, 4 or 6". A product that lists single pieces too ("460g" beside "460g 2개", 4826013542) sells its singles in sets and leaves out the packs of those same pieces (`units`: by the weight, else a name; a pack of a piece not sold single, "570g 2개" beside "460g", stays; their option values too, Shopify drops an unused one). The same weight written once a piece ("198 g+198 g", Pray 5866192445) is a pack and the title keeps one weight. A pack of three option axes has no room for Set Size: sold as listed (9380774756, Shopify refused a fourth option). Packs of several counts (1+1 beside 1+1+1) are sets of their lcm, each with its record; the seller's purchase limit counts the smallest pack; a ladder a low stock cut to (p, 2p) comes back whole; the title keeps a noun of its own ("Gift Set") and drops only the one after the count ("2 pcs Set"; the code review 2026-12-09) |
| After publication | a product sold in sets keeps its sizes (the ledger's `sets`) until a limit is passed by more than 10 %; the prices move. A low stock takes the bigger sets off until it is back. One sold by the piece gets sets once a ladder fits |

Shopify gets the option "Set Size", the SKU `<unit SKU>-S<n>`, the title's ", Set of 3, 6 or 9" and the description's
first line ("You receive 3, 6 or 9 pieces"; a seller's own set, the kind `seller_set`, "... of the sets described
below", 2026-12-07; in a section with no kind attribute, the Home Scents leaves, every variant's package kind
`seller_set`: NOO 3464370020, a gift box of two tablets, 2026-12-11; and in sets in the title and the option too: "..., 2, 4 or 6 Sets", "2 Sets", the owner 2026-12-08:
6010077500 "... Candle Set, Set of 2" read as one set); the variant's `source` metafield says what to buy: `setCount` pieces of `optionsKo` (and `simpleKo`, the seller's free
choices to pick beside the variant: [{group, value}] as Naver writes them, 2026-12-08). The category's package
row (ONBOARDING.md A1) is one piece as packed for a shared carton, without a carton of its own. Each set variant keeps that piece in `set.unit_package` (the
owner 2026-12-06): the piece is the source, the set's box, weight and price are computed from it again. With sets the shop's
`variant_cap` is 100 / 3 = 33 (Shopify's 100 variants); a product of three option axes has no room for Set Size, is
sold as listed and keeps 100 (2026-12-07, Cellarmoon 7504199588's 80 rows went out as 33); a home scent of three
options folds its free option with the fewest values (every value one price) into a required text field the buyer
fills in (its name the label, its values the placeholder; note `axis_folded_to_text`), then another while more than
33 variants are left, so Set Size fits with the whole ladder (the owner 2026-12-11, "Давай"; `transform.fold_free_options`,
Home Scents leaves only; the variant names no one Naver variant, `source.foldedKo` lists what the buyer picks from, the
owner picks the buyer's on Naver). No sellable product folds yet: the figures were measured on two products held
`not_solid` the same day, a measurement, not sold examples (Allure 12095064312 type 3 x colour 3 x scent 10, one
piece at 6 % goods; folded, the colour a text field, 30 variants, 6 / 12 / 24 at $169 / $224 / $349, the goods 24.9 %;
Ion 5200183412 the ribbon and the design, 9 scents, 10 / 20 / 30 at $164 / $224 / $284, 20.7 %). A product of the seller's
free choices (TRANSFORM.md "Free choices", 2026-12-08) keeps up to 100 variants and takes the first sizes of the ladder
that fit in Shopify's 100 (95 colour x scent variants: one size, 40: two), never fewer choices. A seller's own "Set of N"
in the title reads "N-Piece Set" before ours ("... 2-Piece Set, Set of 2, 4 or 6"; a `seller_set` "... 2-Piece Set, 2, 4 or
6 Sets", `set_pricing.title`). One size alone: the first line names no choice ("You receive 6 pieces."). Under sets of
pieces (not a `seller_set`) of a home scent (the six Home Scents leaves; the candles' intros not yet: "is a container
candle. They are ..." read wrong) the description's intro speaks of one piece (`set_pricing.piece_intro`, at publication,
2026-12-11, the Home Scents pilot of 30: "You receive 10, 20 or 30 pieces" above "The pack contains 1 sachet." of
Aronica 8040609844, "is a single scented sachet" of 8040611055, "AN.J Large Cotton Scented Sachet 5-Pack contains 5
scented sachets" of 11003045789): a sentence that only counts the pack ("Each pack holds 5 pieces.") goes, what follows its ", and" stays
(Pray 5866192445 "..., and the scent is chosen for each candle."), a clause ", and one order brings 2 candles" goes, "N-Pack
contains N sachets" and "is a set of N candles" read "is a sachet", "is a candle", the pack count after the name goes,
"a single" reads "a"; only the seller's own pack count is touched. The page's SEO title is the title with its sets
(`set_pricing.title_parts`: the product's own words fitted to 70 characters less the sets, the sets kept whole;
before, "AN.J Large Cotton Scented Sachet 5-Pack, 9 Scents" above "..., Set of 15, 30 or 45"). Neither moves a
publication digest (`payload/10` unchanged): products already in the store get it when they are sent again.

Another shop: a `SetRule` with its own numbers in its `Delivered.sets`. Tests and the owner's examples:
`test_set_pricing.py`, `fixtures/sets/candles.json`.

Not checked yet: the candles' duty, their real weights and boxes (the pilot of 5).

## Open, not decided by the owner (2026-11-11)

- The 17 sellers who bring the set into Korea from abroad (transform note `overseas_shipping`): for 10 of them
  Korean duty and VAT (about 19 %, not checked) are not in Naver's price, and the rule does not add them.
- Returns and refused parcels: who pays the way back of a 1.2 m box (about the outbound price), what happens to a
  set the Naver seller will not take back; the payment share is not refunded. No reserve in the price.
- Naver's price at order time: 66 of the 125 sell at a discount; if every discount ended, 32 orders would lose
  money. Check the price before the payment is captured? How often to re-read published prices?
- Boxes at the fee's 121 cm line: 22 of the 120 computed boxes are 120.5-121.0 cm (5 mm decides) and carry no
  fee; FedEx remeasures. Add the fee to every set, or pack sets without a bag at 121 cm or less?
- Does a set with a bag travel as one box or two (two boxes cost less, the rule prices one)?
- Buyers outside the US: the price carries the US tariff; other destinations were not discussed.
- The level taken from the box's three sides only (not the weights): the agent's choice, not confirmed.
- Cost per item without the delivery: the plan's choice, not confirmed (without the duty: the owner, 2026-11-11).

## History

**The margin before `landed/2`.** The owner's first table (points 100 -> 30 ... 1 500 -> 200, joined by lines,
13.3 % over 1 500: `landed/1`) gave 10 % at 800-1 000 and a fifth of each dollar between 1 000 and 1 500; it was
replaced the same day (2026-11-11) by 25 + 11 %.

**Examples** (2026-11-11, tariff version 1; USD):

| Product | Level | Box cm, billable kg | Purchase | Cost | Duty | Grid | Delivery | Fee | Base | Margin | Price | Surplus |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| the seller's box, Korea fee 99 000 KRW (5818229550) | 5 | 121 x 20 x 16, 10.80 | 898 | 901.00 | 112.25 | 183.30 | 183.30 | 0 | 1196.55 | 156.62 | 1399 | 3.86 |
| a set without a bag (13498941795) | 2 | 120.5 x 20 x 16, 7.71 | 689 | 692.00 | 86.13 | 136.12 | 190.57 | 0 | 968.70 | 131.56 | 1199 | 62.77 |
| a set without a bag (12434254421) | 2 | 124 x 20 x 16, 7.94 | 2900 | 2903.00 | 362.50 | 136.12 | 190.57 | 35.60 | 3491.67 | 409.08 | 4099 | 75.28 |
| a set with a bag (13513786835) | 2 | 120.5 x 40 x 32, 30.85 | 899 | 902.00 | 112.38 | 523.48 | 719.93 | inside | 1734.31 | 215.77 | 2099 | 85.95 |
| the bag unknown (9868413561) | 1 | 123 x 28 x 23, 15.84 | 360 | 363.00 | 45.00 | 232.01 | 580.03 | 35.60 | 1023.63 | 137.60 | 1199 | 1.80 |

On the 120 products of the store (2026-11-11): levels 5 / 4 / 2 / 1 on 2 / 1 / 97 / 20 products (none at level 3),
every product priced; with the 5 of the pilot, 939 to 5 099 USD.

**The tariff's captures** (2026-11-11). Two captures (178 and 198 requests, no error, every repeat equal); the
second, `fixtures/shopnship/shopnship-us-20261111T072303Z.json`, is the tariff's `source`. Its steps to 20 kg equal
the owner's table on all 40; the steps from 20.5 to 50 kg are captured too and used instead of a fresh quote.
`shopnship_explore.py` then asked 427 more boxes in two rounds (length 50-400 cm, the second side, girth and volume
around the fee's lines, the order of the sides, weights across the steps in small increments, flat, thin and tiny
boxes, number formats, pounds and inches, other countries): every answer the model can predict was equal to it
(367 of 367; one weight written with 17 digits, which the server reads as a binary number, left out). What they
showed: the calculator knows only the billable weight (no dimension fee up to 25 kg, and no size limit: a 400 x 10
x 10 cm box gets a price FedEx would refuse); over 25 kg every step holds the fee; one box over 23 kg costs more
than two of the same total (32 kg 539.89 USD, 16 + 16 kg 464.02). All the answers are of one hour of one day:
whether the prices move with the day is not known. ShopNShip Standard ("5-15 business days, duties included")
priced the two set boxes at 159.57 and 635.98 USD and nothing over 30 kg.

**Repricing runs.** Done for the 120 products published before the rule on 2026-11-11 under `landed/1` (120 sent,
the 5 of the pilot unchanged; the store then held the rule's price and cost on all 1 127 variants). The same day the
rule became `landed/2` (the margin 25 + 11 %, the duty out of the cost per item), and on the owner's word all 125
products were sent again: 33 prices changed (329 475 -> 326 915 USD for the lowest prices), every cost per item lost
the duty; the store then held `landed/2` on all 1 127 variants, 939 to 5 099 USD.
