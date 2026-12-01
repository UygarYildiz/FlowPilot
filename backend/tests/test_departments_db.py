"""Veritabanından departman kayıt defteri, şirket profili ve talimat eşdeğerliliği (ADR-025)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from flowpilot.bootstrap import (
    ATLAS_COMPANY_PROFILE,
    DEPARTMENTS,
    get_registry,
    get_template_registry,
    invalidate_registry_cache,
)
from flowpilot.core.decision.engine import validate
from flowpilot.core.decision.prompt import build_system_prompt, dative_tr, genitive_tr
from flowpilot.core.decision.schema import ModelDecision, ModelRoute
from flowpilot.core.decision.typed import (
    build_company_context,
    build_questions,
)
from flowpilot.core.departments import bump_config_version, get_config_version, load_registry
from flowpilot.core.models import (
    CompanyProfileRecord,
    DepartmentIntentRecord,
    DepartmentRecord,
)
from flowpilot.core.registry import CompanyProfile, Department, DepartmentRegistry, Intent

# Değişiklik öncesindeki sabit Atlas Endüstri talimatları (%97 ölçümün geçerliliği için birebir
# eşleşmeli).
EXPECTED_ATLAS_SYSTEM_PROMPT = "\n".join(
    [
        "Atlas Endüstri A.Ş.'ye gelen kurumsal e-postaları sınıflandıran bir yönlendirme "
        "motorusun.",
        "Görevin: e-postayla hangi departman(lar)ın ilgilenmesi gerektiğine, her biri için amacına",
        "(intent), önceliğine ve önerilen işe karar vermek.",
        "",
        "Departmanlar ve intent'ler:",
        "",
        "## procurement — Satın Alma",
        "Tedarikçilerle ilişkiler ve şirketin dışarıdan mal/hizmet alımı: tedarikçi teklifleri, "
        "fiyat listeleri, satın alma talepleri, tedarikçiye verilen siparişler.",
        "- new_quote: Bir tedarikçi şirketimize fiyat teklifi gönderiyor (çoğunlukla PDF/Excel "
        'ekli). Örnek: "SAT-2026-031 talebiniz için fiyat teklifimiz ektedir."',
        "- price_update: Bir tedarikçi fiyat listesini veya ürün fiyatlarını güncelliyor. "
        'Örnek: "1 Aralık itibarıyla geçerli güncel fiyat listemiz ektedir."',
        "- order_status_inquiry: Bir tedarikçi, şirketimizin ona verdiği siparişin durumunu "
        "soruyor ya da teyit istiyor. Örnek: "
        '"PO-2026-0902 siparişinin imzalı formu bize ulaşmadı, teyit eder misiniz?"',
        "- supplier_complaint: Bir tedarikçi şikâyet, itiraz veya anlaşmazlık bildiriyor. "
        'Örnek: "Şartname değişikliği bize yazılı bildirilmedi ve ek maliyet doğurdu."',
        "- purchase_request: Şirket içinden bir birim malzeme veya hizmet satın alınmasını talep "
        'ediyor. Örnek: "Hat 3 bakımı için 2 adet pompa ve 12 filtre gerekiyor."',
        "",
        "## finance — Finans",
        "Faturalar, ödemeler ve tahsilatlar: tedarikçilerden gelen faturalar, müşterilerin ödeme "
        "bildirimleri, ödeme durumu soruları, fatura itirazları.",
        "- invoice_received: Bir tedarikçi şirketimize fatura gönderiyor (e-fatura, PDF fatura). "
        'Örnek: "OZR2026000412 numaralı e-faturanız ektedir."',
        "- payment_notice: Bir müşteri ödeme yaptığını bildiriyor (EFT/havale dekontu). "
        'Örnek: "ATL-2026-1156 faturasının ödemesi bugün EFT ile gönderildi."',
        "- payment_status_inquiry: Bir tedarikçi kendisine yapılacak ödemenin durumunu soruyor. "
        'Örnek: "Vadesi geçen faturamızın ödemesi ne zaman yapılacak?"',
        "- invoice_dispute: Bir müşteri kendisine kesilen faturada hata bildiriyor veya düzeltme "
        'istiyor. Örnek: "Faturada teslim edilmeyen ürünler de faturalandırılmış."',
        "",
        "## sales_orders — Satış ve Sipariş",
        "Müşterilerin şirketimizden aldığı ürünler: yeni siparişler, sipariş değişiklikleri, "
        "müşterilerin sipariş durumu soruları, fiyat/ürün talepleri.",
        "- new_order: Bir müşteri şirketimize yeni sipariş veriyor. "
        'Örnek: "Aşağıdaki ürünler için sipariş vermek istiyoruz: 8 adet tahrik makarası."',
        "- order_change: Bir müşteri mevcut siparişinde değişiklik veya iptal istiyor. "
        "Örnek: \"SO-2026-0440 siparişindeki miktarı 10'dan 14'e çıkarmak istiyoruz.\"",
        "- order_status_inquiry: Bir müşteri verdiği siparişin durumunu soruyor. "
        'Örnek: "Geçen hafta verdiğimiz sipariş ne zaman sevk edilecek?"',
        "- customer_request: Bir müşteri fiyat teklifi, ürün bilgisi veya katalog istiyor ya da "
        "memnuniyetsizlik bildiriyor. "
        'Örnek: "ATL-KNV-220 için güncel fiyat ve teslim süresi alabilir miyiz?"',
        "",
        "## logistics — Lojistik",
        "Malların fiziksel hareketi: sevkiyat planlama, nakliye/kargo firmalarıyla iletişim, "
        "teslimat gecikmeleri, eksik veya hasarlı teslimatlar, irsaliyeler.",
        "- shipment_request: Bir sevkiyat için araç, nakliye veya gönderim planlaması isteniyor. "
        'Örnek: "6 palet ürün yarın yüklemeye hazır, kapalı kasa araç ayarlayabilir misiniz?"',
        "- delivery_delay: Bir nakliye firması veya taraf sevkiyatın gecikeceğini bildiriyor. "
        'Örnek: "HL-55120 sevkiyatınız yol çalışması nedeniyle bugün teslim edilemeyecek."',
        "- delivery_issue: Teslimatta eksik, fazla veya hasarlı ürün bildiriliyor. "
        'Örnek: "Dünkü teslimatta 2 adet kaplin eksik geldi."',
        "- shipping_info: Takip numarası, irsaliye, gümrük veya sevkiyat belgesi paylaşılıyor ya "
        'da isteniyor. Örnek: "Sevkiyatın takip numarası ve irsaliyesi ektedir."',
        "",
        "Kurallar:",
        "- department yalnızca yukarıdaki anahtarlardan biri ya da 'unknown' olabilir.",
        "- intent, seçilen departmanın listesindeki anahtarlardan biri olmalı. "
        "'unknown' için intent null.",
        "- E-posta birden fazla departmandan iş gerektiriyorsa her biri için ayrı rota ver. "
        "Yalnızca bilgi için CC'deki bir departmana rota verme; iş gerektirmeli.",
        "- Hiçbir departmanla ilgili değilse (reklam, duyuru, belirsiz iç yazışma) tek rota: "
        "'unknown'.",
        "- confidence dürüst olsun: emin değilsen düşük ver. Tahmin yürütme; belirsiz e-postalar "
        "insan incelemesine gider ve bu iyi bir şeydir.",
        "- priority: urgent = bugün aksiyon gerekir (duruş, acil teslim); high = yakın tarihli "
        "taahhüt, şikâyet, para kaybı riski; normal = olağan iş; low = bilgi amaçlı.",
        "- Alıcı adresi (ör. satinalma@) bir ipucudur ama içerik önceliklidir: yanlış adrese "
        "gönderilmiş e-postayı içeriğe göre yönlendir.",
        "- reasoning ve suggested_action Türkçe ve kısa olsun.",
    ]
)

EXPECTED_ATLAS_COMPANY_CONTEXT = (
    "Bu e-postayı Atlas Endüstri A.Ş. aldı. Atlas Endüstri konveyör makarası, kaplin gibi makine "
    "yedek parçaları üretir ve bunları MÜŞTERİLERİNE SATAR. Hammadde, parça ve hizmetleri ise "
    "TEDARİKÇİLERİNDEN SATIN ALIR. Nakliye/kargo/gümrük firmaları Atlas'ın sevkiyatlarını taşır. "
    "@atlas-endustri.example adresleri Atlas'ın kendi çalışanlarıdır."
)

_EXPECTED_DIRECTION_HINT = (
    "Remember the direction of trade: a sender who buys from Atlas (orders, order changes, price "
    "or catalogue requests for Atlas products) is a CUSTOMER; a sender who sells to Atlas (quotes, "
    "price lists, invoices for what Atlas bought) is a SUPPLIER."
)

EXPECTED_ATLAS_SENDER_ROLES = {
    "supplier": "A company that sells goods or services to Atlas, or wants to",
    "customer": "A company that buys Atlas products, or wants to",
    "carrier": "A shipping, cargo, freight forwarding or customs company",
    "internal": "An Atlas Endüstri employee (@atlas-endustri.example)",
    "other": "Anyone else: newsletters, ads, banks, job applicants, automated messages",
}


# ---------- Talimat eşdeğerliliği (veritabanısız + veritabanlı) ----------


def test_atlas_template_prompts_match_frozen_baseline_exactly() -> None:
    """Atlas şablonuyla üretilen talimatlar bugünkünden birebir farksız olmalı."""
    from sqlalchemy.orm import configure_mappers

    configure_mappers()
    tpl_reg = get_template_registry(with_agents=False)

    assert build_system_prompt(tpl_reg) == EXPECTED_ATLAS_SYSTEM_PROMPT
    assert build_company_context(ATLAS_COMPANY_PROFILE) == EXPECTED_ATLAS_COMPANY_CONTEXT

    v2_tpl = build_questions(tpl_reg, "typed-v2")
    assert v2_tpl["sender_role"] == {
        "type": "choice",
        "instructions": "Who is the sender of this email, from Atlas Endüstri's point of view?",
        "criteria": EXPECTED_ATLAS_SENDER_ROLES,
    }
    assert v2_tpl["act.procurement"]["instructions"] == (
        "Does the Satın Alma department of Atlas Endüstri need to take action on this email? "
        "Satın Alma handles: Tedarikçilerle ilişkiler ve şirketin dışarıdan mal/hizmet alımı: "
        "tedarikçi teklifleri, fiyat listeleri, satın alma talepleri, tedarikçiye verilen "
        "siparişler. Answer yes only if this department must do some work; being copied for "
        f"information is not enough. {_EXPECTED_DIRECTION_HINT}"
    )

    v3_tpl = build_questions(tpl_reg, "typed-v3")
    assert v3_tpl["primary"]["instructions"] == (
        "Which department of Atlas Endüstri is mainly responsible for acting on this email? "
        f"Choose none if no department needs to act. {_EXPECTED_DIRECTION_HINT}"
    )


def test_atlas_db_prompts_match_frozen_baseline_exactly(session: Session) -> None:
    """DB tohum verisiyle üretilen talimatlar şablon ve sabit referansla birebir aynı olmalı."""
    invalidate_registry_cache()
    db_reg = get_registry(session)
    tpl_reg = get_template_registry(with_agents=False)

    assert build_system_prompt(db_reg) == EXPECTED_ATLAS_SYSTEM_PROMPT
    assert db_reg.company is not None
    assert build_company_context(db_reg.company) == EXPECTED_ATLAS_COMPANY_CONTEXT
    assert build_questions(db_reg, "typed-v2") == build_questions(tpl_reg, "typed-v2")
    assert build_questions(db_reg, "typed-v3") == build_questions(tpl_reg, "typed-v3")


def test_custom_company_profile_generates_prompts_and_turkish_suffixes() -> None:
    assert dative_tr("Atlas Endüstri A.Ş.") == "Atlas Endüstri A.Ş.'ye"
    assert dative_tr("Kaya Makina") == "Kaya Makina'ya"
    assert dative_tr("Demir Lojistik") == "Demir Lojistik'e"
    assert genitive_tr("Atlas") == "Atlas'ın"
    assert genitive_tr("Kaya Makina") == "Kaya Makina'nın"
    assert genitive_tr("Demir") == "Demir'in"

    company = CompanyProfile(
        name="Kaya Makina Ltd. Şti.",
        description="Kaya Makina tarım makineleri üretir.",
        internal_domains=("kayamakina.example", "kaya.example"),
    )
    reg = DepartmentRegistry(
        [Department("support", "Destek", "Müşteri desteği.", (Intent("ticket", "Arıza kaydı."),))],
        company=company,
    )
    system = build_system_prompt(reg)
    assert system.startswith("Kaya Makina Ltd. Şti.'ye gelen kurumsal e-postaları")
    assert "Atlas" not in system

    ctx = build_company_context(company)
    assert ctx == (
        "Bu e-postayı Kaya Makina Ltd. Şti. aldı. Kaya Makina tarım makineleri üretir. "
        "@kayamakina.example, @kaya.example adresleri Kaya Makina'nın kendi çalışanlarıdır."
    )
    questions = build_questions(reg, "typed-v2")
    assert "Kaya Makina's point of view" in questions["sender_role"]["instructions"]
    assert questions["sender_role"]["criteria"]["internal"] == (
        "A Kaya Makina employee (@kayamakina.example, @kaya.example)"
    )
    assert "buys from Kaya Makina" in questions["act.support"]["instructions"]

    # İç alan adı ve açıklama boşsa temiz cümle üretir.
    minimal = CompanyProfile(name="Örnek A.Ş.")
    assert build_company_context(minimal) == "Bu e-postayı Örnek A.Ş. aldı."
    q_min = build_questions(
        DepartmentRegistry(
            [Department("ops", "Operasyon", "İşler.", (Intent("gen", "Genel"),))], company=minimal
        )
    )
    assert q_min["sender_role"]["criteria"]["internal"] == "A Örnek employee"


# ---------- Göç tohumu, kısıtlar ve eklenti bağlama ----------


def test_migration_seeds_atlas_data_and_enforces_constraints(session: Session) -> None:
    company = session.get(CompanyProfileRecord, 1)
    assert company is not None
    assert company.name == ATLAS_COMPANY_PROFILE.name
    assert company.short_name == ATLAS_COMPANY_PROFILE.short_name
    assert company.description == ATLAS_COMPANY_PROFILE.description
    assert tuple(company.internal_domains) == ATLAS_COMPANY_PROFILE.internal_domains
    assert company.config_version == 1

    db_reg = load_registry(session)
    assert db_reg.keys() == [d.key for d in DEPARTMENTS]
    for expected in DEPARTMENTS:
        actual = db_reg.get(expected.key)
        assert actual is not None
        assert (actual.name, actual.description) == (expected.name, expected.description)
        assert [(i.key, i.label, i.description, i.examples) for i in actual.intents] == [
            (i.key, i.label, i.description, i.examples) for i in expected.intents
        ]

    # Tek satır kısıtı (id = 1)
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(CompanyProfileRecord(id=2, name="İkinci Şirket"))
        session.flush()

    # (department_key, key) tekilliği
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(
            DepartmentIntentRecord(
                department_key="procurement", key="new_quote", label="Tekrar", description="x"
            )
        )
        session.flush()


def test_db_registry_binds_code_plugins_by_key(session: Session) -> None:
    invalidate_registry_cache()
    reg = get_registry(session)

    proc = reg.get("procurement")
    assert proc is not None
    assert proc.agent is not None
    assert len(proc.proposal_types) >= 1
    assert len(proc.tools) >= 1

    for key in ("finance", "sales_orders", "logistics"):
        dept = reg.get(key)
        assert dept is not None
        assert dept.agent is None
        assert dept.proposal_types == ()
        assert dept.tools == ()


# ---------- Arşivleme ve geçmiş kayıt çözümlemesi ----------


def test_archived_department_and_intent_excluded_from_classification_but_resolvable(
    session: Session,
) -> None:
    invalidate_registry_cache()
    now = datetime.now(UTC)

    # Lojistik departmanını arşivle, Satın Alma'nın bir intent'ini arşivle.
    logistics = session.get_one(DepartmentRecord, "logistics")
    logistics.archived_at = now
    price_update = session.scalars(
        select(DepartmentIntentRecord).where(
            DepartmentIntentRecord.department_key == "procurement",
            DepartmentIntentRecord.key == "price_update",
        )
    ).one()
    price_update.archived_at = now
    bump_config_version(session)

    reg = get_registry(session)
    # Sınıflandırmaya girmezler:
    assert "logistics" not in set(reg.keys())
    assert reg.get("logistics") is None
    assert "logistics" not in build_system_prompt(reg)
    assert "act.logistics" not in build_questions(reg)

    proc = reg.get("procurement")
    assert proc is not None
    assert "price_update" not in proc.intent_keys()
    assert "price_update" not in build_system_prompt(reg)

    # Doğrulama arşivlenmiş departman/intent'i reddeder:
    bad_dept = ModelDecision(
        routes=[
            ModelRoute(
                department="logistics",
                intent="delivery_delay",
                priority="normal",
                confidence=0.9,
                suggested_action="",
            )
        ],
        reasoning="x",
    )
    assert validate(bad_dept, reg) == ["bilinmeyen departman: logistics"]
    bad_intent = ModelDecision(
        routes=[
            ModelRoute(
                department="procurement",
                intent="price_update",
                priority="normal",
                confidence=0.9,
                suggested_action="",
            )
        ],
        reasoning="x",
    )
    assert validate(bad_intent, reg) == ["procurement için geçersiz intent: price_update"]

    # Geçmiş kayıtların görüntülenmesi için ad ve etiket çözülür:
    assert reg.get("logistics", include_archived=True) is not None
    assert reg.department_name("logistics") == "Lojistik"
    assert reg.intent_label("logistics", "delivery_delay") == "Teslimat gecikmesi"
    assert reg.intent_label("procurement", "price_update") == "Fiyat güncellemesi"


# ---------- Önbellek tazeleme ve değerlendirme yalıtımı ----------


def test_cache_reuses_same_version_and_refreshes_on_bump(session: Session) -> None:
    invalidate_registry_cache()
    v1 = get_config_version(session)
    reg1 = get_registry(session)
    reg2 = get_registry(session)
    assert reg1 is reg2  # aynı sürümde yeniden yüklenmez

    # Yeni departman ekle ve sürümü artır:
    dept = DepartmentRecord(
        key="quality",
        name="Kalite",
        description="Kalite kontrol ve uygunsuzluklar.",
        position=10,
    )
    dept.intents.append(
        DepartmentIntentRecord(
            department_key="quality",
            key="ncr",
            label="Uygunsuzluk",
            description="Kalite uygunsuzluk bildirimi.",
            examples=["Parti 42 reddedildi."],
            position=0,
        )
    )
    session.add(dept)
    v2 = bump_config_version(session)
    assert v2 == v1 + 1

    reg3 = get_registry(session)
    assert reg3 is not reg1
    assert reg3.get("quality") is not None
    assert reg3.department_name("quality") == "Kalite"
    assert reg3.intent_label("quality", "ncr") == "Uygunsuzluk"

    # Değerlendirme şablonu DB değişikliklerinden etkilenmez:
    tpl = get_template_registry(with_agents=False)
    assert tpl.get("quality") is None
    assert tpl.keys() == ["procurement", "finance", "sales_orders", "logistics"]


def test_api_counts_sees_db_department_change_without_restart(session: Session) -> None:
    from collections.abc import Iterator

    from fastapi.testclient import TestClient
    from test_api import ADMIN, PASSWORD, login

    from flowpilot.api.deps import get_db, get_storage
    from flowpilot.core.storage import MemoryStorage
    from flowpilot.core.users import ensure_demo_users
    from flowpilot.main import create_app

    invalidate_registry_cache()
    ensure_demo_users(session, PASSWORD)
    app = create_app()

    def db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_storage] = MemoryStorage

    with TestClient(app) as client:
        login(client, ADMIN)
        before = [d["key"] for d in client.get("/api/counts").json()["departments"]]
        assert before == ["procurement", "finance", "sales_orders", "logistics"]

        dept = DepartmentRecord(key="hr", name="İnsan Kaynakları", description="İK.", position=9)
        dept.intents.append(
            DepartmentIntentRecord(
                department_key="hr", key="cv", label="Başvuru", description="İş başvurusu."
            )
        )
        session.add(dept)
        bump_config_version(session)

        after = [d["key"] for d in client.get("/api/counts").json()["departments"]]
        assert after == ["procurement", "finance", "sales_orders", "logistics", "hr"]


def test_multi_worker_refreshes_registry_and_rebuilds_classifier_only_on_change(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from collections.abc import Iterator
    from contextlib import contextmanager

    from test_decision_engine import ScriptedLLM, _decision, route
    from test_worker import FakeConn, _raw

    from flowpilot.core.decision.engine import LLMClassifier
    from flowpilot.core.storage import MemoryStorage
    from flowpilot.worker import EnvMailboxConfig, load_mailbox_specs, run_multi_worker

    monkeypatch.setattr("flowpilot.core.ingestion.sources.imap.time.sleep", lambda _: None)

    @contextmanager
    def scope() -> Iterator[Session]:
        with session.begin_nested():
            yield session

    invalidate_registry_cache()
    initial_reg = get_registry(session)
    rebuilt: list[list[str]] = []

    def make_classifier(reg: DepartmentRegistry) -> LLMClassifier:
        rebuilt.append(reg.keys())
        return LLMClassifier(
            ScriptedLLM(_decision(route("procurement", "new_quote", 0.95))), reg, "m"
        )

    classifier = make_classifier(initial_reg)
    rebuilt.clear()

    conn = FakeConn({1: _raw(1)}, idle=False)
    env_cfg = EnvMailboxConfig("imap.example", 993, "u@example", "pw", "INBOX")
    cycles = 0

    def refresh() -> DepartmentRegistry:
        nonlocal cycles
        cycles += 1
        if cycles == 2:
            # İkinci turda DB'de yeni departman + sürüm artışı:
            with scope() as s:
                dept = DepartmentRecord(key="it", name="BT", description="BT desteği.", position=9)
                dept.intents.append(
                    DepartmentIntentRecord(
                        department_key="it", key="help", label="Destek", description="Yardım."
                    )
                )
                s.add(dept)
                bump_config_version(s)
        with scope() as s:
            return get_registry(s)

    run_multi_worker(
        load_specs=lambda: load_mailbox_specs(
            scope, env_mailbox=env_cfg, encryption_key="k", secret_key="s"
        ),
        session_scope=scope,
        storage=MemoryStorage(),
        classifier=classifier,
        registry=initial_reg,
        refresh_registry=refresh,
        build_classifier=make_classifier,
        since_days=1,
        reload_seconds=60.0,
        poll_seconds=0.01,
        idle_seconds=0.01,
        connect=lambda h, p: conn,
        should_stop=lambda: cycles >= 3,
        sleep=lambda _: None,
    )

    # 1. turda sürüm aynı -> rebuild yok; 2. turda değişti -> 1 rebuild; 3. turda aynı -> yok.
    assert len(rebuilt) == 1
    assert "it" in rebuilt[0]
