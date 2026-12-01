// Ekrandaki sabit metinler tek yerde: panel dili değişirse yalnızca bu dosya çevrilir.
import type { Counts, EmailStatus, Priority, ProposalStatus, Route } from './api'

export const priorityLabel: Record<Priority, string> = {
  low: 'Düşük',
  normal: 'Normal',
  high: 'Yüksek',
  urgent: 'Acil',
}

export const statusLabel: Record<EmailStatus, string> = {
  received: 'Sınıflandırılmayı bekliyor',
  classifying: 'Sınıflandırılıyor',
  routed: 'Yönlendirildi',
  needs_review: 'İnceleme bekliyor',
  processing: 'İşleniyor',
  awaiting_approval: 'Onay bekliyor',
  done: 'Kapandı',
}

const actionLabel: Record<string, string> = {
  'email.received': 'E-posta alındı',
  'email.duplicate_ignored': 'Aynı e-posta tekrar geldi, yeni kayıt açılmadı',
  'email.classified': 'Yapay zekâ yönlendirdi',
  'email.classification_deferred': 'İkinci görüş alınamadı, yeniden denenecek',
  'email.rerouted': 'Yönlendirme düzeltildi',
  'email.dismissed': 'İlgisiz olarak kapatıldı',
  'route.done': 'Departman işi kapattı',
  'users.demo_ensured': 'Demo kullanıcıları hazırlandı',
  'demo.reset': 'Demo verisi sıfırlandı',
  'agent.ran': 'Ajan e-postayı inceledi',
  'agent.failed': 'Ajan çalışamadı',
  'proposal.created': 'Ajan öneri hazırladı',
  'proposal.edited': 'Öneri düzenlendi',
  'proposal.approved': 'Öneri onaylandı',
  'proposal.rejected': 'Öneri reddedildi',
  'proposal.executed': 'Öneri uygulandı',
  'proposal.failed': 'Öneri uygulanırken hata oldu',
  'outbound.queued': 'Yanıt giden kutusuna eklendi',
  'outbound.sent': 'Yanıt e-posta olarak gönderildi',
  'outbound.failed': 'Yanıt gönderilemedi',
  'outbound.retried': 'Yanıt yeniden gönderim kuyruğuna alındı',
  'mailbox.created': 'Posta kutusu eklendi',
  'mailbox.imported_env': 'Ayar dosyasındaki posta kutusu panele taşındı',
  'mailbox.updated': 'Posta kutusu güncellendi',
  'mailbox.deleted': 'Posta kutusu silindi',
  'mailbox.tested': 'Posta kutusu bağlantısı sınandı',
  'mailbox.smtp_tested': 'SMTP gönderimi sınandı',
  'company.updated': 'Şirket profili güncellendi',
  'department.created': 'Departman oluşturuldu',
  'department.updated': 'Departman güncellendi',
  'department.archived': 'Departman arşivlendi',
  'department.restored': 'Departman geri açıldı',
  'department.reordered': 'Departman sırası güncellendi',
  'intent.created': 'Konu türü eklendi',
  'intent.updated': 'Konu türü güncellendi',
  'intent.archived': 'Konu türü arşivlendi',
  'intent.restored': 'Konu türü geri açıldı',
  'pilot_application.created': 'Pilot başvurusu alındı',
  'pilot_application.status_changed': 'Pilot başvuru durumu güncellendi',
  'pilot_application.deleted': 'Pilot başvurusu silindi',
}

export const proposalStatusLabel: Record<ProposalStatus, string> = {
  pending: 'Onay bekliyor',
  approved: 'Onaylandı, uygulanıyor',
  rejected: 'Reddedildi',
  executed: 'Uygulandı',
  failed: 'Uygulanamadı',
}

export function describeAction(action: string): string {
  return actionLabel[action] ?? action
}

export function describeActor(actor: string): string {
  if (actor === 'system') return 'Sistem'
  if (actor === 'public') return 'Herkese açık form'
  if (actor.startsWith('user:')) return actor.slice(5)
  if (actor.startsWith('decision_engine:')) return `Yapay zekâ (${actor.split(':').slice(1).join(':')})`
  if (actor.startsWith('agent:')) return `Ajan (${actor.slice(6)})`
  return actor
}

