"""Package weight and size from the description: the OCR text of its images (description_images.py) and the lines
of its typed text (one more block of rows, no OCR doubt), merged with today's fields (package_measures.py). Pure,
offline, deterministic.

The owner, 2026-11-07: RapidOCR only; match size and weight from OCR with simple rules; no 100 % accuracy chase;
not tied to one category. 2026-11-10 (in place of "the larger value wins"): the flat category default is the
last resort. A field takes the first of

  1  the seller's own statement of that field: the server path's value (source_stated; nothing here replaces
     it), else a packed weight, a box, a set / product weight read in the description (guess)
  2  an estimate composed from the set's parts (compose): each part from the product's own data when it is
     there, from the operator's baseline when it is not (the `baselines` block of the category's row in
     category_measures.json: never made up here; no block, no composition)
  3  the category default, only when the composition is unknown (the number of items or the container's state
     cannot be told); a known composition is never dropped for being small (three clubs are three clubs)

Two layers of reading (read_rows):

  core (every category)   what a seller writes of the product itself, in any category:
                            packed   박스 / 포장 / 택배 / 패키지 + a weight or an a x b x c size     -> the package's
                            stated   세트 / 본품 / 제품 / 상품 무게 kg; a row labelled 무게 / 중량 / weight
                                     with a kg value                                            -> the product's
                            (a product's size, 제품 / 상품 크기 / 사이즈 / 규격 + a triple, is read as a fact and
                            is no field's: a product is not its box)
  profile (per category)  the parts a category's images list when the product is a set of like items in a
                          container: each item's weight and length in spec tables, the container's weight and
                          size, how many items. A Profile is data (ranges, words), chosen by the Naver leaf
                          category id (CATEGORY_PROFILES, profile_for). GOLF_SET (50002788, OCR study on 50
                          sets, 2026-11-07): items = clubs ("클럽 중량(g) / 310 / 306", "45.5인치"), container =
                          the bag ("무게 약 4.1kg / 높이 약 89cm", "입구 9인치", "캐디백-91cm(세로)*31cm(폭)*40cm(가로)").
                          A row is the container's when the nearest row naming one, on it or up to `window`
                          rows above, names the container; when that row names an accessory (a Boston bag, a
                          shoe bag, a pouch: the profile's word list) its size and weight are nobody's.
                          Without a profile only the core runs.
                          The items' tables come two ways (120 sets, 2026-11-10): a labelled row, the values
                          after the label ("클럽길이(inch) / 45.5 / 43", "총중량(g) / 308 / 326 / ..."), or a
                          header naming the columns with one item per row below ("클럽넘 / 로프트 / 전체길이 /
                          총중량", "1W / 10.5 / 45.25 inch / 320g"). A length needs no unit mark (inches and cm
                          are apart) and is read at any OCR confidence; a weight is an item's only in its band,
                          and a label whose row holds only weights under it names a part in that image.
                          (The container's length, mouth and sides are read as facts; since 2026-11-10 the
                          box's sides are the baseline's, so no field takes them.)

The composition (compose, _items_total, _boxed; a set of a profile's items in its container):

  product_weight_g    items + container. Items: the sum of one table that gives one weight per item of the set;
                      else the count x the median item weight, when the weights read cover at least half of the
                      items (weights within 2 % are one item's: a club by two flexes); else the count x the
                      baseline item weight. Container: nothing when the set has none, its stated weight, else
                      the baseline's
  package_weight_g    the product's weight as the field ends up + the baseline carton
  package_length_mm   the longest item read, else the baseline's, + the baseline margin
  package_width_mm,   a stated box, whole or not at all; else the baseline sides of a set without the
  package_height_mm   container / with it

The longest item is the largest length stated, taken only inside the profile's band of the longest (the driver:
42.5-48.5 in); below it the driver's row was not read and the baseline stands in, never a putter or an iron.

The seller's own table before the listing's count (_items_total; 120 sets, 2026-11-10). A listing counts pieces
("총클럽개수 12개": nine clubs, the bag, two head covers, 8053135821; "11피스" with the bag, 13657325637) or
states no count at all (5543663553, 7674852369). A full table is the set then: its sum the items' weight, its
length the count. Full: one row or the rows under one header, at least 9 weights, the heaviest 475 g and up
(the ladder runs to the putter: the putters stated are 485-549 g, the heaviest wedge 462 g; without it the
table is short of the set, as X HOT's ten of eleven, 8974646004); the listing's count may be up to 3 over its
length (the two listings of the 120 seen to count pieces are 1 and 3 over), never under. Rows gathered under
one label are not such a table (the two rows of 13446843026 hold 11 of its 12 clubs). The numbers are the
profile's (full_items, full_last_g, pieces_over). A count the table gives is weaker than the listing's:
confidence 2, `count_from: "table"` (and `count_listed`, what the listing said).

Confidence, 1-5 on every field (the owner, 2026-11-10; 1-3 before: package_measures.py has the scale):
  5  the seller states the field in typed text with its kind (a typed box, a typed packed weight)
  4  stated, a weaker reading: read from an image, or the kind left open
  3  composed wholly from the seller's own figures for this product, plus the operator's carton / margin: the
     items' exact sum with the container absent or its weight stated (the count the listing's, the container's
     state from the listing or the typed text); the length from the longest item read
  2  composed with a baseline or a weak part: the count x the median, a baseline item / container / longest
     item, the baseline box sides, the container's state from an image's sentence, the count from the images
     or from the items' table alone
  1  the flat category default
A composed field says how it was built: `how`, `parts` ([{part, value, from, quote}]: from "stated", the items'
total as it was made, "baseline", or the field it is), `baseline` (who approved the operator's amounts in it)
and, as `compared`, the default it replaced.

More rules (2026-11-11, the 300 sets of the fairwardgolf job; scripts/PACKAGE.md "More of the page"): core skips
(shipping rules, a buyer, a shoe box), "세트 패키지" not a package, "크기,중량" a weight; the profile's bag words
(machine translation, a composition item, gift bags, container_hint), a closed composition (container_closed:
no bag, weak), the bag assumed when the count is known and nothing says (container_assumed: the baseline bag,
flagged, 2), composition_count, the label spellings, ref_weight (the #7 iron for the clubs no row weighs),
part_columns (head + shaft + grip), a weight in its label's cell / one row up / after an option index, a part
table + the baseline for the rest, per-row tables that are the set, short_set / short_spread, length_noise,
shaft_table, long_sure_mm, ladies (the women's driver of an L / A variant).

Known limits (2026-11-11, left as they are): the #7's weight stands for every club its image does not weigh,
the putter too (a few hundred grams under on a set of 9-12); a composition OCR splits over rows gives no count
(13409110111); several weights in one cell ("306/310", "C1320") give the first only (no set of the 300 changed
by it); an option's "N개" beside other options is never the set's, even where it is.

Stated weights bound to the variants (2026-11-27, bind_weights; without a profile only): each variant takes the
weight whose row segment, label rows or image heading names it, else today's heaviest. Known limits (2026-11-27):
a comparison row naming an old model beside its weight binds that model; a colour list of another model whose
colours overlap ours binds ours; a consonant skeleton of 4 may meet the wrong English word; a label under its
weight (WinWin 5941086854: "무게2.9Kg" then "CB-103 ROSE") is never read, the variants keep the heaviest; with three
models or more a weight no rule leaves to one is not filled (PXG 7223000254's Carry and Jacquard bags). A candle
grid of designs side by side, one weight per column (2026-12-10, Lemier 12172498315): each column's cells are its
weight's segment (_column_facts); a one-letter bracket in the text ("뚱냥(M)") names that value, not its (L); in a
column only, a name one Hangul syllable off ("털찍냥" for 털찐냥) binds the one value no other column names. A
candle's sizes (2026-12-10, the Sculptural 100 review): a size list's row is its size word's segment ("소 : 170",
_SIZE_ROW), a row of gram cells its column heads' ("[SINGLE WICK] / [MULTI WICK]" over "410g / 520g", _gram_cells,
a head cell named by its lead's skeleton), and with sizes=True (a PIECE_G category) a size word standing alone names
its value ("Small", SIZE_WORDS) and a weight's label starts at its nearest row naming a size.

A pair of shoes (2026-11-27, a row's `pair_of` block, 50001740; pair_weight): the product's weight is the pair, from
the labelled grams of one shoe (x2) or of the pair, for the whole product; the package the pair + the block's carton.

A multi-pack ("1+1", N개입) is one piece's package here; the transform makes it n pieces' afterwards (2026-11-28,
package_measures.pack_of; a club row's n sets ship as n boxes: 5684497984).

Known limits (2026-11-10, left as they are): a table is not bound to a variant: of several whole tables the
lightest stands for every variant (the S set of 11659201020 and 5543663553 gets the R row; the women's variants of 7674852369 the men's twelve clubs); on a
page of several models the bag's weight may be another model's bag (12696567111) and the longest driver stands
for every variant.

Rows that are a shop rule (20kg 초과), customs (5kg 이하 통관), a person (체형 182cm 84kg), a price, a disclaimer, or
after a cross-sell heading (함께 구매하면 좋은 상품 / 추천 상품, to the end of the image) are never read.

Whether a variant has the container (container_in, container_listed, compose), in the order of trust: the
variant's own option words; the title, 모델명 and one-value facts; the profile's 상품정보 row (골프백포함여부: 미포함 /
캐디백); a container sold as a paid add-on (the set then has none); the sentences of the typed text; those of the
images (a weak part: confidence 2 at most). Nothing says it: the weight and the two sides stay the default's.

    from description_measures import profile_for, read_rows, package_for
    profile = profile_for("50002788")                    # by Naver category id; None: the core only
    facts = read_rows(images, profile, typed)            # images: [[row text, ...] per image], rows top to bottom;
                                                         # typed: the typed description's lines
    fields, taken = package_for(variant_fields, facts, item_count=12, container=True, profile=profile)
                                                         # plausible=, baselines=: the category row's blocks
"""
import re
import statistics
from dataclasses import dataclass
from typing import Any

FIELDS = ("product_weight_g", "package_weight_g", "package_length_mm", "package_width_mm", "package_height_mm")
SIDES = FIELDS[2:]
SOURCE = "description_image"
TYPED = "description_text"               # `from` of a value read in the seller's typed text, not in an image
COMPOSED = "composed"                    # `source` of a field worked out from the set's parts (compose)
BASELINE = "baseline"                    # `from` of a part the operator's table gave, not the product
INCH_MM = 25.4


@dataclass(frozen=True)
class Profile:
    """The parts of a category's sets: like items (N per set) and the container they come in."""
    item: str                            # the word in `how` ("clubs")
    item_weight_label: re.Pattern        # a row head naming one item's whole weight ("클럽 중량")
    part_label: re.Pattern               # a row head naming a part of an item, never the item ("샤프트 중량")
    item_g: tuple[float, float]          # one item's weight
    item_in: tuple[float, float]         # one item's length, inches
    item_cm: tuple[float, float]         # the same, cm
    longest_mm: tuple[float, float]      # the longest item of a set (the driver): no other item is in this band
    count_re: re.Pattern                 # items in the set ("11PCS", "총 10개")
    count: tuple[int, int]               # a plausible item count
    container: str                       # the word in `how` ("bag")
    container_word: re.Pattern           # the container named ("캐디백")
    container_row: re.Pattern            # words of the container's own table ("입구", "높이")
    container_g: tuple[float, float]
    container_long_mm: tuple[float, float]
    container_mouth_in: tuple[float, float]
    container_no: re.Pattern             # the set has no container ("골프백 미포함", "캐디백 별도")
    container_yes: re.Pattern            # it has one ("캐디백 포함")
    accessory: re.Pattern                # a thing sold or given with the set, neither the product nor its
                                         # container ("보스턴백", "파우치"): its size and weight are never read
    window: int = 10                     # rows above a value searched for the container's / an accessory's name
    column_rows: int = 18                # rows read under a table's header (a 14-club table, its flex rows)
    set_spread: float = 1.0              # a set's heaviest item is at least this much its lightest
    part_table: re.Pattern | None = None     # a header of a part maker's own table: its lengths are the part's
    container_trim: re.Pattern | None = None   # a thing for the container, never one ("캐디백 항공커버")
    count_row: str | None = None         # a 상품정보 row that states the item count ("총클럽개수": "11개")
    count_title: re.Pattern | None = None   # the item count as a title writes it ("클럽 10개", "풀세트 9개")
    container_spec: str | None = None    # a 상품정보 row that says which container comes with it ("골프백포함여부")
    container_spec_no: tuple[str, ...] = ()                # its values that say none ("미포함")
    same_item: float = 1.02              # two weights within this of each other are one item's (its flexes)
    full_items: int = 0                  # a table of at least so many items whose heaviest is full_last_g and up
    full_last_g: float = 0.0             # (the ladder's last item) is the whole set, whatever the listing counts;
    pieces_over: int = 0                 # the listing's count may be so many over it (pieces, a gift). 0: no rule
    plausible: tuple[tuple[str, float, float], ...] = ()   # (field, min, max): a guess outside is absurd
    # 2026-11-11, the 300 sets of the fairwardgolf job (research of the owner's "собрать больше данных"):
    container_hint: re.Pattern | None = None      # a row of the container's own table that names no container
                                                  # ("크기 / 9형", "구경 / 8.5인치"): its block is the container's
    kind_word: re.Pattern | None = None           # an item kind ("드라이버", "아이언"): composition lines and counts
    composition_row: str | None = None            # a 상품정보 row that lists the kinds ("풀세트구성")
    single_item: re.Pattern | None = None         # a listing of one item filed as a set ("치퍼", "드라이빙 아이언")
    single_option: re.Pattern | None = None       # an option value of one item's own choices ("24도 스틸")
    ref_weight: re.Pattern | None = None          # one item's weight marked as its group's ("410(#7)")
    part_columns: tuple[re.Pattern, ...] = ()     # the part columns whose sum is an item's weight (head, shaft, grip)
    shaft_table: re.Pattern | None = None         # a shaft maker's table header: no item length under it
    length_noise: re.Pattern | None = None        # a row whose length is another thing's ("47인치 지원": a bag's)
    long_sure_mm: float = 0.0                     # a longest item above it needs two rows that state it
    ladies: re.Pattern | None = None              # a row of the women's / soft-flex item ("L", "여성용")
    short_set: int = 0                            # a set of at most so many items needs only short_spread
    short_spread: float = 1.0
    container_assumed: bool = False               # items known, the container's state not: composed with the
                                                  # baseline container (the heavy side), flagged (the owner)


_BAG = r"(?:골프\s*가방|백)"               # any bag word ends in 백: "캐디백", "스탠드백", "백세트"
GOLF_SET = Profile(
    item="clubs",
    # OCR's 클럽 and 총: "클럼무게(g) / 307 / 313 / ..." (13495098284), "충중량(g)" (6655509590)
    # 2026-11-11 (300 sets): "총 종량" (5059255237), "클럽 증량(g)" (11227278650), "무계(g)" (9343324012), "Club중량"
    # (5917553052), "클립 무게(g)" (8064868493), "T/W(g)" (11658240481); never "N g 증량", a weight gain
    item_weight_label=re.compile(r"(?:클[럽럼립업]|[총충]|전체|club)\s*(?:[중종충]\s*[량림당]|무\s*[게계])|"
                                 r"(?:클[럽럼립업]|[총충])\s*증\s*량|club\s*weight|total\s*weight|\bT\s*/\s*W\s*\(|"
                                 r"^\s*(?:#\d\s*)?(?:중량|무[게계])\s*\(g\)", re.I),
    # parts as OCR spells them too (사프트중량, 해드무게, 허드중량, 손잡이무게); 스윙웨이트 is the balance beside a
    # total, not a part: "총중량(g)/스윙웨이트 / 약316g/D1 ..." (6392093003)
    part_label=re.compile(r"샤프[트드]|사프[트드]|[헤해허]드|그립|손[잡집]이|shaft|head|grip|바디|무게추|"
                          r"(?<!스윙)(?<!스윙 )웨이트|스크류|screw", re.I),
    item_g=(240, 650),                   # driver ~300 g, irons ~400 g, putter ~550 g; the lightest club stated on
                                         # 120 sets is 252 g, a wood's head 197-235 g ("중량(g) / 198 / 202 / 207",
                                         # 7583123963: such a row makes its label a part's, read_rows)
    item_in=(32.0, 48.5),                # putter 33", driver 46"
    item_cm=(81.0, 124.0),
    longest_mm=(1080, 1232),             # 42.5-48.5 in: the 118 stated drivers are 43.5-46.0 in (1105-1168 mm), a
                                         # ladies' 3-wood 41-42.5 in, a putter 33-34 in (120 sets, 2026-11-10)
    # not a head's make: "저중심 4피스 티타늄 페이스 설계" (12945108653), "4PCS단조" (6540695739)
    count_re=re.compile(r"(?<![\d.+])(\d{1,2})\s*(?:PCS|Pcs|pcs|PC(?![A-Za-z])|ps(?![A-Za-z])|피스|P(?![A-Za-z0-9]))"
                        r"(?!\s*(?:단조|티타늄))|"
                        r"(?:클럽|총)\s*(\d{1,2})\s*개|(\d{1,2})\s*개\s*(?:클럽|구성)"),
    count=(3, 16),
    container="bag",
    # machine translation of 球包 / 枪包: "볼 가방용 12 장", "12+볼백", "공 봉투 크기", "9개 스틸 건백" (13024139837,
    # 12548802833, 13842637863; 2026-11-11)
    container_word=re.compile(r"캐디\s*백|골프\s*백|스탠드\s*백|휠\s*백|카트\s*백|캐리\s*백|bag\b|백\s*세트|"
                              r"볼\s*백|볼\s*가방|공\s*봉투|건\s*백", re.I),
    container_row=re.compile(r"입구|후드|커버|포켓|숄더|스트랩|모델|사이즈|무게|중량|높이|총\s*길이", re.I),
    container_g=(1500, 9000),            # a caddie / stand bag (with a boston bag 4.95 kg)
    container_long_mm=(700, 1500),       # its height / total length
    container_mouth_in=(7.0, 11.0),      # 8.5 / 9 / 9.5 inch
    # "백세트제외" (13446875008), "골프 가방 불포함 상품 입니다." (13389271367), "캐디백은 포함되어 있지 않습니다."
    # (13325799991), "골프백 별매 추가선택가능" (9266336330), "10개세트 클럽만" (11164222651; not "클럽만 따로 판매",
    # 8958060680, nor the clubs' own: "클럽만의 기술력", "이 클럽만으로")
    container_no=re.compile(_BAG + r"\s*(?:세트\s*)?(?:은|는)?\s*(?:미\s*포함|불\s*포함|포함\s*(?:되지|되어\s*있지|안)|"
                            r"없음|없이|별도|별매|제외|X\b|x\b|미\s*제공)|"
                            r"클럽\s*만(?![의으을이])(?!\s*(?:필요|원하|구매|주문|구입|따로))"),
    # also "세트 내용 | 8개+캐디백", "조합되는 캐디 백" (2026-11-11); a bag in a composition line: read_rows
    container_yes=re.compile(_BAG + r"\s*(?:\+\s*[가-힣]+\s*)*(?:세트\s*)?(?:까지\s*)?(?:포함|증정|구성)"
                             r"(?!\s*(?:되지|되어\s*있지|안))|"
                             r"\d\s*개\s*\+\s*(?:캐디|골프|스탠드|카트|볼)\s*백|조합\s*되는\s*캐디\s*백"),
    # a Boston bag ("여성용 경량 보스턴", 13513786835), a shoe bag, a pouch, a half bag: extras, never the set's bag
    # and a gift's bag: "젝시오 크루 고급 레디백" (12979780461), "6핑BS버킷백", "텀블러백" (12133282383)
    accessory=re.compile(r"보스[턴톤]|boston|슈즈\s*백|신발\s*(?:가방|주머니)|파우치|pouch|하프\s*백|레디\s*백|"
                         r"버킷\s*백|텀블러\s*백", re.I),
    # driver ~300 g, wedge ~450 g, putter ~520 g; the irons alone are not a set ("클럽중량(g) / L / 317 / 322 / ...
    # / 347 / 347": eight irons on the page of a driver and seven, 12965394174), nor a driver by nine shafts
    # (8029218821)
    set_spread=1.25,
    part_table=re.compile(r"tip|butt|외경", re.I),         # a shaft maker's table: its 46 in is the uncut shaft
    container_trim=re.compile(r"커버|cover|네임\s*택|name\s*tag|이름표|후드", re.I),   # a bag's cover, its name tag
    count_row="총클럽개수",
    # "클럽10개", "10개 풀세트", "골프채 9개", "풀세트 [11개]", "(13개)", "11개조합"; never "웨지2개" (below the
    # band), "3개월"
    count_title=re.compile(r"클럽\s*(\d{1,2})\s*개|(?<![\d.+])(\d{1,2})\s*개\s*(?:클럽|조합|세트|구성|풀\s*세트)|"
                           r"(?:풀\s*세트|골프채|세트)\s*[\[(]?\s*(\d{1,2})\s*개(?![월입])|"
                           r"[\[(]\s*(?:클럽\s*)?(\d{1,2})\s*개\s*[\])]"),
    container_spec="골프백포함여부",        # "미포함" | "캐디백" | "스탠드백" | "캐디백, 보스턴백" (on 81 of 120 sets)
    container_spec_no=("미포함",),
    # the driver "약252 / 약255" by flex (L / A), the utility "약292 / 약296", the #7 iron "약320g / 약321g": three
    # clubs of nine, not six (10816781893; its pairs are 0.3-1.9 % apart)
    same_item=1.02,
    # the whole set in one table, driver to putter (120 sets, 2026-11-10): the shortest set tabled is 9 clubs
    # (8053135821, 13462928946), the longest part of one that holds a putter 7 (13627933340: the irons and the
    # putter of 11); the putters stated are 485-549 g, the heaviest wedge 462 g. Without the putter a table is
    # short of the set: X HOT's ten values end at the SW, 452 g, and its "11개" is right (8974646004)
    full_items=9,
    full_last_g=475,
    # "총클럽개수 12개" over a table of 9: the bag and two head covers are pieces (8053135821); "11피스" over ten
    # clubs: the bag (13657325637): the two listings of the 120 seen to count pieces. A typed "총 14piece" over
    # eleven clubs tabled (10639350746, fixtures/collected) is 3 over as well
    pieces_over=3,
    # a golf full set in its box (OCR study 2026-11-07 and the 55 harvester sets): wider than any set
    plausible=(("product_weight_g", 1500, 20000), ("package_weight_g", 2000, 25000),
               ("package_length_mm", 800, 1700), ("package_width_mm", 100, 700), ("package_height_mm", 80, 600)),
    # a bag's table with no bag word in reach: "크기 / 9형" over "중량(g) / 약4kg" (9626476348)
    container_hint=re.compile(r"(?<![\d.])\d{1,2}(?:\.\d)?\s*형(?![가-힣])|입\s*틀"),     # not 구경: a grip's core
    kind_word=re.compile(r"드라이[버브]|우드|페어웨이|유틸|하이브리드|아이언|웨지|퍼터|치퍼|\bDR\b|\bFW\b|\bUT\b|\bPT\b"),
    composition_row="풀세트구성",
    # one club filed under full sets: 13743963823 (a driving iron), 13464713764 (접이식 실내 골프채, a putter)
    single_item=re.compile(r"드라이빙\s*아이언|치퍼|접이식|실내\s*(?:연습용\s*)?골프채|단품|낱개"),
    # 13743963823 ("초보 남성 골프채 풀세트", a Ben Sayers driving iron): its options are one club's lofts x shafts
    # 13787625100: "2번(17도) L" (one hybrid by its number)
    single_option=re.compile(r"^\s*(?:\d\s*번\s*)?\(?\s*\d{1,2}(?:\.\d)?\s*도\s*\)?\s*(?:스틸|그라파이트|카본|SR|[RSLAX])?\s*$"),
    # "410(#7)" (12049132531), "337(#7번 아이언기준)" (10567215349), "#7 약320g" (10816332813), "364(R:#7)"
    # (the #7 iron is the reference; "#4-324g" is the #4's own weight: 8029218821)
    ref_weight=re.compile(r"[(（]\s*(?:[A-Z]{1,2}\s*:\s*)?I?\s*[#＃]?\s*7\s*(?:번)?(?![\d.])|[#＃]\s*7\s*[-–]?\s*약?\s*\d{3}|"
                          r"[(（]\s*[#＃]?\s*7\s*번?\s*(?:아이언)?\s*[A-Z]{0,2}\s*기준"),   # not "(#5 기준)": a wood's
                                                                              # own weight (12089326778)
    # PGM / SMACK: "TYPE / No. / LIE / LOFT / Head(g) / Shaft(g) / Grip(g) / Len" (12391346892), "헤드무게 / 바디무게
    # (the shaft) / 그립무게" (10562364435)
    part_columns=(re.compile(r"head\s*\(g\)|[헤해]드\s*(?:무게|중량)", re.I),
                  re.compile(r"shaft\s*\(g\)|샤프트\s*(?:무게|중량)|바디\s*무게", re.I),
                  re.compile(r"grip\s*\(g\)|[그고]립\s*(?:무게|중량)|손잡이\s*\(g\)", re.I)),
    shaft_table=re.compile(r"(?=.*\bCPM\b)(?=.*(?:torque|토크|kick|킥))", re.I),    # 10954221464: "46inch" uncut
    length_noise=re.compile(r"대응|지원|수납"),       # "대응 클럽 길이: 45인치", "47 Inch 지원" (8958623680)
    long_sure_mm=1181,                               # 46.5 in: the drivers stated are 43.5-46.0 in
    ladies=re.compile(r"여성|레이디|ladies|(?<![A-Za-z])[LA](?![A-Za-z])", re.I),
    short_set=4,                                     # a driver, a wood and a hybrid: 252-296 g (11415466474)
    short_spread=1.1,
    container_assumed=True,
)
# Naver leaf category id -> its parts profile (the core runs for every category; a profile only where the images
# list parts of a set). Add a category here when its images need its own words / ranges (scripts/PACKAGE.md).
CATEGORY_PROFILES: dict[str, Profile] = {
    "50002788": GOLF_SET,                # 스포츠/레저 > 골프 > 골프클럽 > 풀세트
}
# any category: a guess outside these is an OCR / reading error, never a product (a 1 g phone case is fine, a
# 200 kg parcel is freight, a 3 m side is not a parcel)
CORE_PLAUSIBLE: dict[str, tuple[float, float]] = {"product_weight_g": (10, 200000), "package_weight_g": (10, 200000), "package_length_mm": (10, 3000),
                  "package_width_mm": (5, 3000), "package_height_mm": (2, 3000)}
