"""Famous third-party characters on a product page, and the page's evidence of a license (2026-12-01).

Character & Novelty Headcovers (Naver 50002819, `CategoryRules.character_ip`): the owner delegated the IP policy to
the agent ("принимай решения самостоятельно", 2026-12-01). The section sells (a) officially licensed character
goods, (b) a golf brand's own mascot, (c) generic novelty, animal, food and funny designs; a famous third party's
character (Disney, Marvel, Star Wars, Peanuts, Sanrio, Pokemon, Kakao Friends ...) is sold only when the page shows
the license. The words live in ONE place, listing_title_rules.json, the category's rule `character_ip`:

  tokens          the characters and their owners (the title screen leaves out a title naming one)
                  (`titleOnly`: a name that is a common word in a long text, 원피스, never read there)
  unless          the title's license words and licensee golf brands (the screen lets such a row through)
  page_evidence   regexes of a license on the page: the description, the spec rows, the images' text
  licensors       the licensors and licensees whose name in the brand or the maker row is the license

transform.prepare calls `screen` and holds `character_license_unknown` (TRANSFORM.md "Held codes", "Character IP").
A title or an option value is matched as the screen matches a title (NFKC, lower case, no spaces); the description
and the images' text keep their spaces and a word must start where a character's name starts (read bare, "해요
다음" would hold 요다)."""
import functools
import re
import unicodedata
from typing import Any, Iterable, Mapping

import listing_filter

CODE = "character_ip"


@functools.lru_cache(maxsize=32)
def rule_of(category_id: str | None) -> dict[str, Any] | None:
    """The category's `character_ip` rule of listing_title_rules.json, None for a category without one."""
    return next((r for r in listing_filter.title_rules(str(category_id)) if r.get("code") == CODE), None)


def _norm(text: str | None) -> str:
    return unicodedata.normalize("NFKC", text or "").lower()


def _bare(text: str | None) -> str:
    return re.sub(r"\s+", "", _norm(text))


def bare_hit(rule: Mapping[str, Any], text: str | None) -> str | None:
    """The first character token in `text` read bare (a title, an option value, a spec value), else None."""
    bare = _bare(text)
    for t in rule.get("tokens") or ():
        if listing_filter.term_matches(bare, {**t, "text": re.sub(r"\s+", "", t["text"])}):
            return str(t["text"])
    return None


@functools.lru_cache(maxsize=512)
def _word_pattern(text: str, after: tuple[str, ...], before: tuple[str, ...]) -> "re.Pattern[str]":
    chars = [re.escape(c) for c in _bare(text)]
    # spaces inside a name only from 4 letters (스타 워즈, 헬로 키티, 미키 마우스); a shorter one is read whole: '미니 언더',
    # '그 루트로', '원 피스' are no Minion, Groot or One Piece (the review of 2026-12-01)
    gap = r"\s*" if len(chars) >= 4 else ""
    no_after = "".join(f"(?!\\s*{re.escape(_bare(a))})" for a in after if a)
    no_before = "".join(f"(?<!{re.escape(_bare(b))})" for b in before if b)
    return re.compile(r"(?<![0-9a-z가-힣])" + no_before + gap.join(chars) + no_after)


def text_hit(rule: Mapping[str, Any], text: str | None) -> str | None:
    """The first character token in a long text (the description, the images' rows), a word starting where the name
    starts, spaces allowed inside a name of 4 letters or more ("스타 워즈"), a `titleOnly` token skipped, else None."""
    norm = _norm(text)
    if not norm:
        return None
    for t in rule.get("tokens") or ():
        if t.get("titleOnly"):          # a name that is also a common word in a long text (원피스: a dress)
            continue
        m = _word_pattern(t["text"], tuple(t.get("notFollowedBy") or ()), tuple(t.get("notPrecededBy") or ())) \
            .search(norm)
        if m:
            return m.group(0)
    return None


def title_license(rule: Mapping[str, Any], text: str | None) -> str | None:
    """A license word of the title (the screen's `unless`: 정품, 라이선스, 라이센스, 공식, 정식, official). A licensee
    golf brand of `unless` (Titleist, Pearly Gates ...) lets the row through the screen but is no license here: its
    name must stand in the brand or the maker row (a no-name seller writes the brand in a title too)."""
    bare = _bare(text)
    brands = {_bare(x) for x in rule.get("licensors") or ()}
    return next((u for u in rule.get("unless") or () if _bare(u) in bare and _bare(u) not in brands), None)


def page_license(rule: Mapping[str, Any], text: str | None) -> str | None:
    """A license stated in a long text (`page_evidence`: 라이선스, 정식 수입, 공식 굿즈, 정품 인증 스티커, © Disney)."""
    norm = _norm(text)
    for rx in rule.get("page_evidence") or ():
        if m := re.search(rx, norm):
            return m.group(0)
    return None


def row_licensor(rule: Mapping[str, Any], value: str | None) -> str | None:
    """A licensor or licensee (`licensors`) named in a brand or maker row. 2026-12-02 (the pilot of 5's review): a row
    naming the character or trademark itself no longer counts: any reseller fills it (13703999627, brand and maker
    rows 스타벅스 of a reseller, 첫잔마켓, had passed as licensed)."""
    bare = _bare(value)
    if not bare:
        return None
    return next((x for x in rule.get("licensors") or () if _bare(x) in bare), None)


def screen(rule: Mapping[str, Any], title: str | None, values: Iterable[str], rows: Iterable[str],
           texts: Iterable[str], makers: Iterable[str]) -> dict[str, Any]:
    """Where the page names a famous character and whether it shows a license.
    `values`: the option values; `rows`: the spec and notice values; `texts`: the description and the images' rows;
    `makers`: the brand and the maker rows. -> {"title", "rows", "text": the character word found there or None,
    "values": [the option values naming one], "license": "<where>: <words>" or None}."""
    rows, texts, makers = list(rows), list(texts), list(makers)
    licensed = None
    if said := title_license(rule, title):
        licensed = f"title: {said}"
    elif said := next(filter(None, (row_licensor(rule, m) for m in makers)), None):
        licensed = f"brand or maker row: {said}"
    elif said := next(filter(None, (page_license(rule, x) for x in rows + texts)), None):
        licensed = f"page: {said}"
    return {"title": bare_hit(rule, title),
            "rows": next(filter(None, (bare_hit(rule, r) for r in rows)), None),
            "values": [v for v in dict.fromkeys(values) if bare_hit(rule, v)],
            "text": next(filter(None, (text_hit(rule, x) for x in texts)), None),
            "license": licensed}
