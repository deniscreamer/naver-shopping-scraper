"""Offline tests for the held listing tab (ext_listing_tab.py, routes /listing-tabs): a fake Chrome with a listing tab,
cards that open product tabs and the page's own batch answers (the real fixtures composite_search_page.html and
composite_answer.json) stands in for the adapter. Also the two read paths of ext_product._read_card: the search tab
(read_page) and the listing tab keep their own tab. No network, no browser.

    python -m pytest server/test_ext_listing_tab.py -q
"""
import json
import os
import re
import threading

import pytest

import ext_listing
import ext_listing_tab
import ext_product
import listing_jobs
from naver_shopping import api, composite
from test_listing_jobs import call

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "naver_shopping", "fixtures")
SEARCH_URL = "https://search.shopping.naver.com/ns/search?query=q"
SORTED_URL = SEARCH_URL + "&sort=REVIEW"                   # the listing tab after the 리뷰 많은순 click
FIRST = ["8450665186", "8958060680", "13825089403"]           # composite_search_page.html: total 4385, hasMore
SECOND = ["12975257923", "7506388758", "10649210920", "12679637072"]   # composite_answer.json


def read(name):
    with open(os.path.join(FX, name), encoding="utf-8") as f:
        return f.read()


def answer(has_more=True, status=200):
    body = json.loads(read("composite_answer.json"))
    body["data"]["hasMore"] = has_more
    return {"url": "https://search.shopping.naver.com/ns/v1/search/paged-composite-cards?cursor=x", "status": status,
            "body": json.dumps(body)}


def sorted_first(status=200):
    """The page's own answer after the 리뷰 많은순 click (probed 2026-11-21): the first batch, sort=RECOMMEND_REVIEW
    (here the HTML fixture's own first batch, so the products are FIRST)."""
    batch = composite.first_batch(read("composite_search_page.html"))
    return {"url": "https://search.shopping.naver.com/ns/v1/search/paged-composite-cards?cursor=1&pageSize=50&query=q"
                   "&sort=RECOMMEND_REVIEW", "status": status, "body": json.dumps({"data": batch})}


class Chrome:
    """A fake adapter: tabs, a listing tab whose scroll hands out the queued batch answers, cards that open
    product tabs (opens[pid]: the URLs the next clicks land on), product pages with the Honma 상품정보 list."""
    def __init__(self):
        self.connected = True
        self.tabs, self.next_id, self.ops = {}, 100, []
        self.scrolls = []           # per scroll: the answers the page fetches
        self.waiting = []           # answers fetched, not yet copied out
        self.cards = set(FIRST + SECOND)
        self.opens = {}             # pid -> [url, ...] for the next clicks; default its own product page
        self.in_tab = set()         # pids whose card opens in the listing tab itself
        self.nothing = set()        # pids whose card opens nothing (no new tab, the listing tab stays)
        self.product_html = read("pdp_specs_honma.html")
        self.hold = None            # an Event a click waits on (a call left running)
        self.sort_button = True     # the 리뷰 많은순 button is drawn
        self.on_sort = [sorted_first()]   # what the page fetches after a click on it

    def wait_connected(self, timeout=None):
        return self.connected

    def open(self, url):
        self.next_id += 1
        self.tabs[self.next_id] = url
        return self.next_id

    def call(self, op, **a):
        self.ops.append((op, a.get("tabId"), a.get("selector") or a.get("dy")))
        tab = a.get("tabId")
        if op == "tabs":
            return [{"tabId": t, "url": u} for t, u in self.tabs.items()]
        if op == "tab_close":
            self.tabs.pop(tab, None)
            return True
        if op in ("wait_load",):
            return True
        if op == "screenshot":
            return "data:image/png;base64,AAAA"
        if op == "page":
            url = self.tabs.get(tab, "")
            html = read("composite_search_page.html") if "search.shopping" in url else self.product_html
            return {"url": url, "title": "t", "html": html}
        if op == "scroll":
            if self.scrolls:
                self.waiting += self.scrolls.pop(0)
            return True
        if op == "captures":
            if a["pattern"] != ext_listing.LISTING:
                return []
            hit, self.waiting = self.waiting, []
            return hit
        if op == "query" and "sort_" in a["selector"]:
            return {"count": 1, "visible": self.sort_button}
        if op == "click" and "sort_" in a["selector"]:            # the page routes and fetches its sorted first batch
            self.tabs[tab] += "&sort=REVIEW"
            self.waiting += self.on_sort
            return {"x": 895, "y": 144, "newTabId": None}
        if op == "query":
            pid = re.search(r"/products/(\d+)", a["selector"])
            if pid is None:
                return {"count": 0}
            here = pid.group(1) in self.cards
            return {"count": int(here), "visible": here, "rect": {"x": 768, "y": 300} if here else None}
        if op == "click":
            if self.hold is not None:
                self.hold.wait(5)
            pid = re.search(r"/products/(\d+)", a["selector"]).group(1)
            queued = self.opens.get(pid) or []
            url = queued.pop(0) if queued else f"https://smartstore.naver.com/shop/products/{pid}"
            if pid in self.nothing:
                return {}
            if pid in self.in_tab:
                self.tabs[tab] = url
                return {}
            return {"newTabId": self.open(url)}
        raise AssertionError(op)

    def count(self, op):
        """Ops of the products (the one sort click of an open is not counted)."""
        return sum(o == op and "sort_" not in str(sel) for o, _, sel in self.ops)


