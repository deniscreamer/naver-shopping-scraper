"""BETA: the search.shopping.naver.com listing for a query, read through the
owner's own Chrome (extension/ + ext_bridge.py). Why not over HTTP or our own
Chrome, and why not a direct fetch: server/docs/EXTENSION.md.

    .venv/bin/python server/ext_listing.py "남성 골프채 풀세트"
    .venv/bin/python server/ext_listing.py "남성 골프채 풀세트" --max-batches 20 --out golf-mens

Visible UI path (2026-11-01): www.naver.com -> mouse click on 쇼핑 (it opens a
new tab) -> click the shopping search box, type the query key by key, Enter ->
search.shopping.naver.com/ns/search -> a click on 리뷰 많은순 (SORT, the owner
2026-11-21): the first batch is the page's own sorted answer; every next batch
is loaded by the PAGE when the wheel scrolls to the end of the list, and the
adapter copies the page's own paged-composite-cards answer. Until hasMore=false
or --max-batches.

Upstream stops: interactive verification is reported (notify.py) and waited for
HUMAN_WAIT_S while the owner answers it in that Chrome window; an
access-restriction page ("접속이 일시적으로 제한", HTTP 418) or any refused batch
stops the run, never retried. A login gate (nid.naver.com) is never waited for
(the owner 2026-11-07: there is no account; the naver.com -> 쇼핑 path again
resets the session): check raises LoginGate, open_search closes its tabs and
takes the path again (LOGIN_RESETS times).

Output under server/output/ext-listing/<run>/:
  listing.jsonl  one line per unique Naver store product (composite.listing_row
                 + query / batch / seen_at); ads are kept, flagged is_ad
  summary.json   counts, last cursor, total, stop reason
summary.json is written on every exit. Exit code: 0 done or --max-batches reached;
1 stalled, layout changed (no search box / no first batch) or an adapter error;
2 the extension did not connect; 3 an upstream stop (verification not answered,
login gate after the resets, access-restriction page or refused batch).
"""
import argparse
import base64
import html as html_lib
import json
import os
import random
import re
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timezone

import config
from ext_bridge import ExtBridge, ExtError
from naver_shopping import composite
from notify import notify

OUTPUT_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "ext-listing")
HOME = "https://www.naver.com/"
SHOPPING_LINK = 'a.link_service[href="https://shopping.naver.com/ns/home"]'
SEARCH_BOXES = ('input[class*="_searchInput_search_text"]', 'input[placeholder]', 'input[type="search"]')
LISTING = "paged-composite-cards"
CONNECT_WAIT_S = 600       # for the extension to (re)connect
HUMAN_WAIT_S = config.NAVER_CAPTCHA_WAIT_S     # a captcha is reported and waited for this long (default 600 s)
CAPTCHA_INPUT = 'input[type="text"]'           # the answer field on Naver's captcha page (2026-11-05)
SCROLLS_PER_BATCH = 25     # wheel scrolls before a batch counts as stalled
# 2026-11-12, the owner: a long listing read (jobs read 32 to 200 batches a query from the top) is spread out, not
# one burst: a short random rest before each next batch is scrolled for, a longer one every REST_EVERY batches
BATCH_REST_S = (3, 7)
REST_EVERY, LONG_REST_S = 10, (20, 40)
FULL_HTML = 5_000_000      # chars: the whole ns/search document (~0.7 MB)
# a human clears these in the window; NOT "ncpt.naver.com" alone (real pages load it too);
# the login gate is told by the URL (nid.naver.com): "nidlogin.login" is also an ordinary header link
HUMAN_WALLS = ('title="captcha"', "wtm_captcha")
# these end the run
HARD_WALLS = ("접속이 일시적으로 제한", "internal-error", "에러페이지")
LOGIN_RESETS = 2           # a login gate: the naver.com path again, this many times
# the search page's own box and its clear button (probed 2026-11-07: the clear button is the visible one; the
# "_searchInput_button_delete" one is 0 x 0); typing without clearing inserts at the caret
SEARCH_BOX = 'input[class*="_searchInput_search_text"]'
SEARCH_CLEAR = 'button[class*="_searchInput_button_clear"]'


