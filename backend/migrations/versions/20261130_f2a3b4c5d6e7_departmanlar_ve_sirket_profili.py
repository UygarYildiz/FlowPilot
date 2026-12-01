"""departmanlar_ve_sirket_profili

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-11-30 18:50:00

"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "f2a3b4c5d6e7"
down_revision: str | Sequence[str] | None = "e1f2a3b4c5d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SEED_AT = datetime(2026, 11, 30, 0, 0, 0, tzinfo=UTC)

_ATLAS_COMPANY = {
    "id": 1,
    "name": "Atlas Endüstri A.Ş.",
    "short_name": "Atlas",
    "description": (
        "Atlas Endüstri konveyör makarası, kaplin gibi makine yedek parçaları üretir ve bunları "
        "MÜŞTERİLERİNE SATAR. Hammadde, parça ve hizmetleri ise TEDARİKÇİLERİNDEN SATIN ALIR. "
        "Nakliye/kargo/gümrük firmaları Atlas'ın sevkiyatlarını taşır."
    ),
    "internal_domains": ["atlas-endustri.example"],
    "config_version": 1,
    "updated_at": _SEED_AT,
}

_ATLAS_DEPARTMENTS = [
    {
        "key": "procurement",
        "name": "Satın Alma",
        "description": (
            "Tedarikçilerle ilişkiler ve şirketin dışarıdan mal/hizmet alımı: tedarikçi teklifleri, "
            "fiyat listeleri, satın alma talepleri, tedarikçiye verilen siparişler."
        ),
        "color": None,
        "position": 0,
        "intents": [
            (
                "new_quote",
                "Yeni teklif",
                "Bir tedarikçi şirketimize fiyat teklifi gönderiyor (çoğunlukla PDF/Excel ekli).",
                ["SAT-2026-031 talebiniz için fiyat teklifimiz ektedir."],
            ),
            (
                "price_update",
                "Fiyat güncellemesi",
                "Bir tedarikçi fiyat listesini veya ürün fiyatlarını güncelliyor.",
                ["1 Aralık itibarıyla geçerli güncel fiyat listemiz ektedir."],
            ),
            (
                "order_status_inquiry",
                "Sipariş durumu sorusu",
                "Bir tedarikçi, şirketimizin ona verdiği siparişin durumunu soruyor ya da teyit "
                "istiyor.",
                ["PO-2026-0902 siparişinin imzalı formu bize ulaşmadı, teyit eder misiniz?"],
            ),
            (
                "supplier_complaint",
                "Tedarikçi şikâyeti",
                "Bir tedarikçi şikâyet, itiraz veya anlaşmazlık bildiriyor.",
                ["Şartname değişikliği bize yazılı bildirilmedi ve ek maliyet doğurdu."],
            ),
            (
                "purchase_request",
                "İç satın alma talebi",
                "Şirket içinden bir birim malzeme veya hizmet satın alınmasını talep ediyor.",
                ["Hat 3 bakımı için 2 adet pompa ve 12 filtre gerekiyor."],
            ),
        ],
    },
    {
        "key": "finance",
        "name": "Finans",
        "description": (
            "Faturalar, ödemeler ve tahsilatlar: tedarikçilerden gelen faturalar, müşterilerin ödeme "
            "bildirimleri, ödeme durumu soruları, fatura itirazları."
        ),
        "color": None,
        "position": 1,
        "intents": [
            (
                "invoice_received",
                "Gelen fatura",
                "Bir tedarikçi şirketimize fatura gönderiyor (e-fatura, PDF fatura).",
                ["OZR2026000412 numaralı e-faturanız ektedir."],
            ),
            (
                "payment_notice",
                "Ödeme bildirimi",
                "Bir müşteri ödeme yaptığını bildiriyor (EFT/havale dekontu).",
                ["ATL-2026-1156 faturasının ödemesi bugün EFT ile gönderildi."],
            ),
            (
                "payment_status_inquiry",
                "Ödeme durumu sorusu",
                "Bir tedarikçi kendisine yapılacak ödemenin durumunu soruyor.",
                ["Vadesi geçen faturamızın ödemesi ne zaman yapılacak?"],
            ),
            (
                "invoice_dispute",
                "Fatura itirazı",
                "Bir müşteri kendisine kesilen faturada hata bildiriyor veya düzeltme istiyor.",
                ["Faturada teslim edilmeyen ürünler de faturalandırılmış."],
            ),
        ],
    },
    {
        "key": "sales_orders",
        "name": "Satış ve Sipariş",
        "description": (
            "Müşterilerin şirketimizden aldığı ürünler: yeni siparişler, sipariş değişiklikleri, "
            "müşterilerin sipariş durumu soruları, fiyat/ürün talepleri."
        ),
        "color": None,
        "position": 2,
        "intents": [
            (
                "new_order",
                "Yeni sipariş",
                "Bir müşteri şirketimize yeni sipariş veriyor.",
                ["Aşağıdaki ürünler için sipariş vermek istiyoruz: 8 adet tahrik makarası."],
            ),
            (
                "order_change",
                "Sipariş değişikliği",
                "Bir müşteri mevcut siparişinde değişiklik veya iptal istiyor.",
                ["SO-2026-0440 siparişindeki miktarı 10'dan 14'e çıkarmak istiyoruz."],
            ),
            (
                "order_status_inquiry",
                "Sipariş durumu sorusu",
                "Bir müşteri verdiği siparişin durumunu soruyor.",
                ["Geçen hafta verdiğimiz sipariş ne zaman sevk edilecek?"],
            ),
            (
                "customer_request",
                "Müşteri talebi",
                "Bir müşteri fiyat teklifi, ürün bilgisi veya katalog istiyor ya da memnuniyetsizlik "
                "bildiriyor.",
                ["ATL-KNV-220 için güncel fiyat ve teslim süresi alabilir miyiz?"],
            ),
        ],
    },
    {
        "key": "logistics",
        "name": "Lojistik",
        "description": (
            "Malların fiziksel hareketi: sevkiyat planlama, nakliye/kargo firmalarıyla iletişim, "
            "teslimat gecikmeleri, eksik veya hasarlı teslimatlar, irsaliyeler."
        ),
        "color": None,
        "position": 3,
        "intents": [
            (
                "shipment_request",
                "Sevkiyat talebi",
                "Bir sevkiyat için araç, nakliye veya gönderim planlaması isteniyor.",
                ["6 palet ürün yarın yüklemeye hazır, kapalı kasa araç ayarlayabilir misiniz?"],
            ),
            (
                "delivery_delay",
                "Teslimat gecikmesi",
                "Bir nakliye firması veya taraf sevkiyatın gecikeceğini bildiriyor.",
                ["HL-55120 sevkiyatınız yol çalışması nedeniyle bugün teslim edilemeyecek."],
            ),
            (
                "delivery_issue",
                "Teslimat sorunu",
                "Teslimatta eksik, fazla veya hasarlı ürün bildiriliyor.",
                ["Dünkü teslimatta 2 adet kaplin eksik geldi."],
            ),
            (
                "shipping_info",
                "Sevkiyat bilgisi/belgesi",
                "Takip numarası, irsaliye, gümrük veya sevkiyat belgesi paylaşılıyor ya da isteniyor.",
                ["Sevkiyatın takip numarası ve irsaliyesi ektedir."],
            ),
        ],
    },
]


def upgrade() -> None:
    """Upgrade schema and seed Atlas Endüstri defaults."""
    company_table = op.create_table(
        "company_profile",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("short_name", sa.String(length=100), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("internal_domains", postgresql.ARRAY(sa.String(length=255)), nullable=False),
        sa.Column("config_version", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_company_profile_singleton"),
        sa.PrimaryKeyConstraint("id"),
    )
    department_table = op.create_table(
        "department",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("color", sa.String(length=32), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    intent_table = op.create_table(
        "department_intent",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("department_key", sa.String(length=64), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("examples", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["department_key"], ["department.key"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("department_key", "key", name="uq_department_intent_dept_key"),
    )
    op.create_index(
        "ix_department_intent_department_key", "department_intent", ["department_key"], unique=False
    )

    op.bulk_insert(company_table, [_ATLAS_COMPANY])
    dept_rows = []
    intent_rows = []
    for dept in _ATLAS_DEPARTMENTS:
        dept_rows.append(
            {
                "key": dept["key"],
                "name": dept["name"],
                "description": dept["description"],
                "color": dept["color"],
                "position": dept["position"],
                "archived_at": None,
                "created_at": _SEED_AT,
                "updated_at": _SEED_AT,
            }
        )
        for pos, (intent_key, label, desc, examples) in enumerate(dept["intents"]):
            intent_rows.append(
                {
                    "id": uuid.uuid5(
                        uuid.NAMESPACE_URL, f"flowpilot:atlas:{dept['key']}:{intent_key}"
                    ),
                    "department_key": dept["key"],
                    "key": intent_key,
                    "label": label,
                    "description": desc,
                    "examples": examples,
                    "position": pos,
                    "archived_at": None,
                    "created_at": _SEED_AT,
                    "updated_at": _SEED_AT,
                }
            )
    op.bulk_insert(department_table, dept_rows)
    op.bulk_insert(intent_table, intent_rows)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_department_intent_department_key", table_name="department_intent")
    op.drop_table("department_intent")
    op.drop_table("department")
    op.drop_table("company_profile")
