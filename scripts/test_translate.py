"""Offline tests of the translation stage: the rules (units, 노브랜드), the dictionaries (live / backup), the resolution
on real fixture products, the model's answer checked and fixed in the same conversation (a fake model: no key, no
network), the files, the key file and the Anthropic request.

    .venv/bin/python -m pytest scripts/test_translate.py -q
"""
import json
from datetime import datetime, timezone
import os
import re
from types import SimpleNamespace

import pytest

import translate as T
import translation_dicts as D
from translation_rules import codes, has_hangul, numbers, sanitize
from transform import prepare, text_id
from transform_shops import rules_for

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures")
TENANT = "Fairward Golf"


# ---- rules ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind, ko, out", [
    ("spec_value", "10.5도", "10.5°"),
    ("spec_value", "9도, 10.5도", "9°, 10.5°"),
    ("option_value", "9도SR 스틸R", "9° SR 스틸R"),              # partly converted: the model does the rest
    ("addon_name", "83.82cm (33인치)", "83.82 cm (33 in)"),
    ("option_value", "22호", "Size 22"),
    ("text_label", "장갑사이즈(22~25호)", "장갑사이즈(Size 22–25)"),
    ("addon_name", "3번SR", "#3 SR"),
    ("option_value", "3번(15.5도)-L", "#3 (15.5°)-L"),
    ("spec_value", "7개", "7"),                                    # the whole text: the count
    ("fact_value", "11.5도 A 2개", "11.5° A 2 pcs"),
    ("option_value", "12종", "12 pcs"),
    ("spec_value", "2026년형", "2026"),                                 # the whole value: the year
    ("title", "캘러웨이 2026년형 풀세트", "캘러웨이 2026 model 풀세트"),
    ("brand", "노브랜드", TENANT),                                 # the whole text: the tenant's name
    ("spec_value", "노브랜드", TENANT),
    ("brand", "기타", TENANT),                                     # "other" as the brand (the owner, 2026-11-11)
    ("spec_value", "기타", "기타"),                                # elsewhere it is "Other": the model's
    ("title", "노브랜드 실내 골프채", "실내 골프채"),               # inside a text: removed
    ("option_name", "샤프트강도", "샤프트강도"),                    # 강도 is not a degree: no number before it
    ("text_label", "제주도 배송", "제주도 배송"),
    ("title", "골프샵 1호점 특가", "골프샵 1호점 특가"),           # 호 before another syllable: not a size
    ("option_value", "4번유틸", "4번유틸"),
    ("review", "3번 썼는데 10도 좋아요", "3번 썼는데 10도 좋아요"),  # reviews are left as written
])
def test_rules(kind, ko, out):
    assert sanitize(kind, ko, TENANT) == out


@pytest.mark.parametrize("ko, out", [
    ("10.5R유틸4번R8아이언R퍼터", "10.5R, 유틸#4 R, 8아이언R, 퍼터"),       # each flex letter stays with its club
    ("11.5L유틸4번L7아이언L퍼터", "11.5L, 유틸#4 L, 7아이언L, 퍼터"),
    ("9도SR유틸4번SR8아이언R퍼터", "9° SR, 유틸#4 SR, 8아이언R, 퍼터"),
    ("S200+33인치", "S200+33 in"),                                       # not a flex before a club
])
def test_golf_spec_runs_are_split(ko, out):
    assert sanitize("option_value", ko, TENANT, "50002788") == out


def test_rule_helpers():
    assert has_hangul("9° 스틸") and not has_hangul("9° Steel")
    assert numbers("레드 (L) 11.5 / 7i") == ["11.5", "7"]
    assert codes("피칭웨지(PW) G440 7i R pgm") == {"PW", "G440", "7I"}       # one letter and lower case words: not codes
    assert codes("XXIO 12") == {"XXIO"}


# ---- dictionaries ----------------------------------------------------------------------------------------------

def test_live_dictionaries_seed_from_the_backup_and_back_up(tmp_path):
    backup, live = str(tmp_path / "backup"), str(tmp_path / "live")
    D._write(os.path.join(backup, "brand.json"), "brand", {"캘러웨이": "Callaway"})
    d = D.Dictionaries(live, backup)
    assert d.get("brand", "캘러웨이") == "Callaway" and os.path.exists(os.path.join(live, "brand.json"))
    d.add("brand", "핑", "PING")
    d.add("spec_label", "브랜드", "Brand", "50002788")
    d.save()
    again = D.Dictionaries(live, backup)                           # the live copy, not the backup, is read
    assert again.get("brand", "핑") == "PING" and again.vendors() == ["Callaway", "PING"]
    rows = {r["kind"]: r for r in D.status(live, backup)}
    assert rows["brand"]["new"] == {"핑": "PING"} and rows["50002788/spec_label"]["new"] == {"브랜드": "Brand"}
    assert set(D.backup(live, backup)) == {"brand", "50002788/spec_label"}
    assert all(not r["new"] and not r["changed"] for r in D.status(live, backup))
    with open(os.path.join(backup, "brand.json"), encoding="utf-8") as f:
        data = json.load(f)
    assert data.pop("backed_up").endswith("Z")
    assert data == {"format": "dictionary/1", "kind": "brand", "entries": {"캘러웨이": "Callaway", "핑": "PING"}}


def test_a_broken_dictionary_stops(tmp_path):
    (tmp_path / "brand.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(D.DictionaryError):
        D.Dictionaries(str(tmp_path), str(tmp_path / "none"))


def test_the_backups_in_git_are_valid():
    files = [f for f in D._files(D.BACKUP_ROOT, D.BACKUP_ROOT) if os.path.exists(f[3])]
    assert {f[0] for f in files} >= {"brand", "50002788/option_value", "50002787/option_value"}
    for label, kind, _, path in files:
        assert all(not has_hangul(en) for en in D._read(path, kind).values()), label


# ---- a fake model --------------------------------------------------------------------------------------------

def _fake_en(source: str) -> str:
    """An "English" that passes the checks: each Hangul syllable becomes a letter (distinct values stay distinct)."""
    return re.sub(r"[가-힣]", lambda m: "abcdefghijklmnopqrstuvwxyz"[ord(m.group()) % 26], source)


def answer(items, change=None):
    """The fake model's answer; `change` gets rows that also carry the item's kind ("_kind", not sent)."""
    rows = [{"id": i["id"], "en": _fake_en(i["source"]), "_kind": i["kind"]} for i in items]
    if change:
        rows = change(rows)
    return json.dumps({"items": [{k: v for k, v in r.items() if k != "_kind"} for r in rows]}, ensure_ascii=False)


class FakeModel:
    """Answers from a script: each step is a function of the items asked (from the last user message)."""

    def __init__(self, *steps, stop_reason="end_turn", name="fake"):
        self.name = name
        self.steps = list(steps) or [None]
        self.calls = []
        self.stop_reason = stop_reason

    def send(self, system, messages):
        self.calls.append([dict(m) for m in messages])
        last = messages[-1]["content"]
        if len(messages) == 1:
            asked = json.loads(last)["items"]
        else:
            failed = json.loads(last[last.rindex('{"failed"'):])["failed"]
            first = json.loads(messages[0]["content"])["items"]
            asked = [i for i in first if i["id"] in {f["id"] for f in failed}]
        step = self.steps[min(len(self.calls) - 1, len(self.steps) - 1)]
        text = step(asked) if callable(step) else answer(asked)
        return T.Reply([{"type": "text", "text": text}], text, self.stop_reason, {"input": 100, "output": 50})


def dicts(tmp_path, **entries):
    backup = tmp_path / "backup"
    for kind, e in entries.items():                 # a brand is the shop's, every other kind its category's
        D._write(str(backup / ("" if kind in D.SHARED else "50002788") / f"{kind}.json"), kind, e)
    return D.Dictionaries(str(tmp_path / "live"), str(backup))


def small(options=None, title="캘러웨이 레바 여성 풀세트 10개 세트 2027", brand="캘러웨이", notes=()):
    product = {"title_ko": title, "brand_ko": brand, "options": options or [], "facts": [], "specs": [],
               "personalization": [], "addons": [], "reviews": []}
    texts = [("title", title), ("brand", brand)]
    for o in product["options"]:
        texts += [("option_name", o["name_ko"])] + [("option_value", v) for v in o["values_ko"]]
    return {"key": "fairwardgolf:naver:1:1", "status": "ready", "notes": [dict(n) for n in notes],
            "source": {"category_id": "50002788"}, "product": product,
            "texts": [{"id": text_id(k, v), "kind": k, "ko": v} for k, v in texts]}


# ---- resolution on real products -----------------------------------------------------------------------------

def fixture(name):
    with open(os.path.join(FX, "collected", name + ".json"), encoding="utf-8") as f:
        line = json.load(f)
    sidecar = os.path.join(FX, "description_images", name + ".json")
    images = json.load(open(sidecar, encoding="utf-8")) if os.path.isfile(sidecar) else None
    return prepare(line, rules_for("fairwardgolf"), "50002788-fixtures", 1, images)


def _category(name):
    with open(os.path.join(FX, "collected", name + ".json"), encoding="utf-8") as f:
        return str(json.load(f)["details"]["category"]["id"])


# the fixtures of a category whose dictionaries have a backup in git (the labels resolve offline): the chippers'
# (50002784, 2026-11-18) have none yet, their spec labels are asked of the model. Named, not inferred (the review of
# 569b77f): a new category's fixtures without a backup fail test_no_fixture_left_out_unnamed instead of dropping out
NO_DICT_BACKUP: set[str] = set()   # 50002784 got its first backup 2026-11-18
DICTS = os.path.join(os.path.dirname(FX), "dictionaries")
ALL_FIXTURES = sorted(n[:-5] for n in os.listdir(os.path.join(FX, "collected")) if n.endswith(".json"))
FIXTURES = [n for n in ALL_FIXTURES if _category(n) not in NO_DICT_BACKUP]


def test_no_fixture_left_out_unnamed():
    """Every fixture's category has a dictionary backup or is named in NO_DICT_BACKUP; a named one has none yet
    (its first backup: take it out of the set, its fixtures join the offline-resolution tests)."""
    assert sorted({_category(n) for n in ALL_FIXTURES if not os.path.isdir(os.path.join(DICTS, _category(n)))}) \
        == sorted(NO_DICT_BACKUP)
# held by the transform (nothing to translate into a product): 10504295292 choice_in_text_only, 13683785691 single_only
# the apparel size fixtures that stay held (2026-11-25): 754260851, 4509557063, 10332996284 size_unmapped (5176506757
# sized since the owner's adidas letters, 2026-11-25)
# the laser rangefinders of the review of job fairwardgolf-50002814-20261130T102942Z held today (2026-11-30):
# battery_unknown, and 13076632750 random_design
HELD = {"10504295292", "13683785691", "754260851", "4509557063", "10332996284",
        "5941843503", "5697589841", "8425170916", "10849485365", "13650985373", "12529198305", "10470206426",
        "4977429739", "13098555543", "10861906460", "13076632750"}
SOLD = [n for n in FIXTURES if n not in HELD]
# 2026-11-25: the rainwear fixtures 10603405721 / 10608961987 waited for the 50002816 backup (done 2026-11-25)
LABELS_AFTER_BACKUP: set[str] = set()


@pytest.mark.parametrize("name", [n for n in FIXTURES if n not in LABELS_AFTER_BACKUP][:12])
def test_every_text_is_resolved_or_asked(name, tmp_path):
    p = fixture(name)
    d = D.Dictionaries(str(tmp_path / "live"))                      # seeded from the backups in git
    en, by, pending = T.plan(p, d, {}, TENANT)
    asked = {i["id"] for i in pending}
    assert {t["id"] for t in p["texts"]} == set(en) | asked and not set(en) & asked
    assert all(not has_hangul(v) for v in en.values())
    assert all(has_hangul(i["source"]) for i in pending)            # the model gets only what the rules could not do
    assert all(not has_hangul(en[t["id"]]) for t in p["texts"] if t["kind"] == "spec_label")   # the 19 labels


def test_fixtures_translate_with_the_fake_model(tmp_path):
    d = D.Dictionaries(str(tmp_path / "live"))
    for name in [n for n in FIXTURES if n not in HELD][:8]:
        p = fixture(name)
        batches = T.make_batches(T.plan(p, d, {}, TENANT)[2])
        out = T.translate_product(p, d, {}, TENANT, FakeModel(), "2026-11-08T00:00:00Z")
        assert out.record["status"] == "translated", (name, out.record["problems"])
        assert out.calls == len(batches)                                     # one answer per batch, no fixes


def test_brand_from_the_dictionary_is_the_titles_spelling(tmp_path):
    p = small()
    d = dicts(tmp_path, brand={"캘러웨이": "Callaway"})
    en, by, pending = T.plan(p, d, {}, TENANT)
    assert en[text_id("brand", "캘러웨이")] == "Callaway" and by[text_id("brand", "캘러웨이")] == "dictionary"
    body = json.loads(T.request(p, en, pending, d))
    assert body == {"product": {"title_ko": p["product"]["title_ko"], "brand_en": "Callaway"},
                    "items": [{"id": pending[0]["id"], "kind": "title", "source": pending[0]["source"]}]}
    assert "10 pcs" in body["items"][0]["source"]                     # no glossary, no vendors: no brand asked


def test_a_placeholder_option_name_is_the_products_own_with_its_values(tmp_path):
    p = small(options=[{"name_ko": "선택", "values_ko": ["9도R 스틸", "10.5도R 스틸"]}],
              notes=[{"code": "option_name_placeholder", "detail": "선택"}])
    d = dicts(tmp_path, option_name={"선택": "Select"})               # a dictionary entry must not be used for it
    en, by, pending = T.plan(p, d, {}, TENANT)
    name = next(i for i in pending if i["kind"] == "option_name")
    assert name["context"] == "values: 9도R 스틸 | 10.5도R 스틸"
    out = T.translate_product(p, d, {}, TENANT, FakeModel(), "t")
    assert out.record["status"] == "translated"
    assert "선택" not in d.scope("50002788").added["option_name"]                       # kept per product, not in the dictionary
    assert {r["kind"] for r in out.new_texts} == {"title", "option_name"}


# ---- the model: checks and fixes in the same conversation ----------------------------------------------------

def test_failed_items_are_asked_again_in_the_same_conversation(tmp_path):
    p = small(options=[{"name_ko": "색상", "values_ko": ["레드 스틸", "그린 스틸"]}])
    d = dicts(tmp_path)

    def broken(rows):
        rows = [dict(r) for r in rows[:-1]]                            # drop the last id ...
        rows[0]["en"] = "레드"                                          # ... and leave Korean in another
        return rows
    model = FakeModel(lambda items: answer(items, broken), None)
    out = T.translate_product(p, d, {}, TENANT, model, "t")
    assert out.record["status"] == "translated" and out.calls == 2
    history = model.calls[1]
    assert [m["role"] for m in history] == ["user", "assistant", "user"]
    assert history[1]["content"][0]["type"] == "text"                  # the assistant turn sent back unchanged
    fix = history[2]["content"]
    assert fix.startswith(T._prompt("translate_fix.md")) and "korean left" in fix and '"missing"' in fix
    assert d.scope("50002788").added["option_value"] and out.usage == {"fake": {"input": 200, "output": 100}}


def test_numbers_and_codes_must_survive(tmp_path):
    p = small(options=[{"name_ko": "로프트", "values_ko": ["레드 (L) 11.5 / 7i"]}])

    def lossy(rows):
        return [{**r, "en": "Red L"} if "11.5" in r["en"] else r for r in rows]
    model = FakeModel(lambda items: answer(items, lossy), None)
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, model, "t")
    fix = model.calls[1][2]["content"]
    assert "numbers changed: missing 11.5, 7" in fix and "codes lost: missing 7I" in fix
    assert out.record["status"] == "translated"


