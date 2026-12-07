"""The 16 Naver Shopping endpoints. Every path is served with and without the
`/naver-shopping` prefix, so code generated against the hosted API on RapidAPI
(paths like /products/details) runs unchanged against this server.

Params are validated by the marshmallow schemas in naver_shopping/schemas.py
(ONE param per input: `product` takes a product link or ID, `store` a store
slug or link, `catalog` a catalog ID or link, `category` an 8-digit category
ID); unknown params are rejected."""
import json
from urllib.parse import urlencode

from bottle import request, response, route

import config
import ext_listing
import ext_category_tab
import ext_listing_tab
import ext_product
import ext_store
import listing_jobs
from naver_shopping import api, schemas
from schema_fields import load_query
from scraper_errors import BadRequest, Blocked, NotFound, UpstreamError

SITE = "naver-shopping"


def json_response(data, status=200):
    response.status = status
    response.content_type = "application/json"
    return json.dumps(data, ensure_ascii=False)


def query_dict():
    """The request query as unicode strings (bottle 0.12's .get() hands back
    latin-1 decoded bytes, so getunicode is mandatory for Korean keywords)."""
    return {key: request.query.getunicode(key) for key in request.query.keys()}


def _as_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _page_link(path, params, page):
    if not page:
        return None
    query = {k: v for k, v in params.items() if v not in (None, "", False)}
    query["page"] = page
    scheme, host = request.urlparts.scheme, request.urlparts.netloc
    return f"{scheme}://{host}{path}?{urlencode(query, doseq=True)}"


def paginate(result, path, params):
    """Lift the `pagination` block into the flat shape the hosted API
    returns: count / per_page / current_page / total_pages / next / previous.
    A listing that publishes no total (DataLab's keyword rank) sets
    `has_next` and leaves the totals null."""
    pagination = result.pop("pagination", None) or {}
    result.pop("count", None)
    page = _as_int(pagination.get("page")) or _as_int(params.get("page")) or 1
    if "has_next" in pagination:
        has_next = bool(pagination["has_next"])
        total_pages = pagination.get("total_pages")
        if total_pages is not None:
            total_pages = _as_int(total_pages, None)
    else:
        total_pages = max(_as_int(pagination.get("total_pages")), 0)
        has_next = page < total_pages
    out = {
        "count": pagination.get("total_count"),
        "per_page": pagination.get("items_per_page"),
        "current_page": page,
        "total_pages": total_pages,
        "next": _page_link(path, params, page + 1 if has_next else None),
        "previous": _page_link(path, params, page - 1 if page > 1 else None),
    }
    out.update(result)
    return out


def _failed(label, status, error):
    """A failed answer, with one log line (R-STYLE-4, decision 2026-11-05): the scripts see only their side."""
    print(f"api: {status} {request.path} ({label}): {error[:200]}", flush=True)
    return json_response({"error": error}, status)


def call(label, schema_cls, impl, paginated=False):
    """Validate, run, map errors: bad params -> 400, missing entity -> 404,
    blocks and transport failures -> 502 (retry, or set a proxy), the
    adapter (products/specs, listing tabs) busy -> 409, a listing tab gone -> 410, unavailable / walled -> 503."""
    raw = query_dict()
    data, error = load_query(schema_cls, raw)
    if error:
        return json_response(error, 400)
    try:
        result = impl(**data)
    except ValueError as e:
        return json_response({"error": str(e)}, 400)
    except BadRequest as e:
        return _failed(label, 400, f"{SITE} rejected the request: {e}")
    except NotFound as e:
        return _failed(label, 404, str(e) or "not found")
    except ext_product.AdapterError as e:  # the owner's Chrome: 409 busy / 503, never a retryable 502
        return _failed(label, e.status, str(e))
    except Blocked as e:
        return _failed(label, 502, f"{SITE} blocked the request, retry later: {e}")
    except UpstreamError as e:
        return _failed(label, 502, f"{SITE} {label} failed: {e}")
    except Exception as e:                 # parser surprises
        return _failed(label, 500, f"{SITE} {label} failed: {type(e).__name__}: {e}")
    if paginated:
        result = paginate(result, request.path, raw)
    return json_response(result)


