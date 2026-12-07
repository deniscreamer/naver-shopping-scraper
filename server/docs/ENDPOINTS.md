# HTTP contract

This file is the public contract of the server. `scripts/` and any other client may rely on what is written here
and on nothing else: not on module names, not on cache internals, not on upstream Naver URLs.

Source of truth in code: `routes.ENDPOINTS` (paths), `naver_shopping/schemas.py` (params),
`schema_fields.py` (field behaviour), `naver_shopping/api.py` (output), `naver_shopping/cache_config.py` (TTLs),
`routes.call` / `routes.paginate` (errors, pagination). A change to any of these that is visible over HTTP updates
this file in the same commit.

Typed shapes of every answer below: `scripts/naver_types.py` (TypedDicts, checked against real captured answers by
`scripts/test_naver_types.py`). A change to an answer's shape updates that type and its fixture in the same commit.

How the routes that run in the owner's Chrome work (the adapter, its visible UI flow, tabs, interactive verification, install):
[EXTENSION.md](EXTENSION.md). This file holds only what a caller sees of them.

## How to use

1. Check the server: `curl -s localhost:8000/health` (`"extension": "connected"` is needed only for the Chrome
   routes below).
2. Pick the route:

| You want | Route | Transport |
|---|---|---|
| search cards for a keyword (up to 96), or only their count | [`/products/search`](#productssearch), [`/products/count`](#productscount) | curl |
| the whole search.shopping listing for a query | [listing jobs](#listing-jobs-beta-the-full-search-listing) (`POST /listings`) | the owner's Chrome |
| a listing read batch by batch, each product by a click (`job.py scroll`) | [held listing tabs](#held-listing-tabs-beta-listing-tabs) (`/listing-tabs`) | the owner's Chrome |
| a product's prices, stock, description, notice, review summary | [`/products/details`](#productsdetails) | curl + box |
| a product's 상품정보 rows, options, delivery promise, weights and sizes | [`/products/specs`](#productsspecs-beta-the-owners-chrome) ([two ways](#product-details-two-ways)) | the owner's Chrome |
| reviews: one page, or the ones worth showing | [`/products/reviews`](#productsreviews-paginated), [`/products/reviews/selected`](#productsreviewsselected) | box |
| a store, its popular / best products | [`/stores/details`](#storesdetails), [`/stores/products`](#storesproducts) | curl (+ box) |
| a store's own category tree and the products of each category | [`/stores/categories`](#storescategories) | none: a page the owner saved; `live=true`: the owner's Chrome |
| a store's own page: its categories, the products it shows, its HTML | [`/stores/page`](#storespage-beta-the-owners-chrome) | the owner's Chrome |
| catalog reviews; DataLab keywords and categories | [`/catalogs/reviews`](#catalogsreviews), [DataLab](#datalab-window-params), [`/categories/list`](#categorieslist) | box; curl |

3. Read the status (table: [Errors](#errors-routescall)): 200 use it; 400 / 404 final, fix the call or skip the
   product; 502 retry after a pause; 409 / 410 / 503 come from the owner's Chrome and follow the client policy
   under the table (a 503 `wall:` is final). Paginate with `page`, never by following `next`.

## Basics

- The 16 endpoints (`routes.ENDPOINTS`) and `/captcha` are `GET` with query-string params; the listing job and held
  listing tab routes add `POST` and `DELETE` (their tables below). Every answer is JSON encoded as UTF-8 with Korean
  text unescaped. The `Content-Type` header is `application/json` with no `charset` parameter (`routes.json_response`).
- Each of the 16 endpoints is served at `/<path>` and at `/naver-shopping/<path>` (`routes.mount`). Both forms are
  equivalent; the unprefixed form (`/products/details`) matches the hosted RapidAPI paths, and `/naver-shopping/...`
  is an alias.
- `/` and `/health` exist only unprefixed (`routes.health`). `/naver-shopping/health` is a 404.
- Default base URL: `http://localhost:8000` (`config.PORT`). The server listens on `127.0.0.1` only unless
  `API_HOST` is set (`config.HOST`, 2026-11-15); there is no auth.

```
GET /health  ->  {"status": "ok", "version": "<the VERSION file, e.g. 0.23.0>", "endpoints": ["/products/details", ..., "/listings", ...],
"extension": "connected"}
```

### Param rules (all endpoints)

- Unknown params are rejected with 400 (`schema_fields.BaseSchema`, marshmallow `unknown=RAISE`). A typo never
  silently does nothing.
- Strings are whitespace-collapsed (`StrippedString`). An empty optional string or ref counts as missing; an empty
  required one (`query`, `keyword`, `product`, `store`, `catalog`, the DataLab `category`) is 400 `Must not be empty.`
  An empty boolean is `false`. An empty number or date is a format error (400).
- Booleans (`Flag`): `true/false`, `1/0`, `yes/no`, `y/n`, `on/off`, case-insensitive.
- Choices (`ChoiceField`) are case-insensitive. The public value is what you send; the server maps it to Naver's token.
- One param per input (`RefField`): `product`, `store`, `catalog` and `category` each take either a bare id or a
  Naver link, never a sibling `url` / `id` pair. Accepted forms are listed under "Reference params" below.
- Dates are `YYYY-MM-DD` and must be today or earlier (`DateField(bound="past")`).
- `page` is a 1-based integer (`PageField`, default 1).

### Reference params (`naver_shopping/refs.py`)

| Param | Accepted | Rejected |
|---|---|---|
| `product` (`refs.resolve_product`) | a channel product number (6-14 digits); `smartstore.naver.com/<store>/products/<id>`; `brand.naver.com/<store>/products/<id>`; `m.` hosts; scheme optional (`https://`, `http://`, `//` or none) | any other host, including `search.shopping.naver.com/catalog/...` and external malls |
| `store` (`refs.resolve_store`) | a slug (`bauato`); `smartstore.naver.com/<slug>`; `brand.naver.com/<slug>` | reserved paths (`main`, `products`, `search`, ...), so a `/main/products/<id>` link is not a store |
| `catalog` (`refs.resolve_catalog`) | a catalog id / nvMid (6-14 digits); a link whose host ends in `shopping.naver.com` with path `.../catalog/<id>` or query `nv_mid=<id>` / `nvMid=<id>`; scheme optional only for `*search.shopping.naver.com/` hosts | other hosts |
| `category` (`refs.resolve_category`) | `0` (root) or 8 digits starting with `5` (`50000003`) | anything else |

A bare product number resolves to the slug-less link `https://smartstore.naver.com/main/products/<id>`. See
"Search card links" for what that costs (since 2026-11-02 it answers 404: pass the store's product link).

## Errors (`routes.call`)

Every error body is JSON with an `error` string. `<label>` is the path without the leading slash
(`products/details`).

| Status | When | Body |
|---|---|---|
| 400 | param validation failed (`schema_fields.load_query`) | `{"error": "Invalid parameters: <field>: <msg>; ...", "errors": {"<field>": ["<msg>", ...]}}` |
| 400 | a `ValueError` raised while serving | `{"error": "<message>"}` |
| 400 | Naver rejected the params (`BadRequest`, e.g. DataLab answering 500 to an impossible window) | `{"error": "naver-shopping rejected the request: <detail>"}` |
| 404 | product / store / catalog / category does not exist, or a store read cannot find the requested list entry/page link (`NotFound`; see store routes) | `{"error": "<message>"}` (or `"not found"`) |
| 502 | upstream verification or refusal: captcha, login gate, 403/405/418/429/490 (`Blocked`) | `{"error": "naver-shopping blocked the request, retry later: <detail>"}` |
| 502 | transport failure, upstream 5xx, empty answer, Chrome could not start (`UpstreamError`) | `{"error": "naver-shopping <label> failed: <detail>"}` |
| 409 | the extension routes (`/products/specs`, `/stores/page`, `/stores/categories?live=true`, `/listing-tabs`): the adapter is busy (a listing job runs, a held listing tab, another read), or a listing tab's own call runs (`ext_product.AdapterBusy`) | `{"error": "the adapter is busy (<job id> \| listing tab <id> (since <at>); free it with DELETE /listing-tabs/<id>), retry when it is done"}`; `{"error": "listing tab <id> is busy with another call, retry when it is done"}` |
| 410 | `/listing-tabs/<id>/next` and `/specs`: the session is gone (unknown id, closed, replaced, the server restarted; its tab closed or no longer a search page; an adapter error on it; a login gate; a card that opened in the listing tab itself) (`ext_listing_tab.TabGone`) | `{"error": "listing tab <id>: <why>; open a new one"}` |
| 503 | the extension routes: extension not connected, an upstream stop (interactive verification not answered, login gate again after the reset (a store page: the first one), access-restriction page; a listing tab's refused batch or stall), the page not rendered, an adapter error (`ext_product.AdapterError`) | `{"error": "<detail>"}`; a read's error starts with its kind (2026-11-07): `wall: ...` (stop; `wall: captcha ...` from a listing tab: not answered in time, the tab kept), `naver error page: ...` (K-21, passes in minutes), `adapter error: ...` (a failed read) |
| 500 | anything else (parser surprise) | `{"error": "naver-shopping <label> failed: <ExceptionType>: <detail>"}` |

Validation examples (verified against the schemas):

```
?query=x&foo=1                 -> 400 {"error": "Invalid parameters: foo: Unknown field.", "errors": {"foo": ["Unknown
field."]}}
?query=x&min_price=5&max_price=1 -> 400 errors.min_price = ["min_price must not exceed max_price."]
/products/reviews?product=123&page=501 -> 400 errors.product + errors.page ("... less than or equal to 500.")
/keywords/rank?category=0      -> 400 errors.category = ["DataLab needs a category: ..."]
```

Client policy: 400 and 404 are final, do not retry. 502 is retryable after a pause. For 409 / 503 from
`/products/specs`, the store page and `/listing-tabs` in the owner's Chrome:

- A 503 whose error starts with `wall:` is final for that read: another request can extend the access restriction.
  The one exception is a held tab's `wall: captcha`: the tab is kept and may be read again (scripts/job.py:
  up to 6 times).
- A 503 with no kind (e.g. the extension not connected) means the adapter or server is unavailable. scripts/job.py
  polls `/health` for up to 15 min and resumes after reconnection instead of immediately retrying the read.
- `naver error page:` or `adapter error:` may be retried after ~120 s, at most twice (scripts/job.py). Retry a 409 once
  its holder is done. A 410 is final for that tab: open a new one.

If a 502 that says `blocked the request` persists, pause collection and review the upstream and egress configuration
(`NAVER_SHOPPING_PROXY`, see `server/README.md`). If a 502 that says `failed: ... browser box unavailable` persists,
Chrome cannot start on the host; a proxy does not help. 500 is a server bug.

Outside the JSON contract: an unknown path gets bottle's own 404 HTML page, and a non-`GET` method on a known path
gets bottle's 405 HTML page.

## Pagination (`routes.paginate`)

Only `/products/reviews` and `/keywords/rank` are paginated. Their response is flattened: the pagination keys come
first, then the endpoint's own keys.

```
{
  "count": 1234,
  "per_page": 20,
  "current_page": 2,
  "total_pages": 62,
  "next": "http://localhost:8000/products/reviews?product=...&page=3",
  "previous": "http://localhost:8000/products/reviews?product=...&page=1",
  "...": "endpoint keys (results, summary, ...)"
}
```

- `count`: total items, or null when Naver publishes none. `next`: null on the last page. `previous`: null on page 1.
- `/products/reviews`: totals come from Naver. When Naver gives no `totalElements`, `count` is null but
  `total_pages` is `0` (not null) and `next` is null (`routes.paginate`). Past the end, if the backend answers 204
  (per the code comment in `api._reviews`; not verified live), the page has `results: []`, `count` / `total_pages`
  null and `next` null; `previous` is still set. If it answers 200 with no reviews instead, the real totals come
  back.
- `/keywords/rank`: Naver publishes no total, so `count` and `total_pages` are always null. `next` is set while the
  page held 20 keywords and `page < 25`.
- `next` / `previous` are absolute URLs built from the request's own scheme and host (`routes._page_link`). Behind a
  reverse proxy they can point at the wrong host. For `/products/reviews`, `next` is not capped at
  `MAX_REVIEW_PAGE` (500).
  **Paginate by incrementing `page` yourself** and stop when `next` is null or `results` is empty; do not follow
  `next` as a URL.

## Caching

Results are cached in process memory, keyed on the validated params (`cache.cached_call`). There is no
cache-bypass param; a restart clears everything. TTLs are from `naver_shopping/cache_config.py`. Some endpoints share
an internal bundle (the store record, the product record), so a second endpoint on the same store or product is
cheaper. Errors are never cached.

## Transports

- **curl**: plain HTTPS with curl_cffi's Chrome-compatible TLS/HTTP profile; a block or transport error gets up to 3
  attempts in all.
- **box**: an in-page `fetch()` inside a real, headed Google Chrome parked on a brand.naver.com page. Needs Google
  Chrome
  installed on the Mac. Slower; calls on one Chrome run one at a time. Up to 2 attempts
  (`config.NAVER_SHOPPING_BOX_ATTEMPTS`), and only when the box refuses the call; a refusal rotates (relaunches)
  the Chrome it used.
  A Chrome that cannot start, a box 5xx, a block status or a non-JSON answer is not retried server-side
  (`server/docs/KNOWN_ISSUES.md`, K-05), so clients should retry a 502.

## Endpoints

### `/products/search`

Up to 96 search cards for a keyword (the widget's 4 pages x 24; there is no deeper paging and no `page` param).
Only whole pages of 24 come back: when `total_count` is 45 you get 24 cards, 67 gives 48; under 24 you get all.
To list everything, narrow `min_price`/`max_price` until the card count equals `total_count`
(`scripts/harvest_listing.py` does this).

| Param | Type | Default | Notes |
|---|---|---|---|
| `query` | string, required | | 1-200 chars |
| `min_price`, `max_price` | number >= 0 (KRW) | none | `min_price <= max_price`; an open bound is filled server-side |
| `category` | category ref | none | restrict to a category id at any depth (the depth prefix comes from DataLab, cached 7 d; unknown id -> 404; `0` = no filter) |
| `min_rating` | choice | none | only `4.8` |
| `free_delivery`, `fast_delivery`, `arrival_guarantee`, `brand_store`, `official_mall`, `membership_benefit` | bool | none | `true` filters; `false` = no filter |

Transport: curl (two calls: cards + total count). Cache: 2 h (`SEARCH_CACHE`).
Output: `{query, filters (applied, or null), total_count, count (cards returned), results: [card]}`. Card keys:
`id` (nvMid), `product_id`, `origin_product_id`, `catalog_id`, `name`, `link`, `type` (`product` / `catalog` /
`ad`), `is_ad`, `rank`, `pricing`, `images`, `store` (null for catalog cards), `mall_count` (catalog cards),
`purchase_options`, `reviews`, `purchase_count`, `keep_count`, `category`, `delivery`, `promotion_types`, and
`is_*` / `has_*` flags (`parsers.parse_search_card`).

```
curl "http://localhost:8000/products/search?query=raspberry%20pi&max_price=100000&free_delivery=true"
```

### `/products/count`

Same params as `/products/search` (same schema). Transport: curl (one call). Cache: 6 h (`SEARCH_COUNT_CACHE`).
Output: `{query, filters, total_count}` (`total_count` may be null).

```
curl "http://localhost:8000/products/count?query=raspberry%20pi"
```

### Product details: two ways

Two ways to get a product's details:

| | 1. `/products/details` (the original way) | 2. `/products/specs` (the new way, beta: the adapter) |
|---|---|---|
| Source | the store backend (`brand.naver.com/n/*`) in the server's own Chrome | the product page itself, in the owner's Chrome through the adapter |
| Gives | prices, stock, category path, legal notice, description, reviews, `facts` from the backend's search info and the notice; options only while `validation-products` answers (419 since 2026-11-02, see below) | the page's 상품정보 rows: 제조사, 브랜드, 모델명, 원산지 and every seller attribute (종류, 성별, 총클럽개수, ...), `facts` with those rows first; `options`: every variant with its extra price and stock, text and simple options, add-ons, from the page's own product answer |
| Cost | ~1-10 s, any product, no setup | ~30-60 s a product, one at a time, Chrome open with the adapter, not during a listing job |
| Flexible | fixed set of backend answers; no attribute rows exist there | anything rendered on the page can be read later the same way (Python parses the page HTML) |

The catch of way 2 is the path: a product page cannot be opened directly, so each read walks naver.com -> 쇼핑 -> a
search -> a click on the product's card, keeping the search tab between reads
([EXTENSION.md](EXTENSION.md#product-page-specs-productsspecs)). What a caller chooses is the search, `query`. Two
ways in:

- **A known product**: search its full Korean name (the default `query`) and click the card whose link carries
  its id (`scripts/example_10_known_products_specs.py`, `example_08_product_full.py`).
- **Products not known yet**: take them from a search (a listing job), then read each with that search as `query`;
  a card not on the search's first page falls back to its name (`scripts/example_09_listing_then_specs.py`).
  A category page is not used (it needs a signed-in Naver account: [EXTENSION.md](EXTENSION.md#product-page-specs-productsspecs)).

Use both together: way 1 for prices / reviews / description, way 2 for the attribute rows and the options.

### `/products/details`

| Param | Type | Default | Notes |
|---|---|---|---|
| `product` | product ref, required | | see "Reference params" |

Transport: curl for the store page (smartstore) or the product page (brand), then box for the product JSON. A
slug-less link or bare number costs extra calls (see "Search card links"). Cache: 6 h (`PRODUCT_CACHE`, the product
record shared with `/products/reviews`; store record 24 h).
A login-gated store page (`502 ... login gate on store <slug>`, the curl store page since 2026-11-24): the store
record a product page of that store left when it was read in the owner's Chrome (`/products/specs` after a details
answer, `/listing-tabs/<id>/specs` also on the gate itself: it clicks first; 24 h, `STORE_SEEN_CACHE`) is used
instead, and no gated request is sent for a store already seen; none read yet: the 502 stands. Interactive
verification or a rate restriction is never covered. `/products/specs` itself reads the details first (the name to search): a gated store with no page
read yet answers it 502.
Output: the product record (`id`, `origin_product_id`, `name`, `link`, `catalog_id`, `catalog_link`, `status`,
`pricing`, `stock_quantity`, `images`, `category`, `brand`, `delivery`, flags, ...) plus `option_groups`, `variants`,
`supplements`, `description` (`{html, text, editor_type, images}`), `notice` (`{type, items, terms}`), `facts`,
`reviews` (the review summary: counts, `average_score`, `score_counts`, `evaluations`, `representative_reviews`) and
`store` (`id, uid, name, slug, link, type, grade, sale_count, merchant_id, business`). Any section Naver did not
answer is null.
`delivery`: `fee_type`, `base_fee`, `is_free`, `policy_text`, `method_types`, `attribute`, `is_today_delivery`,
`company`, `extra_fee_area2` / `extra_fee_area3` (Jeju / remote islands, KRW) and `extra_fee_text` (the seller's own
regional fee text when no amounts are given, as written: "제주 도서산간 10,000").

- `option_groups`, `variants`, `supplements` come from `/n/v1/validation-products/<id>`, which answers 419 to the
  box since 2026-11-02 (it now wants the page's one-time token): they are null today (`stock_quantity` and `status`
  fall back to the store's product summary); read the options with `/products/specs` (`options`). `variants[]` has the
same
  shape there, `is_available` included. A slug-less link (`smartstore.naver.com/main/products/<id>`, a bare
  number) needs that answer to find the store, so it answers 404 for now; pass the store's product link.

- `images`: the product's gallery in the page's order, main photo first, as links to the original files (no
  `?type=` rendition; the largest real size of every rendition, measured 2026-11-01). Downloading them:
  `scripts/naver_images.py`, scripts/COLLECT.md "Product photos".
`description.text`: the description's readable text (`pdp.description_text`), one line per block element. Since
2026-11-06, one empty line separates two top-level SmartEditor ONE components (`.se-component`), so a seller's notice
block can be ended where its component ends. Bodies without components (editor NONE) have no empty lines. Left out:
SmartEditor cards that are not the product's own text (`se-material` shopping cards, `se-oglink` link cards to other
products or TalkTalk, `se-placesMap` store map and address, `se-blind` screen-reader text), in-page jump links (`<a
href="#top">`, "▲ 이동(상단)"), structural labels and lines made only of hashtags ("#골린이#풀세트#스탠드백"; club numbers like
"#PW" or "#5-#9" stay). Tables (se-table) give one line per row, cells joined by " | " (the header row too; a spanned
cell once; since 2026-11-07, before each cell was its own line).
`description.images`: the snapImages when the backend gives them, else the body's own photos
(data-src over src), without the images of those cards (link-card thumbnails, shopping-card posters, the static map).
- `notice.items[]` / `notice.terms[]`: `{label, value, is_see_description}`; `is_see_description` is true when the
  value only points elsewhere ("상품상세참조", "[상세설명참조]", "크기 항목 참조"). This is the legal 상품정보제공고시
  notice; a store's own announcement (공지사항) is not product data and is not returned. A row Naver nests (the
  SHOES notice's 치수: {발길이, 굽높이}, 2026-11-25) is a row per part, labelled `치수(발길이)`; a value is a string or
  null.
- `facts`: `{brand, manufacturer, model_name, origin}`, each `{value, source}` or null (`parsers.product_facts`).
  Here the sources are `search_info.brandName` / `search_info.manufacturerName` / `search_info.modelName` (the
  backend's search info) and `notice:<label>` (manufacturer from 제조자(사), origin from 제조국 / 원산지). The brand
  falls back to the manufacturer only when the product name carries it. `/products/specs` adds the page's rows.

```
curl "http://localhost:8000/products/details?product=https://smartstore.naver.com/dailyromantic/products/8087042745"
```

### `/products/reviews` (paginated)

| Param | Type | Default | Notes |
|---|---|---|---|
| `product` | product ref, required | | |
| `page` | int | 1 | 1..500 (`MAX_REVIEW_PAGE`), 20 reviews a page |
| `sort` | choice | `ranking` | `ranking`, `recent`, `score_high`, `score_low` |
| `media` | choice | `all` | `all`, `photo_video` (reviews with photos or videos), `text` (reviews without media) |

Transport: box (plus the product record, as in `/products/details`). Cache: 6 h per page (`REVIEWS_CACHE`).
Output: pagination keys + `{product: {id, name, link}, sort, media, summary, results: [review]}`. Review keys: `id`,
`score`, `text`, `created_at`, `type`, `content_type`, `option`, `is_repurchase`, `is_free_trial`, `event_title`,
`writer`, `attachments`, `product`, `likes`. `writer.profile_image` is null when the writer has no avatar (Naver's
placeholder `profile-phinf.pstatic.net/404/default.png` is dropped); `likes` is null when nobody marked it helpful.
`attachments`: `{type: image | video, link, width, height}` (links only; nothing is downloaded). A photo's `link` is
the original; a video's `link` is its poster frame (the answer holds no video file link).

```
curl "http://localhost:8000/products/reviews?product=8087042745&page=2&sort=recent"
```

### Reviews: two ways

Reviews come from the store backend in both ways (no adapter): the same JSON a product page loads in its review
window (`query-pages`), so photo links are originals, product ids are checked and avatars are known.

| | 1. `/products/reviews` (every review) | 2. `/products/reviews/selected` (the ones worth showing) |
|---|---|---|
| Gives | one page of 20, any sort (`ranking`, `recent`, `score_high`, `score_low`), `media` filter (`all`, `photo_video`, `text`) | up to `count` (20) chosen reviews: 50+ letters + photo + real avatar first, then photo + text, then text; all with text when the product has 20 or fewer; at most 8 photos a review, 100 a product |
| Cost | ~0.4 s a page after the record | reads only the pages it needs, newest first: photo/video pages, then text-only pages (Honma D1, 202 reviews: 11 pages, ~5 s) |

Not through the product page: [History](#reviews-through-the-product-page-researched-2026-11-01).

### `/products/reviews/selected`

| Param | Type | Default | Notes |
|---|---|---|---|
| `product` | product ref, required | | |
| `count` | int | 20 | 1..100 reviews to choose |

Transport: box, through `/products/reviews` pages (`recent`; `photo_video` first, then `text`, up to 25 pages each;
cached as those pages). The tiers (`naver_shopping/review_select.py`): `primary` (50+ letters / digits, a photo, a
real avatar), `photo` (the same without an avatar), `text` (50+ letters, no photo), `small` (a product with 20 reviews
or fewer: every review with text). Score plays no part. A video's poster counts as a photo (in the tiers and the photo
caps); the attachment stays `type: video`.
Output: `{product, summary, mode (quality | small_source), count, scanned, passes: [{media, pages, total_count,
is_exhausted}], is_complete, results: [review + tier]}`. `is_complete` is true when `count` was reached or every pass
was read to its end; `summary` is null for a product with no reviews.

```
curl
"http://localhost:8000/products/reviews/selected?product=https://smartstore.naver.com/thegolf/products/5543663553&count=20"
```

### `/stores/details`

| Param | Type | Default | Notes |
|---|---|---|---|
| `store` | store ref, required | | |

Transport: curl only (the store's `/<slug>/best` page; brand host first for brand links, else smartstore first).
Cache: 24 h (`STORE_CACHE`).
Output: the store record (`id`, `uid`, `name`, `slug`, `link`, `type`, `description`, `image`, `grade`,
`sale_count`, `merchant_id`, `business`, `social`, flags, ...) plus `categories` (nested store category tree).

```
curl "http://localhost:8000/stores/details?store=dailyromantic"
```

### `/stores/categories`

| Param | Type | Default | Notes |
|---|---|---|---|
| `store` | store ref, required | | the store's direct link or slug |
| `live` | boolean | `false` | `true`: read the store's page now in the owner's Chrome, as [`/stores/page`](#storespage-beta-the-owners-chrome) |

Transport: none by default. It then never reaches Naver: the owner opens the store's link in a browser and saves the page (Cmd+S) as
`server/output/store-pages/<slug>.html`; any page of the store that carries its menu will do. Cache: 24 h per saved file
(`STORE_CATEGORIES_CACHE`); a new save is read at once.
With `live=true`, a cache miss uses the Sheet entry flow of `/stores/page` to read the resolved store homepage;
if the Sheet lists a category entry, reaching the homepage additionally needs its matching link on that store page.
For reading the exact listed category plus the full menu, prefer `/stores/page` with that category URL.
The category tree is cached 24 h; a cache hit opens no tab and does not reread the Sheet. Errors are `/stores/page`'s.
Output: `{store: {id, uid, name, slug, link}, saved_at, count, results: [category]}`, `count` the top-level categories;
`live=true`: `saved_at` null, plus `read_at`. Its cache key includes the normalized `NAVER_STORE_SHEET_URL`.
A category: `{id, parent_id, name, level, is_all_products, link, product_count, products: [{id, link}],
naver_category_ids, children: [category]}`. `products` is the category's whole list when the seller picked its products
by hand; null when the category is a Naver category (`naver_category_ids`), all products, or below level 1 (the page does not
carry its list). `store.id` is the listing rows' `store.channel_no`; a product's `link` goes to `/products/details`.
404 (the saved page): no saved page (the error names the link and the file), a page without store data, or another store's page.

```
curl "http://localhost:8000/stores/categories?store=https://smartstore.naver.com/cellardoor"
```

### `/stores/page` (beta: the owner's Chrome)

| Param | Type | Default | Notes |
|---|---|---|---|
| `store` | store ref, required | | a slug (smartstore), a store link, or a link to one of its categories: `<store link>/category/<id>?cp=1` (`cp`: its page) |

Transport: the owner's Chrome ([EXTENSION.md](EXTENSION.md#store-page-storespage)), adapter 0.4.7+.
Before a live store read, the tab opens the Sheet from `NAVER_STORE_SHEET_URL` (unset/empty: the original [store list](https://docs.google.com/spreadsheets/d/1V2XD-SPDEQg9y7cacwL2nFRPF7wFDtn5V0yaOOsSM58/edit?gid=0))
in its read-only HTML view. Ordinary edit links are accepted; the selected `gid` is preserved. It reads the actual anchors, matches the validated Naver host and store slug, and
clicks the matching link in that document (including its same-origin table frame). A Google redirect notice, if
shown, is followed once using its actual destination link. A requested category/home page different from the listed
entry is reached by a matching link on the store page; no direct-navigation fallback is used.
A category link (2026-12-06) is first looked up by its exact link (`cp` absent = 1) in the taxonomy tab from
`NAVER_CATEGORY_SHEET_URL` (unset/empty: the owner's [«Таксономия v2»](https://docs.google.com/spreadsheets/d/1V2XD-SPDEQg9y7cacwL2nFRPF7wFDtn5V0yaOOsSM58/edit?gid=618180734)
tab) and that row's link is clicked; that tab is closed and the store-list route above is used only when the
taxonomy tab has no row for it. A store (home page) link never uses the taxonomy tab. A malformed
`NAVER_CATEGORY_SHEET_URL` is a 503 `adapter error:`.
404: the store is absent from the list, or the requested page has no matching store link. An unreadable list is
503 `adapter error:`, not a missing store. Nothing is added to the sheet. The response's `link` remains the requested Naver destination.
Never cached: every call reads the page.
Output: `{store: {id, uid, name, slug, link}, link, url, title, categories: [category], products: [product record], pagination,
opened_via (`category_sheet`: the taxonomy tab's row; `store_sheet`: the store list), html
(the rendered DOM, up to 8 M chars), saved_to (the server's local evidence folder), read_at}`. A category is as in
`/stores/categories`. Each product extends the `/stores/products` record with `store_category_ids`, the seller's
category IDs from `categoryNavigations` in source order. A missing navigation list gives null, an empty list gives [].

On the homepage, `products` contains unique products found in the page widgets and embedded states, and `pagination`
is null. For a category link, `products` comes exclusively from `categoryProducts.simpleProducts`, in listing order.
An empty or missing list gives []. `pagination` contains the actual `page`, `page_size` and `total_count` reported
by Naver (null for missing fields or null for an absent listing). Compare the actual page with the requested `cp`
before collecting another page. On cellardoor, requesting `cp=2` returned page 1 again. Use `total_count` for the
listing total and the menu's `product_count` for the number of seller mappings.
404: the store is not operating, or the page is another store's. 409 / 503 as `/products/specs`
([Errors](#errors-routescall)); a login gate is a 503 `wall:` at once.

```
curl -fsS 'http://localhost:8000/stores/page?store=cellardoor' > /tmp/cellardoor-page.json
jq '.products[] | {id, name, link, pricing, reviews, category}' /tmp/cellardoor-page.json
jq '.categories[] | recurse(.children[]) | {id, parent_id, level, name, link, product_count, naver_category_ids}' /tmp/cellardoor-page.json
```

For a category page, pass the returned link as-is (including its existing `cp`, if any):
`curl -G --data-urlencode "store=${category_link}" http://localhost:8000/stores/page`.
For sequential pagination with completeness checks, use `scripts/store_preview.py --all-pages`; the consumer
workflow and preservation of JSON/HTML are in [COLLECT.md, Store surveys and artifacts](../../scripts/COLLECT.md#store-surveys-and-artifacts).
The menu IDs identify seller-defined categories. Product records carry the Naver classification under
`category.path_ids` and `category.path`. A null menu product count means the page supplies no explicit product list.
To verify tree coverage, compare the returned IDs and parent-child relationships to the nested
`categoryMenu.storeCategoryTree.subCategories` in the saved HTML (`saved_to/store.html`).

### `/stores/products`

| Param | Type | Default | Notes |
|---|---|---|---|
| `store` | store ref, required | | |
| `list` | choice | `popular` | `popular` (20) or `best` (up to 30 per period) |
| `period` | choice | `daily` | `realtime`, `daily`, `weekly`, `monthly`; used only with `list=best` |

Transport: curl (store record) + box (the list). Cache: 12 h (`STORE_PRODUCTS_CACHE`; store record 24 h).
Output: `{store: {id, uid, name, slug, link}, list, period (null for popular), count, results: [product record]}`.
Product `link`s here always use the smartstore host, also for brand stores (see `server/docs/KNOWN_ISSUES.md`).

```
curl "http://localhost:8000/stores/products?store=bauato&list=best&period=weekly"
```

### `/catalogs/reviews`

| Param | Type | Default | Notes |
|---|---|---|---|
| `catalog` | catalog ref, required | | |

Transport: box. Cache: 12 h (`CATALOG_REVIEWS_CACHE`). Not paginated: a sample of reviews, as Naver serves it.
Output: `{catalog_id, link, count, results: [{id, score, text, created_at, writer, mall_name, product_id,
catalog_product_id, option, attachments}]}`. A catalog with no reviews is a 404.

```
curl "http://localhost:8000/catalogs/reviews?catalog=61626354397"
```

### DataLab window params

Shared by `/keywords/rank`, `/keywords/trend` and `/categories/trend` (`schemas._DatalabWindow`):

| Param | Type | Default | Notes |
|---|---|---|---|
| `start_date` | date | 31 days ago | not before `2017-08-01`; not after `end_date` |
| `end_date` | date | yesterday | today or earlier |
| `period` | choice | `daily` | `daily`, `weekly`, `monthly` |
| `device` | choice | both | `pc`, `mobile` |
| `gender` | choice | both | `male`, `female` |
| `age` | comma list | all | any of `10,20,30,40,50,60` |
| `category` | category ref, required | | must not be `0`; an unknown id is a 404 |

All three echo the window: `category_id, start_date, end_date, period, device, gender, age` (public values;
`device` / `gender` / `age` are null when not set; `age` is a list of strings such as `["20", "30"]`), plus
`category_name`. Transport: curl (DataLab form POSTs). Cache: 24 h (`DATALAB_CACHE`; the
category lookup 7 days).

### `/keywords/rank` (paginated)

Window params + `page` (int, default 1, 1..25 = `MAX_RANK_PAGE`, 20 keywords a page, top 500).
Output: pagination keys + window echo + `{category_name, results: [{rank, keyword}]}`.

```
curl "http://localhost:8000/keywords/rank?category=50000002&page=2"
```

### `/keywords/trend`

Window params + `keyword` (string, required, 1-100 chars).
Output: `{keyword, ...window echo, category_name, series: [{date, value}]}`; `value` is Naver's relative click
index, copied as a float (100 = peak per the `parsers.parse_datalab_series` docstring; not verified here).

```
curl "http://localhost:8000/keywords/trend?keyword=laptop&category=50000003&period=weekly"
```

### `/categories/trend`

Window params only. Four DataLab calls (plus the category lookup, cached 7 days).
Output: `{...window echo, category_name, category_path, series: [{date, value}], device_share, gender_share,
age_share}`; each share is `[{code, label, ratio}]`.

```
curl "http://localhost:8000/categories/trend?category=50000003&device=mobile&age=20,30"
```

### `/categories/list`

| Param | Type | Default | Notes |
|---|---|---|---|
| `category` | category ref | `0` | `0` lists the top-level categories |

Transport: curl (DataLab). Cache: 7 days (`CATEGORIES_CACHE`). Unknown id: 404.
Output: `{id, name, parent_id, level, path, is_leaf, order, count, children: [same keys without children]}`.

```
curl "http://localhost:8000/categories/list?category=50000003"
```

### `/products/specs` (beta: the owner's Chrome)

The product page's 상품정보 list, label -> value: 상품번호, 제조사, 브랜드, 모델명, 원산지 and the seller's category
attributes (for a golf set: 종류, 성별, 사용방향, 총클럽개수, 풀세트구성, 골프백포함여부, ...). None of these
attribute rows are in the store-backend answers `/products/details` reads. Read on the server in the owner's Chrome
through the adapter, like a listing job: naver.com -> 쇼핑 -> search `query` -> click the product's card -> unfold the
list ([EXTENSION.md](EXTENSION.md)). Smartstore products (brand-store 상품정보 rows not verified yet; brand options
verified 2026-11-02).

| Param | Type | Default | Notes |
|---|---|---|---|
| `product` | product ref, required | | see "Reference params" |
| `query` | string, 1-100 chars | the product's name | a search whose first page lists the product's card |

`query` defaults to the product's name. When the card is not on that search page and no query was given, the read
searches once more with the name's first 5 words, within the same adapter turn and still by clicking the card. The
answer's `query` is the search that listed the product. With an explicit `query` there is no second search, and a
missing card answers 404.

Transport: box for the product record (as `/products/details`), then the extension (one page read, ~30-60 s, one
at a time; a running listing job or a held listing tab answers 409). Cache: 24 h per `product` + `query` (`PRODUCT_SPECS_CACHE`).
Output: `{id, name, link, query, category, specs: [{label, value}], is_complete, facts, options, delivery, catalog,
measures, read_at}`. `catalog` (`parsers.parse_page_catalog`, null without the page's product answer): `{id, nsin}`,
the Naver price-comparison catalog the listing is matched to (`search.shopping.naver.com/catalog/<id>`, the card that
groups the sellers of one item; not the `catalog_id` of `/products/details`, the listing's own nvMid), both null
when it is not matched (2026-11-20; scripts' dedupe holds two of our products of one catalog). `delivery` (`parsers.parse_page_delivery`, null without the page's product answer): the fee as the page
charges it (`/products/details` `delivery` fields) plus `is_overseas`, `scope` (`international` / `domestic`),
`customs_tax_type` and `lead_time` `{seller_average_days, product_average_days, today_cutoff ("16:00"),
today_off, arrival_days, arrival_date_text ("11.11.(수)"), arrival_probability, ship_date_text ("11.6.(금)")}` (the
averages from the page's answer, the rest from the purchase box, `pdp.delivery_promise`; null where not shown;
`today_cutoff` falls back to the answer's `thisDayDispatchBasisTime` in Korean time when `todayDelivery` is true,
except on a `today_off` day). `today_off` is true when the box says "오늘출발 휴무" (no dispatch today: a weekend or
after KST midnight; `today_cutoff` is then null and `ship_date_text` gives the next dispatch day), false when it does
not, null when no box was read. `arrival_date_text` also comes from the bare "11.11.(수) 도착" / "내일 11.4.(수) 도착"
line of 네이버 배송 / 내일배송 boxes, with `arrival_probability` null. It can differ from
the store backend's
(2026-11-05: 99,000 KRW per unit from Japan on a set the backend called free).
`is_complete` is false when the list stayed folded.

`options` (`parsers.parse_page_options`): what can be bought, from the product answer the page itself fetched
(`/channels/<uid>/products/<id>`, copied by the adapter; `ext_product._product_answer`); null when the page gave
none. `{has_options, status, is_sold_out, stock_quantity, purchase_limit, option_groups, variants, simple_options,
text_options, supplements}`:

- `purchase_limit`: the most pieces one buyer may order (the smaller of the seller's limits), null when none is stated.
- `option_groups[]`: `{id, name, type}`; `type` COMBINATION (its values form the variants), CUSTOM (a text the
  buyer types, e.g. an engraving) or SIMPLE.
- `variants[]`: every combination the store declared, in its order: `{id, name, options, extra_price,
  stock_quantity, is_available, is_today_dispatch, registered_at}`. `extra_price` is added to the product's price
  (negative: cheaper; 0: the price does not change). `is_available` is false for a sold-out row (stock 0: the page
  shows it as (품절) and it cannot be chosen); sold-out rows are kept. Which rows to collect (free only, or paid
  too) is the consumer's choice: `scripts/naver_variants.py`.
- `text_options[]`: a text the buyer types (a CUSTOM group: a name on a tag, an engraving): `{id, name, label,
  required, placeholder, hint, min_length, max_length, pattern}`. `id` and `name` come from the product answer; the
  rest from the field on the rendered page (`pdp.text_fields`, matched by id): `label` as shown ("네임스티커 성함
  (필수)"), `required` true when the label says (필수) or the input is required, `max_length` the input's maxlength
  (20 on the golf sets seen). Those page keys are null when the page HTML has no such field.
- `simple_options[]`: `{id, group, name, extra_price}`; `supplements[]` as in
  `/products/details` (add-on products, not variants). `facts` as in `/products/details`, with the page rows first:
source `specs:<label>` (브랜드, 제조사 / 제조자, 모델명, 원산지 / 제조국). 404 when the card is not on that search page;
409 / 503 see Errors.

`measures` (`naver_shopping/measures.py`): weight and size candidates, as the seller wrote them; collection only (no
value is chosen, no category average filled in, no OCR), the rows and `facts` unchanged. Sources in order: the
상품정보 rows, the notice, the description text, the page's JSON-LD `Product` (only when its `productID` or `mpn` is
this product's id), the description HTML's label / value pairs (`li > strong + div`, `dt + dd`, table rows, and since
2026-11-17 two-cell `display:flex` rows: `locator.cell` `flex`). A description label line with its value alone on the
next line ("무게" / "9kg", "포장 박스 크기" / "38 x 4.5 x 4 inches") is read as one line labelled by the first.
`{is_set, weights, dimensions, references, review}`:

- `weights[]`: `{value {min, max} (grams), unit, matched, kind (net | packed | component | unknown), scope (unit | set
  | unknown), count (pieces of a multiplier, e.g. 12 in "45g x 12개"; else null), flags, approximate, quote, source
  (specs | notice | description | json_ld | description_table), locator {block, row, cell?}, binding, origin:
  source_stated}`. `flags`: `alternate_unit` (the same weight also written in another unit, merged; `matched` covers
  both), `lb_oz` (lb and oz added up), `multiplied` (value x count: a second candidate after the per-piece one),
  `part_scale` (a set's plain weight row under 1 kg: one part's), `bag_excluded`, `bound_by_count_rank` (see binding).
  Kind and scope are read from the label and the number's own segment (between `/ , ; |` and the neighbouring numbers,
  plus a bracket right after it: "약 1.2kg(포장 포함)" is packed). Units: g, kg (also 키로, kgs, kilos), mg, lb (lbs., 파운드),
  oz (온스; not fl oz); a decimal comma is read ("1,5kg" = 1.5 kg). A tolerance (±50g) is not a candidate. Loads and
  capacities (최대 하중, 사용자 최대 무게, capacity) are not weights, nor a model's body weight (몸무게, a "모델 사이즈 - 185cm/ 80kg"
  line, 2026-11-28; a 모델정보 / "모델 : 180cm" line, or a person's height 140-200 cm right before 35-120 kg: "168cm 50kg,
  55사이즈", "166cm/56kg/마른66size", 2026-11-28 review). In a set (`is_set`: 세트 / set, or a count such as 6아이언,
  12pcs, 3종, 11개 구성 in the name or category) a part's weight is `component`: a part word or club code (드라이버, 캐디백, 1W,
  5i, #7, PW, 7번; not the product's own noun, a bag or headcover word the leaf category names: in a headcover set
  under 헤드커버 the 헤드커버 is the set, 2026-11-28), a part before the line's ':', a club heading line above it in the description ("1. 드라이버 (1W)"), or
  a reference club ("7번 기준"; for any product). A bare 총중량 is a club's total; a set total says 세트 or is in kg / lb. A
  plain weight row (중량, 무게, 제품 무게, Item Weight) in the 상품정보 rows, the notice, a description table or the JSON-LD of a
  set is the product as sold: scope `set` from 1 kg, else `component` + `part_scale` (scope `set` at any weight when
  the leaf names the product's own noun); so is a description bullet
  "- Item Weight : 1.2 Kilograms" (a dash, spaces round the colon, a plain weight label whole; 2026-11-17). A packed
  weight under a club heading ("- Package Weight : 1.45 Kilograms") stays `packed`. A weight unit in a size row is
  read too ("크기: 7번 기준 93cm / 7번 기준 328g", "Package Dimensions: ...; 2.27 kg").
- `dimensions[]`: `{values (mm), axes (width, depth, height, length, thickness, diameter; null when the order is not
  written), unit, matched, kind (packed | component | product | unknown), state (unfolded | folded | null), flags
  (axis_order_unresolved, not_confirmed_packed, two_sides), quote, source, locator, binding, origin}`. Every triple of
  a line is read, each with its own words ("제품 크기 30x20x10cm / 포장 크기 35x25x15cm": product, packed); two sides
  ("30x20cm") give two values; axes may follow the unit (48"L x 11"W x 11"H) or come from the label ("L x W x H",
  "가로x세로x높이"); the unit may be given once as "(단위: cm)". A line with a packed word and a triple with a unit is a size
  line without a size label. In a set a club's length is `component`.
- `binding`: `{scope: product | variants | context, variant_ids}`. One variant or none: `product`. Several: `variants`
  only when the line names option values of exactly one composition (variants that differ only in a colour / design
  group count as one); else `context`. When every option group is a colour / design one and no value holds a number,
  a loft or a set word, a line naming no option is `product` (2026-11-17), except on a set (`is_set`) with a bag
  (풀세트, 캐디백, 가방, bag in the name or category), unless the leaf category names the product's own noun (캐디백,
  골프백, ...) and the name sells no clubs (골프채, 클럽): a stand bag "... 풀세트 투어 여행용" is one bag (2026-11-28 review); a one-item bag or travel cover owns its notice weight (2026-11-28). A value list on one line ("중량: 약11.5kg / 4.7kg") binds each value by the option
  names or club count in its own segment, else heaviest to the most clubs when the variants carry exactly that many
  club counts ("4스틸", "12카본": flag `bound_by_count_rank`).
- `references[]`: a pointer instead of a value ("상세페이지 참조"): `{quote, source, locator, measure (weight | size),
  reason (description_reference | measurement_field_reference)}`.
- `review[]`: lines left for a person, `{quote, source, locator, measure, reason}`: `kind_conflict`, `unit_conflict`,
  `two_compositions`, `value_list` (several values no variant split explains), `other_part` (a value beside the 본품's
  own, e.g. "본체 120g / 충전케이스 50g"), `decimal_comma` ("45,50g"), `ambiguous_unit` (근), `manual_review` (a size range
  with a length unit, or a list of sizes), `unit_missing`.

```
curl "http://localhost:8000/products/specs?product=https://smartstore.naver.com/scarabee/products/13021362937"
```

### `/products/page` (development and analysis: the owner's Chrome)

Params as `/products/specs` (`product`, optional `query`). The product page itself, read the same way (search ->
card photo -> page, 상품정보 unfolded; never a direct open of the product link), never cached: `{id, link, query,
url, title, search_url, html (the rendered DOM, up to 8 M chars), product_answer (the page's own product answer or
null), saved_to (the server's local evidence folder), read_at}`. For developing parsers and checking collected data
against the page (`scripts/product_page.py` saves it); collection uses `/products/specs`. Errors as /products/specs.

## Listing jobs (beta): the full search listing

The whole search.shopping.naver.com listing for a query (~50 products per batch, all batches), read on the server
through the owner's Chrome (extension transport, [EXTENSION.md](EXTENSION.md)); callers see only these routes.
Both prefixes. One job at a time. The order is Naver's 리뷰 많은순 (the owner 2026-11-21, both listing jobs and held
listing tabs): `total` is that sorted listing's size, smaller than the default order's (3724 against 4878 for one
query); no sort button or no sorted first batch ends the read (`stop` / `503 adapter error:`), never the default order
in its place. Since 2026-12-02 (the owner) the caller may ask for the page's own order instead: `sort=default` (no sort
click; the HTML's embedded first batch, then the page's own next batches; `sort` in the job answer `DEFAULT`); the
default `sort=review` is 리뷰 많은순 as before.

| Route | Params | Answer |
|---|---|---|
| `POST /listings` | `query` (1-100 chars, required), `max_batches` (0-200, 0 = all), `sort` (`review` the default, `default`: the page's own order, 2026-12-02) as query params | `202` job; `409 {error, job_id}` another job runs (`job_id` null: a product page or store page read holds the adapter, retry shortly, or a held listing tab: the error names it); `503` the browser extension is not connected; `400` bad params |
| `GET /listings/<job_id>` | - | job: `{id, query, status, max_batches, batches, kept, ads, total, cursor, has_more, stop, started_at, finished_at, sort, default_total, filters}` (2026-11-22: `sort` the order read, `default_total` the default order's size, `filters` the page's own `{categories: [{id, name, path, depth}], attributes: [{id, group, name}], price: [{start, end, weight}], facets}`: the query's adjacent categories and the sellers' attributes, for `scripts/listing_probe.py`); `404` unknown |
| `GET /listings/<job_id>/products` | `page` (1-1000) | rows, 50 a page, the usual pagination shape (works while the job runs: rows so far) |

`status`: `running`; `captcha` (the owner is asked to answer interactive verification in Chrome; waits
`NAVER_CAPTCHA_WAIT_S`, 600 s); `done` (`hasMore=false` or `max_batches` reached); `stopped` (`stop` says why: an
upstream restriction, a refused batch, a stall, an adapter error). Since
2026-11-29 the summary also has `first_batch` `{url, cards, cursor, total}` (the sorted first batch's request path, no
host) and, after a refused batch, `refused` `{url, status, body_len, body_head, at, captures: [{url, status}], batch}`.
`/health` adds `extension: connected | disconnected | off`.

A row: `{product_id, nv_mid, link, name, store {name, slug, link, channel_no, grade, is_brand_store}, pricing
{sale_price,
discounted_price, discount_ratio, currency}, category_id, reviews {count, average_score}, stock_quantity, image,
is_ad, query, batch, seen_at}`. `link` is the canonical store product link `/products/details` takes. Unique by
`product_id`; ads are kept and flagged. `store.channel_no` is the store's number (`channelNo`, null when
the card has none): with `product_id` it names the product across our shops (`<shop>:naver:<channel_no>:<product_id>`).

```
curl -X POST
"http://localhost:8000/listings?query=%EB%82%A8%EC%84%B1%20%EA%B3%A8%ED%94%84%EC%B1%84%20%ED%92%80%EC%84%B8%ED%8A%B8&max_batches=3"
curl "http://localhost:8000/listings/<job_id>"
curl "http://localhost:8000/listings/<job_id>/products?page=1"
```

Client: `scripts/naver_api_client.py` `NaverApiClient.listing(query)` starts, polls and returns every row.

### Held listing tabs (beta): `/listing-tabs`

One search.shopping listing tab kept open on the server between calls (`ext_listing_tab.py`, the owner 2026-11-14),
handed out one batch per call; a product of the current batch is read by a click on its card in that tab, with no
search ([EXTENSION.md](EXTENSION.md#held-listing-tab-listing-tabs)). For `scripts/job.py scroll`. Both prefixes. One
session at a time: it holds the adapter from open to close, so `POST /listings` and `/products/specs` answer 409
meanwhile, naming it. Stateful, never cached.

| Route | Params | Answer |
|---|---|---|
| `POST /listing-tabs` | `query` (1-100 chars, required), `sort` (`review` the default, `default`, 2026-12-02) as query params | `200` ListingTab, batch 1 (a previous session is closed first); `409` the adapter is busy (a listing job or a read); `503` not connected / `wall:` / `adapter error:`; `400` bad params |
| `POST /listing-tabs/<id>/next` | - | `200` ListingTab, the next batch (one already loaded, else a scroll for it); after the last batch `has_more` false and `results` `[]`, no scroll; `409` another call of the tab runs; `410`; `503` `wall:` (a stall, a refused batch, an access restriction: the session is closed; a refused batch reads `batch <n> refused: HTTP <status> (first batch <cards> cards)` since 2026-11-29, its answer kept in `refused.json` of the tab's folder) |
| `GET /listing-tabs/<id>/specs` | `product` (product ref, required: a row of a batch) | `200` the `/products/specs` answer, `query` the tab's; `404` no card in the tab (`... has no card in the listing tab ...`) or its card opened another product (`card_opened_other`) or nothing (`card_opened_nothing`) or Naver's error page: the session lives (a card that opened another product in the listing tab itself ends it: the next call is `410`); `409`; `410`; `502` the product's store page login-gated and its page carried no store record (2026-11-24: on such a gate the card is clicked first and the product's details read after the page, from the store record it carries; the tab kept); `503` `wall: captcha ...` (the tab kept), `wall: ...` (an access restriction: the tab closed), `naver error page:`, `adapter error:` |
| `DELETE /listing-tabs/<id>` | - | `200 {id, closed: true}`; idempotent (an unknown id too); waits for a running call of the tab |

`<id>` is `YYYYMMDD-HHMMSS-xxxx` (else `400`). ListingTab: `{id, query, batch, has_more, total, results: [row]}`;
`total` is the first batch's (the 리뷰 많은순 listing's size, 2026-11-21; 2026-11-14: `/products/count` does not predict it), repeated in
every answer; rows have the listing jobs' row shape (above), unique within a batch only: a repeat across batches is
the caller's to drop. Read a batch's products right after `next` brought it: older cards leave the page (a virtualized
list; how a card is clicked, steadied and checked: [EXTENSION.md](EXTENSION.md#held-listing-tab-listing-tabs)). A
click that opened nothing is not repeated (`404 card_opened_nothing`).
A card that opened in the listing tab itself is answered `200` and the session ends (the next call is `410`).
No idle timer: a session its caller left open holds the adapter until the next open, a DELETE or a server restart.

```
curl -X POST "http://localhost:8000/listing-tabs?query=%EB%82%A8%EC%84%B1%20%EA%B3%A8%ED%94%84%EC%B1%84%20%ED%92%80%EC%84%B8%ED%8A%B8"
curl -X POST "http://localhost:8000/listing-tabs/<id>/next"
curl "http://localhost:8000/listing-tabs/<id>/specs?product=https://smartstore.naver.com/scarabee/products/13021362937"
curl -X DELETE "http://localhost:8000/listing-tabs/<id>"
```

Client: `NaverApiClient.listing_tab_open / listing_tab_next / listing_tab_specs / listing_tab_close`; types
`ListingTab`, `ListingTabClosed` (`scripts/naver_types.py`).

### Held seller-category tabs (beta): `/category-tabs`

One seller category kept open on the server between calls (`ext_category_tab.py`, the owner 2026-12-06): opened from
its own row of the taxonomy tab (`NAVER_CATEGORY_SHEET_URL`; a category without a row of its own is refused, 503),
turned page by page with its page buttons, and a product of the page held read by a click on its card, never by
opening its link. A category card opens the product in the category tab itself: after the read the tab goes back
(extension 0.4.9 `back`) and, when it came back to another page, the page buttons are clicked again. For shops
sourced from seller categories (Choux Candles). One session at a time, holding the adapter as a listing tab does
(409 naming it meanwhile); 410 when the session is gone (closed, replaced, its tab closed or no longer the category,
a login gate); walls end it (503 `wall:`).

| Route | Params | Answer |
|---|---|---|
| `POST /category-tabs` | `store` (a category link, `cp=N` opens page N) | `200` CategoryTab: `{id, link, page, opened_via, products, pagination}` as `/stores/page`; `400` not a category link; `409`; `503` |
| `POST /category-tabs/<id>/page` | `page` (1-1000) | `200` CategoryTab of that page; `409`; `410`; `503` |
| `GET /category-tabs/<id>/specs` | `product` (a product of the page held) | `200` the `/products/specs` answer (`query` null); `404` no card on the page held, or the card opened another product (the session lives); `409`; `410`; `502` the store login-gated, as the listing tab |
| `DELETE /category-tabs/<id>` | - | `200 {id, closed: true}`; idempotent |

Client: `NaverApiClient.category_tab_open / category_tab_page / category_tab_specs / category_tab_close`; type
`CategoryTab` (`scripts/naver_types.py`).

### `GET /captcha`: the captcha the adapter waits on

`{status, at, ...}` (`ext_listing.captcha_state`): `none` until the first interactive verification; `waiting` with
`step` (naver, shopping-home, search, product), `attempt` (2+ after a wrong answer), `question` (the challenge text or
null), `screenshot` (a local path on the server's machine), `url`, `wait_s`; then `solved`, `timed_out` or `blocked`
with `step`, `attempt`, `after_s`. A listing or product read only waits (`NAVER_CAPTCHA_WAIT_S`, 600 s) and goes on
when the page shows no challenge; reporting is separate: `scripts/captcha_watch.py` reads this and prints one line
per event. The owner answers in Chrome.

## Search card links

A card's `link` (`parsers.parse_search_card`) is one of three shapes:

| Card | `link` | Use with |
|---|---|---|
| Naver store product (`type: product`) | `https://smartstore.naver.com/main/products/<id>` (slug-less) | `/products/details`, `/products/reviews` |
| Catalog (`type: catalog`) | `https://search.shopping.naver.com/catalog/<id>` | `/catalogs/reviews` (or pass `catalog_id`) |
| External mall product or ad | the mall's own URL or a click-bridge URL (11st, lotteon, coupang, ...) | nothing; `/products/*` rejects it with 400 |

- `/products/details` accepts only smartstore / brand links or a bare number (`refs.resolve_product`). A catalog
  link sent as `product` is a 400.
- A slug-less link carries no store. The server then reads the product name, searches it, and takes the store of the
  card with the same `product_id`. This costs extra calls and fails with 404 when the product is not in the search
  index. Since 2026-11-02 the name comes from `validation-products`, which answers 419, so this path always answers
  404 for now. When the card's `store.link` is a smartstore / brand store link, building
  `<store.link>/products/<product_id>` and sending that skips the lookup.
- `store.link` may also be an external mall URL; only smartstore / brand store links are valid for `/stores/*`.

## History

### Reviews through the product page (researched 2026-11-01)

Why not through the product page (researched 2026-11-01 on the Honma D1 set): the review window opens from the
"N건 리뷰" link, takes the 최신순 / 포토/동영상 radios, and loads 20 more reviews only on wheel input (~5 wheels and
~4 s a page) after the whole search -> card -> page walk in the owner's Chrome; its answers are this same
`query-pages` JSON, and copying them would need an adapter change. The rendered rows carry only thumbnails and no
product ids. The backend answers the same filter directly (`reviewContentClassTypes`), so the page adds nothing for
reviews.
