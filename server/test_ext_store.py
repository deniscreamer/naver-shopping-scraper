"""Offline tests for /stores/page and /stores/categories?live=true: a fake adapter serves saved store pages."""
import json
import os

import pytest

import cache
import config
import ext_listing
import ext_store
import listing_jobs
from ext_bridge import ExtError
from naver_shopping import parsers
from test_listing_jobs import FakeBridge, call, jobs, wait_status  # noqa: F401  (fixture + helpers)

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "naver_shopping", "fixtures")
BAUATO = "https://smartstore.naver.com/bauato"
DRBRIAN = "https://brand.naver.com/drbrian"
LOGIN = ("https://nid.naver.com/nidlogin.login", "<html>login</html>")
CAPTCHA = (BAUATO, '<html><img title="captcha"></html>')
EMPTY = (BAUATO, "<html></html>")


def sheet_link(store):
    return config.store_sheet_url({})


def page(name):
    with open(os.path.join(FX, name), encoding="utf-8") as f:
        return f.read()


class StoreBridge:
    """Every `page` op answers the next of `pages` ((url, html)), the last one again and again."""

    def __init__(self, *pages, title="Store"):
        self.pages, self.title = list(pages), title
        self.opened, self.closed, self.ops, self.tab_url = [], [], set(), BAUATO
        first = self.pages[0]
        self.entry = first[0] if isinstance(first, tuple) and "naver.com" in first[0] and "nid.naver" not in first[0] else BAUATO
        self.sheet = config.store_sheet_url()
        self.sheet_links = [{"href": self.entry}]
        self.category_sheet = config.category_sheet_url()
        self.category_links = [{"href": BAUATO + "/category/another"}]   # the taxonomy tab: other categories only
        self.followed = []

    def wait_connected(self, timeout=None):
        return True

    def call(self, op, **args):
        self.ops.add(op)
        if op == "tab_open":
            self.opened.append(args["url"])
            self.tab_url = args["url"]
            return {"tabId": len(self.opened)}
        if op == "links":
            return {"url": self.tab_url, "links": self.sheet_links if self.tab_url == self.sheet
                    else self.category_links if self.tab_url == self.category_sheet else [{"href": BAUATO}]}
        if op == "follow_link":
            self.followed.append(args)
            self.tab_url = args["url"]
            return True
        if op == "page":
            got = self.pages.pop(0) if len(self.pages) > 1 else self.pages[0]
            if isinstance(got, Exception):
                raise got
            return {"url": got[0], "title": self.title, "html": got[1]}
        if op == "tab_close":
            self.closed.append(args["tabId"])
            return True
        if op == "tabs":
            return [{"tabId": len(self.opened), "url": self.tab_url}]
        if op == "query":
            return {"count": 0}
        raise ExtError(f"unexpected op {op}")


@pytest.fixture
def use(tmp_path, monkeypatch):
    monkeypatch.delenv("NAVER_STORE_SHEET_URL", raising=False)
    monkeypatch.delenv("NAVER_CATEGORY_SHEET_URL", raising=False)
    monkeypatch.setattr(ext_store, "OUTPUT_ROOT", str(tmp_path / "out"))
    monkeypatch.setattr(cache, "_store", {})
    monkeypatch.setattr(ext_store.time, "sleep", lambda _: None)
    monkeypatch.setattr(ext_listing, "notify", lambda *a, **k: None)

    def install(*pages, **kw):
        bridge = StoreBridge(*pages, **kw)
        monkeypatch.setattr(listing_jobs, "_bridge", bridge)
        return bridge
    return install


def test_the_page_its_categories_and_products_never_cached(use):
    bridge = use((BAUATO, page("store_best_bauato.html")))
    for path in ("/stores/page", "/naver-shopping/stores/page"):
        status, body = call("GET", path, store="bauato")
        assert status == 200, body
        assert body["store"]["id"] == "101990134" and body["link"] == body["url"] == BAUATO
        assert len(body["categories"]) == 10 and body["categories"][0]["product_count"] == 8
        assert body["pagination"] is None
        assert len(body["products"]) == 12
        assert body["products"][0]["link"] == "https://brand.naver.com/bauato/products/10254169211"   # a brand store
        assert body["html"] == page("store_best_bauato.html") and body["read_at"].endswith("Z")
        assert os.path.exists(os.path.join(body["saved_to"], "store.html"))
    assert bridge.opened == [sheet_link(BAUATO)] * 2 and bridge.closed == [1, 2]
    assert bridge.ops == {"tab_open", "links", "follow_link", "tabs", "page", "tab_close"}