def test_a_titles_bracketed_shop_tags_may_go():
    item = {"id": "x", "kind": "title", "source": "[1년AS] 핑 G430 10 pcs"}
    accepted, failed = T.verify([item], json.dumps({"items": [{"id": "x", "en": "PING G430 10 pcs"}]}))
    assert accepted == {"x": "PING G430 10 pcs"} and not failed


def test_not_json_and_wrong_ids():
    item = {"id": "x", "kind": "option_value", "source": "레드"}
    assert T.verify([item], "Sure! Here it is")[1][0]["problems"] == ["not json / wrong shape"]
    accepted, failed = T.verify([item], json.dumps({"items": [{"id": "y", "en": "Red"}, {"id": "x", "en": ""}]}))
    assert not accepted and failed[0]["problems"] == ["empty"]
    accepted, failed = T.verify([item], json.dumps({"items": [{"id": "x", "en": "Red"}, {"id": "x", "en": "Red"}]}))
    assert not accepted and failed[0]["problems"] == ["duplicate id"]
    long = {"id": "n", "kind": "option_name", "source": "옵션"}
    assert "too long" in T.verify([long], json.dumps({"items": [{"id": "n", "en": "A" * 40}]}))[1][0]["problems"][0]


def test_values_that_collide_are_asked_again(tmp_path):
    p = small(options=[{"name_ko": "색상", "values_ko": ["레드", "빨강"]}])

    def same(rows):
        return [{**r, "en": "Red"} if r["_kind"] == "option_value" else r for r in rows]

    def fixed(items):
        return answer(items, lambda rows: [{**r, "en": "Red " + str(n)} for n, r in enumerate(rows)])
    model = FakeModel(lambda items: answer(items, same), fixed)
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, model, "t")
    assert "values not distinct" in model.calls[1][2]["content"]
    assert out.record["status"] == "translated"


def test_still_failing_after_the_fix_rounds_leaves_the_product_untranslated(tmp_path):
    p = small(options=[{"name_ko": "색상", "values_ko": ["레드"]}])
    d = dicts(tmp_path)

    def korean(rows):
        return [{**r, "en": "레드"} if r["_kind"] == "option_value" else r for r in rows]
    model = FakeModel(lambda items: answer(items, korean))
    out = T.translate_product(p, d, {}, TENANT, model, "t")
    assert out.calls == T.FIX_ROUNDS + 1 and out.record["status"] == "untranslated"
    assert out.record["missing"] == [text_id("option_value", "레드")]
    assert d.scope("50002788").added["option_name"] == {"색상": _fake_en("색상")}          # what passed is kept
    assert [r["kind"] for r in out.new_texts] == ["title"]


def test_a_refusal_fails_the_product_only(tmp_path):
    out = T.translate_product(small(), dicts(tmp_path), {}, TENANT, FakeModel(stop_reason="refusal"), "t")
    assert out.record["status"] == "untranslated" and out.calls == 1
    assert out.record["problems"][0]["problems"] == ["refusal"]


def test_held_and_offline_products(tmp_path):
    assert T.translate_product({**small(), "status": "held"}, dicts(tmp_path), {}, TENANT, None, "t") \
        .record["status"] == "held"
    out = T.translate_product(small(), dicts(tmp_path), {}, TENANT, None, "t")
    assert out.record["status"] == "pending" and out.calls == 0


# ---- the shop ------------------------------------------------------------------------------------------------

def test_run_writes_the_files_and_a_second_run_asks_nothing(tmp_path):
    shop = tmp_path / "shops" / "fairwardgolf"
    (shop / "prepared").mkdir(parents=True)
    products = [fixture(n) for n in SOLD[:3]]
    (shop / "prepared" / "products.jsonl").write_text(
        "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in products), encoding="utf-8")
    d = D.Dictionaries(str(tmp_path / "live"))
    first = T.run("fairwardgolf", FakeModel(), str(tmp_path / "shops"), dicts=d,
                  clock=lambda: (2026, 11, 8, 0, 0, 0, 0, 312, 0))
    assert {r["status"] for r in first["records"]} == {"translated"} and first["calls"] >= 3
    out = shop / "translation"
    rows = [json.loads(x) for x in (out / "translated.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["key"] for r in rows] == sorted(p["key"] for p in products)
    assert all(set(r["en"]) == {t["id"] for t in p["texts"]} for r, p in
               zip(rows, sorted(products, key=lambda x: x["key"])))
    texts = [json.loads(x) for x in (out / "texts.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {t["kind"] for t in texts} <= {"title", "review", "option_name"} and texts[0]["at"] == "2026-11-08T00:00:00Z"
    assert f"model calls {first['calls']}" in (out / "report.txt").read_text(encoding="utf-8")
    again = T.run("fairwardgolf", FakeModel(), str(tmp_path / "shops"), dicts=D.Dictionaries(str(tmp_path / "live")))
    assert again["calls"] == 0 and {r["status"] for r in again["records"]} == {"translated"}


def test_limit_and_offline(tmp_path):
    shop = tmp_path / "shops" / "fairwardgolf"
    (shop / "prepared").mkdir(parents=True)
    (shop / "prepared" / "products.jsonl").write_text(
        "".join(json.dumps(fixture(n), ensure_ascii=False) + "\n" for n in SOLD[:3]), encoding="utf-8")
    got = T.run("fairwardgolf", FakeModel(), str(tmp_path / "shops"), dicts=D.Dictionaries(str(tmp_path / "l")),
                limit=1)
    assert sorted(r["status"] for r in got["records"]) == ["pending", "pending", "translated"]
    assert sum(1 for r in got["records"] if r["model_calls"]) == 1                # one product sent


# ---- the key and the request ---------------------------------------------------------------------------------

def test_the_key_file(tmp_path):
    path = tmp_path / "translate.keys"
    path.write_text("# keys\nANTHROPIC_API_KEY='sk-ant-test'\nexport OPENAI_API_KEY=sk-oa-test\nOTHER=1\n",
                    encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(T.TranslateError, match="readable by others"):
        T.read_keys(str(path), ignored=lambda p: True)
    path.chmod(0o600)
    with pytest.raises(T.TranslateError, match="not ignored by git"):
        T.read_keys(str(path), ignored=lambda p: False)
    assert T.read_keys(str(path), ignored=lambda p: True) == {"ANTHROPIC_API_KEY": "sk-ant-test",
                                                              "OPENAI_API_KEY": "sk-oa-test"}
    path.write_text("OTHER=1\n", encoding="utf-8")
    with pytest.raises(T.TranslateError, match="has no ANTHROPIC_API_KEY"):
        T.read_keys(str(path), ignored=lambda p: True)
    with pytest.raises(T.TranslateError, match="does not exist"):
        T.read_keys(str(tmp_path / "none"))


def test_the_key_file_variable(monkeypatch):
    monkeypatch.delenv(T.KEY_FILE_ENV, raising=False)
    with pytest.raises(T.TranslateError, match="--offline"):
        T.keys_from_env()


def test_the_chain_from_the_keys():
    env = {"OPENAI_TRANSLATE_MODEL": "gpt-test"}
    chain = T.build_chain({"ANTHROPIC_API_KEY": "a", "OPENAI_API_KEY": "o"}, env)
    assert [m.name for m in chain.models] == ["gpt-test", "claude-sonnet-5-5"]       # OpenAI first (2026-11-18)
    assert [m.name for m in T.build_chain({"OPENAI_API_KEY": "o"}, env).models] == ["gpt-test"]
    with pytest.raises(T.TranslateError, match="no key"):
        T.build_chain({"OPENAI_API_KEY": "o"}, {"TRANSLATE_PROVIDERS": "anthropic"})


def test_models_efforts_and_order_come_from_the_env():
    """The owner, 2026-11-08: a model is changed in .env, not in the code."""
    assert T.settings({}) == [("openai", "gpt-6.1-terra", "low"), ("anthropic", "claude-sonnet-5-5", "low")]
    env = {"TRANSLATE_PROVIDERS": "openai, anthropic", "ANTHROPIC_TRANSLATE_MODEL": "claude-haiku-5-5",
           "ANTHROPIC_TRANSLATE_EFFORT": "medium", "OPENAI_TRANSLATE_MODEL": "gpt-5.4-mini",
           "OPENAI_TRANSLATE_EFFORT": "off"}
    assert T.settings(env) == [("openai", "gpt-5.4-mini", None), ("anthropic", "claude-haiku-5-5", "medium")]
    with pytest.raises(T.TranslateError, match="gemini"):
        T.settings({"TRANSLATE_PROVIDERS": "gemini"})


def test_a_model_without_server_fallback_or_effort_is_asked_without_them():
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="{}")], stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1))
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    T.AnthropicModel("k", "claude-haiku-5-5", None, client=client).send("S", [])
    assert "fallbacks" not in sent and "betas" not in sent and "effort" not in sent["output_config"]

    def create_oa(**kwargs):
        sent.clear()
        sent.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="{}", refusal=None),
                                                        finish_reason="stop")],
                               usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, prompt_tokens_details=None))
    oa = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create_oa)))
    T.OpenAIModel("k", "gpt-4.1", None, client=oa).send("S", [])
    assert "reasoning_effort" not in sent


# ---- the fallback --------------------------------------------------------------------------------------------

class DownModel:
    name = "claude-sonnet-5-5"

    def __init__(self):
        self.calls = 0

    def send(self, system, messages):
        self.calls += 1
        raise T.ProviderDown("InternalServerError: overloaded")


def test_anthropic_down_the_product_goes_to_openai_and_anthropic_rests(tmp_path):
    now = [0.0]
    down, backup = DownModel(), FakeModel(name="gpt-test")
    chain = T.Chain([down, backup], cooldown_s=600, clock=lambda: now[0])
    d = dicts(tmp_path)
    first = T.translate_product(small(), d, {}, TENANT, chain, "t")
    assert first.record["status"] == "translated" and first.record["provider"] == "gpt-test"
    assert first.new_texts[0]["by"] == "gpt-test" and chain.events == ["claude-sonnet-5-5 down: InternalServerError: "
                                                                        "overloaded"]
    T.translate_product(small(title="핑 G430 풀세트"), d, {}, TENANT, chain, "t")
    assert down.calls == 1                                             # resting: not tried for the second product
    now[0] = 601
    T.translate_product(small(title="핑 G440 풀세트"), d, {}, TENANT, chain, "t")
    assert down.calls == 2                                             # tried again after the rest


def test_a_refusal_goes_to_the_next_provider(tmp_path):
    chain = T.Chain([FakeModel(stop_reason="refusal", name="claude-sonnet-5-5"), FakeModel(name="gpt-test")])
    out = T.translate_product(small(), dicts(tmp_path), {}, TENANT, chain, "t")
    assert out.record["status"] == "translated" and out.record["provider"] == "gpt-test" and out.calls == 2
    assert set(out.usage) == {"claude-sonnet-5-5", "gpt-test"}


