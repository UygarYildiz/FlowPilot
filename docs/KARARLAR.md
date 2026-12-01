# Kararlar (ADR)

> Mimari ve kapsamı etkileyen her karar buraya yeni bir kayıt olarak eklenir. Kayıtlar silinmez ve yeniden yazılmaz:
> bir karar değişirse yeni bir ADR yazılır, eskisinin durumu "Yerini ADR-00X aldı" olur.

Şablon:
```
## ADR-00X: Başlık
**Tarih:** YYYY-AA-GG · **Durum:** Kabul edildi | Yerini ADR-00Y aldı
**Bağlam:** Neden bir karar gerekti?
**Karar:** Ne seçtik?
**Sonuçlar:** Neyi kazanıyoruz, neyden vazgeçiyoruz?
```

---

## ADR-001: Departman departman artırımlı geliştirme
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** Proje dört departman ve tam bir panel içeriyor; hepsini birden yapmak uzun sürer ve yarım kalma riski yüksek.
**Karar:** Her sürüm bir departmanı canlıya alır. Sıra: v1 Çekirdek + Procurement, v2 Finance, v3 Sales & Orders, v4 Logistics. Uygulama yayındayken bir sonraki departman eklenir.
**Sonuçlar:** Her sürüm kendi başına çalışan, gösterilebilir bir ürün olur. Buna karşılık çekirdek ilk sürümde sağlam kurulmalı, sonradan departman başına yeniden yazılmamalı.

## ADR-002: İlk sürüm çekirdeği tam kurar
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** Çekirdeği departman departman büyütmek her sürümde temelin yeniden yazılmasına yol açar.
**Karar:** v1; e-posta girişi, Decision Engine, merkezi inbox, onay akışı ve denetim kaydını içerir. Sonraki sürümler yalnızca departman modülü ekler.
**Sonuçlar:** v1 daha uzun sürer; sonraki sürümler hızlanır.

## ADR-003: Decision Engine ilk günden tüm departmanları tanır
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** Yalnızca Procurement yayında olsa da gerçek bir inbox'a fatura ve sevkiyat e-postaları da gelir.
**Karar:** Decision Engine dört departmanı da sınıflandırır. Ajanı olmayan departmanın e-postası o departmanın inbox'ına düşer ve manuel işlenir.
**Sonuçlar:** Her yeni departman, var olan bir inbox'a ajan eklemek anlamına gelir. Sınıflandırma doğruluğu v1'den itibaren dört departman için ölçülür.