def details(product):
    pid = product.rsplit("/", 1)[1]
    return {"id": pid, "name": f"상품 {pid}", "link": product,
            "category": {"id": "50002788", "name": "풀세트", "path": [], "path_ids": []},
            "brand": None, "manufacturer": None, "model_name": None, "notice": None}


@pytest.fixture
def chrome(monkeypatch, tmp_path):
    b = Chrome()

    def open_search(bridge, query, out_dir, summary=None):
        return bridge.open(SEARCH_URL), None
    monkeypatch.setattr(listing_jobs, "_bridge", b)
    monkeypatch.setattr(listing_jobs, "_jobs", {})
    monkeypatch.setattr(listing_jobs, "OUTPUT_ROOT", str(tmp_path / "listings"))
    monkeypatch.setattr(ext_listing_tab, "OUTPUT_ROOT", str(tmp_path / "tabs"))
    monkeypatch.setattr(ext_product, "OUTPUT_ROOT", str(tmp_path / "product"))
    monkeypatch.setattr(ext_listing, "open_search", open_search)
    monkeypatch.setattr(ext_listing, "pause", lambda a, b: None)
    monkeypatch.setattr(ext_listing, "notify", lambda *a, **k: None)
    monkeypatch.setattr(ext_listing_tab, "notify", lambda *a, **k: None)
    monkeypatch.setattr(ext_listing, "SCROLLS_PER_BATCH", 3)
    monkeypatch.setattr(ext_listing, "HUMAN_WAIT_S", 0)
    monkeypatch.setattr(ext_product.time, "sleep", lambda s: None)
    monkeypatch.setattr(ext_product, "ANSWER_TRIES", 1)
    monkeypatch.setattr(api, "product_details", details)
    ext_product._home.clear()
    yield b
    with ext_listing_tab._lock:
        ext_listing_tab._end("test over")
    ext_product._home.clear()
    assert listing_jobs.holder is None and not listing_jobs._adapter.locked()


def link(pid):
    return f"https://smartstore.naver.com/shop/products/{pid}"


def opened(chrome):
    status, tab = call("POST", "/listing-tabs", query="남성 골프채 풀세트")
    assert status == 200, tab
    return tab


# ---- open / next / close ---------------------------------------------------------------