def test_every_provider_down_leaves_the_product_pending(tmp_path):
    chain = T.Chain([DownModel()])
    out = T.translate_product(small(), dicts(tmp_path), {}, TENANT, chain, "t")
    assert out.record["status"] == "pending" and "down" in out.record["problems"][0]["problems"][0]
    assert T.translate_product(small(), dicts(tmp_path), {}, TENANT, chain, "t").record["status"] == "pending"


def test_a_refused_key_stops_the_run(tmp_path):
    class Refused:
        name = "claude-sonnet-5-5"

        def send(self, system, messages):
            raise T.TranslateError("Anthropic refused the key: AuthenticationError")
    with pytest.raises(T.TranslateError):
        T.translate_product(small(), dicts(tmp_path), {}, TENANT, T.Chain([Refused(), FakeModel()]), "t")


def test_the_openai_request():
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        message = SimpleNamespace(content='{"items": []}', refusal=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")],
                               usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5,
                                                     prompt_tokens_details=SimpleNamespace(cached_tokens=4)))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    model = T.OpenAIModel("unused", "gpt-test", client=client)
    reply = model.send("SYSTEM", [{"role": "user", "content": "{}"}, {"role": "assistant", "content": "x"}])
    assert sent["model"] == "gpt-test" and sent["reasoning_effort"] == "low"
    assert sent["messages"][0] == {"role": "system", "content": "SYSTEM"} and len(sent["messages"]) == 3
    assert sent["response_format"]["json_schema"] == {"name": "translations", "strict": True, "schema": T.SCHEMA}
    assert reply.text == '{"items": []}' and reply.content == reply.text and reply.stop_reason == "stop"
    assert reply.usage == {"input": 6, "output": 5, "cache_read": 4}
    other = {"type": "object", "additionalProperties": False, "required": ["intro"],
             "properties": {"intro": {"type": "string"}}}
    model.send("SYSTEM", [{"role": "user", "content": "{}"}], other)                # describe.py sends its own
    assert sent["response_format"]["json_schema"] == {"name": "answer", "strict": True, "schema": other}


@pytest.mark.parametrize("finish, refusal, stop", [("length", None, "max_tokens"), ("content_filter", None, "refusal"),
                                                    ("stop", "I can't", "refusal")])
def test_openai_stops(finish, refusal, stop):
    def create(**kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="", refusal=refusal),
                                                        finish_reason=finish)],
                               usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, prompt_tokens_details=None))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert T.OpenAIModel("k", client=client).send("S", []).stop_reason == stop


def test_api_errors_become_provider_down():
    import anthropic
    import httpx2 as httpx
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

    def overloaded(**kwargs):
        raise anthropic.InternalServerError("overloaded", response=httpx.Response(529, request=req), body=None)

    def refused(**kwargs):
        raise anthropic.AuthenticationError("bad key", response=httpx.Response(401, request=req), body=None)

    def client(fn):
        return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=fn)))
    with pytest.raises(T.ProviderDown):
        T.AnthropicModel("k", client=client(overloaded)).send("S", [])
    with pytest.raises(T.TranslateError):
        T.AnthropicModel("k", client=client(refused)).send("S", [])


def test_the_anthropic_request():
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="thinking", thinking=""),
                                        SimpleNamespace(type="text", text='{"items": []}')],
                               stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=3,
                                                     cache_creation_input_tokens=0))
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    other = {"type": "object", "additionalProperties": False, "required": ["intro"],
             "properties": {"intro": {"type": "string"}}}
    T.AnthropicModel("unused", client=client).send("SYSTEM", [{"role": "user", "content": "{}"}], other)
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": other}   # describe.py sends its own
    reply = T.AnthropicModel("unused", client=client).send("SYSTEM", [{"role": "user", "content": "{}"}])
    assert sent["model"] == "claude-sonnet-5-5" and sent["output_config"]["effort"] == "low"
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": T.SCHEMA}
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"} and sent["fallbacks"] == "default"
    assert sent["thinking"] == {"type": "between_tools"} and "temperature" not in sent
    assert reply.text == '{"items": []}' and len(reply.content) == 2
    assert reply.usage == {"input": 10, "output": 5, "cache_read": 3, "cache_write": 0}


def test_cost():
    dollars, unpriced = T.cost({"claude-sonnet-5-5": {"input": 1_000_000, "output": 100_000}, "gpt-test": {"input": 9}})
    assert dollars == pytest.approx(3.0) and unpriced == ["gpt-test"]


# ---- installing the keys (translate_keys.py) -----------------------------------------------------------------

def test_install_moves_the_file_and_sets_the_env(tmp_path):
    import translate_keys as K
    source = tmp_path / "Desktop" / "translate.keys"
    source.parent.mkdir()
    source.write_text("ANTHROPIC_API_KEY=sk-ant-x\nOPENAI_API_KEY=sk-proj-y\n", encoding="utf-8")
    env = tmp_path / ".env"
    env.write_text("PORT=8000\nTRANSLATE_KEY_FILE=/old\n", encoding="utf-8")
    target = tmp_path / "config" / "translate.keys"
    assert K.install(str(source), str(target), str(env)) == ["ANTHROPIC_API_KEY", "OPENAI_API_KEY"]
    assert not source.exists() and oct(target.stat().st_mode & 0o777) == "0o600"
    assert env.read_text(encoding="utf-8") == f"PORT=8000\nTRANSLATE_KEY_FILE={target}\n"
    assert oct(env.stat().st_mode & 0o777) == "0o600"


def test_install_refuses_a_key_on_the_wrong_line(tmp_path):
    import translate_keys as K
    source = tmp_path / "translate.keys"
    source.write_text("OPENAI_API_KEY=sk-ant-x\n", encoding="utf-8")
    with pytest.raises(T.TranslateError, match="OPENAI_API_KEY"):
        K.install(str(source), str(tmp_path / "t.keys"), str(tmp_path / ".env"))
    assert source.exists() and not (tmp_path / ".env").exists()                  # nothing moved, nothing written


# ---- batches and the system prompt ---------------------------------------------------------------------------

def _items(kind, n, size=10):
    return [{"id": f"{kind}:{i}", "kind": kind, "source": "가" * size} for i in range(n)]


def test_batches_split_by_count_and_size_reviews_apart():
    items = _items("option_value", 45) + _items("review", 20, 400) + [{"id": "big", "kind": "review",
                                                                        "source": "가" * 5000}]
    batches = T.make_batches(items)
    kinds = [{i["kind"] for i in b} for b in batches]
    assert kinds[:2] == [{"option_value"}, {"option_value"}] and all(k == {"review"} for k in kinds[2:])
    assert [len(b) for b in batches[:2]] == [40, 5]                               # BATCH_ITEMS
    assert all(len(b) <= T.REVIEW_ITEMS for b in batches[2:])
    assert all(sum(len(i["source"]) for i in b) <= T.REVIEW_CHARS for b in batches[2:] if len(b) > 1)
    assert [i["id"] for i in batches[-1]] == ["big"]                              # too long: alone
    assert sorted(i["id"] for b in batches for i in b) == sorted(i["id"] for i in items)   # nothing lost


def test_a_product_with_many_reviews_is_asked_in_batches_and_all_come_back(tmp_path):
    reviews = [f"타구감이 좋고 헤드가 커서 편해요 {n}번째" for n in range(30)]
    p = small()
    p["texts"] += [{"id": text_id("review", r), "kind": "review", "ko": r} for r in reviews]
    model = FakeModel()
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, model, "t")
    assert out.record["status"] == "translated" and out.calls == 1 + 4          # title batch + 30 reviews / 8
    assert all(len(json.loads(c[0]["content"])["items"]) <= T.REVIEW_ITEMS for c in model.calls[1:])


def test_one_batch_down_leaves_the_product_pending_with_the_rest_kept(tmp_path):
    class Flaky(FakeModel):
        def send(self, system, messages):
            if len(self.calls) == 1:
                self.calls.append(messages)
                raise T.ProviderDown("overloaded")
            return super().send(system, messages)
    p = small()
    p["texts"] += [{"id": text_id("review", r), "kind": "review", "ko": r} for r in ("헤드가 커요", "그립이 얇아요")]
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, T.Chain([Flaky()]), "t")
    assert out.record["status"] == "pending" and out.record["en"][text_id("title", p["product"]["title_ko"])]


def test_the_system_prompt_has_the_shop_and_the_category():
    full = T.system_prompt("fairwardgolf", "50002788")
    assert full.startswith(T._prompt("translate_system.md"))
    assert "## The shop" in full and "Fairward Golf" in full
    assert "## The product category" in full and "골린이 beginner golfer" in full
    assert T.system_prompt("nosuchshop", "1") == T._prompt("translate_system.md")   # no brief: the base alone


def test_a_chippers_loft_stays_in_its_title():
    """2026-11-18, the chipper review: gpt-6.1-terra wrote "PGM Chipper" for "pgm 37° 칩퍼 치퍼" (12181419107) through
    both fix rounds, and left out the loft option's values listed in 11664750138's title, against the number check
    (no note frees them). The chipper brief says a title's loft in degrees stays, a listed loft option's values too;
    the base prompt's "no loft codes" is unchanged. The check accepts the briefed answers and refuses the dropped."""
    brief = T.system_prompt("fairwardgolf", "50002784")
    assert '"pgm 37° 칩퍼 치퍼" = "PGM 37° Chipper"' in brief and '"Chipper 52° / 56° / 60° Wide Sole"' in brief
    assert "No loft, flex or shaft codes" in T._prompt("translate_system.md")
    pgm = {"id": "x", "kind": "title", "source": "pgm 37° 칩퍼 치퍼"}
    assert T.verify([pgm], json.dumps({"items": [{"id": "x", "en": "PGM 37° Chipper"}]}))[0] == {"x": "PGM 37° Chipper"}
    assert T.verify([pgm], json.dumps({"items": [{"id": "x", "en": "PGM Chipper"}]}))[1][0]["problems"] == [
        "numbers changed: missing 37"]
    lab = {"id": "y", "kind": "title", "source": "CHIPPER Lab 골프 치퍼 52도 56도 60도 와이드솔 스틸 샤프트"}
    en = "CHIPPER Lab Golf Chipper 52° / 56° / 60° Wide Sole Steel Shaft"
    assert T.verify([lab], json.dumps({"items": [{"id": "y", "en": en}]})) == ({"y": en}, [])


def test_the_request_uses_the_category_system_prompt(tmp_path):
    seen = []

    class Spy(FakeModel):
        def send(self, system, messages):
            seen.append(system)
            return super().send(system, messages)
    T.translate_product({**small(), "shop": "fairwardgolf"}, dicts(tmp_path), {}, TENANT, Spy(), "t")
    assert seen and "## The product category" in seen[0]


# ---- batches on the wire (offline: what the model is sent and how its answers come back) ---------------------

def _product_with(options=(), reviews=(), brand="캘러웨이"):
    p = small(options=[{"name_ko": n, "values_ko": list(v)} for n, v in options], brand=brand)
    p["texts"] += [{"id": text_id("review", r), "kind": "review", "ko": r} for r in reviews]
    return p


def test_each_batch_gets_short_ids_and_answers_map_back_to_text_ids(tmp_path):
    p = _product_with(reviews=[f"헤드가 커서 편해요 {n}" for n in range(10)])
    model = FakeModel()
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, model, "t")
    sent = [json.loads(c[0]["content"])["items"] for c in model.calls]
    assert [[i["id"] for i in b] for b in sent] == [["1", "2"], [str(n) for n in range(1, 9)], ["1", "2"]]
    assert set(out.record["en"]) == {t["id"] for t in p["texts"]}            # every text id answered
    assert all(":" not in i["id"] for b in sent for i in b)                  # text ids never leave the process


def test_a_reviews_month_is_named_before_the_model_reads_it(tmp_path):
    """2026-11-28, the travel-cover pilot of 30: "1월에" (8644736263) and "3월에" (7868705192) went out as "in month 1" /
    "in month 3": the number check kept the digit. The month's name goes in first; the check then asks for no digit."""
    jan = "1월에 사용하려고 미리 구입했는데 기대되네요"
    mar = "3월에 해외 라우딩갈려고 미리 항공백 주문했는데 튼튼해요"
    assert T.review_months(jan) == "January에 사용하려고 미리 구입했는데 기대되네요"
    assert T.review_months("12월 15일에 받았어요") == "December 15일에 받았어요"
    for ko in ("3개월 썼어요", "13월", "월요일에 왔어요", "10.5월", "2주 썼어요"):     # no month: untouched
        assert T.review_months(ko) == ko
    p = _product_with(reviews=[jan, mar])
    _, _, pending = T.plan(p, dicts(tmp_path), {}, TENANT)
    sources = {i["source"] for i in pending if i["kind"] == "review"}
    assert sources == {T.review_months(jan), "March에 해외 라우딩갈려고 미리 항공백 주문했는데 튼튼해요"}
    item = next(i for i in pending if i["source"].startswith("January"))
    en = "I bought it early to use in January and can't wait."
    assert T.verify([item], json.dumps({"items": [{"id": item["id"], "en": en}]}))[0] == {item["id"]: en}
    title = {"id": "t", "kind": "title", "source": "골프 항공커버 3월 신상"}               # a title keeps its digit
    assert [i for i in pending if i["kind"] == "title"][0]["source"] == T.sanitize("title", p["product"]["title_ko"],
                                                                                   TENANT)
    assert T.verify([title], json.dumps({"items": [{"id": "t", "en": "Golf Travel Cover March New"}]}))[1]


