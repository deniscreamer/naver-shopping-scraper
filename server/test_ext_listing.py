"""Offline tests for the captcha wait of the adapter transport (ext_listing.check): a fake bridge shows a captcha,
then a new one (a wrong answer), then the page. Nothing is ever typed into the captcha: the human answers.

    python -m pytest server/test_ext_listing.py -q
"""
import ext_listing

CAPTCHA = ('<html><head><title>captcha</title></head><body><div id="wtm_captcha"><p>This receipt is made virtually.'
           '</p><p class="q">What is the first number of the store\'s phone number?</p>'
           '<input type="text" placeholder="Please enter the Answer."></div></body></html>')
CAPTCHA_2 = CAPTCHA.replace("first number of the store's phone number", "price of the second item")
PAGE = "<html><head><title>검색</title></head><body>상품</body></html>"


class Pages:
    """A bridge whose tab shows the given pages in turn (the last one stays)."""
    def __init__(self, *pages):
        self.pages, self.calls = list(pages), []

    def call(self, op, **args):
        self.calls.append((op, args.get("selector")))
        if op == "page":
            html = self.pages[0] if len(self.pages) == 1 else self.pages.pop(0)
            return {"url": "https://search.shopping.naver.com/ns/search", "title": "t", "html": html}
        if op == "query":
            return {"count": 1}
        if op == "click":
            return {"x": 1, "y": 1, "newTabId": None}
        if op == "screenshot":
            return "data:image/png;base64,iVBORw0KGgo="
        raise AssertionError(f"unexpected op {op}")


def test_question():
    assert ext_listing.captcha_question(CAPTCHA) == "What is the first number of the store's phone number?"
    assert ext_listing.captcha_question(PAGE) is None


def test_captcha_waits_reports_again_and_goes_on(tmp_path, monkeypatch):
    notices = []
    monkeypatch.setattr(ext_listing, "notify", lambda event, message, **d: notices.append((event, d.get("question"))))
    monkeypatch.setattr(ext_listing.time, "sleep", lambda s: None)
    monkeypatch.setattr(ext_listing, "pause", lambda a, b: None)
    bridge = Pages(CAPTCHA, CAPTCHA, CAPTCHA_2, CAPTCHA_2, PAGE)
    summary = {}
    assert ext_listing.check(bridge, 7, "search", str(tmp_path), summary) is True
    assert notices == [("captcha", "What is the first number of the store's phone number?"),
                       ("captcha", "What is the price of the second item?")]
    assert ("click", ext_listing.CAPTCHA_INPUT) in bridge.calls                # the cursor in the answer field
    assert not any(op == "type" for op, _ in bridge.calls)                      # never typed: the human answers
    assert summary["status"] == "running"
    state = ext_listing.captcha_state()
    assert (state["status"], state["step"], state["attempt"]) == ("solved", "search", 2)
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "search-captcha-2.html", "search-captcha-2.png", "search-captcha.html", "search-captcha.png"]


def test_captcha_not_answered_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(ext_listing, "notify", lambda *a, **d: None)
    monkeypatch.setattr(ext_listing.time, "sleep", lambda s: None)
    clock = iter(range(0, 100000, 100))
    monkeypatch.setattr(ext_listing.time, "monotonic", lambda: next(clock))
    assert ext_listing.check(Pages(CAPTCHA), 7, "search", str(tmp_path), {}) is False
    assert ext_listing.captcha_state()["status"] == "timed_out"


def test_captcha_state_while_waiting(tmp_path, monkeypatch):
    monkeypatch.setattr(ext_listing, "notify", lambda *a, **d: None)
    monkeypatch.setattr(ext_listing, "pause", lambda a, b: None)
    seen = []
    monkeypatch.setattr(ext_listing.time, "sleep", lambda s: seen.append(ext_listing.captcha_state()))
    assert ext_listing.check(Pages(CAPTCHA, PAGE), 7, "product", str(tmp_path), {}) is True
    waiting = seen[0]
    assert waiting["status"] == "waiting" and waiting["question"].startswith("What is the first number")
    assert waiting["screenshot"].endswith("product-captcha.png") and waiting["wait_s"] == ext_listing.HUMAN_WAIT_S


