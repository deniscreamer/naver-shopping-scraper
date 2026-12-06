"""Read a store homepage or collect a selected seller category via the local /stores/page API."""
import argparse
import json
import re
import sys
from contextlib import redirect_stdout
from urllib.parse import urlsplit

from requests import RequestException

from naver_api_client import ApiError, NaverApiClient
from naver_types import StoreMenuCategory, StorePageProduct


def category_id(url: str) -> str | None:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or parts.hostname not in {"brand.naver.com", "smartstore.naver.com"}:
        raise ValueError("Expected a brand.naver.com or smartstore.naver.com store URL")
    match = re.fullmatch(r"/[^/]+(?:/category/([A-Za-z0-9]+))?/?", parts.path)
    if not match:
        raise ValueError("Expected a store homepage or /<store>/category/<id>")
    return match.group(1)


def menu_rows(nodes: list[StoreMenuCategory]):
    for node in nodes:
        yield {k: node[k] for k in ("id", "parent_id", "name", "level", "link")}
        yield from menu_rows(node["children"])


def preview(api: NaverApiClient, url: str) -> dict:
    selected = category_id(url)
    page = api.store_page(url)
    if category_id(page["url"]) != selected:
        raise ValueError(f"Unexpected destination for {url}: {page['url']}")
    rows = menu_rows(page["categories"])
    products = page["products"]
    result = {"scope": "category" if selected else "homepage", "url": page["url"], "store": page["store"],
              "pagination": page["pagination"], "product_count_on_page": len(products),
              "products": products, "opened_via": page["opened_via"], "saved_to": page["saved_to"]}
    if selected:
        result["category_id"] = selected
        result["category"] = next((row for row in rows if row["id"] == selected), None)
    else:
        result["categories"] = list(rows)
    return result


def category_listing(api: NaverApiClient, url: str) -> dict:
    selected = category_id(url)
    if not selected:
        raise ValueError("--all-pages requires a category URL")
    base = urlsplit(url)._replace(query="", fragment="").geturl()
    products: dict[str, StorePageProduct] = {}
    pages: list[dict] = []
    report: dict = {"scope": "category", "url": base, "category_id": selected, "pages": pages,
                    "total_count": None, "complete": False}
    requested = 1
    while True:
        try:
            page = preview(api, f"{base}?cp={requested}")
        except (ApiError, RequestException, ValueError) as exc:
            reason = "read_error"
            report.update(failed_page=requested, error=str(exc))
            break
        pagination = page["pagination"] or {}
        actual = pagination.get("page")
        total = pagination.get("total_count")
        size = pagination.get("page_size")
        ids = [p["id"] for p in page["products"] if p["id"]]
        entry = {"requested_page": requested, "pagination": page["pagination"], "product_ids": ids,
                 "new_ids": 0, "saved_to": page["saved_to"]}
        pages.append(entry)
        if requested == 1:
            report.update(store=page["store"], category=page["category"], total_count=total,
                          opened_via=page["opened_via"])
        if actual is None or total is None or total < 0 or not size or size < 1:
            reason = "missing_or_invalid_pagination"
            break
        if actual != requested:
            reason = "unexpected_page"
            break
        if total != report["total_count"] or size != pages[0]["pagination"]["page_size"]:
            reason = "pagination_changed"
            break
        before = len(products)
        for product in page["products"]:
            if product["id"]:
                products.setdefault(product["id"], product)
        entry["new_ids"] = len(products) - before
        if len(products) == total:
            report["complete"] = True
            reason = "total_reached"
            break
        if len(products) > total:
            reason = "total_exceeded"
            break
        if not entry["new_ids"]:
            reason = "no_new_ids"
            break
        if requested * size >= total or requested >= 9999:
            reason = "page_limit_reached"
            break
        requested += 1

    report.update(products=list(products.values()), unique_product_count=len(products), stop_reason=reason)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Store homepage or category URL, including the desired cp")
    parser.add_argument("--all-pages", action="store_true", help="Collect the selected category from cp=1")
    args = parser.parse_args()
    try:
        read = category_listing if args.all_pages else preview
        with redirect_stdout(sys.stderr):  # client retry messages do not belong in the JSON report
            result = read(NaverApiClient(), args.url)
    except (ApiError, RequestException, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.all_pages and not result["complete"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
