"""A prepared, translated and placed product -> the Shopify data that publishes it (the owner, 2026-11-08, MVP).
Pure and offline: no network, no clock; publish.py uploads the files and sends what this builds.

One product is built in two steps, because the reviews' files must be on Shopify's CDN first:
  1. `review_files(prepared)`: the local review photos and avatars to upload (publish.py gets their CDN links);
  2. `reviews(prepared, en, urls)`: the review rows with those links (the JSON feed file and `custom.reviews_seo`);
  3. `product_input(prepared, en, placement, ...)`: the `productSet` input (title, vendor, handle, type, tags,
     options, variants, photos, metafields), status ACTIVE (publish.publish_one sends DRAFT, or no status, for a
     category not marked reviewed; the digest is built with ACTIVE).

The owner's rules:
- English everywhere from the translation (by text id); a text without English stops the product (`Untranslated`).
- Price: per variant from shop_pricing.Policy.quote: in a shop with the delivery rule (fairwardgolf, 2026-11-11) the
  price holds the purchase, the duty, the delivery by the partner's tariff and the margin, the cost per item is the
  purchase with ShopNShip's commission (the duty is a line of the price, never in the cost), and the variant's
  fairwardgolf.price says how; elsewhere cost = price =
  KRW at 1 000 = 1 USD up to a dollar. A variant that cannot be priced holds the product (PayloadError). No
  compare-at price, except on sets (set_pricing.py).
- Buyable: every variant is untracked and sold without limit (CONTINUE), one sold out on Naver too (the owner,
  2026-11-09: the site opens buying later); `available` in the variant's fairwardgolf.source says which it is.
- A seller's "1+1" listing repeats one option (two sets, one flex each): an option with the same English name and
  the same values as an earlier one, which no price depends on, is one option (the owner, 2026-11-09).
- The description from describe.py when there is one (a product sold in sets of pieces: set_pricing.note_html's "You
  receive ..." first and the intro's own count of the Naver unit taken out, set_pricing.piece_intro, 2026-12-11), then
  BATTERY_NOTE when the batteries are taken out (power.py,
  the owner 2026-11-28: removable or of a kind no text tells), then FIRE_STARTER_NOTE when matches or a lighter
  come with it (fire_starters.py, the owner 2026-12-07; describe's own sentence saying so dropped, 2026-12-11), then an apparel size chart; no HS / origin codes, no delivery data as such (the delivery
  is inside the price; the variant's fairwardgolf.price says how), no facts, no gender metafield
  (the gender places the product: tags and type come from placement.py).
- Photos: the product's gallery, alt "<brand> <title> - photo N" (the brand once when the title starts with it); a
  product with fewer than GALLERY_MIN photos gets buyers' photos after its own, up to GALLERY_MAX in all
  (review_gallery(), ranked by review_rank()).
- A product without options gets one option with a universal name and value (FALLBACK_OPTION).

Metafields: the storefront's (custom.*, read by the site, the formats it renders) and our own (fairwardgolf.*, not
on the storefront, one JSON per concern with a schemaVersion: add a field there, or a row to PRODUCT_FIELDS).
"""
import hashlib
import json
import re
import unicodedata
from typing import Any

import apparel_sizes
import set_pricing
from fire_starters import removed as fire_removed
from power import batteries_removed as power_removed
from review_clean import cut_english
from shop_pricing import CHOUX_HOME_SCENTS, Policy, PriceError, money
from transform import text_id

VERSION = "payload/10"                         # bump on a change of what this module builds: every product is sent again
FALLBACK_OPTION = ("Option", "Standard")      # a product with no option of its own (Shopify's "Title / Default")
OPTION_VALUE_MAX = 255
ALT_MAX = 512
HANDLE_MAX = 200
TITLE_MAX = 150                               # Google Merchant Center's limit for a product title (title [title])
SEO_TITLE_MAX = 70                            # the page <title>; about what a search result shows
REVIEW_ROWS = 20                              # rows in custom.reviews_seo (the site's SEO block); the feed has all
GALLERY_MIN = 2                               # fewer product photos: buyers' photos fill the gallery (the owner,
GALLERY_MAX = 5                               # 2026-11-09: a fuller gallery for Google Merchant) up to this many photos
GALLERY_PER_REVIEW = 2                        # photos of one review at most
GALLERY_MIN_SIDE = 400                        # px: a smaller photo is not shown
GALLERY_MAX_RATIO = 2.2                       # long side / short side: a strip or a panorama is not shown
GALLERY_MAX_GREEN = 0.15                      # share of grass-green pixels: over it, a course or a range (_shown)
# the batteries are taken out at the warehouse (the owner 2026-11-28; power.py): the description says so, in English
# in every shop, built by code (never the model's); after describe's text, before a size chart
# 2026-11-29, the owner: the package is opened at the warehouse to take them out ("без батареек, поэтому упаковка будет
# вскрыта перед доставкой"); no product published with the note before (0 of the store's, read 2026-11-29)
BATTERY_NOTE = ("<p><strong>Batteries not included.</strong> The batteries are taken out before international "
                "shipping, so the package is opened before it ships; fit new ones of the type the product takes.</p>")
# matches and lighters never ship abroad (the owner 2026-12-07; ShopNShip; fire_starters.py): one that comes with the
# product is taken out at the warehouse and the description says so, built by code as BATTERY_NOTE
FIRE_STARTER_NOTE = ("<p><strong>Matches and lighters not included.</strong> Matches and lighters cannot be shipped "
                     "internationally, so any that come with this set are taken out before it ships.</p>")
# 2026-12-11, the chouxcandles Gifts pilot review (PRESH 7738242337, Honey Flamingo tealights 13657556379): describe's
# hint ("never say they are included") let the model write "Matches and lighters are not included." as a highlight,
# and the note said it again below. With the note, a description sentence or list item that says matches or a lighter
# are not there (not included, excluded, taken out, sold separately, without ...) is dropped, sentence by sentence
# (Ohzeti 8007886481's item "Includes 1 retro bunny card and 2 brochures. Matches and lighters are not included."
# keeps its first); a list left empty goes with its heading. Over the shops' 5266 descriptions: 4 changed, all
# chouxcandles candles with fire_starters (7738242337, 7491452264, 13657556379, 8007886481), 0 fairwardgolf. A sentence that only names them ("light it with a match") stays.
_FIRE_WORD = r"\b(?:matches|matchsticks?|match\s*box(?:es)?|(?<!high)lighters?)"
# The negation's subject is the fire word itself ("Matches and lighters are not included", "a lighter is sold
# separately"), or its pronoun after a "but" ("The images show matches, but they are not included"), never a verb a
# few words on ("Use a long lighter and keep the lid removed" stays; the 2026-12-11 review).
_FIRE_SAID_RE = re.compile(
    _FIRE_WORD + r"(?:\s*(?:,|and|or|&|/)\s*" + _FIRE_WORD + r")*\s+(?:(?:is|are|will|must|may|have|has)\s+)?"
    r"(?:also\s+)?(?:(?:be|been|being)\s+)?"
    r"(?:not\s+(?:be\s+)?(?:included|supplied|provided|shipped|sent)"
    r"|excluded|removed|taken\s+out|sold\s+separately|cannot\s+be\s+shipped|can't\s+be\s+shipped)\b"
    r"|" + _FIRE_WORD + r"\b[^.;!?]{0,40}?,?\s+but\s+(?:(?:it|they|the\s+" + _FIRE_WORD[2:] + r")\s+)?(?:is|are)\s+"
    r"(?:not\s+(?:included|supplied|provided|shipped|sent)|excluded|removed|taken\s+out)\b"
    r"|\b(?:without|excluding|excludes?|no)\s+(?:any\s+|the\s+)?(?:[\w-]+\s+){0,1}" + _FIRE_WORD + r"\b"
    r"|\b(?:does\s+not|doesn't|do\s+not|don't)\s+(?:include|come\s+with)\b[^.;!?]{0,30}?" + _FIRE_WORD + r"\b",
    re.I)
