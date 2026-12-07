"""A held seller-category tab (BETA, the extension transport; the owner 2026-12-06): one seller's category listing,
opened from its own row of the taxonomy tab (ext_store.open_listing, `opened_via` category_sheet), kept open between
HTTP calls, turned page by page with its page buttons, its products read by a click on their cards in that same tab.
Routes: POST /category-tabs (open), POST /category-tabs/<id>/page, GET /category-tabs/<id>/specs, DELETE
/category-tabs/<id>.

Why (the owner, 2026-12-06): a product page is reached the way a shopper reaches it, by a click from the listing it
was found in; never by opening its link. The search listing has its held tab (ext_listing_tab); a shop sourced from
seller categories (Choux Candles: only the taxonomy tab's categories, never a search) has this one.

How it differs from the listing tab (live 2026-12-06, anj_artworks): a category card is a plain link
(<a href="/<store>/products/<id>">, twice per card: the photo and the title, no target), so a click opens the
product in the category tab itself; after the read the tab goes back (the adapter's `back`, extension 0.4.9) and,
when it came back to another page than the one held, the page buttons are clicked again (ext_store._turn_to).
Pages are buttons, not links: page N is reached by clicks from the page shown (ext_store._turn_to).

One session at a time and one adapter user, as the listing tab: it holds listing_jobs._adapter from open to close
(a listing job, a listing tab or a /products/specs read meanwhile answers 409 naming it). 410 (TabGone): the
session is gone (unknown id, its tab closed or no longer the category, an adapter error on it, a login gate). Walls
end the session, 503 `wall:`.
"""
import os
import secrets
import threading
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import ext_listing
import ext_listing_tab
import ext_product
import ext_store
import listing_jobs
from ext_bridge import ExtError
from naver_shopping import api, parsers
from naver_shopping.refs import split_product_link

OUTPUT_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "category-tabs")
TAB_ID = listing_jobs.JOB_ID
BACK_WAIT_MS = 45000

_lock = threading.Lock()     # the session's calls in turn: page / specs never wait (409), open / close do
_session = {}                # id, tab, link, page, opened (the page as opened: its state), shown, out_dir


class TabGone(ext_product.AdapterError):
    """The category tab session is gone: open a new one."""
    status = 410


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _category(link):
    """The category link without its query: https://smartstore.naver.com/<store>/category/<id>."""
    return link.split("?", 1)[0].split("#", 1)[0].rstrip("/")


def _end(why):
    """Close the session: every adapter tab, the holder text, the adapter lock. Under _lock; idempotent."""
    if not _session:
        return
    ext_listing.log(f"category tab {_session['id']} closed: {why}")
    bridge = listing_jobs._bridge
    if bridge is not None:
        ext_product._close_tabs(bridge)
    _session.clear()
    listing_jobs.holder = None
    listing_jobs._adapter.release()


def _gone(sid, why):
    _end(why)
    return TabGone(f"category tab {sid}: {why}; open a new one")


def _turn(sid):
    if not _lock.acquire(blocking=False):
        raise ext_product.AdapterBusy(f"category tab {sid} is busy with another call, retry when it is done")


def _url(bridge, tab):
    return next((t.get("url") or "" for t in bridge.call("tabs") or [] if t.get("tabId") == tab), None)


def _on_category(url):
    return url is not None and urlparse(url).path.rstrip("/") == urlparse(_session["link"]).path


def _live(sid):
    """The session's bridge and category tab, checked at the top of page / specs. -> (bridge, tab)."""
    if not _session or _session["id"] != sid:
        raise TabGone(f"category tab {sid} is gone (closed, replaced by a new one, or the server restarted); "
                      "open a new one")
    bridge = ext_listing_tab._bridge()
    tab = _session["tab"]
    try:
        url = _url(bridge, tab)
    except ExtError as e:
        raise _gone(sid, f"the adapter failed on the category tab ({e})")
    if url is None:
        raise _gone(sid, "the category tab was closed")
    if not _on_category(url):
        raise _gone(sid, f"the category tab is no longer the category ({url[:80]})")
    return bridge, tab


def _answer(page):
    listing = parsers.parse_store_page_listing(page.get("listing_html") or page["html"], is_category=True)
    return {"id": _session["id"], "link": _session["link"], "page": _session["page"],
            "opened_via": page.get("opened_via", "category_sheet"), **listing}


def open_tab(store):
    """A new session on the seller category `store` (its taxonomy-tab row; a previous session is closed first)
    -> the page the link asks for (cp, 1 without it)."""
    with _lock:
        _end("replaced by a new open")
        if "/category/" not in store:
            raise ValueError("store: a seller category link (<store link>/category/<id>), as in the taxonomy tab")
        bridge = ext_listing_tab._bridge()
        if not listing_jobs._adapter.acquire(blocking=False):
            raise ext_product.AdapterBusy(f"the adapter is busy ({listing_jobs.who()}), retry when it is done")
        sid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        out_dir = os.path.join(OUTPUT_ROOT, sid)
        _session.update(id=sid, tab=None, link=_category(store), page=ext_store._wanted_page(store), opened=None,
                        out_dir=out_dir)
        listing_jobs.holder = f"category tab {sid} (since {_now()}); free it with DELETE /category-tabs/{sid}"
        try:
            ext_product._close_tabs(bridge)      # orphans of an earlier session or read
            ext_product._home.pop("tab", None)
            tab, page = ext_store.open_listing(bridge, store, out_dir)
            _session["tab"] = tab
            if page["opened_via"] != "category_sheet":
                raise ext_product.AdapterError(
                    f"adapter error: {_session['link']} has no row of its own in the taxonomy tab "
                    "(NAVER_CATEGORY_SHEET_URL): a category tab opens only from it")
            _session.update(opened=page, shown=page)
            ext_listing.log(f"category tab {sid} open on {_session['link']}: tab {tab}, page {_session['page']}")
            return _answer(page)
        except Exception as e:                   # never half-open: tabs, holder, adapter freed
            _end(f"open failed: {type(e).__name__}: {e}")
            raise