def test_open_answers_the_first_batch_and_holds_the_adapter(chrome):
    tab = opened(chrome)
    assert tab["batch"] == 1 and tab["has_more"] is True and tab["total"] == 4385
    assert tab["query"] == "남성 골프채 풀세트"
    assert [r["product_id"] for r in tab["results"]] == FIRST
    assert tab["results"][0]["batch"] == 1 and tab["results"][0]["query"] == "남성 골프채 풀세트"
    assert ext_listing_tab.TAB_ID.match(tab["id"])
    status, body = call("POST", "/listings", query="q")                           # a listing job: busy, says who
    assert status == 409 and f"listing tab {tab['id']}" in body["error"] and "DELETE" in body["error"]
    status, body = call("GET", "/products/specs", product=link(FIRST[0]))           # a product read: busy
    assert status == 409 and f"listing tab {tab['id']}" in body["error"]
    assert call("DELETE", f"/listing-tabs/{tab['id']}") == (200, {"id": tab["id"], "closed": True})
    assert not chrome.tabs and listing_jobs.holder is None and not listing_jobs._adapter.locked()
    assert call("DELETE", f"/naver-shopping/listing-tabs/{tab['id']}")[0] == 200       # idempotent


def test_open_sorts_by_reviews_and_drops_the_unsorted_answers(chrome):
    """The owner 2026-11-21: the listing is read sorted by 리뷰 많은순. The answers of the page's own load (unsorted)
    are dropped, the first batch is the answer to the sort click, and the tab's URL carries sort=REVIEW."""
    unsorted = answer()
    chrome.waiting = [unsorted]                                     # fetched by the page while it loaded
    tab = opened(chrome)
    assert [r["product_id"] for r in tab["results"]] == FIRST and tab["total"] == 4385
    assert [o for o in chrome.ops if o[0] == "click"] == [("click", 101, 'button[aria-labelledby="sort_REVIEW"]')]
    assert chrome.tabs[101].endswith("&sort=REVIEW")
    chrome.scrolls = [[answer(has_more=False)]]
    status, b2 = call("POST", f"/listing-tabs/{tab['id']}/next")
    assert status == 200 and [r["product_id"] for r in b2["results"]] == SECOND     # not the dropped unsorted one


@pytest.mark.parametrize("change, status, words", [
    ("no_button", 503, "no sort button REVIEW"),
    ("no_answer", 503, "no batch sorted by REVIEW"),
    ("refused", 503, "sorted batch refused: HTTP 418"),
])
def test_open_without_the_sorted_listing_fails_and_frees_the_adapter(chrome, monkeypatch, change, status, words):
    """Never the unsorted listing in its place: no button (layout), no sorted answer, a refused one."""
    monkeypatch.setattr(ext_listing, "SORT_WAIT_S", 1)
    if change == "no_button":
        chrome.sort_button = False
    elif change == "no_answer":
        chrome.on_sort = [answer()]                                 # an answer without the sort: not taken
    else:
        chrome.on_sort = [sorted_first(status=418)]
    got, body = call("POST", "/listing-tabs", query="q")
    assert got == status and words in body["error"], body
    assert not chrome.tabs and listing_jobs.holder is None and not listing_jobs._adapter.locked()


def test_open_is_busy_while_a_read_holds_the_adapter(chrome):
    assert listing_jobs._adapter.acquire(blocking=False)
    try:
        status, body = call("POST", "/listing-tabs", query="q")
        assert status == 409 and "another product page read" in body["error"] and listing_jobs.holder is None
    finally:
        listing_jobs._adapter.release()


def test_a_new_open_closes_the_old_session_and_orphan_tabs(chrome):
    first = opened(chrome)
    orphan = chrome.open("https://smartstore.naver.com/shop/products/1")
    ext_product._home["tab"] = orphan
    second = opened(chrome)
    assert second["id"] != first["id"] and orphan not in chrome.tabs and not ext_product._home
    assert list(chrome.tabs.values()) == [SORTED_URL]                                   # only the new listing tab
    assert call("POST", f"/listing-tabs/{first['id']}/next")[0] == 410


