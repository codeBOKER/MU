# PRP — WhatsApp live voice calls

## Goal

Answer incoming WhatsApp Business Cloud API calls with a low-latency Gemini 4
Live agent that speaks English, Arabic, or Spanish. Reuse the caller's existing
conversation, selected agent, persona, and enabled agent tools. Rotate through
configured Gemini Live API accounts when a model session fails, including rate
limits during an active call.

## Scope

- Cloud API calls only in this iteration. The current WAHA/GOWS gateway remains
  unchanged: WAHA exposes call notifications and rejection but no call audio
  stream to bridge to Gemini Live.
- Use the LiveKit Cloud WhatsApp connector for Meta call signaling and media;
  run the LiveKit agent worker alongside Core.
- Keep `live_models` separate from the existing voice-note `voice_models` pool.
- Persist final user and assistant transcripts in the existing WhatsApp thread.

## Requirements

- Use `gemini-4-live` over the Google plugin and per-account `api_key_env`
  credentials from `llm_providers.json`.
- Preserve caller-selected agent and persona. Only tools enabled for that agent
  are declared and executable during the call.
- Prompt for the caller's language and answer naturally in English, Arabic, or
  Spanish; rely on Gemini Live's native speech input/output and VAD.
- Ignore duplicate/replayed connect webhooks idempotently and close LiveKit call
  sessions when Meta sends a terminate event.
- Keep webhook handling short and avoid blocking it on a full call duration.

## External setup

- WhatsApp number must use Cloud API calling, have calling enabled, and the Meta
  app must subscribe to its WhatsApp account and `calls` webhooks with
  `whatsapp_business_messaging` permission. Meta's current prerequisites also
  list a daily limit of at least 2,000 unique recipients.
- LiveKit WhatsApp connector requires a LiveKit Cloud project.
- Configure Meta's API token/phone ID and LiveKit URL/API key/secret through
  environment variables. Gemini account keys stay in env variables referenced
  by provider profiles.

## Out of scope

- WhatsApp calls through WAHA/GOWS until it exposes accepted call media.
- Business-initiated calls, recording, video, and transcript export.
- Replacing the existing messaging or voice-note pipelines.

## Acceptance

- A Cloud API inbound call is accepted into LiveKit and answered by Gemini Live.
- One call uses the assigned agent's instructions/persona and only enabled tools.
- Tool calls execute the existing registered tool implementation with the same
  contact/conversation context as chat turns.
- English, Arabic, and Spanish are supported without a separate STT/TTS roundtrip.
- A Gemini Live API failure or rate limit moves the current call to the next
  configured account while preserving its conversation context.
- Final transcripts appear as text messages in the existing conversation.
- WAHA call behavior remains unchanged and is documented as unsupported for
  live audio.
