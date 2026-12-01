# Changelog

Yayına alınan her sürüm buraya yazılır. Biçim: [Keep a Changelog](https://keepachangelog.com/tr-TR/1.1.0/), sürümleme: `vMAJOR.MINOR.PATCH`.
Her sürüm kaydında değerlendirme sonuçları (departman bazında yönlendirme doğruluğu) da yer alır (ADR-005).

## [Yayınlanmadı]

### Eklendi
- **E-posta girişi ve işleyici (M1, M6 / ADR-017, ADR-021, ADR-024):**
  - IMAP (IDLE + yoklama yedeklemesi, UTF-7 klasör desteği, 30 sn komut zaman aşımı) ve kurgusal tohum (`SeedSource`) adaptörleri; PDF, XLSX, CSV ve düz metin eklerinden metin çıkarma ve içerik adresli depolama.
  - Çoklu posta kutusu yönetimi (`/ayarlar/posta-kutulari`): Fernet/HKDF ile şifreli uygulama şifresi, bağlantı sınaması, `.env` kutusunu panele taşıma ve etkin/kapalı anahtarı.
  - Ayrıştırılamayan veya bozuk e-postalar için hoşgörülü çözümleme ve ham `.eml` ekiyle manuel incelemeye düşürme (ADR-021).
- **Kademeli karar motoru (M2 / ADR-013, ADR-018):**
  - SubQ (`subq-snap-1.2`) → Gemini (`gemini-3.5-flash-lite`) → insan kademeli yönlendirme motoru; sentetik test yarısında %97,3 departman doğruluğu, %1,5 otomatik hata, %10,8 inceleme, Gemini çağrılarında ~%78 azalma.
  - Gemini geçici erişilemezliğinde 20 sn bekleme bütçesi, 45 sn devre kesici ve en fazla 3 ertelemeden sonra insana düşürme (ADR-018).
- **Departman eklenti mimarisi ve Satın Alma ajanı (M4, M5 / ADR-014, ADR-015, ADR-016, ADR-019, ADR-020, ADR-025):**
  - Veritabanından yapılandırılabilir şirket profili, departmanlar ve konu türleri (`/ayarlar/departmanlar`), koddaki ajan eklentileriyle eşleşir; `import-linter` bağımlılık sözleşmeleri.
  - Satın Alma ajanı 5 konu türü (`new_quote`, `price_update`, `order_status_inquiry`, `supplier_complaint`, `purchase_request`), kaynak/aritmetik doğrulama (sentetik 30 belgede %98,7 alan doğruluğu, 0 işaretsiz yanlış tutar), tekrar teklif/revizyon tespiti, çalışma notu ve `FOR UPDATE` + `SAVEPOINT` tek yürütücü.
- **Yönetim paneli, canlı demo ve tanıtım sayfası (M3, M6 / ADR-012, ADR-022, ADR-023, ADR-026):**
  - Kurumsal tasarım diliyle React/Vite paneli (gelen kutusu, yönlendirme fişi, öneri onay/ret, denetim kaydı, posta kutuları, departman ayarları); FastAPI üzerinden tek süreçte sunum (`FLOWPILOT_PANEL_DIR`).
  - Anlık görüntü tabanlı canlı demo sıfırlama (`flowpilot demo build|reset`, `POST /api/demo/reset`).
  - `FLOWPILOT_PUBLIC_SITE` ile herkese açık tanıtım sayfası, `/kvkk` aydınlatma metni şablonu ve bal küplü/oran sınırlı pilot başvuru formu.
- **Yayına hazırlık:** MIT lisansı (`LICENSE`), çok aşamalı `Dockerfile` ve anahtarsız demo `docker-compose.yml`, eksiksiz `backend/.env.example`, `SECURITY.md`, İngilizce/Türkçe `README.md` ve CI Docker derleme işi.
