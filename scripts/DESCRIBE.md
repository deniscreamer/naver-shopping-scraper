# The product's description

How `describe.py` writes the English product description and which model writes it; split from scripts/README.md on 2026-11-16 (history: `git log --follow scripts/README.md`).

## How to use

| Task | Run | Then |
|---|---|---|
| What the model is given for one product | `.venv/bin/python scripts/describe.py <shop> --only <key> --packet` | compare with the rules below ("Before") |
| Describe new products (paid calls) | `describe.py <shop> [--limit N]`, or a job with `--publish --describe` | the summary line `N described: {ok, trimmed, fallback}`; each non-`ok` row names what was cut and why |
| One description reads wrong | read its row in `shops/<shop>/translation/descriptions.jsonl` (`dropped`, `conflicts`, origin) | a rule or prompt: skill `prompt-change`; one product: skill `fix-a-product` |
| A product already in the store | `--published` or `--only`: the next `publish.py` sends it | the owner's go-ahead first ([OWNER_RULES.md](OWNER_RULES.md) section 1) |
| A prompt or model change: measure it | a few products not in the store, `--only <key> --force`; read the sample | a dated line under "Which model writes the descriptions" (a model) or in the profile's paragraph (a prompt) |

`ok`: as answered; `trimmed`: something cut by the checks; `fallback`: no intro left, the title as one sentence.

## The product's description (`describe.py`, the owner 2026-11-10)

```sh
.venv/bin/python scripts/describe.py fairwardgolf [--only <key>] [--limit N] [--offline] [--packet]
.venv/bin/python scripts/job.py new ... --publish --describe      # each product described right before it is sent
```

A minimalist English description in HTML for Shopify's own body (`descriptionHtml`; no metafield, no SEO
description). One model request and one answer per product, through translate.py's client (the same key and models;
the order Claude first unless `TRANSLATE_PROVIDERS` is set: 2026-11-18, the translation moved to gpt-6.1-terra first,
the descriptions were not compared) at this stage's own effort: `high` with thinking on (`DESCRIBE_EFFORT` in .env changes it);
no fix rounds. Why not the translation's `low` without thinking: checked 2026-11-10 on 35 descriptions against
their sources, 15 had a wrong club list or count, a fact of one choice told of all, or a lost "no bag" sentence;
the answer needs the sources compared and the clubs added up ("Which model" below). The script works before and after the request:

- **Before** (`packet`): what is sold goes first (the facts and the options of the variants we publish, the free
  required choices; a multi-pack's "Pieces per order: n", the product's `pack`, 2026-11-28: the buyer receives n,
  said in the intro and listed in `included` where the profile has it; in a shop that sells a pack in sets of whole packs (`shop_pricing.set_rule`, Choux, 2026-12-10) "One pack holds n pieces" and never what one order brings, the store's "You receive ..." line says that; since 2026-12-11 (the Home Scents pilot of 30: AN.J 11003045789 "5-Pack contains 5 scented sachets" under "You receive 15, 30 or 45 pieces") one piece is described, never what a pack or an order holds, and `set_pricing.piece_intro` takes such a count out of a stored intro at publication (PRICE.md "Sets"); the system prompt unchanged), then the English the shop already shows (title, brand, spec rows, option values: the
  description names the product as its title does; the spec rows are the prepared ones, the seller's after the
  owner's corrections in `<shop>/specs_by_owner.json`, so run `translate.py <shop> --offline` before; a template row
  the owner has not corrected reaches the description: 12748958200 / 12748958492 say men's, 2026-11-18), then the seller's typed text and the OCR blocks of the
  description images in Korean, and, in a section of their own, the tables read from those images (digits are
  lost in them, so a figure only a table gives is not stated; but the seller lists the set's clubs there, and the
  Naver spec rows are often wrong about them; one or two rows of mostly Korean words are text in columns, e.g.
  "여성 | 카본10pcs | 클럽만"). Left out:, a block headed by an offer of a paid extra or a gift (a line naming an extra
  inside another block stays with its label: the label is what tells the model to leave the item out), an image of
  buyers' reviews (masked ids), every line on the country of manufacture. A gift among the facts or the free
  choices is listed under "Gifts of the seller: never mention", not as what is sold. Notes the transform already made about the listing (other
  configurations sold, paid extras, gifts, several products in one description) are passed as one line each. A
  size fact of one free size (사이즈: F / FREE / 프리) is left out for a profile that is not a garment's (no
  `no_measures`): "Size: F." was a stand bag's only highlight (13767342130, the stand-bag 100 review, 2026-11-27;
  2 golf sets carry one too). An OCR o for a 0 inside a number of the packet ("Polyester 1oo%") counts as the 0 when
  the answer's numbers are checked (5047779360: "100% polyester" had been cut).
