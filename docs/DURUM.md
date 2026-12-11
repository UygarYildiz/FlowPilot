# Durum — nerede kaldık?

> Her çalışma oturumunun sonunda güncellenir. Bu dosya **kısa** kalır (en fazla ~60 satır).
> Geçmiş burada birikmez: biten işler `gunluk/` ve `CHANGELOG.md`'ye gider.

**Son güncelleme:** 2026-12-11
**Aktif sürüm:** v1 — Çekirdek + Procurement ([kapsam](surumler/v1.md))
**Aşama:** **v1.0.0 yayında** (GitHub `main` + `v1.0.0` etiketi). M0–M5 bitti; M6'dan canlı yayın kaldı, yeri açık soru.
README'ye demo GIF'leri eklendi (2026-12-11). CHANGELOG `[1.0.0]`.
**Yığın:** ADR-009 — Python/FastAPI, PostgreSQL, React/Vite. Sınıflandırma: ADR-013 kademeli — SubQ `subq-snap-1.2` → Gemini `gemini-3.5-flash-lite` → insan.
**Uzak depo:** https://github.com/UygarYildiz/FlowPilot (`main`, CI: GitHub Actions)

## Son ölçüm (kademeli motor, test yarısı 74 e-posta, canlı, 2026-11-19)
Departman %97,3 (hedef ≥90) · otomatik yönlendirilenlerde hata %1,5 (≤5; 1 e-posta) · Procurement intent %100 (≥85)
· tüm intent %97,3 · çok departmanlı geri çağırma %100 · manuel inceleme %10,8. SubQ 58 e-postada karar verdi
(52 otomatik), Gemini 16'da (14 otomatik). Rapor: `backend/evals/results/routing-20261119-150223-cascade-*.md`.
Motor karşılaştırması ve tek otomatik hata (ev-107): `gunluk/2026-11.md`, ADR-013.

## Çıkarma ölçümü (30 belge, `quote-extract-v1`, Gemini, 2026-11-20)
Alan doğruluğu %98,7 (762 alan; hedef ≥90) · işaretsiz yanlış tutar 0 (hedef 0) · tutar doğruluğu %100 ·
teklif/değil %100 · yanlış alarm 10 (hepsi tuzaklardaki doğru işaretler). Hatalar yalnızca `lead_time_days`
boş bırakma (3 belge). Rapor: `evals/results/extraction-20261119-215718-*`.

## v1.0.0'da ne var (ayrıntı: CHANGELOG, ADR-017–027)
- Gerçek posta kutusu: panelden çoklu IMAP kutusu (Fernet ile şifreli, ADR-024), işleyici tek döngüde izler (IDLE, yeniden
  yükleme, süre sınırı); bozuk e-posta kaybolmaz (ADR-021); Gemini kesintisinde erteleme (ADR-018).
- Departmanlar ve şirket profili panelden (ADR-025); talimat Atlas tohumuyla birebir aynı (ölçüm geçerli).
- Onay gerçek etkili (ADR-027): düzenlenebilir öneriler + sürüm kontrolü, giden kutusu + SMTP (kip off/test/live, demoda off),
  Satın Alma → Kayıtlar + CSV, imzalı webhook. Ajan notu (ADR-020), tekrar teklif tespiti (ADR-019).
- Demo sıfırlama (ADR-022), panel API'den tek adreste (ADR-023), tanıtım + pilot başvuru formu (ADR-026), kurumsal tasarım
  (`docs/TASARIM.md`), Docker ile anahtarsız tek komut, İngilizce README, MIT.
- Kontroller (2026-12-01): 251 arka uç + 37 panel testi; ruff, pyright, lint-imports 5/5; temiz kopyada Docker Quick start.