export function agentNoProposalText(note: string | null): string {
  const trimmed = note?.trim()
  return trimmed ? `Ajan öneri üretmedi: ${trimmed}` : 'Ajan öneri üretmedi'
}

export const PARSE_PROBLEM_TITLE = 'E-posta tam okunamadı'
export const PARSE_PROBLEM_BODY = 'İçerik ayrıştırılamadığı için ham e-posta ek olarak saklandı:'
export const PARSE_WARNINGS_LABEL = 'Bazı karakterler okunamadı'

export const DEMO_RESET_BUTTON = 'Demo verisini sıfırla'
export const DEMO_RESET_CONFIRM_TITLE = 'Demo verisini sıfırla'
export const DEMO_RESET_CONFIRM_BODY =
  'Tüm e-postalar, kararlar, öneriler ve denetim kaydı ilk hâline döner. Hesaplar silinmez.'
export const DEMO_RESET_CONFIRM_OK = 'Sıfırla'
export const DEMO_RESET_CONFIRM_CANCEL = 'Vazgeç'
export const DEMO_RESET_PENDING = 'Sıfırlanıyor…'

export function demoResetSuccessText(emails: number, proposals: number): string {
  return `Demo verisi sıfırlandı: ${emails} e-posta, ${proposals} öneri yüklendi.`
}

export const MAILBOX_TEXT = {
  navLabel: 'Posta kutuları',
  pageTitle: 'Posta kutuları',
  pageSubtitle: 'Gelen e-postaların izleneceği IMAP posta kutularını bağlayın ve bağlantıyı sınayın.',
  forbidden: 'Bu sayfa yalnızca yöneticilere açıktır.',
  demoBlocked: 'Posta kutusu ayarları demo modunda kapalıdır.',
  loading: 'Posta kutuları yükleniyor…',
  emptyList: 'Henüz kayıtlı posta kutusu yok. Aşağıdaki formdan ilk kutuyu ekleyebilirsiniz.',
  envBadge: 'ayar dosyasından, panelden değiştirilemez',
  importEnvButton: 'Panele taşı',
  importEnvPending: 'Taşınıyor…',
  importEnvHint: 'Taşıyınca panelden kapatıp açabilir, düzenleyebilirsiniz; ayar dosyası değişmez.',
  importedEnvNotice: 'Posta kutusu panele taşındı.',
  enabledLabel: 'Etkin',
  disabledLabel: 'Kapalı',
  disabledStatus: 'Kapalı — izlenmiyor',
  neverChecked: 'Henüz kontrol edilmedi',
  lastSuccessPrefix: 'Son başarılı kontrol:',
  lastErrorPrefix: 'Son hata:',
  editButton: 'Düzenle',
  deleteButton: 'Sil',
  addHeading: 'Yeni posta kutusu ekle',
  editHeading: 'Posta kutusunu düzenle',
  cancelEdit: 'Düzenlemeden vazgeç',
  providerLabel: 'E-posta sağlayıcısı',
  helpLinkLabel: 'Uygulama şifresi nasıl alınır?',
  nameLabel: 'Görünen ad',
  namePlaceholder: 'Örn. Satın Alma',
  usernameLabel: 'E-posta adresi',
  usernamePlaceholder: 'ornek@firma.com',
  hostLabel: 'IMAP sunucusu',
  hostPlaceholder: 'imap.gmail.com',
  portLabel: 'Port',
  passwordLabel: 'Uygulama şifresi',
  passwordEditHint: 'Boş bırakılırsa mevcut şifre korunur',
  passwordRequiredOnChange: 'Sunucu ya da kullanıcı adı değişti: uygulama şifresini yeniden girin.',
  passwordRequiredOnCreate: 'Uygulama şifresi zorunludur.',
  folderLabel: 'Klasör',
  folderCustomOption: 'Elle klasör adı gir…',
  enabledFieldLabel: 'Bu posta kutusunu izle (etkin)',
  testButton: 'Bağlantıyı sına',
  testingButton: 'Sınanıyor…',
  saveButton: 'Kaydet',
  savingButton: 'Kaydediliyor…',
  savedNotice: 'Posta kutusu kaydedildi.',
  deletedNotice: 'Posta kutusu silindi.',
  deleteTitle: 'Posta kutusunu sil',
  deleteBody: 'Kutu silinir; daha önce gelen e-postalar kalır.',
  deleteEnvWarning:
    'Bu kutu ayar dosyasında da tanımlı; silerseniz oradan yeniden izlenir. Bağlantıyı kesmek için kapatın.',
  deleteConfirm: 'Sil',
  deleteCancel: 'Vazgeç',
  deleting: 'Siliniyor…',
  testConnectedNoCount: 'Bağlandı.',
  testConnected: (folder: string, count: number) => `Bağlandı: ${folder}'ta ${count} e-posta`,
  smtpSectionHeading: 'Giden e-posta (SMTP — isteğe bağlı)',
  smtpHostLabel: 'SMTP sunucusu',
  smtpHostPlaceholder: 'smtp.gmail.com',
  smtpPortLabel: 'SMTP portu',
  smtpSecurityLabel: 'Güvenlik',
  fromAddressLabel: 'Gönderen adresi (isteğe bağlı)',
  fromAddressPlaceholder: 'Boş bırakılırsa kullanıcı adı kullanılır',
  testSmtpButton: 'Gönderimi sına',
  testingSmtpButton: 'Gönderiliyor…',
  testSmtpDisabledHint: 'Gönderim kapalı olduğu için SMTP sınaması devre dışıdır.',
  smtpTestSent: (recipient: string) => `Deneme e-postası ${recipient} adresine gönderildi.`,
} as const

