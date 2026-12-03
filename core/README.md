# HALA Core

FastAPI + LangGraph backend — the heart of [HALA](../), the open-source stack for building custom AI chat agents (WhatsApp first; more channels on the roadmap).

Handles the canonical `/ingest` entry point, the agent orchestrator (LangGraph), conversation memory, FAQ-RAG (pgvector), the pluggable **tool registry**, and admin authentication.

## Stack

FastAPI · SQLModel · PostgreSQL + pgvector · Alembic · JWT · LangChain · LangGraph · `uv`.

## Local dev

```bash
cp .env.example .env
cp llm_providers.example.json llm_providers.json  # fill in provider API keys/models
uv sync
make migrate
make dev                 # http://localhost:8090  (/docs) — port via PORT in .env
```

## Managed WhatsApp via WAHA/GOWS

Core manages one WAHA container and any number of independent WhatsApp
sessions. The Docker Engine API is accessed through the Python Docker SDK.
Core pulls the pinned `devlikeapro/waha:gows-2026.10.1` image on first use,
sets GOWS and generated API/webhook secrets, creates the persistent
`chasqui-waha-sessions` Docker volume, and keeps WAHA's API on Core's private
Docker network (or loopback for a native Core process). The WAHA management
API is not published publicly.

Docker Engine must be available to the Core process. In a container
deployment, grant Core access to the Docker socket/API and attach the managed
container to a private network shared with Core and the existing
`whatsapp-waha` adapter. The root Compose setup does this for local use. For a
native Core process, Core automatically configures WAHA to call
`http://host.docker.internal:<PORT>/webhooks/waha`; the managed container gets
the host-gateway mapping it needs. Set `WAHA_WEBHOOK_URL` only when using a
remote Docker host or a custom callback address. On startup, Core repairs old
managed sessions whose webhook still points to the Compose-only `core` name.
Set the existing `INTERNAL_API_KEY` to a strong shared value in Core and the
`whatsapp-waha` adapter; Core uses it to deliver the WAHA API key to that
adapter over the private runtime endpoint. Compose supplies a development key.
Optional deployment settings are `WAHA_DOCKER_IMAGE`,
`WAHA_DOCKER_CONTAINER_NAME`, `WAHA_DOCKER_VOLUME`,
`WAHA_DOCKER_NETWORK`, and `WAHA_START_TIMEOUT_SECONDS`. No WAHA `.env`, API
key, dashboard access, or manual session setup is required.

To connect accounts, open **Admin → Channels → WhatsApp via WAHA**, enter an
optional account name, and select **+ Add WhatsApp Account**. Core starts the
shared WAHA container if needed, creates a stable session for that account,
and displays its QR code. Scan it in WhatsApp under **Linked Devices**. Add
another account the same way; sessions, connection state, and conversation
identities remain independent. Restart, disconnect and delete actions are
available on each account card. Deleting an account logs out and removes its
WAHA session while retaining its existing Chasqui conversation history.

The session mapping and generated runtime keys are stored in Postgres. GOWS
authentication files live in the named Docker volume and survive Core/WAHA
restarts and application upgrades. An Alembic migration adds the managed
channel and runtime tables plus the account dimension on contacts.

Troubleshooting: `DOCKER_UNAVAILABLE` means Core cannot reach the Docker
Engine; check socket/API access and, in Compose, `DOCKER_GID`. An image pull
failure usually means the host cannot reach the configured registry. A
webhook retry or `GATEWAY_UNREACHABLE` error means the WAHA callback or
`whatsapp-waha` adapter address is not reachable from the containers. WAHA
startup timeouts are returned to Admin with the configured image name and
Core log details.

## The agent

`POST /ingest` runs a real LangGraph turn (LangChain v1 `create_agent`):
Conversation-selected agent policy/tool permissions and persona style +
conversation history + long-term memories (pgvector) + the current message — multimodal
(image/audio content blocks) when the configured model supports it.

