"""Offline tests for the men's / women's split of golf full sets (Naver 50002788): the neutral gender attribute
(attributes.py, written by the transform) and the shop's placement (placement.py + placement_rules.py), on the 50
fixture products and on small cases of the rules. Fast, no network.

    .venv/bin/python -m pytest scripts/test_placement.py -q
"""
import json
import os

import pytest

import attributes as A
import placement as PL
from placement_rules import CategoryPlacement, Leaf, PlacementProfile, profile_for
from run_transform import read_owner_variants
from shop_stores import StoreId
from transform import prepare
from transform_shops import rules_for

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures")
PROFILE = profile_for("fairwardgolf")
M, W, J = "mens-complete-sets", "womens-complete-sets", "junior-clubs-sets"
KNITS, WIND, PANTS = "womens-knit-cardigans", "womens-windbreakers", "golf-pants"
TOPS_W, TOPS_M = "womens-fall-long-sleeve-tops", "mens-fall-long-sleeve-tops"

# The 50 fixture sets (2026-11-08): the sections they go to, the same as the leaves the transform decided before
# the split moved to placement (prepared/2), and how many variants each section lists where a set is split.
EXPECTED = {
    "10302181901": (M,), "10337644911": (M,), "10639350746": (M,), "10816781893": (W,), "10857289010": (M,),
    "10954221464": (M,), "11042680586": (M,), "11256507948": (M,), "11528356176": (M,), "11635855564": (M,),
    "12274419597": (M,), "12696567111": (M,), "12863028632": (M,), "12950788305": (M,), "12975257923": (M,),
    "12999501692": (M,), "13002235969": (M,), "13002289437": (M,), "13026991307": (M,), "13049116377": (M,),
    "13058200331": (M,), "13058280430": (M,), "13099257309": (M,), "13302492097": (W,), "13369469193": (M, W),
    "13413924099": (W,), "13446843026": (W,), "13462927626": (M,), "13553116678": (W,), "13728190518": (M,),
    "13734679551": (W,), "13741767690": (W,), "13753294507": (M,), "13753356116": (M,), "13777887875": (M,),
    "13780241403": (M,), "13785630702": (M,), "5182294301": (M,), "6153061020": (M,), "6540695739": (W,),
    "6630856593": (M,), "6774818843": (M,), "6999516176": (M,), "7166885441": (M,), "7583123963": (M, W),
    "8958060680": (M,), "8978750961": (M,), "9168175809": (M,), "9496523995": (M,), "9868413561": (M, W),
    # 50002787 junior clubs (2026-11-12): one section, whatever a variant's gender
    "9498347018": (J,), "7151166811": (J,), "12552413383": (J,), "8457258079": (J,), "271986826": (J,),
    "11674983361": (J,), "5396141262": (J,), "5140543074": (J,), "5558127399": (J,), "4194532081": (J,),
    "11456066068": (J,), "11780616123": (J,), "13256185420": (J,), "13853234379": (J,), "8742181933": (J,),
    # 50002783 wedge sets (2026-11-16, the title rules' fixture: an import title's appended option)
    "13468791008": ("wedge-sets",),
    # (2026-11-17, the wedge-set review's variants and options: MG5 slots, Amazon's echoed axes and cut values, Miura
    # heads only, a description switch, a loft row against the title, the hand, a bare P)
    "12742411646": ("wedge-sets",), "13754846756": ("wedge-sets",), "13391457160": ("wedge-sets",),
    "13401325702": ("wedge-sets",), "11585678496": ("wedge-sets",),
    "12872703429": ("wedge-sets",), "13017295953": ("wedge-sets",), "12482367407": ("wedge-sets",),
    "13370297764": ("wedge-sets",), "13377524996": ("wedge-sets",), "13422541936": ("wedge-sets",),
    # (2026-11-17, C67: an agency's 단조 on the title, its page silent: note title_word_unproven)
    "13383747280": ("wedge-sets",), "12742304001": ("wedge-sets",),
    # (2026-11-18, an Amazon axis named for another kind: "Shaft Material" over lengths, its look-alikes kept, a
    # Latin "Hand Orientation")
    "13390487313": ("wedge-sets",), "12079165169": ("wedge-sets",), "13164548371": ("wedge-sets",),
    "9703030793": (M,),
    # (2026-11-18, a choice of two loft sets written only in the text: Mirai 10504295292 held choice_in_text_only, the
    # look-alikes kept: one set with a stray second group, bundle groups with options, loft ranges, single lofts;
    # () = held by the transform, placement holds it with the transform's code)
    "10504295292": (), "10482586862": ("wedge-sets",), "12178280377": ("wedge-sets",),
    "13683785691": (), "13278647591": ("wedge-sets",), "11006400319": ("wedge-sets",),
    # (2026-11-18, the owner's spec row: the golfup ZESTAIM Ponytail template's 성별 남성용 on every listing, LABOUM
    # 12748958315 a women's build by its photos, 12748958200 left as the seller wrote it; a 성별 남성용 row against a
    # 여성 title, unresolved without an owner entry: UNRESOLVED)
    "12748958315": ("wedge-sets",), "12748958200": ("wedge-sets",), "12497168529": (),
    # 50002784 chippers (2026-11-18, the chipper review: rakuraku00's 브랜드 / 제조사 "brand", 치퍼 as a brand row and
    # in the title, a notice's 962 g out of the row's band, a free glove's sizes as the only axis)
    "9991649397": ("chippers",), "10179980640": ("chippers",), "11158899277": ("chippers",),
    "7004743758": ("chippers",), "10421264752": ("chippers",),
    # the chipper brands (2026-11-18): the shop 수수's own "수수협력사 co." as the 브랜드 / 제조사 rows (a Ben Sayers M5)
    "13800679830": ("chippers",),
    # the chipper bands (2026-11-18): rockible's Amazon package 13.77 x 5.9 x 2.75 in / 0.3 lb, MYKUJA's 330 g head
    "13261416672": ("chippers",), "13551983071": ("chippers",),
    # the two-brand scan (2026-11-19): titles the model wrote under an older brand ("Pongdang Swim", "PING" from 핑크)
    "13510579139": (J,), "13848307900": (J,),
    # the seller-vendor review (2026-11-19): 골드벙커, a store, as the maker of an Inparo set
    "13826709716": (J,),
    # apparel, the size_unmapped reviews (2026-11-24 / 2026-11-25, the owner: regression fixtures of the size rules;
    # scripts/SIZES.md "How to use"): one or two products per rule, and products that must stay held
    "5964063532": (KNITS,), "4260789645": (TOPS_W,), "13483086996": (WIND,), "7191019224": (PANTS,),
    "9918112671": (PANTS,), "12487907002": (WIND,), "13004790971": (KNITS,), "10940191023": (KNITS,),
    "7864006253": (PANTS,), "10968014964": (TOPS_W,), "13762280030": (TOPS_M,), "5815131892": (PANTS,),
    "7266270685": (TOPS_M, TOPS_W), "5691897960": ("rainwear-midlayers",), "7965635614": ("womens-skirts-culottes",),
    "9317474764": (TOPS_W,), "11493370731": (PANTS,), "9998916822": (TOPS_M,), "5489884876": (PANTS,),
    "12370291326": (PANTS,),
    # the two reviews and the owner's yes answers (2026-11-25): two cm spellings / two models on one waist, a half
    # waist range, "약80", 4XL, the cooling drop, a mixed product per gender, the owner's adidas Asian letters
    "11017948766": (PANTS,), "10076109143": (PANTS,), "5282622633": ("womens-skirts-culottes",),
    "5460564989": ("rainwear-midlayers",), "11859489664": ("rainwear-midlayers",), "9435597606": (TOPS_W,),
    "6485458095": (TOPS_M, TOPS_W), "13740514016": (TOPS_M,), "5176506757": (TOPS_M,),
    "754260851": (), "4509557063": (), "10332996284": (),
    # the owner's answers on five held products (2026-11-25, fixtures/owner/variants_by_owner.json "sizes")
    "9069946345": (PANTS,), "11814351207": (WIND,), "13660201494": (TOPS_W,), "12994831966": (TOPS_W,),
    "7496732129": (PANTS,),
    # rainwear's package kind (2026-11-25, the owner: a seller's search keyword 레인슈트 / 세트 is no suit)
    "9595746260": ("rainwear-midlayers",), "10603405721": ("rainwear-midlayers",),
    "13415919469": ("rainwear-midlayers",), "10608961987": ("rainwear-midlayers",),
    "11428436186": ("rainwear-midlayers",), "8785829126": ("rainwear-midlayers",),
    "12182231084": ("rainwear-midlayers",),
    # rainwear's sizes (2026-11-25, the owner: "Все рекомендации"): Japanese O / XO and SS, the jamo dash ㅡ (5706906040
    # not golf, the store review's), a gender, colour and size in one value; 6672050974 held (one chest every size)
    "11859686166": ("rainwear-midlayers",), "11534592689": ("rainwear-midlayers",),
    "12166562599": ("rainwear-midlayers",), "11616404746": ("rainwear-midlayers",),
    "5706906040": ("rainwear-midlayers",), "6672050974": (), "505840359": ("rainwear-midlayers",),
    # the power screen (2026-11-28, power.py): Amazon's "배터리 포함 | 아니요", PGM's bag named 레이저, the pump (held
    # not_wedge_set, as before)
    "9892559800": (M,), "6502624011": ("lightweight-stand-bags",), "13548176584": (),
    # multi-packs sold as listed (2026-11-28): Heal Creek's [1+1] travel covers, 김영주골프's 1+1 pants
    "11146858238": ("travel-covers",), "13094035472": (PANTS,),
    # Golf Duffel Bags with Shoe Compartments (50002790, 2026-11-29): Titleist's stated body (own_box), a title
    # written into the 브랜드 row (the importer's brand from 원산지)
    "6478853378": ("boston-shoe-compartment-bags",), "6575572420": ("boston-shoe-compartment-bags",),
    # Laser Rangefinders (50002814, 2026-11-29): a CR2 laser taken out (Twohim TB-01), a built-in battery (R2G)
    "5015011468": ("laser-rangefinders",), "9834121913": ("laser-rangefinders",),
    "9984706070": ("laser-rangefinders",), "13199738963": ("laser-rangefinders",),
    # the pilot of 30 (2026-11-30): the battery only in the images' OCR (Tour V7 SHIFT CR2, SL MINI's USB-C cell), a
    # '(+0)' price hint and a model-code axis (Dormie T200), review cuts (Coolshot Pro 2's battery, MATE X's gift)
    "8468274357": ("laser-rangefinders",), "13278770181": ("laser-rangefinders",),
    "11863876681": ("laser-rangefinders",), "8702320235": ("laser-rangefinders",),
    "13636083289": ("laser-rangefinders",),
    # the review of job fairwardgolf-50002814-20261130T102942Z (2026-11-30): its findings' products, placed as the
    # rules of today place them; () where the transform still holds it (battery_unknown: two cases sold alone, the
    # SINCON SRF-1000); the battery read from the images or the LM800's Power row (8425170916, 10849485365,
    # 13650985373, 12529198305, 10470206426, 4977429739, 13098555543) and the shopping-bag random word that is no
    # random design (13076632750) now let them through
    "13086232982": ("laser-rangefinders",), "4975293319": ("laser-rangefinders",),
    "5449895381": ("laser-rangefinders",), "5941843503": (), "5697589841": (),
    "13869072690": ("laser-rangefinders",), "5535728774": ("laser-rangefinders",),
    "7858513645": ("laser-rangefinders",), "5643181343": ("laser-rangefinders",),
    "5826453998": ("laser-rangefinders",), "8425170916": ("laser-rangefinders",),
    "10849485365": ("laser-rangefinders",), "13650985373": ("laser-rangefinders",),
    "12529198305": ("laser-rangefinders",), "10470206426": ("laser-rangefinders",),
    "4977429739": ("laser-rangefinders",), "13098555543": ("laser-rangefinders",), "10861906460": (),
    "10164278170": ("laser-rangefinders",), "13076632750": ("laser-rangefinders",),
    "13094821390": ("laser-rangefinders",),
    # the variants' fixtures of the same review, each with a gift-wrapping axis dropped: Laser FIT 2 (13095895709) and
    # a PXG Boston bag (11327161910, 50002790)
    "13095895709": ("laser-rangefinders",), "11327161910": ("boston-shoe-compartment-bags",),
    "11498808771": ("laser-rangefinders",), "6202633616": ("laser-rangefinders",),
    "8262396351": ("laser-rangefinders",), "7085629829": ("laser-rangefinders",),
    "7851370145": ("laser-rangefinders",), "7073215624": ("laser-rangefinders",),
    "11785036199": ("laser-rangefinders",), "10296004705": ("laser-rangefinders",),
    "7214192075": ("laser-rangefinders",), "12057643689": ("laser-rangefinders",),
    "11803151529": ("laser-rangefinders",), "13430456197": ("laser-rangefinders",),
    "12291358609": ("laser-rangefinders",), "13720124429": ("laser-rangefinders",),
    "11206677153": ("laser-rangefinders",),
    # the brand guard's fixtures (2026-11-30, brand_fallback.contradicted_lead): WOOAH junior set and FINCHLEY wedges
    "11723634037": ("junior-clubs-sets",), "13830310368": (),
    # 50002819 character head covers, the pilot of 5 (2026-12-02): the Starbucks cover held (character_license_unknown)
    "13268697570": ("character-headcovers",), "13273705428": ("character-headcovers",),
    "8505137539": ("character-headcovers",), "10272402198": ("character-headcovers",), "13703999627": (),
    # 2026-12-02, the pilot of 30's review: Ted held, the rest the section (park golf is the screen's, not placement's)
    "2828696703": (), "6550551504": ("character-headcovers",), "13675255720": ("character-headcovers",),
    "5892317060": ("character-headcovers",), "6242738961": ("character-headcovers",),
    "12484125096": ("character-headcovers",), "11034385408": ("character-headcovers",),
    "11751741734": ("character-headcovers",),
    # 2026-12-03, the pilot of 100's review: the plush box, an iron set by 헤드, a counted set, HANSA, Daphne's, 차이나
    "13807921358": ("character-headcovers",), "9091200933": ("character-headcovers",),
    "5241231919": ("character-headcovers",), "11444263431": ("character-headcovers",),
    "13872519021": ("character-headcovers",), "10154007662": ("character-headcovers",),
}
APPAREL = {KNITS, TOPS_W, TOPS_M, WIND, PANTS, "rainwear-midlayers", "womens-skirts-culottes"}
BAGS = {"lightweight-stand-bags", "travel-covers", "boston-shoe-compartment-bags"}   # the first bag fixture (6502624011,
#                                                                              2026-11-28); Boston bags 2026-11-29
UNRESOLVED = {"12497168529": "gender conflict"}           # ready, placement holds it: the reason
SPLIT = {"13369469193": ("unisex", {M: 3, W: 3}),        # 성별 남녀공용: each section every variant
         "7583123963": ("mixed", {M: 6, W: 3}),          # variants of both genders: each section its own
         "9868413561": ("mixed", {M: 1, W: 1}),
         "7266270685": ("mixed", {TOPS_M: 6, TOPS_W: 6}),    # sized per gender (2026-11-25)
         "6485458095": ("mixed", {TOPS_M: 8, TOPS_W: 6})}


