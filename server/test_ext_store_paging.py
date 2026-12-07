"""Offline tests for /stores/page on page 2+ of a seller's category (2026-12-06): the category's pages are buttons,
not links, so page N is reached by opening the category from the taxonomy tab (page 1) and clicking its page buttons;
the cards of page N come from the page's own products answer (captured), never from page 1's state."""
import json

import config
from test_ext_store import StoreBridge, call, use  # noqa: F401  (fixture)

CATEGORY = "https://smartstore.naver.com/cellardoor/category/9b5750c915d64aaebf091c553c059141"


def card(product_id):
    return {"id": product_id, "name": "card", "salePrice": 7600, "channel": {"channelUid": "u"}}


def html(page, cards, total=107):
    state = {"channel": {"channelUid": "u", "url": "cellardoor"},
             "categoryProducts": {"page": page, "pageSize": 40, "totalCount": total, "simpleProducts": cards}}
    return "window.__PRELOADED_STATE__=" + json.dumps(state)


class PagingBridge(StoreBridge):
    """The category's page 1 from the tab; a click on page button n makes the page fetch its products of page n."""

    def __init__(self, visible=(1, 2, 3), answers=None):
        super().__init__((CATEGORY + "?cp=1", html(1, [card(1)])))
        self.category_links = [{"href": CATEGORY}]
        self.visible, self.clicks, self.pending = set(visible), [], []
        self.answers = answers if answers is not None else {n: [card(n * 100), card(n * 100 + 1)] for n in (2, 3, 4)}

    def call(self, op, **args):
        if op == "query":
            n = int(args["selector"].split('data-shp-contents-id="')[1].split('"')[0])
            return {"count": 1, "visible": n in self.visible} if n in self.visible else {"count": 0}
        if op == "click":
            n = int(args["selector"].split('data-shp-contents-id="')[1].split('"')[0])
            assert n in self.visible, f"clicked an unseen page button {n}"
            self.clicks.append(n)
            self.visible |= {n + 1, n + 2}
            self.tab_url = f"{CATEGORY}?cp={n}"
            if n in self.answers:
                # the live answer's shape (2026-12-06): page as a string, no pageSize (it is in the request)
                body = {"sortType": "POPULAR", "page": str(n), "simpleProducts": self.answers[n], "totalCount": 107}
                self.pending.append({"url": "https://smartstore.naver.com/i/v2/channels/u/categories/x/products"
                                            f"?categorySearchType=DISPCATG&sortType=POPULAR&page={n}&pageSize=40",
                                     "status": 200, "body": json.dumps(body)})
            return {"x": 1, "y": 1, "newTabId": None}
        if op == "captures":
            got, self.pending = self.pending, []
            return got
        return super().call(op, **args)


def test_page_3_is_clicked_from_page_1_opened_from_the_tab(use, monkeypatch):
    bridge = PagingBridge()
    monkeypatch.setattr("listing_jobs._bridge", bridge)
    status, body = call("GET", "/stores/page", store=CATEGORY + "?cp=3")
    assert status == 200, body
    assert body["opened_via"] == "category_sheet" and bridge.opened == [config.category_sheet_url()]
    assert bridge.clicks == [3] and bridge.closed == [1]
    assert [p["id"] for p in body["products"]] == ["300", "301"]
    assert body["pagination"] == {"page": 3, "page_size": 40, "total_count": 107}
    assert body["link"] == CATEGORY + "?cp=3"


def test_a_page_button_out_of_sight_is_reached_through_the_visible_ones(use, monkeypatch):
    bridge = PagingBridge(visible=(1, 2))
    monkeypatch.setattr("listing_jobs._bridge", bridge)
    status, body = call("GET", "/stores/page", store=CATEGORY + "?cp=4")
    assert status == 200, body
    assert bridge.clicks == [2, 4] and [p["id"] for p in body["products"]] == ["400", "401"]


def test_a_page_whose_products_never_come_is_an_error_not_page_1(use, monkeypatch):
    bridge = PagingBridge(answers={})
    monkeypatch.setattr("listing_jobs._bridge", bridge)
    status, body = call("GET", "/stores/page", store=CATEGORY + "?cp=2")
    assert status == 503 and "page 2" in body["error"] and bridge.closed == [1]


def test_page_1_clicks_nothing(use, monkeypatch):
    bridge = PagingBridge()
    monkeypatch.setattr("listing_jobs._bridge", bridge)
    status, body = call("GET", "/stores/page", store=CATEGORY)
    assert status == 200 and bridge.clicks == [] and [p["id"] for p in body["products"]] == ["1"]