export const NAV_TEXT = {
  inboxesGroup: 'Gelen kutuları',
  departmentsGroup: 'Departmanlar',
  adminGroup: 'Yönetim',
  allEmails: 'Tüm e-postalar',
  awaitingApproval: 'Onay bekleyenler',
  needsReview: 'İnceleme bekleyenler',
  auditLog: 'Denetim kaydı',
  departmentsSettings: 'Departmanlar',
  pilotApplications: 'Pilot başvuruları',
  logout: 'Çıkış yap',
} as const

export const LOGIN_TEXT = {
  productSubtitle: 'Kurumsal E-posta Yönlendirme',
  heading: 'Giriş yap',
  emailLabel: 'E-posta',
  passwordLabel: 'Şifre',
  submit: 'Giriş yap',
  submitting: 'Giriş yapılıyor…',
  demoHeading: 'Demo hesapları',
} as const

export const DEPARTMENTS_TEXT = {
  pageTitle: 'Departmanlar ve şirket profili',
  pageSubtitle: 'Yapay zekâ yönlendirme kurallarını, departmanları ve konu türlerini yönetin.',
  forbidden: 'Bu sayfa yalnızca yöneticilere açıktır.',
  loading: 'Yapılandırma yükleniyor…',
  companyHeading: 'Şirket profili',
  companySubtitle: 'Yapay zekâ, e-posta gönderenlerini ve yönlendirmeyi bu bilgilere göre değerlendirir.',
  companyNameLabel: 'Şirket adı',
  companyShortNameLabel: 'Kısa ad (isteğe bağlı)',
  companyShortNameHint: 'Talimatlarda kullanılacak kısa ad; boş bırakılırsa şirket adı kullanılır.',
  companyDescLabel: 'Şirket açıklaması',
  companyDescHint: 'Şirketin faaliyet alanını, sattığı ve satın aldığı ürün/hizmetleri özetleyin.',
  companyDomainsLabel: 'İç e-posta alan adları',
  companyDomainsHint: 'Virgül veya satır sonuyla ayırın (en fazla 10 alan adı, ör. sirketiniz.com).',
  companySaved: 'Şirket profili kaydedildi.',
  departmentsHeading: 'Departmanlar',
  addDepartmentButton: 'Yeni departman',
  addDepartmentHeading: 'Yeni departman oluştur',
  editDepartmentHeading: 'Departmanı düzenle',
  deptNameLabel: 'Departman adı',
  deptKeyLabel: 'Anahtar (isteğe bağlı)',
  deptKeyHint: 'Boş bırakılırsa addan otomatik üretilir; oluşturulduktan sonra değiştirilemez.',
  deptDescLabel: 'Departman açıklaması',
  deptDescHint: 'Yapay zekâ yönlendirmeyi bu açıklamaya göre yapar (20–800 karakter).',
  deptColorLabel: 'İşaret rengi (isteğe bağlı)',
  deptColorHint: '#RRGGBB biçiminde (ör. #0f766e); boş bırakılırsa otomatik atanır.',
  firstIntentHeading: 'İlk konu türü',
  intentLabelField: 'Konu türü adı',
  intentKeyField: 'Anahtar (isteğe bağlı)',
  intentDescField: 'Konu türü açıklaması',
  intentDescHint: 'Yapay zekâ e-postayı bu açıklamaya göre sınıflandırır (20–400 karakter).',
  intentExamplesField: 'Örnek cümleler (isteğe bağlı)',
  intentExamplesHint: 'Her satıra bir örnek yazın (en fazla 5 örnek, her biri en fazla 300 karakter).',
  addIntentButton: 'Konu türü ekle',
  editIntentHeading: 'Konu türünü düzenle',
  saveButton: 'Kaydet',
  savingButton: 'Kaydediliyor…',
  createButton: 'Oluştur',
  creatingButton: 'Oluşturuluyor…',
  cancelButton: 'Vazgeç',
  editButton: 'Düzenle',
  archiveButton: 'Arşivle',
  restoreButton: 'Geri aç',
  moveUpLabel: 'Yukarı taşı',
  moveDownLabel: 'Aşağı taşı',
  agentBadge: 'Otomatik ajan',
  archivedBadge: 'Arşivli',
  lockedBadge: 'Ajan kilitli',
  lockedTooltip: 'Bu konu türü departman ajanına bağlı olduğu için arşivlenemez; açıklama ve örnekleri düzenlenebilir.',
  showArchivedToggle: 'Arşivlileri göster',
  archiveDeptTitle: 'Departmanı arşivle',
  archiveDeptBody: 'Arşivlenen departman yeni e-posta sınıflandırmasına girmez. Geçmiş kayıtlarda adı korunur.',
  archiveDeptAgentWarning:
    'Bu departmana bağlı otomatik ajan devre dışı kalır; yeni e-postalarda öneri üretmez. Departmanı geri açtığınızda ajan yeniden etkinleşir.',
  archiveIntentTitle: 'Konu türünü arşivle',
  archiveIntentBody: 'Arşivlenen konu türü yeni sınıflandırmada seçilmez. Geçmiş kayıtlarda etiketi korunur.',
  deptCreated: 'Departman oluşturuldu.',
  deptUpdated: 'Departman güncellendi.',
  deptArchived: 'Departman arşivlendi.',
  deptRestored: 'Departman geri açıldı.',
  intentCreated: 'Konu türü eklendi.',
  intentUpdated: 'Konu türü güncellendi.',
  intentArchived: 'Konu türü arşivlendi.',
  intentRestored: 'Konu türü geri açıldı.',
  emptyDepartments: 'Henüz etkin departman bulunmuyor.',
} as const

