# HALA WAHA WhatsApp Gateway

Self-hosted WhatsApp channel adapter for [HALA](../), powered by [WAHA](https://waha.devlike.pro/) with its **GOWS** engine (WhatsApp Web over WebSocket — no Chromium).

This is an alternative to the official WhatsApp Cloud API gateway in `../whatsapp` (PyWa). It is useful when you want to link a personal/business WhatsApp number through WAHA instead of Meta's Business API. It is a thin bridge: WAHA webhooks → canonical HALA contract → core `/ingest`; core replies/operator messages → WAHA send APIs. No database or business logic.

## What it supports

Inbound, normalized to HALA's canonical contract and forwarded to the core:

- text
- image / video (caption becomes `message.text`)
- audio (voice notes and audio files)
- documents
- direct chats only (`@c.us` / `@lid`); groups, channels and broadcasts are ignored

Media is downloaded from WAHA (API-key protected) and inlined as `data:<mime>;base64,…` in `media_url`, because the channel-agnostic core can never fetch a WAHA-private URL.

Outbound (`POST /send`, ADR-004), the subset the canonical contract and WAHA both support:

- `text` → `POST /api/sendText`
- `image` → `POST /api/sendImage`
- `document` → `POST /api/sendFile`
- `audio` → `POST /api/sendVoice` (`WAHA_VOICE_CONVERT=true` lets WAHA normalize browser audio)

`video` is intentionally **not** an outbound type yet — the admin/API canonical contract does not expose it. Unknown types return `UNSUPPORTED_TYPE` instead of silently doing something else.

## Identity

WAHA direct chats use different identifier families: `123@c.us`, opaque `456@lid`, and sometimes `@s.whatsapp.net`. They are **not interchangeable**. This gateway stores the original WAHA chat id as the canonical `contact.external_id`, keeps it in `contact.metadata.waha_chat_id`, and only fills `wa_id` when the original id is genuinely phone-addressed (`@c.us` / `@s.whatsapp.net`). `@lid` contacts therefore have `wa_id = null`. Outbound addressing prefers `external_id`, so replies go back to the same chat WAHA delivered.

## Core-managed WAHA runtime

The root Compose setup starts this existing message adapter alongside Core and
Admin. Core creates and manages WAHA itself when an admin adds an account:
it pulls the pinned GOWS image, generates the private API and webhook keys,
configures each session webhook, and stores authentication files in the
`chasqui-waha-sessions` Docker volume. The WAHA API and dashboard are not
published to the host.

```bash
docker compose up --build -d
```

Core verifies WAHA's signed callbacks, then forwards message events here over
the private service network. This adapter still normalizes WAHA events,
downloads media, deduplicates retries and sends canonical messages to `/ingest`.
It fetches the active WAHA API address/key from Core over the internal API for
managed sessions, so those values are never copied into this service's `.env`
or sent to the browser. Failed GOWS `message.ack` events use Core's existing
delivery-status endpoint so the conversation view can show failed sends.

Open Admin → Channels → WhatsApp via WAHA and choose **+ Add WhatsApp Account**.
Core creates a separate persistent WAHA session for each account. Scan the QR
code in WhatsApp under Linked Devices. The account's stable channel ID is
attached to inbound and outbound conversations so the same chat ID on two
accounts stays independent.

The root Compose setup requires Docker Engine access for Core. It mounts the
Docker socket into Core and starts this adapter automatically. For deployments
outside Compose, run this gateway as the existing channel service and set its
`CORE_URL` and shared `INTERNAL_API_KEY`; Core's `WAHA_WEBHOOK_URL` must resolve
from the WAHA container. No WAHA-specific environment file or dashboard
configuration is needed for managed sessions.

## Run the gateway alone for an existing WAHA deployment

```bash
cp .env.example .env   # WAHA URL/key, CORE_URL, HMAC key
uv sync
make dev               # :8003
make test
```

For legacy/manual sessions, point WAHA's webhook at
`http://<gateway>:8003/webhook` with events `message,session.status`. Managed
sessions instead post to Core's signed `/webhooks/waha` endpoint and are
forwarded internally here.

Core wiring (one env var, no core code changes):

```bash
# core/.env
CHANNEL_WHATSAPP_WAHA_SEND_URL=http://whatsapp-waha:8003/send
INTERNAL_API_KEY=the-same-shared-secret-as-the-gateway
```

## Security

- Every managed-session WAHA API call uses the generated `X-Api-Key` obtained
  from Core over the internal API. Legacy sessions use `WAHA_API_KEY`.
- WAHA webhooks are verified with `X-Webhook-Hmac` (SHA-512 over the raw body) when `WAHA_WEBHOOK_HMAC_KEY` is set. Empty key = open webhook, for local development only.
- `/send` uses the core's `INTERNAL_API_KEY` (same shared secret as `/ingest`).
- WAHA webhook retries are deduplicated by event/message id in a small SQLite store (`WAHA_DEDUP_DB_PATH`). The claim is written before processing and released on failure, so retries can reprocess a genuinely failed delivery but not a successful one. SQLite (rather than an in-process cache) is required because gunicorn runs multiple workers.

## Session status diagnostics

The gateway subscribes to `session.status` and logs WAHA's GOWS failure reasons (`LoggedOut`, `TemporaryBan`, `ClientOutdated`, `StreamReplaced`, `ConnectFailure`, `CATRefreshError`) including `payload.data.reason`. These are operational logs, not agent messages.

## Limits / non-goals

- No groups, channels, broadcasts, reactions, polls or presence.
- No 24h customer-service-window logic — that is specific to the Meta Cloud API gateway.
- One WAHA session per gateway instance.
- The adapter is stateless apart from the webhook-dedup SQLite file.

## License

[Apache-2.0](./LICENSE).