ENDPOINTS = [
    ("/products/details", schemas.ProductSchema, api.product_details, False),
    ("/products/specs", schemas.ProductSpecsSchema, ext_product.product_specs, False),
    ("/products/page", schemas.ProductSpecsSchema, ext_product.product_page, False),
    ("/products/search", schemas.ProductsSearchSchema, api.products_search, False),
    ("/products/count", schemas.ProductsSearchSchema, api.products_count, False),
    ("/products/reviews", schemas.ProductReviewsSchema, api.product_reviews, True),
    ("/products/reviews/selected", schemas.ProductReviewsSelectedSchema, api.product_reviews_selected, False),
    ("/stores/details", schemas.StoreSchema, api.store_details, False),
    ("/stores/page", schemas.StorePageSchema, ext_store.store_page, False),
    ("/stores/categories", schemas.StoreCategoriesSchema, ext_store.store_categories, False),
    ("/stores/products", schemas.StoreProductsSchema, api.store_products, False),
    ("/catalogs/reviews", schemas.CatalogSchema, api.catalog_reviews, False),
    ("/keywords/rank", schemas.KeywordsRankSchema, api.keywords_rank, True),
    ("/keywords/trend", schemas.KeywordsTrendSchema, api.keywords_trend, False),
    ("/categories/trend", schemas.CategoriesTrendSchema, api.categories_trend, False),
    ("/categories/list", schemas.CategoriesListSchema, api.categories_list, False),
]


def mount(path, schema_cls, impl, paginated):
    """Serve a handler at /path and /naver-shopping/path."""
    label = path.strip("/")

    def handler():
        return call(label, schema_cls, impl, paginated)

    handler.__name__ = "naver_shopping_" + label.replace("/", "_").replace("-", "_")
    route(path, method="GET")(handler)
    route("/" + SITE + path, method="GET")(handler)


for _path, _schema, _impl, _paginated in ENDPOINTS:
    mount(_path, _schema, _impl, _paginated)


# ---- listing jobs (extension transport, beta: server/docs/EXTENSION.md) --------------

LISTING_PATHS = ("/listings", "/listings/<job_id>", "/listings/<job_id>/products",
                 "/listing-tabs", "/listing-tabs/<tab_id>", "/listing-tabs/<tab_id>/next",
                 "/listing-tabs/<tab_id>/specs", "/category-tabs", "/category-tabs/<tab_id>",
                 "/category-tabs/<tab_id>/page", "/category-tabs/<tab_id>/specs")


def listings_start():
    data, error = load_query(schemas.ListingStartSchema, query_dict())
    if error:
        return json_response(error, 400)
    try:
        job = listing_jobs.start(data["query"], data["max_batches"], data["sort"])
    except listing_jobs.Busy as e:
        if e.args[0] is None:
            if listing_jobs.holder:
                return json_response({"error": f"the adapter is held by {listing_jobs.holder}",
                                      "job_id": None}, 409)
            return json_response({"error": "the adapter is reading a product page or a store page, retry shortly",
                                  "job_id": None}, 409)
        return json_response({"error": f"a listing job is running: {e}", "job_id": str(e)}, 409)
    except listing_jobs.NoExtension:
        return json_response({"error": "the browser extension is not connected: open Chrome with the "
                                       "naver-scrap adapter loaded (extension/README.md)"}, 503)
    return json_response(job, 202)


def listings_get(job_id):
    job = listing_jobs.get(job_id)
    return json_response(job) if job else json_response({"error": f"listing job {job_id} not found"}, 404)


def listings_products(job_id):
    raw = query_dict()
    data, error = load_query(schemas.ListingProductsSchema, raw)
    if error:
        return json_response(error, 400)
    result = listing_jobs.products(job_id, data["page"])
    if result is None:
        return json_response({"error": f"listing job {job_id} not found"}, 404)
    return json_response(paginate(result, request.path, raw))