def test_the_walk_rests_before_each_next_batch(tmp_path, monkeypatch):
    """2026-11-12, the owner: a long listing is spread out: BATCH_REST_S before each scroll for the next batch,
    LONG_REST_S after every REST_EVERY batches; batches the page fetched while loading are taken without a rest."""
    rests = []
    monkeypatch.setattr(ext_listing, "pause", lambda a, b: rests.append((a, b)))
    monkeypatch.setattr(ext_listing, "open_search", lambda bridge, q, out, summary: (7, None))

    def batch(n, more=True):
        return {"total": 1000, "cursor": n, "hasMore": more, "products": []}
    monkeypatch.setattr(ext_listing, "sort_listing", lambda bridge, tab, out, sort=None: ([batch(1)], None))
    monkeypatch.setattr(ext_listing.composite, "batch_from_answer", lambda body: body)
    n = iter(range(2, 100))
    monkeypatch.setattr(ext_listing, "next_batches",
                        lambda bridge, tab: [{"status": 200, "body": batch(k := next(n), k < 23)}])

    class Bridge:
        def call(self, op, **a):
            return {"html": ""} if op == "page" else None
    monkeypatch.setattr(ext_listing, "Listing", lambda out, q: type("L", (), {"kept": 0, "ads": 0, "skipped": 0,
                                                                               "add": lambda self, b, no: 0})())
    summary = {"batches": 0, "stop": None}
    ext_listing.walk(Bridge(), "q", str(tmp_path), 0, True, summary)
    assert summary["batches"] == 23 and summary["stop"] == "hasMore=false"
    assert len(rests) == 22                                                     # one before each next batch
    assert [i + 1 for i, r in enumerate(rests) if r == ext_listing.LONG_REST_S] == [10, 20]
    assert all(r == ext_listing.BATCH_REST_S for i, r in enumerate(rests) if i + 1 not in (10, 20))


class Captures:
    """A bridge whose tab returns the given listing captures once (the page's load), then none."""
    def __init__(self, captures):
        self.captures, self.calls = list(captures), []

    def call(self, op, **args):
        self.calls.append(op)
        if op == "captures":
            got, self.captures = self.captures, []
            return got
        raise AssertionError(f"unexpected op {op}")


def test_default_order_takes_the_embedded_first_batch_and_no_sort_click(monkeypatch):
    """2026-12-02 (the owner: "Попробуй без сортировки"): the sorted first batch was refused HTTP 418 for every
    query; the page's own order reads the HTML's embedded batch, then the batches the page fetched while loading
    (a repeat of the first cursor dropped), and never clicks a sort button."""
    first = {"cursor": 1, "hasMore": True, "total": 4325, "data": [{"card": {}}] * 3}
    monkeypatch.setattr(ext_listing.composite, "first_batch", lambda html: first if html == "PAGE" else None)
    load = [{"status": 200, "body": '{"data": {"cursor": 1, "hasMore": true, "total": 4325, "data": []}}'},
            {"status": 200, "body": '{"data": {"cursor": 2, "hasMore": true, "total": 4325, "data": []}}'}]
    bridge = Captures(load)
    batches, why = ext_listing.default_listing(bridge, 7, "PAGE")
    assert why is None and [b["cursor"] for b in batches] == [1, 2]
    assert batches[0]["_first"] == {"url": "embedded in the search page", "cards": 3, "cursor": 1, "total": 4325}
    assert bridge.calls == ["captures"]                                       # no query / click of a sort button


def test_default_order_ends_at_a_refused_load_batch_and_stops_with_no_embedded_batch(monkeypatch):
    """2026-12-02: the page's own batch 2 refused HTTP 418 while loading: the listing is the first batch only."""
    first = {"cursor": 1, "hasMore": True, "total": 10, "data": []}
    monkeypatch.setattr(ext_listing.composite, "first_batch", lambda html: first if html == "PAGE" else None)
    batches, why = ext_listing.default_listing(Captures([{"status": 418, "body": "<html>ban</html>"}]), 7, "PAGE")
    assert why is None and len(batches) == 1 and batches[0]["hasMore"] is False         # ends at the first batch
    assert batches[0]["_refused"] == "batch 2 refused: HTTP 418"
    batches, why = ext_listing.default_listing(Captures([]), 7, "OTHER")
    assert batches is None and why.startswith("no first batch")


def test_the_walk_reads_the_default_order_when_asked(tmp_path, monkeypatch):
    monkeypatch.setattr(ext_listing, "pause", lambda a, b: None)
    monkeypatch.setattr(ext_listing, "open_search", lambda bridge, q, out, summary: (7, None))
    monkeypatch.setattr(ext_listing, "sort_listing", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sorted")))
    monkeypatch.setattr(ext_listing, "default_listing",
                        lambda bridge, tab, html: ([{"total": 5, "cursor": 1, "hasMore": False}], None))

    class Bridge:
        def call(self, op, **a):
            return {"html": ""} if op == "page" else None
    monkeypatch.setattr(ext_listing, "Listing", lambda out, q: type("L", (), {"kept": 0, "ads": 0, "skipped": 0,
                                                                               "add": lambda self, b, no: 0})())
    summary = {"batches": 0, "stop": None}
    assert ext_listing.walk(Bridge(), "q", str(tmp_path), 0, True, summary, ext_listing.DEFAULT) == 0
    assert summary["sort"] == "DEFAULT" and summary["batches"] == 1 and summary["stop"] == "hasMore=false"
