"""Per-shop rules of the transform (transform.py): data, not code. One ShopRules per configured shop.

What differs between shops is here; what is true of every Naver product is in transform.py. A rule moves from here
to transform.py only when a second shop needs it, and a shop gets code only when a real case cannot be said as data.

fairwardgolf, checked 2026-11-05 on the 60 products the naver-harvester published:
  * prices: 1000 KRW = 1 USD, no margin, rounded up to the cent (391 of 391 variants);
  * SKU "FW-" + 24 hex of the harvester's recipe (391 of 391, transform.sku);
  * the shop's sections (leaves, collections, product types) are not here: placement_rules.py, at the last stage
    before Shopify (the owner, 2026-11-08);
  * paid variants (a configuration that costs more or less), paid add-on products (추가상품) and the description
    images' OCR per category: off by default; all on for 50002788 (owner 2026-11-06, -07), and since for every
    fairwardgolf category below (50002787, 50002670, 50002783; 50002784 and 50002797 without paid add-ons, the owner
    2026-11-18, 2026-11-19);
  * `reviewed` per category (2026-11-16, draft first): publish.py creates a new product of a category not marked
    reviewed as DRAFT, for the agent's lens review and the owner's activation; reviewed() reads it;

A shop or a Naver category with no rules here raises ShopRulesMissing: the run stops and asks the operator,
like package_measures.CategoryDefaultsMissing.

    from transform_shops import rules_for
    rules = rules_for("fairwardgolf")
"""
from dataclasses import dataclass, field

from shop_stores import StoreId


class ShopRulesMissing(Exception):
    """No transform rules for this shop or this Naver category: ask the operator."""