def test_next_takes_pending_batches_first_then_ends_without_scrolling(chrome):
    tab = opened(chrome)
    chrome.scrolls = [[answer(), answer(has_more=False), answer(has_more=False)]]     # one scroll, three answers
    status, b2 = call("POST", f"/listing-tabs/{tab['id']}/next")
    assert status == 200 and b2["batch"] == 2 and b2["has_more"] and [r["product_id"] for r in b2["results"]] == SECOND
    scrolls = chrome.count("scroll")
    status, b3 = call("POST", f"/listing-tabs/{tab['id']}/next")
    assert status == 200 and b3["batch"] == 3 and b3["has_more"] is False and b3["total"] == 4385
    status, after = call("POST", f"/listing-tabs/{tab['id']}/next")                   # the end: the repeat dropped
    assert status == 200 and after["has_more"] is False and after["results"] == [] and after["batch"] == 3
    assert chrome.count("scroll") == scrolls                                         # no scroll after the end


def test_a_stall_or_a_refused_batch_ends_the_session(chrome):
    tab = opened(chrome)
    status, body = call("POST", f"/listing-tabs/{tab['id']}/next")                     # no answer while hasMore
    assert status == 503 and body["error"].startswith("wall:") and "stalled" in body["error"]
    assert call("POST", f"/listing-tabs/{tab['id']}/next")[0] == 410 and not listing_jobs._adapter.locked()
    tab = opened(chrome)
    chrome.scrolls = [[answer(status=418)]]
    status, body = call("POST", f"/listing-tabs/{tab['id']}/next")
    assert status == 503 and body["error"].startswith("wall:") and "refused" in body["error"]
    assert chrome.count("scroll") == 2 * 3 + 1                                       # never scrolled again
    assert call("POST", f"/listing-tabs/{tab['id']}/next")[0] == 410


def test_a_refused_batch_keeps_its_url_and_body_head_and_names_the_first_batch(chrome):
    # 2026-11-29: since 2026-11-28 a sorted first batch of 50 cards was refused its batch 2 (418); the refused
    # answer's URL (without request context), status and body head
    # distinguish a page-2 refusal from an access restriction
    tab = opened(chrome)
    refused = answer(status=418)
    refused["body"] = "<html><title>x</title><body>쇼핑 서비스 접속이 일시적으로   제한되었습니다</body></html>"
    chrome.scrolls = [[refused]]
    status, body = call("POST", f"/listing-tabs/{tab['id']}/next")
    assert status == 503 and "batch 2 refused: HTTP 418 (first batch " in body["error"]
    detail = json.load(open(os.path.join(ext_listing_tab.OUTPUT_ROOT, tab["id"], "refused.json"), encoding="utf-8"))
    assert detail["url"] == "/ns/v1/search/paged-composite-cards?cursor=x" and detail["status"] == 418
    assert detail["body_head"] == "x 쇼핑 서비스 접속이 일시적으로 제한되었습니다" and detail["batch"] == 2
    assert detail["first"]["url"].endswith("sort=RECOMMEND_REVIEW") and detail["first"]["cards"] > 0
    assert detail["captures"] == [{"url": detail["url"], "status": 418}]


def test_refused_detail_keeps_no_scheme_or_host_and_cuts_the_body():
    long = {"url": "https://search.shopping.naver.com/ns/v1/x?a=1", "status": 418, "body": "<p>" + "가" * 500 + "</p>"}
    d = ext_listing.refused_detail(long, [long])
    assert d["url"] == "/ns/v1/x?a=1" and d["body_len"] == 507 and len(d["body_head"]) == ext_listing.BODY_HEAD


def test_a_ban_while_scrolling_ends_the_session(chrome, monkeypatch):
    tab = opened(chrome)
    monkeypatch.setattr(chrome, "product_html", "접속이 일시적으로 제한")

    def banned(op, **a):
        if op == "page" and a.get("tabId") == min(chrome.tabs):
            return {"url": SEARCH_URL, "html": "접속이 일시적으로 제한"}
        return Chrome.call(chrome, op, **a)
    monkeypatch.setattr(chrome, "call", banned)
    status, body = call("POST", f"/listing-tabs/{tab['id']}/next")
    assert status == 503 and body["error"].startswith("wall:") and "while scrolling" in body["error"]
    assert not listing_jobs._adapter.locked()