def test_a_reviews_month_range_is_named_whole():
    """2026-11-28, the pilot of 30's review: only the month 월 follows was named, "5~6월도" (5996288917) went to the
    model as "5~June도", "7~8월 한낮엔" (13258452732) as "7~August". A range or list is named whole; one with a number
    that is no month, a year before it or a price's typo stays as written. The number check then asks for no digit."""
    cases = {"이른시간에 라운딩하면 5~6월도 입기 좋을것같아요": "이른시간에 라운딩하면 May-June도 입기 좋을것같아요",
             "사계절용으로 쓰기엔 7~8월 한낮엔 발이 조금": "사계절용으로 쓰기엔 July-August 한낮엔 발이 조금",
             "9-10월": "September-October", "11~12월": "November-December", "1,2월": "January, February",
             "09-11월": "September-November", "1~2월 같은 한겨울에": "January-February 같은 한겨울에",
             "3~6월,9~11월까지 착용하기 적당": "March-June,September-November까지 착용하기 적당",
             "22년3-7월,9-10월": "22년March-July,September-October", "5 ~ 6월": "May-June",
             "11월 12월 에 입기": "November December 에 입기"}
    for ko, want in cases.items():
        assert T.review_months(ko) == want, ko
    for ko in ("13~14월", "0~6월", "2022.3-5월", "12,900월", "198,000월", "2025.09월", "10.5월"):
        assert T.review_months(ko) == ko, ko
    item = {"id": "r", "kind": "review", "source": T.review_months("이른시간에 라운딩하면 5~6월도 입기 좋을것같아요")}
    en = "It should be good for early rounds in May-June too."
    assert T.verify([item], json.dumps({"items": [{"id": "r", "en": en}]})) == ({"r": en}, [])


def test_the_request_is_compact():
    p = _product_with()
    d = D.Dictionaries("/nonexistent-live", "/nonexistent-backup")
    body = T.request(p, {}, [{"id": "1", "kind": "title", "source": "가"}, {"id": "2", "kind": "brand", "source": "핑"}], d)
    assert ", " not in body and ": " not in body                            # no spaces
    assert json.loads(body)["vendors"] == []                                  # sent: a brand is asked
    assert "vendors" not in json.loads(T.request(p, {}, [{"id": "1", "kind": "review", "source": "가"}], d))


def test_a_fix_round_resends_only_the_failed_short_ids(tmp_path):
    p = _product_with(reviews=["헤드가 커요", "그립이 얇아요", "소리가 좋아요"])

    def drop_second(items):
        return answer(items, lambda rows: [r for r in rows if r["id"] != "2"])
    model = FakeModel(lambda items: answer(items), drop_second, None)       # batch 1 fine; batch 2 loses "2"
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, model, "t")
    fix = model.calls[2][-1]["content"]
    failed = json.loads(fix[fix.rindex('{"failed"'):])["failed"]
    assert [f["id"] for f in failed] == ["2"] and failed[0]["problems"] == ["missing"]
    assert out.record["status"] == "translated" and out.calls == 3


def test_an_answer_for_another_batch_is_ignored(tmp_path):
    p = _product_with(reviews=["헤드가 커요"])

    def extra(items):
        return answer(items, lambda rows: rows + [{"id": "99", "en": "made up", "_kind": "review"}])
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, FakeModel(extra), "t")
    assert "made up" not in out.record["en"].values() and out.record["status"] == "translated"


def test_option_values_in_two_batches_are_still_checked_together(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "BATCH_ITEMS", 2)                                 # title+brand / name+value / value
    p = _product_with(options=[("색상", ("레드", "빨강"))])

    def red(items):
        return answer(items, lambda rows: [{**r, "en": "Red"} if r["_kind"] == "option_value" else r for r in rows])

    def fixed(items):
        return answer(items, lambda rows: [{**r, "en": "Red 2"} for r in rows])
    model = FakeModel(red, red, red, fixed)
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, model, "t")
    assert any("values not distinct" in c[-1]["content"] for c in model.calls if len(c) > 1)
    assert out.record["status"] == "translated"


def test_thinking_is_off_unless_asked():
    sent = {}

    def create(**kwargs):
        sent.clear()
        sent.update(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="{}")], stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1))
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    T.AnthropicModel("k", client=client).send("S", [])
    assert sent["thinking"] == {"type": "between_tools"}
    T.AnthropicModel("k", client=client, thinking="adaptive").send("S", [])
    assert "thinking" not in sent
    chain = T.build_chain({"ANTHROPIC_API_KEY": "a"}, {"ANTHROPIC_TRANSLATE_THINKING": "adaptive"})
    assert chain.models[0].thinking == "adaptive"


def test_a_spec_value_that_is_a_brand_takes_the_vendor_spelling(tmp_path):
    p = small()
    p["texts"].append({"id": text_id("spec_value", "핑"), "kind": "spec_value", "ko": "핑"})
    en, by, _ = T.plan(p, dicts(tmp_path, brand={"핑": "PING", "캘러웨이": "Callaway"}), {}, TENANT)
    assert en[text_id("spec_value", "핑")] == "PING" and by[text_id("spec_value", "핑")] == "dictionary"


def test_a_titles_distributor_and_counts_may_change_form():
    item = {"id": "1", "kind": "title", "source": "젝시오14 남성 풀세트 11pc 던롭스포츠코리아100%"}
    accepted, failed = T.verify([item], json.dumps({"items": [{"id": "1", "en": "XXIO 14 Men's Complete Set 11 pcs"}]}))
    assert accepted and not failed


def test_a_title_word_only_one_variant_has_goes_to_the_model_as_context(tmp_path):
    p = small(title="젝시오14 남성 풀세트 10.5도 R 9개", brand="젝시오",
              notes=[{"code": "title_names_one_variant", "detail": "10.5도 R"}])
    en, by, pending = T.plan(p, dicts(tmp_path, brand={"젝시오": "XXIO"}), {}, TENANT)
    title = next(i for i in pending if i["kind"] == "title")
    assert title["context"] == "drop from the title, only some variants have it: 10.5도 R" and title["drop"] == ["10.5° R"]
    assert "drop" not in json.loads(T.request(p, en, [title], dicts(tmp_path)))["items"][0]   # not sent
    accepted, failed = T.verify([title], json.dumps({"items": [{"id": title["id"], "en": "XXIO 14 Men's Complete Set 9 pcs"}]}))
    assert accepted and not failed                                    # 10.5 may go: only one variant has it


def test_a_paid_add_on_axis_left_out_is_named_nowhere_in_the_title(tmp_path):
    """13917833521 (the Choux Christmas pilot of 30, 2026-12-07) "... 눈사람 미니 트리캔들 ..." went out "... Snowman
    and Christmas Tree ...": the tree a +3500 add-on of an axis dropped with its "선택안함"."""
    p = small(title="초미니 강아지 눈사람 미니 트리캔들 크리스마스 선물", notes=[{"code": "no_choice_dropped", "detail":
              '미니 트리캔들: a paid add-on ("선택안함" at no extra cost), left out with the axis; 4 -> 2 rows'}])
    en, by, pending = T.plan(p, dicts(tmp_path), {}, TENANT)
    title = next(i for i in pending if i["kind"] == "title")
    assert "미니 트리캔들: a paid add-on we do not sell" in title["context"] and title["drop"] == ["미니 트리캔들"]