const MUTED_DEPT_PALETTE = [
  '#0f766e',
  '#3730a3',
  '#9d174d',
  '#166534',
  '#9a3412',
  '#475569',
  '#0369a1',
  '#6d28d9',
]

const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/

export function deptDotColor(key: string, color?: string | null): string {
  if (color && HEX_COLOR_RE.test(color.trim())) return color.trim().toLowerCase()
  if (key === UNKNOWN) return '#64748b'
  const known: Record<string, string> = {
    procurement: '#0f766e',
    finance: '#3730a3',
    sales_orders: '#9d174d',
    logistics: '#166534',
  }
  if (known[key]) return known[key]
  let hash = 0
  for (let i = 0; i < key.length; i += 1) {
    hash = (hash * 31 + key.charCodeAt(i)) >>> 0
  }
  return MUTED_DEPT_PALETTE[hash % MUTED_DEPT_PALETTE.length]
}

export const UNKNOWN = 'unknown'

export function departmentName(counts: Counts | undefined, key: string): string {
  if (key === UNKNOWN) return 'Hiçbir departman'
  return counts?.departments.find((d) => d.key === key)?.name ?? key
}

export function intentLabel(counts: Counts | undefined, department: string, intent: string | null) {
  if (!intent) return 'İlgisiz ya da belirsiz'
  const found = counts?.departments
    .find((d) => d.key === department)
    ?.intents.find((i) => i.key === intent)
  return found?.label ?? intent
}

export function routeDepartmentName(route: Route, counts: Counts | undefined): string {
  if (route.department === UNKNOWN) return 'Hiçbir departman'
  if (route.department_name && route.department_name !== route.department) {
    return route.department_name
  }
  return departmentName(counts, route.department)
}