def test_a_brand_store_is_opened_on_its_host(use):
    bridge = use((DRBRIAN, page("brand_best_drbrian.html")))
    status, body = call("GET", "/stores/page", store=DRBRIAN)
    assert status == 200 and body["store"]["link"] == DRBRIAN and bridge.opened == [sheet_link(DRBRIAN)]
    assert len(body["products"]) == 51 and body["products"][0]["link"].startswith(DRBRIAN + "/products/")


def test_a_category_link_opens_that_category(use):
    link = BAUATO + "/category/21f196d5fa454e69b5a649dfad406f64?cp=1"
    bridge = use((link, page("store_best_bauato.html")))
    status, body = call("GET", "/stores/page", store=link)
    # not in the taxonomy tab: that tab is closed, the store list and the store page's menu are used as before
    assert status == 200 and body["link"] == link and bridge.opened == [config.category_sheet_url(), sheet_link(link)]
    assert bridge.closed == [1, 2] and body["opened_via"] == "store_sheet"
    assert body["products"] == []  # the saved page carries an empty listing and populated best-product widgets
    assert body["pagination"] == {"page": 1, "page_size": 20, "total_count": 0}
    call("GET", "/stores/categories", store=link, live="1")      # the whole store's tree: its own link
    assert bridge.opened == [config.category_sheet_url(), sheet_link(link), sheet_link(BAUATO)]


def test_a_category_in_the_taxonomy_tab_is_opened_from_its_own_row(use):
    """2026-12-06: the taxonomy tab carries the category's listing link without cp; it is clicked directly."""
    link = BAUATO + "/category/21f196d5fa454e69b5a649dfad406f64?cp=1"
    bridge = use((link, page("store_best_bauato.html")))
    row = "https://www.google.com/url?q=" + BAUATO + "/category/21f196d5fa454e69b5a649dfad406f64&sa=D"
    bridge.category_links = [{"href": BAUATO}, {"href": BAUATO + "/category/another"}, {"href": row}]
    status, body = call("GET", "/stores/page", store=link)
    assert status == 200 and body["opened_via"] == "category_sheet" and body["url"] == link
    assert bridge.opened == [config.category_sheet_url()] and bridge.closed == [1]
    assert bridge.followed[0] == {"tabId": 1, "sourceUrl": config.category_sheet_url(), "url": row}


def test_a_store_link_never_uses_the_taxonomy_tab(use):
    bridge = use((BAUATO, page("store_best_bauato.html")))
    bridge.category_links = [{"href": BAUATO}]
    status, body = call("GET", "/stores/page", store=BAUATO)
    assert status == 200 and body["opened_via"] == "store_sheet" and bridge.opened == [sheet_link(BAUATO)]


def test_a_broken_taxonomy_setting_is_an_adapter_error(use, monkeypatch):
    use((BAUATO, page("store_best_bauato.html")))
    monkeypatch.setenv("NAVER_CATEGORY_SHEET_URL", "https://example.com/spreadsheets/d/x/edit")
    status, body = call("GET", "/stores/page", store=BAUATO + "/category/21f196d5fa454e69b5a649dfad406f64")
    assert status == 503 and "NAVER_CATEGORY_SHEET_URL" in body["error"]


@pytest.mark.parametrize("empty", [False, True])
def test_category_listing_uses_only_its_cards_and_actual_pagination(use, empty):
    """2026-12-05: cellardoor returned page=1 for cp=2, with 20 listing items and 25 menu mappings."""
    category_id = "9b5750c915d64aaebf091c553c059141"
    link = f"https://smartstore.naver.com/cellardoor/category/{category_id}?cp=2"

    def card(product_id, **extra):
        return {"id": product_id, "name": "card", "salePrice": 7600, **extra}

    cards = [card(5957749779, categoryNavigations=[{"categoryId": category_id}, {"categoryId": "other"}]),
             card(6403371747, categoryNavigations=[]), card(5886335965)]
    listing = {"page": 1, "pageSize": 40, "totalCount": 0 if empty else 20,
               "simpleProducts": [] if empty else cards}
    state = {"channel": {"channelUid": "u", "url": "cellardoor"}, "categoryProducts": listing,
             "widgetContents": {"best": [card(123)]}}
    html = "window.__PRELOADED_STATE__=" + json.dumps(state) + ";window.__QUERY_STATE__=" + json.dumps({"queries": [card(456)]})
    use((link, html))
    status, body = call("GET", "/stores/page", store=link)
    assert status == 200
    assert body["pagination"] == {"page": 1, "page_size": 40, "total_count": listing["totalCount"]}
    assert [p["id"] for p in body["products"]] == ([] if empty else [str(c["id"]) for c in cards])
    assert [p["store_category_ids"] for p in body["products"]] == ([] if empty else [[category_id, "other"], [], None])