def _go_to(bridge, tab, sid, want, current):
    """Click the page buttons from page `current` to `want` -> the page read (ext_store._turn_to)."""
    try:
        page = ext_store._turn_to(bridge, tab, _session["link"], want, _session["opened"], _session["out_dir"],
                                  current=current)
    except ext_listing.LoginGate as e:
        raise _gone(sid, f"a login gate on page {want} ({e})")
    except ext_product.PageBlocked:
        _end(f"a wall on page {want}")
        raise
    except ExtError as e:
        raise _gone(sid, f"the adapter failed on the category tab ({e})")
    _session.update(page=want, shown=page)
    return page


def page(sid, page):
    """The category's page `page` (1-based), turned to from the page held."""
    _turn(sid)
    try:
        bridge, tab = _live(sid)
        if page == _session["page"]:
            return _answer(_session["shown"])
        return _answer(_go_to(bridge, tab, sid, page, _session["page"]))
    finally:
        _lock.release()


def _shown_page(url):
    """The category page an address shows: its own paging (live 2026-12-06, anj_artworks: page 2 after the button
    click is ...?st=POPULAR&dt=IMAGE&page=2&size=40), or the taxonomy tab's cp, 1 without either."""
    asked = parse_qs(urlparse(url or "").query)
    for key in ("page", "cp"):
        value = (asked.get(key) or [""])[0]
        if value.isdigit() and int(value) > 0:
            return int(value)
    return 1


def _back(bridge, tab, sid):
    """After a product read in the category tab: back to the category, then to the page held when it came back to
    another one (the page's address says which: cp, 1 without it)."""
    try:
        bridge.call("back", tabId=tab)
        bridge.call("wait_load", tabId=tab, timeoutMs=BACK_WAIT_MS)
        ext_listing.pause(1.5, 3)
        url = _url(bridge, tab)
    except ExtError as e:
        raise _gone(sid, f"going back to the category failed ({e})")
    if not _on_category(url):
        raise _gone(sid, f"going back did not reach the category ({(url or '')[:80]})")
    shown = _shown_page(url)
    if shown != _session["page"]:
        ext_listing.log(f"category tab {sid}: back on page {shown}, turning to page {_session['page']}")
        _go_to(bridge, tab, sid, _session["page"], shown)


def specs(sid, product):
    """The /products/specs answer for `product`, its card clicked in the session's category tab (no search), then
    back to the category."""
    _turn(sid)
    try:
        bridge, tab = _live(sid)
        try:
            details = api.product_details(product)   # as the listing tab: before the click, a gate tolerated
        except Exception as e:
            if not api.login_gated(e):
                raise
            gate, details = e, None
        product_id = details["id"] if details else split_product_link(product)["id"]
        out_dir = os.path.join(ext_product.OUTPUT_ROOT, datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{product_id}")
        os.makedirs(out_dir, exist_ok=True)
        started = time.monotonic()
        what = f"the category {_session['link']} page {_session['page']}"
        opened = {}
        try:
            try:
                selector = (ext_product._card(bridge, tab, product_id)
                            or ext_listing_tab._seek_card(bridge, tab, product_id))
            except ExtError as e:
                raise _gone(sid, f"the adapter failed on the category tab ({e})")
            if not selector:
                raise ext_product.CardMissing(f"product {product_id} has no card in {what}")
            page = ext_product._read_card(bridge, tab, product_id, selector, what, out_dir, opened, steady=True)
        except ext_listing.LoginGate as e:
            raise _gone(sid, f"a login gate on product {product_id} ({e})")
        except ext_product.PageBlocked as e:
            _end(f"a wall on product {product_id}")
            raise ext_product.PageBlocked(f"{e}; the category tab is closed")
        except ExtError as e:
            if opened.get("page_tab") in (None, tab):
                raise _gone(sid, f"the adapter failed on the category tab ({e})")
            raise ext_product._adapter_error(product_id, e)
        finally:
            if _session.get("id") == sid:
                ext_product._close_tabs(bridge, keep=tab)          # a card that opened a tab of its own
                try:
                    here = _url(bridge, tab)
                except ExtError:
                    here = None
                if here is not None and "/products/" in urlparse(here).path:
                    _back(bridge, tab, sid)
        ext_product._read_log(product_id, started, selector, page)
        api.remember_store_from_page(page.get("html"))
        if details is None:
            try:
                details = api.product_details(product)
            except Exception as e:
                raise gate if api.login_gated(e) else e
        return ext_product._specs_tail(details, page, None, out_dir)
    finally:
        _lock.release()


def close(sid):
    """End the session (idempotent: an unknown id is answered closed too)."""
    with _lock:
        if _session.get("id") == sid:
            _end("closed by the caller")
    return {"id": sid, "closed": True}