def test_unknown_and_bad_ids(chrome):
    assert call("POST", "/listing-tabs/20261114-000000-abcd/next")[0] == 410
    assert call("GET", "/listing-tabs/20261114-000000-abcd/specs", product=link(FIRST[0]))[0] == 410
    assert call("POST", "/listing-tabs/not-an-id/next")[0] == 400
    assert call("POST", "/listing-tabs")[0] == 400                                     # query is required
    tab = opened(chrome)
    assert call("POST", f"/listing-tabs/{tab['id']}/next", x="1")[0] == 400            # unknown param
    assert call("GET", f"/listing-tabs/{tab['id']}/specs")[0] == 400                   # product is required


def test_the_listing_tab_checked_before_every_call(chrome):
    tab = opened(chrome)
    chrome.connected = False
    status, body = call("POST", f"/listing-tabs/{tab['id']}/next")
    assert status == 503 and "not connected" in body["error"]                          # the session lives
    chrome.connected = True
    listing = min(chrome.tabs)
    chrome.tabs[listing] = "https://www.naver.com/"
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))
    assert status == 410 and "no longer a search page" in body["error"] and not chrome.tabs
    tab = opened(chrome)
    chrome.tabs.clear()                                                                 # the owner closed it
    assert call("POST", f"/listing-tabs/{tab['id']}/next")[0] == 410 and not listing_jobs._adapter.locked()


def test_an_adapter_error_on_the_listing_tab_is_gone(chrome, monkeypatch):
    tab = opened(chrome)

    def broken(op, **a):
        if op == "scroll":
            raise ext_listing_tab.ExtError("tab 101 is not ours")
        return Chrome.call(chrome, op, **a)
    monkeypatch.setattr(chrome, "call", broken)
    assert call("POST", f"/listing-tabs/{tab['id']}/next")[0] == 410 and not listing_jobs._adapter.locked()


# ---- specs ---------------------------------------------------------------------------

def test_specs_keeps_the_listing_tab_and_closes_the_product_tab(chrome):
    tab = opened(chrome)
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[1]))
    assert status == 200, body
    assert body["id"] == FIRST[1] and body["query"] == "남성 골프채 풀세트"
    assert [r["label"] for r in body["specs"]] == ["상품번호", "제조사", "원산지"]
    assert list(chrome.tabs.values()) == [SORTED_URL]                                   # the product tab is closed
    assert chrome.count("click") == 1 and chrome.count("tab_open") == 0               # no search, one click
    assert call("POST", f"/listing-tabs/{tab['id']}/next")[0] == 503                  # still alive (then stalls)


def test_a_login_gated_store_page_is_read_after_the_click(chrome, monkeypatch):
    from naver_shopping.fetch import NaverBlocked
    tab = opened(chrome)
    real, asked, seen = api.product_details, [], []

    def gated_once(product):
        asked.append(product)
        if len(asked) == 1:
            raise NaverBlocked("login gate on store shop")
        return real(product)
    monkeypatch.setattr(api, "product_details", gated_once)
    monkeypatch.setattr(api, "remember_store_from_page", lambda html: seen.append(bool(html)))
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[1]))
    assert status == 200 and body["id"] == FIRST[1], body
    assert len(asked) == 2 and seen == [True] and chrome.count("click") == 1   # details again after the page


def test_a_login_gate_the_page_does_not_lift_stays_a_502(chrome, monkeypatch):
    from naver_shopping.fetch import NaverBlocked

    def gated(product):
        raise NaverBlocked("login gate on store shop")
    tab = opened(chrome)
    monkeypatch.setattr(api, "product_details", gated)
    monkeypatch.setattr(api, "remember_store_from_page", lambda html: None)
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[1]))
    assert status == 502 and "login gate on store shop" in body["error"], body
    assert ext_listing_tab._session["id"] == tab["id"]                          # the listing tab is kept

    def walled(product):
        raise NaverBlocked("HTTP 429 (captcha / rate wall) on store shop")
    monkeypatch.setattr(api, "product_details", walled)
    clicks = chrome.count("click")
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[1]))
    assert status == 502 and chrome.count("click") == clicks                     # a wall: no click