NUMBER_CONF = 0.9                        # RapidOCR row confidence (its lowest cell): the research finder's OCR-doubt line
                                         # (digit boxes under 0.95 were ~38 % wrong; a row is its weakest box)
MAX_RATIO = 3.0                          # a guess more than 3x today's value (the default's central, the seller's
                                         # value) is absurd: a misread ("45.5kg" for 4.55) or another product


def profile_for(category_id: str | None) -> Profile | None:
    """The parts profile of a Naver leaf category, None: the core only."""
    return CATEGORY_PROFILES.get(str(category_id or ""))

_NUM = r"(\d{1,4}(?:[.,]\d{1,2})?)"
_KG_RE = re.compile(_NUM + r"\s*\(?\s*(?:kg|㎏|킬로)(?!\s*(?:경량화|가벼))", re.I)
# "중량-약4.1 (kg)" (12089326778); not "약1.5kg경량화되어": 1.5 kg lighter than the old bag (5543663553)
_G_RE = re.compile(r"(?<![\d.])" + _NUM + r"\s*g(?![a-z])", re.I)
_BARE_RE = re.compile(r"(?<![\d.])(?<![A-Za-z]{2}\s)(\d{3}(?:\.\d)?)(?!\d)(?:\s*g)?(?![\w.%])")
# "약318", "#3-약344", "343/D1"; not a shaft's model after its name: "약256g / C1(ULT 250 J-L)" gave a 250 g club on
# three of seven rows (9321714669), "DG 300"
_INCH_RE = re.compile(r"(?<!\d)" + _NUM + r"\s*(?:인치|인츠|인체|인처|inch|in\b|\")(?!\s*(?:대응|지원))", re.I)   # not "9형 / 47인치 대응": the clubs a
                                                                            # bag takes (8958060680)
_CM_RE = re.compile(_NUM + r"\s*\(?\s*(?:cm|센치|㎝)", re.I)                 # "총길이 130(cm)"
_AXIS = r"(?:(?<![A-Za-z])[WDHL](?![A-Za-z])|가로|세로|높이|폭|길이|깊이)?\s*:?\s*"       # "W53 x D38 x H62.5 cm"
# a unit and an axis after each number (the stand-bag 100 review, 2026-11-27): "15.00인치 x 16.00인치 x 34.00인치"
# (typed, OGIO 6316304324), '37" H x 9.5" W x 13" D' (8865393860), "24.5(가로) x 86(세로) x 19(폭) (cm)" (13770094271)
_UNIT = r"(?:cm|mm|인치|inch|in\b|\")"
_AFTER = r"(?:\s*[(（]\s*(?:가로|세로|높이|폭|길이|깊이|[WHDL])\s*[)）]|(?<=[a-z\"치])\s*[WHDL](?![A-Za-z]))?"
_TRIPLE_RE = re.compile(_AXIS + _NUM + r"\s*" + _UNIT + "?" + _AFTER + r"\s*[x×X*]\s*" + _AXIS + _NUM + r"\s*" + _UNIT
                        + "?" + _AFTER + r"\s*[x×X*]\s*" + _AXIS + _NUM
                        + r"\s*(?:\(\s*(?=(?:cm|mm)\s*\)))?(cm|mm|inch|인치|in\b|\")?", re.I)
# a bracketed unit after the last side, "PACKAGE SIZE : 125  x 130  x 30 (mm)" (2026-12-11, the Home Scents pilot of
# 30: Honey Flamingo 8895664535's gift box was read 1300 x 1250 x 300 mm, its height refused and left the default's)
# no unit: cm; "Item Package Dimensions L x W x H | 48.2 x 12.7 x 8.5 inches" (typed, 10639350746); the last number
# without a unit takes an inch unit of the first ones ("15인치 x 16인치 x 34"), else cm as before
# a flat piece's two sides with a unit, no third (2026-12-11, the Home Scents pilot of 5): Honey Flamingo 12697926979
# "SACHET SIZE : 130  x 125 (mm)" / "PACKAGE SIZE : 150  x 200 (mm)" (its zipper bag), Raffineur 9455050849 "본품 사이즈
# | 100  x 140 mm"; read only under a size or package word (read_rows `two_sides`)
_TWO_SIDES_RE = re.compile(r"(?<![\d.,x×X*])(\d{1,3}(?:\.\d)?)\s*(mm|cm)?\s*[x×X*]\s*(\d{1,3}(?:\.\d)?)\s*\(?\s*(mm|cm)\s*\)?"
                           r"(?!\s*[x×X*]\s*\d)", re.I)
# ... and a flat piece's two sides as labelled cells, "15g | 폭10cm | 높이13cm | 2-3 month" (2026-12-11, the Home
# Scents pilot of 30: Ohzeti 10187184809, its sachet left in the 130 x 90 mm default box): two axes, no third
_AXIS_SIDE_RE = re.compile(r"(?<![가-힣])(가로|세로|폭|높이|길이)\s*:?\s*(\d{1,3}(?:\.\d)?)\s*(mm|cm)(?![A-Za-z])", re.I)
_SIDE_RE = re.compile(_NUM + r"\s*cm\s*\(?\s*(?:세로|가로|폭|높이|길이|깊이)", re.I)   # 91cm(세로)*31cm(폭)*40cm(가로)
_LENGTH_CELL = re.compile(r"길\s*[이o치]|length|[같집]\s*[이에]\s*\(?\s*(?:i?nch|인치)", re.I)   # "립같이(inch)",
                                                                                         # "집이(nch)" (2026-11-11)   # OCR's 길이: "길o(inch)", "길치(인치)" (13462928946)
_LENGTH_NUM = re.compile(r"(?<![\d.,])(\d{2,3}(?:[.,]\d{1,4})?)(?!\d)")        # "45.25", "45,25", "97.4725"
_LENGTH_CM = re.compile(_LENGTH_NUM.pattern + r"\s*\(?\s*(?:cm|센치|㎝)", re.I)   # three decimals: "(114.935cm)"
_GLUED_RE = re.compile(r"(\.\d{2,3}?)(?=1?\d{2}\.\d)")   # two cells read as one: "116.84107.32" (5543663553)
_LABEL_CELL = re.compile(r"[가-힣]{2}|[A-Za-z]{3}")        # a cell of words, not of values: "토크(°)", "라이각"
# not "풀세트 패키지" / "세트 패키지": the set itself (2026-11-11); "Gross Weight 465g" of one club is under any band
# "패킹사이즈 / 40cm x 29cm x 99cm": the carton, not the bag's body (the stand-bag 100 review, 2026-11-27, 9145583325)
_PACKED_WORD = re.compile(r"박스|포장|택배\s*(?:무게|중량|사이즈|크기)|(?<!세트)(?<!세트\s)패키지|패킹|package|packing|gross"
                          r"|(?<![a-z])box\s*(?:size|사이즈|dimensions?)", re.I)
# "BOX SIZE 17cm X 11cm X 7cm" (Dear my candle 6016596545, 2026-12-06): the seller's box in English
# and the notice's "크기,중량 1230mm/10kg" (상품정보고시: the product's; 2026-11-11)
_SET_WORD = re.compile(r"(?:풀\s*세트|세트|본품|제품|상품)\s*(?:총\s*)?(?:무게|중량)|(?:set|product|item|net)\s*weight|"
                       r"크기\s*[,·/]\s*중량", re.I)
_WEIGHT_HEAD = re.compile(r"^\s*(?:총\s*)?(?:무게|중량|무\s+게|무|weight)\s*[:)(]?\s*(?:/|\||:|$|약|\d)", re.I)
# "무게 / 3.5kg"; "무 / 0.6kg": OCR split the label of a spec table into its letters (9809159942, 2026-11-07);
# "무 게 약1kg (±20g)": the letters a space apart (Golf Travel Covers, the pilot of 30, 2026-11-28, 13156779017)
_SIZE_WORD = re.compile(r"(?:제품|본품|상품|완제품)?\s*(?:크기|사이즈|규격|치수)|size|dimension", re.I)
_SKIP_ROW = re.compile(
    r"초과|이하|미만|넘는|넘을|경우|화물|택배비|택배사|착불|운임|배송비|교환|반품|환불|관부가세|통관|면세|미화|"
    r"신장|체형|키\s*\d|몸무게|후기|리뷰|유저|\d\s*원(?![가-힣])|₩|할인|적립|차이가?\s*있을|다를\s*수|오차|"
    # 2026-11-11 (300 sets): a shipping rule ("5kg내외:4만원", "2kg까지는", "세변합이160cm이상", "무게가10kg 이상"), a
    # buyer ("175cm, 77~79kg", "182cm- 84kg"), the returns' shoe box ("골프화박스 규격 395 x 250 x 155")
    # "320g 내외" is a weight, not a rule (a digit before the g: never "5kg내외"; NOO 416710467, 2026-12-10)
    r"(?<!\dg)(?<!\dg )내외|까지는|\d\s*(?:kg|cm)\s*이상|1[4-9]\d\s*cm\s*[,\-/~]?\s*[4-9]\d(?:\s*~\s*\d{2})?\s*kg|"
    r"(?:골프화|골프회|신발|슈즈)\s*박스")
# a heading of the shop's other products ("함께 구매하면 좋은 상품", 13369469193; "... 베스트 추천 상품입니다.",
# 12965275150). Not the returns text "다른 상품으로 교환하는 경우" nor "원하시는퍼터를함께구매하시어" (row 19 of
# 311 on 12606747315): on a description that is one tall image those cut the whole spec away (2026-11-10)
_CROSS_SELL = re.compile(r"(?:함께|같이)\s*구매\s*하면|추천\s*상품|관련\s*상품")
KEYS = ("packed_weights", "packed_boxes", "set_weights", "product_weights", "product_sizes",
        "item_weights", "item_lengths", "item_counts",
        "container_weights", "container_long", "container_sides", "container_no", "container_yes", "container_closed")
_BARE_G = re.compile(r"(?<![\d.])(\d{2,3}(?:\.\d)?)\s*g?(?![\d.])")   # a part's grams in its column ("65", "198g")
_LOST_DOT = re.compile(r"(?<![\d.,])([34]\d{3})(?![\d.,])")   # "4375": 43.75 in with its dot lost (8437045488)
_GLUED_INDEX = re.compile(r"^\s*[12](\d{3})\s*[(（]")           # "1378(S:#7)": option 1, 378 g (6728937165)


def _num(text: str) -> float:
    return float(text.replace(",", "."))


def _in(v: float, band: tuple[float, float]) -> bool:
    return band[0] <= v <= band[1]


def _sides(triple: re.Match) -> list[float]:
    unit = triple.group(4) or next(iter(re.findall(r"(?<=\d)\s*(인치|inch|in\b|\")", triple.group(0), re.I)), "")
    if unit == '"' and '"' not in triple.string[triple.end(1):triple.start(2)]:
        unit = ""        # a closing quotation mark, not inches: '"30 x 40 x 90"' is cm (the stand-bag 100 review, 2026-11-27)
    scale = {"mm": 1, "inch": INCH_MM, "인치": INCH_MM, "in": INCH_MM, '"': INCH_MM}.get(unit.strip().lower(), 10)
    return sorted((_num(triple.group(k)) * scale for k in (1, 2, 3)), reverse=True)


def _packed_triple(row: str, packed: re.Match, first: re.Match) -> re.Match:
    """The box's three sides on a row that states the product's too: the first triple after the packed word, else
    the last before it (2026-11-30, the rangefinders' review: "제품 규격 / 98 x 67 x 36mm / 박스규격 / 150 x 97 x
    59mm", Biseek 7073215624, went out with the device's 98 x 67 x 36 mm as its package). One triple: that one."""
    triples = [first, *_TRIPLE_RE.finditer(row, first.end())]
    if len(triples) == 1:
        return first
    after = [t for t in triples if t.start() >= packed.start()]
    return after[0] if after else triples[-1]


def _readable(rows: list[str]) -> list[tuple[int, str]]:
    """(index, row) of the rows that may be read: before a cross-sell heading, not a shop rule / person / price."""
    out = []
    for i, row in enumerate(rows):
        if _CROSS_SELL.search(row):
            break                                   # a cross-sell block runs to the end of the image
        if not _SKIP_ROW.search(row):
            out.append((i, row))
    return out


def _row_sides(row: str, triple: re.Match | None) -> list[float]:
    if triple:
        return _sides(triple)
    found = _SIDE_RE.findall(row)
    return sorted((_num(x) * 10 for x in found), reverse=True)[:3] if len(found) >= 3 else []


def _about(rows: list[str], i: int, p: Profile) -> str | None:
    """What row i speaks of, by the nearest row at or above it (p.window rows) that names one: "container", or
    "accessory" (13513786835: "여성용 경량 보스턴" 8 rows above "사이즈 / L48×W24×H30CM"). A row naming both is
    the container's ("총무게:(캐디백+보스턴백) 약4.95kg", 7583123963)."""
    for row in reversed(rows[max(0, i - p.window):i + 1]):
        if p.accessory.search(row):             # "젝시오 크루 고급 레디백": the gift's, though it says 백
            return "accessory" if not p.container_word.search(p.accessory.sub("", row)) else "container"
        if p.container_word.search(row) or p.container_hint and p.container_hint.search(row):
            return "container"
    return None


def _grams(cell: str, p: Profile) -> float | None:
    """One item's weight in a cell of its table: "320g", "약318", "#3-약344"; a part's or a set's is out of band."""
    w = _G_RE.search(cell) or _BARE_RE.search(cell)
    if w and _in(_num(w.group(1)), p.item_g):
        return _num(w.group(1))
    glued = _GLUED_INDEX.match(cell)
    return _num(glued.group(1)) if glued and _in(_num(glued.group(1)), p.item_g) else None


def _ref_grams(cell: str, p: Profile) -> float | None:
    """The reference iron's weight in a cell that names it: "#5 365g #7 376g" 376, "304(#5) 315(#7)" 315."""
    m = re.search(r"[#＃]\s*7\s*[-–]?\s*약?\s*(\d{3})", cell) or re.search(r"(\d{3})\s*g?\s*[(（][^)）]*7", cell)
    return _num(m.group(1)) if m and _in(_num(m.group(1)), p.item_g) else None


def _lengths(cell: str, p: Profile) -> list[int]:
    """The item lengths a cell states, mm. The unit is the band's (inches 32-48.5, cm 81-124: they never meet), so
    it needs no mark: "45.25 inch", "110.49/43.5" (13413924099), "약114cm", "45,25", "44°" (OCR's inch mark)."""
    values = [_num(x) for x in _LENGTH_NUM.findall(_GLUED_RE.sub(r"\1 ", cell))] + \
        [v for x in _LOST_DOT.findall(cell) if _in(v := int(x) / 100, p.item_in)]
    return [round(v * INCH_MM) if _in(v, p.item_in) else round(v * 10) for v in values
            if _in(v, p.item_in) or _in(v, p.item_cm)]


def _column_lengths(cells: list[str], j: int, n: int, p: Profile) -> list[int]:
    """One item's row under a header whose cell j of n is the length: that cell. A row OCR dropped cells from
    ("드라이버 / 10.5 / 44.5 / 60 / 339" under six heads, 7674852369): cell j from the left or from the right,
    when only one of the two is a length (an iron's loft, 44-48, is inside the driver's band: never a guess)."""
    if len(cells) == n:
        return _lengths(cells[j], p)
    if not n - j <= len(cells) < n:
        return []
    left, right = _lengths(cells[j], p) if j < len(cells) else [], _lengths(cells[j - n], p)
    return left or right if not (left and right) else []


# 2026-11-17 (wedge sets, agency imports of Amazon pages): "- Package Weight : 1.45 Kilograms", "Item Weight: 3.2
# Pounds", "2.5 파운드". Read only where a category's row bands them (category_measures.json `plausible`): a set's
# page often shows one club's Amazon weight (0.45 kg, 1.04 lb; 25 of 72 readings of 50002783), which only the band
# refuses. The guard before the number is two lookbehinds: "(?<![\d.,])" also refused "cm,10.8kg".
LONG_UNITS = frozenset({"50002783"})
_KG_LONG_RE = re.compile(r"(?<!\d)(?<!\d[.,])" + _NUM + r"\s*\(?\s*(?:kgs?|㎏|킬로(?:그램)?|kilograms?|kilos?)(?![a-z])"
                         r"(?!\s*(?:경량화|가벼))", re.I)
_LB_RE = re.compile(r"(?<!\d)(?<!\d[.,])" + _NUM + r"\s*(?:pounds?|lbs?\b|파운드)", re.I)
LB_G = 453.59237


def _kg_spans(row: str, long_units: bool) -> list[tuple[int, int, float]]:
    """(start, end, grams) of each weight of a row, from kg (and, with long_units, kilograms / pounds), in order."""
    if not long_units:
        return [(m.start(), m.end(), _num(m.group(1)) * 1000) for m in _KG_RE.finditer(row)]
    return sorted([(m.start(), m.end(), _num(m.group(1)) * 1000) for m in _KG_LONG_RE.finditer(row)] +
                  [(m.start(), m.end(), _num(m.group(1)) * LB_G) for m in _LB_RE.finditer(row)])


def _kilograms(row: str, long_units: bool) -> list[float]:
    """The weights of a row in grams, from kg (and, with long_units, kilograms / pounds), in the row's order."""
    return [g for _, _, g in _kg_spans(row, long_units)]


# 2026-11-27 (Lightweight Stand Bags, 50002791, the pilot of 30: 15 of 35 bags kept the default weight though the
# page states it). An item that is its own container (a stand bag) has one weight, written many ways; read only
# with the row's `own_box` block and inside its band (own_g), so another category's rows read as before:
#   "-무게3.7kg", "•무게:2kg", "본체 무게:2.3 kg", "다양한 포켓 구성 / 무게 / 1.4 kg"  the label anywhere in the row
#   "Weight (kg) | 2.8kg" (12360655718, typed)
#   "중량 / 2220g"                                                                       grams
#   "약 2.6kg (스트랩 무게 포함)"                                                          the value before its label
#   "크기 / 9.0인치/2.5kg/6구", "치수 / 9인치/5구 (약3.1 kg)", "H : 88cm ... /2.2kg"   one weight on a size row
#   "너비 / 깊이 / 높이(후드포함) / 중량" over "22cm / 33cm / 128cm / 2.4kg"          one weight under a 중량 head
# Not a bare headline ("2.3kg 초경량"): a comparison graphic sets the old model's weight beside it (4859779345).
# The stand-bag 100 review (2026-11-27): the label with a particle, "무게는 2 KG 입니다." (4814816290), "무게가
# 2kg(4.5파운드)에 불과한" (12978104960), never "무게가 1kg 가벼워진"; pounds after the label, "무게 | 6.5파운드" (OGIO
# 6316304324, typed "무게" over "6.5파운드", joined_lines); a kg right after its pound value, "*5.5lbs,약 2.49kg"
# (8865393860); one kg on a spec line of the bag's words, "5분할/7포켓/2.8kg" (Titleist 13393176274)
_OWN_LABELLED = re.compile(r"(?:무게|중량|weight)\s*(?:가|는|은|이)?\s*(?:\(\s*k?g\s*\))?\s*[:：/|\-]?\s*(?:약\s*)?" + _NUM
                           + r"\s*(kg|㎏|lbs?|pounds?|파운드|g)(?![a-z])"
                           # not a difference: "무게가 1kg 가벼워진", "2kg 더 가벼워", "1.5kg 이상 줄였" (the review's reviewer)
                           r"(?!\s*(?:더|이상|정도|가량|나|이나|씩)?\s*(?:경량화|가벼|감소|줄|낮))", re.I)
