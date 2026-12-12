"""Per-shop placement profiles (data): which of a shop's sections (Shopify leaves: collection handle, product type,
tags) a prepared product goes to, by its Naver leaf category id and, where one Naver id holds several of the shop's
sections, by a neutral attribute (attributes.py). Read by placement.py, the last stage before Shopify (the owner,
2026-11-08: the split happens there, not while a job collects; other shops may split other categories).

A new shop or a new category is a new entry here; a new kind of split is an attribute in attributes.ATTRIBUTES. The
profile says what an unresolved product does (`unresolved`): "hold" (not placed: the owner or the agent decides) or
a fallback section.

fairwardgolf (2026-11-08): Naver 50002788 풀세트 holds men's and women's sets; the shop sells them as two sections,
mens-complete-sets and womens-complete-sets (published by the naver-harvester with exactly those leaf tags, 6 of 6
checked 2026-11-05). The split is the gender the seller states (variants, the 성별 row, the title); unisex goes to
both; a set whose variants carry both genders goes to both, each section with its own variants.

50002670 아이언 (2026-11-14): only women's iron sets, one section womens-iron-sets split by the same gender: unisex goes
there, and a mixed set too (one product, all its variants sold), a men's set and a set whose gender nothing states
are held (`unresolved`), never placed by the listing's query.

50002783 웨지 (2026-11-15): wedge sets, one section wedge-sets with no split (wedges are mostly unisex); single wedges
are left out by the title screen, not here.

50002796 티셔츠 (2026-11-21, the owner): women's fall long-sleeve golf tops, one section womens-fall-long-sleeve-tops
under apparel ("Women’s Long-Sleeve Golf Tops"), split by gender as the knits. Short sleeves, sleeveless, cardigans,
vests, outerwear, bottoms, sets, arm sleeves and summer cooling tops are left out by the title screen, not here.

50002799 재킷 (2026-11-21, the owner's decision): the same section as 50002798, the same split; a job of either takes
the other's listing rows (listing_title_rules.json `together`). Fleece, vests, light down and rainwear of both are
Rainwear & Midlayers' (not built yet: left out by the title screen), knits the cardigans' (left out too).

50002784 치퍼 (2026-11-18): chippers, one section chippers with no split (like wedge sets); putters, wedges and other
clubs filed under it are left out by the title screen, not here.

50002797 니트 (2026-11-19, the owner): women's golf knit cardigans, one section womens-knit-cardigans under the parent
apparel, split by gender as 50002670: unisex goes there, a mixed product too, a men's knit and a knit whose gender
nothing states are held (`unresolved`). Pullovers, vests and sets without a cardigan word, and titles without a
women's word, are left out by the title screen, not here.

50002798 점퍼 (2026-11-20, the owner): women's golf windbreakers, one section womens-windbreakers under the parent
apparel, split by gender as the knits: unisex goes there, a men's jumper and one whose gender nothing states are held
(`unresolved`). Padded and down jumpers, rainwear, vests and cardigans, and titles without a women's word, are left
out by the title screen, not here.

50001740 골프화 (2026-11-25, the owner): BOA spikeless golf shoes, two sections under the new parent shoes,
mens-boa-spikeless-shoes and womens-boa-spikeless-shoes, split by gender, one section a pair: the transform decides a
unisex, mixed or unstated pair by its sizes (shoe_sizes.section_gender), so unisex never reaches both (stated_only).

    from placement_rules import profile_for
    profile = profile_for("fairwardgolf")
"""
from dataclasses import dataclass, field

from shop_stores import StoreId


class PlacementRulesMissing(Exception):
    """No placement profile for this shop or this Naver category: ask the operator."""


@dataclass(frozen=True)
class Leaf:
    handle: str                          # the shop's section, e.g. womens-complete-sets (a collection handle)
    product_type: str                    # Shopify productType of that section