export function routeIntentLabel(route: Route, counts: Counts | undefined): string {
  if (!route.intent) return 'İlgisiz ya da belirsiz'
  if (route.intent_label && route.intent_label !== route.intent) {
    return route.intent_label
  }
  return intentLabel(counts, route.department, route.intent)
}

export function routeDeptColor(route: Route, counts: Counts | undefined): string {
  const fromCounts = counts?.departments.find((d) => d.key === route.department)?.color
  return deptDotColor(route.department, fromCounts)
}

// Öneri verisindeki alan adlarının okunur karşılıkları (bilinmeyen ad olduğu gibi gösterilir).
const FIELD_LABELS: Record<string, string> = {
  summary: 'Özet',
  kind: 'Tür',
  priority: 'Öncelik',
  priority_reason: 'Öncelik gerekçesi',
  to: 'Alıcı',
  subject: 'Konu',
  body: 'Taslak metni',
  references: 'Referanslar',
  records: 'Kayıtlarda bulunanlar',
  requester: 'Talep eden',
  department: 'Birim',
  cost_center: 'Masraf merkezi',
  needed_by: 'En geç',
  reason: 'Gerekçe',
  source_filename: 'Belge',
  supplier: 'Tedarikçi',
  quote_no: 'Teklif no',
  request_no: 'Talep no',
  currency: 'Para birimi',
  valid_until: 'Geçerlilik',
  lines: 'Satırlar',
  subtotal: 'Ara toplam',
  vat: 'KDV',
  total: 'Genel toplam',
  product_code: 'Kod',
  description: 'Ürün',
  quantity: 'Miktar',
  unit: 'Birim',
  unit_price: 'Birim fiyat',
  line_total: 'Tutar',
  lead_time_days: 'Teslim (gün)',
  reasoning: 'Gerekçe',
  fx_note: 'Kur notu',
  chosen: 'Seçilen teklif',
  alternatives: 'Alternatifler',
  line_total_try: 'Tutar (TRY)',
  unit_price_try: 'Birim fiyat (TRY)',
  valid_from: 'Geçerlilik başlangıcı',
  items: 'Kalemler',
  previous_price: 'Önceki fiyat',
  previous_source: 'Önceki fiyatın kaynağı',
  new_price: 'Yeni fiyat',
  change_pct: 'Değişim (%)',
}

// Bazı alanların değerleri de okunur hâle getirilir (ör. öncelik: high → Yüksek).
const VALUE_LABELS: Record<string, Record<string, string>> = {
  priority: { low: 'Düşük', normal: 'Normal', high: 'Yüksek', urgent: 'Acil' },
  kind: { order_status_inquiry: 'Sipariş durumu sorusu', supplier_complaint: 'Tedarikçi şikâyeti' },
}

export function valueLabel(field: string, value: string): string {
  return VALUE_LABELS[field]?.[value] ?? value
}

export function fieldLabel(key: string): string {
  return FIELD_LABELS[key] ?? key
}

const FIELD_ORDER = Object.keys(FIELD_LABELS)

/** Alanları sözlükteki sıraya koyar (veritabanı JSON anahtar sırasını korumaz); bilinmeyenler sonda. */
export function byFieldOrder(a: string, b: string): number {
  const rank = (k: string) => (FIELD_ORDER.includes(k) ? FIELD_ORDER.indexOf(k) : FIELD_ORDER.length)
  return rank(a) - rank(b)
}

export const PILOT_STATUS_LABEL = {
  new: 'Yeni',
  contacted: 'İletişime geçildi',
  closed: 'Kapandı',
} as const

export const COMPANY_SIZE_OPTIONS = [
  { value: '1-10', label: '1–10 çalışan' },
  { value: '11-50', label: '11–50 çalışan' },
  { value: '51-250', label: '51–250 çalışan' },
  { value: '250+', label: '250+ çalışan' },
] as const

