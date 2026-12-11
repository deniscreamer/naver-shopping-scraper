"""A contact sheet of seller-category listings read by store_preview.py (2026-12-06): one block per category, every
listed product as a thumbnail with its price, status and flags, to judge a collection by eye before going on.

Reads saved store_preview.py JSON reports only (no API call); the browser loads the thumbnails from Naver's image CDN.
Optional --taxonomy: the owner's «Таксономия v2» tab saved as TSV (File > Download > TSV), to show the menu sections
each category feeds. The page is written outside git: scripts/output/listing-lens/<run>/lens.html (or --out).

  .venv/bin/python scripts/store_preview.py <category link> > <dir>/01.json      # one category, one page
  .venv/bin/python scripts/listing_lens.py <dir>/*.json [--taxonomy taxonomy.tsv] [--out <dir>]
"""
import argparse
import csv
import html
import json
import os
import re
from datetime import datetime
from typing import Any

import shop_pricing

ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT = os.path.join(ROOT, "output", "listing-lens")
SHOP = "chouxcandles"                  # the shop whose taxonomy tab the sheet shows (its price rule: shop_pricing)
# (label, pattern on the Korean name, css class). Shipping: ShopNShip's prohibited list, 2026-12-06.
FLAGS = [
    ("доставка: жидкость/диффузор", re.compile(r"디퓨저|오일|스프레이|미스트|향수|에센셜"), "bad"),
    ("доставка: спички/зажигалка", re.compile(r"성냥|(?<!캔들)라이터"), "bad"),
    ("б/у или уценка", re.compile(r"중고|B급|리퍼|하자"), "warn"),
    ("набор / N шт.", re.compile(r"1\+1|\d+\s*(?:개|종|P|p)\b|세트|SET"), "info"),
]


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def load_taxonomy(path: str | None) -> dict[str, list[str]]:
    """Seller category id -> the menu sections (Раздел › Подраздел) of its rows in the taxonomy TSV."""
    if not path:
        return {}
    out: dict[str, list[str]] = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            cid = row.get("ID категории продавца") or ""
            sub = row.get("Подраздел") or "—"
            name = (row.get("Раздел") or "") + ("" if sub == "—" else f" › {sub}")
            if cid and name and name not in out.setdefault(cid, []):
                out[cid].append(name)
    return out


def flags(product: dict[str, Any], category_id: str) -> list[tuple[str, str]]:
    name = product.get("name") or ""
    found = [(label, css) for label, rx, css in FLAGS if rx.search(name)]
    naver = product.get("category") or {}
    # a leaf the shop prices on purpose (shop_pricing.priced: the candles, the six home-scent leaves, the holders;
    # 2026-12-11: the leaf 50003353 alone had been written here, every home scent flagged "no price rule")
    if naver.get("id") and not shop_pricing.priced(SHOP, str(naver["id"])):
        found.append((f"Naver {naver.get('name')} ({naver['id']}): нет правила цены", "warn"))
    if product.get("status") and product["status"] != "SALE":
        found.append((str(product["status"]), "warn"))
    navigations = product.get("store_category_ids")
    if navigations is not None and category_id not in navigations:
        found.append(("у товара в навигации другая категория продавца", "info"))
    return found


def card(product: dict[str, Any], category_id: str) -> str:
    image = (product.get("images") or [None])[0]
    pricing = product.get("pricing") or {}
    price = pricing.get("discounted_price") or pricing.get("sale_price")
    reviews = (product.get("reviews") or {}).get("count", 0)
    marks = "".join(f'<span class="f {css}">{esc(label)}</span>' for label, css in flags(product, category_id))
    picture = f'<img loading="lazy" src="{esc(image)}?type=f300">' if image else '<div class="noimg">нет фото</div>'
    return (f'<div class="c"><a href="{esc(product.get("link"))}" target="_blank">{picture}</a>'
            f'<div class="n">{esc(product.get("name"))}</div>'
            f'<div class="m">{esc(product.get("id"))} · {esc(price or "—")} ₩ · ★{esc(reviews)}</div>{marks}</div>')


