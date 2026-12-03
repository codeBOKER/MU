# HALA

An AI chat agent built on the HALA stack.

| Path | Service | Run |
|------|---------|-----|
| `core/` | FastAPI + LangGraph + Postgres/pgvector — the agent | `make dev` (:8090) |
| `core/app/services/voice_agent.py` | LiveKit worker for WhatsApp Cloud API calls | `docker compose --profile voice up` |
| `whatsapp/` | WhatsApp Cloud API channel gateway (PyWa) | `make dev` (:8000) |
| `whatsapp-waha/` | Self-hosted WhatsApp channel gateway (WAHA/GOWS) | `make dev` (:8003) |
| `admin/` | Operator panel (React + Vite) | `npm run dev` (:5191) |

Configuration lives in each service's `.env`; Core's provider profiles live in
`core/llm_providers.json`. Before the first Compose run, copy
`core/llm_providers.example.json` to that filename and add provider credentials.
Core uses LiteLLM to retry and fail over across provider models.
`docker compose up --build -d` starts Postgres, Core, Admin and the existing
WhatsApp message adapter. When an admin adds a WAHA account, Core uses Docker
Engine to pull and start one private, pinned GOWS container automatically.
The user scans the QR code in Admin; no WAHA dashboard or WAHA configuration
is needed. Other channel gateways remain available with `--profile gateway`.

Incoming WhatsApp Cloud API calls use Gemini Live through a separate LiveKit
worker. Configure the Meta `calls` webhook subscription, LiveKit Cloud, and
Gemini Live account keys, then start with
`docker compose --profile whatsapp --profile voice up --build -d`. WAHA keeps
its current call-event behavior and does not stream call audio.

Docker Engine must be running and available to Core. The local Compose setup
mounts the Docker socket into Core; if the host's Docker socket group is not
GID 999, set `DOCKER_GID` to its group ID before starting Compose. WAHA
authentication files persist in the `chasqui-waha-sessions` Docker volume.
Do not remove that volume when upgrading the project.

Docs: [core](core/README.md) · [admin](admin/README.md) · [WhatsApp Cloud](whatsapp/README.md) · [WAHA adapter](whatsapp-waha/README.md)