_OWN_BEFORE = re.compile(_NUM + r"\s*(kg|㎏|g)\s*\(?[^)]{0,12}(?:무게|중량)\s*포함", re.I)
_OWN_LB_KG = re.compile(_LB_RE.pattern + r"\s*[,/(（]?\s*(?:약\s*)?" + _NUM + r"\s*(?:kg|㎏)(?![a-z])", re.I)
_OWN_SIZE_ROW = re.compile(r"크기|치수|사이즈|규격|size|\d\s*cm", re.I)
# a spec line of the bag's words with the kg as a cell of its own: "5분할/7포켓/2.8kg"; not the headline "2.3Kg
# 경량14구 넉넉한 수납" (4859779345) nor "#2.2kg초경량"
_OWN_SPEC_ROW = re.compile(r"\d\s*(?:분할|구|포켓|way)(?![가-힣a-z])|인치|inch", re.I)
_OWN_KG_CELL = re.compile(r"(?:^|[/|,·])\s*(?:약\s*)?" + _NUM + r"\s*(?:kg|㎏)\s*(?:$|[/|,·])", re.I)
_OWN_HEAD = re.compile(r"(?:무게|중량|weight)", re.I)
# the size of a stand bag in W / H / D cells: "H : 88cm W : 24cm D : 36cm" (13643783678)
_AXIS_CELLS = re.compile(r"(?<![A-Za-z])[WHDL]\s*[:：]?\s*" + _NUM + r"\s*cm", re.I)


# 2026-11-28 (Golf Travel Covers, 50002793, the pilot of 30: 9 of 30 covers kept the default weight though the page
# states it). The core read a 무게 / 중량 row only with a kg value; a soft cover weighs 350-1300 g and is written in
# grams. In a category of OWN_ITEM (its band: the row's plausible product_weight_g) the core also reads the item's
# own weight, in g or kg, inside the band, in these forms (elsewhere a labelled gram is often a part's or one of a
# set's: a junior set's club "약 306g", a glove's "중량:28g", a chipper's "총중량 / 442g / 448g"; the shop's 85 other
# products it would read stay as they were):
#   "무게:약624g" (8311105370), "중량 / 640g" (11178849743), "무 / 게 / 775g" (10655682668)   the label, then grams
#   "제조사: / (주)케이리딩스 / 중량:403g" (4729754555)                    the label at the head of a later cell
#   "항공커버 중량" over "910g (±0.3g)" (10613233219)                       a label row, the value alone below it
#   "Details" / "•55.9cm(W) × 132.1cm(H)" / "0.6kg" (5034331094)           a value alone under a spec header
#   "가로50×세로129×폭25cm/870g" (10337628864)                               a weight right after a size triple
#   "초경량(520g)으로 가볍지만" (9440018039)                                 a weight in brackets after 경량
# Never fabric weights ("180g/㎡", "gsm"), a difference ("200g 가벼워진", "기존 대비"), a label inside a word
# ("무게감", "무게중심", "가벼운중량"), nor a value more than 3 rows under its header.
_G_NUM = r"(\d{1,2},\d{3}|\d{1,5}(?:\.\d{1,2})?)"                     # "1,280", "640", "0.6"
_G_UNIT = r"\s*(kg|㎏|g|그램)(?![a-z])(?!\s*/\s*(?:㎡|m2|m²|yd|평))"
_G_LESS = r"(?!\s*(?:더|이상|정도|가량|씩)?\s*(?:경량화|가벼|감소|줄|낮|차이))"
_G_LABEL = r"(?:무\s*게|중\s*량|weight)(?!\s*(?:감|중심|배분|분산|제한))"
_G_CELL = re.compile(r"(?:^|/|\||•|·)\s*[-•·*]?\s*(?:총\s*)?(?:제품|본품|상품)?\s*" + _G_LABEL
                     + r"\s*(?:\(\s*k?g\s*\))?\s*[:：/|]?\s*(?:약\s*)?" + _G_NUM + _G_UNIT + _G_LESS, re.I)
_G_LABEL_ROW = re.compile(r"^[^\d]{0,16}" + _G_LABEL + r"\s*(?:\(\s*k?g\s*\))?\s*[:：]?\s*$", re.I)
_G_VALUE_ROW = re.compile(r"\s*[-•·*]?\s*(?:약\s*)?" + _G_NUM + _G_UNIT
                          + r"\s*(?:[(（]\s*[±+\-~]?\s*[\d.]+\s*(?:k?g|%)\s*[)）])?\s*", re.I)
_G_SPEC_HEAD = re.compile(r"\s*(?:details?|specifications?|specs?|제품\s*사양|상세\s*(?:정보|스펙|사양)|사양)\s*", re.I)
_G_AFTER_SIZE = re.compile(r"^\s*[/,]\s*(?:약\s*)?" + _G_NUM + _G_UNIT + _G_LESS, re.I)
_G_LIGHT = re.compile(r"경\s*량\s*[(（]\s*(?:약\s*)?" + _G_NUM + _G_UNIT + r"\s*[)）]", re.I)
_G_COMPARE = re.compile(r"대비|보다|기존|타사|줄였|감소|차이")
G_HEADER_ROWS = 3
# ---- one piece's weight (2026-12-06, the candles of 50003353, the owner: the piece's weight and box are the source
# of the sets made of it, set_pricing.carton). A candle page writes its piece's weight in grams: under a label
# ("무게-80g", "용량 / 약53g", "VOLUME / 9.50z | 270g", "Weight / 425/518 g": two values, "용량 / 60g x 2": 120 g),
# by its size ("S size 45g / 폭5.5cm높이8cm", "SIZE 5.5cm X 8cm X 5.5cm/110g", "5cm X 5cm /55g"), or before its sizes
# ("150g / 폭5cm / 높이9.5cm"). Not a range ("중량 1~1000g", the notice's template), a label's own net weight
# ("ET WT 0.95 oz (27g)", no label of ours), a wick's 5 mm. Several weights a page does not bind to the variants are
# parts of a set, shapes or the brand's other sizes: one_piece_weight drops them, the default stands (a
# seller's set's parts are summed apart: set_parts, 2026-12-10). By Naver leaf
# category id -> the piece's band in grams. 2026-12-11, Choux Home Scents (the six leaves of
# shop_pricing.CHOUX_HOME_SCENTS): a 3-15 g paper tag or sachet to a 400 g potpourri box, so 2-1500 g (the rows'
# plausible product band in category_measures.json); a wax tablet's and a refill's own grams count there
# (transform._OWN_G_NOT_SCENT); the title's and the variant's one-digit grams too (transform._OWN_G_SCENT).
# 2026-12-12 (the Tapers pilot's weights): from 10 g, the row's plausible product floor (category_measures.json) and
# the tealight kind's low; a mini candle "용량" over "약 10g" (Siwolhyang 11084084220), a tealight "중량 : 약 15g"
# (9755209294), a 소 taper "소 / 약 18g" beside its 대 "약 35g" (5868798497) were refused under the old 20
PIECE_G: dict[str, tuple[float, float]] = {"50003353": (10, 3000),
                                           # candle holders, plates, trays (2026-12-11, A1: a 5 g coaster
                                           # to a 3 kg brass candelabra; sold in sets of one piece)
                                           "50003354": (5, 3000),
                                           **{leaf: (2, 1500) for leaf in ("50003356", "50000968", "50003357",
                                                                          "50002677", "50002682", "50006997")}}
_PIECE_LABEL = re.compile(r"무\s*게|중\s*량|용\s*량|(?<![a-z])(?:weight|volume)(?![a-z])", re.I)
# not a tolerance in brackets, "중량210g (±10g)" (Honey Flamingo 13229236151, 2026-12-12); a bare "±23g" is about 23 g
# (Lemier 12172498315)
# an x right after the g with a digit after it is the count ("중량:23gX7개입", "23gx7": Honey Flamingo 8895581188, 2026-12-10,
# the Sculptural 100 review); the fact keeps its `times` (read_rows), so a pack of as many pieces reads its piece
_PIECE_VALUES = re.compile(r"(?<![\d.~])(?<![(（]±)(?<![(（]\s±)(\d{1,4}(?:\.\d)?(?:\s*/\s*\d{1,4}(?:\.\d)?)*)\s*(?:g|그램)(?![a-wyz]|x(?!\s*\d))"
                           r"(?:\s*[x×*]\s*(\d{1,2})(?!\s*(?:\d|cm|mm|g)))?", re.I)
# or after a "Size:" row's unitless sides ("Size: 지름8/높이8/125g", 11678253813, 2026-12-10)
_PIECE_BY_SIZE = re.compile(r"(?:(?<![a-z])(?:[sml]\s*)?size\s*|(?:cm|mm)\s*/\s*|(?<![a-z])size\s*[:：][^/]{0,40}/\s*)"
                            r"(\d{1,4}(?:\.\d)?)\s*g(?![a-z])", re.I)
# a name may come first and the slash go ("마멋캔들 52g 폭3.5cm", "...85g 폭..": the Sculptural 100 review, 2026-12-10)
_PIECE_BEFORE_SIZE = re.compile(r"^(?![^\d/]*(?:세트|셋트|set))[^\d/]{0,16}?(\d{1,4}(?:\.\d)?)\s*g\s*(?:/\s*)?(?:폭|높이|지름|직경|가로|세로|size)", re.I)
# a weight's label alone over its value: "Weight" over "320g 내외" (NOO 416710467, the Sculptural pilot 2026-12-10),
# a table's head "무게(g)" over "• 뽀글곰 ±155" (Raon Mood 8483705288)
# "캔들 중량 (±g)" (Pepe Mood 4251049694, 5142957966, 2026-12-10)
# a label in brackets, "[ 무게 ]" over "45g" (Dear My Candle 10840740120, 5938603216, 2026-12-12)
_PIECE_HEAD = re.compile(r"^\s*[\[【]?\s*(?:캔들|제품|상품)?\s*(?:무\s*게|중\s*량|weight)\s*(?:[(（]\s*±?\s*g\s*[)）])?\s*[\]】]?"
                         r"\s*[:：]?\s*$", re.I)
# a weight with no unit beside its label, under the size row ("Dimensions / 10 x 10 x 9 cm" over "Weight / 635":
# Vermeer 8581301025, 8581318530, 8581303898, 2026-12-10); a golf shaft's "중량 / 95" has no size row over it
_PIECE_BARE = re.compile(r"^\s*(?:무\s*게|중\s*량|weight)\s*[/:：|]\s*(?:약\s*)?(\d{2,3}(?:\.\d)?)\s*$", re.I)
# the same row whose serif "g" is a cell of its own read as "8" ("Weight / 351 / 8", "Weight / 460 / 8": Vermeer
# 8581360018, 8581326666, 2026-12-10, the Sculptural 100 review): the row's confidence is its weakest cell, that "8"
# (0.781, 0.568); the label and the digits read 0.998/0.997 and 0.998/1.0 in the same engine's cells on the cached
# images. Only this shape, under a size row, passes read_rows' confidence gate (PIECE_G: candles only, never golf)
_PIECE_BARE_G = re.compile(r"^\s*weight\s*/\s*(\d{3})\s*/\s*8\s*$", re.I)
# and a note in brackets after the value, "약 15g (1구,용기제외)" (one tealight without its cup, 4587999717, 2026-12-12)
_PIECE_UNDER = re.compile(r"^[^\d]{0,12}?(?:±|약)?\s*(\d{1,4}(?:\.\d)?)\s*(?:g|그램)?\s*(?:내외|정도|가량|전후)?"
                          r"\s*(?:[(（][^()（）]{1,12}[)）])?\s*$", re.I)
# "용량" alone over "약 45g" (2026-12-11, the Gifts pilot review: Siwolhyang 11635666303's typed 컬러 / 용량 / 크기 /
# 성분 / 구성 block, each label on its own line over its value): a volume label gives a weight only with its "g"
# (a 용량 is often ml); one value under it, as under _PIECE_HEAD
_PIECE_VOL_HEAD = re.compile(r"^\s*(?:캔들|제품|상품)?\s*용\s*량\s*[:：]?\s*$")
_PIECE_UNDER_G = re.compile(r"^\s*(?:±|약)?\s*(\d{1,4}(?:\.\d)?)\s*(?:g|그램)\s*(?:내외|정도|가량|전후)?\s*$", re.I)
# a box under its label (2026-12-10, the Sculptural 100 review): "PACKAGE" alone over "138  x 81  x 40 (mm)" (Honey
# Flamingo 8895581188; "105  x 105  x 77 (mm)", 13762507811, 13762515233) is the package's three sides. Candles
# only (PIECE_G), the label row nothing but the word, the box row nothing but the sides and their unit in brackets;
# "PACKAGE" over "기본패키지" or a sentence (the same seller's other images) gives nothing. The box row may be read
# down to BOX_CONF under a label read at NUMBER_CONF (2026-12-10: 13762515233's "105 × 105 × 77 (mm)" at 0.895, the
# same row as its sibling 13762507811's at 0.912): the whole row's shape and its label check the read; it is worth
# confidence 3, not 4, and MAX_RATIO still refuses a misread digit far from the default
BOX_CONF = 0.85
_BOX_LABEL = re.compile(r"^\s*package\s*$", re.I)
_BOX_ROW = re.compile(r"^\s*" + _NUM + r"\s*[x×X*]\s*" + _NUM + r"\s*[x×X*]\s*" + _NUM + r"\s*[(（]\s*(mm|cm)\s*[)）]\s*$",
                      re.I)


# 2026-12-11 (the Gifts pilot review): a numbered heading of the gift package alone, one sentence under it, then
# its box "가로22×세로17.5x높이7(cm)" (Honey Flamingo 10899136809: "4.선물패키지" / "고급스러운 선물용 패키지입니다."):
# the same box; the sentence holds no digit, the axes are named in the order 가로, 세로, 높이
_BOX_HEADING = re.compile(r"^\s*(?:\d{1,2}\s*[.)]\s*)?(?:선물\s*용?\s*)?(?:패키지|package)\s*$", re.I)
_BOX_AXES_ROW = re.compile(r"^\s*가로\s*" + _NUM + r"\s*[x×X*]\s*세로\s*" + _NUM + r"\s*[x×X*]\s*높이\s*" + _NUM
                           + r"\s*[(（]\s*(mm|cm)\s*[)）]\s*$", re.I)


def _labelled_box(rows: list[str], i: int) -> list[float] | None:
    """The sides of a box row under its bare "PACKAGE" label (_BOX_LABEL, _BOX_ROW), or two rows under a gift
    package's heading (_BOX_HEADING, a sentence between), longest first, in mm."""
    m = _BOX_ROW.match(rows[i]) or _BOX_AXES_ROW.match(rows[i])
    if not m or not i or not (_BOX_LABEL.match(rows[i - 1])
                              or i >= 2 and _BOX_HEADING.match(rows[i - 2]) and not re.search(r"\d", rows[i - 1])):
        return None
    scale = 1 if m.group(4).lower() == "mm" else 10
    return sorted((_num(m.group(k)) * scale for k in (1, 2, 3)), reverse=True)
# ---- a size's weight (2026-12-10, the Sculptural 100 review): a size list names each size's grams, the size word
# its row's segment: "캔들 중량 (±g)" / "소 : 170" / "중 : 290" / "대 : 385" (Pepe Mood 5142957966, 5972901517; a
# row without its unit only under a _PIECE_HEAD and the list's rows before it), "중량 (±g)" / "S : 65" / "L : 180"
# (7911822648), "용량 / 크기" / "소 / 약 75g / 약 3.2*12cm" (Siwolhyang 3869193072, 7300453104, 4688470899). A list
# with one row out of the band ("소 / 약 18g" over "대 / 약 35g", 5868798497) is read not at all. Not "소 : 지름 7
# 높이 9", "S : 1시간 이내". SIZE_WORDS: an option's size word -> its spellings (names_value, sizes=True).
SIZE_WORDS: dict[str, tuple[str, ...]] = {"s": ("s", "small", "스몰"), "m": ("m", "medium", "미디움", "미디엄"),
                                          "l": ("l", "large", "라지"), "xl": ("xl",), "소": ("소",), "중": ("중",),
                                          "대": ("대",)}
_SIZE_ROW = re.compile(r"^\s*[-•·*]?\s*(xl|[sml]|소|중|대|small|medium|large)\s*(?:사이즈|size)?\s*[:：/|]\s*"
                       r"(?:약\s*)?(\d{1,4}(?:\.\d)?)\s*(g|그램)?(?![\d.a-z])\s*(?:[/|].*)?$", re.I)
# a table's row of gram cells under its column heads, a confident row of as many cells up to 2 rows above it:
# "[SINGLE WICK] / [MULTI WICK]" over "410g / 520g" (Honey Flamingo 8890681880; 2026-12-10, the Sculptural 100
# review; an OCR row of junk between them, "C / {" at 0.52, is no head)
_GRAM_CELLS = re.compile(r"^\s*(?:약\s*)?\d{1,4}(?:\.\d)?\s*g\s*(?:/\s*(?:약\s*)?\d{1,4}(?:\.\d)?\s*g\s*)+$", re.I)
_CELL_SPLIT = re.compile(r"\s*/\s*")


def _gram_cells(readable: list[tuple[int, str]], ri: int, confs: list[float],
                band: tuple[float, float]) -> list[tuple[str, float]]:
    """A row of gram cells (_GRAM_CELLS) under its column heads: (head cell, grams) per cell in the band; [] when no
    confident row of as many cells, each naming words and none a weight, stands up to 2 readable rows above."""
    i, row = readable[ri]
    if not _GRAM_CELLS.match(row):
        return []
    cells = _CELL_SPLIT.split(row.strip())
    for k, head in reversed(readable[max(0, ri - 2):ri]):
        heads = _CELL_SPLIT.split(head.strip())
        if confs[k] >= NUMBER_CONF and len(heads) == len(cells) and not _GRAM_CELLS.match(head) \
                and all(re.search(r"[A-Za-z가-힣]{2}", h) for h in heads):
            return [(h.strip(), g) for h, c in zip(heads, cells)
                    if _in(g := _num(re.findall(r"\d{1,4}(?:\.\d)?", c)[0]), band)]
    return []


def size_word(value: str) -> str | None:
    """An option value's size word (SIZE_WORDS): "소 (7x9cm)" 소, "S사이즈" s, "Large" no (a spelling, not a word)."""
    head = re.sub(r"\s*(?:사이즈|size)\s*$", "", re.sub(r"\([^)]*\)", " ", value).strip(), flags=re.I).strip().lower()
    return head if head in SIZE_WORDS else None


def _size_rows(readable: list[tuple[int, str]], band: tuple[float, float]) -> dict[int, tuple[str, float]]:
    """The size list rows to read (see _SIZE_ROW), by their row -> (the size word, grams): a row with its unit, or
    one without under a _PIECE_HEAD and the list's rows; a run of size rows with one out of the band: none of it."""
    out: dict[int, tuple[str, float]] = {}
    run: list[tuple[int, str, float, bool]] = []
    headed = False
    for i, row in readable + [(-1, "")]:
        m = _SIZE_ROW.match(row) if i >= 0 else None
        if m:
            run.append((i, m.group(1), _num(m.group(2)), bool(m.group(3)) or headed))
            continue
        if run and all(_in(g, band) for _, _, g, _ in run):
            out.update({i0: (w, g) for i0, w, g, ok in run if ok})
        run = []
        headed = bool(_PIECE_HEAD.match(row))
    return out


def _piece_grams(row: str, band: tuple[float, float], above: str = "", below: str = "") -> list[float]:
    """One piece's weights a row states, in grams, inside the band (see PIECE_G); `above`, `below`: the rows around
    it. Under a lone label only one value: two ("행운곰 / 약 50g" over "행운부적 / 약 70g", Siwolhyang 11282571442) are
    a set's parts. "60g x 2" is 120 (its count: _piece_grams_times)."""
    return [g for g, _ in _piece_grams_times(row, band, above, below)]


def _piece_grams_times(row: str, band: tuple[float, float], above: str = "",
                       below: str = "") -> list[tuple[float, int]]:
    """_piece_grams with each value's count: "중량:23gX7개입" (161, 7), "용량 / 60g x 2" (120, 2), "무게-80g" (80, 1)."""
    if _PIECE_HEAD.match(above) and (under := _PIECE_UNDER.match(row)):
        return [(g, 1) for g in [_num(under.group(1))] if _in(g, band)] if not _PIECE_UNDER.match(below) else []
    if _PIECE_VOL_HEAD.match(above) and (under := _PIECE_UNDER_G.match(row)):
        return [(g, 1) for g in [_num(under.group(1))] if _in(g, band)] if not _PIECE_UNDER.match(below) else []
    if _SIZE_WORD.search(above) and (bare := _PIECE_BARE.match(row) or _PIECE_BARE_G.match(row)):
        return [(g, 1) for g in [_num(bare.group(1))] if _in(g, band)]
    label = _PIECE_LABEL.search(row)
    found: list[tuple[float, int]] = []
    if label:
        for m in _PIECE_VALUES.finditer(row[label.end():]):
            times = int(m.group(2)) if m.group(2) else 1
            found += [(_num(v) * times, times) for v in m.group(1).split("/")]
    if not found:
        found = [(_num(m.group(1)), 1) for m in _PIECE_BY_SIZE.finditer(row)]
    if not found and (before := _PIECE_BEFORE_SIZE.match(row)):
        found = [(_num(before.group(1)), 1)]
    return [(g, t) for g, t in found if _in(g, band)]


def _column_facts(where: dict[str, Any], rows: list[str], i: int, sep: str, gs: list[float],
                  band: tuple[float, float], weight_rows: list[int]) -> list[dict[str, Any]]:
    """A grid of designs side by side (2026-12-10, the Sculptural 100 review): "001소냥-1호 / 002소냥-2호 /
    003소냥-3호" over "사이즈:... / ..." over "중량:±23g / 중량:±32g / 중량:±32g" (Lemier 12172498315, 12172901116,
    12172930680). The weight row's cells, one weight each, and as many cells in the rows above it (inside the label
    window, never past the block's previous weight row), one of them naming words: one fact per column, its cells
    top to bottom as its `segment` (bind_weights: same_row) and `column`. Else none: one fact per weight, labelled."""
    cells = rows[i].split(sep)
    if len(gs) < 2 or len(cells) != len(gs) or any(len(_piece_grams(c, band)) != 1 for c in cells):
        return []
    lo = max([i - LABEL_ROWS] + [r + 1 for r in weight_rows if r < i])
    above = [r.split(sep) for r in rows[max(0, lo):i]]
    above = [c for c in above if len(c) == len(cells)]
    if not any(_names_words(c[k]) for c in above for k in range(len(cells))):
        return []
    return [{**where, "g": g, **({"times": t} if t > 1 else {}),
             "segment": " ".join([c[k].strip() for c in above] + [cells[k].strip()]), "column": True}
            for k in range(len(cells)) for g, t in [_piece_grams_times(cells[k], band)[0]]]


def one_piece_weight(facts: dict[str, Any]) -> dict[str, Any]:
    """The facts without their product weights when they are more than one weight (SAME_WEIGHT apart): a piece
    category's page that does not bind them to the variants (PIECE_G)."""
    return {**facts, "product_weights": []} if len(distinct_weights(facts)) > 1 else facts


