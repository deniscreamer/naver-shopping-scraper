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
2026-12-10: a figure is named by its shape; a jar, a taper and goods that are no candle are left out). A section
whose own categories are named otherwise than its words (`SECTION_NAME`, Gifts 2026-12-11: "GIFT", "답례선물") takes
those whole, screened by its NOT as well when in `SECTION_NOT_WHOLE` (a refill pack, a shopping bag sold alone).
"""
from __future__ import annotations

import csv
import io
import os
import re
import unicodedata
from typing import Any, Callable, Iterable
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
    ("chouxcandles", "jar-candles"): r"(?<!아워)(?<!아워\s)글라스|유리|컨테이너|캐니스터|(?<![가-힣])틴|틴\s*케이스"
                                     r"|(?:(?<![가-힣])|(?<=라지|스몰|미니|미듐)|(?<=미디움))자\s*캔들"
                                     r"|(?:(?<![가-힣])|(?<=갈색|앰버|유리))병\s*캔들"
                                     r"|갈색\s*병|앰버\s*병|(?:라지|미듐|미디움|스몰|미니)\s*자(?![가-힣])|텀블러|컵\s*캔들"
                                     r"|스틸(?=\s*(?:라운드|캔(?!들)|틴|케이스|용기))|도자기"
                                     r"|(?<![\d.])\d+(?:\.\d+)?\s*(?:ml|온즈|oz)(?![a-z])|(?<![\d.])[1-9]\d{2,3}\s*g(?![a-z])"
                                     r"|\bglass\b|\bjars?\b|\btin\b|container|canister",
    # 2026-12-11, Gifts (research/gifts-screen, offline: the 885 cards of the 26 ready gift sources the pilot of 5
    # read, 514 unique after the job's title screen, and 2,002 titles of all 45 stores): a gift word alone is the
    # sellers' keyword stuffing (선물 in 39% of all titles, 92-100% of siwol_hyang, dearmycandle, blowing, unbutter,
    # alazyscents; 답례 in 83% of siwol_hyang's; 선물용 on 84% of Vermeer's; any gift word keeps 385 of the 514 cards):
    # a seller's set or a gift word proper, a wedding design, a luck / New Year word, a carnation design (Parents' /
    # Teachers' Day). 217 of the 514 kept (218 before 답례품 선물 세트 was read as a run, 2026-12-11), 20% of all 2,002 titles (no store over 47%); of the survey's 56 gifts
    # (product-themes.jsonl) 45 of the 83 kept, all 27 Gift Sets and all 15 Lunar New Year & Good Luck items
    ("chouxcandles", "gifts"): r"선물\s*세트|기프트\s*세트|gift\s*set|기프트|(?<![a-z])gift(?![a-z])|선물\s*set"
                               r"|선물\s*[2-5]\s*종|세트(?!\s*상품)|(?<![a-z])set(?![a-z])|[2-5]\s*종\s*(?:세트|set|구성)"
                               r"|\d\s*pcs?(?![a-z])|\d\s*개\s*세트|(?<!라이트)패키지|\d\s*인\s*선물"
                               # "캔들 & 레드 리드" is one jar and its lid, "킹&솔져 캔들" one design (the survey:
                               # smnovella, vermeercandle; 2026-12-11 review)
                               r"|캔들\s*\+|\+\s*\S*\s*캔들|캔들\s*&(?!\s*\S*\s*(?:리드|뚜껑|lid))|\s&\s+\S*\s*캔들|\+\s*(?:미니|작은|천사|눈사람|트리|산타|큐브)"
                               # a wedding design, never the occasion of a keyword run (Blow "신혼부부집들이선물")
                               r"|웨딩\s*(?:베어|곰|캔들|부부|촬영)|(?<=곰돌이 )웨딩|웨딩\s*곰돌이|신랑|신부|브라이덜"
                               r"|부부\s*곰|쀼곰|부부\s*캔들|프로포즈|결혼\s*캔들"
                               r"|복\s*주머니|(?<![가-힣])복\s*(?:캔들|돼지|들어)|행운|럭키|lucky|good\s*luck|액막이|새해|설날"
                               r"|신년|뉴이어|[갑을병정무기경신임계]\S년|[쥐소범토용뱀말양닭개돼]띠|청룡|청뱀|소원\s*성취|대박\s*기원|합격"
                               r"|카네이션",
    # 2026-12-12, Tapers, Pillars & Tealights (the section's 21 seller categories, 13 not ready read live: 2-140
    # products each): a taper (테이퍼, 막대초, 긴초, 롱캔들, a candlestick-shaped 캔디스틱), a pillar (필라, 필러, 기둥초),
    # a tealight or a votive; its general sources (Lumie "캔들", siwol_hyang "디자인캔들", Pepe Mood "X-mas") hold
    # figures and jars, and the holders of the same words are another Naver category (50003354: the job's screen)
    ("chouxcandles", "pillar-taper-candles"): r"테이퍼|막대\s*초|(?<![가-힣])긴\s*초|롱\s*캔들|캔디\s*스틱|필라(?!테스)"
                                              r"|필러\s*(?:캔들|향초)|팜\s*필라|기둥\s*초|봉\s*초|티\s*라이트|보티브"
                                              r"|\btaper|\bpillar|tea\s*-?\s*light|votive",
}

# a title that names the section's word yet is another kind of product (2026-12-07, the Christmas pilot of 30: Yeseldam
# 12043695994 "[선물포장] 7월 탄생석 루비 팜캔들 감성 눈꽃 ...", a July birthstone candle of a twelve-month line, its
# snowflake texture taken for winter): never the section, from a general category
SECTION_NOT: dict[tuple[str, str], str] = {
    ("chouxcandles", "christmas"): r"탄생석|birthstone",
    # 2026-12-12, Tapers, Pillars & Tealights: siwol_hyang's figures are "오브제 필라" by keyword (눈사람캔들 크리스마스
    # 오브제 필라, 쉘 조개캔들 오브제 필라: Sculptural Candles' run), a jar named by its wax (자캔들), a holder alone,
    # a mains warmer lamp
    ("chouxcandles", "pillar-taper-candles"): r"오브제\s*필라|(?<![가-힣])자\s*캔들|(?:라지|미듐|미디움|스몰|미니)\s*자(?![가-힣])"
                                              r"|워머(?!\s*(?:전용|겸용))|디퓨저|디퓨져"
                                              r"|^(?![\s\S]*(?:캔들|향초|양초|(?<![가-힣])초|티라이트(?!\s*\d?\s*구\s*홀더)|candle))",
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
    # 2026-12-11, Gifts (research/gifts-screen): no gift whatever the words, from any source, its gift-named ones too
    # (SECTION_NOT_WHOLE): a tester or sample (the pilot of 5: Cellarmoon 8322161800 "골드 티라이트 캔들 / 테스터
    # 향샘플", 1,200 KRW), a refill, a used or B-grade or display piece, one piece of a set sold alone (단품), a 모음전
    # list, a multipack (1+1, 3+1: sold as is, no gift by itself), N구 / N개입 packs of tealights or refills, a mains
    # warmer lamp, a diffuser, a mould, a shopping bag sold alone (Honey Flamingo 8890548596 "허니플라밍고 쇼핑백")
    ("chouxcandles", "gifts"): r"테스터|샘플|리필|중고|b급|디피용|(?<![가-힣])단품|모음전"
                               r"|워머(?!\s*(?:전용|겸용))|디퓨저|디퓨져|몰드|(?<![a-z])mold"
                               r"|1\s*\+\s*1|\(\s*\d\s*\+\s*\d\s*\)|\d\s*구\s*세트|\d+\s*개입(?!.*선물)"
                               r"|^(?![\s\S]*(?:캔들|향초|양초|티라이트|candle))[\s\S]*쇼핑백",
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
    # 2026-12-11, Gifts (research/gifts-screen): read without the gift-wrap phrases (선물포장, 쇼핑백, 박스포장), an
    # occasion + 선물 (집들이선물, 생일 선물, 연말선물, 크리스마스 선물, 어린이선물 ...), 선물 before another keyword, a
    # 답례품 / 대량 run, 선물세트 ending a keyword run (anj_artworks "블랙 조각상 오브제 캔들 ... 집들이 선물 세트", Ye sul
    # dam "트리 캔들 ... 겨울 선물세트": single candles; 17 cards), and a choice among designs or a candle wearing a hat
    # that says 세트 / SET (Raon Mood "[세트상품] 튤립캔들 ...", "크리스마스 스노우맨 캔들 + 모자 SET")
    ("chouxcandles", "gifts"): r"(?:고급|무료|이쁜|우아한|레트로)?\s*선물\s*(?:상자)?\s*포장(?:\s*(?:포함|가능|완료|무료))?"
                               r"|(?:무료|기본|하우스선물)\s*포장|포장\s*완료|선물상자포장|쇼핑백\s*(?:포함|제공)?|박스\s*포장"
                               r"|전용\s*상자(?:\s*제공)?"
                               r"|(?:집들이|생일|퇴사|연말|크리스마스|성탄절|새해|설날?|명절|추석|결혼|웨딩|신혼집?|임신|출산|축하|감사"
                               r"|친구|커플|회사|단체|직장\s*동료|엄마|여성|부모님|선생님|스승의날|어버이날|집사|반려묘|외국인\s*친구"
                               r"|어린이|졸업|입학|수능|응원|개업|이사|기념일|캔들|향초|오브제|꽃|플라워|발렌타인데이|화이트데이"
                               r"|기념일이벤트|이벤트|설날명절)\s*선물(?!\s*세트)"
                               r"|(?<![가-힣])선물(?=\s*(?:답례품|대량|소품|감사|홈데코|인테리어|캔들|향초|오브제|$))"
                               # ... 답례품 선물 세트 in a run too (2026-12-11, the Gifts pilot review: Dear my candle
                               # 10486438966 "귀여운 곰돌이 베어 캔들 향초 집들이 퇴사 답례품 선물 세트 ...", one 8,900
                               # KRW bear of its "animal" category)
                               r"|(?:돌|결혼식|웨딩|대량|어린이집|회사|단체)?\s*답례품?(?:\s*(?:주문|대량|선물(?:\s*(?:세트|set))?))?"
                               r"|대량\s*(?:주문|선물)?"
                               r"|(?:집들이|인테리어|소품|감성|홈데코|겨울|연말)\s*선물\s*(?:세트|set)"
                               r"|세트\s*상품|모자\s*set|목도리\s*set|털모자\s*set|고깔\s*세트|\+\s*모자\s*set|모자\s*세트",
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


# a source taken whole by a name of its own instead of the section's words (2026-12-11, Gifts: the seller's gift
# category, "GIFT", "선물추천", "답례선물", "웨딩,집들이선물 BEST", "선물세트", names no set; read by the gift words its
# whole products are 15 of 15, 12 of 14, 50 of 51, 12 of 12, 5 of 5, screened by the words 3 of 15, 9 of 14, 5 of 12);
# a section's own category that mixes year-round goods (SECTION_MIXED) is still read as a general one
SECTION_NAME: dict[tuple[str, str], str] = {
    ("chouxcandles", "gifts"): r"선물|기프트|gift|답례|웨딩|결혼",
    # 2026-12-12: the seller's own category of the form, taken whole (Pepe Mood "테이퍼 캔들", "티라이트 캔들", Noo
    # "필러 향초", "티라이트 & 홀더", Dear my candle "Taper Candle", Lumie "막대초캔들", Aronica "무향티라이트", Vermeer
    # "Pillar Series"); its holders are 50003354 and left by the job's screen
    ("chouxcandles", "pillar-taper-candles"): r"테이퍼|막대\s*초|티\s*라이트|필러|필라|taper|pillar|tea\s*light",
}

# the sections whose NOT screens a source taken whole too (2026-12-11, Gifts: a gift-named category holds Honey
# Flamingo's refill pack of 7 "5735 리필용 캔들 (7개입)" and its shopping bag, Pepe Mood's one 단품)
SECTION_NOT_WHOLE: frozenset[tuple[str, str]] = frozenset({("chouxcandles", "gifts"),
                                                           ("chouxcandles", "pillar-taper-candles")})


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


def keeps(shop: str, section: str, text: str, whole: bool) -> bool:
    """A title of a source is the section's: a source taken whole gives every title, but one of the section's NOT when
    the section is in SECTION_NOT_WHOLE; a general source only the titles that fit()."""
    if not whole:
        return fits(shop, section, text)
    not_it = SECTION_NOT.get((shop, section)) if (shop, section) in SECTION_NOT_WHOLE else None
    return not (not_it and re.search(not_it, unicodedata.normalize("NFKC", text or ""), re.IGNORECASE))


def _named(shop: str, section: str, name: str) -> bool:
    """The category's name is the section's: its SECTION_NAME when it has one, else its words (fits)."""
    if own := SECTION_NAME.get((shop, section)):
        return re.search(own, unicodedata.normalize("NFKC", name or ""), re.IGNORECASE) is not None
    return fits(shop, section, name)


def sources(rows: list[dict[str, str]], shop: str, section: str,
            also: Iterable[str] = ()) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(the ready sources, the rows left with their reason) of `<shop>:leaf:<section>`, in the tab's order, one per
    link. A source: link, store, name, whole (taken whole, or only the titles with a section word). `also`: links of
    the section's rows taken though not marked ready (2026-12-12, the owner: «Пометь их готовыми и тоже собирай»; the
    tab is never edited from here), read as a ready row; a link that is no row of the section is a SectionMissing."""
    also = set(also)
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
        elif r["ready"].lower() not in ("да", "yes") and r["link"] not in also:
            left.append({**source, "why": r["why"] or f"not ready ({r['ready'] or 'empty'})"})
        else:
            mixed = r["link"] in SECTION_MIXED.get((shop, section), frozenset())
            words = SECTION_WORDS.get((shop, section))
            # a section without words is taken whole, unless it has a NOT: then every title is screened by it
            ready.append({**source, "whole": words is None and (shop, section) not in SECTION_NOT
                          or r["link"] in SECTION_WHOLE.get((shop, section), frozenset())
                          or words is not None and _named(shop, section, r["name"]) and not mixed})
    if stray := sorted(also - {r["link"] for r in mine}):
        raise SectionMissing(f"not a row of {prefix}{section} in the taxonomy tab: {', '.join(stray)}")
    return ready, left