def test_an_interrupted_run_keeps_what_was_done_and_resumes(tmp_path):
    shop = tmp_path / "shops" / "fairwardgolf"
    (shop / "prepared").mkdir(parents=True)
    products = [fixture(n) for n in SOLD[:3]]
    (shop / "prepared" / "products.jsonl").write_text(
        "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in products), encoding="utf-8")

    class Stops(FakeModel):
        def send(self, system, messages):
            if len(self.calls) >= 2:                      # Ctrl-C while the second product is asked
                raise KeyboardInterrupt
            return super().send(system, messages)
    with pytest.raises(KeyboardInterrupt):
        T.run("fairwardgolf", Stops(), str(tmp_path / "shops"), dicts=D.Dictionaries(str(tmp_path / "live")))
    saved = (shop / "translation" / "texts.jsonl").read_text(encoding="utf-8").splitlines()
    assert {json.loads(x)["key"] for x in saved} == {sorted(p["key"] for p in products)[0]}   # the first product kept
    again = FakeModel()
    T.run("fairwardgolf", again, str(tmp_path / "shops"), dicts=D.Dictionaries(str(tmp_path / "live")))
    asked = {i["source"] for c in again.calls for i in json.loads(c[0]["content"])["items"]}
    first = sorted(products, key=lambda p: p["key"])[0]
    assert not asked & {t["ko"] for t in first["texts"] if t["kind"] in ("title", "review")}   # not asked again


# ---- from the review of 2026-11-08 -----------------------------------------------------------------------------

def test_notes_with_several_spans_are_split(tmp_path):
    """The transform joins spans with ", ": "10.5도, R, 카본" and "선택1, 선택2"."""
    p = small(title="젝시오14 풀세트 드라이버 10.5도 R 카본 아이언 MP1400K", brand="젝시오",
              options=[{"name_ko": "선택1", "values_ko": ["9도R 스틸"]}, {"name_ko": "선택2", "values_ko": ["레드 스틸"]}],
              notes=[{"code": "title_names_one_variant", "detail": "10.5도, R, 카본, MP1400K"},
                     {"code": "option_name_placeholder", "detail": "선택1, 선택2"}])
    d = dicts(tmp_path, brand={"젝시오": "XXIO"})
    _, _, pending = T.plan(p, d, {}, TENANT)
    title = next(i for i in pending if i["kind"] == "title")
    accepted, failed = T.verify([title], json.dumps({"items": [{"id": title["id"], "en": "XXIO 14 Complete Set"}]}))
    assert accepted and not failed                                  # 10.5 / MP1400K may go: one variant's
    names = [i for i in pending if i["kind"] == "option_name"]
    assert len(names) == 2 and all(i.get("placeholder") and i["context"].startswith("values:") for i in names)
    accepted, failed = T.verify(names[1:], json.dumps({"items": [{"id": names[1]["id"], "en": "Color"}]}))
    assert accepted and not failed                                  # "선택2" -> "Color": the 2 need not survive
    out = T.translate_product(p, d, {}, TENANT, FakeModel(), "t")
    assert "선택1" not in d.scope("50002788").added["option_name"] and {"option_name"} <= {r["kind"] for r in out.new_texts}


def test_a_promo_tag_in_round_brackets_may_go():
    item = {"id": "1", "kind": "title", "source": "(당일발송) 핑 G440 드라이버 (1년AS)"}
    accepted, failed = T.verify([item], json.dumps({"items": [{"id": "1", "en": "PING G440 Driver"}]}))
    assert accepted and not failed


def test_dictionary_values_that_collide_are_asked_again(tmp_path):
    p = small(options=[{"name_ko": "색상", "values_ko": ["블랙", "검정"]}])
    d = dicts(tmp_path, option_value={"블랙": "Black", "검정": "Black"}, option_name={"색상": "Color"})
    en, by, pending = T.plan(p, d, {}, TENANT)
    asked = [i for i in pending if i["kind"] == "option_value"]
    assert len(asked) == 2 and all(i["context"] == "must differ from: Black" for i in asked)
    out = T.translate_product(p, d, {}, TENANT, FakeModel(), "t")
    assert out.record["status"] == "translated"
    # 2026-11-24 (엔조이핏 10107163054, 차콜 / 먹색 both "Charcoal"): the answers stay with the product, the category
    # dictionary keeps "Black" for every other product; the next plan reads them from the store
    assert d.get("option_value", "블랙", "50002788") == "Black" and d.get("option_value", "검정", "50002788") == "Black"
    rows = [r for r in out.new_texts if r["kind"] == "option_value"]
    assert len(rows) == 2
    store = {(r["key"], r["id"]): r["en"] for r in out.new_texts}
    en, by, pending = T.plan(p, d, store, TENANT)
    assert not [i for i in pending if i["kind"] == "option_value"] and len({en[r["id"]] for r in rows}) == 2


def test_a_torn_store_line_is_skipped(tmp_path):
    path = tmp_path / "texts.jsonl"
    path.write_text('{"key": "k", "id": "a", "en": "A"}\n{"key": "k", "id": "b", "e', encoding="utf-8")
    assert T._load_store(str(path)) == {("k", "a"): "A"}


def test_two_runs_saving_the_same_dictionary_keep_both(tmp_path):
    a = D.Dictionaries(str(tmp_path / "live"), str(tmp_path / "b"))
    b = D.Dictionaries(str(tmp_path / "live"), str(tmp_path / "b"))
    a.add("option_value", "화이트", "White", "50002788")
    a.save()
    b.add("option_value", "레드", "Red", "50002788")
    b.save()
    assert D.Dictionaries(str(tmp_path / "live"), str(tmp_path / "b")).scope("50002788").entries["option_value"] == {
        "화이트": "White", "레드": "Red"}


def test_a_backup_is_stamped_with_its_time(tmp_path):
    live, backup = str(tmp_path / "live"), str(tmp_path / "backup")
    assert D.backed_up(backup) is None
    d = D.Dictionaries(live, backup)
    d.add("brand", "핑", "PING")
    d.save()
    D.backup(live, backup, at="2026-11-08T13:00:00Z")
    with open(os.path.join(backup, "brand.json"), encoding="utf-8") as f:
        assert json.load(f)["backed_up"] == "2026-11-08T13:00:00Z"
    assert D.backed_up(backup) == "2026-11-08T13:00:00Z"
    assert D.Dictionaries(str(tmp_path / "live2"), backup).get("brand", "핑") == "PING"   # a stamped backup seeds


def _synced(tmp_path, live_entries, backup_entries, at="2026-11-08T13:00:00Z"):
    live, backup = str(tmp_path / "live"), str(tmp_path / "backup")
    D._write(os.path.join(backup, "50002788", "option_value.json"), "option_value", backup_entries, backed_up=at)
    D._write(os.path.join(live, "50002788", "option_value.json"), "option_value", live_entries)
    return live, backup


NOW = datetime(2026, 11, 9, 13, 0, 0, tzinfo=timezone.utc)                 # a day after the backup


def test_sync_in_sync_and_waiting(tmp_path):
    live, backup = _synced(tmp_path, {"레드": "Red"}, {"레드": "Red"})
    s = D.sync(live, backup, now=NOW)
    assert (s["action"], s["waiting"], s["days_since_backup"]) == ("none", 0, 1.0) and s["last_backup"]
    assert s["live_updated"].endswith("Z") and s["entries"] == {}
    live, backup = _synced(tmp_path, {"레드": "Red", "화이트": "White"}, {"레드": "Red"})
    s = D.sync(live, backup, now=NOW)
    assert (s["action"], s["new"]) == ("wait", 1) and "1 of 20 entries, 1.0 of 7 days" in s["advice"]
    assert s["entries"] == {"50002788/option_value": {"new": {"화이트": "White"}, "changed": {}, "git_only": {}}}
    assert D.reminder(live, backup, now=NOW) is None


def test_sync_due_by_count_by_days_and_before_any_backup(tmp_path):
    many = {f"색{i}": f"Color {i}" for i in range(D.BACKUP_AT_CHANGES)}
    live, backup = _synced(tmp_path, many, {})
    s = D.sync(live, backup, now=NOW)
    assert s["action"] == "backup" and "20 entries waiting" in s["reason"]
    live, backup = _synced(tmp_path, {"레드": "Red", "화이트": "White"}, {"레드": "Red"})
    s = D.sync(live, backup, now=datetime(2026, 11, 15, 13, 0, 0, tzinfo=timezone.utc))
    assert s["action"] == "backup" and s["reason"].startswith("7.0 days")
    live, backup = str(tmp_path / "l2"), str(tmp_path / "b2")
    D._write(os.path.join(live, "brand.json"), "brand", {"핑": "PING"})
    s = D.sync(live, backup, now=NOW)
    assert (s["action"], s["reason"], s["last_backup"]) == ("backup", "never backed up", None)
    assert "a backup is due (never backed up)" in D.reminder(live, backup, now=NOW)


def test_sync_changed_entries_are_read_first(tmp_path):
    many = {f"색{i}": f"Color {i}" for i in range(D.BACKUP_AT_CHANGES)}
    live, backup = _synced(tmp_path, {**many, "레드": "Crimson"}, {"레드": "Red"})
    s = D.sync(live, backup, now=NOW)
    assert (s["action"], s["changed"]) == ("review", 1)
    assert s["entries"]["50002788/option_value"]["changed"] == {"레드": ["Red", "Crimson"]}
    assert "the changed ones first" in D.reminder(live, backup, now=NOW)


def test_entries_only_in_git_are_never_dropped(tmp_path):
    """A backup newer than the live copy (pulled from git, seeded by hand): the entries wait for no backup, a
    backup keeps them, and the next run takes them into the live copy (the review of 2026-11-08)."""
    many = {f"색{i}": f"Color {i}" for i in range(25)}
    live, backup = _synced(tmp_path, {"레드": "Red"}, {"레드": "Red", **many})
    s = D.sync(live, backup, now=NOW)
    assert (s["action"], s["waiting"], s["git_only"]) == ("none", 0, 25) and "25 entries only in git" in s["advice"]
    D.backup(live, backup, at="2026-11-09T00:00:00Z")
    assert len(D._read(os.path.join(backup, "50002788", "option_value.json"), "option_value")) == 26
    d = D.Dictionaries(live, backup)
    assert d.get("option_value", "색3", "50002788") == "Color 3"
    assert len(D._read(os.path.join(live, "50002788", "option_value.json"), "option_value")) == 26
    assert D.sync(live, backup, now=NOW)["git_only"] == 0


def test_a_live_fix_reaches_git_and_a_live_entry_is_not_overwritten_by_git(tmp_path):
    live, backup = _synced(tmp_path, {"레드": "Red"}, {"레드": "Rouge"})
    assert D.Dictionaries(live, backup).get("option_value", "레드", "50002788") == "Red"   # the live copy wins
    D.backup(live, backup, at="2026-11-09T00:00:00Z")
    assert D._read(os.path.join(backup, "50002788", "option_value.json"), "option_value") == {"레드": "Red"}


def test_a_live_copy_not_written_yet_differs_in_nothing(tmp_path):
    backup = str(tmp_path / "backup")
    D._write(os.path.join(backup, "brand.json"), "brand", {"핑": "PING"}, backed_up="2026-11-08T13:00:00Z")
    s = D.sync(str(tmp_path / "no-live"), backup, now=NOW)
    assert (s["action"], s["git_only"], s["live_updated"]) == ("none", 0, None)


def test_the_reminder_never_stops_a_run(tmp_path):
    live, backup = _synced(tmp_path, {"레드": "Red", "화이트": "White"}, {"레드": "Red"}, at="2026-11-08")
    assert D.reminder(live, backup, now=NOW) is None                  # a hand-edited stamp: `status` shows it


def test_status_cli_prints_the_advice_and_json(tmp_path, capsys):
    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")      # the CLI reads the clock: a fresh backup
    live, backup = _synced(tmp_path, {"레드": "Red", "화이트": "White"}, {"레드": "Red", "블루": "Blue"}, at=at)
    assert D.main(["status", "--live-root", live, "--backup-root", backup]) == 0
    out = capsys.readouterr().out
    assert f"last backup: {at} (" in out and "+ 화이트 -> White" in out and "< 블루 -> Blue (only in git)" in out
    assert "advice: not yet" in out
    assert D.main(["status", "--json", "--live-root", live, "--backup-root", backup]) == 0
    assert json.loads(capsys.readouterr().out)["action"] == "wait"


def test_a_run_reminds_when_the_backup_is_due(tmp_path):
    shop = tmp_path / "shops" / "fairwardgolf"
    (shop / "prepared").mkdir(parents=True)
    (shop / "prepared" / "products.jsonl").write_text(
        json.dumps(fixture(FIXTURES[0]), ensure_ascii=False) + "\n", encoding="utf-8")
    d = D.Dictionaries(str(tmp_path / "live"), str(tmp_path / "no-backup"))
    report = T.run("fairwardgolf", FakeModel(), str(tmp_path / "shops"), dicts=d)["report"]
    assert any("dictionaries: a backup is due (never backed up)" in line for line in report)


def test_a_titles_after_sales_claim_may_be_dropped_but_flex_letters_stay():
    item = {"id": "1", "kind": "title", "source": "S강도/ 왼손/ PXG/ 테일러메이드/ 골프채 풀세트 좌타 남성 AS가능 왼손잡이"}
    assert "AS" not in T._checked_source(item) and "PXG" in T._checked_source(item)
    flex = {"id": "2", "kind": "title", "source": "드라이버 A S 강도 선택 MASTER"}
    assert T._checked_source(flex) == flex["source"]


def test_a_brand_keeps_the_dictionarys_case(tmp_path):
    d = D.Dictionaries(str(tmp_path / "live"), str(tmp_path / "backup"))
    d.add("brand", "핑", "PING")
    d.add("brand", "핑골프", "Ping")                 # the model wrote it in another case: one spelling
    d.add("brand", "요넥스", "Yonex")
    assert d.get("brand", "핑골프") == "PING" and d.brand_spelling("YONEX") == "Yonex" and d.brand_spelling("Acme") == "Acme"


# ---- a title's length (2026-11-10: a 137-character title on the store; Google Merchant takes 150) ----------------

LONG = "Callaway REVA 2027 Women's Complete Golf Club Set 10 Pieces " + "Graphite Lightweight " * 4          # 144


def _titled(text):
    return lambda rows: [{**r, "en": text} if r["_kind"] == "title" else r for r in rows]


def test_a_long_title_is_sent_back_and_the_short_one_kept(tmp_path):
    short = "Callaway REVA 2027 Women's Complete Set 10 Pieces"
    model = FakeModel(lambda items: answer(items, _titled(LONG)), lambda items: answer(items, _titled(short)))
    out = T.translate_product(small(), dicts(tmp_path), {}, TENANT, model, "t")
    assert out.calls == 2 and out.record["status"] == "translated"
    assert out.record["en"][text_id("title", small()["product"]["title_ko"])] == short
    fix = model.calls[1][2]["content"]
    assert f"too long: {len(LONG.strip())} characters, at most 100" in fix and '"usable"' not in fix


def test_a_title_that_never_gets_short_does_not_hold_the_product(tmp_path):
    shorter = LONG[:120].strip()
    lost = "Callaway REVA Women's Set"                               # short, but 2027 and 10 are gone: not usable
    model = FakeModel(lambda items: answer(items, _titled(LONG)), lambda items: answer(items, _titled(shorter)),
                      lambda items: answer(items, _titled(lost)))
    out = T.translate_product(small(), dicts(tmp_path), {}, TENANT, model, "t")
    assert out.calls == T.FIX_ROUNDS + 1 and out.record["status"] == "translated" and not out.record["problems"]
    assert out.record["en"][text_id("title", small()["product"]["title_ko"])] == shorter     # the shortest good one


def test_only_a_title_has_the_asking_length():
    item = {"id": "t", "kind": "title", "source": "캘러웨이 풀세트"}
    accepted, failed = T.verify([item], json.dumps({"items": [{"id": "t", "en": "A" * 100}]}))
    assert accepted == {"t": "A" * 100} and not failed
    accepted, failed = T.verify([item], json.dumps({"items": [{"id": "t", "en": "A " * 60}]}))
    assert not accepted and failed[0]["usable"] == ("A " * 60).strip() and "at most 100" in failed[0]["problems"][0]
    review = {"id": "r", "kind": "review", "source": "좋아요"}
    assert T.verify([review], json.dumps({"items": [{"id": "r", "en": "Good. " * 60}]}))[1] == []


def test_a_long_title_with_another_problem_is_not_usable(tmp_path):
    lost = LONG.replace("2027 ", "")                               # long AND the year is gone: held as before
    out = T.translate_product(small(), dicts(tmp_path), {}, TENANT, FakeModel(lambda items: answer(items, _titled(lost))), "t")
    assert out.record["status"] == "untranslated"
    assert any("numbers changed: missing 2027" in x for p in out.record["problems"] for x in p["problems"])
    item = {"id": "t", "kind": "title", "source": small()["product"]["title_ko"]}
    failed = T.verify([item], json.dumps({"items": [{"id": "t", "en": lost}]}))[1][0]
    assert "usable" not in failed and not any("at most 100" in x for x in failed["problems"])


def test_the_shortest_usable_title_is_kept_not_the_last(tmp_path):
    model = FakeModel(lambda items: answer(items, _titled(LONG[:120].strip())), lambda items: answer(items, _titled(LONG)))
    out = T.translate_product(small(), dicts(tmp_path), {}, TENANT, model, "t")
    assert out.record["en"][text_id("title", small()["product"]["title_ko"])] == LONG[:120].strip()


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_a_refused_or_cut_shortening_round_keeps_the_long_title(tmp_path, stop):
    class Stops(FakeModel):
        def send(self, system, messages):
            reply = super().send(system, messages)
            return reply if len(self.calls) == 1 else T.Reply(reply.content, reply.text, stop, reply.usage)
    p = small(options=[{"name_ko": "색상", "values_ko": ["레드"]}])
    d = dicts(tmp_path)
    out = T.translate_product(p, d, {}, TENANT, T.Chain([Stops(lambda items: answer(items, _titled(LONG))), FakeModel(name="b")]), "t")
    assert out.record["status"] == "translated" and out.calls == 2 and out.record["provider"] == "fake"   # not handed to b
    assert out.record["en"][text_id("title", p["product"]["title_ko"])] == LONG.strip() and d.scope("50002788").added["option_value"]


def test_a_provider_down_in_a_shortening_round_keeps_the_batch(tmp_path):
    class Down(FakeModel):
        def send(self, system, messages):
            if self.calls:
                raise T.ProviderDown("overloaded")
            return super().send(system, messages)
    p = small(options=[{"name_ko": "색상", "values_ko": ["레드"]}])
    d = dicts(tmp_path)
    out = T.translate_product(p, d, {}, TENANT, Down(lambda items: answer(items, _titled(LONG))), "t")
    assert out.record["status"] == "translated" and out.calls == 1 and d.scope("50002788").added["option_value"]
    # down in a round that also fixes something else: the conversation fails as before
    def korean(rows):
        return [{**r, "en": "레드"} if r["_kind"] == "option_value" else {**r, "en": LONG} if r["_kind"] == "title" else r
                for r in rows]
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, Down(lambda items: answer(items, korean)), "t")
    assert out.record["status"] == "pending"


# ---- the real titles of the store (fixtures/titles/golf_50002788.jsonl, see test_publish.py) ----------------------