OWNER_DROPS, OWNER_SIZES = read_owner_variants(os.path.join(FX, "owner", "variants_by_owner.json"))


def prepared(name):
    """The fixture prepared as run_transform does: its sidecar and the owner's entry (fixtures/owner, 2026-11-25)."""
    with open(os.path.join(FX, "collected", name + ".json"), encoding="utf-8") as f:
        line = json.load(f)
    sidecar = os.path.join(FX, "description_images", name + ".json")
    images = json.load(open(sidecar, encoding="utf-8")) if os.path.isfile(sidecar) else None
    return prepare(line, rules_for("fairwardgolf"), "50002788-fixtures", 1, images, OWNER_DROPS.get(line["key"]),
                   OWNER_SIZES.get(line["key"]))


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_fixture_sets_go_to_their_sections(name):
    got = PL.place(prepared(name), PROFILE)
    if name in UNRESOLVED:
        assert got["status"] == "unresolved" and got["leaves"] == [] and got["reason"] == UNRESOLVED[name]
        return
    if not EXPECTED[name]:                                 # held by the transform: nothing to place
        assert got["status"] == "held" and got["leaves"] == [] \
            and got["reason"] == ",".join(dict.fromkeys(h["code"] for h in prepared(name)["held"]))
        return
    assert got["status"] == "placed" and tuple(sorted(x["leaf"] for x in got["leaves"])) == EXPECTED[name]
    if name in SPLIT:
        value, counts = SPLIT[name]
        assert got["value"] == value and {x["leaf"]: len(x["fit_skus"]) for x in got["leaves"]} == counts
    assert got["tags"] == list(dict.fromkeys(t for x in got["leaves"] for t in x["tags"]))   # one product, all tags
    for leaf in got["leaves"]:
        parent = "apparel" if leaf["leaf"] in APPAREL else "bags" if leaf["leaf"] in BAGS \
            else "accessories" if leaf["leaf"] in ("laser-rangefinders", "character-headcovers") else "clubs"
        assert leaf["tags"] == [f"fairwardgolf:leaf:{leaf['leaf']}", f"fairwardgolf:parent:{parent}", "fairwardgolf:showcase"]


