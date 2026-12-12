# Translation: Korean product texts to English

How the translation stage works, the owner's decisions behind it, its dictionaries, rules and prompts, the review
cleaning, how to add a shop (tenant) or a Naver category, how to check the quality, and what is still open; the
history (with the measurements) is at the end. The code: `translate.py` (the stage), `translation_dicts.py`
(dictionaries), `translation_rules.py` (unit templates), `review_clean.py` (reviews, in the transform),
`translate_keys.py` (the keys), `translate_eval.py` (the quality check), `prompts/` (system prompt and briefs). The
transform that writes the texts: [TRANSFORM.md](TRANSFORM.md) "Transform".

## How to use

Commands from the repo root (the model calls cost money: small runs first):

```sh
.venv/bin/python scripts/translate.py fairwardgolf --offline   # no model: what the dictionaries and rules leave
.venv/bin/python scripts/translate.py fairwardgolf --limit 3   # the model for 3 products
.venv/bin/python scripts/translate.py fairwardgolf --only <key>  # only this product to the model
.venv/bin/python scripts/translate.py fairwardgolf --reask --keys-file F  # their titles asked again (notes)
.venv/bin/python scripts/translate.py fairwardgolf --reask --keys-file F --context "TEXT"  # + a context for each title
.venv/bin/python scripts/translation_dicts.py status [--json]  # sync helper: dates, what the backup lacks, advice
.venv/bin/python scripts/translation_dicts.py backup           # by hand: live -> scripts/dictionaries/, then commit
.venv/bin/python scripts/translate_eval.py fairwardgolf --products 12   # the quality check (a second model judges)
```

A job made since 2026-11-08 runs this stage per product, right after prepare (`job.py`, `translate_one`, translated;
`new --no-translate` leaves it out). See [JOB_AGENT.md](JOB_AGENT.md).

Out, in `shops/<shop>/translation/`: `translated.jsonl` (per product: status, English by text id, where each came
from) and `report.txt` (counts, tokens and cost, new dictionary entries). What to do per status:

- `translated`: placement and publication can use it. Publication (`publish.py`, 2026-11-08) reads
  `translation/translated.jsonl`; a text without English holds the product.
- `untranslated`: a text failed the checks twice (its `problems` in the record, the reasons in `report.txt`). Fix
  the brief, the rules or the dictionary entry, then run again (`--only <key>`).
- `pending`: no provider answered, or the product was not asked (`--offline`, `--limit`). The next run translates it.
- `held`: the transform held the product; nothing to do here.

When a dictionary backup is due, a `translate.py` run's report (not `--only`) and `job.py run` (done) /
`job.py status` print one reminder line: run `translation_dicts.py status`, read the changed entries, then `backup`.