_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")
PURCHASE_TOPICS = {"seller", "packing", "shipping", "gift"}   # review_clean's cut topics that tell of the delivery
# the text of a review that is photos only (or whose every sentence was cut): one of these, picked by the review's id
# (the owner, 2026-11-09: the photo is worth showing, a row needs words); none says more than that there are photos
PHOTO_ONLY_TEXTS = ("Sharing a few photos.", "Here are my photos.", "Photos attached.", "Here's how it looks in person.",
                    "A few photos for anyone deciding.", "Adding some real-life photos.", "Here's a look at mine.",
                    "Posting a couple of photos.")


class Untranslated(Exception):
    """A text the product needs has no English yet: the product waits for translate.py."""


class PayloadError(Exception):
    """The product cannot be built (no variant, a broken placement ...)."""


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class English:
    """The product's English by (kind, Korean): the translated line's `en` by text id."""

    def __init__(self, translated: dict[str, Any]):
        self.en = translated.get("en") or {}
        self.missing: list[str] = []

    def __call__(self, kind: str, ko: str | None) -> str:
        if not ko:
            return ""
        tid = text_id(kind, ko)
        value = self.en.get(tid)
        if value is None:
            self.missing.append(tid)
            return ""
        return value

    def check(self) -> None:
        if self.missing:
            raise Untranslated(", ".join(sorted(set(self.missing))[:10]))


# ---- names -------------------------------------------------------------------------------------------------------

def handle(title: str, brand: str = "") -> str:
    """"Callaway REVA Women's 10-Piece Set" -> "callaway-reva-womens-10-piece-set" (the harvester's rule: ASCII only,
    the brand in front unless the title starts with it)."""
    text = title if not brand or title.lower().startswith(brand.lower()) else f"{brand} {title}"
    text = re.sub(r"[™®©'’`]", "", text)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not slug:
        raise PayloadError(f"no handle from the title {title!r}")
    return slug[:HANDLE_MAX].rstrip("-")


def alt(brand: str, title: str, n: int) -> str:
    name = title if not brand or title.lower().startswith(brand.lower()) else f"{brand} {title}"
    return f"{name} - photo {n}"[:ALT_MAX]


_OPTION_NAME_RE = re.compile(r"\s+/\s+")      # Shopify refuses " / " in an option name (it joins variant titles)
_SELECT_RE = re.compile(r"^(?:Select|Choose|Choice of|Pick)\s+(?=\S)", re.I)    # "Select Driver (REAX MR 50)"
# a seller's step number before an option's name ("01.향 선택" -> "01. Scent", Lumie 5569649053, the Tapers pilot of
# 5, 2026-12-12; "1.세트구성 선택", "2.플라워 컬러 선택"): the buyer sees the name, never the order of the seller's form
_STEP_NUMBER_RE = re.compile(r"^\s*\d{1,2}\s*[.)]\s*(?=[A-Za-z])")
_LEGAL_RE = re.compile(r"(?:[\s,]*(?:Co\.?,?\s*Ltd\.?|Ltd\.?|Inc\.?|Corp\.?|Corporation|Co\.|Company|\(주\)|주식회사))+$",
                       re.I)


def brand_key(name: str | None) -> str:
    """A brand as compared: letters and digits only, lower case ("U.S.KIDSGOLF", "U.S. Kids Golf" and "US Kids
    Golf" are one brand, 2026-11-11)."""
    return re.sub(r"[^0-9a-z가-힣]", "", (name or "").lower())


def _brand_in(title: str, brand: str) -> str:
    """The title with every spelling of the brand as the vendor spells it, and a brand written twice in a row once
    ("US Kids Golf U.S.KIDSGOLF UL7-51" -> "U.S. Kids Golf UL7-51", 12552413383)."""
    key, words = brand_key(brand), title.split(" ")
    out: list[str] = []
    i = 0
    while i < len(words):
        for n in range(min(4, len(words) - i), 0, -1):      # the longest run of words that spells the brand
            span = " ".join(words[i:i + n])
            if brand_key(span) == key:
                if not (out and out[-1] == brand):          # once, where it stood twice
                    out.append(brand)
                i += n
                break
        else:
            out.append(words[i])
            i += 1
    return " ".join(out)


# words a brand may open with that are a title's own words too ("GOLF BALL" + "Golf Club Complete Set", 13725493044)
_GENERIC_LEAD = {"golf", "men", "mens", "women", "womens", "unisex", "kids", "junior", "long", "the", "new"}


def title_vendor(product: dict[str, Any], en: "English", vendors: dict[str, str] | None = None,
                 tenant: str | None = None) -> tuple[str, str]:
    """(title, vendor): the vendor as the shop spells it, and the title starting with it when the model left the
    brand out (a maker's name; not the tenant's own name for 노브랜드)."""
    brand = vendor_name(en("brand", product.get("brand_ko")).strip(), vendors)
    title = clean_title(en("title", product["title_ko"]), brand)
    if tenant and brand and brand != tenant and title.lower().startswith(tenant.lower() + " "):
        # a title translated while the product had no brand starts with the shop's name (2026-11-15: 24 products
        # got their brand from the description later: "PGM Fairward Golf Men's ..."): the brand takes its place
        title = title[len(tenant) + 1:].lstrip()
    first = title.split(" ", 1)
    if brand and brand_key(brand) not in brand_key(title) and len(brand_key(brand)) >= 3 \
            and sorted(brand_key(first[0])) == sorted(brand_key(brand)):
        title = " ".join([brand] + first[1:])  # the seller's letters swapped: "PMG" for PGM (7151166811, 2026-11-11)
    words, lead = brand.split(), title.split()
    if brand and brand != tenant and brand_key(brand) not in brand_key(title) and 1 < len(words) <= len(lead) \
            and len(brand_key(lead[0])) >= 3 and brand_key(lead[0]) not in _GENERIC_LEAD and any(
                [brand_key(w) for w in lead[:n]] == [brand_key(w) for w in words[:n]] for n in range(1, len(words))):
        # the title opens with the brand's first word(s) only: they become the whole brand, not a second one in front
        # (2026-12-02, the headcover pilot: brand 콜리스골프 "Collis Golf", the model's "Collis Bullis 11 Character
        # Driver Head Cover" had become "Collis Golf Collis Bullis 11 ...", 13268697570)
        n = max(n for n in range(1, len(words)) if [brand_key(w) for w in lead[:n]] == [brand_key(w) for w in words[:n]])
        title = " ".join([brand] + lead[n:])
    if brand and brand != tenant and brand_key(brand) not in brand_key(title):
        title = f"{brand} {title}"
    elif brand:                                 # the title spells the brand as the vendor does ("Yonex" -> "YONEX",
        title = _brand_in(title, brand)         # "U.S.KIDSGOLF" -> "U.S. Kids Golf"), once
    fitted = fit_title(title)
    if brand and brand != tenant and brand_key(brand) not in brand_key(fitted):  # the brand stood in the part cut off
        fitted = fit_title(f"{brand} {fitted}")
    return fitted, brand


_IMPORT_RE = re.compile(r"\s*\(?\b(?:Parallel[- ]Import(?:ed)?|Korea(?:n)? (?:Genuine|Official)(?: Product)?)\b\)?", re.I)


# what a cut must not end on: punctuation, a joining word ("Set with", "Bag Made in"; "Plus" is a model's name and
# a capital "A" a flex, so they stay), and a count whose unit was cut off ("Set 13" of "13 Pieces", "Hybrid 8" of
# "8 Irons")
_DANGLING_RE = re.compile(r"(?:[\s,;:/&+–-]+|\s+(?:(?i:with|and|for|in|of|the|an|to|by|or|made|from|on|at|including"
                          r"|w/?)|a)(?=\s*$|[\s,;:/&+–-]))+$")
_COUNTED_RE = re.compile(r"(?:pieces?|pcs?|irons?|woods?|hybrids?|wedges?|clubs?|putters?|balls?|dozen|packs?|sets?|"
                         r"degrees?|inch(?:es)?|in|cm|mm|g|kg|oz|lbs?|"
                         r"ml|fl|hours?|hrs?|scents?|candles?|wicks?|tealights?|jars?)\b", re.I)   # candles, 2026-12-03