def test_every_fixture_is_listed():
    names = {n[:-5] for n in os.listdir(os.path.join(FX, "collected")) if n.endswith(".json")}
    assert names == set(EXPECTED)


# ---- the rules, case by case --------------------------------------------------------------------------------

def gender(variants=(), rows=(), title=None, query=None):
    return A.decide(A.GENDER, [(f"s{i}", list(v)) for i, v in enumerate(variants)],
                    [{"label": label, "value": value} for label, value in rows], title, query)


@pytest.mark.parametrize("variants, rows, title, value", [
    ((), [("성별", "남성용")], "골프 풀세트", "mens"),                                   # the row
    ((), [("성별", "여성용")], None, "womens"),
    ((), [("성별", "남녀공용")], None, "unisex"),                                     # not also 남녀 -> both twice
    ((), [], "젝시오13 여성 풀세트", "womens"),                                       # no row: the title
    ((), [], "LADIES Golf Set", "womens"),
    ((), [], "MEN'S complete set", "mens"),
    ((), [], "WOMENS set", "womens"),                                               # MEN inside WOMENS is not men
    ((), [], "남녀 공용 입문 세트", "unisex"),
    ((), [], "골프 풀세트 10.5도 R", "unknown"),                                      # a flex, a loft: no gender
    ((), [("성별", "남성용")], "여성 풀세트", "conflict"),                             # the row and the title disagree
    ((["남성용-경량스틸"], ["남성용-그라파이트"], ["여성용-그라파이트"]), [("성별", "남성용")],
     "초중급 남성 골프채 풀세트", "mixed"),                                           # 13425122164: a women's variant
    ((["여성 L"], ["여성 A"]), [("성별", "남성용")], None, "conflict"),                # every variant the opposite
    ((["10.5 R"], ["9.5 S"]), [("성별", "남성용")], None, "mens"),                     # unmarked: the product's value
])
def test_gender_rules(variants, rows, title, value):
    assert gender(variants, rows, title)["value"] == value


