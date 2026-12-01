# Kurumsal B2B Tasarım Yönü Önerisi — FlowPilot Paneli

> Tarih: 2026-12-01 · Hazırlayan: Neon · Durum: **Claude onayladı** (değişiklikler: Inter `@fontsource-variable/inter` ile
> uygulama içinden yüklenir, harici font isteği yok; metin/arka plan kontrastı WCAG AA ≥ 4.5:1; görünür odak halkası).
> Panelin tasarım dili bu belgedir; yeni ekranlar buna uyar.

Bu belge, FlowPilot panelinin mevcut "AI slop" / konsept-demo görünümünden çıkıp sade, yoğun, güven veren bir kurumsal B2B operasyon ürününe dönüşmesi için somut bulguları ve tasarım sistemini tanımlar. Belirli bir markanın görsel kimliği kopyalanmaz; kurumsal yazılım arayüzlerinin temel ilkeleri (düşük görsel gürültü, yüksek tarama hızı, tutarlı hiyerarşi, resmî dil) esas alınır.

---

## 1. Bugünkü panelden somut "AI slop" belirtileri

| Belirti | Kanıt (`dosya:satır`) | Sorun |
|---|---|---|
| **Gimmick tipografi & yapay endüstriyel tema** | `frontend/index.html:10`, `frontend/src/index.css:4-9,58-66`, `Layout.tsx:78`, `Inbox.tsx:89`, `AuditLog.tsx:57` | `Archivo` değişken fontu `.wide { font-stretch: 118% }` ile bütün başlıklara gerdiriliyor; `text-3xl font-extrabold` başlıklar operasyon ekranında afiş gibi duruyor ve ilk ekranın ~140px'ini tüketiyor. |
| **Eğik mühür / kesikli çizgi / ağır gölge metaforu** | `frontend/src/components/RoutingSlip.tsx:25,48-50` | Departman rozeti `-rotate-2 border-2` eğik lastik damga gibi çizilmiş; kart başlığında `border-dashed`, kartta `shadow-[0_1px_0_...,0_8px_24px_-16px_...]` var. Gerçek B2B ekranında ciddiyeti zedeler. |
| **Giriş ekranında pazarlama kahramanı & sabit şirket adı** | `frontend/src/pages/Login.tsx:41-56` | Ekranın yarısı dev slogan (`text-5xl font-extrabold`: *"Gelen her e-posta, doğru masaya."*) ve açık kaynak üründe sabit *"Atlas Endüstri"* metni. Kurumsal giriş sayfası sade, merkezî ve şirketten bağımsız olmalı. |
| **Aşırı doygun sinyal sarısı & sabit gökkuşağı departman renkleri** | `frontend/src/index.css:16-25`, `Layout.tsx:81,87`, `Proposals.tsx:8` | `#f2b705` (parlak trafik sarısı) hem *"İnsan baksın"*, hem *"Onay bekleyenler"*, hem bekleyen öneri rozetinde aynı anda parlıyor. 4 doygun departman rengi (`#0e7c7b`, `#4c4fb5`, `#a33b6f`, `#2f7d3a`) CSS'e gömülü; DB'den eklenen yeni departmanlarda ölçeklenmiyor. |
| **Tutarsız "sen / siz" ve gündelik kopya** | `Inbox.tsx:62,70,72`, `Proposals.tsx:78`, `Login.tsx:96`, `Layout.tsx:85` vs `lib/text.ts:89,93,97,121,135` | Gelen kutusu ve önerilerde samimi *sen* (*"Doğru departmana yönlendir"*, *"Neden reddediyorsun?"*, *"Demo hesapla dene"*) ve gündelik *"İnsan baksın"* başlığı; Posta Kutuları'nda ise resmî *siz* (*"bağlayın"*, *"yeniden girin"*). |
| **Arayüze sızan geliştirici CLI komutu & süs alt başlıkları** | `Inbox.tsx:19,68-75`, `AuditLog.tsx:58-60` | Boş gelen kutusunda `uv run flowpilot ingest seed` terminal komutu yazıyor. Her sayfada 2 satırlık açıklayıcı paragraf (ör. denetim kaydında *"Sistemde olan her şey: kim, ne zaman, ne yaptı..."*) gereksiz dikey yer kaplıyor. |
| **Düşük bilgi yoğunluğu; tablo yerine 3 satırlı yığın kartlar** | `index.css:33` (`15px` kök), `Inbox.tsx:144-191`, `AuditLog.tsx:83-105` | Gelen kutusu ve denetim kaydı sütun başlığı olmayan yığın `<ul>`/`<ol>` satırları. Göz dikey tarama yapamıyor; gönderen, konu, departman, durum ve tarih hizalanmıyor. |
| **Eksik bileşen standardı & düğme hiyerarşisi** | `index.css:86-113`, `Proposals.tsx:61-67`, `Mailboxes.tsx` | Yalnızca `.btn` (koyu lacivert) ve `.btn-quiet` var; yıkıcı işlem (sil/arşivle/reddet) için ayrılmış tehlike düğmesi yok. Onay pencereleri, uyarı kutuları ve kartlar sayfalarda elle tekrarlanıyor. |
| **İkonografi boşluğu** | `Inbox.tsx:25-37`, `Layout.tsx:32` | Tüm uygulamada yalnızca tek bir el yapımı ataş SVG'si var; sol menüde ikon yok, yalnızca departmanlarda renkli kareler duruyor. |

