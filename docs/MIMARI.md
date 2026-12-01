# Mimari

> Bu belge **bugün var olan** sistemi anlatır. Henüz yazılmamış parçalar yalnızca "Planlanan" bölümünde durur
> ve kod yazıldıkça yukarı taşınır. Bir bileşen değiştiğinde bu belge aynı commit'te güncellenir.

**Son güncelleme:** 2026-11-20 (M5: Satın Alma ajanı)

## Var olan
Yığın: ADR-009. M0 (iskelet), M1 (e-posta girişi), M2 (karar), M3 (panel), M4 (onay akışı) ve M5 (Satın Alma ajanı) var.

| Bileşen | Yer | Ne yapar |
|---|---|---|
| API | `main.py`, `api/` | FastAPI. `api/routes.py`: `/api/auth/*` (giriş/çıkış/me; oturumsuz `config`: `demo_mode`, `demo_accounts`), `/api/demo/reset` (ADR-022), `/api/counts`, `/api/emails` (liste: tümü / inceleme / departman, arama), `/api/emails/{id}` (ayrıntı + geçmiş), ek indirme, `correction`, `dismiss`, `/api/routes/{id}/done`, `/api/proposals/{id}/approve|reject|retry`, `/api/audit` (yönetici). Liste görünümleri: tümü / inceleme / onay (`approval`) / departman. İmzalı oturum çerezi (`SessionMiddleware`, ADR-012). Yalnızca HTTP katmanı; iş kuralları `core/workflow.py`'de. |
| Panel sunumu | `api/panel.py` | ADR-023: `FLOWPILOT_PANEL_DIR` doluysa derlenmiş paneli `/` altında sunar (SPA geri dönüşü, `assets/` uzun önbellek, `index.html` önbelleksiz, eksik dosya ve dizin dışı 404, bilinmeyen `/api/*` JSON 404). Boşsa kapalı; geliştirmede Vite. |
| Webhook | `core/webhooks.py` | ADR-027 D: `proposal.executed`, `email.routed` → `webhook_delivery` kuyruğu → işleyici imzalı (HMAC) gönderir; https + özel IP reddi her gönderimde. |
| Satın Alma kayıtları | `departments/procurement/api.py` | Eklenti yönlendiricisi (`router_factory`), `/api/procurement/*` salt-okunur + CSV; panel `ProcurementRecords.tsx`. |
| Giden kutusu | `core/outbound.py` | ADR-027: dışarıya etki eden önerinin `apply`'ı `outbound_email`'e yazar; `worker` `process_outbound_queue` ile SMTP gönderir (SKIP LOCKED, süre sınırı, üstel geri çekilme, takılı `sending` kurtarma, kararlı Message-ID); kip `off`/`test`/`live` (`effective_outbound_mode`, demoda `off`). |
| Posta kutuları | `core/mailboxes.py`, `core/crypto.py`, `api/mailboxes.py` | ADR-024: `Mailbox` kayıtları (çoklu), Fernet ile şifreli uygulama şifresi, CRUD ve bağlantı sınaması (`imap.test_connection`), hazır sağlayıcılar; yalnızca yönetici, demo modunda kapalı; `.env` kutusu salt-okunur listelenir. `worker.run_multi_worker` etkin bütün kutuları (+ `.env`) tek döngüde izler, yapılandırmayı 30 sn'de yeniden okur, durum alanlarını yazar; IMAP komut süre sınırı 30 sn; klasör adları UTF-7 (`imap.format_imap_folder`). |
| Tanıtım ve pilot başvuruları | `core/pilot_applications.py`, `api/pilot_applications.py`, `frontend/src/pages/Landing.tsx`, `Kvkk.tsx`, `PilotApplications.tsx` | ADR-026: `FLOWPILOT_PUBLIC_SITE` açıkken oturumsuz `/` tanıtım; `POST /api/pilot-applications` (bal küpü, sessiz tekrar, istemci başına saatte 5); yönetici listesi + silme; `/kvkk` şablon. |
| Kullanıcılar | `core/users.py` | argon2 şifre özeti, `authenticate`, demo hesapları (`flowpilot users demo`). Roller: `admin` her şeyi görür; `department_user` yalnızca kendi departmanına yönlenmiş ve incelemede olmayan e-postaları. |
| Panel işlemleri | `core/workflow.py` | `correct_routes` (yeni manuel karar + `Correction` + denetim), `mark_route_done` (tüm rotalar kapanınca e-posta `done`), `dismiss` (ilgisiz e-postayı kapat). |
| Ayarlar | `backend/src/flowpilot/config.py` | `FLOWPILOT_` önekli ortam değişkenleri. |
| Model arayüzü | `backend/src/flowpilot/llm/` | `LLMClient` protokolü (şemalı çıktı); `FakeLLM` (testler, ADR-008); `GeminiClient` (`google-genai`, JSON şeması, 429/5xx/ağ hatasında bekleyip yeniden dener). `factory.build_llm` ayara göre seçer. `decision_model.py`: karar modelleri (System One API) için `ClefClient` (Workers AI REST), `SubQClient` (SubQ Decisions API, `POST /v1/systemone`, `subq-snap-1.2`) ve `FakeDecisionModel`; yeniden deneme ortak `_post`'ta. İki hata türü: `LLMError` = geçersiz çıktı/kalıcı hata; `LLMUnavailableError` = geçici erişilemezlik. |
| Veritabanı | `core/db.py`, `core/models.py`, `backend/migrations/` | SQLAlchemy 2 modelleri: `Email`, `Attachment`, `Decision`, `Route` (durum: open/done), `Correction`, `User` (`app_user`), `AuditEvent`, `AgentRun` (rota başına tekil), `Proposal` (tekil `idempotency_key`), `MailboxCursor` (işleyicinin posta kutusunda kaldığı yer). `Email.current_decision_id` geçerli kararı gösterir. Şema Alembic göçleriyle kurulur. |
| Denetim kaydı | `core/audit.py` | `record()` ile olay ekler; çağıranın işlemiyle birlikte commit olur. Kayıtlar güncellenmez. |
| Ek depolama | `core/storage.py` | `AttachmentStorage` arayüzü; `LocalStorage` (disk), `MemoryStorage` (test). İçerik adresli anahtar: `sha256/ab/abcd…`. |
| Giriş adaptörleri | `core/ingestion/sources/` | `SeedSource` (`backend/seed/atlas/emails.json` + ekler) ve `ImapSource` (salt-okunur, `BODY.PEEK[]`, son N gün; tek seferlik). `ImapMailbox` (ADR-017): açık kalan bağlantı, son görülen UID'den sonrasını getirir, ilk taramada kayıtlıları `Message-ID` başlığıyla atlar, `wait` ile IDLE (yoksa yoklama). Ortak arayüz: `EmailSource.fetch()`. |
| İşleyici | `worker.py` | ADR-017. `flowpilot worker`: tur = içeri al → sınıflandır → ajanlar; sonra posta kutusunda bekler (IDLE, en çok 300 sn). Posta kutusu ya da veritabanı koparsa artan aralıkla yeniden dener. Kaldığı yer `mailbox_cursor`'da (`cursor_store`); varsayılan ilk bağlantıda kutudaki mevcut e-postalara dokunmaz. |
| Ek metni çıkarma | `core/ingestion/extract.py` | PDF (pdfplumber), XLSX (openpyxl), CSV (ayraç: satırların çoğunda `;`/sekme varsa o, yoksa Sniffer; TR ondalık virgül korunur), düz metin → metin; diğerleri `unsupported`, bozuk dosya `failed`. |
| Ham e-posta çözümleme | `core/ingestion/rfc822.py` | `parse_rfc822` hoşgörülü (tanınmayan karakter seti `errors="replace"`, bozuk başlık/ek/HTML e-postayı düşürmez, `clean()` surrogate ve NUL'u atar; uyarılar `parse_warnings`). `parse_or_fallback` (ADR-021): ayrıştırılamayan, büyük ölçüde okunamayan ya da başlıksız e-posta `parse_problem` ve `ham-eposta.eml` ekiyle kaydedilir; karar motoru onu modele göndermeden `needs_review` yapar. |
| Giriş servisi | `core/ingestion/service.py`, `runner.py` | E-postayı ekleriyle tek işlemde kaydeder, tekrarı ayıklar, denetim kaydına yazar. Her e-posta ayrı işlemde. |
| Departman yapılandırması | `core/departments.py`, `api/departments.py`, `bootstrap.py` | ADR-025: `company_profile`, `department`, `department_intent` tablolarından kayıt defteri (`load_registry`); koddaki eklentiler (ajan, öneri tipleri, araçlar) `bootstrap.get_plugins` ile `key`'e göre bağlanır; `config_version` sayaçlı önbellek (API istek başına, işleyici tur başına). Talimatlar şirket profilinden. `get_template_registry` koddaki Atlas şablonu (eval ve veritabanısız testler). |
| Departman sözleşmesi | `core/registry.py` | `Department` (key, name, description, intents, isteğe bağlı `agent` ve `proposal_types`) ve `DepartmentRegistry` (`register`/`unregister`). Ajan sözleşmesi (ADR-014): `Agent.handle(AgentContext) → [ProposalDraft]`; `ProposalType` (şema, `requires_approval`, `apply(ApplyContext, payload)`). Araçlar (ADR-015): `Tool(name, description, fn(session, **kw))`; ajan `AgentContext.tools.call(...)` ile çağırır, çekirdek `ToolBox` her çağrıyı geri alınan SAVEPOINT'te çalıştırır. Çalışma notu (ADR-020): `AgentContext.note(text)`; çekirdek `agent_run.note` ve `agent.ran` `data.note`'a yazar. |
| Öneriler ve tek yürütücü | `core/proposals.py`, `core/agent_runner.py` | `run_agent` ajanı çalıştırır, çıktıyı doğrular, önerileri kaydeder. `edit` (ADR-027): bekleyen öneri onaydan önce düzenlenir, şemayla yeniden doğrulanır, `ProposalType.summarize`/`on_edit` kancaları, ilk hâl `original_payload`; `version` ile iyimser kilit — onay ve düzenleme `expected_version` uyuşmazsa 409. `approve` / `reject` (gerekçe zorunlu) / `retry`. `execute` tek yürütücüdür: `FOR UPDATE` kilidi, `executed` ise hiçbir şey yapmaz, `apply`'ı durum değişikliğiyle aynı işlemde (SAVEPOINT) çalıştırır; onaylanan tam bir kez, reddedilen hiç (kriter 7). E-posta durumu `awaiting_approval` ↔ `routed`. `run_pending_agents` açık rotaları işler (`flowpilot agents`). |
| Departmanlar | `departments/<ad>/__init__.py` | `procurement`, `finance`, `sales_orders`, `logistics`: her biri bir `DEPARTMENT` tanımı. Yalnızca Satın Alma ajanlı (`with_agent`). |
| Satın Alma ajanı | `departments/procurement/` | ADR-015. `extraction.py` (Gemini şemalı çıktı, `quote-extract-v1`) → `validation.py` (kaynak kontrolü, aritmetik, para birimi, katalog; `Issue` error/warning, değer düzeltilmez) → `record_quote`; `tools.open_quotes` + `comparison.py` (sabit demo kuru, ürün başına en ucuz) → `purchase_draft`. ADR-016: `pricing.py` (`price_update` → `update_supplier_prices`, önceki fiyat `known_prices` aracıyla), `replies.py` (`order_status_inquiry`/`supplier_complaint` → `reply_draft`; `find_records` aracı; taslak gönderilmez), `internal_request.py` (`purchase_request` → `create_purchase_request`, numara apply'da). ADR-019: `find_quote` aracı + `validation.fingerprint`/`norm_quote_no`/`norm_supplier` ile tekrar teklif tespiti (aynen tekrar → öneri yok, revizyon → uyarı). Tablolar `procurement_supplier/quote/quote_line/purchase_draft/supplier_price/reply_draft/purchase_request` (`models.py`), yalnızca `actions.py`'deki `apply`'lar yazar. |
| Bileşim kökü | `bootstrap.py` | Departmanları kayıt defterine bağlar (ADR-010). Yeni departman = yeni paket + burada bir satır. |
| Decision Engine | `core/decision/` | `engine.py`: `Classifier` protokolü; `LLMClassifier` (generatif, `decision-v1` prompt, şema + doğrulama + bir yeniden deneme) ve `decide` (sonucu kaydeder). `typed.py`: `DecisionModelClassifier` (karar modeli; `typed-v2`: departman başına evet/hayır, departman başına intent seçimi, öncelik puanı; `typed-v3`: asıl departman seçimi + departman başına "ayrıca" sorusu, `FLOWPILOT_TYPED_PROMPT`). `cascade.py`: `CascadeClassifier` (ADR-013): önce `first` (SubQ), incelemeye gidecekse `second` (Gemini), ikisi de emin değilse insan; `second` erişilemezse `ClassificationDeferred` (ADR-018, 45 sn devre kesici); SubQ "hiçbir departman" ≥ 0,95 ise ikinci çağrılmaz; biri erişilemezse diğeri karar verir. `Classification.decided_by` kararı veren alt motoru `Decision.model`'e yazar, `raw_output.stages` iki görüşü saklar. `runner.py`: `received` e-postaları işler; ertelenenleri `email.classification_deferred` olaylarıyla sayar, sınırdan sonra yedek kararla insana (ADR-018). Motor `decision_setup.py`'de ayardan seçilir (`FLOWPILOT_DECISION_ENGINE=llm|clef|subq|cascade`). |
| Değerlendirme | `evals/routing.py`, `evals/extraction.py`, `backend/evals/` | Yönlendirme seti (`evals/routing/dataset.jsonl`) ve çıkarma seti (`evals/extraction/`, `scripts/make_extraction_set.py` ile üretilir: alan doğruluğu, işaretsiz yanlış tutar); raporlar `evals/results/`. |
| Canlı demo | `demo.py` | ADR-022: `export_snapshot` / `import_snapshot` (tablolar PostgreSQL kataloğundan, satırlar `json_agg` / `json_populate_recordset`; yalnızca NOT NULL yabancı anahtarlara göre sıra, boş bırakılabilirler sonradan `UPDATE`; diziler eşitlenir), `reset` (danışma kilidi, zaman kaydırma, ek dosyaları seed'den, `demo.reset` olayı), `build`. API `POST /api/demo/reset` yalnızca `demo_mode` ve yöneticiye. |
| CLI | `cli.py` | `flowpilot ingest seed|imap`, `flowpilot classify`, `flowpilot agents`, `flowpilot eval routing|rescore|extraction`, `flowpilot users demo`, `flowpilot worker`, `flowpilot latency` (`evals/latency.py`: gelişten karara/öneriye ortanca, p95). |
| Panel | `frontend/src/` | React + Vite + Tailwind 4 + React Router + TanStack Query. Sayfalar: giriş, gelen kutuları (tümü / "İnsan baksın" / "Onay bekleyenler" / departman), e-posta ayrıntısı (yönlendirme fişi, ajan önerileri ve onay/ret, düzeltme, ekler, geçmiş), denetim kaydı (yönetici), posta kutuları (yönetici, demo dışında; ADR-024), departmanlar ve şirket profili (`/ayarlar/departmanlar`, yönetici; ADR-025). Tasarım dili `docs/TASARIM.md` (Inter, `lucide-react`, `components/ui.tsx`). Ekran metinleri `lib/text.ts`'de (dil değişirse tek dosya). Geliştirmede `/api` → `127.0.0.1:8000`. |
| CI | `.github/workflows/ci.yml` | ruff, pyright, import-linter, pytest (PostgreSQL servisiyle); oxlint, build, vitest. |

Tablodaki `core/`, `api/`, `departments/`, `evals/`, `main.py`, `bootstrap.py`, `cli.py`, `worker.py` yolları `backend/src/flowpilot/` altındadır.

## Bileşenler ve sınırlar
<!-- Kod yazıldıkça her bileşen için: ne yapar, nerede durur (klasör), kime bağımlı, kim ona bağımlı. -->

## Veri akışı
Bugün var olan kısım (girişten kayda):

```
EmailSource.fetch()  ──►  IncomingEmail  ──►  ingest()  ──►  Email(status=received) + Attachment[] + AuditEvent
 (seed | imap)            (bellekte)          │
                                              ├─ tekrar mı? Message-ID veya içerik özeti eşleşirse → mevcut kayıt,
                                              │  AuditEvent "email.duplicate_ignored"
                                              ├─ ekler → depoya (içerik adresli) + metin çıkarma
                                              └─ eşzamanlı kopya → message_id tekil kısıtı yakalar
```

- **İçerik özeti:** gönderen + konu + boşlukları sadeleştirilmiş gövde + eklerin sha256'ları. Tarih dahil değil.
- **Message-ID yoksa:** `<içerik-özeti@flowpilot.invalid>` üretilir.

Sınıflandırma (`flowpilot classify`):

```
Email(received) ──► classify(): prompt (kayıt defteri + e-posta + ek kesitleri) ──► LLM (şemalı JSON)
                     │ doğrula: departman/intent kayıt defterinde mi? değilse veya LLMError → bir kez daha dene
                     │ iki deneme de olmazsa → rota yok, needs_review
                     │ aynı departman iki kez → güveni yüksek olan; 'unknown' başka rotanın yanında atılır
                     ▼
               decide(): Decision + Route[] kaydı, AuditEvent "email.classified"
                     ├─ unknown veya güven < eşik (0.75) → Email(needs_review)
                     └─ aksi halde → Email(routed)
LLMUnavailableError (kota/ağ/sunucu, denemeler tükendi) → işlem geri alınır, e-posta received kalır, döngü durur.
```

Panelden (insan):

```
needs_review ──► Departmana yönlendir (correct_routes: yeni manuel Decision, Correction) ──► routed
             └─► İlgisiz olarak kapat (dismiss, yalnızca admin) ──────────────────────────► done
routed ──► her departman kendi rotasını "İşlendi olarak kapat" (mark_route_done) ──► hepsi kapanınca done
```

Ajan ve onay (ADR-014; ajanı olan departmanlar için, `flowpilot agents`):

```
routed + açık rota ──► run_agent: AgentRun + Proposal[pending] ──► Email(awaiting_approval)
   (çıktı şemaya uymazsa AgentRun failed, öneri yok; sonraki çalıştırmada yeniden denenir)
pending ──► approve ──► execute (kilit, apply SAVEPOINT içinde) ──► executed
        │                                  └─ apply hata verirse ──► failed ──► retry ──► executed
        └─► reject (gerekçe) ──► rejected (hiç uygulanmaz)
geçerli rotalarda pending kalmayınca ──► Email(routed)
```

## Bağımlılık kuralları
Kurallar `backend/pyproject.toml` içindeki import-linter sözleşmeleriyle korunur (`uv run lint-imports`, CI'da da).
Etkin sözleşmeler: kural 1, kural 2 (yeni departman listeye eklenmeli), "llm katmanı core ve departmanlardan
bağımsız", "departmanlar bootstrap, CLI ve API'yi import etmez", "core API/CLI/bootstrap/main'i import etmez".

1. Decision Engine hiçbir departman modülünü import etmez; departmanları yalnızca sözleşme üzerinden tanır.
2. Departman modülleri birbirini import etmez.
3. Departman ajanları veriyi doğrudan değiştirmez; yalnızca öneri kaydeder. Değişikliği onaydan sonra çekirdekteki tek yürütücü uygular.
4. Yeni departman eklemek çekirdek kodda değişiklik gerektirmez. Gerektiriyorsa önce sözleşme düzeltilir (ADR ile).

## Planlanan
- **Giriş:** canlıda S3 uyumlu depolama (R2); seed e-postalarının zamanlanmış gönderimi (M6).
- Tamamlanmış ajan çalışmalarını yeniden çalıştırma (ajan sürümü değişince).
- Özel öneri görünümleri (`views`) şimdilik gerekmedi; panel genel görünümü kullanıyor.
- Demo verisini sıfırlama ve paneli FastAPI'den sunma (M6).
