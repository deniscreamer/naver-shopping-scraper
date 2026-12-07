"""Offline tests for the held seller-category tab (ext_category_tab.py, routes /category-tabs, 2026-12-06): a fake
Chrome opens the category from the taxonomy tab, turns its page buttons, opens a product IN the category tab when its
card is clicked (a category card is a plain link) and goes back. No network, no browser.

    python -m pytest server/test_ext_category_tab.py -q
"""
import json
import os
import re

import pytest

import ext_category_tab
import ext_listing
import ext_product
import ext_store
import listing_jobs
from naver_shopping import api
from test_ext_store import StoreBridge, use  # noqa: F401  (fixture)
from test_ext_store_paging import CATEGORY, PagingBridge, card, html
from test_listing_jobs import call

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "naver_shopping", "fixtures")
PRODUCT_HTML = open(os.path.join(FX, "pdp_specs_honma.html"), encoding="utf-8").read()
PAGE1 = ["13000000101", "13000000102"]
PAGE2 = ["13000000200", "13000000201"]


def link(pid):
    return f"https://smartstore.naver.com/cellardoor/products/{pid}"


class CategoryChrome(PagingBridge):
    """PagingBridge's category (page 1 from the tab, page buttons that fetch page n), plus cards that open their
    product in the category tab itself and a Back that returns to the address before (or to `back_to`)."""

    def __init__(self, **kw):
        super().__init__(answers={2: [card(PAGE2[0]), card(PAGE2[1])]}, **kw)
        self.pages = [(CATEGORY + "?cp=1", html(1, [card(p) for p in PAGE1]))]
        self.history, self.product_clicks, self.backs, self.back_to = [], [], 0, None
        self.hidden_looks, self.scrolls = 0, 0     # page-button looks answered unseen (the listing still renders)

    def on_page(self):
        found = re.search(r"[?&](?:cp|page)=(\d+)", self.tab_url)
        n = int(found.group(1)) if found else 1
        return PAGE1 if n == 1 else [str(p["id"]) for p in self.answers.get(n, [])]

    def call(self, op, **args):
        if op == "query" and "data-shp-contents-id" in args["selector"] and self.hidden_looks:
            self.hidden_looks -= 1
            return {"count": 0, "visible": False}
        if op == "scroll":
            self.scrolls += 1
            return True
        if op == "query" and "data-shp-contents-id" not in args["selector"] and "/products/" not in args["selector"]:
            return {"count": 0}                    # the product page's 상품정보 more button: none
        if op == "query" and "/products/" in args["selector"]:
            pid = re.search(r"/products/(\d+)", args["selector"]).group(1)
            here = "/products/" not in self.tab_url and pid in self.on_page()
            return {"count": int(here), "visible": here, "rect": {"x": 500, "y": 300} if here else None}
        if op == "click" and "/products/" in args["selector"]:
            pid = re.search(r"/products/(\d+)", args["selector"]).group(1)
            self.product_clicks.append(pid)
            self.history.append(self.tab_url)
            self.tab_url = link(pid)
            return {"x": 1, "y": 1, "newTabId": None}
        if op == "click" and "data-shp-contents-id" in args["selector"]:
            got = super().call(op, **args)
            self.tab_url = f"{CATEGORY}?st=POPULAR&dt=IMAGE&page={self.clicks[-1]}&size=40"   # live 2026-12-06
            return got
        if op == "back":
            self.backs += 1
            self.tab_url = self.back_to or self.history.pop()
            return True
        if op in ("wait_load", "scroll"):
            return True
        if op == "page" and "/products/" in self.tab_url:
            return {"url": self.tab_url, "title": "product", "html": PRODUCT_HTML}
        if op == "captures" and "/products/" in (args.get("pattern") or "") and "/categories/" not in args["pattern"]:
            return []
        return super().call(op, **args)


def details(product):
    pid = product.rsplit("/", 1)[1]
    return {"id": pid, "name": f"캔들 {pid}", "link": product,
            "category": {"id": "50003353", "name": "초/향초", "path": [], "path_ids": []},
            "brand": None, "manufacturer": None, "model_name": None, "notice": None}


@pytest.fixture
def chrome(use, monkeypatch, tmp_path):  # noqa: F811
    bridge = CategoryChrome()
    bridge.category_links = [{"href": CATEGORY}]
    monkeypatch.setattr(listing_jobs, "_bridge", bridge)
    monkeypatch.setattr(ext_category_tab, "OUTPUT_ROOT", str(tmp_path / "tabs"))
    monkeypatch.setattr(ext_product, "OUTPUT_ROOT", str(tmp_path / "product"))
    monkeypatch.setattr(ext_listing, "pause", lambda a, b: None)
    monkeypatch.setattr(ext_product.time, "sleep", lambda s: None)
    monkeypatch.setattr(ext_product, "ANSWER_TRIES", 1)
    monkeypatch.setattr(ext_listing, "walls", lambda bridge, tab: ({"url": bridge.tab_url}, None, None))
    monkeypatch.setattr(api, "product_details", details)
    monkeypatch.setattr(api, "remember_store_from_page", lambda html: None)
    yield bridge
    with ext_category_tab._lock:
        ext_category_tab._end("test over")
    assert listing_jobs.holder is None and not listing_jobs._adapter.locked()