# ---- a seller's set of named parts (2026-12-10, the Sculptural 100 review): one_piece_weight drops two weights it
# cannot bind, and a seller's set stayed on the 400 g default where its page names every part. The tables of its
# parts, each part {name, g, quote} (transform._parts_sum adds up the ones the set holds):
#   "무게(g)" / "• 큐브 ±130" / "• 오각뿔 ±135" / "• 계단 ±130"            a weight head, then a part per row (Raon
#   "용량" / "러브 곰돌이 캔들 / 약 50g" / "미니 큐브 캔들 / 약 35g"        Mood 6708429357; Siwolhyang 10189893297;
#   "용량" / "러브 곰돌이 캔들" / "약 50g" / ...                          a name row over its value row
#   "만세곰 / 크기:48 x 57 x 38(mm)/중량:39g" / "가면곰 / ...중량:34g"       named rows (Lazyscents 11915493428)
#   "미니 여인조각상" / "가로 5cm 높이 9.4cm / 무게 45g" ... "납작조각캔들"   a heading over its weight row (Dear My
#                     / "... / 무게 65g"                                   Candle 7927964854)
#   "크기 :산타 캔들 지름 ±5 x 9.5/55g" / "눈사람 캔들 지름 ±4 x 11/83g"   a name, its sides, "/" its weight (비현
#                                                                         10941377559; 2026-12-10, the Sculptural
#                                                                         100 review)
#   "[일하기 싫은 루돌프]" / "가로7.5cm세로4cm높이 3.5cm" / "무게-35g"      a heading, its size row, its weight row
#                                                                         (Yeseoldam 12665392988, the same review)
# and `each`: "무게 -개당54g" (Yeseoldam 13800128701, one piece of "하트 캔들 2종 세트"). A table of one part, a
# value outside the band, two rows of one name: none; a heading over a size row and no weight in a run of headings
# (Yeseoldam 11048116656's "[석고받침]" beside its weighed snowmen) leaves the run no table: the set holds a part
# the page does not weigh. A table alone says nothing of a set: one shape per variant reads the same;
# transform._parts_sum decides.
_PART_HEAD = re.compile(r"^\s*[\[(]?\s*(?:캔들|제품|상품)?\s*(?:무\s*게|중\s*량|용\s*량|weight)\s*"
                        r"(?:[(（]\s*±?\s*g\s*[)）])?\s*[\])]?\s*[:：]?\s*$", re.I)
_PART_NAME = r"([^\d:：/|\-±~()（）]{1,20}?)"
# a part's qualifier in brackets after its name, "트리캔들(5단) / 약 40g" (Siwolhyang 4688327844, 2026-12-12): out of the
# name; never a size ("(소)", "(L)": the variant picks by it), a count or a unit ("(2개)", "(100g)", "(6mm)")
_PART_QUALIFIER = (r"(?:\s*[(（](?![^()（）]*(?:\d\s*(?:개|입|p|pcs|ea|g|ml|mm|cm)|세트|셋트|set))(?!\s*(?:소|중|대|미니|빅|[SML])\s*[)）])"
                   r"[^()（）]{1,8}[)）])?")
_PART_ROW = re.compile(r"^\s*[•·*\-]?\s*" + _PART_NAME + _PART_QUALIFIER
                       + r"\s*[:：/\-]?\s*(?:±|약)?\s*(\d{2,4}(?:\.\d)?)\s*(?:g|그램)?"
                       r"\s*(?:내외|정도|가량)?\s*$", re.I)
_PART_NAME_ROW = re.compile(r"^\s*[•·*\-]?\s*([^\d]{2,20}?)\s*$")
_PART_VALUE_ROW = re.compile(r"^\s*(?:±|약)?\s*(\d{2,4}(?:\.\d)?)\s*(?:g|그램)\s*(?:내외|정도|가량)?\s*$", re.I)
_PART_NAMED = re.compile(r"^\s*[•·*\-]?\s*" + _PART_NAME + r"\s*[:：/]\s*(?=.*(?:\d\s*\)?\s*(?:cm|mm)|무게|중량))"
                         r".*?(?<![\d.])(\d{2,4}(?:\.\d)?)\s*g\s*$", re.I)
_PART_WEIGHT_ROW = re.compile(r"(?:무\s*게|중\s*량|(?<![a-z])weight\.?)\s*[:：\-/]?\s*(?:약\s*)?(\d{2,4}(?:\.\d)?)\s*g\s*$",
                              re.I)
# 2026-12-11 (the Gifts pilot review). A row of several parts, each its name, its sides and its grams: "사이즈/용량
# 캔들5*5*4.5cm/53g 글라스돔 10*10*9.5cm/251g" (12426503876), one part a row: "신부님 4.0cm X 3cm X 5.6cm / 28g"
# (11626285975); each part keeps its sides (`mm`, longest first). A part named before its grams and its sides:
# "미니 캐니스터 캔들(럭키참)90g 폭6cm / 높이6cm" over "클로버 캔들 / 60g폭5cm / 높이5cm" (11457589242), never a
# set's own row ("세트 300g 폭8cm"). A heading "brand / name" names its last cell ("cellarmoon / Teddy bear candle",
# over "Size. / W 6.5cm * H 9.5cm" and "Weight. / 140g": Cellarmoon 9430649140).
_SIDE = r"(\d{1,3}(?:\.\d)?)\s*(?:cm|mm)?"
_PART_SIDED = re.compile(r"([가-힣A-Za-z][^\d/|:：]{0,19}?)\s*" + _SIDE + r"\s*[x×X*]\s*" + _SIDE
                         + r"(?:\s*[x×X*]\s*" + _SIDE + r")?\s*(cm|mm)\s*/\s*(?:약\s*)?(\d{2,4}(?:\.\d)?)\s*g(?![a-z])",
                         re.I)
# A row whose sided cells name a variant's choice or its packaging, not a set's part ("캔들 단품 8x8x9cm/200g 선물 박스
# 포함 10x10x12cm/350g", "향 A 7x7x8cm/200g 향 B 7x7x8cm/200g"): no parts (2026-12-11, the review of the sided rule).
_PART_OPTION_NAME = re.compile(r"단품|포함|박스|패키지|케이스|쇼핑백|옵션|선택|타입|(?<![a-z])(?:box|package|option|type)(?![a-z])"
                               r"|^\s*(?:향|scent)\s*[A-Za-z0-9]?\s*$|^\s*[A-Za-z]\s*$", re.I)
_PART_SIDED_LABEL = re.compile(r"^\s*(?:(?:사이즈|크기|size)\s*/?\s*)?(?:(?:용\s*량|무\s*게|중\s*량)\s*)?", re.I)
_PART_BEFORE_SIZE = re.compile(r"^\s*[•·*\-]?\s*([^\d/|:：()（）]{2,20}?)\s*(?:[(（][^\d()（）]{1,10}[)）])?\s*/?\s*"
                               r"(\d{2,4}(?:\.\d)?)\s*g\s*/?\s*(?:폭|높이|지름|직경|가로|세로)", re.I)
_PART_SET_NAME = re.compile(r"세트|셋트|(?<![a-z])set(?![a-z])", re.I)
_PART_SIZED = re.compile(r"^\s*(?:(?:크기|사이즈|size)\s*[|:：]?\s*)?" + _PART_NAME
                         + r"\s+(?:지름|직경|가로|세로|높이|폭)\s*[:：]?\s*±?\s*\d[^/]*/\s*(?:약\s*)?(\d{2,4}(?:\.\d)?)\s*g\s*$",
                         re.I)
_PART_SIZE_ROW = re.compile(r"\d\s*(?:cm|mm)", re.I)
_PART_LABEL = re.compile(r"무\s*게|중\s*량|용\s*량|크기|사이즈|규격|치수|가로|세로|높이|폭|지름|직경|소재|성분|구성|"
                         r"연소|원산지|제조|주의|안내|참고|weight|size|volume|material|color|컬러|색상", re.I)
_EACH_G = re.compile(r"개당\s*(?:약\s*)?(\d{2,4}(?:\.\d)?)\s*g(?![a-z])", re.I)
# "각" (each) after the candle word, under a 용량 / 무게 / 중량 label: "용량" over "캔들 각 약 60g" (Siwolhyang 11088527517,
# 11084181140, 2026-12-12); never inside a word (사각, 라이각), a range, ml or mm
_EACH_GAK = re.compile(r"^\s*(?:캔들|candle)\s*각\s*(?:약\s*)?(\d{2,4}(?:\.\d)?)\s*g(?![a-z])(?!\s*[~\-])\s*$", re.I)
PART_GAP = 8          # a heading over its weight row: the next part's heading at most this many rows on


def _set_part(name: str, g: float, quote: str) -> dict[str, Any]:
    return {"name": name.strip(" •·*-[]"), "g": g, "quote": quote}


def _table(parts: list[dict[str, Any]], band: tuple[float, float]) -> list[dict[str, Any]] | None:
    """Two parts or more, each of its own name, each in the band; None: no table."""
    names = [p["name"] for p in parts]
    if len(parts) < 2 or len(set(names)) != len(names) or any(not _in(p["g"], band) for p in parts) \
            or any(not n or _PART_LABEL.search(n) for n in names):
        return None
    return parts


# a weight head with its first part on its own line, the next parts below (2026-12-12, the Tapers pilot of 5: Offord
# 11114691382 "·중량:머랭트리 약25g / 눈사람약20g", a tree and a snowman read as the tree's 25 g): the head and the part
# as two rows
_PART_HEAD_INLINE = re.compile(r"^\s*[•·*\-]?\s*(?:무\s*게|중\s*량)\s*[:：]\s*(.+)$")


def _head_split(rows: list[str]) -> list[str]:
    out: list[str] = []
    for i, row in enumerate(rows):
        m = _PART_HEAD_INLINE.match(row)
        if m and _PART_ROW.match(m.group(1)) and i + 1 < len(rows) and _PART_ROW.match(rows[i + 1]):
            out += ["중량", m.group(1).strip()]
        else:
            out.append(row)
    return out


def set_parts(lines: list[str], band: tuple[float, float]) -> dict[str, Any]:
    """The parts' tables the rows state (see above) -> {"tables": [[{name, g, quote}, ...], ...], "each": [g, ...]}."""
    rows = _head_split([str(r).strip() for r in lines])
    tables: list[list[dict[str, Any]]] = []
    for i, row in enumerate(rows):                      # a weight head, then a part per row (or per two rows)
        if not _PART_HEAD.match(row):
            continue
        parts, j = [], i + 1
        while j < len(rows):
            if (m := _PART_ROW.match(rows[j])) and m.group(1).strip(" •·*-") and not _PART_LABEL.search(m.group(1)):
                parts.append(_set_part(m.group(1), _num(m.group(2)), rows[j]))
                j += 1
            elif j + 1 < len(rows) and (n := _PART_NAME_ROW.match(rows[j])) and not _PART_LABEL.search(n.group(1)) \
                    and (v := _PART_VALUE_ROW.match(rows[j + 1])):
                parts.append(_set_part(n.group(1), _num(v.group(1)), f"{rows[j]} / {rows[j + 1]}"))
                j += 2
            else:
                break
        if (t := _table(parts, band)) is not None:
            tables.append(t)
    named = [(i, _set_part(m.group(1), _num(m.group(2)), row)) for i, row in enumerate(rows)
             if (m := _PART_NAMED.match(row) or _PART_SIZED.match(row) or _PART_BEFORE_SIZE.match(row))
             and not _PART_LABEL.search(m.group(1)) and not _PART_SET_NAME.search(m.group(1))]  # named rows
    for i, row in enumerate(rows):                      # parts with their sides (2026-12-11)
        sided = [{**_set_part(_PART_SIDED_LABEL.sub("", m.group(1)), _num(m.group(6)), row),
                  "mm": sorted((_num(m.group(k)) * (10 if m.group(5).lower() == "cm" else 1)
                                for k in (2, 3, 4) if m.group(k)), reverse=True)}
                 for m in _PART_SIDED.finditer(row)]
        if any(not p["name"] or _PART_SET_NAME.search(p["name"]) or _PART_OPTION_NAME.search(p["name"]) for p in sided):
            continue
        if len(sided) >= 2 and (t := _table(sided, band)) is not None:
            tables.append(t)
        elif len(sided) == 1 and not any(k == i for k, _ in named):
            named.append((i, sided[0]))
    named.sort(key=lambda found: found[0])
    headed: list[tuple[int, dict[str, Any]]] = []
    unweighed: list[int] = []
    for i, row in enumerate(rows[:-1]):                 # a heading, its weight (on its size row or under it)
        n = _PART_NAME_ROW.match(row) or (_PART_NAME_ROW.match(row.rsplit(" / ", 1)[-1]) if " / " in row else None)
        if not n or _PART_LABEL.search(n.group(1)):
            continue
        if w := _PART_WEIGHT_ROW.search(rows[i + 1]):
            headed.append((i, _set_part(n.group(1), _num(w.group(1)), f"{row} / {rows[i + 1]}")))
        elif _PART_SIZE_ROW.search(rows[i + 1]) and not re.search(r"\d\s*g(?![a-z])", rows[i + 1], re.I):
            if i + 2 < len(rows) and (w := _PART_WEIGHT_ROW.match(rows[i + 2])):
                headed.append((i, _set_part(n.group(1), _num(w.group(1)), f"{row} / {rows[i + 1]} / {rows[i + 2]}")))
            else:
                unweighed.append(i)     # a part sized, not weighed (2026-12-10, the Sculptural 100 review)
    for found, gap in ((named, 2), (headed, PART_GAP)):
        run: list[dict[str, Any]] = []
        first = found[0][0] if found else 0
        for k, (i, part) in enumerate(found):
            run.append(part)
            if k + 1 == len(found) or found[k + 1][0] - i > gap:
                whole = found is not headed or not any(first < u <= i + gap for u in unweighed)
                if whole and (t := _table(run, band)) is not None:
                    tables.append(t)
                run = []
                first = found[k + 1][0] if k + 1 < len(found) else 0
    each = [g for r in rows for m in _EACH_G.finditer(r) if _in(g := _num(m.group(1)), band)]
    each += [g for k, r in enumerate(rows) if k and _PART_HEAD.match(rows[k - 1]) and (m := _EACH_GAK.match(r))
             and _in(g := _num(m.group(1)), band)]
    return {"tables": tables, "each": list(dict.fromkeys(each))}


OWN_ITEM: dict[str, tuple[float, float]] = {"50002793": (300, 6000), "50002790": (400, 3500),   # Naver leaf
                                             "50002814": (40, 600)}   # category id -> the item's band
# Another item's words per category (the owner 2026-11-28: yes): a row naming one, or one of the OTHER_ROWS rows above
# it, gives no own weight and no size of the product, on every path: the core's kg row ("보스턴백" over "무게 / 1.2kg",
# "무게 / 1.2kg (보스턴백)"), the own-box path (own_g: _own_weights) and the OWN_ITEM path ("보스턴백" / "Details" /
# "•55.9cm(W)" / "0.6kg", "보스턴백 사양" / "중량" / "800g"), the W / H / D cells and the size triple; one window,
# _names_other (the review of 2026-11-28: 5564175351's cross-sold half bag "무게:1.02kg" under "골프 스탠딩 하프백"
# and "골프스텐딩하프백 HB-10BK(블랙)", image 13, was read as the caddie bag's weight). Per category,
# because one item's words are another's own: a travel cover's pouch is the cover's ("무게(파우치포함) / 704g",
# 10892203225; "항공커버파우치사이즈:30cm(세로)x20cm(가로)x5cm(폭)", 9440018039 and 9440018045), so 50002793 has no
# 파우치 / pouch; a Boston-bag category would leave out 보스턴, 더플, 토트. A category not listed (or None): no guard.
# Never the category's own item's words, and every own_box and OWN_ITEM category is listed (the tests
# test_other_items_never_name_the_categorys_own_item, test_every_own_item_category_decides_its_other_items).
OTHER_ITEMS: dict[str, re.Pattern[str] | None] = {
    # the stand bags' (50002791, the pilot of 30, 2026-11-27): a Boston bag, a pouch, a shoe bag beside the bag
    "50002791": re.compile(r"보스턴|파우치|더플|슈즈\s*백|신발\s*가방|하프\s*백|토트|pouch|boston|duffel", re.I),
    # the travel covers' (50002793): the stand bags' without 파우치 / pouch, the cover's own pouch
    "50002793": re.compile(r"보스턴|더플|슈즈\s*백|신발\s*가방|하프\s*백|토트|boston|duffel", re.I),
    # the Boston bags' (50002790, 2026-11-29): a caddie, stand or half bag, a travel cover or a pouch beside the bag;
    # never 보스턴, 더플, 토트 or the shoe words: the bag's own (its shoe compartment, its shoe bag in the set)
    "50002790": re.compile(r"캐디\s*백|스탠드\s*백|하프\s*백|항공\s*커버|파우치|pouch|caddie|stand\s*bag", re.I),
    # the laser rangefinders' (50002814, 2026-11-29): the gifts beside the device (a dozen balls "볼빅 VIK3 골프공 12구",
    # a 45.9 g ball inside the device's band; a tote, a GPS watch); never its cell ("165g (배터리 포함)"), its
    # 케이스 or 파우치: the device's own
    "50002814": re.compile(r"골프\s*공|골프\s*볼|볼빅|golf\s*balls?|토트|시계|워치|watch", re.I),
}
OTHER_ROWS = 3        # the rows above a row that may name its item: a heading, a label row, a spec header (G_HEADER_ROWS)


def _names_other(rows: list[str], i: int, other_item: re.Pattern[str] | None) -> bool:
    """Row i, or one of the OTHER_ROWS rows above it (its label row, its item's heading), names another item
    (other_item: the category's OTHER_ITEMS; None: never)."""
    return bool(other_item and other_item.search(" ".join(rows[max(0, i - OTHER_ROWS):i + 1])))


def _g(m: re.Match) -> float:
    unit = m.group(2).lower()
    return float(m.group(1).replace(",", "")) * (1000 if unit in ("kg", "㎏") else 1)


def _labelled_grams(rows: list[str], i: int, triple: re.Match | None) -> list[float]:
    """The item's own weights the core reads on row i by the forms above, in grams (row i is sure)."""
    row = re.sub(r"(?<![가-힣])(무|중)\s*/\s*(게|량)(?![가-힣])", r"\1\2", rows[i])    # "무 / 게 / 775g"
    found = [_g(m) for m in _G_CELL.finditer(row)]
    if not found and (value := _G_VALUE_ROW.fullmatch(row)):
        if i and _G_LABEL_ROW.match(rows[i - 1]) or \
                any(_G_SPEC_HEAD.fullmatch(rows[k]) for k in range(max(0, i - G_HEADER_ROWS), i)):
            found = [_g(value)]
    if not found and triple and (after := _G_AFTER_SIZE.match(rows[i][triple.end():])):
        found = [_g(after)]
    if not found and not _G_COMPARE.search(row):
        found = [_g(m) for m in _G_LIGHT.finditer(row)]
    return found


def _own_weights(row: str, above: str, band: tuple[float, float]) -> list[float]:
    """Every weight a row states of an item that is its own container, in grams, inside the band (another item's
    rows never reach it: read_rows, _names_other)."""
    def grams(m: re.Match) -> float:
        unit = m.group(2).lower()
        return _num(m.group(1)) * (1 if unit == "g" else 1000 if unit in ("kg", "㎏") else LB_G)
    found = [grams(m) for m in _OWN_LABELLED.finditer(row)] + [grams(m) for m in _OWN_BEFORE.finditer(row)]
    found += [_num(m.group(2)) * 1000 for m in _OWN_LB_KG.finditer(row)     # the kg of its pounds (within 10 %)
              if abs(_num(m.group(2)) * 1000 - _num(m.group(1)) * LB_G) <= 0.1 * _num(m.group(2)) * 1000]
    kgs = [g for g in _kilograms(row, False) if _in(g, band)]
    if not found and len(kgs) == 1 and (_OWN_SIZE_ROW.search(row) or _OWN_HEAD.search(above)
                                        or _OWN_SPEC_ROW.search(row) and _OWN_KG_CELL.search(row)):
        found = kgs
    return [g for g in found if _in(g, band)]


# A typed label line with its value alone on the next line ("Item Package Dimensions L x W x H" / "38 x 4.5 x 4
# inches", 2026-11-17: a two-cell layout flattened) is one row "label | value". Not Amazon's Item Weight / 품목 무게:
# on a set's page it is often one club's weight (with C10 about 33 sets would take a club's weight). Only with
# long_units (LONG_UNITS, 50002783): the W8 review (2026-11-17) found it moved two published 50002787 junior PGM
# clubs (10259486834 $749 -> $219, 10259500908 $309 -> $209, "패키지 치수" / "100*12.5*12.5cm") outside the
# decision; widening it to another category waits for the owner. Also with own_g (50002791, the stand-bag 100
# review, 2026-11-27): OGIO 6316304324 types "치수" over "15.00인치 x 16.00인치 x 34.00인치" and "무게" over "6.5파운드".
_LABEL_LINE = re.compile(r"무게|중량|weight|mass|크기|치수|사이즈|길이|높이|가로|세로|폭(?![가-힣])|넓이|깊이|지름|직경|"
                         r"length|width|height|depth|diameter|dimensions?|size", re.I)
_NOT_JOINED = re.compile(r"item\s*weight|품목\s*무게", re.I)
_VALUE_LINE = re.compile(r"\s*(?:약\s*)?\d+(?:[.,]\d+)?\s*(?:kgs?|㎏|킬로(?:그램)?|kilograms?|kilos?|g|그램|grams?|"
                         r"lbs?|pounds?|파운드|oz|ounces?)\s*", re.I)


def joined_lines(lines: list[str]) -> list[str]:
    """The typed lines with each label line joined to the value line under it (see _LABEL_LINE)."""
    out: list[str] = []
    skip = False
    for i, line in enumerate(lines):
        if skip:
            skip = False
            continue
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        t = line.strip()
        triple = _TRIPLE_RE.match(nxt)
        value = bool(_VALUE_LINE.fullmatch(nxt) or triple and re.fullmatch(r"(?:es)?\s*", nxt[triple.end():]))
        if t and len(t) <= 30 and not re.search(r"\d", t) and _LABEL_LINE.search(t) and not _NOT_JOINED.search(t) \
                and value:
            out.append(f"{t} | {nxt}")
            skip = True
        else:
            out.append(line)
    return out


# ---- the labels of a stated weight (2026-11-27, Lightweight Stand Bags: one listing, several bags) --------------
# A page of several models states each one's weight under its own heading: Titleist 7115158598 types "플레이어스5
# 스탠드백" ... "무게 - 1.95KG" and shows the Sport bag's "Weight (kg) / 2.6kg"; PGM 10647003177 "컬러:블랙그레이" ...
# "중량:3.12kg" and "컬러:블랙레드" ... "중량:3.94kg"; Vessel 13454840028 one row "무게 / 약 3.8kg (DXR Black 약 3.4kg)".
# Each stated weight keeps the words that may name its variant (bind_weights): a row of two or more weights gives
# one fact per weight with its `segment` (the bracket right after the value when it holds no other weight, else the
# text since the previous value; the text up to the next value when only the row's tail names words); any other its `label`, the rows above it in its block, at most LABEL_ROWS, never
# past the block's previous weight row nor above a spec header (Kolon 6817963449: three "상세스펙 / 모델명 / VWX..."
# blocks in one image), the weight's row last; and, when no weight row comes before it in its image, the image's
# first rows as its `heading` (PXG 7223000254: "3.페어웨이 카모 / 캐리 스탠드백" over "-무게:4.6파운드").
LABEL_ROWS = 8
HEADING_ROWS = 5
_SPEC_HEAD = re.compile(r"상세\s*스펙|상품\s*스펙|제품\s*(?:spec|스펙|정보)|product\s*info|specification|^\s*spec\s*$", re.I)


