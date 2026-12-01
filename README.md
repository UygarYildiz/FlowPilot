# FlowPilot

**Human-in-the-loop AI operations platform for inbound business email: tiered classification, department agents, approval workflow, and append-only audit trail.**

> **Türkçe özet:** FlowPilot, şirketlerin ortak posta kutularına gelen e-postaları (ve PDF/XLSX/CSV eklerini) kademeli yapay zekâ motoruyla (SubQ → Gemini → insan) doğru departmana yönlendiren, departman ajanlarıyla teklif çıkarma / fiyat güncelleme / yanıt taslağı gibi öneriler hazırlayan ve bunları insan onayından sonra tek bir yürütücüyle uygulayan açık kaynaklı bir platformdur. Aşağıda tek komutla (API anahtarı gerektirmeden) Docker kurulumu, sentetik ölçüm sonuçları ve mimari özet yer alır; iç tasarım belgeleri Türkçe olarak [`docs/`](docs/) klasöründedir ([`ILERLEME.md`](ILERLEME.md), [`docs/MIMARI.md`](docs/MIMARI.md), [`docs/KARARLAR.md`](docs/KARARLAR.md)).

---

## Screenshots

*All screenshots below are captured from the synthetic Atlas Endüstri demo dataset (`backend/seed/atlas/demo_snapshot.json`) running in Docker.*

| Public Landing Page (`FLOWPILOT_PUBLIC_SITE=true`) | Operations Inbox |
|---|---|
| ![FlowPilot landing page](docs/images/landing.png) | ![FlowPilot inbox](docs/images/inbox.png) |

| Email Detail & Agent Proposal Approval | Configurable Departments & Company Profile |
|---|---|
| ![Email detail with agent proposal](docs/images/email-proposal.png) | ![Departments settings](docs/images/departments.png) |

---

## Architecture

```mermaid
flowchart LR
    A["IMAP / Seed<br/>Ingest + Extract<br/>(PDF, XLSX, CSV)"] --> B["Cascade Classifier<br/>SubQ → Gemini → Human"]
    B -->|"confidence < threshold<br/>or unknown"| H["Manual Review<br/>(Human Triage)"]
    B -->|"routed"| C["Department Agent<br/>(e.g. Procurement)"]
    H -->|"re-routed"| C
    C --> D["Proposal<br/>(Validated, Pending)"]
    D --> E{"Human Decision<br/>(Approve / Reject)"}
    E -->|"Approve"| F["Single Core Executor<br/>(FOR UPDATE + SAVEPOINT)"]
    E -->|"Reject"| R["Rejected<br/>(Never Applied)"]
    A -.-> G[("Audit Trail<br/>(Append-only by app)")]
    B -.-> G
    C -.-> G
    F -.-> G
    R -.-> G
```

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
- **Exactly-Once Proposal Execution (ADR-014):** Department agents never mutate business tables directly. They emit schema-validated `Proposal` records (`pending`). After human approval, a single core executor acquires a `SELECT ... FOR UPDATE` row lock and runs `apply()` inside a database `SAVEPOINT` in the same transaction as the status transition. Rejected proposals are never applied.
- **Source & Arithmetic Verification (ADR-015, ADR-019):** Extracted quote figures are checked against the raw document text and recalculated arithmetically without silent auto-correction; issues surface as structured warnings/errors on the approval card. Duplicate quotes are suppressed and revised quotes are flagged via normalized quote number and content fingerprint.
- **IMAP IDLE & Malformed-Email Resilience (ADR-017, ADR-021, ADR-024):** The worker tracks per-mailbox UID cursors in PostgreSQL, uses IMAP IDLE with polling fallback, enforces a 30 s command timeout, and supports UTF-7 folder names. Corrupt or unparseable RFC822 messages are preserved with a `parse_problem` note and raw `.eml` attachment, and sent directly to human review without invoking an LLM.
- **Encrypted Mailbox Credentials (ADR-024):** Mailboxes configured in the admin UI (`/ayarlar/posta-kutulari`) store IMAP app passwords encrypted at rest using Fernet with HKDF key derivation (`FLOWPILOT_ENCRYPTION_KEY`), while remaining backwards compatible with read-only `.env` mailbox settings.
- **Plugin Architecture & Enforced Boundaries (ADR-004, ADR-010, ADR-025):** Departments, intents, and company profile are configurable in PostgreSQL and matched by key to code-level agent plugins. Five [`import-linter`](backend/pyproject.toml) contracts run in CI to enforce that `core` never imports `departments`, departments never import each other, and `llm` stays independent.

