"""Offline tests for the description images' text for translation (description_image_text.py) and the files and
the flag run_transform writes (image_texts). Rows are OCR rows of live golf sets (2026-11-07), quoted as read.

    .venv/bin/python -m pytest scripts/test_description_image_text.py -q
"""
import json
import os

import description_image_text as T
import keep_run
import run_transform

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def sidecar(*images, conf=0.95):
    return {"images": [{"link": f"https://shop-phinf.pstatic.net/{n}.jpg", "status": "read",
                        "slices": [{"y0": 0, "y1": 100, "rows": [r if isinstance(r, dict) else
                                                                   {"text": r, "conf": conf, "y": 0} for r in rows]}]}
                       for n, rows in enumerate(images)]}


def kinds(b):
    return [(x["kind"], x["text"]) for x in b["blocks"]]


def test_tables_and_text_blocks_with_degrees_fixed():
    """12975257923: the QTS table reads "+1.0°" as "+1.00"; 9775704002: a spec table; prose between."""
    b = T.blocks(sidecar(["포지션 / 로프트각 / 페이스각 / 라이각", "L1 / +0.5 / +1.00 / -2.5°",
                          "조절식 슬리브를 통해 골퍼가 원하는 로프트를 조절", "헤드체적(cm) / 460"]))
    assert kinds(b) == [("text", "포지션 / 로프트각 / 페이스각 / 라이각"), ("table", "L1 | +0.5 | +1.0° | -2.5°"),
                        ("text", "조절식 슬리브를 통해 골퍼가 원하는 로프트를 조절"), ("table", "헤드체적(cm) | 460")]
    assert [x["id"] for x in b["blocks"]] == ["b01", "b02", "b03", "b04"]


def test_noise_rows_are_dropped_with_their_rule():
    prose = [f"{n}번째 기술 설명 문장입니다" for n in range(1, 8)]          # the image is mostly the product's
    b = T.blocks(sidecar(prose + [
        "세계 최초 신소재 VR-티타늄으로 도달한 비거리의 새로운 영역",
        "세계 최초 신소재 VR-티타늄으로 도달한 비거리의 새로운 영역",          # repeat (a slice overlap)
        {"text": "흐릿한 글자 줄입니다", "conf": 0.4, "y": 0},                   # low_confidence
        "B4", "85",                                                             # fragment
        "POWER TRAJECTORY",                                                     # photo_label
        "가격 / ¥69,300(세금 포함)",                                             # price
        "(02-6674-7500)[우편번호:08503]",                                         # contact
        "평일 오후 3시 이전 결제 시 당일 출고가 가능합니다.",                         # shop_policy
        "일산스타필드점 / 시타 / 강동점 / 시타",                                   # store_info
        "Copyright ©더골프샵 All rights reserved.",                              # legal
        "구매 고객 전원 클럽 네임택 증정",                                          # promo
    ]))
    assert kinds(b) == [("text", "\n".join(prose + ["세계 최초 신소재 VR-티타늄으로 도달한 비거리의 새로운 영역"]))]
    assert b["dropped"] == {"contact": 1, "fragment": 2, "legal": 1, "low_confidence": 1, "photo_label": 1,
                            "price": 1, "promo": 1, "repeat": 1, "shop_policy": 1, "store_info": 1}


def test_product_words_that_look_like_policy_stay():
    """"손목 부담", "오염에 강한", "탄도로 15% 향상": the product's copy, not the shop's terms or an address."""
    rows = ["손목에 부담을 줄여주는 경량 샤프트", "오염에 강한 소재", "높은 탄도로 15% 향상된 비거리"]
    assert [t for _, t in kinds(T.blocks(sidecar(rows)))] == ["\n".join(rows)]


def test_cross_sell_to_the_end_of_the_image_and_a_notice_image_whole():
    b = T.blocks(sidecar(["단조 아이언의 부드러운 타구감", "함께 구매하면 좋은 상품", "미즈노 하프백 경량 소재"],
                         ["교환 및 반품이 가능한 경우", "단순변심의 경우 수령 후 7일 이내 접수 시 가능",
                          "반품 배송비는 고객 부담입니다", "골프클럽 비닐 제거 시 처리불가", "AK골프 배송안내"]))
    assert kinds(b) == [("text", "단조 아이언의 부드러운 타구감")]
    assert b["dropped"]["cross_sell"] == 2 and b["dropped"]["shop_notice_image"] >= 1


def test_page_text_rules_also_apply():
    """description_clean.clean on a text block: a greeting line is the seller's, not the product's."""
    b = T.blocks(sidecar(["안녕하세요 골프몰입니다.", "부드러운 타구감의 단조 아이언"]))
    assert kinds(b) == [("text", "부드러운 타구감의 단조 아이언")] and b["dropped"]["greeting"] == 1