def _weight_facts(where: dict[str, Any], row: str, values: list[float], long_units: bool,
                  own_g: tuple[float, float] | None) -> list[dict[str, Any]]:
    """A stated weight row's facts: one, the largest value (as guess takes it), or, when the row holds two or more
    weights (inside own_g when given) and its largest among them, one per weight with its `segment`."""
    spans = [(a, b, g) for a, b, g in _kg_spans(row, long_units)
             if any(abs(g - v) < 1 for v in values) and (own_g is None or _in(g, own_g))]
    if len(spans) < 2 or max(g for _, _, g in spans) < max(values):
        return [{**where, "g": max(values)}]
    before, start = [], 0
    for a, b, g in spans:
        after = re.match(r"\s*[(（]([^)）]*)[)）]", row[b:])
        before.append(after.group(1) if after and not _kg_spans(after.group(1), long_units) else row[start:a])
        start = b
    # a label after its weight, "무게 / 2.5kg 블랙 / 2.3kg 화이트": the text up to the next value (2026-11-27, the
    # review of the weight binding: the text before gave 블랙 the 2.3 kg). Both readings name words: no segments.
    head, tail = _names_words(row[:spans[0][0]]), _names_words(row[spans[-1][1]:])
    if tail and head:
        return [{**where, "g": max(values)}]
    segs = [row[b:nxt] for (_, b, _), nxt in zip(spans, [a for a, _, _ in spans[1:]] + [len(row)])] if tail \
        else before
    return [{**where, "g": g, "segment": seg} for (_, _, g), seg in zip(spans, segs)]


_SEGMENT_FILLER = re.compile(r"총|무게|중량|weight|kgs?|약|approx", re.I)


def _names_words(text: str) -> bool:
    """A part of a weight row names something besides its label: two letters in a row (Hangul or Latin)."""
    return bool(re.search(r"[가-힣A-Za-z]{2}", _SEGMENT_FILLER.sub(" ", text)))


def _label_windows(found: list[dict[str, Any]], rows: list[str], typed: bool,
                   own_g: tuple[float, float] | None) -> None:
    """Each stated weight of one block (no segment) gets its `label` rows and, in an image, its `heading` (above)."""
    weight_rows = {f["row"] for f in found if own_g is None or _in(f["g"], own_g)}
    for f in found:
        if "segment" in f:
            continue
        i = f["row"]
        before = max((r for r in weight_rows if r < i), default=-1)
        lo = max(before + 1, i - LABEL_ROWS)
        lo = next((k for k in range(i - 1, lo - 1, -1) if _SPEC_HEAD.search(rows[k])), lo)
        f["label"] = rows[lo:i + 1]
        if not typed and lo > 0 and before < 0:
            f["heading"] = rows[:min(HEADING_ROWS, lo)]


def read_rows(images: list[list[Any]], profile: Profile | None = None,
              typed: list[str] | None = None, long_units: bool = False,
              own_g: tuple[float, float] | None = None,
              own_item_g: tuple[float, float] | None = None,
              piece_g: tuple[float, float] | None = None,
              other_item: re.Pattern[str] | None = None,
              two_sides: bool = False) -> dict[str, Any]:
    """Facts from the OCR rows of each image (the core's, plus the profile's parts when one is given). A row is its
    text, or (text, OCR confidence): a row read below NUMBER_CONF gives no single value (a box, a set / product
    weight or size, the container's), only its words and the items' weights and lengths (an item's value is held
    by its band, and a set's by the band of its longest item).
    typed: the lines of the seller's typed description, read as one more block of rows (no OCR doubt; its table
    cells are joined by " | ", an image's by " / "). Every value carries its row as the quote, and `image` (its
    number) or `from` TYPED. long_units: read kilograms and pounds too and join a typed label line to its value line
    (joined_lines) (LONG_UNITS: a banded category only). own_g: the item is its own container (a row's `own_box`
    block, 50002791): its weight is read in more places (_own_weights) inside this band, in pounds too, its size in
    W / H / D cells (_AXIS_CELLS), and a typed label line is joined to its value line (joined_lines). own_item_g: the
    band of a category of OWN_ITEM (a travel cover, 2026-11-28): its own weight read in grams too (_labelled_grams).
    other_item: the category's other-item words (OTHER_ITEMS): a row that, or one of the 3 rows above which, names
    one gives no own weight on any path (the core's kg row, own_g, own_item_g) and no product size (_names_other).
    two_sides: a flat piece's "W x H (mm)" under a size word (transform: a home scent, SCENT_PIECES, 2026-12-11) is read too, a
    package's as a box of two sides (its height stays the default's), a product's as its two sides (_TWO_SIDES_RE)."""
    facts: dict[str, Any] = {k: [] for k in KEYS}
    typed = joined_lines(typed) if typed and (long_units or own_g) else typed   # own_g: "무게" over "6.5파운드"
    p = profile
    blocks: list[tuple[int | None, str, list[Any]]] = [(n, " / ", raw) for n, raw in enumerate(images)]
    for n, sep, raw in blocks + ([(None, " | ", typed)] if typed else []):
        rows = [r if isinstance(r, str) else r[0] for r in raw]
        stated_from = len(facts["product_weights"])        # this block's stated weights get their labels below
        confs = [1.0 if isinstance(r, str) else r[1] for r in raw]
        col: tuple[int, int, int | None, int | None] | None = None    # the last table header: its row, its number
        first: str | None = None                           # of cells, the length's cell, the item weight's cell
                                                           # counted from the end; `first`: the last row's head
        parts: set[str] = set()                            # weight labels that name a part in this block
        above: list[str] | None = None                     # the cells of the row read before
        shaft_until = -1                                   # rows of a shaft maker's table: no item length
        pcol: tuple[int, int, list[int]] | None = None   # a part-columns header: its row, cells, columns
        readable = _readable(rows)
        size_rows = _size_rows(readable, piece_g) if piece_g else {}     # a size list's rows: each size's grams
        for ri, (i, row) in enumerate(readable):
            where = {"from": TYPED, "row": i, "quote": row[:200]} if n is None else \
                {"image": n, "row": i, "quote": row[:200]}
            sure = confs[i] >= NUMBER_CONF                 # a statement stands in for a default: a misread would too
            kgs = _kilograms(row, long_units) if sure else []
            triple = _TRIPLE_RE.search(row) if sure else None
            head = row.split(sep, 1)[0]
            about = _about(rows, i, p) if p else None
            other = _names_other(rows, i, other_item)     # the row or the 3 above it name another item
            if p:
                kinds = len({w for w in p.kind_word.findall(row)}) if p.kind_word else 0
                # a whole composition on one row: from the driver (or a wood) to the putter ("드라이버 1개/페어웨이우드2개"
                # alone is a part of one split over rows: 13409110111)
                closed = bool(re.search(r"드라이[버브]|\bDR\b|우드", row) and re.search(r"퍼터|\bPT\b", row))
                if p.container_no.search(row):
                    facts["container_no"].append(where)
                elif p.container_yes.search(row):
                    facts["container_yes"].append(where)
                elif kinds >= 3 and p.container_word.search(p.accessory.sub("", row)):
                    facts["container_yes"].append(where)       # "아이언세트(6~S) / 퍼터(33\") / 골프백" (8822855547)
                elif kinds >= 3 and closed:
                    # a closed composition, no bag in it: "1드라이버+1우드+2유틸리티+7아이언+1퍼터(12pcs)"; weak,
                    # only when nothing else speaks of the bag (compose)
                    facts["container_closed"].append(where)
                if closed and (n_kinds := composition_count(row, p)):
                    facts["item_counts"].append({**where, "count": n_kinds, "composition": True})
                for m in p.count_re.finditer(row):
                    count = int(next(g for g in m.groups() if g))
                    if _in(count, p.count):
                        facts["item_counts"].append({**where, "count": count})
            # core: packed, then stated set / product values
            if piece_g and i and (sure or confs[i] >= BOX_CONF and confs[i - 1] >= NUMBER_CONF) \
                    and (box := _labelled_box(rows, i)):                  # "PACKAGE" over "138 x 81 x 40 (mm)"
                facts["packed_boxes"].append({**where, "quote": f"{rows[i - 1]}{sep}{row}"[:200], "mm": box,
                                              "labelled": True, **({} if sure else {"weak": True})})
                continue
            # ... or under a question naming the size, its answer the next row: "1.용량 및 사이즈가 어떻게 되나요?" /
            # "30g/115 x 160(mm)입니다." (2026-12-11, the Home Scents pilot of 30: Mildstone 12085305882's FAQ)
            asked = bool(i and _SIZE_WORD.search(rows[i - 1]) and not re.search(r"\d\s*(?:mm|cm|x|×)", rows[i - 1]))
            if two_sides and sure and not triple and not other and (pair := _TWO_SIDES_RE.search(row)) \
                    and (_PACKED_WORD.search(row) or _SIZE_WORD.search(row) or asked):
                two_mm = sorted((_num(pair.group(k)) * (10 if (pair.group(2) or pair.group(4)).lower() == "cm" else 1)
                             for k in (1, 3)), reverse=True)
                facts["packed_boxes" if _PACKED_WORD.search(row) else "product_sizes"].append(
                    {**where, "mm": two_mm, "two_sides": True})
                continue
            axes = {m.group(1): _num(m.group(2)) * (10 if m.group(3).lower() == "cm" else 1)
                    for m in _AXIS_SIDE_RE.finditer(row)} if two_sides and sure and not triple and not other else {}
            if len(axes) == 2 and len(_AXIS_SIDE_RE.findall(row)) == 2 and not _PACKED_WORD.search(row):
                facts["product_sizes"].append({**where, "mm": sorted(axes.values(), reverse=True), "two_sides": True})
                # no `continue`: the row's weight is read below ("15g | ...")
            if packed := _PACKED_WORD.search(row):
                if kgs:
                    facts["packed_weights"].append({**where, "g": max(kgs)})
                if triple:
                    facts["packed_boxes"].append({**where, "mm": _sides(_packed_triple(row, packed, triple))})
                continue
            if kgs and _SET_WORD.search(row):              # "캐디백 포함 풀세트 무게 약 7.5kg": the set's
                facts["set_weights"].append({**where, "g": max(kgs)})
                continue
            if p and about == "container":                  # the container's own table
                facts["container_weights"] += [{**where, "g": g} for g in kgs if _in(g, p.container_g)]
                if sure and (p.container_row.search(row) or p.container_word.search(row)):
                    for m in _INCH_RE.finditer(row):
                        inch = _num(m.group(1))
                        if _in(inch, p.container_mouth_in):            # a round mouth: both short sides
                            facts["container_sides"].append({**where, "mm": [round(inch * INCH_MM)] * 2})
                    sides = _row_sides(row, triple)
                    if sides and _in(sides[0], p.container_long_mm):
                        facts["container_long"].append({**where, "mm": sides[0]})
                        facts["container_sides"].append({**where, "mm": sides[1:3]})
                    elif not sides:                                     # "높이 약89cm", "총길이 130(cm)"
                        facts["container_long"] += [{**where, "mm": _num(m.group(1)) * 10} for m in _CM_RE.finditer(row)
                                                    if _in(_num(m.group(1)) * 10, p.container_long_mm)]
                # no `continue`: a set's composition line ("골프백:1개") sits above its item table (6630856593)
            elif other:                                    # another item's rows (OTHER_ITEMS): no own weight
                pass
            elif not about and kgs and _WEIGHT_HEAD.search(row) and not (p and p.part_label.search(head)):
                facts["product_weights"] += _weight_facts(where, row, kgs, long_units, own_g)   # "무게 / 4.2kg"
            elif own_g and sure and (gs := _own_weights(row, rows[i - 1] if i else "", own_g)):
                facts["product_weights"] += _weight_facts(where, row, gs, long_units, own_g)
            elif piece_g and sure and i in size_rows:     # a size list's "소 : 170": its size word, the segment
                facts["product_weights"].append({**where, "g": size_rows[i][1], "segment": size_rows[i][0]})
            elif piece_g and (sure or _PIECE_BARE_G.match(row)) \
                    and (gts := _piece_grams_times(row, piece_g, rows[i - 1] if i else "",
                                                   rows[i + 1] if i + 1 < len(rows) else "")):
                gs = [g for g, _ in gts]
                facts["product_weights"] += _column_facts(
                    where, rows, i, sep, gs, piece_g, [f["row"] for f in facts["product_weights"][stated_from:]]) \
                    or [{**where, "g": g, **({"times": t} if t > 1 else {})} for g, t in gts]
                # a candle's "용량 / 약53g"; a grid's columns; "23gX7" keeps its count (transform: a pack of 7)
            elif piece_g and sure and (gcells := _gram_cells(readable, ri, confs, piece_g)):
                facts["product_weights"] += [{**where, "g": g, "segment": head, "column": True, "head_cell": True}
                                             for head, g in gcells]    # "[SINGLE WICK] / [MULTI WICK]" over "410g / 520g"
            elif own_item_g and sure \
                    and (gs := [g for g in _labelled_grams(rows, i, triple) if _in(g, own_item_g)]):
                # a travel cover's "무게:약624g"
                facts["product_weights"].append({**where, "g": max(gs)})
            if own_g and sure and not triple and (cells := _AXIS_CELLS.findall(row)) and len(cells) == 3 \
                    and not other:
                facts["product_sizes"].append({**where, "mm": sorted((_num(v) * 10 for v in cells), reverse=True)})
            # 2026-12-11: a unit only in brackets after the last side ("125 x 130 x 30 (mm)") stands for a size word
            # only on the home-scent leaves (two_sides): elsewhere (golf's "W41×H42×D23(cm)") as before, the owner's
            # "golf untouched"
            if not about and triple and (_SIZE_WORD.search(row) or (triple.group(4) and (
                    two_sides or "(" not in triple.group(0)))) and not other:   # not another item's
                facts["product_sizes"].append({**where, "mm": _sides(triple)})     # "사이즈 60 x 55 x 90cm",
                                                                                    # "W53 X D38 X H62.5 cm"
            if p is None:
                continue
            # profile: the items' own weights and lengths
            cells = row.split(sep)
            weighs = [j for j, c in enumerate(cells)
                      if p.item_weight_label.search(c) and not p.part_label.search(c.replace("총", ""))]
            at = weighs[0] if weighs else len(cells)       # "클럽 중량(g) / 310 / 306": the cells after the label
            valued = [(g, c) for c in cells[at + 1:] or cells[at:] if (g := _grams(c, p))]
            if weighs and not valued:                      # "...L기준)총 중량 약 305g / 킥포인트": in its own cell
                label_at = p.item_weight_label.search(cells[at])
                if label_at and (g := _grams(cells[at][label_at.end():], p)):
                    valued = [(g, cells[at])]
            if weighs and not valued and above and len(above) >= 3 and abs(len(above) - len(cells)) <= 1:
                valued = [(g, c) for c in above if (g := _grams(c, p))]   # OCR put the values one row up
                valued = valued if len(valued) >= 3 else []               # (13581639583)
            valued = [(_ref_grams(c, p) or g, c) if p.ref_weight and p.ref_weight.search(c) else (g, c)
                      for g, c in valued]          # "#5 365g #7 376g": the #7's (9343324012)
            grams = [g for g, _ in valued]
            table = re.sub(r"\s", "", cells[at]) if weighs else ""
            facts["item_weights"] += [{**where, "g": g, "table": table,
                                       **({"ref": True} if p.ref_weight and p.ref_weight.search(c) else {})}
                                      for g, c in valued]
            # a row of the label with only weights under an item's: the label names a part here, on its other
            # rows too. "중량(g) / 198 / 202 / 207 / 233" (the woods' heads) over "중량(g) / 257 / 263 / ... / 297"
            # (the irons'): 22 head weights made the median club of a 13-club set 296 g (7583123963)
            if weighs and not grams and any(_num(m.group(1)) < p.item_g[0]
                                            for c in cells[at + 1:] for m in _BARE_RE.finditer(c)):
                parts.add(table)
            # lengths at any OCR confidence: a row's is its weakest cell ("DO", "|"), and the driver's short
            # row at the top of a table is the one that fell under the line, so an iron's clean row won (25 of
            # 120 sets); read at any confidence no set got a value above its driver (2026-11-10)
            noise = bool(p.length_noise and p.length_noise.search(row)) or i <= shaft_until
            found = [round(_num(m.group(1)) * INCH_MM) for m in _INCH_RE.finditer(row)
                     if _in(_num(m.group(1)), p.item_in)] if not noise else []   # "45.5인치", "44\"" on any row
            if not about and not noise and not _TRIPLE_RE.search(row):         # "(114.935cm)" under "R / 45.25"
                found += [round(_num(m.group(1)) * 10) for m in _LENGTH_CM.finditer(row)  # (12965275150)
                          if _in(_num(m.group(1)), p.item_cm)]
            label = next((j for j, c in enumerate(cells)
                          if (_LENGTH_CELL.search(c) or c.strip() == "이" and j and cells[j - 1].strip() == "길")
                          and not p.part_label.search(c)), None)       # "길 / 이 / 45.5": OCR split the label
            stated = []
            for cell in cells[label + 1:] if label is not None else ():        # "클럽길이(inch) / 45.5 / 43"
                mm = _lengths(cell, p)
                if not mm and _LABEL_CELL.search(cell):                        # the next label: "길이(inch) / 45 /
                    break                                                      # 토크(°) / 7.8" (13302492097)
                stated += mm
            found += stated
            heads = (label if label is not None and not stated else None,
                     weighs[-1] if weighs and not grams else None)       # cell 0 too: "길이(inch) / 로프트 / 라이각"
            if p.shaft_table and p.shaft_table.search(row):     # a shaft maker's table: "Flex / Weight / CPM /
                shaft_until = i + p.column_rows                  # Torque / Kick Point / inch" (10954221464)
            # "Head(g) / Shaft(g) / Grip(g)": a club is their sum (12391346892)
            at_parts = [next((j for j, c in enumerate(cells) if pat.search(c)), None) for pat in p.part_columns] \
                if p.part_columns and len(cells) >= 5 and not weighs else [None]
            if None not in at_parts:
                pcol = (i, len(cells), [j for j in at_parts if j is not None])
            elif pcol and i - pcol[0] <= p.column_rows and pcol[1] <= len(cells) <= pcol[1] + 1:   # (+ a balance)
                nums = [_BARE_G.search(cells[j]) for j in pcol[2]]
                if all(nums) and _in(total := sum(_num(m.group(1)) for m in nums if m), p.item_g):
                    facts["item_weights"].append({**where, "g": total, "table": pcol[0], "parts": True})
            if len(cells) >= 3 and heads != (None, None):       # a table's header, one club per row below:
                # "클럽넘 / 로프트 / 라이각 / 전체길이 / 스윙웨이트 / 플렉스 / 헤드중량 / 총중량" (5684497984). The
                # weight's cell is counted from the end: OCR drops cells in the middle, the total stays last
                col = None if p.part_table and p.part_table.search(row) else \
                    (i, len(cells), heads[0], heads[1] - len(cells) if heads[1] is not None else None)
                first = None
            elif col and i - col[0] <= p.column_rows and len(cells) >= 3 and label is None and not weighs:
                if col[2] is not None:
                    found += _column_lengths(cells, col[2], col[1], p)
                # "1W / 10.5 / 58 / 45.25 inch / D0 / R / 197g / 320g"; its SR and S rows are the same club
                if col[3] and len(cells) >= -col[3] and cells[0] != first and (g := _grams(cells[col[3]], p)):
                    facts["item_weights"].append({**where, "g": g, "table": col[0]})
                first = cells[0]
            lady = {"ladies": True} if p.ladies and p.ladies.search(row) else {}
            facts["item_lengths"] += [{**where, "mm": mm, **lady} for mm in dict.fromkeys(found)]
            above = cells
        facts["item_weights"] = [f for f in facts["item_weights"]
                                 if not (f.get("image") == n and f["table"] in parts)]
        _label_windows(facts["product_weights"][stated_from:], rows, n is None, own_g)
    return facts


def _ev(value: float, confidence: int, how: str, quotes: list[dict[str, Any]]) -> dict[str, Any]:
    typed = {"from": TYPED} if quotes and quotes[0].get("from") else {}      # the quote is typed text, not OCR
    return {"value": {"min": round(value), "max": round(value)}, "source": SOURCE, "confidence": confidence,
            "how": how, "quote": quotes[0]["quote"] if quotes else None, **typed}


def longest_item(facts: dict[str, Any], profile: Profile, ladies: bool = False) -> dict[str, Any] | None:
    """The longest item of the set: the largest length stated, when it is in the band of the longest (the
    driver's). Below it the driver's row was not read: nothing, never a shorter club (a 34 in putter stood as the
    longest club of 12863003091). Above long_sure_mm a length needs two rows that state it (one noisy OCR row
    said 47 in for 41, 2026-11-11). `ladies`: a women's set takes the longest of the women's / L / A rows when
    the page has one in the band (XXIO 14: R 45.5 in, L 44.5 in)."""
    lengths = [f for f in facts["item_lengths"] if _in(f["mm"], profile.longest_mm)]
    if profile.long_sure_mm:
        sure = [f for f in lengths if f["mm"] <= profile.long_sure_mm
                or sum(abs(g["mm"] - f["mm"]) <= 3 for g in lengths) >= 2]
        if len(sure) < len(lengths) and max((f["mm"] for f in sure), default=0) < profile.long_sure_mm - 50:
            return None                             # the long row dropped, what is left is a shorter club
        lengths = sure                              # (11578482349: "48.25 / 43.78", the 3-wood): the baseline
    longest = max(lengths, key=lambda f: f["mm"], default=None)
    lady = max((f for f in lengths if f.get("ladies")), key=lambda f: f["mm"], default=None)
    if ladies and longest and lady and longest["mm"] - lady["mm"] <= 30:
        return lady                                 # the same driver by flex; not a wood's L row (13022225490)
    return longest


def composition_count(text: str, profile: Profile) -> int | None:
    """The items a composition line lists, kind by kind (2026-11-11): "드라이버 1개/페어웨이우드2개/유틸리티 1개/
    아이언8개/퍼터 1개" 13, "드라이버, 7아이언세트, 유틸리티, 퍼터" 10, "1> 드라이버 ... 4> 아이언 6,7,8,9,P,S 5> 퍼터"
    10, "1드라이버+1우드+2유틸리티+7아이언+1퍼터(12pcs)" 12; a stated total ("총 11개") is the count. A kind counts
    its number ("N개", "N아이언", "2유틸리티", "우드2"), a list of club numbers (6,7,8,9,P,S), else one; covers are
    no clubs. None: fewer than two kinds, no number at all, a kind named twice with two numbers ("7아이언/8아이언":
    the variants' choices), or a total outside the profile's count band."""
    if not profile.kind_word:
        return None
    total = re.search(r"총\s*(\d{1,2})\s*(?:개|pcs|PCS|피스)", text)
    if total and _in(int(total.group(1)), profile.count):
        return int(total.group(1))
    kinds: dict[str, int] = {}
    said = False
    for part in re.split(r"[,+/·&|]|\s\d\s*>|^\d\s*>|및", text):
        word = profile.kind_word.search(part)
        if not word or re.search(r"커버|cover", part, re.I):
            continue
        kind = {"페어웨이": "우드", "하이브리드": "유틸"}.get(word.group(), word.group())
        listed = re.search(r"(?<![\w.])(?:\d{1,2}|[PAGSW])(?:\s*[,.]\s*(?:\d{1,2}|[PAGSW]|PW|AW|SW)){3,}", text) \
            if kind == "아이언" else None
        n = re.search(r"(?<![A-Za-z0-9.])(\d{1,2})\s*개|(?<![\w.#\-])(\d{1,2})(?=" + word.group() + r")|"
                      + word.group() + r"\s*[x*×]?\s*(\d)(?![\d번도°.])|아이언\s*(\d{1,2})\s*(?:개|종|pcs)", part, re.I)
        if n and kind == "우드" and n.group(2) and int(n.group(2)) > 2:
            count, said = 1, True                   # "3페어웨이", "5우드": the #3 / #5 wood (11691723070)
        elif n:
            count, said = int(next(g for g in n.groups() if g)), True
        elif listed:
            count, said = len(re.split(r"\s*[,.]\s*", listed.group())), True
        else:
            count = 1
        if kind in kinds and kinds[kind] != count:
            return None                             # "8아이언세트, ... 7아이언세트": the variants' choices, no count
        kinds[kind] = count                         # (8514409092's 풀세트구성)
    count = sum(kinds.values())
    return count if len(kinds) >= 2 and said and _in(count, profile.count) else None


