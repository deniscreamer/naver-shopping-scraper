"""listing_lens.py: offline, from hand-made store_preview.py reports."""
import json
import subprocess
import sys

import pytest

import listing_lens

CATEGORY = "9b5750c915d64aaebf091c553c059141"


def product(pid, name, status="SALE", naver="50003353", navigations=(CATEGORY,), image=True):
    return {"id": pid, "name": name, "link": f"https://smartstore.naver.com/cellardoor/products/{pid}", "status": status,
            "images": [f"https://shop-phinf.pstatic.net/{pid}.jpg"] if image else [],
            "pricing": {"sale_price": 9000, "discounted_price": 8000}, "reviews": {"count": 3},
            "category": {"id": naver, "name": "초/향초"}, "store_category_ids": list(navigations)}


REPORT = {"scope": "category", "url": f"https://smartstore.naver.com/cellardoor/category/{CATEGORY}",
          "category_id": CATEGORY, "store": {"name": "셀라문"}, "category": {"name": "오브제 캔들"},
          "pagination": {"page": 1, "page_size": 40, "total_count": 3}, "opened_via": "category_sheet",
          "products": [product("1", "곰돌이 캔들"), product("2", "[중고] [B급] 샘플 캔들", status="OUTOFSTOCK", image=False),
                       product("3", "프래그런스 오일 디퓨저 1+1", naver="50014980", navigations=("other",))]}


def test_flags_name_the_problems_a_reviewer_must_see():
    assert listing_lens.flags(REPORT["products"][0], CATEGORY) == []
    assert {label for label, _ in listing_lens.flags(REPORT["products"][1], CATEGORY)} == {"б/у или уценка", "OUTOFSTOCK"}
    found = dict(listing_lens.flags(REPORT["products"][2], CATEGORY))
    assert found["доставка: жидкость/диффузор"] == "bad" and "набор / N шт." in found
    assert any("50014980" in label for label in found) and "у товара в навигации другая категория продавца" in found
    # a leaf the shop prices (shop_pricing.priced, 2026-12-11: Home Scents' 50003356, the holders' 50003354): no flag
    for leaf in ("50003356", "50006997", "50003354"):
        assert not any("нет правила цены" in label for label, _ in listing_lens.flags(product("5", "석고방향제",
                                                                                              naver=leaf), CATEGORY))
    assert listing_lens.flags(product("4", "캔들라이터 소이캔들"), CATEGORY) == []        # a shop name, not a lighter


def test_summary_and_page():
    s = listing_lens.summary(REPORT)
    assert (s["received"], s["total"], s["opened_via"], s["shipping_flags"]) == (3, 3, "category_sheet", 1)
    page = listing_lens.build([REPORT], {CATEGORY: ["Sculptural Candles › Animals & Characters"]}, "t")
    assert page.count('class="c"') == 3 and "нет фото" in page and "?type=f300" in page
    assert "Animals &amp; Characters" in page and "<td>да</td>" in page


def test_homepage_reports_are_refused():
    with pytest.raises(ValueError, match="not a category report"):
        listing_lens.build([dict(REPORT, scope="homepage")], {}, "t")


def test_taxonomy_tsv_and_the_command(tmp_path):
    tsv = tmp_path / "tax.tsv"
    tsv.write_text("Раздел\tПодраздел\tID категории продавца\nJar Candles\t—\tx\nGifts\tGift Sets\tx\nJar Candles\t—\tx\n",
                   encoding="utf-8")
    assert listing_lens.load_taxonomy(str(tsv)) == {"x": ["Jar Candles", "Gifts › Gift Sets"]}
    report = tmp_path / "01.json"
    report.write_text(json.dumps(REPORT, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "lens"
    done = subprocess.run([sys.executable, listing_lens.__file__, str(report), "--taxonomy", str(tsv), "--out", str(out)],
                          capture_output=True, text=True, check=True)
    assert done.stdout.strip().endswith(str(out / "lens.html")) and (out / "lens.html").exists()
