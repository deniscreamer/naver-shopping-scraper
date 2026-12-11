"""Placement: the last stage before Shopify (the owner, 2026-11-08). Each prepared product of a shop -> the shop's
sections it goes to (collection handle, product type, tags), from the shop's profile (placement_rules.py) and the
product's neutral attributes (attributes.py, written by the transform). Pure over the files: no network, no Shopify
write; publication (later) reads its output.

Why here and not in the transform: one Naver category id can be several of the shop's sections (50002788 풀세트:
men's and women's sets), another shop may split it otherwise or not at all, and a profile may change after the
products were collected; the transform states what the seller says, placement decides what the shop does with it.

Per product, by its Naver category's placement:
  * no split (leaves[None]): that section;
  * split by an attribute: each value's section; a value implying others (unisex, stated: men's and women's) and a
    product whose variants carry several (`mixed`) go to each of their sections. Still ONE Shopify product shown in
    several collections (the leaf tags of all its sections; card, variants and stock shared, never a second copy);
    a section whose variants are only part of the card gets a start-variant hint (`start_variants`: from the men's
    collection the men's variant opens), never a removal of the other variants. An unknown value is not unisex;
  * the attribute unknown or in conflict: `unresolved` (the profile's "hold": not placed, the reason and the evidence
    listed for the owner / the agent; or its fallback section);
  * the taxonomy tab's section the product was collected for (source.section; chouxcandles 2026-12-06): a theme of
    the profile's `source_leaves` is added to the sections above; a section of the attribute's own (`leaves`, by its
    handle) decides only a value the attribute left unknown, before `unresolved` does, but for one of `theme_only`
    (chouxcandles gifts, 2026-12-11: a theme a seller's set reaches, never a form for an unknown kind);
  * a value of `pieces_of` (chouxcandles seller_set, the owner 2026-12-11) also goes to its pieces' section (the
    attribute's `pieces`; unknown: the section it was collected for when a form, else `unresolved`'s): a set of
    figures is in Gifts and in Sculptural Candles, a set of tins in Gifts and in Jar Candles;
  * a held product (transform) is not placed; a category with no placement: `no_profile`;
  * a product the owner keeps off the store (<shop>/held_by_owner.json: {"entries": {key: {"why", "at"}}}; the owner
    2026-12-07: two Choux pilot products that are no Christmas candles): `held`, reason `held_by_owner: <why>`, so
    publish.py never sends it (its gate `placement held`).

    .venv/bin/python scripts/placement.py fairwardgolf [--shops-root DIR]

Files, shops/<shop>/placement/:
    placements.jsonl   {key, status: placed | unresolved | held | no_profile, tags (all its sections', for the one
                       Shopify product), product_type (the primary section's: the most variants, then profile order),
                       start_variants {leaf: sku} (for publication: the metafield of start variants per collection),
                       leaves: [{leaf, product_type, tags, fit_skus, start_sku}], attribute, value, reason, evidence,
                       flags}, sorted by key, rebuilt each run
    report.txt         counts per status and section, the unresolved ones with why
"""
import argparse
import json
import os
import sys
from collections import Counter
from typing import Any

import attributes as A
from keep_run import SHOPS_ROOT
from placement_rules import CategoryPlacement, Leaf, PlacementProfile, PlacementRulesMissing, profile_for
from shop_files import locked, write_atomic

FORMAT = "placement/1"


def _leaf(profile: PlacementProfile, cat: CategoryPlacement, value: str | None, fit: list[str],
          every: list[str], leaf: Leaf | None = None) -> dict[str, Any]:
    leaf = leaf or cat.leaves[value]
    shop = profile.shop.value
    return {"leaf": leaf.handle, "product_type": leaf.product_type,
            "tags": [t.format(shop=shop, leaf=leaf.handle, parent=cat.parent) for t in profile.tags],
            "fit_skus": fit, "start_sku": fit[0] if fit and fit != every else None}


