# Dr. Jyotsna Jagtap — Patient Engagement

WhatsApp engagement for the ENT Hospital & Rhinoplasty Center. Staff record an explicit opt-in, send a Meta-approved template, and read replies in the admin desk. The API uses the WhatsApp Cloud API. There is no mock sender.

The public website is not built. See `website/README.md`.

## Local setup

Requirements: Python 3.12, Node 22, and PostgreSQL 16 (Docker Compose) or a local Postgres you already run.

```bash
cp backend/.env.example backend/.env
cp admin-frontend/.env.example admin-frontend/.env
```

Edit `backend/.env`. Set `JWT_SECRET` to at least 32 characters. Leave the Meta and Gemini values empty until you have them. A phone number in the database is not consent.

Docker Compose also starts Postgres, the API, and the admin app:

```bash
docker compose up --build
```

The compose file seeds a local admin and a local JWT secret so the stack can boot. Change both before any shared or production deployment. `ENVIRONMENT=production` refuses that JWT and that admin password.

- Admin: http://localhost:5173
- API: http://localhost:8000
- API docs: http://localhost:8000/docs
- Local sign-in from Compose: `admin@clinic.local` / `local-dev-only-change-me`

Without Docker, create the database, then from `backend/`:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

From `admin-frontend/`:

```bash
npm install
npm run dev
```

## Database setup

The app uses the psycopg2 driver (`psycopg2-binary`), so URLs use `postgresql+psycopg2://`. Bare `postgres://` and `postgresql://` URLs are rewritten to psycopg2 automatically.

**Docker Compose backend.** Compose creates database `engagement` with user `engagement` and sets `DATABASE_URL` in `docker-compose.yml` with host `db`, the Compose service name. `backend/.env` is not used for this value.

```text
postgresql+psycopg2://engagement:engagement@db:5432/engagement
```

**Host-run backend** (`uvicorn` from `backend/`). The backend reads `DATABASE_URL` from `backend/.env`, and the host is `localhost`, not `db`:

```text
postgresql+psycopg2://engagement:<password>@localhost:5432/engagement
```

`localhost:5432` must reach a Postgres that has the `engagement` role. If a native Postgres (for example Homebrew) is running, it owns `localhost:5432` and shadows the Compose `db` port, so you get `role "engagement" does not exist`. Check with `lsof -nP -iTCP:5432 -sTCP:LISTEN`. Then either:

- Use the Compose database: stop the native server (`brew services stop postgresql@16`, or your version), then `docker compose up -d db`. The password is `engagement`.
- Use the native server: create the role and database there.

  ```bash
  createuser --pwprompt engagement
  createdb -O engagement engagement
  ```

On first API start, the app seeds communication segments, placeholder clinic knowledge, and an admin user when `ADMIN_EMAIL` and `ADMIN_PASSWORD` are both set. The password must be at least 10 characters.

## Alembic migrations

From `backend/`, with `DATABASE_URL` set:

```bash
alembic upgrade head
```

The first revision is `8ea4619fa379` (`initial schema`). Compose runs this before Uvicorn starts.

## Environment variables

Backend values live in `backend/.env`. Copy from `backend/.env.example`. The admin app only has `VITE_API_URL`.

| Variable | Purpose |
| --- | --- |
| `JWT_SECRET` | Admin session signing. Required. 32+ characters. |
| `DATABASE_URL` | PostgreSQL SQLAlchemy URL. |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | First admin, created once if missing. |
| `CORS_ORIGINS` | Admin origin, comma-separated. |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | WhatsApp Business Account id. Required to sync templates. |
| `WHATSAPP_PHONE_NUMBER_ID` | Phone number id used to send. |
| `WHATSAPP_ACCESS_TOKEN` | System-user token. Backend only. |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | You choose this. Meta must send the same value. |
| `WHATSAPP_APP_SECRET` | Meta app secret. Required to accept webhooks. |
| `WHATSAPP_API_VERSION` | Graph version, default `v22.0`. |
| `GEMINI_API_KEY` | Gemini key. Backend only. |
| `GEMINI_MODEL` | Default `gemini-2.5-flash`. |
| `STORAGE_BACKEND` | `local` for now. |
| `STORAGE_PUBLIC_BASE_URL` | Public https origin Meta can use to fetch template header media. |
| `DEFAULT_COUNTRY_CODE` | Used when a number is entered as 10 digits. Default `91`. |
| `CAMPAIGN_WORKER_ENABLED` | Poll scheduled campaigns inside the API process. |

Never put Meta or Gemini secrets in `admin-frontend`.

## Meta WhatsApp credentials

Create these in Meta for Developers and WhatsApp Manager. Paste them only into the backend environment.