def test_shared_store_blocks_stay_and_are_marked():
    """Review 2026-11-07: a store's spec sheet of one model sits in several listings; it is the product's (it was
    dropped as a store banner). It stays, with `shared` = how many of the store's products carry it, and a
    product's sha256 never changes because another product changed."""
    a = T.blocks(sidecar(["헤드체적(cm) / 460", "드라이버 비거리 향상 기술 설명"]))
    b = T.blocks(sidecar(["헤드체적(cm) / 460", "아이언 관용성 향상 기술 설명"]))
    out = T.mark_shared({"k1": ("100", a), "k2": ("100", b), "k3": ("200", a)})
    assert [(x["text"], x["shared"]) for x in out["k1"]["blocks"]] == [("헤드체적(cm) | 460", 2),
                                                                       ("드라이버 비거리 향상 기술 설명", 1)]
    assert out["k3"]["blocks"][0]["shared"] == 1                # another store
    assert T.sha(out["k1"]["blocks"]) == T.sha(a["blocks"]) and len(a["blocks"][0]["key"]) == 16


def test_as_text_header_and_ids():
    bl = [{"id": "b01", "kind": "table", "image": 2, "text": "길이(인치) | 45.5"}]
    t = T.as_text("123", bl, T.sha(bl), T.glossary_for("50002788"))
    assert t.splitlines()[1] == f"# format {T.FORMAT}; sha256 {T.sha(bl)}; 1 blocks"
    assert "do not invent facts" in t and "로프트각 = loft" in t and T.glossary_for("1") == {}
    assert "[b01 table image 2]\n길이(인치) | 45.5" in t


def test_fixture_sidecars_leave_no_phones_prices_or_policy():
    """All 50 fixture products' real OCR: no phone number, KRW / yen price or delivery line in the kept text."""
    folder = os.path.join(FX, "description_images")
    kept = []
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            kept += [x["text"] for x in T.blocks(json.load(f))["blocks"]]
    text = "\n".join(kept)
    assert len(kept) > 300
    for row in text.splitlines():
        assert not T._PRICE.search(row) and not T._POLICY.search(row) and not T._CONTACT.search(row), row


# ---- run_transform: files and the flag -------------------------------------------------------------------------

def test_files_and_one_flag(tmp_path):
    """The translation step reads product.description_images_text.state, never the folder."""
    with open(os.path.join(FX, "collected", "10337644911.json"), encoding="utf-8") as f:
        line = json.load(f)
    src = tmp_path / "full"
    src.mkdir()
    (src / "products.jsonl").write_text(json.dumps(line, ensure_ascii=False) + "\n", encoding="utf-8")
    shops = str(tmp_path / "shops")
    keep_run.keep(str(src), shops)

    def flag():
        return run_transform.run("fairwardgolf", None, shops)["prepared"][0]["product"]["description_images_text"]
    assert flag()["state"] == "not_read"
    side = os.path.join(shops, "fairwardgolf", "description_images")
    os.makedirs(side)
    with open(os.path.join(FX, "description_images", "10337644911.json"), encoding="utf-8") as f:
        sc = json.load(f)
    with open(os.path.join(side, "10337644911.json"), "w", encoding="utf-8") as f:
        json.dump(sc, f, ensure_ascii=False)
    got = flag()
    where = os.path.join(shops, "fairwardgolf", "translation", "10337644911")
    assert got["state"] == "to_translate" and got["ko"] == "translation/10337644911/description_images.ko.json"
    with open(os.path.join(where, "description_images.ko.json"), encoding="utf-8") as f:
        ko = json.load(f)
    assert ko["sha256"] == got["sha256"] and len(ko["blocks"]) == got["blocks"] > 0
    assert open(os.path.join(where, "description_images.ko.txt"), encoding="utf-8").read().startswith("# description")
    with open(os.path.join(where, "description_images.en.json"), "w", encoding="utf-8") as f:
        json.dump({"format": T.TRANSLATION_FORMAT, "source_sha256": got["sha256"], "blocks": []}, f)
    assert flag()["state"] == "translated"
    with open(os.path.join(where, "description_images.en.json"), "w", encoding="utf-8") as f:
        json.dump({"format": T.TRANSLATION_FORMAT, "source_sha256": "older text", "blocks": []}, f)
    assert flag()["state"] == "to_translate"                  # the Korean changed since that translation
    sc["images"] = []
    with open(os.path.join(side, "10337644911.json"), "w", encoding="utf-8") as f:
        json.dump(sc, f, ensure_ascii=False)
    got = flag()
    assert got["state"] == "empty" and not os.path.exists(os.path.join(where, "description_images.ko.json"))
    assert os.path.exists(os.path.join(where, "description_images.en.json"))    # the translator's file stays