FIT_KEEP = 0.6                                # a cut at a comma must keep this share of the limit, else words are cut


def fit_title(title: str, limit: int = TITLE_MAX) -> str:
    """The title within `limit` characters, whole words only. The translation asks the model for a short title
    (translate.ASK_SHORTER); this is the last guard, for the title that stayed long and for the brand put in front
    of it. Too long: the facts after a comma go first, from the end (a store title ends on its least important
    facts: "..., Driver, Hybrid, 7 Irons, Putter"), when that keeps FIT_KEEP of the limit; else whole words from
    the end. Nothing is left dangling: a joining word, a comma, a count without its unit, an open bracket."""
    title = re.sub(r"\s+", " ", title or "").strip()
    if len(title) <= limit:
        return title
    out = title
    while len(out) > limit and ", " in out:
        out = out.rsplit(", ", 1)[0]
    if len(out) > limit or len(out) < FIT_KEEP * limit:
        cut = title[:limit + 1]
        out = cut[:cut.rfind(" ")] if " " in cut else title[:limit]
        rest = title[len(out):].lstrip()
        if _COUNTED_RE.match(rest):                       # "... Set 13" | "Pieces ..."
            out = re.sub(r"\s+#?\d+(?:\.\d+)?$", "", out)
    if out.count("(") > out.count(")"):
        out = out[:out.rfind("(")]
    while True:
        shorter = _DANGLING_RE.sub("", out).strip()
        if shorter == out:
            return out
        out = shorter


def clean_title(title: str, brand: str | None = None) -> str:
    """The translated title without what the prompt sometimes lets through (2026-11-09 pilot): "(Parallel Import)",
    a word written twice in a row ("Tour Edge Edge"), a code written twice ("BG-100 BG100", "D1 ... D1").
    A short name the Korean doubles stays (2026-12-02, the headcover pilot of 30: 츄츄 "Choo Choo Cat", 11034385408,
    went out "Choo Cat"): a word of four letters or fewer, written the same twice, not a word of the brand (given)."""
    title = _IMPORT_RE.sub("", title or "")
    brand_words = {re.sub(r"[^a-z0-9]", "", w.lower()) for w in (brand or "").split()}
    out: list[str] = []
    seen: set[str] = set()
    for word in title.split():
        key = re.sub(r"[^a-z0-9]", "", word.lower())
        coded = bool(re.search(r"\d", key)) and len(key) >= 2
        if out and key and key == re.sub(r"[^a-z0-9]", "", out[-1].lower()) and not (
                brand is not None and word == out[-1] and word.isalpha() and len(key) <= 4 and key not in brand_words):
            continue                                       # the same word twice in a row
        if coded and key in seen:
            continue                                       # a model code met before
        if coded:
            seen.add(key)
        out.append(word)
    return re.sub(r"\s+([,)])", r"\1", " ".join(out)).strip(" ,-")


def vendor_name(brand: str, spellings: dict[str, str] | None = None) -> str:
    """The shop's vendor from the translated brand: a maker's company form cut ("Prokenex / SJG Co., Ltd." ->
    "Prokenex"), and the one spelling of it, compared without case ({lower case: spelling}: the brand dictionary's,
    else the shop's; the owner, 2026-11-09: a brand the dictionary writes in capitals is in capitals, and the other
    way round, whatever the case it came in; and since 2026-11-11 whatever its dots and spaces: brand_key)."""
    name = re.split(r"\s*/\s*|\s*,\s*", brand or "")[0]      # "Mizuno, Hillcreek" -> "Mizuno" (2026-11-09)
    name = _LEGAL_RE.sub("", name).strip(" ,./")
    return (spellings or {}).get(brand_key(name), name)


def _unique(values: list[str]) -> list[str]:
    """Option values as Shopify takes them: unique in their option (two Korean values one English: "X", "X (2)")."""
    out: list[str] = []
    for v in values:
        v = (v or "").strip()[:OPTION_VALUE_MAX] or FALLBACK_OPTION[1]
        name, n = v, 2
        while name in out:
            suffix = f" ({n})"
            name, n = v[:OPTION_VALUE_MAX - len(suffix)] + suffix, n + 1
        out.append(name)
    return out


# ---- reviews -----------------------------------------------------------------------------------------------------

def review_files(prepared: dict[str, Any]) -> list[str]:
    """The review photos and avatars (paths relative to the shop folder) that must be on Shopify's CDN."""
    out: list[str] = []
    for r in prepared["product"].get("reviews") or []:
        for f in ([r["avatar"]] if r.get("avatar") else []) + list(r.get("photos") or []):
            if f not in out:
                out.append(f)
    return out


def review_id(naver_id: str) -> int:
    """The row's number (the harvester's, kept so the site's ids stay stable)."""
    return int(hashlib.sha256(f"naver:{naver_id}".encode()).hexdigest()[:12], 16) + 1


def reviews(prepared: dict[str, Any], en: English, urls: dict[str, str]) -> list[dict[str, Any]]:
    """Every selected review as the site's row (customer, rating, text, CDN photos, date); `date` as in the feed."""
    rows = []
    for r in prepared["product"].get("reviews") or []:
        rid = str(r.get("id") or "").strip()
        score, date = r.get("score"), r.get("created_at")
        if not rid or not isinstance(score, (int, float)) or isinstance(score, bool) or not isinstance(date, str):
            continue                            # the site drops the whole feed for one row it cannot read
        images = [urls[f] for f in r.get("photos") or [] if urls.get(f)]
        text = close_review(cut_english(en("review", r.get("text_ko"))))
        if not text and not images:
            continue                            # rating only, nothing to show (the score is in the product's rating)
        r = {**r, "id": rid}
        customer: dict[str, Any] = {"name": r.get("writer") or "Naver buyer"}
        if r.get("avatar") and urls.get(r["avatar"]):
            customer["avatarUrl"] = urls[r["avatar"]]
        rows.append({"id": review_id(r["id"]), "customer": customer, "rating": r["score"], "title": "",
                     "description": text or photo_only_text(rid), "date": r.get("created_at"),
                     "images": images, "verified": False,
                     "source": {"platform": "naver", "language": "ko", "translated": True, "reviewId": r["id"]}})
    return rows


def photo_only_text(review: str) -> str:
    return PHOTO_ONLY_TEXTS[int(hashlib.sha256(f"photo:{review}".encode()).hexdigest()[:8], 16) % len(PHOTO_ONLY_TEXTS)]


# a review telling of a defect, whatever its score (2026-11-26, the stand bags' pilot of 5: a 4-star review of PXG
# 10556770499, "지퍼하나가 상태가 안좋네요", put its close-up of the split zipper in the gallery): its photos show it
DEFECT_RE = re.compile(r"불량|(?<![가-힣])하자(?!마자)|파손|찢어|찢겨|뜯어|터졌|터짐|고장|깨져|깨짐|기스|흠집|스크래치"
                       r"|상태가?\s?(?:안\s?좋|별로|이상)|올\s?(?:이\s?)?나[가갔감]|실밥|마감이?\s?(?:별로|엉망|안\s?좋)")
# not the state of the ground: "잔디의 상태가 안좋은 계절에 사용하면 특히 최고입니다" (a 5-star chipper review, 563123338,
# 2026-11-27: the sweep showed a live product losing its photo)
# none told: "배송도 아무 하자 없이 깔끔하게 왔습니다" (a 5-star set review, 5771181299, 2026-11-27)
_NONE_TOLD = re.compile(r"\s?(?:[은는이가도]\s?)?(?:하나\s?)?(?:전혀\s?)?없")
_NOT_THE_PRODUCT = re.compile(r"(?:잔디|그린|페어웨이|코스|필드|땅|날씨|라이)(?:의|가|이)?\s?$")


def told_defect(text: str) -> bool:
    """A review that tells of a defect of the product (DEFECT_RE), not of the course it was played on."""
    return any(not (m.group(0).startswith("상태") and _NOT_THE_PRODUCT.search(text[max(0, m.start() - 8):m.start()]))
               and not _NONE_TOLD.match(text, m.end()) for m in DEFECT_RE.finditer(text))