1. A Meta app with the WhatsApp product.
2. WhatsApp Business Account id → `WHATSAPP_BUSINESS_ACCOUNT_ID`.
3. Phone number id → `WHATSAPP_PHONE_NUMBER_ID`. The test number is enough in development. A production number needs business verification.
4. A permanent system-user token with `whatsapp_business_messaging` and `whatsapp_business_management` → `WHATSAPP_ACCESS_TOKEN`.
5. App secret from App settings → Basic → `WHATSAPP_APP_SECRET`.
6. A verify token you invent → `WHATSAPP_WEBHOOK_VERIFY_TOKEN`.

While the app is in development, Meta only delivers to phone numbers you add as test recipients.

## Gemini

Set `GEMINI_API_KEY` on the backend. If it is missing, a patient reply is stored and the conversation is handed to staff. The API does not invent a clinical answer.

The knowledge base is seeded with placeholders. Replace the clinic address, phone number, and hours in `knowledge_base_documents` before go-live. The admin app does not edit those documents yet.

## How the webhook works

Meta calls:

- `GET /api/webhooks/whatsapp` with `hub.mode`, `hub.verify_token`, and `hub.challenge`. The API returns the challenge only when the token matches.
- `POST /api/webhooks/whatsapp` with `X-Hub-Signature-256`. The signature is HMAC-SHA256 of the raw body using `WHATSAPP_APP_SECRET`. A missing or bad signature is rejected.

The handler stores the payload in `webhook_events`, then:

- status events (`sent`, `delivered`, `read`, `failed`) update `messages` and `campaign_recipients`
- inbound text, button, and interactive replies open or continue a conversation

Subscribe the WhatsApp app to the `messages` field.

## Expose the local webhook during development

Meta cannot reach `localhost`. Use a tunnel, for example:

```bash
ngrok http 8000
```

Callback URL:

```text
https://<your-tunnel-host>/api/webhooks/whatsapp
```

Use the same verify token as `WHATSAPP_WEBHOOK_VERIFY_TOKEN`. After Meta verifies the GET, send a WhatsApp message to the business number and confirm a row in `webhook_events`.

## Deploy to Railway

Use two services plus Postgres.

**API**

- Root directory: repository root, Dockerfile `backend/Dockerfile`
- Start command is already in the image: migrate, then Uvicorn on `$PORT`
- Add a Postgres plugin and set `DATABASE_URL` to the plugin's `postgresql://...` URL (rewritten to `postgresql+psycopg2://` on startup)
- Set `ENVIRONMENT=production`
- Set a new `JWT_SECRET` of at least 32 random characters. Do not reuse the compose secret.
- Set a new admin password. Do not reuse `local-dev-only-change-me`.
- Set the Meta and Gemini variables, `CORS_ORIGINS` to the admin URL, and `STORAGE_PUBLIC_BASE_URL` to the public API origin if templates have media headers.
- `CAMPAIGN_WORKER_ENABLED=true` runs the scheduler in this process.

Optional worker service, same image, start command:

```bash
python -m app.workers
```

Turn the worker off on the web service if you run that separate process. Postgres advisory locks still prevent a double send.

**Admin**

- Root directory: `admin-frontend`
- Build with `VITE_API_URL` set to the public API origin, for example `https://<api>.up.railway.app`
- Serve the Vite build (`npm run build` then `vite preview` or a static host)

Webhook URL after the API is deployed:

```text
https://<api-service>.up.railway.app/api/webhooks/whatsapp
```

Put that in the Meta app webhook configuration, with the production verify token.

## Send one real template

1. In WhatsApp Manager, create a template and wait until its status is Approved. A body with no variables, or a single `{{1}}` for the patient's first name, matches this release. A media header needs `STORAGE_PUBLIC_BASE_URL` pointing at a URL Meta can fetch.
2. Put the Cloud API credentials in `backend/.env` and restart the API.
3. If the Meta app is still in development, add the patient's number as a test recipient.
4. Sign in to the admin app.
5. Templates → Sync from Meta. Confirm the template is `approved`.
6. Patients → add the person and record where WhatsApp consent was collected (consent is required to add a patient).
7. Campaigns → Create campaign. Name it, pick content or no attachment, pick that template, pick an audience, preview the eligible count, and choose Send now.
8. Open the campaign. `sent` should rise after Meta accepts the message. Delivery and read counts move when the webhook receives status events. A failure reason from Meta is stored on the recipient; the app does not mark a message sent without a WhatsApp message id.

## Roles

`admin` can send campaigns and sync templates. `staff` can manage patients, content, and conversations. Both use the same JWT login.

## Tests

From `backend/`:

```bash
pip install -r requirements-dev.txt
pytest
```
