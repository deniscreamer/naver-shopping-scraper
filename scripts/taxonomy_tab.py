"""The owner's taxonomy tab (NAVER_CATEGORY_SHEET_URL, «Таксономия v2»): which seller categories feed a shop's menu
section, for `job.py new --section` (the owner, 2026-12-06: every source of the section, from the tab's own links).

One row per section and seller category: the section's Shopify tag (`<shop>:leaf:<section>`), the store, the seller's
category name and its listing link, whether it is ready to collect and why not. A seller category may feed several
sections, and a section has many sources: every ready row is a source, the others are said, never dropped silently.

A source whose category is the section's own (its name has a section word, e.g. "X-mas") is taken whole; a general
category that feeds the section with a few products ("Candles", "SEASON") gives only the titles with a section word
(`SECTION_WORDS`), never one of `SECTION_NOT` (a birthstone candle with a snowflake), a word only in a gift phrase
(`SECTION_GIFT`, "크리스마스 선물") not counted. A section's own category that mixes year-round goods
(`SECTION_MIXED`, Pepe Mood's "X-mas") is read as a general one. A section without words takes
every product of every source.
"""
from __future__ import annotations

import csv
import io
import os
import re
import unicodedata
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

DEFAULT_TAB = "https://docs.google.com/spreadsheets/d/1V2XD-SPDEQg9y7cacwL2nFRPF7wFDtn5V0yaOOsSM58/edit?gid=618180734"

COLUMNS = {"section": "Раздел", "tag": "Shopify тег", "store": "Магазин", "name": "Категория продавца (оригинал)",
           "link": "Ссылка на листинг категории", "ready": "Готово к сбору", "why": "Почему не готово"}
NAVER_HOSTS = ("smartstore.naver.com", "brand.naver.com")

# the words of a section whose sources mix it with other goods (the probe of 2026-12-06: the SEASON categories hold
# Valentine's, Parents' Day and fish-bread candles; the X-mas categories' titles nearly all say a word below)
SECTION_WORDS: dict[tuple[str, str], str] = {
    ("chouxcandles", "christmas"): r"크리스마스|성탄|산타|트리|눈사람|루돌프|진저|홀리데이|노엘|스노우|눈꽃|겨울|윈터"
                                   r"|x-?mas|christmas|holiday|noel|santa|snowman|winter|(?<![a-z])merry(?![a-z])",
}

# a title that names the section's word yet is another kind of product (2026-12-07, the Christmas pilot of 30: Yeseldam
# 12043695994 "[선물포장] 7월 탄생석 루비 팜캔들 감성 눈꽃 ...", a July birthstone candle of a twelve-month line, its
# snowflake texture taken for winter): never the section, from a general category
SECTION_NOT: dict[tuple[str, str], str] = {
    ("chouxcandles", "christmas"): r"탄생석|birthstone",
}


# a section word only in a gift phrase is the seller's search keyword, not the product (2026-12-07, the Christmas
# pilot of 30: Dear My Candle 7902487729 "촛농 미니 답례품 캔들 대량주문 크리스마스 선물 크림 클린코튼", a plain mini
# drip candle of a vintage category): read without it
# ... and one in a run of occasion keywords beside 집들이 / 돌상 (2026-12-07, the full Christmas job: Siwolhyang 4794763037
# "돔캔들 ... 돌상 테이블 집들이 크리스마스 소 피오니", Pepe Mood 4745629864 "미니 테이퍼 캔들 ... 크리스마스 집들이 돌상
# 막대초": a plain dome and a plain taper)
SECTION_GIFT: dict[tuple[str, str], str] = {
    ("chouxcandles", "christmas"): r"(?:크리스마스|x-?mas|christmas|연말)\s*(?:선물|gifts?)(?![가-힣a-z])"
                                   r"|(?<![가-힣])(?:집들이|돌상)\s+(?:크리스마스|x-?mas)(?![가-힣a-z])"
                                   r"|(?<![가-힣])(?:크리스마스|x-?mas)\s+(?:집들이|돌상)(?![가-힣])",
}


