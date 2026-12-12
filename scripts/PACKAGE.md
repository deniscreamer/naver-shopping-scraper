# Package weight and size

The five package fields of every variant (the product's weight, the package's weight and its three sides), the
category defaults (the agent's since 2026-11-26) and the owner's baselines, and the optional stage that reads the description images (OCR) for
them; split from TRANSFORM.md on 2026-11-16 (history: `git log --follow scripts/TRANSFORM.md`, and
scripts/README.md before it). Measurements and history are at the end.

## How to use

The five fields are on every prepared variant: `product.variants[].package` in
`scripts/output/shops/<shop>/prepared/products.jsonl` (written by `run_transform.py`, [TRANSFORM.md](TRANSFORM.md)).
Read one product's fields (offline):

```sh
grep '"key": "<key>"' scripts/output/shops/<shop>/prepared/products.jsonl | python3 -c \
  'import json,sys; p=json.load(sys.stdin); [print(v["sku"], k, f) for v in p["product"]["variants"] for k, f in v["package"].items()]'
```

Each field says where it came from (`source`) and how sure it is (`confidence`, 1-5: [Confidence](#confidence)):

| `source` | what it is | what to do |
|---|---|---|
| `source_stated` | the seller's own value from the server's `/products/specs` `measures` (`quote`, `binding`, `kind`) | nothing: it is never overwritten; a wrong one is the seller's (`compared` shows what the description says) |
| `description_image` | a statement read in the description images or the typed text (`from: description_text`), with `quote` | check `quote` against the image when it looks odd: [Reading the description](#reading-the-description-the-guess) |
| `composed` | built from the set's parts with the operator's baselines: `how`, `parts`, `baseline` | read `parts` (which part was stated, which a baseline): [The order of sources](#the-order-of-sources) |
| `category_default` | the flat category default (`low` / `central` / `high`), confidence 1: the composition is unknown | normal for a product that states nothing; many of one category: the description images stage did not run, the row has no `baselines`, or the category needs a parts profile |

Flags and notes that ask for a look:

| seen | means | do |
|---|---|---|
| flag `below_stated_product` | a default package weight under the seller's product weight | nothing; with the row's `baselines` the transform makes it the product weight + the carton |
| flag `below_contents` | a stated packed weight under the seller's own product weight (left only where the product weight is not sent above it: [No product weight above the package](#no-product-weight-above-the-package)) | the owner decides (two statements of the seller) |
| `compared.rejected: implausible_for_count` | the listing's one weight is another count's (a pair's on a 3-wedge set) | nothing: [A weight against the variant's count](#a-weight-against-the-variants-count) |
| `compared.rejected: above_package`, flags `item_weight_as_packed`, `capped_to_package` | a product weight above the package's | nothing: [No product weight above the package](#no-product-weight-above-the-package) |
| flag `container_assumed` | nothing says whether the bag ships: the baseline bag is counted | nothing: the heavy side, on purpose (the owner 2026-11-11) |
| `compared.rejected`, `refused` | a value outside the band, or over 3x today's (`far_above_today`) | nothing: [Absurd values](#absurd-values) |
| note `description_images_missing` | the category reads its images, this product has no sidecar | run `description_images.py <shop>`, then `run_transform.py <shop>` |
| note `description_images_stale` | the sidecar was read from other links | the same: run the stage again |
| note `description_images_failed` | the worker failed twice: an error sidecar | `description_images.py <shop> --products <id> --force` |
| note `description_images_partial` | some images not read: `failed` (5xx / network), `gone` (4xx / not an image), `refused` (a hotlink block) | nothing; `failed` ones are read again at the next run of the stage |
| note `measures_from_images` | fields stated in the images / typed text or composed, per variant count | nothing: information |
| note `weights_bound` / `weights_unbound` | the stated weights bound per variant (count per weight and way) / variants left at the heaviest (`conflict`, `unbound`) | nothing: information (the owner decides any republish) |
| note `set_parts_sum` | "N/M variants <sum> g (<picked_by>)": the variants whose set weighs its parts' sum; they leave `weights_bound` / `weights_unbound` (2026-12-10) | nothing: information |
| `CategoryDefaultsMissing` | the category has no row in `category_measures.json` | write the row yourself (the agent's since 2026-11-26: ONBOARDING.md E1): [Category defaults](#category-defaults-category_measuresjson) |

The stage's own exits (`description_images.py`): 0 done (the counts printed); 2 `stop:` the shop has no rules, or the
shop is busy (a job or another command holds its lock: wait, `job.py status`); 3 Naver's image CDN refused (403 /
429: the sidecars so far are kept, wait and run again); 4 another run of the stage holds the shop; 130 stopped by
Ctrl+C (run again to go on). Commands and files: [The description images stage](#the-description-images-stage).

A category default is the agent's (the owner, 2026-11-26): written from the probe and the pages, then refined on the
pilots of 5 and 30 from the real products' stated weights and sizes, or the reader improved where a page states
them and it missed them (ONBOARDING.md part E); each change dated in `category_measures.json` with a new
`defaults_version`. A baseline stays the owner's. A change that reaches published products:
[OWNER_RULES.md](OWNER_RULES.md) rule 1.

## The five fields

`/products/specs` `measures` holds the seller's weight and size candidates (server: `naver_shopping/measures.py`,
contract in ENDPOINTS.md). `package_measures.variant_measures(specs, load_table())` turns them into five fields per
variant: `product_weight_g` (net or unspecified, never a part's; in a set only the whole set's), `package_weight_g`
(only a weight with the package), `package_length_mm` / `package_width_mm` / `package_height_mm` (only a triple marked
as the package, longest side first). A value belongs to a variant when its binding is the product or names that
variant; values that disagree are a contradiction and are not taken. Values within 2% agree (6.35 kg and 14 lb are one
weight). A set weight stated per composition is each variant's own (6630856593: 11.5 kg on the 12-club variants, 4.7
kg on the 4-club ones). Parts' weights (club spec tables) are never added up into the set's: their sums leave out the
bag and covers. A default package weight below the seller's product weight is kept but flagged `flags:
["below_stated_product"]` (at collection; in the transform, with the row's `baselines`, that package weight becomes
the seller's product weight + the carton). A table row may carry `plausible: {field: {min, max}}`, the operator's band: a stated value
outside it is not taken (`contradiction`, `reason: implausible_for_category`) and the default fills the field; a box
is one statement, so one side out of its band refuses the other two (`box_not_whole`, 2026-11-17). A band given after
a line's collection reaches it when it is prepared again (`package_measures.current_bands`, before `current_defaults`;
2026-11-18, the chipper row's band and 7004743758's notice 962 g). Two rows have a
band since 2026-11-17 (table version 7; the agent from the data on the owner's delegation, the wedge-set
review, commit 2f2262f): 50002783 웨지, product 800-3500 g, package 1000-4000 g, box height
40-400 mm (a set of 2-6 wedges: a one-club weight or box on a set's page, 0.45 kg, 1.04 lb, 13 mm, is refused);
50002787 주니어용클럽, product 150-8000 g, package 300-10000 g (13586027489's "529 Pounds"); since 2026-11-18 (table
version 9) 50002784 치퍼, product 300-650 g (7004743758's 962 g, a shipping weight); since table version 10
(2026-11-18) product 350-600 g, package 350-5000 g, length 850-1500 mm (a head's 330 g, a parcel too small for the
club). None is made up.
Why these (2026-11-17): the 800 g low is 2 x the single club's 400 and sits in the data's gap (726-1090 g: 25
one-club readings refused, 47 sets taken; 900-2800 would refuse 13480790720's 2840 g while its twins pass); the
package low is 1000, not 1500 (1500 refuses 16 real boxes of 1110-1470 g, Yamato 2PCS, BombTech / Detroit / XINGGM
52/56/60, and the C09 and C10 paths would disagree; with 1000, 33 live prices fall, none rises); the height low is 40,
not 50 mm (real boxes of 46 mm, 13372276089, and 48 mm, 13370268119); 50002787 has no height band (real junior
single-club boxes are 12.7-20 mm: 13388597147, 13369106775, 13381488170); no length or width band (not delegated;
13163078346's 407 mm was tees, held `not_wedge_set`). A row may also carry **`baselines`** (the owner, 2026-11-10), the operator's
amounts for the parts of a set of like items in a container; all of them or no block (`check_row`):

| key | what | 50002788 (the owner, 2026-11-10) | basis |
|---|---|---|---|
| `item_g` | one item (a club) | 340 g | the median of the sellers' club tables (332 g) over the 120 sets |
| `container_g` | the container (the bag) | 3800 g | the median of the 11 bag weights sellers state (2.6-4.8 kg) |
| `carton_g` | the box and its packing | 2000 g | a Callaway Edge 10-club set: clubs 3.7 kg, boxed 6 kg |
| `longest_item_mm` | the longest item (the driver), when its length is not read | 1140 mm | the 118 stated drivers are 1105-1168 mm |
| `length_margin_mm` | the box's length over the longest item | 100 mm | the one stated box, 121 cm, against its 111 cm driver |
| `sides_mm` | the box's [width, height] without the container | 200 x 160 mm | that stated box, 20 x 16 cm |
| `sides_with_container_mm` | the same with the container | 400 x 320 mm | the caddie bags stated on 4 sets, 39-40 x 31 cm |

plus `approved_by`, `approved_at` and `basis` (where each amount comes from; the owner: approximate until the first
real shipment, low certainty). With the block a field the seller does not state is **composed from the set's
parts** and the row's flat averages are the last resort (see "The order of sources" below); a row without the
block composes nothing: a field is the seller's statement or the flat average. No amount is ever made up in
code. The table's `version` is 2 since the block.

## Category defaults (`category_measures.json`)

A missing field comes from
`category_measures.json`, the category defaults (the agent's, ONBOARDING.md E1; per leaf category: low / central / high of the five fields, who
approved it and when, the table's version), as `source: category_default`; a seller's value is never overwritten.
No row for the category: `CategoryDefaultsMissing`, the run stops: the agent writes the row from the probe and the
pages (ONBOARDING.md E1; never a number without a source) and reviews it on the pilots. Every row carries `reliability`; today one level, `estimated_average` (the weakest: an average of estimates,
not measured); the price rule's coefficient goes by the lowest `confidence` of the box's three sides, not by this (see PRICE.md, The price).

**A parcel ships in a box** (the owner, 2026-11-28: ShopNShip "отправляет в коробке"). ShopNShip repacks by
minimising the height and trimming the arriving box, uses a box or a polybag only when it consolidates several
orders, and takes no packing instructions from the customer (read 2026-11-28:
https://shopnship.co.kr/en/service/method.php, https://shopnship.co.kr/en/help/faq.php?cate=3; it publishes no box
sizes and no box weight; repacking $3, vacuum packing $5 a package, removal $1 an item:
https://shopnship.co.kr/en/service/pricing.php). FedEx bills the volume at the divisor 5000 per kg
(https://www.fedex.com/en-vn/customer-support/faq/invoices-and-payments/fees-and-charges/calculate-dimensional-weight.html).
So a soft item's default box is the item as folded plus about 1 cm of wall on each side, and 150 g of carton on the
package weight, never a mailer; a structured bag's (a Boston bag, a stand bag) is its own body plus the walls. A row
whose `basis` says "folded" is checked by `test_package_measures.test_no_soft_row_prices_a_mailer`: each central box,
its kinds' too, at least 5 cm high and at least 0.5 kg by volume. Table version 28 boxed every garment row; the
numbers are estimates, to restamp from the first apparel invoices. A stated package weight on a folded-garment row
is taken up to the heaviest box the row prices, its insulated kind's high (1350 g, `plausible` since table version
30, `test_description_measures.test_a_garment_rows_band_holds_its_heaviest_box`): above it the weight is another
product's, as a cross-sold golf-ball box's "1.4kg" (13762280030).

50002788 풀세트 is filled (owner, 2026-11-05):
the median (central) and about the 10th / 90th percentile (low / high) of the naver-harvester's AI estimates on the
55 fairwardgolf sets in Shopify, sets with and without a bag together (none of their values was seller-stated).
50002787 주니어용클럽 (owner, 2026-11-11) holds single clubs and sets, so its row has **two defaults**: the row's
own fields are a junior set's (105 x 28 x 25 cm, 4.5 kg central) and its `kinds` entry `single_club` a single
club's (90 x 12 x 10 cm, 1 kg). `default_kind()` takes the kind per variant: a club word (퍼터, 드라이버, 아이언, ...)
in the title and the variant's words with no set word (세트, N종, N개, 가방, 구성, ...), or 단품 in the variant's
own words, or a variant that names one club when the title has no strong set word (풀세트, N종, N개, 구성, a bag); a
set word otherwise keeps the set's box, the larger one. The title and the variant are read apart ("...클럽" +
"6~8세" is no count). Such a default carries `kind`. The table's `version` is 3 since that row. A kept run is never
rewritten, so the transform takes each default as today's table gives it (`current_defaults`): a changed row
reaches the product when it is prepared again; a default already today's stays as collected.
50002670 아이언 (owner, 2026-11-14), sold as women's iron sets: a set of 5-8 irons in a carton, no bag (100 x 25 x
12 cm, 3.5 kg central), and a `single_club` kind (98 x 11 x 8 cm, 1 kg) for an iron sold alone (단품 with no set word
or count); singles are left out by the title screen, so the kind is for one that slips through. Version 5 since.
50002783 웨지 (owner, 2026-11-15), sold as wedge sets: a set of 2-3 wedges in a carton, no bag (98 x 20 x 10 cm,
2.2 kg central), and a `single_club` kind (96 x 11 x 8 cm, 1 kg) for a variant that sells one wedge of a set-or-single
listing (단품, 개별, 싱글, 낱개 in the variant) or 단품 in a title with no set word; single-wedge titles are left out by
the title screen. Version 6 since. Version 7 (2026-11-17, the agent from the data on the owner's delegation,
the wedge-set review C16, commit 2f2262f): the count kinds `two_wedges` (98 x 15 x 10 cm, 1.7 kg, wedges 920 g: the variable box, -$30 to
-$40 a variant at level 1) and `four_plus` (the base box, 2.65 kg, wedges 1840 g: no price change), after
`single_club`. The base 3-wedge row was kept on purpose (C16-a): the measured Amazon boxes (median 99 x 11.5 x 6.3 cm,
p90 107 x 17.8 x 10.2, at most 3.86 kg, Kirkland) are imports' only, no Korean seller's, and lowering it would cut
about 364 live prices. Rejected: two_wedges at Yamato's 99 x 11.4 x 5.3 (one box; a level-1 default covers the p90),
98 x 17 x 10 (-$10, a 3-wedge width), four_plus at 102 x 22 x 12 (+$50; both measured 4-wedge boxes fit the base), a
general "package = stated product + carton" (C16-d: it moves every category; the owner's 2026-11-05 flag
`below_stated_product` stands); Hireko's 122.6 cm box is an outlier (it would cross FedEx's 121 cm length line). A count kind carries `lofts` [min, max]: the variant's own count (2개 / 2종 / 2P / 2pcs / 2피스 / 2자루 /
2본; 4-6 for four_plus) or that many distinct lofts in its value ("56 60 Degree Tarnish", not a range "52-56", not
"52개"), else the title's count when the listing has one variant or every variant names as many lofts; never the
title's own list of lofts, never with a larger count, 단품 / 개별 / 싱글 / 낱개 or a bag anywhere. In doubt the base
3-wedge box. A variant value Naver cut at 25 characters ("Black Titanium Layer-50/5") counts as one loft: base box.
A loft counts when it carries 도 / ° / degree or stands in a run of lofts ("52/56/60", "52Y 56Y"): a lone bare number
is a shaft's weight or flex ("50도 / Diamana 60 S" is one loft); 세트 after a loft is no age ("왼손 52 56 60 세트" is
three) and a model code's dash no range ("LH01-52 56 60 Degree" is three) (the W8 review, 2026-11-17).
Known limit: a listing whose title states a count ("웨지세트(4종)") and whose variants each name one loft ("50도",
"52도", ...) gives every variant the title's count (the review's decision C16, word for word), though a variant may sell one
wedge; seen on 394381329 (held, no live effect).
The row's `compose_by_count` block (C17, 2026-11-17): a set's `product_weight_g` the seller does not state, from its
clubs' labelled weights, see [The clubs' weights of a wedge set](#the-clubs-weights-of-a-wedge-set).
50002816 레인코트 (golf rainwear, 2026-11-24, reviewed 2026-11-25, boxed 2026-11-28): one rain coat in a 31 x 26 x
6 cm box, 600 g, a kind `suit` (a jacket with its trousers: 상하 / 세트 / 레인슈트 / 레인수트 / 투피스 / 우의바지 /
비옷바지, 33 x 27 x 10 cm, 1000 g) and a kind `light` (a poncho, cape or rain skirt: 판초 / 케이프 / 스커트 / 치마 /
앞치마 / 망토, 26 x 21 x 5 cm, 430 g), the suit read first. Sellers type 레인슈트 and 세트 as search keywords on things that are no suit (the owner,
2026-11-25, "Все рекомендации"), so: a 세트 after 선물 (a gift set), a bag (웨이스트백) or 파우치 is no suit word; the
suit's `unless`, read on the title and on the variant apart, refuses the suit where the text names one coat, poncho,
cape or cloak (코트 / 판초 / 케이프 / 망토) and no second garment (상하 / 상의 / 하의 / 세트 / 셋트 / 투피스 / 바지 /
팬츠 / 스커트 / 치마 / "+"), and where the suit is deselected ("레인슈트 미선택+비치마", "상의 선택안함"); a variant
whose own words name the two garments ("상하세트", "레인슈트(상하)", "판초+바지 세트": the suit's `always`) is the suit
whatever its title names, so a coat's or a poncho's title never moves a suit variant. Then the light
kind or the row's coat: the rain skirt 9595746260 "골프선물세트" and the cape 10603405721 "골프레인슈트 ... 판초우의
케이프" light, the long coat 13415919469 "레인슈트 레인코트" and the coat with a waist bag 11428436186 "웨이스트백 세트"
the row's, 10608961987's skirt-only variant light (its "레인슈트+비치마" stay suit), 8785829126's "2.우비 레인코트"
variants the row's (its "1.우비 상하의세트" stay suit). A real suit, a suit + skirt and a two-piece of a poncho and a
skirt (12182231084 "판초우의 비치마 투피스 세트", 10436091287) stay suit. Table version 20, the row's
`defaults_version` 19 (no number moved).
50002793 항공커버 (golf travel covers, the agent's, 2026-11-28): a soft cover folded in a 38 x 28 x 8 cm box, 850 g
(the pilot of 5), and two kinds read in this order. `wheeled_padded`, Bag Boy's T-series (백보이 / 백 보이 / Bag Boy
as a word, not "캐디백 보이" nor "잘보이는", and after it a T model code, no letter or digit on either side: T500
6255992132 rolls on wheels its title never names), a padded cover's 56 x 46 x 24 cm, 4 kg
(Ram FX, MacGregor). `wheeled` (바퀴 / 휠 / wheel / 롤러 / 롤링 / 이동식, not beside 호환), restamped on the pilot of 30
from the Korean wheeled covers' own weights, PISTOP 6476278408 1,280 g and Cutter & Buck 7820920688 1.5 kg, both on a
35 x 20-21 cm wheel base: 40 x 25 x 25 cm, 1.8 kg (5.0 kg by volume, was 12.36: W24,000 $319 -> $189, W49,900 $349 ->
$229; Bag Boy T500 W159,200 $329 on the soft box -> $499). Neither the description nor the spec row 형태 is read for a
kind: soft covers name the bag's wheels (11146858238 "바퀴백&일반캐디백&스탠드백", "항공커버에 바퀴와 손잡이가 달려
있지 않습니다") and tick 바퀴형커버 among several 형태 values (11178849743), and the T500's 형태 is 소프트커버. Table
version 27, the row's `defaults_version` 27 (the soft numbers did not move: a soft default stays as collected).
50002790 보스턴백 (golf Boston bags with a shoe compartment, the agent's, 2026-11-29): one semi-rigid bag (a stiff base
and the shoe tier, not folded flat) in a carton trimmed to it, 52 x 32 x 27 cm, 1.7 kg (the bag 1.2 kg; was 50 x 30 x 22 before the pilot of 5,
where four stated bodies boxed at 47-53 x 29-34 x 26-32 cm); its `own_box` block (the body + 3 cm in length + 2 cm a
side, the bag + 500 g of carton; long 35-75 cm, sides 15-45 cm, a bag 0.4-3.5 kg) composes the box from a stated
body; no kinds
(wheeled bags are left out by the title screen). Its own weight is read as an `OWN_ITEM` (400-3500 g), its
`OTHER_ITEMS` a caddie, stand or half bag, a travel cover, a pouch, never 보스턴, 더플, 토트 or a shoe word (the bag's own
shoe compartment and shoe bag). Table version 32, the row's `defaults_version` 32; to review again on the pilot of 30.
50002814 거리측정기 (golf laser rangefinders, the agent's, 2026-11-29): one device in its retail box with a case or
pouch, 18 x 13 x 8 cm, 450 g (the device about 170 g: mini units 72-99 g, pro units 200-300 g); no kinds (GPS devices
are left out by the title screen). Its own weight is read as an `OWN_ITEM` (40-600 g), its `OTHER_ITEMS` the gifts
beside it (golf balls, a tote, a GPS watch), never its case, pouch or cell. Table version 33, the row's
`defaults_version` 33; to review on the pilots of 5 and 30.
50002819 헤드커버 (character and novelty golf head covers, the agent's on the owner's delegation, 2026-12-01; LOW
confidence, no page read: a captcha stopped the probe): one plush or knit driver cover in a box trimmed to it, 27 x 18
x 10 cm, 350 g (the cover about 180 g; 0.97 kg by volume, the 1 kg step: 28 cm would bill 1.5 kg); `unit` set (a
"10p" / "9개 세트" counts the covers of one set, never packs; a 1+1 ships two boxes); kinds `iron_set` (9-12 iron
covers, 28 x 20 x 10 cm, 500 g; read first) and `set` (2-4 covers, 3종 / 세트, 35 x 25 x 14 cm, 900 g; a variant naming
one club and no set keeps one cover). No `OWN_ITEM`: a cover's own weight is rarely stated; to decide on the pilot of
5's pages. Table version 34, the row's `defaults_version` 34. 2026-12-02 (the pilot of 5's pages): a driver cover is
32 x 15.5 cm (Collys 13268697570's size table), so the default box is 33 x 16 x 9 cm, 350 g (0.95 kg by volume, still
the 1 kg step), and kind `small_cover` (a wood, hybrid or putter cover with no driver word: 21 x 11.5, 19 x 12, 24 x 13
cm stated) 25 x 15 x 9 cm, 250 g; table and row 35. The size tables of the images (가로 / 세로 per club) are not read
yet. 2026-12-02 (the pilot of 30): `iron_set` never takes a single cover (낱개 / 단품 / 1개 / 1pcs: a 3,500 KRW wedge
cover, 5892317060, billed 1.5 kg); `small_cover` takes a single iron or wedge cover too, and a variant naming only a
wood, hybrid or putter cover of a driver listing (`alone`); kind `plush` (인형 / 봉제 / 플러시 / plush, read last, so a
plush wood cover keeps the small box): a plush driver cover 30 x 22 x 15 cm, 450 g (the 2 kg step; 6242738961 states 26
x 20 x 20 cm); table and row 36. 2026-12-03 (the pilot of 100's review): a character driver cover is mostly plush (16
of the 100 drafts were plush in the 33 x 16 x 9 box, under-billed a weight step; of the leaf's 54 drafts in that box
36 name no material anywhere): the row's own box is now the plush one, 30 x 22 x 15 cm, 450 g (in doubt the larger
box, the owner 2026-11-11), and kind `flat_driver` (니트 / 뜨개 / 가죽 / 레더 / 네오프렌 / PU / knit / leather / crochet,
read last) keeps 33 x 16 x 9 cm, 350 g; `iron_set` reads "아이언 헤드 커버" (9091200933) and leaves a putter cover
option out (6906100667); `set` takes a variant counting its covers, "3개(드라이버1개 우드2개)" (`always`, 5241231919);
`small_cover` takes 블레이드 / 말렛 / 페어웨이 (12053413295, 12492137772, 13821470584); table and row 37.
Product sizes (not the package: kind product or unknown) are kept apart, optional.

**`own_box`** (2026-11-27, the stand bags' pilot of 30; `description_measures.own_box`, checked by `check_row`, never
beside `baselines`): an item that is its own container, one stand bag. On the pilot 34 of 35 bags kept the default box
and 15 the default weight though the pages state them. With the block, in this order after a stated box:

| key | what | 50002791 (the agent's) |
|---|---|---|
| `carton_g` | the carton and filling: the package weight is the item's weight + it (`_boxed`) | 1000 g |
| `length_margin_mm`, `side_margin_mm` | the box over the item's stated body: length, each other side | 50, 20 mm |
| `long_mm`, `side_mm` | which size is the body: its longest side, its other two (the height with the hood up, 123-129 cm, a bag laid flat, "87 x 15.5 x 35cm", a Boston bag's 48 cm: none of them; a 7.5 in top bag is 19 cm deep) | 800-1000, 180-450 mm (the side 200 until the review of 100, 2026-11-27) |
| `weight_g` | the band of the item's weight the reader takes in more places (`read_rows(own_g=...)`) | 800-4500 g |

The reader then also takes the bag's weight written as "-무게3.7kg", "•무게:2kg", "다양한 포켓 구성 / 무게 / 1.4 kg", "중량 /
2220g", "약 2.6kg (스트랩 무게 포함)", "Weight (kg) | 2.8kg", one weight on a size row ("크기 / 9.0인치/2.5kg/6구") or under
a 중량 head, and the body in W / H / D cells ("H : 88cm W : 24cm D : 36cm"); never a bare headline ("2.3kg 초경량"),
a row of the category's other-item words (`description_measures.OTHER_ITEMS`, for 50002791 보스턴, 파우치, 더플,
하프백 ... on it or 3 rows above, on every weight path, the core's "무게 / 1.2kg" too, and for the sizes:
`_names_other`; 5564175351's cross-sold half bag "무게:1.02kg" under "골프 스탠딩 하프백", the review of 2026-11-28)
or two body sizes 30 mm apart (two models). The
pilot: weights read 20 -> 31 of 35, boxes 1 -> 7; prices moved on 5 (Inparo SD-280K, 42 x 28 x 90 cm: $549 -> $729).

The review of 100 (2026-11-27) added: "패킹사이즈 / 40cm x 29cm x 99cm" is the carton (a stated box, not the body:
9145583325); a unit or an axis after each number of a size ("15.00인치 x 16.00인치 x 34.00인치", '37" H x 9.5" W x 13"
D', "24.5(가로) x 86(세로) x 19(폭) (cm)"; a general reading of sizes, used by `own_box` only); centimetres marked mm
("7.5인치 (29 x 90 x 19mm)") read as cm when only that is a body; with the block, a typed label line joined to its
value line ("무게" over "6.5파운드", as with LONG_UNITS), pounds after the label ("- 무게: 5.35파운드"), a particle
after the label ("무게는 2 KG 입니다.", "무게가 2kg(4.5파운드)", never "무게가 1kg 가벼워진"), the kg after its own
pound value ("*5.5lbs,약 2.49kg", within 10 %) and one kg as a cell of a spec line of the bag's words
("5분할/7포켓/2.8kg"; not the headline "2.3Kg 경량14구 넉넉한 수납"). On the 50002791 products collected so far:
9 bags gain a weight none was read for (the others keep theirs), 6 boxes change (5 new, 9145583325 now its stated
carton). Weights per variant: bound since 2026-11-27 (below; until then one bag's weight for the listing).

**Stated weights bound to the variants** (2026-11-27, Lightweight Stand Bags; `description_measures.bind_weights`,
called by the transform's `_bound_weights`). Without a profile `guess` took the heaviest stated weight for every
variant: Titleist 7115158598 gave its six Players 5 bags (typed "무게 - 1.95KG") the Sport bag's 2.6 kg. Now, with no
profile, two variants or more and two stated product weights more than 2 % apart inside the field's band, each
variant takes the weight whose own words name it (the band is the category row's own `plausible` block: a category
without one, apparel, binds nothing, so a model's "Weight : 52kg" opens nothing):

| `bound.by` | the words | confidence | case |
|---|---|---|---|
| `option_value` | in a piece category (`sizes=True`, never golf), an axis whose every value is a weight the page states ("100g" / "200g"): each variant its own value's weight, before any label (2026-12-10, the Sculptural 100 review: Ein.D 7630803789's caption "LEMON LAVENDER" had bound its 100 g lavenders to 200) | 4 | Ein.D 7630803789, 7637756360 |
| `same_row` | a row of two weights, each value's segment (the bracket after it, else the text before it; the text after it when only the row's tail names words, "무게 / 2.5kg 블랙 / 2.3kg 화이트"; both named: one fact, the heaviest) | 4 | Vessel 13454840028 "무게 / 약 3.8kg (DXR Black 약 3.4kg)"; YONEX 12952984359 "(J135)1.8kg, / ,(j120)1.7kg" |
| `label_above` | the rows above it in its image, at most 8, never past the image's previous weight row nor above a spec header (상세스펙, 제품정보, Product Info) | 4 | PGM 10647003177 "컬러:블랙그레이" ... "중량:3.12kg"; Kolon 6817963449 |
| `typed_label` | the same in the typed text | 4 | Titleist 7115158598 |
| `image_heading` | the image's first 5 rows, when no weight row comes before it there | 3 | PXG 7223000254 "3.페어웨이 카모 / 캐리 스탠드백" |
| `row_default` | the unlabelled value of a row that labels its other value | 4 | Vessel's other 14 colours 3.8 kg |
| `title_model` | the weight left names two words of the title | 4 | Nike 10121431552 블랙 / 카키 2.01 kg ("나이키골프스포츠 라이트") |
| `two_models` | an axis of two values, one bound, the other left | 3 | Titleist's Sport bag 2.6 kg, Keiro 11012444977's 14분할 2.4 kg |
| `size_order` | when no words bind: one row listing as many weights as an axis has size words (Small / Medium / Tall, 소 / 중 / 대, S / M / L), the k-th lightest to the k-th smallest; a value of no size (세트) binds none (2026-12-12, the Tapers pilot of 30) | 3 | Vermeer 8581270654 "Weight / 348 /579 /733 g"; 2343650519 "WEIGHT : 350g /550g" |

A value names the words by its model code (J135, CB-137), its text (Hangul of 2+ letters; Latin of 3+ on word bounds:
"BL" in "fashionable" is not CB-947 BL, WinWin 5941086854), all its words, or, all-Hangul in Latin text, by its
consonants (4 or more: 멀티 아이콘 카모 in "WINWIN MULTI ICON CAMO", 고파이트 네온 in "GO FIGHT! NEON"; 10046033303). A text
match inside a longer named value is dropped (Black inside DXR_Black); the variants named are cut to the values of
another axis every named value occurs with (Keiro's "네이비 / 블랙 / 그레이" is the 7분할 bag's list). A comma list of
values in a label of many rows ("type(앉은곰, 누운곰, 빙하(...))" above "앉은곰 / 가로 ... / 중량 : 약 35g") names none:
the label's other rows name the weight's (Allure Room 5939619006, 2026-12-10; a list of one value a row stays). A
candle grid of designs side by side ("001소냥-1호 / 002소냥-2호 / 003소냥-3호" over "중량:±23g / 중량:±32g / 중량:±32g",
Lemier 12172498315, 12172901116, 12172930680; 2026-12-10) binds each weight `same_row` by its column's cells; a whole
bracket in the text names that value only ("014뚱냥(M)" not 뚱냥(L)), and in a column a name one Hangul syllable off
(OCR "털찍냥") binds the one value of 3+ syllables no other column names. Never bound: a
weight naming every variant or none; a variant named by two weights (`conflict`) or by none keeps today's heaviest,
and the note `weights_unbound` says how many (5941086854 and PXG Woven 13204844211: none). The field carries `bound`
{`by`, `label`, `weights`: every stated weight}; `how` "stated weight, bound to the variant"; the note `weights_bound`
counts the variants per weight and way. On the shop's 5029 lines 10 listings change (9 stand bags, 1 junior set);
each change moves the package weight (+ the 1 kg carton) and so the price.

**`pair_of`** (2026-11-27, golf shoes 50001740, the review of 223 live shoes; `description_measures.pair_weight`,
checked by `check_pair_of`, called by the transform's `_pair_of`): an item sold as a pair. 61 of the 223 shoes state a
weight, none a box, and 54 of the 61 state one shoe; the server had bound one shoe's weight to the reference size's
variant as the pair's (New Balance 13651508341 "● 무게 : 470g (27.5cm 외발)" on its 275 variant alone, Descente
12153299165 "실측(240) ... 중량292g" on its three 240 variants: 7 products, 9 variants). With the block:

| key | what | 50001740 (the agent's) |
|---|---|---|
| `item` | the item a pair is of | shoe |
| `carton_g` | the shoe box and filling: the package weight is the pair + it (`_boxed`) | 500 g (the row's 1300 g less its 800 g pair) |
| `one_g` | a stated value with no word in this band is one item: x2 | 200-500 g |
| `pair_g` | a stated value with no word in this band is the pair; between `one_g` and it (500-600 g) nothing is read | 600-1100 g |

Read for the whole product (every variant; the reference size, "25.5cm", "260기준", is never a variant's: sizes differ
by about 10 %, under any price step), the heaviest pair of the labelled grams of the images (at NUMBER_CONF), the
typed text and the server's own weight rows (the notice's "중량: 255mm / 약425g (1pcs)"): the label then the grams
("무게 : 약 425g(한쪽발 25.5cm)", "25.5cm 기준 중량 : 약 430g", "무게 | WEIGHT | 260기준/396(g)", "중량(한쪽발) / 약
420g", "치수 / 220~250mm/중량약220g"), a header over its values ("소재 / 제품무게(260기준) / 제조사" over "... / 738 g /
..."), the values over their header (PAYNTR "280g / 35mm / 95mm" over "한쪽당무게 / 굽높이 / 발볼넓이"), a label line
over its value line ("【중량】" / "약 385g (한쪽, 25.5cm 기준)"). A one-shoe word (한쪽, 한쪽발, 한쪽당, 1쪽, 외발, 편측,
편족, 한짝, 한 발, 단일화, 1pcs) gives x2 inside `one_g`, a pair word (켤레, OCR 한컬레 / 한결레) the value inside
`pair_g`. Never: a range wider than 15 % (a narrower one: its middle), an upper bound ("약 300g 이하", 12415931375), a
band or comparison ("500g대인 보통 골프화와 비교했을 때"), insoles ("일반 깔창 약 21g", 8752851422), a shoe bag or socks,
a cross-sell block or a review, an unlabelled value (a rangefinder ad's "125g", 6520680652; a scale photo's "775"), a
comparison chart (대비, 기존 모델, 타사, 경쟁: "WEIGHT" over "기존 모델 450g" / "신모델 330g" gives nothing). An
approximation's words keep the row (9172681706, the notice's "중량: 800g 내외"; 오차, "차이가 있을", "다를 수"): the core's
skip drops such a row, the shoe reader does not. Limits: grams only, three digits or a pair's four ("1020g", "1,020g");
a kg weight ("0.85kg") is not read, and the variant keeps the default (no collected shoe states one). The block is
checked when the transform loads the table (`transform.check_pair_row`: whole, never beside `baselines` or `own_box`).
The server's product weight of a variant goes back to the default (`compared`, `rejected: one_shoe_on_a_size`)
whether or not a pair is read; its stated box or packed weight stays. Confidence 5: typed with its word; 4: an
image's, or by the value alone; the package 3 (`composed`, "product weight + carton"). The default row (800 / 1300
g, 34 x 23 x 13 cm) is kept: the pairs' median is men's 816 g, women's 653 g, and only the box moves a price (any
package up to 2.5 kg bills at the default box's 2.5 kg step). On the shop's 399 collected shoes 81 read a pair (10608981549
850 g, package 1350 g; 13651508341 940 g for every size; 4873054855 738 g as a pair; 2533527296 440 g); 8752851422
and 6520680652 keep the default. Table version 23, the row's `defaults_version` 21 (no number moved). The box
2026-11-27 (the owner had none to measure: "find the usual one online"): six retail package sizes of men's BOA
spikeless shoes, median 37 x 23 x 14 cm (was 34 x 23 x 13); its volumetric 2.38 kg bills at the same 2.5 kg step, so
no price moves. Table version 24, `defaults_version` 24 (the row's basis lists the six).

## Confidence

Every field carries `confidence`, **1 to 5** (the owner, 2026-11-10):

| level | meaning |
|---|---|
| 5 | the seller states this field itself in typed text and says what it is: a net weight, a weight with the package, the box's sides (the server path); a typed box or packed weight in the description |
| 4 | the seller states it, a weaker reading: read from an image, or its kind left open (a plain 중량 11.5kg: with the box or not), or bound to the variant by club count or by the words naming it (`bound`), or a per-piece weight times the count |
| 3 | worked out wholly from the seller's own figures for this product, plus the operator's carton / margin: the clubs' exact sum with the bag absent or its weight stated (the count and the bag's state from the listing or the typed text); the length from the driver read; a package weight on such a product weight; a stated weight bound to the variant by its image's heading or as the other of two models (`bound.by` image_heading, two_models) |
| 2 | composed with a baseline or a weak part: the count x the median, a baseline club / bag / longest club, the baseline box sides, the bag's state known only from an image's sentence or a closed list of clubs, the count read from the images or taken from the clubs' table alone; the bag assumed (`flags: ["container_assumed"]`: the clubs are known and nothing says whether the bag ships, so the baseline bag, the heavy side; the owner 2026-11-11) |
| 1 | the flat category default: the composition is unknown |

Of candidates that agree, the most certain is taken.
Records written before 2026-11-10 carry the older 1-3 scale: [History](#history).

## The description images stage

Optional, the owner 2026-11-07.

The images are most of a description (golf sets: ~12x the page's text) and state what the page does not: a box,
a product's weight and size, or, for sets, each part's. The stage reads them; the transform takes from that text
what the seller states of the five fields and, for a set, composes the rest from its parts ("The order of
sources" below; until 2026-11-10 the larger of the guess and today's value won). The same reader also gets
the lines of the seller's typed description (`details.description.text`, 2026-11-10) as one more block of rows:
no OCR doubt, table cells joined by " | " ("패키지 무게 : 10.8kg", "클럽 무게(g) | R: 294 / S: 297 | ... | 528"). A
value read there says so in its evidence (`from: description_text`; `source` stays `description_image`: renaming it
`description_text` was rejected 2026-11-17, the wedge-set review C18, as the metafield of 70 published products would
drift). It is
read with the images or not at all (no sidecar, or a stale one: neither is read).

The operator's (or an agent's) order of commands, after each collection:

```sh
.venv/bin/python scripts/example_99_full_details.py                  # 1. collect (server running)
.venv/bin/python scripts/keep_run.py scripts/output/full-50002788    # 2. keep the run
.venv/bin/python scripts/description_images.py fairwardgolf          # 3. read the description images (network)
.venv/bin/python scripts/run_transform.py fairwardgolf               # 4. prepare (offline)
```

Step 3 is not part of the collection on purpose: it is slow (~20 s a product, ~3.5 h per 1000), needs only the
image hosts (no server, no Chrome) and can be run, stopped and resumed on its own. It reads only the categories
whose shop rules set `description_images` (transform_shops; off by default, on for all five fairwardgolf categories:
50002788, 50002787, 50002670, 50002783, 50002784). Skipped, the
transform still runs: the products get the note `description_images_missing` and today's values.
`--products <id> ...` reads some products only, `--force` reads again.

### What it fetches

Each kept product's `details.description.images`, in order: seller banners out (by name, link,
spacer, 1x1 pixel: description_clean.clean_images), animated GIFs out (a one-frame GIF is read: 9942710033's whole
description is one), images smaller than 60 px out (`tiny`: counters,
icons), a link repeated in one body once. Hosts: Naver's image CDN and any public HTTPS host the seller links (the
owner, 2026-11-07; never http, an IP, localhost, or a name that resolves to a private / local address; AGENTS.md
rule 3). On 50 golf sets 8 products have 35 such images
(igearmall / esmplus pages with the product copy and the clubs' spec tables, percenty shop-policy pages, rakuten /
mercari photos): checked by eye, they are the description, with the same boilerplate and photos as Naver-hosted
ones. A SmartEditor link is fetched without `?type` (the original). naver_images fetch rules: HTTPS, no
redirects, MAX_BYTES, image types only, one request a second; a 403 / 429 from Naver's CDN stops the stage (the
sidecars so far are kept); from a seller's host it fails that image only (`refused`, not retried: hotlink blocks).

### Memory and failures

Each product is read in a fresh worker process (one at a time, synchronous,
`read_isolated`); the OCR engine and the image bytes die with it, so a long run never accumulates RapidOCR's memory
(live: the worker up to ~2.1 GB, the run ~50 MB). A worker that crashes, is killed (memory) or outlives
PRODUCT_TIMEOUT (900 s) is that product's error: one more try, then an error sidecar (note
`description_images_failed`; `--force` reads it again); the run goes on. Ctrl+C stops cleanly (exit 130). One run
per shop at a time (a lock; a second run stops with exit 4). A script that calls `description_images.run()` keeps its
work under `if __name__ == "__main__":`: the spawned worker imports the calling script again (example_15 hung once
without it, its worker collecting a second product). A worker that died with exit -11 (SIGSEGV) on every try was a Pillow 13 array taken on a crop of a tall image (2026-11-19, 12814122019's 1000 x 10295 PNG): `description_ocr.Engine` copies each slice before the array; the rows of products read before are the same.

### Files

Per shop, under `scripts/output/shops/<shop>/description_images/`:

```
<product id>.json            the sidecar: the rows as read per image and slice, skipped links with their rule,
                             each image's host (naver / seller), the engine and its settings
cache/<product id>/<sha>.bin the downloaded bytes of that product: `--prune-cache [--products ...]` deletes them
                             (the sidecars stay; a --force run fetches again)
```

The cache holds ~6 MB a product (~6 GB per 1000, 2026-11-07): prune it once the sidecars are good (whether to keep
it by default is still open with the owner).

### When a product is read again

A product is read again when its links or the engine (rapidocr, onnxruntime, params) changed, or when an image
failed last time with a 5xx / network error (`failed`); a 4xx or a non-image (`gone`, e.g. an expired proxy-smartstore
token) and a seller's hotlink block (`refused`) are not retried; the transform notes them (`description_images_partial`).
Naver first (the owner, 2026-11-07): a body Naver cut into snap tiles is read from the tiles; the seller's own `<img>`
sources in its HTML (7583123963: 45 instead of 113) are fetched only when a tile does not read, and used when every
source reads (a seller's host can be 5x slower: 13369469193 266 s vs 54 s; its proxy-smartstore links expire; the
tiles also carry the store's banners, which the text rules cut). To fetch less, an image another product of the store
already read is reused from its
sidecar (`reused`), equal slices in one product are read once (dHash), and a first SmartEditor image lower than
400 px (the store's header strip) is skipped (`first_header`).
Not done on purpose: a per-slice "has text" detector (it costs more than the OCR it saves) and a height rule
before the download (set contents sit on small cards: >= 1000 px loses 49 of the 330 useful slices). The download,
not the OCR, sets the time (~13 s against ~7 s a product). A store's first product costs the most (~10 requests,
6.6 MB); later ones reuse its banners. Run step 3 soon after step 2: proxy-smartstore links seemed to expire within
about a day (2026-11-07, not re-checked), and an expired one is `gone`, not retried. Not checked yet: a batch well
over 20 products for the worker's memory and time per product.

## Reading the description: the guess

The guess (`description_measures.py`, offline, in the transform) has two layers:

* the **core**, for every category: what a seller writes of the product itself: a packed weight / box (박스 / 포장 /
  택배 / 패키지; on a row that states the product's size too, the triple after the box word, else the last before it:
  "제품 규격 / 98 x 67 x 36mm / 박스규격 / 150 x 97 x 59mm" gave Biseek 7073215624 the device's 98 x 67 x 36 mm as its
  package, 2026-11-30, `_packed_triple`; the one such row of the shop's sidecars), a set / product weight (세트 / 본품 / 제품 / 상품 무게; a row labelled 무게 / 중량 / weight with kg,
  even when OCR split the label: "무 / 0.6kg"), a product size triple (크기 / 사이즈 / 규격 / size, or with a unit:
  "W53 x D38 x H62.5 cm"; read as a fact and, since 2026-11-10, no field's: a product is not its box). Since
  2026-11-17: in a category of `description_measures.LONG_UNITS` (50002783, whose row has a band) also kilograms,
  pounds and 파운드 ("- Package Weight : 1.45 Kilograms", "Item Weight: 3.2 Pounds"; not "0.454 Kilograms"); and a
  typed label line with its value alone on the next line is one row ("포장 박스 크기" / "38 x 4.5 x 4 inches"), except
  Item Weight / 품목 무게 (often one club's weight on a set's page). Since 2026-11-28 (Golf Travel Covers, the
  pilot of 30: 9 of 30 covers kept the default weight the page states) the split label may be spaced too ("무 게
  약1kg", 13156779017), and in a category of `description_measures.OWN_ITEM` (50002793, its band the row's plausible
  product weight, 300-6000 g; 50002790, 400-3500 g, 2026-11-29; the transform passes it as `read_rows(own_item_g=...)`) the item's own weight is read
  in grams too: "무게:약624g", "중량 / 640g", "무 / 게 / 775g", a later cell "... / 중량:403g", a label row over its
  value alone ("항공커버 중량" / "910g (±0.3g)"), a value alone up to 3 rows under a spec header ("Details" ...
  "0.6kg"), a weight right after a size triple ("가로50×세로129×폭25cm/870g"), "초경량(520g)"; never a fabric weight
  (g/㎡), a difference or comparison, a label inside a word (무게감, 가벼운중량), nor a row naming another item
  or under one of the 3 rows above that names it (`OTHER_ITEMS["50002793"]`, passed as `read_rows(other_item=...)`,
  2026-11-28: "보스턴백 / 무게 / 1.2kg", "보스턴백" over "무게 / 1.2kg", "무게 / 1.2kg (보스턴백)", "보스턴백" /
  "Details" / "•55.9cm(W)" / "0.6kg", "보스턴백 사양" / "중량" / "800g"; one window, `_names_other`, for the core's kg
  row, the gram forms and the sizes alike; no 파우치 in it, the cover's own pouch; every own_box and OWN_ITEM
  category has an OTHER_ITEMS entry, None for no guard: a category not listed reads as before). Elsewhere a
  labelled gram is often a part's or one of a set's (a junior set's club, a glove, a chipper's flexes): 85 other products of the
  shop would read one, so no other category reads it. The folded size (접었을 때) is a fact, no field's. Live check
  2026-11-07 on other categories: a camping chair (625 x 530 x 380 mm), a kettle (0.6 kg, 170 x 170 x 100 mm); a
  kettle and desks whose images give sizes only as photo callouts: nothing;
* a **parts profile**, only where the category is sold as a set of like items in a container. Profiles are data
  (description_measures `Profile`: the items' weight / length ranges and labels, part labels that are never an item,
  the container's words and ranges, accessory words, count words, a count row, the 상품정보 row that names the
  container and its "no" values, plausible bands; since 2026-11-10 also what the shared items code held for golf:
  the spread of a set's weights, the rows under a table's header, a part maker's table, the things sold for the
  container), mapped by the **Naver leaf category id** in `CATEGORY_PROFILES`:

  | Naver category | profile | items / container |
  |---|---|---|
  | 50002788 골프클럽 > 풀세트 | `GOLF_SET` | clubs (their weight and length tables, see The clubs; 샤프트 / 헤드 / 그립 are parts) / the bag (weight, height, mouth, sides) |

  A category with no profile gets the core only. Add a profile only when the core cannot read a category's images
  (its own tables of parts); a new category is otherwise just its shop rule's `description_images` switch.

Never read in either layer: a shop rule, customs, a person, a price, a disclaimer, anything after a cross-sell
heading to the end of the image. The heading is "함께 / 같이 구매하면 ...", "추천 상품" or "관련 상품" (2026-11-10): the
returns text "다른 상품으로 교환하는 경우" and "원하시는퍼터를함께구매하시어 ..." are sentences, and on a description
that is one tall image they cut the whole spec away (3 of 120 sets lost their tables, 12606747315 at row 19 of 311).
With a profile, a row is the container's when the nearest row that names one, on it or up to 10 rows above, names
the container; when that row names an **accessory** (the profile's word list: a Boston bag, a shoe bag, a pouch, a
half bag) its size and weight are neither the product's nor the container's (13513786835: the add-on Boston bag's
"L48×W24×H30CM" was the package's width and height). A row naming both is the container's ("총무게:(캐디백+보스턴백)
약4.95kg"). Not a weight: "약1.5kg경량화되어" (1.5 kg lighter); not a club: "47인치 대응" (what the bag takes).

### The clubs

The clubs are the profile's items (mined on the 120 collected sets, 2026-11-10). Their tables come two ways: a
labelled row with the values after the label ("클럽길이(inch) / 45.5 / 43", "총중량(g) / 308 / 326 / ... / 545"; the
label in any cell, OCR's spellings too: 클럼무게, 충중량, 길치), or a header naming the columns with one club per row
below ("클럽넘 / 로프트 / 라이각 / 전체길이 / 스윙웨이트 / 플렉스 / 헤드중량 / 총중량", then "1W / 10.5 / 58 / 45.25 inch /
D0 / R / 197g / 320g"; up to 18 rows; the SR and S rows of a club are the same club; a shaft maker's table, TIP /
Butt 외경 in its header, is not the clubs').

* **Length.** Inches (32-48.5) and cm (81-124) never meet, so a value needs no unit mark ("110.49/43.5", "약114cm",
  "45,25", two cells glued: "116.84107.32"); a cm value alone on its row counts too ("(114.935cm)"). Lengths are
  read at any OCR confidence: a row's confidence is its weakest cell and the driver's short row is the one that
  fell under 0.9, so an iron's or a putter's clean row stood as the longest club (25 of 120 sets). **The longest
  club is the largest length stated, taken only in the driver's band** (the profile's `longest_mm`, 42.5-48.5 in:
  the 118 stated drivers are 43.5-46.0 in, a ladies' 3-wood 41-42.5 in); below the band the driver's row was not
  read and the baseline driver stands in, never a shorter club. A row that lists several flexes or optional
  shafts gives the longest of them, 6-25 mm over the one sold on 7 sets (six ladies' sets with an R row, one
  optional shaft; left as it is: the margin covers it).
  On the 120 sets: 116 of the 118 stated drivers (81 before, 25 a shorter club, 12 nothing); the two not read:
  11775161460 ("길이(인처) / 445": the decimal point lost), 11061911792 (the row's label read "3()").
* **Weight.** One club's total is 240-650 g (the lightest stated is 252 g; a wood's head 197-235 g). A row of a
  weight label that holds only weights under a club's makes the label a part's in that image, on its other rows
  too ("중량(g) / 198 / 202 / 207 / 233" over "중량(g) / 257 / 263 / ... / 297": the woods' and the irons' heads,
  which made the median club of 7583123963's 13-club set 296 g; the only set of the 120 with such rows). 스윙웨이트
  beside a total is the balance, not a part. A bare number after a name is the shaft's model, not a club ("약256g /
  C1(ULT 250 J-L)" gave a 250 g club on three rows of 9321714669). Read for 94 of the 120 sets (80 before).

### More of the page

On 2026-11-11 (the 300 sets of the fairwardgolf job; the products on the flat default weight
went from 109 to 23 of 426, every one of the rules below a regex or a condition; one fixture per rule in
`fixtures/measures/`, made with `make_measures_fixture.py` from a real product):

* core (every category): shipping rules ("5kg내외", "2kg까지는", "160cm이상"), a buyer's height and weight, the
  returns' shoe box are never read; "풀세트 패키지" is the set, not its box; the notice's "크기,중량 1230mm/10kg" is
  the product's weight.
* golf sets, the bag: machine-translated bag words (볼백, 볼 가방, 공 봉투, 건백); the bag as an item of a
  composition line, or "8개+캐디백"; a gift's 레디백 / 버킷백 / 텀블러백 is an accessory; a bag table with no bag
  word in reach (its mouth "9형"); a list of the clubs from the driver to the putter with no bag, or a title that
  lists the clubs ("[드라이버+우드+유틸리티]", "드라이버 10.5도 R, 아이언 6개"), says no bag (weak); the typed "<캐디백
  별매>" beats a bare bag word in the title (9266324198: "레프트 캐디백" there is a cavity back); nothing says:
  the bag assumed (flagged).
* golf sets, the count: an option value's "11개", "12+볼백", "10클럽"; "11PC" / "11ps"; the 풀세트구성 row and
  composition lines kind by kind ("드라이버 1개/아이언8개/퍼터 1개", "드라이버, 7아이언세트, 유틸리티, 퍼터", the
  typed "1> 드라이버 ... 4> 아이언 / 6,7,8,9,P,S / 5> 퍼터"); a single club filed as a set (치퍼, 드라이빙 아이언,
  접이식 / 실내 골프채, options of one club's lofts x shafts) is one club without a bag; an option's "N개" beside
  other options ("8개구성 NS820", "아이언 9개") is the irons', not the set.
* golf sets, the clubs' weights: OCR's labels (총 종량, 클럽 증량, 무계, Club중량, 클립 무게, T/W(g)); a weight in
  its label's cell, one row above its label, or after an option index ("1378(S:#7)"); head + shaft + grip columns
  (PGM, SMACK) summed per club; the #7 iron's weight ("410(#7)", "#7 약320g", "(7번 R 기준)") for the clubs no row
  weighs in the same image ("(#5 기준)" is a wood's own); a table of half the set or more plus its own median for
  the rest (in place of the count x the page's median); per-row tables that together are the set, summed; a set
  of 3-4 clubs needs a spread of 1.1 only.
* golf sets, the length: a bag's "대응 / 지원" length and a shaft maker's table (CPM, torque, kick point) are not a
  club's; a driver over 46.5 in needs two rows; OCR's labels (같이(inch), 집이(nch), "길 / 이"), inch spellings
  (인츠, 인체, 인처) and a lost dot ("4375": 43.75); an L / A variant takes the driver row of its flex when it is
  within 30 mm of the longest (a wood's L row never stands for the driver).
* **Count**, in the order of trust: the variant's own option values ("스틸12P+캐디백" / "스틸9P+캐디백": the variants
  of a listing are different sets), the title / 모델명 ("12pc", "9종", then the profile's "클럽 10개", "10개 풀세트",
  "[11개]"), the 상품정보 row 총클럽개수 (it disagrees with the title on 5 of the 120 and the title is right on 4:
  10481094198, "10개 풀세트" with a row of "3개"; the row is right on 9321714669, title "클럽9개", row "11개" with
  two gift clubs: left as it is), the images (the weakest, a weak part of a composition: a page shows other sets; a
  head's make, "4피스 티타늄 페이스", "4PCS단조", is no count). **The seller's own club table goes before a count of
  pieces** (Total, below): a listing's "12개" may count the bag and the head covers, and some listings state no
  count at all.
* **Total.** When one table gives exactly one weight per club of the set (as many values as the count, the
  heaviest at least 1.25x the lightest), the total is their **sum** (`how`: "sum of N club weights"); of several
  such tables (an R and an S set) the lightest. A table is one row, the rows of one image (or of the typed text)
  under one label, or the rows under one header.
  Else **a full table before the listing's pieces** (2026-11-10): when the listing's count is larger than a full
  table by up to 3, or nothing states a count, the total is that table's sum and the club count is its length.
  8053135821, 총클럽개수 "12개" (the box's "12-Piece": nine clubs, a stand bag, two head covers): the nine rows
  "Driver / ... / 336" to "Putter / ... / 532" are 3955 g, where 12 x the median said 5340. 13657325637, "11피스"
  with the bag (typed "10개의 클럽으로 구성"): the ten typed weights, 3634 g. No count stated: 5543663553 (two rows
  of ten), 7674852369 (twelve clubs under one header). **Full** is one row or the rows under one header (not rows
  gathered under one label: the two rows of 13446843026 hold 11 of its 12 clubs), at least 9 weights, the
  heaviest 475 g and up: the ladder runs to the putter (the putters stated are 485-549 g, the heaviest wedge
  462 g). Without the putter the table is short of the set and the listing's count stands (X HOT, "총 11개
  클럽": its ten weights end at the SW, 8974646004). On the 120 the shortest set tabled is 9 clubs and the longest
  part of one that holds a putter 7 (13627933340); the two listings seen to count pieces are 1 and 3 over. With no
  count, full tables of two lengths are two sets: no count. The three numbers are the profile's (`full_items`,
  `full_last_g`, `pieces_over`). A count the table gives is a weaker source than the title: confidence 2
  (`count_from: "table"`; `count_listed` keeps what the listing said).
  Else "N clubs x median club weight", only when the weights read **cover at least half of the clubs**: as many
  clubs as half the count, the heaviest at least 1.25x the lightest (the profile's `set_spread`). Clubs, not
  values: weights within 2 % of each other are one club's (the profile's `same_item`), so a club by two flexes
  is not two (10816781893, 9 clubs: the driver "약252 / 약255", the utility "약292 / 약296", the #7 iron "약320g /
  약321g" are 3 clubs, and 9 x 296 = 2664 g stood; an iron's step is about 2 % too, so a ladder of irons counts
  about half its clubs: the baseline club then, never a median of too few). A driver by nine shafts, two woods
  and a utility (8029218821: 18 weights, 292-340 g, 3090 g for a set of about 3.8 kg) or the driver's and the
  wood's four weights of nine clubs (13728931694) are not the set. Else "N clubs x baseline club weight" (the
  operator's `item_g`). On the 120 sets the composed weight holds: a sum on 25 (21 with the listing's count,
  each equal to the research's sum checked by hand; 4 with the table's own count), the median on 22, the
  baseline club on 51; 22 have none (21 the default, 1 the seller's own weight).

### Whether the variant has the container

In the order of trust (2026-11-10; the first that says it decides):

1. the variant's own option values ("+골프백", "백미포함");
2. the title, 모델명 and the product's one-value facts ("캐디백 포함", "백세트제외", "10개세트 클럽만");
3. the profile's 상품정보 row, 골프백포함여부: "미포함" is no, any other value ("캐디백", "스탠드백", "캐디백, 보스턴백")
   yes (on 81 of the 120 sets; the row and its "no" values are the profile's data);
4. a container sold as a paid add-on (`specs.options.supplements`: "젝시오 골프백 추가 구매" 350,000): the set has
   none. An accessory add-on ("RB LADY 여성용 보스턴백", "4. 골프백 / 럭셔리 신발가방") says nothing, nor does a thing
   for the bag (the profile's `container_trim`: "캐디백 항공커버", "캐디백 네임택");
5. a sentence of the typed text ("골프 가방 불포함 상품 입니다.", "캐디백은 포함되어 있지 않습니다."), then one of the
   images ("본 풀세트는 골프백 미포함 제품입니다", "캐디백까지 포함된"; a weak part: confidence 2 at most); a no wins
   over a yes. "클럽만" says no bag ("[클럽만]", "10개세트 클럽만"), the clubs' own does not ("클럽만의 기술력").

Weak signs (a "조합" title, a composition list without a bag) are not used.

## The order of sources

The owner, 2026-11-10; `merge_fields`. The flat category default is the last resort. A
field takes the first of:

1. **the seller's own statement of that field.** The server path's value (`source_stated`) is kept whatever the
   description says. Else a statement read in the description (`guess`): a packed weight ("패키지 무게 : 10.8kg"), a
   box (its three sides), a set's or, outside a parts profile, a product's weight. It takes the default's place
   whatever its size (13495098284: the box "-패키지크기:L20×W16×H121cm" read from an image used to lose to the
   default 1250 x 280 x 230 only because it is smaller). Typed: 5; read from an image, or a set / product weight
   (its kind is open): 4; the same line read both ways is the typed one. A row OCR read below 0.9 (its weakest
   cell) gives no statement (research: ~38 % of such digit boxes were wrong). A triple may be in inches ("48.2 x
   12.7 x 8.5 inches"). A stated packed weight goes before the composition also when it is under the composed
   product weight (that weight rests on baselines; the statement is the seller's).
2. **the composition from the set's parts** (`compose`, `_items_total`, `_boxed`), only when the category's row
   has the `baselines` block and the category a parts profile. Each part comes from the product's own data when
   it is there, from the operator's baseline when it is not:

   | field | composed as | `how` |
   |---|---|---|
   | product_weight_g | the clubs (the sum of one table, else the count x the median when the weights cover half the clubs, else the count x `item_g`) + the bag (nothing when the set has none, its stated weight, else `container_g`) | "clubs + bag", "clubs, no bag" |
   | package_weight_g | the product's weight as the field ends up (the seller's, a statement, the composition) + `carton_g` | "product weight + carton" |
   | package_length_mm | the longest club read (the driver), else `longest_item_mm`, + `length_margin_mm` | "longest club + margin" |
   | package_width_mm, package_height_mm | `sides_mm` for a set without a bag, `sides_with_container_mm` with one | "box side, no bag", "box side, with bag" |

   Confidence 3 when it is worked out wholly from the seller's own figures (the levels above), else 2.
3. **the flat category default** (1), only when the composition is unknown: the weight when the number of clubs
   or the bag's state cannot be told, the two sides when the bag's state cannot (the length needs neither). The
   package's weight follows the product's: no weight to put a carton on, no composition. A known composition is
   never dropped for being small: 13302492097 and 12966969668 are a driver, a wood and a utility without a bag
   (총클럽개수 "3개"), 3 x 340 = 1020 g and 3020 g packed, not the flat 5700 / 7000 g of a full set.

A composed field says how it was built: `source: composed`, `how`, `parts` (`[{part, value, from, quote}]`:
`from` is "stated", the clubs' total as it was made ("sum of 10 club weights", "11 clubs x median club weight",
"10 clubs x baseline club weight"), "baseline", "not in the set", or the field it is; a clubs part says where the
count came from, `count_from`: "listing", "description_image" or "table" (the clubs' own full table; then
`count_listed` is the listing's count it set aside), a bag or box-side part who said the bag's state, `said_by`:
"listing", "description_text", "description_image"), `baseline` (who approved the operator's amounts in it, and when) and,
as `compared`, the default it replaced. Under a seller's value `compared` is the description's statement or the
composition, for the reader. 11659201020 ("클럽10개 백포함 R세트"): the R table's ten weights, 3892 g, + the bag's
stated 3.8 kg = 7692 g (3), + the carton = 9692 g (3), the 45.25 in driver + 100 mm = 1249 mm (3), 400 x 320 (2).

**A box is one statement**: its three sides are taken whole or not at all (`box_not_whole`). Of a gift's "증정
골프공 패키지 사이즈 30 x 20 x 10cm" the 300 mm length is refused, and 200 x 100 must not stay as the width and
height of a 1250 mm package (2026-11-10; before, the sides were merged field by field).

### The clubs' weights of a wedge set

50002783 only, by the row's `compose_by_count` block (`description_measures.compose_by_count`, in the transform after
the merge; 2026-11-17, the wedge-set review C17, commit 2f2262f). In place of the flat default of `product_weight_g` only (the package and
its sides stay: PGM's 8 lofts x 462 g would have raised a box): the lines of the typed text, the 상품정보 rows and the
images' rows read at NUMBER_CONF that carry a weight label, no part word (head, shaft, grip) and 3-digit weights in
380-520 g (the value may stand on the next line). As many weights as the set's clubs: their sum, confidence 3 (USPA
414 + 412 = 826 g, Maruman 380 + 385); one weight: it x the count, confidence 2 (PRGR 448 g, Toho 460 g). The count:
the variant's own (a count word or its lofts), else the title's when it states one. Not on a #7 / #5 reference or 기준
/ 추정 / 상정 (Yamaha RMX, FITTAS), Amazon's Item Weight / Product weight / 품목 무게 (GoSports 424 g), more weights
than clubs (the MG5 / RMX / Honma shaft tables), men's and women's weights in one listing, a title listing more
lofts than any variant, a held product, a single club's variant. The field: `source: composed`, `how`, `parts`
(each club's weight and its line), `count_from` (variant | title), the block's `approved_by` / `approved_at`,
`compared` (the default). No price moves (no `baselines` in the row). Measured on a shop copy 2026-11-17: 8 products
(6 in the store); MG5 13699940318 (men's and women's weights) is skipped. Not firing, on purpose: PGM
13261483119's "Product weight: 462G" (the Amazon skip wins, the cautious side), USPA 13582215582's "(Aw Sw)" (no
count). Rejected: the median x count for the shaft tables (MG5, RMX); a `baselines` block (`check_row` needs a
container, wedges have none); a CATEGORY_PROFILES entry (`guess()` drops plain product weights: 3 description_image
weights of golden 13468791008 would move); Amazon's Item Weight x count (GoSports: 424 g on one listing, 1590 g on a
sibling).

### A weight against the variant's count

50002783 only (a row with count kinds `lofts` and `compose_by_count`; 2026-11-17, the resend review D1). A weight
the listing states once (a product-scope row of the server, a statement of the description) is one count's figure:
Yamato 13164555233's "Package Weight : 1.13 Kilograms" is a pair's, Mile High Life 12178280377's 1610 g a 3-wedge
set's. For a variant whose count is known, its product and package weight must lie from n x 380 g (the block's
`item_g.min`: 760 for two, 1140 for three, 1520 for four) to the count's kind's high (two_wedges 1100 / 2200, the
base row 2800 / 3800, four_plus 2800 / 3600), or up to n + 1 clubs' lowest when that is more (Yamato's 2-packs state
1.11 and 1.13 kg: the pairs' product band is 760-1140). Outside: `compared.rejected: implausible_for_count`, the
field the variant's default (`package_measures.count_band`, `off_count` for the server's product-scope weight, also
with no current description sidecar, `merge_fields(counted=...)` for the description's; then `compose_by_count` may fill the product weight). The count:
the variant's kind (`two_wedges`, `four_plus`; the variant's own count inside it), or for the base row a variant
naming three lofts or one count word of 3. Never the title's: agency titles are cut (13383747280 "... 52° 갭
웨지GW 56° 샌드" is the 3-piece of UPC 792713116504, with 13312228253 / 13468925033: its 1814 g is right) or list a
menu (13372037781 "52 56 60 72도 세트"). A weight bound to the variant stays. Measured on a shop copy 2026-11-17:
4 products, 20 product weights and 3 package weights (13164555233's 3-wedge sets: $429 -> $439, $459 -> $469);
no other price moves.

### No product weight above the package

Every category and every product (2026-11-17, the resend review D2; `description_measures.product_over_package`, in
the transform after `compose_by_count`; with no current description sidecar, `description_images_missing` /
`_stale`, or in a category that reads no images, the server's statements alone are checked, the count check of
[A weight against the variant's count](#a-weight-against-the-variants-count) with them: `transform._stated_weights`).
A box weighs at least what is in it. The seller's product weight (the server's or the description's) above the
variant's package weight:
- A label that says neither product nor box, Amazon's "Item Weight" / "Product Weight" / "품목 무게" or a bare "무게" /
  "중량" / "Weight" ("무게 : 약 5kg", 13024454637), over a default package, inside the package's band (the row's
  `plausible` and the count's): read as the package's weight (`flags: ["item_weight_as_packed"]`, confidence 4: its
  kind is open). A labelled product weight ("제품 무게") is not. These imports' Item Weight is the shipping weight: 69 Golf 13480790720 "Item Weight | 2.84
  Kilograms", its siblings 13370257430 / 13164548371 state 2.84 / 2.79 kg as "Package Weight"; Detroit 13370268119
  "Item Weight : 3.2 Pounds" (1451 g) beside "Package Weight : 1.45 Kilograms".
- The product weight then, or else, the variant's category default (`compared.rejected: above_package`); when the
  default is above the box too, the box's own weight (`flags: ["capped_to_package"]`, 13388597147: 363 g over 360 g).
  The package's `below_contents` / `below_stated_product` flags go with it.
- A default product weight above a stated box is not the seller's and stays (13372006463, the owner's decision).
- Kept (owner delegated, 2026-11-17): every category, not 50002783 only (it moves 13388597147, 13024454637 in
  50002787 and 13024231444 in 50002788, no price), and a refused weight falls to the default, not an assembly
  estimate (13024231444: 5700 g, not 7540 g).
Measured on a shop copy 2026-11-17: 8 products, 20 product weights (13370268119, 13372131108, 13389498451,
13468741368, 13480790720; 13388597147 and 13024454637 in 50002787, 13024231444 in 50002788), 3 package
weights read (13480790720, 13468741368: under the volumetric weight, no price moves); with the bare label 4
(13024454637: 5000 g in place of the 4500 g default box, under its 11.5 kg volumetric weight). The check without a
sidecar moved nothing that day (145 products without one, none with a stated weight above its box).

## Absurd values

Absurd values are never taken (`compared.rejected`; `refused` on the composition that stood in): a statement
outside the field's band (the operator's `plausible` in category_measures.json, else the profile's, else the
core's: weight 10 g - 200 kg, a side up to 3 m), any value above the band or more than 3x today's value
(`far_above_today`: a misread "45.5kg", another product; a row's `plausible` field may carry its own `max_ratio`:
candles 50003353 take a stated product weight up to 5x, 700 g over the figure's 140 g, since table version 44,
2026-12-10: Vermeer's 603 g rose and NOO's 620 g vase had been refused). The band's lower side is for statements only: a
composition under it is a small set, not a misread (three clubs). A stated packed weight under the product's
weight is taken all the same; when that product weight is the seller's own (4-5) the field carries `flags:
["below_contents"]` (a box weighs at least what is in it: two statements of the seller, the operator decides); since
2026-11-17 the transform then puts the product weight back ([No product weight above the package](#no-product-weight-above-the-package)).

## A multi-pack (2026-11-28)

The owner, 2026-11-28: "1+1" and sets of several pieces are normal in Korea and are sold as listed, never dropped
or held for it. `package_measures.pack_count(row, title, variant)` reads the pieces one order sells: an a+b token
of single digits ("[1+1]", "(1+1)", "2+1": 2, 3), also glued to the Hangul or the star after it or to a bracket
("1+1기획/", "[특가]1+1", "1+1이벤트", "골프바지 1+1특가", "★1+1★"; 2026-11-28, the review), never after a digit, a
letter, "." or "+" nor before a digit, a Latin letter, "+", 인치, 도 or 번 ("7+9+PW", "5 +1인치", "52도+56도",
"12+볼백", "11.5+3+U4", "선택1+3번우드", "비키3 + 0001"). In a piece row it counts as a promotion, b <= a <= 4
(1+1, 2+1, 3+1, 2+2: every a+b in the shop's piece-row titles was a 1+1, read 2026-11-28); "7+1" or "1+2" there is
no pack; "원플원" is a 1+1 written out (2026-12-08, Haribo jars: 2). In a row whose `unit` is "piece" (the default) also N개입, N팩, N개 세트 / 묶음 / 구성, N장, N매, N벌,
N켤레, N족, and a bare N개 in a variant's value ("pcs" never: "땀패드 3PCS" is a gift). Since 2026-12-09 (the full Jar
Candles job: Lumie's 3- and 6-jar sets were boxed as one jar) also, in the title or a variant, the count a weight
carries ("630gX3개", "570gx3개", "570g 2개", `PACK_TIMES`), "총 N개" (`PACK_TOTAL`), "N EA" ("6EA/BOX", `PACK_EA`) and a
chain of 1s ("1+1+1": 3, `PACK_CHAIN`; PACK_PLUS refuses a third term); "12종" is scents to choose, never a count. The variant's own count
comes first ("1개" / 단품 sells one); the title's when the variant counts nothing. A colour+colour option value
("레드+레드", "블랙+화이트") is never a count: a two-tone colour is one garment. The four club rows carry
`"unit": "set"` (50002788, 50002670, 50002783, 50002787): their N개 / N팩 / N개입 count clubs, so only "1+1" is
read there ("로마로 ... 아이언 7+1 세트", 13673389621, is seven irons and a wedge, one set; 2026-11-28, the review),
and only when the variant names no clubs (13699940318's "52도... +56도... (2개세트)" is one set of two wedges).
A row may read counts of its own (its optional `pack` block, `words`, `package_measures.PACK_ROW_WORDS`; 2026-12-11,
Choux Home Scents, whose sellers write a pack as the candles' do not): `light_g` a one-digit weight's count ("8gx5개"
Presh 11489761520, "3g, 5개" Lumie 12305565236), `comma_g` a comma between the weight and the count (", 15g, 6개"
Aronica 9031140868), `p` a count in P ("40G 2P세트" 12669131693, "15P"; never "2pSET", a letter after it), and
`title_bare` (`PACK_ALONE_WORDS`, the probe of 2026-12-11) a bare N개 right after the piece's word in the title, read
only when the product sells one variant naming no count (`pack_count(..., alone=True)`: Lumie 11659514170 "종이 방향제
2개", one variant "아이엠퍼퓸택", is two tags; never "할로겐전구 2개", "답례품 2개+2개", "10개 이상"); the candles'
row reads none of them, so no candle moved.

`transform._packs` (after the measures) gives the variant `pack` {count, from} and the note `multi_pack` (never a
hold). In a piece row `pack_of` makes the package n pieces in one carton: the product weight x n, the package
weight + (n - 1) x the product (one carton's overhead), the box's shortest side x n, the sides sorted again; a
category default's box of table version 28 or later (`WALLED_SINCE`: the item as folded plus about 1 cm of wall a
side, `BOX_WALL_MM` 10) stacks the n pieces inside one set of walls, n x (side - 20 mm) + 20 mm (2026-11-28, the
review: 13331021498's two tops in 50002796's 31 x 26 x 5 cm box are 31 x 26 x 8 cm, not 10; the insulated kind's
10 cm becomes 18, not 20; a side no thicker than its two walls, 20 mm or less, stacks whole: a home scent's 20 mm
sachet or 8 mm paper tag, 2026-12-11, had given a negative side); an older default (50002793's 27, the shoes', the stand bag's) and a composed side are
multiplied whole; a seller's packed weight is kept (raised to at least n x the product), his packed box is kept
(a notice's, or a description box under its "PACKAGE" label: `kind` packed, 2026-12-10; any other description box
stacks as a side);
each changed field carries `pack` {count, one}. Heal Creek 11146858238's soft cover: 1100 / 1400 g, 38 x 28 x 16
cm. In a set row the
package stays one set's and the variant's `pack.boxes` is n: `shop_pricing.quote` prices n boxes (5684497984's two
full sets: two boxes of $742.90). Above 10 pieces the package is not multiplied (note `multi_pack_large`, for the
review); a row's `pack.max` raises it for that row (`pack_max`; Home Scents 24, 2026-12-11: a 15-pack of 18 g sachets,
"18g x 15P" 2354838725, is fifteen in one carton; a 48-pack of tags stays wholesale, one piece's package). The product carries `pack` when every variant has the same count (the title then says "2-Pack":
TRANSLATION.md). Measured 2026-11-28 on the shop's 5,064 products: 7 change, all by a title's "1+1" (5627070774,
13227297211, 13094035472, 5684497984, 13375788729 live; 11146858238 withdrawn and held; 13331021498 held
size_unmapped); none is resent until the owner's word. Measured again 2026-11-28 after the walls and the boundaries
(the shop's 5,064 products prepared in memory): 4 change, only their box height, 44 of their 63 variants' prices
$10 lower: 13227297211 (live, 43 variants $169 -> $159, 10 -> 8 cm), 13331021498 (held, $169 -> $159),
5627070774 (live, 20 -> 18 cm, $179 kept) and 13094035472 (live, 12 -> 10 cm, $169 kept); no other product, pack
count or dedupe group moves (7825655039's "1+1기획" now counts 2: withdrawn and held, no variants).

## One piece, the source of the sets (2026-12-06, candles 50003353; 2026-12-11, Home Scents)

A shop that makes sets of one Naver product (PRICE.md "Sets", Choux Candles) prices them from one piece: the row of
`category_measures.json` is one piece as packed for a shared carton, and `set_pricing.carton` makes the set's box and
weight of n pieces from it; each set variant keeps that piece in `set.unit_package`. What gives the piece:

- **the seller's statement**: the notice's net weight ("생활화학제품 ... 표시사항(중량·용량·매수·크기): 1000g") is the
  product's when the variants differ only in colour, design or scent (`measures.COSMETIC_GROUP` 향 / scent; a number
  that only numbers a value, "1.화이트", "특대필라 01-후레시에어", counts nothing: `VALUE_INDEX`;
  a seller whose notice is a copied template gives none, `transform._NOTICE_TEMPLATE_CHANNELS`: AN.J's 20g / 100g on
  every candle, 2026-12-10, the Sculptural 100 review: the category default, its description's weights still read);
- **the description images**: `description_measures.PIECE_G` (Naver leaf -> the piece's band in grams; candles
  10-3000 g since 2026-12-12, a 10-19 g weight only alone and never a seller's set's: `transform._small_left`) reads a gram
  weight under 무게 / 중량 / 용량 / weight / volume, by a size ("S size 45g", "SIZE ...cm/110g") or before the sizes
  ("150g / 폭5cm"), or alone under its label row ("Weight" over "320g 내외", "무게(g)" over "• 뽀글곰 ±155"; two
  values under it are a set's parts: none as the piece, their sum the set's below; 2026-12-10, the Sculptural pilot); with no unit under the size row
  ("Dimensions / 10 x 10 x 9 cm" over "Weight / 635": Vermeer; a golf shaft's "중량 / 95" has no size row over it;
  Vermeer's serif "g" read as a cell "8", "Weight / 351 / 8", is that row too and its weak "8" alone passes no
  confidence gate: `_PIECE_BARE_G`, 2026-12-10, the Sculptural 100 review),
  after a name with or without the slash ("마멋캔들 52g 폭3.5cm", never "세트 300g 폭8cm"), after a "Size:" row's sides
  ("Size: 지름 .. 높이8/125g"), under "캔들 중량 (±g)" (2026-12-10, the Sculptural 100 review); a size list gives
  each size its grams, the size word its segment ("캔들 중량 (±g)" / "소 : 170" / "중 : 290", "용량 / 소 / 약 45g";
  a list with a row out of the band, none: `_SIZE_ROW`), a row of gram cells its column heads' ("[SINGLE WICK] /
  [MULTI WICK]" over "410g / 520g": `_gram_cells`), and in a piece category a size word names its option value
  standing as a size ("소 :", "Small" over "중량 : 약 50g"; a short word 소 / 중 / 대 / S / M / L / XL only as a row
  or cell of its own or before ":", "/", "(", 사이즈, size or a number with its unit, never after a letter, a digit,
  an apostrophe or "%": never 중량, 대한민국, "배송 중 마찰로", "연소 중", "2중 포장", "SOY WAX'S", "100% M":
  `_size_named`, `bind_weights(sizes=True)`, golf never;
  2026-12-10, the Sculptural 100 review); "23gX7" counts its x before a digit (161 g, its `times` 7), and on a pack
  of as many pieces its weight / count is the piece (`transform._pack_piece_facts`: Honey Flamingo 8895581188
  "(7개입)", 23 g, so 161 / 221 g; a "30g×7개입" with no pack count keeps its 210 g; 2026-12-10, the Sculptural 100
  review); several weights the page does not bind to the variants (a set's parts,
  shapes, the brand's other sizes) give none (`one_piece_weight`); "BOX SIZE a X b X c" is the package in any category;
  in a piece category a box row "a x b x c (mm)" alone under a row "PACKAGE" alone is the package as shipped (kind
  packed: `pack_of` keeps it whole, a pack's pieces inside; Honey Flamingo 8895581188 138 x 81 x 40 mm for its 7
  pieces; `_labelled_box`, 2026-12-10, the Sculptural 100 review); that box row read under NUMBER_CONF but at
  `BOX_CONF` (0.85) under a label read at NUMBER_CONF is the same box at confidence 3, not 4, a sure box going first
  (13762515233 at 0.895, 2026-12-10);
- **the kind's default**: a kind is also read from the product's spec rows (a kind's `spec` {label: pattern}: 형태:
  컨테이너형 says a jar its title may not), and from a contents line naming a seller's set of candles, in the typed
  description or the description images' text (`transform._CONTENTS_CANDLES`, PLACEMENT.md): its kind seller_set is the
  package's over the title's and the variant's (`current_defaults(..., contents_kind)`, 2026-12-07: Pepe Mood
  11222645358, a bear and a tree candle a unit, had been boxed as one figural candle, 200 g a set), also a 구성 line
  counting N >= 2 named candles ("오브제캔들 3종(큐브, 오각뿔, 계단) + ...": Raon Mood 6708429357 was boxed 130 x 80
  x 80 as one figure with its 545 g sum; never "중 택1", never a count its names do not make; 2026-12-10, round 2 of
  the Sculptural 100 review); a contents line whose own line or the line above names another listing ("선물세트로 구성한 제품도 있습니다", "함께 구매하면 좋은
  상품") does not count (`_contents_candles`, 2026-12-10, the Sculptural 100 review: Pepe Mood 4566936876);
- a jar names its vessel in the title in many ways (2026-12-08, table version 40, the Jar Candles sources' 616
  cards): glass, tin, canister, a jar's size (라지자, 미듐자, 스몰자), 텀블러, 컵캔들, 갈색병, a steel tin (스틸라운드),
  도자기, or a volume (ml, 온즈, oz: wax poured in a vessel); a small one (스몰자, 미니자, under 160 ml, up to 5 oz) is
  the kind `small_jar` (version 41: 180 g, 9 x 8 x 8 cm, 250 g packed, raise-only as a jar; the container's 550 g had
  priced a 70 ml jar's set of 12 at $364 for $314). By the title the two now read 158 of 241 jars of the sources'
  cards; the other cards they read are diffusers, oils and accessories the screen or their Naver leaf drops, and one
  topper the jar words keep out; none of the shop's sculptural candles; 자캔들 / 병캔들 only after a jar's or a bottle's own
  word, mini never 미니안개 (a design), seller_set never 원플원 nor 12종 택 1, nor a title's N종
  over exactly N variants with no set word (`pick_one`, `package_measures._picks_one`, version 44: one design of N to
  choose, Lemier 12172901116's 6 dogs had gone to Gifts at a set's 250 g), and seller_set also by "2pSET". A jar titled only by its wax weight
  ("소이캔들 460g") stays kindless: its stated weight gives the package, the section it was collected for its placement.
  At version 41 one live product moved: Siwolhyang's 3 oz tin 9406349177, a small jar, 550 g -> 250 g;
- a buy-n offer ("2+1 ... 2개구매시1개더드림") is no pack (`PACK_OFFER`): one order is one piece;
- 캔들단품 is a candle without the warmer the listing also sells, never "one piece" (`PACK_ONE`; 2026-12-08,
  4826013542's "460g 2개(캔들단품)" is two candles);
- a candle no kind word names, collected for a menu section the row's `section_kinds` maps (50003353:
  `jar-candles` -> container), takes that kind's defaults (`current_defaults(section=...)`; 2026-12-08, Aronica
  6205838094's 500 g coffee jar had a figure's 140 g and its stated 500 g was refused as far above it). A kind a word
  names wins; the placement's attribute is not changed (it reads the section on its own).

The piece's **package weight** (`transform._packed_from_piece`, every leaf of `PIECE_G`, the owner 2026-12-08: "Вес
упаковки"; 207 live Choux candles had carried the default, a 20-50 g mini as 200 g, Santa Maria Novella 13848389866's
540 g as a set's 400 g): a default package weight becomes the seller's product weight (the server's or the
description's) plus the kind's packing, the row's package central less its product central (the owner's row: a figure
60 g, a mini 30 g, a taper 15 g, a jar 100 g, a seller's set 150 g); `source: composed`, confidence 2, `parts` {piece_g,
packing_g, kind, piece_from}, `compared` the default. A seller's set's stated weight may be one of its parts: it
only raises the package (a jar's since 2026-12-09: its wax + its vessel, "A candle in a vessel" below). A weight the page states of the whole product that no variant took (a set's
notice "중량: 540g", its scope unknown; "60g x 3p" its count's times) raises it too (`ov["stated_g"]`), never lowers.
Never from a weight outside the row's product band (the measures refused it), never a package outside its band, and a
multi-pack variant only from its own piece's weight, never a whole pack's (`_packs` multiplies the piece's package
after: the count counted once). A variant whose own words state its weight ("리얼 유칼립투스 캔들570g(캔들단품)",
`piece_from: variant_name`, 2026-12-08) gives it when no description row bound one. Since 2026-12-09: a multi-pack variant whose
piece weight the listing states, the weight its count follows ("570gx3개", "570g 2개", "630g (6EA/BOX)") or the one
weight beside a count of its own ("630g ... 1+1+1 총3개"; `_pack_piece_g`, never beside "총 150g" or an add-on), takes
that piece as its product weight and its package (`piece_from` variant_name or title), and `_packs` multiplies them;
the title's one weight when nothing else states one (`piece_from: title`: "아이엠캔들 600g" 7444407686); a seller's set
of named parts weighs their sum ("630g+스몰자 70g+컵캔들 150g" 9826059639: 850 g, `piece_from: title_sum`, raise only).
Since 2026-12-10 (the Sculptural 100 review) a set whose page weighs each part (`description_measures.set_parts`:
"무게(g) / • 강아지 ±90 / • 미니큐브 ±35", "만세곰 / ...중량:39g", a heading over "... / 무게 45g", "개당54g"; round 2:
"크기 :산타 캔들 지름 ±5 x 9.5/55g", "[일하기 싫은 루돌프] / 가로7.5cm.. / 무게-35g", never a run beside a part sized
and not weighed, "[석고받침]") weighs the sum of the parts it holds (`transform._parts_sum`, `piece_from:
parts_sum`, `parts.set_parts`, `picked_by`): the pieces the variant's "A+B", the title's "+" chain or a 구성 line name
(each its exact name first, two sizes of one candle the variant's: 7300866710 "(소)"), else for a seller's set the
table of its "N종 세트" / "2p SET" count, every part when no variant names one and the set counts none (a "2종
세트" over three parts sums nothing), or "개당" x the count. A stated product weight above the sum stays. A complete
sum is no part: its package (sum + a seller's set's 150 g packing) lowers the default too; one shape sold per variant
(8472675746) sums nothing. The note `set_parts_sum` ("100/100 variants 110 g (count)") says it, and the summed
variants leave `weights_bound` / `weights_unbound` (7927964854 had said "45 x72 title_model, 65 x28" over its 110 g).
At the change (rounds 1 and 2, counted per variant on a clone against the prepared state before them) 25 products
moved, 718 variants: 22 products / 700 variants lighter (400 g -> 195-340 g), 3 products / 18 variants heavier
(6708429357 200 -> 545 g, 10 variants, now boxed 170 x 150 x 100 and placed in Gifts; 12256725771 400 -> 410 g, 7;
4564330932 400 -> 585 g, 1). In the store: 23 published (20 active, 3 drafts: 10609540789, 11282571442,
12256725771), 1 withdrawn (12253799863), 1 not in the store (4564330932): not resent, the owner decides.
Since 2026-12-11 (the Gifts pilot review) the parts are read in more shapes (`set_parts`): several on one row with
their sides ("사이즈/용량 캔들5*5*4.5cm/53g 글라스돔 10*10*9.5cm/251g", 12426503876) or one a row ("신부님 4.0cm X 3cm
X 5.6cm / 28g"), each keeping its sides (`mm`); a name before its grams and sizes ("미니 캐니스터 캔들(럭키참)90g
폭6cm", "클로버 캔들 / 60g폭5cm"; never a 세트 row); a heading "brand / name" over "Size." and "Weight. / 140g"
(9430649140). A part named by the candle word alone ("캔들") is the "+" piece that names a candle no other part names
(`_set_match`). A summed set's default box is at least its largest stated part + 15 mm a side (`_set_box_floor`, raise
only: the glass dome's 95 mm -> 110 mm high). A jar in a seller's set with every part weighed (exactly one part names
a vessel) weighs its wax + its vessel (`jar_measures`) + the other parts, in the seller's set's box, not the jar's
(`_jar_set_rest`, `picked_by: jar_and_parts`: 11457589242 90 + 38 + 60 g, 188 / 338 g, was the canister alone 128 /
278 g in 75 mm); a set whose sum leaves the row's bands is read as if no parts were found (its stated piece, 2026-12-11).
A row whose sided cells name a variant's choice or its packaging (단품, 포함, 박스, 패키지, 옵션, 타입, "향 A") gives no
parts (`_PART_OPTION_NAME`, 2026-12-11: the candle alone vs. with its gift box, scent A vs. B, are no two-part set). A part no page weighs (a keyring, a ceramic plate) is left out. A piece's "용량" alone over "약 45g"
is its weight (the "g" required: a 용량 is often ml; `_PIECE_VOL_HEAD`, Siwolhyang's typed label-over-value block),
and a numbered gift package heading ("4.선물패키지"), a sentence without a digit, then "가로22×세로17.5x높이7(cm)" is
the package's box like "PACKAGE" (`_labelled_box`, 10899136809: 220 x 175 x 70). At the change (a clone against the
prepared state before it) 34 products moved, all published, not resent (the owner decides): 27 Siwolhyang figures by
their 용량 (22 lighter, 140 -> 45-95 g or the mini's 50 -> 20-45 g; 7853302622, 9345623550, 9555586739 140 -> 165
g; the taper 4801251021 55 -> 60 g; the 3 oz tin 9406349177 123 -> 111 g by its stated 75 g wax); sets 12426503876 250 ->
304 g (110 mm high), 12437255725 250 -> 208 g, 9430649140 120 / 250 -> 260 g, 13912888123 250 -> 95 g, 11147543281 55
-> 110 g, 11457589242 128 -> 188 g; 10899136809's box 170 x 150 x 100 -> 220 x 175 x 70.
At the change 3 live products moved (9718342214 by its title's 630 g, 4826013542's 2-pack, 7738693152's "60g 2개"
now a pack): not resent, the owner decides. The sides stay the
kind's. At the change, 53 live products: 49 lighter (a 50 g candle 110 g), 4 heavier; 2 prices fell
$5-15, the rest unchanged (light candles bill by volume).

**Home Scents (2026-12-11, table version 46, Choux Candles; the owner's yes on the section, the package defaults
the agent's).** The six leaves of solid home fragrance (50003356, 50000968, 50003357, 50002677, 50002682, 50006997,
`shop_pricing.CHOUX_HOME_SCENTS`) have one row each, the same numbers in all six (the leaves mix the same goods): one
piece for a shared carton, the row's own fields a plaster tablet or figure (60 g, 12 x 9 x 4 cm, 100 g packed), kinds
read in this order: seller_set (the whole set's fields, 150 g, 300 g packed, 20 x 15 x 9 cm), sachet (15 g, 30 g
packed, 13 x 9 x 2 cm; before the tag: Lumie 10985519513's "퍼퓸 사쉐 ... 종이디퓨저" is a sachet), perfume_tag (10 g,
18 g packed, 12 x 7 x 0.8 cm), solid (a rubber or gel block in its cup, 50 g), potpourri (150 g, 18 x 13 x 7 cm),
wax_tablet (70 g, 110 g packed, 12 x 8 x 3 cm). Written from the agent's offline draft (research/home-scents,
2026-12-10), then restamped the same day from the live probe of 2026-12-11 (research/home-scents/probe.md,
a1_from_probe.json: Ion 5200183412 and 6961958091, Toanne 13170703338, Noo 3416345590 and 3464370020, Presh
11489761520, Lumie 10985519513 and 11659514170 read through listing tabs, their description images OCR'd): the
plaster's own fields, seller_set, sachet, perfume_tag and wax_tablet moved, solid and potpourri kept (no page of them
read: SMN's are gone); still confidence 1, version 46, to restamp from the pilots of 5 and 30 (ONBOARDING.md E4). `PIECE_G` reads a piece of 2-1500 g there (a 3 g paper tag to a potpourri box), and a wax tablet's
or a refill's own grams count as the product's ("포푸리 백 100g (리필용)", "왁스 타블렛 ... 100g"), never a candle's gift
as on the candles' row (`transform._OWN_G_NOT_SCENT`, `_ADD_ON_SCENT`; a gift, an add-on, an oil, a sample or a count
still never); the title's and the variant's readers there take a piece of one digit of grams too ("(8gx5개)" PRESH
11489761520 -> 8 g, ", 3g, 5개" Lumie 12305565236 -> 3 g; `transform._OWN_G_SCENT`, `_PIECE_TIMES_SCENT`, 2026-12-11, the
review: they had billed a 5-pack as 5 x the kind's default piece). Packs: the row's `pack` block (above, "A multi-pack": light_g, comma_g, p, title_bare; max 24). A flat piece's two sides (2026-12-11, the pilot of 5's review; `description_measures.read_rows(two_sides=True)`, `_TWO_SIDES_RE`): "PACKAGE SIZE : 150 x 200 (mm)" (Honey Flamingo 12697926979's zipper bag) is the box's length and width, a statement at confidence 4, the height the row's; "본품 사이즈 | 100 x 140 mm" / "SACHET SIZE : 130 x 125 (mm)" (Raffineur 9455050849) raises a default length or width to the side + 10 mm wrap (composed, confidence 2: `transform._scent_size_floor`, one size stated only); the A1 numbers unchanged (the stated size bounds a large sachet, 74 g / 14 x 10 cm, without moving every sachet's default). A row with no size word (Aronica's "비즈방향제 | 70mm x 85mm") gives nothing. Also read (the pilot of 30's review, 2026-12-11): a FAQ answer under a question naming the size ("1.용량 및 사이즈가 어떻게 되나요?" / "30g/115 x 160(mm)입니다.", Mildstone 12085305882), two axis-labelled cells and no third ("15g | 폭10cm | 높이13cm", Ohzeti 10187184809, `_AXIS_SIDE_RE`), and, in every category, a unit in brackets after a triple's last side ("PACKAGE SIZE : 125 x 130 x 30 (mm)", Honey Flamingo 8895664535 had read 300 mm; Le Coq 13293092151 "약 W41×H42×D23(cm)", the one fairwardgolf product that moved). A pack's stated total (the server's scope set, "8g x 5개입" = 40 g, PRESH 11489761520) is its pieces' weight, 8 g each, before `_packs` multiplies it (`transform._pack_total_to_piece`); a home scent's 모델명 "... 사쉐 40g" weighs the piece when its title does not (OPTATUM 8719908880, piece_from `model_name`). Priced offline
on the probe's boxes (probe.md "Price check", the eight pages): every smallest set $119-174, under the $185 cap, the
probe moving a price $0-10; Lumie's tag counted as 2 is $124-134 for 10 where one tag a piece was $164.

**Candle Accessories (2026-12-11, table version 47, Choux Candles; the package defaults the agent's).** The row of
Naver 50003354 (candle holders, plates, trays, coasters, cloches): one piece for a shared carton, the row's own fields
a glass tealight, votive or pillar holder or a candle plate (200 g, 300 g packed, 13 x 12 x 10 cm with bubble wrap),
kinds read in this order: seller_set (the whole set, 400 g, 20 x 15 x 12 cm; N종 over N variants is a pick, not a
set), cloche (350 g, 17 x 17 x 20 cm), wreath (a candle wreath of artificial pine, 150 g, 20 x 20 x 8 cm; the pilot of
5: Pepe Mood 12694734470's 16 cm wreath had taken the 13 cm glass holder's box; not after 크, 인 or 파), plaster_tray (400 g, 23 x 16 x 5 cm), taper_holder (250 g, 17 x 11 x 10 cm;
N구 candelabra; also by the spec row 형태: 테이퍼, the pilot of 30: Pepe Mood's iron 15 cm holders named no taper
in the title), mini_dish (80 g, 150 g packed, 10 x 9 x 5 cm: a 미니 tray, dish or plate, not a 미니 holder; the pilot
of 30: a 7.5 cm ceramic dish had taken the ceramic kind's 300 g), ceramic (300 g, 15 x 13 x 10 cm: 8 cm high until
the pilot of 30, a 9.5 cm ceramic holder over it), candle_tool (70 g, 20 x 7 x 3 cm), incense_holder (60 g), coaster
(40 g, 11 x 11 x 2 cm), tray (180 g, 20 x 14 x 3 cm; a glass, ceramic or plaster one takes its material's kind).
Written offline from the 157 cards of the leaf, restamped from a live probe of 10 pages (research/candle-accessories/
probe.md: one stated weight, Pepe Mood 4136275131 60 g, under the row's 200 g); confidence 1, to restamp from the
pilots of 5 and 30. `PIECE_G` reads a piece of 5-3000 g there.

A holder's stated size (`holder_measures.py`, `transform._holder_size_box`, `HOLDER_SIZES`, 2026-12-12, the pilot of
30's review: every holder had sat on its kind's box, Pepe Mood's 6 x 6 cm glass taper holder 7522073621 in 17 x 11 x
10 cm at 380 g, $244 for twelve). The holder's outer size from its description's text, spec rows and images (rows at
OCR 0.9 and over): labelled sides ("지름8cm / 높이15.5cm / 홀지름2.15cm", "가로7.5/세로9/높이13" under "사이즈(cm)"), a
triple ("16 x 16 x 5.5cm내경7.5cm", "약 9 x 5 x 7.3" under a "(cm)" label), a pair as diameter x height ("약 12cm*1.5cm",
"약 6*7cm"), one number under a size label ("크기" / "약 12cm"), a diameter and a height on two lines. Never read: an
opening or inner diameter (홀지름, 입구, 안지름, 내경, a size named by the candle it takes: "티라이트 홀더 지름 약
4.5cm"), a line of two triples (the seller banner "12 x 22 x 6cm 18 x 23 x 9cm" of 100212142), a box or parcel, a
range, the candle's or another item's size, a tolerance note, bare numbers of a drawing. The box: the sides + 15 mm
each (a jar's wrap), longest first; the product weight the kind's central x (the size's surface / the kind's reference
piece's, its default box less the wrap) ** 0.75 (a shell of glass, ceramic or metal, a small one's walls relatively
thicker) inside the kind's low-high, the package that + the kind's packing; e.g. 7522073621 7.5 x 7.5 x 7.5 cm, 101 /
231 g ($244 -> $189 for twelve). Some sides only ("크기 약 12cm", "가로 26, 높이 27cm" of a 3-arm candelabra,
7521215778): those sides only raise the default's (a floor; 7521215778 28.5 x 27.5 x 10 cm, its weight the kind's),
never lower them (7522020353's "지름9cm", its 23 cm height on an OCR row under 0.9: the taper box stays). Several sizes:
bound to S / M / L (소 / 중 / 대) variants by size when the counts agree, the largest when one footprint carries several
heights, else none (a listing of eight different holders, 5738924480). Only over category defaults, never a
seller_set's; a weight the seller states (the title's, an option's: `_over_package` runs first) stays, the sides still follow the size. Also never read (the review of 2026-12-12): an opening worded 안쪽 지름 or 구멍; a triple of sides it cannot read gives no pair; a lone number under a label row when a column of lone numbers follows (a drawing's, 7608297059); each number takes the unit written after it ("지름 6cm 높이 45mm"), 3 digits for mm; a pair under a shape word is a footprint ("육각형 약 11*10cm"). Measured on the 31 collected holders: 23 packages from their sizes (21 boxes and weights, 2 floors), all 23 among the 28 published. The Candle Accessories 100's review (2026-12-12, 13 of 38 drafts on the default box): a "사이즈 (cm)" header's cm holds for every row under it until a row of another label (재질, 무게, 컬러) or a long one, and each item's rows make one size, its widest footprint and its tallest height ("사이즈 (cm) / 지름 9.5 / 높이 1.5", 4788433987, 13 x 12 x 10 cm at 300 g -> 11 x 11 x 3 cm at 198 g, a set of 4 $164 -> $144; "윗 지름 5 / 밑 지름 5.8 / 높이 10"; a cloche's "받침 : 지름 9.5 높이 1.2 / 뚜껑 : ... / 제품 전체 높이 9", 4341026719); an item starts at a name row ("S", "롱 필라") or at a row of a whole size, and a label may carry a bracket ("외경 (테두리 포함) 9"). Sizes are bound to the variants by the item their option names before the letters (`bind` "names"): a name row of the block, the words before a row's "/" or ":" ("A type / 지름 약 9cm, 높이 약 1.5cm", 4799174136), a numbered OCR row of names over the row of their sizes, cell by cell (Pepe Mood's collections 5477685387, 5144244265: the same words, else the same number and alike words, "6.툴립" for "6.튤립", else one inside the other; a variant named by none keeps its default). A flat kind's (tray, coaster, mini_dish, plaster_tray) stated diameter is its whole footprint, its height the kind's (4789545981's 10.5 cm Royal Tray: 20 x 14 cm -> 12 x 12 cm). Never read either: a plate's hollow ("오목한 곳 지름 5"), a candle named before a bracket ("긴막대초(지름3.5cm)"), a range with a dash ("지름 약 7-8cm"). On the 69 collected holders the change moved only the 19 drafts of the review's job. The review of the 63 of 24 new sources (2026-12-12, about 40 on the default box): sides by their letters ("(W) 15 (L) 15 (H) 6cm"), a base's diameter (밑면, 밑지름) a footprint, a total length (총길이) or a thickness (두께) a height, "가로넓이" a width and a width on the row under a whole size widening it, a length (길이) beside a width the other footprint side, a depth (세로) kept in its slot so a block's 가로 / 세로 rows merge; openings also worded 입구직경, 홀 직경, "Hole Size"; a footprint under 2.5 cm is no holder's; a cross-sell's rows ("함께 사용하기 좋은 추가 상품", to the next size label or numbered name) are other goods'; a lone 너비 a diameter under the spec row 형태 원형; a "size" or "[ 사이즈 ]" header without (cm) a block whose rows keep their own units, a "종류 / 사이즈(cm)" header too, a row naming its own item ("베이직 M : 지름 10", "홀더 - 지름 ...") an item of its own, a short row with no number names the rows under it; bound by a colour in the item's bracket, by "선택N)" in the options' order, by the option's first word ("펌킨-브라운" -> "펌킨 캔들홀더"); a named size may be a whole footprint only, and a variant no name fits takes the page's one unnamed whole size; a diameter alone narrower than the one whole size is its part (a cup). A flat kind (now with plate, read before ceramic) takes two stated footprint sides with its own height, and a pair read as diameter x height whose height is 5 cm or more as its two sides (`FLAT_PAIR_MM`).

A candle's stated size (`holder_measures.bind(..., candle=True)`, `transform.CANDLE_SIZES` = 50003353,
`CANDLE_SIZE_KINDS` taper, pillar, tealight, votive, mini; 2026-12-12, the Tapers pilot of 30's review): the
same reader reads the candle's own size ("크기 약 3.2*12cm", "사이즈 : 지름 4.3cm 높이 16.3cm"), never a holder's,
a stand's or a dish's line, a weight times a count ("13g*50P"), a phone or a post code, the parcel banner. A
line listing sizes after one label, each after "/" or "|", is one size each ("Dimensions / 7 x 13/7 x 20/7 x
25.5 cm", "M (2 x 11CM) /L (2 x 22CM)", "소-58 x 58 x 168mm | 대 | ..."). Bound by names (a row's words before its
size: "굵은 트위스트 약 1.9*18cm" by the option 굵은), by letters, by the size words in order (스몰 / 미디움 / 톨, Small /
Medium / Tall; of two sizes a Tall one the larger, the plain one the smaller), else none (never the largest for
every candle). The box: the size + 15 mm each, only over category defaults and never a pack's (a counted variant
keeps its pieces' grid: the wrap once, not per piece). The weight, only where the page states no gram at all:
wax 0.85 g/cm3 in pi / 4 of the box (a cube 1, a mini figure 0.5), inside the kind's low-high. A gram the weight
reader leaves ("용량 약 10g", "[ 무게 ] 45g", "(70g)") keeps the kind's weights: the reader should take it (to do).
Measured: 31 products moved, 36 before the review's fixes (a workflow checked each against its page: 29 better,
the 7 worse or wrong fixed: a stated gram replaced, a cube as a figure, 가는 / 굵은 and Decor / Tall bound wrong,
a 50-pack's pieces boxed one by one).

### A candle in a vessel (`jar_measures.py`, table version 43, the owner 2026-12-09)

"Отдельное правило для свечей с банкой, тк они тяжелее". A seller states the wax, never the jar ("570g", "240g
폭8.5cm 높이7.5cm", "90g (용기 제외)"), so a jar's package was its wax + 100 g: Lumie's 630 g large jar billed as 730 g,
about half of it. The row's `vessel` block (50003353) weighs the jar of the kinds it lists (container 100 g of packing,
small_jar 70 g, seller_set 150 g only when its words name a vessel): package = wax + vessel + packing, the vessel
`base_g + per_wax x wax` by its class, read from the title and the variant, else (2026-12-11, the Gifts pilot review)
the spec rows too (PRESH 7738242337's 모델명 "통조림 캔들"; never a 브랜드 row "르미에" over a title's 홈캔들), in the
block's order:

| Class | Words | Vessel | Check |
|---|---|---|---|
| tin | 틴, 틴케이스, 틴캔, tin, 캐니스터 (Ohzeti's paint cans), 스틸, 깡통, 통조림 (2026-12-11: PRESH's steel tins) | 25 g + 0.15 x wax | 240 g: 61 g |
| ceramic | 도자기, 세라믹 | 80 g + 0.8 x wax | 370 g: 376 g |
| thick_jar | 라지자 / 미듐자 / 스몰자 / 미니자, a glass lid, jar, 양키, 아이엠캔들, 르미에 (not its 컵캔들 / 홈캔들) | 90 g + 0.65 x wax | Yankee's 623 g Large Jar: 1.13-1.16 kg boxed, 10.7 x 10.7 x 16.8 cm (its retailers, read 2026-12-09) -> 1.21 kg, 10.5 x 16.4 cm |
| glass (the default) | a plain tumbler, 컵캔들, 홈캔들, 텀블러 | 60 g + 0.45 x wax | Ein.D's 460 g in 7 x 13 cm: 267 g |

The product weight is the candle in its jar (wax + vessel), so `pack_of` adds a jar per piece (Lumie's 3 x 570 g:
3.19 kg). The sides, where they are the default: the jar's stated size + 15 mm, else its shape from the wax (the
class's aspect, fill, walls and lid). New readings: an ounce count is the wax ("소이 3온즈" 85 g, "4oz" 113 g), and a
line of the description or its images that states the jar's size ("폭8.5cm 높이7.5cm", "지름 6cm, 높이 6.5cm",
"가로7cmx높이13cm", "6.7*3.5cm"), its weight beside it the wax when nothing else states one (`piece_from`
variant_oz / title_oz / jar_size_line); of several sizes on a page the one beside this wax. Limits
(`vessel.limits`): a wax outside 30-1500 g is not used (the default stays); a size outside 40-160 mm across or
25-250 mm high, or one the wax cannot fit or fills under a fifth of, or a line of a bag or a box (three numbers,
쇼핑백, 박스), is not the jar's: the shape then; one square triple a x a x b on a line is the jar's own size, and a
wax the line labels (왁스중량, the OCR's 확스) is its wax (M_OBJET.STORY's "가로*세로*높이 (8 x 8 x 6cm) / 180g
(확스중량 100g)", 8824386665; a thick plaster cup fills about 23 % of its 9 cm cube, 11323404314; 2026-12-10, the
Sculptural 100 review). When that line also states the whole candle's weight ("180g (확스중량 100g)", "240g(용기포함)
왁스중량120g", "470g(용기포함)왁스중량250g"), the product weight is the whole, the vessel the whole less the wax and the
package the whole + the kind's packing (180 / 280, 240 / 340, 470 / 570 g; `jar_measures.stated_whole`,
`parts.whole_g`; one label and one other weight on the line, the whole above the wax, one such pair on the page, never
a set's parts); the wax + the class's estimated vessel only when no whole is stated (round 2 of the review, was 205 /
305, 234 / 334, 422 / 522). A unit-less square triple on a line labelled as a size (size, 사이즈, 크기, 가로*세로:
"size/중량 / 다육이_가로*세로*높이 8*8*8 (확스 100g)", 11751482064) is the jar's in cm, kept only inside the limits
above (`_BARE_TRIPLE`); never a range ("14*14 * 22~31cm", a warmer's stand), a 가로*세로*폭 (a bag) or a triple
under its box's label row ("BOX SIZE" / "15cm x 15cm x 10cm"). A row naming its design before "_" (다육이_ /
선인장_) is the jar of the variant naming that design only, a variant naming none takes none of them (round 2:
11751482064's 선인장 variants had taken the 다육이's 8 cm jar as the page's one size), and the wax that row labels is
theirs over the weight handed in (`jar_measures.design_wax`; "(확스 130)", a labelled wax closing its bracket, is
grams; 2026-12-10: the 선인장 variants 130 g, 248 / 348 g in a 115 mm cube, were the page's 100 g, 205 / 305 in the
shape's 99 x 74 x 74); a size whose own line states this wax is the jar's even under a fifth full (the plaster
cactus stands above its pot: 18 % of its 10 cm cube); a size labelled as the product's (사이즈, 크기, size, on its line
or the label row above), the page's one size inside the limits, its line stating no other wax, that the wax fits
in but fills under a fifth and at least a tenth of (`vessel.limits.floor_fill`), is a floor under the jar's shape:
each side at least it, the vessel the class's for the wax that size holds by its shape (`jar_measures.floor_size`,
`held_wax`; `size_from: stated_floor`, the sides confidence 2; 2026-12-11, the Gifts pilot review: Pepe Mood
11864142184's glass pumpkin box "사이즈(cm) | 8.5 x 8.5 x 11.5", 95 g filling 16 %, 306 / 406 g in 130 x 100 x 100
mm, was 198 / 298 g in 97 x 73 x 73; a stated whole keeps its vessel, a set's parts take no floor). At the change
(table version 45, measured on a copy of the shop's 521 products) only the two products of the review moved: PRESH
7738242337 441 / 541 -> 282 / 382 g, 198 x 88 x 66 -> 195 x 68 x 68 mm, and 11864142184. A package over 2.5 kg keeps its number and carries the flag
`jar_heavy` to look at; a wax outside the limits keeps the kind's own packing and its raise (a 2 kg candle is never
left at 750 g). 세로 is the height only where no 높이 is written (가로 x 세로 x 높이: a depth). A jar size word is a
word of its own (미니자, 라지자캔들; never 미니 자몽, 라지 자스민). A seller's set of named parts weighs each part in the
vessel its own words name (Lumie 9826059639: the 컵캔들 as glass, 1764 g; the code review 2026-12-09). The defaults when no wax is read: container a 400 g tumbler, 750 g, 14 x 10.5 x 10.5 cm (was
550 g, 11 x 10 x 10), small_jar 350 g, 11 x 8.5 x 8.5 cm (was 250 g). The numbers are the agent's from the lens of the
146 Jar Candles products, their OCR and spec rows; to restamp from the first parcels.

Another shop or category with sets: a `SetRule`, a piece row with its kinds, and its leaf in `PIECE_G` when its pages
write the piece's weight in grams.

## Known limits

Left as they are (2026-11-10). A table is not bound to a variant: of several whole tables the lightest
stands for every variant (the S세트 variants of 11659201020 and 5543663553 get the R row, about 300-350 g under;
the two women's variants of 7674852369 get the men's twelve clubs). On a page of several models the bag's
weight may be another model's bag (12696567111: the XR24 stand bag's 4.1 kg on the XR26 set) and the longest
driver stands for every variant. The median is the page's, also of clubs that are not in the set (12965394174:
the add-on woods and utilities; 7583123963: no iron's weight is read).

The owner's rule on parts (never summed) holds for the
seller's candidates (`specs.measures`); for the composition, summing the items is the point. Read as facts and no
field's since 2026-11-10: a product's size, the bag's length, mouth and sides (the box's sides are the baseline's;
7583123963 states a bag of 130 cm in total where the driver + the margin gives 1230 mm).

## Notes on the product

The package notes (they never hold a product):
`measures_from_images` (fields no longer today's: stated in the images or the typed text, or composed; per variant count),
`weights_bound` / `weights_unbound` (the stated weights bound per variant / variants left at the heaviest: [Stated
weights bound to the variants](#category-defaults-category_measuresjson)), `set_parts_sum` (the variants whose set
weighs its parts' sum; they leave `weights_bound` / `weights_unbound`: [One piece, the source of the
sets](#one-piece-the-source-of-the-sets-2026-12-06-candles-50003353)), `description_images_missing` (switch on, no
sidecar; never holds), `description_images_stale` (the sidecar was read from other links, an older collection:
not used; run the stage again).

## The images' text, read by `describe.py`

Checked by eye against the images (2026-11-07, 20 live sets): prose reads near-exact, spec tables ~95 % (a digit
lost now and then, a degree sign read as 0), small lettering on photos poorly; the rows as read are not a text yet.
`run_transform` turns each product's current sidecar into clean Korean blocks (`description_image_text.py`) and
writes them for `describe.py`, which reads the Korean blocks itself (the owner, 2026-11-10: the images' text is not
translated; nothing writes `description_images.en.json` any more, [TRANSLATION.md](TRANSLATION.md) Decisions). Fixed after the 100-run check (2026-11-08): a
cross-sell cut starts only at a heading (a sentence cut 292-330 rows of three Sterna listings' spec sheets), a table
heading or row repeated in another table is kept (only a slice overlap is a repeat), short flex rows ("R / D1/296")
are table rows, and a store banner's address, hours, services and map labels are cut:

```
scripts/output/shops/<shop>/translation/<product id>/
    description_images.ko.txt    the blocks to read: a header (format, sha256), then "[b01 text image 1]" / "[b02
                                 table image 3]" and the block; table rows are cells "a | b | c"
    description_images.ko.json   {format: description_image_text/1, product_id, key, sha256, blocks: [{id, kind:
                                 text | table, image, text}]}
```

**One flag** on every prepared product says where it stands; `describe.py` (and any checker) reads the flag,
never the folder: `product.description_images_text = {state, blocks, chars, sha256, dropped, ko, en}`, `state`:

| state | meaning | `describe.py` |
|---|---|---|
| `off` | the category does not read its images | no images' text |
| `not_read` | it does; description_images.py has not read this product's current links | no images' text (run the stage first) |
| `empty` | read; nothing left (photos, the shop's own blocks) | no images' text |
| `to_translate` | `ko` written: the normal final state (the name is older than the 2026-11-10 decision) | reads the `ko` blocks |
| `translated` | an old `description_images.en.json` with `source_sha256 = sha256` (written before 2026-11-10) | reads the `ko` blocks, as above |

What is cut (counts per rule in `dropped`): rows repeated in the product (slice overlaps), low OCR confidence (<
0.6), fragments and photo labels ("B4", "POWER TRAJECTORY"), prices (KRW, yen), contacts (phones, addresses, URLs),
the shop's terms (delivery, returns, orders, A/S), store info (branches, hours, channels, events), legal notices,
promotions and dealer claims, everything after a cross-sell heading in an image, an image that is mostly the
shop's own notice, and the page text's sentence rules (description_clean.clean: greetings, store claims, ...).
Kept since the travel covers' pilot of 30 (2026-11-28): a row that is only a weight or length ("910g (±0.3g)",
10613233219: "g" is no word, it was a fragment; no "m", which is the rangefinders' distances and model codes); a size
or weight label with only measures down to 0.45 confidence ("사이즈 / 123cm / × / 48cm / × / 19cm" at 0.53,
10892203225); and in a notice image, its head up to the last spec row when 2+ spec rows (브랜드, 모델명, 소재,
사이즈, 무게, 원산지, ... ) come before the shop's first row (5896001477 SPEC.jpg above 주문과배송; 10655682668's
14 images stitched into one read image). On the shop's 4830 sidecars: 81 products, 265 rows more kept, none lost.

**Kept on purpose, for the agent who writes the description to leave out** (the owner, 2026-11-07: this step
gathers context; a little extra text is fine): screenshots of buyers' reviews that some sellers put in the
description images (13777887875: a "재팬잇 Customer's Real Review" banner with masked ids "ridb*", dates "25.10.23",
"사이즈:240", "175cm, 77~79kg", reviews of shoes and a cap). They read as text like the rest; they are never the
product's description or facts, and may name other products and buyers' body data. The instructions in every
`.ko.txt` / `.ko.json` say so.
A store's block repeated in several listings (a model's spec sheet) **stays**: its `key` (sha256 of its text, 16 hex)
is the same in each, `shared` says in how many of the store's products, and the translation step translates one key
once; `shared` is not part of the product's sha256, so another product's change never resets a translation. On the
20 live sets: 4369 rows -> ~500 blocks, ~60k characters. A degree sign read as 0 is put back in angle rows ("+1.00"
-> "+1.0°"). The `.ko.txt` header and the `.ko.json` carry the instructions for the translator (OCR faults to
expect, keep numbers / units / model names / table cells, do not invent, translate a key once) and the category's
glossary (`GLOSSARIES` by Naver category id; 50002788: 로프트각 = loft, 라이각 = lie angle, ...); neither is part of
the sha256.

## Measurements

Measured in memory on the 120 collected sets (2026-11-10; products per level, by the first variant):

| field | 5 | 4 | 3 | 2 | 1 |
|---|---|---|---|---|---|
| product_weight_g | 0 | 1 | 7 | 91 | 21 |
| package_weight_g | 2 | 1 | 5 | 91 | 21 |
| package_length_mm | 2 | 1 | 113 | 4 | 0 |
| package_width_mm | 2 | 1 | 0 | 97 | 20 |
| package_height_mm | 2 | 1 | 0 | 97 | 20 |

The 21 weights left to the default: the bag's state unsaid (20; 8 of them with no club count in the listing
either), no club count anywhere, in the listing or as a full table (1: 9266336330). The figures came from a one-off
research script over the 120, not kept.

The description images' slices: Measured 2026-11-07 on the 977 slices of the 50 golf
sets: 53 % useful (copy 26 %, spec tables 17 %, set contents 9 %), photos 30 % (cheap to read), store boilerplate
17 %.

## History

**The scale changed on 2026-11-10** (it was 1-3 since 2026-11-06: 3 stated with its kind, 2 stated with the kind
open or the binding worked out, 1 the default). Records written before the change carry the old numbers: collected
lines (`package` is computed at collection), prepared records of `format: prepared/4` and below, and what was
published from them; `prepared/5` is on the new scale. The transform puts a collected line's seller values on
today's scale from their own evidence (`package_measures.on_scale`: the old 3 is 5, the old 2 is 4), so one prepared
record never mixes the two.

**Table version 30 (2026-11-28, the review of version 28).** Bands only: the six folded-garment rows (50002797,
50002798, 50002799, 50002796, 50002802, 50002801) take a stated package weight up to 1350 g, their insulated kind's
high, no longer 1500 g. With version 28 the tops' central rose to 500 g, so `far_above_today` (3 x today's) let
1500 g through, and three tops took a cross-sold golf-ball box's notice "크기: 패키지: W21 x L15 x H10cm, 1.4kg"
(Kirkland's or Volvik's 24 balls under "합배송이 가능한 추가 구매 상품") as their package; two trousers had taken it
already. Every stated package weight of the six rows' 769 products is that 1.4 kg ball box (one of 2480 g was refused
already), so no real garment box bounds the band but the row's own. `defaults_version` stays 28 on each row. Measured read only (prepare()
per latest line, 5,064, against the same run on version 29): 5 products move, all live, the package weight 1400 g ->
the row's default (500 g tops, 630 g trousers): 13762280030, 9177463189, 5561386140 (50002796), 11017948766,
5815131892 (50002801); nothing elsewhere. The ball box's sides (210 x 150 x 100 mm) from the same line stay taken, as
before. No live product changes until the owner says so.

**Table version 28 (2026-11-28, the owner: ShopNShip ships in a box, "отправляет в коробке"; find out whether the box
doubles the billed weight and do it).** Every folded-garment row restamped from its mailer to a box trimmed to the
folded item (see "A parcel ships in a box" under the category defaults), the centrals the owner's, low and high moved
by the same amounts, the package weight + 150 g of carton (low, central and high), the product weight unchanged:

| Row | Was (central, package) | Now | Billed kg, step |
|---|---|---|---|
| 50002797 니트, 50002798 점퍼, 50002799 재킷 | 28 x 22 x 4 cm, 400 g | 31 x 26 x 8 cm, 550 g | 0.49 -> 1.29, 0.5 -> 1.5 kg |
| 50002796 티셔츠, 50002802 스커트 | 28 x 22 x 4, 350 g | 31 x 26 x 5, 500 g | 0.49 -> 0.81, 0.5 -> 1 kg |
| 50002801 바지 | 30 x 24 x 5, 480 g | 31 x 26 x 6, 630 g | 0.72 -> 0.97, 1 kg |
| kind `insulated` of the six | 30 x 24 x 6, 700 g | 33 x 27 x 10, 850 g | 0.86 -> 1.78, 1 -> 2 kg |
| 50002816 레인코트 | 28 x 22 x 5, 450 g | 31 x 26 x 6, 600 g | 0.62 -> 0.97, 1 kg |
| its kind `suit` | 32 x 26 x 8, 850 g | 33 x 27 x 10, 1000 g | 1.33 -> 1.78, 1.5 -> 2 kg |
| its kind `light` | 24 x 20 x 4, 280 g | 26 x 21 x 5, 430 g | 0.38 -> 0.55, 0.5 -> 1 kg |

So a box does not double the price, but it raises the billed weight up to 2.6 times for a plain knit: the grid's
first steps are close together (0.5 kg 42.49, 1 kg 48.51, 1.5 kg 58.10, 2 kg 62.70 USD), so at x1.10 a price moves
0-20 USD (a knit at 69,000 KRW $179 -> $199; a top at 99,000 KRW stays $219). Their `defaults_version` 28. 50001740
(the maker's shoe box) and 50002791 (a carton) are boxes already; 50002793 keeps its numbers and `defaults_version` 27,
only "mailer" in its basis is now "box". Measured read only on the shop's state (the last `published.jsonl` row
`published`, each prepared variant quoted again with only its `category_default` fields at the new centrals): of 770
live apparel and rainwear products, 560 would be repriced (423 ACTIVE), the sum of their lowest prices +8,120 USD;
none is repriced until the owner says so (OWNER_RULES rule 1).

**Table version 20 (2026-11-25, the owner: "Все рекомендации").** 50002816's kind `suit` read narrower (a seller's
search keyword 레인슈트 / 세트 is no suit; see the 50002816 paragraph under the category defaults): the words of a
kind only, no number moved, so the row's `defaults_version` stays 19, as version 10's bands kept 9 (a raise would
have restamped 37 rainwear products' defaults 19 -> 20 with no number changed, and the stamp travels in the package
metafield). Measured on a copy of the shop: 6 products move, 9595746260 and 10603405721 (3 variants) to light,
10608961987's skirt-only variant to light, 13415919469, 11428436186 and 8785829126's 45 coat variants to the row's
coat; nothing else.

**Table versions 18 and 19 (2026-11-24 / 25).** The row of 50002816 레인코트 (golf rainwear) with its kinds `suit`
and `light`, its `defaults_version` 18; reviewed on the 30 pilot drafts (a coat 350 g in a 28 x 22 x 5 cm mailer, a
poncho or rain skirt 200 g in 24 x 20 x 4 cm, a suit kept), its `defaults_version` 19.

**Table version 13 (2026-11-20).** The row of 50002798 점퍼 (women's golf windbreakers): the knit's values on the
owner's delegation (a shell packs as small as a knit): product 150 / 350 / 800 g, package 300 / 400 / 900 g (plausible
300-1500 g), box 25 x 20 x 3 / 28 x 22 x 4 / 35 x 25 x 8 cm; kind `insulated` (기모 / 방한 / 퀼팅 / 하이브리드 / 보온 /
후리스 ...: the knit's 0.7 kg, 30 x 24 x 6 cm). Its `defaults_version` 13; the other rows keep theirs.

**Table version 16 (2026-11-22).** The row of 50002802 스커트 (women's golf skirts and culottes): the tops' box and
kind, a skirt 120 / 200 / 500 g. Its `defaults_version` 16; the other rows keep theirs.

**Table version 17 (2026-11-23).** The row of 50002801 바지 (men's and women's golf pants): a folded pair in the tops'
mailer, 30 x 24 x 5 cm, product 250 / 380 / 700 g, package 350 / 480 / 900 g, the skirts' kind insulated. Its
`defaults_version` 17; the other rows keep theirs.

**Table version 15 (2026-11-21).** The row of 50002796 티셔츠 (women's long-sleeve golf tops): the windbreakers' box and
kind, a lighter top (product 120 / 250 / 600 g, package 300 / 350 / 800 g). Its `defaults_version` 15; the other rows
keep theirs.

**Table version 14 (2026-11-21).** The row of 50002799 재킷, the same section as 50002798 (the owner's decision): its
values and kind. Its `defaults_version` 14; the other rows keep theirs.

**Table version 12 (2026-11-20, the owner's word on the pilot report).** Row 50002797 gets the kind `insulated`
(`match` 방풍 / 다운 / 구스 / 덕다운 / 패딩 / 충전재 / 솜털 / 웰론 / 하이브리드 in the title or the variant): a
windproof-lined, down or padded knit, product 450 / 600 / 1000 g, package 500 / 700 / 1200 g, box central 30 x 24 x 6
cm (0.864 kg volumetric: the tariff's 1 kg step, about +10 USD); 10 of the 30 pilot products are such (9717223659
states 673 g). Its `defaults_version` 12; the other rows keep theirs.

**Table version 11 (2026-11-19, the owner).** The row of 50002797 니트 (women's golf knit cardigans, a folded garment in
a mailer): product 250 / 400 / 800 g, package 300 / 400 / 900 g with a plausible band 300-1500 g (the owner: a parcel
is never under about 0.3-0.4 kg; a stated value outside is not taken), box low 25 x 20 x 3, central 28 x 22 x 4
(0.49 kg volumetric: the tariff's 0.5 kg step, 42.49 USD), high 35 x 25 x 8 cm. Its `defaults_version` 11; the other
rows keep theirs, so no other product moves. No kinds, no baselines (sizes and 2-piece sets are not told apart yet).

**Table version 10 (2026-11-18, the review of the 100-chipper scroll; the agent on the owner's delegation).** Bands
only, row 50002784: `product_weight_g` 300-650 -> 350-600 (the 51 club totals the 217 collected chippers state are
358-582.5 g; MYKUJA's Amazon "Item Weight 330 Grams" is the head, as MAZEL 11775287147 types "헤드 무게 330g";
13492844017's "Item Weight 0.64 kg" a shipping weight), `package_weight_g` min 350 and `package_length_mm` min 850
(the lightest stated club 358 g, the shortest 32 in = 813 mm: rockible 13261416672's Amazon "Item Package Dimensions
13.77 x 5.9 x 2.75 inches" / "Package Weight 0.3 Pounds", 350 mm and 136 g, cannot hold its 90 cm club; its box is
refused whole, `box_not_whole`). The maxima 5000 g and 1500 mm only close the band (the stated boxes are 960-1000
mm). `defaults_version` stays 9: no default is restamped. Measured read only (`run_transform.run(cache=False)`, every
write suppressed, 3,390 latest lines, against the same run on version 9): 6 products move, all 50002784, nothing
elsewhere: 13261416672 (withdrawn, `hold:`) its four package fields to the defaults ($139 -> $259 on the default
box); the product weight of 13551983071 and 13492844017 (published drafts, 2 variants), 13325891959, 13037712071 and
13037712605 (never sent) to the 470 g default. No published price moves (the price reads the package weight and the
box only); the two drafts are sent again only on the owner's word. Fixtures 13261416672, 13551983071.

**Table version 9 (2026-11-18, the chipper review; the agent on the owner's delegation).** Row 50002784 measured: 33 of
the 59 collected chippers state the club's total (notice, spec rows, description, the images' OCR), one median per
product: min 358, p10 395, median 465, mean 472, p90 545.5, max 548 g; the product weight 430 / 500 / 600 -> 380 /
470 / 560 (5 of the 33 were under 430). Stated club lengths: median 34.75 in, longest 35.75 in (908 mm): the length's
low 900 -> 920 (central 960 and high 1000 kept). `plausible: product_weight_g 300-650`: 7004743758's notice "중량:
962g" (a UK import's shipping weight) and 13478213249's Amazon "Item Weight 0.68 Kilograms" (the shipping weight in
these imports) are no longer the club's. The package weight 800 / 1000 / 1300 and the box sides stay the owner's (one
stated box only, 12181419107's 12.5 x 12.5 x 100 cm); the price reads only the package weight and the box, so no
price moves (the lever is the box sides' confidence: one box measured by the owner would take about $100 off each
chipper). The row's `defaults_version` 9, the others keep 7; the band reaches the lines collected before it
(`current_bands`). Measured read only (`run_transform.run(cache=False)`, every write suppressed, against
`prepared/products.jsonl`, 3,232 lines): all 59 chippers' defaults restamped (product weight, the length's low,
`table_version` 9), the two stated weights above refused; outside 50002784 one product moves, 13595174592 (50002787,
withdrawn) whose "Item Weight: 4.54 g" falls out of the junior row's band of 2026-11-17 and takes its 3500 g default.
No price, SKU or status changes.

**Table version 8 (2026-11-18).** The row of 50002784 치퍼 (the owner, sold as single chippers, one club of 34-35 in):
one chipper in a club box, no bag, 96 x 11 x 8 cm and 1000 g central, the product about 500 g (low / high the
agent's range: product 430-600 g, package 800-1300 g, length 90-100 cm, sides as 50002783's `single_club`). One
default, no kinds, no plausible band, no baselines (one club, no set). At level 1 (x2.50) the box prices a 35,000 KRW
chipper at $259, 90,000 KRW at $329, 250,000 KRW at $539 (`shop_pricing` quote, billable 1.69 kg). Every row now
carries `defaults_version`, the version its defaults stamp (`table_version`, `package_measures.row_version`), raised
only with that row's own fields or kinds: the version alone would have restamped 92 prepared products of the other
rows from 7 to 8 with no number changed (`current_defaults` stamps a default whose numbers moved since its
collection). The four rows before carry 7, what their restamped defaults had; 50002784 carries 8 (9 since its measured
row, version 9 above). Measured
2026-11-18 (read only, all 3,173 latest lines prepared afresh with their sidecars against `prepared/products.jsonl`):
all identical.

**Table version 7 (2026-11-17, the wedge-set review W8).** The first `plausible` bands (50002783, 50002787), the
50002783 count kinds `two_wedges` / `four_plus` (`lofts`) and its `compose_by_count` block; a box refused whole on
the server path too (C11, kept (owner delegated, 2026-11-17): 13372006463's 945 x 51 x 25 mm box refused, sent at
$639 by the 50002783 default box); kilograms / pounds in the description for 50002783; the typed label / value lines (50002783
only: in 50002787 they would have moved two published junior PGM clubs, 10259486834 $749 -> $219 and 10259500908
$309 -> $209, through "패키지 치수" / "100*12.5*12.5cm"; widening waits for the owner). A default
whose numbers did not change keeps its collected `table_version`; one that did (a two-wedge variant) is stamped 7
when prepared again (`current_defaults`). The server's own reading (`measures`: bullets, flex rows, split lines,
colour-only variants, a package weight under a club heading) reaches a product only when it is collected again;
measured 2026-11-17, outside 50002783 that will move 3 published 50002788 full sets' package 7000 -> 10165 g (composed,
dearer), 5 50002788 sets' product to 5.85-9.07 kg, 4 published 50002787 products' to 4082-4990 g, and give 5 junior
50002787 products a stated package of 3175-4990 g in place of the 4500 g default.

**The count and the box (2026-11-17, the resend review D1 / D2).** A weight the listing states once is checked
against each variant's count of wedges (50002783: [A weight against the variant's count](#a-weight-against-the-variants-count));
no product weight is kept above the package (every category: [No product weight above the package](#no-product-weight-above-the-package)).
The `below_contents` flag stays only where the product weight is not the seller's. No table change (version 7).

**Tealights, votives and a bag of 50 (2026-12-12, the Tapers, Pillars & Tealights pilot of 5).** 50003353's kinds
tealight (14 g, 4.2 x 4.2 x 1.8 cm a piece) and votive (55 g, 5.5 x 5.5 x 6 cm), read before small_jar, container and
mini (version 49). The row's `pack` block counts "13g, 50개" (comma_g) up to 60 pieces and lays them in a block
(`grid`: the least volume with its longest side at most 30 cm, or the piece's own; a short stack stays a stack), never
a tube of 50 stacked on one side.

**Counts of tealights and votives, a tealight set (2026-12-12, the Tapers pilot of 30, version 50).** 50003353's pack
words `candle_n` (a count after 티라이트 / 보티브: "티라이트 4구", "티라이트 소이 캔들 6구 세트", "보티브캔들 3개 홀더 세트";
never a holder's "2구 홀더", never a set's "보티브4종") and `times_n` ("레몬 라벤더 X5"); the seller_set kind's `light`
fields (60 g in a 12 x 10 x 5 cm box) for a tealight set, a holder with its tealight; votive sets keep the set's 400 g.
아워글라스 (an hourglass) is no glass jar; 긴초 a taper.

