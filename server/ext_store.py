"""stores/page and stores/categories?live=true (BETA): a store's own page read
in the owner's Chrome through the adapter (extension/).

Why (2026-12-04): the owner reads store pages in his own Chrome, the browser he is logged in with;
/stores/categories can also use a page the owner saved by hand. Both routes use the validated Naver
destination and open it through the owner's Google link, his usual entry to the store; the page is served
to his session as to any human visitor. A login gate ends the read;
interactive verification waits for the owner. DEVELOPMENT_RULES.md decision 2026-12-04.

The page's server-rendered state holds the store record, the category menu and some products
(parsers.parse_store_categories, parse_store_page_listing); the HTML is saved as local evidence.
"""
import os
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

import ext_listing
import ext_product
from cache import cached_call, forget
from ext_bridge import ExtError
from naver_shopping import api, parsers
from naver_shopping import cache_config as ttl
from naver_shopping.fetch import NOT_OPERATING_TITLE
from naver_shopping.refs import split_store_link
from scraper_errors import NotFound

OUTPUT_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "ext-store")
FULL_HTML = 8_000_000      # chars, as for a product page (ext_product)
RENDER_TRIES = 8           # page reads, RENDER_WAIT_S apart, until the store state is there
RENDER_WAIT_S = 2


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _check(bridge, tab, what, out_dir):
    """Naver's maintenance page (K-21) passes in minutes and is told by the tab's URL first, as ext_product._land does;
    then the walls."""
    tab_url = next((t.get("url") or "" for t in bridge.call("tabs") or [] if t.get("tabId") == tab), "")
    if "/web/maintenance/" in tab_url:
        raise ext_product.AdapterError(f"naver error page: {what}: {tab_url[:80]}")
    if not ext_listing.check(bridge, tab, "store", out_dir):
        raise ext_product.PageBlocked(f"wall: {what}: an access restriction, or verification not answered")


def _read_store(bridge, tab, store, out_dir):
    """The opened tab -> {url, title, html, record}. Walls are checked before every read and after the last: one that shows up while
    the page renders is a wall, never an "adapter error:" a caller may retry."""
    what = f"store {split_store_link(store)['slug']}"
    url = None
    for attempt in range(RENDER_TRIES):
        if attempt:
            time.sleep(RENDER_WAIT_S)
        _check(bridge, tab, what, out_dir)
        page = bridge.call("page", tabId=tab, headChars=FULL_HTML) or {}
        url, title, html = page.get("url") or "", page.get("title") or "", page.get("html") or ""
        if "nid.naver.com" in url:                 # redirected between the check and the read
            raise ext_listing.LoginGate(url[:120])
        if NOT_OPERATING_TITLE in title:
            raise NotFound(f"{what} not found")
        with open(os.path.join(out_dir, "store.html"), "w", encoding="utf-8") as f:   # local evidence, gitignored
            f.write(html)
        record = parsers.parse_store_categories(html)
        if record is not None:
            return {"url": url, "title": title, "html": html,
                    "record": api.check_same_store(store, record, f"the page {url}")}
    _check(bridge, tab, what, out_dir)
    raise ext_product.AdapterError(f"adapter error: {what}: no store data on {url} (saved to {out_dir}); not "
                                   "rendered, or the page layout changed")


def read_page(bridge, store, out_dir):
    """Open the store's link in a tab of its own, read it (_read_store) and close that tab, whatever happened."""
    os.makedirs(out_dir, exist_ok=True)
    what = f"store {split_store_link(store)['slug']}"
    query = urlencode({"q": store, "sa": "D", "source": "editors", "ust": "1796391601675086",
                       "usg": "AOvVaw0g1MmamsT1BETAFEzSfX0_"})
    tab = None
    try:
        notice = "https://www.google.com/url?" + query
        tab = bridge.call("tab_open", url=notice)["tabId"]
        # 2026-12-04: Google displayed a redirect notice for cellardoor on the owner's second machine.
        if any(t.get("tabId") == tab and t.get("url") == notice for t in bridge.call("tabs") or []):
            bridge.call("follow_link", tabId=tab, sourceUrl=notice, url=store)
        return _read_store(bridge, tab, store, out_dir)
    except ext_listing.LoginGate as e:
        raise ext_product.PageBlocked(f"wall: {what}: a login gate ({e})")
    except ExtError as e:
        raise ext_product.adapter_error(what, e)
    finally:
        if tab is not None:
            try:
                bridge.call("tab_close", tabId=tab)
            except ExtError:
                pass


def _read(store):
    slug = split_store_link(store)["slug"]
    out_dir = os.path.join(OUTPUT_ROOT, datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{slug}")
    page = ext_product.use_adapter(lambda bridge: read_page(bridge, store, out_dir))
    return {**page, "saved_to": out_dir, "read_at": _now()}


def store_page(store):
    """The /stores/page answer: the store, its categories, the products its page carries and the page itself.
    Never cached: every call reads the page."""
    page = _read(store)
    record = page["record"]
    listing = parsers.parse_store_page_listing(page["html"], is_category="/category/" in store)
    return {"store": record["store"], "link": store, "url": page["url"], "title": page["title"],
            "categories": record["results"], **listing,
            "html": page["html"], "saved_to": page["saved_to"], "read_at": page["read_at"]}


def _live_categories(store):
    page = _read(store)
    record = page["record"]
    return {"store": record["store"], "saved_at": None, "read_at": page["read_at"],
            "count": record["count"], "results": record["results"]}


def store_categories(store, live=False):
    """/stores/categories: the page the owner saved (no request to Naver), or with live=true the store's page now."""
    if not live:
        return api.store_categories(store)
    key = {"store": store}
    result = cached_call("naver_shopping.store_categories_live", key, _live_categories, ttl.STORE_CATEGORIES_CACHE)
    if not result["count"]:                        # a page without its menu: answered, but the next call reads again
        forget("naver_shopping.store_categories_live", key)
    return result
