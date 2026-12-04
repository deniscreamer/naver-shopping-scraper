"""stores/categories reads a page the owner saved (2026-12-04), offline."""
import os
import shutil

import pytest

import cache
from naver_shopping import api, parsers, saved_pages
from scraper_errors import NotFound

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
BAUATO = "https://smartstore.naver.com/bauato"


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    cache._store.clear()
    monkeypatch.setattr(saved_pages, "ROOT", str(tmp_path))
    yield tmp_path
    cache._store.clear()


def save(root, fixture, slug):
    shutil.copy(os.path.join(FX, fixture), root / f"{slug}.html")


def test_the_tree_with_products(root):
    save(root, "store_best_bauato.html", "bauato")
    out = api.store_categories(BAUATO)
    assert (out["store"]["id"], out["store"]["slug"], out["count"]) == ("101990134", "bauato", 10)
    first, second = out["results"][:2]
    assert first["product_count"] == len(first["products"]) == 8
    assert first["products"][0]["id"] == "10254169211" and first["products"][0]["link"].endswith("/bauato/products/10254169211")
    assert first["link"].endswith("/bauato/category/" + first["id"])
    assert second["products"] is None and second["naver_category_ids"] == ["50001380"]
    assert [c["name"] for c in second["children"]] == ["5,000mAh", "10,000mAh", "20,000mAh"]
    assert {c["parent_id"] for c in second["children"]} == {second["id"]} and second["children"][0]["products"] is None
    assert out["results"][-1]["is_all_products"] and out["results"][-1]["naver_category_ids"] is None


def test_a_brand_store_is_read_by_its_link_slug(root):
    """Its channel url (ibs) is not its link's slug (drbrian)."""
    save(root, "brand_best_drbrian.html", "drbrian")
    out = api.store_categories("https://brand.naver.com/drbrian")
    assert out["count"] == 18
    assert out["results"][0]["products"][0]["link"] == "https://brand.naver.com/drbrian/products/4625809272"


def test_a_missing_useless_or_foreign_page_is_not_found(root):
    with pytest.raises(NotFound, match="open https://smartstore.naver.com/bauato in your browser"):
        api.store_categories(BAUATO)
    (root / "bauato.html").write_text("<html>login</html>")
    with pytest.raises(NotFound, match="no store data"):
        api.store_categories(BAUATO)
    save(root, "store_best_seragio.html", "bauato")
    with pytest.raises(NotFound, match="another store"):
        api.store_categories(BAUATO)


def test_a_new_save_is_read_at_once(root):
    save(root, "store_best_bauato.html", "bauato")
    os.utime(root / "bauato.html", (1, 1))
    assert api.store_categories(BAUATO)["saved_at"] == "1970-01-01T00:00:01Z"
    os.utime(root / "bauato.html", (2, 2))
    assert api.store_categories(BAUATO)["saved_at"] == "1970-01-01T00:00:02Z"


def test_the_parser_never_raises():
    assert parsers.parse_store_categories(None) is None
    page = 'window.__PRELOADED_STATE__={"channel":{"channelUid":"x"},"categoryMenu":{"firstCategories":[1],"storeCategoryTree":{"subCategories":[null]}}}'
    assert parsers.parse_store_categories(page)["count"] == 1
