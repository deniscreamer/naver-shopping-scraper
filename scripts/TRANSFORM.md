# Transform: collected to prepared

The transform of collected lines into prepared products per shop, the held codes, and the record types; split from
scripts/README.md on 2026-11-16 (history: `git log --follow scripts/README.md`). The five package fields (weight and
size, the category defaults, the description images' OCR) are in [PACKAGE.md](PACKAGE.md) since 2026-11-16.

## How to use

Offline, deterministic, no network (repo root). `job.py` runs the same per product; by hand:

```sh
.venv/bin/python scripts/keep_run.py scripts/output/full-50002788    # keep the run before the next collection
.venv/bin/python scripts/run_transform.py fairwardgolf               # every kept run -> prepared/
.venv/bin/python scripts/run_transform.py fairwardgolf --full        # the same, every product prepared afresh
.venv/bin/python scripts/run_transform.py fairwardgolf --verify      # each cache record vs prepare afresh
.venv/bin/python scripts/run_transform.py fairwardgolf --diff        # then what changed, product by product
.venv/bin/python scripts/run_transform.py fairwardgolf --shops-root <copy> --copy-of scripts/output/shops --diff
.venv/bin/python scripts/prepared_diff.py old.jsonl new.jsonl [--fields status,brand,price] [--published-only] [--keys-out F]
```

`run_transform.py` takes the shop's lock (not while a job runs: `stop: <shop> is busy`, exit 2); `--verify` only
reads and runs anyway. It writes:

```
scripts/output/shops/<shop>/collected/<category>-<UTC time>/   products.jsonl, images/, manifest.json (read-only)
scripts/output/shops/<shop>/prepared/products.jsonl            one prepared product per line, rebuilt each run
scripts/output/shops/<shop>/prepared/report.txt                ready / held counts, held products and why
scripts/output/shops/<shop>/prepare_cache/<product id>.json    the prepare cache (below): derived, not backed up
```

What it prints, and what to do:

| result | means | do |
|---|---|---|
| `transform <shop>: N products from R run(s): X ready, Y held {codes}, notes {...}, T distinct texts to translate` | done, exit 0; ready products go on to translation and placement | the held ones: [Held codes](#held-codes) |
| `held <key>: <code> (<detail>)` (also in `report.txt`) | that product goes no further | its row in [Held codes](#held-codes) |
| `cache: H records used, M prepared afresh` | the prepare cache at work; any edit of `scripts/*.py` prepares the whole shop once | nothing |
| `stop: ...` (`ShopRulesMissing`), exit 2 | the shop or the category has no rules in `transform_shops.py` (a job stops earlier, at `job.py new` / `scroll`: the preflight's "missing A2", 2026-11-28; this stays the backstop for products collected outside a job) | ask the owner; skill `new-category-or-shop` |
| `stop: <shop> is busy: ...`, exit 2 | a job or another command holds the shop | wait for it (`job.py status`) |
| `--verify`: `identical`, exit 0 | every cache record equals a fresh prepare | nothing |
| `--verify`: `differs <key>: <field>`, exit 1 | a cache record is stale: an input missing from its signature | a code fault: report it; until fixed, `--full` |
| `--verify`: `nothing compared: no current record (run run_transform.py first)`, exit 0 | no cache record matches the current collected lines | run `run_transform.py <shop>` (no job running), then `--verify` again |
| a package field or its `confidence` looks wrong | the five fields | [PACKAGE.md](PACKAGE.md), How to use |
| a note in `notes` | never blocks | its rule below ([Prices, variants and options](#prices-variants-and-options), [Spec rows and the title vs variants](#spec-rows-and-the-title-vs-variants), [Description](#description)) |
| `test_prepared_golden.py` fails after a deliberate change | the golden prepared products differ | `UPDATE_GOLDEN=1 .venv/bin/python -m pytest scripts/test_prepared_golden.py`, read the diff (R-TEST-5) |
| `--diff`: `run_transform: diff: O old, N new, C compared: A added, R removed, X changed (field n, ...), S the same`, then `key<TAB>change<TAB>field<TAB>old<TAB>new` lines | what this prepare changed (the snapshot is taken under the same lock, before the run; the exit code stays the run's) | read it; the changed products already in the store: [What changed](#what-a-rule-change-changed-prepared_diffpy) |
| `--diff`: `stop: --diff: <path>:<n>: not a JSON line`, exit 2 | the old prepared file has a broken line: nothing written | rebuild without `--diff` (it rewrites the file) |

## Held codes

A held product is kept with its codes (`held: [{code, detail}]`) and goes no further: not translated (translate.py
writes `status: held`, no codes of its own), not placed, not published. Where to see them: `prepared/report.txt`
(`held <key>: <code> (<detail>)`), `job.py status` (`held <key>: [codes]`), `placement/placements.jsonl` (`status`,
`reason`), a job's `events.jsonl` (`not_taken` with its `reason`). The table is checked against the code by
`scripts/test_docs_held_codes.py`: a new code needs its row.

| code | stage | what it means | what to do |
|---|---|---|---|
| `collect_incomplete` | transform | the collected line has no details, specs or options answer; nothing else is prepared | collect the product again (server running), keep the run, `run_transform.py` |
| `price_unknown` | transform | the details answer has no product price (`discounted_price` empty) | look at the page: no price there either (not on sale): leave it; else collect again |
| `no_variants` | transform | the listing has option groups and no variant was chosen; the detail says whether paid variants were allowed (`paid=`) | paid variants off for the category: the owner decides (`transform_shops.py` `paid_variants`); else leave it |
| `options_unaligned` | transform | variant rows that do not fit the option groups (a row's values not one per group); one of them alone is never published | leave it held; read the line's `specs.options` and report (a server parser change follows server/docs/DEVELOPMENT_RULES.md) |
| `options_lost` | transform | the details answer names option groups (`has_options`, `option_groups`) and the page answer has no options at all (2026-11-28, PGA TOUR 602882338: four colours, published as one "Standard" variant) | collect again |
| `specs_folded` | transform | the 상품정보 list stayed folded at collection (`specs.is_complete` false) | collect again |
| `off_section_variant` | transform | a variant's option value says what the section does not sell (`CategoryRules.variant_screen`: the codes of listing_title_rules.json; 50002796 long-sleeve tops: a 반팔, cardigan, vest, cooling or outerwear (a 피스테, 2026-11-21, Malbon 12375182812) variant, 2026-11-21, 5418772209, 5751294772; 50002801 Golf Pants: shorts, a belt or a top (긴소매, 반팔, 맨투맨, 상의, 티셔츠 ...: Volvik's fleece long-sleeve tops 10933958968, 2026-11-24) or tactical work pants (텍티컬, tactical: Under Armour 8162342503, 2026-11-24) as a variant) | leave it held, or the owner sells the product without those variants |
| `seconds` | transform | shoes (2026-11-25): every pair a second, an option named so (스크래치상품) or the title (B급, 스크래치, 전시, 리퍼, 반품, 중고: `shoe_sizes.seconds_listing`; 4767184925); a second sold beside sound pairs is left out instead (note `seconds_left_out`), and a spiked pair beside the spikeless one (note `spiked_left_out`), a laced pair beside the BOA one (note `laced_left_out`, 2026-11-26); a one-variant pair with no option whose title adds "colour, 250" to its listing's name gets them as its options (note `size_from_title`, 2026-11-26, FootJoy 13262570386) | nothing: the shop sells sound pairs |
| `spiked` | transform | shoes (2026-11-26, the survey of 50001740's 399 products): the description or its images' text says spiked, a count of spikes ("총여섯 개의 스파이크", Nike 13177571447) or a spiked model's heading at a line's end ("S2G 여성 골프화 스파이크", adidas 8103049334) (`shoe_sizes.spiked_text`); never the spec rows (스파이크개수 "20개" counts the nubs of spikeless shoes) | look at the page: spiked, leave it held; else the owner's word |
| `boa_mixed_values` | transform | shoes (2026-11-26): an option some of whose values name BOA (보아, BOA, 다이얼, dial) and some not, after the laced and spiked leave-outs (ECCO 4608236603: "S-three 보아" beside laced "투어 블랙") (`shoe_sizes.boa_mixed`); held, never left out: a value without the word is often the BOA model itself (MNX15 "m011", adidas "ID8605") | look at each value named in the detail; a laced model: hold or the owner's per-product drop |
| `gender_vs_sizes` | transform | shoes (`CategoryRules.shoe_sizes`, 2026-11-25): a pair stated men's sold only up to 245 mm, or stated women's sold only from 260 mm (`shoe_sizes.section_gender`): the title's or the row's gender is a keyword | look at the product; the owner's gender in `<shop>/variants_by_owner.json` is not read for shoes yet: ask the owner |
| `size_unmapped` | transform | apparel (`CategoryRules.sizes`) and shoes (`CategoryRules.shoe_sizes`: a value with no size in mm, shoe_sizes.py): a size value with no US size, or two Korean sizes on one US size; no size option while the chart lists several sizes, or a colour and a size in one option (2026-11-20); the sizes chosen at the order (SIMPLE options of several values), not variants (2026-11-21) (apparel_sizes.py, [SIZES.md](SIZES.md)) | a brand row in the profile (`size_profiles/<profile>.json`), or the label read; never a guessed size; one product the owner answered: its `sizes` block in `<shop>/variants_by_owner.json` (2026-11-25, "The owner's sizes of one product") |
| `variants_by_owner` | transform | the owner's `<shop>/variants_by_owner.json` names every variant of the product (2026-11-25): nothing left out | read the entry against the page: a value as Naver writes it, or without its numbering |
| `option_values_unnamed` | transform | Lightweight Stand Bags (50002791, `transform._UNNAMED_COLOUR_HELD`; the stand-bag 100 review, 2026-11-27): a colour axis (색상 / 컬러 / 칼라 / color) whose every value is a bare number or code ("01" ... "06", PGM 6035160323): the buyer would choose blind; the detail names the axis and its values | look at the photos: the owner's names per value, or leave it held |
| `axes_over_3` | transform | more than 3 option axes: Shopify has 3 options per product (`MAX_AXES`) | leave it held |
| `no_images` | transform | no gallery photo saved | collect again; still none: leave it |
| `images_over_50` | transform | more than 50 gallery photos (`MAX_IMAGES`) | leave it held; tell the owner |
| `single_only` | transform | a `sets_only` category's listing (wedges, 2026-11-15) that sells one club only: every variant one club (a loft glued to letters "LH0160 Degree" counts; a bare club name "Sand Wedge" / "6 Iron" where `not_wedge_set` has no reason, 2026-11-17), the title sells one piece ("1개", "1pc") and no variant names a set, or the title says set or single ("또는", "개별", "싱글", "or single") with no option and no set named in the spec rows, the notice or the description (2026-11-17) | right as it is: the section sells sets. A set read as a single: the words in `transform.py` (`single_club`, `_ONE_PIECE_RE`), with a fixture |
| `not_wedge_set` | transform | a `wedge_sets` category's listing (50002783, 2026-11-16) that sells an iron set or a full set: an iron run in the title or a variant ("4-PW", "5-9", "3456789", "5 6 7 8 9"), a count of 6 to 16 clubs ("7피스", "12 Piece", "12개 세트"), a full set, a wood set or a junior set ("드라이버", "우드", "페어웨이", "460cc", "하이브리드", "유틸", "컴플리트" / "풀세트" / "완비" / "이그제큐티브" / "클럽 세트" with no wedge lofts, a putter or a bag with another club family or "클럽 세트", a bag with no wedge lofts ("카트백 골프 세트"), "주니어" / a child's age span ("Ages 6 to 8", "3-5세") with no "웨지 세트"; never a cover, a grip, a gift, a case or a wedge kind: "드라이버 우드 커버", "퍼터 증정", "무료 캐디백", "캐디백 수납", "하이브리드 웨지", "유틸리티 샌드 웨지", "우드티", "골프 백스핀", "컴플리트 웨지 세트", "풀세트 웨지 3종", a loft span "52-56 세트"), a practice set, a plastic toy or one adjustable club ("연습 세트", "연습용 폼 볼", "조절식", "플라스틱"), no wedge named at all (no 웨지 / wedge / AW-type letter / loft in degrees: stone splitters, golf pants, "Qi10"), one club (no set word and no two lofts in the title: "미라이 MW-25 ... 48도", "아이언 단품"; or one loft and one wedge letter with no set word: "아이언 AW 로프트 49도", 2026-11-17), a set of shafts with no wedge named after the agency's "골프 웨지" and no two lofts ("샤프트 플렉스 선택 - 3개 세트", "샤프트 세트 3개"; not "웨지 전용 샤프트 3개 세트", nor a wedge set or a set word written before the shaft set: "골프 웨지 세트 3종 (샤프트 세트 포함)", "... 3피스 세트 KBS 샤프트 세트") or a pack of tees of a material with no wedge set in the title and not a gift ("대나무 티 ... 1000개 세트"; not "+ 대나무 티 50개 증정"), 2026-11-17, every variant one club with three numbered irons or more ("8번 아이언", "7 Iron": MAZEL WM-X), or "아이언 세트" / "아이언 5개 세트" in the title without "웨지 세트" (unless each variant is one club); the detail says which | right as it is: Naver files them under wedges. A wedge set held: the words in `transform.py` (`_iron_run`, `_CLUB_COUNT_RE`, `_WEDGE_SET_RE`), a case in `scripts/test_wedge_sets.py`. One already in the store: withdrawing it is the owner's word ([OWNER_RULES.md](OWNER_RULES.md)) |
| `choice_in_text_only` | transform | a `wedge_sets` listing (50002783) with no option group at all whose text offers two loft sets as alternatives, read after `not_wedge_set`: the title writes two different bracketed loft groups or two loft runs joined by "or" / "또는" / "혹은" ("(48도 52도 56도) (50도 54도 58도)", "48°/52°/56° or 50°/54°/58°"), or a description line with a choice word ("선택가능", "택1", "중 택", "골라") has two such sets within it and the two lines before (Mirai 10504295292, 2026-11-18); not a loft range "(46도~52도)", one loft "(47도)" or one group with a stray copy of another; the detail names the sets in first-seen order. Also a `free_choices` listing (candles 50003353) with no option anywhere whose title or page title offers N colours ("글로우캔들 - 4컬러", Honey Flamingo 10525455038, 2026-12-10, the Sculptural 100 review; `_COLOURS_UNOFFERED_RE`): "the title offers '4컬러', no option chooses one"; no colour variant is made from the description images | right as it is: the set sold is the buyer's message to the seller, which we cannot send. A real set held: the words in `transform.py` (`_choice_in_text`, `_LOFT_GROUP_RE`), a case in `scripts/test_wedge_sets.py`. One already in the store: withdrawing it is the owner's word ([OWNER_RULES.md](OWNER_RULES.md)). A held product leaves the job's dedupe index ([DEDUPE.md](DEDUPE.md) "The index"): a copy is still caught against the live store product, not once that is withdrawn |
| `not_solid` | transform | a home scent (the six Home Scents leaves, `transform.SCENT_PIECES`; the owner 2026-12-06: solid only; the pilot of 5's review, 2026-12-11) whose labelled rows say liquid or gel though its title does not: a spec, notice or images' "label / value" row with a 제형 of gel, emulsion or liquid and not 고체 ("제 형 / 에멀션형(젤형)"), or a name, contents or weight row naming a bead or gel freshener ("제품명 / 아로니카센티드비즈방향제", Aronica 12373884160 titled "고체 200g") or a diffuser with its ml or sticks (구성 "디퓨저, 스틱", "디퓨저 500ml & 사쉐 15g", Lemier 11697687030); never prose, a 종이디퓨저 / 페이퍼 / 고체 디퓨저, Naver's "ml(g)" (`transform.not_solid`). Also (the owner 2026-12-11, "Убираем из продажи такие товары"): a 제형 of a solid with an oil ("고체, 오일"); a kit that ships a liquid, read on the description's lines and the images' rows, an oil word with a volume and a kit word or "동봉된 (향 / 리필) 오일" (Toanne 9595899408 "제품 2개당 ... 5ml 오일 서비스 1개 제공", Ion 4949658506 "장미 방향제 + 5ml리필오일", Allure 12095064312 "구성 : 석고방향제 + 송풍구클립 + 리필오일 5ml"; never 미포함, a paid add-on "(+1,900원)" / 추가구성 / 추가구매, an ingredient, usage advice: `transform.kit_said`); a car freshener, a vent or car clip in the kit ("+ 송풍구클립", "+차량 클립"); a plaster's refill in its 구성 row ("본품+리필", "리필") with a 용량 in ml or an oil said on a line or image row (Yeseoldam 13462037568 "향 오일 ... 3~5방울", 12016934183 "용량 5ml", 2026-12-11; never a solid refill or 미포함: `transform.refill_said`); dried plant material sold as the product, cinnamon sticks in the title or a name row without a solid piece's word (AN.J 4466842492; dried flowers on a plaster or tablet stay: `transform.plant_said`); the detail says which ("a liquid in the kit: ...", "a car freshener: ...", "dried plant material: ...") | right as it is: the section sells no liquids, car fresheners or dried plants. A solid held so: the words in `transform.py`, with a case in `scripts/test_transform.py` |
| `heads_only` | transform | a group of paid add-ons offers "헤드만 / head only" for free (2026-11-17, Miura's "웨지 샤프트": "◈ 헤드만 구매 ◈", the shafts paid): the price is the heads', a shaft costs extra, and the category's `paid_addons` is off, so the heads alone would be sold as the set (with `paid_addons` on: a note of the same code) | right as it is; to sell it, the owner turns `paid_addons` on for the category (`transform_shops.py`) |
| `random_design` | transform | every category (the owner 2026-11-28): a random design or colour sent, the buyer cannot choose: the title or an option name says it (랜덤, 랜덤발송, 색상랜덤, random: `transform._RANDOM_RE`), or every variant's value does; a random variant beside named ones is left out instead (note `random_variants_left_out`: Honma 5543663553 "캐디백 색상 랜덤", Tinkerbellu 9330242845 "...(건백 색상랜덤)"); a gift's random colour (증정, 사은품, 서비스, 덤 as a word, in the same bracket, in the clause between , / + | outside its brackets, or just before the random bracket: "골프공 증정(색상랜덤)") and the description are never read; a bracket is a clause of its own ("[사은품증정] 골프 장갑 색상랜덤" holds), 덤 inside a word (스타덤, 덤플링, 프리덤, 킹덤) is no gift (review 2026-11-28); nor the packaging's random colour (쇼핑백, 포장지, 선물포장, 봉투 in the same context: 13076632750 "색상 (쇼핑백 랜덤 출고)", 2026-11-30) | nothing: the shop sells what the buyer chooses |
| `knock_off` | transform (also run-level, `run_transform.py`) | every category (the owner 2026-11-28): a knock-off's word in the title or a variant value (패러디, 레플리카, 미러급, 정품아님, 이미테이션, 짝퉁, replica: `transform._KNOCKOFF_RE`; never 가품 alone, a refund promise), or, run-level, a dictionary or shop brand followed by 스타일 / 느낌 or a glued st ("말본 스타일", "타이틀리스트st": `transform.knock_off_after_brand`; a longer brand at the same place wins, 윈윈스타일; never "로그ST", "ST-MAX", "블레이드 스타일", "탁월한 느낌") | nothing; a real brand's product read so: the words in `transform.py`, with a case in `scripts/test_transform.py` |
| `made_to_order` | transform | every category (the owner 2026-11-28): engraving or printing to order in the title or in every variant, a word of personalisation needed (이름 / 성함 / 문구 / 네임 / 사진 각인 or 새김, 원하는 / 주문 / 개인 / 커스텀 / 맞춤 각인, 이니셜 각인 / 새김 / 입력 / 자수, 각인 서비스 / 가능 / 추가 / 문의 / 있음 / O / (+N원), 사진 인쇄, 레이저 마킹, a car's 주차번호판 (the buyer's phone number, Allure 12167547213, 2026-12-11): `transform._MADE_TO_ORDER_RE`; a value read with its option's name, "각인": "추가"); a bare 이니셜 / 각인 / 새김 is a stock letter or logo ("이니셜 A", "로고 각인"), and the no-engraving values are plain (무각인 / 미각인, 각인(없음), 각인 선택 안함, 각인 필요없음 / 불필요, 각인 X, 각인없이: `transform._NO_ENGRAVING_RE`, review 2026-11-28); an engraved variant beside plain ones is left out instead (note `made_to_order_left_out`), also when the title offers it ("각인가능"); never the bare 커스텀 / 주문제작 / 커스텀오더 (a club built to order: PING Prodi G 11235349742, Zestaim 11325739744), a 자수 / 레터링 design, or the text fields (a free name sticker: `personalization`) | nothing: the shop sells no personalised goods |
| `laser_device` | transform | every category (2026-11-28, `power.py`): a laser device, FDA (레이저 거리측정기 / 포인터 / 레벨 / 모듈 / 등급, 거리측정기, class 2 laser, laser rangefinder); never a bare 레이저 (welding 12769666975, PGM's bag 6502624011), a case or pocket for a rangefinder (거리측정기 포켓 / 파우치 / 케이스, a feature word between them skipped: 마그네틱 케이스, 정품 케이스), a gift in its own bracket or clause (사은품 rows, "거리측정기(추첨)": 13472156356, "+ 거리측정기 증정"); a feature word alone is the device's (거리측정기 마그네틱 / 자석 부착형 / 클립형 / 케이스 포함), a promo word of the device's own title too ("... 거리측정기 사은품증정", "... 정품 이벤트") | nothing; a rangefinder category: `power_ok` on the owner's word |
| `radio_device` | transform | every category (2026-11-28, `power.py`): a radio device, FCC (블루투스, Bluetooth, 와이파이, Wi-Fi, 2.4GHz, 전파인증, KC radio numbers R-R- / R-C- / MSIP- / KCC-, 무선 이어폰 / 스피커 / 충전 / 리모컨 / 마이크 / 연결) | nothing; such a category: `power_ok` on the owner's word |
| `battery_unknown` | transform | a category of `CategoryRules.battery_required` (the laser rangefinders 50002814, 2026-11-29): no strong text (title, options, spec and notice rows, the description's power rows) states the battery, and since 2026-11-30 no labelled cell of the description images' OCR either ("Power" below: `power.image_battery`), so neither the warehouse (a CR2 out, with the note) nor the description can be told | the agent reads the images' prose and gives the battery: a rule, or the owner's word (`specs_by_owner.json` only replaces an existing row, never adds one) |
| `battery_mixed` | transform | a `CategoryRules.battery_required` category (2026-11-30): no strong text states the battery and the images' labelled cells name a dry cell and an accumulator (several models in one listing: MyCaddie 5959799571's "배터리 / CR23V 건전지" and "배터리 / 리튬폴리머"); `batteries` is `removable` | the owner decides: leave out the dry-cell models' variants (`variants_by_owner.json`), or sell with the note |
| `character_license_unknown` | transform | a `CategoryRules.character_ip` category (Character & Novelty Headcovers 50002819, 2026-12-01, the agent's IP policy on the owner's delegation): the title, a spec or notice row, every option value, or (when no option value was left out for it) the description or its images' text names a famous third party's character (the words: listing_title_rules.json `character_ip`; Disney, Marvel, Star Wars, Peanuts, Sanrio, Pokemon, Kakao and Line Friends, Pororo ...) and the page shows no license: no 정품 / 라이선스 / 라이센스 / 공식 / 정식 / official in the title, no licensor or licensee in the brand, maker or importer row, no `page_evidence` (라이선스, 정식 수입, 공식 굿즈, 정품 인증 스티커, a hologram sticker, © Disney) in the description, the rows or the images; one option value naming one beside plain ones is left out instead (note `character_ip_variants_left_out`), a license found is note `character_licensed` ("Character IP" below) | the agent looks at the page: a license the words missed is a new `page_evidence` or `licensors` entry with its case in `scripts/test_character_ip.py`; else it stays out (the shop sells no unlicensed character) |
| `mains_220v` | transform | every category (2026-11-28, `power.py`): 220 V stated (AC 220V, 220V 전용, 정격전압 220V, 220볼트) and no 100-240 V / 110 V / 프리볼트 / USB / 5 V anywhere; a plug or cord word alone (콘센트, 전원 코드 / 케이블) never holds (the review of 2026-11-28: "USB 전원 케이블 (5V)", a net's "전원 코드 정리 밴드") | nothing: a US buyer has 110 V |
| `battery_only` | transform | every category (2026-11-28, `power.py`): the product is the battery itself, its title ends with the battery's noun, then only a cell size, capacity, count, pack or colour (건전지 4개, 건전지 AA 20개, 에너자이저 건전지 8개입, AAA 건전지 1+1, 보조배터리 10000mAh 2개입, 보조배터리 5000mAh 화이트, 전용 배터리 CR2, 배터리 팩); not a feature before it (내장 / 충전식 / 포함 / 대용량 배터리) nor another item joined before it ("발열조끼 + 보조배터리 세트": sold, the battery taken out) | nothing: taken out, nothing is left to sell |
| `agency_no_brand` | transform (run-level, `run_transform.py`) | a purchase agency's import (note `purchase_agency`) with no brand after the brand fallback (`brand_source: none`) where the category's `agency_needs_brand` is on; off in fairwardgolf since 2026-11-15 | the owner's brand in `<shop>/brand_by_owner.json` (skill `fix-a-product`), then `run_transform.py` |
| `held` | placement | the transform held it: not placed; `reason` is the transform's codes | the transform code's row |
| `unresolved` | placement | the category is split by an attribute (gender) and the product's value is unknown or in conflict (`reason`: `<attribute> <value>`), or no variant fits a section; the profile's `unresolved` is `hold` | read `evidence` in `placements.jsonl` / `report.txt`; a wrong attribute: skill `fix-a-product` (a template 성별 row the photos contradict: `<shop>/specs_by_owner.json`, below); else the owner decides ([PLACEMENT.md](PLACEMENT.md), "What an unresolved product does") |
| `no_profile` | placement | the product's Naver category has no placement in `placement_rules.py`; `publish.py` skips it without a word | add the category's placement: skill `new-category-or-shop` ([ONBOARDING.md](ONBOARDING.md) A3) |
| `duplicate_of_withdrawn` | dedupe (job `--dedupe on`) | a confirmed copy of a product the owner withdrew: never taken (`not_taken duplicate_of_withdrawn:<key>`) | nothing; a copy held for the owner: [OWNER_RULES.md](OWNER_RULES.md) rule 2 |
| `duplicate_of` | dedupe | a confirmed copy that is not strictly better (store grade, then reviews) than the one kept: not taken (`not_taken duplicate_of:<key>`) | nothing; `dedupe.py --pairs <shop> --job <id>` shows the pairs side by side |
| `duplicate_better` | dedupe | a confirmed copy strictly better: taken, and the old product is withdrawn as `replaced_by:<key>` once this one is published (still published, no fewer variants) | nothing; `lens.py dupes <shop>` to look |

Not codes of this table: a placement `reason` of `fallback: <value>` is placed (the profile's `unresolved` is a
section handle, the fallback section); a job's `not_taken` `already_published` and `card_not_found`, and its other
events: [JOB_AGENT.md](JOB_AGENT.md); `publish.py`'s ledger row `status: held` (the payload refused:
`Untranslated` / `PayloadError`, the reason is the exception) and a withdrawal with a `hold:` reason (a doubtful copy,
[OWNER_RULES.md](OWNER_RULES.md) rule 2): skill `publish`, `store-actions`.

## Transform (collected -> prepared, per shop)

The step after collection and before translation and Shopify: offline, deterministic, no AI, no English, no
network. Korean stays Korean; each prepared product lists the Korean texts the translation stage must translate.

### The prepare cache

Since 2026-11-16, `run_transform.py` and `job.py` keep each product's `prepare()` output and its
images' text read (`image_read`: off / not_read / the blocks) in `prepare_cache/<product id>.json` (line 1 the
signature, then the record) and use it while the signature holds; `run(..., cache=False)`, the default of the
function (tests, example_15), and `--full` do not touch it. The signature: the bytes of every non-test
`scripts/*.py` and of every `scripts/size_profiles/*.json` (taken when `run_transform` is imported: a process keeps
the code it loaded), the Python version, the
base rules and the measures table as loaded (per call), and per product the shop, run id and line number, the bytes
of the collected line and of the images' sidecar (read once for the hash and the record), and the rules variant of
its paid choice. `prepare()` reads no other file than the measures table and, for an apparel category
(`CategoryRules.sizes`), the size profiles (`test_prepared_golden.py` pins it). Never from the cache: the
choice of the newest line, the paid choices, the store-wide banners, the `.ko` files and the images' text flag
(shared blocks, `en.json`), the brand fallback, the agency hold and the report: the same bytes as a full build. A
cut-off or broken record is prepared afresh and written again. Any edit of `scripts/*.py` prepares the whole shop
once (about 30 s at 2,444). `--verify` computes each record that the next run would use afresh and compares:
`identical`, exit 0; a record that differs (an input missing from the signature) is named with its first differing
field, exit 1; it writes nothing and runs while a job holds the shop. Records of products no longer chosen stay
(about 85 MB at 2,444); deleting the folder only costs one full prepare.

### What a rule change changed (`prepared_diff.py`)

After a change of a rule, a dictionary of brands or the code (2026-11-16, the owner's five tools): which products
moved, in which field, and which of them are in the store (those wait for the owner: OWNER_RULES.md rule 1).

- In place: `run_transform.py <shop> --diff` (the shop's lock: no job running). On a copy, the real shop untouched:
  `cp -cR scripts/output/shops/<shop> <scratch>/` (an APFS clone, seconds for 13 GB), then
  `run_transform.py <shop> --shops-root <scratch> --copy-of scripts/output/shops --diff`, or `prepared_diff.py` on
  the two `prepared/products.jsonl`. `--copy-of` is required on a copy: the paid choices come from the jobs made for
  the real root and the brand dictionary is loaded for it alone, so without it the copy is prepared with no paid
  variant and no dictionary brand, and the diff is false (2026-11-16: 752 of 2,451 "changed", 0 with `--copy-of`).
- `prepared_diff.py old new [--fields f,g] [--published-only] [--keys-out F] [--json]` compares each product by a
  short summary a field: `status`, `held` and `notes` ("code: detail"), `brand` ("brand_ko (brand_source)"), `title`
  (title_ko), `price` (the variants' price_krw, min-max), `variants` (the option labels, `[sold out]`),
  `package.<field>` ("min-max (source cN)"; a category default "central of low-high (category_default kind cN)", its kind and numbers since 2026-11-25; also variant by variant, by sku, else naver_variant_id, else options_ko: the same values moved between variants read "<values> (per variant: k of n changed)" in the new column, 2026-12-10, the Sculptural 100 review: 7630803789's 12 of 24 variants swapping 205 / 350 g had shown as notes only), `images` (count and digest), `other` (the names of other parts that
  differ, once, in the new column; `(old only)` / `(new only)` for a part on one side). A list field shows on each
  side only what the other lacks. `--published-only`: the keys whose last ledger row is `published` (`--shop`, else
  the new file's shop), read from `--shops-root` (default the real shops: give the clone's root with a clone's files);
  its summary says `(published only)`. The keys file's first line is a `# ...: N products` comment. `--keys-out F` ->
  `--keys-file F` of `store_diff.py`, `publish.py --dry-run`, `lens.py products`. Exit 0 the same, 1 differences
  listed, 2 a missing or broken file.
- 2026-11-16, measured on a clone with `--copy-of`: today's code prepares the shop as its prepared file says, 0 of
  2,451 changed (an earlier "752 changed, 477 in the store" was the clone prepared without the jobs' paid choices
  and the brand dictionary, not a rule change).

### Kept runs

example_99 overwrites its `products.jsonl`: a run not kept before the next collection is lost. The shop is the
namespace of the source keys, one shop and one category per run; a product in several runs comes from the newest.
A run is copied into `<run>.partial` and renamed when complete; only folders with a `manifest.json` are runs.

### Prepared product

The record (`transform.Prepared`, `format: prepared/5`; the versions: [History](#history)): `key`, `shop`, `status` (`ready` / `held`),
`held` and `notes` (`{code, detail}`), `source` (run, line, link, channel_no, product_id, category_id), `product`
(`title_ko`, `brand_ko`, `brand_source`, `attributes` (`{gender: {value, variants, evidence, flags}}`), `options` `[{name_ko, values_ko}]`, `facts`,
`variants` `[{source_id, naver_variant_id, options_ko, price_krw, price_usd, sku, available, package}]` (a
multi-pack's variant also `pack` {count, from, boxes}, below), `pricing`,
`specs`, `personalization`, `addons`, `rating`, `reviews`, `images`; `power` only when a text speaks of power,
`pack` {count, from, boxes} only when every variant sells the same count, below), and `texts` `[{id, kind, ko}]`: the translation
worklist, `id = <kind>:<sha256(ko)[:16]>`, so the same Korean text has one id (one translation) in every product.

### Rules

Rules (`transform.py`, each from a real case, research 2026-11-05 on 23 collected sets: on 10 the naver-harvester
published, SKUs and prices equal on 201 of 201 variants):

### Prices, variants and options

- **Prices**: KRW = the product's price + the variant's `extra_price` (the page's own answer; option names are not
  parsed for money); USD = rounded up to the cent at the shop's rate (kept in the record; Shopify's cost and price
  are made at publication by the shop's price rule, see PRICE.md, The price); no compare-at, not taxable.
- **Variants**: the category's choice (`transform_shops` `paid_variants`, off by default; on for fairwardgolf
  50002788, owner 2026-11-06), made again from the page's options (`choose_variants`): the line's own choice may
  differ. Left-out paid variants: note `paid_variants_left_out`.
- **Options**: the option groups but CUSTOM / SIMPLE, the observed rows only, sold-out rows kept (`available: false`);
  an axis
  with one value becomes a fact, unless it is a colour axis whose one value is the model's code ("(L5)" under 색상,
  Voice Caddie L5 6202633616, 2026-11-30: no "Color: L5"; `transform._model_code_value`); an axis named 모델 / 모델명
  whose every value is only colour words is named 컬러 ("1.White" / "2.Grey", 8262396351; never "PF210(블루)" nor
  "블랙옵스+크롬 ..."); a bracket about the packaging leaves an axis name ("색상 (쇼핑백 랜덤 출고)" -> 색상, 13076632750), and one about a
  seller's promotion ("향기 선택 (2개 이상 구매시 할인)" -> 향기 선택, 9455050849, 2026-12-11); a seller's pick or
  recommendation badge in brackets leaves a value ("화이트 선샤인(V's pick)" -> 화이트 선샤인, OPTATUM 8719908880,
  2026-12-11; (MD pick), (MD추천), (추천), (BEST), (베스트), (인기), (신제품), (신상): `transform._BADGE_NOTE_RE`, never a fit
  advice "(up추천)"); a home scent's values all starting with one pack the title states lose it ("18gx15P 앤티크로즈" ->
  앤티크로즈 under the title's "18g x 15P", "대10p-시더우드" under "18g 10개 세트", Aronica 2354838725 / 5123515410,
  2026-12-11: `transform._without_pack_head`; the pack is the title's);
  one row -> one default variant; an axis about writing a review / a coupon
  (리뷰, 후기, 쿠폰, 적립) is dropped with its discounted rows. Where the category says so (`gift_axis_out`: chippers,
  2026-11-18) an axis that is the buyer's free gift (사은품 / 증정 in its name and no 옵션 / 구성, or every value starting
  with the gift word) is dropped too, one row per remaining tuple: its first row, in stock or not (its source_id, SKU
  and variant id do not move when one gift size sells out), available when any row of the tuple is, note
  `gift_axis_dropped`; a gift priced apart stays a choice (Missile 10421264752: 7 variants that were the free
  glove's sizes, now one). Under the same `gift_axis_out` (2026-11-30, the review of the 92 published rangefinders):
  gift wrapping is never an axis (`transform._drop_wrap_axes`): every value wraps (선물포장, 쇼핑백, "포장 O", a bare
  O under a wrapping name) or is the plain one (포장 X / 안함, 미포장, 일반배송, 단품, 한개씩 포장 / 개별포장: 2026-12-07, 9441117909), one wraps at least; the axis goes
  with the plain value's rows kept (else the cheapest of each remaining tuple), note `gift_axis_dropped` "...: gift
  wrapping (...)" (Voice Caddie L6 10164278170: 8 variants -> 2; A1 Slope 13720124429, Laser FIT 2 13095895709 /
  13076632750 "포장 O / X"; Dormie 11206677153 "고급 쇼핑백+리본" at +1,000 KRW; a PXG Boston bag 11327161910 "일반배송 /
  쇼핑백"); a value that is neither (a case, a 선물박스 set, a colour) keeps the axis. A free gift crossed with the
  colours in one value ("미스티그레이_세인트나인볼", Laser FIT 2 13094821390, "+사은품" in the title; every colour with
  every gift, one price per colour, the gift in Hangul and no colour, size or hand) is cut to the colour
  (`transform._split_gift_values`, the raw tuple kept for the SKU, the same note). Where the category says so (`no_choice_out`: knit cardigans 50002797, the owner
  2026-11-19) a value that says "no choice" (선택안함, 선택 안함, 없음, 필요없음, 선택없음, 미선택, the whole value) is no
  version: the rows that carry it go, and an axis whose every value says so goes whole (one row per remaining tuple),
  note `no_choice_dropped`; off for the clubs (their golden products unchanged). An axis whose "no choice" value is
  the cheapest row of every remaining tuple, its other values all at extra cost, is a paid add-on (2026-11-20, DGB
  10972881555: trousers at +31,900 KRW beside the cardigan): with the category's `paid_addons` off its "no choice"
  rows stay and the axis goes (the product at its base price, the same note), on: the axis stays whole. An axis named
  a service (서비스, 스탬핑, 각인, 레터링, 이니셜, 메시지, 포장) whose "no choice" row and its other values cost the same is a
  free service (2026-12-11, Honey Flamingo 10737900440 "스탬핑서비스: 없음 / 있음 (...배송메시지에 기입...)"): its "no
  choice" rows stay and the axis goes (`transform._free_service_axis`, the same note), never the service's rows (the
  order tuple asked for stamping). Over 3 axes: held; over the shop's variant cap:
  the first ones are offered (`variants_capped`, below).
- **Shared rules, every category** (the owner 2026-11-28; `transform.shared_title_rules`, after the section's variant
  screen, before the attributes): a variant whose value sends a random design or colour (not a gift's) is left out,
  note `random_variants_left_out` ("N variants: values"); one engraved or printed to order (각인 추가, 이니셜 각인; not 각인(없음), 각인 선택 안함, 미각인),
  note `made_to_order_left_out`, also when the title offers the engraving; every variant so, or the title (or, random, an option name), holds `random_design` /
  `made_to_order`; a knock-off's word holds `knock_off` (Held codes). The variant cap and the package rows were
  computed before the leave-out, as for the shoes' seconds.
- **Power, every category** (the owner 2026-11-28): "Power: batteries, lasers, radio, mains" below.
- **Matches and lighters, every category** (the owner 2026-12-07): "Matches and lighters" below.
- **SKU**: the shop's prefix + 24 hex of sha256({schemaVersion, sourceId, tenantOfferKey}) (the harvester's recipe).
- **The owner's spec row** (run-level, `run_transform.apply_specs_by_owner`, after the brand fallback; never in the
  prepare cache; 2026-11-18, LABOUM 12748958315): `<shop>/specs_by_owner.json` (`{entries: {key: {rows: {label_ko:
  value_ko | null}, why, at}}}`) corrects one product's shown row where only the photos contradict it: a string
  replaces the value (order and `for_ko` kept), null drops the row, a row is never added. Notes `specs_by_owner`
  ("성별: 남성용 -> 여성용" / "-> dropped") and `specs_by_owner_unused` (a label the product does not show); a value
  equal to the row's changes nothing and adds no note. The texts are rebuilt; a changed 성별 extracts
  `attributes` again as prepare does (the listing's evidence kept, the row's evidence source `owner:성별`); null on
  성별 only removes the row's evidence: the gender falls back to the title, the listing and the variants, and only
  when none of them states one is it unknown, held `unresolved` in a category split by gender (50002788, 50002670).
  The report adds "specs_by_owner: N entries, N applied, N unused, N keys not prepared". The rows are the
  description's input only (`describe.py` packet; [PUBLISH.md](PUBLISH.md) "Not sent"): after `run_transform.py`,
  `translate.py <shop> --offline` (the new value from the spec_value dictionary), then `describe.py --only <key>`.
- **The owner's variants left out** (in prepare, before the options, the variant cap and the sizes; in the prepare
  cache's signature; 2026-11-25, the owner's yes answers to the Fable size review: 8191027841's basic joggers,
  7455950253's 사선포켓 and 밀리터리 styles, 6033600342's 기모 / 밍크기모, styles whose sizes the seller writes
  inconsistently): `<shop>/variants_by_owner.json` (`{entries: {key: {drop: {<option name or index>: [values]}, why,
  at}}}`, `run_transform.variants_by_owner`, passed to `transform.prepare`). A value matches as Naver writes it or
  without its numbering ("3-2. 밀리터리(일반)" = "밀리터리(일반)"), never a part of another ("사선포켓" keeps
  "사선포켓Ver2"). Notes `variants_left_out_by_owner` ("N variants: option: values") and `variants_by_owner_unused`
  (an option or value the product does not show); every variant named: none left out, held `variants_by_owner`. The
  report adds "variants_by_owner: N entries, N applied, N with a value unused, N keys not prepared". An owner file,
  like `brand_by_owner.json`: written only on his word, in the state backup.
- **The owner's sizes of one product** (2026-11-25, the owner's answers on five products held `size_unmapped`; each a
  word on that product, never a rule): the same file's entry may carry a `sizes` block beside or instead of `drop`
  (`{entries: {key: {sizes: {gender, read_as, same_as, size}, why, at}}}`; `run_transform.sizes_by_owner`, both read by
  `run_transform.read_owner_variants`, passed to `transform.prepare` as `owner_sizes`, in the prepare cache's
  signature). `gender` "men" / "women": the category's profile of that gender (`CategoryRules.sizes_mens` /
  `sizes`), as if the product stated it (the sizes only; adidas 9069946345 men's: W30..W36). `read_as` {value:
  label}: the US size computed as if the seller had written the label, the seller's value kept as the Naver value
  ordered (`sizeKo`), the label in `product.sizes.values[].read_as` (WAAC 11814351207 2 / 3 / 4 = S(90) / M(95) /
  L(100); Nike 13660201494 S = XS (US 0-2)). `size`: the one size sold where the page's fields disagree, a
  사이즈 fact (and the title's colour when the title ends "colour, <that size>"), `title_size`'s guards yielding
  (12994831966: the title's 110, its 모델명 ends 95). `same_as` {value: another value of the size option}: one size
  written two ways, merged into the other, each variant keeping its own Naver value (`naver_options_ko`), never where
  one choice of the other options sells both (아크나인 7496732129, the owner's option A: the winter type's bare S..XL
  under the 간절기 type's S(25~26인치)..XL(31~32인치)). Notes `sizes_by_owner` (what was applied) and
  `sizes_by_owner_unused` (a value the product does not show, a size beside a size option, a field no rule reads).
  The report adds "sizes_by_owner: N entries, N applied, N with a field unused, N keys not prepared". Golden fixtures
  get the owner's entries from `fixtures/owner/variants_by_owner.json`.
- **Specs shown**: all 상품정보 rows but 상품번호, 제조일자, 유효일자 (a template's "2999.12.31.", 2026-11-27), 이벤트,
  사은품, 인증정보 (purchase-agency / KC legal text)
  and pointers ("상세페이지 참조"); "(구매대행)" / "해외구매대행" and a bracketed importer ("일본(IRUGI SHOJI)") are
  taken out of 원산지 (brackets inside brackets too: "중국산((주)위스트OEM)" -> "중국산"), except a bracket hedging the country, which is the origin
  ("미국산(미국 외 제3국)" -> "미국 외 제3국", 2026-11-27). Option names and values are
  shown with single spaces, and without the seller's numbering ("선택1 9도SR" -> "9도SR") or letter marker ("A:그레이"
  -> "그레이", 12276073493, 2026-11-27; the letters run A, B, C ..., so "S: 90" sizes keep theirs) when every value of the axis has it and the values stay different (else kept,
  note `option_values_duplicate`); add-on groups and names without theirs ("1-1.남성 장갑"). Under an option name
  marking 상품 번호 ("칼라/스트랩 「상품 번호」", 13454840028, 2026-11-27) the seller's item number leaves every value
  ("Navy/싱글 「3295」", "(3295)" -> "Navy/싱글") and the mark the name, when the values stay different. Since
  2026-11-28 (the travel covers' pilot of 30, every category): a value wrapped whole in brackets loses them, an axis's
  value or a one-value fact ("(블랙)" -> "블랙": Callaway 7868705192 went out "(Black)"; `transform._unwrapped`); a
  doubled closing bracket left after a shared tag goes ("(ALL))아이언맨" -> "아이언맨", not ")Iron Man": VOLVIK
  10655682668); words every value starts with go when each is a brand or product word of the title (Hangul or Latin
  letters, 2 or more, written in the title) and each value left is one colour word ("글렌 항공커버 블랙" / "... 그린" ->
  "블랙" / "그린": Glen 9440018039 / 9440018045, `transform._without_shared_head`; "카르쉐 치퍼 골드 35도", "사계절 남성
  그레이 2XL" keep theirs), and the axis is then named 컬러 unless its name already says a colour ("글렌 남성용" went
  out "Men's"). Never a size every value shares ("M 블랙"), a number or code ("21102 백세트 그린", 13022246464), a
  word naming another component (백, 백세트, 골프백, 스탠드백, 캐디백: "골프백선택: 스탠드백 바퀴형 블랙", 13527955870),
  nor in a full set's category (50002788, `transform._SHARED_HEAD_OFF`): both had gone out "컬러: 블랙" under the first
  rule (the review of 2026-11-28). On the shop's 5,064 lines it changes 6 products' options (the two Glen covers, two
  shoes' 품명 "버디 화이트" -> 컬러 "화이트", 5400467330 / 6115114601, and 기모 / 긴팔 heads, 5221843532 /
  5857396168). The SKU keeps the raw tuple.
- **Stand bags (50002791, the 100 review, 2026-11-27)**: an axis named by the product's noun (캐디백 / 골프백 /
  스탠드백 / 골프가방: Bushnell 13822857342 "Golf Bag: Black") is a placeholder name (`transform._PRODUCT_NOUN_AXES`;
  not in a full set, where 캐디백 is the set's bag); a colour axis of bare numbers or codes ("01" ... "06") is held
  `option_values_unnamed`; a title naming both genders or 공용 over a one-gender 성별 row is unisex and the row is
  shown 남녀공용 (`transform._UNISEX_TITLE_OVER_ROW`, [PLACEMENT.md](PLACEMENT.md) "The order of evidence").
- **Golf Travel Covers (50002793, the pilot of 30's review, 2026-11-28)**: a refurbished second, a B-grade, defect,
  display, scratched or returned piece sold as a variant beside new ones ("썬셋 오렌지 (리퍼브제품)": MacKulty
  13156779017 sold two at $249) is left out, the new ones sold (the listing title rule `refurbished`, listing_title_rules.json,
  in `CategoryRules.variant_drop`; note `off_section_variants_left_out`; every variant one: held `off_section_variant`);
  a title naming one is left out at the listing. The shoes' wider `shoe_sizes.SECONDS_RE` is not reused: its 중고 and
  리퍼 read "중고등용" and "페리퍼플" in other categories' values.
  The cover's own weight in grams is read from its images (`description_measures.OWN_ITEM`, passed by
  `transform._image_measures` as `read_rows(own_item_g=...)`, with the category's other-item words as
  `other_item=description_measures.OTHER_ITEMS.get(...)`, an own_box row's too; "무게:약624g", 8311105370; 9 of the
  35 covers read one, 7 kept, 2026-11-28); a stated weight above the row's default package (850 g: "910g (±0.3g)", 10613233219; 870 g,
  10337628864) is refused by `product_over_package` (`compared`, `rejected: above_package`) and the default 550 / 850 g
  stay ([PACKAGE.md](PACKAGE.md)).
- **Rows that are not versions**: a row asking for a delivery message (배송메세지) is dropped, and so is a row or an
  add-on choice that only asks the buyer to contact the seller (문의, 연락주세요, 톡톡 with no club, shaft or count:
  2026-11-15); a free add-on group of a paid extra left out, by the item before its "/" ("트위스트캔들[1]/향" beside
  the paid "트위스트캔들[1]/컬러": Dear My Candle 10840740120, 2026-12-12, its scents described as the taper's); a phone number or a "(문의...)" note leaves an option name, and a seller's note leaves the values
  when they stay different ("L/세금미포함", "A(주문전문의)", "(오늘출발)" -> "L", "A"), and so does Naver's trailing
  price hint ("골프거리측정기 단품(+0)", "(+5,000원)" -> "골프거리측정기 단품"; Dormie 11863876681, 2026-11-30; a value
  that would equal another keeps it); a one-value axis named like a hidden row (상품번호) is not a fact.
- **Delivery**: `delivery` from the page (fee as charged, scope international / domestic, customs, lead time);
  notes `shipping_paid` and `overseas_shipping`. In a shop with the price rule the base fee of a PAID or
  UNIT_QUANTITY_PAID listing goes into the purchase; any other fee type counts as free (see PRICE.md, The price). An
  `extra_fee_text` that is only the return fee the notice states ("18000" = 반품비용 편도 18000원) is dropped;
  another bare number ("7000" beside a 4,000 area fee) is kept.
- **Notes for later stages**: `option_name_placeholder` (an axis named 선택 / 선택2 / 옵션 / "옵션+..." (a fact with such a
  label gets an empty label), an Amazon label of another kind than its values, or the product's model code ("T200",
  its 품번; Dormie 11863876681, 2026-11-30), or a pack ("40g 2P세트", "10gx3개": Aronica 12669131693, 2026-12-11,
  `transform._PACK_AXIS_NAME_RE`): name it from its values in translation), `paid_addons_left_out` (how many paid add-ons were not offered), `title_names_one_variant` (a
  word of one option value is in the title, "12종", while others are sold too: the translation keeps the title to
  what every variant is; in the candles (`SIMPLE_TITLE_WORDS`, 2026-12-07) a value of a SIMPLE choice of several
  too, the operator's pick at the order: Siwolhyang's free scents, "... 피오니" 9345531174; words that together point at part of the values count, "12종" with 12종 / 9종 x 스틸 /
  카본, "10.5R"; 여성 / 남성 do not when the title names both),
  `few_pieces` ("[3PCS]" in the title or 모델명: a few clubs, not a full set), `purchase_agency`
  (구매대행 in the specs / notice / delivery policy), `description_mentions_gifts` (이벤트 / 사은품 rows are hidden,
  the description still promises 사은품 / 증정), `variants_capped` ("486 -> 100": more combinations than the
  shop's cap; the first ones are offered, in stock and cheaper first, one row per option value first so every
  value stays on sale; not held; a shop with `ShopRules.cap_every_value` (Choux, 2026-12-10: 4 of Dear My Candle
  12129241184's 8 scents were gone when the rows were picked by new pairs only) takes a value of any axis not offered
  yet before more pairs whenever the pairs' pick leaves one out; golf keeps the pairs' pick). `description_ko` and `description_images` (the seller's boilerplate out, see
  Description; what was cut in `description_dropped`) are carried for the later stages (not in `texts` yet).
- **Pilot 20 (2026-11-06)**: a variant carries `today_dispatch` (the seller's todayDispatch per variant: one of two
  may ship today); a tag every value starts with ("[당일출고]") and a "(선택)" in front of an option name are left out
  (the SKU keeps the raw tuple; values one once whitespace is ignored are one value, spelled spaced:
  "슬림일자블랙" / "슬림일자 블랙", 6348591839, 2026-11-24; a row that then repeats another is left out, either order); past the cap the rows are taken in turn from each value of the first axis; notes
  `few_pieces` also from 총클럽개수 of 5 or fewer, `gift_hidden` (a hidden 사은품 row naming a thing in the box, not
  points or a coupon: "오리지널커버 증정"). `delivery.lead_time` passes through: check `today_off` before
  `today_cutoff`.
- **Run 40b (2026-11-07)**: past the cap, rows that cover the most pairs of option values first, the rest shared over
  the first axis; few_pieces from "(3종)" / "(2종)" / "하프세트(5P)" too, the title's count winning over a wrong
  총클럽개수 row, never on "10+1pcs" or when a variant is a full set; 원산지 brackets naming 2+ countries kept; a SIMPLE
  option of one value becomes a fact (several: note `simple_options_left_out`, or the buyer's options: "Free
  choices" below); an axis named 색상 whose values are
  not colours is a placeholder name; add-on codes ("[G192]01_") left out; "택1" numbering left out. Seller data
  patterns behind these rules: [SELLER_DATA.md](SELLER_DATA.md).
- **Free choices** (`CategoryRules.free_choices`, candles 50003353, the owner 2026-12-08): a seller's SIMPLE groups of
  several values (Siwolhyang's 컬러, 산타캔들 컬러 / 트리캔들(5단) 컬러 and its five 향, each 0 KRW) are option axes crossed
  with the variants (`free_choice_rows`; a paid value adds its price), so the buyer picks one and the variant's
  `simple_ko` ([{group, value}] as written; the `source` metafield's `simpleKo`) tells the owner what to pick on
  Naver. Never a fourth option (the combinations that vary plus the groups over 3: the note stays) nor a name
  taken by a combination axis. A crossed product keeps up to 100 variants, every pair of values (the cap above);
  its sets are the ladder's first sizes that fit (PRICE.md "Sets"). Why variants: the storefront carries no choice
  outside the variants to the cart (`custom.required_selections` blocks the purchase), and 47 live products had
  sold the scent as a note the buyer never saw. The title's one-variant words count a crossed group once.
- **A home scent's three options** (the owner 2026-12-11; PRICE.md "Sets"): its free option with the fewest values
  becomes a required text field (`personalization`: the option's name, its values in the placeholder; note
  `axis_folded_to_text`), more while over 33 variants, after the random and made-to-order values are left out, every
  pair kept until then (no cap): Set Size then fits (`transform.fold_free_options (off: `FOLD_ON`, 2026-12-11, a required field shows no add-to-cart yet)`). The placeholder lists the values
  on sale while within 32 Korean characters, then "외 N종" (the translation's 80); a folded variant has no
  `naver_variant_id` and carries `folded_ko` ([{group, values}], the `source` metafield's `foldedKo`); nothing
  folded or still over the cap: capped as any product, every value kept (the code review 2026-12-11).
- **Text fields** -> `personalization` (label without ★ and "(필수)": `required` says it); **add-ons**: free ones
  on sale and in stock: free ones, paid ones too with the category's `paid_addons` (`price_krw`, `price_usd`);
  a group named (필수) / (필수선택) is `required`. Why per category: a set's photos often show the extras (bag,
  covers, utility clubs); sold without them, a buyer takes them as part of the set (owner 2026-11-06).
- **The wedge-set review, variants and options (2026-11-17, W5)**:
  - a picker's club slots (axes named alike but for a number, "옵션 1/2/3", "SB웨지1/2/3"; wedge-sets categories only):
    a row with one value on two slots ("56+56", the owner's value: not sold) is left out, and an order of a set
    already offered is that set (its ascending-loft row kept when buyable at the first buyable row's price, else
    the first buyable: D3, 2026-11-17, `_slot_row`; the SKU is that row's: a resend of the 10 published MG5 changes
    146 variants' SKUs, so Shopify makes new variant rows, counts, prices and KRW unchanged), before the cap: MG5 343 -> 35 rows; note
    `slot_rows_merged` ("343 -> 35 rows (133 with a value repeated on two slots, 175 reordered)"); the merged slots
    are left out of the word match of `title_names_one_variant` and `specs_name_one_variant` (a slot that lost "60도"
    names no one variant; the title's lofts vs the sets sold is `title_lofts_not_sold`); C01;
  - two axes saying one thing (the second is the first with a leading word, "Black 52 56 Degree" for "52 56 Degree",
    "Set" aside): only the rows where they agree, note `axes_repeated` (Yamato 13754846756: 266 -> 14 rows, 6 sets;
    C56); then (2026-11-17, the wedge pilot) one of two axes that the other decides on every row and whose changing
    words are in the other's value ("50/54/58 Degree-3PCS" under "SILVER 50/54/58 Degree", "Black Right Handed"
    under "Black 52 56 60 Set"; its words the same on every row are the listing's facts) is left out: one axis, the
    SKU the raw pair (no new variant rows on a resend), the note `axes_repeated` "... said by ...: one axis"
    (`_repeated_axis`; wedge sets only: a full set's iron axis repeating the driver's flex names the set's parts).
    Amazon's "Style Name" / "Pattern Name" is a placeholder name, named from its values in translation; on the shop:
    28 wedge sets, 5 live (12557380462, 13261483119, 13754846756, 13164555233, 13383025767) on a resend only;
    an Amazon label of one kind over values of another ("Shaft Material" over "TALL LENGTH (PLUS 1 INCH)", AGXGOLF
    13390487313, 2026-11-18) is a placeholder too: a Latin name of exactly one kind (material, flex, hand) that no
    value says, while every value says one same other kind (length, material, flex, hand, loft, colour as whole
    words); one value saying the name's kind keeps it ("Steel - 1 Inch Shorter", 12079165169; "합금(Alloy Steel)",
    9703030793; "Left" / "Right" under "Hand Orientation"), and a Hangul name is never judged (`_axis_misnamed`;
    on the shop: 1 of 3,173, live, on a resend only);
  - a value of exactly 25 characters (Naver's cut) is whole again from the description's option list ("옵션 이미지"
    ... "상세 이미지") where exactly one entry is longer and starts with it and the rest of it holds no other value of
    the row; in a wedge-sets category Amazon's index in front of every value of an axis ("1 52 56 60 Degree Set
    Tarnish") is not shown when the values stay different (not a count or a club: "3 Wedges", "7 Iron"); the SKU
    keeps the raw tuple (C52);
  - a one-value colour axis whose value is a set and names no colour ("Color: Wedge Set", "색상: 52/56/60도 세트") is a
    fact with no label, as a placeholder name's (C51);
  - add-ons: in a group with paid ones, a free entry framed ▣◈■◆ is a heading ("▣ KBS ▣") and "헤드만 / head only" is
    the product itself: neither is an add-on, and the product is held `heads_only` where paid add-ons are off (a note
    `heads_only` where they are on; Miura, C57);
  - `few_pieces`: a bare "P" after a Latin letter, "#" or "-" is no count ("D3P", "NX-1 P/A", "db4P";
    "3PCS", "5P" stay; C37).

### Reviews

- **Reviews sanitized** (`review_clean.py`, the owner 2026-11-08). Every review is kept with its score; only a
  sponsored one is dropped.
  - **Cut out:** spans about the Korean purchase, since they do not describe our shop: shipping, customs, prices in
    won, value for money, the seller and their service, packing, the seller's gifts, other platforms, review
    promises. Filler is cut too: thanks, wishes, "잘 쓰겠습니다", decoration. A span is a whole clause up to its joint
    or the sentence end and never crosses a product word, so "배송도 빠르고 디자인도 맘에 듭니다" -> "디자인도 맘에
    듭니다".
  - **Kept, on purpose:** short praise, "not used yet", criticism.
  - **Grades:** `text_grade` is `full` (names the product), `short` (an opinion) or `rating_only` (no text left: the
    score and the photos stay). `text_quality` 0..100 gives an order.
  - **Where the patterns come from:** agents mined them on 666 real reviews (`fixtures/reviews/golf_50002788.jsonl`)
    and checked each other's work. `test_review_clean.py` runs on all of the corpus: no review lost, no won amount
    or decoration left, no product word cut.
  - **On the 143 trial sets:** 448 of 448 reviews kept: 263 full, 154 short, 31 rating only, 192 trimmed.
- **Reviews**: the selected reviews (video posters already photos), rating and count from Naver's summary.

### Spec rows and the title vs variants

- **Spec rows vs variants** (`spec_variants.check_specs`): a row is compared with the sold combinations on one fact
  read the same way from both. Material is STEEL / CARBON ("남성용 SR스틸" is steel), and bare R / S values take a class
  only when the description writes it on the whole value, "스틸(S) / 카본(R)". Club count is a stated total (12종 / 9P /
  13PCS / 10개세트 / "4스틸") or the clubs of a full part list ("드라이버 우드 유틸 7아이언 퍼터" = 11). The composition rows 아이언개수 /
  아이언 구성 / 풀세트구성 are one set: they follow 총클럽개수, else the fewest clubs they imply. A 풀세트구성 naming several N아이언세트 is a
  checklist and stays product-wide. Model year is 출시 2026년형 vs XR26 / "XR 24". A row that fits no variant is dropped
  (note `specs_fit_no_variant`). A row every variant's own value already states (스틸9P / 카본12P) is dropped (note
  `specs_stated_by_variants`). Otherwise the row is kept with `for_ko`, the option values it fits as written (`아이언 구성`
  -> `["12종"]`; note `specs_bound_to_variants`). Composition rows with no decidable set are dropped (note
  `specs_composition_undecided`). Other rows whose words fit part of the values (모델명 ... 9종) get
  `specs_name_one_variant`, printing the row as written and its own span ("모델명 26캘러웨이 풀세트 XR26 FULL SET 12PC: XR26").
- `title_names_one_variant` (`spec_variants.title_one_variant`): the words are reported as the title writes them, in
  title order, and words that touch are one span ("XR26", "9도SR"). A gender word counts only when every value without
  it names the other gender. 백포함 / 백세트포함 / 캐디백포함 are the same thing. A value that is one Hangul word of four
  syllables or more matches the title with spaces between them ("캡틴 아메리카" is "캡틴아메리카": VOLVIK 10655682668,
  2026-11-28; `spec_variants._joined_hangul`); a word inside a longer value never joins two title words. A part-list value counts as its club count, so
  "(클럽10개)" names "드라이버 유틸 7아이언 퍼터". 2026-11-30 (the rangefinders' review): a lowercase letter glued to a
  model number is the model's when the values without it sell the same number bare (Nikon 5535728774 "Coolshot 20i" /
  "Coolshot 20": no note "i", which had made the title "Coolshot 20"; `spec_variants._model_suffix`, also for
  `specs_name_one_variant`); a colour word inside a Hangul word of three syllables or more of the 모델명 row that no
  value is, is no colour (Welsense 13430456197 "블랙이글": no note "블랙"; also 13719864286, 11158564401, 5846656547
  "그린록", 12990707957 "뉴그레이트빅토리"; a 모델명 that repeats the title hides nothing).
  An import title's end that is one variant's option values in Latin, the page's first option the import tool appends
  ("... 골프 클럽 58 Degree Silver RH", 13468791008), is one span of the note too (`spec_variants.title_variant_tail`;
  2026-11-16) when that variant is not sold or is one of several sold; the words of the note inside it are not repeated.
  A tail with ", " or no letter (a bare loft "52") is not taken. It fires in every category: measured on the store
  76 notes change, 26 wedge sets and 50 junior sets ("Left, Putter" becomes "Left Hand Putter").
  A placeholder value appended ("… 오른손 옵션 1", "Option 2") is a tail too, with its Hangul and even as the one variant
  sold (2026-11-17, C53: 13566627679, 13566628089). A colour counts in either script, the value "Black" and the title's
  블랙 (not when 및 / 와 / / / , / & joins it to another colour: the title lists the choice), and a Hangul value inside
  the product's brand as the title writes it is not one ("블랙" of the brand 블랙티) (2026-11-17, C47: 10 BombTech
  "Black" notes in, 2 블랙티 notes out, 1 "SILVER" on a QI35 driver set (50002788)).
- `title_lofts_not_sold` (wedge_sets categories, `spec_variants.title_lofts_not_sold`; 2026-11-17, C46): the title's
  wedge lofts (two digits, 44-72; not with a unit: "45인치", "58인치+", "50대", "60 kg", 개 / 종 / 피스 / cm / mm; a
  range's ends "48-72도" do count) that no set sold has, or a run of them that no one set sold holds (the union of
  several sets written as one list: "50/52/54/56/58/60" over 50/54/58 and 52/56/60; a 64 or 72 no set has). The sets
  sold are the kept variants' values when each names two lofts or more with 도 / ° / degree / a set word, else the one
  fact value that does; sets written one after another, each closed by 도 ("52/56도 50/56도"), are each a run. Detail:
  "50/52/54/56/58/60 (sold: 50/54/58 | 52/56/60)"; the translation writes only a set sold. Measured on the shop: 66
  products (34 in the store), all 50002783.
- `title_cut` (wedge_sets, a purchase agency's title; `spec_variants.title_cut`; 2026-11-17, C48): Naver cuts an
  agency title at 50 characters, inside its loft list ("… 52° 갭 웨지GW 56° 샌드 웨지S"): 46-50 characters, the loft run its
  last words and all the title's lofts, then a cut word or a lone letter / digit, or two lofts at most. Detail
  "'S' cut, 2 lofts written[; a count written]"; the translation drops the cut word and writes no count the title does
  not state. Measured: 34 products (26 in the store). The lofts the description or the images state are not used.
- `title_word_unproven` (any category, a seller of `spec_variants.TITLE_WORD_HABITS`; 2026-11-17, C67): the agency
  102454334 writes 단조 / 포지드 (forged) into its titles; the note names the word when no line outside the title says
  forged (forg- but not forgiv-, 단조, 포지드, 연철, mild steel, soft iron) in the typed description, the spec values or
  the images' rows of a current sidecar (a line copying the title is no source, nor one copying its start with an
  OCR slip: similarity 0.85 or more). Detail "단조"; the translation leaves
  the word out (the title's model sees the title only, a prompt cannot help). Measured on the shop: 22 products (6 in
  the store), 20 of 50002783 and 2 of 50002787 (13383523012, 13385062112); 3 more titles of the seller with the
  images' stamp "FORGED" (A11N SPORTS 13385305765, 13389329777; Lazrus 52 13385614482) keep the word.
- A 모델명 row that is the title again, or 80% of it at least (letters and digits, any case: "[혼마골프] 3스타 부가티 …"
  with the row "3스타 부가티 …"), is not shown (`spec_variants.model_repeats_title`; a row bound with `for_ko` stays;
  2026-11-17, C71: 167 products, 135 in the store, the specs only; no new note). The row's specs_name_one_variant entry
  ("모델명 <the row>: 12종") goes with it: it asked for a check by hand of a row no longer shown, and
  title_names_one_variant covers the title's words (`spec_variants.hide_title_model_rows`; the review of C71: 20
  products, 18 in the store, 16 of them 50002788, 3 50002787, 1 50002783, the notes only).
* driver loft (R-LOFT): 드라이버 로프트각 is compared with the loft each variant's values name (10.5도 / 9도 SR / 9.5 SR /
  10.5R, 7-14 degrees). The row is dropped (specs_stated_by_variants) when every variant states its own loft, bound
  with for_ko when some are silent, and dropped (specs_fit_no_variant) when it fits none. A row that lists every loft
  sold ("11.5도, 10.5도") stays product-wide.
* R-DESC also reads the sentence form "플렉스 R 모델의 아이언에는 카본 샤프트": a whole value, then 모델 / 플렉스 / 사양, then the shaft
  material in the same clause, with no part other than the irons named.
* R-TITLE treats numbers with units as one word: the title's "11.5" / "11.5L" names the value "11.5도"; "유틸4" / "4U" /
  "4번유틸" name the 4번 of a 유틸리티 axis (and 우드5 / 5W the 5번 of a 우드 axis); "10.5R" and "10.5도" are one loft. Bag words
  (골프백 / 캐디백 / 스탠드백 / 카트백 / 백포함) are one thing. When some values say "캐디백 미포함", a title bag names the values with the
  bag. The same words feed the specs_name_one_variant row match, e.g. 모델명 "[드라이버11.5L+...+우드5L+유틸4L]" -> "11.5L, 우드5L,
  유틸4L".
Spec rows vs variants, run 40b additions (2026-11-07):
- A count right after a part word is that part's count, not the set's total: "아이언 선택 (8개)" in an axis name, "아이언 6개"
  and "웨지2개" in a title or value. "아이언포함 11개", "클럽11개" and "드라이버+8개 아이언" are still totals or not counts. The option
  axes give a lower bound (axis_floor): the irons an iron axis counts, plus one per other part an axis names, so 드라이버
  로프트 + 드라이버 강도 + 아이언 (8개) = 9.
- specs_contradict (check_specs needs the title): 총클럽개수 N while 아이언개수 or 아이언 구성 gives N irons or more on a set with
  other clubs. If the title states another total (12pc), the total row is dropped. If the title's total equals N, the
  iron rows are dropped. With no total in the title, the iron rows are dropped only when 풀세트구성 or the option axes
  count N clubs and the title does not back the irons ("8i").
- specs_stated_by_variants now says "each variant states its own value (10.5도, 9도)" and lists the values found.
- specs_loft_near_miss: a sold driver loft half a degree from the row's (row 9.5도, values 9도). The row is kept as
  written, noted for a check by hand.
- specs_lists_unsold: a 드라이버 로프트각 row listing several lofts on a product of one variant. The row is kept and noted.
- Wedge sets (2026-11-17, the wedge-set review C72): a 웨지 로프트각 row that shares no loft with the title's two or more
  (with 도 / °, or a list "52/56") is dropped with its 바운스각 row, specs_contradict ("웨지 로프트각 50도, 60도: the
  title says 52/56"); a row sharing a loft stays.
- The hand (2026-11-17, C70): Amazon's "Hand Orientation : Left" in the description (its row only Left), on a product
  of one variant or none whose title, options, facts and spec rows say no hand, adds the spec row 사용방향 왼손용
  (note `hand_from_description`).
- Title check: an option value of two words or more that the title writes whole names that value, ignoring spacing,
  brackets and case ("NS PRO950GH NEO R" = "NS PRO950GH NEO(R)"). A value starting with a club number must follow its
  axis' part word ("우드3번55S", not the "3번65S" after 유틸). A value followed by "/" is a list of choices. Word hits
  inside such a value with no word between them become one span.

### Description

- **Description** (`description_clean.py`, research 2026-11-06 on the 40 golf sets): `clean(text, store_name,
  promo_hidden, brand)` drops the seller's boilerplate from `description_ko` by line and sentence. A SmartEditor line
  ending on a connective (로, 와, 의, "," ...) goes on in the next line, and the whole sentence is dropped. The rules:
  return / exchange / delivery / customs notice blocks up to the end of their component (the empty line; 12 lines at
  most when the text has none, note `description_policy_block_unbounded`), phone numbers with separators, TalkTalk /
  유선 전화 / 고객센터 / 카카오톡 상담, 네이버페이 자동수거, a greeting-only line, "감사합니다", signatures ("-제이디스포츠-", "듀벨로 올림"), duties, lead
  times ("배송은 9~14일"), 최저가 / 득템 / 안심하고 구매, store claims ("저희 ...는", "공식 온라인 대리점", "정식 수입업체") and the store's name in a
  short sentence (off for a brand's own store), the monitor disclaimer, jump lines ("▲ 이동(상단)", "▲TOP"), and a 사은품
  block only when the 이벤트 / 사은품 rows are hidden. Product lines that look like these stay: 그립 1회 무상 교환, 랜덤 발송, 정식통관
  품질AS보증라벨, UPC/GTIN numbers, #5-#9, - 세트 설명 -, [안내사항], ☆ 캐디백 증정 ☆, 무상 A/S 3년 보장, - 추가선택 -. `clean_images` drops
  description images whose decoded file name marks a seller banner (배송, 통관, 공지, 이벤트, 하단배너, foot_info, as.jpg ...;
  proxy-smartstore links decoded); snap tiles are never cut. Notes: `description_all_boilerplate`,
  `description_covers_several_products` (2+ in-page sections, a 모음전 page), `description_tiles_include_banners`
  (banners baked into Naver's tiles).
- **A switch cell** (`picked_switches`, 2026-11-17, C08): a table cell whose choices are spans, the ones not picked
  dimmed ("opacity: 0.5"), is read with the picked one ("AS 여부 | 가능불가" -> "AS 여부 | 불가", "헤드 커버 | 없음"),
  before the cleanup.
- **Description cleanup** (`description_clean.py`, pilot 20, 2026-11-06): also drops KRW price promotions
  (`price_krw`: "정상가 865,000원", "190,300원 할인", "22% 할인"; our prices are USD), lines about a product card the parser
  left out (`cross_sell`: "아래 링크에서 구매"), and contact closings ("여쭤봐주세요", "답변드리겠습니다"). A sentence goes on across lines
  ending on 만큼 / -시면 / -으면 / -하면 / 는데 / 지만 / 니까 ("타격면", a noun, does not), so a contact sentence goes whole. A store
  named for its trade ("일본 구매대행 해피마로") is matched without the prefix. When no word of 2+ Hangul or Latin letters is
  left, the text is None with note `description_junk` (13741767690: "o"). Images: new names 톡톡, 하단_상페 / 하단고정배너 / 하단안내,
  베너. A Latin name that is Hangul typed on the 2-set keyboard ("gkeksqpsj" = 하단베너) is matched as Hangul, and so is the
  tile note. With the description HTML, `clean_images(images, html)` reads SmartEditor's data-linkdata. It drops
  images that link to TalkTalk, Band, Naver blog, Instagram, YouTube, a Kakao channel, Facebook or a store page
  (`link_banner`), and strips 40 px high or less or wider than 25:1 (`spacer`). originalHeight 1 means not measured,
  and those images stay.
description_clean also drops: the lead line of a cross-sell pair. When a cross_sell sentence starting with 해당 / 이 / 그
/ 위 + 상품 / 제품 / 모델 follows, in the same block, a sentence about another colour or model (컬러 / 색상 / 다른 / 기존 / 신형 / 구형 /
이전 ... 은/는), both go as cross_sell. The seller's genuine-goods pitch is store_claim: 정품만 판매/취급, 유통 경로, 정품 여부, OEM 표기.
A lone section label line '제품상세 / 상품상세 / 상세정보 / 상세설명 (/ 이미지 / 페이지)' is label. Images: 1x1 tracking pixels (SmartEditor
originalWidth 1 and originalHeight 1) are pixel, and dispatch / holiday banners by file name (오늘출발, 당일발송/출고/출발/배송, 추석,
설날, 명절, 한가위, chuseok, seollal) are boilerplate_name. Sentence joins now continue after -거나, 경우, an adnominal + 지 (인지 /
한지 / 는지 / 은지 / 던지), and 본래.
**Run level (run_transform.py -> shared_images.py)**: after every product is prepared, one step looks across the run's
products. It catches store-wide description banners whose numeric or hashed file names no name rule can catch (seen
2026-11-07, 100568453: 30434463209514390_345786175.jpg opens and 60948062508870618_280838627.jpg +
22313003105171778_1094441035.jpg close 17 of its 18 listings). An image is a store banner when it is in at least 3
listing groups of the same store (source.channel_no) and in at least half of them. Listings that share more than half
of the smaller description's images are one set listed again and form one group. It must also open or close the
product's description. It moves to description_dropped (rule shared_store_image), and the product gets the note
description_shared_images ("dropped: <name> (n of m listing groups); kept in the middle: ..."). A shared image among
the product's own photos stays, and the note names it. A store with fewer than 3 groups is untouched. "The same image"
is the link without its query. A distinctive file name (12+ characters, 8+ digits) also merges re-uploads of one file,
since the seller uploads a banner again for each batch of listings. Generic names (image.png, 1.jpg, 상세.jpg) count per
link. The report says how many were dropped. The step is pure: same products in, same bytes out.

### A brand for every product

- **Words no brand is found by** (2026-12-02, the character headcovers' 30): 폴로 / polo (a garment, 2026-11-29) and
  헤드 / HEAD (a club's head, 헤드커버) are a brand only by the product's own 브랜드 row, never found in a title or the
  images; a 브랜드 row 헤드 (also "헤드(자체제작 상품)") counts only when the title names HEAD itself, not 헤드 of 헤드커버 /
  헤드 카바 (`transform._HEAD_ROW`, `_HEAD_NAMED`: 4golf's covers 13675255720 / 13655732752, the maker row then). A
  product held `character_license_unknown` gives the shop no brand (`brand_fallback.shop_brands`: 13703999627's
  스타벅스 had made a raincoat Starbucks by a coffee coupon in its images, 8607316363). Before these, 헤드 was the brand
  of seven covers by their titles and of ~120 junior and other clubs by "드라이버 헤드" in their images (none resent).
  2026-12-03 (the headcover pilot of 100): 장인 (craftsman; "한사토이의 장인이" made a HANSA cover Jangin, 12793832315) and
  코알라 (koala) counts only before its model number (a junior maker's "코알라801 7/8 아이언"; the animal of "헤드커버 우드,
  코알라" and of "판다 코알라" had made two covers Koara, 13805552706, 13798701258); the origin's
  brackets name no firm by a sound-spelt country ("중국산(차이나)": two covers China, 10154007662, 10041682447) nor by the
  typo 해외구매대랭 (an agency, two covers "Haeoe Gumaedaeraeng", 11106717712, 11106921732).
- **A brand for every product** (the owner, 2026-11-08: the Shopify vendor is never empty; no brand, at least the
  manufacturer). A seller who links no Naver brand leaves no 브랜드 row and no brandName, and Naver then knows none
  anywhere (6 of 143 sets: not in the product answer, the page's answer, the search cards, the notice, the page's
  ld+json). `brand_source` says where it came from: the row / brandName; else the manufacturer
  (`manufacturer:<source>`, never Naver's M0000000; without its legal form, `brand_fallback.firm_core`: 디센트 주식회사
  -> 디센트, "Fingerprints Golf LLC" -> Fingerprints Golf, the owner 2026-12-09), and a maker the shop's other products
  name beside their own brand row takes that brand (`maker_brand`, `brand_fallback.maker_brands`: 디센트 -> 에인디 in
  12 horong1 / Candle Department candles, the owner 2026-12-09 "use Ein.D for them always"; only one brand, stated
  twice at least, the maker never a brand row itself and no spelling of it: 인파로 / 호쿠호니, 아디다스골프 / 아디다스
  stay; a maker that names no firm of its own, an agent, a reseller or a factory, never: 중국메이커, 구매대행, OEM,
  협력사, 백화점 (`MAKER_NO_FIRM`); only in a category with `maker_brand` (Choux candles; the clubs off: the code
  review 2026-12-09); a Latin legal form only as a word of its own, never "Zinc" / "Unlimited"); else, run-level (`brand_fallback.py`), a brand the shop's other
  products state found in the title (`title`: 4 of the 6; the first one of a combination set), a brand of the
  dictionary starting the title (`title_known`) or standing as a word of its own in it, three letters at least, by
  its Korean name or its Latin spelling (`title_word`: 라즈러스, 버뮤다, GoSports in wedge imports, 2026-11-15), the stem
  of a shop's or the dictionary's brand that ends in Golf / 골프 starting the title, three Hangul letters or four Latin
  at least (`title_stem`: "Vice Boost Plus …" is Vice Golf, "미스테리 R라인 …" 미스테리 골프; 2026-11-17, C27), a Brand
  row of the description, the spec table an agency import copies (`description_row`: "Brand | WENGH", 2026-11-15;
  2026-11-16: a bullet "- Brand : X", the label 브랜드 이름 (a machine translation of Brand Name), a bare number
  "69" takes the Manufacturer / 제조사 row that starts with it ("69 Golf"), none / N/A / others / 다른 사람들 name
  no firm, and a Latin brand the brand dictionary spells another case takes the dictionary's spelling: pgm ->
  PGM, WILSON -> Wilson, HATACHI -> Hatachi, also on products whose row brand was read before, so their vendor
  spelling changes and translate asks the model for the title again; 2026-11-17, C31: when every Brand row names no
  firm, "Brand | Generic", the Manufacturer row as written, "Alpha Golf" on 13382512411, not a factory or a trader
  "Shenzhen … Technology Co., Ltd."),
  the images' 브랜드 row (the OCR cell after 브랜드 / 브랜드명 / Brand) when the title names the same firm as a word
  (`images_row`, `brand_fallback.images_row`: "브랜드 / 티맥스" and "[이벤트] 티맥스 레이저캐디 ..." made 7085629829
  티맥스, not the maker (주)매트로 of "중국산(매트로)"; 2026-11-30, the rangefinders' review), the images' maker row
  (`images_maker`, `brand_fallback.images_maker`: "제조원 / HANSA CREATION INC." with "HANSA GOLF" in other rows is
  HANSA, "제조사:DAPHNE'S HDEADCOVERS(미국)" DAPHNE'S: the Latin words the other rows also show; not a factory, a trader
  or a Korean name; before a shop brand the photos show once: a Daphne's cover had become Titleist, a club in a
  lifestyle photo, 13872519021; the headcover pilot of 100, 2026-12-03), a Latin brand in capitals
  leading the title before its Korean words (`title_lead`, `brand_fallback.latin_lead`: 3-12 capitals, no digit, not a
  spec / sales / size / colour word nor a tour, PGA / KPGA / LPGA; "SNDWAY 골프 터치스크린 ..." 4977429739 had been the
  importer kongpupanda, "CNJ 레이저 골프 거리측정기 ..." 7851370145 노브랜드 and the house vendor in its title; not when
  the product's own texts give another name and its images do not read the lead (`contradicted_lead`: its images'
  브랜드 row, "브랜드명 / GYMAX"; a line of its description or images that puts another Latin word before the title's next
  three words, "GYMAX 주니어 골프클럽 세트 4종"; a brand of the dictionary in its images, Challenger and Inparo on "WOOAH
  주니어 풀세트" 11723634037; a Latin phrase its images repeat MIN_LATIN times that starts with a word a lead could be,
  "PGM GOLF" 26 times on "PMG 아동용 ..." 7151166811): only its own texts and the dictionary decide, never the other
  products of the run (2026-11-30: the guard had read the shop's brands, so "UTIMATE 주니어 ..." 11674983361 went out as
  UTIMATE in a run without the product stating GYMAX, and stays GYMAX in the shop's run); nor when
  it starts a longer brand of the shop or the dictionary, a stem too short for `title_stem` (AGX beside AGXGOLF); measured
  2026-11-30 on the shop's 1 474 products without a brand of their own: 5 change, 4 of them the review's and FINCHLEY
  13830310368, a wedge set, from 노브랜드; of the 164 rangefinder titles 5 lead with a Latin brand, the other 3 their
  own 브랜드 row), then the importer in
  원산지's brackets (`origin`, after every word of the title: an importer, never the maker's brand; never an address or a bare country there: "국산(서울특별시 동대문구)" made 8212382236's
  vendor "Dongdaemun-gu, Seoul", 2026-11-20), the shop's brand most read in the images (`images_text`; the Latin leads
  of the shop's products with no brand of their own count there too: SNDWAY 4 times in 10470206426's images, 2026-11-30;
  a hyphen next to a single letter is no glue, the shop brand UNI-T is not read in "unit M/Y", a unit selector, which
  had made that SNDWAY UNI-T), the one brand the same Naver store's other products state in their 브랜드 row
  (`store_brand`, 2026-12-07: An.j's 5958752195 had become "COLOR YOUR LIFE", its images' slogan, beside its sibling's
  안제이(AN.J); measured: the only one of the shops' 9 images_text_latin brands whose store states one), a Latin brand phrase the
  images repeat 5+ times (`images_text_latin`: BEN SAYERS on 13425122164) unless, just before it and only in a
  category with `CategoryRules.own_brand_wordmark` (knit cardigans; off for the clubs: 56 club resellers' banners,
  URLs and mails repeat their slugs while they sell Mizuno or Yamaha), the shop shows its own brand: its Latin address (slug) read 3 times in its texts as a word (not in www.x.com, x@mail, x16), or its name right
  before 상표권 / 공식 스토어 or next to 브랜드 ("브랜드 티앤드"; never "<name>는 X 공식 판매처"), makes the
  shop's name the brand (`shop_wordmark`, `brand_fallback.own_brand_shown`; 2026-11-19, the knit pilot: "EVER YDAY",
  a slogan embroidered on a 티앤드 골프 cardigan, was the vendor of 11519647149; the step sits after every stronger
  one: placed first, it took 8 clubs' TaylorMade / Kirkland / 인파로); then, in the same categories, the shop's name
  as its own label (`shop_label`, `brand_fallback.shop_label`; 2026-11-21, the owner after the second windbreaker
  pilot: "fix the brands"): when the 브랜드 row named the shop and the reseller rule dropped it ("<shop> 협력업체" as the
  maker: in apparel a contract factory sewing the shop's label, 카멜브리즈 x6, 투솜, 프롬그레이, 봉선댁, 핑크골프), or when
  the title's first word (a [tag] counts) is the shop's name (락골프, 수아무아), or when the 브랜드 row says 자체브랜드
  ("our own brand", 2026-11-22: 케간지골프's sweatshirts went out as "Unbranded"; `resellers_own`); a slogan of the images is never the
  brand there (`decide`'s own_row: "EVER YDAY" on 카멜브리즈's 11573884405, "WHITE TEE" on 내추럴모드's 11442719270,
  2026-11-20, now their shops' labels). Before 2026-11-21 such a product was 노브랜드, the house vendor. Never for the
  clubs (no own_brand_wordmark: 재팬도코도코 and the other club resellers stay none). `clean` reads no brand in
  Naver's 자체제작 (상품) (made in-house: the vendor "In-House Product", 7309508576) and 자체브랜드, nor in how the goods
  were sourced (사입 / 수입 / 국내제작: "중국산(사입)" was the brand 사입 of 4954391160, 2026-11-24), nor in a season /
  new-arrival phrase (26년신상, 2026년형 신상품, 신제품, a bare NEW: "New for 26" on a TaylorMade bag, 13488140075,
  2026-11-27; the title's maker then), cuts a trailing OEM / ODM from a
  label ("필드가OEM": Fieldga) and gives none for a company's ("주식회사 더살림oem": a contract factory; its 제조사 row
  stays a fact, `contract_factory`), reads no importer in a Chinese making city of the origin's brackets ("중국(광저우)":
  Guangzhou, 2026-11-22, `_CN_PLACE`), and drops the factory in brackets after 협력업체 ("벤시아 협력업체(PG골프클럽)": 벤시아); a brand row the reseller rule below dropped
  ("<shop> 협력업체" as the maker) is kept, source `shop_wordmark`, when the shop shows it the same way (Grehip:
  "GREHIP OFFICIAL SHOP", "그레힙의 상표권", 13759750310, 9992270463), the notice's 동일 모델의 출시연월 row when it
  is a firm and the title's first word, no date or page pointer (`release_row`: agency 100217952 writes "USPA" there;
  2026-11-17, C03), or 노브랜드 (`none`: 13464713764, an
  unbranded putter; its vendor is the shop's name, Fairward Golf, and since 2026-11-15 a purchase agency's import
  with no brand is no longer held: `agency_needs_brand` off, the owner). These add the note `brand_fallback`
  (source, other candidates). No brand list is kept by hand; one product whose brand only its photo shows gets the
  owner's word in `<shop>/brand_by_owner.json` (`{entries: {key: {brand, why, at}}}`, source `owner`, before every
  step: ALVO and XINGGM stamped on the heads, 2026-11-15); its sibling for a spec row only the photo contradicts is
  `<shop>/specs_by_owner.json` (12748958315, 2026-11-18; "The owner's spec row" above).
  A brand row the maker's own name extends, when the title names the maker too, gives way to the maker (혼마 /
  무쯔미혼마, 7186088743, 2026-11-15; a Korean branch's name never). No firm, dropped from a 브랜드 row and never a
  shop brand: the sport (골프, 골프용품, GOLF, 스포츠: one junior row's "골프" made "Golf" the vendor of 55 products,
  2026-11-14), who it is for (남성용, 여성용, 남녀공용: 32 titles got "Yoshino" through a dictionary guess), a lone letter
  (ㅊ) and an authenticity claim (정품), Amazon's "Generic" / 제네릭 (two Bermuda wedge sets, 2026-11-15), and Naver's 기타 BRAND ("Other BRAND" on 3 agency
  wedge sets) and 상표 / 브랜드 (the word "brand": "Brand" on 5 live sets, 2026-11-17) and "brand" itself in any case
  (rakuraku00's 브랜드 / 제조사 rows: the vendor "brand" on 3 chipper drafts, 2026-11-18), the chipper (치퍼 / 칩퍼 /
  chipper, as a value or ending one: "MAZEL 치퍼" is MAZEL; 11158899277's 치퍼 row made "Chipper" the vendor of 4
  chipper titles, 2026-11-18; "CHIPPER Lab", a maker, stays, as 치퍼랩 / 치퍼 랩: the chipper words end at a word,
  치퍼용 / 칩퍼터 still go), and Naver's placeholder
  "UnKnown_<katakana>" (13104702775 went out as the vendor "UnKnown_ピン", 2026-11-17, C23), a purchase agency
  (구매대행, 해외구매대행, 병행수입, 해외직구: 8860143985 went out as the vendor "Purchasing Agent"; then CALLAWAY from its
  images) and a product's title written into the row, opening with a colour count ("2색 체크보스턴백 골프백 ...",
  8308979505; both the Boston bags' pilot of 30, 2026-11-29); Naver's "UnKnown" alone or with a space and a
  name ("UnKnown ルコック…", 13363987960) and a lone article cut from a name ("le" for le coq sportif, 10999634919; once
  a shop brand it was found in 21 club titles), 자사 / 자사제품 (our company) and 해외브랜드 (an overseas brand), a row of
  four words or more with a product noun (보스턴백, 골프백, 가방, 백팩: the seller's title, 6575572420), the Boston
  bags' 100, 2026-11-29). A brand row or a maker
  that is exactly the seller's shop name or legal name, while the title names another brand of the dictionary (not a
  shaft's or a grip's maker) and no 조합, gives way to the steps above (`brand_fallback.store_named`; the note says
  "not the seller's shop X"; 메가스피어 on a PGM set, 13245513614; 2026-11-17, C02); a shop that writes its own name in
  the title sells its brand and keeps it; the other brand may be a Korean one glued to the next word where a word
  starts ("SW 마젤치퍼": MAZEL, not the shops 스완굿즈 / 옐로스완 / 옐로래빗, 2026-11-18). A Korean
  shop brand counts in the title only where a word starts, as in the images (이디스 was read in 레이디스, 2026-11-15),
  and one of one syllable also ends its word or goes on with 골프 (핑 was read in 핑크 "pink": 15 chippers and the junior
  set 13848307900 as PING, 2026-11-18; 핑골프, 핑 치퍼, 핑(골프) still match); a Latin brand read once in the images,
  inside an all-Latin phrase of 3+ words, is a slogan ("PRECISE AIMING FEEDBACK" on a XINGGM set, 2026-11-15), the
  scope word of an after-sales phrase in the images is no brand (월드 / world / 글로벌 / 평생 ... before 워런티 / warranty:
  the shop brand 월드 in "월드 워런티" made a VESSEL bag World Eagle, 13454840028, 2026-11-27; "타이틀리스트 워런티" counts), and a
  page's section heading is no Latin brand phrase ("DETAILED DESIGN", 2026-11-18). A description Brand row gives the
  name as `clean` keeps it ("Money Club Chipper" is Money Club; a Korean name it would shorten at another word stays
  whole, 2026-11-18). "<shop>협력사" with a trailing "co." / ".co." is a partner phrase too, and as the brand row of
  that shop it is the reseller's own (`resellers_own`); the origin step skips the seller's own shop in 원산지's brackets,
  its words in any order ("중국산(수수협력사 co.)" by 수수: Ben Sayers from the images, 13800679830; 2026-11-18).

### Power: batteries, lasers, radio, mains

The owner (2026-11-28): "если это товар в котором можно вытащить литий-ионные батареи ... на складе доставать эти
батарейки, а вот на карточке товара нужно в описании добавить, что батарейки не включены"; not too categorical, and
for every shop and category. He agreed to hold lasers, radio devices and mains-only 220 V. Then (2026-11-28): "речь
именно про батареи (которые типа пальчиковые), а не аккумуляторы. попробуй это как то различать"; ShopNShip's FAQ
(read 2026-11-28): loose Li-ion cells are prohibited, new devices that contain them go by FedEx. So dry cells and
loose batteries come out, an accumulator ships inside the device. `power.py` (pure, shop-agnostic) screens every
product in `prepare()`:

- **Where a word counts**: the title, the option values kept, the spec rows (not Naver's 사은품 / 이벤트 rows: a set's
  gift rangefinder, 젝시오14 13472156356) and the notice rows (strong); the description's "label | value" or "label :
  value" rows whose label is about power (배터리…, 건전지, 전원…, 사용 전원, 충전 방식, 정격 전압, Power, Power Source /
  Supply, Battery…, Voltage; the bare "Power | 3.7V Li-ion battery 1500mAh" of UNI-T LM800 8425170916's own spec
  table since 2026-11-30). The option values a section left out (`off_section_variants_left_out`) count for one thing
  only, a spare battery sold (`screen(..., left_out_options)`, below; `prepare` passes the left-out rows' values,
  `options_and_variants`' `left_out_values`, since 2026-11-30; the note's text is as it was). Never the description's prose nor the images' OCR (one exception: a `battery_required`
  category's battery, below): there a rangefinder is a pocket ("거리측정기
  포켓", PING 4808380519, 8865393860; "거리측정기, 핸드폰 ... 다 넣", 9169546352), a laser is the club's welding.
  A word inside a gift's own bracket or clause does not count ("[거리측정기 증정]", "거리측정기(추첨)", "(사은품:
  블루투스 스피커)", a clause after "+" naming 증정 / 사은품 / 추첨 / 경품 / 이벤트 / free gift); a promo word of the
  product's own title does ("레이저 거리측정기 사은품증정", "hands-free": the review of 2026-11-28). A row is read with
  its label and value together ("배터리:내장형"); agency 102086093's rows on one line joined by "; - " (Wilson
  10036548809) are split into rows first. Amazon's "배터리 포함 | 아니요" (9892559800, 10036548809) is read out
  first: a form field, it says nothing.
- **`product.power`** `{batteries, laser, radio, mains, battery_only, evidence: [{where, text}]}` (`shop_types.
  PreparedPower`), each key only when found; no `power` key at all when nothing is (every record without it is as it
  was: no resend). `batteries`: `removable` (a dry cell: 건전지, 알카라인, 코인전지, AA / AAA / CR2032 / LR44 cells,
  alkaline, dry cell; a rangefinder's CR cells since 2026-11-29: Naver's value "CR배터리", "CR2 3V", "CR-2", a power
  row's "전원: CR2"; or a loose battery packed with the product: 보조배터리, 여분 / 예비 / 스페어 배터리, power bank,
  spare battery; a spare battery sold as an option, 배터리 / 건전지 추가, kept or left out off-section (`left_out_options`): Nikon Coolshot 20i GII
  5535728774's "Coolshot 20i 배터리추가" (+30000) beside Naver's "배터리:내장배터리", a CR2 device, 2026-11-30, the
  only such option of the shop's 5,377; first, so a remote's AAA beside a rechargeable device is `removable`), else `built_in` (내장 / 일체형
  배터리, 배터리 내장, 충전식 내장, 배터리 분리 불가, built-in battery, non-removable, also split across a row's label
  and value: {배터리: 내장형}, "Battery \| Built-in"), else `rechargeable` (a bare 배터리 / battery, 리튬 이온, 충전식,
  USB 충전, mAh, Lithium-ion, 교체형 / 분리형 배터리, 18650: the pump 13548176584, "Battery Type | Lithium-ion").
- **Naver's picklist dry cell overruled** (the pilot of 30 of 50002814, 2026-11-30: Bushnell A1 Slope 9984706070
  "배터리:AAA배터리" vs the notice "전원 : USB-C타입 충전"; AOFAR GX6 13199738963 "배터리:AAA배터리" vs 부가기능
  "USB충전식"; both built in, published with a false battery note): when the only dry cell is the value of Naver's
  battery attribute (spec label in `power.PICKLIST_LABELS`: 배터리) and another spec or notice row states a built-in
  battery (`built_in`) or charging (충전식, USB / C타입 충전, rechargeable, mAh, 리튬 이온 / 폴리머, Li-ion:
  `rechargeable`), that row wins; the evidence keeps both (the picklist row as `where: spec_overruled`) and the note
  `battery_picklist_overruled` ("rechargeable: spec 배터리:AAA배터리 vs <the row>") names the conflict. A dry cell
  named anywhere else (title, option, another row, a description row) keeps `removable`: both ship, the cells come out.
  A bare "충전식" ticked in Naver's 부가기능 list never overrules (MyCaddie Scope MS2 Black Edition 5643181343,
  2026-11-30: "..., 배터리잔량표시, 충전식, ..." beside "배터리:CR배터리", its images "배터리 / CR23V 건전지"; read
  `rechargeable` and published without the note); "USB충전식" (13199738963) still does.
- **Naver's picklist accumulator rebutted by the images, `battery_required` only** (the review of the 92 published,
  2026-11-30): when `power.screen` read `built_in` / `rechargeable` from the picklist row itself ("배터리:내장배터리"
  its first evidence) and `power.image_battery` names a dry cell and nothing else, `power.picklist_rebutted` makes it
  `removable`, the images' cell first in the evidence and the picklist row as `spec_overruled` (note
  `battery_picklist_overruled`). Mileseey PF210 7858513645: "배터리:내장배터리", 부가기능 "USB충전식", its images'
  table "Battery type / 3V,CR2 x 1", "배터리함 / CR2-3V": a CR2. Among the shop's 164 rangefinders it changes this
  one; every other picklist accumulator the images name agrees with them.
- **The images' battery cell, `battery_required` only** (the pilot of 30 of 50002814, 2026-11-30: Tour V7 SHIFT
  8468274357 and SL MINI 13278770181 held `battery_unknown`, their battery stated only in the images): when
  `power.screen` found no battery, `power.image_battery` reads the description images' OCR (the current sidecar's
  rows, `description_images.image_rows`, as the package fields do). Only labelled cells count: a row splits into
  cells on " / " or "|"; a label cell (배터리, 배터리 유형 / 타입 / 종류 / 사양 / 방식, 건전지 유형, 사용 전원, 전원,
  전원 방식, 충전 방식; "건전지유형: <value>" in one cell too) makes the next cell its value, and a box-list line
  "CR2 배터리 1개" is a value. The removable / built-in / accumulator rules run on the values only, never the label
  (건전지유형 + "Rechargable Internal Battery" is `rechargeable`), so prose (배터리 교체, 배터리 하나로, 거리측정기
  포켓 / 배터리 수납) never counts. The evidence is `where: description_image`, the note `battery_from_images` (the
  values read). Values naming a dry cell and an accumulator (MyCaddie 5959799571's images: "배터리 / CR23V 건전지"
  and "배터리 / 리튬폴리머", several models in one listing) give `removable` and the hold `battery_mixed`. Every other
  category never reads the images for power. Measured 2026-11-30 on the 39 rangefinders with a sidecar: the two held
  products read right (CR2 removable, Li-ion rechargeable); where a strong text also states the battery the images
  agree, except 9984706070 (fixed by the picklist rule) and 5959799571 (title 충전식, the images CR2 and Li-ion: the
  fallback does not run, it stays `rechargeable`; the owner decides it). On the shop's 5,064: these 4 products change.
  More labels (the review of the 92 published, 2026-11-30): 전원공급 ('2000pro' 12529198305 "전원공급:Type-C
  5V/2A900mAH"), 전력공급 (MyCaddie MH4 13650985373), 전원및배터리 / 전원 및 배터리 (Voice Caddie SL3 10849485365),
  배터리용량 (UNI-T LM800 8425170916), Battery type (PF210 7858513645). With no labelled value, two unlabelled
  readings give `rechargeable`, only when no cell anywhere names a dry cell (건전지, 알카라인, CR…, AA / AAA, LR…: a CR2
  is lithium too, "리튬CR2(3V)" 6202633616): a lithium accumulator in a cell of its own ("Li-ion Polymer Battery",
  "750mAh리튬") with a capacity in mAh somewhere in the images (SNDWAY SW800B 10470206426, 4977429739), or a charging
  cable or charger as a cell or box-list item of its own ("충전케이블", "C타입 충전기": Voice Caddie LASER FIT 2
  13098555543's "LASER FIT 2 / 클리너 / 충전케이블 / 사용설명서"); a "USB케이블" never counts (a data cable too), nor a
  bare "리튬" cell, nor prose ("간편 충전": its copy 13099453814, whose images have no box list, stays
  `battery_unknown`). Measured on the 164 rangefinders' sidecars: the images now read 32 more, and every one agrees
  with the product's text where a text states the battery (PF210 7858513645 aside, rebutted above); 7 products held `battery_unknown` are read (the six above
  and 8425170916, now by its Power row), and Sincon SRF-1000 10861906460 (nothing anywhere) stays held.
- **Removable**: sold; note `batteries_removed` ("<batteries> (<evidence>)"); the payload appends
  `shopify_payload.BATTERY_NOTE` to the description and writes `fairwardgolf.power` for the warehouse
  ([PUBLISH.md](PUBLISH.md)); describe.py's hint says never to call them included ([DESCRIBE.md](DESCRIBE.md)). A review line saying the batteries
  come in the box is cut (`review_clean.cut_battery_in_box`, text_cut `battery_in_box`; "배터리는 기본한개들어있고",
  5540324002, the rangefinders' pilot of 5, 2026-11-29); the sentence only, not its line, and "기본 / 본체 배터리 ...
  있", "배터리가 있어서 / 있으니" too ("기본 배터리가 있어서 ...", 8702320235, the pilot of 30, 2026-11-30; "쓰고 있어요",
  "마칠수 있습니다" stay).
- **Built-in or rechargeable**: sold, no note; `fairwardgolf.power` tells the warehouse the parcel carries lithium
  inside a device (FedEx); describe may say the battery is included (`power.battery_ships`).
- **Held**: `laser_device`, `radio_device`, `mains_220v`, `battery_only` (Held codes), each sold
  anyway in a category whose `CategoryRules.power_ok` names it (on the owner's word, dated): the laser rangefinders
  50002814 sell `laser_device` and `radio_device` (the owner 2026-11-29: "давай разрешим laser_device и radio_device";
  the FDA data given at customs), `()` elsewhere.
- **Measured** (2026-11-28, the 5,064 prepared products of fairwardgolf with their collected rows): one product has
  `power`, the held pump 13548176584 (`rechargeable` since the split of 2026-11-28, no new hold: it stays held `not_wedge_set`); 0 live
  products change. The false positives the rules keep out: 레이저 welding / milling / etching (15 live), rangefinder
  pockets in prose (13 live), PGM's bag "레이저" (6502624011), 충전재 (fill, ~230), "AA컵" (13734339034) and the option
  index "AA. 하얀색" (12584340779), Amazon's "배터리 포함 | 아니요" (2 live), the KC 전기용품 boilerplate in the notice and
  in 인증정보 (12 live), a set's gift rangefinder (13472156356, live). Tests: `test_power.py`, `test_transform.py`.
  The review fixes (2026-11-28: label and value together, gifts by clause, feature words, battery_only's tail and
  sets, 220 V only when explicit, the one-line rows) re-measured on the same 5,064: 0 products' `power`, holds or
  notes change; `rows()` now reads 10036548809's "배터리 포함 : 아니요" (live), still nothing.

### Matches and lighters (`fire_starters.py`)

The owner (2026-12-07): matches and lighters are never shipped abroad (ShopNShip's prohibited list, read 2026-12-06);
"если это отдельный товар, то просто не добавлять, а пропускать; а если в составе другого продукта, то в описании
добавить, что они не включены в набор (по аналогии с батарейками)". Every shop.

- **The product is one**: the category's title screen leaves it out before its page is read (`listing_title_rules.json`
  code `fire_starter`; 50003353: 성냥 / matches with no candle word, 점화기, a long or gas lighter). Matches sold beside
  a candle in its title ("캔들 성냥 세트") are a set, not this.
- **It comes with the product**: `fire_starters.screen` reads the title, the option values and the spec and notice
  rows whose label names the content or the product (구성, 포함, 내용물, 세트, 품목, 품명, 제품명, 상품명, 모델명; never a caution
  row: a candle's says to light it with a lighter or matches), a lighter also by a gas torch's name, 화이어건 / 파이어건 (2026-12-09, Lumie 9824649512's gift set "패키지박스+화이어건+디퍼"), and a description image's OCR line only as a contents
  line, and the typed description's lines the same way (2026-12-07: Pepe Mood 5972841743 "... 2ea(레드, 그린) +
  사용설명서 + 크리스마스 카드 + 성냥 + 선물포장"): the word counted ("미니 성냥 1개", "성냥5p") or joined by "+" to another item ("엽서+캔들라이터+카드"), never a
  care line or the seller's own matches sold apart ("성냥길이 7.5cm, 성냥 45개"; 2026-12-07, the pilot of 30: Ryublyu
  6040874781 and Ohzeti 5224132664 named theirs only there). Found: `product.fire_starters` ({items: matches |
  lighter, evidence}), note `fire_starters_removed`; describe's hint never lets the model say they are included; the
  payload appends `FIRE_STARTER_NOTE` and drops the model's own sentence saying so (PUBLISH.md, 2026-12-11). A variant whose option value adds them (성냥 추가, 캔들+성냥) is left
  out when another remains, note `fire_starter_variants_left_out`.
- Not a lighter: 티라이터 (a tealight misspelt, "캔들 티라이터 홀더"), 하이라이터; the English "lighter" only as a candle, gas,
  arc, electric or USB lighter.

### Character IP: licensed characters only (`character_ip.py`)

Character & Novelty Headcovers (50002819, 2026-12-01; the owner: "Главный риск здесь не в шаблонах, а в правах на
персонажей", the policy delegated to the agent). The section sells (a) officially licensed character goods (the
licensor or an official licensee named), (b) a golf brand's own mascot or characters, (c) generic novelty, animal,
food and funny designs. It leaves out a famous third party's character with no license on the page. The words are
in one place, the category's `character_ip` rule of `listing_title_rules.json` (dated reasons in its `why`) Choux Candles' Candle Accessories (50003354, 2026-12-11) has its own copy: the same characters plus Wallace &
Gromit (anj_artworks' Gromit holder 9707576858), without the golf licensees):

- `tokens`: the characters and their owners (Disney, Mickey, Pooh, Toy Story, Marvel, Star Wars, Snoopy / Peanuts,
  Sanrio and Hello Kitty / Kuromi / My Melody / Cinnamoroll / Pompompurin, Pokemon / Pikachu, Super Mario / Nintendo,
  짱구, 도라에몽, Totoro / Ghibli, 원피스, 슬램덩크, SpongeBob, Minions, Kakao Friends / Ryan / 춘식이, Line Friends / BT21,
  잔망루피, 뽀로로, 펭수, Pinkfong, 둘리, 케로로, Rilakkuma, Moomin, Miffy ...), and a famous company's trademark on novelty
  goods (스타벅스 / Starbucks, 베어리스타, 2026-12-02: 13703999627 of a reseller); the pilot of 30's review (2026-12-02):
  Ted (테드, not after 스 / 로 / 포; no Latin "ted": bare it is inside fitted), Harley Quinn (할리퀸), Care Bears
  (케어베어), Popeye (뽀빠이), Ralph Lauren's Polo Bear (폴로베어; 13052945924 shows it only on its photos: held by hand);
  the pilot of 100's review (2026-12-03): Shaun the Sheep (숀더쉽, 양숀), The Little Prince (어린왕자), Larva (라바, not
  after 고무 / 실 ..., not before 재질 / 소재), Sonic (소닉, not 소닉케어 / 울트라소닉), Luigi and 슈퍼마리어 (a misspelt
  Mario), Rascal (라스칼), Coca-Cola (코카콜라), Choo Choo Cat (츄츄캣), Gudetama, Tweety, Toothless, Shrek, Happy
  Gilmore; 12 more covers showed a character only on their photos (Shaun lookalikes, Disney's Lucifer, Pokemon in
  bare-letter options, DreamWorks' Donkey and Toothless): held by hand. Collys Golf (콜리스) is left out by the title
  screen's own rule `no_online_resale` (the maker forbids online resale but by its contracted sellers, its own pages
  say 온라인 판매 금지; held since 2026-12-02; 12 more from resellers in the pilot of 100). Left out or bound because they name other
  things: 마블 alone (a marble pattern), 스티치 (stitching), 키티 (any cat), 브라운 (a colour), 버즈 / 우디, 루피 alone,
  마리오 alone, 카카오 alone (카카오페이); 아이언맨 not before 즈, 라이언 not after 브 / 클 / 크 / 그 / 트, 미키 not before 모토.
- The title screen (`listing_filter`) leaves out a title naming one, `unless` a license word (정품, 라이선스, 라이센스,
  공식, 정식, license, official) or a licensee golf brand (Titleist / Scotty Cameron, Callaway / Odyssey, TaylorMade,
  Pearly Gates, Master Bunny, Malbon, Honma) is in it.
- The transform (`transform.character_ip_rules`, after the shared title rules) reads the title and the option values
  as the screen reads a title (bare), the spec and notice rows too, the description and the images' text with their
  spaces and a word starting where the name starts (read bare, "해요 다음" would be 요다), spaces inside a name only
  from 4 letters ("스타 워즈", not "미니 언더" / "그 루트로"), and a `titleOnly` token (원피스, also a dress) never there
  (the review of 2026-12-01). A license: a license word in
  the title (a licensee brand there is not enough: a no-name seller writes it too), a `licensors` name (the licensors,
  Korea's licensees such as 대원미디어, 아이코닉스, the licensee golf brands) in the brand, maker or importer row (the row
  naming the character or trademark itself is no license since 2026-12-02: any reseller fills it), or a `page_evidence` match in the rows, the description or the images (라이선스, 정식 수입 / 계약,
  공식 라이선스 / 굿즈 / 상품, official licensed, 정품 인증 스티커, 홀로그램 스티커, © Disney). A bare 정품 in the description
  is no license (sellers' boilerplate: 100% 정품). Without a license: held `character_license_unknown` (Held codes), or
  the option values naming one left out beside plain ones (note `character_ip_variants_left_out`); with one: note
  `character_licensed` with the evidence, for the pilot's review.
- Not measured on a probe (Naver's captcha stopped the probe of 2026-12-01): the cases of `scripts/test_character_ip.py`
  are synthetic lines built from the leaf's saved titles; the pilot of 5's pages become its fixtures.

### A multi-pack: sold as listed

The owner (2026-11-28): "в корее очень часто предлагают 1+1 или набор из несколько штук, это норма для корее, я
думаю это можно пропускать и продавать так же, не отбрасывать", for every shop and category. `transform._packs`
runs in `prepare()` after the package measures: each variant's count (`package_measures.pack_count`: the variant's
own, else the title's "1+1" / "2+1" / N개입 / N팩 ...; a club row reads only "1+1") gives the variant `pack`
{count, from: "title 1+1" | "variant 2개입"} and the note `multi_pack` ("2 (title 1+1)", " xN" when only N variants
are); never a hold. A title's count word after a gift '+' (one without a digit on both sides) counts the gift
(`transform._after_a_gift`, 2026-11-30: Voice Caddie EL2 11498808771 "... 거리측정기+12구골프공+파우치 + 나이키
골프모자+임팩트스티커 5매" was sold as a 5-pack); "1+1" stays a deal (12057643689, 7085629829). A title's "[N+M]" the images or the description call an order event
("4개 구매시,1개 무료증정 이벤트": buy N, get M free) is no pack: the token leaves the title, one unit is one piece,
note `order_event` (`transform.order_event`, 2026-12-11: AN.J's eight "[4+1]" sachets were sold as 5-packs, sets of
15 / 30 / 45 for 3 / 6 / 9 sachets); a "1+1" the images do not explain stays a pack. A piece row's package becomes n pieces' (`pack_of`: a walled default box keeps one set of
walls), a set row's variant gets `boxes: n` (n boxes priced, shop_pricing.quote); above 10 (a row's own `pack.max`: Home Scents 24, 2026-12-11) the package stays one piece's, note `multi_pack_large`. The product's
`pack` (`product_pack`): every variant one count, which the title then states ("2-Pack", TRANSLATION.md); the
describe packet says "Pieces per order"; the payload keeps a pack's repeated options (PUBLISH.md); dedupe never
joins two pack counts (DEDUPE.md). Details and the measure: [PACKAGE.md](PACKAGE.md) "A multi-pack (2026-11-28)".

### Per-shop rules

**Per-shop rules** (`transform_shops.py`, data): SKU prefix, KRW per USD, variant cap, and per Naver leaf category
`paid_variants` / `paid_addons` / `description_images`, off by default (and `power_ok`, the power holds a category
sells anyway: `()` in every category, "Power" above), all on for fairwardgolf 50002788 and
50002787 (junior clubs, 2026-11-11), 50002670 (women's iron sets, 2026-11-14) and 50002783 (wedge sets,
2026-11-15; no parts profile: the core reading only). `gift_axis_out` (chippers 50002784, 2026-11-18): a free
gift's option axis is left out ("Options" above); off elsewhere. 50002797 (women's knit cardigans, the owner
2026-11-19): paid variants (a plus size at +5,000 KRW), no paid add-ons, the images read (the size charts),
`gift_axis_out`, `no_choice_out`, and `composition`: the fibre rows (spec rows, then the notice's rows 소재 / 혼용률 /
재질 / 섬유의 조성; one marked "see the description" left out) kept as `product.composition_ko` [{label_ko, value_ko,
source}], read by the price's duty by fibre (PRICE.md "A category's own rule") and the description's materials;
the key exists only where the category asks for it; and `sizes` ("womens_tops"): `apparel_sizes.resolve` on the
options, the description text and the images' OCR rows gives `product.sizes` (the US size of each Korean value, the
seller's chart in cm), merges one size written twice ("M (66)" / "M(66)": note `size_values_merged`), puts the size
values in size order, and holds `size_unmapped` when a value has no US size ([SIZES.md](SIZES.md)). `sets_only` (wedges, 2026-11-15): a variant whose own words
sell one club (1PC, 단품, 개별, 싱글, or one loft 44-72 with no set word or count; "i60R" is a shaft) is left out, and a
product of such variants only is held `single_only` (17 one-wedge listings of the pilot filed as "웨지 세트 또는
개별"). A loft written again on a second axis that describes the same club ("Size: 56 Degree" + "Style Name: Black
56 Degree") counts once; on axes that are club slots (names equal but for a number: 옵션 1 / 옵션 2) each counts
(two Yamato imports published as sets, 2026-11-15). Review 2026-11-17: a loft glued to the letters before it ("LH0160
Degree", "left hand60 degree") counts where no loft of its own is written; a value that is one bare club name ("Sand
Wedge", "6 Iron", "8번 아이언", "PW") is one club where the listing is no iron set or full set (KVV 13163034573; MAZEL's
numbered irons keep `not_wedge_set`); a title that says set or single with no option group and no set named in the
spec rows, the notice or the description (13312300055) is held `single_only`. `wedge_sets` (50002783, 2026-11-16): an iron set or a full set
that sellers file under wedges is held `not_wedge_set` (`transform.not_wedge_set`, after `single_only`): an iron run in
the title or a variant's value (a start iron 3-7 to 9 / P / PW / AW / GW / SW, "#5", "5번", "4 Iron- PW"; single digits
ending at 9 together or apart: "3456789", "5 6 7 8 9"; not a run: "7-9 years" / "7-9일" (an age, a day span), a wedge
end followed by a loft ("RTX 6 - SW 56도"), a spaced dash to a wedge with no iron word ("CBX 4 - AW/SW"), two-digit
lofts), a count of 6 to 16 clubs ("7피스", "9PCS", "12 Piece"; "N개 / N본 / N자루" only before 세트 / 구성, so "골프공
12개 증정" and "52개 샌드 56개" are not; a count right after 웨지 counts wedges: "웨지 6개 세트"), or "아이언 세트" /
"iron set" in the title with no "웨지 (아이언) 세트" (lofts, wedge letters or a count may stand between: "웨지 AW SW 2개
세트") unless each variant is one club or one loft (KVV 13163034573: 6 Iron / 8 Iron / Sand Wedge). Then (the same
night, full sets with no iron run and under 6 clubs counted): a club no wedge set holds or a complete set in the title
or a variant (driver, 460cc, fairway, wood / 우드, hybrid, 유틸; not a cover or a grip, also after a list of clubs:
"드라이버 우드 커버"; not a hybrid or utility wedge or sole: "하이브리드 웨지", "유틸리티 샌드 웨지"; not a wood tee
"우드티" nor "언더우드"; 페어웨이 alone, with no wood word next to it, only where no wedge set is written: "페어웨이 벙커
러프 웨지 3종 세트" stays; 컴플리트 / complete / 풀세트 only where no wedge set is written and not right after 웨지: a
wedge set written is "웨지 (lofts) 세트", a wedge count "웨지 3종" / "3 Wedges", or two distinct lofts or wedge letters, a
loft with ° counted once, so Mazek's "컴플리트 웨지 세트 52° 갭 웨지GW" and "풀세트 웨지 3종" stay), a putter or a bag
(캐디백, 스탠드백, stand bag; not "골프 백스핀") with another club family, or "클럽 세트" where no wedge set is written
(a putter or a bag as a gift or with its gear counts for neither side: "퍼터 증정", "무료 캐디백", "퍼터 헤드커버 포함",
"캐디백 수납"; "아이언 웨지" / "iron-type wedge" is no iron), a junior word or a child's age span (both ages 15 or
under, not "52-56 세트" nor "50~60세") with a set word and no "웨지 세트" ("핑 프로디 G 주니어 골프 웨지 2종 세트"
stays), and a listing whose every
variant is one club (a numbered iron, a named wedge, "아이언 2종") with three numbered irons or more (MAZEL WM-X
"8번 아이언"; KVV's two irons stay). Measured on the shop's 502 listings: it held 9 iron sets and 8 full sets, all
published before; on the 604 of the same night (616 after its review) the second pass holds 16 more, all published (active), and none of the review's probe wedge sets (`test_counts_and_the_title`) (the fixture
`fixtures/wedge_sets/50002783.json`, `make_wedge_sets_fixture.py`; `test_wedge_sets.py`). After `not_wedge_set`, a
listing with no option group at all whose title, or a description line with a choice word and the two lines before
it, offers two loft sets as alternatives is held `choice_in_text_only` (`_choice_in_text`; Mirai 10504295292
"(48도 52도 56도) (50도 54도 58도)", 2026-11-18; over the shop's 3,173 latest lines that one product, by both the title
and the description; the 50002783 fixture's state columns stay the snapshot of 2026-11-17). Rejected in the wedge-set
review (2026-11-17): a "no Set word / lost lofts" title check (C49: its one hit was a correct single wedge, and it
would bring back lofts dropped on purpose); releasing "컴플리트 세트 52°" from its hold (C64: the 4th copy of UPC
792713116573, and the form releases singles too). Set aside by name (the owner, 2026-11-17): 12584340779
(Professional Series 690) stays as it is: no count kind, no weight composition, left out of the paid translate, not
resent (its `store_diff` changes, vendor "Brand" -> "Fairward Golf" and the source, wait). The shop's
sections are not decided here (PLACEMENT.md). A shop or a category without rules: a job stops at `job.py new` /
`scroll` (the preflight's "missing A2", 2026-11-28); outside a job `ShopRulesMissing`, the run stops and asks the
operator.

### Not here

Not here (later stages): the shop's sections, tags and product type (PLACEMENT.md, `placement.py`), English (titles,
options, specs, reviews), vendor spelling (every product: the same brand
is written 캘러웨이 / 캘러웨이골프, PGM / 피지엠, 젝시오 / XXIO; a `brand_fallback` can be checked against its other
candidates), handle, alt texts, the seller's description prose (images only on the sets checked), publication.

## Record types (`shop_types.py`)

TypedDicts of what the pipeline itself writes (2026-11-16), for mypy and the reader: annotations only, the files
stay plain JSON and nothing is checked when one is read. Each mirrors the one place that builds the record:
`PreparedProduct` (+ `PreparedVariant`, `PreparedOption`, `PreparedPricing`, `PreparedImage`, ...) is
`transform.Prepared.product` as `prepare` builds it, plus `description_images_text` from run_transform.
`LedgerRow` is a line of `publish/published.jsonl` (publish.py's published / withdrawn / restored / activated rows,
store_diff's adopted; `key`, `status`, `at` always there).
`JobMeta` is a job's `job.json` (job.py `new` / `scroll`; only `shop`, `category`, `shops_root` are in every job, the
rest is read with `.get()`: older jobs lack newer keys, `mode` is only in scroll jobs). mypy checks a key written
or read with `[...]`, not one read with `.get()`: a misspelt `.get("key")` still passes.
`CollectedLine` is a line of `collected/<run>/products.jsonl`, `prepare`'s input: the API's answers as
`naver_types` names them (details, specs, the listing row) and what collect_product made of them.
`test_shop_types.py` checks the golden prepared products against them (no unknown key, no wrong type, every key of
a built product) and their collected lines against `CollectedLine`. A change of a record's shape updates its type
in the same commit.

## History

The prepared format's versions: 5 since 2026-11-10: package `confidence` is 1-5 (1-3 before) and a field may be `source: composed` with `parts`, `baseline` and `refused`; 4 since 2026-11-08: reviews sanitized; 3 since 2026-11-08: no shop leaves, `product.attributes`
instead (see PLACEMENT.md, The idea); 2 since 2026-11-07: a variant's `package` fields
may carry `how`, `quote`, `flags`, `from` (`description_text`: the quote is typed text, not an image's) and `compared` (the value not kept, see [PACKAGE.md](PACKAGE.md)), and `product` has
`description_images_text` (the images' text flag, see PACKAGE.md, The images' text).

2026-11-16: `run_transform.py --diff` and `--shops-root`, `prepared_diff.py` (the owner's five tools).

2026-11-28: a multi-pack sold as listed (the owner): variant and product `pack`, notes `multi_pack` and
`multi_pack_large`, the package for n pieces (an optional key: the format stays prepared/5).