def test_unmarked_variants_beside_marked_ones_are_the_other_gender():
    """8514409092: 성별 남녀공용, "뉴GR-V 백포함 (여성용)" beside "뉴GR-V 백포함": the plain one is the men's set."""
    got = gender([["뉴GR-V 백포함"], ["뉴GR-V 백포함 (여성용)"]], [("성별", "남녀공용")])
    assert got["value"] == "mixed" and got["variants"] == {"s0": "mens", "s1": "womens"}


def test_the_listing_query_flags_only():
    got = gender((), [("성별", "여성용")], None, query="남성 골프채 풀세트")
    assert got["value"] == "womens" and got["flags"] == ["listing_disagrees"]          # evidence, not a veto
    assert gender((), [], None, query="남성 골프채 풀세트")["value"] == "unknown"      # never decides


# ---- placement ----------------------------------------------------------------------------------------------

def product(value, variants=None, status="ready", category="50002788"):
    skus = list(variants or {"s1": None})
    return {"key": "fairwardgolf:naver:1:1", "status": status, "held": [{"code": "no_images"}] if status != "ready" else [],
            "source": {"category_id": category},
            "product": {"variants": [{"sku": s} for s in skus],
                        "attributes": {"gender": {"value": value, "variants": {k: v for k, v in (variants or {}).items()
                                                                               if v}, "evidence": [], "flags": []}}}}


def test_unknown_or_conflict_is_held_for_the_owner():
    for value in ("unknown", "conflict"):
        got = PL.place(product(value), PROFILE)
        assert got["status"] == "unresolved" and got["leaves"] == [] and got["reason"] == f"gender {value}"


def test_a_profile_fallback_section_instead_of_hold():
    cat = CategoryPlacement(parent="clubs", split_by="gender", unresolved=M,
                            leaves={"mens": Leaf(M, "Men"), "womens": Leaf(W, "Women")})
    profile = PlacementProfile(StoreId.FAIRWARDGOLF, {"50002788": cat})
    got = PL.place(product("unknown"), profile)
    assert got["status"] == "placed" and [x["leaf"] for x in got["leaves"]] == [M]


def test_held_products_and_unknown_categories_are_not_placed():
    assert PL.place(product("mens", status="held"), PROFILE)["status"] == "held"
    assert PL.place(product("mens", category="50000001"), PROFILE)["status"] == "no_profile"


def test_a_category_without_a_split_has_one_section():
    profile = PlacementProfile(StoreId.FAIRWARDGOLF, {"50002810": CategoryPlacement(
        parent="putting", leaves={None: Leaf("putting-mats", "Putting Mats")})})
    got = PL.place(product("unknown", category="50002810"), profile)
    assert got["status"] == "placed" and [x["leaf"] for x in got["leaves"]] == ["putting-mats"]
    assert got["product_type"] == "Putting Mats" and got["start_variants"] == {}


def test_mixed_sets_one_product_with_a_start_variant_per_collection():
    """GVTOUR 8514409092 in the harvester (2026-09-26): one Shopify product in both collections; from the men's one
    the men's variant opens, from the women's the women's; no variant is removed from the card."""
    got = PL.place(product("mixed", {"a": "mens", "b": "womens", "c": "unisex"}), PROFILE)
    assert {x["leaf"]: x["fit_skus"] for x in got["leaves"]} == {M: ["a", "c"], W: ["b", "c"]}
    assert got["start_variants"] == {M: "a", W: "b"}
    assert got["tags"] == [f"fairwardgolf:leaf:{M}", "fairwardgolf:parent:clubs", "fairwardgolf:showcase",
                           f"fairwardgolf:leaf:{W}"]


def test_unisex_is_one_product_in_both_collections_without_hints():
    got = PL.place(product("unisex", {"a": None, "b": None}), PROFILE)
    assert sorted(x["leaf"] for x in got["leaves"]) == [M, W] and got["start_variants"] == {}
    assert {f"fairwardgolf:leaf:{M}", f"fairwardgolf:leaf:{W}"} <= set(got["tags"])


def test_unknown_is_not_unisex():
    assert PL.place(product("unknown", {"a": None}), PROFILE)["leaves"] == []


def test_gvtour_46_mens_23_womens_in_one_product():
    """8514409092 GVTOUR (성별 남녀공용, "(여성용)" on a third of 69 tuples): 46 men's and 23 women's variants, as the
    harvester's live acceptance pinned them (2026-09-26); each collection opens its first own variant."""
    from test_transform import prep
    p = prep("8514409092")
    got = PL.place(p, PROFILE)
    fit = {x["leaf"]: x["fit_skus"] for x in got["leaves"]}
    assert (len(fit[M]), len(fit[W])) == (46, 23) and not set(fit[M]) & set(fit[W])
    skus = [v["sku"] for v in p["product"]["variants"]]
    assert got["start_variants"] == {M: fit[M][0], W: fit[W][0]} and skus.index(fit[M][0]) < skus.index(fit[W][0])
    women = next(v for v in p["product"]["variants"] if v["sku"] == fit[W][0])
    assert any("여성용" in o for o in women["options_ko"])