def test_a_sentence_split_by_ocr_boxes_stays_text():
    """7583123963: "여성용은 / 12PCS/남성용은13PCS로" then "구성되어 있으니 ..." is one sentence, not a table row."""
    b = T.blocks(sidecar(["여성용은 / 12PCS/남성용은13PCS로", "구성되어 있으니 구매 시 참고 부탁드립니다."]))
    assert [k for k, _ in kinds(b)] == ["text"]


# ---- 2026-11-08: the 100-run's quality check ---------------------------------------------------------------

def test_a_cross_sell_sentence_does_not_cut_the_spec_sheet():
    """12606951277: the putter add-on sentence near the top of 29 stitched tiles cut 330 of 349 rows to the end."""
    b = T.blocks(sidecar(["퍼터 추가구매상품", "원하시는퍼터를함께구매하시어본인만의풀세트를완성하세요!",
                          "DETAIL / Information / MAJESTY", "로프트(이) / 10.5 / 11.5", "헤드체적(cc) / 460 / 460"]))
    assert ("table", "로프트(°) | 10.5 | 11.5\n헤드체적(cc) | 460 | 460") in kinds(b) or \
        any("헤드체적" in x["text"] for x in b["blocks"])
    assert b["dropped"].get("cross_sell") is None


def test_a_cross_sell_heading_still_cuts_to_the_end():
    b = T.blocks(sidecar(["헤드체적(cc) / 460", "함께 구매하면 좋은 상품", "다른 퍼터 상품명", "골프백 / 25 / 30"]))
    assert b["dropped"]["cross_sell"] == 3 and kinds(b) == [("table", "헤드체적(cc) | 460")]


def test_short_flex_rows_are_table_rows():
    """10341805328: "R / 01/296", "s / 02/301" and "4( / 9.5/10.5" were dropped as fragments."""
    b = T.blocks(sidecar(["로프트각 / 9.5/10.5", "R / 01/296", "s / 02/301", "4( / 9.5/10.5"]))
    assert b["dropped"] == {} and len(b["blocks"]) == 1 and b["blocks"][0]["kind"] == "table"


def test_a_table_heading_repeated_far_away_is_kept():
    """8822855547: 드라이버 / 퍼터 headings were dropped as repeats; a slice overlap still is one."""
    rows = ["드라이버", "로프트각(°) / 11.5"] + [f"{n}번째 기술 설명 문장입니다" for n in range(15)] + ["퍼터", "드라이버",
                                                                                                "로프트각(°) / 3"]
    b = T.blocks(sidecar(rows))
    text = "\n".join(x["text"] for x in b["blocks"])
    assert text.count("드라이버") == 2 and "퍼터" in text
    near = T.blocks(sidecar(["퍼터 헤드", "로프트각(°) / 3", "퍼터 헤드"]))
    assert near["dropped"] == {"repeat": 1}


def test_a_store_banner_in_tiles_is_cut():
    """7429347947 / 10050313095 / 13464713764: the store's address, hours, map and a notice card's lines."""
    b = T.blocks(sidecar(["토요일오전10시30분-오후7시", "소 / 경기도 부천시 중동1160-3", "중고채보상", "주차장완비",
                          "GS25 / 공영", "부천시청역", "공지사함", "것으로 간주됩니다.", "제크자에게 주문과 관련된 최소한의"],
                         ["가볍고 관용성이 높은 헤드 설계로 비거리를 늘려줍니다"]))
    assert kinds(b) == [("text", "가볍고 관용성이 높은 헤드 설계로 비거리를 늘려줍니다")]
    assert b["dropped"].get("shop_notice_image") is None                        # each row by its own rule


# ---- 2026-11-28: the travel covers' pilot of 30 (50002793) --------------------------------------------------

def test_a_weight_value_row_is_kept_not_a_fragment():
    """10613233219 chtc_9224_06_size.jpg: "910g (±0.3g)" under 항공커버 중량 was a fragment ("g" is no word)."""
    b = T.blocks(sidecar(["접었을때 사이즈", "33cm(가로) x 26.5cm(세로)", "항공커버 중량", "910g (±0.3g)", "775g"]))
    text = "\n".join(x["text"] for x in b["blocks"])
    assert "910g (±0.3g)" in text and "775g" in text and b["dropped"] == {}
    still = T.blocks(sidecar(["2016M", "B4", "85"]))           # a model code, a photo's lettering: not a measure
    assert still["blocks"] == [] and still["dropped"] == {"fragment": 3}