# The listing's order (the owner 2026-11-21: "리뷰 많은순 by default: the best cards come first"). Probed 2026-11-21
# (query 여성 골프 바람막이 점퍼, the owner's Chrome): the search page's sort buttons carry
# aria-labelledby="sort_<NAME>" (RECOMMEND the page's own default, REVIEW, PURCHASE, RECENT, LOW_PRICE, HIGH_PRICE);
# a click on sort_REVIEW routes the same tab client-side to ns/search?...&sort=REVIEW (no reload, no new tab) and the
# page fetches paged-composite-cards?cursor=1&...&sort=RECOMMEND_REVIEW: that answer is the sorted first batch (total
# 3724 against 4878 unsorted: the sort leaves out cards with no reviews' ranking); the HTML's embedded first batch
# stays the UNSORTED one, and every next scroll keeps sort=RECOMMEND_REVIEW. A query typed into the page's own box
# (search_again) is not re-sorted here: only the listing reads (walk, ext_listing_tab) are.
SORT = "REVIEW"
# 2026-12-02 (the owner: "Попробуй без сортировки"): the sorted first batch (cursor=1, sort=RECOMMEND_REVIEW) was
# refused HTTP 418 for every query read on 2026-12-01/02 (캐릭터 골프 헤드커버 at 08:05, 10:06 and 21:17 UTC, 골프장갑
# at 21:29), while the page itself loaded (its default order counted 4325 and 126618). DEFAULT reads the page's own
# order: no sort click, the HTML's embedded first batch, then the page's own next batches. Chosen per call (`sort`).
DEFAULT = "DEFAULT"
SORTS = (SORT, DEFAULT)
SORT_BUTTON = 'button[aria-labelledby="sort_{}"]'
SORT_PARAM = {"REVIEW": "sort=RECOMMEND_REVIEW"}   # the page's own batch requests under that sort
SORT_WAIT_S = 20
# 2026-11-29 (the Boston bags' scroll): since 2026-11-28 every sorted listing whose first batch had 50 cards was refused
# its batch 2 (HTTP 418), 6 of 6; every one with 47 cards read on (4 of 4); before, both read on (20 and 30 runs). The
# refused answer's URL (request context is a header and is never read, R-EXT-1), status and the start of its body
# are logged and kept (refused_detail) to tell a page-2 refusal from an access-restriction page or a stray request.
BODY_HEAD = 300


def short_url(url):
    """A captured answer's URL without scheme and host: the path and its query (the cursor, the sort, the query)."""
    parts = urllib.parse.urlsplit(url or "")
    return (parts.path + ("?" + parts.query if parts.query else ""))[:800]


def refused_detail(capture, captures):
    """What a refused batch answer says: its URL, status, body length and head (tags dropped, spaces folded), and the
    URL and status of every capture of that poll (a stray or unsorted request shows there)."""
    body = capture.get("body") or ""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", body)).strip()
    return {"url": short_url(capture.get("url")), "status": capture.get("status"), "body_len": len(body),
            "body_head": text[:BODY_HEAD], "at": capture.get("at"),
            "captures": [{"url": short_url(c.get("url")), "status": c.get("status")} for c in captures]}


def first_batch_note(capture, parsed):
    """The sorted first batch's URL and card count (2026-11-29: 50 cards was refused its batch 2 since 2026-11-28)."""
    return {"url": short_url(capture.get("url")), "cards": len(parsed.get("data") or []),
            "cursor": parsed.get("cursor"), "total": parsed.get("total")}