def test_a_gendered_title_beats_a_unisex_row():
    # 2026-11-09 pilot: "PGM 여성골프채풀세트" with 성별 남녀공용 went to the men's section too
    out = A.decide(A.ATTRIBUTES["gender"], [("s1", ["9P 스틸"])], [{"label": "성별", "value": "남녀공용"}],
                   "PGM 여성골프채풀세트", "여성 골프채 풀세트")
    assert out["value"] == "womens"
    both = A.decide(A.ATTRIBUTES["gender"], [("s1", ["9P"])], [{"label": "성별", "value": "남녀공용"}], "PGM 풀세트")
    assert both["value"] == "unisex"
    # 2026-11-22: (MAN), 맨즈, 멘즈 are men's words ("(MAN) 비스코스 캐시 라운드니트", 2SOM, row 남녀공용)
    man = A.decide(A.ATTRIBUTES["gender"], [("s1", ["M"])], [{"label": "성별", "value": "남녀공용"}],
                   "(MAN) 비스코스 캐시 라운드니트")
    assert man["value"] == "mens"
    assert A.values_in(A.ATTRIBUTES["gender"], "골프 맨즈 니트") == ["mens"]
    assert A.values_in(A.ATTRIBUTES["gender"], "MANSINGWEAR HUMAN 니트") == []
    # 2026-11-26: (남) / (여) before a colour (Hello Birdie 9081244742 "(남)보아_골프화 화이트")
    assert A.values_in(A.ATTRIBUTES["gender"], "(남)보아_골프화 화이트") == ["mens"]
    assert A.values_in(A.ATTRIBUTES["gender"], "(여)보아_골프화 핑크") == ["womens"]


def test_a_unisex_title_beats_a_one_gender_row_where_the_caller_asks():
    # the stand-bag 100 review, 2026-11-27: PGM 10714810361 "... 남성 여성", Renoma 10936503751 "... 남여공용", 성별 여성용
    g, row = A.ATTRIBUTES["gender"], [{"label": "성별", "value": "여성용"}]
    for title in ("PGM 14구 경량 스탠드백 골프백 캐디백 방수 남성 여성", "레노마골프 경량 자수 스탠드 골프백 남여공용 DM1821"):
        assert A.decide(g, [("s1", ["블랙"])], row, title, title_unisex_over_row=True)["value"] == "unisex"
        assert A.decide(g, [("s1", ["블랙"])], row, title)["value"] == "womens"          # off: the row, as before
        assert A.extract([], row, title, title_unisex_over_row=True)["gender"]["value"] == "unisex"
    assert A.decide(g, [], row, "경량 스탠드백 남성", title_unisex_over_row=True)["value"] == "conflict"   # one gender


def test_junior_clubs_go_to_their_one_section_whatever_the_gender():
    """50002787 (the owner, 2026-11-11): single clubs and sets in Junior Golf Clubs & Sets, the store's collection
    fairwardgolf-junior-clubs-sets (tag rule fairwardgolf:leaf:junior-clubs-sets, read 2026-11-11)."""
    for value in ("unknown", "mens", "womens"):
        got = PL.place(product(value, category="50002787"), PROFILE)
        assert got["status"] == "placed" and got["product_type"] == "Junior Golf Clubs & Sets"
        assert got["tags"] == ["fairwardgolf:leaf:junior-clubs-sets", "fairwardgolf:parent:clubs",
                               "fairwardgolf:showcase"]


def test_wedge_sets_go_to_one_section_whatever_the_gender():
    """50002783 (the owner, 2026-11-15): wedge sets, one collection fairwardgolf-wedge-sets (tag rule
    fairwardgolf:leaf:wedge-sets, read 2026-11-15), no gender split."""
    for value in ("womens", "mens", "unisex", "unknown"):
        got = PL.place(product(value, category="50002783"), PROFILE)
        assert got["status"] == "placed" and got["product_type"] == "Wedge Sets"
        assert got["tags"] == ["fairwardgolf:leaf:wedge-sets", "fairwardgolf:parent:clubs", "fairwardgolf:showcase"]


def test_chippers_go_to_one_section_whatever_the_gender():
    """50002784 (the owner, 2026-11-18): chippers, the store's collection fairwardgolf-chippers (tag rule
    fairwardgolf:leaf:chippers, existing and empty that day), no split."""
    for value in ("womens", "mens", "unisex", "unknown"):
        got = PL.place(product(value, category="50002784"), PROFILE)
        assert got["status"] == "placed" and got["product_type"] == "Chippers"
        assert got["tags"] == ["fairwardgolf:leaf:chippers", "fairwardgolf:parent:clubs", "fairwardgolf:showcase"]


def test_iron_sets_go_to_the_womens_section_and_a_mens_or_unknown_set_is_held():
    """50002670 (the owner, 2026-11-14): women's iron sets only, the store's collection fairwardgolf-womens-iron-sets
    (tag rule fairwardgolf:leaf:womens-iron-sets, read 2026-11-14); unisex and mixed go there too."""
    for value in ("womens", "unisex"):
        got = PL.place(product(value, category="50002670"), PROFILE)
        assert got["status"] == "placed" and got["product_type"] == "Women’s Iron Sets"
        assert got["tags"] == ["fairwardgolf:leaf:womens-iron-sets", "fairwardgolf:parent:clubs",
                               "fairwardgolf:showcase"]
    mixed = PL.place(product("mixed", {"s1": "mens", "s2": "womens"}, category="50002670"), PROFILE)
    assert mixed["status"] == "placed" and mixed["leaves"][0]["fit_skus"] == ["s2"]
    for value in ("mens", "unknown", "conflict"):
        assert PL.place(product(value, category="50002670"), PROFILE)["status"] == "unresolved"


def test_knit_cardigans_go_to_the_womens_section_under_apparel_and_a_mens_or_unknown_knit_is_held():
    """50002797 (the owner, 2026-11-19): women's golf knit cardigans, the store's collection
    fairwardgolf-womens-knit-cardigans (tag rule), parent apparel; unisex and mixed go there, as 50002670."""
    for value in ("womens", "unisex"):
        got = PL.place(product(value, category="50002797"), PROFILE)
        assert got["status"] == "placed" and got["product_type"] == "Women’s Golf Cardigans"
        assert got["tags"] == ["fairwardgolf:leaf:womens-knit-cardigans", "fairwardgolf:parent:apparel",
                               "fairwardgolf:showcase"]
    mixed = PL.place(product("mixed", {"s1": "mens", "s2": "womens"}, category="50002797"), PROFILE)
    assert mixed["status"] == "placed" and {x["leaf"]: x["fit_skus"] for x in mixed["leaves"]} == {
        "womens-knit-cardigans": ["s2"], "mens-fall-long-sleeve-tops": ["s1"]}
    men = PL.place(product("mens", category="50002797"), PROFILE)    # the men's knits: men's tops (2026-11-22)
    assert men["status"] == "placed" and men["product_type"] == "Men’s Long-Sleeve Golf Tops"
    for value in ("unknown", "conflict"):
        assert PL.place(product(value, category="50002797"), PROFILE)["status"] == "unresolved"


