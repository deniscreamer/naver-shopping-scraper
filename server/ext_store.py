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
import json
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
# 2026-12-06: a seller category's pages are buttons (no link to ?cp=N): page N is reached by clicking them on page 1
# and its cards come from the page's own products answer, /v2/channels/<channel>/categories/<id>/products?page=N
# (smartstore main.js, 2026-12-01 build; copied by extension/capture_main.js 0.4.8+)
# (live 2026-12-06, anj_artworks: <a href="#" role="menuitem" data-shp-area-id="pgn" data-shp-contents-id="2">2</a>)
PAGE_BUTTON = '[role="menuitem"][data-shp-area-id="pgn"][data-shp-contents-id="{n}"]'
PRODUCTS_ANSWER = "/categories/"
ANSWER_TRIES = 10          # RENDER_WAIT_S apart, for the clicked page's products answer
BUTTON_TRIES = 5           # looks for the page buttons, a wheel down between them
BUTTON_WHEEL_DY = 1500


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


def _wanted_page(store):
    """The category page a link asks for (cp), 1 for a store or a category's first page."""
    if "/category/" not in store:
        return 1
    page = parse_qs(urlparse(store).query).get("cp", ["1"])[0]
    return int(page) if page.isdigit() and int(page) > 0 else 1


def _first_page(store):
    return store.split("?", 1)[0] + "?cp=1"


def _listing_answer(captures, n):
    """The category listing of page n in the captured answers, or None: a dict with simpleProducts whose page is n."""
    def find(node):
        if isinstance(node, dict):
            if isinstance(node.get("simpleProducts"), list):
                yield node
            for value in node.values():
                yield from find(value)
        elif isinstance(node, list):
            for value in node:
                yield from find(value)
    for capture in captures:
        if PRODUCTS_ANSWER not in (capture.get("url") or "") or capture.get("status") != 200:
            continue
        try:
            body = json.loads(capture.get("body") or "")
        except ValueError:
            continue
        asked = parse_qs(urlparse(capture["url"]).query)
        for listing in find(body):
            page = listing.get("page")
            if page is None:
                page = asked.get("page", [None])[0]
            if str(page) == str(n):
                # the API answer has no pageSize (live 2026-12-06): it is the request's own pageSize
                size = listing.get("pageSize") or asked.get("pageSize", [None])[0]
                return {**listing, "pageSize": size} if size is not None else listing
    return None


def _buttons(bridge, tab, numbers):
    """The page buttons among `numbers` in sight, in their order. None at first (live 2026-12-06: right after a Back
    from a product page the listing renders again): wheel down towards the buttons under the cards and look again."""
    for attempt in range(BUTTON_TRIES):
        if attempt:
            bridge.call("scroll", tabId=tab, dy=BUTTON_WHEEL_DY)
            time.sleep(RENDER_WAIT_S)
        seen = [n for n in numbers
                if (bridge.call("query", tabId=tab, selector=PAGE_BUTTON.format(n=n)) or {}).get("visible")]
        if seen:
            return seen
    return []


def _turn_to(bridge, tab, store, want, page, out_dir, current=1):
    """From the category's page `current` in the tab (1: as opened), click its page buttons to page `want` (straight
    to it when its button is in sight, else the one in sight nearest to it) and take that page's listing from the
    products answer. -> the page with `listing_html`: the opened page's state carrying page `want`'s listing
    (parsers.parse_store_page_listing reads it)."""
    what = f"store {split_store_link(store)['slug']}: page {want}"
    bridge.call("captures", tabId=tab, pattern=PRODUCTS_ANSWER)         # the shown page's own answers: dropped
    listing = None
    for _ in range(max(want, current)):
        ahead = range(want, current, -1) if want > current else range(want, current)
        seen = _buttons(bridge, tab, ahead)
        if not seen:
            raise ext_product.AdapterError(f"adapter error: {what}: no page button in sight after page {current}")
        _check(bridge, tab, what, out_dir)
        bridge.call("click", tabId=tab, selector=PAGE_BUTTON.format(n=seen[0]))
        current, got = seen[0], list[dict]()
        for attempt in range(ANSWER_TRIES):
            time.sleep(RENDER_WAIT_S)
            got += bridge.call("captures", tabId=tab, pattern=PRODUCTS_ANSWER) or []
            listing = _listing_answer(got, current)
            if listing is not None:
                break
        with open(os.path.join(out_dir, f"page-{current}-answers.json"), "w", encoding="utf-8") as f:
            json.dump(got, f, ensure_ascii=False)                       # local evidence, gitignored
        if current == want:
            break
    _check(bridge, tab, what, out_dir)
    if listing is None or current != want:
        raise ext_product.AdapterError(f"adapter error: {what}: its products answer did not come (saved to "
                                       f"{out_dir})")
    state = {**parsers.parse_state(page["html"]), "categoryProducts": listing}
    landed = next((t.get("url") or "" for t in bridge.call("tabs") or [] if t.get("tabId") == tab), "")
    return {**page, "url": landed or store, "listing_html": "window.__PRELOADED_STATE__=" + json.dumps(state)}


def read_page(bridge, store, out_dir, sheet=None):
    """Open the store's link in a tab of its own, read it (_read_store) and close that tab, whatever happened. Page 2+
    of a category: its page 1 is opened and the page buttons clicked (_turn_to)."""
    tab = None
    try:
        tab, page = open_listing(bridge, store, out_dir, sheet)
        return page
    finally:
        if tab is not None:
            try:
                bridge.call("tab_close", tabId=tab)
            except ExtError:
                pass


def open_listing(bridge, store, out_dir, sheet=None):
    """read_page's opening and read, the tab kept open -> (tab, page); the tab is closed when the opening fails
    (ext_category_tab holds it between calls, 2026-12-06)."""
    os.makedirs(out_dir, exist_ok=True)
    what = f"store {split_store_link(store)['slug']}"
    want, asked = _wanted_page(store), store
    tab = entry = None
    try:
        # 2026-12-05: the owner's sheet has visible store links in its htmlview's same-origin frame.
        # Read it afresh, check the exact host/slug, then click the anchor already on that page.
        # 2026-12-06: the taxonomy tab lists category links (…/category/<id>, no cp: read as cp=1); page 2+ of such a
        # category opens its row (page 1) and clicks the page buttons (_turn_to). Elsewhere a cp link is read as is.
        for source, exact, via in _sources(asked, sheet):
            store = _first_page(asked) if want > 1 and via == "category_sheet" else asked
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
        if store != asked:
            page = _turn_to(bridge, tab, asked, want, page, out_dir)
        return tab, {**page, "opened_via": via}
    except BaseException as e:
        if tab is not None:
            try:
                bridge.call("tab_close", tabId=tab)
            except ExtError:
                pass
        if isinstance(e, ext_listing.LoginGate):
            raise ext_product.PageBlocked(f"wall: {what}: a login gate ({e})")
        if isinstance(e, ExtError):
            raise ext_product.adapter_error(what, e)
        raise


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
    listing = parsers.parse_store_page_listing(page.get("listing_html") or page["html"],
                                               is_category="/category/" in store)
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
