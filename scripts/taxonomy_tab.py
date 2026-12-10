"""The owner's taxonomy tab (NAVER_CATEGORY_SHEET_URL, «Таксономия v2»): which seller categories feed a shop's menu
section, for `job.py new --section` (the owner, 2026-12-06: every source of the section, from the tab's own links).

One row per section and seller category: the section's Shopify tag (`<shop>:leaf:<section>`), the store, the seller's
category name and its listing link, whether it is ready to collect and why not. A seller category may feed several
sections, and a section has many sources: every ready row is a source, the others are said, never dropped silently.

A source whose category is the section's own (its name has a section word, e.g. "X-mas") is taken whole; a general
category that feeds the section with a few products ("Candles", "SEASON") gives only the titles with a section word
(`SECTION_WORDS`), never one of `SECTION_NOT` (a birthstone candle with a snowflake), a word only in a gift phrase
(`SECTION_GIFT`, "크리스마스 선물") not counted. A section's own category that mixes year-round goods
(`SECTION_MIXED`, Pepe Mood's "X-mas") is read as a general one, a general category whose every product is the
section's (`SECTION_WHOLE`, 247 candle's "CANDLE" of tins) is taken whole. A section without words takes
every product of every source, but for the titles of its `SECTION_NOT` when it has one (Sculptural Candles,
2026-12-10: a figure is named by its shape; a jar, a taper and goods that are no candle are left out).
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
    # 2026-12-08, the Jar Candles sources (20 seller categories, 616 listed products looked at card by card: 238 jars):
    # a jar's title names its vessel (the measures row's container words and a jar's size, 라지자 / 스몰자, 텀블러,
    # 갈색병, 스틸라운드, 도자기), its volume (ml, oz) or its wax by weight from 100 g (a figure is sold by its shape;
    # "소이캔들 460g" is a jar): 229 of the 238 jars the job's screen keeps, no other card of them; none of the shop's
    # 129 sculptural candles.
    # 자캔들 / 병캔들 only after a jar's or a bottle's own word (never 피자 캔들, 모자캔들), 스틸 never before 캔들
    ("chouxcandles", "jar-candles"): r"글라스|유리|컨테이너|캐니스터|(?<![가-힣])틴|틴\s*케이스"
                                     r"|(?:(?<![가-힣])|(?<=라지|스몰|미니|미듐)|(?<=미디움))자\s*캔들"
                                     r"|(?:(?<![가-힣])|(?<=갈색|앰버|유리))병\s*캔들"
                                     r"|갈색\s*병|앰버\s*병|(?:라지|미듐|미디움|스몰|미니)\s*자(?![가-힣])|텀블러|컵\s*캔들"
                                     r"|스틸(?=\s*(?:라운드|캔(?!들)|틴|케이스|용기))|도자기"
                                     r"|(?<![\d.])\d+(?:\.\d+)?\s*(?:ml|온즈|oz)(?![a-z])|(?<![\d.])[1-9]\d{2,3}\s*g(?![a-z])"
                                     r"|\bglass\b|\bjars?\b|\btin\b|container|canister",
}

# a title that names the section's word yet is another kind of product (2026-12-07, the Christmas pilot of 30: Yeseldam
# 12043695994 "[선물포장] 7월 탄생석 루비 팜캔들 감성 눈꽃 ...", a July birthstone candle of a twelve-month line, its
# snowflake texture taken for winter): never the section, from a general category
SECTION_NOT: dict[tuple[str, str], str] = {
    ("chouxcandles", "christmas"): r"탄생석|birthstone",
    # 2026-12-08, the Jar Candles sources: a jar sold with a mains warmer lamp (워머, not 워머전용 / 워머겸용: a candle
    # for one; 높이조절, a lamp named for its height), a diffuser, a topper or burning cap, a pillar, a holder, Ohzeti's
    # canister + clover figure set; the review of the words: a jar's accessories (르미에 "자캔들 액세서리": a shopping
    # bag, a fire gun), a pillow mist, an oil, a glass jewellery box or urn sold by its volume
    ("chouxcandles", "jar-candles"): r"워머(?!\s*(?:전용|겸용))|높이\s*조절|디퓨저|디퓨져|토퍼|버닝\s*캡|필라|촛대|홀더"
                                     r"|holder|\+\s*클로버|액세서리|미스트|오일|보석함|유골",
    # 2026-12-10, Sculptural Candles (no words: a figure is named by its shape, a bear, a cake, a flower): every title of
    # every source but these, its sources being mostly general categories (Lumie "캔들", anj "캔들", siwol_hyang
    # "디자인캔들", Pepe Mood "X-mas"): a jar (its vessel, a jar's size, a volume or its wax by weight from 100 g, a
    # wooden wick: Jar Candles' run), a taper, a pillar, a tealight or votive (Tapers & Pillars' run), and goods that
    # are no candle (a mains warmer lamp, a diffuser, an oil, a mist or spray, a holder or tray, plaster or a sachet,
    # potpourri, soap, a lighter or matches, a mould or a kit); measured on the 361 products of the catalog survey:
    # 1 of its 203 sculptural candles left out (an 오브제 named by its 370 g), the 실내방향제 / 석고상 / 향수병 of a
    # figure's keywords kept
    ("chouxcandles", "sculptural-candles"): r"(?:라지|미듐|미디움|스몰|미니)\s*자(?:\s*캔들|(?![가-힣]))"
                                            r"|(?<![가-힣])자\s*캔들|컨테이너|캐니스터|텀블러|컵\s*캔들|갈색\s*병|유리\s*병"
                                            r"|(?:(?<![가-힣])|(?<=갈색|앰버|유리))병\s*캔들|대용량|칸델라|우드\s*심지"
                                            r"|틴\s*케이스|(?<![가-힣])틴(?![가-힣])"
                                            r"|(?<![\d.])\d+(?:\.\d+)?\s*(?:ml|온즈|oz)(?![a-z])|(?<![\d.])[1-9]\d{2,3}\s*g(?![a-z])"
                                            r"|\bjars?\b|container"
                                            r"|테이퍼|막대\s*초|필라(?!테스)|필러\s*캔들|기둥\s*초|티\s*라이트|봉\s*초|보티브"
                                            r"|캔디\s*스틱|캔들\s*스틱|\btaper|\bpillar|tea\s*light|votive|candlestick"
                                            r"|워머(?!\s*(?:전용|겸용))|디퓨저|디퓨져|오일|미스트|스프레이|촛대|홀더|트레이"
                                            r"|holder|석고\s*방향제|왁스\s*방향제|퍼퓸\s*택|탈취제|사쉐|샤쉐|포푸리|퍼퓸\s*바|비누|왁스\s*타블렛|라이터|성냥"
                                            r"|화이어건|몰드|만들기|diy|키트|리필"
                                            # a title naming no candle (Lyublyu 6424753128 "시나몬 스틱 인테리어소품", the
                                            # pilot of 5: cinnamon sticks; all 203 surveyed sculptural titles name one)
                                            r"|^(?![\s\S]*(?:캔들|향초|양초|[가-힣]?초(?![가-힣])|candle))",
}

# a general category whose every product is the section's though no title says it (2026-12-08, the Jar Candles
# sources: 247 candle's "CANDLE", 7 tin candles titled "247CandLE ... 소이캔들 천연향초"): taken whole
SECTION_WHOLE: dict[tuple[str, str], frozenset[str]] = {
    ("chouxcandles", "jar-candles"): frozenset({
        "https://smartstore.naver.com/247candle/category/4ebbe9998c734e3abf4548889f7aeef7",   # 247 candle "CANDLE"
    }),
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
    not_it = SECTION_NOT.get((shop, section))
    if words is None:                                       # every title but the section's NOT (sculptural, 2026-12-10)
        return not (not_it and re.search(not_it, plain, re.IGNORECASE))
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
            words = SECTION_WORDS.get((shop, section))
            # a section without words is taken whole, unless it has a NOT: then every title is screened by it
            ready.append({**source, "whole": words is None and (shop, section) not in SECTION_NOT
                          or r["link"] in SECTION_WHOLE.get((shop, section), frozenset())
                          or words is not None and fits(shop, section, r["name"]) and not mixed})
    return ready, left