def test_windbreakers_go_to_the_womens_section_under_apparel_and_a_mens_or_unknown_one_is_held():
    """50002798 (the owner, 2026-11-20): women's golf windbreakers, the store's collection
    fairwardgolf-womens-windbreakers (tag rule fairwardgolf:leaf:womens-windbreakers), parent apparel; as the knits."""
    for value in ("womens", "unisex"):
        got = PL.place(product(value, category="50002798"), PROFILE)
        assert got["status"] == "placed" and got["product_type"] == "Women’s Windbreakers"
        assert got["tags"] == ["fairwardgolf:leaf:womens-windbreakers", "fairwardgolf:parent:apparel",
                               "fairwardgolf:showcase"]
    for value in ("mens", "unknown", "conflict"):
        assert PL.place(product(value, category="50002798"), PROFILE)["status"] == "unresolved"
    for value in ("womens", "unisex"):                                     # 재킷 (2026-11-21): the same section
        assert PL.place(product(value, category="50002799"), PROFILE)["product_type"] == "Women’s Windbreakers"
    assert PL.place(product("mens", category="50002799"), PROFILE)["status"] == "unresolved"


def test_long_sleeve_tops_go_to_their_womens_section_under_apparel():
    """50002796 (the owner, 2026-11-21): the store's collection fairwardgolf-womens-fall-long-sleeve-tops."""
    for value in ("womens",):
        got = PL.place(product(value, category="50002796"), PROFILE)
        assert got["status"] == "placed" and got["product_type"] == "Women’s Long-Sleeve Golf Tops"
        assert got["tags"][:2] == ["fairwardgolf:leaf:womens-fall-long-sleeve-tops", "fairwardgolf:parent:apparel"]
    men = PL.place(product("mens", category="50002796"), PROFILE)            # the men's section (2026-11-21)
    assert men["status"] == "placed" and men["product_type"] == "Men’s Long-Sleeve Golf Tops"
    assert men["tags"][:2] == ["fairwardgolf:leaf:mens-fall-long-sleeve-tops", "fairwardgolf:parent:apparel"]
    uni = PL.place(product("unisex", category="50002796"), PROFILE)   # unisex: the women's only (stated_only, 11-22)
    assert {x["leaf"] for x in uni["leaves"]} == {"womens-fall-long-sleeve-tops"}


# ---- chouxcandles (B5 + A3, 2026-12-06): the candle's kind decides its form section, the taxonomy tab's section is
# added (christmas, gifts) or decides a kind nothing names

def candle(kind=None, section=None):
    attrs = {"kind": {"value": kind, "variants": {}, "evidence": [], "flags": []}} if kind else {}
    source = {"category_id": "50003353", **({"section": section} if section else {})}
    return {"status": "ready", "key": "cc:naver:1:2", "source": source,
            "product": {"variants": [{"sku": "a"}, {"sku": "b"}], "attributes": attrs}}


@pytest.mark.parametrize("kind, section, leaves, product_type", [
    ("container", None, ["jar-candles"], "Jar Candles"),
    ("container", "christmas", ["jar-candles", "christmas"], "Jar Candles"),
    ("taper", None, ["pillar-taper-candles"], "Tapers, Pillars & Tealights"),
    ("pillar", "gifts", ["pillar-taper-candles", "gifts"], "Tapers, Pillars & Tealights"),
    ("mini", "christmas", ["sculptural-candles", "christmas"], "Sculptural Candles"),   # mini figures (the probe)
    # 2026-12-11 (the owner): a set whose pieces no kind names is in Sculptural Candles too (pieces_of)
    ("seller_set", "gifts", ["gifts", "sculptural-candles"], "Gifts"),
    ("seller_set", "christmas", ["gifts", "sculptural-candles", "christmas"], "Gifts"),
    ("taper", "sculptural-candles", ["pillar-taper-candles"], "Tapers, Pillars & Tealights"),   # the kind decides
    ("container", "jar-candles", ["jar-candles"], "Jar Candles"),
    ("small_jar", None, ["jar-candles"], "Jar Candles"),              # 2026-12-08: a small jar or tin
    # 2026-12-08: collected for Jar Candles, a jar there too (a seller's 2-jar gift set: Gifts and Jar)
    ("seller_set", "jar-candles", ["gifts", "jar-candles"], "Gifts"),
    ("mini", "jar-candles", ["sculptural-candles", "jar-candles"], "Sculptural Candles"),
    (None, "jar-candles", ["jar-candles"], "Jar Candles"),           # no kind word: the form section it came from
    (None, "christmas", ["sculptural-candles", "christmas"], "Sculptural Candles"),   # a figure, the fallback
    (None, None, ["sculptural-candles"], "Sculptural Candles"),
    # 2026-12-11: Gifts is a theme, never a form for an unknown kind (the Gifts pilot of 5 went to Gifts alone)
    (None, "gifts", ["sculptural-candles", "gifts"], "Sculptural Candles"),
    ("mini", "gifts", ["sculptural-candles", "gifts"], "Sculptural Candles"),
    # 2026-12-12, Tapers, Pillars & Tealights: a tealight and a votive the tapers' kinds; collected for the section, a
    # candle no kind names is there, one of another kind only in its own (the pilot of 30: a glass "필라" a jar)
    ("tealight", None, ["pillar-taper-candles"], "Tapers, Pillars & Tealights"),
    ("votive", "christmas", ["pillar-taper-candles", "christmas"], "Tapers, Pillars & Tealights"),
    (None, "pillar-taper-candles", ["pillar-taper-candles"], "Tapers, Pillars & Tealights"),
    ("mini", "pillar-taper-candles", ["sculptural-candles"], "Sculptural Candles"),
    ("container", "pillar-taper-candles", ["jar-candles"], "Jar Candles"),
    ("seller_set", "pillar-taper-candles", ["gifts", "pillar-taper-candles"], "Gifts"),
])
def test_candles_go_to_their_kinds_section_and_the_tabs_theme(kind, section, leaves, product_type):
    got = PL.place(candle(kind, section), profile_for("chouxcandles"))
    assert got["status"] == "placed"
    assert [x["leaf"] for x in got["leaves"]] == leaves and got["product_type"] == product_type
    assert got["tags"] == [*(f"chouxcandles:leaf:{leaves[0]}", "chouxcandles:showcase"),
                           *(f"chouxcandles:leaf:{x}" for x in leaves[1:])]   # v3: no parent tag
    assert got["start_variants"] == {}                                        # every section shows the whole card