def sort_listing(bridge, tab, out_dir, sort=SORT):
    """The search tab re-sorted through its visible sort button -> ([its first batch, ...], None) or
    (None, why). The answers the page fetched while loading (the unsorted order) are dropped first; only answers of
    the sorted requests are kept. No sorted answer in SORT_WAIT_S, a missing button or a refused answer: no listing
    (never the unsorted one in its place)."""
    bridge.call("captures", tabId=tab, pattern=LISTING)          # the unsorted batches of the page's load: dropped
    button = SORT_BUTTON.format(sort)
    if not (bridge.call("query", tabId=tab, selector=button) or {}).get("visible"):
        log(f"STOP: no sort button {sort}; {screenshot(bridge, tab, out_dir, 'sort')}")
        return None, f"no sort button {sort} on the search page (layout changed?)"
    pause(1.2, 2.5)
    bridge.call("click", tabId=tab, selector=button)
    want, got = SORT_PARAM[sort], []
    for _ in range(SORT_WAIT_S * 2):
        time.sleep(0.5)
        got = [c for c in bridge.call("captures", tabId=tab, pattern=LISTING) or [] if want in (c.get("url") or "")]
        if got:
            break
    if not got:
        log(f"STOP: no sorted batch after the {sort} click; {screenshot(bridge, tab, out_dir, 'sort')}")
        return None, f"no batch sorted by {sort} within {SORT_WAIT_S} s of the click"
    batches = []
    for capture in got:
        parsed = composite.batch_from_answer(capture.get("body"))
        if capture.get("status") != 200 or parsed is None:
            log(f"sorted batch refused: {json.dumps(refused_detail(capture, got), ensure_ascii=False)}")
            return None, f"sorted batch refused: HTTP {capture.get('status')}"
        batches.append(parsed)
    first = first_batch_note(got[0], batches[0])
    batches[0]["_first"] = first
    log(f"sorted by {sort}: total {batches[0].get('total')}; first batch {first['cards']} cards, cursor "
        f"{first['cursor']}, {first['url']}")
    return batches, None


def default_listing(bridge, tab, html):
    """The search tab in the page's own order (no sort click) -> ([its first batch, ...], None) or (None, why): the
    HTML's embedded first batch, then any batch the page fetched while loading (one with the first batch's cursor or
    an earlier one dropped). A refused answer among them ends the listing at the batches before it (hasMore false,
    `_refused` on the first batch)."""
    first = composite.first_batch(html)
    if not isinstance(first, dict) or not isinstance(first.get("data"), list):
        log("STOP: no embedded first batch in the search page")
        return None, "no first batch in the search page (layout changed?)"
    batches, got = [first], bridge.call("captures", tabId=tab, pattern=LISTING) or []
    for capture in got:
        parsed = composite.batch_from_answer(capture.get("body"))
        if capture.get("status") != 200 or parsed is None:
            # 2026-12-02 (the owner: a pilot of 5 from the first batch): a batch the page fetched by itself while
            # loading refused ends the listing at the batches read so far, never a retry
            log(f"default-order batch refused, the listing ends at batch {len(batches)}: "
                f"{json.dumps(refused_detail(capture, got), ensure_ascii=False)}")
            batches[-1]["hasMore"] = False
            batches[0]["_refused"] = f"batch {len(batches) + 1} refused: HTTP {capture.get('status')}"
            break
        if _cursor(parsed) > _cursor(batches[-1]):
            batches.append(parsed)
    first_note = {"url": "embedded in the search page", "cards": len(first.get("data") or []),
                  "cursor": first.get("cursor"), "total": first.get("total")}
    batches[0]["_first"] = first_note
    log(f"default order: total {first.get('total')}; first batch {first_note['cards']} cards, cursor "
        f"{first.get('cursor')}; {len(batches) - 1} more fetched while loading")
    return batches, None


def _cursor(batch):
    try:
        return int((batch or {}).get("cursor") or 0)
    except (TypeError, ValueError):
        return 0


class LoginGate(Exception):
    """Naver's login page (nid.naver.com) on the way: not waited for, the path is taken again."""


def log(msg):
    print(f"ext-listing: {msg}", flush=True)


def pause(a, b):
    time.sleep(random.uniform(a, b))


# ---- walls --------------------------------------------------------------------------

def screenshot(bridge, tab, out_dir, name):
    try:
        data = bridge.call("screenshot", tabId=tab)
        path = os.path.join(out_dir, f"{name}.png")
        with open(path, "wb") as f:
            f.write(base64.b64decode(data.split(",", 1)[1]))
        return path
    except Exception as e:
        return f"(no screenshot: {e})"


# The captcha the adapter is waiting on, for GET /captcha (a separate watcher relays it to the owner; the collection
# only waits). {"status": "none"} until the first captcha; then waiting / solved / timed_out with its details.
_captcha_lock = threading.Lock()
_captcha = {"status": "none"}


def captcha_state():
    with _captcha_lock:
        return dict(_captcha)