---

## Quick Start (Docker — No API Keys Required)

Run the full stack (PostgreSQL + FastAPI backend + compiled React panel) with pre-loaded synthetic demo data in a single command:

```bash
git clone https://github.com/UygarYildiz/FlowPilot.git
cd FlowPilot
docker compose --profile app up --build
```

On first boot, the container runs `alembic upgrade head` and loads the synthetic demo snapshot (`15` emails, `6` proposals, `5` attachments) using `FLOWPILOT_LLM_PROVIDER=fake` — no external API keys are needed.

- Open **http://localhost:8000** to see the public landing page (`FLOWPILOT_PUBLIC_SITE=true`).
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

> **Live mode with IMAP worker:** The background worker intentionally refuses to start while `FLOWPILOT_DEMO_MODE=true` (ADR-022). To run both `web` and `worker` in non-demo mode:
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
| `FLOWPILOT_ENV` | `development` | Set to `production` behind HTTPS (`Secure` session cookies). |
| `FLOWPILOT_DATABASE_URL` | `postgresql+psycopg://...5433/flowpilot` | PostgreSQL connection string. |
| `FLOWPILOT_SECRET_KEY` | `dev-secret-change-me` | Signs session cookies. **Must be changed in production.** |
| `FLOWPILOT_ENCRYPTION_KEY` | *(empty)* | Encrypts stored IMAP passwords (Fernet/HKDF). **Set a dedicated random key in production.** |
| `FLOWPILOT_DECISION_ENGINE` | `llm` | Classifier engine: `llm`, `subq`, `clef`, or `cascade`. |
| `FLOWPILOT_LLM_PROVIDER` | `fake` | Generative model provider: `fake` (tests/demo) or `gemini`. |
| `GEMINI_API_KEY` / `SUBQ_API_KEY` | *(empty)* | Provider API keys for live classification and agents. |
| `FLOWPILOT_PANEL_DIR` | *(empty)* | Directory of compiled frontend (`dist/`) served by FastAPI. |
| `FLOWPILOT_DEMO_MODE` | `false` | Enables demo reset button/API; disables worker. Keep `false` in production. |
| `FLOWPILOT_PUBLIC_SITE` | `false` | Serves the public landing page and pilot application form at `/`. |
| `FLOWPILOT_REPO_URL` | *(empty)* | GitHub link shown on the landing page (hidden when empty). |
| `FLOWPILOT_DATA_CONTROLLER_NAME` / `FLOWPILOT_CONTACT_EMAIL` | *(empty)* | Populates the `/kvkk` privacy notice template. |
| `FLOWPILOT_WEBHOOK_URL` / `FLOWPILOT_WEBHOOK_SECRET` | *(empty)* | Signed webhook delivery for `proposal.executed` and `email.routed` (disabled when empty or in demo mode). |

### Webhook Verification

When `FLOWPILOT_WEBHOOK_URL` and `FLOWPILOT_WEBHOOK_SECRET` are configured (and `FLOWPILOT_DEMO_MODE=false`), the worker sends signed JSON notifications (`proposal.executed`, `email.routed`) containing only IDs, type, department, summary, and panel link (never email bodies). Requests include `X-FlowPilot-Timestamp` (Unix seconds) and `X-FlowPilot-Signature: sha256=<HMAC-SHA256>` computed over `"{timestamp}.{raw_body}"`:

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
│   │   ├── core/              # Models, ingestion, decision engine, proposals, executor, audit
│   │   ├── departments/       # Plugin packages (procurement agent, finance, sales_orders, logistics)
│   │   ├── llm/               # Provider-agnostic LLM & decision model clients
│   │   ├── evals/             # Routing, extraction, and latency evaluation harnesses
│   │   ├── worker.py          # Multi-mailbox IMAP IDLE + polling worker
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