def test_a_low_confidence_size_row_with_units_is_kept():
    """10892203225: the spec panel's only size line, read at 0.53, was dropped as low_confidence."""
    b = T.blocks(sidecar(["색상 / 인디언 ONECOLOR",
                          {"text": "사이즈 / 123cm / × / 48cm / × / 19cm", "conf": 0.526, "y": 0},
                          "무게(파우치포함) / 704g",
                          {"text": "사이즈 / 1Z3cm 흐릿", "conf": 0.526, "y": 0},          # not only measures
                          {"text": "무게 / 704g", "conf": 0.3, "y": 0}]))                # below the floor
    text = "\n".join(x["text"] for x in b["blocks"])
    assert "123cm" in text and "704g" in text and b["dropped"] == {"low_confidence": 2}


def test_a_notice_image_keeps_its_spec_card_head():
    """5896001477 SPEC.jpg: the product information rows above the shop's 주문과배송 / 반품과 교환 / 고객센터 were
    dropped whole as the shop's notice image; the notice part is still cut."""
    spec = ["제품상세정보", "브랜드 / 포보스(정품)", "모델명 / 포보스항공커버 FBSTC-F9", "색상 / 그레이,화이트,블루,그린",
            "소재 / 폴리에스터,PU", "사이즈 / 모든 캐디백에 사용 가능", "원산지 / 중국 OEM", "수입처/판매처 / 포보스골프"]
    notice = ["쇼핑 가이드", "색상/사이즈/중량", "주문과배송", "-재고가있는 한평일 오후1시까지 주문완료 건에 대하여당일 발송합니다.",
              "-공휴일, 주말(토요일, 일요일) 주문건의경우 도래하는 평일에 일괄 발송 됩니다.",
              "-배송기간은 보통 2-3.일 소요되며, 택배사의 사정에 따라 달라질 수 있습니다.", "-운송장 입력은오후 4 - 6시에 진행됩니다.",
              "반품과 교환", "-구매자의 단순변심에 따른반품/교환은 상품 수령후 7일이내이며, 구매자가배송비를 부담합니다.",
              "반송지:충북 청주시 청원구 오창읍 양청송대길129,아라골프", "고객센터", "010-3686-8095로 문자 또는 전화 주시면 친절히 응대하도록 하겠습니다.",
              "업무시간은 평일 오전 10시부터 오후 6시까지 입니다.(점심시간 1시-2시)", "1.반품 요청 기간이 지난경우",
              "(무료배송인 경우 배송비 청구)", "-주문제작이 진행되는 상품의 경우 배송기간이 연장될 수 있습니다."]
    b = T.blocks(sidecar(spec + notice))
    text = "\n".join(x["text"] for x in b["blocks"])
    assert "브랜드 / 포보스(정품)" in text and "원산지 / 중국 OEM" in text
    assert "반송지" not in text and "운송장" not in text and "쇼핑 가이드" not in text
    assert b["dropped"]["shop_notice_image"] == 4               # 쇼핑 가이드, 색상/사이즈/중량, 운송장, 반송지


def test_a_stitched_page_keeps_its_spec_card_and_a_plain_notice_is_still_cut():
    """10655682668: 14 images stitched into one read image; the spec card at its head (무 / 게 / 775g: the label read
    as two cells) went with the returns and branch-map pages."""
    head = ["마블 항공커버", "클럽 보호를극대화하기위해강화된패딩처리", "아이언맨 / 캡틴아메리카", "소 / 재 / 폴리에스터",
            "사이즈 / 50cm(W) × 130cm(H)", "무 / 게 / 775g", "제조국 / 중국"]
    policy = ["사용전 상품하자로인한 교환/반품에대한택배비는판매자가 부담합니다", "반품/환불불가사항",
              "아래해당하는건은교환/반품/환불이불가합니다.", "당일14시전에 주문건에대해서는당일 발송처리 됩니다.",
              "5)기본보증기간은구매후1년입니다", "주문전 필독 사항", "배송안내", "2.교환및반품",
              "5) 제품하자 및오배송의 의한 교환시 배송비는당사에서부담 합니다"]
    b = T.blocks(sidecar(head + policy))
    text = "\n".join(x["text"] for x in b["blocks"])
    assert "무 | 게 | 775g" in text and "클럽 보호를극대화하기위해강화된패딩처리" in text and "주문전" not in text
    one = T.blocks(sidecar(["색상 / 상세이미지 참조"] + policy))            # one spec row: still the notice image
    assert one["blocks"] == [] and one["dropped"]["shop_notice_image"] == 2