def _set_captcha(**state):
    with _captcha_lock:
        _captcha.clear()
        _captcha.update(state, at=datetime.now(timezone.utc).isoformat(timespec="seconds"))


_TAG_RE = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.S | re.I)
_QUESTION_RE = re.compile(r"[^\n.!]{8,200}\?")


def captcha_question(page_html):
    """The question a captcha page asks (seen 2026-11-05: "What is the first number of the store's phone number?"
    under a receipt picture), or None."""
    text = html_lib.unescape(_TAG_RE.sub("\n", page_html or ""))
    found = [q.strip() for q in _QUESTION_RE.findall(text) if q.strip()]
    return found[-1] if found else None


def walls(bridge, tab):
    page = bridge.call("page", tabId=tab) or {}
    html, url = page.get("html") or "", page.get("url") or ""
    hard = [m for m in HARD_WALLS if m in html]
    human = [m for m in HUMAN_WALLS if m in html]
    if "nid.naver.com" in url:
        raise LoginGate(url[:120])
    return page, hard, human


def check(bridge, tab, step, out_dir, summary=None):
    """True to go on. Waits HUMAN_WAIT_S for the owner to answer interactive verification; False on an access
    restriction; raises LoginGate on a login page. summary["status"] reads "captcha" while it waits (the HTTP job
    shows it)."""
    summary = summary if summary is not None else {}
    page, hard, human = walls(bridge, tab)
    log(f"[{step}] {page.get('url')} title={page.get('title')!r}")
    if hard:
        shot = screenshot(bridge, tab, out_dir, f"{step}-blocked")
        log(f"STOP at {step}: {hard}; {shot}")
        notify("blocked", f"Naver blocked the listing at {step}", url=page.get("url"), markers=hard, screenshot=shot)
        return False
    if not human:
        return True
    shot, question = _show_captcha(bridge, tab, out_dir, step, page, human, 1)
    log(f"CAPTCHA at {step}: {human}; waiting {HUMAN_WAIT_S} s for a human; question: {question!r}; {shot}")
    summary["status"] = "captcha"
    t0 = time.monotonic()
    seen = 1
    _set_captcha(status="waiting", step=step, attempt=1, question=question, screenshot=shot, url=page.get("url"),
                 wait_s=HUMAN_WAIT_S)
    while time.monotonic() - t0 < HUMAN_WAIT_S:
        time.sleep(3)
        page, hard, human = walls(bridge, tab)
        if hard:
            log(f"STOP at {step} after the captcha: {hard}")
            _set_captcha(status="blocked", step=step, attempt=seen, after_s=int(time.monotonic() - t0))
            return False
        if not human:
            log(f"[{step}] captcha solved after {int(time.monotonic() - t0)} s")
            _set_captcha(status="solved", step=step, attempt=seen, after_s=int(time.monotonic() - t0))
            summary["status"] = "running"
            pause(2, 3)
            return True
        if captcha_question(page.get("html")) != question:          # a wrong answer: a new captcha
            seen += 1
            shot, question = _show_captcha(bridge, tab, out_dir, step, page, human, seen)
            log(f"CAPTCHA again at {step} (#{seen}): question: {question!r}; {shot}")
            _set_captcha(status="waiting", step=step, attempt=seen, question=question, screenshot=shot,
                         url=page.get("url"), wait_s=HUMAN_WAIT_S - int(time.monotonic() - t0))
    log(f"STOP: captcha at {step} not solved in {HUMAN_WAIT_S} s")
    _set_captcha(status="timed_out", step=step, attempt=seen, after_s=HUMAN_WAIT_S)
    notify("captcha-timeout", f"Captcha at {step} not solved in {HUMAN_WAIT_S} s; listing stopped")
    return False