def review_rank(review: dict[str, Any]) -> float | None:
    """How well a review's photos may show the product, higher first; None: its photos are not for the gallery.
    Measured on the pilot (2026-11-09: 94 picks judged by eye, then 80 by four judging agents; 43 fit): the text
    tells little of what the photo shows, so the order follows the owner (useful reviews, several photos first)
    and the few signals that held: Naver's "helpful" votes, a full text, and no story of the purchase (a review
    that told of the seller, packing or shipping showed the box or the shop; one photo and no product words
    rarely showed the product)."""
    photos, score = review.get("photos") or [], review.get("score")
    if not photos or not isinstance(score, (int, float)) or isinstance(score, bool) or score < 4:
        return None                             # a low score's photo may show a defect
    if told_defect(str(review.get("text_ko") or review.get("text_original_ko") or "")):
        return None                             # a defect told: its photo shows it (2026-11-26)
    grade = review.get("text_grade")
    purchase = bool(set(review.get("text_cut") or []) & PURCHASE_TOPICS)
    if len(photos) == 1 and (grade == "rating_only" or purchase):
        return None                             # one photo and nothing about the product: the box, the delivery
    raw = review.get("likes")
    likes: int = raw if isinstance(raw, int) and not isinstance(raw, bool) else 0
    rank = float(review.get("text_quality") or 0)            # aspects named, length (0..100)
    rank += 10 * min(max(likes, 0), 3)                        # buyers found it helpful
    rank += 30 if len(photos) >= 2 else 0                     # the owner: a buyer who shows several photos first
    rank += 5 * min(len(photos) - 1, 3)
    rank += {"full": 15, "short": 0}.get(grade or "", -15)
    rank -= 10 if len(photos) == 1 and grade != "full" else 0
    rank -= 25 if purchase else 0
    rank += 3 if score >= 5 else 0
    return rank


def _shown(meta: dict[str, Any], max_green: float = GALLERY_MAX_GREEN) -> bool:
    """A photo the gallery may show by its file: not small, not a strip, not mostly grass (a course, a range, a
    screen-golf room: 7 of 7 such picks of the pilot showed a person or a place, none of 65 product photos was over
    0.03). No meta: not judged."""
    w, h = meta.get("width") or 0, meta.get("height") or 0
    if w and h and (min(w, h) < GALLERY_MIN_SIDE or max(w, h) / min(w, h) > GALLERY_MAX_RATIO):
        return False
    return (meta.get("green") or 0) <= max_green


def review_gallery(prepared: dict[str, Any], info: dict[str, dict[str, Any]] | None = None,
                   skip: Any = frozenset(), max_green: float = GALLERY_MAX_GREEN) -> list[str]:
    """The buyers' photos (paths relative to the shop folder) that follow the product's own in its gallery: a
    product with fewer than GALLERY_MIN photos gets them until the gallery holds GALLERY_MAX (the owner, 2026-11-09).
    Reviews in review_rank() order; one photo per review a round (its first photo the gallery may show), up to
    GALLERY_PER_REVIEW rounds, so the gallery shows several buyers. `info` {path: {sha256, width, height, green}}
    (publish.py reads the files): a photo shown already (same hash: the product's own, or one buyer's photo in two
    reviews) or not _shown() is passed over. `skip`: photos a person struck out (the shop's gallery_skip list). `max_green`:
    a golf shop's rule (grass); another shop shows green photos (publish.gallery)."""
    product = prepared["product"]
    own = product.get("images") or []
    room = GALLERY_MAX - len(own)
    if len(own) >= GALLERY_MIN or room <= 0:
        return []
    info = info or {}
    seen = {img.get("sha256") for img in own if img.get("sha256")}
    scored = [(review_rank(r), str(r.get("id")), r["photos"]) for r in product.get("reviews") or []]
    ranked = [photos for rank, _, photos in sorted((t for t in scored if t[0] is not None),
                                                   key=lambda t: (-(t[0] or 0), t[1]))]
    out: list[str] = []
    next_photo = [0] * len(ranked)
    for _ in range(GALLERY_PER_REVIEW):
        for n, photos in enumerate(ranked):
            while next_photo[n] < len(photos) and len(out) < room:
                rel = photos[next_photo[n]]
                next_photo[n] += 1
                meta = info.get(rel) or {}
                if rel in out or rel in skip or (meta.get("sha256") and meta["sha256"] in seen) or not _shown(meta, max_green):
                    continue
                out.append(rel)
                if meta.get("sha256"):
                    seen.add(meta["sha256"])
                break
    return out


_TRAILING_RE = re.compile(r"[\s,;:–-]*\b(?:and|but|so|or|plus|because|since|though|while|which)\s*$", re.I)


def close_review(text: str) -> str:
    """A review the cleaning cut mid-sentence ends on "and" in English ("Lightweight and"): the dangling word goes and
    the sentence closes (2026-11-09 pilot: 19 rows). A review that ends on its own (".", "!", "?", "...", ")") stays."""
    text = (text or "").rstrip()
    stripped = _TRAILING_RE.sub("", text).rstrip(" ,;:–-")
    if stripped != text and stripped and stripped[-1] not in ".!?)…":
        return stripped + "."
    return text