| Task | Section |
|---|---|
| What the stage translates and in which order (own store, dictionary, rules, model) | [Translation](#translation-translatepy) |
| Why the stage works as it does (model, fallback, tokens, what is not translated) | [Decisions](#decisions-the-owner-2026-11-08) |
| A product's own title or review | [1. The product's own store](#1-the-products-own-store) |
| A term wrong for every product; live and backup dictionaries | [2. Dictionaries](#2-dictionaries) |
| Units, sizes, 노브랜드, 기타 | [3. The rules](#3-the-rules-translation_rulespy) |
| Prompts, briefs, checks, fix rounds, fallback, batches, tokens, keys (a change: skill `prompt-change`) | [4. The model and its prompts](#4-the-model-and-its-prompts) |
| Reviews cleaned wrong | [Review cleaning](#review-cleaning-review_cleanpy) |
| A new shop (tenant) or Naver category | [A new shop (tenant) or category](#a-new-shop-tenant-or-category) |
| Is the translation good? | [Quality check](#quality-check) |
| A known wrong case, what is still open | [Known limits](#known-limits), [Open](#open-2026-11-08) |

## Translation (`translate.py`)

The owner (2026-11-08): the prepared products' `texts` go to English through Claude Sonnet 5.5 (effort low, JSON
output) before placement and publication. Not translated: `description_ko` and the images' text (a later stage
writes the description from them; their `to_translate` flag is not this stage's).

Per text, the first that answers: (1) the product's own store, (2) the dictionary of its kind, (3) the rules,
(4) the model. Each is below. The commands, the outputs and what to do per status: [How to use](#how-to-use).

## Decisions (the owner, 2026-11-08)

| Decision | Where it lives |
|---|---|
| A model API translates. Not the session's agent. | `translate.py` |
| Claude Sonnet 5.5 at effort low; OpenAI as the fallback; models changed in `.env`, not in code | `settings()`, `.env.example` |
| The description and the images' text are not translated: `describe.py` reads them in Korean and writes the English description (the owner, 2026-11-10; [DESCRIBE.md](DESCRIBE.md) "The product's description") | `transform._texts` (not in `texts`), `describe.packet` |
| One dictionary per kind of text, in JSON, growing during runs out of git; backups in git, updated by hand; `status` says when a backup is due | `translation_dicts.py`, `scripts/dictionaries/` |
| Brands are the shop's (`dictionaries/brand.json` fairwardgolf's, `brand.<shop>.json` another shop's); every other kind is a Naver category's own (`dictionaries/<category id>/<kind>.json`): a new category starts empty and its entries never reach another (2026-11-11: 50002787's entries had changed four products of 50002788) | `translation_dicts.SHARED`, `Dictionaries.scope` |
| The brand is looked up first; one spelling per brand in the whole shop | brand dictionary, `vendors` in the request |
| A brand written in Latin letters (a 브랜드 row "MASTER BEAR") takes the brand dictionary's spelling of it, compared without case, spaces or dots (Master Bear, 2026-11-24, 5489884876); one the dictionary does not know stays as written | `translate.plan`, `Dictionaries.brand_spelling` |
| No brand (노브랜드): the tenant's name; inside a text the word is removed. A brand of 기타 ("other", the owner 2026-11-11): the tenant's name too (transform already leaves it out: the fallback decides) | `translation_rules.sanitize`, `transform.NOT_A_BRAND` |
| Units and sizes by templates (10.5도, 33인치, 22호, 3번, 7개, 2026년형); the model only for the rest | `translation_rules.py` |
| Titles are the store's names (the owner, 2026-11-08, as the harvester's): brand first, then model, year (the clubs only since 2026-11-28, below), who it is for, the kind of set, pieces, what is included; no shop, dispatch, distributor or after-sales ("AS가능") words, no loft / flex / shaft codes or club list, no usage or gift words (the 100-product pilot, 2026-11-09). The model, not templates: nobody can foresee every title | `prompts/translate_system.md` |
| A title's length: the prompt asks for about 90 characters; over 100 the title goes back to the model with "too long" (it drops the least important facts from the end: materials, colours, the club list, "for beginners"), up to 2 times; a title that never gets under keeps its shortest answer that passed the other checks and does not hold the product (nor does a refusal, a cut answer or the provider going down in a round asked only to shorten); a title already in `translation/texts.jsonl` is not asked again (delete its row to translate it again), unless the product's brand changed since: a title row keeps the `brand_ko` it was asked with, and a title asked under another brand is asked again, its old English kept until the answer (2026-11-15: Generic, Edis, PRECISE stayed at the head of fixed titles; a hand correction row has no brand and is never asked again; 2026-11-17, C06: an older model row with no brand that starts with the shop's name, "Fairward Golf …", counts as asked under 노브랜드, so 24 titles whose products have a brand now are asked again; a title waits until its new brand has its English, 13625754692; 2026-11-19, the two-brand scan: an older model row with no brand that starts with a dictionary brand other than the product's vendor, not the vendor nor a longer name of it, is asked again with that brand named, the model to keep it only if the Korean title names it: "Pongdang Swim Kids' …" under Inparo, "PING Women's Junior …" from 핑크, 45 titles, `translate._stale_lead`); `--reask` with named products (`--only`, `--keys-file`, `--job`; refused without) asks their own titles and placeholder option names again with today's notes (lofts not sold, cut, unproven words, one variant's words), the old English kept until a checked answer, a hand correction (its last row by `review-…`) never (2026-11-17, W10: 152 live wedge-set titles asked before the notes existed); `--reask --context "TEXT"` adds the text to each re-asked title item's context, after any note's (refused without `--reask`, exit 2; a hand row is still never asked; 2026-11-19, sweep's `title.set_single`: titles promising a set where one club is sold, e.g. "only one club is sold, the buyer picks its type: do not call it a set; name it as a single junior golf club"; one context fits one Naver category: run it on one category's keys file, sweep's `title.set_single/<store>.<category>.keys`, never the whole check's file); read the changes before a resend; the publication cuts to Google Merchant Center's 150 (`shopify_payload.fit_title`) | `translate.ASK_SHORTER`, `prompts/translate_fix.md` |
| The model year and NEW leave every title (the owner, 2026-11-28): the year and a model year ("2025년형", "25년"), NEW and 신상 / 신제품 / 신형 told to the model and freed from the number and code checks, the capitals NEW taken out of the answer (never the Latin New Balance / New Era); not in the clubs (50002788, 50002787, 50002670, 50002783, 50002784), where they name the model (Maruman "NEW SG", "ALL NEW 글로리") and the title order above keeps the year; a new category gets it with no entry, a new club category joins `TITLE_KEEPS_YEAR`; titles already translated are not asked again (0 live English titles changed) | `translate.title_year`, `TITLE_KEEPS_YEAR` |
| A free gift after "+" leaves a laser rangefinder's title (the pilot of 30 of 50002814, 2026-11-30): a "+" segment after the first that names another item (`description_measures.OTHER_ITEMS`, plus 컬러키트) and no device word (거리측정, 레이저, 레인지) is told to the model and freed whole from the number and code checks, a seller code after it ("+3피스 12구골프공 SF") too; "1+1" is never split; only the categories in `TITLE_GIFT_DEVICE` (a stand bag's "+ 보스턴백" is a set sold). The brief said leave it out while verify wanted its numbers: 11342547681 stayed untranslated ("missing 12"), 12088749121 went out "... with 12 3-Piece Golf Balls SF". Measured over the shop's 5252 prepared titles: 4 touched, all 50002814 | `translate.title_gift`, `TITLE_GIFT_DEVICE` |
| Matches or a lighter in a title's part leave it (the Christmas pilot of 30, 2026-12-07): a part after the first, between "+", "(", ")", "," or "/", that names them (`fire_starters.items_in`) is told to the model and freed whole from the number check; the first part (the product, "... 캔들매치세트") stays checked. The brief keeps them out of a title (they are taken out before shipping) while verify wanted their numbers: 7738693152 "... (향초 60g 2개+성냥 180개비)" stayed untranslated ("missing 180"). Over the shops' 5550 prepared titles: 1 touched | `translate.title_fire_starters` |
| A candle title's colour count leaves it (TITLE_COLOUR_COUNTS, 50003353; the Christmas pilot of 30, 2026-12-07): "2color", "4COLOR", "3컬러" (`BAG_COLOURS`, the stand bags' rule) is told to the model, freed from the check and taken out of the answer (`BAG_COUNT_EN`): it counts the colour variants on offer. 9441117909 went out "... Sculptural Candle 2color" over 22 variants; a size count too, "3size" / "2 SIZE" (`TITLE_SIZE_COUNT`; 5972901517 "... Dome Candle 3SIZE", 2026-12-07)  The candle accessories (50003354) too (the pilot of 30, 2026-12-12: Pepe Mood 7521215778 "3COLORS" failed "codes lost", 7522020353 went out "... Taper Candlestick 3sizes") | `translate.title_colour_count` |
| A seller's buy-n offer leaves a title (every category, a product with no pack; the Choux Christmas run, 2026-12-07): "2+1 ... 2개구매시1개더드림" (`package_measures.PACK_OFFER`, its a+b `PACK_PLUS`) is told to the model, freed from the check and taken out of the answer (`OFFER_EN`): one order is one piece. Dear My Candle 6008038510 failed "numbers changed: missing 1, 1, 2, 2" twice and closed | `translate.title_offer` |
| A single candle's or home scent's gift phrase is no set (TITLE_GIFT_SET_LEAVES: 50003353, the full Christmas job, 2026-12-07; the six Home Scents leaves, the pilot of 30, 2026-12-11: toanne 9595899408 "... 걸이용 천사 석고방향제 ... 선물세트", one plaster, went out "... Plaster Angel Set, Set of 6, 12 or 24"): "선물세트" / "세트 (선물…" on a product the transform finds no seller's set or pack in, its title naming no other set (+, 2종, 3p, N인), is told to the model as gift packaging and "Set" / "Gift Set" taken out of the answer (`GIFT_SET_EN`). Yeseoldam 11192016442 went out "... Christmas Tree Candle Set, Set of 3, 6 or 9" over one candle | `translate.title_gift_set` |
| A home scent title's scent count is its Scent option's (the six Home Scents leaves, `SCENT_COUNT_LEAVES` = `CHOUX_HOME_SCENTS`; the Home Scents review, 2026-12-11): where the product has one scent axis (its Korean name 향 / 향기 / 향 선택 / 향기 선택 / 기본 향 선택, `SCENT_AXIS_KO`, or its English Scent / Fragrance; two axes such as "향기 선택 1 / 2" are a pick, not asked) and the Korean title counts its scents ("8가지 향", `SCENT_COUNT_KO`), the model is told "the Scent option sells n scents: write 'n Scents'", the Korean count is freed from the number check, verify sends back any other "N Scents" / "N Fragrances", and `home_scent_clean` writes the axis's count over a kept English title on every run (`--offline` too; an axis of one value: the count goes). AN.J 13719993892, 12580517003, 12334073986 said "8가지 향" over 9 scents and went out "..., 8 Scents"; 13882190135 (8 over 8) is unchanged; golf and the candles' leaf untouched | `translate.title_scent_count`, `scent_count_problem`, `home_scent_clean` |
| A weight or volume unit after a number is lower case in a home scent's English (the six Home Scents leaves, `UNIT_CASE_LEAVES`; the same review): titles, option names and values, kept or new, "40G" -> "40g", "100ML" -> "100ml", "KG" / "MG" too, a litre's "L" kept, a code ("G440", "40GX3") untouched; deterministic after the model, no re-ask (`unit_case` in `home_scent_clean`). Aronica 12669131693 went out "Aronica Solid Wardrobe Deodorizer 40G 2-Pack", its option name "Scent, 40G 2P Set". Golf keeps its 11 such texts ("46G" shafts) as they are | `translate.unit_case`, `home_scent_clean` |
| A paid add-on axis left out is named nowhere in the title (the Christmas pilot of 30, 2026-12-07): the transform's note `no_choice_dropped` ("<axis>: a paid add-on ...") gives the axis name to the model and frees it from the check. 13917833521 "... 눈사람 미니 트리캔들 ..." went out "... Snowman and Christmas Tree ...", the tree a +3500 add-on | `translate.plan` |
| Laser rangefinder titles, the review of the 92 published (2026-11-30): a store's tag at the end leaves the source and the answer (`STORE_TITLE_TAGS`: 셀포유골프, channel 500042006, "SF"/"sf"; 10824468028 went out "Voice Caddie 2 SF ...", 12459501112 "... Rangefinder SF"; 5 titles, all that store's, run before `title_gift`); another brand's search words, 보이스 / 보이스캐디 in a title whose brand is not Voice Caddie, are told to the model and "Voice Caddie" / "with Voice" cut from the answer (`TITLE_OTHER_BRAND_WORDS`: 7214192075 Nohawk, 10296004705 and 8262396351 핀더뷰; Voice Caddie's 22 titles untouched); a pack of two models where one name holds the other (미니온 미니온플러스) must name both with "+" ("CaddyTalk Minion + Minion Plus ... 2-Pack", 12057643689, the only such pack; verify fails an answer without "+"); the brief says the same. Titles already translated change only when asked again (`--reask`) | `translate.title_store_tag`, `title_other_brand`, `pack_models`, `verify`, `prompts/categories/50002814.md` |
| A multi-pack is sold as listed and its title says the count once (the owner, 2026-11-28): a product whose every variant sells the same count (`product.pack`, PACKAGE.md "A multi-pack") gets the title context "sold as a pack of n: say 'n-Pack' once" ("1+1" = "2-Pack", "2+1" = "3-Pack"; N켤레 "n Pairs"), the title's own pack token is freed from the number check, and verify sends the title back without the count ("the pack count: write '2-Pack' once") or with "1+1" / "Buy 1 Get 1" / "BOGO"; per item, the system prompt unchanged; titles already translated change only when asked again (`--reask`, sweep) | `translate.pack_title`, `pack_word`, `PACK_PROMO_EN`, `verify` |
| Reviews as an American buyer would write them: the meaning and the strength kept, casual allowed, no machine phrasing; a sentence the cleaning cut on a joining word ends as a full sentence, a meaningless fragment is dropped | `prompts/translate_system.md` |
| Reviews kept with their score; their text loses the Korean purchase (seller, shipping, customs, won, packing, gifts) | `review_clean.py` |
| After translation, at publication: an English sentence about the price or value, or naming another platform or a buying agent, goes (the owner, 2026-11-09; complaints about the seller stay) | `review_clean.cut_english` |
| Bounded batches, a final check that every text came back, retries in the same conversation | `make_batches`, `_converse` |
| Few tokens: short ids, compact JSON, the category's terms in the cached system prompt, no thinking tokens | `request`, `system_prompt`, `ANTHROPIC_TRANSLATE_THINKING` |
| The job translates each product right after it is prepared | `job.py` (`translate_one`) |

## 1. The product's own store

Title, review, a placeholder option name (선택 / 옵션, named from its values), in `translation/texts.jsonl`. A
placeholder name with no Hangul ("Color" over "52 56 Degree Tarnish", Amazon imports; 2026-11-17, the wedge-set review
C50) is asked of the model too; until it answers the rule's English ("Color") stands. A rule never names it ("Lofts"
would rename the heights of 50002787). The same for an Amazon label of another kind than its values ("Shaft Material"
over "... LENGTH", 13390487313, 2026-11-18): the answer is that product's own row. A dictionary entry is never the
lever: the text id is shared, and "Shaft Material" -> "Length" would rename 12079165169 and 9703030793, whose values
are materials.

## 2. Dictionaries

Brand, option name / value, spec and fact label / value, add-on group / name, text-field label / placeholder. One
file per kind: the brand's for the whole shop, every other kind's per Naver category (`<category id>/<kind>.json`,
2026-11-11: a new category starts empty). The brand dictionary comes first: the model gets the shop's vendor
spellings and reuses one for the same brand. New brands enter the brand dictionary without the owner's word.

The live copies in `scripts/output/dictionaries/` grow during runs and are out of git. Their backups in
`scripts/dictionaries/` are in git and seed a missing live copy; they are updated by hand with `backup`, after
`status`, since runs never commit; a backup stamps each file `backed_up`. The sync only adds: a run takes the
entries only the backup has (pulled from git, seeded by hand), a backup writes the live entries over the backup's
and keeps its others. A wrong entry is fixed in the live copy; deleting one for good means both copies.
No lock guards the files: edit one by hand when no run is writing (`job.py status`). A fixed entry reaches products
only when they are built again: `translate.py <shop> --offline` rewrites `translated.jsonl` (a brand entry:
`run_transform.py <shop>` first, its brand fallback reads the brand dictionary); then `store_diff.py <shop>` lists
the published products it changes, and sending them is the owner's word ([OWNER_RULES.md](OWNER_RULES.md) rule 1).
A title is the product's own text, not rebuilt: a brand fix of case or punctuation follows into it, one of letters
leaves the old spelling with the new brand in front (`shopify_payload.title_vendor`; skill `dictionaries` step 5).
The live copies are in the state backup (`state_backup.py`, OPERATIONS.md "Backup"); `scripts/dictionaries/` is git's.

**Terms chosen for the knit cardigans' first backup** (50002797, 2026-11-20): colour values without the seller's
colour code or model note ("C5:그레이" -> Gray, "바닐라 (모델착용)" -> Vanilla: the owner orders by `optionsKo`), an
option named for its colour is "Color" ("방풍 가디건 컬러"), Naver's feature checkbox "Dri-Fit" (Nike's trademark) is
"Quick-Dry", "국산" is "Made in Korea" (as 중국산 / 베트남산), one size fact "FREE(44-66반)" is "One Size" (no
Korean size on the storefront), fibre lists title-cased and "Rayon" without "/Viscose". Brands as their makers spell
them (PEARLY GATES, WAAC, J.Lindeberg, Benjefe, Grehip, Tee And Golf, Today Golf).

**Brand spellings chosen in the wedge-set review** (2026-11-17, commit 6897a05): the maker's own spelling in its
description text over the case of Amazon's Brand Name field (stix -> Stix, pron -> Pron, KIRKLAND -> Kirkland,
Bombtech Golf -> BombTech), never a spelling whose `brand_key` the titles lack (`title_vendor` would put it in front:
"Mystery Golf Mystery R-Line", "Kirkland Signature Kirkland"); Detroit Golf Co without the dot (`_LEGAL_RE` cuts "Co."
to "Detroit Golf"); Professional Open Series -> Hireko (a Hireko line, not a maker); none for YAMAHA / BridgeStone /
BALDO (`vendor_spellings` ignores case). Since f44ae7d the store's first spelling beats the dictionary for a brand it
has (PUBLISH.md "The payload"): Kirkland 9951345559 went out as "Kirkland", the spelling of the older "Kirkland
Signature 2nd Generation". Not added on purpose: 핀클리 stays A11N SPORTS (9 products read it; Finchley is the brief's);
no 토호 골프 nor a bare TEAM (C05); no 프로니즈 (the 50002783 brief's "프로니즈 = Pron" only, C29); 피네모 / 파인메도우 /
피네메도우 -> Pinemeadow Golf put off (C33), then added with 피네모도 in the chipper review (2026-11-18: the chippers
write 피네모도 / 파인메도우; 5 wedge sets read before by their Brand row change `brand_ko` only, the vendor stays
Pinemeadow Golf, 2 active ones' titles reach the store on the owner's word); no "Mystery Golf", no general "drop Golf" rule
(C28); T WINSOLOGY not made TWINSOLOGY. Disagreeing across dictionaries, open: brand.json 다우리 -> Dauri against
50002787/spec_value Dawoori, 로마로 -> Romaro against 50002670/spec_value and its brief's RomaRo (C34).

**The chipper review** (2026-11-18): 넥스젠 NEXGEN, 마이쿠자 MYKUJA (the store's first spelling), 머니 클럽 / 머니클럽 Money
Club, 치퍼랩 CHIPPER Lab, 무츠미혼마 Mutsumi Honma (beside 무쯔미혼마) added; 캘러웨이 오디세이 -> Odyssey (the brief:
Odyssey is the maker of the Odyssey chippers, Callaway's putter line); 브랜드. -> Brand. and the shop 수수's partner
phrases 수수협력사 co. / 수수랜드협력사.co. deleted (no brand: `brand_fallback.clean` / `resellers_own`).

**The golf pants review** (50002801, 2026-11-24): 루센 -> LUSEN, the maker's own Latin name in its description images
("바지를 잘 아는 루센 입니다. / SINCE 1970 / LUSEN", 5836988986), not the guessed "Lucen". The backup has the entry;
the live brand.json and 50002801/spec_value.json still say Lucen until changed there (a backup never overwrites a
live entry), and the published drafts change on the owner's word only.

`status` shows when the live copies were last written and the last backup (every backup file carries
`backed_up`), the new and changed entries since, the ones only in git, and the advice (`action` none / wait /
backup / review in `--json`). A backup is due at 20 waiting entries, or 7 days after the last one with any waiting
(`BACKUP_AT_CHANGES`, `BACKUP_AFTER_DAYS`); changed entries are read first, since the backup writes the live
English over git's.

## 3. The rules (`translation_rules.py`)

- 10.5도 -> 10.5°, 33인치 -> 33 in, 22호 -> Size 22, 3번 -> #3, 7개 -> 7 / 7 pcs, 12종 -> 12 pcs, 2026년형 -> 2026 model;
  a decimal comma of one digit a side before 인치 / cm / kg is a point first, 7,5인치 -> 7.5 in (every category, the
  stand-bag 100 review 2026-11-27; "30,31인치", "34,36,38cm" are lists and stay);
- 노브랜드 alone becomes the tenant's name (`Store.publisher`), and inside a text it is removed;
- a brand of 기타 ("other") alone becomes the tenant's name as well (2026-11-11);
- a category's own templates, if its specs glue together like golf's flex runs: `CATEGORY_RULES` (a glued spec run
  is split after each flex letter);
- a category's title rules, titles only: `TITLE_RULES`. Wedge sets (50002783, the owner's review 2026-11-16): the
  shop sells sets only (`sets_only`), so "세트 또는 개별 / 또는 개인(용) / 및 개별 / 세트 개인용 / or single" is dropped,
  and a glued run of lofts ("525660도", "5460") becomes "52°/56°/60°" (two digits a loft, 46-72, going up; "or" only as
  a word, "/" only right after 세트 / 웨지; two lofts only next to 도 / ° or after 세트, a run before a 도 that starts a
  Korean word stays: "모델 4856", "5256 도매"); every
  category's titles lose an import tool's marker "db" + two capitals or digits ("db4P", "dbT1"). 2026-11-17 (the
  wedge-set review): a glued run of up to ten lofts ("48505254565860687072°", C24), and every category's titles lose
  a seller's product code at their end ("WA3817568", "SA3882511", "품번 1116": the description's 상품코드, C07; inside
  the title a code stays). A title already
  translated keeps its English: delete its row in `translation/texts.jsonl`, or write a correction (skill
  `fix-a-product`), to change it;
- a category's option-value rules, option values only, after the general ones: `OPTION_VALUE_RULES`. Wedge sets
  (50002783, the wedge-set review C54, 2026-11-17): raw lofts become the list the titles use: a whole value of two or
  three glued even lofts going up ("5056" -> "50°/56°"), a whole "loft.bounce" ("56.12 SB" -> "56° (Bounce 12°) SB"),
  lofts glued by their degree signs ("50°56°" -> "50°/56°"), a run going up before Degree / ° ("52 56 60 Degree Set" ->
  "52°/56°/60° Set"), an import's " 1 pcs" tail right after a set's "(2 pcs )" or "Set" (also from the Korean "… (2개) 1개":
  the value is trimmed before these rules; any other value keeps its count, "블랙 1개" -> "블랙 1 pcs"); a dictionary hit is taken as it is;
- "Sliver" / "sliver" as a word of its own -> "Silver" / "silver" (a seller's typo, every category; C55);
- a text with no Hangul left is done; the rest goes to the model already converted.

## 4. The model and its prompts

One request per product, with the system prompt in `prompts/translate_system.md`. Each item is checked:
- every id is returned once;
- no Hangul is left;
- the source's numbers and Latin codes are kept;
- the text is within its length limit;
- the option values stay distinct. Two values of one axis that the dictionaries make the same English are asked
  again ("must differ from"); the answers are the product's own (`texts.jsonl`), never the category dictionary's
  (2026-11-24: 엔조이핏 10107163054's 차콜 / 먹색 re-ask renamed 차콜 "Charcoal Gray" in 6+ live products).

What fails goes back in the same conversation (`prompts/translate_fix.md`), at most twice. What still fails
leaves the product `untranslated`; what passed is kept.

**A title's context from the transform's notes** (`plan`): `title_names_one_variant` (words only some variants have:
drop them; their numbers and codes need not survive, matched spacing aside, "13 PCS" = "13PCS", 2026-11-17 C47);
wedge sets, 2026-11-17: `title_lofts_not_sold` (C46: the title's lofts that are not one set sold, with the sets sold:
write only a set sold; those lofts need not survive the number check, or the corrected title would be refused) and
`title_cut` (C48: Naver cut the title at 50 characters; its loft list may be incomplete, no piece count it does not
state; the cut word at its very end, "S" / "샌", is left out and is not checked, only at the end);
`title_word_unproven` (C67, 2026-11-17, any category: 단조 the agency 102454334 writes on its titles, its page never
saying forged: leave it out; a title already translated keeps its "Forged" until it is asked again).

**The system prompt is assembled** (`system_prompt`):
- the translator's role and rules (`prompts/translate_system.md`, golf-worded; another shop's own
  `prompts/translate_system.<shop>.md` when it has one, 2026-12-03);
- the shop's brief (`prompts/tenants/<shop>.md`: who sells to whom, spelling, tone);
- the category's brief (`prompts/categories/<Naver category id>.md`: what the products are, their terms, how buyers
  write about them).

A missing brief is left out, and the base prompt works alone, less precisely.

**Fallback:** OpenAI (the owner, 2026-11-08), through Chat Completions with a strict JSON schema, the same
prompts and reasoning effort low. Its model is `OPENAI_MODEL` in `translate.py`; `OPENAI_TRANSLATE_MODEL` in
`.env` overrides it.
- **When Anthropic is down** (network, 5xx or overload, a rate limit after the SDK's retries, another API error):
  that batch starts again on OpenAI, and Anthropic rests 10 minutes. A declined or cut batch also goes to OpenAI,
  without the rest.
- **A refused key** stops the run.
- **Every provider down:** the product stays `pending` for the next run.
- The report says which model answered each product.

**Batches.** A product is never sent whole when it is long. Its short texts go in batches of at most 40 items /
2 500 characters, its reviews apart in batches of at most 8 / 2 500 (`make_batches`). Each batch is its own
conversation with its own fix rounds and provider fallback. At the end every pending text must have an answer, or
the product is `untranslated` (a batch no provider could take: `pending`).

**Tokens** (the owner, 2026-11-08: no overspend):
- **The request:**
  - compact JSON;
  - the batch's short ids (`1`, `2` ...) instead of the text ids, both ways;
  - the category's terms only in the system prompt, which is cached and read at a tenth of the input price;
  - the shop's vendor list only when a brand is asked.
- **No thinking:** `thinking: between_tools`, with effort low. On simple words it gave the same English at fewer
  output tokens and 20% less time. `ANTHROPIC_TRANSLATE_THINKING=adaptive` turns it back on.
- **Where the cost goes:** the output, that is the English itself.

**The keys and the models.** `scripts/translate_keys.py install <file>` moves the operator's key file out of the
repo, makes it 600, and sets `TRANSLATE_KEY_FILE` in `.env` ([SETUP.md](../SETUP.md)). The models, their efforts
and the chain's order are `.env` settings, not code (`TRANSLATE_PROVIDERS`, `ANTHROPIC_TRANSLATE_MODEL` / `_EFFORT`,
`OPENAI_TRANSLATE_MODEL` / `_EFFORT`; `translate.settings()`); unset, the order is `openai,anthropic` (the owner,
2026-11-18: gpt-6.1-terra first, `translate.DEFAULT_ORDER`). The server-side refusal fallback is sent only to the
Claude models that take it.

## Review cleaning (`review_clean.py`)

Runs in the transform, before translation: every review is kept with its score, and its text loses the Korean
purchase (seller, shipping, customs, won, packing, gifts). The purchase topics (shipping, seller, price ...) are
the same for every category; what protects a clause is the category's own: the product words (`ASPECTS` and
`PRODUCT_WORDS`, keyed by the Naver category id) and where the product is used, counted only when it is not a
purchase reason (`CONTEXT`). After translation, at publication, `cut_english` drops an English sentence about the
price or value, or naming another platform or a buying agent (Decisions, above).

The seller's gift goes with the sentence that tells it (the pilot of 30 of 50002814, 2026-11-30): "서비스로 ...
챙겨주시다니" whole (`service_bundled`, 13636083289; "서비스로 수리 받았어요" stays), "같이 받은 선물도 모두 감사합니다"
(`received_thanks`, 11876718525), the gift's bare noun phrase before 사은품 / 증정품 + 까지 / 도 / 은 / 을 ("2피스 골프공
사은품까지 ...", 12088749121: it had read as the thing the buyer lost; never a product word), and a sentence naming the gift
with a coupon, the sales page or its worth, 상당의 (`promo_sentence`, 13030260544); "어제 구매했는데 오늘 아침에
도착했어요" with its "놀랐고요" goes too (`yesterday_today`). The review of the 92 published rangefinders (2026-11-30): a sentence asking
the seller to send something along, "안마기 보내실때 같이 보내주세요" (`send_request`, 11785036199; only with 같이 / 함께:
"3개 더 보내주세요" of missing clubs and "트임을 ... 넣어주세요" stay), a short "X에 Y까지!" of the extras, "32GB 메모리에
모자까지!" (`extras_too`, 12291358609; a product word or a quality keeps it: "거리측정에 슬로프까지!", "적당한 길이에
편안하기까지!"), and what the buyer expected of the delivery goes with it, "예상했던 배송 시간보다 ..." (`LEAD`, 13636083289:
"예상했던" had been left alone). Measured on the shop's 11716 distinct reviews: those 3 changed. "포장이 ... 되어
있어서" still leaves "있어서" (13636083289): taking it too broke 3 other reviews, so not done. A review's claim of Korean origin ("made in korea", 국산) and a
function foreign to the category (마사지 on a rangefinder, 8210800246) stay: neither has a narrow rule yet.