@dataclass(frozen=True)
class CategoryPlacement:
    parent: str                          # the shop's parent collection, e.g. clubs
    leaves: dict[str | None, Leaf]       # an attribute value -> its section (None: the one section, no split)
    split_by: str | None = None          # the attribute that splits the category (attributes.ATTRIBUTES)
    unresolved: str = "hold"             # "hold", or a section handle of `leaves` for products the attribute leaves
                                         # unknown / in conflict
    stated_only: tuple[str, ...] = ()    # sections a value that implies several (unisex) does not reach: only a product
                                         # stated so goes there (50002796 men's, 2026-11-22: a unisex top keeps the
                                         # women's sizes; the men's section is the men's own, until the owner decides)
    source_leaves: dict[str, Leaf] = field(default_factory=dict)   # a theme section of the taxonomy tab the
                                         # product was collected for (Prepared.source.section, job --section) -> a
                                         # section it goes to as well (chouxcandles, 2026-12-06: a Christmas tree
                                         # figure is in Sculptural and in Christmas). A tab section that is one of
                                         # `leaves` (by handle) is no theme: it decides only a value the attribute
                                         # left unknown (the kind otherwise: a jar read from a sculptural category
                                         # is a jar), unless it is one of `theme_only`
    theme_only: tuple[str, ...] = ()     # handles of `leaves` that are a theme, not a form: a value reaches one (a
                                         # seller's set is a gift) but the tab's section of that name never decides a
                                         # value the attribute left unknown; the product falls to `unresolved` and
                                         # the theme is added (source_leaves). 2026-12-11, chouxcandles gifts: the
                                         # pilot of 5's candles of unknown kind went to Gifts alone, no form section
    pieces_of: tuple[str, ...] = ()      # values whose product also goes to its pieces' section (the attribute's
                                         # `pieces`, a value of `leaves`; unknown: the source's own section, a form
                                         # source theme, else `unresolved`). 2026-12-11, the owner: a seller's set
                                         # of sculptural candles shows in Sculptural Candles too, not in Gifts alone


@dataclass(frozen=True)
class PlacementProfile:
    shop: StoreId
    categories: dict[str, CategoryPlacement] = field(default_factory=dict)   # Naver leaf category id -> placement
    tags: tuple[str, ...] = ("{shop}:leaf:{leaf}", "{shop}:parent:{parent}", "{shop}:showcase")

    def category(self, category_id: str | None) -> CategoryPlacement:
        found = self.categories.get(str(category_id))
        if found is None:
            raise PlacementRulesMissing(f"{self.shop.value}: no placement for Naver category {category_id}: ask the "
                                        "operator which sections it goes to")
        return found


WOMENS = Leaf("womens-complete-sets", "Women’s Complete Golf Sets")
MENS = Leaf("mens-complete-sets", "Men’s Complete Golf Sets")
JUNIOR = Leaf("junior-clubs-sets", "Junior Golf Clubs & Sets")    # owner 2026-11-11: single clubs and sets, one
                                                                   # section; age, height and club count not checked
WOMENS_IRONS = Leaf("womens-iron-sets", "Women’s Iron Sets")    # owner 2026-11-14: women's iron sets only; a men's
                                                                   # or an unknown-gender set is held (unresolved)
WEDGES = Leaf("wedge-sets", "Wedge Sets")                          # owner 2026-11-15: wedge sets, no gender split
CHIPPERS = Leaf("chippers", "Chippers")                            # owner 2026-11-18: chippers, no split; the store's
                                                                   # collection fairwardgolf-chippers (tag rule
                                                                   # fairwardgolf:leaf:chippers) existed, empty
WOMENS_KNIT_CARDIGANS = Leaf("womens-knit-cardigans", "Women’s Golf Cardigans")   # owner 2026-11-19: women's knit
                                                                   # cardigans, parent apparel; the store's collection
                                                                   # fairwardgolf-womens-knit-cardigans: to check (A6)
WOMENS_SKIRTS = Leaf("womens-skirts-culottes", "Golf Skirts & Culottes")   # 2026-11-22, the category agent's values:
                                                                   # the store's collection fairwardgolf-womens-skirts-
                                                                   # culottes ("Golf Skirts & Culottes", 0 products,
                                                                   # read 2026-11-22; tag fairwardgolf:leaf:womens-
                                                                   # skirts-culottes)
WOMENS_LS_TOPS = Leaf("womens-fall-long-sleeve-tops", "Women’s Long-Sleeve Golf Tops")   # owner 2026-11-21:
                                                                   # the store's collection
                                                                   # fairwardgolf-womens-fall-long-sleeve-tops (tag
                                                                   # rule fairwardgolf:leaf:womens-fall-long-sleeve-tops)
                                                                   # existed, empty (checked 2026-11-21)
MENS_LS_TOPS = Leaf("mens-fall-long-sleeve-tops", "Men’s Long-Sleeve Golf Tops")   # owner 2026-11-21: the
                                                                   # collection fairwardgolf-mens-fall-long-sleeve-tops
                                                                   # (tag fairwardgolf:leaf:mens-fall-long-sleeve-tops)
                                                                   # existed, empty (checked 2026-11-21)
