---
name: collect-api
description: Read or collect Naver Shopping data through the local API, including seller-store surveys from the configured Google Sheet, store categories/products and saved artifacts, product details, options, photos, reviews and listings. Use for inspecting a Naver seller or the next Sheet store, running API consumer scripts, checking collected data, or maintaining API answer types. Shopify catalog actions belong to their store/job skills.
---

# Collecting from the API

The stage: scripts call the running local API over HTTP (`NaverApiClient`) and save what it answers. Read the one
section of `scripts/COLLECT.md` the task needs (it opens with "How to use"); the scripts table and the boundary:
`scripts/README.md`.

| Task | `scripts/COLLECT.md` section |
|---|---|
| The commands, what a call can answer (400 / 404 / 409 / 410 / 500 / 502 / 503 by its kind: a `wall:` is final, harvest exit codes) and what to do | "How to use" |
| Inspect a seller store from the Sheet; categories, products, coverage and saved JSON/HTML | "Store surveys and artifacts" |
| Which script or client method to start from | "Examples: start here" |
| Product details: the record or the page (`/products/specs`) | "Product details: two ways" |
| Options: free / paid / sold-out variants | "Product options" |
| Photos (`naver_images.py`, WebP) | "Product photos" |
| Reviews: the endpoint or the page | "Reviews: two ways" |
| The listing screen, "already in the shop", deferred (`listing_filter.py`, `shopify_catalog.py`, `deferred_log.py`) | "The listing screen and the shop check" |
| Which links to harvest | "Link semantics for harvesting" |
| A listing harvest (`harvest_listing.py`), the full listing (`api.listing`) | "Listing harvest", "Full search listing through the API" |
| The answer types (`naver_types.py`) | "Response types" |
| Check a run against product pages, replay offline | "Checking a run against product pages" |
| A seller category from the taxonomy tab; the listing lens (`listing_lens.py`) and how to read it | "Seller categories from the taxonomy tab, and the listing lens" |
| How long a collection takes | "Measurements" |
| An error from a call | skill `api-error-triage` |

For a seller-store survey, start with COLLECT.md "Store surveys and artifacts": verify no running job and a
connected adapter, use the actual Sheet entry URL (it may be a category), and preserve the full `store_page()`
answer in a fresh output directory. `store_preview.py --all-pages` collects one selected category; check
`complete`/`stop_reason`, not just the number of rows. `/stores/categories` defaults to a saved-file read,
not a live visit. `NAVER_STORE_SHEET_URL` is server configuration (SETUP.md "Store-list entry").
Do not treat homepage widgets or menu mappings as a full catalog, or a store-list 404 as a removed store.
Raw HTML is automatic; JSON needs an explicit file write/redirection. Both output trees are local and gitignored.

Commands (repo root, server running for anything networked):
- `.venv/bin/python scripts/example_01_health.py`, then the example closest to the task.
- `.venv/bin/python scripts/harvest_listing.py "<query>" --category <leaf id> --out <name>`.
- `.venv/bin/python -m pytest scripts -q` and `.venv/bin/python -m mypy` (offline).

Rules:
- `scripts/` talks to the server over HTTP only (`NaverApiClient`), never imports server modules (AGENTS.md rule 3).
- Use the typed client methods and guard every `X | None` (R-TYPE in `server/docs/DEVELOPMENT_RULES.md`).
- A shape change updates the type in `naver_types.py`, its fixture and the client method together (R-TYPE).
- Tests never hit the network. Never use browser tools on Naver during a job (`scripts/OWNER_RULES.md` section 3).

More: the contract `server/docs/ENDPOINTS.md`; blocks and 502s `server/docs/KNOWN_ISSUES.md`; a whole category as a
job: skill `run-a-job`; what sellers write: `scripts/SELLER_DATA.md`.
