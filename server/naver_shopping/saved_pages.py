"""Store pages the owner saved from the owner's own browser. Local files only: nothing here reaches Naver.

Decision 2026-12-04: the store pages answer a direct request with a login gate (13.2 in ARCHITECTURE.md), so the owner
opens the store's link and saves the page; stores/categories reads the file.
"""
import os

from naver_shopping.refs import split_store_link
from scraper_errors import NotFound

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output", "store-pages")


def path_of(store):
    """server/output/store-pages/<slug>.html of a store link."""
    return os.path.join(ROOT, split_store_link(store)["slug"] + ".html")


def saved_at(store):
    """The saved page's modification time (epoch seconds); NotFound says what to save and where."""
    path = path_of(store)
    if not os.path.isfile(path):
        raise NotFound(f"no saved page of this store: open {store} in your browser and save it (Cmd+S) as {path}")
    return os.path.getmtime(path)


def read(store):
    with open(path_of(store), encoding="utf-8", errors="replace") as f:
        return f.read()