WOMENS_WINDBREAKERS = Leaf("womens-windbreakers", "Women’s Windbreakers")   # owner 2026-11-20: women's golf
                                                                   # windbreakers, parent apparel; the store's
                                                                   # collection fairwardgolf-womens-windbreakers
                                                                   # (tag rule fairwardgolf:leaf:womens-windbreakers)
                                                                   # existed, empty (checked 2026-11-20)
RAINWEAR = Leaf("rainwear-midlayers", "Rainwear & Midlayers")     # 2026-11-24, the owner: the store's collection
                                                                   # fairwardgolf-rainwear-midlayers (tag fairwardgolf:
                                                                   # leaf:rainwear-midlayers) existed, empty (read
                                                                   # 2026-11-24); one section, no split
MENS_BOA_SHOES = Leaf("mens-boa-spikeless-shoes", "Men’s BOA Spikeless Golf Shoes")   # 2026-11-25, the owner:
                                                                   # collection fairwardgolf-mens-boa-spikeless-shoes
                                                                   # (tag fairwardgolf:leaf:mens-boa-spikeless-shoes),
                                                                   # parent shoes (fairwardgolf-shoes); existed, empty
LIGHT_STAND_BAGS = Leaf("lightweight-stand-bags", "Lightweight Stand Bags")   # 2026-11-26, the owner: collection
                                                                   # fairwardgolf-lightweight-stand-bags (tag
                                                                   # fairwardgolf:leaf:lightweight-stand-bags), parent
                                                                   # bags (fairwardgolf-bags, Golf Bags); existed, empty
BOSTON_SHOE_BAGS = Leaf("boston-shoe-compartment-bags", "Golf Duffel Bags with Shoe Compartments")   # 2026-11-29,
# the owner: collection fairwardgolf-boston-shoe-compartment-bags (tag fairwardgolf:leaf:boston-shoe-compartment-bags),
# parent bags (fairwardgolf-bags, Golf Bags); existed, empty
LASER_RANGEFINDERS = Leaf("laser-rangefinders", "Laser Rangefinders")   # 2026-11-29, the owner: collection
# fairwardgolf-laser-rangefinders (tag fairwardgolf:leaf:laser-rangefinders), parent accessories
# (fairwardgolf-accessories, Golf Accessories & Tech); both existed, empty (read 2026-11-29)
CHARACTER_HEADCOVERS = Leaf("character-headcovers", "Character & Novelty Headcovers")   # 2026-12-01, the owner:
# collection fairwardgolf-character-headcovers (tag fairwardgolf:leaf:character-headcovers), parent accessories
# (fairwardgolf-accessories, Golf Accessories & Tech); both existed, the leaf empty (read 2026-12-01)
TRAVEL_COVERS = Leaf("travel-covers", "Golf Travel Covers")   # 2026-11-28, the owner: collection
                                                                   # fairwardgolf-travel-covers (tag
                                                                   # fairwardgolf:leaf:travel-covers), parent bags
                                                                   # (fairwardgolf-bags, Golf Bags); existed, empty
WOMENS_BOA_SHOES = Leaf("womens-boa-spikeless-shoes", "Women’s BOA Spikeless Golf Shoes")   # 2026-11-25, the
                                                                   # owner: fairwardgolf-womens-boa-spikeless-shoes,
                                                                   # existed, empty
GOLF_PANTS = Leaf("golf-pants", "Golf Pants")                      # 2026-11-23, the owner: collection fairwardgolf-golf-
                                                                   # pants, tag fairwardgolf:leaf:golf-pants, men's and
                                                                   # women's trousers together

# chouxcandles (B5 + A3, 2026-12-06, the owner's yes on the agent's draft): the seven-section menu of taxonomy v3
# (research/candle-catalog/final-20261206-v3; skinsli-website docs/reference/tenants/chouxcandles.md), one smart
# collection chouxcandles-<key> per section with one rule TAG EQUALS chouxcandles:leaf:<key>; no parent tags in v3.
# The product type is the section's menu title.
CC_JAR = Leaf("jar-candles", "Jar Candles")
CC_SCULPTURAL = Leaf("sculptural-candles", "Sculptural Candles")
CC_PILLAR_TAPER = Leaf("pillar-taper-candles", "Tapers, Pillars & Tealights")
CC_CHRISTMAS = Leaf("christmas", "Christmas & Holiday")
CC_GIFTS = Leaf("gifts", "Gifts")
# 2026-12-11 (A3, the owner's yes on the agent's proposal, research/home-scents PLAN.md Q2): solid home fragrance
# (plaster and wax tablets, sachets, paper perfume tags, potpourri); the collection chouxcandles-home-scents (tag
# chouxcandles:leaf:home-scents) existed, empty
CC_HOME_SCENTS = Leaf("home-scents", "Home Scents")
# 2026-12-11 (A3, the agent's proposal under the owner's "Делай 1", research/candle-accessories PLAN.md): candle
# holders, plates, trays, coasters and cloches of Naver 50003354; the collection chouxcandles-candle-accessories (tag
# chouxcandles:leaf:candle-accessories) existed, empty
CC_ACCESSORIES = Leaf("candle-accessories", "Candle Accessories")
CC_HOME_SCENT_LEAVES = ("50003356", "50000968", "50003357", "50002677", "50002682", "50006997")   # shop_pricing's
                                                                   # CHOUX_HOME_SCENTS (a test keeps them equal)