def _real_titles():
    with open(os.path.join(FX, "titles", "golf_50002788.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_no_real_title_of_the_store_is_over_the_asking_length():
    rows = _real_titles()
    assert len(rows) == 105 and max(len(r["en"]) for r in rows) <= T.ASK_SHORTER["title"]
    assert all(not has_hangul(r["en"]) for r in rows)


@pytest.mark.parametrize("product", ["8514409092", "6655509590"])          # GV Tour (137), Mutsumi Honma (116)
def test_the_real_long_titles_go_back_and_the_real_short_ones_are_kept(tmp_path, product):
    row = next(r for r in _real_titles() if r["id"] == product)
    p = small(title=row["title_ko"], brand=row["brand_ko"])
    item = {"id": "1", "kind": "title", "source": T.sanitize("title", row["title_ko"], TENANT, "50002788")}
    failed = T.verify([item], json.dumps({"items": [{"id": "1", "en": row["en_long"]}]}))[1][0]
    assert failed["usable"] == row["en_long"]                               # long is its only problem
    assert failed["problems"] == [f"too long: {len(row['en_long'])} characters, at most 100"]
    model = FakeModel(lambda items: answer(items, _titled(row["en_long"])), lambda items: answer(items, _titled(row["en"])))
    out = T.translate_product(p, dicts(tmp_path), {}, TENANT, model, "t")
    assert out.record["status"] == "translated" and out.calls == 2
    assert out.record["en"][text_id("title", row["title_ko"])] == row["en"] and len(row["en"]) <= 100
    stuck = FakeModel(lambda items: answer(items, _titled(row["en_long"])))  # the model never shortens it
    out = T.translate_product(p, dicts(tmp_path / "2"), {}, TENANT, stuck, "t")
    assert out.record["status"] == "translated" and out.record["en"][text_id("title", row["title_ko"])] == row["en_long"]


def test_a_category_reads_and_learns_only_its_own_entries(tmp_path):
    """2026-11-11: 50002787's "구성" -> "Contents" changed four products of 50002788, and its "호수" -> "Club Number"
    would have read wrong anywhere else. A brand stays the shop's."""
    d = dicts(tmp_path, option_name={"구성": "Set Configuration"}, brand={"핑": "PING"})
    assert d.get("option_name", "구성", "50002788") == "Set Configuration"
    assert d.get("option_name", "구성", "50002787") is None                  # a new category starts empty
    d.add("option_name", "구성", "Contents", "50002787")
    d.add("option_name", "호수", "Size", "50002787")
    d.add("brand", "스컬독", "Skulldog")
    d.save()
    again = D.Dictionaries(str(tmp_path / "live"), str(tmp_path / "backup"))
    assert again.get("option_name", "구성", "50002788") == "Set Configuration"
    assert again.get("option_name", "구성", "50002787") == "Contents" and again.get("brand", "스컬독") == "Skulldog"
    assert again.get("option_name", "호수", "50002788") is None
    rows = {r["kind"]: r for r in D.status(str(tmp_path / "live"), str(tmp_path / "backup"))}
    assert rows["50002787/option_name"]["new"] == {"구성": "Contents", "호수": "Size"}


def _rows(path, *rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return str(path)


def test_an_old_title_headed_by_the_shops_name_counts_as_no_brand(tmp_path):
    """C06 (2026-11-17, the wedge-set review): 25 titles the model wrote before rows kept their brand start with
    "Fairward Golf" (translated as 노브랜드) while their products have a brand now (PGM, 69 Golf, Vice Golf ...)."""
    p = small(brand="PGM")
    title = next(t["id"] for t in p["texts"] if t["kind"] == "title")
    row = {"key": p["key"], "id": title, "kind": "title", "en": "Fairward Golf Men's Complete Golf Club Set",
           "by": "claude-sonnet-5-5"}
    brands = T._load_brands(_rows(tmp_path / "a.jsonl", row), TENANT)
    assert brands == {(p["key"], title): "노브랜드"}
    store = {(p["key"], title): row["en"]}
    en, _, pending = T.plan(p, dicts(tmp_path), store, TENANT, brands)
    assert en[title] == row["en"] and [i["id"] for i in pending] == [title]
    assert pending[0]["context"] == "the brand is now PGM, not 노브랜드"


def test_a_shops_name_title_stays_when_written_by_hand_or_under_no_brand(tmp_path):
    p = small(brand="PGM")
    title = next(t["id"] for t in p["texts"] if t["kind"] == "title")
    model = {"key": p["key"], "id": title, "kind": "title", "en": "Fairward Golf Set", "by": "claude-sonnet-5-5"}
    hand = {**model, "by": "review-2026-11-15"}
    assert T._load_brands(_rows(tmp_path / "a.jsonl", hand), TENANT) == {}                      # a hand correction
    assert T._load_brands(_rows(tmp_path / "b.jsonl", {**model, "en": "PGM Set"}), TENANT) == {}  # not the shop's
    assert T._load_brands(_rows(tmp_path / "c.jsonl", model)) == {}                             # no tenant given
    assert T._load_brands(_rows(tmp_path / "d.jsonl", model, hand), TENANT) == {}               # the last row wins
    nobrand = small(brand="노브랜드")
    t2 = next(t["id"] for t in nobrand["texts"] if t["kind"] == "title")
    store = {(nobrand["key"], t2): "Fairward Golf Set"}
    assert not T.plan(nobrand, dicts(tmp_path), store, TENANT, {(nobrand["key"], t2): "노브랜드"})[2]   # still none


def test_a_title_waits_for_its_brands_english(tmp_path):
    """13625754692 (2026-11-17): the brand 디맥스프로 has no English yet; its title is not asked again before it."""
    p = small(brand="디맥스프로")
    title = next(t["id"] for t in p["texts"] if t["kind"] == "title")
    store = {(p["key"], title): "Fairward Golf Beginner Men's Complete Golf Club Set"}
    brands = {(p["key"], title): "노브랜드"}
    _, _, pending = T.plan(p, dicts(tmp_path), store, TENANT, brands)
    assert [i["kind"] for i in pending] == ["brand"]                                    # the brand alone is asked
    _, _, pending = T.plan(p, dicts(tmp_path, brand={"디맥스프로": "Dmaxpro"}), store, TENANT, brands)
    assert [i["id"] for i in pending] == [title]                                        # then the title
    latin = small(brand="PGM")                                                          # a Latin brand: known
    t2 = next(t["id"] for t in latin["texts"] if t["kind"] == "title")
    assert T.plan(latin, dicts(tmp_path), {(latin["key"], t2): "Fairward Golf Set"}, TENANT,
                  {(latin["key"], t2): "노브랜드"})[2]


def test_one_brand_spelling_whatever_its_dots_and_spaces(tmp_path):
    """12552413383 (2026-11-12): "U.S.KIDSGOLF" is the dictionary's U.S. Kids Golf."""
    d = dicts(tmp_path, brand={"US키즈골프": "U.S. Kids Golf"})
    assert d.brand_spelling("U.S.KIDSGOLF") == "U.S. Kids Golf" == d.brand_spelling("us kids golf")
    assert d.brand_spelling("Inparo") == "Inparo"


def test_a_latin_brand_takes_the_dictionarys_spelling(tmp_path):
    """5489884876 (2026-11-24): specs:브랜드 "MASTER BEAR" is the dictionary's 마스터베어 Master Bear, not a second
    vendor in capitals; a Latin brand the dictionary does not know stays as written."""
    d = dicts(tmp_path, brand={"마스터베어": "Master Bear"})
    for written, english in (("MASTER BEAR", "Master Bear"), ("masterbear", "Master Bear"), ("ACME", "ACME")):
        p = small(brand=written)
        brand = next(t["id"] for t in p["texts"] if t["kind"] == "brand")
        en, by, _ = T.plan(p, d, {}, TENANT)
        assert (en[brand], by[brand]) == (english, "rule")
        assert T._brand_en(p, d, TENANT) == english


def test_a_title_translated_under_another_brand_is_asked_again(tmp_path):
    """2026-11-15: three published wedge sets kept the old brand at the head of their titles after the brand was fixed
    (Generic -> 버뮤다, 이디스 -> Majek, PRECISE -> XINGGM): the title is asked again, the old English kept meanwhile; a
    hand correction (no brand_ko on its row) is never asked again."""
    p = small(brand="버뮤다")
    title = next(t["id"] for t in p["texts"] if t["kind"] == "title")
    d = dicts(tmp_path, brand={"버뮤다": "Bermuda", "캘러웨이": "Callaway"})
    store = {(p["key"], title): "Generic Bermuda Wedge Set"}
    en, by, pending = T.plan(p, d, store, TENANT, {(p["key"], title): "Generic"})
    assert en[title] == "Generic Bermuda Wedge Set" and [i["id"] for i in pending] == [title]
    assert "now 버뮤다" in pending[0]["context"]
    assert not T.plan(p, d, store, TENANT, {(p["key"], title): "버뮤다"})[2]               # the same brand
    assert not T.plan(p, d, store, TENANT, {})[2]                                       # no brand known: kept
    off = T.translate_product(p, d, dict(store), TENANT, None, "now", {(p["key"], title): "Generic"})
    assert off.record["en"][title] == "Generic Bermuda Wedge Set"                       # offline: the old English
    brands = {(p["key"], title): "Generic"}
    out = T.translate_product(p, d, dict(store), TENANT, FakeModel(), "now", brands)
    row = next(r for r in out.new_texts if r["id"] == title)
    assert row["brand_ko"] == "버뮤다" and brands[(p["key"], title)] == "버뮤다"
    path = tmp_path / "texts.jsonl"
    path.write_text(json.dumps({**row}) + "\n" + json.dumps({"key": p["key"], "id": title, "kind": "title",
                                                             "en": "Bermuda Wedge Set", "by": "review"}) + "\n")
    assert T._load_brands(str(path)) == {}                                              # the hand row wins


def test_an_old_title_led_by_another_brand_is_asked_again(tmp_path):
    """2026-11-19, the two-brand scan: titles the model wrote before 2026-11-15 carry no brand_ko, so a brand change
    never asked them again. Real products: 13510579139 kept "Pongdang Swim Kids' …" (the store showed "Inparo
    Pongdang Swim …"), 13848307900 "PING Women's Junior …" (핑크 is pink). A title led by a dictionary brand other than
    the vendor is asked again, its English kept until an answer; one led by the vendor or a line of it (Maruman
    Majesty), a hand row, or a row with its brand_ko is not."""
    d = D.Dictionaries(str(tmp_path / "live"))                      # seeded from the backups in git
    for name, old in (("13510579139", "Pongdang Swim Kids' Junior Golf Club Putter and Iron"),
                      ("13848307900", "PING Women's Junior Golf Club Set, #7 Iron, Graphite Shaft")):
        p = fixture(name)
        title = next(t["id"] for t in p["texts"] if t["kind"] == "title")
        store = {(p["key"], title): old}
        en, _, pending = T.plan(p, d, store, TENANT)
        item = next(i for i in pending if i["id"] == title)
        assert en[title] == old and old.split(" Kids")[0].split(" Women")[0] in item["context"]
        assert not [i for i in T.plan(p, d, store, TENANT, fixed={(p["key"], title)})[2] if i["id"] == title]
        led = {(p["key"], title): f"{TENANT} Kids' Junior Golf Club"}                # led by the vendor
        assert not [i for i in T.plan(p, d, led, TENANT)[2] if i["id"] == title]
        off = T.translate_product(p, d, dict(store), TENANT, None, "now")
        assert off.record["en"][title] == old                                       # offline: kept
    assert T._stale_lead("Maruman Majesty Prestigio 12", "Maruman", d) is None
    assert T._stale_lead("Majesty Maruman 2W Women's Set", "Majesty", d) is None
    assert T._stale_lead("Majesty Prestigio 12", "Maruman", d) == "Majesty"
    assert T._stale_lead("PINGPONG Set", "Inparo", d) is None                        # a brand ends at a word


def test_reask_asks_a_kept_title_again_with_todays_notes(tmp_path):
    """--reask (2026-11-17, W10): 12628336532's 'PowerBilt X-Grind 5-Piece …' was asked before title_lofts_not_sold
    existed; asked again it gets the note's context, the old English kept until a checked answer comes."""
    note = {"code": "title_lofts_not_sold", "detail": "48 52 56 60 64 (sold: 48/52/56, 52/56/60, 56/60/64)"}
    p = small(title="파워빌트 X-Grind 웨지세트 48도 52도 56도 60도 64도", brand="PGM", notes=[note])
    title = next(t["id"] for t in p["texts"] if t["kind"] == "title")
    store = {(p["key"], title): "PowerBilt X-Grind 5-Piece Wedge Set 48° 52° 56° 60° 64°"}
    assert not [i for i in T.plan(p, dicts(tmp_path), store, TENANT)[2] if i["id"] == title]    # kept as before
    en, _, pending = T.plan(p, dicts(tmp_path), store, TENANT, None, True)
    item = next(i for i in pending if i["id"] == title)
    assert en[title] == store[(p["key"], title)] and "not one set sold" in item["context"]
    assert not [i for i in T.plan(p, dicts(tmp_path), store, TENANT, None, True, {(p["key"], title)})[2]
                if i["id"] == title]                                                        # a hand correction


def test_reask_keeps_a_placeholder_names_english_until_an_answer(tmp_path):
    o = {"name_ko": "Color", "values_ko": ["52 56 60 Degree Set Tarnish", "56 60 Degree Tarnish"]}
    p = small(options=[o], notes=[{"code": "option_name_placeholder", "detail": "Color"}])
    name = next(t["id"] for t in p["texts"] if t["kind"] == "option_name")
    store = {(p["key"], name): "Color"}
    en, _, pending = T.plan(p, dicts(tmp_path), store, TENANT, None, True)
    assert en[name] == "Color" and [i for i in pending if i["id"] == name][0]["placeholder"]


def test_reask_needs_named_products(tmp_path):
    with pytest.raises(T.TranslateError):
        T.run("fairwardgolf", None, str(tmp_path), reask=True)


SET_SINGLE = "only one club is sold, the buyer picks its type: do not call it a set; name it as a single junior golf club"


def test_reask_context_reaches_the_models_title_item(tmp_path):
    """--reask --context (2026-11-19, sweep's title.set_single: 13693475187's title promised a set of driver, irons
    and putter while the buyer picks one club): the text joins the re-asked title's context, after any note's; the
    model's request carries it; a title not re-asked, an option name, a hand row and a run without --reask never get it."""
    note = {"code": "title_word_unproven", "detail": "단조"}
    p = small(title="키즈 주니어 골프채 세트 드라이버 아이언 퍼터 단조", notes=[note])
    title = next(t["id"] for t in p["texts"] if t["kind"] == "title")
    old = "Kids' Junior Golf Club Set with Driver, Iron and Putter"
    store = {(p["key"], title): old}
    en, _, pending = T.plan(p, dicts(tmp_path), store, TENANT, None, True, (), SET_SINGLE)
    item = next(i for i in pending if i["id"] == title)
    assert en[title] == old and item["context"].endswith("; " + SET_SINGLE) and "(forged)" in item["context"]
    assert not [i for i in T.plan(p, dicts(tmp_path), store, TENANT, None, False, (), SET_SINGLE)[2]
                if i["id"] == title]                                             # not re-asked: kept, no context
    assert not [i for i in T.plan(p, dicts(tmp_path), store, TENANT, None, True, {(p["key"], title)}, SET_SINGLE)[2]
                if i["id"] == title]                                             # a hand row: never asked
    plain = small(title="키즈 주니어 골프채 세트 드라이버 아이언 퍼터")             # no note: the context is the text alone
    tid = next(t["id"] for t in plain["texts"] if t["kind"] == "title")
    _, _, pending = T.plan(plain, dicts(tmp_path), {(plain["key"], tid): old}, TENANT, None, True, (), SET_SINGLE)
    assert next(i for i in pending if i["id"] == tid)["context"] == SET_SINGLE
    model = FakeModel()
    out = T.translate_product(plain, dicts(tmp_path), {(plain["key"], tid): old}, TENANT, model, "t", None, True,
                              (), SET_SINGLE)
    sent = json.loads(model.calls[0][0]["content"])["items"]
    assert next(i for i in sent if i["kind"] == "title")["context"] == SET_SINGLE        # the batch's short ids
    assert out.record["en"][tid] != old and out.record["status"] == "translated"
    off = T.translate_product(plain, dicts(tmp_path), {(plain["key"], tid): old}, TENANT, None, "t", None, True,
                              (), SET_SINGLE)
    assert off.record["en"][tid] == old                                          # offline: nothing asked, kept
    # a placeholder option name asked again: its own "values: ..." context, never the title's text
    o = {"name_ko": "Color", "values_ko": ["Iron", "Putter", "Driver"]}
    named = small(options=[o], title="키즈 주니어 골프채 세트 드라이버 아이언 퍼터",
                  notes=[{"code": "option_name_placeholder", "detail": "Color"}])
    nid = next(t["id"] for t in named["texts"] if t["kind"] == "option_name")
    _, _, pending = T.plan(named, dicts(tmp_path), {(named["key"], nid): "Color"}, TENANT, None, True, (), SET_SINGLE)
    ctx = next(i for i in pending if i["id"] == nid)["context"]
    assert ctx.startswith("values: ") and SET_SINGLE not in ctx


def test_reask_context_only_for_the_products_named(tmp_path):
    """run(only=[A], reask, context): A's title goes to the model with the context; B, not named, is resolved from
    what is kept: its stored English, nothing sent for it."""
    a = small(title="키즈 주니어 골프채 세트 드라이버 아이언 퍼터")
    b = {**small(title="주니어 골프채 세트 아이언 퍼터"), "key": "fairwardgolf:naver:2:2"}
    shop = tmp_path / "shops" / "fairwardgolf"
    (shop / "prepared").mkdir(parents=True)
    (shop / "translation").mkdir()
    (shop / "prepared" / "products.jsonl").write_text(
        "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in (a, b)), encoding="utf-8")
    title = {p["key"]: next(t["id"] for t in p["texts"] if t["kind"] == "title") for p in (a, b)}
    old = {a["key"]: "Kids' Junior Golf Club Set", b["key"]: "Junior Golf Club Set with Iron and Putter"}
    (shop / "translation" / "texts.jsonl").write_text("".join(
        json.dumps({"key": k, "id": title[k], "kind": "title", "ko": "x", "en": old[k], "by": "fake"},
                   ensure_ascii=False) + "\n" for k in old), encoding="utf-8")
    model = FakeModel()
    got = T.run("fairwardgolf", model, str(tmp_path / "shops"), dicts=dicts(tmp_path), only=[a["key"]],
                reask=True, context="  " + SET_SINGLE + " ")
    sent = [i for c in model.calls for i in json.loads(c[0]["content"])["items"]]
    assert [i["context"] for i in sent if i["kind"] == "title"] == [SET_SINGLE]   # A's title only, the text stripped
    rec = {r["key"]: r for r in got["records"]}
    assert rec[b["key"]]["model_calls"] == 0 and rec[b["key"]]["en"][title[b["key"]]] == old[b["key"]]
    assert rec[a["key"]]["en"][title[a["key"]]] != old[a["key"]]


def test_context_needs_reask(tmp_path, capsys):
    with pytest.raises(T.TranslateError):
        T.run("fairwardgolf", None, str(tmp_path), only=["fairwardgolf:naver:1:1"], context=SET_SINGLE)
    with pytest.raises(T.TranslateError):                                       # with --reask, but blank
        T.run("fairwardgolf", None, str(tmp_path), only=["fairwardgolf:naver:1:1"], reask=True, context="  ")
    with pytest.raises(SystemExit) as e:
        T.main(["fairwardgolf", "--offline", "--only", "fairwardgolf:naver:1:1", "--context", SET_SINGLE,
                "--shops-root", str(tmp_path)])
    assert e.value.code == 2 and "--context goes with --reask" in capsys.readouterr().err


def test_load_fixed_follows_the_last_row(tmp_path):
    a = {"key": "k", "id": "t", "kind": "title", "en": "A", "by": "review-2026-11-17"}
    assert T._load_fixed(_rows(tmp_path / "a.jsonl", a)) == {("k", "t")}
    assert T._load_fixed(_rows(tmp_path / "b.jsonl", a, {**a, "by": "claude-sonnet-5-5"})) == set()


def test_a_month_after_a_price_and_glued_months():
    # the review of the second round, 2026-11-28
    assert T.review_months("그린피 100, 5월 라운딩") == "그린피 100, May 라운딩"
    assert T.review_months("11월12월 라운딩") == "November December 라운딩"
    assert T.review_months("2022.3-5월") == "2022.3-5월"


def test_a_multi_packs_title_states_the_count(tmp_path):
    """Heal Creek 11146858238 "[1+1] 힐크릭 골프 항공커버 트래블커버 레터링디자인" (2026-11-28, the owner: sold as
    listed): the title item says the pack, and verify wants "2-Pack", never one cover's title or a Buy 1 Get 1 (the
    junior 13375788729 went out as "... (Buy 1 Get 1)")."""
    p = fixture("11146858238")
    assert p["product"]["pack"] == {"count": 2, "from": "title 1+1"}
    _, _, pending = T.plan(p, dicts(tmp_path), {}, TENANT)
    title = next(i for i in pending if i["kind"] == "title")
    assert "say '2-Pack' once" in title["context"] and title["pack"] == "2-Pack"

    def problems(en):
        return (T.verify([title], json.dumps({"items": [{"id": title["id"], "en": en}]}))[1] or [{}])[0].get("problems")
    assert problems("Heal Creek Lettering Golf Travel Cover 2-Pack") is None
    assert problems("Heal Creek Lettering Golf Travel Cover") == ["the pack count: write '2-Pack' once"]
    assert problems("Heal Creek Lettering Golf Travel Cover 2-Pack (Buy 1 Get 1)") == [
        "a pack is no Buy 1 Get 1: write '2-Pack', never 1+1 / Buy 1 Get 1 / BOGO"]
    junior = {"id": "j", "kind": "title", "source": "주니어골프 9 12세 주니어골프채 아이언 퍼터 드라이버 (1+1)"}
    T.pack_title(junior, {"count": 2, "from": "title 1+1"})
    assert T.verify([junior], json.dumps({"items": [{"id": "j", "en": "Junior Golf Clubs Ages 9-12 Iron Putter Driver "
                                                                      "2-Pack"}]}))[1] == []    # 1+1's digits free
    assert T.pack_word({"count": 2, "from": "title 2켤레"}) == "2 Pairs"


@pytest.mark.parametrize("ko, gift, en", [
    # 11342547681 stayed untranslated: "numbers changed: missing 12" over the answer that obeyed the brief
    ("(도착보장)[25년신상]보이스캐디 EL2 초미니 레이저 거리측정기+파우치+볼빅골프공 12구", "볼빅골프공 12구",
     "Voice Caddie EL2 Mini Laser Rangefinder"),
    # 12088749121 went out "... Black with 12 3-Piece Golf Balls SF": the spaced "+" and the seller's code SF go too
    ("브이씨 보이스캐디 SL mini 골프거리측정기 블랙 2026년형+ 전용파우치 +3피스 12구골프공 SF", "3피스 12구골프공 SF",
     "Voice Caddie SL mini Golf Rangefinder"),
    # 13278770181 (held battery_unknown) would fail on 1, 3 and VIK3
    ("보이스캐디 SL MINI 오토핀 레이저 골프거리측정기 (전용 파우치 포함)+볼빅 VIK3 골프공 1더즌", "볼빅 VIK3 골프공 1더즌",
     "Voice Caddie SL MINI Auto Pin Laser Golf Rangefinder"),
])
def test_a_rangefinders_gift_after_plus_leaves_the_title(ko, gift, en):
    """The pilot of 30 of 50002814 (2026-11-30): the brief leaves a gift after "+" out of the title; the gift goes
    whole from the number and code checks (title_gift), the device and its pouch stay checked."""
    item = {"id": "t", "kind": "title", "source": sanitize("title", ko, TENANT, "50002814")}
    T.title_year(item)
    T.title_gift(item, "50002814")
    assert gift in item["drop"] and f"{gift} is a free gift beside the device" in item["context"]
    assert T.verify([item], json.dumps({"items": [{"id": "t", "en": en}]}))[1] == []
    lost = T.verify([item], json.dumps({"items": [{"id": "t", "en": "Voice Caddie Golf Rangefinder"}]}))[1]
    assert lost and "codes lost" in " ".join(lost[0]["problems"])           # the model code still must survive


def test_matches_in_a_title_leave_its_check():
    """2026-12-07, the Christmas pilot of 30: 7738693152 stayed untranslated ("numbers changed: missing 180") over the
    answer that left the matches out, as the brief says; the candles' own numbers stay checked."""
    item = {"id": "t", "kind": "title", "source": "PRESH 소이캔들 X-MAS 캔들매치세트 (향초 60g 2개+성냥 180개비)"}
    T.title_fire_starters(item)
    assert item["drop"] == ["성냥 180개비"] and "180" in item["free_numbers"] and "leave them out" in item["context"]
    assert T.verify([item], json.dumps({"items": [{"id": "t", "en": "PRESH Christmas Soy Candle Set, 2 x 60g"}]}))[1] == []
    lost = T.verify([item], json.dumps({"items": [{"id": "t", "en": "PRESH Christmas Soy Candle Set"}]}))[1]
    assert lost and "missing 2, 60" in " ".join(lost[0]["problems"])
    plain = {"id": "p", "kind": "title", "source": "크리스마스 캔들 2개 세트 + 우드심지"}
    T.title_fire_starters(plain)
    assert "drop" not in plain


def test_a_gift_only_in_the_rangefinders_and_never_a_pack_or_the_device():
    plus = {"id": "c", "kind": "title", "source": "보이스캐디 레이저핏2 골프거리측정기 + 컬러키트"}    # 12895318812
    T.title_gift(plus, "50002814")
    assert plus["drop"] == ["컬러키트"]
    device = {"id": "d", "kind": "title", "source": "부쉬넬 A1 거리측정기+골프공 3구+레이저 거리측정기 케이스"}
    T.title_gift(device, "50002814")
    assert device["drop"] == ["골프공 3구"]                     # a segment with a device word stays checked
    pack = {"id": "p", "kind": "title", "source": "볼빅 골프공 거리측정기 1+1"}
    T.title_gift(pack, "50002814")
    assert "drop" not in pack                                   # "1+1" is a pack, never split
    bag = {"id": "b", "kind": "title", "source": "타이틀리스트 스탠드백+보스턴백 세트"}
    T.title_gift(bag, "50002791")                               # a stand bag's set: not a gift (no device words)
    assert "drop" not in bag and "context" not in bag


# ---- the review of the 92 published rangefinders (50002814, 2026-11-30) -------------------------------------------

def _title_item(pending):
    return next(i for i in pending if i["kind"] == "title")


@pytest.mark.parametrize("name, en, out", [
    # 7214192075 (Nohawk) went out with the real brand Voice Caddie as its model
    ("7214192075", "Nohawk Voice Caddie Golf Rangefinder 800m with LCD Touchscreen",
     "Nohawk Golf Rangefinder 800m with LCD Touchscreen"),
    # 10296004705 (핀더뷰) went out "... with Voice": 캐디 and 보이스 are search words
    ("10296004705", "Finder View Mini Golf Rangefinder with Voice", "Finder View Mini Golf Rangefinder"),
])
def test_another_brands_search_words_leave_the_rangefinders_title(tmp_path, name, en, out):
    p = fixture(name)
    item = _title_item(T.plan(p, D.Dictionaries(str(tmp_path / "live")), {}, TENANT)[2])
    assert "search words for the Voice Caddie brand" in item["context"]
    got, failed = T.verify([item], json.dumps({"items": [{"id": item["id"], "en": en}]}))
    assert failed == [] and got[item["id"]] == out


def test_voice_caddies_own_title_and_a_bare_caddie_keep_their_words():
    # Voice Caddie's own title (10824468028's brand word, 13869072690's brand_ko) keeps the brand
    for ko, brand in (("보이스캐디 레이저핏 2  동반자측정가능", "보이스캐디"),
                      ("[보상판매] 보이스캐디 LASERPRO (레이저프로) 손떨림캔슬링 레이저 골프거리측정기", "보이스캐디")):
        item = {"id": "t", "kind": "title", "source": ko}
        T.title_other_brand(item, "50002814", brand)
        assert "strip" not in item and "context" not in item
    # a 캐디 without 보이스 (11946231197 Dormie) is not asked; another category is never
    dormie = {"id": "t", "kind": "title", "source": "Dormie T200 삼각측정 미니 골프 거리측정기 레이져 경량 캐디 필드용품"}
    T.title_other_brand(dormie, "50002814", "도미")
    assert "strip" not in dormie
    other = {"id": "t", "kind": "title", "source": "보이스 골프백"}
    T.title_other_brand(other, "50002791", "")
    assert "strip" not in other


def test_a_pack_of_two_models_names_both(tmp_path):
    # 12057643689 "캐디톡 미니온 미니온플러스 거리측정기 듀오팩 1+1세트" went out as two Minion Plus
    p = fixture("12057643689")
    item = _title_item(T.plan(p, D.Dictionaries(str(tmp_path / "live")), {}, TENANT)[2])
    assert item["models"] == ["미니온", "미니온플러스"] and "one 미니온 and one 미니온플러스" in item["context"]
    _, failed = T.verify([item], json.dumps({"items": [{"id": item["id"],
                                                        "en": "CaddyTalk Minion Plus Golf Rangefinder 2-Pack"}]}))
    assert "two models in the pack" in " ".join(failed[0]["problems"])
    got, failed = T.verify([item], json.dumps({"items": [{"id": item["id"], "en": "CaddyTalk Minion + Minion Plus Golf "
                                                                                  "Rangefinder 2-Pack"}]}))
    assert failed == []
    # a pack without such a pair is as before (13094821390's title is no pack; a pair outside a pack is not asked)
    pack = {"id": "p", "kind": "title", "source": "볼빅 골프공 거리측정기 1+1"}
    T.pack_models(pack, {"count": 2, "from": "title 1+1"})
    assert "models" not in pack


@pytest.mark.parametrize("key, ko, en, out", [
    # 셀포유골프 (channel 500042006): 10824468028 went out "Voice Caddie 2 SF Golf Rangefinder ..."
    ("fairwardgolf:naver:500042006:10824468028", "보이스캐디 레이저핏 2  동반자측정가능   SF",
     "Voice Caddie Laser Fit 2 SF Golf Rangefinder", "Voice Caddie Laser Fit 2 Golf Rangefinder"),
    # 12459501112 "Bushnell A1 Slope Golf Rangefinder SF"
    ("fairwardgolf:naver:500042006:12459501112", "[카네]  부쉬넬 A1  슬로프 거리측정 부쉬넬 케이스 SF",
     "Bushnell A1 Slope Golf Rangefinder SF", "Bushnell A1 Slope Golf Rangefinder"),
    # 10120308328 ends "sf"
    ("fairwardgolf:naver:500042006:10120308328", "보이스캐디 레이저핏 거리측정기 볼투핀 삼각측정 동반자측정가능  sf",
     "Voice Caddie Laser Fit Golf Rangefinder with Ball-to-Pin", "Voice Caddie Laser Fit Golf Rangefinder with Ball-to-Pin"),
])
def test_the_stores_tag_leaves_the_title(key, ko, en, out):
    item = {"id": "t", "kind": "title", "source": sanitize("title", ko, TENANT, "50002814")}
    T.title_store_tag(item, key)
    assert not re.search(r"(?i)\bSF\b", item["source"])
    got, failed = T.verify([item], json.dumps({"items": [{"id": "t", "en": en}]}))
    assert failed == [] and got["t"] == out


def test_the_store_tag_before_the_gift_and_only_that_stores():
    # 12088749121: the tag goes first, then the gift after "+" (its 3 and 12 freed, as before)
    item = {"id": "t", "kind": "title", "source": sanitize(
        "title", "브이씨 보이스캐디 SL mini 골프거리측정기 블랙 2026년형+ 전용파우치 +3피스 12구골프공 SF", TENANT, "50002814")}
    T.title_store_tag(item, "fairwardgolf:naver:500042006:12088749121")
    T.title_year(item)
    T.title_gift(item, "50002814")
    assert "3피스 12구골프공" in item["drop"]
    assert T.verify([item], json.dumps({"items": [{"id": "t", "en": "Voice Caddie SL Mini Golf Rangefinder"}]}))[1] == []
    # another store's SF at the end stays (a model's own letters are not this store's tag)
    other = {"id": "t", "kind": "title", "source": "테스트 드라이버 SF"}
    T.title_store_tag(other, "fairwardgolf:naver:100022442:1")
    assert other["source"] == "테스트 드라이버 SF" and "strip" not in other


def test_another_shops_brands_are_its_own_file(tmp_path):
    """2026-12-03: a candle brand never enters the golf dictionary, nor a golf one the candles'."""
    live, backup = str(tmp_path / "live"), str(tmp_path / "backup")
    golf, candles = D.Dictionaries(live, backup, shop="fairwardgolf"), D.Dictionaries(live, backup, shop="chouxcandles")
    golf.add("brand", "핑", "PING")
    candles.add("brand", "티히", "tehe")
    golf.save()
    candles.save()
    assert sorted(os.listdir(live)) == ["brand.chouxcandles.json", "brand.json"]
    assert D.Dictionaries(live, backup).vendors() == ["PING"]
    assert D.Dictionaries(live, backup, shop="chouxcandles").vendors() == ["tehe"]
    assert D.backup(live, backup) == ["brand", "brand.chouxcandles"]


def test_a_shop_may_have_its_own_base_prompt():
    assert "caddie" in T.system_prompt("fairwardgolf", "50002788")
    candles = T.system_prompt("chouxcandles", "50003353")
    assert "golf" not in candles.lower() and "Choux Candles" in candles and "tealight" in candles


@pytest.mark.parametrize("ko,out", [("3호", "No. 3"), ("25도", "25℃"), ("향 20종", "향 20가지"), ("3종 세트", "3 pcs 세트")])
def test_a_candles_numbers_are_no_sizes_lofts_or_pieces(ko, out):
    """50003353, 2026-12-03: a scent's number, a temperature, a choice of scents."""
    assert sanitize("option_value", ko, "Choux Candles", "50003353") == out


# ---- the Home Scents review (chouxcandles, 2026-12-11): the scent count, the units' case -------------------------

AN_J_SCENTS = ["피오니작약", "끌로에", "사려니숲", "아쿠아키스", "우드세이지", "버베나", "레몬라임", "클린코튼", "시나몬"]


def _home_scent(title, options, category="50002682", brand="안제이"):
    p = small(options=[{"name_ko": n, "values_ko": list(v)} for n, v in options], title=title, brand=brand)
    return {**p, "key": "chouxcandles:naver:100242545:1", "source": {"category_id": category}}


def test_a_home_scents_scent_count_is_its_scent_options(tmp_path):
    """AN.J 13719993892 "[4+1] 실버 메탈릭 퍼퓸 사쉐 실내 방향제 8가지 향 ..." sells 9 scents (향기) and went out "AN.J
    Silver Metallic Scented Sachet 5-Pack, 8 Scents" (also 12580517003, 12334073986)."""
    title = "[4+1] 실버 메탈릭 퍼퓸 사쉐 실내 방향제 8가지 향 탈취제 냄새 습기 제거 차량용"
    p = _home_scent(title, [("향기", AN_J_SCENTS)])
    item = _title_item(T.plan(p, dicts(tmp_path), {}, "Choux Candles")[2])
    assert item["scents"] == 9 and "'9 Scents', never another count" in item["context"]
    ask = lambda en: T.verify([item], json.dumps({"items": [{"id": item["id"], "en": en}]}))     # noqa: E731
    _, failed = ask("AN.J Silver Metallic Scented Sachet 5-Pack, 8 Scents")
    assert "the scent count: the Scent option sells 9 scents: write '9 Scents', not 8 Scents" in failed[0]["problems"]
    for en in ("AN.J Silver Metallic Scented Sachet 5-Pack, 9 Scents", "AN.J Silver Metallic Scented Sachet 5-Pack"):
        assert ask(en)[1] == []                       # the title's 8 is freed from the number check
    # a title kept from before is set to the axis's count with no model (translate --offline)
    old = "AN.J Silver Metallic Scented Sachet 5-Pack, 8 Scents"
    out = T.translate_product(p, dicts(tmp_path), {(p["key"], item["id"]): old}, "Choux Candles", None, "t")
    assert out.record["en"][item["id"]] == "AN.J Silver Metallic Scented Sachet 5-Pack, 9 Scents"
    # 13882190135 says 8 over 8 values: unchanged
    eight = _home_scent(title, [("향기", AN_J_SCENTS[:8])])
    out = T.translate_product(eight, dicts(tmp_path), {(eight["key"], item["id"]): old}, "Choux Candles", None, "t")
    assert out.record["en"][item["id"]] == old


@pytest.mark.parametrize("category, options, title_en, out", [
    # one scent sold: no count
    ("50002682", [("향 선택", ["피오니작약"])], "AN.J Scented Sachet, 8 Scents", "AN.J Scented Sachet"),
    # a pick of two scents (향기 선택 1 / 2): not one axis, as kept
    ("50002682", [("향기 선택 1", AN_J_SCENTS), ("향기 선택 2", AN_J_SCENTS)], "AN.J Scented Sachet, 8 Scents",
     "AN.J Scented Sachet, 8 Scents"),
    # no scent axis: as kept
    ("50002682", [("컬러", ["레드", "블루"])], "AN.J Scented Sachet, 8 Scents", "AN.J Scented Sachet, 8 Scents"),
    # the candles' leaf and golf: never
    ("50003353", [("향기", AN_J_SCENTS)], "AN.J Candle, 8 Scents", "AN.J Candle, 8 Scents"),
    ("50002788", [("향기", AN_J_SCENTS)], "AN.J Sachet, 8 Scents", "AN.J Sachet, 8 Scents"),
])
def test_the_scent_count_only_over_one_home_scent_axis(tmp_path, category, options, title_en, out):
    p = _home_scent("[4+1] 레이스 면 사쉐 8가지 향", options, category)
    tid = text_id("title", p["product"]["title_ko"])
    got = T.translate_product(p, dicts(tmp_path), {(p["key"], tid): title_en}, "Choux Candles", None, "t")
    assert got.record["en"][tid] == out


def test_a_home_scents_units_are_lower_case(tmp_path):
    """Aronica 12669131693 went out "Aronica Solid Wardrobe Deodorizer 40G 2-Pack", its option "Scent, 40G 2P Set"."""
    assert T.unit_case("Aronica Solid Wardrobe Deodorizer 40G 2-Pack") == "Aronica Solid Wardrobe Deodorizer 40g 2-Pack"
    assert T.unit_case("Diffuser Refill 100ML, 1.5 KG, 5Mg") == "Diffuser Refill 100ml, 1.5 kg, 5mg"
    for kept in ("Room Spray 1L", "G440 Driver", "40GX3", "Size 40g", "v1.5G"):     # a litre, codes, as written
        assert T.unit_case(kept) == kept
    p = _home_scent("아로니카 고체 옷장 탈취제 40g 2P", [("40g 2P세트", ["라벤더", "코튼"])], brand="아로니카")
    title, name = text_id("title", p["product"]["title_ko"]), text_id("option_name", "40g 2P세트")
    store = {(p["key"], title): "Aronica Solid Wardrobe Deodorizer 40G 2-Pack", (p["key"], name): "Scent, 40G 2P Set"}
    en = T.translate_product(p, dicts(tmp_path), dict(store), "Choux Candles", None, "t").record["en"]
    assert en[title] == "Aronica Solid Wardrobe Deodorizer 40g 2-Pack" and en[name] == "Scent, 40g 2P Set"
    # golf keeps its English as it is ("46G" shafts: 11 live texts)
    golf = {**p, "source": {"category_id": "50002788"}}
    en = T.translate_product(golf, dicts(tmp_path), dict(store), "Choux Candles", None, "t").record["en"]
    assert en[title] == "Aronica Solid Wardrobe Deodorizer 40G 2-Pack" and en[name] == "Scent, 40G 2P Set"