def _placed(out: dict[str, Any], leaves: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
    """One Shopify product for all its sections: the union of their tags, the primary section's product type, a
    start variant per section that shows only part of the card."""
    primary = max(leaves, key=lambda x: len(x["fit_skus"]))            # max keeps the first (profile order) on ties
    return {**out, **more, "status": "placed", "leaves": leaves,
            "tags": list(dict.fromkeys(t for x in leaves for t in x["tags"])), "product_type": primary["product_type"],
            "start_variants": {x["leaf"]: x["start_sku"] for x in leaves if x["start_sku"]}}


def place(prepared: dict[str, Any], profile: PlacementProfile) -> dict[str, Any]:
    """One prepared product -> its placement."""
    out: dict[str, Any] = {"format": FORMAT, "key": prepared["key"], "leaves": [], "tags": [], "product_type": None,
                           "start_variants": {}, "attribute": None, "value": None, "reason": None, "evidence": [],
                           "flags": []}
    if prepared.get("status") != "ready":
        return {**out, "status": "held", "reason": ",".join(h["code"] for h in prepared.get("held") or [])}
    product = prepared["product"]
    skus = [v["sku"] for v in product.get("variants") or []]
    try:
        cat = profile.category((prepared.get("source") or {}).get("category_id"))
    except PlacementRulesMissing as e:
        return {**out, "status": "no_profile", "reason": str(e)}
    section = (prepared.get("source") or {}).get("section")
    theme = cat.source_leaves.get(section) if section else None           # always added
    own = next((x for x in cat.leaves.values() if section and x.handle == section     # decides an unknown, unless
                and section not in cat.theme_only), None)                                # a theme (gifts, 2026-12-11)

    def with_source(leaves: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
        """The tab's section the product was collected for, added (source_leaves): one product, all its sections."""
        if theme and theme.handle not in {x["leaf"] for x in leaves}:
            leaves = [*leaves, _leaf(profile, cat, None, skus, skus, theme)]
        return _placed(out, leaves, **more)

    if cat.split_by is None:
        return with_source([_leaf(profile, cat, None, skus, skus)])
    attr = A.ATTRIBUTES[cat.split_by]
    stated = (product.get("attributes") or {}).get(cat.split_by) or {"value": "unknown", "variants": {},
                                                                    "evidence": [], "flags": []}
    value = stated["value"]
    out.update(attribute=cat.split_by, value=value, evidence=stated.get("evidence") or [],
               flags=stated.get("flags") or [])

    def sections(v: str | None) -> list[str]:
        implied = attr.implies.get(v or "", (v or "",))
        return [x for x in implied if x and x in cat.leaves and not (len(implied) > 1 and x in cat.stated_only)]

    if value in ("unknown", "conflict") or not (value == "mixed" or sections(value)):
        if own:                                            # the section it was collected for is a value's own
            return with_source([_leaf(profile, cat, None, skus, skus, own)],
                               reason=f"{cat.split_by} {value}: the source section {section}")
        if cat.unresolved != "hold":
            fallback = next(k for k, leaf in cat.leaves.items() if leaf.handle == cat.unresolved)
            return with_source([_leaf(profile, cat, fallback, skus, skus)], reason=f"fallback: {value}")
        return {**out, "status": "unresolved", "reason": f"{cat.split_by} {value}"}
    per_variant = stated.get("variants") or {}
    leaves = []
    for key in cat.leaves:
        if key is None:
            continue
        if per_variant:
            fit = [s for s in skus if key in sections(per_variant.get(s))]
        else:
            fit = skus if key in sections(value) else []
        if fit:
            leaves.append(_leaf(profile, cat, key, fit, skus))
    if not leaves:
        return {**out, "status": "unresolved", "reason": f"{cat.split_by} {value}: no variant fits a section"}
    if value in cat.pieces_of and (piece := _pieces_leaf(cat, stated.get("pieces"), own)) \
            and piece.handle not in {x["leaf"] for x in leaves}:
        leaves.append(_leaf(profile, cat, None, skus, skus, piece))      # a seller's set: its pieces' form too
    return with_source(leaves)


def _pieces_leaf(cat: CategoryPlacement, pieces: str | None, own: Leaf | None) -> Leaf | None:
    """The section of a set's pieces (`pieces_of`, chouxcandles 2026-12-11: a seller's set of figures is in Gifts and
    in Sculptural Candles): the pieces' value's own section; unknown: the section it was collected for when it is a
    form of `leaves` (a set collected for Jar Candles is a jar), else `unresolved`'s (none for "hold")."""
    if pieces and pieces in cat.leaves and pieces not in cat.pieces_of:
        return cat.leaves[pieces]
    return own or next((x for x in cat.leaves.values() if x.handle == cat.unresolved), None)


def held_by_owner(shop: str, shops_root: str = SHOPS_ROOT) -> dict[str, str]:
    """{key: why} of the products the owner keeps off the store (<shop>/held_by_owner.json, 2026-12-07); {} with no
    file. An entry without a why is refused: the reason is what the owner reads later."""
    path = os.path.join(shops_root, shop, "held_by_owner.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        entries = json.load(f).get("entries") or {}
    missing = [k for k, e in entries.items() if not str((e or {}).get("why") or "").strip()]
    if missing:
        raise SystemExit(f"{path}: an entry without a why: {', '.join(missing)}")
    return {k: str(e["why"]).strip() for k, e in entries.items()}


def run(shop: str, shops_root: str = SHOPS_ROOT) -> dict[str, Any]:
    profile = profile_for(shop)
    path = os.path.join(shops_root, shop, "prepared", "products.jsonl")
    with open(path, encoding="utf-8") as f:
        prepared = [json.loads(x) for x in f if x.strip()]
    owner = held_by_owner(shop, shops_root)
    placed = sorted(({**place(p, profile), "status": "held", "leaves": [], "tags": [], "product_type": None,
                      "start_variants": {}, "reason": f"held_by_owner: {owner[p['key']]}"}
                     if p["key"] in owner else place(p, profile) for p in prepared), key=lambda x: x["key"])
    out_dir = os.path.join(shops_root, shop, "placement")
    os.makedirs(out_dir, exist_ok=True)
    write_atomic(os.path.join(out_dir, "placements.jsonl"),        # a reader never sees half (shop_files)
                 "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in placed))
    status = Counter(x["status"] for x in placed)
    sections = Counter(l["leaf"] for x in placed for l in x["leaves"])
    flags = Counter(fl for x in placed for fl in x["flags"])
    lines = [f"placement {shop}: {len(placed)} products: {dict(status)}; sections {dict(sections)}; "
             f"flags {dict(flags) or 'none'}"]
    lines += [f"  unresolved {x['key']}: {x['reason']}; evidence {x['evidence']}" for x in placed
              if x["status"] == "unresolved"]
    lines += [f"  {x['key']}: {x['reason']}" for x in placed if str(x.get("reason") or "").startswith("held_by_owner")]
    lines += [f"  listing_disagrees {x['key']}: {x['value']}; evidence {x['evidence']}" for x in placed
              if "listing_disagrees" in x["flags"]]
    with open(os.path.join(out_dir, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return {"placed": placed, "report": lines}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Place a shop's prepared products into its sections (before Shopify).")
    p.add_argument("shop")
    p.add_argument("--shops-root", default=SHOPS_ROOT)
    args = p.parse_args(argv)

    def body() -> int:
        print("\n".join(run(args.shop, args.shops_root)["report"]))
        return 0
    return locked(args.shops_root, args.shop, "placement.py", body, "placement")      # not while a job runs


if __name__ == "__main__":
    sys.exit(main())