PROFILES = {
    StoreId.FAIRWARDGOLF: PlacementProfile(
        StoreId.FAIRWARDGOLF,
        categories={
            "50002788": CategoryPlacement(parent="clubs", split_by="gender",
                                          leaves={"mens": MENS, "womens": WOMENS}),
            "50002787": CategoryPlacement(parent="clubs", leaves={None: JUNIOR}),     # 주니어용클럽
            "50002670": CategoryPlacement(parent="clubs", split_by="gender",           # 아이언
                                          leaves={"womens": WOMENS_IRONS}),
            "50002783": CategoryPlacement(parent="clubs", leaves={None: WEDGES}),     # 웨지
            "50002784": CategoryPlacement(parent="clubs", leaves={None: CHIPPERS}),   # 치퍼
            "50002797": CategoryPlacement(parent="apparel", split_by="gender", stated_only=("mens",),   # 니트 (2026-11-19;
                                          # its men's knits to the men's long-sleeve tops, 2026-11-22)
                                          leaves={"womens": WOMENS_KNIT_CARDIGANS, "mens": MENS_LS_TOPS}),
            "50002798": CategoryPlacement(parent="apparel", split_by="gender",         # 점퍼 (2026-11-20)
                                          leaves={"womens": WOMENS_WINDBREAKERS}),
            "50002796": CategoryPlacement(parent="apparel", split_by="gender",         # 티셔츠 (2026-11-21)
                                          leaves={"womens": WOMENS_LS_TOPS, "mens": MENS_LS_TOPS},   # men's 2026-11-22
                                          stated_only=("mens",)),
            "50002799": CategoryPlacement(parent="apparel", split_by="gender",         # 재킷 (2026-11-21)
                                          leaves={"womens": WOMENS_WINDBREAKERS}),
            "50002802": CategoryPlacement(parent="apparel", leaves={None: WOMENS_SKIRTS}),   # 스커트 (2026-11-22):
                                          # one section, no split: a skirt is women's (the screen leaves out men's)
            "50002801": CategoryPlacement(parent="apparel", leaves={None: GOLF_PANTS}),   # 바지 (2026-11-23, the
                                          # owner): one section, no split; the sizes follow the gender (CategoryRules)
            "50002816": CategoryPlacement(parent="apparel", leaves={None: RAINWEAR}),   # 레인코트 (2026-11-24, the
                                          # owner): one section, no split; a 골프필드용품 leaf filed under apparel
            # 골프화 (2026-11-25, the owner): BOA spikeless shoes, two sections under the new parent shoes, split by
            # gender; one section a product: the transform decides a unisex or unstated pair by its sizes
            # (shoe_sizes.section_gender), so a unisex value never reaches both (stated_only), it stays unresolved
            "50001740": CategoryPlacement(parent="shoes", split_by="gender",
                                          leaves={"mens": MENS_BOA_SHOES, "womens": WOMENS_BOA_SHOES},
                                          stated_only=("mens", "womens")),
            "50002791": CategoryPlacement(parent="bags", leaves={None: LIGHT_STAND_BAGS}),   # 캐디백 (2026-11-26, the
                                          # owner): one section, no split
            "50002793": CategoryPlacement(parent="bags", leaves={None: TRAVEL_COVERS}),   # 항공커버 (2026-11-28, the
                                          # owner): one section, no split
            "50002790": CategoryPlacement(parent="bags", leaves={None: BOSTON_SHOE_BAGS}),   # 보스턴백 (2026-11-29,
                                          # the owner): one section, no split
            "50002814": CategoryPlacement(parent="accessories", leaves={None: LASER_RANGEFINDERS}),   # 거리측정기
                                          # (2026-11-29, the owner): one section, no split; GPS devices of the
                                          # leaf left out by the title screen
            "50002819": CategoryPlacement(parent="accessories", leaves={None: CHARACTER_HEADCOVERS}),   # 헤드커버
                                          # (2026-12-01, the owner): one section, no split; plain covers of the
                                          # leaf left out by the title screen
        }),
    StoreId.CHOUXCANDLES: PlacementProfile(
        StoreId.CHOUXCANDLES,
        categories={
            # 초/향초 (2026-12-06, the owner's yes on the agent's draft): the candle's kind (transform kind_attribute, the measures row's
            # kinds the owner approved in A1) decides its form section: a container is a jar, a taper or a pillar the
            # tapers', a mini a sculptural (the probe of 2026-12-06: 미니 눈사람 9441646283, a set of mini figures
            # 6016596545), a seller's set (2종, 세트, a candle with its holder) a gift, and in its pieces' form section
            # too (pieces_of, 2026-12-11). A candle no kind names (a
            # figure, the row's own fields) goes to sculptural; the section it was collected for decides first when it
            # is a form section (gifts is none: theme_only, 2026-12-11). The tab's christmas and gifts sections are
            # added to the form section (the seller's X-mas category, or a general one's titles with a Christmas word:
            # taxonomy_tab). Tealights and votives are the measures row's kinds tealight and votive (2026-12-12, the
            # Tapers, Pillars & Tealights pilot), the tapers' section; collected for that section, a candle no kind
            # names goes there (its own section), a jar or a figure to theirs.
            "50003353": CategoryPlacement(
                parent="candles", split_by="kind", unresolved=CC_SCULPTURAL.handle,
                leaves={"container": CC_JAR, "small_jar": CC_JAR, "taper": CC_PILLAR_TAPER,
                        "pillar": CC_PILLAR_TAPER, "tealight": CC_PILLAR_TAPER, "votive": CC_PILLAR_TAPER,
                        "mini": CC_SCULPTURAL, "seller_set": CC_GIFTS},
                # 2026-12-08 (the Jar Candles sources): a product collected for Jar Candles is a jar there too, whatever
                # its kind sends it to as well (a seller's 2-jar gift set: Gifts and Jar; taxonomy_tab's jar words
                # took only jars from a general category)
                # (no "pillar-taper-candles": collected for it, a candle of another kind is not shown there, the kind
                # decides; only an unknown kind takes it, 2026-12-12, the Tapers pilot of 30: Lumie 11102732537
                # "글라스 필라 캔들" is a jar)
                source_leaves={"christmas": CC_CHRISTMAS, "gifts": CC_GIFTS, "jar-candles": CC_JAR},
                # 2026-12-11: Gifts is a theme added on top like Christmas; only a seller's set (kind seller_set) makes
                # it a form section. A candle of unknown kind collected for gifts is sculptural and a gift (the Gifts
                # pilot of 5: 13394501396, 12437255725, ... went to Gifts alone); Jar Candles, a form, still decides
                theme_only=(CC_GIFTS.handle,),
                # 2026-12-11 (the owner): a seller's set is in Gifts and in its pieces' form section (the transform's
                # kind `pieces`): tins and jars Jar Candles, pillars and tapers theirs, figures, objets and pieces no
                # kind names Sculptural Candles (Honey Flamingo 11812002200, Pepe Mood 12426503876 sat in Gifts alone)
                pieces_of=("seller_set",)),
            # Home Scents (2026-12-11, the owner's yes, PLAN.md Q2): the six leaves one section, no split by kind
            # (sachets and tablets together), the parent the section itself (the profile writes no parent tag); a
            # home scent collected for the tab's Christmas or Gifts section goes there as well
            **{leaf: CategoryPlacement(parent=CC_HOME_SCENTS.handle, leaves={None: CC_HOME_SCENTS},
                                       source_leaves={"christmas": CC_CHRISTMAS, "gifts": CC_GIFTS})
               for leaf in CC_HOME_SCENT_LEAVES},
            # Candle Accessories (2026-12-11): one section, no split (the parent the section itself, as Home Scents); a
            # holder collected for the tab's Christmas or Gifts section goes there as well
            "50003354": CategoryPlacement(parent=CC_ACCESSORIES.handle, leaves={None: CC_ACCESSORIES},
                                          source_leaves={"christmas": CC_CHRISTMAS, "gifts": CC_GIFTS}),
        },
        tags=("{shop}:leaf:{leaf}", "{shop}:showcase")),
}


def profile_for(shop: str | StoreId) -> PlacementProfile:
    try:
        return PROFILES[StoreId(str(shop).strip().lower())]
    except (KeyError, ValueError):
        raise PlacementRulesMissing(f"{shop}: no placement profile for this shop yet (configured: "
                                    f"{', '.join(s.value for s in PROFILES)}); ask the operator") from None
