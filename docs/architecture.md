# Architecture

WhatsApp patient engagement for Dr. Jyotsna Jagtap's ENT Hospital & Rhinoplasty Center.

Patients do not start the product. The clinic records an explicit WhatsApp opt-in, staff send an approved template to that audience, and replies come back through Meta's webhook. The assistant answers general questions from the clinic knowledge base and hands medical decisions to a person.

## Request path

```text
Clinic desk (React)  --JWT-->  FastAPI
                                 |
                                 |  opted-in patients only
                                 v
                          Campaign service
                                 |
                                 v
                     MetaWhatsAppService
                                 |
                                 v
                    graph.facebook.com / WhatsApp Cloud API
                                 |
patient phone <------------------+
                                 |
                          Meta webhook
                                 v
                     WhatsAppWebhookService
                                 |
                    +------------+-------------+
                    v                          v
            Message status              Conversation service
            sent/delivered/read/failed          |
                                                v
                                         GeminiAIService
                                                |
                                                v
                                      MetaWhatsAppService reply
```

The React app never receives the Meta token, the app secret, or the Gemini key. It only calls this API.

## Services

| Piece | Responsibility |
| --- | --- |
| `MetaWhatsAppService` | Cloud API calls: template send, session text reply, template list. Retries only when Meta returns a retryable HTTP error and no message id. A timeout is not retried, so a patient is not sent a duplicate. |
| `WhatsAppWebhookService` | Verify `X-Hub-Signature-256`, store the raw payload, update delivery status, pass inbound messages to conversations. |
| Campaign service | Build the audience from active WhatsApp opt-ins, send the approved template, store the Meta message id. |
| Campaign worker | Polls scheduled campaigns and campaigns left in `sending`. PostgreSQL advisory locks keep two Railway processes from sending the same campaign. |
| `GeminiAIService` | Answers from `KnowledgeBaseDocument` rows. Personal diagnosis, medication, and treatment requests become a human handoff. |
| `MediaStorage` | Saves JPG, PNG, and MP4 outside PostgreSQL. `local` is the current adapter. Another backend name fails clearly until an object-storage adapter is added. |

## Consent

`patients.phone_number` is contact data. Marketing eligibility is a separate `patient_opt_ins` row: `opted_in`, `consent_source`, `consent_timestamp`, and `opted_out_at`.

A campaign recipient query requires all of the following:

- patient status `active`
- channel `whatsapp`
- `opted_in` is true
- `opted_out_at` is null
- for a named audience, membership in that communication preference

Audiences are `all_opted_in`, `rhinoplasty_interested`, `general_ent`, and `clinic_updates`. They are interests, not diagnoses.

An inbound WhatsApp message creates a patient if needed and opens a service conversation. It does not opt them into marketing. The words START and STOP are the explicit keyword opt-in and opt-out.

## Templates and the 24-hour window

Outbound campaigns use a template whose local status is `approved`. Free-form staff replies are allowed only while `conversations.last_inbound_at` is inside Meta's 24-hour customer-care window. Outside that window the API refuses the reply and staff use a template.

Replies are attributed to the patient's latest campaign message inside `CAMPAIGN_REPLY_WINDOW_HOURS` (default 7 days).

## Status lifecycle

`pending` → `sent` → `delivered` → `read`, or `failed`.

Webhook updates never move a message backward. A `read` event also fills `delivered_at` when Meta skipped a separate delivered event. `CampaignRecipient` is updated from the same WhatsApp message id.

## Data

PostgreSQL via SQLAlchemy. Media bytes live on disk (or, later, object storage) and the database stores `contents.storage_key`. Alembic migration `8ea4619fa379` creates the schema.

## Processes on Railway

One backend service can run the API and the in-process worker (`CAMPAIGN_WORKER_ENABLED=true`). A second copy of the image can run `python -m app.workers` if the queue should be separate. Both paths take a Postgres advisory lock per campaign before sending.

Set `ENVIRONMENT=production` only with a long random `JWT_SECRET`, `WHATSAPP_APP_SECRET`, and `WHATSAPP_WEBHOOK_VERIFY_TOKEN`. The app refuses the local placeholder secret and the docker-compose admin password in that mode.