def reviews_seo(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """custom.reviews_seo: the first rows, the date named `createdAt` (the site's two formats differ in that only)."""
    out = []
    for row in rows[:REVIEW_ROWS]:
        row = dict(row)
        row["createdAt"] = row.pop("date")
        out.append(row)
    return out


# ---- the product -------------------------------------------------------------------------------------------------

_GIFT_RE = re.compile(r"증정|사은품|서비스|이벤트")
_NUMBERED_RE = re.compile(r"^\s*(?:\d{1,2}(?:[.)](?!\d)|_)\s*|SPEC\s+)", re.I)   # "01. 12 pcs ...", "SPEC 10.5 R",
                                                       # "02_PGM ..."; not a decimal ("10.5°": 2026-11-09, "5°")
# the seller's underscore between a value's parts ("집업후드_레드" -> "Zip-Up Hoodie_Red", 10272402198; the headcover
# pilot's review, 2026-12-02; 276 such values in the shop's translations): read as " / "
_UNDERSCORE_RE = re.compile(r"\s*_+\s*")


# apparel option values (2026-11-20, the knit pilot): a seller's colour code before the colour ("C5: Gray", "Z1:
# Black", "S2 - Dark Green") and a note on the photo ("Vanilla (Worn by Model)"); the owner orders by optionsKo
_COLOUR_CODE_RE = re.compile(r"^[A-Z]{1,3}\d{1,3}\s*[:\-]\s*(?=[A-Za-z])")
# a seller's bare number before a colour ("002 Black", 5479866225, 2026-11-22): it goes only when the colours stay
# apart ("309 Dark Navy" / "312 Dark Navy" are two colours: kept)
_COLOUR_NUMBER_RE = re.compile(r"^\d{2,4}\s+(?=[A-Za-z])")
_APPAREL_NOTE_RE = re.compile(r"\s*\((?:worn by (?:the )?(?:main )?model|model(?:'s)? (?:wears|pick|color)|as worn|modeled)\)$", re.I)
_COLOUR_NAME_EN_RE = re.compile(r"\b(?:colou?r)\b", re.I)


def _value(text: str) -> str:
    return _UNDERSCORE_RE.sub(" / ", _NUMBERED_RE.sub("", text or "").strip().strip("_")).strip()


# a one-variant product's label "1. 선택사항" shown as "1. Selection" (Poinworth 12526867458; the stand-bag 100 review,
# 2026-11-27): the seller's numbering goes from the name, and a bare 선택사항 / 선택 / 옵션 names nothing (the fallback)
_NAME_NUMBER_RE = re.compile(r"^\s*\d{1,2}[.)](?!\d)\s*")
_CHOICE_LABEL_RE = re.compile(r"^(?:선택|옵션)(?:사항|선택)?\s*\d*$")


def _single(product: dict[str, Any], en: English) -> tuple[str, str]:
    """The name and value of a product's one variant: what the seller's one remaining choice says (a constant
    option axis, kept by the transform as a fact: "세트: 12P + 캐디백", when the others were sold out or cost
    extra), else the universal FALLBACK_OPTION. A gift line is not a choice."""
    facts = [f for f in product.get("facts") or [] if f.get("value_ko") and not _GIFT_RE.search(
        (f.get("label_ko") or "") + f["value_ko"])]
    fact = (product.get("sizes") or {}).get("fact")
    if fact and any(f.get("value_ko") == fact["ko"] for f in facts):   # apparel: the US size, never Korean, even
        return "Size", fact["us"]                   # beside other facts (원단, 컬러: 5365000791, 2026-11-21: "Standard")
    if len(facts) == 1:
        value = _value(en("fact_value", facts[0]["value_ko"]))
        label_ko = _NAME_NUMBER_RE.sub("", facts[0].get("label_ko") or "").strip()
        name = en("fact_label", facts[0]["label_ko"]).strip() if label_ko \
            and not _CHOICE_LABEL_RE.match(label_ko) else ""
        name = _SELECT_RE.sub("", _OPTION_NAME_RE.sub("/", _NAME_NUMBER_RE.sub("", name))).strip()
        if value:
            return (name or FALLBACK_OPTION[0])[:OPTION_VALUE_MAX], value[:OPTION_VALUE_MAX]
    return FALLBACK_OPTION


def _sizes_after_twins(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """product.sizes' option index after _twins made a repeated option one (the index may move or the repeat go)."""
    sizes = before.get("sizes")
    if not sizes or sizes.get("option") is None or after is before:
        return after
    values = before["options"][sizes["option"]]["values_ko"]
    left = [i for i, o in enumerate(after.get("options") or []) if o["values_ko"] == values]
    return {**after, "sizes": {**sizes, "option": left[0] if left else None, **({} if left else {"values": []})}}


def _twins(product: dict[str, Any], en: English) -> dict[str, Any]:
    """The product with a repeated option made one: same English name, same values, and no price depends on the
    repeat (5684497984, "1+1": two "Driver / Wood / Hybrid Flex" options, 4 variants at one price -> 2). Per choice
    of the other options the variant kept is the one whose repeat equals the option it repeats; buyable if any is.
    A multi-pack's repeat is kept (2026-11-28, the owner: sold as listed): when the option and its repeats are as
    many as the product's `pack` count, each is one piece's choice (5684497984's two sets, each with its own flex);
    _options names the second "<name> 2"."""
    options = product.get("options") or []
    pack = int((product.get("pack") or {}).get("count") or 1)
    for j in range(1, len(options)):
        for i in range(j):
            if options[i]["values_ko"] != options[j]["values_ko"] or \
                    en("option_name", options[i]["name_ko"]) != en("option_name", options[j]["name_ko"]):
                continue
            if pack > 1 and pack == sum(o["values_ko"] == options[i]["values_ko"]
                                        and en("option_name", o["name_ko"]) == en("option_name", options[i]["name_ko"])
                                        for o in options):
                continue                        # one choice per piece of the pack
            groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
            for v in product["variants"]:
                picked = list(v.get("options_ko") or [])
                if len(picked) != len(options):
                    return product
                groups.setdefault(tuple(picked[:j] + picked[j + 1:]), []).append(v)
            if any(len({int(v["price_krw"]) for v in g}) > 1 for g in groups.values()):
                continue                        # the repeat changes the price: a choice of its own
            variants = []
            for rest, g in groups.items():
                same = [v for v in g if v["options_ko"][j] == v["options_ko"][i]]
                variants.append({**(same or g)[0], "options_ko": list(rest),
                                 "available": any(v.get("available") for v in g)})
            return _twins({**product, "options": options[:j] + options[j + 1:], "variants": variants}, en)
    return product


def _options(product: dict[str, Any], en: English) -> tuple[list[dict[str, Any]], list[list[str]]]:
    """[{name, values:[{name}]}] and, per Korean option, the English of each Korean value (same order)."""
    options = product.get("options") or []
    if not options:
        name, value = _single(product, en)
        return [{"name": name, "values": [{"name": value}]}], []
    out: list[dict[str, Any]] = []
    values_en: list[list[str]] = []
    sizes = product.get("sizes") or {}
    us = {v["ko"]: v["us"] for v in sizes.get("values") or []}
    for n, o in enumerate(options):
        if o.get("english"):                         # our own option (set_pricing.expand): written in English already
            out.append({"name": o["name_ko"], "values": [{"name": v} for v in o["values_ko"]]})
            values_en.append(list(o["values_ko"]))
            continue
        if n == sizes.get("option") and us:          # apparel: the US sizes, never the Korean (apparel_sizes.py)
            names = [us[v] for v in o["values_ko"]]
            # one US size for two models' spellings ("82" and "M(32)": W32, 10076109143, 2026-11-25): one value
            out.append({"name": "Size", "values": [{"name": v} for v in dict.fromkeys(names)]})
            values_en.append(names)
            continue
        name = _OPTION_NAME_RE.sub("/", en("option_name", o["name_ko"])).strip()
        name = _STEP_NUMBER_RE.sub("", _SELECT_RE.sub("", name).strip()) or FALLBACK_OPTION[0]
        if name.islower():                             # a seller's Latin name passed through, "color" (AN.J 10973557311,
            name = name[0].upper() + name[1:]          # 4742999356, 2026-12-07): "Color" as every other product's
        values = [_value(en("option_value", v)) for v in o["values_ko"]]
        if "sizes" in product:                         # apparel (CategoryRules.sizes): the seller's colour codes and
            values = [_APPAREL_NOTE_RE.sub("", _COLOUR_CODE_RE.sub("", v)).strip() or v for v in values]   # notes go
            bare = [_COLOUR_NUMBER_RE.sub("", v) for v in values]
            if len(set(bare)) == len(set(values)):
                values = bare
            if _COLOUR_NAME_EN_RE.search(name):        # "Windproof Cardigan Color": Color (2026-11-20)
                name = "Color"
        names = _unique(values)
        out.append({"name": name[:OPTION_VALUE_MAX], "values": [{"name": v} for v in names]})
        values_en.append(names)
    seen: set[str] = set()                             # two options with one English name: Shopify refuses it
    if us and sizes.get("option") is not None:         # "Size" is the US sizes' (another option says "Size 2")
        seen.add("Size")
    for i, o in enumerate(out):
        if us and i == sizes.get("option"):
            continue
        while o["name"] in seen:
            o["name"] = f"{o['name'][:OPTION_VALUE_MAX - 4]} {i + 1}"
        seen.add(o["name"])
    return out, values_en


def _package(variant: dict[str, Any]) -> dict[str, Any] | None:
    package = variant.get("package") or {}
    return {"schemaVersion": "fairwardgolf-package/1", "fields": package} if package else None


def _weight_g(variant: dict[str, Any]) -> int | None:
    """The shipping weight: the package's central value (the seller's, else the category's average)."""
    field = (variant.get("package") or {}).get("package_weight_g") or {}
    value = field.get("central")
    if value is None:                           # read from the description images: {"value": {"min", "max"}} or a
        raw = field.get("value")                # number; the heavier end ships (2026-11-09: 9 GV Tour variants)
        value = max(raw.get("min") or 0, raw.get("max") or 0) if isinstance(raw, dict) else raw
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else None


def _variants(prepared: dict[str, Any], options: list[dict[str, Any]], values_en: list[list[str]],
              pricing: Policy, location_id: str) -> list[dict[str, Any]]:
    product, ns = prepared["product"], namespace(prepared["key"])
    taxable = bool((product.get("pricing") or {}).get("taxable"))
    out, seen = [], set()
    for v in product["variants"]:
        if values_en:
            picked = []
            for i, ko in enumerate(v.get("options_ko") or []):
                values_ko = product["options"][i]["values_ko"]
                if ko not in values_ko:
                    raise PayloadError(f"variant {v.get('sku')}: option value {ko!r} is not among the option's values")
                picked.append({"optionName": options[i]["name"], "name": values_en[i][values_ko.index(ko)]})
        else:
            picked = [{"optionName": options[0]["name"], "name": options[0]["values"][0]["name"]}]
        combo = tuple(p["name"] for p in picked)
        if combo in seen:
            raise PayloadError(f"two variants with the same options {combo}")
        seen.add(combo)
        krw, made = int(v["price_krw"]), v.get("set")
        try:
            quote = pricing.quote(v, product, (prepared.get("source") or {}).get("category_id"))
        except PriceError as e:
            raise PayloadError(f"variant {v.get('sku')}: {e}") from None
        cost, price = quote.cost, quote.price
        available = bool(v.get("available"))
        item: dict[str, Any] = {"tracked": False, "cost": money(cost), "requiresShipping": True}
        weight = _weight_g(v)
        if weight:
            item["measurement"] = {"weight": {"value": weight, "unit": "GRAMS"}}
        variant: dict[str, Any] = {
            "optionValues": picked, "sku": v["sku"], "price": money(price), "taxable": taxable,
            "inventoryPolicy": "CONTINUE", "inventoryItem": item,
            "metafields": [{"namespace": ns, "key": "source", "type": "json", "value": _json({
                "schemaVersion": "fairwardgolf-variant-source/1", "naverVariantId": v.get("naver_variant_id"),
                "sourceId": v.get("source_id"),
                "optionsKo": v["naver_options_ko"] if made else v.get("naver_options_ko") or v.get("options_ko") or [],
                **({"setCount": made["count"], "unitPriceKrw": made["unit_krw"]} if made else {}),   # what to buy
                # a seller's multi-pack (2026-12-09): setCount pieces are setBuy packs of setPack
                **({"setPack": made["pack"], "setBuy": made["buy"]} if made and made.get("pack") else {}),
                # the seller's free choices beside the variant, as Naver writes them ({group, value}, 2026-12-08)
                **({"simpleKo": v["simple_ko"]} if v.get("simple_ko") else {}),
                # a home scent's option folded into a text field (2026-12-11): the buyer's answer, one of these values
                **({"foldedKo": v["folded_ko"]} if v.get("folded_ko") else {}),
                "priceKrw": krw,
                "costUsd": float(cost) if cost != int(cost) else int(cost), "priceUsd": price,
                "available": available})}],
        }
        if made:                                        # None clears an old one
            variant["compareAtPrice"] = money(made["compare_at"]) if made["compare_at"] else None
        sizes = product.get("sizes") or {}
        picked_ko = v.get("options_ko") or []
        size_pair = None                                # which Naver size to order (the owner, 2026-11-19)
        if sizes.get("values") and sizes.get("option") is not None:
            if sizes["option"] >= len(picked_ko):
                raise PayloadError(f"variant {v.get('sku')}: no value of the size option")
            ko = picked_ko[sizes["option"]]
            us = next((x["us"] for x in sizes["values"] if x["ko"] == ko), None)
            if us is None:
                raise PayloadError(f"variant {v.get('sku')}: size {ko!r} has no US size")
            own = v.get("naver_options_ko") or picked_ko   # the Naver value this variant sells (2026-11-25)
            # a value split into a colour and a size (transform._gender_colour_split, Kasco 505840359, 2026-11-25):
            # the seller's whole value that held the size, never the split "남성 L(100)" Naver has not
            size_pair = (v.get("naver_size_ko") or (own[sizes["option"]] if len(own) == len(picked_ko) else ko), us)
        elif sizes.get("fact"):
            size_pair = (sizes["fact"]["ko"], sizes["fact"]["us"])
        if size_pair:
            source = json.loads(variant["metafields"][0]["value"])
            source.update(sizeKo=size_pair[0], sizeUs=size_pair[1])
            variant["metafields"][0]["value"] = _json(source)
        if quote.breakdown:
            variant["metafields"].append({"namespace": ns, "key": "price", "type": "json", "value": _json({
                "schemaVersion": "fairwardgolf-variant-price/1", **quote.breakdown})})
        package = _package(v)
        if package:
            variant["metafields"].append({"namespace": ns, "key": "package", "type": "json",
                                          "value": _json(package)})
        out.append(variant)
    if not out:
        raise PayloadError("no variant")
    return out


def _key(seed: str, prefix: str, taken: set[str] | None = None) -> str:
    """A stable key from the seed; with `taken`, a seed met twice gets "#2", "#3" (keys must be unique)."""
    key, n = f"{prefix}_{hashlib.sha256(seed.encode()).hexdigest()[:24]}", 2
    while taken is not None and key in taken:
        key, n = f"{prefix}_{hashlib.sha256(f'{seed}#{n}'.encode()).hexdigest()[:24]}", n + 1
    if taken is not None:
        taken.add(key)
    return key


# The site's reader contract (naver-harvester shared/product-configuration, read 2026-11-08): strict objects, no key
# beyond these; add-ons only complimentary (priceKrw 0); labels trimmed, non-empty, bounded in code points.
PERSONALIZATION_MAX_FIELDS = 20
ADDON_MAX_GROUPS, ADDON_MAX_CHOICES = 10, 100
ADDON_GROUP_LABEL, ADDON_CHOICE_LABEL = 60, 120
REQUIRED_MAX_GROUPS, REQUIRED_MAX_VALUES, REQUIRED_VALUE_LABEL = 5, 100, 120
# a gift's wording in an extra's English label ("Free Maruman 2W Putter 1 Pc", "... Gift Default Selection"): the
# block is already "Complimentary extras" (2026-11-09 pilot)
_GIFT_EN_RE = re.compile(r"\b(?:Free|Gift(?:ed)?|Complimentary|Bonus|Default Selection|Included)\b", re.I)
_NO_ADD_RE = re.compile(r"추가\s*안\s*함|선택\s*안\s*함|미선택|없음|추가안함")


_SPACE_RE = re.compile(r"[\s\ufeff\u200b]+")      # what JavaScript's trim() removes, and the zero-width space


def _label(text: str | None, limit: int | None = None) -> str:
    text = _SPACE_RE.sub(" ", text or "").strip()
    return text if limit is None else _SPACE_RE.sub(" ", "".join(list(text)[:limit])).strip()


def _text_label(text: str) -> str:
    """One wording for the same field (2026-11-09: "ex." / "e.g." / "Put on" for 클럽에 부착하실 이름(ex 홍길동))."""
    text = _label(text)
    text = re.sub(r"\(\s*(?:ex|e\.g|eg|example)\.?,?\s*", "(e.g., ", text, flags=re.I)
    text = re.sub(r"\bName Sticker Name\b", "Name for the Name Sticker", text, flags=re.I)
    return text


# a seller's field for its own domestic delivery, never the buyer's text on the product (2026-12-07, the full Christmas
# job: Cellarmoon 5979540595 asked "희망도착일(최소 4일이후/주말&공휴일제외)", a required arrival date the shop's FedEx
# delivery cannot keep, blocking checkout until filled)
_DELIVERY_FIELD_RE = re.compile(r"(?:희망|원하는)\s*(?:도착|수령|배송|발송|출고)\s*(?:일|날짜)|(?:도착|수령|배송|발송|출고)\s*희망\s*(?:일|날짜)")
# a seller's review event, never the buyer's text on the product (2026-12-11, the chouxcandles Gifts pilot: store ohzeti
# 11457589242, 11457610614, 11483657277 asked a required "리뷰 작성 이벤트 (참여시 캔들라이터 증정)", a lighter for a
# Naver review the shop's buyer never writes). Review (리뷰 / 후기) with event, gift or points only: a golf seller's
# "사은품 장갑사이즈" (the glove size of a gift that ships with the order) is the buyer's and stays.
_REVIEW_EVENT_RE = re.compile(r"(?:리뷰|후기).{0,20}?(?:이벤트|증정|사은품|적립)|(?:이벤트|증정|사은품|적립).{0,20}?(?:리뷰|후기)")


def personalization(prepared: dict[str, Any], en: English) -> dict[str, Any] | None:
    """custom.personalization_fields as the site reads it: a field without an English label is left out, and a
    length limit only when the seller set one; a delivery-date field (_DELIVERY_FIELD_RE) or a review event
    (_REVIEW_EVENT_RE) never."""
    fields: list[dict[str, Any]] = []
    taken: set[str] = set()
    for t in prepared["product"].get("personalization") or []:
        if _DELIVERY_FIELD_RE.search(t.get("label_ko") or "") or _REVIEW_EVENT_RE.search(t.get("label_ko") or ""):
            continue
        label = _text_label(en("text_label", t.get("label_ko")))
        if not label or len(fields) >= PERSONALIZATION_MAX_FIELDS:
            continue
        limit = t.get("max_length")
        fields.append({"key": _key(prepared["key"] + "|" + (t.get("label_ko") or ""), "field", taken), "type": "text",
                       "label": label, "required": bool(t.get("required")),
                       "placeholder": _label(en("text_placeholder", t.get("placeholder_ko"))) or None, "hint": None,
                       "constraints": {"maxLength": limit} if isinstance(limit, int) and not isinstance(limit, bool)
                       and limit >= 0 else {}})
    return {"schemaVersion": "product-personalization/v1", "fields": fields} if fields else None


# a seller's "buy N, get one free" group (2026-12-07, the Christmas pilot of 30: Dear My Candle 7902487729's
# "2+1구매시/컬러선택" and "2+1구매시/향선택", the third candle's free colour and scent): its choices showed on the site as
# free extras, a candle the shop never gives (it sells its own sets at set prices)
# ; a seller's review event (2026-12-12, the Tapers pilot of 30: Offord 11114634919's "🫶리뷰 이벤트🫶" / "리뷰 이벤트
# 참여 O (기본 티라이트 1구 증정)", a tealight for a review on Naver) neither
_PROMO_GROUP_RE = re.compile(r"\d\s*\+\s*1\s*(?:구매|주문|이벤트|행사)|(?:구매|주문)\s*시\s*(?:1개\s*)?(?:증정|추가\s*증정)"
                             r"|리뷰\s*이벤트|후기\s*이벤트")


def addons(prepared: dict[str, Any], en: English, pricing: Policy) -> tuple[dict[str, Any] | None,
                                                                             dict[str, Any] | None,
                                                                             dict[str, Any] | None]:
    """(custom.optional_addons, fairwardgolf.addons). The site shows complimentary choices only, in its exact
    format; every add-on, paid ones with their USD price, goes to our own field, ready for the day the site sells
    them (as products of their own, or variants)."""
    every: dict[str, dict[str, Any]] = {}
    taken: set[str] = set()
    for a in prepared["product"].get("addons") or []:
        g = every.get(a["group_ko"])
        if g is None:
            g = every[a["group_ko"]] = {"key": _key(prepared["key"] + "|" + a["group_ko"], "addon", taken),
                                        "label": _label(en("addon_group", a["group_ko"])), "groupKo": a["group_ko"],
                                        "required": bool(a.get("required")), "choices": []}
        krw = int(a.get("price_krw") or 0)
        cost = pricing.cost_usd(krw)
        g["choices"].append({"key": _key(prepared["key"] + "|" + a["group_ko"] + "|" + a["name_ko"], "choice", taken),
                             "label": _label(en("addon_name", a["name_ko"])), "nameKo": a["name_ko"],
                             "priceKrw": krw, "costUsd": cost,
                             "priceUsd": pricing.price_usd(cost, {"addon": a}), "free": krw == 0})
    site: list[dict[str, Any]] = []
    required: list[dict[str, Any]] = []
    one_variant = len(prepared["product"].get("variants") or []) == 1
    for g in every.values():
        if _PROMO_GROUP_RE.search(g["groupKo"]):
            continue                                # a buy-N-get-one offer: never on the site (our field keeps it)
        label = _label(_GIFT_EN_RE.sub(" ", g["label"]), ADDON_GROUP_LABEL)
        free = [c for c in g["choices"] if c["free"] and _label(c["label"], ADDON_CHOICE_LABEL)]
        if g["required"] and one_variant:
            # a choice the buyer must make (기본 구성품 유틸 선택, required) is not an extra (2026-11-09: shown under
            # "Complimentary extras · Optional"): custom.required_selections, the site's field for it, which the
            # contract allows on a one-variant product only; "do not add" is no value there
            values = [c for c in free if not _NO_ADD_RE.search(c["nameKo"])]
            labels = list(dict.fromkeys(_label(_GIFT_EN_RE.sub(" ", c["label"]), REQUIRED_VALUE_LABEL) for c in values))
            if label and len(labels) >= 2 and len(required) < REQUIRED_MAX_GROUPS:
                required.append({"key": _key(prepared["key"] + "|select|" + g["groupKo"], "select", taken),
                                 "label": label, "hint": None, "values": [
                                     {"key": _key(prepared["key"] + "|value|" + g["groupKo"] + "|" + v, "value", taken),
                                      "label": v} for v in labels[:REQUIRED_MAX_VALUES] if v]})
                continue
        choices = [{"key": c["key"], "label": _label(_GIFT_EN_RE.sub(" ", c["label"]), ADDON_CHOICE_LABEL) or
                    _label(c["label"], ADDON_CHOICE_LABEL), "priceKrw": 0} for c in free]
        if label and choices and len(site) < ADDON_MAX_GROUPS:
            site.append({"key": g["key"], "label": label, "choices": choices[:ADDON_MAX_CHOICES]})
    public = {"schemaVersion": "product-optional-addons/v1", "groups": site} if site else None
    private = ({"schemaVersion": "fairwardgolf-addons/1", "groups": list(every.values())} if every else None)
    must = None
    if required:
        must = {"schemaVersion": "product-required-selections/v1", "revision": "", "combinations": "all",
                "priceEffect": "none", "groups": required}
        must["revision"] = hashlib.sha256(_json(required).encode()).hexdigest()
    return public, private, must


def _placement(placement: dict[str, Any]) -> tuple[str, list[str]]:
    if (placement or {}).get("status") != "placed" or not placement.get("leaves"):
        raise PayloadError(f"not placed: {(placement or {}).get('status')} {(placement or {}).get('reason')}")
    leaves = placement["leaves"]
    primary = max(leaves, key=lambda leaf: len(leaf.get("skus") or []))
    tags: list[str] = []
    for leaf in leaves:
        tags += [t for t in leaf.get("tags") or [] if t not in tags]
    return primary["product_type"], tags


def without_fire_starter_talk(description_html: str) -> str:
    """describe's HTML without what FIRE_STARTER_NOTE says (2026-12-11): each sentence of a paragraph or a list item
    saying matches or a lighter are not included ("Includes 1 card. Matches and lighters are not included." keeps
    its first sentence); an item or paragraph left empty goes, a list left empty with its heading."""
    if not _FIRE_SAID_RE.search(description_html or ""):
        return description_html

    def block(m: re.Match[str]) -> str:                 # m: (the line break before, the tag, its text)
        kept = [s for s in _SENTENCE_END_RE.split(m.group(3)) if s and not _FIRE_SAID_RE.search(s)]
        return f"{m.group(1)}<{m.group(2)}>{' '.join(kept)}</{m.group(2)}>" if kept else ""

    out = re.sub(r"(\n?)<(li)>(.*?)</li>", block, description_html, flags=re.S)
    out = re.sub(r"(\n?)<(p)>((?:(?!<strong>).)*?)</p>", block, out, flags=re.S)
    out = re.sub(r"(?:<h3>[^<]*</h3>\n?)?<ul>\s*</ul>", "", out)
    return re.sub(r"\n{2,}", "\n", out).strip("\n")


def product_input(prepared: dict[str, Any], translated: dict[str, Any], placement: dict[str, Any],
                  pricing: Policy, location_id: str, photos: list[dict[str, Any]], feed_url: str | None = None,
                  rows: list[dict[str, Any]] | None = None, handle_override: str | None = None,
                  vendors: dict[str, str] | None = None, tenant: str | None = None,
                  description_html: str = "") -> dict[str, Any]:
    """The productSet input. `photos`: one {"originalSource"} (a new upload) or {"id"} (a photo already on the
    product) per gallery photo, in order; alt is set here. `rows`: the review rows (reviews()).
    `description_html`: the product's description (describe.py); a product without one keeps an empty body (or
    BATTERY_NOTE alone)."""
    en = English(translated)
    prepared = {**prepared, "product": _sizes_after_twins(prepared["product"], _twins(prepared["product"], en))}
    product, source, ns = prepared["product"], prepared["source"], namespace(prepared["key"])
    title, brand = title_vendor(product, en, vendors, tenant)
    try:                                            # the sets the shop makes of it (a category without them: as it is)
        sold = set_pricing.expand(product, pricing, source.get("category_id"), prepared.get("sets"))
    except PriceError as e:
        raise PayloadError(str(e)) from None
    options, values_en = _options(sold, en)
    variants = _variants({**prepared, "product": sold}, options, values_en, pricing, location_id)
    set_sizes = set_pricing.sizes_of({"variants": variants})
    sets_of_sets = set_pricing.seller_set(product) and set_pricing.pack_of(sold) == 1
    if set_sizes and not sets_of_sets and str(prepared["source"].get("category_id")) in CHOUX_HOME_SCENTS:
        # sets of pieces of a home scent: the intro speaks of one piece, the note above counts (2026-12-11; the
        # candles' intros not yet: "is a container candle. They are ..." read wrong, the review of piece_intro)
        description_html = set_pricing.piece_intro(description_html, set_pricing.pack_of(sold))
    description_html = set_pricing.note_html(set_sizes, seller_set=sets_of_sets) + description_html
    own_title, sets_title = set_pricing.title_parts(title, set_sizes, sets_of_sets, set_pricing.pack_of(sold))
    personal, (extra, extra_all, must) = personalization(prepared, en), addons(prepared, en, pricing)
    for r in product.get("reviews") or []:
        en("review", r.get("text_ko"))
    en.check()
    product_type, tags = _placement(placement)
    files = []
    for n, photo in enumerate(photos, 1):
        f = dict(photo)
        if "originalSource" in f:
            f["contentType"] = "IMAGE"
        f["alt"] = alt(brand, title, n)
        files.append(f)
    base = product.get("pricing") or {}
    metafields = [
        {"namespace": ns, "key": "source_offer_id", "type": "single_line_text_field",
         "value": prepared["key"]},
        {"namespace": ns, "key": "source_url", "type": "url", "value": source["link"].split("?")[0]},
        {"namespace": ns, "key": "source", "type": "json", "value": _json({
            "schemaVersion": "fairwardgolf-source/1", "platform": "naver", "key": prepared["key"],
            "url": source["link"].split("?")[0], "channelNo": source.get("channel_no"),
            "productId": source.get("product_id"), "categoryId": source.get("category_id"),
            "run": source.get("run"), "titleKo": product["title_ko"], "brandKo": product.get("brand_ko"),
            "priceKrw": base.get("base_krw"), "originalPriceKrw": base.get("original_krw")})},
        {"namespace": ns, "key": "pricing", "type": "json", "value": _json({
            "schemaVersion": "fairwardgolf-pricing/2" if pricing.delivered else "fairwardgolf-pricing/1",
            **pricing.describe(source.get("category_id"))})},
    ]
    rating = product.get("rating") or {}
    if rating.get("count"):
        metafields += [
            {"namespace": "custom", "key": "review", "type": "rating",
             "value": _json({"scale_min": "1.0", "scale_max": "5.0", "value": f"{float(rating['value']):.1f}"})},
            {"namespace": "custom", "key": "rating_count", "type": "number_integer", "value": str(rating["count"])}]
    if rows:
        metafields.append({"namespace": "custom", "key": "reviews_seo", "type": "json",
                           "value": _json(reviews_seo(rows))})
    if feed_url:
        metafields.append({"namespace": "custom", "key": "reviews_feed_url", "type": "url", "value": feed_url})
    if personal:
        metafields.append({"namespace": "custom", "key": "personalization_fields", "type": "json",
                           "value": _json(personal)})
    if extra:
        metafields.append({"namespace": "custom", "key": "optional_addons", "type": "json", "value": _json(extra)})
    if must:
        metafields.append({"namespace": "custom", "key": "required_selections", "type": "json", "value": _json(must)})
    if extra_all:
        metafields.append({"namespace": ns, "key": "addons", "type": "json", "value": _json(extra_all)})
    power = product.get("power")
    if power:                                       # for the warehouse: what to take out (power.py, 2026-11-28)
        metafields.append({"namespace": ns, "key": "power", "type": "json", "value": _json({
            "schemaVersion": "fairwardgolf-power/1", **{k: power[k] for k in ("batteries", "laser", "radio", "mains",
                                                                             "battery_only") if k in power},
            "evidence": power.get("evidence") or []})})
    if power_removed(power):
        description_html += BATTERY_NOTE
    if fire_removed(product.get("fire_starters")):
        description_html = without_fire_starter_talk(description_html) + FIRE_STARTER_NOTE
    sizes = product.get("sizes")
    if sizes and (sizes.get("values") or sizes.get("chart") or sizes.get("fact")):   # apparel: US -> the Korean value
                                                                                       # on Naver, and the chart
        metafields.append({"namespace": ns, "key": "sizes", "type": "json", "value": _json({   # chart
            "schemaVersion": "fairwardgolf-sizes/1", "rules": sizes.get("version"), "profile": sizes.get("profile"),
            "brandRow": sizes.get("brand_row"),
            "map": [{"us": v["us"], "ko": v["ko"], "chestCm": v.get("chest_cm"), "basis": v["basis"]}
                    for v in sizes.get("values") or []] + ([{"us": sizes["fact"]["us"], "ko": sizes["fact"]["ko"],
                                                             "chestCm": None, "basis": "fact"}]
                                                           if sizes.get("fact") else []),
            "mergedKo": sizes.get("merged") or {}, "chartCm": (sizes.get("chart") or {}).get("rows") or []})})
        description_html += apparel_sizes.chart_html(sizes, section_en=lambda ko: _value(en("option_value", ko)))
    return {
        "title": own_title + sets_title, "handle": handle_override or handle(title, brand), "vendor": brand,
        "productType": product_type, "tags": tags, "status": "ACTIVE",    # 2026-11-16: publish_one sets the
                                                                    # status it sends (draft first); output with ACTIVE
        "descriptionHtml": description_html,
        # the site's <title> (2026-11-09: "Fairward Golf | Fairward Golf" on every product page): the title the page
        # shows, its sets kept whole (2026-12-11: AN.J 11003045789's said "5-Pack" above "Set of 15, 30 or 45")
        "seo": {"title": fit_title(own_title, SEO_TITLE_MAX - len(sets_title)) + sets_title, "description": ""},
        "productOptions": options, "variants": variants, "files": files, "metafields": metafields,
    }


# The metafields this module writes when the product has them; on an update one the product no longer has is
# deleted (productSet adds and updates metafields, it never removes one).
MANAGED = (("custom", "review"), ("custom", "rating_count"), ("custom", "reviews_seo"), ("custom", "reviews_feed_url"),
           ("custom", "personalization_fields"), ("custom", "optional_addons"), ("custom", "required_selections"),
           ("fairwardgolf", "addons"), ("fairwardgolf", "sizes"), ("fairwardgolf", "power"))


def namespace(key: str) -> str:
    """The shop's own metafield namespace: the source key's first part ("<shop>:naver:<channel>:<product>"), which is
    Shopify.namespace (shopify_catalog refuses any other key). Literal "fairwardgolf" until 2026-12-03 (a second shop's
    products were not found by its catalog: ONBOARDING.md C1); the schemaVersion names keep theirs, format names."""
    return key.split(":", 1)[0]


def stale(payload: dict[str, Any]) -> list[tuple[str, str]]:
    """The managed metafields this payload does not set (to delete on an update), in the shop's own namespace."""
    fields = payload.get("metafields") or []
    have = {(m["namespace"], m["key"]) for m in fields}
    ns = next((m["namespace"] for m in fields if m["key"] == "source_offer_id"), "fairwardgolf")
    return [k for k in ((n if n == "custom" else ns, key) for n, key in MANAGED) if k not in have]


def digest(value: Any) -> str:
    """The sha256 of a payload, to skip a product whose Shopify data did not change."""
    return hashlib.sha256(_json(value).encode()).hexdigest()