def _show_captcha(bridge, tab, out_dir, step, page, human, n):
    """Screenshot + question + the page itself (local evidence), the cursor put in the answer field so a human can
    type at once (at the Mac or through a remote-desktop app on a phone), and a notice. -> (screenshot, question).
    Nothing is typed here: the human answers (R-EXT-3)."""
    suffix = "" if n == 1 else f"-{n}"
    shot = screenshot(bridge, tab, out_dir, f"{step}-captcha{suffix}")
    question = captcha_question(page.get("html"))
    try:
        with open(os.path.join(out_dir, f"{step}-captcha{suffix}.html"), "w", encoding="utf-8") as f:
            f.write(page.get("html") or "")
        if (bridge.call("query", tabId=tab, selector=CAPTCHA_INPUT) or {}).get("count"):
            bridge.call("click", tabId=tab, selector=CAPTCHA_INPUT)
    except (OSError, ExtError):
        pass                                       # the notice still goes out
    notify("captcha", f"Captcha at {step}: answer it in Chrome within {HUMAN_WAIT_S // 60} min"
           + (f" (attempt {n})" if n > 1 else ""), url=page.get("url"), markers=human, question=question,
           screenshot=shot)
    return shot, question


# ---- path ---------------------------------------------------------------------------

def open_search(bridge, query, out_dir, summary=None):
    """naver.com -> 쇼핑 -> typed search -> (results tab id, None) or (None, why it stopped). A login gate on the
    way closes the path's tabs and takes it again from naver.com (LOGIN_RESETS times)."""
    for attempt in range(LOGIN_RESETS + 1):
        opened = []
        try:
            return _open_search(bridge, query, out_dir, summary, opened)
        except LoginGate as e:
            log(f"login gate on the way ({e}); closing {len(opened)} tab(s), naver.com again "
                f"({attempt + 1} of {LOGIN_RESETS})")
            for other in opened:
                try:
                    bridge.call("tab_close", tabId=other)
                except ExtError:
                    pass
            pause(3, 6)
    return None, f"login gate after {LOGIN_RESETS} resets"


def _open_search(bridge, query, out_dir, summary, opened):
    tab = bridge.call("tab_open", url=HOME)["tabId"]
    opened.append(tab)
    pause(2.5, 4)
    if not check(bridge, tab, "naver", out_dir, summary):
        return None, "wall at naver.com"
    for _ in range(5):              # 2026-11-05: once in ~50 reads the 쇼핑 link was not drawn yet 3-4 s after load
        if (bridge.call("query", tabId=tab, selector=SHOPPING_LINK) or {}).get("visible"):
            break
        pause(1.5, 2.5)
    clicked = bridge.call("click", tabId=tab, selector=SHOPPING_LINK)
    tab = clicked.get("newTabId") or tab
    opened.append(tab)
    bridge.call("wait_load", tabId=tab, timeoutMs=45000)
    pause(2.5, 4)
    if not check(bridge, tab, "shopping-home", out_dir, summary):
        return None, "wall at the shopping home"
    box = next((s for s in SEARCH_BOXES if (bridge.call("query", tabId=tab, selector=s) or {}).get("visible")), None)
    if not box:
        log(f"STOP: no search box on the shopping home; {screenshot(bridge, tab, out_dir, 'home')}")
        return None, "no search box on the shopping home (layout changed?)"
    pause(1.5, 3)
    bridge.call("click", tabId=tab, selector=box)
    pause(0.4, 0.9)
    bridge.call("type", tabId=tab, text=query)
    pause(0.5, 1.1)
    before = {t["tabId"] for t in bridge.call("tabs") or []} - {tab}   # e.g. a kept search tab of another query
    bridge.call("key", tabId=tab, key="Enter")
    for _ in range(40):                       # the site routes to search.shopping (same tab or a new one)
        time.sleep(0.5)
        hit = [t for t in bridge.call("tabs") if "search.shopping.naver.com" in (t.get("url") or "")
               and t["tabId"] not in before]
        if hit:
            tab = hit[-1]["tabId"]
            break
    opened.append(tab)
    bridge.call("wait_load", tabId=tab, timeoutMs=45000)
    pause(3, 5)
    if not check(bridge, tab, "search", out_dir, summary):
        return None, "wall at the search page"
    for other in set(opened) - {tab}:             # the naver.com / shopping-home tabs are done
        try:
            bridge.call("tab_close", tabId=other)
        except ExtError:
            pass
    return tab, None