def image_count(facts: dict[str, Any]) -> int | None:
    """The item count the images state most often ("11PCS", "총 10개"), the largest of equals."""
    counts = [f["count"] for f in facts["item_counts"]]
    return max(set(counts), key=lambda c: (counts.count(c), c)) if counts else None


def container_in(text: str, profile: Profile | None) -> bool | None:
    """A variant's or a title's words about the container: True (캐디백 포함, +캐디백), False (백 미포함, 별도,
    백세트제외), None."""
    if profile is None:
        return None
    text = text or ""
    if profile.container_no.search(text):
        return False
    if profile.container_word.search(text) or profile.container_yes.search(text):
        return True
    return None


def container_listed(spec_rows: list[dict[str, Any]], supplements: list[dict[str, Any]],
                     profile: Profile | None) -> bool | None:
    """The listing's own answer when its words give none: the profile's 상품정보 row ("골프백포함여부": "미포함"
    False, "캐디백" True), else a container sold as a paid add-on: the set then has none ("젝시오 골프백 추가 구매 /
    바퀴형 - 핑크" 350,000, 12965275150; not an accessory: "RB LADY 여성용 보스턴백", "4. 골프백 / 럭셔리 신발가방",
    nor a thing for the container, the profile's container_trim: "캐디백 항공커버", "캐디백 네임택")."""
    if profile is None:
        return None
    for r in spec_rows:
        if profile.container_spec and r.get("label") == profile.container_spec and (r.get("value") or "").strip():
            return r["value"].strip() not in profile.container_spec_no
    for s in supplements:
        text = f"{s.get('group')} {s.get('name')}"
        if (s.get("price") or 0) > 0 and profile.container_word.search(text) and not profile.accessory.search(text) \
                and not (profile.container_trim and profile.container_trim.search(text)):
            return False
    return None


def guess(facts: dict[str, Any], profile: Profile | None = None) -> dict[str, dict[str, Any]]:
    """What the seller states of the five fields themselves (a field nothing states is left out): a packed
    weight, a box (its three sides are one statement), a set's or a product's weight. Confidence 5: typed, with
    its kind ("패키지 무게 : 10.8kg", 13389271367); 4: read from an image ("-패키지무게:10.8kg", 13495098284), or
    the kind left open (a set's weight: with the box or not). Read both ways, the typed line is the one kept.
    In a set of parts (a profile) a plain 무게 row may be one part's: not the product's."""
    out: dict[str, dict[str, Any]] = {}
    # the same line read in an image and in the typed text ("패키지 무게 : 10.8kg": 13495098284's image row,
    # 13389271367's typed line): the typed one, 5; max() by the value alone kept the image's, read first
    if facts["packed_weights"]:
        best = max(facts["packed_weights"], key=lambda f: (f["g"], "from" in f))
        out["package_weight_g"] = _ev(best["g"], 5 if "from" in best else 4, "stated packed weight", [best])
    if facts["packed_boxes"]:
        best = max(facts["packed_boxes"], key=lambda f: (not f.get("weak"), f["mm"][0], "from" in f))
        # a box under its "PACKAGE" label (_labelled_box) is the shipment as sent: `kind` packed, kept whole by
        # pack_of (a pack's pieces are inside it; 2026-12-10, the Sculptural 100 review)
        packed = {"kind": "packed"} if best.get("labelled") else {}
        conf, how = (3, "stated box size, its row read under NUMBER_CONF") if best.get("weak") else \
            (5 if "from" in best else 4, "stated box size")
        for name, side in zip(SIDES, best["mm"]):
            out[name] = {**_ev(side, conf, how, [best]), **packed}
    weights, how = (facts["set_weights"], "stated set weight") if facts["set_weights"] else \
        ([] if profile else facts["product_weights"], "stated weight")           # "무게 / 4.2kg": the core only
    if "pair" in facts:                              # a pair of shoes (`pair_of`, 2026-11-27): its reading alone
        weights = []
        if pair := facts["pair"]:
            out["product_weight_g"] = _ev(pair["g"], pair["confidence"], pair["how"], [pair])
    if weights:
        best = max(weights, key=lambda f: (f["g"], "from" in f))
        bound = facts.get("bound") if weights is facts["product_weights"] else None
        out["product_weight_g"] = _ev(best["g"], 4, how, [best]) if not bound else {   # one variant's (bind_weights)
            **_ev(best["g"], bound["confidence"], how + ", bound to the variant", [best]),
            "bound": {k: bound[k] for k in ("by", "label", "weights")}}
    return out


# ---- stated weights bound to the variants (2026-11-27, Lightweight Stand Bags; scripts/PACKAGE.md "The five fields")
# Without a profile guess takes the heaviest stated weight for every variant: Titleist 7115158598 gave its six
# Players 5 bags (1.95 kg) the Sport bag's 2.6 kg. bind_weights gives each variant the weight whose segment, label or
# heading names it, by its option values (only the axes whose values differ; a value of "/"- or space-joined parts
# gives its parts as axes too, the whole value tried first). A value names a text by
#   code      its model code: "J135", "CB-137" (YONEX 12952984359 "무게: (J135)1.8kg, / ,(j120)1.7kg")
#   text      the value itself (lowercase, no spaces or _-./(),:): Hangul of 2+ letters; Latin of 3+ letters on word
#             bounds ("BL" is inside "fashionable": WinWin 5941086854)
#   words     every word of a value of several
#   translit  an all-Hangul value in Latin text by its consonants, 4 or more: 멀티아이콘카모 MLTKNKM in "WINWIN
#             MULTI ICON CAMO", 고파이트네온 KPTNN in "GO FIGHT! NEON" (WinWin 10046033303)
# A "text" match inside a longer matched value's every place is dropped (Black inside DXR_Black). The variants
# bound are those every matched axis names, never all nor none, cut to the values of another axis that every
# matched value occurs with (Keiro 11012444977: "네이비 / 블랙 / 그레이" is the 7분할 bag's list). A variant bound to
# two weights more than 2 % apart (conflict) or to none (unbound) keeps the heaviest, except by elimination when
# the weights left are one: R1 row_default, the unlabelled value of a row that labels its other (Vessel 13454840028);
# R2 title_model, the left weight's label names two words of the title (Nike 10121431552 "나이키골프스포츠 라이트");
# R3 two_models, an axis of two values, one bound and the other not (Titleist, Keiro).
_BIND_CONFIDENCE = {"same_row": 4, "label_above": 4, "typed_label": 4, "row_default": 4, "title_model": 4,
                    "image_heading": 3, "two_models": 3, "option_value": 4, "size_order": 3}
# size_order (2026-12-12, the Tapers pilot of 30): one row listing as many weights as an axis has sizes, lightest first,
# "Weight / 348 /579 /733 g" over Vermeer 8581270654's Small / Medium / Tall pillars, "WEIGHT : 350g /550g" over
# 2343650519's 소 / 대: the k-th lightest is the k-th smallest size; a value of no size (세트) binds none
_SIZE_RANK = (("xs", r"(?i:\bxs\b)|엑스\s*스몰"), ("s", r"(?i:\bs\b|small)|스몰|(?<![가-힣])소(?![가-힣])"),
              ("m", r"(?i:\bm\b|medium)|미디움|미디엄|(?<![가-힣])중(?![가-힣])"),
              ("l", r"(?i:\bl\b|large|tall)|라지|(?<![가-힣])톨(?![가-힣])|(?<![가-힣])대(?![가-힣])"),
              ("xl", r"(?i:\bxl\b)|엑스\s*라지"))


def _size_rank(value: str) -> int | None:
    """An option value's place among the sizes (_SIZE_RANK), None: it names none or two (Small and Large)."""
    hits = {k for k, (_, pattern) in enumerate(_SIZE_RANK) if re.search(pattern, value)}
    return hits.pop() if len(hits) == 1 else None


def _by_size_order(pool: list[dict[str, Any]], stated: list[int], opts: list[list[str]],
                   axes: list[int]) -> list[dict[str, Any]] | None:
    """The stated weights of one row bound by the sizes' order (size_order above); None: not that case."""
    if len({f.get("quote") for f in pool}) != 1:
        return None
    for j in axes:
        ranks = [_size_rank(o[j]) for o in opts]
        sized = sorted({r for r in ranks if r is not None})
        if len(sized) != len(stated) or len(sized) < 2:
            continue
        g_of = dict(zip(sized, stated))
        fact_of = {g: next(f for f in pool if _same(f["g"], g)) for g in stated}
        return [{"g": fact_of[g_of[r]]["g"], "by": "size_order", "label": o[j], "weights": stated,
                 "confidence": _BIND_CONFIDENCE["size_order"], "fact": fact_of[g_of[r]]}
                if r is not None else {"g": None, "by": "unbound"} for r, o in zip(ranks, opts)]
    return None
# R0 option_value (sizes only, a piece category): an axis whose every value is a weight ("100g" / "200g") names each
# variant's own weight; when every value is a weight the page states, it binds before any label (Ein.D 7630803789,
# 7637756360: a caption "LEMON LAVENDER" over "100g / 200g" in the 200 g row's label bound the 100 g lavenders to 200;
# 2026-12-10, the Sculptural 100 review)
_OPTION_GRAMS = re.compile(r"\s*(\d{2,4}(?:\.\d)?)\s*(?:g|그램)\s*", re.I)
_TITLE_GENERIC = frozenset({"골프", "골프백", "캐디백", "스탠드백", "스탠드", "경량", "초경량", "투어", "남성", "여성",
                            "남녀공용", "골프가방", "가방", "정품", "신상"})
_MODEL_CODE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{1,6}-?\d{2,}[A-Za-z]?)(?![A-Za-z0-9])")
_HANGUL = re.compile(r"[가-힣]")
_LATIN = re.compile(r"[A-Za-z]{2,}")
_INITIALS = "KKNTTLMPPSSxJJJKTPH"      # ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ (x: ㅇ is silent)
_FINALS = ["", "K", "K", "K", "N", "N", "N", "T", "L", "L", "L", "L", "L", "L", "L", "L", "M", "P", "P", "T", "T", "N",
           "T", "T", "K", "T", "P", "T"]
_LATIN_SKELETON = {"b": "P", "p": "P", "f": "P", "v": "P", "d": "T", "t": "T", "g": "K", "k": "K", "c": "K", "q": "K",
                   "s": "S", "z": "J", "j": "J", "m": "M", "n": "N", "l": "L", "r": "L", "h": "H"}
SAME_WEIGHT = 0.02                      # weights within 2 % are one


def _plain(text: str) -> str:
    return re.sub(r"[\s_\-./·,()\[\]:!*&+|>]+", "", text).lower()


