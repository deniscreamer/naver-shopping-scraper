# Architecture

How the server works. This file explains; it does not set rules. The binding
rules are in [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md) and are linked here
by ID. Defects and contradictions are in [KNOWN_ISSUES.md](KNOWN_ISSUES.md).
The HTTP contract is in [ENDPOINTS.md](ENDPOINTS.md).

Citations name symbols (`module.function`, `module.CONSTANT`). A `~N` is a
line hint only and may drift. Dated upstream evidence lives in the code's
docstrings and comments; this file points at them and does not copy them.

## How to use

Read the one section your question needs.

| Question | Section |
|---|---|
| which module does what; where a request goes | [1 Module map](#1-module-map), [2 Layers](#2-layers), [3 Request flow](#3-request-flow-end-to-end) |
| a block, a 502, a retry that did or did not happen | [5 Transports](#5-the-two-transports), [6 Box mechanics](#6-box-mechanics-step-by-step), [7 Retry topology](#7-retry-topology); then [KNOWN_ISSUES.md](KNOWN_ISSUES.md) |
| threads, slots, locks; why calls wait for each other | [4 Threading model](#4-threading-model) |
| why a second call was cheap or stale | [8 Cache](#8-cache) |
| a proxy, language or timezone; an env var | [9 Egress and locale](#9-default-egress-and-locale-with-and-without-a-proxy), [10 Config and environment](#10-config-and-environment) |
| an import error, a test that cannot find a module | [11 Import model](#11-import-model) |
| the owner's Chrome (listings, product pages, held listing tabs) | [12 Extension transport](#12-extension-transport-beta), then [EXTENSION.md](EXTENSION.md) |
| what Naver does on one surface (search, store, product page, options, reviews, images, DataLab, walls) | [13 Naver specifics](#13-naver-specifics), by surface |
| where a new upstream fact goes | [13 Naver specifics](#13-naver-specifics) (one line under its surface, R-NAVER-4) |

## 1. Module map

All paths are relative to `server/`, which is the import root (section 11).

| Module | Role |
|---|---|
| `run.py` | Entry point. cheroot WSGI server on `config.HOST:config.PORT` (default `127.0.0.1:8000`), 16 threads, serving bottle's default app. |
| `main.py` | In-process demo: calls `naver_shopping.api` directly and writes `output/*.json` relative to the CWD. |
| `routes.py` | Mounts the 16 endpoints (`routes.ENDPOINTS`) at `/path` and `/naver-shopping/path`, plus the listing job and held listing tab routes (`routes.LISTING_PATHS`, both prefixes) and unprefixed `/` and `/health` (with the extension status). `routes.call` validates, runs, maps errors to HTTP. `routes.paginate` flattens pagination. |
| `schema_fields.py` | marshmallow base schema (`unknown=RAISE`), `load_query`, field types (`RefField`, `Flag`, page fields). |
| `scraper_errors.py` | Base taxonomy: `UpstreamError`, `Blocked(UpstreamError)`, `BadRequest`, `NotFound`. |
| `cache.py` | In-process TTL cache, `cached_call`. |
| `config.py` | `PORT`, `HOST`, retry constants, box constants, proxy getters, `exit_geo`. |
| `egress.py` | Accept-Language table and egress profile (`accept_language`, `exit_profile`, `TIMEZONE`). No network. |
| `hostenv.py` | Container / OS detection (`IS_DOCKER`, `IS_IN_KUBERNETES`, `get_os`). |
| `browser_client.py` | The browser box: one kept Chrome per proxy, warm-up, in-page fetch, refusal detection, `ExitPool`. |
| `patchright_driver.py` | `PatchrightDriver`: Chrome launch, owner thread, `nav`, `get`, `request`, `close`. Inherited multi-site driver; Naver uses a small part of it. |
| `url_blocking.py` | `compile_block_re`: the one abort-only route regex. |
| `naver_shopping/schemas.py` | One schema per endpoint, public-to-upstream enum maps, page limits. |
| `naver_shopping/refs.py` | Input resolvers (`resolve_product`, `resolve_store`, ...) and link builders/splitters. |
| `naver_shopping/api.py` | Endpoint functions: cache wrappers, shared bundles, request orchestration. |
| `naver_shopping/fetch.py` | The only module that talks to Naver: curl surfaces, box calls, error classification. |
| `naver_shopping/parsers.py` | Pure functions: raw JSON / HTML to output dicts. |
| `naver_shopping/review_select.py` | Pure: which reviews `/products/reviews/selected` keeps (tiers, caps). |
| `naver_shopping/saved_pages.py` | Local files only: the store pages the owner saved, read by `/stores/categories`. |
| `naver_shopping/cache_config.py` | One TTL per cached namespace, each with its reason. |
| `test_import_smoke.py`, `naver_shopping/test_*.py` | Offline tests (all pass: `scripts/check.sh`). Fixtures in `naver_shopping/fixtures/`. |

## 2. Layers

```
 HTTP client
     |
     v
 run.py  cheroot (16 threads) + bottle default app
     |
     v
 routes.call ----------------- schema_fields.load_query + naver_shopping/schemas.py
     |                          (refs.resolve_* turn links/ids into canonical links)
     v
 naver_shopping/api.py ------- cache.cached_call (TTLs: cache_config.py)
     |
     v
 naver_shopping/fetch.py
     |                                   |
     | curl surfaces                     | box surfaces (brand.naver.com/n/*)
     v                                   v
 curl_cffi Session                   browser_client.ExitPool.fetch_any
 (impersonate="chrome",              -> browser_client.fetch (per-proxy lock)
  one per thread)                    -> PatchrightDriver (owner thread)
     |                               -> real Chrome, in-page fetch()
     v                                   v
 ns-portal search, /<slug>/best,     Naver store backend
 brand PDP HTML, DataLab
     |                                   |
     +-------------> raw text/JSON <-----+
                          |
                          v
               naver_shopping/parsers.py (pure)
```

Layer order and who may talk to Naver: R-ARCH-1. Transport per surface:
R-NAVER-1, R-NAVER-2.

## 3. Request flow, end to end

### 3.1 Curl endpoint: `GET /products/search?query=...`

1. bottle dispatches to the handler made by `routes.mount`, which calls
   `routes.call("products/search", schemas.ProductsSearchSchema, api.products_search)`.
2. `routes.query_dict` reads the query with `getunicode` (Korean keywords);
   `schema_fields.load_query` validates it. A validation error returns 400
   here.
3. `api.products_search(**data)` -> `cache.cached_call("naver_shopping.search", data, api._search, SEARCH_CACHE)`.
   A hit returns a deep copy.
4. On a miss, `api._search` builds filters (`api._filters`: price bounds,
   category prefix = two-digit tree depth from DataLab via `api._category_filter`, boolean flags) and calls
`fetch.fetch_search`.
5. `fetch._portal_json` runs `once()` under `fetch._retrying`:
   - `fetch._session()` returns this thread's curl_cffi session, creating it
     on first use (proxy, Accept-Language, widget ids, a locally generated NNB-format cookie);
   - GET `ns-portal.shopping.naver.com/api/v3/shopping-paged-slot` with
     `fetch._widget_headers("mobile")` and `fetch.search_params`;
   - `fetch._classify` maps the status; a body without `data` is raised as
     `NaverUpstreamError` (retried on a fresh session).
6. `parsers.parse_search_slots` turns the slot pages into cards.
7. `fetch.fetch_search_count` makes a second ns-portal call (`/count`) with
   its own retry budget.
8. The result is cached and returned; `routes.call` serialises it. This
   endpoint is not paginated.

### 3.2 Box endpoint: `GET /products/details?product=https://smartstore.naver.com/<slug>/products/<id>`

1. `routes.call` validates with `schemas.ProductSchema`; `refs.resolve_product`
   returns the canonical product link.
2. `api.product_details` -> `api._record(product)` ->
   `cached_call("naver_shopping.product", ..., api._product_record, PRODUCT_CACHE)`.
3. `api._product_record`:
   - `refs.split_product_link` gives id, slug, host;
   - smartstore with a slug: `api._store(store_link(slug))` -> cached
     `naver_shopping.store` bundle -> `api._store_record` -> curl
     `fetch.fetch_store_page` (`/<slug>/best`) -> `parsers.parse_store_page`
     (channelUid, merchant id). If the first host gives `NaverNotFound` (a 404,
     or the brand host's "not operating" page) or an unparsable page, the
     other host is tried;
   - box call 1: `fetch.box_get` of `/n/v2/channels/<uid>/simple-products?ids[]=<id>`;
   - box call 2: `fetch.box_get_many` of four paths in one call:
     validation-products, contents, provided-notice, review product-summary.
4. Each box call goes `fetch._box_call` -> `ExitPool.fetch_any` ->
   `browser_client.fetch_any` -> `browser_client.fetch` (section 6), then
   `fetch._box_answer` classifies each answer.
5. Parsers build the record; `api.product_details` slices it into the
   response.

A cold call therefore costs one curl page, a Chrome launch and warm-up if no
Chrome is open, and two box calls (five in-page fetches). A brand product
link replaces the store page and the simple-products call with one curl GET
of the server-rendered brand product page (`fetch.fetch_brand_product_page`,
`parsers.parse_brand_product_page`). A slug-less `/main/products/<id>` link
adds a validation box call and a name search to find the store
(`api._find_store_for_product`).

## 4. Threading model

- **Request threads.** cheroot runs 16 worker threads (`run.main`). Each
  request runs synchronously on one of them, including retries and backoff
  sleeps.
- **Curl sessions.** One curl_cffi session per worker thread, held in
  `fetch._local` (a `threading.local`). It is never shared; it is dropped by
  `fetch._drop_session` on every retryable failure. R-HTTP-1.
- **Box serialisation.** `browser_client._browsers` holds one `_Browser` per
  proxy URL, each with its own `threading.Lock`. `browser_client.fetch` holds
  that lock for the whole call, including launch and warm-up. With the
  default single exit, every box call in the process is serialised behind
  one lock, whatever the thread count.
- **Owner thread.** Each `PatchrightDriver` starts one daemon thread
  (`PatchrightDriver._main`) that launches Chrome and runs every page
  operation from a job queue. Callers marshal work through
  `PatchrightDriver.call`, which waits at most `CALL_TIMEOUT` (90 s). Only
  plain data crosses threads. R-ARCH-6, R-BOX-7, R-BOX-13.
- **Cache.** `cache._lock` guards the dict only; the wrapped function runs
  outside it. Two concurrent identical misses both fetch.
- **Shared Xvfb (Linux only).** On Linux without `DISPLAY`, `patchright_driver._ensure_display`
  starts one process-wide virtual display. On macOS, the supported platform, it is a no-op
  and Chrome opens a real window.

## 5. The two transports

| | Curl | Box |
|---|---|---|
| Surfaces | ns-portal search and count, `/<slug>/best` store pages, brand product page HTML, DataLab | `brand.naver.com/n/v1/*` and `/n/v2/*` (store backend for any store, smartstore included) |
| Client | `curl_cffi.requests.Session(impersonate="chrome")` (`fetch._session`, `fetch.IMPERSONATE`) | Real Chrome via patchright, `fetch()` inside a brand.naver.com page |
| Entry points | `fetch._get`, `fetch._portal_json`, `fetch.fetch_datalab` | `fetch.box_get`, `fetch.box_get_many`, `fetch.box_post` |
| Classifier | `fetch._classify` | `browser_client._Browser.fetch_one` (refusals), then `fetch._box_answer` |
| Timeouts | `PAGE_TIMEOUT` 30 s, `JSON_TIMEOUT` 20 s | in-page `FETCH_TIMEOUT_MS` 30 s, owner-thread `CALL_TIMEOUT` 90 s |
| Retry | `fetch._retrying` | `fetch._box_call` |

Why the split: the store backend requires a same-origin page session and answered 429 to plain HTTP even with copied
browser cookies. Naver's own shopping pages likewise require their page flow. Primary record: the `browser_client`
and `naver_shopping.fetch` module docstrings.

## 6. Box mechanics, step by step

1. **Pick a browser.** `fetch._box_call` calls `fetch._EXITS.fetch_any`
   (`ExitPool("naver-shopping", config.naver_shopping_browser_proxy, size=NAVER_SHOPPING_BROWSER_SLOTS)`).
   `ExitPool.all` returns the exit list (one slot by default);
   `browser_client.fetch_any` uses the first candidate's proxy.
2. **Lock.** `browser_client.fetch` gets the `_Browser` for that proxy
   (`browser_client._browser`, which also closes other proxies' Chromes idle
   longer than `BROWSER_IDLE`) and takes its lock.
3. **Launch** (only when no Chrome is open). `browser_client._launch` builds
   `PatchrightDriver(proxy, headless=False, geoip_timezone=bool(proxy), block_resources=["image","font","media"])`:
   - temporary profile dir (`tempfile.mkdtemp`), removed on `close`;
   - channel `"chrome"` (always in a container; `PATCHRIGHT_CHANNEL` on a host);
   - images and fonts blocked by Chrome flags (`--blink-settings=imagesEnabled=false`,
     `--disable-remote-fonts`); media blocked by the one abort-only regex
     route from `url_blocking.compile_block_re`;
   - with a proxy: `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`,
     and Chrome's background hosts (`CHROME_BACKGROUND_HOSTS`) connect directly rather than through the
     proxy;
   - locale and timezone as process settings (section 9);
   - the launched processes are recorded by pid-diff for force-kill on close.
4. **Warm-up.** `_Browser.warm` calls
   `driver.nav(ANCHOR, referer="https://www.naver.com/", mode="blocked")` with
   `ANCHOR = https://brand.naver.com/samsung/best`. `nav` runs goto,
   settle and DOM snapshot as one owner-thread op. Naver is not Cloudflare,
   so `_settle_challenge` returns None and `_settle_csr` runs. The warm-up
   raises `BoxRefused` (and closes Chrome) on: a goto failure, a
   `nid.naver.com` URL, a status in `REFUSE_STATUSES` (403, 405, 429, 490),
   a `WALL_MARKERS` hit in the first 8000 chars, or no `__PRELOADED_STATE__`
   in the HTML. R-BOX-2.
5. **Call.** `_Browser.fetch_one` removes headers that Chrome manages itself
   (`_clean_headers`, `_DROP_PREFIXES`), leaving `fetch.BOX_HEADERS`, then
   calls `driver.get` or `driver.request`. These run `_FETCH_JS` through
   `page.evaluate`, which patchright runs in an isolated world by default
   (`isolated_context=True`, see `PatchrightDriver.evaluate`): the page's own
   scripts cannot see the call. The fetch uses `credentials:'include'`,
   `referrer=ANCHOR`, `referrerPolicy:'strict-origin-when-cross-origin'` and
   `AbortSignal.timeout(30 s)`; Chrome adds its own sec-* headers, cookies and
   TLS/HTTP settings. The JS never throws; it returns
   `{ok,status,url,body,headers,error}`, wrapped as `FetchResponse`.
   R-BOX-3, R-BOX-4, R-BOX-5, R-BOX-8.
6. **Batch.** A `urls=[...]` call (`box_get_many`) runs the URLs one after
   another inside the same lock, each as its own owner-thread op.
   `PatchrightDriver.get_many` (concurrent) is not used.
7. **Refusal check.** `fetch_one` raises `BoxRefused` for status 0 with an
   error, a `REFUSE_STATUSES` status, a wall marker in the body, or a
   `nid.naver.com` final URL. `browser_client.fetch` closes Chrome on
   `BoxRefused`; any other exception closes Chrome and becomes
   `BoxUnavailable`. R-BOX-10.
8. **Classification.** `fetch._box_answer` maps each answer: 204, 400, 404,
   419 -> None; 403, 405, 418, 429, 490 or captcha markers -> `NaverBlocked`;
   500, 502, 503, 504 or 0 -> `NaverUpstreamError`; otherwise JSON, or
   `NaverUpstreamError` when the body is not JSON.
9. **Keep-alive.** Chrome stays open between requests. It is relaunched
   after a refusal or failure, and closed when idle per step 2.

## 7. Retry topology

| Path | What is retried | How | Not retried |
|---|---|---|---|
| Curl (`fetch._retrying`) | `NaverUpstreamError` and its subclass `NaverBlocked` | up to `config.MAX_RETRIES` = 3 attempts; session dropped each time; sleep `RETRY_BACKOFF * attempt` (2 s, 4 s) on the request thread | `NaverNotFound`, `NaverBadRequest` (incl. DataLab 500) |
| Box (`fetch._box_call`) | `BoxRefused` | up to `config.NAVER_SHOPPING_BOX_ATTEMPTS` = 2 attempts; `ExitPool.rotate` on the refused proxy; no sleep; after the last attempt raises `NaverBlocked` | `BoxUnavailable` (raised at once as `NaverUpstreamError`); every `_box_answer` error |
| Store record (`api._store_record`) | host fallback, not a retry | `NaverNotFound` or an unparsable page on the first host moves to the other host | |
| HTTP layer (`routes.call`) | none | `Blocked` and `UpstreamError` -> 502; the client decides | |

Each curl call has its own budget, so an endpoint that makes several calls
(search + count, the four DataLab calls of `categories_trend`) retries each
one separately. With the default single exit, rotation selects the same
proxy URL; the retry gets a fresh Chrome and profile on the same exit.
Rules: R-HTTP-4, R-ERR-3. Gaps: KNOWN_ISSUES K-03 to K-06, K-10.

## 8. Cache

`cache.cached_call(namespace, data, fn, ttl)` keys on
`namespace + json.dumps(data, sort_keys=True)`, stores a deep copy, returns a
deep copy on hit, and never caches an exception. `MAX_ENTRIES` = 2000; when
full it drops expired entries, or else the 100 oldest inserted. Process
memory only; a restart empties it. R-CACHE-1, R-CACHE-3, R-CACHE-4.

| Namespace | TTL (`cache_config`) | Key | Read by |
|---|---|---|---|
| `naver_shopping.search` | `SEARCH_CACHE` 2 h | validated params | `/products/search` |
| `naver_shopping.search_count` | `SEARCH_COUNT_CACHE` 6 h | validated params | `/products/count` |
| `naver_shopping.product` (bundle) | `PRODUCT_CACHE` 6 h | `{"product": <canonical link>}` | `/products/details` (slices it), `/products/reviews` (reads ids and summary) |
| `naver_shopping.reviews` | `REVIEWS_CACHE` 6 h | product, page, sort | `/products/reviews` |
| `naver_shopping.store` (bundle) | `STORE_CACHE` 24 h | `{"store": <store link>}` | `/stores/details`, `/stores/products`, smartstore product records |
| `naver_shopping.store_products` | `STORE_PRODUCTS_CACHE` 12 h | validated params | `/stores/products` |
| `naver_shopping.catalog_reviews` | `CATALOG_REVIEWS_CACHE` 12 h | `{"catalog": id}` | `/catalogs/reviews` |
| `naver_shopping.keywords_rank` | `DATALAB_CACHE` 24 h | validated params | `/keywords/rank` |
| `naver_shopping.keywords_trend` | `DATALAB_CACHE` 24 h | validated params | `/keywords/trend` |
| `naver_shopping.categories_trend` | `DATALAB_CACHE` 24 h | validated params | `/categories/trend` |
| `naver_shopping.categories` | `CATEGORIES_CACHE` 7 d | `{"category": id}` | `/categories/list`, and the category check of every DataLab endpoint (`api._known_category`) |

The two bundles are why details + reviews on one product, or store details
+ store products on one store, cost one upstream fetch for the shared part.
R-ARCH-7.

## 9. Default egress and locale, with and without a proxy

`NAVER_SHOPPING_PROXY` is the only egress input. Both getters
(`config.naver_shopping_proxy`, `config.naver_shopping_browser_proxy`) read it.

| | No proxy (default) | Proxy set |
|---|---|---|
| Curl egress | this machine's IP | the proxy |
| Curl Accept-Language | `en-US,en;q=0.9` (`egress.accept_language` -> `egress.DIRECT_COUNTRY = "us"`) | from the proxy URL's `__cr.<cc>` tag (`egress.exit_country`); a URL without the tag also gets `en-US` |
| Chrome geo lookup | none (`geoip_timezone=False`) | `config.exit_geo` via ip-api.com, through the proxy |
| Chrome language | no `--lang`; `PATCHRIGHT_LANG` if set, else Chrome's default | `--lang` and `--accept-lang` from `egress.exit_profile`: geo result first, else the URL tag; `PATCHRIGHT_LANG` if neither |
| Chrome timezone | host TZ | geo timezone, else `egress.TIMEZONE` for single-zone countries, else host TZ |

Locale and timezone go to the Chrome process (`--lang`, `--accept-lang`,
`TZ` in its environment), not to Playwright/CDP emulation; only Windows keeps
`timezone_id`. Primary record: the comments in `PatchrightDriver.__init__`
and `PatchrightDriver._main`. R-BOX-6.

Korean locale and timezone settings therefore need a Korean exit: for Chrome via the geo
lookup, for curl only via a `__cr.kr` tag in the URL. The no-proxy default is
what the code is run with today.

## 10. Config and environment

`config.store_sheet_url()` reads `NAVER_STORE_SHEET_URL` for each live store read; an unset/empty value uses the
original list. HTTPS Google Sheets edit/HTML-view URLs are normalized to `htmlview`, keeping query/fragment `gid`.
The URL is part of the live-category cache key. Set it before start; editing `.env` requires a server restart.
Adapter 0.4.7 supports any Google Sheets HTML view, without a document ID in its manifest.
`config.category_sheet_url()` reads `NAVER_CATEGORY_SHEET_URL` the same way (default: the owner's taxonomy tab,
gid 618180734 of the same spreadsheet); a category read tries that tab's exact category link first (2026-12-06).

| Variable | Read in | Effect |
|---|---|---|
| `PORT` | `config.PORT` (import) | listen port, default 8000 |
| `API_HOST` | `config.HOST` (import, `config.listen_host`) | listen address, default `127.0.0.1`; `0.0.0.0` = every interface (before 2026-11-15) |
| `NAVER_SHOPPING_PROXY` | `config.naver_shopping_proxy` (when a thread builds its curl session, `fetch._session`), `config.naver_shopping_browser_proxy` (when the box creates or rotates an egress session, `fetch._EXITS`) | proxy for curl and Chrome; set before start; also read into `config.NAVER_SHOPPING_PROXY` at import, which nothing uses (K-15) |
| `PATCHRIGHT_CHANNEL` | `PatchrightDriver._main` | browser channel on a host; ignored in a container (always `"chrome"`, see `patchright_driver._in_container`) |
| `PATCHRIGHT_EXECUTABLE` | `PatchrightDriver._main` | used only when the channel resolves to `""` |
| `PATCHRIGHT_LANG` | `PatchrightDriver.__init__` | language fallback when no exit profile gives one |
| `PATCHRIGHT_DIRECT_HOSTS` | `patchright_driver._DEFAULT_DIRECT_HOSTS` (import) | hosts connected directly rather than through the proxy; default `CHROME_BACKGROUND_HOSTS` |
| `PATCHRIGHT_BROWSERFORGE_OS` | `PatchrightDriver._main` | only with `browserforge=True`, which `browser_client._launch` never sets |
| `ENV` | `hostenv.IS_PRODUCTION` | nothing reads it (K-14) |
| `DISPLAY` | `patchright_driver._ensure_display` | Linux without it: shared Xvfb is started |
| `KUBERNETES_SERVICE_HOST` | `hostenv.IS_IN_KUBERNETES` (import) | presence marks a container; `hostenv._is_docker` also checks `/.dockerenv` and `docker` in `/proc/self/cgroup`. `_in_container` = `IS_DOCKER or IS_IN_KUBERNETES` forces channel `"chrome"` |
| `LOCALAPPDATA` | `PatchrightDriver._main` | Windows paths in the Opera/Brave executable probe, used only when the channel resolves to `""`; not on the Naver path |
| `VM` | `hostenv.IS_VM` (import) | read, never used (K-14) |

Plain constants (edit in code): `config.MAX_RETRIES`, `RETRY_BACKOFF`,
`NAVER_SHOPPING_BROWSER_SLOTS`, `NAVER_SHOPPING_BOX_ATTEMPTS`;
`browser_client.ANCHOR`, `BROWSER_IDLE`, `REFUSE_STATUSES`, `WALL_MARKERS`;
`patchright_driver.CALL_TIMEOUT`, `FETCH_TIMEOUT_MS`, `GOTO_TIMEOUT_MS`,
`STARTUP_TIMEOUT`. Run details (macOS) are in `server/README.md`.

## 11. Import model

`server/` is the import root and has no `__init__.py`. Modules import each
other by bare name (`import config`, `from cache import cached_call`,
`from naver_shopping import api`). It is on `sys.path` because:

- `python server/run.py` puts the script's directory first;
- pytest gets it from `pythonpath = ["server"]` in the root `pyproject.toml`
  (`testpaths = ["server"]`);
- the retired Docker setup (`archive/docker/`) built with context `server/`; it is not maintained.

`naver_shopping/fetch.py` and the two `naver_shopping/test_*.py` files also
insert the parent directory (= `server/`) into `sys.path`; that duplicates
the above and is harmless. Heavy dependencies are imported lazily
(patchright in `browser_client._launch`, curl_cffi in `fetch._session`,
requests in `config.exit_geo`, egress / config / url_blocking inside
`PatchrightDriver`). `test_import_smoke.py` imports every library module by
bare name (`MODULES`; not the `run.py` / `main.py` entry points, `main.py`
creates `output/` at import) and checks the mounted routes (`test_routes_mounted` asserts their count). R-LAYOUT-1, R-LAYOUT-2, R-STYLE-5.

## 12. Extension transport (beta)

A third transport for page-dependent data that neither curl nor the box reads: the search.shopping listing. Its
requests are initiated by the loaded Naver page with page-generated request context. The owner's own Chrome runs a
thin adapter (`extension/`), `ext_bridge.py` connects to it over a local WebSocket, and `ext_listing.py` follows the
visible UI path naver.com -> 쇼핑 -> search, selects 리뷰 많은순 with a click (the owner 2026-11-21) and lets the page
load the batches. The API serves it as listing jobs (`listing_jobs.py`, `POST /listings`); `run.py` starts the bridge.
A second use: a product page's 상품정보 rows (`ext_product.py`, `GET /products/specs`), reached by a click from the
search and parsed in Python (`naver_shopping/pdp.py`); it shares one adapter lock with the listing jobs
(`listing_jobs.with_adapter`). A third (2026-11-14): a held listing tab (`ext_listing_tab.py`, `/listing-tabs`) takes
that same lock from its open to its close, so nothing else uses the adapter while it is open, and a lock of its own
keeps its calls in turn. A fourth (2026-12-04): a store's own page opened by its link (`ext_store.py`, `/stores/page`),
under the same lock. Everything about it: [EXTENSION.md](EXTENSION.md); rules R-EXT-*.

## 13. Naver specifics

Each line is one upstream fact. The code comment or docstring named is the
primary record, with dates; read it before changing the behaviour.
A new upstream fact gets a dated comment at the code that handles it and one
line here, under its surface (R-NAVER-4).

How to use: find the surface the call or page belongs to below, read its
lines, then the code comment each one names. Upstream restrictions on any surface
are under "Upstream restrictions", with pointers to the lines of the other
surfaces.

### 13.1 Search: the ns-portal widget (curl)

- The ns-portal search widget answers whole pages of 24 only, at most 4: a
  slice matching 45 answers 24 cards, under 24 it answers all. Full listings
  need price slices until cards == `total_count`. -> `api.SEARCH_MAX_CARDS`
  comment; `scripts/harvest_listing.py` docstring.
- Search comes from the ns-portal widget backend; it needs the widget's
  `x-ns-*` headers and accepts any page/session id value, but refuses a
  request that carries none; TREND view on mobile gives 4 x 24 = 96 cards.
  -> `naver_shopping.fetch` module docstring (SEARCH); `fetch._session`
  comment; `api.SEARCH_MAX_CARDS` (a documentation constant, never read).
- ns-portal answers `{}` when the widget headers are refused.
  -> `fetch._portal_json` comment.
- Since 2026-10-29 ns-portal answers 418 without a naver.com cookie; one locally generated NNB-format value per
  session passes; one NNB value shared across several exits was refused. -> `fetch._session` comment,
  `fetch.nnb_cookie`.
- ns-portal ignores an open-ended price range. -> `api.OPEN_MAX_PRICE`
  comment (probed 2026-10-29).
- Category filters take a two-digit depth prefix (`04` + id for a level-4 category). -> `api._category_filter`
  docstring (SEARCH); `api._filters`.
- Search results link products as slug-less `smartstore.naver.com/main/products/<id>`.
  -> `naver_shopping.refs` module docstring; `api._find_store_for_product`.

### 13.2 Store pages and brand product pages (curl)

- 2026-12-05: embedded `__QUERY_STATE__` queryKey arrays can contain unquoted `undefined` (247candle and
  linden_candle: 14 / 50 rendered homepage cards). `parsers.parse_state` normalizes these tokens in objects and
  arrays while preserving quoted text; a trimmed real query capture is replayed offline.

- 2026-12-04 (adapter): the owner's store entry link showed a redirect notice for cellardoor. Adapter 0.4.5 follows the exact store link on that notice.
- 2026-12-05: live store reads first check the owner's Google Sheet HTML view (same-origin table frame), then click its actual store anchor; absent stores are 404, without direct navigation. Adapter 0.4.6 (`ext_store`).

- `/<slug>/best` is the server-rendered store page that carries the store
  record without a login redirect (until 2026-11-24: then login-gated to curl for every store, a naver.com /
  shopping warm-up first or not; a product page read in the owner's Chrome carries the same record:
  `api.remember_store_from_page`, the fallback of `api._product_store`). -> `naver_shopping.fetch` module docstring
  (STORE).
- A store page's `categoryMenu` (seen 2026-12-04 on 3 pages): `storeCategoryTree` is the whole tree, `firstCategories`
  level 1 with every product id of a hand-picked category. Read from a page the owner saved
  (`naver_shopping/saved_pages.py`, `/stores/categories`) or the store's page in the owner's Chrome (`ext_store.py`). ->
  `parsers._category_products`.
- A store page lists some of the store's products in its states: `bsProductCollection.bestProducts` (brand stores) and
  `window.__QUERY_STATE__` (a smartstore's only ones; 3 saved `/best` pages, 2026-12-04). -> `parsers.parse_store_page_listing`.
- 2026-12-05, cellardoor: category cards and actual pagination come from `categoryProducts`. Both cp=1 and cp=2 returned page 1 (20 cards, page size 40). `categoryNavigations[].categoryId` identifies seller sections.
- The brand host answers a non-brand slug with a "not operating" page.
  -> `fetch.fetch_store_page` docstring, `fetch.NOT_OPERATING_TITLE`.
- The brand product page is server-rendered (`__PRELOADED_STATE__`); an
  unknown product has its own title. -> `naver_shopping.fetch` module
  docstring (BRAND PDP), `fetch.NO_PRODUCT_TITLE`.
- 2026-12-11: the brand product page carries the product in `__QUERY_STATE__`
  (query `simpleProduct/forDetailPage`), not `simpleProductForDetailPage`.
  -> `parsers._detail_query`.

### 13.3 Store backend `brand.naver.com/n/*` (box): the product record

- Store backend `brand.naver.com/n/*` answers 429 to plain HTTP clients,
  even with copied browser cookies; it answers inside a real brand page, for any
  store. -> `browser_client` module docstring; `naver_shopping.fetch` module
  docstring (BOX).
- The store backend answers an empty or unknown entity with 204, 400, 404 or
  419. -> `fetch._box_answer` docstring.
- naverShoppingSearchInfo may carry only `manufacturerName` (no `brandName`) while the name carries the brand. ->
  `parsers.product_facts` docstring.
- Notice rows often hold a pointer instead of a value ("상품상세참조", "[상세설명참조]", "크기 항목 참조"; with a closing period, "상세 이미지 참조.", 2026-11-27). ->
  `parsers._SEE_DESCRIPTION_RE` comment.
- The SHOES notice nests a row: "치수": {"발길이": "245~275mm", "굽높이": ...} (seen 2026-11-25, golf shoes). ->
  `parsers.parse_notice` comment.
- A seller's regional fee can be text only, `deliveryInfo.differentialFeeByArea` ("제주 도서산간 10,000", "8000"),
  with `area2ExtraFee` / `area3ExtraFee` empty (seen 2026-11-06, 3 of 40 sets). -> `parsers._delivery` comment.
- A 용량 spec row's picklist unit "ml(g)" ("74ml(g)") is volume or weight, the seller's choice unsaid; on a solid
  home scent it is the weight (seen 2026-12-11, Raffineur 9455050849, its label "중량 74g"). -> `transform._ML_OR_G_RE`
  comment.

### 13.4 Upstream restrictions

- Naver's own shopping pages (search.shopping/ns, catalog pages, smartstore product page, shopping.naver.com) returned
  interactive verification (WtmCaptcha 405/490), a login redirect or a 429 page in direct-transport probes. ->
  `naver_shopping.fetch` module docstring.
- Elsewhere: ns-portal's 418 without a naver.com cookie (13.1); the store backend's 429 to plain HTTP and 419 to
  `validation-products` (13.3, 13.6); a product page opened directly goes to the login page, Naver's internal-error
  page (K-21) and the login gate reset (13.5); a category page needs a login (13.7). The search.shopping
  page-generated request context, HTTP 418, interactive verification and access restrictions:
  [EXTENSION.md](EXTENSION.md#why-an-adapter-at-all).

### 13.5 Product page in the owner's Chrome (extension)

- A product page's seller attribute rows are in no box answer; `/n/v2/channels/{uid}/products/{id}` is 204 for a
  smartstore channel. -> `ext_product` module docstring. Decision log 2026-11-01.
- A smartstore product page opened directly redirects to the login page even in the owner's Chrome; a click from
  the search renders it. Its `__PRELOADED_STATE__` holds no product data when read; the rendered 상품정보 list does,
  folded after 9 rows behind "상품정보 펼쳐보기", and can render seconds after load. -> `ext_product` docstring and
  `read_page` comment, `pdp` module docstring.
- 2026-11-20: a resumed scroll that skips its first batches (products known) wheels through them at once, and the
  current batch's cards are not yet in the virtualized list when its first product is asked ("no card in the
  listing tab", 25 in a row); the tab is wheeled up then down looking again before CardMissing.
  -> `ext_listing_tab._seek_card`.
- 2026-11-20: the page's own product answer names the price-comparison catalog the listing is matched to,
  `epInfo.matchingModelId` (sometimes `matchingNsin`), beside `syncNvMid` (the listing's own nvMid, our `catalog_id`);
  box simple-products has neither; the page HTML's simpleCatalogs lists are empty. -> `parsers.parse_page_catalog`.
- 2026-11-29: a rangefinder's (50002814) 상품정보 rows carry Naver's own attribute values: `배터리` "CR배터리" or
  "내장배터리", `종류` "레이저형", `부가기능` a list with "레이저사용", "충전식", "USB충전식" (5 of 5 pilot pages);
  the battery is read from them, not the images. -> `scripts/power.py` `_REMOVABLE_RE` / `_LASER_RE` comments.
- A search card clicked at its centre can open the store instead of the product: the product link is a layer over
  the whole card and the store's name link (`inflow/outlink`, then Naver's login page) lies above it under the photo
  (seen 2026-11-05), so the card's photo is clicked. -> `ext_product._card` docstring.
- 2026-11-06: a long product name can miss its own card on the first search page (13425122164, 8 words); its first 5
  words found it (`ext_product.search_queries`).
- The search page's own box (probed 2026-11-07): `input[class*="_searchInput_search_text"]` holds the last query;
  the visible clear button is `button[class*="_searchInput_button_clear"]` (the `_delete` one is 0 x 0), and typing
  without clearing inserts at the caret. A login page (nid.naver.com) on the way is reset from naver.com, not waited
  for (the owner). -> `ext_listing.SEARCH_BOX` / `search_again`, `ext_product` docstring.
- A product page Naver cannot serve opens `shopv.pstatic.net/web/maintenance/internal-error.html` (seen 2026-11-06/07,
  about 1 read in 25, any product, gone after 2-15 min). When the tab is readable, `ext_product.read_page` answers 404;
  mostly the adapter cannot read that host at all and the read fails first, answered 503 ("adapter error: page:
  Cannot access contents of url .../maintenance/internal-error.html"): K-21.
- A card clicked right after the page inserted a batch can open another product (2 in 16, 2026-11-14: the layout
  shifts between the click's scrollIntoView and the click); wheeled to the middle of the view and steady first, 0 in
  30. One card opened another product of its store at every click (thegolf 8986473641). -> `ext_product.STEADY_*`
  comment, `_steady` and `_read_card` docstrings.
- The product page's own answer can state a different delivery fee than the store backend (2026-11-05: 99,000 KRW
  per unit, overseas, where the backend said free); `claimDeliveryInfo.overseasShipping` marks overseas shipping.
  -> `parsers.parse_page_delivery` docstring. Its `averageDeliveryLeadTime` gives the store's average days; the
  purchase box shows "오늘출발 16:00 마감", "평균 2일 이내 도착 확률 96%", "… 발송 예정", "해외직배송" as text nodes;
  "관부가세 별도" shows on domestic sets too (not read). -> `pdp.delivery_promise` comment.
- Since 2026-11-06 sets sent the same day show "오늘출발" alone, then "14:00 까지 결제 시 오늘 바로 발송" and a dated
  "11.11.(수) 도착 확률 98%"; the answer's `thisDayDispatchBasisTime` ("05:00:00.000+0000", UTC) is the same cutoff.
  -> `pdp.delivery_promise` comment, `parsers._dispatch_kst`.
- 2026-11-06: the purchase box says "오늘출발 휴무" (then "지금 결제 시 11.9.(월) 발송 예정") on a seller's no-dispatch day, while the
  page answer still says todayDelivery with thisDayDispatchBasisTime (`pdp.delivery_promise`,
  `parsers.parse_page_delivery`). 네이버 배송 / 내일배송 boxes print "11.11.(수) 도착" / "내일 11.4.(수) 도착" with no probability. The
  "평균 N일 이내 도착 확률 P%" line is the answer's sellerDeliveryLeadTimes (P = cumulative percent at N), not
  productAverageDeliveryLeadTime.

### 13.6 Options

- Since 2026-11-02 `/n/v1/validation-products/<id>` answers 419 (`SDW-E90419`) to the box; the product page's own
  product call carries a one-time page token (`x-client-rtk`) and the options come from that answer, read through
  the adapter. -> `ext_product._product_answer` docstring, `parsers.parse_page_options` docstring.
- A text the buyer types (CUSTOM option) is an `<input data-tag="textOption" id=<textOptions id> maxlength=...>`
  with `<label for=id>... (필수)</label>`; the purchase box renders twice (seen 2026-11-02). -> `pdp.text_fields`.
- Golf option values write numbers with units in several ways: a driver loft "11.5도" / "11.5" / "10.5R" / "9.5 SR", a
  club number "4번" (part in the axis name, e.g. "유틸리티 선택"), "유틸4" / "4번유틸" / "4U" / "5W". "캐디백 미포함" marks a value
  without the bag. A description may bind a material to a bare flex value in a sentence: "플렉스 R 모델의 아이언에는 카본 샤프트"
  (seen 2026-11-06, pilot of 19 golf sets).
- An option value is cut at 25 characters ("1 52 56 60 Degree Set Tar"; Amazon imports, 48 values of 16 listings, seen
  2026-11-17); the import's description lists the whole values. A combination option of club slots ("옵션 1/2/3",
  TaylorMade MG5) holds every product of the slots, the same loft on two slots and every order of one set (343 rows
  for 35 sets, one stock template). -> `scripts/transform.py` `_uncut`, `_slot_rows` comments.
- The seller's purchase limit is in the page's own answer, `purchaseQuantityInfo` (2026-12-04: `parsers._purchase_limit`).

### 13.7 search.shopping listing (extension)

- A search.shopping listing card carries its store's `channelNo` (seen 2026-11-05); listing rows give it as
  `store.channel_no`, the store half of our shops' source key. -> `composite.listing_row` comment.
- A long listing (probed 2026-11-08, 남성 골프채 풀세트): 12 batches read by wheel scrolls in 110 s (~9 s a batch),
  43-50 rows each, 583 unique, all 50002788, no stall; 10 ads, all in the first batches. A job reads deeper by
  reading from the top again with more batches (no cursor). -> `scripts/job.py` docstring.
- The search.shopping list is virtualized (probed 2026-11-14 in a held listing tab): older batches leave the DOM
  (batch 1: 0 of 36 cards after 10 batches, ~800-900 cards held), the current batch is always whole in it. A card
  click opens the product in a new tab and the listing tab survives it (16 + 30 + 4 clicks). -> `ext_listing_tab`
  module docstring.
- The listing's end: the last batch carries `hasMore=false`; a scroll after it brings nothing or a repeat of that
  batch (probed 2026-11-14, two listings). -> `ext_listing_tab._take` docstring.
- The first batch's `total` is the listing's size (53 and 122 seen, 2026-11-14); `/products/count` (ns-portal) does
  not predict it (289 and 1148 for the same queries). -> `ext_listing_tab` module docstring.
- The search page's RSC data holds one object of `MAIN:*` filters for the query (probed 2026-11-22): MAIN:CATEGORY a
  tree of the categories its products fall in (ids "depth|id"; each level listed again at the top), MAIN:ATTRIBUTE
  the sellers' attributes (특징: 10012485|M10574795 긴팔, fibres, model years; only for some queries: none for 남성 골프
  가을 긴팔 티셔츠), MAIN:PRICE_RANGE bands with weights; a card carries its category (ssCatId) but no attribute.
  -> `composite.page_filters`.
- The sort buttons are `button[aria-labelledby="sort_<NAME>"]` (RECOMMEND the default, REVIEW, PURCHASE, RECENT,
  LOW_PRICE, HIGH_PRICE); a click on sort_REVIEW routes the tab to `&sort=REVIEW` without a reload and the page's
  batch requests carry `sort=RECOMMEND_REVIEW` from cursor 1; the HTML's embedded first batch stays unsorted (probed
  2026-11-21). -> `ext_listing.SORT` comment.
- Since 2026-11-28 a sorted listing whose first batch has 50 cards is refused its batch 2 (HTTP 418, 6 of 6); one of
  47 cards reads on (4 of 4, 2026-11-28/29); before, both read on. -> `ext_listing.BODY_HEAD` comment.
- On 2026-12-01/02 every listing batch request from the owner's Chrome was refused HTTP 418: the sorted first batch
  (캐릭터 골프 헤드커버 three times, 골프장갑 once), and in the page's own order the batch 2 the page fetched by
  itself while loading (cursor 37, no click or scroll of ours); the search page and its embedded first batch loaded.
  -> `ext_listing.DEFAULT` comment (the `sort=default` read, the owner 2026-12-02).
- 2026-12-02 08:35-09:28Z, three hours after those refusals: the same query in the page's own order read batch 1 (46
  cards, has_more true) and batch 2 (50). The owner's reading: a 418 batch is the end of what Naver serves that tab
  for that query, not a network-wide restriction; the remedy is fewer batches (a wider title screen or query). -> scripts/JOB_AGENT.md "A
  refused listing batch (HTTP 418)".
- A category page (`search.shopping.naver.com/ns/category/<display id>`: 10000123 스포츠/레저, 10000404 골프, 10002591 골프클럽;
  display ids, not the 500xxxxx leaves) sends the owner's Chrome without a Naver login to nid.naver.com, by the menu
  path with hovers too (probed 2026-11-14). -> scripts/JOB_AGENT.md "The query".

### 13.8 Reviews

- The review backend reads only `reviewSearchSortType`; past the last page it
  answers 204. -> comments in `api._reviews`.
- The review backend (`query-pages`) serves at most 20 a page (50 / 100 answer 204; no `pageSize` gives 10) and
  filters by media with `reviewContentClassTypes` (PHOTO, VIDEO, TEXT; other keys ignored). -> `api.REVIEW_PAGE_SIZE`
  and `api._reviews` comments.
- A product page's review window loads reviews only on wheel input, 20 at a time, from the same `query-pages`; the
  backend answers the same filters directly. -> ENDPOINTS.md "History", reviews through the product page.
- A product with no reviews has no review summary; the base record's count is 0. -> `api.product_reviews_selected`
  comment.
- A review video attachment is `reviewAttachmentType` "M" with a `video/*` `mimeTypeName`; its URL is a poster
  frame. -> `parsers._attachment_type` docstring.
- A review writer without an avatar comes with the placeholder `profile-phinf.pstatic.net/404/default.png`. ->
  `parsers._DEFAULT_AVATAR_RE` comment.

### 13.9 Images: the shop-phinf CDN and description images

- `images` from simple-products are the page's gallery (same files, same count) as original-file links; `?type=`
  renditions are re-encodes (`m10000_10000_no_rotate`) or 1000 px resizes (`o1000`, upscaling small photos). ->
  `parsers.parse_simple_product` comment, `scripts/naver_images.py` docstring. A one-photo gallery is the seller's
  (2026-11-07, 5 of 5 checked): the page's productImages / galleryImages hold 1; the other shop-phinf images in the
  page are the `similar.pd` block of other products. -> the same comment.
- A SmartEditor ONE description has no snapImages; its photos are `img.se-image-resource` with the real link in
  `data-src` (seen 2026-11-05; inline ones `se-inline-image-resource`, editor NONE bodies plain `<img>`). ->
`parsers._body_images` comment.
- SmartEditor image components carry `data-linkdata` JSON (`src`, `originalWidth`, `originalHeight`, `linkUse`,
  `link`). An outside image the editor did not measure has `originalHeight` "1" (2026-11-06, 8396163567 /
  12945108653). The JSON can hold `=` escapes and `" : "` spacing. scripts/description_clean.py reads it for link and
  spacer banners.
- Description images (seen 2026-11-07, 50 + 20 golf sets; scripts/description_images.py): a SmartEditor image link
  `?type=w848` is a rendition, the link without `?type` the original (w1280 / w2000 answer 404). An editor-less body
  is served as 945 x 1134 snap tiles (`/p-<n>-s-<n>-<X>-<n>`), one picture cut up; its HTML still holds the seller's
  own `<img>` links (7583123963: 113 tiles, 45 sources), often on the seller's hosts (igearmall, esmplus, cafe24,
  godohosting, percenty) and `proxy-smartstore.naver.net` links with tokens that can expire. Sellers' hosts may block
  hotlinks (shopping.c.yimg.jp: 403). Snap tiles are JPEG q100 cut at a fixed 1134 px through text lines (stitch
  before reading); `m10000_10000_no_rotate` caps the long side at 10000 px. A proxy-smartstore token signs its
  target (the same file, the same token in two stores), still answered a day after collection (lifetime unknown);
  without a valid one the proxy answers 302 to `no_img_dotxdot.gif` (a redirect is a failed image). No host needed a
  cookie or a Referer (shop-phinf, esmplus, cafe24, igearmall, rakuten). An animated description GIF is a product video, no text (a one-frame one is read: next item).
- A review photo from an iPhone can be served as MPO with an HDR gain map as its second picture, which Pillow cannot
  decode (seen 2026-11-08 on 4 review photos of the 100-run); the first picture is the photo. ->
  `scripts/image_prep._first_frame` docstring.

### 13.10 Descriptions (SmartEditor)

- SmartEditor ONE descriptions have a blank `textContent` (`""` or `\u200b` runs); many are images only. ->
  `parsers.parse_contents` comment.
- Description cards (2026-11-06, 86 saved products): Naver's own detailContentText leaves out exactly the SmartEditor
  ONE components se-oglink, se-placesMap and se-material (12 of 12 with text); we skip them in text and images too
  (`pdp._SKIP_CLASSES`, `parsers._CARD_CLASSES`).
- SmartEditor se-table (seen 2026-11-07, 8958060680, 13728190518, 7166885441, 13657325637): per-club spec tables of
  4-11 columns. description_text renders one row per line, cells joined by " | " (pdp._table_lines);
  measures.table_rows reads the HTML.
- Some sellers' names and descriptions carry escapes written out as text ("u2013", "U2019": an import tool lost the
  backslash; 15 products, 2026-11-15). The server returns them as Naver does; scripts decode them
  (description_clean.decode_escapes).

### 13.11 Seller data patterns

- Sellers' weight / size text (seen 2026-11-06 on 40 golf sets and 86 saved pages, `naver_shopping/measures.py`
  comments): golfzonmarket-style iron-set notices give one reference club's figures ("7번 기준 36인치 , 332g", sometimes in
  the 크기 row), club spec tables are td-only with a column header row (6774818843, 13049116377), "총중량" in a club spec
  is one club's total (13777887875), and a notice 중량 may list one weight per club count (6630856593 "약11.5kg / 4.7kg"
  for the 12- and 4-club variants).
- Agency imports of Amazon pages (wedge sets, seen 2026-11-17): the spec list is typed as dash bullets ("- Item Weight :
  1.2 Kilograms", "- Package Weight : 1.45 Kilograms" under a club heading), drawn as two-cell `display:flex` divs, or
  flattened to a label line with its value on the next line; colour-only variants rarely name their colour in the
  line. -> `naver_shopping/measures.py` `BULLET_ROW`, `flex_rows`, `label_value_lines`, `_colour_only` comments.
- Bags and travel covers (seen 2026-11-28): 항공커버's category path holds 골프백 (골프 > 골프백 > 항공커버), and the notice
  gives the weight in 중량 or in the 크기 row (6476278408 "중량: 1280g((±50g)", 11090398440 "크기: 커버 : 46 X 131 X 22cm /
  1.05kg"); apparel descriptions give the model's height and body weight ("키 166cm / 몸무게 52kg /" 5365000791, "*모델
  사이즈 - 185cm/ 80kg" 5789466238), often with no 모델 word ("168cm 50kg, 55사이즈" 6465420393, "※모델정보: 170cm 65kg"
  11051321014); a stand bag's title says 풀세트 for the clubs it holds (4568993518). -> `measures.py` `WHOLE_KIT`, `OWN_PARTS`, `MODEL_BODY` comments.
- Spec rows vs options (seen 2026-11-06, 40 golf sets of 50002788): 상품정보 rows are product-wide, but on a set sold in
  several versions they often describe one version (아이언샤프트소재 그라파이트/카본 with "남성용 SR스틸", 총클럽개수 12개 with 9종 / 12종, 아이언 구성
  of the 4-club set, 출시 2026년형 with XR26 / XR 24), and sometimes none (총클럽개수 12개 where every part list counts 11); the
  transform (scripts/spec_variants.py) reads one fact from row and values and drops or binds the row.
- Seller data patterns of the 139 checked sets (collection and transform):
  [scripts/SELLER_DATA.md](../../scripts/SELLER_DATA.md).
- A 제조사 of `M0000000` (page row and naverShoppingSearchInfo.manufacturerName, 2026-11-08, 13464713764) is Naver's
  code for no manufacturer. A description GIF can be a static one-frame page holding the whole description (9942710033:
  720 x 11489, spec tables); the animated ones are product videos. -> `transform._PLACEHOLDER_CODE`,
  `description_images` docstring.
- A seller who links no Naver brand leaves no brand anywhere Naver serves (checked 2026-11-08 on 6 of 143 trial sets:
  product answer, page answer, raw search cards, 상품정보제공고시 rows, ld+json, meta tags). -> `scripts/brand_fallback.py`
  docstring.
- A leaf category holds what its sellers file there: 웨지 (50002783) lists iron sets and full sets too (2026-11-16: 17 of
  the shop's 502, e.g. 13370424163 Cleveland ZipCore XL iron set, 13386376196 Callaway Strata 9피스), and wood sets,
  complete sets and junior sets (13469122120 "우드 ... 드라이버 페어웨이", 13370403487 TaylorMade junior). ->
  `scripts/transform.py` `not_wedge_set` comment.
- 치퍼 (50002784) holds every "chipper" of Korean: garden wood chippers and their blades, air chisels (에어치퍼), kitchen
  choppers, insoles, poker chips, clothes, and putters, wedges and irons (seen 2026-11-18: 482 of 1,260 titles of
  골프 치퍼 / 치퍼; the review of the same day, 2,558 titles of 18 queries: handbags and clothes on 남성 / 여성 치퍼, used
  clubs, and a purchase agency's '<hand> 치퍼 (잡이)' on its putters, hybrids, wedges and full sets).
  -> `scripts/listing_title_rules.json` 50002784.
- 점퍼 (50002798) and 재킷 (50002799) hold the same women's golf windbreakers: sellers file one garment under either
  leaf (2026-11-21: 20 of the 47 cards of the 리뷰 많은순 listing's first batch were 재킷). -> `scripts/listing_title_rules.json`
  `together`.
- Naver writes "UnKnown_<katakana>" ("UnKnown_ピン") as the brand of an import it could not name (seen 2026-11-17,
  13104702775): no firm. Naver cuts a purchase agency's long title at 50 characters, inside its loft list ("… 56°
  샌드 웨지S", 13370558777). -> `scripts/brand_fallback.py` `_NO_FIRM`, `scripts/spec_variants.py` `title_cut` comments.

### 13.12 DataLab and page limits

- DataLab answers bad parameters with a plain 500; an unknown category is
  turned into 404. -> `fetch.fetch_datalab` comment; `api._known_category`,
  `api._categories_list`.
- DataLab publishes once a day. -> `cache_config.DATALAB_CACHE` comment.
- Page depth limits: 500 review pages, 25 keyword-rank pages; DataLab data
  starts 2017-08-01. -> `schemas.MAX_REVIEW_PAGE`, `schemas.MAX_RANK_PAGE`,
  `schemas.DATALAB_FIRST_DAY` comments.

### 13.13 Client and transport

- Korean query strings need `getunicode`. -> `routes.query_dict` docstring.
- curl_cffi 0.17 has its TLS handshake reset by some ISPs. ->
  `server/requirements.txt` comment. R-DEP-1.
- CDP locale/timezone emulation is detectable; process-level settings are not
  (a dated Coupang A/B, not a Naver test). -> `PatchrightDriver.__init__`
  comment. R-BOX-6.
