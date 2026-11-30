"""Collected lines of real products (fixtures/collected/, made by collected_fixtures.py from saved pages) through
the transform: prepare() must equal fixtures/prepared/<product id>.json.

A deliberate change of the transform shows here as a diff: rewrite the expected products with
    UPDATE_GOLDEN=1 .venv/bin/python -m pytest scripts/test_prepared_golden.py
and read the diff of fixtures/prepared/ before committing. The set grows only when the owner asks (2026-11-12:
five junior clubs of 50002787 for the brand, bag and two-club rules: a shop's name as the brand, a supplier in
the origin, U.S.KIDSGOLF, two clubs, a club and a glove; five more of the 100-run for the brand rows and the
package kind: a reselling shop's own name, a code, a title as the brand, an age after 클럽). 2026-11-18: an Amazon
axis named for another kind (13390487313 "Shaft Material" over lengths) and its look-alikes kept (12079165169,
9703030793, 13164548371 "Hand Orientation"), each with its description-images sidecar; two loft sets offered only in
the text (10504295292, held choice_in_text_only) and its look-alikes kept (10482586862, 12178280377, 13683785691,
13278647591, 11006400319), with their sidecars. 2026-11-18, the chipper review (50002784, no sidecars): the word "brand"
and 치퍼 as the 브랜드 / 제조사 rows (9991649397, 11158899277), 치퍼 as the title's shop brand (10179980640), a notice's
962 g out of the row's band (7004743758), a free glove's sizes as the only axis (10421264752); the shop's own "<shop>협력사 co." as both rows (13800679830).
2026-11-25 (the owner: "Все рекомендации"), rainwear 50002816's package kind, with their sidecars: a seller's search
keyword is no suit (9595746260 and 10603405721 light, 13415919469 and 11428436186 the row's coat, 10608961987's
skirt-only variant light, 8785829126's coat variants the row's) and a two-piece of a poncho and a skirt kept suit
(12182231084). The same day, rainwear's sizes held size_unmapped, with their sidecars: Japanese O / XO (TaylorMade
11859686166, 11534592689, women's 12166562599) and SS (Callaway 11616404746), the Hangul ㅡ as a dash (5706906040;
6672050974 then held: one chest for every size), a gender, a colour and a size in one value (Kasco 505840359).
2026-11-28, the power screen (power.py), with their sidecars: Flextail's pump 13548176584 (Amazon's "Battery Type |
Lithium-ion", an accumulator: product.power rechargeable, no note (2026-11-28); held not_wedge_set
as before), and two that say nothing: Amazon's "배터리 포함 | 아니요" (9892559800), PGM's bag named 레이저 (6502624011).
2026-11-28, multi-packs sold as listed, with their sidecars: Heal Creek's "[1+1]" travel covers 11146858238 (two soft
covers in one carton, 1100 / 1400 g, 38 x 28 x 16 cm) and 김영주골프's "1+1" pants 13094035472 (two pairs, note
multi_pack, product.pack).
2026-11-30, the Laser Rangefinders' pilot of 30 (50002814), with their sidecars (9984706070 and 13199738963 too, the
picklist's AAA losing to a charging row, added before without them): the battery only in the description images'
OCR, Bushnell Tour V7 SHIFT 8468274357 ('CR2 배터리 1개': removable, note battery_from_images) and Voice Caddie SL MINI
13278770181 ('리튬 이온 USB-C 충전식배터리': rechargeable); Dormie T200 11863876681 (the option value '골프거리측정기
단품(+0)' loses '(+0)', the axis 'T200' noted option_name_placeholder); Nikon Coolshot Pro 2 8702320235 (CR2 taken
out, review 5014548015's '기본 배터리가 있어서...' sentence cut); R2G MATE X AI 13636083289 (review 5067894747's gift
sentence '서비스로 ... 챙겨주시다니' cut).

fixtures/description_images/<product id>.json: the description images' OCR sidecars of the same products
(description_images.py with RapidOCR on the images downloaded 2026-11-07), read by the transform as
run_transform passes them (the size / weight guess of description_measures.py).

fixtures/owner/variants_by_owner.json (2026-11-25): the owner's per-product entries of fixtures, in the shop file's format,
read by run_transform.read_owner_variants and passed to prepare as run_transform passes them (its "drop" and its
"sizes"): the five products held size_unmapped the owner answered (9069946345 men's, 11814351207 and 13660201494
read_as, 12994831966 size, 7496732129 same_as)."""
import json
import os

