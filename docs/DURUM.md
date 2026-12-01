# Durum — nerede kaldık?

> Her çalışma oturumunun sonunda güncellenir. Bu dosya **kısa** kalır (en fazla ~60 satır).
> Geçmiş burada birikmez: biten işler `gunluk/` ve `CHANGELOG.md`'ye gider.

**Son güncelleme:** 2026-12-01
**Aktif sürüm:** v1 — Çekirdek + Procurement ([kapsam](surumler/v1.md))
**Aşama:** M0–M5 bitti. M5: Procurement Agent beş intent (ADR-015 `new_quote`; ADR-016 `price_update`,
`order_status_inquiry`, `supplier_complaint`, `purchase_request`). M6 1. parça sürüyor: işleyici (ADR-017) yazıldı,
gerçek posta kutusuyla denenmedi.
**Yığın:** ADR-009 — Python/FastAPI, PostgreSQL, React/Vite. Sınıflandırma: ADR-013 kademeli — SubQ `subq-snap-1.2` → Gemini `gemini-3.5-flash-lite` → insan.
**Uzak depo:** https://github.com/UygarYildiz/FlowPilot (`main`, CI: GitHub Actions)

## Son ölçüm (kademeli motor, test yarısı 74 e-posta, canlı, 2026-11-19)
Departman %97,3 (hedef ≥90) · otomatik yönlendirilenlerde hata %1,5 (≤5; 1 e-posta) · Procurement intent %100 (≥85)
· tüm intent %97,3 · çok departmanlı geri çağırma %100 · manuel inceleme %10,8. SubQ 58 e-postada karar verdi
(52 otomatik), Gemini 16'da (14 otomatik): Gemini çağrısı tek başına Gemini'ye göre ~%78 az.
Rapor: `backend/evals/results/routing-20261119-150223-cascade-*.md`. Tek otomatik hata ev-107: SubQ doğru ama
emin değildi (Satış %59); Gemini bu sefer Lojistik'i %85 ile ekledi (önceki çalıştırmada %60 → inceleme).
Gemini'nin güveni çalıştırmadan çalıştırmaya değişiyor.

## Çıkarma ölçümü (30 belge, `quote-extract-v1`, Gemini, 2026-11-20)
Alan doğruluğu %98,7 (762 alan; hedef ≥90) · işaretsiz yanlış tutar 0 (hedef 0) · tutar doğruluğu %100 ·
teklif/değil %100 · yanlış alarm 10 (hepsi tuzaklardaki doğru işaretler). Hatalar yalnızca `lead_time_days`
boş bırakma (3 belge; çalıştırmadan çalıştırmaya değişiyor). Rapor: `evals/results/extraction-20261119-215718-*`.
Set betikle üretilir (`scripts/make_extraction_set.py`); dev/test bölmesi yok, prompt ayarı yapılmadı.

## Motor karşılaştırması (özet; ayrıntı `gunluk/2026-11.md` 6–12, ADR-013)
Test yarısı: Gemini %97,3 / otomatik hata %0 / inceleme %12,2 · SubQ %95,9 / %0 / %29,7 · Clef-flash %71,6 · Clef %77,0.
150 e-posta: Gemini 4 yanlış otomatik, SubQ 0. SubQ kalibre (p 0,50–0,75 → %53 doğru); Gemini neredeyse hep ≥0,9 der.
Denenip bırakılanlar: "belirsiz" eşiğini gevşetmek, `typed-v3` (asıl + ek departman soruları).

## Kapanış planı (kullanıcı kararı 2026-12-01)
Projeyi kısa sürede GitHub'da yayınlanabilir hâle getirip kapatmak. Bütün kod Neon'da (`gemini-4-neon-medium`); Claude
orkestre eder, denetler, belge + commit. Sıra: (a) departmanlar 2. adım API → (b) **kurumsal tasarım dili** (arayüz "AI slop"
görünüyor) + panel yenileme + departman ekranı → (c) tanıtım sayfası + **pilot başvuru formu** (kullanıcı onayladı; dürüst
"pilot" dili, KVKK aydınlatma metni) → (d) GitHub hazırlığı: README, lisans (kullanıcıya sorulacak), Docker ile tek komut
kurulum, `.env.example`, güvenlik taraması → (e) CHANGELOG `v1.0.0`. "Dene" düğmesi ve yayın (Render) sonra.