## Sıradaki adım
1. **Kullanıcı kararı — canlı yayın gerekli mi, nerede?** Değerlendirme: portföy için GIF'ler + uyuyan demo yeter; 7/24 ancak
   gerçek pilotla. Seçenekler: Render ücretsiz (uyur, işleyici yok, DB dışarıda), GCP kredisi (~14.000 TL, **Şubat 2027'de biter**;
   e2-medium ~35–40 $/ay, sonra taşıma), Oracle ücretsiz (kapasite yok; Pay As You Go'ya yükseltme önerildi, kullanıcıda).
2. İsteğe bağlı: mülakat hazırlık belgesi (karar → ADR eşlemesi); politika belgeleriyle RAG (v1.1 adayı).

## Oracle Cloud (2026-12-11)
`eu-milan-1`, OCI CLI hazır; ağ `flowpilot-vcn` (22/80/443), SSH `~/.ssh/flowpilot_oci`. Sunucu açılamadı (kapasite); 11 Aralık
E2.1.Micro deneme döngüsü açtıysa `oci compute instance list`'te görünür. Web ve işleyici `attachments`'ı paylaşır → aynı makine.

## Açık sorular
- **Kişisel Gmail INBOX izleniyor (kullanıcı kararı: açık kalsın):** "Genel" kutusu tüm gelen kutusunu izler; yeni kişisel
  e-postalar SubQ'ya gider (Gemini'ye değil). Etiketle sınırlama önerildi. Dev DB'deki gerçek e-postalar (5 + Instagram)
  silinmedi; silme kullanıcı onayı ister. `backend/.env`'deki IMAP satırları yorumlu (panel kutusu kullanılıyor).
- **RAG (politika belgeleri, kaynak gösterme, ölçüm):** önerildi; zamanlama kullanıcıda (v1.1 adayı).
- **v1.1 adayları:** panelden kullanıcı yönetimi, model/gizlilik seçimi (yerel model), "Dene" düğmesi, hazır departman
  şablonları, Microsoft 365 OAuth, gelen webhook (n8n/Zapier ile e-posta alma), satın alma taslağından sipariş e-postası.
- Küçük kusurlar: demoda JSON içindeki tarihler kaymıyor (iç talep "istenen tarih geçmiş" uyarısı); kenar çubuğu altında
  "Demo verisini sıfırla" ile "Çıkış yap" bitişik; Windows'ta işleyici Ctrl+C'ye IDLE'da ~30 sn geç yanıt veriyor.
- Gerçek başvuru gelirse: `/kvkk` şablonunun hukuki gözden geçirilmesi ve ücretli, eğitimde kullanmayan model anahtarı.
- Çok kiracılık ve OAuth v1 dışında. Doğruluk yalnızca kurgusal veriyle ölçüldü.

## Notlar
- **Çalışma biçimi (kullanıcı kararı, şimdilik):** bütün kod Neon'da (`gemini-4-neon-medium`); Claude görev verir, denetler
  (kontrolleri yeniden çalıştırır, tarayıcıda dener), belge + commit yapar. Ekip masası `ekip/` (depoya girmez). İkisi aynı anda
  `pytest` çalıştırmaz. Neon `.env`'i ve DB'deki e-posta içeriklerini okumaz.
- Yerelde: `.claude/launch.json` (api :8000, panel :5173, app :8010 tek adres, api-demo ayrı demo DB, app-demo :8020 panel +
  `flowpilot_demo_gif` DB, GIF kaydı için; GIF'leri yeniden çekmek: `scripts/record-demo-gifs.mjs` başındaki adımlar). İşleyici Terminal sekmesinde
  `uv run --no-sync flowpilot worker` (çalışan `flowpilot.exe` kilitlediği için `--no-sync`). Demo hesaplar şifresi `flowpilot-demo`.
- Docker Desktop kapanınca DB testleri atlanır; bilgisayar yeniden başlayınca Docker'ı açıp API/işleyiciyi yeniden başlat.
- Gemini ücretsiz katmanına yalnızca kurgusal veri gönderilir (ADR-009). `.env` gitignore'da; gönderim kipi tanımsız = `off`.
- Geliştirme DB'si göçleri: `d6e7f8a9b0c1` (head). Demo anlık görüntüsü `seed/atlas/demo_snapshot.json` (yeni sütunlar eklendi).
- Aynı klasörde iki oturum çalışırsa `git add -A` yerine dosya adlarıyla eklenmeli.

## Engeller
- Yok.