import pytest

import apparel_sizes
from run_transform import read_owner_variants
from transform import prepare
from transform_shops import rules_for

HERE = os.path.dirname(os.path.abspath(__file__))
COLLECTED = os.path.join(HERE, "fixtures", "collected")
PREPARED = os.path.join(HERE, "fixtures", "prepared")
SIDECARS = os.path.join(HERE, "fixtures", "description_images")
NAMES = sorted(n[:-5] for n in os.listdir(COLLECTED) if n.endswith(".json")) if os.path.isdir(COLLECTED) else []
RULES = rules_for("fairwardgolf")
OWNER_DROPS, OWNER_SIZES = read_owner_variants(os.path.join(HERE, "fixtures", "owner", "variants_by_owner.json"))


@pytest.mark.parametrize("name", NAMES)
def test_prepared_as_expected(name):
    sidecar = os.path.join(SIDECARS, name + ".json")
    images_text = None
    if os.path.isfile(sidecar):
        with open(sidecar, encoding="utf-8") as f:
            images_text = json.load(f)
    with open(os.path.join(COLLECTED, name + ".json"), encoding="utf-8") as f:
        line = json.load(f)
    got = json.loads(json.dumps(prepare(line, RULES, "50002788-fixtures", 1, images_text,
                                        OWNER_DROPS.get(line["key"]), OWNER_SIZES.get(line["key"])),
                                ensure_ascii=False))
    path = os.path.join(PREPARED, name + ".json")
    if os.environ.get("UPDATE_GOLDEN"):
        os.makedirs(PREPARED, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(got, f, ensure_ascii=False, indent=1)
            f.write("\n")
    with open(path, encoding="utf-8") as f:
        assert got == json.load(f)


def _fixture(name):
    sidecar = os.path.join(SIDECARS, name + ".json")
    images_text = None
    if os.path.isfile(sidecar):
        with open(sidecar, encoding="utf-8") as f:
            images_text = json.load(f)
    with open(os.path.join(COLLECTED, name + ".json"), encoding="utf-8") as f:
        return json.load(f), images_text


def test_prepare_is_json_native_and_reads_only_the_measures_table(monkeypatch):
    """The prepare cache (run_transform._prepared_cached, 2026-11-16) hands on json.loads of a stored record, and
    its key holds only the line, the sidecar, the rules, the measures table and the code: prepare's output must
    survive a JSON round trip unchanged (no tuple, no non-string key), and prepare must open no other file; the same
    for image_read, the record's images' text."""
    import builtins
    import io
    import transform
    from run_transform import image_read
    from transform_shops import without_paid, without_paid_addons
    fixtures = {name: _fixture(name) for name in NAMES}
    transform._measures_table.cache_clear()
    opened = []
    real_open = builtins.open

    def spy(file, *a, **k):
        opened.append(os.path.basename(str(file)))
        return real_open(file, *a, **k)
    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    for rules in (RULES, without_paid(RULES), without_paid_addons(RULES)):
        for name, (line, images_text) in fixtures.items():
            got = prepare(line, rules, "50002788-fixtures", 1, images_text, OWNER_DROPS.get(line["key"]),
                          OWNER_SIZES.get(line["key"]))
            assert json.loads(json.dumps(got, ensure_ascii=False)) == got, name
    for name, (line, images_text) in fixtures.items():                  # the record's other half
        got = image_read(line, RULES, images_text)
        assert json.loads(json.dumps(got, ensure_ascii=False)) == got, name
    monkeypatch.undo()
    profiles = {f.name for f in apparel_sizes.PROFILES_DIR.glob("*.json")}    # an apparel category's (hashed too)
    # listing_title_rules.json: an apparel category's variant screen and drop (2026-11-25, in the signature too)
    assert "category_measures.json" in opened and set(opened) <= {"category_measures.json",
                                                                  "listing_title_rules.json"} | profiles, (
        f"prepare opened {sorted(set(opened))}: add it to run_transform's cache signature")