## Sıradaki adım
Kullanıcı kararı: yayın sonraya; önce sistem gerçek posta kutusuyla kendiliğinden çalışmalı ("mail gelince tetiklensin").
1. **Yapıldı:** `flowpilot worker` (ADR-017): açık IMAP bağlantısı, IDLE ile anında tetiklenme (yoksa 60 sn yoklama),
   tur = içeri al → sınıflandır → ajanlar; `flowpilot latency` (kriter 10). Varsayılan: kutudaki mevcut e-postalara
   dokunmaz, yalnızca bağlandıktan sonra gelenler (UIDNEXT); geçmiş için `--since-days N`.
2. **Yapıldı:** test Gmail kutusu `.env`'de; giriş ve IDLE çalışıyor. Kutuda önceden 208 e-posta vardı (içeriğine
   bakılmadı) → mevcutlara dokunmama varsayılanı bu yüzden eklendi (gerçek posta Gemini'ye gitmesin).
3. **Canlı deneme bitti (4 e-posta, gerçek Gmail).** Gelişten karara / öneriye:
   teklif (PDF) 37 / 40 sn, SubQ %98 → kaydet + taslak · şikâyet 38 / 86 sn, SubQ %98 → yanıt taslağı (kayıt yok,
   uydurma yok; ajan turu 48,8 sn) · iç talep 349 sn, SubQ %65 → Gemini 503 (Google aşırı yük, ~4 dk yeniden deneme)
   → SubQ'ya düştü → `needs_review`, öneri yok · ödeme bildirimi 302 sn, SubQ %100 Finans (iç talebin arkasında bekledi).
   **Bulgu 2 → çözüldü (ADR-018):** Gemini bekleme bütçesi 20 sn (`llm_max_wait_seconds`; eval
   sınırsız); kademe ikinci görüş alınamazsa `ClassificationDeferred` → e-posta `received` kalır, `classify_pending`
   kuyruğu durdurmaz, `email.classification_deferred` denetim olayı sayılır, 3 ertelemeden sonra SubQ önerisiyle
   `needs_review`; devre kesici (45 sn); bekleyen iş varsa işleyici 300 yerine 60 sn bekler. Neon tasarımı onayladı.
   **Bulgu → çözüldü (ADR-019):** tekrar teklif tespiti (yalnızca Satın Alma paketi): `find_quote`
   aracı (kayıtlı + uygulanmamış `record_quote` önerileri), normalize teklif no, parmak izi (içerik), sadeleştirilmiş
   tedarikçi adı. Aynen tekrar → öneri yok; aynı no farklı içerik → revizyon uyarılı `record_quote`.
   **Gece kesintisi:** IMAP kopmalarında işleyici yeniden bağlandı; sonra DB bağlantısı kopunca çöktü. Düzeltildi:
   `pool_pre_ping`, işleyici DB hatasında bekleyip yeniden dener, kaldığı yer `mailbox_cursor` tablosunda
   (göç `5542274f50cf`), UID ancak e-posta işlenince ilerler.
   **2026-11-25:** yeniden başlatmada konum 209'dan devam etti, kapalıyken gelen 1 e-postayı işledi (çalışıyor).
   Ama bu **gerçek** bir e-postaydı (Instagram doğrulama): test kutusu kişisel kullanılan bir hesap. SubQ gördü
   (Gemini çağrılmadı), `needs_review`. Öneri: Gmail'de `adres+flowpilot@gmail.com` → "FlowPilot" etiketi filtresi,
   `FLOWPILOT_IMAP_FOLDER=FlowPilot`; işleyici yalnızca o etiketi izler. Kullanıcı kararı bekleniyor; dev DB'deki
   bu e-posta kullanıcı onayıyla silinmeli.
   **Ajan notu → yapıldı (ADR-020, kullanıcı onayı):** `AgentContext.note()`, `agent_run.note` (göç `c4a1d2e3f5b6`,
   dev DB'ye uygulandı), `agent.ran` `data.note`; panel (Neon) 0 önerili çalışmada nedeni gösteriyor. Çapraz incelendi.
   **Ayrıştırılamayan e-posta → yapıldı (ADR-021):** atlanmıyor; hoşgörülü çözümleme, olmazsa `parse_problem` + ham
   `.eml` eki, model çağrılmadan `needs_review` (göç `d7e8f9a0b1c2`, dev DB'ye uygulandı). Panel: Neon. Çapraz incelendi.
   Gmail etiketi kararı kullanıcıda ertelendi.
   **Demo sıfırlama → yapıldı (ADR-022):** `flowpilot demo build|reset`, `POST /api/demo/reset` (yalnızca
   `FLOWPILOT_DEMO_MODE=true` + yönetici), `GET /api/auth/config`; panel (Neon) düğme + giriş sayfası. Anlık görüntü
   `seed/atlas/demo_snapshot.json`: 15 seed e-postası (13 yönlendirildi, 2 inceleme), 6 öneri. Ayrı demo DB'sinde
   (`flowpilot_demo_build`, `.claude/launch.json` `api-demo`) API ile denendi: departman 403, yönetici 200 (~1,2 sn),
   onaylanan öneri sıfırlamayla `pending`e döndü, eşzamanlı ikinci istek 409. Panel görsel olarak demo API'siyle
   denenmedi (8000'de kullanıcının API'si açıktı; Vite vekili sabit 8000). Geliştirme DB'sinde `demo reset`
   çalıştırılmadı (gerçek e-postayı da siler).
4. **Yapıldı: paneli FastAPI'den sunma (ADR-023).** `FLOWPILOT_PANEL_DIR`, `api/panel.py`. Neon yazdı; Claude
   denetledi: 179 test, ruff, pyright, lint-imports temiz; eksik dosya 404 düzeltmesi doğrulandı; `.claude/launch.json`
   `app` (8010, `../frontend/dist`) ile tarayıcıda giriş → gelen kutusu → `/eposta/<id>` doğrudan açılış çalıştı.
5. **Yapıldı: panelden posta kutusu bağlama (ADR-024, kullanıcı kapsama aldı).** Açık kaynak, kurulum başına tek şirket,
   birden çok kutu; IMAP + uygulama şifresi (Fernet ile şifreli); `.env` kutusu salt-okunur geriye uyumlu; demo modunda kapalı.
   (1) arka uç `/api/mailboxes*` (göç `e1f2a3b4c5d6`), (2) panel `/ayarlar/posta-kutulari`, (3) `flowpilot worker` →
   `run_multi_worker`: tek döngü, etkin DB kutuları + `.env`, 30 sn'de yapılandırmayı yeniden okur, kutu başına geri çekilme,
   `last_checked_at/last_success_at/last_error`, `Email.source` = `imap` / `imap:<12 hex>`, UTF-7 klasör, IMAP komut süre
   sınırı 30 sn (`imap_timeout_seconds`). Hepsini Neon yazdı; Claude denetledi (sızdırma yolu, takılan test, süre sınırı
   bulguları), 192 test; yanıtsız sunucuya karşı gerçek soketle 2 sn'de zaman aşımı doğrulandı.
   **Açık:** kullanıcının işleyicisi 12:48'den beri eski kodla çalışıyor (yeniden başlatılmalı; kullanıcı onayı). Panelden
   gerçek bir kutu ekleyip uçtan uca deneme yapılmadı (şifreyi kullanıcı girer). Birden çok kutuda IDLE yok, 30 sn yoklama.
   **Yapıldı:** `.env` kutusunu panele taşı (`POST /api/mailboxes/import-env`, şifre yeniden girilmez) + satırda etkin/kapalı
   anahtarı; aynı `cursor_key`'de kapalı DB kutusu da `.env`'yi ezer. Canlı (gerçek Gmail, işleyici Terminal sekmesinde):
   taşı → bağlantı kopmadı; kapat 18:32:29 → 18:32:31 "izlemeden çıkarıldı"; aç → 18:33:02 yeniden bağlandı (IDLE).
   Kutu şimdi DB'de ve etkin. Not: Windows'ta işleyici Ctrl+C'ye IDLE beklemesinde ~30 sn geç yanıt veriyor (select
   kesilmiyor) → kısa bekleme dilimleriyle düzeltilmeli.
6. **Sürüyor: departmanlar ve şirket profili yapılandırılabilir (kullanıcı 2026-11-30 "şimdi başlayın"; ADR-025 yazılacak).**
   4 adım: (1) `department`, `department_intent`, `company_profile` tabloları + Atlas tohumu + kayıt defteri DB'den,
   ajanlar koddan eklenti; talimatlar profilden ama tohumla birebir aynı metin (ölçüm geçerli kalsın) — **yapıldı (ADR-025)**: Neon yazdı (göç `f2a3b4c5d6e7` + tohum,
   `core/departments.py`, `config_version` önbelleği, eval koddaki Atlas şablonuyla); Claude denetledi: 203 test (1 test
   düzeltildi), göç dev DB'ye uygulandı (4 departman, 17 intent; rotalar tanımlı; DB talimatı = şablon talimatı),
   `demo_snapshot.json`'a yeni 3 tablo eklendi (yapay zekâ yeniden çalıştırılmadı), commit;
   (2) düzenleme API'si **yapıldı** (`/api/settings/company`, `/api/departments*`; kilitli intent'ler, arşiv, sıralama, üst sınırlar,
   demo modunda açık; 211 test), (3) panel ekranı — kurumsal tasarım diliyle (`docs/TASARIM.md`): **Tur A yapıldı** (tasarım temeli, menü, giriş, `/ayarlar/departmanlar`;
   Inter uygulama içinden, `lucide-react`; 23 panel testi; tarayıcıda denendi), **Tur B yapıldı** (gelen kutusu tablosu + mobil, e-posta sayfası karar kartı,
   denetim tablosu, posta kutuları, eski tokenlar silindi; 23 panel testi; tarayıcıda denendi). Kalan küçük not: gelen kutusunda
   "Departman / Tür" etiketi dar sütunda kırılıyor. (4) şablonlar + "Dene" sonraya; (4) hazır şablonlar + "Dene". Neon modeli `gemini-4-neon-medium` (kullanıcı isteği).
7. **Yapıldı (ADR-026): tanıtım sayfası + pilot başvuru formu** (`FLOWPILOT_PUBLIC_SITE`, `/` oturumsuz → tanıtım, `/kvkk` şablon,
   `pilot_application` tablosu göç `a3b4c5d6e7f8` dev DB'ye uygulandı, IP saklanmaz, bal küpü, oran sınırı, yönetici listesi + silme).
   Neon yazdı; denetim: 220 + 28 test temiz; 🔧 `X-Forwarded-For`'a koşulsuz güven (oran sınırı atlatılıyor), tekrar başvuruda
   e-posta varlığı sızıyor, tanıtımda "değiştirilemez denetim kaydı" abartısı → Neon düzeltti, doğrulandı, commit.
8. **Yapıldı: GitHub'a hazırlık** — MIT `LICENSE`, `Dockerfile` + `docker-entrypoint.sh` (göç + boş DB'de demo anlık görüntüsü,
   anahtarsız `fake` model), compose `app`/`worker` profilleri (geliştirme `docker compose up -d` yalnızca DB), `.env.example` eksiksiz
   (testle), İngilizce README + Türkçe özet + Mermaid + ölçüm tablosu, `docs/images/` (yalnızca kurgusal demo), `SECURITY.md`, CI'da
   Docker derlemesi. 222 test. Not: demoda JSON içindeki tarihler kaymadığı için bir iç talep "istenen tarih geçmiş" uyarısı gösteriyor.
   14+ commit gönderilmedi (kullanıcı onayı).
9. **Sürüyor: onay gerçekten işlevsel (A–D, ADR-027 yazılacak).** A düzenlenebilir öneriler: Neon yazdı (`PATCH /api/proposals/{id}`,
   `original_payload`/`edited_by`/`edited_at` göç `b4c5d6e7f8a9`, `summarize`/`on_edit` kancaları, 5 düzenleyici; 227 + 33 test).
   Denetim 🔧: onay sürüm kontrolsüzdü → `Proposal.version` + `expected_version` + 409 (onay ve düzenleme); 229 + 34 test; göç dev
   DB'ye uygulandı; **A yapıldı, commit**. **B yapıldı (ADR-027):** giden kutusu (`outbound_email`, göç `c5d6e7f8a9b0` dev DB'ye
   uygulandı), işleyici gönderir, kip `off` varsayılan / `test` / `live`, demoda `off`, kutuya SMTP alanları, `expected_version` zorunlu;
   236 + 35 test; yerel SMTP sunucusuyla denendi (gerçek gönderim yok). Kullanıcının işleyicisi eski kodda → yeniden başlatılmalı.
   **C + D yapıldı:** Satın Alma → Kayıtlar (eklenti yönlendiricisi, CSV), imzalı webhook (göç `d6e7f8a9b0c1` dev DB'ye uygulandı),
   "Ynt:" düzeltmesi; 250 + 37 test. Sırada: README'yi yeni özelliklerle güncelleme, CHANGELOG `v1.0.0`, son denetim, push (onay).
10. Sonra: README/GIF (kullanıcı: sonra), CHANGELOG `v1.0.0`, yayın (Render: web + worker).
11. (İleride) Ajan sürümü değişince tamamlanmış `agent_run`'ları yeniden çalıştırma yolu yok. `decision-v2` denemesi.

## Açık sorular
- **Kullanıcı kararı (2026-12-01): onay gerçekten işlevsel olmalı, "ürün" ortaya koyuyoruz.** Plan (ADR-027 yazılacak): (A) öneriler
  onaydan önce düzenlenebilir (şema doğrulaması, denetimde ajan/insan farkı); (B) yanıt taslağı onaylanınca SMTP ile gerçekten gönderilir
  (giden kutusu tablosu + işleyici gönderir, tekrar yok; kip kapalı/test/canlı, test kipinde belirlenen adrese, demoda kapalı; aynı
  yazışma başlıkları); (C) Satın Alma kayıtları ekranları; (D) imzalı "öneri uygulandı" webhook'u. GitHub hazırlığından sonra, README en son.
- **Politika belgeleriyle RAG (kullanıcı sorusu 2026-12-01, karar bekleniyor):** yönetici departman başına politika belgesi
  yükler → pgvector (mevcut PostgreSQL) → ajanın salt-okunur "politikalarda ara" aracı → taslakta kaynak gösterme + sayı
  kontrolü politika metnini de kapsar → 20–30 soruluk ölçüm (doğru bölüm ilk 3'te, iddia kaynakla destekli). Öneri: Tur B'den
  sonra, README'den önce (3 adım) ya da v1.1.
- **Kişisel Gmail INBOX izleniyor (kullanıcı kararı 2026-12-01: açık kalsın):** "Genel" kutusu tüm gelen kutusunu izliyor; yeni
  kişisel e-postalar SubQ'ya gidiyor (Gemini'ye değil; hiçbir departmana uymayan → inceleme). Etiketle sınırlama önerildi.
  Dev DB'deki gerçek e-postalar (5 + Instagram) silinmedi; silme kullanıcı onayı ister.
- **Tanıtım sayfası + pilot başvuru formu (kullanıcı onayladı, kapanış planında (c)):** demo yayınına sade bir tanıtım sayfası ve
  "pilot programına başvur" formu (KVKK aydınlatma metni, kayıt + e-posta bildirimi); kod açık kalır. Gerçek başvuru gelirse
  ücretli, eğitimde kullanmayan model anahtarı zorunlu.
- **Kurulabilir sürüm (v1.1):** departman yapılandırması başladı (kullanıcı 2026-11-30); kalanlar demodan sonra: panelden kullanıcı yönetimi, tek komutla Docker kurulumu + README, gizlilik/model seçimi (ücretsiz Gemini'ye
  gerçek posta gitmesin; isteğe bağlı yerel model). Doğruluk yalnızca kurgusal veriyle ölçüldü.
- Canlı demonun barındırılacağı yer: ADR-009 Render diyor; kullanıcı yayını gerçek posta denemesinden sonraya bıraktı.
- Çok kiracılık (her şirket kendi hesabı) ve "Google ile bağla" (OAuth) v1 dışında kalır.
- Panel dili Türkçe yapıldı (ADR-012); kullanıcı İngilizce isterse `frontend/src/lib/text.ts` + sayfalar çevrilir.
- Değerlendirme setine kullanıcının da (Claude dışında) birkaç gerçekçi e-posta eklemesi ölçümü daha güvenilir yapar.

## Notlar
- 86a0f88 yarım M6 işini (`worker.py`, `imap.py`) yanlışlıkla push etmişti, bb36c86 geri aldı; tamamlanmış hâli
  ADR-017 commit'inde. Aynı klasörde iki oturum çalışırsa `git add -A` yerine dosya adlarıyla eklenmeli.
- Panel yerelde: `.claude/launch.json` (api :8000, panel :5173). Demo hesaplar `uv run flowpilot users demo`, şifre `flowpilot-demo`.
- Tarayıcı denemeleri geliştirme veritabanını değiştirdi (1 e-posta kapatıldı, 1 düzeltildi, 1 rota kapatıldı). Sıfırlama komutu yok (M6).
- Kullanıcıya her oturum sonunda `ILERLEME.md` sade dille güncellenir (ADR-011); Stop/pre-commit kontrolü ister.
- Gemini ücretsiz katmanına yalnızca kurgusal veri gönderilir (ADR-009). `.env` gitignore'da.
- Docker Desktop kapanınca DB testleri atlanır (yerelde); `docker compose up -d` gerekir. DB `localhost:5433`.
  Bilgisayar yeniden başlayınca Docker açılmıyor → panel girişi "sunucu hatası" (2026-11-25). İşleyici de yeniden başlatılmalı.
- IMAP: Gmail'e giriş ve IDLE gerçek sunucuda doğrulandı; e-postanın uçtan uca işlenmesi henüz gerçek kutuda görülmedi.
- Commit edilmemiş: mevcutlara dokunmama, kaldığı yerden devam, DB kesintisine dayanıklılık (göç `5542274f50cf`,
  dev DB'ye uygulandı) + Neon'un 4 düzeltmesi: commit b1125f1. Gemini dayanıklılığı (ADR-018) commit 458b870; tekrar teklif (ADR-019) 151 test, Neon doğruladı.
- **Ekip masası:** `ekip/` (depoya girmez, `.git/info/exclude`). **Kullanıcı kararı (2026-11-26, şimdilik): bütün
  geliştirme Neon'da (arka uç dahil); Claude görev verir, kodu okur, kontrolleri yeniden çalıştırır, dener; belgeler
  ve commit Claude'da** (PROTOKOL §2 güncellendi). İkisi aynı anda `pytest` çalıştırmaz (test DB çakışır). Neon `.env`'i ve DB'deki e-posta içeriklerini okumaz. `ekip.py` 2026-11-26'da sağlamlaştırıldı.
- Geliştirme DB'si (2026-11-20): göç `b3e23afd5d95` uygulandı. M4'teki geçici deneme ajanının çalışması ve 3 önerisi
  silindi (denetim olayları duruyor); gerçek ajan çalıştı: Anadolu ve Özkan teklifleri + SAT-2026-031 taslağı onaylı.
  2. parça: göç `b7f029c4be61`; 4 boş `agent_run` silinip ajan yeniden çalıştı; şikâyet yanıtı onaylı, diğer
  üç öneri (fiyat güncellemesi, sipariş durumu yanıtı, iç talep) kullanıcı için bekliyor.
- `flowpilot agents`: açık rotalarda ajanları çalıştırır; Satın Alma ajanı modeli `FLOWPILOT_LLM_PROVIDER`'dan alır.
- `backend/.env`: `FLOWPILOT_DECISION_ENGINE=cascade`, `FLOWPILOT_LLM_PROVIDER=gemini` (önceden `fake`); `SUBQ_API_KEY` dolu.
  Kademeli kararla paneldeki fiş tarayıcıda görülmedi (geliştirme DB'sinde bekleyen e-posta yoktu).

## Engeller
- Yok.