**LLM provider profiles with failover** are configured in
`llm_providers.json`. LiteLLM routes across the provider profiles and model
arrays in file order. On rate limits or provider errors it tries the next
entry. Multiple profiles may use the same provider with different API keys:

```json
{
  "providers": [
    {
      "name": "gemini-primary",
      "provider": "gemini",
      "api_key_env": "GEMINI_API_KEY",
      "models": ["gemini-2.5-flash"],
      "vision_models": ["gemini-2.5-flash"],
      "voice_models": ["gemini-2.5-flash"],
      "live_models": ["gemini-4-live"]
    },
    {
      "name": "gemini-backup-account",
      "provider": "gemini",
      "api_key_env": "GEMINI_BACKUP_API_KEY",
      "models": ["gemini-2.5-flash"],
      "vision_models": ["gemini-2.5-flash"],
      "voice_models": ["gemini-2.5-flash"],
      "live_models": ["gemini-4-live"]
    },
    {
      "name": "groq-primary",
      "provider": "groq",
      "api_key_env": "GROQ_API_KEY",
      "models": ["llama-3.3-70b-versatile"],
      "voice_models": []
    }
  ]
}
```

Copy `llm_providers.example.json` to `llm_providers.json`; the real config is
gitignored because it may contain credentials. `LLM_CONFIG_FILE` in `.env`
selects another path. Docker Compose mounts this file read-only into Core;
production deployments should mount it at the configured container path too.
Put LiteLLM's provider prefix in `provider`, then list
the provider's model IDs without repeating that prefix. Use `api_key_env` (or
`${ENV_VAR}` in `api_key`) to read each secret from the process environment or
`.env`; avoid putting live keys in JSON. Optional per-profile `api_base` and
`litellm_params` let
you configure custom endpoints and provider-specific request settings.
Same-model retries, cooldown time, allowed failures, and temperature are
configurable under the JSON `defaults` object. The legacy `LLM_PROVIDER` and
`LLM_MODEL` settings are used when the JSON file is absent.

Every entry in `voice_models` must accept native audio input. Voice requests
use that separate list; if it is empty or all voice models fail, the core
tries the configured STT service and then the general model pool. Without STT,
the agent asks the user to send the voice message as text. A configured
general pool never receives audio directly, since its fallbacks may not accept
it. Per-model vision support is resolved in
`app/core/llm_capabilities.py`; unknown general models default to text-only
(override with `LLM_SUPPORTS_VISION`). Legacy single-model settings still use
the existing audio capability detection. Set `STT_PROVIDER` (for example
`groq`) and the separate `STT_API_KEY` to enable transcription.

Image turns use a separate vision model pool. Provider profiles can declare a
`vision_models` list; if none declare one, Core filters the general `models`
pool to models known to accept images. Add custom vision models to
`vision_models` (or set `LLM_SUPPORTS_VISION=true` for an entirely custom
pool) so text-only fallbacks are never selected for an image request.

`live_models` is a separate Gemini Live API pool for realtime calls. It uses
the raw model ID (for example `gemini-4-live`) and each profile's
`api_key_env`. The LiveKit realtime fallback adapter tries accounts in file
order and moves to another account when the active Live API session fails;
failed accounts cool down for 60 seconds. Keep this separate from
`voice_models`, which is used for inbound voice notes through the regular chat
router. The call worker uses the conversation's selected agent, persona,
history, and enabled function tools, and stores call transcripts in the normal
conversation timeline.

### WhatsApp Cloud API live calls

The Cloud API gateway bridges incoming calls through LiveKit Cloud, while the
separate Core voice worker runs Gemini Live. Configure the Meta Business app to
subscribe to its WhatsApp account and the `calls` webhook field, grant the
`whatsapp_business_messaging` permission, and enable Calling for a number in
use with Cloud API. Meta currently lists a daily messaging limit of at least
2,000 unique recipients as a Calling API prerequisite. This feature handles
user-initiated calls; WAHA call events keep their existing reject/event
behavior and do not carry live audio.