def test_a_card_that_opened_another_product_is_clicked_once_more(chrome):
    tab = opened(chrome)
    other = "https://smartstore.naver.com/shop/products/5543745139"
    chrome.opens[FIRST[0]] = [other]                                                  # a shift: right the 2nd time
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))
    assert status == 200 and body["id"] == FIRST[0] and chrome.count("click") == 2
    chrome.opens[FIRST[1]] = [other, other]                                           # the thegolf card: always
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[1]))
    assert status == 404 and "card_opened_other" in body["error"]
    assert list(chrome.tabs.values()) == [SORTED_URL]                                   # session alive, tabs closed
    assert ext_listing_tab._session["id"] == tab["id"]


def test_the_card_is_wheeled_in_before_the_click(chrome, monkeypatch):
    tab = opened(chrome)
    ys = iter([1900, 1900, 420, 420, 420])                                                # far below, then steady

    def far(op, **a):
        out = Chrome.call(chrome, op, **a)
        if op == "query" and out.get("rect") and "pdinfo" not in a["selector"]:
            out["rect"] = {"x": 768, "y": next(ys, 420)}
        return out
    monkeypatch.setattr(chrome, "call", far)
    assert call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[2]))[0] == 200
    wheels = [dy for op, _, dy in chrome.ops if op == "scroll"]
    assert wheels == [1500]                                                            # y - 400, once


def test_card_missing_keeps_the_session(chrome):
    tab = opened(chrome)
    chrome.cards.discard(FIRST[0])
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))
    assert status == 404 and "no card in the listing tab" in body["error"]
    assert call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[1]))[0] == 200


def test_a_captcha_not_answered_keeps_the_session_a_ban_ends_it(chrome):
    tab = opened(chrome)
    chrome.product_html = '<html><title="captcha"></html>'
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))
    assert status == 503 and body["error"].startswith("wall: captcha")
    assert list(chrome.tabs.values()) == [SORTED_URL] and ext_listing_tab._session["id"] == tab["id"]
    chrome.product_html = "<html>접속이 일시적으로 제한</html>"
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[1]))
    assert status == 503 and body["error"].startswith("wall:") and not body["error"].startswith("wall: captcha")
    assert not chrome.tabs and call("POST", f"/listing-tabs/{tab['id']}/next")[0] == 410


def test_a_login_gate_is_gone(chrome):
    tab = opened(chrome)
    chrome.opens[FIRST[0]] = ["https://nid.naver.com/nidlogin.login"]
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))
    assert status == 410 and "login gate" in body["error"] and not chrome.tabs


def test_a_card_opened_in_the_listing_tab_is_answered_then_gone(chrome):
    tab = opened(chrome)
    chrome.in_tab.add(FIRST[0])
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))
    assert status == 200 and body["id"] == FIRST[0]
    assert not chrome.tabs and not listing_jobs._adapter.locked()
    assert call("POST", f"/listing-tabs/{tab['id']}/next")[0] == 410


def test_a_card_that_opened_nothing_is_not_clicked_again_session_alive(chrome):
    tab = opened(chrome)
    chrome.nothing.add(FIRST[0])
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))
    assert status == 404 and "card_opened_nothing" in body["error"] and chrome.count("click") == 1
    assert list(chrome.tabs.values()) == [SORTED_URL] and ext_listing_tab._session["id"] == tab["id"]
    assert call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[1]))[0] == 200


def test_a_held_tab_makes_the_old_mode_busy_until_closed(chrome):
    tab = opened(chrome)
    with pytest.raises(listing_jobs.Busy, match=f"listing tab {tab['id']}"):                # a /products/specs read
        listing_jobs.with_adapter(lambda bridge: None)
    with pytest.raises(listing_jobs.Busy) as busy:                                         # a listing job
        listing_jobs.start("q")
    assert busy.value.args == (None,) and f"listing tab {tab['id']}" in listing_jobs.who()
    ext_listing_tab.close(tab["id"])
    assert listing_jobs.holder is None and not listing_jobs._adapter.locked()
    assert listing_jobs.with_adapter(lambda bridge: "read") == "read"                      # free again


