# AGENTS.md — HALA Admin

The **operator panel** for HALA: edit prompts, manage the FAQ knowledge base, toggle/configure tools, and inspect conversations. Read the [repository README](../README.md) for the service map and this directory's [README](README.md) for admin-panel operation.

## ⚠️ Design

**Read [`DESIGN.md`](./DESIGN.md) (repo root) BEFORE writing any UI.** It is the design sheet (HALA brand palette: primary blue `#6C8EBF`, secondary sage teal `#7FB7B0`, lavender highlight `#B4A7D6`, dark neutral `#2F3E4E`, light neutral `#EEF2F6`; Rubik / Monaco). Match its colors, typography, and component style — colors ONLY via the CSS tokens in `src/index.css`.

## Stack

React 19 · TypeScript · Vite · TanStack Query · Tailwind CSS · shadcn/ui · react-i18next · `npm`.

## Key rules (see ARCHITECTURE)

- It's a **SPA** that talks **directly to the core REST API** (JWT). No BFF, no SSR, no server functions.
- **Admin-only login (§4).** End users never access the admin and never authenticate.
- Scope: agent and persona setup hub (`/assistant-setup`) · agent policies and per-agent tools (`/agents`) · independent response personas (`/personas`) · FAQ/RAG manager (`/faq`) · document knowledge base (`/knowledge`) · conversation inspection + human-handoff inbox (`/conversations`) · captured leads (`/leads`).
- **i18n HARD RULE: no hardcoded UI strings** — everything through `t()` (`react-i18next`, locales in `src/locales/{en,es,ar}.json`). Adding a string = adding the key to every locale (a vitest guard fails on key drift). Default locale via `VITE_DEFAULT_LOCALE`; the Settings selector persists to `localStorage`.
- **Module settings render themselves**: `/agents` builds each agent's tool forms from module `config_schema()` JSON Schema via `src/components/tools/SchemaForm.tsx` (flat schemas: str/int/float/bool). A new core module needs ZERO admin changes.
- Data layer: TanStack Query hooks in `src/hooks/` (`useAgents`, `usePersonas`, `useFaq`, `useKnowledge`, `useContacts`, `useMediaUrl`, `useLeads`); axios client with JWT refresh in `src/lib/api-client.ts`.
- **Document knowledge base (`/knowledge`, core `knowledge` module):** multipart upload (`FormData` — the axios client defaults to JSON, so the hook declares `multipart/form-data` and the browser sets the boundary), sequential multi-file drop, client-only `uploading` rows, then the core's `pending → processing → ready | error`. **Conditional polling**: `useDocuments` refetches (~2.5s) ONLY while a document is in flight or an upload is pending — never eternally. The core's English API errors are mapped to i18n keys by HTTP status (`src/lib/knowledge.ts`, which also mirrors the extension/10 MB rules so obvious rejections never leave the browser). Reprocess shows only for `error` docs with `can_reprocess`.
- **Media in the timeline (ADR-003):** `<img>`/`<audio>` can't send the JWT header, so `MessageMedia` fetches `GET /admin/media/{id}` (presigned URL as JSON, short-lived — keep `staleTime` below the expiry) and feeds the URL to the tag. Fallback when `has_media` is false or the fetch fails: the type badge.
- **Handoff inbox (ADR-004):** conversations carry `mode` (`agent`/`human`); the open thread **polls** (`refetchInterval` ~5s in `useContacts` — no websockets, omakase). "Take over"/"Resume bot" → `PUT .../mode`; the human-mode composer → `POST .../messages` (gateway error `detail.code`, e.g. `WINDOW_EXPIRED`, gets a specific i18n message). The **WhatsApp 24h window** is computed client-side from `last_inbound_at` (countdown, disabled composer when closed) — advisory only, Meta is the authority.

## Dev

Requires **Node ≥ 20.19** (Vite 8 / Vitest 4 / ESLint 10). An `.nvmrc` pins Node 22 LTS.

```bash
nvm use                       # picks Node 22 from .nvmrc
npm install && npm run dev    # http://localhost:5191
npm run build && npm run lint && npm test
```

## Planning

PRPs and the sprint plan live in the **parent repo** (`../PRPs`, `../docs`).

## Don't

- Add SSR / server functions (keep it a Vite SPA).
- Add end-user authentication.
- Write UI that ignores `DESIGN.md`.