Set `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET` in both
`core/.env` and `whatsapp/.env`. Add `GEMINI_API_KEY` and one or more Gemini
account keys in `core/.env`, then add a `live_models` entry for each key in
`core/llm_providers.json`. Every enabled profile must have its referenced key
set; remove any unused sample profile. In the Cloud gateway, set
`WA_PHONE_ID`, `WA_TOKEN`, and (if needed) `WA_CALLING_API_VERSION`. Start the
regular stack and the voice worker with:

```bash
docker compose --profile whatsapp --profile voice up --build -d
```

The worker is a separate service so realtime calls do not contend with the
Core HTTP worker pool. Use the same `LIVEKIT_AGENT_NAME` in Core and the Cloud
gateway if you change its default. Production deployments need a continuously
running LiveKit Agents worker, plus the Cloud API `calls` webhook subscription
and LiveKit Cloud connector configured for the WhatsApp number.

**Embeddings are swappable too** (`app/core/embeddings.py`, via
`init_embeddings()`): `EMBEDDING_PROVIDER` google/openai/ollama. The vector
width is **`EMBEDDING_DIM` (default 768) — provision-time config**: it's
baked into the schema on the first migrate; changing it (or the provider)
later means a column migration + re-embedding. ANN indexes are
**auto-selected from the dim** (`app/core/vector_search.py`): ≤2000 → HNSW
on `vector` · 2001–4000 → HNSW on a `halfvec` cast · >4000 → exact scan +
startup warning. Rationale: parent repo
`docs/design/adr-001-embeddings-provider-dims.md` (and ADR-002 for why
Postgres-only).

## Tool modules (the extension point)

Drop a self-contained package under `app/modules/` exposing a module-level
`module` attribute — it is discovered at startup and its tools reach the
agent **without touching core code**:

```python
# app/modules/my_feature/__init__.py
from langchain.tools import tool

@tool
def my_tool(query: str) -> str:
    """When and how the model should use it (the docstring is the manual)."""
    return "..."

class MyModule:
    name = "my_feature"
    def register_tools(self):
        return [my_tool]

module = MyModule()
```

Tools access the DB session / contact / conversation / config through
`runtime: ToolRuntime[TurnContext]` (`app/services/agent_context.py`).
Disable any tool at runtime per agent via `agents.enabled_tools`
(`{"my_tool": false}`); tool exceptions become error `ToolMessage`s — the
graph never crashes.

Beyond tools, a module can contribute **its own tables**
(`register_models()` — `registry.discover()` runs in `alembic/env.py` and
the test conftest so they reach the metadata), **admin endpoints**
(`register_admin_routes()` — mounted JWT-protected under
`/admin/modules/<name>`) and **typed config knobs** (`config_schema()` →
stored in `agents.tool_config` under the module's `config_key`,
auto-rendered as a settings form in the admin panel). Keep config schemas
**flat** (str/int/float/bool fields only) — that's what the form renderer
understands.

Shipped examples: **`faq`** — the full-contract reference: Q&A knowledge
base with pgvector RAG (embed-on-save, threshold retrieval, honest miss),
admin CRUD + re-embed at `/admin/modules/faq/*`; its WhatsApp extraction flow
reads selected account conversations from HALA's own message tables, runs in
the core process with the configured chat model, and stores editable,
source-linked suggestions with chronological batch checkpoints before accepted
entries are embedded into FAQ-RAG;
**`handoff`** — human
handoff (flips the conversation to human mode + optional webhook/email
notification) and lead capture into a module-owned `leads` table with
operator-configurable required/extra fields; **`memory`** (silent fact
saving with dedup-on-save, plus `update_memory`/`forget_memory`
corrections); **`knowledge`** — Document-RAG: upload pdf/docx/txt/md/html
at `/admin/modules/knowledge/*`, background extract → chunk → embed with
per-document status, and the `search_documents` tool (whole passages
prefixed with their filename; knobs under `tool_config["document_search"]`,
opt-in document index in the prompt). `faq_search` and `search_documents`
coexist by design: their docstrings name each other's territory and every
result — hit or miss — points at the sibling while it is enabled, so a
wrong first pick still ends in a grounded answer.
Full walkthrough: parent repo `docs/design/module-example-commercial-locations.md`.