@dataclass(frozen=True)
class CategoryRules:
    paid_variants: bool = False          # also sell the variants that change the price (naver_variants paid=True)
    paid_addons: bool = False            # also offer add-on products (추가상품) that cost money
    description_images: bool = False     # OCR the description images (description_images.py) and take the
                                         # package from them: what the seller states, else the set's parts; the
                                         # parts profile follows the Naver category id (description_measures)
    agency_needs_brand: bool = False     # a purchase agency's import with no brand anywhere is held (run_transform):
                                         # junior clubs, 2026-11-12, three no-name US sets resold at 631-689,000
                                         # KRW ($1499-1899), titles cut ("부 주니어 골프 세트 클럽 Ages 4-8 (44-49 )")
    sets_only: bool = False              # the section sells sets only: a variant that sells one club is left out, a
                                         # product of such variants only is held (single_only; transform: wedges,
                                         # 2026-11-15, "웨지 세트 또는 개별" listings of one wedge by loft)
    wedge_sets: bool = False             # the section sells wedge sets: a listing of an iron set or a full set filed
                                         # under it (an iron run "4-PW" / "3456789", 6 to 16 clubs, "아이언
                                         # 세트" without "웨지 세트") is held not_wedge_set (transform.not_wedge_set;
                                         # 2026-11-16, 9 iron sets published into wedge sets by the overnight scroll)
    gift_axis_out: bool = False          # an option axis that is the buyer's free gift (사은품 / 증정: a glove's size)
                                         # is left out, one variant per remaining choice (transform._drop_gift_axes;
                                         # chippers, 2026-11-18: Missile 10421264752 was 7 variants of one club). Off
                                         # elsewhere: on the sets' 11 such listings (9 live) the gift is a bag set, a
                                         # putter or a club the buyer picks; leaving it out there is the owner's word
    kind_attribute: bool = False         # the product's kind by its measures row (package_measures.default_kind) as
                                         # the attribute `kind` for placement (candles 50003353, 2026-12-06: the
                                         # kind decides the menu section)
    no_choice_out: bool = False          # an option value that says "no choice" (선택안함, 선택 안함, 없음, 필요없음,
                                         # 선택없음) is not a version: its rows go, an axis of nothing else goes
                                         # (transform._drop_no_choice; knit cardigans, the owner 2026-11-19). Off for
                                         # the clubs: their golden products stay as published. An axis of "no choice"
                                         # at +0 and the rest at extra cost is a paid add-on: left out with its axis
                                         # unless paid_addons (2026-11-20, DGB 10972881555's trousers)
    composition: bool = False            # the fibre composition rows (spec and notice rows 소재 / 혼용률 / 재질 /
                                         # 섬유의 조성) kept as product.composition_ko: the price's duty by the chief
                                         # fibre (shop_pricing) and the description's materials (knit cardigans,
                                         # the owner 2026-11-19)
    sizes: str | None = None             # apparel: the size option's Korean values -> US sizes, the seller's garment
                                         # measurements for the size chart (apparel_sizes.py, a size_profiles/<name>.json
                                         # profile; knit cardigans "womens_tops", the owner 2026-11-19); a value it
                                         # cannot read holds the product size_unmapped. None: the clubs, untouched
    own_brand_wordmark: bool = False     # a shop that shows its own brand (its Latin address read 3 times in its
                                         # texts, "브랜드 <name>", "<name>의 상표권") gives its name as the brand: the
                                         # fallback's step 5b, and a brand row the reseller rule dropped kept
                                         # (brand_fallback.own_brand_shown; knit cardigans, 2026-11-19: Grehip, Tee
                                         # And Golf). Off for the clubs: 56 club resellers' banners and URLs repeat
                                         # their slugs (도쿄피아, 렉스골프 ...), their brands are Mizuno, Yamaha
    maker_brand: bool = False            # a product whose only brand is its maker's firm takes the brand the shop's
                                         # other products of that maker state (brand_fallback.maker_brands; Choux
                                         # candles, the owner 2026-12-09: 디센트 주식회사 -> Ein.D). Off for the clubs:
                                         # their makers are agents and contract factories (중국메이커, OEM)
    sizes_mens: str | None = None        # the size profile of a product the seller states men's, in a category that
                                         # feeds a men's and a women's section (50002796, 2026-11-21: mens_tops)
    sizes_unisex: str | None = None      # the size profile of a unisex or mixed product (Golf Pants 50002801, 2026-11-23:
                                         # unisex trousers are sized as men's); set, a product that states no gender
                                         # holds size_unmapped (men's or women's sizes cannot be told)
    shoe_sizes: bool = False             # shoes (50001740, the owner 2026-11-25): the size option's Korean mm values ->
                                         # US men's / women's sizes (shoe_sizes.py); the product's gender, when it
                                         # states none or both, decided by its sizes (the section); a value it cannot
                                         # read holds the product size_unmapped
    draft_leaves: tuple[str, ...] = ()    # a section not reviewed yet in a reviewed category: a product placed there is
                                         # created DRAFT (50002796's men's section, 2026-11-21), until the owner's word;
                                         # a product also placed in a reviewed section is not (2026-12-10: Choux's
                                         # Christmas candles sit in sculptural / gifts / pillars as well)
    variant_screen: tuple[str, ...] = ()  # the codes of listing_title_rules.json whose words in a variant's option
                                         # value hold the product (off_section_variant): a long-sleeve top sold with
                                         # 반팔 variants (2026-11-21, the tops pilot: 5418772209, 5751294772)
    variant_drop: tuple[str, ...] = ()    # codes of listing_title_rules.json whose words in a variant's option value
                                         # (never the size option's) leave that variant out instead of holding the
                                         # product (2026-11-25, the size_unmapped review: a top sold with trousers
                                         # among its designs, 13762280030; a pants listing selling a polo, 5534297375);
                                         # a note off_section_variants_left_out names them; when every variant has
                                         # the word nothing is left out and the product holds off_section_variant
    power_ok: tuple[str, ...] = ()        # the power holds this category sells anyway (power.py: laser_device,
                                         # radio_device, mains_220v, battery_only), each on the owner's
                                         # word, dated; () elsewhere (the owner 2026-11-28: batteries that come out
                                         # are sold with a note, the rest held); the laser rangefinders 50002814
                                         # ("laser_device", "radio_device"), the owner 2026-11-29
    battery_required: bool = False       # a device category whose every product runs on a battery (the laser
                                         # rangefinders 50002814, 2026-11-29: a CR2 comes out, a built-in one ships):
                                         # a product no strong text states the battery of is held battery_unknown
                                         # (power.py's title, options, spec, notice and power rows), the agent reads
                                         # its images and decides; the pilot of 5 read 5 of 5 from Naver's 배터리 row
    character_ip: bool = False           # a famous third party's character (Disney, Sanrio, Pokemon, Kakao ...) sold
                                         # only with a license on the page: the category's `character_ip` rule of
                                         # listing_title_rules.json (the words, the license evidence), read by
                                         # character_ip.py; else held character_license_unknown, an option value
                                         # naming one beside plain ones left out (Character & Novelty Headcovers
                                         # 50002819, 2026-12-01, the agent's policy on the owner's delegation)
    free_choices: bool = False           # a seller's SIMPLE groups (a choice outside the combinations: Siwolhyang's
                                         # 컬러 / 향, each value free) become option axes crossed with the variants, so
                                         # the buyer picks one and the order says which (transform.free_choice_rows);
                                         # False: a note simple_options_left_out, the operator picks at the order.
                                         # The storefront takes no choice outside the variants to the cart (its
                                         # required_selections blocks the purchase): candles 50003353, the owner
                                         # 2026-12-08 ("зафикси бесплатный выбор аромата или цвета")
    reviewed: bool = False               # publish.py creates its new products ACTIVE; False: DRAFT, until the agent's
                                         # lens review and the owner's activation (2026-11-16: 369 products, 15.7%,
                                         # of those published were withdrawn later; each new category showed buyers
                                         # products of another section). Set True on the owner's word, dated.