export const LANDING_TEXT = {
  badge: 'Açık kaynak · Pilot programı / Erken erişim',
  title: 'Şirketinize gelen e-postaları doğru departmana yönlendirin, ajanların hazırladığı işi onaylayın.',
  subtitle:
    'FlowPilot; ortak şirket posta kutularına gelen e-postaları yapay zekâyla sınıflandırır, emin olmadığı durumlarda insana bırakır ve departman ajanlarının hazırladığı kayıt ve taslakları insan onayına sunar.',
  ctaDemo: 'Canlı demoyu deneyin',
  ctaGithub: "GitHub'da inceleyin",
  ctaApply: 'Pilot programına başvurun',
  loginLink: 'Giriş yap',
  howHeading: 'Nasıl çalışır?',
  howSteps: [
    {
      step: '01',
      title: 'E-posta gelir',
      body: 'Bağlı IMAP posta kutularından gelen e-postalar ve ekleri (PDF, XLSX, CSV, düz metin) tekrarları ayıklanarak içeri alınır.',
    },
    {
      step: '02',
      title: 'Yapay zekâ yönlendirir, emin değilse insana bırakır',
      body: 'Kademeli sınıflandırma motoru departmanı ve konu türünü belirler. Güven eşiğin altındaysa otomatik yönlendirmez, inceleme kuyruğuna alır.',
    },
    {
      step: '03',
      title: 'Departman ajanı işi hazırlar, insan onaylar',
      body: 'İlgili departman ajanı teklif çıkarma, fiyat güncelleme veya yanıt taslağı gibi öneriler üretir. Hazırlanan öneriler insan onayından sonra uygulanır; reddedilen öneriler uygulanmaz.',
    },
  ],
  metricsHeading: 'Ölçülmüş sonuçlar',
  metricsNote:
    'Kurgusal veri setiyle ölçülmüştür (74 e-postalık yönlendirme test seti ve 30 belgelik teklif çıkarma seti; canlı üretim verisi değildir).',
  metricsRows: [
    { metric: 'Departman yönlendirme doğruluğu', value: '%97,3', target: '≥ %90' },
    { metric: 'Otomatik yönlendirmede hata oranı', value: '%1,5', target: '≤ %5' },
    { metric: 'Manuel incelemeye yönlendirilen oran', value: '%10,8', target: 'Güven eşiği 0,75' },
    { metric: 'Teklif çıkarma alan doğruluğu', value: '%98,7', target: '≥ %90 (762 alan)' },
    { metric: 'İşaretsiz yanlış tutar', value: '0', target: '0' },
  ],
  metricsCols: {
    metric: 'Ölçüm',
    value: 'Sonuç',
    target: 'Hedef / Not',
  },
  highlightsHeading: 'Öne çıkanlar',
  highlights: [
    {
      title: 'İnsan onaylı uygulama',
      body: 'Departman ajanları veritabanına doğrudan yazmaz. Mevcut tüm öneri türleri insan onayından geçer; reddedilen öneriler uygulanmaz.',
    },
    {
      title: 'Denetim kaydı',
      body: 'Alınan e-postalar, yönlendirme kararları, manuel düzeltmeler ve onay/ret gerekçeleri denetim kaydına yalnızca eklenir; uygulama tarafından değiştirilmez.',
    },
    {
      title: 'Kaynak ve tutar kontrolü',
      body: 'Çıkarılan teklif satırları kaynak metin ve aritmetik tutarlılık açısından doğrulanır; şüpheli alanlar açıkça işaretlenir.',
    },
    {
      title: 'Panelden departman ve posta kutusu yönetimi',
      body: 'Şirket profilini, departmanları, konu türlerini ve IMAP posta kutularını kod değiştirmeden yönetim panelinden yapılandırabilirsiniz.',
    },
  ],
  formHeading: 'Pilot programına başvurun',
  formSubtitle:
    'FlowPilot açık kaynak olarak geliştirilmektedir. Kurumunuzda erken erişim / pilot kurulumu değerlendirmek için formu doldurabilirsiniz.',
  fullNameLabel: 'Ad soyad',
  workEmailLabel: 'İş e-postası',
  companyLabel: 'Şirket',
  roleLabel: 'Görev (isteğe bağlı)',
  companySizeLabel: 'Şirket büyüklüğü',
  noteLabel: 'Kısa not (isteğe bağlı)',
  notePlaceholder: 'Örn. günlük e-posta hacminiz, kullanmak istediğiniz departmanlar veya sorularınız…',
  consentPrefix: 'KVKK kapsamındaki ',
  consentLink: 'Aydınlatma Metni',
  consentSuffix:
    '’ni okudum; pilot başvurumun değerlendirilmesi ve tarafımla iletişime geçilmesi amacıyla kişisel verilerimin işlenmesine açık rıza veriyorum.',
  submitButton: 'Başvuruyu gönder',
  submittingButton: 'Gönderiliyor…',
  successTitle: 'Başvurunuz alındı',
  successBody: 'Pilot başvurunuz kaydedildi. En kısa sürede dönüş yapılacaktır.',
  footerKvkk: 'KVKK Aydınlatma Metni',
  footerGithub: 'GitHub',
  footerNote: 'FlowPilot · Açık kaynak kurumsal e-posta yönlendirme platformu',
} as const