def a_set(pieces, section=None):
    got = candle("seller_set", section)
    if pieces:
        got["product"]["attributes"]["kind"]["pieces"] = pieces
    return got


@pytest.mark.parametrize("pieces, section, leaves", [
    # 2026-12-11 (the owner): a seller's set is in Gifts and in its pieces' form section, Gifts its product type
    ("container", "gifts", ["gifts", "jar-candles"]),                    # PRESH 3P 7738242337
    ("container", "christmas", ["gifts", "jar-candles", "christmas"]),   # 산타+틴케이스 9406377041
    ("small_jar", None, ["gifts", "jar-candles"]),
    ("taper", "christmas", ["gifts", "pillar-taper-candles", "christmas"]),   # 촛대 + 테이퍼 12699755492
    ("pillar", None, ["gifts", "pillar-taper-candles"]),
    ("mini", "christmas", ["gifts", "sculptural-candles", "christmas"]),       # 미니 눈사람&트리 12684638724
    (None, "gifts", ["gifts", "sculptural-candles"]),                    # Honey Flamingo 알파벳 11812002200
    (None, "christmas", ["gifts", "sculptural-candles", "christmas"]),
    (None, "sculptural-candles", ["gifts", "sculptural-candles"]),       # Raon Mood 6708429357
    (None, "jar-candles", ["gifts", "jar-candles"]),                     # collected for Jar Candles: a jar there
    ("container", "sculptural-candles", ["gifts", "jar-candles"]),       # the pieces decide, as a value does
])
def test_a_sellers_set_also_goes_to_its_pieces_section(pieces, section, leaves):
    got = PL.place(a_set(pieces, section), profile_for("chouxcandles"))
    assert got["status"] == "placed" and got["product_type"] == "Gifts"
    assert [x["leaf"] for x in got["leaves"]] == leaves and got["start_variants"] == {}


def test_pieces_reach_a_section_only_for_the_profiles_values():
    """pieces_of is the profile's: only chouxcandles 50003353 names seller_set; a profile without it, or a value not
    in it, is placed as before; unknown pieces with unresolved "hold" add nothing."""
    assert profile_for("chouxcandles").category("50003353").pieces_of == ("seller_set",)
    assert not any(c.pieces_of for c in profile_for("fairwardgolf").categories.values())
    leaves = {"seller_set": Leaf("set", "Set"), "container": Leaf("jar", "Jar")}
    plain = PlacementProfile(StoreId.CHOUXCANDLES, categories={"50003353": CategoryPlacement(
        parent="p", split_by="kind", leaves=leaves)})
    assert [x["leaf"] for x in PL.place(a_set("container"), plain)["leaves"]] == ["set"]
    held = PlacementProfile(StoreId.CHOUXCANDLES, categories={"50003353": CategoryPlacement(
        parent="p", split_by="kind", leaves=leaves, pieces_of=("seller_set",))})
    assert [x["leaf"] for x in PL.place(a_set("container"), held)["leaves"]] == ["set", "jar"]
    assert [x["leaf"] for x in PL.place(a_set(None), held)["leaves"]] == ["set"]
    assert [x["leaf"] for x in PL.place(a_set("seller_set"), held)["leaves"]] == ["set"]


def test_a_candle_no_kind_names_is_placed_with_its_reason():
    assert PL.place(candle(None, "jar-candles"), profile_for("chouxcandles"))["reason"] == \
        "kind unknown: the source section jar-candles"
    assert PL.place(candle(None, "christmas"), profile_for("chouxcandles"))["reason"] == "fallback: unknown"
    assert PL.place(candle(None, "gifts"), profile_for("chouxcandles"))["reason"] == "fallback: unknown"


def test_a_theme_only_section_never_decides_an_unknown_value_a_form_one_does():
    """2026-12-11: gifts and jar-candles are both `leaves` and `source_leaves`; gifts is theme_only (a seller's set
    reaches it), so a candle of unknown kind collected for it falls to unresolved and gets the theme; jar-candles,
    a form, decides."""
    cat = profile_for("chouxcandles").category("50003353")
    assert cat.theme_only == ("gifts",) and {"gifts", "jar-candles"} <= set(cat.source_leaves)
    assert all(h in {x.handle for x in cat.leaves.values()} and h in cat.source_leaves for h in cat.theme_only)
    theme, form = Leaf("theme", "Theme"), Leaf("form", "Form")
    profile = PlacementProfile(StoreId.CHOUXCANDLES, categories={"50003353": CategoryPlacement(
        parent="p", split_by="kind", unresolved="rest",
        leaves={"seller_set": theme, "container": form, "mini": Leaf("rest", "Rest")},
        source_leaves={"theme": theme, "form": form}, theme_only=("theme",))})
    assert [x["leaf"] for x in PL.place(candle(None, "theme"), profile)["leaves"]] == ["rest", "theme"]
    assert [x["leaf"] for x in PL.place(candle(None, "form"), profile)["leaves"]] == ["form"]
    assert [x["leaf"] for x in PL.place(candle("seller_set", "theme"), profile)["leaves"]] == ["theme"]


def test_a_section_of_the_tab_is_added_in_a_category_without_a_split():
    theme = Leaf("theme", "Theme")
    profile = PlacementProfile(StoreId.CHOUXCANDLES, categories={"50003353": CategoryPlacement(
        parent="p", leaves={None: Leaf("all", "All")}, source_leaves={"theme": theme})})
    got = PL.place(candle(None, "theme"), profile)
    assert [x["leaf"] for x in got["leaves"]] == ["all", "theme"]
    assert [x["leaf"] for x in PL.place(candle(None, "other"), profile)["leaves"]] == ["all"]


