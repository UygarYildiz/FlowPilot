from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Uygulama ayarları; `FLOWPILOT_` önekli ortam değişkenlerinden okunur."""

    model_config = SettingsConfigDict(env_prefix="FLOWPILOT_", env_file=".env", extra="ignore")

    env: str = "development"
    llm_provider: str = "fake"
    llm_model: str = ""
    # Model geçici erişilemezken toplam bekleme üst sınırı (sn); None = sınırsız (değerlendirmeler).
    llm_max_wait_seconds: float | None = 20.0
    gemini_api_key: str = Field(default="", validation_alias="GEMINI_API_KEY")
    decision_threshold: float = 0.75
    # Sınıflandırma motoru: "llm" (generatif, llm_provider ile); "clef" / "subq" (karar modelleri).
    decision_engine: str = "llm"
    clef_model: str = "clef-flash"
    subq_model: str = "subq-snap-1.2"
    # Karar modeli soru sürümü: typed-v2 (departman başına evet/hayır), typed-v3 (asıl + ek)
    typed_prompt: str = "typed-v2"
    subq_api_key: str = Field(default="", validation_alias="SUBQ_API_KEY")
    cloudflare_account_id: str = Field(default="", validation_alias="CLOUDFLARE_ACCOUNT_ID")
    cloudflare_api_token: str = Field(default="", validation_alias="CLOUDFLARE_API_TOKEN")
    # Oturum çerezini imzalar. Canlıda mutlaka değiştirilir.
    secret_key: str = "dev-secret-change-me"
    # Posta kutusu şifrelerini şifreler (Fernet / HKDF). Boşsa `secret_key`'den türetilir.
    encryption_key: str = ""
    # Demo kullanıcılarının şifresi (`flowpilot users demo`). Yalnızca kurgusal demo içindir.
    demo_password: str = "flowpilot-demo"
    # Canlı demo (ADR-022): açıkken panelde "demo verisini sıfırla" ve `POST /api/demo/reset` var.
    # Gerçek kurulumda kapalı kalır: sıfırlama bütün e-postaları ve kayıtları siler.
    demo_mode: bool = False
    demo_snapshot: str = "seed/atlas/demo_snapshot.json"
    # `flowpilot demo build`'in kullandığı geçici veritabanı (her seferinde baştan kurulur).
    demo_build_database_url: str = (
        "postgresql+psycopg://flowpilot:flowpilot@localhost:5433/flowpilot_demo_build"
    )
    database_url: str = "postgresql+psycopg://flowpilot:flowpilot@localhost:5433/flowpilot"
    storage_dir: str = "var/attachments"
    seed_dir: str = "seed/atlas"
    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_password: str = ""
    imap_folder: str = "INBOX"
    # İşleyici (ADR-017): IDLE ile en çok bu kadar bekler, sonra bir tur atar (yeniden deneme için).
    imap_idle_seconds: float = 300.0
    # IMAP bağlantı ve komut zaman aşımı (sn).
    imap_timeout_seconds: float = 30.0
    # Sunucu IDLE desteklemiyorsa yoklama aralığı.
    imap_poll_seconds: float = 60.0
    # Model erişilemediği için bekleyen iş varsa işleyici bu aralıkla yeniden dener.
    worker_retry_seconds: float = 60.0
    # İşleyici veritabanındaki posta kutusu değişikliklerini bu aralıkla (sn) yeniden okur.
    worker_reload_seconds: float = 30.0
    # İkinci görüş (Gemini) alınamayan e-posta bu kadar ertelendikten sonra insana gider.
    classify_max_deferrals: int = 3
    # Derlenmiş panel klasörü (ör. `../frontend/dist`); boşsa panel sunulmaz (geliştirmede Vite).
    panel_dir: str = ""
    # Herkese açık tanıtım sayfası ve pilot başvuru formu (oturumsuz `/` tanıtım sayfasını açar).
    public_site: bool = False
    # Tanıtım sayfasında "GitHub'da inceleyin" bağlantısı; boşsa gizlenir.
    repo_url: str = ""
    # KVKK aydınlatma metni şablonu veri sorumlusu bilgileri; boşsa "[Doldurulmalı]" gösterilir.
    data_controller_name: str = ""
    contact_email: str = ""
    # Giden e-posta kipi: off (yalnızca kaydet), test (test alıcısına), live (asıl alıcıya).
    # Demo modunda (demo_mode=true) ayardan bağımsız her zaman "off" çalışır.
    outbound_mode: Literal["off", "test", "live"] = "off"
    outbound_test_recipient: str = ""
    # `.env` posta kutusu için SMTP ayarları (boşsa kullanıcı/şifre IMAP ayarlarından alınır).
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_security: Literal["ssl", "starttls", "none"] = "ssl"
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_address: str = ""
    smtp_timeout_seconds: float = 20.0
    outbound_max_attempts: int = 5
    # İmzalı webhook (boşsa kapalı; demo modunda ayardan bağımsız her zaman kapalıdır).
    webhook_url: str = ""
    webhook_secret: str = ""
    webhook_timeout_seconds: float = 10.0
    webhook_max_attempts: int = 5
    # Webhook bağlantıları için isteğe bağlı panel kök adresi (ör. https://app.example.com).
    public_base_url: str = ""

    @property
    def effective_outbound_mode(self) -> Literal["off", "test", "live"]:
        """Demo modunda giden e-posta her zaman kapalıdır."""
        if self.demo_mode:
            return "off"
        return self.outbound_mode

    @property
    def effective_webhook_url(self) -> str:
        """Demo modunda webhook her zaman kapalıdır."""
        if self.demo_mode:
            return ""
        return self.webhook_url.strip()

    def validate_outbound_config(self) -> None:
        if self.effective_outbound_mode == "test":
            recipient = self.outbound_test_recipient.strip()
            if not recipient or "@" not in recipient or "\r" in recipient or "\n" in recipient:
                raise ValueError(
                    "FLOWPILOT_OUTBOUND_MODE=test iken geçerli bir "
                    "FLOWPILOT_OUTBOUND_TEST_RECIPIENT tanımlanmalıdır."
                )

    def validate_webhook_config(self) -> None:
        url = self.effective_webhook_url
        if not url:
            return
        if not self.webhook_secret.strip():
            raise ValueError(
                "FLOWPILOT_WEBHOOK_URL ayarlıyken FLOWPILOT_WEBHOOK_SECRET boş olamaz."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