- **Origin** (the owner: keep the country): decided by the script, not the model. The 원산지 row and every
  "제조국 / made in" line of the texts name one country: `Origin: made in <country>`. They disagree or hedge
  ("may differ", "not Japan", "and others", "미국 외 3국": the USA and 3 other countries, 2026-11-24), or the row names a country the table does not know: `Origin: do not
  state`, the reason in the report. Of the first 105: stated for 66, silent for 28, no source for 11. After the
  answer any other country in the text, in any wording ("Japanese-made", "a product of China"), cuts that
  sentence; "Japan-market model" is not an origin. "국산" / "국내산" / "국내생산" / "국내제조" (domestic) is Korea, only at a word's
  start (중국산, 외국산 are not) and never of a material ("국산원단 수입완제품": Korean fabric, an imported
  garment): the owner, 2026-11-19. 106 products had a 국산 origin row; the 52 of them published whose description
  changed (46 live, 6 drafts) were described again. The garment countries (2026-11-21, the second windbreaker
  pilot: a care table's "미얀마" was no country, so the row's Japan stood alone and Callaway 11092759396 said "Made in
  Japan"): 미얀마, 방글라데시, 캄보디아, 스리랑카, 파키스탄, 필리핀, 튀르키예 and their English; never 인도 (인도어, indoor) nor
  터키 (터키블루, turquoise) in running text: 터키 is Turkey only as a whole 원산지 / 제조국 row or cell ("터키", "터키산",
  never 터키블루 / 터키석), "Turkey" / "Türkiye" only as the first word after "made in" / 제조국 (2026-12-02, the headcover
  pilot of 5: 8505137539, row 터키 and "Made in Turkey", had been "hedged"). The stand-bag 100 review, 2026-11-27: "일본 외 제 3국" / "미국외제3국" (a third
  country, with or without spaces), "외 제", "<country> 외" (and others) hedge (10150247633 had said "Made in
  Japan"); a row naming a purchase agency (구매대행) names no country; in a profile with `agency_origin`
  (stand_bag) a product with the note purchase_agency states its row's country only when a 제조국 / made-in line of
  the texts names it too, else `origin not stated (agency row)` (Nike 9423158191 "미국구매대행", 13488140075 and
  13454840028 "일본산(수입산)": 24 of the stand bags, 16 of them China rows that may well be right; the other
  categories keep their rows: there the note, mostly from the KC agency text, would have silenced 134 products); a
  국산 row beside a seller's text on an import (공식 / 정식 수입, 수입사를, 병행수입; not a material's "수입 원단", a
  template "수입자명" nor a denial "병행수입이 아닌") is sources disagree (PXG 12134447554; also 2 Honma golf sets, 1 pair of shoes).
  The travel-cover pilot of 30, 2026-11-28: a 원산지 row "기타국가" / "기타" (another country) names none, so the
  texts' 제조국 line decides (10194285148 "제조국 / 중국" had said "Imported."; 11 products of all categories gain their
  text's country, the rest stay silent with `hedged`); in a profile with `addon_cards` (travel_cover) on a listing
  with the note paid_addons_left_out, an image block whose 제품명 / 상품명, the brand taken off both, shares no
  2+ syllable word with the Korean title, unspaced either way, is a paid add-on's card and sets no origin; a
  descriptor (여행용, 캐리어, 블랙) proves nothing, a header of labels ("상품명 / 사이즈/무게 / 색상") is no name
  (2026-11-28: 4729754555's own "루체골프오프형항공커버" is the cover's; a slipper gift that shares only 여행용, a
  same-brand glove "세븐힐스손등토시" are other items) (6807596609: a carrier strap's "제조국 / 대한민국" beside the cover's
  "제조국 / 중국 OEM"; golf sets keep theirs: their club cards' OCR-misspelt names, "테일러멘인드Qi1O", would read
  as other items). A country word in a name of the product's own title is no origin claim in the answer, in three shapes
  only: a character or team before it ("Captain America", "Team USA"), "National (Team)" after it ("Korea National
  Team"), a model code with a number after it ("T Frame USA 70"); never after "in" / "of" / "from" nor beside a
  market or product word (VOLVIK Marvel Captain America 10655682668 fell back to the title on "origin: USA"; VOLVIK
  Korea National Team Edition 11178849743). "Japan Import", "Set Japan Model", "Chinese Brand", "Pron Japan" stay
  claims (2026-11-28: any capitalised neighbour had taken 19 phrases of the shop's 4500 titles, 3 are names).
  A country word with capitalised words beside it in the product's own option values is a name too (`option_names`,
  2026-12-11, the Home Scents pilot of 30: Ohzeti 10187184809's scent "Type C (American Laundry)" had cut the scents
  line as "origin: USA"); a bare country value ("USA") stays a claim.
  In the six Home Scents leaves (packet `no_claims`, `_CLAIM_RE`, 2026-12-11: AN.J 4466842492 "Designed to repel
  insects, purify air and remove moisture.") a health or pest claim is cut: insect / mosquito / moth repelling, air
  purifying, dehumidifying, removing moisture, rhinitis, asthma, allergies, antibacterial, sterilising (the briefs'
  rule; elsewhere a golf towel "absorbs moisture", an insole is "antibacterial": 40 such fairwardgolf descriptions).
  There too a car as a use is cut (`_CAR_RE`: car, vehicle, automobile, dashboard, air vent, rear-view mirror; the
  same 2026-12-11 pilot: 18 of 25 drafts named cars, "an air freshener for closets, cars, bathrooms and kitchens", AN.J
  12334073986, 차량용 in its model name, a seller's search word; the shop sells no car freshener); a car that is one place of a list leaves the list and the sentence stays ("closets, cars, bathrooms" -> "closets,
  bathrooms": `describe.uncar`), a warning stays ("not suitable for vehicles", "keep out of hot cars": `_CAR_WARNING_RE`). The drafts written
  before stay as they are until the owner says otherwise (no description is asked again by this rule).
  A part's made-in is no origin (the rangefinders' pilot of 30, 2026-11-30: R2G MATE PRO 8210800246, row 기타국가,
  the OCR row "디스플레이 화면 | 2 Color OLED (Red & Green) | MADE IN JAPAN" had said "It is made in Japan."): a bare
  "made in" with a component (디스플레이, 렌즈, 패널, 화면, 센서, 원단, 소재, display, lens, panel) before it on its line,
  or in a later cell of a 3+ cell table row that is no 제조국 / 원산지 / origin cell, is skipped; a 제조국 / 원산지 label
  stays the product's ("소재:… | 제조국:중국") and so does a made-in in a row's first cell. Of the shop's 5252
  prepared products only 8210800246 changed (now none, `hedged`).
- **The answer**: JSON fields, not HTML: `conflicts` (points the sources disagree on: asked first, kept out of the
  text, shown in the report), `intro`, and the lists of the product's profile.
- **After** (`settle`): each intro sentence and each list item is checked alone (a sentence does not end after
  "Co." / "Inc." / "Ltd." / "Jr." nor between "No." and its number: "Detroit Golf Co. Premium …", 2026-11-17 C65): English only, no link, phone,
  price or markup, no shop talk (warranty, shipping, gifts (not the product's own gift set, gift box, gift bag or gift wrap, "gift-box" too, nor "as a gift": 2026-12-07), reviews, authenticity, parallel import), no talk about
  the listing ("per the specifications", "depending on the option", a seller's disclaimer "specs may differ"), never
  that batteries are included or come with the product (every product but one whose accumulator ships inside it,
  `power.battery_ships`, 2026-11-28: the warehouse takes dry cells out,
  power.py; `describe.batteries_included`, clause by clause: includes / comes with / supplied with … battery,
  battery … included, and in the "What's included" list any battery or cell ("2 x AAA batteries"), a "not" counting
  only when it is about the batteries, the review of 2026-11-28: "Not waterproof; includes two AAA batteries" is cut;
  "Batteries not included", "without batteries", "batteries sold separately", "runs on two AAA batteries",
  "battery-free" pass; one battery item hides the whole included list; a product with the note `batteries_removed`
  also gets the hint "The batteries are taken out before shipping: never say they are included." (one with
  `fire_starters_removed`, 2026-12-07: "Matches and lighters are taken out before shipping: never say they are
  included or list them among the contents."); the payload adds
  the battery note itself, PUBLISH.md), never a battery against the product's own power (`power.batteries`;
  `describe.battery_contradiction`, the review of the 92 published rangefinders, 2026-11-30: 5826453998 Mileseey
  PF260 is rechargeable but said "Takes one CR2 3V battery (not included)", read from a comparison table's other
  column, '전원 | CVR2충전 배터리 | CR2'): a built-in or rechargeable one names no dry cell (CR2, CR2032, LR44, AA,
  AAA, alkaline; CVR2 is none) and no battery left out ("not included", "sold separately", "without batteries"); a
  removable one is never "rechargeable", "built-in battery", "USB charging", "charging cable"; no power: not checked.
  Measured on the shop's 5335 description rows: 2 hits, 5826453998 and 5643181343 (MGCADDY Scope MS2, whose power
  says rechargeable from Naver's 충전식 picklist while its images say 'CR23V건전지': the power is what to fix there, the
  line comes back once it is removable). `rangefinder`'s brief reads a comparison table by this model's column only,
  and never says every model comes in every colour (11803151529 EENOUR VM1: the base VM1 is Brown only; the packet
  lists the options, not the combinations, so that stays a prompt line), every number is one the model was given or a club inside
  a range it was given (a tripwire, not a proof: a wrong number that stands elsewhere in the packet passes); in
  `wedge_set` (2026-11-17, C65) also the set's count, but only inside a count phrase ("set of 3", "3-piece",
  "3 wedges"): "a set of 3 wedges" was cut on about 25 wedge sets; a count added to the given numbers let a made-up
  "steps of 2 to 3 cm" through (11228451487). The count (`set_counts`, 2 to 6, never the buyer's picks): the
  distinct lofts (44-64) of the fixed facts when two or more ("Fixed: Size: 50 54 58 Degree Set" is 3); else none
  when a title offers a set or a single club ("Set or Single", 세트 또는 개별 / 개인, 싱글 또는), a loft range
  ("50-70도", not the list "52-56-60도") or names 5 lofts or more: that is the picker's menu, not the set (it let
  "a set of 6 wedges" through on 13488668518 and 13016433540; a wrong count of 4 to 6 on 29 of the shop's 906
  wedge-set packets; the accepted cost, 2026-11-17: a set of 5 or more stated as such gets no count
  either, Powerbilt X-Grind 12627651139, 12628336532 "5-Piece"), or a title names a loft above 64 ("69°", "72도": not counted, so the count came out low on 15
  packets, "set of 2" for 69 Golf 54°/60°/69°); else the distinct lofts of the title and the fixed facts when two or more ("52°/56°/60° GW SW"
  is 3, 13312222110), else the wedge names (PW AW GW SW LW UW). No country but the decided
  one. A failing highlight or intro sentence is dropped; a failing item of another list drops that list (half a
  list of the box's contents misleads; so does a clean list over its cap of 12). No intro left: the title as one
  sentence (`fallback`). Caps: intro 400 characters, an item 220, the whole text 1 500. The HTML is built by the script (`p`, `h3`, `ul`, `li`, text
  escaped, a line break between blocks).
- **What nothing checks**: a claim without a number that the seller did not make (the model explaining a term).
  The prompt forbids it; read a sample of `translation/descriptions.jsonl` when a category or the prompt changes.

A kind of product has a profile (`describe.PROFILES`: its Naver leaf categories, its lists with headings and
caps) and a brief (`prompts/describe/<profile>.md`: what each list holds, what a buyer of this kind of product
must be told). `golf_set` (50002788): "What's included" and "Highlights"; no bag or no putter is said plainly; a
non-conforming driver gets one fixed sentence; a version for the Asian or Japanese market is one highlight, joined
with the origin. `junior_clubs` (50002787, 2026-11-11): the same two lists, a single club or a set said in the
intro with the age or height range the seller gives. `iron_set` (50002670, 2026-11-14): the set's irons in one
item, the choice of iron count, shaft or flex in a highlight, 정품 / 병행 one highlight. `wedge_set` (50002783,
2026-11-15): the wedges by loft in one item, the choice of lofts, grind or shaft in a highlight, non-conforming
grooves (비공인) said as a limitation. `chipper` (50002784, 2026-11-18): one club, "What's included" of at most
3 items (the chipper with its loft and length, a cover the seller includes) and "Highlights"; double-sided said in
the intro, a chipper-putter never a putter included. `pants` (50002801, 2026-11-23): the skirts' lists with its own brief (men's, women's or unisex as stated; "pants", never "trousers"; a short / long length is an inseam choice, never shorts; no waist size). `skirt` (50002802, 2026-11-22): the tops' lists with its own brief (inner shorts, never "underwear"; no waist size). `long_sleeve_top` (50002796, 2026-11-21): the knit's lists with its own brief (a base layer is worn under a top,
never "underwear"). `windbreaker` (50002798, 2026-11-20; 재킷 50002799 too, 2026-11-21): the knit's lists and
switches with its own brief (jacket, never "jumper"; no protection no source states). `knit_cardigan` (50002797, the owner 2026-11-19): "Materials
& care" (the fiber content from the composition rows, the notice's ones sent as "# Fiber content", the care, the
origin or "Imported." when none is decided: the profile's `imported` lets that one item past the shop-talk check)
and "Highlights"; never a size or a measurement (the profile's `no_measures`: an item or sentence with cm / in / a
size word with a size after it or a Korean size is cut; "Choice of colors and sizes" and "2 in 1" pass, 2026-11-19). `travel_cover` (50002793, 2026-11-28): "Materials & care" and "Highlights", the size and own weight first; after the pilot of 30 its brief settles what the model had dropped as conflicts: the material row's material stands (an image's fibre may follow), the size and weight from the notice / spec row else the image's card (never both dropped, every side), 방수 against 생활방수 is "water-resistant"; no colours or option names in the highlights; 수납 일체형 "folds into its own built-in pouch", never "built-in storage". `boston_bag` (50002790, 2026-11-29, as the stand bags with `agency_origin`): "Materials & care" and "Highlights", the shoe compartment first, as the sources state it; 캐리어결합 is a sleeve for a suitcase handle, never wheels. `rangefinder` (50002814, 2026-11-29, `agency_origin`): "What's included" (the device, its case, strap, cloth; never a battery: the CR2 comes out, the hint says so) and "Highlights" (range, slope and its switch, pin seeker and jolt, display, magnet, weight, power), never an FDA, FCC or class mark no source states. After the pilot of 30 (2026-11-30): "What's included" holds 8 (6 of the 30 had lost the whole list over 6, boxes of 7-8 real items, 10860179554; still emptied over its cap, as every profile), never the retail box (박스 패키지, 제품박스), a sticker or a 별매 item, a gift only when it ships with every unit; never a tournament mode or legality unless a source says 대회 / 토너먼트 / 시합 / 경기용 ("can be turned off for tournaments" from a plain 슬로프 On/Off, 11563440666, 12088749121); a removable cell's type named in a highlight when a source names it, "Takes one CR2 3V lithium battery (not included)" (7086020231 told the buyer to fit new cells of a type it never named). `headcover` (50002819, 2026-12-01, `imported`): "Materials & care" and "Highlights" (the clubs it fits, the closure, the design, a set's covers); a character named only as a source names it, "officially licensed" only when a source says 정품 / 정식 라이선스 / 라이센스 / 공식 / licensed in words (the IP policy: TRANSFORM.md "Character IP"). `home_scent` (Choux Candles' six Home Scents leaves, `shop_pricing.CHOUX_HOME_SCENTS`, 2026-12-11): `default`'s list with a brief of its own, the description's share of the category brief (`prompts/categories/50003356.md` reaches the translation only): where it hangs (room, wardrobe, drawer, shoe cabinet), never for a car even when the seller writes 차량용, no health or pest claim, one piece described (the store sells them in sets). `candle_accessory` (Choux Candles' Candle Accessories, 50003354, 2026-12-11): `default`'s list with a brief of its own: what candle it holds, the material, sizes only as stated, no candle unless one comes with it (캔들증정), never matches or lighters, one piece described (sold in sets), never a candle maker's boilerplate on a holder, a seller's search words (jewellery tray, incense holder) no part of the product. A category without a profile gets `default`: the intro and highlights only. The common prompt
(`prompts/describe_system.md`) holds no golf rule or term (one quoted example of filler aside).

The answers are kept in `shops/<shop>/translation/descriptions.jsonl` (append-only; fields, HTML, what was cut
and why, conflicts, the origin decision, the model, the time; `generated: model` for a later Merchant feed, where
Google asks for AI-written text to be declared; `source_sha256`, the hash of the whole packet, and since 2026-11-19
`parts`, `{part: sha256}` of the packet's parts that exist: title, brand, sold, options, pack (2026-11-28), origin, hints, gifts, specs,
seller_text, images_text, image_tables, so `sweep.py` can say which part made a row stale). A product with a row is not asked again; a row whose source
changed is reported `stale` and kept (`--force` asks again). `publish.py` puts the row's HTML into the payload and
into the publish digest only when the product has a row, so a product without one keeps its digest. Products
already in the shop are skipped unless `--published` or `--only` names them: a new description changes the digest,
and the next `publish.py` run sends the product (the owner's go-ahead first, JOB_AGENT.md).

**Hand rows** (2026-11-19, none written yet): a description written or corrected by hand is a row appended to
`descriptions.jsonl` like a model row, with `by: review-<date>-<why>` (as a hand title row in `texts.jsonl`).
`sweep.py` never flags a product whose last row is one (SWEEP.md). `describe.py` does not know the convention:
`--force` on that key replaces the hand row with a model answer.

### Which model writes the descriptions (compared 2026-11-10)

The default is **claude-sonnet-5-5 at effort `high`** (the owner, 2026-11-10: fewer errors; `medium` was the
default for a day, see the note after test 2). Two tests stand behind the choice of the model; repeat them when a
new model comes out, and add its row here.

**Test 1, breadth: one product, every model.** The same packet (Bridgestone BG-100, 8958060680: a clean listing
with two traps, a spec row that drops the #6 iron and a driver loft tied to the shaft set; 2 requests a setting)
and a stress packet (Mutsumi Honma + TaylorMade mixed set, 6707956586: the sources disagree on the loft, the
irons and the shaft material; 1 request). Three blind judges a product scored each answer against a fact list,
0-10. Accuracy and coverage are "clean packet / stress packet"; the price is the list price of the tokens used
(input + output, thinking included), no cache discount.

| Model | Effort | Accuracy | Coverage | Errors that block publishing | $ per 1 000 products | Time |
|---|---|---|---|---|---|---|
| claude-haiku-5-5 | medium | 9.8 / 5.5 | 7.4 / 5.7 | yes (stress) | 1.5 | 10 s |
| claude-haiku-5-5 | high | 10 / 10 | 5.0 / 6.0 | no | 3 | 21 s |
| claude-sonnet-5-5 | low, thinking off | 8.4 / 6.5 | 6.0 / 6.7 | yes (both) | 16 | 4 s |
| claude-sonnet-5-5 | medium | 10 / 9.7 | 8.9 / 9.0 | no | 24 | 11 s |
| claude-sonnet-5-5 | high | 10 / 10 | 7.7 / 9.0 | no | 29 | 13 s |
| claude-opus-5-5 | low | 10 / 10 | 6.8 / 9.7 | no | 36 | 8 s |
| claude-opus-5-5 | medium | 9.6 / 10 | 5.3 / 7.7 | no | 49 | 14 s |
| claude-opus-5-5 | high | 10 / 10 | 8.5 / 8.5 | no | 62 | 19 s |
| claude-fable-5-2 | low | 10 / 10 | 8.5 / 10 | no | 67 | 9 s |
| claude-fable-5-2 | medium | 9.2 / 10 | 8.2 / 9.2 | no | 109 | 23 s |
| claude-fable-5-2 | high | 9.0 / 10 | 8.3 / 7.7 | no | 208 | 56 s |
| claude-fable-5-1 (legacy) | medium | 8.5 / 10 | 4.3 / 10 | no | 146 | 23 s |

Prices per million tokens then (input / output): Haiku 5.5 $0.10 / $0.50, Sonnet 5.5 $2 / $10, Opus 5.5 $4 / $20,
Fable 5.2 $8 / $40. The answer itself is about 400 tokens; the rest of the output is thinking, which is what a
higher effort or a bigger model costs. From Sonnet `medium` up every setting was accurate; the dearer ones bought
nothing on this task.

**Test 2, depth: 35 products, the three candidates.** The 35 products first described (golf sets, 50002788), each
written by the three settings from the same prompt; one blind checker a product compared the three descriptions
(letters shuffled per product) with the packet: `good` (every claim supported), `minor` (slips of wording),
`wrong` (a false, unsupported or missing fact that misleads), and a usefulness mark 0-10.

| | claude-haiku-5-5 high | claude-sonnet-5-5 medium | claude-sonnet-5-5 high |
|---|---|---|---|
| good / minor / wrong | 11 / 22 / 2 | 18 / 17 / 0 | 20 / 13 / 2 |
| Usefulness, 0-10 | 6.7 | 7.3 | 7.6 |
| Picked as the best of the three | 9 | 14 | 12 |
| Empty "What's included" | 12 | 10 | 7 |
| $ per 1 000 products | 3.6 | 18 | 27 |
| Time a product (mean) | 27 s | 5 s | 12 s |

Sonnet `medium` and `high` cannot be told apart at this size (0 against 2 wrong of 35 is noise); `medium` costs a
third less and answers twice as fast. Haiku `high` is five times cheaper and makes no gross error, but writes
poorer descriptions (more slips, more empty lists, one description that fell back to the title) and is the
slowest, because it thinks the longest: the candidate for very large volumes, after the prompt is tuned for it.

**In use, the other 75 products of the store (harder listings: several configurations in one listing, sets
mixed from several makers).** Written at `medium` and checked the same way: 23 good, 36 minor, 16 wrong (a choice
described where one fixed combination is sold, another edition's features, a wrong count). The 16 asked again at
`high`, with one prompt line added: 14 passed, the other 2 had one highlight cut by hand. `medium` saves about $9
per 1 000 products against `high`; on hard listings that is not worth the errors, hence the default.

How the tests were run (scratch scripts, not in the repo): the packet, `describe.ask` and `describe.settle` called
directly for each model (`translate.AnthropicModel(key, model, effort, thinking="adaptive")`), nothing stored in
the shop and nothing published; the judging by agents that see the answers under neutral labels with the packet.
Limits: one or two requests a setting in test 1, one checker a product in test 2; only large differences are
reliable.