def search_again(bridge, tab, query, out_dir):
    """A new search entered into an open search page's own box (clear, type, Enter): the same tab shows the results
    for `query`. -> True, or False when the tab is not a usable search page (gone, another page, no box); an upstream
    stop raises / returns like check (LoginGate; False on an access restriction is reported by the caller's check)."""
    url = next((t.get("url") or "" for t in bridge.call("tabs") or [] if t.get("tabId") == tab), "")
    if "search.shopping.naver.com" not in url:
        return False
    if not (bridge.call("query", tabId=tab, selector=SEARCH_BOX) or {}).get("visible"):
        return False
    bridge.call("click", tabId=tab, selector=SEARCH_BOX)
    pause(0.6, 1.2)
    if (bridge.call("query", tabId=tab, selector=SEARCH_CLEAR) or {}).get("visible"):
        bridge.call("click", tabId=tab, selector=SEARCH_CLEAR)
        pause(0.4, 0.9)
    if (bridge.call("query", tabId=tab, selector=SEARCH_BOX) or {}).get("value"):
        return False                              # not cleared: typing would insert at the caret
    bridge.call("type", tabId=tab, text=query)
    pause(0.5, 1.1)
    bridge.call("key", tabId=tab, key="Enter")
    pause(1.5, 2.5)
    bridge.call("wait_load", tabId=tab, timeoutMs=45000)
    pause(2.5, 4)
    return True


# ---- listing ------------------------------------------------------------------------