@dataclass(frozen=True)
class ShopRules:
    shop: StoreId
    sku_prefix: str
    krw_per_usd: int                     # KRW per 1 USD of price
    variant_cap: int                     # Shopify variants per product; more -> held
    categories: dict[str, CategoryRules] = field(default_factory=dict)      # Naver leaf category id -> rules
    # past the cap, every value of every axis offered before more pairs (transform._capped; 2026-12-10, the Choux
    # Sculptural 100 review: 4 of 8 scents gone; golf keeps the pairs' pick, its live products unmoved)
    cap_every_value: bool = False

    def category(self, category_id: str | None, name: str | None = None) -> CategoryRules:
        rules = self.categories.get(str(category_id))
        if rules is None:
            raise ShopRulesMissing(f"{self.shop.value}: no transform rules for Naver category {category_id} "
                                   f"({name or '?'}): ask the operator for its rules (paid variants, paid add-ons, "
                                   "description images); its sections go in placement_rules.py")
        return rules


RULES = {
    StoreId.FAIRWARDGOLF: ShopRules(
        StoreId.FAIRWARDGOLF, sku_prefix="FW-", krw_per_usd=1000, variant_cap=100,
        categories={
            "50002788": CategoryRules(
                                      # owner 2026-11-06: sets are sold with their paid configurations and
                                      # paid add-ons too. The photos of a set often show the extras (bag,
                                      # covers, utility clubs); sold without them, a buyer takes them as part
                                      # of the set. Offered with their prices, the photo matches what is
                                      # sold (4 of 40 sold a smaller set than the title without them; 13 of
                                      # 40 have paid add-ons). A per-category choice: off elsewhere.
                                      paid_variants=True, paid_addons=True,
                                      # owner 2026-11-07: the images state the parts (club weights and
                                      # lengths, the bag's weight and size); OCR study on the 50 sets
                                      # (its parts profile: description_measures.CATEGORY_PROFILES)
                                      description_images=True,
                                      reviewed=True),       # 2026-11-16: live before draft first
            "50002787": CategoryRules(
                                      # owner 2026-11-11: junior clubs and sets, the full sets' rules (paid
                                      # configurations and add-ons, the images read); no parts profile
                                      paid_variants=True, paid_addons=True, description_images=True,
                                      reviewed=True),       # 2026-11-16: live before draft first
            "50002670": CategoryRules(
                                      # owner 2026-11-14: women's iron sets (아이언), the full sets' rules: paid
                                      # configurations (iron count, shaft) and add-ons, the images read, a
                                      # no parts profile
                                      paid_variants=True, paid_addons=True, description_images=True,
                                      reviewed=True),       # 2026-11-16: live before draft first
            # 2026-11-15, the owner: a no-brand agency import is no longer held in any category; its vendor is the
            # shop's name (노브랜드 -> Store.publisher, "Fairward Golf"). agency_needs_brand stays for another shop.
            "50002783": CategoryRules(
                                      # owner 2026-11-15: wedge sets (웨지), the iron sets' rules: paid
                                      # configurations (lofts, shaft) and add-ons, the images read; no parts profile; sets only (a
                                      # single wedge's variant out, 2026-11-15)
                                      paid_variants=True, paid_addons=True, description_images=True,
                                      sets_only=True, reviewed=True,    # 2026-11-16: live before draft first
                                      # 2026-11-16: Naver files iron sets and full sets under wedges too (13370424163
                                      # Cleveland ZipCore XL iron set published as a wedge set): held not_wedge_set
                                      wedge_sets=True),
            "50002784": CategoryRules(
                                      # owner 2026-11-18: chippers (치퍼), one club each: paid variants (a loft,
                                      # a length, a shaft that changes the price) sold, paid add-ons not (a cover or
                                      # a glove offered for money stays off), the images read; no parts profile; not a
                                      # set section (no sets_only, no wedge_sets)
                                      paid_variants=True, paid_addons=False, description_images=True,
                                      # 2026-11-18, the chipper review (the owner's delegation): a free gift's
                                      # sizes are not versions of the club
                                      gift_axis_out=True,
                                      reviewed=True),       # the owner 2026-11-19: 90 drafts activated after the lens review
            "50002797": CategoryRules(
                                      # owner 2026-11-19: women's golf knit cardigans (니트), the first apparel:
                                      # paid variants sold (a plus size, 88 / XL, often costs 5,000 KRW more and
                                      # would vanish), paid add-ons not (gift wrap, a shopping bag, a matching hat
                                      # are not the product), the images read (the owner wants the size charts
                                      # for the analysis); not a set section (no sets_only, no wedge_sets)
                                      paid_variants=True, paid_addons=False, description_images=True,
                                      gift_axis_out=True,   # a free gift's sizes are not versions of the cardigan
                                      no_choice_out=True,   # "선택안함" / "없음" values are not versions
                                      composition=True,     # the fibre rows: the description's materials
                                      sizes="womens_tops",  # US sizes and the size chart (the owner 2026-11-19)
                                      own_brand_wordmark=True,   # the shop's own brand (Grehip, Tee And Golf)
                                      sizes_mens="mens_tops",     # its men's knits: the men's long-sleeve tops (2026-11-22)
                                      # draft_leaves: none since the owner's activation of the men's pilot
                                      # (2026-11-22: 91 drafts activated after the review, 15 held)
                                      reviewed=True),       # the owner 2026-11-20: 52 drafts activated after the
                                                            # lens review of wave 1
            "50002798": CategoryRules(
                                      # 2026-11-20: women's golf windbreakers (점퍼), the second apparel. The owner
                                      # gave the section (womens-windbreakers under apparel) and delegated the rest
                                      # ("фикси на лету"): the knit cardigans' choices, the same kind of seller and
                                      # garment: paid variants sold (a plus size costs more), paid add-ons not, the
                                      # images read (the size charts)
                                      paid_variants=True, paid_addons=False, description_images=True,
                                      gift_axis_out=True,   # a free gift's sizes are not versions of the jumper
                                      no_choice_out=True,   # "선택안함" / "없음" values are not versions
                                      composition=True,     # the fibre rows: the description's materials
                                      sizes="womens_tops",  # US sizes and the size chart: a women's top
                                      own_brand_wordmark=True,   # the shop's own brand, as the knits
                                      reviewed=True),       # the owner 2026-11-21: 85 drafts of pilot 2 activated
                                                            # after its review (100 drafts, 15 held)
            # 2026-11-21, the owner's decision: 재킷 50002799 feeds the same section as 점퍼 50002798 (Women's Windbreakers): the 50002798 values: Naver files the same windbreakers under
            # either leaf (20 of the 47 cards of the 리뷰 많은순 listing's first batch, 2026-11-21)
            # 2026-11-21, the owner gave the section (womens-fall-long-sleeve-tops under apparel, the collection existed: "Women’s Long-Sleeve Golf Tops", 0 products) and asked for a pilot of 30, its review and fixes: the windbreakers' choices, the same
            # kind of seller and garment (a women's golf top in Korean sizes, its size charts in the images)
            "50002796": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, composition=True, sizes="womens_tops", own_brand_wordmark=True,
                variant_screen=("short_sleeve", "cardigan", "vest"),
                # 2026-11-25 (the size_unmapped review, chosen for the owner's "sell as many as possible without a
                # wrong size"): trousers, a jacket or a summer cooling top sold as a design of a long-sleeve top are left
                # out, the tops sold (13762280030, 13740610318, 9435597606); outerwear and cooling held before
                variant_drop=("trousers", "outerwear", "cooling"),
                sizes_mens="mens_tops",                     # the men's section (the owner 2026-11-21)
                # draft_leaves ("mens-fall-long-sleeve-tops", DRAFT until its pilot's review): none since the owner
                # activated the men's pilot 2026-11-22 (91 drafts after the lens review of 100, 15 held)
                reviewed=True),       # the owner 2026-11-21: 24 drafts of the pilot activated after its review
            "50002799": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, composition=True, sizes="womens_tops", own_brand_wordmark=True,
                reviewed=False),      # a new category: DRAFT until the lens review and the owner's activation
            # 2026-11-22, the owner: Golf Skirts & Culottes (womens-skirts-culottes under apparel), the category agent's
            # values as a recommendation, the rest the agent's (the listing probe, decision.md): the tops' choices, the
            # sizes by the waist (womens_bottoms), a variant of trousers or a rain skirt holds the product
            "50002802": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, composition=True, sizes="womens_bottoms", own_brand_wordmark=True,
                variant_screen=("rain", "trousers"),
                reviewed=True),       # the owner 2026-11-22: 25 drafts of the pilot activated after its review (6 held)
            # 2026-11-23, the owner: Golf Pants (golf-pants under apparel, one section, men's and women's together; the
            # query 가을 스트레치 골프 바지, a golf word and a trousers word required, shorts left out); the rest the
            # agent's (the probe, decision.md): the skirts' choices; the sizes by the stated gender: women's by the
            # skirts' waist grid with the trousers' measures (womens_pants), men's and unisex by the US waist
            # (mens_bottoms, W30); a product stating no gender holds; a variant of shorts holds the product
            "50002801": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, composition=True, sizes="womens_pants", sizes_mens="mens_bottoms",
                sizes_unisex="mens_bottoms", own_brand_wordmark=True,
                variant_screen=("not_golf_use",),          # tactical work pants (8162342503) sold as an option
                                                           # (2026-11-24, the drafts' review); Volvik's fleece long-sleeve
                                                           # tops (10933958968) are left out by other_item since 2026-11-25
                # a belt, a polo or shorts sold as an option (2026-11-23, the pilot: held) left out since 2026-11-25,
                # the trousers sold (the size_unmapped review: 5534297375, 11017948766, 5815131892)
                variant_drop=("other_item", "shorts"),
                reviewed=True),       # the owner 2026-11-24: the pilots' 142 drafts reviewed, 130 activated, 12 held
            # 2026-11-24, the owner: Rainwear & Midlayers (rainwear-midlayers under apparel, one section, no split, the
            # agent picks the adjacent leaves: none yet, 50002816 alone; the Golf Pants choices; the package defaults
            # fitted to the probe and reviewed after the 30 pilot). The rest the agent's (the probe of 골프 레인코트,
            # decision.md): rain coats, suits, ponchos and rain skirts, men's, women's and unisex; the sizes by the
            # stated gender, women's by the tops' grid, men's and unisex by the men's tops' (letters S-3XL)
            "50002816": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, composition=True, sizes="womens_tops", sizes_mens="mens_tops",
                sizes_unisex="mens_tops", own_brand_wordmark=True,
                reviewed=True),       # reviewed 2026-11-25: two pilots (30 + 100) reviewed by lens, 22 drafts held,
                                      # 117 activated on the owner's delegation ("сам реши по всем пунктам")
            # 2026-11-25, the owner: BOA spikeless golf shoes (골프화), two sections under the new parent shoes, men's
            # and women's, split by gender (a title stating none placed by its sizes); his answers to the agent's
            # values: paid variants sold (a wide last, 와이드 / EEE, often costs more), paid add-ons not, the images
            # read (the size charts); the sizes in mm turned into US men's / women's sizes (shoe_sizes.py)
            "50001740": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, shoe_sizes=True, own_brand_wordmark=True,
                reviewed=True),       # reviewed 2026-11-26: pilots of men's, women's, combined and common 100 reviewed
                                      # by lens, 67 held, 223 activated on the owner's word ("запусти пилот на 100
                                      # чтобы финализировать категорию и активировать")
            # 2026-11-26, the owner: Lightweight Stand Bags (lightweight-stand-bags under the new parent bags, one
            # section, no split; the title must say 경량|lightweight and 스탠드|stand; FedEx IP with x1.10). The agent's
            # proposals, taken with the owner's "A": paid variants sold (a colour or a carbon model costs more), paid
            # add-ons not (a name tag, an engraving), the images read (the bag's weight and size: ONBOARDING.md E1)
            "50002791": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, own_brand_wordmark=True,
                # the pilot of 5's review (2026-11-26): a half bag, a pouch, a duffel, a cart bag or a boston bag sold
                # as a variant of a stand bag (5564175351, 5951015402) left out, the stand bags sold
                variant_drop=("wheeled", "boston_bundle", "half_bag", "other_item", "hood_cover"),
                reviewed=True),       # the owner's word 2026-11-27, after the pilots of 5 and 30 and their review: 33
                                      # activated, 2 held (a tour bag, a catalog of 15 bags)
            # 2026-11-28, the owner: Golf Travel Covers (travel-covers under bags, one section, no split; the title must
            # say 항공|여행|travel and 커버|백|cover|bag; hard-shell cases left out, wheeled covers kept: "1 и 2 да").
            # As the stand bags: paid variants sold (a size or a wheeled model costs more), paid add-ons not (a name
            # tag), the images read (the cover's weight and folded size: ONBOARDING.md E1); a hard case, a protector or
            # packing pouches sold as a variant of a cover left out; so is a refurbished second sold beside new ones
            # (2026-11-28, the pilot of 30's review: MacKulty 13156779017 "썬셋 오렌지 (리퍼브제품)" at the new $249)
            "50002793": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, own_brand_wordmark=True,
                variant_drop=("hard_case", "club_protector", "packing_pouch", "refurbished"),
                reviewed=True),       # the owner 2026-11-28: 28 drafts of the pilots of 5 and 30 activated after
                                      # the review; 5 held (copies, not for resale, [1+1], another maker)
            # 2026-11-29, the owner ("Да все" to the probe's proposals): Golf Duffel Bags with Shoe Compartments
            # (boston-shoe-compartment-bags under bags, one section, no split; the title must say a Boston / duffel
            # word and a shoe word; wheeled bags left out). As the stand bags: paid variants sold (a colour or a size
            # costs more), paid add-ons not (a name tag), the images read (the bag's weight and size: ONBOARDING.md
            # E1); a wheeled bag sold as a variant of a Boston bag left out
            "50002790": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, own_brand_wordmark=True,
                variant_drop=("wheeled", "used"),
                reviewed=True),       # the owner 2026-11-29 ('Все да'): 30 drafts of the pilots of 5 and 30 activated
                                      # after the review; 5 held or withdrawn (3 PXG totes, 2 Benz logo bags)
            # 2026-11-29, the owner: Laser Rangefinders (laser-rangefinders under accessories, one section, no
            # split; the leaf shared with GPS devices, the title screen keeps the lasers). Lasers and radio devices
            # sold ("давай разрешим laser_device и radio_device": the forwarder gets the FDA data at customs); the
            # dry cells (CR2) taken out at the warehouse, the description says so and that the box is opened (the
            # owner 2026-11-29, power.py, shopify_payload.BATTERY_NOTE); every brand the listing gives. As the bags:
            # paid variants sold (a colour, a slope model), paid add-ons not (a case, a battery), the images read (the
            # device's weight and size); a spare battery, a used or a rental unit sold as a variant left out
            "50002814": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, own_brand_wordmark=True,
                variant_drop=("spare_battery", "used"),
                power_ok=("laser_device", "radio_device"), battery_required=True,
                reviewed=True),       # the owner 2026-11-30 after the pilot of 30's review: 35 activated
            # 2026-12-01, Character & Novelty Headcovers (character-headcovers under accessories, one section, no
            # split; the owner's section, the rest the agent's on the owner's delegation "принимай решения
            # самостоятельно"). As the bags and the rangefinders: paid variants sold (a character or a design, a
            # driver / wood / utility size each its price), paid add-ons not (a name tag, a ball marker), a gift axis
            # and a "no choice" value out, the images read (the cover's weight and size, the license sticker); the
            # main risk is a character's rights, not the template: a famous third party's character sold only with
            # a license on the page (character_ip, TRANSFORM.md "Character IP"); a used cover sold as a variant left
            # out
            "50002819": CategoryRules(
                paid_variants=True, paid_addons=False, description_images=True, gift_axis_out=True,
                no_choice_out=True, own_brand_wordmark=True,
                variant_drop=("used",),
                character_ip=True,
                reviewed=True),       # the owner 2026-12-02 ('Да активируй'): 25 drafts of the pilots of 5 and 30
                                      # activated after the pilot of 30's review
        }),
    StoreId.CHOUXCANDLES: ShopRules(
        # 2026-12-06 (B4, the owner's yes on the agent's draft): prices in USD at 1000 KRW (shop_pricing's Choux
        # policy); 33 variants, Shopify's 100 over the three set sizes a variant is sold in (PRICE.md "Sets")
        StoreId.CHOUXCANDLES, sku_prefix="CC-", krw_per_usd=1000, variant_cap=33, cap_every_value=True,
        categories={
            "50003353": CategoryRules(        # 초/향초, candles (A2, 2026-12-06, the owner's yes on the agent's draft)
                                      # a dearer variant is a bigger candle or jar (5224132664's 스몰 / 라지): a
                                      # version with its own price; the paid add-ons (a holder, a warmer, a bag)
                                      # are other goods, not sold
                                      paid_variants=True,
                                      # the piece's weight and box are in the description images (PACKAGE.md "One
                                      # piece, the source of the sets"; description_measures.PIECE_G)
                                      description_images=True,
                                      # a review event's free gift ("리뷰이벤트": 참여(산타모자 증정) / 미참여,
                                      # 7460229681) and a "선택안함" are no versions
                                      gift_axis_out=True, no_choice_out=True,
                                      # the candle's kind (container, taper, pillar, mini, seller_set) for its
                                      # menu section (B5 + A3, 2026-12-06: placement_rules chouxcandles)
                                      kind_attribute=True,
                                      # the seller's free scent / colour choices are the buyer's options (the owner
                                      # 2026-12-08: 47 live products had them as a note only)
                                      free_choices=True,
                                      # a maker's firm name is no brand: its brand the shop's products state
                                      maker_brand=True,
                                      # the owner 2026-12-10: reviewed after the Christmas section (207 activated
                                      # 2026-12-08) and the Jar Candles job (88 drafts activated 2026-12-09); new
                                      # products of those two sections go ACTIVE, the sections without a pilot yet
                                      # stay DRAFT until the owner's word on their review
                                      reviewed=True,
                                      # the owner 2026-12-11 ("Делай 3"): Sculptural Candles reviewed, its new
                                      # products ACTIVE; Pillar & Taper and Gifts stay DRAFT. The owner 2026-12-12
                                      # ("Сделай целью закончить эту категорию и активировать ее"): Pillar & Taper
                                      # reviewed after its pilots of 5 and 30 and the run of its last open sources
                                      draft_leaves=("gifts",)),
            # Home Scents (A2, 2026-12-11, the owner's yes on the agent's proposal, research/home-scents PLAN.md Q1: "да,
            # всё как предлагаешь"): the six leaves of solid home fragrance (shop_pricing.CHOUX_HOME_SCENTS), each as
            # the candles: a bigger tablet or a larger sachet is its own version (paid variants), a paid box, ribbon
            # or bag is not sold (no paid add-ons), the images read for the piece's weight and size, a gift axis and
            # a "no choice" value out, a free scent or colour choice the buyer's option, a maker's firm name no
            # brand; no power hold sold (a 220V warmer filed here is held); no kind attribute (one section, no
            # split); reviewed: the owner 2026-12-11 ("Делай 3") after the pilots of 5 and 30 (13 activated, 9
            # withdrawn), new products ACTIVE; ShopNShip takes wax and the solid scents (the owner 2026-12-11)
            **{leaf: CategoryRules(paid_variants=True, paid_addons=False, description_images=True,
                                   gift_axis_out=True, no_choice_out=True, free_choices=True, maker_brand=True,
                                   power_ok=(), reviewed=True)
               for leaf in ("50003356", "50000968", "50003357", "50002677", "50002682", "50006997")},
            # 촛대/홀더, Candle Accessories (A2, 2026-12-11, the agent's proposal under the owner's "Делай 1" and his
            # yes to sets with no floor, research/candle-accessories PLAN.md): a dearer variant is a bigger holder or
            # another finish (Pepe Mood's "3sizes", "3colors"): its own version (paid variants); a candle or a
            # matchbox offered for money is other goods (no paid add-ons); the holder's size and weight are in the
            # images; a gift axis and a "no choice" value out, a free colour pick the buyer's option, a maker's firm
            # name no brand; an LED or mains piece held (power_ok=()); a famous third party's character only with a
            # license on the page (anj_artworks' Gromit holder 9707576858); a B급 / 미세하자 variant beside sound
            # ones left out (the leaf's `used` words); one section, no kind split
            "50003354": CategoryRules(paid_variants=True, paid_addons=False, description_images=True,
                                      gift_axis_out=True, no_choice_out=True, free_choices=True, maker_brand=True,
                                      power_ok=(), character_ip=True, variant_drop=("used",),
                                      reviewed=True),    # the owner 2026-12-12 ("Да"): reviewed after the pilots of 5
                                                         # and 30 and the 100's review (38 activated)
        }),
}