A review typed with the keyboard left on its Latin layout ("dkwn whgdkdy" = 아주 좋아요, 8311105370, the travel-cover
pilot of 30, 2026-11-28) keeps its score and loses its text (`rating_only`, cut `latin_layout`): every word lowercase
Latin that reads whole as 2-set (두벌식) keystrokes into Hangul syllables, a e i o u at most a fifth of the letters, two
words of two syllables or more (or one with no a e i o u: "chlrh" = 최고), no common English word
(`review_clean._ENGLISH`; `review_clean.typed_on_latin_layout`). English stays, also where it reads as keystrokes
("worth" = 잭소, "check", "dirty", "thx thx", "ty ty"; tightened 2026-11-28, the pilot of 30's review). In the shop's
prepared reviews 2026-11-28 (10369): two such, 8311105370 and 9968111930 ("skfakek tofhdns rudgjadlspdy rkatkgody" =
날마다 새로운 경험이네요 감사해요), no English one.

A review's month, "1월에" / "3월에", reaches the model as the month's name ("January에"): the number check kept the
digit and the model wrote "in month 1" (8644736263, 7868705192, 2026-11-28; `translate.review_months`, reviews only;
"3개월" is three months and stays). A range or list goes whole: "5~6월" = "May-June", "1,2월" = "January, February"
(5996288917 had gone as "5~June", 2026-11-28); one with a number that is no month ("13~14월"), a year before it
("2022.3-5월") or a price's typo ("12,900월") stays as written. A review already in `translation/texts.jsonl` is not
asked again.

Its limits:
- A purchase remark in the middle of a Korean sentence that also names the product stays there: "제품구성이 좋고
  가격도 저렴해요". Cutting it would break the sentence. When it is about the price, the English sentence goes at
  publication (`cut_english`), the product words in it too.
- A rare form the patterns do not know stays in the text, for example "여러가지로 친절하고 ... 처리해 주었으나". Add
  such forms to `review_clean.py` with a test when they show up.

## A new shop (tenant) or category

Nothing in the stage's code changes; it needs short brief files only (the whole checklist, every stage:
[ONBOARDING.md](ONBOARDING.md)). Per case:

1. **The shop.** Add `prompts/tenants/<shop>.md`: who sells what to whom, the spelling (American or British) and
   the tone, in three lines. 노브랜드 becomes the shop's `Store.publisher` (`shop_stores.py`).
2. **The category.** Add `prompts/categories/<Naver category id>.md`, following 50002788:
   - what the products are;
   - the terms (Korean -> the shop's English);
   - the model lines and brand names the model may not know;
   - how buyers write about the products (slang).
3. **Reviews of that category** (`review_clean.py`):
   - the product words that protect a clause: `ASPECTS` and `PRODUCT_WORDS` keyed by the category id;
   - where the product is used, counted only when it is not a purchase reason: `CONTEXT`.
4. **Templates of that category**, if its specs glue together like golf's flex runs: `CATEGORY_RULES` in
   `translation_rules.py`, with a test.
5. **Dictionaries.** The category gets its own folder `scripts/dictionaries/<category id>/` with its first entries;
   optionally seed it with the category's spec labels and common values. Read every new entry before the first
   backup (8 of the junior clubs' first 108 were wrong).
   Otherwise the first runs fill the live copies, and `status` then `backup` keeps them.
6. **Check:**
   - `translate_eval.py <shop> --products 12`;
   - read `report.html`;
   - fix the brief or the rules;
   - run it again until few rows are flagged.

## Quality check

`translate_eval.py` takes a varied sample of ready products and translates it in its own folder with empty
dictionaries. A second model (Opus 5.5) then judges every translated text, and the script writes a side-by-side
`report.html` with the flagged rows marked. It costs about $0.05 a product and never touches the shop's translation
files or the live dictionaries. The rounds run so far: History, below.

## Known limits

- **Reviews**: see "Review cleaning" above.
- **Ambiguous Korean.** The model may give an opinion to the wrong person ("디자인도 맘에 듭니다" after "와이프 ...").
  The judge flags it; the prompt asks to keep the buyer as the subject.
- **Titles keep every code of the source**, so a model written twice stays ("BG-100L BG100L"). Titles translated
  before 2026-11-08 evening are the literal ones (in the texts store); they change only when translated again.
- **Category scope.** 50002791 (Lightweight Stand Bags, 2026-11-26: its own brief; 2026-11-27, the pilot of 30: the model
  year freed by `TITLE_SIZES`, since 2026-11-28 by `translate.title_year` in every category but the clubs, and `translate.garment_title` takes out of a title the Korean name again in Latin
  ("...AGERN EDGE STANDBAG") and the divider counts of a listing of several ("7분할/14분할" -> none); 2026-11-27, the
  review of 100: NEW is a season word as for shoes (freed, taken out; every category but the clubs since 2026-11-28: `title_year`), a count of designs or colours on offer (N종,
  N색상, 전 N색상, N컬러, NCOLORS, N가지 색상) is freed and taken out ("11 pcs", "- 3 Colors"), a season code with its
  year after it ("FW 25JM") and a club length of 40 in or more ("47인치" beside the top's "9형") are freed only; the brief leaves
  헤드커버, one colour of several and a wrong 바퀴형 tick out), 50002788, 50002787 (junior clubs, 2026-11-11: its own brief; the sets' glued-flex rule, review
  aspects with a parent's words and glossary) and 50002670 (women's iron sets, 2026-11-14: its own brief; the sets'
  rule, aspects, product words and glossary) and 50002783 (wedge sets, 2026-11-15: its own brief, the sets' rule,
  aspects, product words and glossary) and 50002784 (chippers, 2026-11-18: its own brief with the listing's makers
  and lines, the clubs' rule and glossary, the clubs' aspects plus the short game's, product words plus 치퍼 / 칩퍼;
  its brief keeps a title's loft in degrees, 2026-11-18: History), 50002798 (women's golf windbreakers, 2026-11-20:
  the knits' shape with jacket, function and shell terms, 점퍼 never "jumper", the knits' `TITLE_SIZES`; 50002799 재킷,
  2026-11-21: its copy, 재킷 never "blazer"; its dictionaries start from 50002798's backup), 50002801 (men's and women's golf pants, 2026-11-23: its own brief of
  pants, joggers and slacks, "pants" never "trousers", a short / long length never shorts; `TITLE_SIZES` with the
  women's sizes and the waists 23-48 in and 61-112 cm; its dictionaries start from 50002802's backup; 2026-11-24, the
  pilot review: `TITLE_SIZE_RUN` frees a size run as one word, "30-46size" / "42까지", and
  `translate.garment_title` takes out of the answer the words a word of one variant gives (9부 where 롱 is sold, 숏, an
  optional 기모 / 카고 axis such as 기모없음 / 기모추가, a fit word over a listing of styles), 와이드 밴딩 written as
  "Wide-Leg" (it is a wide waistband) and "Cotton" the material row does not list), 50002802 (women's golf skirts and culottes, 2026-11-22: its own
  brief of skirts, skorts and culottes, inner shorts, pleats and lengths; `TITLE_SIZES` with the waists 23-34 in and
  61-79 cm; its dictionaries start from 50002796's backup), 50002796 (women's
  long-sleeve golf tops, 2026-11-21: its own brief of tops, necks, closures, fibres and the makers; colour counts and
  season words out of titles; the knits' `TITLE_SIZES`) and 50002797 (women's knit cardigans, 2026-11-19:
  its own brief with knit, fibre and fit terms, department-store prefixes dropped, a title of brand + Women's +
  garment + key feature with no size run, sizes never converted; `translate.TITLE_SEASON` (2026-11-20) lets a season
  code ("26FW", "22ss", "2025 SS") be left out whole, digits and letters (2026-11-21: only its digits were freed, and
  "codes lost: missing 22SS" failed two titles); `translate.TITLE_SIZES` lets a title's size run
  (55 66 77, 90 95 100) be left out without "numbers changed" (a free-standing number only: a code's tail, K90,
  must survive); `translate.TITLE_PICK` (2026-11-21) frees a pack's digits ("1+1") and a choice count ("3종 택1", "6컬러",
  and "2 pcs 택1", the unit rule's form of 2종 택1, 2026-11-22), and a choice must not come back as "N pcs" or
  "Choose 1" (`_PICK_EN`: "[울시] ... 2종 택1" went out as "2 pcs, Choose 1", read as a bundle); 2026-11-24 (the pants
  pilot review), every `TITLE_SIZES` category: the count of "3XL" / "2XS" is free, "2026년 SS시즌" is a season code,
  "2스타일" a choice count, and `garment_title` takes out of an accepted answer (`strip`, verify) what the model kept
  though the briefs leave it out: a season code's letters ("... Golf Pants FW"), 인기 / BEST, "2 Styles", a model code
  no option value carries when the values carry its siblings ("HG1712" of HG1712 HG1713 HG1715 with HG1713 / HG1715
  sold); a title's `drop` words apply longest first (the note's "25" broke "25 FW"); aspects and product words of fit, length, thickness,
  pilling and washing)
  have a category brief, aspects and rules. Another category gets the
  base prompt and the general aspects until it has its own.

## Open (2026-11-08)

- **The OpenAI fallback** has never answered live: the account has no credits (429). Until it has, a down Anthropic
  leaves products `pending`.
- **The dictionaries**: a few model answers there are worth a second look, for example "9도 S4번유틸S ..." -> "9° S4
  Hybrid ..." (a flex letter glued to the next club's number, with a space before it).

## History

**Checked 2026-11-08, golf sets** (`translate_eval.py`, 12 varied trial products, 260 texts, a second model
(Opus 5.5) as the judge): 25 flagged, then 17, then 10 (3.8%) after three rounds of fixes:
- the golf terms and model lines in the category brief;
- a glued spec run split after each flex letter (`CATEGORY_RULES`);
- review fidelity in the system prompt: no "for the price", the subject kept, no upgrade of strength;
- a title's words that only some variants have (the note `title_names_one_variant`) passed as context;
- text addressed to a model cut from reviews.

The 10 left were nuances in reviews (two broken in the source already), a brand spelling (since added) and one
label.

**Live checks the same day:**
- a rerun asks nothing (0 calls);
- an interrupted run keeps every product it finished; an untranslated item resumes;
- every provider down leaves the products `pending`, and the next run translates them;
- a 24-value option takes two batches; a 1 700-character review is translated whole;
- a job of 3 new products went from the listing to translated and placed: about $0.01 and 5-9 s a product for
  translation, against 66-98 s of collection.

**Tokens, measured 2026-11-08** on 4 varied trial products (129 texts, empty dictionaries): 11 batches, 12 calls
(one fix round), all translated, about $0.015 and 8 s a product, $0.0005 a text. With the dictionaries the shop's
repeated texts cost nothing.

**On the 143 trial sets** (2026-11-08):
- without the model, the dictionaries and rules gave 3 606 of 4 877 texts;
- the model is left 1 271: titles 143, reviews 442, option values 292, spec values 505 (with repeats across
  products, each asked once per product);
- the reviews are sanitized but all kept, so 411 review texts are left (the cut text is gone from them).

**Wrong entries deleted** (2026-11-11, the owner: "ошибочные удаляй"): all 1,676 entries were read by a model
reviewer and each flag by three more; the 40 that at least two confirmed were deleted from both copies (기타 ->
TaylorMade, 브리지스톤골프 -> Bridgestone Golf, Nikent for Nickent, flex letters glued to the next club ("S4
Hybrid"), 백미포함 read as "with bag", an added "Driver", a dropped 여성, Glory for Gloire, ...). The next run
asks the model for them again. The 23 published products that used them stay as they are in the store until
they are published again; until a full `translate.py` run their record is `pending`.

**Checked 2026-11-17, wedge-set prompt lines** (`translate_eval.py --shops-root <sample>`, 15 products of the
wedge-set review, reviews left out, empty dictionaries; $0.07 translation + $0.15 judge): the base prompt's gender line
(C66: men's / women's / unisex only from 남성 / 남자 / 남, 여성 / 여자 / 여, 남녀; a hand is not a gender) and the
50002783 brief's 핀클리 / 핀칠리 Finchley, 리믹스 RMX, 제로 투어 Zero Tour (C68), 프로니즈 Pron (C29). "Men's" left the 8
titles that had it with no source (12079168386, 13017295953, 13372272290, 13382512411, 13384608635, 13406052242,
13312109978, 13830312687); 남 kept "Men's" (5414445973), 남녀 gave "Unisex" (13492459923, was "Men's Women's");
Pinkley / Pinchilly -> Finchley, Remix -> RMX, 0 Tour -> Zero Tour, Pro-Knees gone. One "Men's" came from the
spec row 성별 남성용 (12425620541). 9 of 104 texts flagged by the judge (a dropped flex "S", a spin claim, a leftover
"Legal", 노브랜드 as the shop's name: none from these lines).

**2026-11-18, the chipper brief's loft line** (not measured with a model: the owner delegated the decision, no paid call
was made). Two chippers stayed `untranslated` on "numbers changed": gpt-6.1-terra wrote "PGM Chipper" for "pgm 37° 칩퍼
치퍼" (12181419107) in all three calls of both job attempts, and left out "52도 56도 60도", the loft option's values, of
"CHIPPER Lab 골프 치퍼 52도 56도 60도 ..." (11664750138), while the same model kept the loft on about ten other chipper
titles ("PGM TUG019 35° Chipper-Putter" 6934029230, "Giga Golf RIC Chipper 35°" 4906542106, "... 35° 45°" 9993149923).
The likely trigger is the base prompt's title rule "No loft, flex or shaft codes (... the options say them)", meant for
joined codes ("11.5L", "#4 L") but read as covering a bare "37°"; the check is right (no note frees those numbers).
The base prompt is unchanged (its loft-code rule is right for the sets); `prompts/categories/50002784.md` says a
title's loft in degrees is a fact of the chipper and stays, a listed loft option's values too, with the two products
as the examples ("PGM 37° Chipper", "Chipper 52° / 56° / 60° Wide Sole"). Offline: `test_a_chippers_loft_stays_in_its_title`
(the brief reaches the prompt; the check accepts those answers and refuses "PGM Chipper"). It reaches the two products
when they are translated again (`translate.py fairwardgolf --only <id>`, the owner's word); a published title is not
asked again. A listed loft that is sold out (56° / 60° on 11664750138) stays in the title, as on the store's other
chipper drafts (9993149923's 45°): not handled.
