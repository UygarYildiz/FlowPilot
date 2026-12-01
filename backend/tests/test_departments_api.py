"""Departman ve şirket profili düzenleme API testleri (ADR-025, 2. adım)."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_api import ADMIN, PASSWORD, PROCUREMENT, client, data, login  # noqa: F401

from flowpilot.bootstrap import get_registry, invalidate_registry_cache
from flowpilot.config import Settings
from flowpilot.core.departments import slugify_key
from flowpilot.core.models import AuditEvent, Email

LONG_DESC = "Bu departman şirket içi ve dışı ilgili tüm süreçleri yönetir."
LONG_INTENT_DESC = "Bu konu türü ilgili departmanın işlem yapmasını gerektiren taleplerdir."


def test_slugify_turkish_and_collisions() -> None:
    assert slugify_key("Satın Alma", set()) == "satin_alma"
    assert slugify_key("Satın Alma", {"satin_alma"}) == "satin_alma_2"
    assert slugify_key("Satın Alma", {"satin_alma", "satin_alma_2"}) == "satin_alma_3"
    assert slugify_key("İnsan Kaynakları & İdari İşler", set()) == "insan_kaynaklari_idari_isler"
    assert slugify_key("unknown", set()) == "unknown_2"
    assert slugify_key("123", set()) == "d_123"


def test_permissions_and_demo_mode_allowed(
    client: TestClient,  # noqa: F811
    monkeypatch: object,
) -> None:
    # Oturumsuz -> 401
    assert client.get("/api/settings/company").status_code == 401
    assert client.get("/api/departments").status_code == 401

    # Departman kullanıcısı -> 403
    login(client, PROCUREMENT)
    assert client.get("/api/settings/company").status_code == 403
    assert client.patch("/api/settings/company", json={"name": "X"}).status_code == 403
    assert client.get("/api/departments").status_code == 403
    assert (
        client.post(
            "/api/departments",
            json={
                "name": "Kalite",
                "description": LONG_DESC,
                "intents": [{"label": "Uygunsuzluk", "description": LONG_INTENT_DESC}],
            },
        ).status_code
        == 403
    )

    # Demo modunda yönetici düzenleyebilir (posta kutularından farklı olarak 404 değil!)
    from _pytest.monkeypatch import MonkeyPatch

    assert isinstance(monkeypatch, MonkeyPatch)
    monkeypatch.setattr("flowpilot.config.get_settings", lambda: Settings(demo_mode=True))
    login(client, ADMIN)
    assert client.get("/api/settings/company").status_code == 200
    assert client.get("/api/departments").status_code == 200


def test_company_profile_get_patch_validation_and_audit(
    client: TestClient,  # noqa: F811
    session: Session,
) -> None:
    invalidate_registry_cache()
    login(client, ADMIN)

    r = client.get("/api/settings/company")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Atlas Endüstri A.Ş."
    assert body["short_name"] == "Atlas"
    assert body["internal_domains"] == ["atlas-endustri.example"]
    v1 = body["config_version"]

    # Geçersiz değerler -> 422
    assert client.patch("/api/settings/company", json={"name": "   "}).status_code == 422
    assert (
        client.patch(
            "/api/settings/company", json={"internal_domains": ["not a domain"]}
        ).status_code
        == 422
    )

    # Güncelleme -> config_version artar, denetim olayı yazılır, kayıt defteri yenilenir
    upd = client.patch(
        "/api/settings/company",
        json={
            "name": "Kaya Makina Ltd. Şti.",
            "short_name": None,
            "description": "Kaya Makina tarım makineleri üretir.",
            "internal_domains": ["@KayaMakina.Example", "kaya.example", "kayamakina.example"],
        },
    )
    assert upd.status_code == 200, upd.text
    out = upd.json()
    assert out["name"] == "Kaya Makina Ltd. Şti."
    assert out["short_name"] is None
    assert out["internal_domains"] == ["kayamakina.example", "kaya.example"]
    assert out["config_version"] == v1 + 1

    reg = get_registry(session)
    assert reg.company is not None and reg.company.name == "Kaya Makina Ltd. Şti."

    event = session.scalars(select(AuditEvent).where(AuditEvent.action == "company.updated")).one()
    assert event.actor == f"user:{ADMIN}"
    assert event.data["before"]["name"] == "Atlas Endüstri A.Ş."
    assert event.data["after"]["name"] == "Kaya Makina Ltd. Şti."


def test_department_crud_slug_validation_and_order(
    client: TestClient,  # noqa: F811
    session: Session,
) -> None:
    invalidate_registry_cache()
    login(client, ADMIN)

    listing = client.get("/api/departments").json()
    assert [d["key"] for d in listing["items"]] == [
        "procurement",
        "finance",
        "sales_orders",
        "logistics",
    ]
    proc = listing["items"][0]
    assert proc["has_agent"] is True
    assert all(i["locked"] is True for i in proc["intents"])
    assert listing["items"][1]["has_agent"] is False
    assert all(i["locked"] is False for i in listing["items"][1]["intents"])

    # Doğrulamalar
    assert (
        client.post(
            "/api/departments",
            json={"name": "Kısa", "description": "çok kısa", "intents": []},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/departments",
            json={"name": "Boş Intent", "description": LONG_DESC, "intents": []},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/departments",
            json={
                "key": "unknown",
                "name": "Bilinmeyen",
                "description": LONG_DESC,
                "intents": [{"label": "Genel", "description": LONG_INTENT_DESC}],
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/departments",
            json={
                "key": "BAD-KEY",
                "name": "Hatalı",
                "description": LONG_DESC,
                "intents": [{"label": "Genel", "description": LONG_INTENT_DESC}],
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/departments",
            json={
                "key": "finance",
                "name": "Finans 2",
                "description": LONG_DESC,
                "intents": [{"label": "Genel", "description": LONG_INTENT_DESC}],
            },
        ).status_code
        == 409
    )

    # Oluşturma (otomatik Türkçe slug)
    created = client.post(
        "/api/departments",
        json={
            "name": "Satın Alma",
            "description": LONG_DESC,
            "color": "#2563eb",
            "intents": [
                {
                    "label": "Yeni İstek",
                    "description": LONG_INTENT_DESC,
                    "examples": ["Örnek e-posta metni."],
                }
            ],
        },
    )
    assert created.status_code == 201, created.text
    c_body = created.json()
    assert c_body["key"] == "satin_alma"
    assert c_body["color"] == "#2563eb"
    assert c_body["intents"][0]["key"] == "yeni_istek"

    # Aynı adla ikinci kez -> _2 son eki
    created2 = client.post(
        "/api/departments",
        json={
            "name": "Satın Alma",
            "description": LONG_DESC,
            "intents": [{"label": "Talep", "description": LONG_INTENT_DESC}],
        },
    )
    assert created2.status_code == 201
    assert created2.json()["key"] == "satin_alma_2"

    # Güncelleme
    patched = client.patch(
        "/api/departments/satin_alma",
        json={"name": "Kalite Yönetimi", "color": None},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Kalite Yönetimi"
    assert patched.json()["color"] is None

    # Sıralama
    reordered = client.put(
        "/api/departments/order",
        json={"keys": ["satin_alma", "logistics", "finance", "sales_orders", "procurement"]},
    )
    assert reordered.status_code == 200
    assert [d["key"] for d in reordered.json()["items"][:5]] == [
        "satin_alma",
        "logistics",
        "finance",
        "sales_orders",
        "procurement",
    ]
    # `/api/counts` yeni sırayı yeniden başlatmadan görür
    counts_keys = [d["key"] for d in client.get("/api/counts").json()["departments"]]
    assert counts_keys[:2] == ["satin_alma", "logistics"]

    actions = set(session.scalars(select(AuditEvent.action)).all())
    assert {"department.created", "department.updated", "department.reordered"} <= actions


def test_locked_intents_and_agent_department_archive_warning(
    client: TestClient,  # noqa: F811
) -> None:
    invalidate_registry_cache()
    login(client, ADMIN)

    # Kilitli Satın Alma intent'i arşivlenemez -> 422
    res = client.post("/api/departments/procurement/intents/new_quote/archive")
    assert res.status_code == 422
    assert "ajan" in res.json()["detail"].lower()

    # Ama etiketi / açıklaması / örnekleri düzenlenebilir
    upd = client.patch(
        "/api/departments/procurement/intents/new_quote",
        json={
            "label": "Tedarikçi teklifi",
            "examples": ["Teklifimiz ektedir.", "Güncel teklif ekte."],
        },
    )
    assert upd.status_code == 200
    assert upd.json()["label"] == "Tedarikçi teklifi"
    assert upd.json()["locked"] is True

    # Örnek sınırları (en çok 5, her biri <= 300)
    assert (
        client.patch(
            "/api/departments/procurement/intents/new_quote",
            json={"examples": ["a", "b", "c", "d", "e", "f"]},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/departments/procurement/intents/new_quote",
            json={"examples": ["x" * 301]},
        ).status_code
        == 422
    )

    # Ajanlı departman arşivlenebilir ama uyarı döner
    arch = client.post("/api/departments/procurement/archive")
    assert arch.status_code == 200, arch.text
    assert arch.json()["archived"] is True
    assert arch.json()["warning"] is not None
    assert "ajan" in arch.json()["warning"].lower()

    # Geri açılabilir
    rest = client.post("/api/departments/procurement/restore")
    assert rest.status_code == 200
    assert rest.json()["archived"] is False
    assert rest.json()["warning"] is None


def test_last_active_guards_for_department_and_intent(
    client: TestClient,  # noqa: F811
) -> None:
    invalidate_registry_cache()
    login(client, ADMIN)

    # 3 departmanı arşivle, sonuncusu arşivlenemez
    for key in ("finance", "sales_orders", "logistics"):
        assert client.post(f"/api/departments/{key}/archive").status_code == 200
    last = client.post("/api/departments/procurement/archive")
    assert last.status_code == 422
    assert "son etkin departman" in last.json()["detail"].lower()

    # Geri açıp tek intent'li departmanda son intent korumasını dene
    assert client.post("/api/departments/finance/restore").status_code == 200
    for ikey in ("payment_notice", "payment_status_inquiry", "invoice_dispute"):
        assert client.post(f"/api/departments/finance/intents/{ikey}/archive").status_code == 200
    last_intent = client.post("/api/departments/finance/intents/invoice_received/archive")
    assert last_intent.status_code == 422
    assert "son etkin konu türü" in last_intent.json()["detail"].lower()

    # Yeni intent ekle ve sonra arşivleyip geri aç
    created = client.post(
        "/api/departments/finance/intents",
        json={"label": "Vergi bildirimi", "description": LONG_INTENT_DESC},
    )
    assert created.status_code == 201
    ikey = created.json()["key"]
    assert ikey == "vergi_bildirimi"
    assert client.post(f"/api/departments/finance/intents/{ikey}/archive").status_code == 200
    assert client.post(f"/api/departments/finance/intents/{ikey}/restore").status_code == 200


def test_archived_department_hidden_in_counts_resolved_in_history_and_blocked_in_correction(
    client: TestClient,  # noqa: F811
    data: dict[str, Email],  # noqa: F811
) -> None:
    invalidate_registry_cache()
    login(client, ADMIN)

    # Lojistik departmanını arşivle (`multi` e-postası logistics/delivery_issue rotasına sahip)
    assert client.post("/api/departments/logistics/archive").status_code == 200

    # `/api/counts` (ve düzeltme seçenekleri) arşivli departmanı içermez
    counts = client.get("/api/counts").json()
    assert "logistics" not in [d["key"] for d in counts["departments"]]

    # Geçmiş e-posta listesi ve ayrıntısında departman adı ve intent etiketi çözülür
    multi_id = str(data["multi"].id)
    detail = client.get(f"/api/emails/{multi_id}").json()
    log_route = next(
        r for r in detail["current_decision"]["routes"] if r["department"] == "logistics"
    )
    assert log_route["department_name"] == "Lojistik"
    assert log_route["department_archived"] is True
    assert log_route["intent_label"] == "Teslimat sorunu"

    listed = client.get("/api/emails").json()["items"]
    multi_item = next(e for e in listed if e["id"] == multi_id)
    list_log_route = next(r for r in multi_item["routes"] if r["department"] == "logistics")
    assert list_log_route["department_name"] == "Lojistik"
    assert list_log_route["department_archived"] is True

    # Düzeltme ucunda arşivli departmana yönlendirme -> 422
    quote_id = str(data["quote"].id)
    corr = client.post(
        f"/api/emails/{quote_id}/correction",
        json={
            "routes": [{"department": "logistics", "intent": "delivery_issue"}],
            "reason": "test",
        },
    )
    assert corr.status_code == 422
    assert "arşivlenmiş" in corr.json()["detail"].lower()

    # Arşivli intent'e yönlendirme -> 422
    assert (
        client.post("/api/departments/finance/intents/invoice_dispute/archive").status_code == 200
    )
    corr2 = client.post(
        f"/api/emails/{quote_id}/correction",
        json={
            "routes": [{"department": "finance", "intent": "invoice_dispute"}],
            "reason": "test",
        },
    )
    assert corr2.status_code == 422
    assert "arşivlenmiş" in corr2.json()["detail"].lower()


def test_upper_length_color_domain_and_count_limits(
    client: TestClient,  # noqa: F811
) -> None:
    invalidate_registry_cache()
    login(client, ADMIN)

    # Uzunluk üst sınırları (Pydantic + çekirdek)
    assert client.patch("/api/settings/company", json={"name": "a" * 81}).status_code == 422
    assert client.patch("/api/settings/company", json={"short_name": "a" * 41}).status_code == 422
    assert (
        client.patch("/api/settings/company", json={"description": "a" * 1201}).status_code == 422
    )
    assert (
        client.patch(
            "/api/settings/company",
            json={"internal_domains": [f"d{i}.example" for i in range(11)]},
        ).status_code
        == 422
    )
    for bad_domain in ("-bad.example", "a..b.example", "tekparca", "bos luk.example"):
        assert (
            client.patch(
                "/api/settings/company", json={"internal_domains": [bad_domain]}
            ).status_code
            == 422
        )

    # Renk yalnızca #RRGGBB
    for bad_color in ("blue", "#fff", "#12345g", "2563eb"):
        assert (
            client.patch("/api/departments/finance", json={"color": bad_color}).status_code == 422
        )
    ok_color = client.patch("/api/departments/finance", json={"color": "#2563EB"})
    assert ok_color.status_code == 200
    assert ok_color.json()["color"] == "#2563eb"

    # Departman ve intent açıklama/ad üst sınırları
    assert client.patch("/api/departments/finance", json={"name": "a" * 81}).status_code == 422
    assert (
        client.patch("/api/departments/finance", json={"description": "a" * 801}).status_code == 422
    )
    assert (
        client.patch(
            "/api/departments/finance/intents/invoice_received",
            json={"label": "a" * 81},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/departments/finance/intents/invoice_received",
            json={"description": "a" * 401},
        ).status_code
        == 422
    )

    # Departman başına etkin intent üst sınırı (15): finance'ta 4 var, 11 eklenebilir, 12. 422
    for idx in range(11):
        r = client.post(
            "/api/departments/finance/intents",
            json={"label": f"Ek Konu {idx}", "description": LONG_INTENT_DESC},
        )
        assert r.status_code == 201, r.text
    over_intent = client.post(
        "/api/departments/finance/intents",
        json={"label": "On Altıncı", "description": LONG_INTENT_DESC},
    )
    assert over_intent.status_code == 422
    assert "15" in over_intent.json()["detail"]

    # Bir intent arşivlenip yeni bir tane eklenirse, arşivli olanı geri açmak da 422 olmalı
    assert client.post("/api/departments/finance/intents/ek_konu_0/archive").status_code == 200
    assert (
        client.post(
            "/api/departments/finance/intents",
            json={"label": "Yedek Konu", "description": LONG_INTENT_DESC},
        ).status_code
        == 201
    )
    assert client.post("/api/departments/finance/intents/ek_konu_0/restore").status_code == 422

    # Etkin departman üst sınırı (20): 4 var, 16 eklenebilir, 17. 422
    for idx in range(16):
        r = client.post(
            "/api/departments",
            json={
                "name": f"Birim {idx}",
                "description": LONG_DESC,
                "intents": [{"label": "Genel", "description": LONG_INTENT_DESC}],
            },
        )
        assert r.status_code == 201, r.text
    over_dept = client.post(
        "/api/departments",
        json={
            "name": "Yirmi Birinci",
            "description": LONG_DESC,
            "intents": [{"label": "Genel", "description": LONG_INTENT_DESC}],
        },
    )
    assert over_dept.status_code == 422
    assert "20" in over_dept.json()["detail"]

    # Bir departman arşivlenip yenisi eklenirse, arşivli olanı geri açmak da 422 olmalı
    assert client.post("/api/departments/birim_0/archive").status_code == 200
    assert (
        client.post(
            "/api/departments",
            json={
                "name": "Yedek Birim",
                "description": LONG_DESC,
                "intents": [{"label": "Genel", "description": LONG_INTENT_DESC}],
            },
        ).status_code
        == 201
    )
    assert client.post("/api/departments/birim_0/restore").status_code == 422
