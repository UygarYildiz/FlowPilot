# FlowPilot

**Human-in-the-loop AI operations platform for inbound business email: tiered classification, department agents, editable approval workflow with real effects (SMTP outbound, department records, signed webhooks), and append-only audit trail.**

> **Türkçe özet:** FlowPilot, şirketlerin ortak posta kutularına gelen e-postaları (ve PDF/XLSX/CSV eklerini) kademeli yapay zekâ motoruyla (SubQ → Gemini → insan) doğru departmana yönlendiren, departman ajanlarıyla teklif çıkarma / fiyat güncelleme / yanıt taslağı gibi öneriler hazırlayan ve bunları insan düzenlemesi + onayından sonra tek bir yürütücüyle uygulayan (kayıt ekranları + CSV, SMTP giden kutusu, imzalı webhook) açık kaynaklı bir platformdur. Aşağıda tek komutla (API anahtarı gerektirmeden) Docker kurulumu, sentetik ölçüm sonuçları ve mimari özet yer alır; iç tasarım belgeleri Türkçe olarak [`docs/`](docs/) klasöründedir ([`ILERLEME.md`](ILERLEME.md), [`docs/MIMARI.md`](docs/MIMARI.md), [`docs/KARARLAR.md`](docs/KARARLAR.md)).

---

## Demo

*Recorded on the synthetic Atlas Endüstri demo dataset; the panel UI is in Turkish.*

**1. One email, two departments.** A customer reports a short delivery *and* a wrong invoice. The tiered engine (SubQ first, then Gemini) routes it to both Logistics and Finance, each with its own topic, priority, suggested action and a visible rationale.

![Routing an email to Logistics and Finance](docs/images/demo-routing.gif)

**2. When unsure, it asks a human.** An event advertisement matches no department, so instead of guessing it waits in the review queue. An admin closes it as irrelevant; the reason is written to the audit trail.

![Review queue: closing an irrelevant email](docs/images/demo-review.gif)

**3. The agent prepares, a human approves.** The Procurement agent has extracted a supplier quote from the attached PDF (lines, totals, VAT). After approval it is applied once and appears in Procurement records.

![Approving an extracted quote](docs/images/demo-approval.gif)

## Screenshots

*All screenshots below are captured from the synthetic Atlas Endüstri demo dataset (`backend/seed/atlas/demo_snapshot.json`).*

| Public Landing Page (`FLOWPILOT_PUBLIC_SITE=true`) | Operations Inbox |
|---|---|
| ![FlowPilot landing page](docs/images/landing.png) | ![FlowPilot inbox](docs/images/inbox.png) |

| Email Detail & Agent Proposal Approval | Inline Proposal Editing & Outbound Mode Banner |
|---|---|
| ![Email detail with agent proposal](docs/images/email-proposal.png) | ![Proposal editing form](docs/images/proposal-edit.png) |

| Procurement Records & CSV Export | Configurable Departments & Company Profile |
|---|---|
| ![Procurement records screen](docs/images/procurement-records.png) | ![Departments settings](docs/images/departments.png) |

---

## Architecture

```mermaid
flowchart LR
    A["IMAP / Seed<br/>Ingest + Extract<br/>(PDF, XLSX, CSV)"] --> B["Cascade Classifier<br/>SubQ → Gemini → Human"]
    B -->|"confidence < threshold<br/>or unknown"| H["Manual Review<br/>(Human Triage)"]
    B -->|"routed"| C["Department Agent<br/>(e.g. Procurement)"]
    B -.->|"email.routed"| W["Signed Webhook Queue<br/>(HMAC-SHA256 + SSRF Guard)"]
    H -->|"re-routed"| C
    C --> D["Proposal<br/>(Validated, Editable, Versioned)"]
    D --> E{"Human Decision<br/>(Edit / Approve / Reject)"}
    E -->|"Approve (expected_version)"| F["Single Core Executor<br/>(FOR UPDATE + SAVEPOINT)"]
    E -->|"Reject"| R["Rejected<br/>(Never Applied)"]
    F --> DB[("Department Records<br/>+ CSV Export")]
    F -->|"reply_draft (test/live)"| O["Outbound Email Queue<br/>(Worker SMTP Delivery)"]
    F -->|"proposal.executed"| W
    A -.-> G[("Audit Trail<br/>(Append-only by app)")]
    B -.-> G
    C -.-> G
    F -.-> G
    R -.-> G
```