def summary(report: dict[str, Any]) -> dict[str, Any]:
    products = report.get("products") or []
    pagination = report.get("pagination") or {}
    bad = sum(1 for p in products if any(css == "bad" for _, css in flags(p, report.get("category_id") or "")))
    return {"store": (report.get("store") or {}).get("name") or report.get("url"),
            "category": (report.get("category") or {}).get("name") or report.get("category_id"),
            "received": len(products), "total": pagination.get("total_count"), "page": pagination.get("page"),
            "opened_via": report.get("opened_via"), "shipping_flags": bad}


def build(reports: list[dict[str, Any]], taxonomy: dict[str, list[str]], title: str) -> str:
    rows, blocks = [], []
    for report in reports:
        if report.get("scope") != "category":
            raise ValueError(f"not a category report: {report.get('url')}")
        s, cid = summary(report), report.get("category_id") or ""
        complete = s["total"] is not None and s["received"] >= s["total"]
        rows.append(f"<tr><td>{esc(s['store'])}</td><td>{esc(s['category'])}</td><td>{s['received']}</td>"
                    f"<td>{esc(s['total'])}</td><td>{'да' if complete else 'нет (страница ' + esc(s['page']) + ')'}</td>"
                    f"<td>{esc(s['opened_via'])}</td><td>{s['shipping_flags']}</td></tr>")
        sections = "; ".join(taxonomy.get(cid, [])) or "—"
        blocks.append(
            f'<h2>{esc(s["store"])} — {esc(s["category"])} <small>({esc(cid)})</small></h2>'
            f'<p class="m">Листинг: <a href="{esc(report.get("url"))}">{esc(report.get("url"))}</a> · открыт через '
            f'{esc(s["opened_via"])} · получено {s["received"]} из {esc(s["total"])}<br>Разделы меню: {esc(sections)}</p>'
            f'<div class="g">{"".join(card(p, cid) for p in report.get("products") or [])}</div>')
    style = ("body{font:13px system-ui;margin:16px}.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px}"
             ".c{border:1px solid #ddd;border-radius:6px;padding:6px}.c img,.noimg{width:100%;aspect-ratio:1;object-fit:cover;border-radius:4px;background:#eee}"
             ".n{font-size:12px;height:3.6em;overflow:hidden}.m{color:#666;font-size:11px}"
             ".f{display:inline-block;font-size:10px;border-radius:3px;padding:1px 4px;margin:2px 2px 0 0}"
             ".bad{background:#fdd;color:#900}.warn{background:#fec;color:#850}.info{background:#e8eefc;color:#235}"
             "table{border-collapse:collapse}td,th{border:1px solid #ddd;padding:3px 8px}")
    head = ("<tr><th>Магазин</th><th>Категория</th><th>Получено</th><th>Total</th><th>Полный</th>"
            "<th>Открыт через</th><th>Флаг доставки</th></tr>")
    return (f'<!doctype html><meta charset="utf-8"><title>{esc(title)}</title><style>{style}</style>'
            f"<h1>{esc(title)}</h1><table>{head}{''.join(rows)}</table>{''.join(blocks)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reports", nargs="+", help="store_preview.py JSON reports of seller categories")
    parser.add_argument("--taxonomy", help="the taxonomy tab saved as TSV, for the menu sections of each category")
    parser.add_argument("--out", help="output folder (default scripts/output/listing-lens/<run>)")
    args = parser.parse_args()
    reports = []
    for path in args.reports:
        with open(path, encoding="utf-8") as f:
            reports.append(json.load(f))
    out = args.out or os.path.join(OUTPUT, datetime.now().strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out, exist_ok=True)
    page = os.path.join(out, "lens.html")
    with open(page, "w", encoding="utf-8") as f:
        f.write(build(reports, load_taxonomy(args.taxonomy), f"Листинги категорий: {len(reports)}"))
    for report in reports:
        print(json.dumps(summary(report), ensure_ascii=False))
    print(page)


if __name__ == "__main__":
    main()