---

## 2. Önerilen kurumsal B2B tasarım dili

### 2.1 Tipografi
- **Tek font ailesi:** `Inter` (yedek: `ui-sans-serif, system-ui, -apple-system, sans-serif`) — Türkçe karakter desteği eksiksiz, küçük boyutlarda (12–14 px) ekran okunurluğu yüksek. Monospace alanlar (anahtar/slug, e-posta adresi, Message-ID, tarih/sayı): `ui-monospace, SFMono-Regular, Menlo, monospace`.
- **`.wide` ve `.narrow` tamamen kaldırılır.** Gerdirilmiş/daraltılmış font yok.
- **Ölçek (kök `14px`, gövde `13px–14px`):**
  - Sayfa başlığı (`h1`): `18px` (`1.285rem`), `font-semibold` (600), `tracking-[-0.01em]`.
  - Bölüm / kart başlığı (`h2`): `14px`, `font-semibold` (600).
  - Gövde / tablo hücresi: `13px`–`14px`, `font-normal` (400), `leading-5`.
  - İkincil bilgi / meta / tablo başlığı: `12px`, `font-medium` (500).
  - Sayısal sütunlar (sayaç, tarih, güven %, tutar): `tabular-nums`.

### 2.2 Renk sistemi
Nötr gri zemin/yüzey + **tek kurumsal vurgu** (koyu arduvaz-mavi) + sınırlı anlamsal durum renkleri; departman renkleri yalnızca küçük işaretçi nokta/çizgi veya çok düşük doygunluklu etiket olarak:

| Rol | Token | Değer | Kullanım |
|---|---|---|---|
| Sayfa zemini | `--color-bg` | `#f8fafc` | Ana arka plan (çok hafif nötr gri) |
| Yüzey / kart | `--color-surface` | `#ffffff` | Tablolar, kartlar, formlar, kenar çubuğu |
| İkincil yüzey | `--color-surface-subtle` | `#f1f5f9` | Tablo başlıkları, hover satırları, kod/slug rozetleri |
| Çizgi / kenarlık | `--color-border` | `#e2e8f0` | 1px keskin kenarlıklar (gölge yerine çizgi) |
| Güçlü çizgi | `--color-border-strong` | `#cbd5e1` | Form alanı odak dışı, sekme alt çizgisi |
| Birincil metin | `--color-text` | `#0f172a` | Başlıklar, ana içerik |
| İkincil metin | `--color-text-muted` | `#475569` | Açıklamalar, gönderen alanı, tarihler |
| Silik metin | `--color-text-subtle` | `#64748b` | Tablo başlıkları, yer tutucular |
| **Tek vurgu** | `--color-accent` | `#1d4ed8` (hover `#1e40af`) | Birincil aksiyon düğmesi, odak halkası, etkin sekme |
| Vurgu yumuşak | `--color-accent-soft` | `#eff6ff` | Etkin menü arka planı, seçili satır vurgusu |
| Başarı | `--color-success` / `-soft` | `#15803d` / `#f0fdf4` | Uygulandı, bağlı, etkin |
| Uyarı (inceleme/onay) | `--color-warning` / `-soft` | `#b45309` / `#fffbeb` | İnceleme bekleyen, onay bekleyen (parlak sarı yerine sönük kehribar) |
| Hata / tehlike | `--color-danger` / `-soft` | `#b91c1c` / `#fef2f2` | Hata mesajları, silme/reddetme/arşivleme onayı |

- **Departman renkleri:** DB'den gelen `color` (`#RRGGBB`) varsa yalnızca `6px` yuvarlak/kare nokta (`size-2 rounded-full`) olarak kullanılır; metin ve arka plan nötr kalır (okunabilirlik ve kontrast garantili). `color` boşsa deterministik sönük bir paletten (`#475569`, `#0f766e`, `#3730a3`, `#9d174d`, `#166534`, `#9a3412`) atanır; arka plan boyanmaz.