def without_paid(rules: ShopRules) -> ShopRules:
    """The shop's rules with every category's paid variants and paid add-ons off: a run that takes only what costs
    nothing extra (a job made without --paid; the owner, 2026-11-09, the 100-product pilot)."""
    from dataclasses import replace
    return replace(rules, categories={k: replace(c, paid_variants=False, paid_addons=False)
                                      for k, c in rules.categories.items()})


def without_paid_addons(rules: ShopRules) -> ShopRules:
    """The shop's rules with paid variants as the category allows them and every paid add-on off (a job made with
    --paid-variants; the owner, 2026-11-11: paid variants yes, paid add-ons no)."""
    from dataclasses import replace
    return replace(rules, categories={k: replace(c, paid_addons=False) for k, c in rules.categories.items()})


def rules_for(shop: str | StoreId) -> ShopRules:
    try:
        return RULES[StoreId(str(shop).strip().lower())]
    except (KeyError, ValueError):
        raise ShopRulesMissing(f"{shop}: no transform rules for this shop yet (configured: "
                               f"{', '.join(s.value for s in RULES)}); ask the operator") from None


def draft_leaf(shop: str | StoreId, category_id: str | None, leaves: list[str]) -> bool:
    """A product placed only in sections of the category not reviewed yet (`draft_leaves`): created DRAFT.

    A product placed in a reviewed section as well is not (2026-12-10: 211 of Choux's Christmas products sit in a
    sculptural, gifts or pillar section too; the Christmas review covered them)."""
    try:
        rules = rules_for(shop).categories.get(str(category_id))
    except ShopRulesMissing:
        return False
    placed = {x for x in leaves if x}
    return bool(rules and placed and placed <= set(rules.draft_leaves))


def reviewed(shop: str | StoreId, category_id: str | None) -> bool:
    """Is this Naver category marked reviewed for the shop (publish.py creates its products ACTIVE)? False for a
    shop or a category with no rules here; never raises."""
    try:
        rules = rules_for(shop).categories.get(str(category_id))
    except ShopRulesMissing:
        return False
    return bool(rules and rules.reviewed)
