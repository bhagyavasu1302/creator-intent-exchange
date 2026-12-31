# Intent Exchange

A standalone marketplace for creator communities. Members describe what they need or browse merchant offers. Staff approve offers and configure marketplace rules. The app follows claims through merchant and member confirmation, then records rewards in an internal ledger.

## Run locally

To restore the project from GitHub, clone the repository and open the new folder.

```powershell
git clone https://github.com/bhagyavasu1302/creator-intent-exchange.git
Set-Location creator-intent-exchange
```

Use Python 3.12+, Node.js 22+, and Docker Compose. Copy `.env.example` to `.env`. Set a local PostgreSQL password in both database settings, separate random secrets of at least 32 characters for auth and claims, and your staff email in `IX_BOOTSTRAP_STAFF_EMAILS`.

From the repository root, start the database and local email inbox.

```powershell
docker compose --env-file .env -f infra/compose.yaml up -d --wait
python -m pip install -r apps/api/requirements.txt
python -m uvicorn --app-dir apps/api app.main:app --port 8000
```

In a second terminal, start the web app.

```powershell
npm --prefix apps/web ci
npm --prefix apps/web run dev
```

Open the Vite URL printed in the terminal. Read local OTP mail in Mailpit at http://localhost:8025. Sign in with the configured staff email, then add your first categories and markets under Staff. Use distinct email identities for creator, merchant, and member workflows. Public pass links can be opened before sign-in.

Run a separate worker for claim expiry and reward holds. In PowerShell, use `$env:PYTHONPATH = "apps/api"` and `python -m app.worker` from the repository root. The API initializes the schema at startup. API contracts are available at http://localhost:8000/docs.

## Project library

Open **Project library** from the app sidebar or go to [http://127.0.0.1:5173/library](http://127.0.0.1:5173/library). The library is available before sign-in. The web build includes the documents, downloads, and interactive prototype. The prototype runs inside the library without a separate frontend process or a database.

The same source files and exports are versioned in this repository.

| Resource | Repository file |
| --- | --- |
| Setup guide | [README](README.md#run-locally) |
| Interactive prototype | [Prototype source and walkthrough](apps/prototype/README.md) |
| Product requirements | [PRD](docs/intent-exchange/prd.md) |
| Business evaluation | [Business evaluation](docs/intent-exchange/business-evaluation.md) |
| Unit economics | [Editable CSV model](docs/intent-exchange/unit-economics.csv) |
| Investor deck | [PDF](docs/intent-exchange/deck/pitch.pdf), [editable PowerPoint](docs/intent-exchange/deck/pitch.pptx), [Marp source](docs/intent-exchange/deck/pitch.md) |
| API contract | [OpenAPI JSON](contracts/openapi.json) |

## Providers

- **Production OTP email** uses the `IX_SMTP_*` settings. Set `IX_COOKIE_SECURE=true` for HTTPS and `IX_PUBLIC_ORIGINS` to the public site origins. Mailpit is for local testing.
- **LLM parsing** awaits a provider and API key. Structured request entry and database matching work independently.
- **Razorpay, RazorpayX and Oil Payment System** await integration. Offer budgets and reward entries represent internal accounting only. They do not collect merchant funds or pay recipients.

Keep credentials in local environment files or the deployment secret store.

## Recovery and scale

GitHub stores versioned source and database migrations. It does not contain customer records. Back up PostgreSQL separately, including a tested restore procedure. Configure the database connection pool per API process and budget total connections across API and worker replicas. Claims use transaction locks and conditional budget updates. Discovery uses indexed filters and cursor pagination. The load targets in the product plan need measurement before deployment sizing.