def opened():
    status, body = call("POST", "/category-tabs", store=CATEGORY)
    assert status == 200, body
    return body


def test_open_reads_page_1_from_the_taxonomy_tab_and_holds_the_adapter(chrome):
    body = opened()
    assert body["opened_via"] == "category_sheet" and body["page"] == 1
    assert [p["id"] for p in body["products"]] == PAGE1
    assert body["pagination"]["total_count"] == 107
    assert listing_jobs.holder.startswith(f"category tab {body['id']}") and 1 not in chrome.closed


def test_a_product_is_read_by_a_click_in_the_category_tab_then_back(chrome):
    tab = opened()["id"]
    status, specs = call("GET", f"/category-tabs/{tab}/specs", product=link(PAGE1[1]))
    assert status == 200, specs
    assert specs["id"] == PAGE1[1] and specs["specs"]
    assert chrome.product_clicks == [PAGE1[1]] and chrome.backs == 1
    assert chrome.tab_url.startswith(CATEGORY) and 1 not in chrome.closed          # the session lives
    status, again = call("GET", f"/category-tabs/{tab}/specs", product=link(PAGE1[0]))
    assert status == 200 and chrome.product_clicks == [PAGE1[1], PAGE1[0]]


def test_page_2_is_turned_to_and_kept_after_a_product_read(chrome):
    tab = opened()["id"]
    status, body = call("POST", f"/category-tabs/{tab}/page", page=2)
    assert status == 200, body
    assert body["page"] == 2 and [p["id"] for p in body["products"]] == PAGE2
    status, specs = call("GET", f"/category-tabs/{tab}/specs", product=link(PAGE2[1]))
    assert status == 200, specs
    assert chrome.clicks == [2]                    # Back returned to page 2's address: no page button again


def test_back_to_page_1_turns_to_the_page_held_again(chrome):
    tab = opened()["id"]
    call("POST", f"/category-tabs/{tab}/page", page=2)
    chrome.back_to = CATEGORY                      # the page came back without cp: page 1
    status, specs = call("GET", f"/category-tabs/{tab}/specs", product=link(PAGE2[0]))
    assert status == 200, specs
    assert chrome.clicks == [2, 2]
    status, body = call("GET", f"/category-tabs/{tab}/specs", product=link(PAGE2[1]))
    assert status == 200, body


def test_a_product_not_on_the_page_held_is_404_and_the_session_lives(chrome):
    tab = opened()["id"]
    status, body = call("GET", f"/category-tabs/{tab}/specs", product=link("13000000999"))
    assert status == 404 and "no card" in body["error"]
    assert chrome.product_clicks == [] and chrome.backs == 0
    assert call("GET", f"/category-tabs/{tab}/specs", product=link(PAGE1[0]))[0] == 200


def test_a_category_without_its_own_taxonomy_row_never_opens(chrome):
    chrome.category_links = [{"href": CATEGORY.rsplit("/", 1)[0] + "/another"}]
    status, body = call("POST", "/category-tabs", store=CATEGORY)
    assert status == 503 and "taxonomy tab" in body["error"]
    assert listing_jobs.holder is None and not listing_jobs._adapter.locked()


def test_a_store_link_is_refused(chrome):
    status, body = call("POST", "/category-tabs", store="https://smartstore.naver.com/cellardoor")
    assert status == 400 and not listing_jobs._adapter.locked()


def test_close_ends_the_session_and_later_calls_are_410(chrome):
    tab = opened()["id"]
    assert call("DELETE", f"/category-tabs/{tab}") == (200, {"id": tab, "closed": True})
    assert listing_jobs.holder is None
    status, body = call("GET", f"/category-tabs/{tab}/specs", product=link(PAGE1[0]))
    assert status == 410


def test_a_tab_that_left_the_category_ends_the_session(chrome):
    tab = opened()["id"]
    chrome.tab_url = "https://smartstore.naver.com/cellardoor"
    status, body = call("POST", f"/category-tabs/{tab}/page", page=2)
    assert status == 410 and "no longer the category" in body["error"]


def test_store_page_reads_still_close_their_tab(chrome):
    status, body = call("GET", "/stores/page", store=CATEGORY)
    assert status == 200 and chrome.closed == [len(chrome.opened)]
    assert ext_store.read_page is not None and json.dumps(body["products"])


def test_page_buttons_not_yet_rendered_are_waited_for(chrome, monkeypatch):
    monkeypatch.setattr(ext_store.time, "sleep", lambda s: None)
    tab = opened()["id"]
    call("POST", f"/category-tabs/{tab}/page", page=2)
    call("GET", f"/category-tabs/{tab}/specs", product=link(PAGE2[0]))
    chrome.answers[3] = [card("13000000300")]
    chrome.hidden_looks = 2                        # live 2026-12-06: right after Back no page button yet
    status, body = call("POST", f"/category-tabs/{tab}/page", page=3)
    assert status == 200, body
    assert body["page"] == 3 and chrome.clicks[-1] == 3 and chrome.scrolls >= 1