## Admin panel API

JWT-protected endpoints backing the [admin panel](../admin/README.md)
(everything an operator changes takes effect on the agent's **next turn** — no redeploy):

- `GET/POST/PUT/DELETE /admin/agents` — agent policies, per-tool enable map
  (`enabled_tools`, missing key = enabled) and module settings (`tool_config`).
  Writes are validated against the registry and module schemas.
- `GET/POST/PUT/DELETE /admin/personas` — response styles independent of agents.
- `GET /admin/tools?agent_id=...` — tool registry with the selected agent's
  enable state, `config_key` and JSON Schema (feeds the admin's auto-forms).
- `GET /admin/contacts` (+`/{id}`, `/{id}/messages`, `/{id}/memories`) —
  conversation inspection. Embeddings and media payloads are never
  serialized (messages carry a `has_media` boolean instead). The list grows
  inbox metadata (ADR-004): `mode`, handoff reason, `last_inbound_at`, and persona.
- `PUT /admin/contacts/{id}/agent` and `/admin/contacts/{id}/persona` — assign
  an agent and persona independently. The contacts list includes a `?mode=human`
  filter and attention-first ordering.
- `PUT /admin/contacts/{id}/mode` — take over (`human`) / resume the bot
  (`agent`); `POST /admin/contacts/{id}/messages` — operator reply pushed
  through the channel gateway's `/send` (409 in agent mode; send-then-persist,
  gateway error codes like `WINDOW_EXPIRED` pass through). ADR-004.
- `GET /admin/modules/handoff/leads` — captured leads (module-contributed).
- `GET /admin/media/{message_id}` — short-lived presigned URL (as JSON) for a
  message's stored media; the panel feeds it to `<img>`/`<audio>`.
- `GET /admin/modules/faq/search?q=` — retrieval preview with similarity
  scores (module-contributed, like the rest of `/admin/modules/faq/*`).
- `/admin/modules/faq/extraction/*` — list conversations for a selected WAHA
  account, start and poll an extraction job, inspect source-linked suggestions,
  edit them, then approve into FAQ-RAG or dismiss. Jobs use the core's configured
  chat model; accepted entries use the existing FAQ embedding provider.
- `/admin/waha/channels` — create/list WAHA accounts; channel-specific
  `/{id}`, `/status`, `/qr`, `/restart`, `/disconnect`, `/stop` and DELETE
  routes manage one session per account. `/webhooks/waha` validates WAHA's
  HMAC-SHA512 signature, records direct messages sent from a linked phone as
  outbound history, forwards received messages through the existing adapter,
  and routes failed `message.ack` events through Core's delivery-status endpoint.

## Human handoff & outbound (ADR-004)

`conversations.mode: "agent" | "human"` is checked **first** by `/ingest`:
in human mode the inbound is persisted, **no agent turn runs**, and the
canonical response is an empty `messages` list — silence on every channel,
zero gateway changes. The `human_handoff` tool flips the mode; the admin
flips it back.

Operator replies go out through the **canonical outbound seam**
(`app/services/channel_send.py`): each gateway exposes `POST /send` (the
mirror of `/ingest`, same `INTERNAL_API_KEY`) and the core resolves the URL
per channel from `.env` — `CHANNEL_WHATSAPP_SEND_URL`, one var per channel.
Text and media alike: image/document/audio travel as base64 `data:` URIs
(the mirror of the inbound contract) and are also stored in the bucket so
the admin timeline shows what the operator sent.

Handoffs can notify, both optional and best-effort (`app/services/notify_service.py`):
`NOTIFY_WEBHOOK_URL` (Slack/Zapier/n8n) and/or **SMTP email** via stdlib
`smtplib` — any relay works (Brevo, Mailgun, SES, Gmail app password):
`SMTP_HOST/PORT/USER/PASSWORD/FROM` + `NOTIFY_EMAIL_TO`.

## Inbound coalescing (ADR-008)

People fragment a thought across several quick messages. With
`INBOUND_DEBOUNCE_SECONDS > 0` (**default 1**), `/ingest` persists each inbound
and arms a per-conversation silence window instead of replying inline; after the
burst settles, a Postgres-backed worker (`FOR UPDATE SKIP LOCKED`, multi-replica
safe, no broker) folds the whole batch into **one** turn and dispatches the reply
through the outbound seam above (`app/services/coalesce_worker.py`).

So **`CHANNEL_<CH>_SEND_URL` is required per active channel** when debounce > 0 —
that's where the deferred reply goes (the core warns at startup if it's missing).
Set `INBOUND_DEBOUNCE_SECONDS=0` to keep the **legacy synchronous** reply in the
`/ingest` response (no worker). A per-identity advisory lock serializes turns in
both modes.