class Listing:
    """listing.jsonl writer, one line per unique store product."""

    def __init__(self, out_dir, query):
        self.path = os.path.join(out_dir, "listing.jsonl")
        self.query = query
        self.seen = set()
        self.kept = self.ads = self.skipped = 0

    def add(self, batch, batch_no):
        new = 0
        with open(self.path, "a", encoding="utf-8") as f:
            for product in composite.products(batch):
                row = composite.listing_row(product)
                if row is None:
                    self.skipped += 1
                    continue
                if row["product_id"] in self.seen:
                    continue
                self.seen.add(row["product_id"])
                self.kept += 1
                self.ads += row["is_ad"]
                new += 1
                row.update(query=self.query, batch=batch_no,
                           seen_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return new


def rest(batches):
    """Before the page is scrolled for batch `batches + 1`: a short rest, a longer one after every REST_EVERY."""
    pause(*(LONG_REST_S if batches % REST_EVERY == 0 else BATCH_REST_S))


def next_batches(bridge, tab):
    """The page's listing answers copied so far; if none yet, wheel-scroll until
    the page fetches its next batch -> [captures] in arrival order ([] = stalled)."""
    answers = bridge.call("captures", tabId=tab, pattern=LISTING) or []
    for _ in range(0 if answers else SCROLLS_PER_BATCH):
        bridge.call("scroll", tabId=tab, dy=random.randint(700, 1100))
        pause(0.8, 1.5)
        answers = bridge.call("captures", tabId=tab, pattern=LISTING) or []
        if answers:
            break
    return answers


def run(query, out_dir, max_batches, keep_tab):
    os.makedirs(out_dir, exist_ok=True)
    summary = {"query": query, "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "batches": 0, "stop": None}
    try:
        bridge = ExtBridge().start()
    except OSError as e:
        summary["stop"] = f"bridge port taken ({e}): stop the API server or use POST /listings"
        return finish(summary, out_dir, 2)
    log(f"waiting up to {CONNECT_WAIT_S // 60} min for the extension (Chrome open, adapter loaded) ...")
    if not bridge.wait_connected(CONNECT_WAIT_S):
        summary["stop"] = "the extension did not connect"
        return finish(summary, out_dir, 2)
    try:
        return walk(bridge, query, out_dir, max_batches, keep_tab, summary)
    except ExtError as e:                         # an op failed / timed out / the adapter went away
        summary["stop"] = f"adapter error: {e}"
        return finish(summary, out_dir, 1)


def walk(bridge, query, out_dir, max_batches, keep_tab, summary, sort=SORT):
    tab, why = open_search(bridge, query, out_dir, summary)
    if tab is None:
        summary["stop"] = why
        return finish(summary, out_dir, 1 if why.startswith("no search box") else 3)
    listing = Listing(out_dir, query)
    summary["sort"] = sort
    try:                                          # the page's own filters and its default order's size (2026-11-22:
        html = (bridge.call("page", tabId=tab, headChars=FULL_HTML) or {}).get("html")   # listing_probe.py reads them)
        summary["filters"] = composite.page_filters(html)
        summary["default_total"] = (composite.first_batch(html) or {}).get("total")
    except ExtError:
        _close(bridge, tab, keep_tab)
        raise
    try:
        pending, why = (default_listing(bridge, tab, html) if sort == DEFAULT
                        else sort_listing(bridge, tab, out_dir, sort))
    except ExtError:
        _close(bridge, tab, keep_tab)
        raise
    if pending is None:
        _close(bridge, tab, keep_tab)
        summary["stop"] = why
        return finish(summary, out_dir, 3 if "refused" in why else 1)
    summary["first_batch"] = pending[0].pop("_first", None)
    if pending[0].get("_refused"):                # the default order: the page's own next batch refused (2026-12-02)
        summary["refused"] = pending[0].pop("_refused")
    code = 0                                      # answers the page fetched after the sort click (or load) are kept
    try:
        while pending:
            batch = pending.pop(0)
            summary["batches"] += 1
            new = listing.add(batch, summary["batches"])
            summary.update(total=batch.get("total"), cursor=batch.get("cursor"), has_more=batch.get("hasMore"),
                           kept=listing.kept, ads=listing.ads, skipped=listing.skipped)
            log(f"batch {summary['batches']}: cursor {batch.get('cursor')} of total {batch.get('total')}, "
                f"+{new} new (kept {listing.kept}, ads {listing.ads})")
            if not batch.get("hasMore"):
                summary["stop"] = "hasMore=false"
                break
            if max_batches and summary["batches"] >= max_batches:
                summary["stop"] = f"--max-batches {max_batches}"
                break
            if pending:
                continue
            rest(summary["batches"])
            captures = next_batches(bridge, tab)
            if not captures:
                try:
                    walled = not check(bridge, tab, f"batch-{summary['batches'] + 1}", out_dir, summary)
                except LoginGate:
                    walled = True                 # mid-scroll: the rows so far are kept; a new listing starts over
                if walled:
                    summary["stop"], code = "wall while scrolling", 3
                    break
                captures = next_batches(bridge, tab)
            # the same stall / refused-batch stops as ext_listing_tab.next_batch: a change here is made there too
            if not captures:
                summary["stop"], code = "stalled: the page loaded no next batch", 1
                notify("stalled", f"Listing for {query!r} stalled after {summary['batches']} batches")
                break
            for capture in captures:
                parsed = composite.batch_from_answer(capture.get("body"))
                if capture.get("status") != 200 or parsed is None:
                    shot = screenshot(bridge, tab, out_dir, "batch-refused")
                    summary["stop"], code = f"batch refused: HTTP {capture.get('status')}", 3
                    summary["refused"] = dict(refused_detail(capture, captures), batch=summary["batches"] + 1)
                    log(f"STOP: {summary['stop']}; {shot}; {json.dumps(summary['refused'], ensure_ascii=False)}")
                    notify("blocked", f"Listing for {query!r} refused (HTTP {capture.get('status')})", screenshot=shot)
                    pending = []
                    break
                pending.append(parsed)
            if code:
                break
    finally:
        _close(bridge, tab, keep_tab)
    return finish(summary, out_dir, code)


def _close(bridge, tab, keep_tab):
    if not keep_tab:
        try:
            bridge.call("tab_close", tabId=tab)
        except ExtError:
            pass                                  # the adapter may be gone: keep the real stop reason


def finish(summary, out_dir, code):
    summary["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    log(f"done ({summary['stop']}): {json.dumps(summary, ensure_ascii=False)} -> {out_dir}")
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description="search.shopping listing through the owner's Chrome (beta).")
    parser.add_argument("query", help="search keywords, e.g. 남성 골프채 풀세트")
    parser.add_argument("--max-batches", type=int, default=0, help="stop after N batches of ~50 (default: all)")
    parser.add_argument("--out", help="run name under server/output/ext-listing/ (default: a timestamp)")
    parser.add_argument("--keep-tab", action="store_true", help="leave the results tab open")
    args = parser.parse_args(argv)
    out_dir = os.path.join(OUTPUT_ROOT, args.out or datetime.now().strftime("%Y%m%d-%H%M%S"))
    try:
        return run(args.query, out_dir, args.max_batches, args.keep_tab)
    except KeyboardInterrupt:
        log("interrupted")
        return 1


if __name__ == "__main__":
    sys.exit(main())
