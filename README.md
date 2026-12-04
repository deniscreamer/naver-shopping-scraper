# Naver Shopping API (local)

A local HTTP API over Naver Shopping, forked from
[omkarcloud/naver-shopping-scraper](https://github.com/omkarcloud/naver-shopping-scraper).
Search, product counts, store profiles and the DataLab insights are fetched over
plain HTTP. Product details, product reviews, store product lists and catalog
reviews come from Naver's store backend, which answers only inside a real browser
page, so the server drives a real headed Google Chrome for those calls. The first
browser call opens a Chrome window; later calls reuse it, and it is relaunched if
Naver refuses it. The supported platform is macOS.

## Purpose and scope

This owner-operated tool builds and maintains the owner's product catalogs from Naver Shopping data. HTTP endpoints
read supported Naver surfaces directly; page-dependent data is read in an owner-controlled Chrome session. On adapter
routes the Naver page initiates its own requests, while the adapter operates visible UI controls and reads the
resulting responses. Page request state stays in the browser and is not extracted for separate requests.

Adapter collection is sequential and paced. Interactive verification is handled only by the owner, and an upstream
access restriction stops the affected adapter session.

## Quick start

Full setup (for agents and humans, incl. the browser adapter and `.env`): [SETUP.md](SETUP.md).

Requires macOS, Python 3 and Google Chrome installed in /Applications. macOS
details (the Chrome window, timings, profiles): [server/README.md](server/README.md#macos).

```bash
python -m venv .venv
.venv/bin/pip install -r server/requirements.txt -r scripts/requirements.txt
.venv/bin/python server/run.py            # http://localhost:8000 (PORT=9000 to change)
```

```bash
curl "http://localhost:8000/health"
curl "http://localhost:8000/products/search?query=raspberry%20pi"
```

To route HTTP collection through an egress proxy, set `NAVER_SHOPPING_PROXY` when starting the server:
`NAVER_SHOPPING_PROXY="http://user:pass@host:port" .venv/bin/python server/run.py`. For persistent HTTP 418/429
responses, pause collection and check the upstream status and configuration in [server/README.md](server/README.md).

Offline tests (no network, no Chrome):

```bash
.venv/bin/python -m pytest -q             # all pass
.venv/bin/python -m pytest scripts -q     # scripts/ client tests, separate suite
```

## Endpoints

Every endpoint is served at `/path` and at `/naver-shopping/path`. `/` and
`/health` exist only unprefixed. Parameters, limits and response shapes:
[server/docs/ENDPOINTS.md](server/docs/ENDPOINTS.md).

| Path | Needs Chrome | Returns |
|---|---|---|
| `/products/details` | yes | Price, options with stock, description, legal notice, brand / manufacturer / origin facts, review stats (way 1) |
| `/products/specs` (beta) | your Chrome | The product page's 상품정보 rows: every seller attribute (way 2: richer, ~30-60 s, walks naver.com -> 쇼핑 -> search -> card) |
| `/products/page` | your Chrome | The product page itself, read like `/products/specs` (rendered HTML, the page's own answer), never cached: for developing parsers |
| `/products/search` | no | Up to 96 products per keyword, with filters |
| `/products/count` | no | Number of products matching a keyword and filters |
| `/products/reviews` | yes | One page of a product's reviews (paginated; sort, photo/video or text filter) |
| `/products/reviews/selected` | yes | Up to 20 reviews worth showing: photo + text + avatar first (no adapter) |
| `/stores/details` | no | Store profile |
| `/stores/categories` | no | A store's category tree with each category's products, from a page you saved (no request to Naver), or `live=true`: from your Chrome |
| `/stores/page` (beta) | your Chrome | A store's own page: its categories, the products it shows, the rendered HTML |
| `/stores/products` | yes | A store's popular products or best-sellers |
| `/catalogs/reviews` | yes | Review sample of a price-comparison catalog |
| `/keywords/rank` | no | Top trending keywords of a category (paginated) |
| `/keywords/trend` | no | A keyword's click trend (DataLab) |
| `/categories/trend` | no | A category's click trend with device, gender and age split |
| `/categories/list` | no | Child categories of a parent category (0 or omitted = top level), with their IDs |
| `/listings` (POST, beta) | your Chrome | The whole search listing for a query as a job; poll `/listings/<id>`, rows at `/listings/<id>/products` |
| `/listing-tabs` (POST, beta) | your Chrome | One listing tab held open, one batch per `POST /listing-tabs/<id>/next`, a card's specs at `GET /listing-tabs/<id>/specs`, closed by `DELETE` (`job.py scroll`) |
| `/captcha` | no | The captcha the adapter waits on, if any (read by `scripts/captcha_watch.py`) |

Product details come two ways (way 1 the store backend, way 2 the product page through the adapter):
[ENDPOINTS.md, "Product details: two ways"](server/docs/ENDPOINTS.md#product-details-two-ways).

## Repository layout

```
server/             the API; import root (bare imports, no __init__.py)
  run.py            entry point (bottle + cheroot)
  routes.py         HTTP routes and error mapping
  naver_shopping/   endpoint logic, fetchers, parsers, schemas, offline tests + fixtures
  docs/             rules, architecture, endpoint contract, known issues
scripts/            HTTP-only consumers of the running API (never import server code)
pyproject.toml      pytest config only (testpaths/pythonpath = server)
extension/          Chrome adapter for your own browser (beta: search.shopping listing, product page specs)
archive/docker/     retired Docker/Linux setup (not maintained)
```

## Documentation

| Doc | Contents |
|---|---|
| [AGENTS.md](AGENTS.md) | Rules and map for coding agents |
| [server/README.md](server/README.md) | Running on macOS, environment variables, tests |
| [server/docs/ENDPOINTS.md](server/docs/ENDPOINTS.md) | HTTP contract |
| [server/docs/ARCHITECTURE.md](server/docs/ARCHITECTURE.md) | How requests flow, transports, browser, cache |
| [server/docs/DEVELOPMENT_RULES.md](server/docs/DEVELOPMENT_RULES.md) | Mandatory rules for changes under server/ |
| [server/docs/KNOWN_ISSUES.md](server/docs/KNOWN_ISSUES.md) | Known defects and stale references |
| [scripts/README.md](scripts/README.md) | Writing scripts against the API, and the map of the scripts' topic docs: collecting and examples (`scripts/example_01..15, 99`), a job, transform, translation, placement, description, price, publication and the Shopify roadmap, operations |
| [SECURITY.md](SECURITY.md) | Intended use and vulnerability reporting |
| [server/docs/EXTENSION.md](server/docs/EXTENSION.md) | Beta: the search.shopping listing and product page specs through your own Chrome, and why |
| [archive/docker/README.md](archive/docker/README.md) | Retired Docker setup and how to restore it |

## Credits and license

Based on [omkarcloud/naver-shopping-scraper](https://github.com/omkarcloud/naver-shopping-scraper).
Licensed under the terms in [LICENSE](LICENSE).