def test_live_categories_are_cached(use):
    bridge = use((BAUATO, page("store_best_bauato.html")))
    status, body = call("GET", "/stores/categories", store="bauato", live="true")
    assert status == 200 and body["saved_at"] is None and body["read_at"].endswith("Z") and body["count"] == 10
    assert call("GET", "/naver-shopping/stores/categories", store=BAUATO, live="1") == (200, body)
    assert bridge.opened == [sheet_link(BAUATO)]


@pytest.mark.parametrize("landing,status", [(BAUATO, 200), (LOGIN[0], 503)])
def test_sheet_link_and_optional_google_notice_are_clicked_once(use, monkeypatch, landing, status):
    """2026-12-05: htmlview carries real Google redirects, not a reusable made-up signature."""
    bridge = use((landing, LOGIN[1] if status == 503 else page("store_best_bauato.html")))
    notice = "https://www.google.com/url?q=" + BAUATO
    bridge.sheet_links = [{"href": notice}]
    original = bridge.call

    def handle(op, **args):
        if op == "follow_link":
            result = original(op, **args)
            if args["url"] == BAUATO:
                bridge.tab_url = landing
            return result
        return original(op, **args)

    monkeypatch.setattr(bridge, "call", handle)
    assert call("GET", "/stores/categories", store="bauato", live="true")[0] == status
    assert bridge.followed == [
        {"tabId": 1, "sourceUrl": config.store_sheet_url({}), "url": notice},
        {"tabId": 1, "sourceUrl": notice, "url": BAUATO}]
    assert bridge.closed == [1]


def test_missing_store_never_opens_naver(use):
    bridge = use(EMPTY)
    bridge.sheet_links = [{"href": "https://smartstore.naver.com/cellardoor"}]
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 404 and "not in the store list" in body["error"]
    assert bridge.followed == [] and bridge.closed == [1]
    assert bridge.ops == {"tab_open", "links", "tab_close"}


def test_unreadable_sheet_is_not_a_missing_store_or_a_direct_visit(use):
    bridge = use(EMPTY)
    bridge.sheet_links = []
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 503 and "store list unavailable" in body["error"]
    assert not bridge.followed and bridge.closed == [1]


@pytest.mark.parametrize("href", ["https://evil.example/bauato", "https://smartstore.naver.com/bauato-other",
    "https://smartstore.naver.com/bauato/products/1234567890", "https://smartstore.naver.com@evil.example/bauato",
    "https://www.google.com/url?q=https%3A%2F%2Fevil.example%2Fbauato",
    "https://[broken", "https://smartstore.naver.com:broken/bauato", None, 42])
def test_sheet_matches_destination_identity_not_label_or_substring(href):
    assert ext_store._find_link([{"href": href, "text": BAUATO}], BAUATO) is None


def test_real_sheet_links_keep_categories_and_do_not_mix_hosts():
    """2026-12-05: Cellarmoon has a home link; Wiggle Wiggle has a category link in the sheet."""
    rows = json.loads(page("store_sheet_links.json"))["links"]
    assert ext_store._find_link(rows, "https://smartstore.naver.com/cellardoor")["link"] == "https://smartstore.naver.com/cellardoor"
    found = ext_store._find_link(rows, "https://brand.naver.com/wigglewiggle")
    assert "/category/9dbd65c6b0bb4337b26928cdaa2d8895?cp=1" in found["link"]
    assert ext_store._find_link(rows, "https://smartstore.naver.com/wigglewiggle") is None


def test_requested_category_is_clicked_only_after_sheet_membership(use, monkeypatch):
    bridge = use((BAUATO, page("store_best_bauato.html")))
    target = BAUATO + "/category/abc?cp=1"
    original = bridge.call

    def handle(op, **args):
        if op == "links" and bridge.tab_url == BAUATO:
            return {"url": BAUATO, "links": [{"href": target}]}
        if op == "page" and bridge.tab_url == target:
            return {"url": target, "html": page("store_best_bauato.html"), "title": "Store"}
        return original(op, **args)

    monkeypatch.setattr(bridge, "call", handle)
    assert call("GET", "/stores/page", store=target)[0] == 200
    assert [x["url"] for x in bridge.followed] == [BAUATO, target]