## ADR-004: Departman sözleşmesi v1'de tanımlanır
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** Genişletilebilirlik ancak yeni departmanın çekirdeğe dokunmadan eklenebilmesiyle kanıtlanır.
**Karar:** Bir departmanın sağladıkları (kategoriler/intent'ler, ajan, araçlar, yetkiler, onay kuralları) v1'de bir sözleşmeyle tanımlanır. v2 bu sözleşmenin sınavıdır; çekirdeğe dokunmak gerekirse sözleşme yeni bir ADR ile düzeltilir.
**Sonuçlar:** v1'de ek tasarım işi; sonraki departmanlarda öngörülebilir ekleme.

## ADR-005: Her sürümde regresyon ölçümü
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** Yeni departman eklemek eski departmanların yönlendirme doğruluğunu bozabilir.
**Karar:** Kurgusal e-postalardan oluşan bir değerlendirme seti tutulur ve her departmanla büyür. Bir sürüm, önceki departmanların doğruluğu düşmeden yayına alınır. Sonuçlar CHANGELOG'a yazılır.
**Sonuçlar:** Her sürümde değerlendirme seti hazırlama işi; karşılığında ölçülebilir kalite.

## ADR-006: Proje belgeleri ve güncellik kuralları
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** Proje büyüdükçe nerede kalındığı, neden öyle yapıldığı ve sistemin nasıl çalıştığı kaybolmamalı.
**Karar:** Durum, yol haritası, mimari, kararlar, günlük ve changelog ayrı dosyalarda tutulur (kurallar CLAUDE.md'de). Kod değiştiğinde DURUM.md'nin güncellenmesi iki kontrolle zorlanır: Claude Code Stop hook'u ve git pre-commit hook'u.
**Sonuçlar:** Her oturumun sonunda birkaç dakikalık belge güncellemesi; karşılığında her oturum kaldığı yerden başlar.

## ADR-007: E-posta girişi adaptör arkasında; v1'de seed + IMAP
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** Demo herkese açık olacak ve tekrarlanabilir olmalı; ama sistemin gerçek e-postayla da çalıştığı gösterilmeli. Gmail API OAuth onayı ve sağlayıcıya bağımlılık getirir.
**Karar:** Giriş bir adaptör arayüzü arkasında durur. v1'de iki adaptör: kurgusal e-postaları gönderen seed/simülasyon adaptörü (demo) ve IMAP adaptörü. Gmail API / Microsoft 365 sonraki sürümlere kalır.
**Sonuçlar:** Demo dış hesaba bağlı değil ve sıfırlanabilir. Yeni kaynak eklemek yeni adaptör yazmaktır; çekirdek değişmez.

## ADR-008: LLM bir arayüz arkasında; testlerde deterministik sahte model
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** CI'da her push'ta gerçek LLM çağırmak pahalı ve sonuçları değişken; sağlayıcı da sonradan değişebilir.
**Karar:** Decision Engine ve ajanlar modele yalnızca bir arayüz üzerinden ulaşır. Testler ve CI, kayıtlı cevaplar döndüren deterministik sahte modelle çalışır. Gerçek modelle değerlendirme her sürüm öncesi elle çalıştırılır. Sağlayıcı seçimi yığın ADR'sinde yapılır.
**Sonuçlar:** CI hızlı ve ücretsiz; sağlayıcı değiştirmek tek modülü etkiler. Buna karşılık sahte modelin kayıtlı cevapları bakım ister.

## ADR-009: Teknoloji yığını
**Tarih:** 2026-11-18 · **Durum:** Kabul edildi
**Bağlam:** v1'e başlamak için backend, veritabanı, kuyruk, frontend, LLM ve barındırma seçilmeli. Ölçütler: AI/otomasyon ilanlarıyla uyum, az hareketli parça, belge işleme gücü, düşük maliyet.
**Karar:**
- **Backend:** Python 3.12, FastAPI, Pydantic (v2), pydantic-settings. Paketler `uv` ile yönetilir.
- **Veritabanı:** PostgreSQL; SQLAlchemy 2 + Alembic.
- **İş kuyruğu:** PostgreSQL üzerinde (`SKIP LOCKED`, ör. procrastinate). Ayrı Redis yok.
- **Frontend:** React + TypeScript + Vite; TanStack Query; Tailwind. Paketler `npm` ile.
- **LLM:** Google Gemini API (`google-genai` SDK), ücretsiz katman. Model adı ortam değişkeninden okunur; somut model M2'de değerlendirme setiyle seçilir. ADR-008'deki arayüzün arkasındadır.
- **Ajan yapısı:** Agent çatısı yok; akış kendi kodumuzda, LLM yapılandırılmış çıktı (JSON şeması) ile çağrılır.
- **Belge okuma:** pdfplumber (PDF), openpyxl/pandas (XLSX, CSV).
- **Ek depolama:** geliştirmede yerel disk, canlıda S3 uyumlu depolama (Cloudflare R2); arayüz arkasında.
- **Kalite:** pytest, import-linter (MIMARI.md bağımlılık kuralları), ruff, pyright; frontend'de vitest.
- **Yerel geliştirme:** Docker Compose (PostgreSQL). **CI:** GitHub Actions. **Barındırma:** Render (web servisi + worker + PostgreSQL), `render.yaml` ile.
**Sonuçlar:**
- Gemini ücretsiz katmanı geliştirme ve denemeyi bedava yapar. Bedeli: istek/dakika ve günlük sınırlar (değerlendirme setleri yavaş çalıştırılır, canlı demoda yeni işlem sınırlanır) ve ücretsiz katmanda gönderilen içeriğin Google tarafından ürün geliştirmede kullanılabilmesi. Bu yüzden ücretsiz katmana yalnızca kurgusal veri gönderilir; IMAP ile gerçek posta kutusu bağlanırsa ücretli katman gerekir.
- Sağlayıcı değişirse yalnızca `llm/` altındaki uygulama değişir.
- Redis olmadığı için tek veritabanı yedeklenir; kuyruk yükü büyürse yeni ADR ile ayrı kuyruğa geçilir.

## ADR-010: Departmanlar bir bileşim kökünde kayıt defterine bağlanır
**Tarih:** 2026-11-19 · **Durum:** Kabul edildi
**Bağlam:** Decision Engine departmanların intent listesine ihtiyaç duyar, ama çekirdek departman paketlerini import edemez (MIMARI.md kural 1). Departmanlar bir yerde kayıt defterine eklenmeli.
**Karar:** Sözleşme (`Department`, `Intent`, `DepartmentRegistry`) çekirdekte durur. Departman paketleri yalnızca bu sözleşmeyi import eder ve bir `DEPARTMENT` tanımı dışa verir. Çekirdeğin dışındaki `flowpilot/bootstrap.py` departmanları açık bir listeyle kayıt defterine ekler; CLI ve API kayıt defterini oradan alır. Otomatik keşif (paket tarama, entry point) kullanılmaz.
**Sonuçlar:** Yeni departman = yeni paket + `bootstrap.py`'de bir satır + import-linter kural 2 listesine bir satır; çekirdek değişmez. Açık liste, hangi departmanların etkin olduğunu tek bakışta gösterir. Bedeli: kaydı unutulan bir departman sessizce devre dışı kalır (kayıt defteri testi dört departmanı doğrular).

## ADR-011: Kullanıcı için sade ilerleme belgesi
**Tarih:** 2026-11-19 · **Durum:** Kabul edildi
**Bağlam:** Teknik belgeler (DURUM, MIMARI, günlük) güncel olsa da proje sahibi ilerlemeyi takip etmekte zorlanıyor ve projeden koptuğunu söyledi.
**Karar:** Kök dizinde `ILERLEME.md`: teknik olmayan dille sistemin bugün ne yaptığı (örnekle), yol haritasında nerede olunduğu, son en fazla 3 oturum, sıradaki adım, kullanıcıdan beklenen kararlar ve küçük bir sözlük. ADR-006'daki Stop ve pre-commit kontrolleri artık `docs/DURUM.md` ile birlikte bu dosyayı da ister. Oturum sonu mesajları da aynı sade dille yazılır (CLAUDE.md).
**Sonuçlar:** Her oturumda birkaç dakikalık ek yazım; karşılığında proje sahibi teknik belgeleri okumadan güncel kalır.

## ADR-012: Panel oturumu, geçerli karar ve panel dili
**Tarih:** 2026-11-19 · **Durum:** Kabul edildi
**Bağlam:** M3 paneli için giriş, yetki ve "e-postanın şu anki yönlendirmesi" tanımı gerekiyordu. Panel dili için kullanıcıdan karar gelmedi.
**Karar:**
- Giriş: argon2 şifre özeti + Starlette `SessionMiddleware` ile imzalı çerez (yalnızca kullanıcı kimliği; 12 saat, `SameSite=Lax`, canlıda `Secure`). Panel ve API aynı kökenden sunulduğu için CSRF belirteci şimdilik yok; ayrı kökene geçilirse eklenir.
- Kararlar silinmez. `Email.current_decision_id` geçerli kararı gösterir; düzeltme yeni bir manuel karar ekler ve `Correction` kaydı açar (değerlendirme setine aday). Her rotanın kendi durumu (`open`/`done`) vardır.
- Panel dili Türkçe; tüm sabit metinler `frontend/src/lib/text.ts` ve sayfa bileşenlerinde, departman/intent adları API'den gelir. İngilizce gerekirse çeviri bu noktalardan yapılır.
**Sonuçlar:** Basit ve test edilebilir oturum; düzeltme geçmişi kaybolmaz. Bedeli: liste sorguları `current_decision_id` işaretçisinin güncel tutulmasına bağlı (`decide` ve `correct_routes` dışında karar ekleyen kod bunu da yapmalı).

## ADR-013: Kademeli sınıflandırma — önce karar modeli (SubQ), emin değilse Gemini
**Tarih:** 2026-11-19 · **Durum:** Kabul edildi
**Bağlam:** Karar modelleri (Cloudflare Clef, clef-flash, SubQ Snap 1.2) Gemini ile karşılaştırıldı (150 e-posta, dev/test bölmesi). İki Clef modeli elendi (test yarısında departman %72–77). SubQ, 150 e-postada Gemini kadar isabetli (%96,7 / %96,0), kalibre (p ≥ 0,9 → %100 doğru) ve hiç kendinden emin yanılmadı (Gemini 4). Ama tereddütünü dürüst bildirdiği için incelemeye iki kat fazla gönderiyor (%28 / %13). "Belirsiz" eşiğini gevşetmek ve `typed-v3` soru tasarımı bu farkı kapatmadı.
**Karar:** `FLOWPILOT_DECISION_ENGINE=cascade`: SubQ (`typed-v2`) önce bakar; emin değilse (incelemeye gidecekse) Gemini (`decision-v1`) bakar; o da emin değilse insan. SubQ "hiçbir departman değil" diyor ve güveni ≥ 0,95 ise Gemini çağrılmaz (ilgisiz e-posta her iki motorda da incelemeye gider). Kararın `model` alanı kararı veren son motoru yazar; gerekçe ve `raw_output` iki motorun da görüşünü taşır. Tek motorlu ayarlar (`llm`, `subq`, `clef`) kalır.
**Sonuçlar:** Kayıtlı ölçümler üzerindeki hesapta Gemini çağrıları ~%72 azalır, inceleme Gemini kadar (%13) kalır, yanlış otomatik yönlendirme 4 → 3. Erişilemezlik: SubQ yanıt vermezse Gemini karar verir; SubQ tereddüt edip Gemini yanıt vermezse SubQ önerisiyle insana gider; ikisi de yanıt vermezse e-posta sonra yeniden denenir. Bedeli: iki sağlayıcı ve iki eşik/soru setinin ayrı bakımı. Kesin sonuç gerçek ölçümle raporlanır (DURUM/günlük).

## ADR-014: Ajan sözleşmesi, öneri yaşam döngüsü ve tek yürütücü
**Tarih:** 2026-11-19 · **Durum:** Kabul edildi
**Bağlam:** M4 (v1 kapsamı 3.3–3.4, başarı kriteri 7): departman ajanları öneri üretir, insan onaylar, onaylanan tam bir kez uygulanır; reddedilen hiç uygulanmaz. Ajanlar veriyi doğrudan değiştirmez (MIMARI.md kural 3).
**Karar:**
- Sözleşme (`core/registry.py`): `Department.agent` (`handle(AgentContext) → [ProposalDraft]`) ve `Department.proposal_types` (`ProposalType`: anahtar, etiket, pydantic veri şeması, `requires_approval`, `apply(ApplyContext, payload)`). Ajanlı departmanın en az bir öneri tipi olmalı. `AgentContext` salt veridir (e-posta, ek metinleri, kendi rotası); veritabanı oturumu içermez. Araçlar (`tools`) M5'te eklenir.
- Çekirdek tablolar: `AgentRun` (rota başına bir tane, tekil `route_id`; `running → succeeded | failed`, başarısız olan yeniden çalıştırılabilir) ve `Proposal` (`pending → approved → executed`, `pending → rejected`, uygulama hatasında `failed`, yeniden denenebilir).
- Ajan çıktısı tamamen doğrulanır (bilinmeyen tip ya da şemaya uymayan veri → çalıştırma `failed`, hiçbir öneri kaydedilmez). `idempotency_key` = rota + tip + kanonik veri özetidir ve tekildir: aynı öneri iki kez kaydedilmez.
- **Tek yürütücü** `core/proposals.execute`: satırı `SELECT … FOR UPDATE` ile kilitler; yalnızca `approved` ya da `failed` öneriyi uygular, `executed` ise hiçbir şey yapmaz. `apply` bir SAVEPOINT içinde, durum değişikliğiyle aynı işlemde çalışır: ya ikisi birden kalıcı olur ya hiçbiri. `apply`'a `idempotency_key` verilir (dış sistem yazımları için; v1'de yalnızca FlowPilot'un kendi tabloları).
- Ret gerekçe ister. `requires_approval=False` tipler oluşturulunca sistem adına onaylanıp hemen uygulanır.
- E-posta durumu: bekleyen öneri varsa `awaiting_approval`, kalmayınca `routed`. Rotanın kapanması (işlendi) kullanıcıdadır.
- Denetim kaydı: `agent.ran`, `agent.failed`, `proposal.created/approved/rejected/executed/failed` e-postanın olayları olarak yazılır (`data.proposal_id`). Panelde yöneticiye tüm sistemin denetim kaydı ekranı.
**Sonuçlar:** Kriter 7 kilit + durum kontrolü + aynı işlem ile kanıtlanır. Bedeli: `apply` yalnızca veritabanına yazdığı sürece "tam bir kez" garantilidir; dış sisteme yazan bir `apply` (v1 dışı) `idempotency_key`'i karşı tarafta kullanmalıdır.

## ADR-015: Procurement Agent — teklif çıkarma, sayı doğrulama, araçlar ve karşılaştırma
**Tarih:** 2026-11-20 · **Durum:** Kabul edildi
**Bağlam:** M5 (v1 kapsamı 3.6–3.7, kriter 4–5): teklif belgesinden alan çıkarma, uydurulmuş sayı olmaması, aynı talebe gelen tekliflerin karşılaştırılması. Ajan veritabanına yazamaz (ADR-014) ama karşılaştırma için kayıtlı teklifleri okuması gerekir.
**Karar:**
- **Araçlar (sözleşmeye ek):** `Department.tools` = `Tool(name, description, fn(session, **kwargs))`. Çekirdek ajana `AgentContext.tools` (bir `ToolBox`) verir; her çağrı bir SAVEPOINT içinde çalışır ve sonunda geri alınır: araç yazsa bile kalıcı olmaz. Araçlar düz veri döndürür (ORM nesnesi değil).
- **Çıkarma:** generatif model (Gemini, `LLMClient`) şemalı çıktı üretir: tedarikçi, teklif no, talep no, para birimi, geçerlilik, satırlar (kod, ürün, miktar, birim, birim fiyat, satır tutarı, teslim süresi), ara toplam, KDV, genel toplam. Belgede yazmayan alan boş bırakılır; model hesap yapmaz. Ajanın modeli bileşim kökünde tembel kurulur (`llm_factory`).
- **Doğrulama (deterministik, modelden bağımsız):** (1) **kaynak kontrolü:** her sayı belge metninde geçmeli (TR `1.234,56` ve EN `1,234.56` biçimleri); geçmeyen "kaynakta yok" diye işaretlenir; (2) miktar > 0; (3) miktar × birim fiyat = satır tutarı, satırlar = ara toplam, ara toplam + KDV = genel toplam (0,01 tolerans); (4) para birimi belli mi; (5) ürün kodu demo kataloğunda mı (uyarı). Hiçbir değer düzeltilmez ya da uydurulmaz; işaretlenir ve panelde gösterilir. Kriter 5 "işaretsiz geçip yanlış çıkan tutar" olarak ölçülür.
- **Tablolar** Satın Alma paketinin kendisindedir (`procurement_supplier`, `procurement_quote`, `procurement_quote_line`, `procurement_purchase_draft`); çekirdek bilmez. Göç ortamı departman modellerini ayrıca içe aktarır.
- **Öneri tipleri (1. parça):** `record_quote` (teklifi kaydet) ve `purchase_draft` (aynı talepte en az iki tedarikçi varsa: ürün başına en düşük birim fiyat, sabit demo kuruyla TRY'ye çevrilerek; teslim süresi ve geçerlilik gerekçede). Seçim kullanıcınındır. Diğer intent'ler (`price_update`, yanıt taslakları, `purchase_request`) 2. parçada.
- **Ölçüm:** `evals/extraction/` altında betikle üretilen ≥30 teklif belgesi (PDF/XLSX/CSV, farklı düzenler, bilinçli tuzaklar) ve beklenen alanlar; `flowpilot eval extraction`.
**Sonuçlar:** Sayıların doğruluğu modele değil kaynak metne ve aritmetiğe dayanır. Bedeli: taranmış görüntü (OCR yok) ve kaynakta farklı yazılmış sayılar (ör. "1,62" yerine "1.62") için kaynak kontrolü ikinci biçimi de tanır; tanımadığı biçim yanlış "kaynakta yok" uyarısı üretebilir (güvenli taraf).

## ADR-016: Satın Alma ajanı 2. parça — fiyat güncellemesi, yanıt taslakları, iç talep
**Tarih:** 2026-11-20 · **Durum:** Kabul edildi
**Bağlam:** v1 kapsamı 3.6'nın kalan intent'leri. Yanıt taslağı serbest metindir (çıkarmadan farklı olarak model metin *yazar*); e-posta gönderilmez (kapsam 3.6). Fiyat güncellemesi "mevcut tedarikçi fiyatlarıyla fark" ister.
**Karar:**
- **`price_update` → `update_supplier_prices`:** model fiyat listesini çıkarır (kod, ürün, birim, belgedeki eski fiyat, yeni fiyat, geçerlilik başlangıcı). Önceki fiyat önce kayıtlardan (`known_prices` aracı: tedarikçinin kayıtlı fiyat listesi, yoksa aynı koddaki son teklif satırı, aynı para biriminde), yoksa belgedeki eski fiyattan alınır; kaynağı yazılır. Onaylanınca `procurement_supplier_price` tablosuna yeni fiyatlar yazılır.
- **`order_status_inquiry` / `supplier_complaint` → `reply_draft`:** önce e-postadaki referanslar (PO-, SAT-, teklif no) düzenli ifadeyle bulunur ve `find_records` aracıyla kayıtlarda aranır; model özet, öncelik önerisi (+gerekçe) ve yanıt taslağı yazar. Talimat: kayıtta olmayan tarih/tutar/söz verme yok; kayıt yoksa "kontrol edip dönüş yapacağız". Doğrulama: taslaktaki her sayı e-postada ya da bulunan kayıtlarda geçmeli; geçmeyen `warning` olarak işaretlenir. Onay yalnızca taslağı `procurement_reply_draft`'a kaydeder; **gönderim yoktur** (v1).
- **`purchase_request` → `create_purchase_request`:** talep eden, birim, masraf merkezi, en geç tarih, gerekçe ve kalemler (kod, açıklama, miktar, birim) çıkarılır; miktar kaynak kontrolünden geçer, kod katalogda aranır. Onaylanınca `procurement_purchase_request` kaydı açılır ve talep numarası (`SAT-<yıl>-<sıra>`, 101'den başlar) verilir.
- Kaynak kontrolü ve `Issue` yapısı 1. parçayla ortaktır (`validation.py`).
**Sonuçlar:** Dört yeni intent kayıtlı sahte model cevaplarıyla testlidir; ayrı ölçüm seti yok (kriter 4–5 tekliflere aittir). Bedeli: yanıt taslağının üslubu ve doğruluğu modele bağlıdır; sayı kontrolü yalnızca rakamları yakalar (ör. "yarın" gibi söz vermeleri yakalamaz), bu yüzden taslak her zaman insan onayından geçer ve gönderilmez.

## ADR-017: Sürekli çalışan işleyici; yeni e-posta IMAP IDLE ile tetiklenir
**Tarih:** 2026-11-20 · **Durum:** Kabul edildi
**Bağlam:** Çekme, sınıflandırma ve ajan üç ayrı, elle çalıştırılan komuttu; sistem kendiliğinden çalışmıyordu. Kullanıcı: ürün olması için posta kutusu bağlanınca gelen e-posta otomatik işlenmeli. Kriter 10: gelişten öneriye p95 ≤ 60 sn. ADR-009 zaten Render'da ayrı bir worker öngörüyordu. Seçenekler: (a) zamanlanmış yoklama (cron, her N dk), (b) sürekli açık IMAP bağlantısı + IDLE (sunucu yeni e-postayı anında bildirir), (c) Gmail API push (Pub/Sub) — v1 kapsamı dışı, Gmail'e bağlar.
**Karar:** (b), yoklama yedeğiyle.
- `ImapMailbox` (`core/ingestion/sources/imap.py`): tek açık bağlantı, `readonly` SELECT ve `BODY.PEEK` (posta kutusu değişmez). İlk turda son N gün; kayıtlı e-postalar yalnızca `Message-ID` başlığı indirilerek atlanır. Sonra yalnızca son görülen UID'den büyükler. UIDVALIDITY değişirse baştan tarar. `EmailSource` arayüzünü karşılar; giriş servisi ve tekrar önleme aynen kullanılır.
- Varsayılan olarak kutuda zaten duran e-postalara dokunulmaz (ilk bağlantıda UIDNEXT'ten başlar); geçmişi işlemek açık seçimdir (`--since-days`). Bağlanan gerçek bir kutunun eski postası istemeden modele gitmesin diye (2026-11-20 ekleme).
- Kaldığı yer (UIDVALIDITY + son UID) `mailbox_cursor` tablosunda saklanır; yeniden başlayınca oradan devam eder, kapalıyken gelenler kaybolmaz. UID ancak e-posta işlenince ilerler. Veritabanı erişilemezse (`OperationalError`) işleyici çökmez, bekleyip yeniden dener (2026-11-21 ekleme, gece kesintisinden sonra).
- `wait`: sunucu IDLE destekliyorsa RFC 2177 IDLE (en çok `FLOWPILOT_IMAP_IDLE_SECONDS`, 300 sn); yoksa `FLOWPILOT_IMAP_POLL_SECONDS` (60 sn) bekleyip yoklar. IDLE yalnızca gecikmeyi düşürür; doğruluk her turdaki UID aramasına dayanır.
- `flowpilot worker` (`worker.py`): tur = içeri al → `classify_pending` → `run_pending_agents`, sonra bekle. Bekleme süresi dolunca da tur atılır: model erişilemediği için `received` kalanlar böylece yeniden denenir. Bağlantı hatasında artan aralıkla (5 sn → 5 dk) yeniden bağlanır.
- `flowpilot latency`: gelişten (Date başlığı) ilk karara ve ilk öneriye süreler; ortanca/p95.
**Sonuçlar:** Tek posta kutusu (v1 tek şirket); panelden posta kutusu bağlama ve birden çok kutu sonraya. İşleyici tek süreçtir; iki tane çalışırsa tekrar önleme ve `agent_run` tekilliği çift kaydı önler ama model çağrısı boşa yapılabilir. Bedeli: imaplib IDLE'ı desteklemediği için (Python 3.12) IDLE elle yazıldı; tamponda kalmış bir bildirim en kötü bekleme süresi sonunda yakalanır. Geliş zamanı gönderenin `Date` başlığıdır (kaba ölçü). Gerçek bir sunucuyla (Gmail) henüz denenmedi.

## ADR-018: Model geçici erişilemezse kısa bekle, ertele, sonra insana
**Tarih:** 2026-11-26 · **Durum:** Kabul edildi
**Bağlam:** Canlı denemede Gemini 7 kez 503 döndü; istemcinin yeniden denemeleri işleyicinin turunu ~4 dk bloke etti, arkadaki e-posta da bekledi ve kademe (ADR-013) e-postayı hemen insana düşürdü. Neon (ikinci göz) ilk öneriye üç itiraz etti: ikinci motor yokken kuyruk durmamalı, bekleyen iş varken işleyici uzun beklememeli, deneme sayısı kalıcı olmalı.
**Karar:**
- `GeminiClient(max_wait_seconds)`: toplam bekleme bütçeyi aşacaksa beklemeden `LLMUnavailableError`. Varsayılan 20 sn (`FLOWPILOT_LLM_MAX_WAIT_SECONDS`); değerlendirme komutları sınırsız.
- Kademe: birinci emin değil + ikinci erişilemez → `ClassificationDeferred(fallback)`. `LLMUnavailableError`'ın alt sınıfı değildir ("motor yok, kuyruğu durdur" anlamına gelmesin). Devre kesici: ikinci erişilemeyince 45 sn yeniden çağrılmaz (aynı turdaki e-postalar ayrı ayrı beklemesin).
- `classify_pending`: ertelenen e-posta `received` kalır, `email.classification_deferred` denetim olayı yazılır (sayaç; göç yok, panelin "Geçmiş"inde görünür, yeniden başlatmada kaybolmaz), kuyruk sürer. `FLOWPILOT_CLASSIFY_MAX_DEFERRALS` (3) ertelemeden sonra yedek kararla (`needs_review`) karar verilir. Değerlendirmede erteleme yok: yedek karar sayılır.
- İşleyici: ertelenen ya da model yüzünden duran iş varsa 300 sn IDLE yerine `FLOWPILOT_WORKER_RETRY_SECONDS` (60) bekler.
**Sonuçlar:** Gemini kesintisinde e-posta ~3 dk içinde ya otomatik karar alır ya insana gider; diğer e-postalar beklemez. Veritabanı hatası (`OperationalError`) sınıflandırma ve ajan döngülerinde yutulmaz, işleyiciye çıkar (Neon doğrulaması). Bilinen sınır: kesinti sırasında 45 sn içinde art arda yeni e-posta gelirse bekleyen e-posta Gemini'ye yeniden sorulmadan erteleme hakkını tüketip insana gidebilir (kayıp yok). Bedeli: her yeniden denemede SubQ yeniden çağrılır (e-posta başına en fazla 3 ek çağrı); ajanlar için deneme sayacı yok (rota bir sonraki turda yeniden denenir).

## ADR-019: Satın Alma ajanında tekrar teklif tespiti
**Tarih:** 2026-11-26 · **Durum:** Kabul edildi
**Bağlam:** Canlı denemede zaten kayıtlı bir teklif (TK-2611-07) yeni bir e-postayla tekrar geldi; ajan yeniden `record_quote` ve yeni bir `purchase_draft` önerdi. Onaylansa teklif iki kez kaydedilir, karşılaştırmada çift sayılırdı. Tedarikçiler aynı teklifi hatırlatma olarak ya da farklı kişilere tekrar gönderebilir.
**Karar (yalnızca `departments/procurement/`, çekirdeğe dokunmadan):**
- Salt-okunur `find_quote` aracı: aynı numaralı teklifler hem `procurement_quote`'ta hem uygulanmamış `record_quote` önerilerinde (bekleyen, onaylanıp uygulanacak, uygulanamamış) aranır. Teklif no harf/rakam dışı karakterler atılarak karşılaştırılır.
- İçerik parmak izi: para birimi, talep no, geçerlilik, ara toplam/KDV/toplam ve satırlar (kod ya da kodsuzsa açıklama, miktar, birim, fiyat, tutar, termin; sıradan bağımsız). Tedarikçi adı ve teklif no dışında.
- Aynı no + aynı parmak izi → **tekrar**: `record_quote` önerilmez (tedarikçi adı model tarafından farklı çıkarılmış olsa bile). Aynı tedarikçi (şirket ekleri atılmış, Türkçe harf duyarlı küçültme) + aynı no + farklı içerik → `record_quote` "revizyon olabilir" uyarısıyla önerilir. Aynı e-postadaki ikinci kopya da elenir. Numarasız teklifte tespit yapılmaz.
- `purchase_draft` yalnızca o talepte yeni ya da revize teklif varsa üretilir; revize teklif gelince aynı tedarikçinin (normalize ad + no) eski teklifi karşılaştırmadan çıkar.
**Sonuçlar:** Tasarım ve uygulama Neon (ikinci göz) incelemesinden geçti; ad/no normalizasyonu ve geçerlilik/termin/KDV/talep no'nun parmak izine girmesi onun önerisi. Bedeli: tümü tekrar olan e-postada ajan 0 öneri döndürür ve panel nedenini göstermez (ajan notu çekirdek değişikliği ister, kullanıcıya soruldu). Ad sadeleştirme farklı şirket türlerini (ör. "X A.Ş." / "X Ltd.") aynı sayar; bu yalnızca revizyon uyarısını etkiler, tekrar kararı içerik eşitliğine dayanır.

## ADR-020: Ajan çalışma notu (çekirdek sözleşme eki)
**Tarih:** 2026-11-26 · **Durum:** Kabul edildi
**Bağlam:** ADR-019'dan sonra ajan bazı e-postalarda bilerek 0 öneri döndürüyor (aynen tekrar teklif, teklif olmayan belge, ajanın işi olmayan konu türü). Panel yalnızca "ajan çalıştı" gösteriyordu; inceleyen kişi ajanın neden bir şey önermediğini bilemiyordu. Kullanıcı çekirdek değişikliğini onayladı (ADR-004 gereği soruldu).
**Karar:**
- `AgentContext.note(text)`: ajan çalışma notu bırakır. Notlar `AgentContext.notes` listesinde birikir (karşılaştırmaya girmez); boşluklar sadeleşir, aynı not bir kez yazılır. `Agent.handle` imzası değişmedi (`list[ProposalDraft]`); not isteğe bağlıdır, mevcut ajanlar etkilenmez.
- Çekirdek başarılı çalışmada notları `"; "` ile birleştirip `agent_run.note`'a (göç `c4a1d2e3f5b6`, 500 karakterde kesilir) ve `agent.ran` denetim olayının `data.note`'una yazar (not yoksa anahtar yok). Başarısız çalışma yeniden denenince not sıfırlanır. API: `agent_runs[].note`.
- Panel (Neon): başarılı ama 0 önerili çalışmada "Ajan öneri üretmedi: <not>" (not yoksa yalnızca "Ajan öneri üretmedi"); önerili çalışmada not küçük açıklama olarak; olay geçmişi notu zaten gösteriyordu.
- Satın Alma ajanı notları: konu türü için iş yok; belgede fiyat listesi / teklif bulunamadı; aynı e-postada ikinci kopya; aynen tekrar teklif (kayıtlı ya da onay bekliyor); okunabilir metin yok.
**Seçenekler:** `handle()`'ın `AgentResult(drafts, note)` döndürmesi daha açık bir sözleşme olurdu ama her ajanı ve testi değiştirirdi; bağlam üzerinden not, departman koduna isteğe bağlı ve geriye uyumlu bir ek.
**Sonuçlar:** Notlar ajanın kendi metnidir; ajan hata verirse not değil `error` yazılır. Not yalnızca açıklamadır, akışı (durum, öneri) değiştirmez.

## ADR-021: Ayrıştırılamayan e-posta kaybolmaz, insana gider
**Tarih:** 2026-11-26 · **Durum:** Kabul edildi
**Bağlam:** İşleyici ayrıştırılamayan bir e-postayı yalnızca raporlayıp atlıyordu (UID ilerlediği için bir daha gelmiyordu): e-posta sessizce kayboluyordu. En olası neden tanınmayan karakter seti (`get_content()` → `LookupError`). Öneri Neon'dan geldi; tasarımı da Neon eleştirdi.
**Karar:**
- `rfc822.parse_rfc822` hoşgörülü: metin parçası çözülemezse baytlar bildirilen (tanınıyorsa) ya da UTF-8 karakter setiyle `errors="replace"` çözülür; bozuk başlık boş sayılır; bozuk kodlanmış ek atlanır; bozuk HTML'de çıkan kadarı alınır. Uyarılar `email.received` olayına `data.parse_warnings` olarak yazılır, e-posta normal akıştan geçer.
- Bütün metin alanları `clean()`'den geçer: surrogate karakterler (ham 8-bit başlık) ve NUL atılır; PostgreSQL ikisini de reddedip kaydı düşürürdü (Neon'un bulgusu).
- `parse_or_fallback`: ayrıştırma yine başarısızsa (`compat32` ile başlıklar, RFC 2047 çözülerek) ya da gövdenin görünür karakterlerinin %15'inden fazlası okunamıyorsa ya da kimden/konu/Message-ID'nin hiçbiri yoksa kayıt `parse_problem` ile oluşur ve ham e-posta `ham-eposta.eml` (`message/rfc822`) eki olarak saklanır. IMAP'in iki yolu da bunu kullanır; atlama listesi kalktı.
- `email.parse_problem` (göç `d7e8f9a0b1c2`) doluysa `decide()` modeli **çağırmaz**: `needs_review`, karar veren `system`, gerekçe "e-posta ayrıştırılamadı: …". Bozuk içerik ve olası gerçek posta modele gitmez. API: `EmailDetail.parse_problem`.
- Panel (Neon): e-posta sayfasında uyarı kutusu ve ham ekin indirme bağlantısı; geçmişte "Bazı karakterler okunamadı".
**Seçenekler:** Kısmi çözümlemeyi de insana göndermek; Neon'la birlikte reddedildi: birkaç bozuk karakter yönlendirmeyi bozmaz, eşik büyük bozulmayı yakalar.
**Sonuçlar:** Hiçbir e-posta atlanmaz; en kötü durumda ham hâliyle "İnsan baksın"a düşer. %15 eşiği ölçümle değil sezgiyle seçildi.

## ADR-022: Canlı demo anlık görüntüden sıfırlanır
**Tarih:** 2026-11-26 · **Durum:** Kabul edildi
**Bağlam:** v1 §3.5 ve kriter 11: demo hesabı ve "demo verisini sıfırla" düğmesi. §8: demoda seed e-postalar önceden işlenmiş gelmeli; her sıfırlamada model çağırmak hem yavaş hem maliyetli olurdu, model yanıtları da çalıştırmadan çalıştırmaya değişiyor.
**Karar:**
- `flowpilot demo build`: ayrı ve her seferinde baştan kurulan bir veritabanında (`demo_build_database_url`, ana DB ile aynıysa reddeder; geliştirme DB'sinde gerçek posta var) seed içeri alınır, sınıflandırılır, ajanlar çalışır; veri tabloları `seed/atlas/demo_snapshot.json`'a yazılır (depoya girer). Öneriler bekliyor hâlinde: ziyaretçi onaylar.
- Dışa/içe aktarma PostgreSQL düzeyinde ve departmandan bağımsız: tablolar katalogdan (`alembic_version`, `app_user`, `mailbox_cursor` hariç), dışa `json_agg`, içe `json_populate_recordset`. Sıra yalnızca NOT NULL yabancı anahtarlara göre; boş bırakılabilir anahtarlar (email ↔ decision döngüsü) önce NULL, sonra birincil anahtarla `UPDATE`. Diziler en büyük kimliğe eşitlenir.
- Sıfırlama (`flowpilot demo reset --yes`, `POST /api/demo/reset`): tek işlem; danışma kilidi (`pg_try_advisory_xact_lock`, doluysa 409); `TRUNCATE` → yükle → zaman damgaları `now() - snapshot.created_at` kadar kaydırılır (demo hep taze görünür) → ek dosyaları seed klasöründen sha256 ile depoya → demo kullanıcıları → `demo.reset` denetim olayı. Hesaplar ve oturumlar kalır.
- Uç yalnızca `FLOWPILOT_DEMO_MODE=true` iken var (yoksa 404) ve yalnızca yöneticiye açık. Demo modunda `flowpilot worker` çalışmaz (sıfırlamayla yarış). `GET /api/auth/config` (oturumsuz): `demo_mode`, `demo_accounts` (demo ya da geliştirme ortamı); giriş sayfası demo hesaplarını yalnızca bunda gösterir. `UserOut.demo_mode`.
- Panel (Neon): kenar çubuğu alt bloğunda "Demo verisini sıfırla", onay penceresi, sonuç bildirimi.
**Seçenekler:** Her sıfırlamada seed'i kayıtlı model yanıtlarıyla yeniden işlemek (kayıt/oynatma katmanı, kod değişince bozulur); `pg_dump`/`psql` (sunucuda araç ve yetki ister). İkisi de reddedildi.
**Sonuçlar:** Sıfırlama modelsiz, hızlı ve belirlenimli. Bedeli: şema değişince anlık görüntü yeniden üretilmeli; bunu yakalamak için depodaki anlık görüntü güncel göçlere yüklenerek test edilir (Neon'un önerisi). JSON içindeki tarihler kaymaz. Tasarımın beş noktası Neon'un eleştirisinden (dizi eşitleme, tarih kaydırma, 409, işleyici, giriş sayfası).

## ADR-023: Panel, API ile aynı adresten sunulur
**Tarih:** 2026-11-26 · **Durum:** Kabul edildi
**Bağlam:** Canlıda tek bir web hizmeti olacak (ADR-009, Render). Geliştirmede panel Vite'ta (:5173) çalışıp `/api`'yi 8000'e aktarıyor; yayında ayrı bir statik site ve CORS/çerez ayarı istemeden panelin aynı kökenden gelmesi gerekiyor.
**Karar:** `FLOWPILOT_PANEL_DIR` doluysa `create_app()` derlenmiş paneli (`frontend/dist`) `/` altında sunar (`api/panel.py`, `mount_panel`); boşsa (varsayılan) hiçbir şey değişmez. Kendi işleyicisiyle (`Mount("/")`): `/api/*` ve `/health` önce gelir, bilinmeyen `/api/*` her yöntemde JSON 404 kalır; dosya varsa o dosya, yoksa uzantısız yollar `index.html` (SPA), `assets/` altı ve uzantılı eksik dosyalar 404. `assets/` (Vite'ın özetli adları) bir yıl `immutable`, `index.html` önbelleksiz. Dizin dışına çıkma (`..`, kodlanmış, ters eğik çizgi, NUL, Windows mutlak yolu) 404. Ayar dolu ama `index.html` yoksa uygulama açılırken durur.
**Seçenekler:** Starlette `StaticFiles(html=True)`: SPA yollarında (`/giris`, `/eposta/<id>`) 404 verir ve dosya türüne göre önbellek ayırmaz; ayrı statik site + CORS: iki hizmet ve çerez ayarı. İkisi de reddedildi.
**Sonuçlar:** Kodu Neon yazdı (yeni çalışma biçimi: Neon geliştirir, Claude denetler). Claude'un denetimi bir hata buldu: eksik dosyada 200 HTML dönüyordu (yeni sürümden sonra açık kalmış eski sekme JS yerine HTML alıp bozulurdu); Neon düzeltti. Son parçasında nokta olan bir SPA yolu açılırsa 404 alır; bugünkü yolların hiçbiri öyle değil.

## ADR-024: Posta kutuları panelden bağlanır (IMAP + uygulama şifresi, şifreli saklama)
**Tarih:** 2026-11-26 · **Durum:** Kabul edildi (3 adım yapıldı)
**Bağlam:** Kullanıcı panelden posta kutusu bağlamayı kapsama aldı (önceden v1 "Sonrası"). Proje açık kaynak/portfolyo: isteyen kendi sunucusuna kurup ayar dosyasıyla uğraşmadan, esnek ve kolayca yapılandırabilmeli. Bugün tek kutu `.env`'den okunuyor.
**Karar:**
- Kurulum başına tek şirket (çok kiracılık yok), **birden çok kutu** (`mailbox` tablosu, göç `e1f2a3b4c5d6`; `host+username+folder` tekil). Yönetici ekler, düzenler, sınar, siler; `.env` kutusu listede salt-okunur görünür ve çalışmaya devam eder.
- Bağlantı IMAP + uygulama şifresi (OAuth yok: Google uygulama kaydı ve incelemesi ister, yalnızca Gmail'le çalışır). Hazır sağlayıcılar: Gmail, Yandex, iCloud, Diğer.
- Şifre Fernet ile şifreli saklanır (`core/crypto.py`); anahtar `FLOWPILOT_ENCRYPTION_KEY`, yoksa `secret_key`'den HKDF-SHA256 (geliştirme dışında açılışta uyarı). Anahtar değişirse çökmez: "şifre okunamadı, yeniden girin". Şifre hiçbir yanıtta, logda, denetim olayında yer almaz.
- Kayıtlı şifre yalnızca kayıtlı sunucu/port/kullanıcıyla kullanılır: sınamada ya da PATCH'te bunlar değişirse yeni şifre zorunlu (denetimde bulunan sızdırma yolu).
- `/api/mailboxes*` yalnızca yönetici; demo modunda 404 (herkese açık demoda keyfî sunucuya bağlanma ve şifre saklama yok). `mailbox` demo anlık görüntüsünden dışlanır. Denetim olayları `mailbox.created|updated|deleted|tested`.
- Adımlar: (1) arka uç, (2) panel ekranı, (3) işleyici — hepsi yapıldı.
- İşleyici (3. adım): iş parçacığı yerine **tek döngü** (`run_multi_worker`): SQLAlchemy oturumu iş parçacığı güvenli değil ve sınıflandırma + ajanlar zaten tek yerde sırayla çalışmalı. Tek kutuda IDLE korunur; birden çok kutuda 30 sn'de bir yoklanır (kriter 10: ≤60 sn). Yapılandırma `worker_reload_seconds` (30) aralıkla yeniden okunur: eklenen başlar, silinen/kapatılan durur, değişen yeniden bağlanır. Kutu başına üstel geri çekilme (5 → 300 sn); bir kutunun hatası diğerlerini durdurmaz. Her IMAP komutu `imap_timeout_seconds` (30) ile sınırlı: tek döngüde yanıtsız bir sunucu bütün kutuları kilitlemesin (denetim bulgusu). `Email.source`: `.env` kutusu `imap`, DB kutusu `imap:<id'nin 12 hex'i>` (≤32).
- `.env` kutusu "Panele taşı" (`POST /api/mailboxes/import-env`) ile DB'ye alınır (şifre yeniden girilmez); aynı `cursor_key`'de **etkin ya da kapalı** bir DB kutusu `.env` kutusunu ezer, böylece panelden kapatmak bağlantıyı gerçekten keser (DB kutusu silinirse `.env` yeniden devreye girer, silme penceresi uyarır). Klasör adları IMAP değiştirilmiş UTF-7 + tırnaklama (`format_imap_folder`).
**Sonuçlar:** Kodu Neon yazdı, Claude denetledi. Bedeli: sunucuda şifreli de olsa üçüncü taraf posta şifresi tutuluyor; anahtarın güvenliği kurulumu yapana kalır (README'de anlatılacak).

## ADR-025: Departmanlar ve şirket profili yapılandırılabilir (koddan veritabanına)
**Tarih:** 2026-12-01 · **Durum:** Kabul edildi (4 adım; 1. adım yapıldı)
**Bağlam:** Proje açık kaynak; her şirketin departmanları farklı. Departmanlar ve konu türleri (intent) `departments/*` paketlerinde kodda, yapay zekâ talimatındaki şirket bilgisi ("Atlas Endüstri") `decision/prompt.py` ve `typed.py`'de sabitti. Kullanıcı 2026-11-30'da "şimdi başlayın" dedi. Çekirdek sözleşme değişikliği (ADR-004).
**Karar:**
- Tablolar `company_profile` (tek satır: ad, kısa ad, açıklama, iç alan adları, `config_version`), `department` (`key` değişmez, ad, açıklama, renk, sıra, `archived_at`), `department_intent` (`(department_key, key)` tekil, etiket, açıklama, örnekler, sıra, `archived_at`). Göç `f2a3b4c5d6e7` Atlas'ın 4 departmanını, 17 intent'ini ve şirket profilini tohumlar (uygulama koduna bağımlı olmayan sabit veri; yeniden başlatmada silinen departman geri gelmez).
- Kayıt defteri veritabanından kurulur (`core/departments.load_registry`); koddaki eklentiler (ajan, öneri tipleri, araçlar) bileşim kökünde aynı `key`'le bağlanır (`bootstrap.get_plugins`). `core` → `departments` yasağı korunur. Arşivlenmiş departman/intent sınıflandırmaya girmez ama geçmiş kayıtlarda adı çözülür.
- Tazeleme: `company_profile.config_version` sayacı; API her istekte, işleyici her turda tek satırlık sorguyla kontrol eder, değişince kayıt defteri ve sınıflandırıcı yeniden kurulur (yeniden başlatma yok).
- Talimatlar şirket profilinden üretilir; Atlas tohumuyla metin bugünküyle **karakter karakter aynı** (sabit metne karşı iki test: koddaki şablon ve veritabanı), böylece ADR-013 ölçümleri geçerli kalır. Türkçe ek yardımcıları (`dative_tr`, `genitive_tr`) şirket adına göre ek üretir.
- Değerlendirme (`flowpilot eval routing`) koddaki Atlas şablonunu kullanır; veritabanındaki düzenlemelerden etkilenmez.
- Demo anlık görüntüsü yeni tabloları içerir: demo sıfırlanınca departmanlar Atlas'a döner.
- Adımlar: (1) veri + kayıt defteri ✅, (2) düzenleme API'si, (3) panel ekranı, (4) hazır şablonlar ve "Dene".
**Seçenekler:** Departmanları bir ayar dosyasında (YAML) tutmak: panelden düzenleme olmaz. İlk açılışta koddan tohumlamak: eşzamanlı açılışta yarış ve silinen departmanın geri gelmesi riski. İkisi de reddedildi.
**Sonuçlar:** Kodu Neon yazdı, Claude denetledi (203 test, göç geliştirme veritabanına uygulandı, veritabanı talimatı şablonla aynı). Bedeli: tohum verisi göçte ve `departments/*` şablonunda iki kopya; ayrışmayı sabit talimat testleri yakalar.

## ADR-026: Herkese açık tanıtım sayfası ve pilot başvuru formu
**Tarih:** 2026-12-01 · **Durum:** Kabul edildi
**Bağlam:** Kullanıcı projeyi yalnızca açık kaynak olarak değil, sitede canlı demo ve "başvuru" usulüyle sunmak istedi (CV'de ürün düşüncesini göstermek). Mimari kurulum başına tek şirket olduğu için başvuranlara yönetilen ayrı kurulum açılabilir.
**Karar:**
- `FLOWPILOT_PUBLIC_SITE=true` iken oturumsuz `/` tanıtım sayfası, oturumlu `/` gelen kutusu; kapalıyken davranış değişmez. Dürüst dil: "açık kaynak · pilot programı / erken erişim"; uydurma müşteri, logo, fiyat yok; ölçümler "kurgusal veri setiyle" notuyla.
- `pilot_application` tablosu (göç `a3b4c5d6e7f8`): yalnızca formdaki alanlar + onay metni sürümü + durum; IP ve tarayıcı bilgisi saklanmaz. `POST /api/pilot-applications` yalnızca açık sitede; bal küpü ve 24 saat içindeki tekrar başvuru sessizce `200` (bot ve e-posta varlığı sızmasın); bellek içi oran sınırı (istemci başına saatte 5) yalnızca `request.client.host` ile — `X-Forwarded-For` okunmaz, ters vekilde uvicorn `--proxy-headers --forwarded-allow-ips` kullanılır.
- Yönetici "Pilot başvuruları" ekranı: durum, kalıcı silme (KVKK silme hakkı); denetim olayları kişisel veri içermez. Demo sıfırlaması başvurulara dokunmaz (`EXCLUDED_TABLES`).
- `/kvkk` aydınlatma metni **şablondur**; veri sorumlusu ve iletişim ayarlardan, boşsa "[Doldurulmalı]"; başında hukuki gözden geçirme notu kalır.
**Sonuçlar:** Kodu Neon yazdı; Claude denetimi 3 bulgu (XFF ile oran sınırı atlatma, e-posta varlığı sızıntısı, abartılı tanıtım ifadeleri) buldu, düzeltildi. Gerçek bir başvuru gelirse gerçek e-posta işlemeden önce ücretli, eğitimde kullanmayan model anahtarı ve hukuki metin gerekir.

## ADR-027: Onay gerçek etki doğurur: düzenlenebilir öneriler ve giden kutusu üzerinden SMTP gönderimi
**Tarih:** 2026-12-01 · **Durum:** Kabul edildi (A–D yapıldı)
**Bağlam:** "Onayla ve uygula" yalnızca FlowPilot veritabanına yazıyordu; dışarıya hiçbir şey gitmiyor, öneri onaydan önce değiştirilemiyordu. Kullanıcı: "demo değil, bir ürün ortaya koyuyoruz".
**Karar:**
- **Düzenleme (A):** bekleyen öneri `PATCH /api/proposals/{id}` ile düzenlenir; tipin şemasıyla yeniden doğrulanır; ilk hâl `original_payload`; `ProposalType.summarize`/`on_edit` kancalarıyla özet ve deterministik kontroller yeniden hesaplanır, ajanın kaynak-sayı uyarıları temizlenir. `Proposal.version` ile iyimser kilit: onay ve düzenleme `expected_version` taşır, uyuşmazsa 409 (onaylayan, görmediği hâli onaylayamaz).
- **Gönderim (B):** `ProposalType.external_effect`. `reply_draft`'ın `apply`'ı e-postayı göndermez, aynı işlemde `outbound_email` giden kutusuna yazar; işleyici her turda `FOR UPDATE SKIP LOCKED` ile alır, SMTP'yi DB kilidi dışında süre sınırlı gönderir, hatada üstel geri çekilir, N denemede `failed`. Takılı `sending` kayıtları zaman aşımıyla yeniden kuyruğa döner: **en az bir kez** teslim; kararlı `Message-ID` (`<proposal-{id}@alan>`) alıcı tarafında tekrarı ayıklamaya yarar.
- Gönderim kipi `FLOWPILOT_OUTBOUND_MODE` = `off` (varsayılan) | `test` (bütün e-postalar `OUTBOUND_TEST_RECIPIENT`'a, konu `[TEST → asıl alıcı]`) | `live`; demo modunda her zaman `off`. Dışarıya etki eden onayda `expected_version` zorunlu; onay penceresi gerçek alıcıyı gösterir.
- Gönderen kutu: e-postanın geldiği kutu (`Email.source`); kutuya SMTP alanları, hazır sağlayıcılar (Gmail/Yandex 465 SSL, iCloud 587 STARTTLS); `smtp_host`/`smtp_port` değişince şifre yeniden girilir (ADR-024 kuralı). Yazışma başlıkları `In-Reply-To`/`References`; başlıklarda CR/LF reddedilir. Denetim olaylarına içerik yazılmaz.
**Seçenekler:** `apply` içinde doğrudan SMTP: işlem geri alınırsa gönderilmiş e-posta geri alınamaz, reddedildi. Tam bir kez teslim: SMTP'de mümkün değil; en az bir kez + kararlı Message-ID seçildi.
**Sonuçlar:** Kodu Neon yazdı; Claude denetimi iki bulgu yakaladı (sürüm kontrolsüz onay; e-posta gönderen onayda sürümün zorunlu olması). Yerel SMTP hata ayıklama sunucusuyla uçtan uca denendi; gerçek e-posta gönderilmedi. "Ynt:"/"Cvp:"/"AW:" önekleri tanınır.
- **Kayıtlar (C):** departman eklentisi kendi salt-okunur yönlendiricisini bildirir (`DepartmentPlugin.router_factory(PluginApiDeps)`); bileşim kökü gerçek bağımlılıkları enjekte edip bağlar — `core` Satın Alma'yı, `departments` `flowpilot.api`'yi bilmez. `/api/procurement/*` (teklifler, taslaklar, talepler, fiyat listesi, yanıtlar + gönderim durumu, kaynak e-posta ve onaylayan), CSV (UTF-8 BOM, `;`, formül enjeksiyonu korumalı); panelde "Satın Alma → Kayıtlar".
- **Webhook (D):** `FLOWPILOT_WEBHOOK_URL`/`SECRET`; `proposal.executed` ve `email.routed` (gövde yok) giden kutusu yaklaşımıyla `webhook_delivery` kuyruğundan; HMAC-SHA256 imza + zaman damgası (5 dk pencere); yalnızca https (geliştirmede localhost), çözümlenen özel/yerel IP reddi her gönderimde yeniden yapılır, yönlendirme izlenmez; demoda kapalı. Kalan risk: doğrulama ile bağlantı arasındaki DNS değişimi (adres yalnızca sunucu ayarından girilebildiği için kabul edildi).
