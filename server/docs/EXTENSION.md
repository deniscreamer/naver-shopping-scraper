# Extension transport (beta): the search.shopping listing through the owner's Chrome

Status: **beta** (2026-11-01). This file is the adapter: how it works, how to run and install it, and how it handles
upstream responses, interactive verification and tabs. The HTTP contract of its routes (params, answers, status codes,
client policy) is [ENDPOINTS.md](ENDPOINTS.md) and is not repeated here. Rules:
[DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md) R-EXT-*, decision log 2026-11-01.

The adapter supports the owner's product-catalog workflow in an owner-controlled Chrome session. Naver pages initiate
their own requests; the adapter operates visible UI controls and reads the resulting responses. Page request state
stays in the browser. Collection is sequential and paced, interactive verification belongs to the owner, and an access
restriction ends the affected session.

Four jobs:

| Job | Route ([ENDPOINTS.md](ENDPOINTS.md)) | Module | Here |
|---|---|---|---|
| the full search.shopping.naver.com listing for a query | listing jobs, `POST /listings` ([contract](ENDPOINTS.md#listing-jobs-beta-the-full-search-listing)); also by hand | `server/listing_jobs.py`, `server/ext_listing.py` | [How it works](#how-it-works) |
| a product page's 상품정보 rows and options | `GET /products/specs`, `GET /products/page` | `server/ext_product.py` | [Product page specs](#product-page-specs-productsspecs) |
| since 2026-12-04: a store's own page (categories, products, HTML) | `GET /stores/page`, `GET /stores/categories?live=true` | `server/ext_store.py` | [Store page](#store-page-storespage) |
| since 2026-11-14: a listing tab held open between calls, its products read by a click on their cards | `/listing-tabs` ([contract](ENDPOINTS.md#held-listing-tabs-beta-listing-tabs)) | `server/ext_listing_tab.py` | [Held listing tab](#held-listing-tab-listing-tabs) |

## How to use

1. Install the adapter once and reload it after any change in `extension/`:
   [extension/README.md](../../extension/README.md) (its ops table is there too).
2. Open Chrome with the adapter loaded; start `server/run.py` (it starts the bridge); check
   `curl -s localhost:8000/health` says `"extension": "connected"`. `disconnected`: Chrome is closed or the adapter
   is not loaded (it finds a started server within ~30 s); `off`: the bridge did not start (usually port 8765 taken, e.g. by `server/ext_listing.py`
   run by hand, or `websockets` missing; the server log says `listing-jobs: extension bridge not started: ...`).
3. Call the route (scripts use `NaverApiClient`, never the bridge: R-EXT-6). On an answer:
   - 409: the adapter is busy (one user at a time, below); retry when the holder is done, or free a left-over held
     tab with `curl -X DELETE localhost:8000/listing-tabs/<id>`.
   - 410: the held listing tab is gone; open a new one.
   - 503 `wall: ...`: stop (an access restriction, a refused batch, a login gate twice (a store page: once), or interactive verification
     not answered). Never retry in a loop: further requests can extend the restriction for the owner's network. 503
     `naver error page:` (K-21) or `adapter error:` may be retried after a pause. The full client policy:
     [ENDPOINTS.md "Errors"](ENDPOINTS.md#errors-routescall).
   - interactive verification (captcha): the run waits; the owner answers it in that Chrome window (see
     [Effects and limits](#effects-and-limits)). Watch it with `GET /captcha` or `scripts/captcha_watch.py`.

### Run

Through the API (what scripts use): start `server/run.py`, check `/health` says `"extension": "connected"`, then
`POST /listings` (or `NaverApiClient.listing(query)`); output under `server/output/listings/<job_id>/`.

By hand (API server stopped):

```
.venv/bin/python server/ext_listing.py "남성 골프채 풀세트" --max-batches 3    # a short check
.venv/bin/python server/ext_listing.py "남성 골프채 풀세트" --out golf-mens   # the whole listing
```

Output: `server/output/ext-listing/<run>/listing.jsonl` + `summary.json` (gitignored; the summary is written on
every exit). Exit code 0 done or `--max-batches` reached; 1 stalled, layout changed (no search box / no sort button / no sorted first batch)
or an adapter error; 2 the extension did not connect; 3 an upstream stop (verification not answered, login gate,
access-restriction page or refused batch). Install / reload the adapter: [extension/README.md](../../extension/README.md).

## How it works

```
scripts/ ──HTTP──► run.py: /listings ──► listing_jobs.py ──► ext_listing.walk ──► ext_bridge.py ──ws://127.0.0.1:8765──► extension/
                                          (one job, thread)   (all decisions)     (call(op, args))                       (owner's Chrome)
```

`run.py` starts the bridge at startup; the adapter connects to it and stays connected. `ext_listing.py` run by hand
starts its own bridge on the same port, so stop the API server first (or the port is taken).

The page itself makes every listing call with its own request context. The adapter does not construct listing calls
or export page request state (why: [Why an adapter at all](#why-an-adapter-at-all)).

1. **Entry through the visible UI.** `www.naver.com` -> mouse click on 쇼핑 (opens a new tab) -> click the shopping
   search box, type the query key by key, Enter -> the site routes to `search.shopping.naver.com/ns/search`. Clicks
   and keys are Chrome debugger input events (Chrome shows its "is debugging" bar).
2. **Sorted by 리뷰 많은순, the first batch the page's own answer** (the owner 2026-11-21: the best cards come
   first; `ext_listing.SORT`, `sort_listing`). The answers the page fetched while loading are dropped, then a mouse
   click on `button[aria-labelledby="sort_REVIEW"]`: the same tab routes client-side to `...&sort=REVIEW` and the
   page fetches `paged-composite-cards?cursor=1&...&sort=RECOMMEND_REVIEW` (copied as in step 3): that answer is the
   first batch (`{hasMore, cursor, total, data}`, ~48 cards; total 3724 against 4878 unsorted for one query, probed
   2026-11-21). No sorted answer in `SORT_WAIT_S` (20 s), no button or a refused answer: no listing (an `adapter
   error:` / `wall:`), never the unsorted one. The HTML's embedded first batch (Next.js `self.__next_f.push` chunks,
   the object after `"initPagedCompositeCards":`, `composite.first_batch`) is the unsorted one and is no longer read.
3. **Next batches by the page.** Wheel scrolls (debugger input) bring the list end into view; the page prepares its
   request context and fetches the next batch; `extension/capture_main.js` copies the answer body (page world wrapper
   around `fetch` / XHR for `/ns/v1/`), the adapter hands it over with `captures`. ~2-4 s per batch of 50; `cursor` grows
   by ~38 per batch. Until `hasMore=false`. Before each next batch the walk rests (`ext_listing.BATCH_REST_S`,
   3-7 s; every `REST_EVERY` = 10 batches `LONG_REST_S`, 20-40 s; the owner, 2026-11-12): a deep read is spread
   out, ~8 min per 50 batches more.
4. **Rows.** `composite.listing_row`: the canonical store link `https://{smartstore|brand}.naver.com/<slug>/products/<id>`
   (store from `mallUrl`'s `inflow/outlink?url=`, or a direct store link; cards without one are skipped), name, store, prices, category, reviews, stock, image,
   `is_ad` (`cardType == "AD"`). Deduplicated by `channelProductId` (ads repeat).

Tried and dropped (2026-11-01): our own in-page `fetch` per cursor (418: page-generated request context required);
a JS `scrollTo` to the end (the page rendered its cards but fetched nothing; debugger wheel input did trigger the
page's next request).

## Product page specs (`/products/specs`)

The second way to get product details ([ENDPOINTS.md](ENDPOINTS.md#product-details-two-ways)): richer than the
store backend and open to more fields later, since the whole rendered page is in hand, but each read walks the
full flow in the owner's Chrome.

The seller's attribute rows of a smartstore product (종류, 성별, 총클럽개수, 원산지 ...) are only on its product page
(decision log 2026-11-01). The adapter cannot open a product page directly (Naver redirects that to the login
page), so a read follows the visible UI flow: naver.com -> the shopping home (쇼핑) -> a search -> click the product's
card -> the product opens in a new tab -> unfold the list. `ext_product.read_page`, all in Python over the
existing ops:

1. The search tab (2026-11-07, the owner: one product per iteration of a job): the tab of the previous read is kept and
   searched again by its own box (`ext_listing.search_again`: click `input[class*="_searchInput_search_text"]`,
   click the visible clear button `button[class*="_searchInput_button_clear"]` (typing without it inserts at the
   caret), type, Enter), so the next read skips naver.com; only when there is no such tab (first read, gone, another
   page) `open_search(query)` as for a listing: naver.com -> 쇼핑 -> the search. Two ways in: a known product searches its
   full Korean name (the default `query`); a product from a listing uses that listing's search as `query` (its card
   is on the first search page only for the first rows; deeper ones fall back to the name). A category entry is not
   built: a category page needs a signed-in Naver account (probed 2026-11-14, every level of the 카테고리 menu lands
   on nid.naver.com); a listing is a search, the category is the screen's.
2. The card: `a[href*="/products/<id>?"]` on the search page (cards link to
   `smartstore.naver.com/main/products/<id>?nl-query=...`); none -> 404. The card's photo is clicked
   (`img[class*="productCardThumbnail_image"]` in the `product_card` element whose child is that link; the link
   itself when there is no photo): the store's name link lies mid-card and opened the store, then the login page
   (2026-11-05, `ext_product._card`). The click opens the product in a new tab;
   walls are checked as on the listing (`ext_listing.check`). A direct open of the product URL goes to the login
   page instead (2026-11-01), so it is never used.
3. Up to 8 reads, 2 s apart, until the 상품정보 list is rendered; then `button[data-shp-area="pdinfo.more"]`
   ("상품정보 펼쳐보기") is clicked when present (9 rows -> 15 on the PING set) and the page is read again.
4. The HTML (saved to `server/output/ext-product/<run>/product.html`, gitignored) goes to `naver_shopping/pdp.py`:
   rows found by the heading text 상품정보 and the `<li><div>label</div><div>value</div>` shape, not by the hashed
   class names. `parsers.product_facts` merges them with the box record (brand, manufacturer, model, origin, each with
   its source). Every tab the adapter drives but the search tab is closed (the product tab), so Chrome is back on the
   search tab; the server log says `tabs left: 1 (search tab kept)`.
   A **login gate** (nid.naver.com) on the way is not waited for (the owner 2026-11-07: there is no account, and the
   naver.com path resets the session): `ext_listing.check` raises `LoginGate`; `open_search` closes its tabs and
   takes the path again (twice), a product read closes every tab and reads once more from naver.com; a second gate
   is a wall (503 `wall:`). Nothing is ever typed on the login page. A captcha still waits for the owner.
5. **Options from the page's own answer** (2026-11-02). While the page loads, it fetches its product
   (`/i/v2/channels/<uid>/products/<id>` on smartstore, `/n/v2/.../products/<id>?withWindow=false` on brand) with
   page-generated request context (`x-client-rtk`); `capture_main.js` copies the answer (filter `/channels/` + `/products/`),
   `ext_product._product_answer` takes the 200 one for this id (up to 5 reads, 2 s apart: a page that got 419 reloads
   itself first) and `parsers.parse_page_options` turns it into `options` (variants with extra price, stock and
   `is_available`, text / simple options, add-ons). The answer is saved as `product.json` next to `product.html`.
     The adapter neither sends that call itself nor exports its request context: the box's own
    `validation-products` call answers 419 since that day. The page's server-rendered state has no options
    (`optionUsable` false, stock 0), so the answer is the only source.

One adapter user at a time: `listing_jobs.with_adapter` holds the same lock a listing job holds, so a read during a
listing answers 409 and a listing during a read 409. ~30-60 s a read; cached 24 h.

## Store page (`/stores/page`)

For `/stores/page` and `/stores/categories?live=true`, adapter 0.4.7 opens the owner's
[Google Sheet](https://docs.google.com/spreadsheets/d/1V2XD-SPDEQg9y7cacwL2nFRPF7wFDtn5V0yaOOsSM58/edit?gid=0)
in its read-only `htmlview?gid=0` representation. The generic `links` operation reads visible anchors, including
same-origin frames. Python matches the Naver host and slug against the requested store, then `follow_link` clicks
the actual sheet anchor in the top tab. No membership: 404, without opening Naver. No readable list: 503, without
falling back to direct navigation. Google redirect parameters come from the live anchor, never hard-coded.
If a redirect notice appears, its matching destination anchor is clicked once. A different requested category/home
page is reached through its matching store-page link; missing link: 404. The sheet is never edited.

Each read owns one tab and closes it on success or error. Store state is read up to 8 times, 2 s apart. The HTML
is saved under `server/output/ext-store/<run>/store.html`. Existing Naver wall/verification handling applies.
`NAVER_STORE_SHEET_URL` selects the Sheet (ordinary edit link or HTML-view link, including `gid`);
unset/empty uses the original list above. The server validates and converts it to the HTML view.
Reload once after upgrading to 0.4.7. The generic content script matches Google Sheets HTML views,
Google redirect notices and existing Naver hosts; it reads/clicks only on commands in tabs the adapter owns.
Changing the Sheet later needs an env edit and server restart, not an extension edit/reload.
The live category cache includes the normalized Sheet URL, so results from another list are not reused.
A category link is first looked up in the taxonomy tab (`NAVER_CATEGORY_SHEET_URL`, default the owner's
«Таксономия v2» tab): its row's own listing link is clicked in the tab, read and the tab closed; with no row there
the taxonomy tab is closed and the store list + store-page menu route is used. The answer's `opened_via` says which.

## Held listing tab (`/listing-tabs`)

The way `scripts/job.py scroll` reads products (the owner, 2026-11-14; [ENDPOINTS.md](ENDPOINTS.md#held-listing-tabs-beta-listing-tabs)):
one listing tab, opened as for a listing job (`open_search`, then `sort_listing`: 리뷰 많은순), kept open between HTTP
calls and walked one batch per `next` (`rest`, then wheel scrolls, as `walk`); a product of the current batch is read
by a click on its card in that tab (`ext_product._read_card`, the same read as step 2-5 above without the search) and
its tab closed, so Chrome is back on the listing. Probed 2026-11-14 (module docstring): every click opened a new tab,
scrolls after clicks and after 22 min idle brought the next batch, the current batch's cards are always in the DOM
while older ones leave it (a virtualized list: a product is read right after its batch came, never later), and the
last batch carries `hasMore=false` (no scroll after it). Before a click (`steady=True`) the card is wheeled to the
middle of the viewport with the generic `scroll` op and its rect read with `query` until two reads 400 ms apart agree;
the opened URL must be `/products/<id>`, else that tab is closed and the card clicked once more; still another
product -> 404 `card_opened_other` (a plain click opened another product 2 times in 16 while the page inserted a
batch; this one 0 in 30). A click that opened nothing is not repeated (the listing tab may be navigating in place):
404 `card_opened_nothing`, the session lives. No extension change.

- **One session**, `ext_listing_tab._session`. It holds the adapter lock (`listing_jobs._adapter`) from open to
  close: a listing job or a `/products/specs` read meanwhile answers 409, the text naming the tab and its DELETE
  (`listing_jobs.holder`, `who()`). A new open closes the previous session first (its caller is gone, or it is the
  same job opening again), every adapter tab with it.
- **The session lock** (`ext_listing_tab._lock`): `next` and `specs` never wait for it (409), open and close do, so a
  call left running on the server after a client's Ctrl+C (a captcha wait is up to 600 s) cannot close the next
  session's tabs or free the adapter twice.
- **410 is the one "session gone" signal** (`ext_listing_tab.TabGone`; its causes: [ENDPOINTS.md "Errors"](ENDPOINTS.md#errors-routescall)):
  the caller opens a new tab from the top and skips what it has done. A card that opened in the listing tab itself
   loses the tab's position: its product is still answered, the session ends. Upstream stops follow the listing rules:
   an access restriction, a refused batch or a stall ends the session (503 `wall:`); verification not
   answered on a product page closes only that page's tab (`wall: captcha ...`, the session lives).
- **No idle timer**: a session whose caller died without DELETE holds the adapter until the next open, a DELETE
  (`curl -X DELETE localhost:8000/listing-tabs/<id>`) or a server restart. `job.py` closes it in a `finally`, SIGTERM
  included.

## Effects and limits

- **Owner-controlled session**: the adapter uses the owner's IP, cookies and account. Rapid batches can temporarily
  restrict Shopping access for that network, including the owner's personal browsing. Keep one listing at a time,
  sequential, at page speed.
- **Interactive verification (captcha)**: the adapter saves a screenshot, the page and the question
  (`ext_listing.captcha_question`), puts the cursor in the answer field, reports it through `server/notify.py`
  (`NAVER_NOTIFY_WEBHOOK`, else a macOS notification; the `ext-listing: CAPTCHA ... question: ...` log line is what an
  agent watching the run relays to the owner's chat) and waits `NAVER_CAPTCHA_WAIT_S` (600 s) while the owner answers
  it in that Chrome window, at the Mac or from a phone through a remote-desktop app. A new challenge after a wrong
  answer is reported again; when the page shows no challenge the run goes on, else it stops. The code never enters an
  answer. The waiting state is served as `GET /captcha`
  ([ENDPOINTS.md](ENDPOINTS.md#get-captcha-the-captcha-the-adapter-waits-on)).
  **Access-restriction page / refused batch**: stop, never retried. A refused batch's URL (without request context),
  status and body head and the first batch's URL and card count are logged (`refused_detail`; since 2026-11-29: a
  50-card first batch is refused its batch 2 since 2026-11-28, DEVELOPMENT_RULES.md decision 2026-11-29).
- Chrome must be open with the adapter loaded; the run drives its own tabs only.
- Coverage: `total` is the site's count for the query (4385 for 남성 골프채 풀세트, vs ~30k in the ns-portal widget:
  different search). No category filter yet.
- The adapter keeps the list of tabs it drives in its service-worker memory: if Chrome restarts the worker mid-run
  (extension reload, Chrome update), the run stops with an adapter error; start it again.
  A held listing tab is then not in the adapter's list any more (`owned` in `background.js`): the session answers
  410 and the next open cannot close that tab, so it stays open in Chrome; the owner closes it.
- Fragile points: the 쇼핑 shortcut selector, the search box selector, the RSC key name, the card fields.
  The offline tests pin the parsers to trimmed real captures.

## Files

| File | Role |
|---|---|
| `extension/` | MV3 adapter: `background.js` (ops), `capture_main.js` + `relay.js` (answer copy) |
| `server/ext_bridge.py` | WebSocket bridge, 127.0.0.1, extension origins only |
| `server/ext_listing.py` | the listing walk (path, walls, scroll loop, output); also a CLI |
| `server/listing_jobs.py` | HTTP jobs: one at a time, a thread per job, status + rows for `/listings`; the adapter lock |
| `server/ext_product.py` | `/products/specs`: the product page read (search, card click, unfold) and its answer |
| `server/ext_store.py` | `/stores/page`, `/stores/categories?live=true`: the store's own page |
| `server/ext_listing_tab.py` | `/listing-tabs`: the held listing tab session (open, next batch, a product by its card, close) |
| `server/naver_shopping/pdp.py` | pure parsers: the 상품정보 rows, the description text walk |
| `server/naver_shopping/composite.py` | pure parsers (first batch, answers, rows) |
| `server/notify.py` | captcha / stop notifications (webhook or macOS) |
| tests | `test_ext_bridge.py`, `test_listing_jobs.py`, `test_ext_product.py`, `test_ext_store.py`, `test_ext_listing_tab.py`, `naver_shopping/test_composite.py`, `naver_shopping/test_pdp.py` (offline) |

## Why an adapter at all

The search.shopping listing is page-dependent: every batch request is initiated by the loaded Naver page with
one-time, page-generated request context. A request constructed outside that page flow is not a supported transport.

Dated observations from the owner's HAR and probes on 2026-11-01:

- Our own in-page `fetch` without the page-generated context returned HTTP 418 and the page
  "쇼핑 서비스 접속이 일시적으로 제한되었습니다" ("shopping access temporarily restricted").
- The visible UI flow in the owner's everyday Chrome returned listing batches successfully. Interactive verification
  can still appear and is handled only by the owner.

Accordingly, the listing is read in the owner's own Chrome and **the page itself makes every listing call**. The
adapter operates the visible UI and reads the resulting responses. It does not construct listing requests or export
page request state for use elsewhere.