def test_the_saved_page_stays_the_default(use, monkeypatch):
    bridge = use(EMPTY)
    answer = {"store": {}, "saved_at": "2026-12-04T00:00:00Z", "count": 0, "results": []}
    monkeypatch.setattr(ext_store.api, "store_categories", lambda store: answer)
    assert call("GET", "/stores/categories", store="bauato") == (200, answer)
    assert bridge.ops == set()


def test_a_page_that_renders_late_is_waited_for(use):
    bridge = use(EMPTY, EMPTY, (BAUATO, page("store_best_bauato.html")))
    assert call("GET", "/stores/page", store="bauato")[0] == 200 and bridge.opened == [sheet_link(BAUATO)]


@pytest.mark.parametrize("pages", [[LOGIN], [EMPTY, LOGIN], [EMPTY, EMPTY, LOGIN]])
def test_a_login_gate_ends_the_read(use, pages):
    """At the first check, between a check and its read, or while the page renders: one tab, no second address."""
    bridge = use(*pages)
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 503 and body["error"].startswith("wall: store bauato: a login gate")
    assert bridge.opened == [sheet_link(BAUATO)] and bridge.closed == [1] and bridge.ops == {"tab_open", "links", "follow_link", "tabs", "page", "tab_close"}


@pytest.mark.parametrize("before", [0, 2, 15])
def test_verification_is_left_to_the_owner(use, monkeypatch, before):
    """Not answered in time: a wall, also when it shows up while the page renders or at the last read (15 page ops
    before it); nothing is typed."""
    monkeypatch.setattr(ext_listing, "HUMAN_WAIT_S", 0)
    bridge = use(*[EMPTY] * before, CAPTCHA)
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 503 and body["error"].startswith("wall:") and bridge.closed == [1]
    assert not bridge.ops & {"type", "key"}


def test_an_access_restriction_is_a_wall(use):
    bridge = use((BAUATO, "<html>쇼핑 서비스 접속이 일시적으로 제한되었습니다</html>"))
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 503 and body["error"].startswith("wall:") and bridge.closed == [1]


def test_another_store_and_a_closed_store_are_404(use):
    bridge = use((BAUATO, page("store_best_seragio.html")))
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 404 and "another store" in body["error"] and bridge.closed == [1]
    bridge = use(EMPTY, title="현재 운영되고 있지 않습니다")
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 404 and body["error"] == "store bauato not found" and bridge.closed == [1]


@pytest.mark.parametrize("last, kind", [
    (EMPTY, "adapter error: store bauato: no store data"),
    (ExtError("no tab"), "adapter error: store bauato: no tab"),
    (ExtError("cannot access shopv.pstatic.net/web/maintenance/"), "naver error page: store bauato")])
def test_a_failed_read_says_its_kind_and_is_not_cached(use, last, kind):
    bridge = use(last)
    for n in (1, 2):
        status, body = call("GET", "/stores/categories", store="bauato", live="true")
        assert status == 503 and body["error"].startswith(kind) and len(bridge.closed) == n


def test_naver_s_readable_error_page_is_not_a_wall(use):
    bridge = use((BAUATO, "<html>에러페이지</html>"))
    bridge.entry = "https://shopv.pstatic.net/web/maintenance/internal-error.html"
    original = bridge.call

    def handle(op, **args):
        result = original(op, **args)
        if op == "follow_link":
            bridge.tab_url = bridge.entry
        return result

    bridge.call = handle
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 503 and body["error"].startswith("naver error page: store bauato") and bridge.closed == [1]


def test_live_categories_without_a_menu_are_not_kept(use):
    use((BAUATO, 'window.__PRELOADED_STATE__={"channel":{"channelUid":"u","url":"bauato"}}'))
    assert call("GET", "/stores/categories", store="bauato", live="1")[1]["count"] == 0
    use((BAUATO, page("store_best_bauato.html")))
    assert call("GET", "/stores/categories", store="bauato", live="1")[1]["count"] == 10


def test_only_a_store_link_is_opened(use):
    bridge = use(EMPTY)
    for store in ("..", ".", "https://smartstore.naver.com/../x", "https://search.shopping.naver.com/x"):
        assert call("GET", "/stores/page", store=store)[0] == 400
    assert bridge.opened == []


