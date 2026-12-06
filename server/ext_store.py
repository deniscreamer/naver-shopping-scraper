"""stores/page and stores/categories?live=true (BETA): a store's own page read
in the owner's Chrome through the adapter (extension/).

Why (2026-12-04): the owner reads store pages in his own Chrome;
/stores/categories can also use a page the owner saved by hand. Both routes use the validated Naver
destination and open it through a matching link in the owner's Google Sheet; the page is served
to his session as to any human visitor. A seller category (2026-12-06) is first looked up by its exact link in the
owner's taxonomy tab (NAVER_CATEGORY_SHEET_URL) and opened from there; a category not listed there is reached from
its store's link and the store page's menu, as before. A login gate ends the read;
interactive verification waits for the owner. DEVELOPMENT_RULES.md decision 2026-12-04.

The page's server-rendered state holds the store record, the category menu and some products
(parsers.parse_store_categories, parse_store_page_listing); the HTML is saved as local evidence.
"""
import os
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import ext_listing
import ext_product
import config
from cache import cached_call, forget
from ext_bridge import ExtError
from naver_shopping import api, parsers
from naver_shopping import cache_config as ttl
from naver_shopping.fetch import NOT_OPERATING_TITLE
from naver_shopping.refs import resolve_store, resolve_store_page, split_store_link
from scraper_errors import NotFound

OUTPUT_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "ext-store")
FULL_HTML = 8_000_000      # chars, as for a product page (ext_product)
RENDER_TRIES = 8           # page reads, RENDER_WAIT_S apart, until the store state is there
RENDER_WAIT_S = 2


def _sheet_url(read=config.store_sheet_url):
    try:
        return read()
    except ValueError as e:
        raise ext_product.AdapterError(f"adapter error: {e}") from e


def _entry_link(href):
    """Resolve an actual sheet anchor, never manufacture Google's signed redirect parameters."""
    if not isinstance(href, str):
        return None
    try:
        parsed = urlparse(href)
        if (parsed.scheme == "https" and parsed.hostname in ("www.google.com", "google.com")
                and parsed.path == "/url"):
            href = parse_qs(parsed.query).get("q", [""])[0]
            parsed = urlparse(href)
        if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port:
            return None
        link = resolve_store_page(href)
    except ValueError:
        return None
    # A product link or arbitrary subpath must not authorize its whole store.
    if parsed.path.rstrip("/") != urlparse(link).path:
        return None
    return link


def _find_link(links, store, exact=False):
    for row in links if isinstance(links, list) else []:
        href = row.get("href") if isinstance(row, dict) else None
        link = _entry_link(href)
        if link and (link == store if exact else resolve_store(link) == resolve_store(store)):
            return {"href": href, "link": link}
    return None


def _links(bridge, tab, source):
    """Wait for the sheet's same-origin frame; an unreadable list is never treated as permission to visit."""
    for attempt in range(RENDER_TRIES):
        if attempt:
            time.sleep(RENDER_WAIT_S)
        page = bridge.call("links", tabId=tab, sourceUrl=source) or {}
        if page.get("url") != source:
            raise ext_product.AdapterError("adapter error: store list unavailable (redirect or sign-in required)")
        links = page.get("links")
        if isinstance(links, list) and any(_entry_link(row.get("href")) for row in links if isinstance(row, dict)):
            return links
    raise ext_product.AdapterError("adapter error: store list unavailable or empty")


def _follow(bridge, tab, source, href):
    if not bridge.call("follow_link", tabId=tab, sourceUrl=source, url=href):
        raise ext_product.AdapterError("adapter error: the listed link was not followed")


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


def _sources(store, sheet):
    """(sheet, exact, via) to try in order. A category link looks for its own row in the taxonomy tab first."""
    out = [(sheet or _sheet_url(), False, "store_sheet")]
    if "/category/" in store and sheet is None:
        out.insert(0, (_sheet_url(config.category_sheet_url), True, "category_sheet"))
    return out


def read_page(bridge, store, out_dir, sheet=None):
    """Open the store's link in a tab of its own, read it (_read_store) and close that tab, whatever happened."""
    os.makedirs(out_dir, exist_ok=True)
    what = f"store {split_store_link(store)['slug']}"
    tab = entry = None
    try:
        # 2026-12-05: the owner's sheet has visible store links in its htmlview's same-origin frame.
        # Read it afresh, check the exact host/slug, then click the anchor already on that page.
        # 2026-12-06: the taxonomy tab lists category links (…/category/<id>, no cp: read as cp=1).
        for source, exact, via in _sources(store, sheet):
            tab = bridge.call("tab_open", url=source)["tabId"]
            entry = _find_link(_links(bridge, tab, source), store, exact)
            if entry is not None:
                sheet = source
                break
            bridge.call("tab_close", tabId=tab)
            tab = None
        if entry is None:
            raise NotFound(f"{what} is not in the store list")
        _follow(bridge, tab, sheet, entry["href"])
        landed = next((t.get("url") or "" for t in bridge.call("tabs") or [] if t.get("tabId") == tab), "")
        parsed = urlparse(landed)
        if parsed.hostname in ("google.com", "www.google.com") and parsed.path == "/url":
            _follow(bridge, tab, landed, entry["link"])
        page = _read_store(bridge, tab, store, out_dir)
        if resolve_store_page(page["url"]) != store:
            target = _find_link(_links(bridge, tab, page["url"]), store, exact=True)
            if target is None:
                raise NotFound(f"{what}: requested page has no matching link on the listed store page")
            _follow(bridge, tab, page["url"], target["href"])
            page = _read_store(bridge, tab, store, out_dir)
            if resolve_store_page(page["url"]) != store:
                raise ext_product.AdapterError(f"adapter error: {what}: the requested category did not open")
        return {**page, "opened_via": via}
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


def _read(store, sheet=None):
    slug = split_store_link(store)["slug"]
    out_dir = os.path.join(OUTPUT_ROOT, datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{slug}")
    page = ext_product.use_adapter(lambda bridge: read_page(bridge, store, out_dir, sheet))
    return {**page, "saved_to": out_dir, "read_at": _now()}


def store_page(store):
    """The /stores/page answer: the store, its categories, the products its page carries and the page itself.
    Never cached: every call reads the page."""
    page = _read(store)
    record = page["record"]
    listing = parsers.parse_store_page_listing(page["html"], is_category="/category/" in store)
    return {"store": record["store"], "link": store, "url": page["url"], "title": page["title"],
            "categories": record["results"], **listing, "opened_via": page["opened_via"],
            "html": page["html"], "saved_to": page["saved_to"], "read_at": page["read_at"]}


def _live_categories(store, sheet):
    page = _read(store, sheet)
    record = page["record"]
    return {"store": record["store"], "saved_at": None, "read_at": page["read_at"],
            "count": record["count"], "results": record["results"]}


def store_categories(store, live=False):
    """/stores/categories: the page the owner saved (no request to Naver), or with live=true the store's page now."""
    if not live:
        return api.store_categories(store)
    key = {"store": store, "sheet": _sheet_url()}
    result = cached_call("naver_shopping.store_categories_live", key, _live_categories, ttl.STORE_CATEGORIES_CACHE)
    if not result["count"]:                        # a page without its menu: answered, but the next call reads again
        forget("naver_shopping.store_categories_live", key)
    return result
