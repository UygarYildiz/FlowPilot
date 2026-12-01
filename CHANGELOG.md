# Changelog

Yayına alınan her sürüm buraya yazılır. Biçim: [Keep a Changelog](https://keepachangelog.com/tr-TR/1.1.0/), sürümleme: `vMAJOR.MINOR.PATCH`.
Her sürüm kaydında değerlendirme sonuçları (departman bazında yönlendirme doğruluğu ve belge çıkarma ölçümü) yer alır (ADR-005).

## [1.0.0] - 2026-12-01

İlk kararlı açık kaynak sürümü (Çekirdek + Satın Alma departman ajanı + onaydan sonra gerçek etkiler).

### Eklenenler
- **E-posta girişi, çoklu posta kutusu ve sürekli işleyici (M1, M6 / ADR-017, ADR-021, ADR-024):**
  - IMAP (IDLE anında tetiklenme + yoklama yedeklemesi, UTF-7 klasör desteği, 30 sn komut zaman aşımı, `mailbox_cursor` ile kaldığı yerden devam) ve kurgusal tohum (`SeedSource`) adaptörleri; PDF, XLSX, CSV ve düz metin eklerinden metin çıkarma ve içerik adresli depolama.
  - Panelden çoklu posta kutusu yönetimi (`/ayarlar/posta-kutulari`): bağlantı sınaması, `.env` kutusunu panele taşıma, etkin/kapalı anahtarı ve SMTP ayarları (hazır sağlayıcılar: Gmail, Yandex, iCloud).
  - Ayrıştırılamayan veya bozuk RFC 822 e-postalar için hoşgörülü çözümleme ve ham `.eml` ekiyle manuel incelemeye düşürme (ADR-021).
- **Kademeli yapay zekâ yönlendirme motoru (M2 / ADR-013, ADR-018):**
  - SubQ (`subq-snap-1.2`) → Gemini (`gemini-3.5-flash-lite`) → insan kademeli sınıflandırma.
  - Gemini geçici erişilemezliğinde 20 sn bekleme bütçesi, 45 sn devre kesici ve en fazla 3 ertelemeden sonra SubQ önerisiyle insana düşürme (ADR-018).
- **Departman eklenti mimarisi ve Satın Alma ajanı (M4, M5 / ADR-004, ADR-014, ADR-015, ADR-016, ADR-019, ADR-020, ADR-025):**
  - Veritabanından yapılandırılabilir şirket profili, departmanlar ve konu türleri (`/ayarlar/departmanlar`), koddaki ajan ve yönlendirici eklentileriyle anahtar üzerinden eşleşir (`import-linter` ile 5 bağımlılık sözleşmesi).
  - Satın Alma ajanı 5 konu türü (`new_quote`, `price_update`, `order_status_inquiry`, `supplier_complaint`, `purchase_request`), kaynak/aritmetik doğrulama (sessiz düzeltme yok), tekrar teklif/revizyon tespiti, çalışma notu ve `FOR UPDATE` + `SAVEPOINT` tek yürütücü.
- **Gerçek etkili onay akışı (ADR-027):**
  - **Öneri düzenleme ve iyimser kilitleme:** Bekleyen öneriler onaydan önce panelden düzenlenebilir (`PATCH /api/proposals/{id}`), şemayla ve deterministik kontrollerle yeniden doğrulanır, ilk hâl `original_payload`'da saklanır; `version` + `expected_version` uyuşmazlığında `409 Conflict` dönülerek görülmemiş metnin onaylanması engellenir.
  - **Giden e-posta kuyruğu (SMTP):** Onaylanan `reply_draft` önerileri aynı işlemde `outbound_email` kuyruğuna yazılır; işleyici `FOR UPDATE SKIP LOCKED`, süre sınırı, üstel geri çekilme ve kararlı `Message-ID` ile gönderir. Kipler: `off` (varsayılan), `test` (yalnızca test alıcısına), `live` (asıl alıcıya); demo modunda her zaman `off`. Türkçe ve Outlook yanıt önekleri (`Re:`, `RE:`, `Ynt:`, `Cvp:`, `AW:`) korunur.
  - **Satın Alma kayıt ekranları ve CSV dışa aktarma:** Departman eklentisi yönlendiricisiyle `/api/procurement/{quotes|purchase-drafts|purchase-requests|supplier-prices|replies}` ve panelde `/departman/procurement/kayitlar` (5 sekme, kaynak e-posta ve onaylayan bağlantıları, teklif satırları, seçilen tedarikçiler, gönderim durumu + metin kopyalama, Excel uyumlu UTF-8 BOM + `;` CSV indirme).
  - **İmzalı webhook'lar:** `proposal.executed` ve `email.routed` olayları için `webhook_delivery` kuyruğu, `X-FlowPilot-Timestamp` + `X-FlowPilot-Signature: sha256=<HMAC>` imzalama ve üstel yeniden deneme (e-posta gövdesi gönderilmez; demo modunda kapalı).
- **Yönetim paneli, canlı demo ve tanıtım sayfası (M3, M6 / ADR-012, ADR-022, ADR-023, ADR-026):**
  - Kurumsal tasarım diliyle React 19 / Vite paneli (gelen kutuları, yönlendirme fişi, öneri düzenleme/onay/ret, Satın Alma kayıtları, denetim kaydı, posta kutuları, departman ayarları); FastAPI üzerinden tek süreçte sunum (`FLOWPILOT_PANEL_DIR`).
  - Anlık görüntü tabanlı canlı demo sıfırlama (`flowpilot demo build|reset`, `POST /api/demo/reset`).
  - `FLOWPILOT_PUBLIC_SITE` ile herkese açık tanıtım sayfası, `/kvkk` aydınlatma metni şablonu ve pilot başvuru formu.
- **Paketleme ve dokümantasyon:** MIT lisansı (`LICENSE`), çok aşamalı `Dockerfile`, anahtarsız demo `docker-compose.yml`, eksiksiz `backend/.env.example`, `SECURITY.md`, İngilizce/Türkçe `README.md` ve GitHub Actions CI.

### Değişenler
- Departman ve şirket profili tanımları sabit koddan veritabanı destekli yapılandırmaya taşındı; koddaki Atlas şablonu değerlendirme ölçümleri için korundu (ADR-025).
- Öneri yürütme sonucu yalnızca kayıt açmakla kalmayıp giden e-posta ve imzalı webhook kuyruklarını tetikleyecek şekilde genişletildi (ADR-027).

### Güvenlik
- Posta kutusu IMAP/SMTP uygulama şifreleri Fernet/HKDF (`FLOWPILOT_ENCRYPTION_KEY`) ile şifrelenerek saklanır; sunucu adresi (`host`/`smtp_host`) değiştiğinde kayıtlı şifrenin başka sunucuya gönderilmesini engellemek için şifre yeniden istenir (ADR-024, ADR-027).
- Webhook hedeflerinde SSRF koruması: yalnızca `https://` (geliştirmede `http://localhost` izinli), DNS çözümlemesiyle özel/yerel/link-local IP aralıkları engellenir, yönlendirmeler izlenmez ve yeniden oynatmaya karşı 5 dakikalık zaman damgası penceresiyle HMAC-SHA256 doğrulaması uygulanır.
- Giden e-posta başlıklarında CR/LF/NUL enjeksiyonu reddedilir; dışarıya etki eden onaylarda `expected_version` zorunludur.
- Pilot başvuru formunda IP adresi saklanmaz; bal küpü, sessiz tekrar ve istemci başına saatlik oran sınırı uygulanır (ADR-026).

### Değerlendirme sonuçları (sentetik veri setleri, ADR-005)
- **Kademeli e-posta yönlendirme (`cascade`: SubQ `subq-snap-1.2` → Gemini `gemini-3.5-flash-lite` → insan, 74 e-postalık test yarısı, 2026-11-19):**
  - Departman doğruluğu: **%97,3** (hedef ≥ %90)
  - Otomatik yönlendirilenlerde hata oranı: **%1,5** (hedef ≤ %5; 1 e-posta)
  - Satın Alma konu türü (intent) doğruluğu: **%100** (hedef ≥ %85) · tüm departmanlarda konu türü: **%97,3**
  - Çok departmanlı e-postalarda geri çağırma: **%100**
  - Manuel inceleme oranı: **%10,8** · Gemini çağrısı azalması: **~%78** (SubQ 58/74, Gemini 16/74)
  - Rapor: `backend/evals/results/routing-20261119-150223-cascade-subq-subq-snap-1.2-gemini-gemini-3.5-flash-lite.md`
- **Teklif belgesi çıkarma (`quote-extract-v1`, Gemini `gemini-3.5-flash-lite`, 30 sentetik belge, 2026-11-20):**
  - Alan doğruluğu: **%98,7** (762 alan; hedef ≥ %90)
  - İşaretsiz yanlış tutar: **0** (hedef 0) · tutar doğruluğu: **%100** · teklif/değil sınıflandırması: **%100**
  - Rapor: `backend/evals/results/extraction-20261119-215718-gemini-gemini-3.5-flash-lite.md`