for _prefix in ("", "/" + SITE):
    route(_prefix + "/listings", method="POST")(listings_start)
    route(_prefix + "/listings/<job_id>", method="GET")(listings_get)
    route(_prefix + "/listings/<job_id>/products", method="GET")(listings_products)


# ---- held listing tabs (ext_listing_tab, job.py scroll). Stateful like /listings: not cached (no cached_call) ----

def _tab_call(label, schema_cls, tab_id, impl):
    if not ext_listing_tab.TAB_ID.match(tab_id or ""):
        return json_response({"error": f"Invalid listing tab id {tab_id[:40]!r}: expected YYYYMMDD-HHMMSS-xxxx"}, 400)
    return call(label, schema_cls, impl)


def listing_tab_open():
    return call("listing-tabs", schemas.ListingTabOpenSchema, ext_listing_tab.open_tab)


def listing_tab_next(tab_id):
    return _tab_call("listing-tabs/next", schemas.ListingTabSchema, tab_id, lambda: ext_listing_tab.next_batch(tab_id))


def listing_tab_specs(tab_id):
    return _tab_call("listing-tabs/specs", schemas.ListingTabSpecsSchema, tab_id,
                     lambda product: ext_listing_tab.specs(tab_id, product))


def listing_tab_close(tab_id):
    return _tab_call("listing-tabs", schemas.ListingTabSchema, tab_id, lambda: ext_listing_tab.close(tab_id))


for _prefix in ("", "/" + SITE):
    route(_prefix + "/listing-tabs", method="POST")(listing_tab_open)
    route(_prefix + "/listing-tabs/<tab_id>", method="DELETE")(listing_tab_close)
    route(_prefix + "/listing-tabs/<tab_id>/next", method="POST")(listing_tab_next)
    route(_prefix + "/listing-tabs/<tab_id>/specs", method="GET")(listing_tab_specs)


# ---- held seller-category tabs (ext_category_tab, 2026-12-06): as the listing tabs, never cached ----

def _category_tab_call(label, schema_cls, tab_id, impl):
    if not ext_category_tab.TAB_ID.match(tab_id or ""):
        return json_response({"error": f"Invalid category tab id {tab_id[:40]!r}: expected YYYYMMDD-HHMMSS-xxxx"}, 400)
    return call(label, schema_cls, impl)


def category_tab_open():
    return call("category-tabs", schemas.CategoryTabOpenSchema, ext_category_tab.open_tab)


def category_tab_page(tab_id):
    return _category_tab_call("category-tabs/page", schemas.CategoryTabPageSchema, tab_id,
                              lambda page: ext_category_tab.page(tab_id, page))


def category_tab_specs(tab_id):
    return _category_tab_call("category-tabs/specs", schemas.ListingTabSpecsSchema, tab_id,
                              lambda product: ext_category_tab.specs(tab_id, product))


def category_tab_close(tab_id):
    return _category_tab_call("category-tabs", schemas.ListingTabSchema, tab_id,
                              lambda: ext_category_tab.close(tab_id))


for _prefix in ("", "/" + SITE):
    route(_prefix + "/category-tabs", method="POST")(category_tab_open)
    route(_prefix + "/category-tabs/<tab_id>", method="DELETE")(category_tab_close)
    route(_prefix + "/category-tabs/<tab_id>/page", method="POST")(category_tab_page)
    route(_prefix + "/category-tabs/<tab_id>/specs", method="GET")(category_tab_specs)


# ---- the captcha the adapter waits on (read by scripts/captcha_watch.py) ----------------------

CAPTCHA_PATH = "/captcha"


def captcha():
    return json_response(ext_listing.captcha_state())


for _prefix in ("", "/" + SITE):
    route(_prefix + CAPTCHA_PATH, method="GET")(captcha)


@route("/", method="GET")
@route("/health", method="GET")
def health():
    return json_response({"status": "ok", "version": config.VERSION,
                          "endpoints": [p for p, *_ in ENDPOINTS] + list(LISTING_PATHS) + [CAPTCHA_PATH],
                          "extension": listing_jobs.extension_status()})
