# HALA WhatsApp Gateway

PyWa-based WhatsApp channel adapter for [HALA](../), the open-source stack for building custom AI chat agents (WhatsApp first; more channels on the roadmap).

A thin, **stateless** bridge: it receives WhatsApp webhooks, normalizes them to HALA's canonical message contract, forwards them to the [core](../core/README.md)'s `/ingest`, and renders replies back to WhatsApp. No database, no business logic.

It also implements the **canonical outbound contract** (`POST /send`, ADR-004) — the mirror of `/ingest`, authenticated with the same `INTERNAL_API_KEY` — so operators can reply from the admin panel (human-handoff inbox). Sends are addressed by `wa_id` (Meta has no BSUID send endpoint yet); a send outside WhatsApp's 24h customer-service window maps to a clear `WINDOW_EXPIRED` error.

Incoming Cloud API calls are accepted through LiveKit Cloud's WhatsApp Calling
connector and handled by the Core Gemini Live worker. Enable Calling for the
business phone number in use with Cloud API, subscribe the Meta app to the
WhatsApp account and `calls` webhook field, and grant
`whatsapp_business_messaging`. Meta currently lists a 2,000 unique-recipient
daily messaging limit as a Calling API prerequisite. This gateway handles
user-initiated calls. Set `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and
`LIVEKIT_API_SECRET` in both `.env` files, then start Compose with the
`whatsapp` and `voice` profiles. See the [Core calling setup](../core/README.md#whatsapp-cloud-api-live-calls).
WAHA remains unchanged and does not provide live call audio.

## Stack

Python · PyWa 4.x (beta, BSUID-first) · FastAPI · httpx · Sentry · `uv`.

## Local dev

```bash
cp .env.example .env     # WhatsApp Business credentials + CORE_URL
uv sync
make dev
```

> Uses **PyWa 4.x** (`uv add "pywa --prerelease=allow"`) for WhatsApp's BSUID identity migration. See the [core README](../core/README.md) for service details.

## License

[Apache-2.0](./LICENSE).