### 2.3 Yoğunluk ve yerleşim
- **Üst/sol iskelet:** Sol kenar çubuğu `224px` (`14rem`), beyaz zemin (`--color-surface`), sağda `1px` `--color-border`. Üstte sade ürün adı + (varsa) şirket adı; üç düzenli grup: **Gelen Kutuları** (Tümü, Onay bekleyenler, İnceleme bekleyenler), **Departmanlar**, **Yönetim** (Denetim kaydı, Departmanlar, Posta kutuları).
- **Sayfa üst şeridi:** Tek satır `h1` (`18px`) + sağda birincil aksiyon veya arama kutusu. Süs amaçlı uzun alt başlıklar kaldırılır; kısa bağlam notu yalnızca gerçekten gerekli ayar sayfalarında tek satır (`12px–13px`).
- **Tablo odaklı listeler:**
  - Gelen kutusu: tek satırlı yoğun tablo (masaüstünde `Gönderen · Konu ve kısa özet · Departman / Tür · Durum · Tarih`; satır yüksekliği `44–48px`, `13px` gövde; mobilde temiz 2 satırlı kompakt görünüm).
  - Denetim kaydı: 4 sütunlu tablo (`Tarih · İşlem · Kayıt / Özet · Kullanıcı`).
  - Departman yönetimi (3. adım): sol/üstte kompakt şirket profili kartı + altta sıralanabilir departman listesi/tablosu ve açılır konu türü satırları.
- **Gölge politikası:** Kartlarda ve listelerde gölge **yok** (`border border-border` yeterli). Hafif `shadow-sm` yalnızca modal/diyalog ve açılır menülerde derinlik ayrımı için.

### 2.4 Bileşen kuralları
- **Düğmeler (`h-8` / `32px`, `px-3`, `text-[13px] font-medium`, `rounded-md`):**
  - `primary`: `--color-accent` dolgu, beyaz metin (sayfada tek birincil aksiyon).
  - `secondary`: beyaz yüzey, `1px --color-border-strong`, koyu metin.
  - `ghost`: şeffaf, hover `--color-surface-subtle` (satır içi ikincil işlemler).
  - `danger`: `--color-danger` kenarlık/metin (veya onay modalında dolgu) — silme, reddetme, arşivleme.
- **Rozetler (`h-5`, `px-1.5`, `text-[11px] font-medium`, `rounded`):** Düz, çerçeveli, yumuşak zeminli; eğik damga yok, üstü çizili yerine sönük gri + `"Kapandı"` metni.
- **Formlar:** Etiket üstte (`12px font-medium text-text`), alan yüksekliği `34px` (`text-[13px]`), `1px --color-border-strong`, odakta `2px --color-accent/20` + `--color-accent` kenarlık. Yardım metni alanın altında `12px text-text-subtle`, hata metni `--color-danger`.
- **Boş durumlar:** Kesikli çerçeve yok; sade beyaz yüzey, ortalanmış 1 satır başlık + 1 satır yönlendirme (CLI komutu yok).
- **Hata ve bilgi şeritleri:** Sol `3px` durum çizgisi + yumuşak zemin (`--color-danger-soft` / `--color-warning-soft` / `--color-success-soft`), net tek cümle.

### 2.5 Kopya tonu (Türkçe, resmî, tutarlı)
- Tüm panelde tek tip **resmî "siz" dili** (veya eylemlerde nötr mastar/edilgen: *"Onayla"*, *"Kaydet"*, *"Arşivle"*).
- Değişecek başlıca ifadeler (`frontend/src/lib/text.ts` + sayfalar):
  - *"İnsan baksın"* → **"İnceleme bekleyenler"** (menü ve başlık), **"İnceleme gerekli"** (rozet).
  - *"Neden reddediyorsun?"* → **"Ret gerekçesi"**.
  - *"Doğru departmana yönlendir ya da ilgisizse kapat."* → **"Doğru departmana yönlendirin veya ilgisiz olarak kapatın."**
  - *"Demo hesapla dene"* → **"Demo hesapları"**.
  - Boş gelen kutusu: `uv run flowpilot ingest seed` kaldırılır → **"Henüz gelen e-posta bulunmuyor."**
  - Giriş ekranı: *"Gelen her e-posta, doğru masaya."* sloganı ve sabit *"Atlas Endüstri"* yerine sade **"FlowPilot — Kurumsal E-posta Yönlendirme"** başlığı ve tek sütunlu ortalanmış giriş kartı.
- Not: Testlerin (`App.test.tsx`, `Mailboxes.test.tsx`) aradığı metinler de aynı turda güncellenir.