def test_a_page_without_rows_is_an_adapter_error_session_alive(chrome):
    tab = opened(chrome)
    chrome.product_html = "<html>상품</html>"
    status, body = call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))
    assert status == 503 and body["error"].startswith("adapter error:")
    assert ext_listing_tab._session["id"] == tab["id"]


def test_calls_take_turns_close_waits(chrome):
    tab = opened(chrome)
    chrome.hold = threading.Event()
    out = {}
    reader = threading.Thread(target=lambda: out.update(r=ext_listing_tab.specs(tab["id"], link(FIRST[0]))))
    reader.start()
    for _ in range(200):
        if chrome.count("click"):
            break
        threading.Event().wait(0.01)
    status, body = call("POST", f"/listing-tabs/{tab['id']}/next")
    assert status == 409 and "busy" in body["error"]
    closer = threading.Thread(target=lambda: out.update(c=ext_listing_tab.close(tab["id"])))
    closer.start()
    closer.join(0.2)
    assert closer.is_alive()                                                            # waits for the read
    chrome.hold.set()
    reader.join(5)
    closer.join(5)
    assert out["r"]["id"] == FIRST[0] and out["c"]["closed"] and not listing_jobs._adapter.locked()


# ---- the two read paths keep their own tab (ext_product._read_card) ---------------------

def test_read_page_still_keeps_its_search_tab(chrome, tmp_path, monkeypatch):
    chrome.tabs.clear()
    ext_product._home["tab"] = chrome.open(SEARCH_URL)
    monkeypatch.setattr(ext_listing, "search_again", lambda bridge, tab, query, out_dir: True)
    out = ext_product.read_page(chrome, FIRST[0], "q", str(tmp_path))
    assert out["url"].endswith(f"/products/{FIRST[0]}") and out["search_url"] == SEARCH_URL
    assert list(chrome.tabs) == [ext_product._home["tab"]]                               # the search tab kept
    assert chrome.count("scroll") == 0                                                   # the old click: no wheel
    chrome.opens[FIRST[1]] = ["https://smartstore.naver.com/shop/products/1"]
    with pytest.raises(ext_product.NotListed, match="pass a query"):                      # no second click
        ext_product.read_page(chrome, FIRST[1], "q", str(tmp_path))
    assert chrome.count("click") == 2 and list(chrome.tabs) == [ext_product._home["tab"]]
    chrome.in_tab.add(FIRST[2])                                                          # opened in the search tab
    ext_product.read_page(chrome, FIRST[2], "q", str(tmp_path))
    assert not ext_product._home and not chrome.tabs                                     # not kept, as before


def test_specs_tail_needs_the_list(tmp_path):
    with pytest.raises(ext_product.AdapterError, match="^adapter error:"):
        ext_product._specs_tail(details(link("42")), {"url": "u", "html": "<html></html>"}, "q", str(tmp_path))


def test_a_card_not_rendered_yet_is_found_by_wheeling(chrome):
    """2026-11-20: a resumed scroll wheels through its known batches at once; the current batch's card renders only
    after the tab is wheeled near it (25 'no card' in a row). The tab is wheeled up, then down, before CardMissing."""
    tab = opened(chrome)
    chrome.cards.discard(FIRST[0])
    base = chrome.call

    def later(op, **a):
        if op == "scroll" and a.get("dy", 0) > 0 and chrome.count("scroll") >= 7:
            chrome.cards.add(FIRST[0])                       # rendered once wheeled back down past it
        return base(op, **a)
    chrome.call = later
    assert call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))[0] == 200
    wheels = [dy for op, _, dy in chrome.ops if op == "scroll"]
    assert wheels[:6] == [-ext_listing_tab.SEEK_DY] * 6 and wheels[6] == ext_listing_tab.SEEK_DY


def test_card_missing_after_wheeling_still_keeps_the_session(chrome):
    tab = opened(chrome)
    chrome.cards.discard(FIRST[0])
    assert call("GET", f"/listing-tabs/{tab['id']}/specs", product=link(FIRST[0]))[0] == 404
    assert chrome.count("scroll") == 2 * ext_listing_tab.SEEK_UP + ext_listing_tab.SEEK_DOWN