def hskel(text: str) -> str:
    """The consonants of Hangul, as Latin letters (initials and finals; ㅇ silent; digits kept): 멀티 아이콘 카모 MLTKNKM."""
    out = []
    for ch in text:
        o = ord(ch) - 0xAC00
        if 0 <= o < 11172:
            initial, final = _INITIALS[o // 588], _FINALS[o % 28]
            out.append(("" if initial == "x" else initial) + final)
        elif ch.isdigit():
            out.append(ch)
    return "".join(out)


def lskel(text: str) -> str:
    """The consonants of English as Korean writes them: gh silent, ph f, ck k, ts / ch / sh one, x ks, an r not
    before a vowel dropped: MULTI ICON CAMO MLTKNKM, GO FIGHT! NEON KPTNN."""
    s = text.lower()
    for pat, rep in ((r"gh", ""), (r"ph", "f"), (r"ck", "k"), (r"ng\b", "n"), (r"ts", "j"), (r"ch|sh", "j"),
                     (r"x", "ks"), (r"r(?![aeiouy])", "")):
        s = re.sub(pat, rep, s)
    return "".join(_LATIN_SKELETON.get(ch, ch if ch.isdigit() else "") for ch in s)


def _value_parts(value: str) -> list[str]:
    """A value's text and its bracket: '멀티 아이콘 카모 (CB-137)' -> ['멀티 아이콘 카모', 'CB-137']."""
    parts = [re.sub(r"\([^)]*\)", " ", value).strip()] + re.findall(r"\(([^)]*)\)", value)
    return [p for p in parts if len(_plain(p)) >= 2]


# a short size word (소 / 중 / 대, S / M / L / XL) names its value only standing as a row or a "/"- or "|"-cell of its
# own, or followed by ":", "/", "(", "사이즈", "size" or a number with its unit; never after a letter, a digit, an
# apostrophe or "%": not "배송 중 마찰로", "연소 중 용기가", "2중 포장", "SOY WAX'S", "100% M" (2026-12-10, the Sculptural
# 100 review). A longer spelling (Small, 미디움) keeps the plain bound: standing alone between non-letters.
_SIZE_AFTER = r"\s*(?:사이즈|size|[:：/(]|\d{1,4}(?:\.\d+)?\s*(?:g|kg|ml|cm|mm|cc|oz|그램)(?![A-Za-z]))"
_SIZE_BEFORE = r"(?<![A-Za-z가-힣0-9'’%])(?<!['’%]\s)"


def _size_named(spellings: tuple[str, ...], text: str) -> bool:
    """A size word's spellings named in a text (see _SIZE_AFTER above)."""
    short = "|".join(re.escape(s) for s in spellings if len(s) <= 2)
    long = "|".join(re.escape(s) for s in spellings if len(s) > 2)
    if short and (re.search(rf"(?:^|(?<=[\n/|]))[\s\-•·*\[]*(?:{short})\s*\]?\s*(?=$|[\n/|])", text, re.I | re.M)
                  or re.search(rf"{_SIZE_BEFORE}(?:{short})(?={_SIZE_AFTER})", text, re.I)):
        return True
    return bool(long) and bool(re.search(rf"{_SIZE_BEFORE}(?:{long})(?=\s*(?:사이즈|size)|[^A-Za-z가-힣]|$)",
                                         text, re.I))


def names_value(value: str, text: str, short: bool = False, sizes: bool = False) -> str | None:
    """How an option value is named in a text: "code", "text", "words", "translit" (see above), "size", None.
    sizes (a piece category, 2026-12-10, the Sculptural 100 review): a size word ("소 (7x9cm)", "S", SIZE_WORDS) is
    named by one of its spellings standing as a size (_size_named: "소 :", "Small", "S사이즈"; not 중량, 대한민국,
    "배송 중 마찰로", "2중 포장", "SOY WAX'S", "100% M"), "size". short: a
    column's head cell (_gram_cells): a lead of 2+ syllables, 4+ consonants, starts its English ("싱글심지": SINGLE
    WICK; 심지 is a wick, no loanword)."""
    t = _plain(text)
    if any(_plain(c) in t for c in _MODEL_CODE.findall(value)):
        return "code"
    if sizes and (w := size_word(value)) and _size_named(SIZE_WORDS[w], text):
        return "size"
    for part in _value_parts(value):
        n = _plain(part)
        if not _HANGUL.search(part):
            if len(n) >= 3 and re.search(r"(?<![A-Za-z])" + r"[\s_\-]*".join(map(re.escape, n)) + r"(?![A-Za-z])",
                                         text, re.I):
                return "text"
            continue
        if n in t:
            return "text"
        words = [_plain(w) for w in part.split() if len(_plain(w)) >= 2]
        if len(words) >= 2 and all(w in t for w in words):
            return "words"
        if not _LATIN.search(part) and _LATIN.search(text):
            k = hskel(part)
            if len(k) >= 4 and k in lskel(" ".join(re.findall(r"[A-Za-z0-9]+", text))):
                return "translit"
            english = lskel(" ".join(re.findall(r"[A-Za-z]+", text)))
            if short and any(len(kp := hskel(n[:cut])) >= 4 and english.startswith(kp) for cut in range(2, len(n))):
                return "translit"
    return None


def _varying(options: list[list[str]]) -> tuple[list[list[str]], list[int]]:
    """Each variant's values by column (a value of "/"- or space-joined parts in every variant: its parts as more
    columns after it) and the columns whose values differ."""
    n = max((len(o) for o in options), default=0)
    split = [[o[j] if j < len(o) else "" for j in range(n)] for o in options]
    cols: list[list[str]] = []
    for j in range(n):
        vals = [r[j] for r in split]
        parts = [v.split("/") for v in vals]
        if not (len({len(x) for x in parts}) == 1 and len(parts[0]) >= 2):
            parts = [re.sub(r"\([^)]*\)", " ", v).split() for v in vals]
        cols.append(vals)
        if len({len(x) for x in parts}) == 1 and len(parts[0]) >= 2:
            cols += [[x[k].strip() for x in parts] for k in range(len(parts[0]))]
    return [[c[i] for c in cols] for i in range(len(options))], [j for j, c in enumerate(cols) if len(set(c)) > 1]


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= SAME_WEIGHT * max(a, b)


def _stated_pool(facts: dict[str, Any], band: tuple[float, float] | None) -> list[dict[str, Any]]:
    """The stated product weights guess would choose from without a profile (none under a set's weight)."""
    if facts["set_weights"]:
        return []
    return [f for f in facts["product_weights"] if band is None or _in(f["g"], band)]


def distinct_weights(facts: dict[str, Any], band: tuple[float, float] | None = None) -> list[int]:
    """The different stated product weights (within 2 % one, the heaviest of them), lightest first."""
    groups: list[list[float]] = []
    for g in sorted({round(f["g"]) for f in _stated_pool(facts, band)}):
        if groups and _same(groups[-1][-1], g):
            groups[-1].append(g)
        else:
            groups.append([g])
    return [round(x[-1]) for x in groups]


def _named(text: str, values: set[str], short: bool = False, sizes: bool = False) -> dict[str, str]:
    """The values a text names, a "text" match dropped where its every place lies inside a longer named value's."""
    hit = {v: m for v in values if (m := names_value(v, text, short, sizes))}
    plain = _plain(text.replace("\n", "\x00"))           # a row's end stays a bound
    # one name, two brackets: "014뚱냥(M)" names 뚱냥(M), not 뚱냥(L), whose one-letter bracket _value_parts drops
    # (Lemier 12172498315; 2026-12-10, the Sculptural 100 review)
    whole = {v for v in hit if _plain(v) in plain}
    hit = {v: m for v, m in hit.items() if v in whole or not any(
        _value_parts(u)[:1] == _value_parts(v)[:1] for u in whole if u != v)}

    def spans(s: str) -> list[tuple[int, int]]:
        return [(m.start(), m.end()) for m in re.finditer(re.escape(s), plain)] if s else []
    cover = {u: [sp for p in _value_parts(u) for s in {_plain(p)} | {_plain(w) for w in p.split() if len(_plain(w)) >= 2}
                 for sp in spans(s)] for u in hit}

    def inside(sp: tuple[int, int], u: str) -> bool:
        return any(a <= sp[0] and sp[1] <= b and b - a > sp[1] - sp[0] for a, b in cover[u])
    return {v: m for v, m in hit.items()
            if m != "text" or any(not any(inside(sp, u) for u in hit if u != v)
                                  for sp in (sp for p in _value_parts(v) for sp in spans(_plain(p))))}


def _touches(value: str, row: str, sizes: bool = False) -> bool:
    """The row names the value or one of its words (a value's words may lie on two rows of its label)."""
    return bool(names_value(value, row, sizes=sizes)) or any(len(w) >= 2 and w in _plain(row)
                                                for p in _value_parts(value) for w in map(_plain, p.split()))


def _one_off(v: str, t: str) -> bool:
    """t holds v but for one syllable (v all Hangul, 3 syllables or more)."""
    if len(v) < 3 or not re.fullmatch(r"[가-힣]+", v):
        return False
    return any(sum(a != b for a, b in zip(v, t[k:k + len(v)])) == 1 for k in range(len(t) - len(v) + 1))


def bind_weights(facts: dict[str, Any], options: list[list[str]], title: str,
                 band: tuple[float, float] | None = None, sizes: bool = False) -> list[dict[str, Any]] | None:
    """Each variant's stated weight (`options`: each variant's option values; `band`: the field's) -> per variant
    {g, by, label, weights, confidence, fact} (by: option_value, same_row, label_above, typed_label, image_heading,
    row_default,
    title_model, two_models) or {g: None, by: "conflict" | "unbound"}: it keeps the heaviest. None: fewer than two
    variants or two different weights, or no variant bound (see above). sizes: a piece category's (PIECE_G) size
    words are named (names_value), a weight's label starts at its nearest row naming a size, and an axis of weights
    binds first (R0 option_value)."""
    pool = _stated_pool(facts, band)
    stated = distinct_weights(facts, band)
    opts, axes = _varying(options)
    if len(options) < 2 or len(stated) < 2 or not axes:
        return None
    every = set(range(len(options)))
    for j in axes if sizes else ():        # R0: an axis of weights, each variant's own value its weight
        gs = [_OPTION_GRAMS.fullmatch(o[j]) for o in opts]
        if all(gs) and len({m.group(1) for m in gs if m}) >= 2:
            facts_for = [next((f for f in pool if _same(f["g"], _num(m.group(1)))), None) for m in gs if m]
            if all(facts_for):
                return [{"g": f["g"], "by": "option_value", "label": o[j], "weights": stated,
                         "confidence": _BIND_CONFIDENCE["option_value"], "fact": f}
                        for f, o in zip(facts_for, opts) if f]
    words = [_plain(t) for t in re.split(r"[\s\[\]()/]+", title or "")
             if len(_plain(t)) >= 2 and t not in _TITLE_GENERIC and not re.fullmatch(r"20\d\d", t)]
    bound: list[tuple[dict[str, Any], set[int] | None, str, str, dict[int, dict[str, str]]]] = []
    context: dict[int, str] = {}
    # an axis of sizes (two size words or more, sizes only): a weight's label starts at its nearest row naming a size
    # ("Small" over "중량 : 약 50g", the colour captions "레드" / "화이트" above it no longer bind: 7579669680,
    # 7579854677, 7583348216; 2026-12-10, the Sculptural 100 review)
    sized = [j for j in axes if len({size_word(o[j]) for o in opts} - {None}) >= 2] if sizes else []
    for n, f in enumerate(pool):
        texts = [f["segment"]] if "segment" in f else f.get("label") or [f["quote"]]
        if sized and len(texts) > 1:
            near_k = next((k for k in range(len(texts) - 1, -1, -1)
                           if any(_named(texts[k], {o[j] for o in opts}, sizes=True) for j in sized)), None)
            texts = texts[near_k:] if near_k is not None else texts
        context[n] = " \n ".join(texts)
        by = "same_row" if "segment" in f else "typed_label" if f.get("from") else "label_above"
        short = bool(f.get("head_cell"))
        per_axis = {j: h for j in axes if (h := _named(context[n], {o[j] for o in opts}, short, sizes))}
        if len(texts) > 1 and any(len(h) > 1 for h in per_axis.values()):
            # a comma list in a label of many rows ("type(앉은곰, 누운곰, 빙하(...))" above "앉은곰 / 가로 ... / 중량 :
            # 약 35g") names every value: the label's other rows name the weight's (Allure Room 5939619006, the
            # Sculptural pilot 2026-12-10); a list of one value a row (Titleist's colours) stays
            def listing(t: str) -> bool:
                return "," in t and any(len(_named(t, {o[j] for o in opts}, sizes=sizes)) > 1 for j in axes)
            unlisted = [t for t in texts if not listing(t)]
            near = {j: h for j in axes if (h := _named(" \n ".join(unlisted), {o[j] for o in opts}, sizes=sizes))}
            if unlisted != texts and near:
                per_axis = near
        if not per_axis and f.get("column"):
            # an OCR slip of one syllable in a grid's name ("012털찍냥" for 털찐냥, "013월보냥" for 뭘보냥; Lemier
            # 12172498315, 2026-12-10, the Sculptural 100 review): the one value of 3+ Hangul syllables one
            # syllable off, named by no other column
            others = " \n ".join(g["segment"] for g in pool if g.get("column") and g is not f)
            t = _plain(f["segment"])
            for j in axes:
                slips = [v for v in {o[j] for o in opts} if _HANGUL.search(v) and not names_value(v, others, sizes=sizes)
                         and _one_off(_plain(v), t)]
                if len(slips) == 1:
                    per_axis = {j: {slips[0]: "one_off"}}
                    break
        if not per_axis and f.get("heading"):
            by, texts = "image_heading", f["heading"]
            per_axis = {j: h for j in axes if (h := {v: m for v in {o[j] for o in opts}
                                                       if (m := names_value(v, " \n ".join(texts), sizes=sizes))})}
        idx = set(every)
        for j, hit in per_axis.items():
            idx &= {k for k, o in enumerate(opts) if o[j] in hit}
        if not per_axis or not idx or idx == every:
            bound.append((f, None, by, "", per_axis))
            continue
        for x in axes:                 # cut to the values of another axis every named value occurs with (Keiro)
            xs = {opts[k][x] for k in idx}
            if x in per_axis or len(xs) < 2:
                continue
            ok = {xv for xv in xs if all(any(opts[k][x] == xv for k in idx if opts[k][j] == v)
                                         for j, hit in per_axis.items() for v in hit)}
            if ok and ok != xs:
                idx = {k for k in idx if opts[k][x] in ok}
        named = [v for hit in per_axis.values() for v in hit]
        label = next((t for t in reversed(texts) if any(_touches(v, t, sizes) for v in named)), texts[-1]).strip()
        bound.append((f, idx, by, label[:200], per_axis))
    per: dict[int, list[tuple[dict[str, Any], str, str]]] = {}
    for f, named_k, by, label, _ in bound:
        for k in named_k or ():
            per.setdefault(k, []).append((f, by, label))
    bound_g = [f["g"] for f, idx, *_ in bound if idx]
    loose = [(n, f) for n, (f, idx, *_) in enumerate(bound) if not idx and not any(_same(f["g"], b) for b in bound_g)]
    unbound = [k for k in every if k not in per]
    rest: tuple[dict[str, Any], str] | None = None
    if loose and unbound and max(f["g"] for _, f in loose) <= (1 + SAME_WEIGHT) * min(f["g"] for _, f in loose):
        left = max((f for _, f in loose), key=lambda f: f["g"])
        if any("segment" in f and any("segment" in b and b["row"] == f["row"] and b.get("image") == f.get("image")
                                      and b.get("from") == f.get("from") for b, idx, *_ in bound if idx)
               for _, f in loose):
            rest = (left, "row_default")
        elif words and any(sum(w in _plain(context[n]) for w in words) >= 2 for n, _ in loose):
            rest = (left, "title_model")
        else:
            for x in axes:
                vals = {opts[k][x] for k in every}
                if len(vals) == 2 and len({opts[k][x] for k in unbound}) == 1 \
                        and not {opts[k][x] for k in per} & {opts[k][x] for k in unbound}:
                    rest = (left, "two_models")
                    break
    out: list[dict[str, Any]] = []
    for k in range(len(options)):
        ws = per.get(k, [])
        if ws and max(f["g"] for f, *_ in ws) <= (1 + SAME_WEIGHT) * min(f["g"] for f, *_ in ws):
            f, by, label = max(ws, key=lambda w: w[0]["g"])
            out.append({"g": f["g"], "by": by, "label": label, "weights": stated, "confidence": _BIND_CONFIDENCE[by],
                        "fact": f})
        elif ws:
            out.append({"g": None, "by": "conflict"})
        elif rest:
            out.append({"g": rest[0]["g"], "by": rest[1], "label": None, "weights": stated,
                        "confidence": _BIND_CONFIDENCE[rest[1]], "fact": rest[0]})
        else:
            out.append({"g": None, "by": "unbound"})
    if any(o["by"] in ("same_row", "label_above", "typed_label", "image_heading") for o in out):
        return out
    return _by_size_order(pool, stated, opts, axes)


def _part(name: str, value: float, source: str, fact: dict[str, Any] | None = None, **more: Any) -> dict[str, Any]:
    """One part of a composed field: its value, where it came from (`from`: "stated", how the items were
    totalled, BASELINE, the field it is) and the row it was read in."""
    return {"part": name, "value": round(value), "from": source, **({"quote": fact["quote"]} if fact else {}), **more}


def _composed(how: str, confidence: int, baselines: dict[str, Any], parts: list[dict[str, Any]]) -> dict[str, Any]:
    """A composed field: the sum of its parts. `baseline`: who approved the operator's amounts in it, and when."""
    total = sum(x["value"] for x in parts)
    by = {"baseline": {k: baselines[k] for k in ("approved_by", "approved_at")}} \
        if any(BASELINE in x["from"] for x in parts) else {}
    return {"value": {"min": total, "max": total}, "source": COMPOSED, "confidence": confidence, "how": how,
            "parts": parts, **by}


def compose(facts: dict[str, Any], item_count: int | None, container: bool | None, profile: Profile,
            baselines: dict[str, Any], ladies: bool = False) -> dict[str, dict[str, Any]]:
    """The fields of a set composed from its parts, for where the seller states none (the owner, 2026-11-10: the
    flat category default is the last resort). A part comes from the product's own data when it is there, from
    the operator's `baselines` (the block of the category's row in category_measures.json) when it is not:

      product_weight_g    the items (_items_total) + the container: nothing when the set has none, its stated
                          weight, else the baseline's
      package_length_mm   the longest item read (longest_item), else the baseline's, + the baseline margin
      package_width_mm,   the baseline box sides of a set without the container / with it
      package_height_mm
      (package_weight_g   the product's weight as the field ends up + the baseline carton: merge_fields, _boxed)

    Unknown, so left to the default: the weight when the item count or the container's state cannot be told,
    the two sides when the container's state cannot. item_count and container are the listing's (the title, an
    option value, a 상품정보 row, a paid add-on); None: the images' count; the typed text's sentences on the
    container, then the images' (a no wins over a yes). The count is the items' own table's when one table is
    the whole set and the listing counts more (pieces) or nothing (_items_total; `count_from`: "table", and
    `count_listed`: what the listing said). Confidence 3: worked out wholly from the seller's own figures, only
    the margin the operator's (the items' exact sum, the container absent or its weight stated, the count the
    listing's and the container's state not from the images; the length from the longest item read). 2: a
    baseline or a weak part is in it (the count x the median, the images' count or sentence, a count only the
    table gives)."""
    p, b, one = profile, baselines, profile.item[:-1]
    out: dict[str, dict[str, Any]] = {}
    said = "listing"
    if container is None:
        for typed in (True, False):                   # the typed text's sentences, then the images'
            no, yes = ([f for f in facts[k] if ("from" in f) == typed] for k in ("container_no", "container_yes"))
            if no or yes:
                container, said = not no, TYPED if typed else SOURCE     # "본 풀세트는 골프백 미포함 제품입니다"
                break                                                    # wins over a yes
    flags: list[str] = []
    if container is None and facts.get("container_closed"):   # a closed composition with no bag in it (weak)
        container, said = False, TYPED if any("from" in f for f in facts["container_closed"]) else SOURCE
    if container is None and p.container_assumed and (item_count or image_count(facts)
                                                      or _items_total(facts["item_weights"], None, p, b["item_g"])):
        container, said, flags = True, BASELINE, ["container_assumed"]    # the clubs known, the bag not: the heavy
                                                                          # side, flagged (the owner, 2026-11-11)
    longest = longest_item(facts, p, ladies)
    out["package_length_mm"] = _composed(f"longest {one} + margin", 3 if longest else 2, b, [
        _part(f"longest {one}", longest["mm"], "stated", longest) if longest else
        _part(f"longest {one}", b["longest_item_mm"], BASELINE), _part("margin", b["length_margin_mm"], BASELINE)])
    if container is None:
        return out
    sides, state = (b["sides_with_container_mm"], f"with {p.container}") if container else \
        (b["sides_mm"], f"no {p.container}")
    for name, side in zip(SIDES[1:], sides):
        out[name] = _composed(f"box side, {state}", 2, b, [_part("box side", side, BASELINE, said_by=said)])
        if flags:
            out[name]["flags"] = flags
    count = item_count or image_count(facts)
    total = _items_total(facts["item_weights"], count, p, b["item_g"])
    if total:
        items, how, rows, n = total                   # n: the count used, the table's own when it is the whole set
        box = max(facts["container_weights"], key=lambda f: f["g"], default=None) if container else None
        counted = {"count_from": "table", **({"count_listed": item_count} if item_count else {})} if n != count else \
            {"count_from": "listing" if item_count else SOURCE}
        parts = [_part(p.item, items, how, rows[0] if rows else None, **counted),
                 _part(p.container, box["g"] if box else b["container_g"] if container else 0,
                       "stated" if box else BASELINE if container else "not in the set", box, said_by=said)]
        sure = how.startswith("sum of") and (box or not container) and item_count == n and said != SOURCE
        out["product_weight_g"] = _composed(f"{p.item} + {p.container}" if container else f"{p.item}, {state}",
                                            3 if sure and not flags else 2, b, parts)
        if flags:
            out["product_weight_g"]["flags"] = flags
    return out


def _items_total(weights: list[dict[str, Any]], count: int | None, profile: Profile,
                 baseline_g: float) -> tuple[float, str, list[dict[str, Any]], int] | None:
    """The items' total weight -> (g, how, its rows, the count used); None: no count, the listing's or a table's.
    `count`: the listing's, else the images'. The first of

      1  one table that gives exactly one weight per item of the set, as many values as the count: their sum
         ("총중량(g) / 308 / 326 / 360 / 376 / 382 / 388 / 394 / 401 / 412 / 545" of a 10-club set: 3892 g, where
         10 x the median of the page's 20 values gave 3975; 11659201020). A table is one row, the rows of one
         image (or of the typed text) under one label ("클럽무게(g) / 290", "... / 315", "... / 330 / 341", ...:
         13719960843; not a driver's, an iron set's and a putter's tables of a combination set, each under its
         maker's label: 13229172406), or the rows under one header
      2  the seller's own table before the listing's "pieces": a full table, when the count is up to pieces_over
         (3) more than its length, or when nothing states a count: its sum, and its length is the count
         ("총클럽개수 12개" counts the bag and two head covers: the nine rows "Driver / ... / 336" to "Putter / ... /
         532" are the clubs, 3955 g where 12 x the median gave 5340, 8053135821; "11피스" with the bag, the ten
         typed weights 3634 g, 13657325637; no count stated and twelve clubs under one header, 7674852369).
         Full: one row or the rows under one header (not rows gathered under a label: the two rows of
         13446843026 hold 11 of its 12 clubs), at least full_items (9) weights, the heaviest full_last_g
         (475 g) and up: the ladder ends at its last item, the putter. With no count, full tables of two
         lengths are two sets: no count
      3  the count x the median item weight, only when the weights read cover at least half of the items: as
         many items as half the count (weights within same_item, 2 %, of each other are one item's: a club by
         two flexes is not two clubs, 10816781893), the heaviest set_spread x the lightest (a driver by nine
         shafts, two woods and a utility, 292-340 g, said 3090 g for a 10-club set of about 3.8 kg: 8029218821;
         4 weights of 9 clubs, the driver's and the wood's: 13728931694)
      4  the count x the operator's baseline item weight

    Of several tables in 1 or 2 (the R and the S set) the lightest."""
    tables: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for f in weights:
        block = f.get("image", TYPED)
        for key in ((block, "row", f["row"]), (block, f["table"])):
            tables.setdefault(key, []).append(f)
    one = profile.item[:-1]
    spread = profile.short_spread if count and count <= profile.short_set else profile.set_spread
    sets = {key: t for key, t in tables.items()
            if max(f["g"] for f in t) >= spread * min(f["g"] for f in t)}
    sums = [t for t in sets.values() if len(t) == count]
    if not sums and profile.full_items:
        sums = [t for key, t in sets.items() if (len(key) == 3 or isinstance(key[1], int))
                and profile.full_items <= len(t) <= profile.count[1] and max(f["g"] for f in t) >= profile.full_last_g
                and (count is None or len(t) < count <= len(t) + profile.pieces_over)]
        if count is None and len({len(t) for t in sums}) > 1:
            sums = []
    if sums:
        rows = min(sums, key=lambda t: sum(f["g"] for f in t))
        return sum(f["g"] for f in rows), f"sum of {len(rows)} {one} weights", rows, len(rows)
    if count is None:
        return None

    def distinct(t: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for f in sorted(t, key=lambda f: f["g"]):  # "약252 / 약255": one club by two flexes
            if not out or f["g"] > out[-1]["g"] * profile.same_item:
                out.append(f)
        return out

    # 2026-11-11 (300 sets), each a table of the page that is not the whole set:
    # a reference item's weight for the items not stated: "무게(g) | 297 | 320 | 353 | 410(#7) | 528" of 11 clubs:
    # 297 + 320 + 353 + 528 + 7 x 410 (12049132531)
    # the other clubs are the page's other weights, one per club (10816332813: the driver 252 and the utility 292
    # in their own images, "#7약320g" for the seven irons)
    ref = next((f for f in weights if f.get("ref")), None)
    if ref:                                         # the others of its own image (or of the typed text): a page's
        block = ref.get("image", TYPED)             # other images show the brand's other lineups (9343324012)
        others = distinct([f for f in weights if not f.get("ref") and f.get("image", TYPED) == block
                           and not ref["g"] / profile.same_item <= f["g"] <= ref["g"] * profile.same_item])
        if len(others) < count:
            n = count - len(others)
            return (sum(f["g"] for f in others) + ref["g"] * n,
                    f"{len(others)} {one} weights + reference {one} weight x {n}", others + [ref], count)
    # per-row tables that together are the set: the driver's card, the woods', the irons' (one row each)
    by_row = [distinct(t) for key, t in tables.items() if len(key) == 3]
    if len(by_row) >= 2 and sum(len(t) for t in by_row) == count:
        rows = [f for t in by_row for f in t]
        if max(f["g"] for f in rows) >= spread * min(f["g"] for f in rows):
            return sum(f["g"] for f in rows), f"sum of {count} {one} weights", rows, count
    # one table of half the set or more: its items + its own median for the rest (count x the page's median mixed
    # the other lineups in; the baseline club is lighter than the irons and the putter missing: 12733446652)
    # (its values as read: a ladder's steps are 2 %, so no value is merged here)
    part = max((t for t in tables.values() if len(t) < count), key=len, default=[])
    if count / 2 <= len(part) < count and max(f["g"] for f in part) >= spread * min(f["g"] for f in part):
        rest = statistics.median(f["g"] for f in part)
        return (sum(f["g"] for f in part) + (count - len(part)) * rest,
                f"{len(part)} {one} weights + {count - len(part)} x their median", part, count)
    grams, items, last = [f["g"] for f in weights], 0, 0.0
    for g in sorted(grams):                         # "약252 / 약255": one club by two flexes
        if g > last * profile.same_item:
            items, last = items + 1, g
    if items * 2 >= count and max(grams) >= spread * min(grams):
        return statistics.median(grams) * count, f"{count} {profile.item} x median {one} weight", weights, count
    return count * baseline_g, f"{count} {profile.item} x {BASELINE} {one} weight", [], count


def own_box(facts: dict[str, Any], block: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The box of an item that is its own container (a stand bag; a row's `own_box` block, 2026-11-27): the item's
    stated size + the operator's margins, the three sides whole or not at all. Only a size whose longest side is in
    the block's `long_mm` and whose other two are in `side_mm` (a stand bag's body, 80-100 cm: never the height with
    the hood up, "H / 129cm", nor a Boston bag's 48 cm; centimetres marked mm read as cm); two such sizes more
    than 30 mm apart (two models in one listing) give nothing. A stated box (packed_boxes) goes before it
    (merge_fields)."""
    lo, hi = block["long_mm"]
    s_lo, s_hi = block["side_mm"]
    def body(mm: list[float]) -> bool:
        return lo <= mm[0] <= hi and all(s_lo <= side <= s_hi for side in mm[1:3])
    # "사이즈 / 7.5인치 (29 x 90 x 19mm)": centimetres marked mm, a body of 9 cm (the stand-bag 100 review,
    # 2026-11-27, 10326037559): read x10 when only that is a body
    sizes = [f if body(f["mm"]) else {**f, "mm": [v * 10 for v in f["mm"]]} for f in facts["product_sizes"]
             if body(f["mm"]) or re.search(r"\dmm", f.get("quote", "").replace(" ", ""), re.I)
             and body([v * 10 for v in f["mm"]])]
    if not sizes:
        return {}
    first = sizes[0]["mm"]
    if any(max(abs(a - b) for a, b in zip(f["mm"], first)) > 30 for f in sizes):
        return {}
    margins = (block["length_margin_mm"], block["side_margin_mm"], block["side_margin_mm"])
    return {name: _composed("item size + margin", 3, block,
                            [_part("item", side, "stated", sizes[0]), _part("margin", margin, BASELINE)])
            for name, side, margin in zip(SIDES, first, margins)}


# ---- a pair of shoes (2026-11-27, golf shoes 50001740: the review of 223 live shoes; a row's `pair_of` block) -----
# 61 of 223 shoes state a weight, none a box; 54 of the 61 state one shoe (한쪽발, 외발, 1쪽, 1pcs, or a value only
# one shoe can be), so the core's "the heaviest stated weight" is wrong twice over: a shoe is sold as a pair, and the
# server bound "무게 : 470g (27.5cm 외발)" (New Balance 13651508341) to its size-275 variant alone, as the pair's (7
# products, 9 variants: Descente 12153299165 "실측(240) ... 중량292g" on its three 240 variants). With the block the
# product's weight is the pair, read for the whole product (every variant; the reference size is a note: sizes differ
# by about 10 %, under any price step), and the package weight the pair + the block's carton. Read (labelled grams):
#   "무게 : 약 425g(한쪽발 25.5cm)", "-중량: 308 g (사이즈 250mm)"           the label, then grams (P1)
#   "25.5cm 기준 중량 : 약 430g", "※ 중량은 25.0cm 한쪽 기준 약 325g"     the size before the label (P2)
#   "무게 | WEIGHT | 260기준/396(g)", "중량 / 269~296g"                  OCR rows; a range within 15 %: its middle (P3)
#   "무게 (1쪽 기준): 약 330g", "중량(한쪽발) / 약 420g(25.5cm)"          a word inside the label (P4)
#   "소재 / 제품무게(260한컬레기준) / 제조사" over "... / 720 g / ..."     a header over its values (P5)
#   "280g / 35mm / 95mm" over "한쪽당무게 / 굽높이 / 발볼넓이"             the values above their header (P6, PAYNTR)
#   "【중량】" then "약 385g (한쪽, 25.5cm 기준)"                         the label line, the value line (P7)
#   "치수 | 실측(240) 사이즈(cm)-굽높이3.5 중량292g", "치수 / 220~250mm/중량약220g"   a weight on a size row (P8)
# and the server's own weight rows (the notice's "중량: 255mm / 약425g (1pcs)", 10650252456). One shoe or a pair: a
# one-shoe word gives x2, a pair word (켤레; OCR 한컬레 / 한결레) the value, no word the value's band: one_g one shoe
# (x2), pair_g a pair, between them (500-600 g) nothing. Never: a range wider than 15 %, an upper bound ("약 300g 이하
# (25.0cm 단일화 기준)", 12415931375: _SKIP_ROW), an insole ("일반 깔창 약 21g", 8752851422), a shoe bag, socks or
# another item's row, a cross-sell block or a review (_readable: a rangefinder ad's "125g", 6520680652, a tennis
# racket's "255g", 12670513142, have no label anyway), a scale photo with no label ("775", 5114581014), a row under
# NUMBER_CONF ("3809" for 380g, 11630957847). Confidence 5: typed with its word; 4: an image's, or by the value alone.
PAIR_OF = ("carton_g", "one_g", "pair_g")
_SHOE_LABEL = re.compile(r"(?<!몸)(?:무게|중량)(?!\s*(?:감|중심|배분|분산|를|을))|\bwe(?:ight|ght|iht)\b", re.I)
# not a band or a bound: "500g대인 보통 골프화와 비교했을 때" (11886292855, prose), OCR's "/500g미|만" (5959162459)
# grams of three digits, or a pair's four ("1020g", "1,020g": pair_g runs to 1100; the reviewer, 2026-11-27); a kg
# weight ("0.85kg") is not read: no collected shoe states one, and the variant keeps the default
_SHOE_NUM = r"(?:1,?\d{3}|\d{3}(?:[.,]\d{1,2})?)"
_SHOE_G = re.compile(r"(?<![\d.,~])(" + _SHOE_NUM + r")(?:\s*[~\-]\s*(" + _SHOE_NUM + r"))?\s*"
                     r"(?:\(\s*g\s*\)|g|그램)(?![a-z])(?!\s*(?:대|미\W{0,2}만|이상|이하|초과|보다|더|가볍|줄))", re.I)
# a comparison, never the shoe's statement; 대비 / 기존 모델 / 타사 / 경쟁: a comparison chart's rows (the reviewer's
# probes "기존 모델 450g" under a bare "WEIGHT", "타사 제품 대비 30% 가벼운 330g", 2026-11-27: none in the 399 shoes)
_SHOE_PROSE = re.compile(r"비교|보다\s*(?:가볍|무겁)|가벼워|줄였|대비|기존\s*모델|타사|경쟁")
# an approximation's words, which _SKIP_ROW skips a row for: a shoe's own weight row keeps them (9172681706, the
# notice's "중량: 800g 내외", 2026-11-27); its bounds (이하, 미만, 초과, 이상), shipping and review words still skip
_SHOE_APPROX = re.compile(r"내외|오차|차이가?\s*있을|다를\s*수")
_SHOE_BARE = re.compile(r"(?<![\d.,~])(\d{3}(?:[.,]\d{1,2})?)(?![\d.,~])")    # a "무게(g)" column's bare grams
# the review's words; 한 발 (10865850387 "■ 한 발 무게 : 약 425g") and 편족 (13690829996 "1개 편족") from the server's rows
_ONE_SHOE = re.compile(r"한\s*쪽|1\s*쪽|외\s*발|편\s*측|편\s*족|한\s*짝|단일\s*화|1\s*pcs|한\s*발", re.I)
_PAIR_WORD = re.compile(r"켤레|한\s*[컬결]레", re.I)
_NOT_SHOE = re.compile(r"깔창|인솔|insole|슈즈\s*백|신발\s*가방|파우치|양말|socks?|볼\s*마커|골프공|(?<![가-힣])볼(?![가-힣])",
                       re.I)
RANGE_SPAN = 0.15


def check_pair_of(block: Any) -> None:
    """A `pair_of` block whole, approved and explained (as package_measures.check_row checks `own_box`): carton_g a
    number > 0, one_g and pair_g [min, max] with one_g below pair_g, item, approved_by, approved_at, basis."""
    try:
        good = set(block) == {*PAIR_OF, "item", "approved_by", "approved_at", "basis"} and all(block.values()) \
            and type(block["carton_g"]) in (int, float) and block["carton_g"] > 0 \
            and all(len(block[k]) == 2 and 0 < block[k][0] < block[k][1] for k in ("one_g", "pair_g")) \
            and block["one_g"][1] <= block["pair_g"][0]
    except (KeyError, TypeError):
        good = False
    if not good:
        raise ValueError(f"pair_of needs item, {', '.join(PAIR_OF)} (carton_g > 0; one_g and pair_g [min, max], one_g "
                         "under pair_g), approved_by, approved_at and basis, and nothing else")


def _shoe_grams(text: str) -> float:
    """A shoe weight's grams: "1,020" is a thousands comma (four digits), "616,8" a decimal one."""
    return float(text.replace(",", "")) if re.fullmatch(r"1,\d{3}", text) else _num(text)


def _shoe_value(text: str, bare: bool = False) -> float | None:
    """The grams of a shoe's weight cell: one value or the middle of a range within RANGE_SPAN; None: none, two, or a
    wider range. bare: a column labelled in grams, the unit may be left out ("무게(g)" over "425")."""
    found = list(_SHOE_G.finditer(text)) or (list(_SHOE_BARE.finditer(text)) if bare else [])
    if len(found) != 1:
        return None
    lo = _shoe_grams(found[0].group(1))
    hi = _shoe_grams(found[0].group(2)) if found[0].lastindex and found[0].lastindex >= 2 and found[0].group(2) else lo
    if hi < lo or hi > lo * (1 + RANGE_SPAN):
        return None
    return (lo + hi) / 2


def _as_pair(g: float, words: str, block: dict[str, Any]) -> tuple[float, str] | None:
    """(the pair's grams, how) of a shoe's stated weight by its words, else by its value's band; None: not a shoe's."""
    one, pair = block["one_g"], block["pair_g"]
    if _ONE_SHOE.search(words):
        return (g * 2, "one shoe x2") if _in(g, one) else None
    if _PAIR_WORD.search(words):
        return (g, "a pair") if _in(g, pair) else None
    if _in(g, one):
        return g * 2, "one shoe x2 (by its value)"
    if _in(g, pair):
        return g, "a pair (by its value)"
    return None


def _shoe_rows(rows: list[str], sep: str) -> list[tuple[int, float, str, bool]]:
    """(row, grams, the words around it, worded in the value's own rows) of each labelled shoe weight of a block."""
    out = []
    readable = dict(_readable([_SHOE_APPROX.sub(" ", r) for r in rows]))
    for i, row in readable.items():
        if _NOT_SHOE.search(row) or _SHOE_PROSE.search(row) or not (m := _SHOE_LABEL.search(row)):
            continue
        g = _shoe_value(row[m.end():m.end() + 60])                    # P1-P4, P8: the grams after the label
        if g is not None:
            out.append((i, g, row, True))
            continue
        cells = [c.strip() for c in row.split(sep)]
        at = next((j for j, c in enumerate(cells) if _SHOE_LABEL.search(c)), None)
        if at is None or _SHOE_G.search(row):
            continue
        bare = bool(re.search(r"\(\s*g\s*\)", cells[at]))
        for k in [i + 1, i + 2, i + 3, i - 1]:                        # P5 / P7 below, P6 above
            other = readable.get(k)
            if other is not None and _SHOE_PROSE.search(other):
                break                                                 # a comparison chart under the label
            if other is None or _NOT_SHOE.search(other) or (k < i and not _SHOE_G.search(other)):
                continue
            values = [c.strip() for c in other.split(sep)]
            if len(cells) == 1:                                       # the label alone: the value line's one weight
                g = _shoe_value(other)
            elif len(values) == len(cells):
                g = _shoe_value(values[at], bare)
            else:
                g = _shoe_value(other) if len(_SHOE_G.findall(other)) == 1 else None
            if g is not None:
                out.append((k, g, f"{row} {other}", True))
                break
            if _SHOE_LABEL.search(other):                            # the next label: no value of this one
                break
    return out


def pair_weight(images: list[list[Any]], typed: list[str], block: dict[str, Any],
                stated: list[str] | None = None) -> dict[str, Any] | None:
    """The pair's weight of a pair of shoes (a row's `pair_of` block; see above) for the whole product -> a fact
    {g, confidence, how, quote, row, image | from} (the heaviest pair read; typed first among equals), None: none
    read. images: the OCR rows ([text, conf]); typed: the typed description's lines; stated: the server's weight rows
    (specs.measures quotes: the notice's, the typed text's), read as typed lines."""
    found: list[dict[str, Any]] = []
    extra = [line for q in stated or [] for line in re.split(r"[\r\n]+", q) if line.strip()]
    blocks: list[tuple[int | None, str, list[Any]]] = [(n, " / ", raw) for n, raw in enumerate(images)]
    for n, sep, raw in blocks + [(None, " | ", list(typed)), (None, " | ", extra)]:   # a cross-sell cuts its own
        rows = [r if isinstance(r, str) else r[0] for r in raw]
        confs = [1.0 if isinstance(r, str) else r[1] for r in raw]
        for i, g, words, _ in _shoe_rows(rows, sep):
            if confs[i] < NUMBER_CONF:
                continue
            got = _as_pair(g, words, block)
            if got is None:
                continue
            pair, how = got
            worded = "value" not in how
            where = {"from": TYPED} if n is None else {"image": n}
            found.append({**where, "row": i, "quote": words[:200], "g": round(pair),
                          "confidence": 5 if n is None and worded else 4, "how": f"stated weight, {how}"})
    if not found:
        return None
    return max(found, key=lambda f: (f["g"], f["confidence"]))


def package_for(fields: dict[str, Any], facts: dict[str, Any], item_count: int | None, container: bool | None,
                plausible: dict[str, dict[str, float]] | None = None, profile: Profile | None = None,
                baselines: dict[str, Any] | None = None, ladies: bool = False,
                counted: dict[str, tuple[float, float]] | None = None,
                own: dict[str, Any] | None = None,
                pair: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[str]]:
    """One variant's five fields with the description's statements and the composition merged in -> (fields,
    names no longer today's). plausible, baselines: the blocks of the category's row in the operator's table,
    when it has them; no composition without the block or without a profile. counted: the weights plausible for
    the variant's count of clubs (package_measures.count_band). own: the row's `own_box` block (an item that is
    its own container): the box from its size (own_box), the package's weight its weight + the block's carton.
    pair: the row's `pair_of` block (a pair of shoes; facts["pair"] from pair_weight): the package's weight the
    pair's + the block's carton."""
    made = compose(facts, item_count, container, profile, baselines, ladies) if profile and baselines else \
        own_box(facts, own) if own else {}
    return merge_fields(fields, guess(facts, profile), plausible, profile, made, baselines or own or pair, counted)


def bands(plausible: dict[str, dict[str, float]] | None, profile: Profile | None) -> dict[str, tuple[float, float]]:
    """The band a value must fall in, per field: the operator's (category_measures.json `plausible`), else the
    profile's, else the core's."""
    out: dict[str, tuple[float, float]] = dict(CORE_PLAUSIBLE)
    out.update({name: (lo, hi) for name, lo, hi in (profile.plausible if profile else ())})
    out.update({name: (b["min"], b["max"]) for name, b in (plausible or {}).items()})
    return out


def today_value(field: dict[str, Any]) -> float | None:
    """The number today's way uses: a seller's value (its max), a default's central; a contradiction alone: None."""
    if "value" in field:
        return field["value"]["max"]
    return field.get("central")


def _brief(field: dict[str, Any]) -> dict[str, Any]:
    """What `compared` keeps of the other value: its number, source, confidence and how (not the default's whole
    table row, a quote or the parts: the winner carries its own evidence)."""
    brief = {"value": today_value(field), "source": field.get("source"), "confidence": field.get("confidence"),
             "how": field.get("how"), "flags": field.get("flags"), "from": field.get("from")}
    return {k: v for k, v in brief.items() if v not in (None, [])}


def _boxed(product: dict[str, Any], baselines: dict[str, Any]) -> dict[str, Any]:
    """The package's weight: the product's weight as its field holds it (the seller's, a statement of the
    description, the composition) + the baseline carton. 3 when that weight is the seller's own figure (3 and
    up), else 2. 6630856593: "중량: 약11.5kg" with a default package of 7000 g, below its contents."""
    return _composed("product weight + carton", 3 if product.get("confidence", 0) >= 3 else 2, baselines,
                     [_part("product", product["value"]["max"], FIELDS[0]),
                      _part("carton", baselines["carton_g"], BASELINE)])


def merge_fields(fields: dict[str, Any], stated: dict[str, dict[str, Any]],
                 plausible: dict[str, dict[str, float]] | None = None, profile: Profile | None = None,
                 composed: dict[str, dict[str, Any]] | None = None,
                 baselines: dict[str, Any] | None = None,
                 counted: dict[str, tuple[float, float]] | None = None) -> tuple[dict[str, Any], list[str]]:
    """-> (fields, names no longer today's). Per field, the first of (the owner, 2026-11-10):

      the seller's value of the server path (source_stated)   kept, whatever the description says
      a statement of the field in the description (guess)      in place of the category default, whatever its size
      the composition (compose; the package's weight: _boxed)  in place of the default
      the flat category default                                the last resort

    The value not kept travels as `compared` (under a statement or a composition: the default it replaced).
    A box is one statement, its three sides taken whole or not at all (`box_not_whole`: of a gift's "패키지
    사이즈 30 x 20 x 10cm" the 300 mm length is refused, and 200 x 100 must not stay as the sides of a 1250 mm
    package). Never taken (`rejected`; `refused` under the composition that stood in): a statement outside the
    field's band (bands()), any value above the band or more than MAX_RATIO x today's. A composition is never
    refused for being under the band: a driver, a wood and a hybrid are 3 x 340 g, under any set's weight, and
    the count and the bag's state are known (13302492097 stayed at the flat 5700 / 7000 g). A stated packed
    weight stands also under the product's weight: over a composition it is the seller's word against an
    estimate; under the seller's own product weight (4-5) it is taken with `flags: ["below_contents"]` (a box
    weighs at least what is in it: the operator decides; transform then keeps no product weight above the package:
    product_over_package, 2026-11-17). `counted` (package_measures.count_band, 2026-11-17): a statement outside the
    band of the variant's count of clubs is refused too (`implausible_for_count`)."""
    out, taken = dict(fields), []
    limits = bands(plausible, profile)

    def absurd(name: str, g: dict[str, Any], stated: bool = True) -> str | None:
        v, base = g["value"]["max"], today_value(fields[name])
        if v > limits[name][1] or stated and v < limits[name][0]:
            return "implausible_for_category"
        if stated and counted and name in counted and not counted[name][0] <= v <= counted[name][1]:
            return "implausible_for_count"               # one count's figure on another count's variant (D1)
        ratio = (plausible or {}).get(name, {}).get("max_ratio", MAX_RATIO)   # a row's own (category_measures.json)
        return "far_above_today" if base and v > base * ratio else None

    no = {name: absurd(name, g) for name, g in stated.items() if name in fields}
    if any(no.get(name) or "value" in fields[name] for name in SIDES if name in no):
        no.update({name: no.get(name) or "box_not_whole" for name in SIDES})
    for name in FIELDS:
        now, said, made = fields.get(name), stated.get(name), (composed or {}).get(name)
        if not now:
            continue
        product = out.get(FIELDS[0], {})                # as merged: the seller's, a statement, the composition
        if name == FIELDS[1] and "value" in product:
            made = _boxed(product, baselines) if baselines else made
            if said and said["value"]["max"] < product["value"]["max"] and product.get("confidence", 0) >= 4:
                said = {**said, "flags": ["below_contents"]}      # two statements of the seller: both kept
        if "value" in now:                              # the seller's own: nothing replaces it
            if other := said or made:
                out[name] = {**now, "compared": _brief(other)}
            continue
        refused = {**_brief(said), "rejected": no[name]} if said and no.get(name) else None
        why = absurd(name, made, False) if made else None
        if said and not refused:
            out[name] = {**said, "compared": _brief(now)}
        elif made and not why:
            out[name] = {**made, "compared": _brief(now), **({"refused": refused} if refused else {})}
        else:
            lost = refused or made and {**_brief(made), "rejected": why}
            if lost:
                out[name] = {**now, "compared": lost}
            continue
        taken.append(name)
    return out, taken


# ---- a product weight above the package's (2026-11-17, the resend review D2) ----------------------------------
# Never sent: a box weighs at least what is in it. Amazon's "Item Weight" in these imports is the shipping weight:
# 69 Golf 13480790720 "Item Weight | 2.84 Kilograms" beside its siblings' "Package Weight" 2.84 / 2.79 kg
# (13370257430, 13164548371); Detroit 13370268119 / LAZRUS 13389498451 "Item Weight : 3.2 Pounds" (1451 g) beside
# "Package Weight : 1.45 Kilograms"; Yamato 13372131108 1.68 kg beside 1.63 kg. Over a default package it is read as
# the package's weight (its kind left open: confidence 4), when the package's band takes it; any other seller's
# product weight above the package gives way to the category default (the variant's count's, see transform).
# The label: _UNBOXED_UNSAID, Amazon's (_AMAZON_WEIGHT, below) or a bare "무게" / "중량" / "Weight" that says neither
# product nor box: a junior set's "무게 : 약 5kg" (13024454637, bag and clubs) over the 4500 g default box.
_UNBOXED_UNSAID = re.compile(r"item\s*weight|product\s*weight|품목\s*무게|^\W*(?:무게|중량|weight)\s*[:：|]", re.I)
ABOVE_FLAGS = ("below_contents", "below_stated_product")


def product_over_package(fields: dict[str, Any], default: dict[str, Any],
                         package_band: tuple[float, float]) -> tuple[dict[str, Any], list[str]]:
    """-> (fields, names changed). The seller's product weight (the server's or the description's) above the
    package's: the package's own weight when the package is a default, the quote's label says no more than "weight"
    (Amazon's Item Weight, a bare 무게) and the package's band (package_band) takes it; the product weight then, or else, the category default `default`
    (`compared` the refused one, `rejected: above_package`), or the box's own weight when the default is above it
    too (`flags: ["capped_to_package"]`). A default product weight above a stated box is not the seller's: left (the
    owner's 13372006463). The package's below_contents / below_stated_product flags go with the refused weight."""
    product, package = fields.get(FIELDS[0]) or {}, fields.get(FIELDS[1]) or {}
    box = today_value(package) if package else None
    if product.get("source") not in ("source_stated", SOURCE) or "value" not in product or box is None \
            or product["value"]["max"] <= box:
        return fields, []
    weight, out, names = product["value"]["max"], dict(fields), [FIELDS[0]]
    if package.get("source") == "category_default" and _UNBOXED_UNSAID.search(product.get("quote") or "") \
            and package_band[0] <= weight <= package_band[1]:
        kept = {k: v for k, v in product.items() if k not in ("compared", "flags", "also")}
        out[FIELDS[1]] = {**kept, "confidence": 4, "flags": ["item_weight_as_packed"], "compared": _brief(package),
                          **({"how": "stated weight read as packed (Item Weight above the package)"}
                             if product.get("source") == SOURCE else {})}
        names.append(FIELDS[1])
        box = weight
    refused = {**_brief(product), "rejected": "above_package"}
    if default.get("central", 0) <= box:
        out[FIELDS[0]] = {**default, "compared": refused}
    else:                                            # the default above the box too (a junior club's 363 g over
        kept = {k: v for k, v in product.items() if k not in ("compared", "also", "flags")}     # 360 g, 13388597147)
        out[FIELDS[0]] = {**kept, "value": {"min": box, "max": box}, "compared": refused,
                          "flags": [*(product.get("flags") or []), "capped_to_package"]}
    if set(package.get("flags") or []) & set(ABOVE_FLAGS) and FIELDS[1] not in names:
        flags = [f for f in package["flags"] if f not in ABOVE_FLAGS]
        out[FIELDS[1]] = {**{k: v for k, v in package.items() if k != "flags"}, **({"flags": flags} if flags else {})}
    return out, names


# ---- a wedge set's weight from its clubs' (compose_by_count, 50002783, 2026-11-17) ------------------------------
# The block of the category's row (category_measures.json, checked by package_measures._check_compose) says how; the
# numbers are the operator's, none is made up here. A wedge set weighs its clubs, about 460 g each, no constant part.
_CLUB_LABEL = re.compile(r"(?:클럽|총|club|クラブ)?\s*(?:중량|무게|weight|重量|総重量)", re.I)
_CLUB_PART = re.compile(r"헤드|head|샤프트|shaft|그립|grip|ヘッド|シャフト|グリップ|바운스|bounce|스윙\s*웨이트|swing", re.I)
_CLUB_G = re.compile(r"(?<![\d.])(\d{3})(?:\.\d)?\s*(?:g(?![a-z])|그램)?(?![\d.%])(?!\s*(?:stainless|스테인|steel|sus))",
                     re.I)                       # "431 Stainless Steel" is a steel (13163057497), not 431 g
_REFERENCE = re.compile(r"기준|추정|상정|[#＃]\s*[57](?!\d)|(?<![\d.])[57]\s*번|(?<![\d.])7i(?![a-z])|[\[(]\s*[57]\s*[\])]",
                        re.I)                    # "[7]약413g" (Yamaha RMX 13414959468)
_AMAZON_WEIGHT = re.compile(r"item\s*weight|product\s*weight|품목\s*무게", re.I)   # GoSports 424 g for a set
_SET_COUNT = re.compile(r"(?<!\d)([2-6])\s*(?:개|종|pcs?|피스|자루|본|p(?![a-z])|-?\s*piece)", re.I)
_LOFT_RUN = re.compile(r"(?<!\d)((?:4[4-9]|5\d|6[0-4])(?:\s*(?:°|도)?\s*[+,/&]\s*(?:4[4-9]|5\d|6[0-4]))+)")
_MEN = re.compile(r"남성|남자|(?<![a-z])men'?s?(?![a-z])|맨즈", re.I)
_WOMEN = re.compile(r"여성|여자|레이디|ladies|women'?s?|우먼", re.I)


def club_weights(lines: list[str], band: dict[str, float]) -> list[tuple[list[int], str]]:
    """(grams, quote) of each line with a weight label, no part word (head, shaft, grip) and 3-digit weights in the
    club band; the value may stand on the next line when that one has no label."""
    out = []
    for i, line in enumerate(lines):
        if not _CLUB_LABEL.search(line) or _CLUB_PART.search(line):
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) and not _CLUB_LABEL.search(lines[i + 1]) else ""
        quote = f"{line} {nxt}".strip()
        grams = [int(m.group(1)) for m in _CLUB_G.finditer(quote) if band["min"] <= int(m.group(1)) <= band["max"]]
        if grams:
            out.append((grams, quote[:200]))
    return out


def _counts(text: str) -> set[int]:
    found = {int(m.group(1)) for m in _SET_COUNT.finditer(text or "")}
    run = _LOFT_RUN.search(text or "")
    if run:
        found.add(len(re.findall(r"4[4-9]|5\d|6[0-4]", run.group(1))))
    return found


def compose_by_count(block: dict[str, Any], field: dict[str, Any], lines: list[str], title: str, variant: str,
                     variant_lofts: int, title_lofts: int, all_lofts: list[int], all_texts: list[str],
                     held: bool) -> dict[str, Any] | None:
    """A set's product_weight_g from its clubs' labelled weights (the row's `compose_by_count`), in place of the flat
    category default only: the weights summed when there are as many as the set's clubs (`labelled_sum`), else one
    weight x the count (`one_weight_times_count`); None when a `skip` rule holds or nothing fits. The count: the
    variant's own (a count word or its lofts), else the title's when it states one (`title_if_one_count`)."""
    if field.get("source") != "category_default":
        return None
    skip = set(block["skip"])
    if "held" in skip and held or "single_club" in skip and field.get("kind") == "single_club":
        return None
    if "title_lofts_over_variant" in skip and max(all_lofts, default=0) >= 2 and title_lofts > max(all_lofts):
        return None
    found = club_weights(lines, block["item_g"])
    if "amazon_item_weight" in skip:
        found = [(g, q) for g, q in found if not _AMAZON_WEIGHT.search(q)]
    if not found or "reference_club" in skip and any(_REFERENCE.search(q) for _, q in found):
        return None
    # men's and women's clubs in one listing (13699940318: 468 g the men's, 395 / 403 g the women's; its women's
    # variants say "(여성용)", the men's nothing): variants that differ by a gender word, or a weight line naming both;
    # not a unisex title ("남성 및 여성용", PGM 13261483119)
    genders = {"m" if _MEN.search(t) and not _WOMEN.search(t) else "w" if _WOMEN.search(t) and not _MEN.search(t)
               else "-" for t in all_texts}
    if "mixed_gender" in skip and (len(genders) > 1 and genders != {"-"}
                                   or any(_MEN.search(q) and _WOMEN.search(q) for _, q in found)):
        return None
    own = _counts(variant) | ({variant_lofts} if variant_lofts >= 2 else set())
    count, source = None, None
    if "variant" in block["count_from"] and len(own) == 1:
        count, source = own.pop(), "variant"
    elif not own and "title_if_one_count" in block["count_from"] and len(said := _counts(title)) == 1:
        count, source = said.pop(), "title"
    if count is None:
        return None
    grams = sorted({g for gs, _ in found for g in gs})
    quotes = {g: q for gs, q in found for g in gs}
    if len(grams) > count and "more_values_than_count" in skip:
        return None
    if len(grams) == count:
        level, how, parts = block["confidence"]["labelled_sum"], f"{count} clubs: labelled weights summed", \
            [_part("club", g, "stated", {"quote": quotes[g]}) for g in grams]
    elif len(grams) == 1:
        level, how = block["confidence"]["one_weight_times_count"], f"{count} clubs x one labelled weight"
        parts = [_part("club", grams[0], "stated", {"quote": quotes[grams[0]]}, count=count)]
    else:
        return None
    total = sum(grams) if len(grams) == count else grams[0] * count
    return {"value": {"min": total, "max": total}, "source": COMPOSED, "confidence": level, "how": how,
            "parts": parts, "count_from": source, "approved_by": block["approved_by"],
            "approved_at": block["approved_at"], "compared": _brief(field)}
