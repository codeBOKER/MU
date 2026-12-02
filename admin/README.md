# HALA Admin

React + Vite admin panel for [HALA](../), the open-source stack for building custom AI chat agents (WhatsApp first; more channels on the roadmap).

The operator panel: edit agent prompts, manage the FAQ knowledge base (RAG), enable/configure tools, and inspect conversations. A SPA that talks directly to the [core](../core/README.md) REST API. Admins only — end users never access it.

## Stack

React 19 · TypeScript · Vite · TanStack Query · Tailwind CSS · shadcn/ui · react-i18next.

## Pages

| Route | What it does |
|---|---|
| `/` | Dashboard — section overview + "waiting for a human" counter |
| `/assistant-setup` | Two large choices for configuring agents or personas |
| `/agents` | Define agent rules, permissions and per-agent tools — takes effect next turn, no redeploy |
| `/personas` | Define response styles independently from agents |
| `/faq` | FAQ knowledge base: CRUD, WhatsApp conversation extraction with account and output-language selection, editable suggestions with source IDs, re-embed all, and retrieval preview |
| `/knowledge` | Document knowledge base: drag & drop upload (pdf, docx, txt, md, html), live processing states, reprocess, retrieval preview |
| `/conversations` | Contacts → chat timeline (inline images / playable audio via presigned URLs when the core has storage configured) + per-contact memories. Assign an agent and persona independently to each conversation and switch human takeover on or off. |
| `/leads` | Leads the agent captured (name, contact, email/phone, interest, configurable extra fields) |

## Local dev

```bash
cp .env.example .env     # set API URL (default http://localhost:8090)
npm install
npm run dev              # http://localhost:5191 (port via VITE_PORT in .env)
```

### Browse every page without logging in

For local UI work, mint a long-lived dev JWT from `../core/.env` and let the SPA
use it automatically — no login screen, no server change, no rebuild:

```bash
npm run auth:off         # writes VITE_DEV_* into .env.local, Vite reloads
npm run auth:on          # clears those keys, login is required again
```

The command only touches `admin/.env.local` (gitignored); the core keeps its
normal JWT checks. Refresh the browser after toggling. While it is enabled, the
conversations inbox (list, threads, handoff and replies) uses local sample data
instead of the backend — nothing is fetched from `/admin/contacts`.

## i18n

The UI is localized in English, Spanish, and Arabic via `react-i18next` with
JSON locales (`src/locales/{en,es,ar}.json`).

- **HARD RULE: no hardcoded UI strings** — every user-visible literal goes
  through `t()`. A vitest guard enforces key parity between locales.
- Default locale: `VITE_DEFAULT_LOCALE` (.env); the header switcher persists
  the user's choice in `localStorage`.
- The backend stays English-only (see the parent's AGENTS.md i18n posture);
  the frontend translates.

## Design

UI follows [`DESIGN.md`](./DESIGN.md) (Sentry-inspired design sheet). Point your coding agent at it before building UI.

## Architecture

See the [repository README](../README.md) for the service map.

## License

[Apache-2.0](./LICENSE).