## Media storage (ADR-003)

Inbound images/audio arrive as base64 `data:` URIs (canonical contract). With
the core stores each one on local disk by default — key
`media/<contact_id>/<message_id>.<ext>` stored in `messages.media_url` — and
serves it to the admin as a data URI. Native development uses
`core/.data/media`; Docker Compose uses the persistent `coremedia` volume. No
additional storage server is required, and media bytes are not put in
PostgreSQL. Set `STORAGE_BACKEND=s3` to use AWS S3, Cloudflare R2, Spaces, B2
or another S3-compatible service with `STORAGE_BUCKET`, `STORAGE_ACCESS_KEY`,
`STORAGE_SECRET_KEY` and optional `STORAGE_ENDPOINT_URL` / `STORAGE_REGION`.
The optional local RustFS service is available with Compose's
`--profile object-storage`. When storage is explicitly disabled, media is still
processed in-turn but not persisted; upload failures never break the turn.
Conversation history stays text-only; the current image still reaches a
configured vision model. See `app/core/storage.py` and ADR-003.

## Testing

```bash
make test                # = uv run pytest
```

DB-backed tests run against a dedicated **`<postgres_db>_test`** database (e.g. `hala_test`), **auto-created on first run** from the same connection settings as the app — your dev database is never touched. No extra setup: the only requirement is that your Postgres user can `CREATE DATABASE`.

Isolation follows the SQLAlchemy-recommended transactional-rollback pattern: each test runs inside an outer transaction (app `commit()`s become savepoints) that is rolled back at the end, so **nothing is ever written** to the test database and tests can't contaminate each other. See `tests/conftest.py`.

To point tests at another Postgres (e.g. CI), export `POSTGRES_HOST` / `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` — real env vars take priority over `.env`.

### Routing eval (real LLM)

`pytest` never calls the LLM. Whether the agent picks the right retriever — `faq_search` vs `search_documents` (ADR-013) — is measured separately, against your real `LLM_MODEL` and embeddings:

```bash
make eval-routing runs=5                                   # totals out of 25 per side
uv run python scripts/eval_routing.py --model gemini-3.8-flash
```

It seeds its own **`<postgres_db>_eval`** database from `scripts/eval_data/` (5 FAQs + a product manual + a price list, disjoint on purpose) and asks 11 questions, each in a fresh conversation: 5 FAQ-only, 5 docs-only and 1 that neither store answers. For each answerable one it prints **F** (first tool call was the right one), **U** (the right tool was used at some point — the sibling handover) and **G** (the reply contains the seeded fact). Grounding is a regex check, so read the replies behind any miss. LangSmith tracing is off unless you pass `--trace`. Re-run it whenever you touch either tool's docstring or return string, or switch models.

## Architecture

This service speaks only the **canonical message contract** — it never knows about WhatsApp. See the [repository README](../README.md) for the service map.

## License

[Apache-2.0](./LICENSE).