export const KVKK_TEXT = {
  templateNotice:
    'Bu metin bir şablondur; yayınlamadan önce hukuki olarak gözden geçirilmelidir.',
  placeholder: '[Doldurulmalı]',
  title: 'KVKK Aydınlatma Metni (Pilot Başvuru Formu)',
  backHome: 'Ana sayfaya dön',
  sections: {
    controllerTitle: '1. Veri Sorumlusu',
    purposeTitle: '2. Kişisel Verilerin İşlenme Amacı',
    purposeBody:
      'Pilot başvuru formunda paylaştığınız ad soyad, iş e-posta adresi, şirket adı, görev (isteğe bağlı), şirket büyüklüğü ve başvuru notu bilgileri; yalnızca FlowPilot pilot programı / erken erişim başvurunuzun değerlendirilmesi ve başvurunuza dönüş yapılması amacıyla işlenir.',
    minimizationTitle: '3. Veri En Aza İndirme',
    minimizationBody:
      'Başvuru sırasında IP adresiniz ve tarayıcı bilgileriniz veritabanında saklanmaz. Yalnızca formda açıkça ilettiğiniz bilgiler ve onay metni sürümü kaydedilir.',
    legalBasisTitle: '4. Hukuki Sebep',
    legalBasisBody:
      'Kişisel verileriniz, 6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) m. 5/1 kapsamında form üzerinde verdiğiniz açık rızaya dayanılarak işlenir.',
    retentionTitle: '5. Saklama Süresi',
    retentionBody:
      'Başvuru verileri, pilot değerlendirme sürecinin gerektirdiği süre boyunca ve önerilen azami 12 ay süreyle saklanır; sürenin dolması veya talebiniz hâlinde silinir.',
    transferTitle: '6. Kişisel Verilerin Aktarımı',
    transferBody:
      'Başvuru verileriniz üçüncü kişilere veya yurt dışına aktarılmaz; pazarlama ya da reklam amacıyla kullanılmaz.',
    rightsTitle: '7. İlgili Kişinin Hakları (KVKK m. 11)',
    rightsIntro: 'KVKK’nın 11. maddesi uyarınca veri sorumlusuna başvurarak:',
    rightsItems: [
      'Kişisel verilerinizin işlenip işlenmediğini öğrenme ve bilgi talep etme,',
      'İşlenme amacını ve amacına uygun kullanılıp kullanılmadığını öğrenme,',
      'Eksik veya yanlış işlenmiş olması hâlinde düzeltilmesini isteme,',
      'KVKK m. 7 çerçevesinde kişisel verilerinizin silinmesini veya yok edilmesini isteme,',
      'Açık rızanızı dilediğiniz zaman geri alma',
    ],
    rightsOutro: 'haklarına sahipsiniz. Taleplerinizi yukarıda belirtilen iletişim adresine iletebilirsiniz.',
  },
} as const

export const PILOT_APPLICATIONS_TEXT = {
  pageTitle: 'Pilot başvuruları',
  pageSubtitle: 'Tanıtım sayfasından gelen pilot başvurularını inceleyin, durumlarını güncelleyin veya KVKK kapsamında silin.',
  forbidden: 'Bu sayfa yalnızca yöneticilere açıktır.',
  loading: 'Pilot başvuruları yükleniyor…',
  empty: 'Henüz pilot başvurusu bulunmuyor.',
  filterAll: 'Tümü',
  colDate: 'Tarih',
  colApplicant: 'Başvuran',
  colCompany: 'Şirket',
  colNote: 'Not',
  colStatus: 'Durum',
  colActions: 'İşlem',
  deleteButton: 'Sil',
  deleteConfirmTitle: 'Pilot başvurusunu sil',
  deleteConfirmBody:
    'Bu başvuru kaydı kalıcı olarak silinecek (KVKK silme hakkı). Denetim kaydında kişisel veri tutulmaz, yalnızca silme işlemi kaydedilir.',
  deleteConfirmOk: 'Kalıcı olarak sil',
  deleteConfirmCancel: 'Vazgeç',
  deletedNotice: 'Başvuru kalıcı olarak silindi.',
} as const