# a seller category named for the section that still mixes it with year-round goods: read as a general one, only the
# titles with a section word (2026-12-07, the review of the full Christmas job: Pepe Mood's "X-mas" holds its heart,
# cube, dome, crayon, stairs and pentagonal candles and a plain tealight 6-pack: 4249187731, 4566936876, 5142957966,
# 4251049694, 4479978225, 4532446959, 4587999717, 4564330932 went into the christmas section on the category alone)
SECTION_MIXED: dict[tuple[str, str], frozenset[str]] = {
    ("chouxcandles", "christmas"): frozenset({
        "https://smartstore.naver.com/pepecandle/category/b610f777715d4ccea4d5746463343efd",   # Pepe Mood "X-mas"
    }),
}


class SectionMissing(ValueError):
    """The tab has no row tagged for the section."""


def export_url(edit_url: str) -> str:
    """The tab's TSV export link from the owner's ordinary edit link (the sheet is readable by its link)."""
    parsed = urlparse(edit_url)
    match = re.fullmatch(r"/spreadsheets/d/([A-Za-z0-9_-]+)(?:/(?:edit|htmlview))?/?", parsed.path)
    if parsed.scheme != "https" or parsed.netloc != "docs.google.com" or not match:
        raise ValueError("NAVER_CATEGORY_SHEET_URL must be an https://docs.google.com/spreadsheets/d/<id>/edit link")
    gid = parse_qs(parsed.fragment).get("gid", parse_qs(parsed.query).get("gid", ["0"]))[0]
    if not gid.isdigit():
        raise ValueError("NAVER_CATEGORY_SHEET_URL gid must be a non-negative integer")
    return f"https://docs.google.com/spreadsheets/d/{match.group(1)}/export?format=tsv&gid={gid}"


def parse(tsv: str) -> list[dict[str, str]]:
    """The tab's rows, the fields named as COLUMNS' keys, stripped."""
    out = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t"):
        out.append({key: (row.get(column) or "").strip() for key, column in COLUMNS.items()})
    return out


def load(fetch: Callable[[str], str] | None = None) -> list[dict[str, str]]:
    """The live tab (one GET of its export)."""
    if fetch is None:
        import requests

        def fetch(url: str) -> str:
            answer = requests.get(url, timeout=30)
            answer.raise_for_status()
            answer.encoding = "utf-8"
            return answer.text
    return parse(fetch(export_url(os.environ.get("NAVER_CATEGORY_SHEET_URL", "").strip() or DEFAULT_TAB)))


def fits(shop: str, section: str, text: str) -> bool:
    """The text (a title, a category name) names the section; True for a section without words."""
    words = SECTION_WORDS.get((shop, section))
    plain = unicodedata.normalize("NFKC", text or "")       # a styled name: "𝑯𝒐𝒍𝒊𝒅𝒂𝒚" is "Holiday"
    if words is None:
        return True
    not_it = SECTION_NOT.get((shop, section))
    if not_it and re.search(not_it, plain, re.IGNORECASE):
        return False
    if gift := SECTION_GIFT.get((shop, section)):
        plain = re.sub(gift, " ", plain, flags=re.IGNORECASE)
    return re.search(words, plain, re.IGNORECASE) is not None


def sources(rows: list[dict[str, str]], shop: str, section: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(the ready sources, the rows left with their reason) of `<shop>:leaf:<section>`, in the tab's order, one per
    link. A source: link, store, name, whole (taken whole, or only the titles with a section word)."""
    prefix = f"{shop}:leaf:"
    mine = [r for r in rows if r["tag"] == prefix + section]
    if not mine:
        known = sorted({r["tag"][len(prefix):] for r in rows if r["tag"].startswith(prefix)})
        raise SectionMissing(f"no row of the taxonomy tab is tagged {prefix}{section} (known: {', '.join(known)})")
    ready: list[dict[str, Any]] = []
    left: list[dict[str, Any]] = []
    seen: set[str] = set()
    for r in mine:
        if r["link"] in seen:
            continue
        seen.add(r["link"])
        source = {"link": r["link"], "store": r["store"], "name": r["name"]}
        if urlparse(r["link"]).hostname not in NAVER_HOSTS:
            left.append({**source, "why": "not a Naver store link"})
        elif r["ready"].lower() not in ("да", "yes"):
            left.append({**source, "why": r["why"] or f"not ready ({r['ready'] or 'empty'})"})
        else:
            mixed = r["link"] in SECTION_MIXED.get((shop, section), frozenset())
            ready.append({**source, "whole": SECTION_WORDS.get((shop, section)) is None
                          or fits(shop, section, r["name"]) and not mixed})
    return ready, left