---

## Approval Has Real Effects

Agents never mutate business tables or send external messages directly. Every proposal can be edited inline before approval (re-validated against its schema and deterministic checks, preserving `original_payload` in the audit trail) and is protected by optimistic locking (`version` + `expected_version` → `409 Conflict` if someone else edited it while you were reviewing).

Once approved, the single core executor applies the proposal atomically:

| Proposal Type | Effect on Approval |
|---|---|
| `record_quote` | Saves supplier quote and all line items to Procurement records (viewable in **Satın Alma → Kayıtlar**, exportable to Excel-compatible CSV). |
| `purchase_draft` | Saves the selected per-item supplier comparison draft and total to Procurement records (exportable to CSV). |
| `create_purchase_request` | Allocates the next sequential request number (`SAT-YYYY-NNN`) and saves the internal purchase request (exportable to CSV). |
| `update_supplier_prices` | Records updated supplier unit prices in the Procurement price list with source email and approver links. |
| `reply_draft` | Saves the reply to Procurement records and, when `FLOWPILOT_OUTBOUND_MODE` is `test` or `live` (never in demo mode), enqueues it into `outbound_email` in the same DB transaction for the worker to send via SMTP with threading headers (`In-Reply-To`, `References`, stable `Message-ID`). |
| *All executed proposals* | Enqueues a signed `proposal.executed` webhook delivery (metadata + panel link only, never email body) when `FLOWPILOT_WEBHOOK_URL` and `FLOWPILOT_WEBHOOK_SECRET` are configured (disabled in demo mode). |

---

## Measured Results (Synthetic Evaluation Sets)

> **Note:** All metrics below were measured on synthetic evaluation datasets (no production customer emails). Full reports are committed under `backend/evals/results/`.

### 1. Tiered Email Routing (`cascade`: SubQ `subq-snap-1.2` → Gemini `gemini-3.5-flash-lite` → Human)

Measured on the 74-email synthetic test split ([report](backend/evals/results/routing-20261119-150223-cascade-subq-subq-snap-1.2-gemini-gemini-3.5-flash-lite.md)):

| Metric | Result | Target / Note |
|---|---|---|
| Department accuracy | **97.3%** | ≥ 90% |
| Auto-routed error rate | **1.5%** | ≤ 5% (1 email) |
| Procurement intent accuracy | **100%** | ≥ 85% |
| Overall intent accuracy | **97.3%** | Across all 4 departments |
| Multi-department recall | **100%** | Emails matching >1 department |
| Manual review rate | **10.8%** | Routed to human triage when uncertain |
| Gemini call reduction | **~78% fewer** | SubQ resolved 58/74 (52 auto); Gemini called on 16/74 |

### 2. Quote Document Extraction (`quote-extract-v1`, Gemini `gemini-3.5-flash-lite`)

Measured on 30 synthetic quote documents including deliberate arithmetic/source traps ([report](backend/evals/results/extraction-20261119-215718-gemini-gemini-3.5-flash-lite.md)):

| Metric | Result | Target / Note |
|---|---|---|
| Field accuracy | **98.7%** | ≥ 90% (762 fields) |
| Unflagged wrong amounts | **0** | Target 0 |
| Amount accuracy | **100%** | Verified against source text |
| Quote / non-quote classification | **100%** | — |
| False-positive warnings | 10 | All raised on intentional trap documents |

---

## Key Engineering Decisions

All architectural choices are recorded as ADRs in [`docs/KARARLAR.md`](docs/KARARLAR.md). Highlights:

- **Tiered Classification & Fault Tolerance (ADR-013, ADR-018):** A calibrated fast decision model (SubQ) handles clear cases; uncertain emails escalate to Gemini; if both remain below threshold (`0.75`), the email goes to human triage. Transient LLM outages are bounded by a 20 s retry budget, a 45 s circuit breaker, and up to 3 deferrals before falling back to human review so one failing call never blocks the queue.
- **Editable Proposals, Optimistic Locking & Exactly-Once Execution (ADR-014, ADR-027):** Department agents never mutate business tables directly. Pending proposals can be edited inline with schema & deterministic re-validation (`original_payload` preserved); `version` + `expected_version` prevents approving unseen changes (`409 Conflict`). After approval, a single core executor acquires `SELECT ... FOR UPDATE` and runs `apply()` inside a `SAVEPOINT`. Rejected proposals are never applied.
- **Transactional Outbox for SMTP & Signed Webhooks (ADR-027):** Neither SMTP nor webhook HTTP calls run inside the approval transaction. `apply()` writes to `outbound_email` / `webhook_delivery` atomically; the worker drains both queues with `FOR UPDATE SKIP LOCKED`, timeouts, exponential backoff, and stuck-`sending` recovery. Outbound supports `off` (default), `test` (reroutes all mail to a test address with `[TEST → ...]` prefix), and `live` — and is forced `off` in demo mode. Reply subjects preserve Turkish/Outlook prefixes (`Re:`, `RE:`, `Ynt:`, `Cvp:`, `AW:`).
- **Source & Arithmetic Verification (ADR-015, ADR-019):** Extracted quote figures are checked against raw document text and recalculated arithmetically without silent auto-correction; issues surface as structured warnings/errors on the approval card. Duplicate quotes are suppressed and revised quotes are flagged via normalized quote number and content fingerprint.
- **IMAP IDLE, Encrypted Mailboxes & Malformed-Email Resilience (ADR-017, ADR-021, ADR-024):** The worker tracks per-mailbox UID cursors in PostgreSQL, uses IMAP IDLE with polling fallback, enforces a 30 s command timeout, and supports UTF-7 folder names. Mailboxes configured in `/ayarlar/posta-kutulari` store IMAP/SMTP app passwords encrypted at rest (Fernet + HKDF); changing `host` or `smtp_host` requires re-entering the password so stored credentials are never sent to a different server. Corrupt RFC 822 emails are preserved as raw `.eml` attachments and routed straight to human review without invoking an LLM.
- **Plugin Architecture & Enforced Boundaries (ADR-004, ADR-010, ADR-025):** Departments, intents, and company profile are configurable in PostgreSQL (`/ayarlar/departmanlar`) and matched by key to code-level plugins (agent, proposal types, read-only tools, and plugin HTTP routers mounted at the composition root). Five [`import-linter`](backend/pyproject.toml) contracts run in CI to enforce that `core` never imports `departments`, departments never import each other or `api`, and `llm` stays independent.

---

## Quick Start (Docker — No API Keys Required)

Run the full stack (PostgreSQL + FastAPI backend + compiled React panel) with pre-loaded synthetic demo data in a single command:

```bash
git clone https://github.com/UygarYildiz/FlowPilot.git
cd FlowPilot
docker compose --profile app up --build
```

On first boot, the container runs `alembic upgrade head` and loads the synthetic demo snapshot (`15` emails, `6` proposals, `5` attachments) using `FLOWPILOT_LLM_PROVIDER=fake` — no external API keys are needed.

- Open **http://localhost:8000** to see the public landing page (`FLOWPILOT_PUBLIC_SITE=true`) and pilot application form (`/kvkk` privacy template included).
- Click **Canlı demoyu deneyin** (or go to `/giris`) and sign in with a demo account (password: `flowpilot-demo`):
  - Admin: `yonetici@atlas-endustri.example`
  - Procurement: `satinalma@atlas-endustri.example`
  - Finance: `finans@atlas-endustri.example`
  - Sales: `satis@atlas-endustri.example`
  - Logistics: `lojistik@atlas-endustri.example`

To stop and remove containers and demo data:

```bash
docker compose --profile app down -v
```

> **Live mode with IMAP/SMTP/Webhook worker:** The background worker intentionally refuses to start while `FLOWPILOT_DEMO_MODE=true` (ADR-022). `docker-compose.yml` forwards `FLOWPILOT_OUTBOUND_*`, `FLOWPILOT_SMTP_*`, `FLOWPILOT_WEBHOOK_*`, and `FLOWPILOT_PUBLIC_BASE_URL` to both `web` and `worker` (all default to `off`/empty). To run both services in non-demo mode:
> ```bash
> FLOWPILOT_DEMO_MODE=false docker compose --profile app --profile worker up --build
> ```