export const PROPOSAL_EDIT_TEXT = {
  editButton: 'Düzenle',
  editedBadge: 'Düzenlendi',
  editedByPrefix: 'Düzenleyen',
  showOriginal: 'Ajanın ilk hâlini göster',
  hideOriginal: 'Ajanın ilk hâlini gizle',
  saveButton: 'Kaydet',
  savingButton: 'Kaydediliyor…',
  cancelButton: 'Vazgeç',
  addItemButton: 'Kalem ekle',
  removeItemButton: 'Sil',
  changedFieldsPrefix: 'Değişen alanlar',
  supplierSelectLabel: 'Seçilen tedarikçi',
  headerSection: 'Başlık bilgileri',
  linesSection: 'Satırlar',
} as const

export const OUTBOUND_TEXT = {
  modeOffBanner: 'Gönderim kapalı: onay yalnızca taslağı kaydeder, dışarıya e-posta gitmez.',
  modeTestBanner: (recipient: string) =>
    `Test kipi: onaylanan e-postalar asıl alıcı yerine ${recipient} adresine gider.`,
  modeLiveBanner: 'Canlı gönderim açık: onaylanan yanıtlar alıcıya e-posta olarak gönderilir.',
  statusLabel: {
    queued: 'Kuyrukta',
    sending: 'Gönderiliyor',
    sent: 'Gönderildi',
    failed: 'Gönderilemedi',
    cancelled: 'İptal edildi',
  },
  savedNotSent: 'Kaydedildi · Gönderim kapalı',
  retryButton: 'Yeniden dene',
  showSentEmail: 'Gönderilen e-postayı göster',
  hideSentEmail: 'Gönderilen e-postayı gizle',
  confirmTitle: 'Yanıtı onayla ve gönder',
  confirmOk: 'Onayla ve gönder',
  confirmCancel: 'Vazgeç',
  confirmLiveBody: (to: string) => `Bu yanıt ${to} adresine e-posta olarak gönderilecek.`,
  confirmTestBody: (to: string, testRecipient: string) =>
    `Test kipi açık: bu yanıt asıl alıcı (${to}) yerine ${testRecipient} adresine e-posta olarak gönderilecek.`,
} as const

export const PROCUREMENT_RECORDS_TEXT = {
  navLabel: 'Kayıtlar',
  pageTitle: 'Satın Alma kayıtları',
  pageSubtitle: 'Onaylanıp sisteme işlenen teklifler, satın alma taslakları, iç talepler, fiyat listesi ve yanıtlar.',
  forbidden: 'Bu kayıtları yalnızca yöneticiler ve Satın Alma kullanıcıları görebilir.',
  searchPlaceholder: 'Tedarikçi, talep no, ürün kodu veya konu ara…',
  exportCsv: 'CSV indir',
  loading: 'Kayıtlar yükleniyor…',
  emptyTitle: 'Kayıt bulunamadı',
  emptyDesc: 'Onaylanan Satın Alma önerileri burada listelenir.',
  sourceEmail: 'Kaynak e-posta',
  openEmail: 'E-postayı aç',
  approvedBy: 'Onaylayan',
  showDetail: 'Ayrıntı',
  hideDetail: 'Gizle',
  copyText: 'Metni kopyala',
  copied: 'Kopyalandı',
  prevPage: 'Önceki',
  nextPage: 'Sonraki',
  tabs: {
    quotes: 'Teklifler',
    'purchase-drafts': 'Satın alma taslakları',
    'purchase-requests': 'Talepler',
    'supplier-prices': 'Fiyat listesi',
    replies: 'Yanıtlar',
  },
  replyKind: {
    order_status_inquiry: 'Sipariş durumu',
    supplier_complaint: 'Tedarikçi şikâyeti',
  } as Record<string, string>,
} as const