### 2.6 İkonografi
- **Öneri:** `lucide-react` (hafif, tree-shakeable, 16px / `strokeWidth={1.75}` tekdüze çizgi ikonları). Ek bağımlılık istenmezse 10–12 temel ikon için tek bir `frontend/src/components/Icons.tsx` (aynı `16x16 viewBox`, `strokeWidth={1.6}`).
- **Karar önerim:** `lucide-react` (~3–5 KB gzip, yalnızca kullanılan ikonlar pakete girer) — 3. adımda departman ekranı (sıralama tutamacı, kilit, arşiv, düzenle, ekle, uyarı) için tutarlı ikon seti sağlar ve el yapımı SVG bakımını bitirir.

---

## 3. Kapsam ve uygulama sırası

Toplam **2 temiz tur** (büyük tek dev PR yerine kontrollü):

1. **Tur A — Temel tasarım sistemi + Departmanlar & Şirket Profili ekranı (3. adım):**
   - `index.html` (`Inter` fontu), `index.css` (`@theme` tokenları + düğme/alan/rozet/tablo sınıfları), paylaşılan küçük UI primitifleri (`components/ui.tsx`: `Button`, `Badge`, `Alert`, `ConfirmDialog`, `PageHeader`, `EmptyState`).
   - `Layout.tsx` (yeni sol menü grupları + *"Departmanlar"* bağlantısı) ve `Login.tsx` (sade kurumsal giriş).
   - **Yeni sayfa:** `pages/Departments.tsx` (`/ayarlar/departmanlar`) — şirket profili formu + departman/intent CRUD, sıralama, arşiv/geri açma, kilitli intent göstergesi, ajanlı departman arşiv uyarısı (2. adım API'siyle birebir bağlı).
2. **Tur B — Mevcut operasyon sayfalarının yeni dile geçirilmesi:**
   - `Inbox.tsx` (yoğun tablo düzeni, arşivli departman adlarının `route.department_name` / `route.intent_label` üzerinden çözülmesi).
   - `EmailPage.tsx`, `RoutingSlip.tsx` (eğik damga kalkar → net karar kartı), `Proposals.tsx`, `ProposalPayload.tsx`, `CorrectionForm.tsx`.
   - `AuditLog.tsx` (4 sütunlu tablo), `Mailboxes.tsx`, `DemoResetControl.tsx`, `lib/text.ts` (resmî Türkçe ton birliği + yeni denetim olay etiketleri).

*Alternatif:* İstersen 3. adımda yalnızca Tur A'yı (temel tokenlar + Layout + yeni Departmanlar ekranı) teslim edip görsel onayın ardından Tur B'yi hemen arkasından yapabiliriz; böylece 3. adımın boyutu küçük kalır ve geri bildirim erken alınır.

---

## 4. Mevcut Tailwind 4 kurulumunda uygulama

`frontend/package.json` zaten `@tailwindcss/vite` (`^4.3.5`) ve `tailwindcss` (`^4.3.5`) kullanıyor; ek yapılandırma dosyası (`tailwind.config.js`) gerekmez.

1. `frontend/src/index.css` içinde `@theme` bloğu yeni nötr/vurgu/durum tokenlarıyla güncellenir:
   ```css
   @import 'tailwindcss';

   @theme {
     --font-sans: 'Inter', ui-sans-serif, system-ui, -apple-system, sans-serif;
     --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;

     --color-bg: #f8fafc;
     --color-surface: #ffffff;
     --color-surface-subtle: #f1f5f9;
     --color-border: #e2e8f0;
     --color-border-strong: #cbd5e1;

     --color-text: #0f172a;
     --color-text-muted: #475569;
     --color-text-subtle: #64748b;

     --color-accent: #1d4ed8;
     --color-accent-hover: #1e40af;
     --color-accent-soft: #eff6ff;

     --color-success: #15803d;
     --color-success-soft: #f0fdf4;
     --color-warning: #b45309;
     --color-warning-soft: #fffbeb;
     --color-danger: #b91c1c;
     --color-danger-soft: #fef2f2;
   }
   ```
2. Tur A boyunca mevcut sayfalar kırılmasın diye eski token adları (`--color-ground`, `--color-panel`, `--color-ink`, `--color-steel`, `--color-rule`, `--color-signal`, `--color-signal-soft`, `--color-ok`) yeni değişkenlere alias olarak geçici eşlenir (`--color-ground: var(--color-bg);` vb.) ve Tur B bitince temizlenir.
3. `.field`, `.btn`, `.btn-primary`, `.btn-secondary`, `.btn-ghost`, `.btn-danger` sınıfları `@layer components` içinde standartlaştırılır; departman renkleri CSS değişkeninden çıkıp DB'den gelen `color` + deterministik sönük yedek palet yardımcı işlevine (`deptDotColor(key, color)`) taşınır.