def test_the_kind_attribute_is_never_stated_by_words():
    assert "kind" not in A.extract([("a", ["유리 컨테이너"])], [{"label": "형태", "value": "컨테이너형"}], "글라스 캔들")


def test_a_product_the_owner_keeps_off_the_store_is_held(tmp_path):
    """The owner, 2026-12-07: two Choux pilot products that are no Christmas candles (a July birthstone candle, a
    plain mini drip candle) are never published: held_by_owner.json -> placement held, publish's gate."""
    shop = tmp_path / "chouxcandles"
    (shop / "prepared").mkdir(parents=True)
    kept, off = candle("mini", "christmas"), {**candle("mini", "christmas"), "key": "cc:naver:1:3"}
    (shop / "prepared" / "products.jsonl").write_text("".join(json.dumps(p) + "\n" for p in (kept, off)))
    (shop / "held_by_owner.json").write_text(json.dumps(
        {"entries": {"cc:naver:1:3": {"why": "no Christmas candle", "at": "2026-12-07"}}}))
    got = {x["key"]: x for x in PL.run("chouxcandles", str(tmp_path))["placed"]}
    assert got["cc:naver:1:2"]["status"] == "placed"
    assert got["cc:naver:1:3"]["status"] == "held" and got["cc:naver:1:3"]["tags"] == []
    assert got["cc:naver:1:3"]["reason"] == "held_by_owner: no Christmas candle"
    (shop / "held_by_owner.json").write_text(json.dumps({"entries": {"cc:naver:1:3": {"at": "2026-12-07"}}}))
    with pytest.raises(SystemExit, match="without a why"):
        PL.run("chouxcandles", str(tmp_path))


# ---- Choux Home Scents (A3, 2026-12-11, the owner's yes, PLAN.md Q2): six leaves, one section, no split; the tab's
# Christmas and Gifts added

@pytest.mark.parametrize("leaf", ["50003356", "50000968", "50003357", "50002677", "50002682", "50006997"])
@pytest.mark.parametrize("section, leaves", [
    (None, ["home-scents"]),
    ("home-scents", ["home-scents"]),
    ("christmas", ["home-scents", "christmas"]),
    ("gifts", ["home-scents", "gifts"]),
])
def test_home_scents_go_to_one_section(leaf, section, leaves):
    source = {"category_id": leaf, **({"section": section} if section else {})}
    scent = {"status": "ready", "key": "cc:naver:1:3", "source": source,
             "product": {"variants": [{"sku": "a"}], "attributes": {}}}
    got = PL.place(scent, profile_for("chouxcandles"))
    assert got["status"] == "placed" and got["product_type"] == "Home Scents"
    assert [x["leaf"] for x in got["leaves"]] == leaves
    assert got["tags"][:2] == ["chouxcandles:leaf:home-scents", "chouxcandles:showcase"]


def test_the_home_scent_leaves_agree_everywhere():
    """One list of leaves in five files (no import between them): the price's sets, the placement, the transform
    rules (reviewed: ACTIVE, the owner 2026-12-11 "Делай 3" after the pilots of 5 and 30), the piece's band (PIECE_G)
    and the own-grams guard."""
    import description_measures
    import transform
    from placement_rules import CC_HOME_SCENT_LEAVES
    from shop_pricing import CHOUX_HOME_SCENTS
    leaves = set(CHOUX_HOME_SCENTS)
    assert set(CC_HOME_SCENT_LEAVES) == leaves == set(transform.SCENT_PIECES)
    assert {k for k, band in description_measures.PIECE_G.items() if band == (2, 1500)} == leaves
    rules = rules_for("chouxcandles").categories
    for leaf in leaves:
        r = rules[leaf]
        assert (r.paid_variants, r.paid_addons, r.description_images, r.gift_axis_out, r.no_choice_out,
                r.free_choices, r.maker_brand, r.power_ok, r.reviewed, r.kind_attribute) == \
            (True, False, True, True, True, True, True, (), True, False)


# ---- Choux Candle Accessories (A3, 2026-12-11, the agent's proposal under the owner's "Делай 1"): one leaf, one
# section, no split; the tab's Christmas and Gifts added

@pytest.mark.parametrize("section, leaves", [
    (None, ["candle-accessories"]),
    ("candle-accessories", ["candle-accessories"]),
    ("christmas", ["candle-accessories", "christmas"]),
    ("gifts", ["candle-accessories", "gifts"]),
])
def test_candle_accessories_go_to_one_section(section, leaves):
    source = {"category_id": "50003354", **({"section": section} if section else {})}
    holder = {"status": "ready", "key": "cc:naver:1:4", "source": source,
              "product": {"variants": [{"sku": "a"}], "attributes": {}}}
    got = PL.place(holder, profile_for("chouxcandles"))
    assert got["status"] == "placed" and got["product_type"] == "Candle Accessories"
    assert [x["leaf"] for x in got["leaves"]] == leaves
    assert got["tags"][:2] == ["chouxcandles:leaf:candle-accessories", "chouxcandles:showcase"]


def test_the_candle_accessories_rules_agree():
    """50003354 in the price's sets (the candles' ladders, no floor: the owner 2026-12-11), the piece's band, the
    transform rules (DRAFT first: a new category) and none of the home-scent lists."""
    import description_measures
    import transform
    from placement_rules import CC_HOME_SCENT_LEAVES
    from shop_pricing import set_rule
    assert set_rule("chouxcandles", "50003354").ladders == set_rule("chouxcandles", "50003353").ladders
    assert set_rule("chouxcandles", "50003354").min_goods_share == 0
    assert description_measures.PIECE_G["50003354"] == (5, 3000)
    assert "50003354" not in CC_HOME_SCENT_LEAVES and "50003354" not in transform.SCENT_PIECES
    r = rules_for("chouxcandles").categories["50003354"]
    assert (r.paid_variants, r.paid_addons, r.description_images, r.gift_axis_out, r.no_choice_out,
            r.free_choices, r.maker_brand, r.power_ok, r.character_ip, r.variant_drop, r.reviewed,
            r.kind_attribute) == (True, False, True, True, True, True, True, (), True, ("used",), True, False)  # reviewed: the owner 2026-12-12
