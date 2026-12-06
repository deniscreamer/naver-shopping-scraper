from unittest.mock import Mock

import pytest

from naver_api_client import ApiError
from store_preview import category_listing, preview

CATEGORY = "9dbd65c6b0bb4337b26928cdaa2d8895"


@pytest.mark.parametrize("url,selected", [
    ("https://brand.naver.com/smnovella", None),
    ("https://smartstore.naver.com/aronica", None),
    (f"https://brand.naver.com/wigglewiggle/category/{CATEGORY}?cp=1", CATEGORY),
    (f"https://smartstore.naver.com/shop/category/{CATEGORY}?cp=2", CATEGORY),
])
def test_reads_only_the_supplied_page(url, selected):
    node = {"id": CATEGORY, "parent_id": "root", "name": "section", "level": 2, "link": url, "children": []}
    root = dict(node, id="root", parent_id=None, level=1, children=[node])
    api = Mock()
    api.store_page.return_value = {"url": url, "store": {}, "pagination": None, "products": [],
                                   "saved_to": "saved", "categories": [root], "opened_via": "store_sheet"}
    result = preview(api, url)
    api.store_page.assert_called_once_with(url)
    if selected:
        assert result["category"]["id"] == selected and "categories" not in result
        api.store_page.return_value["url"] = url.split("/category/")[0]
        with pytest.raises(ValueError, match="Unexpected destination"):
            preview(api, url)
    else:
        assert [row["id"] for row in result["categories"]] == ["root", CATEGORY]


@pytest.mark.parametrize("second,complete,reason,count", [
    ((2, ["b", "c"]), True, "total_reached", 3),
    ((1, ["a", "b"]), False, "unexpected_page", 2),
    ((2, ["a", "b"]), False, "no_new_ids", 2),
    (None, False, "read_error", 2),
])
def test_collect_category_pages(second, complete, reason, count):
    base = f"https://brand.naver.com/wigglewiggle/category/{CATEGORY}"

    def response(n, ids):
        return {"url": f"{base}?cp={n}", "store": {}, "categories": [], "saved_to": str(n), "opened_via": "category_sheet",
                "pagination": {"page": n, "page_size": 2, "total_count": 3}, "products": [{"id": x} for x in ids]}

    api = Mock()
    api.store_page.side_effect = [response(1, ["a", "b"]), response(*second) if second else ApiError(503, "wall")]
    report = category_listing(api, f"{base}?cp=9")
    assert [c.args[0] for c in api.store_page.call_args_list] == [f"{base}?cp=1", f"{base}?cp=2"]
    assert (report["complete"], report["stop_reason"], report["unique_product_count"]) == (complete, reason, count)
    assert len(report["products"]) == count
    assert report["pages"][0]["new_ids"] == 2 and report["opened_via"] == "category_sheet"


def test_all_pages_refuses_homepage_before_read():
    api = Mock()
    with pytest.raises(ValueError, match="category URL"):
        category_listing(api, "https://smartstore.naver.com/aronica")
    api.store_page.assert_not_called()