def test_not_connected_and_busy(use, jobs, monkeypatch):  # noqa: F811
    monkeypatch.setattr(listing_jobs, "_bridge", FakeBridge(connected=False))
    assert call("GET", "/stores/page", store="bauato")[0] == 503
    monkeypatch.setattr(listing_jobs, "_bridge", FakeBridge())
    _, job = call("POST", "/listings", query="q", max_batches=1)
    status, body = call("GET", "/stores/categories", store="bauato", live="true")
    assert status == 409 and "busy" in body["error"]
    jobs.set()
    wait_status(job["id"], "done")


def test_products_of_the_page_wherever_the_state_lists_them():
    """The home page's widgets hold the lists /best has in bsProductCollection; another store's product is left out."""
    html = ('window.__PRELOADED_STATE__={"channel":{"channelUid":"u","url":"s"},"widgetContents":{"w":{"data":'
            '{"simpleProducts":[{"id":1,"name":"a","salePrice":10,"channel":{"channelUid":"u"}},'
            '{"id":1,"name":"a","salePrice":10},{"id":2,"name":"b","salePrice":5,"channel":{"channelUid":"x"}},null]}}}}')
    assert [p["id"] for p in parsers.parse_store_page_listing(html)["products"]] == ["1"]
    assert parsers.parse_store_page_listing(None)["products"] == parsers.parse_store_page_listing("<html></html>")["products"] == []


def test_a_smartstore_s_products_are_in_the_query_state():
    """2026-12-04: its __PRELOADED_STATE__ lists none."""
    products = parsers.parse_store_page_listing(page("store_best_seragio.html"))["products"]
    assert len(products) == 58 and products[0]["link"].startswith("https://smartstore.naver.com/seragio/products/")


def test_query_key_array_undefined_does_not_hide_homepage_cards():
    """2026-12-05: 247candle had 14 rendered cards, but undefined in queryKey hid the entire query state."""
    products = parsers.parse_store_page_listing(page("store_query_undefined.html"))["products"]
    assert len(products) == 1 and products[0]["id"] == "8767665712"
    assert products[0]["link"].startswith("https://smartstore.naver.com/247candle/products/")


def test_undefined_values_are_normalized_without_changing_quoted_product_text():
    value = 'a :undefined [undefined] \\"undefined\\"'
    html = 'window.__PRELOADED_STATE__=' + json.dumps({"name": value})[:-1] + ',"values":[undefined,{"x":undefined}]}'
    assert parsers.parse_state(html) == {"name": value, "values": [None, {"x": None}]}


@pytest.mark.parametrize("state", ["null", "[]", "5", '{"channel":{"channelUid":"u"},"categoryMenu":{"firstCategories":'
                                   '[{"id":[1],"mappingConfig":{"mappingType":"PRODUCT","mappingContent":7}}],'
                                   '"storeCategoryTree":{"subCategories":[{"id":[1]}]}}}'])
def test_store_parsers_never_raise(state):
    html = "window.__PRELOADED_STATE__=" + state
    parsers.parse_store_categories(html)
    assert parsers.parse_store_page_listing(html)["products"] == []


def test_store_entry_uses_configured_sheet(use, monkeypatch):
    monkeypatch.setenv("NAVER_STORE_SHEET_URL", "https://docs.google.com/spreadsheets/d/another-sheet/edit#gid=42")
    bridge = use((BAUATO, page("store_best_bauato.html")))
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 200, body
    assert bridge.opened == ["https://docs.google.com/spreadsheets/d/another-sheet/htmlview?gid=42"]
    assert bridge.followed[0]["sourceUrl"] == bridge.opened[0]


def test_live_category_cache_does_not_authorize_store_from_previous_sheet(use, monkeypatch):
    bridge = use((BAUATO, page("store_best_bauato.html")))
    assert call("GET", "/stores/categories", store="bauato", live="true")[0] == 200
    monkeypatch.setenv("NAVER_STORE_SHEET_URL", "https://docs.google.com/spreadsheets/d/another-sheet/edit?gid=7")
    bridge.sheet = config.store_sheet_url()
    bridge.sheet_links = [{"href": "https://smartstore.naver.com/cellardoor"}]
    status, body = call("GET", "/stores/categories", store="bauato", live="true")
    assert status == 404 and "not in the store list" in body["error"]
    assert len(bridge.opened) == 2 and len(bridge.followed) == 1


def test_invalid_sheet_setting_stops_before_a_tab_opens(use, monkeypatch):
    bridge = use(EMPTY)
    monkeypatch.setenv("NAVER_STORE_SHEET_URL", "https://example.com/list")
    status, body = call("GET", "/stores/page", store="bauato")
    assert status == 503 and "NAVER_STORE_SHEET_URL" in body["error"]
    assert not bridge.opened