---

## Local Development

Prerequisites: [uv](https://docs.astral.sh/uv/), Node.js 24, Docker (for PostgreSQL).

```bash
# 1. Start PostgreSQL only (localhost:5433)
docker compose up -d

# 2. Backend setup
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run flowpilot ingest seed
uv run flowpilot classify
uv run flowpilot users demo
uv run uvicorn flowpilot.main:app --reload

# 3. Frontend dev server (in another terminal, http://localhost:5173)
cd frontend
npm ci
npm run dev
```

### Verification Commands (same as CI)

```bash
# Backend
cd backend
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run lint-imports
uv run pytest -q

# Frontend
cd frontend
npm run lint
npm test
npm run build
```

---

## Configuration

All environment variables are documented in [`backend/.env.example`](backend/.env.example) (verified against `Settings` in CI). Key settings:

| Variable | Default | Purpose |
|---|---|---|
| `FLOWPILOT_ENV` | `development` | Set to `production` behind HTTPS (`Secure` session cookies, disables `http://localhost` webhooks). |
| `FLOWPILOT_DATABASE_URL` | `postgresql+psycopg://...5433/flowpilot` | PostgreSQL connection string. |
| `FLOWPILOT_SECRET_KEY` | `dev-secret-change-me` | Signs session cookies. **Must be changed in production.** |
| `FLOWPILOT_ENCRYPTION_KEY` | *(empty)* | Encrypts stored IMAP/SMTP passwords (Fernet/HKDF). **Set a dedicated random key in production.** |
| `FLOWPILOT_DECISION_ENGINE` | `llm` | Classifier engine: `llm`, `subq`, `clef`, or `cascade`. |
| `FLOWPILOT_LLM_PROVIDER` | `fake` | Generative model provider: `fake` (tests/demo) or `gemini`. |
| `GEMINI_API_KEY` / `SUBQ_API_KEY` | *(empty)* | Provider API keys for live classification and agents. |
| `FLOWPILOT_PANEL_DIR` | *(empty)* | Directory of compiled frontend (`dist/`) served by FastAPI. |
| `FLOWPILOT_DEMO_MODE` | `false` | Enables demo reset button/API; disables worker, SMTP outbound, and webhooks. Keep `false` in production. |
| `FLOWPILOT_PUBLIC_SITE` | `false` | Serves the public landing page and pilot application form at `/`. |
| `FLOWPILOT_REPO_URL` | *(empty)* | GitHub link shown on the landing page (hidden when empty). |
| `FLOWPILOT_DATA_CONTROLLER_NAME` / `FLOWPILOT_CONTACT_EMAIL` | *(empty)* | Populates the `/kvkk` privacy notice template. |
| `FLOWPILOT_OUTBOUND_MODE` | `off` | Outbound email mode: `off` (save only), `test` (reroute to test recipient), or `live`. Always `off` in demo mode. |
| `FLOWPILOT_OUTBOUND_TEST_RECIPIENT` | *(empty)* | Required when `FLOWPILOT_OUTBOUND_MODE=test`; all outbound mail goes here. |
| `FLOWPILOT_SMTP_HOST` / `PORT` / `SECURITY` | *(empty)* / `465` / `ssl` | Optional SMTP settings for the `.env` mailbox (panel mailboxes store their own SMTP settings). |
| `FLOWPILOT_OUTBOUND_MAX_ATTEMPTS` | `5` | Max SMTP retry attempts before marking an outbound email `failed`. |
| `FLOWPILOT_WEBHOOK_URL` / `FLOWPILOT_WEBHOOK_SECRET` | *(empty)* | Signed webhook delivery for `proposal.executed` and `email.routed` (disabled when empty or in demo mode). |
| `FLOWPILOT_WEBHOOK_TIMEOUT_SECONDS` / `MAX_ATTEMPTS` | `10` / `5` | Webhook HTTP timeout and max retry attempts. |
| `FLOWPILOT_PUBLIC_BASE_URL` | *(empty)* | Optional base URL used to build full panel links in webhook payloads (e.g. `https://panel.example.com`). |

### Webhook Verification

When `FLOWPILOT_WEBHOOK_URL` and `FLOWPILOT_WEBHOOK_SECRET` are configured (and `FLOWPILOT_DEMO_MODE=false`), the worker sends signed JSON notifications (`proposal.executed`, `email.routed`) containing only IDs, type, department, summary, and panel link (never email bodies). SSRF protection allows only `https://` (plus `http://localhost` in development), blocks private/loopback/link-local/reserved IP ranges after DNS resolution, and disables HTTP redirects. Requests include `X-FlowPilot-Timestamp` (Unix seconds) and `X-FlowPilot-Signature: sha256=<HMAC-SHA256>` computed over `"{timestamp}.{raw_body}"`:

```python
import hashlib, hmac, time

def verify_flowpilot_webhook(raw_body: bytes, timestamp: str, signature: str, secret: str) -> bool:
    if abs(int(time.time()) - int(timestamp)) > 300:  # reject replays older than 5 min
        return False
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        f"{timestamp}.".encode("utf-8") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
```

---

## Deployment Notes

- **Topology (e.g., Render or any container host):** Run two services from the same `Dockerfile` sharing PostgreSQL and persistent attachment storage:
  1. **Web service:** `uvicorn flowpilot.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"` (restrict `--forwarded-allow-ips` to your reverse proxy's IP/CIDR when known). The `--proxy-headers` flag ensures rate limiting on `POST /api/pilot-applications` sees the real client IP via `request.client.host` without trusting spoofed `X-Forwarded-For` headers directly.
  2. **Worker service** (live mode only, `FLOWPILOT_DEMO_MODE=false`): `flowpilot worker` (with `FLOWPILOT_SKIP_MIGRATIONS=true`).
- **Required production secrets:** Always generate strong, unique values for `FLOWPILOT_SECRET_KEY` and `FLOWPILOT_ENCRYPTION_KEY`, and set `FLOWPILOT_ENV=production`.
- **Data privacy & LLM tiers:** Do **not** send real customer or personal emails to free-tier LLM APIs that may use prompts for model training. Use a paid, zero-data-retention API tier or a self-hosted model for real mailboxes.
- **KVKK / Privacy notice (`/kvkk`):** The built-in `/kvkk` page is a **template** and includes a reminder banner; it must be reviewed by legal counsel before collecting real pilot applications.

---

## Project Structure

```text
FlowPilot/
├── Dockerfile                 # Multi-stage build (Node 24 panel + Python 3.12 runtime)
├── docker-compose.yml         # db (default), web (--profile app), worker (--profile worker)
├── docker-entrypoint.sh       # Auto-migrates and seeds demo snapshot on empty DB
├── backend/
│   ├── src/flowpilot/
│   │   ├── api/               # FastAPI routers, auth, panel static serving, pilot form
│   │   ├── core/              # Models, ingestion, decision engine, proposals, outbound, webhooks, audit
│   │   ├── departments/       # Plugin packages (procurement agent + records API, finance, sales_orders, logistics)
│   │   ├── llm/               # Provider-agnostic LLM & decision model clients
│   │   ├── evals/             # Routing, extraction, and latency evaluation harnesses
│   │   ├── worker.py          # Multi-mailbox IMAP IDLE + polling + outbound/webhook worker
│   │   └── demo.py            # Snapshot export/import and demo reset
│   ├── migrations/            # Alembic schema migrations
│   ├── seed/atlas/            # Synthetic company dataset and demo_snapshot.json
│   └── tests/                 # Pytest suite (PostgreSQL + fake LLM)
├── frontend/                  # React 19 + Vite + Tailwind CSS v4 + TanStack Query
├── docs/                      # Architecture, ADRs, design guide, Turkish project docs
├── LICENSE                    # MIT License
├── SECURITY.md                # Private vulnerability reporting policy
└── CHANGELOG.md               # Release notes
```

---

## Security & License

- **Security:** See [`SECURITY.md`](SECURITY.md) for private vulnerability reporting.
- **License:** Licensed under the [MIT License](LICENSE).
