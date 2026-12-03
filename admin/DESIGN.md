# DESIGN.md — HALA Admin design sheet

> **Read this before writing any UI.** Every color goes through the CSS
> tokens in `src/index.css`; never hardcode a hex in a component.
> Brand assets + rationale: parent repo `docs/assets/brand/`.

## Identity

The HALA mark depicts an Inca relay messenger running with a
letter, hair streaming into a chat bubble. The UI follows the same
posture: **slate neutrals, blue as the primary, sage teal as the secondary,
and lavender as a small-detail highlight**. Calm chrome, clear signal.

## Brand palette (canonical)

| Name | Hex | Role |
|---|---|---|
| Primary | `#6C8EBF` | Primary actions, brand, key interactive states |
| Secondary | `#7FB7B0` | Secondary surfaces and paired actions |
| Highlight | `#B4A7D6` | Icons and small success/detail highlights |
| Dark neutral | `#2F3E4E` | Text and dark backgrounds |
| Light neutral | `#EEF2F6` | Page background and breathing room |

## UI tokens (derived — see `src/index.css` for the full set)

**Light mode**: light-neutral canvas `#EEF2F6`, white cards, dark-neutral ink
`#2F3E4E`, muted slate text, blue primary surfaces, sage-teal secondary
surfaces, and lavender highlights for small icons and detail states.

**Dark mode**: dark-neutral canvas `#2F3E4E`, slightly lighter slate cards,
light-neutral text, blue primary surfaces, sage-teal secondary surfaces, and lavender focus
details.

**Sidebar (both modes)**: dark-neutral chrome with blue or sage-teal active states.

### Hard rules

- **Primary blue `#6C8EBF`** is the default interactive/action color.
- **Secondary sage teal `#7FB7B0`** supports secondary surfaces and actions.
- **Lavender `#B4A7D6`** is for small icons, detail highlights, and focus.
- **Dark neutral `#2F3E4E`** provides text and dark surfaces.
- **Light neutral `#EEF2F6`** provides the primary background and breathing room.
- **Chat bubbles are conventions, not brand**: the conversation timeline
  keeps messaging-app visual language (outgoing vs incoming neutrals) so
  operators feel at home.
- Status colors (`--success/--warning/--info`) are semantic oklch values —
  leave them alone.

## Typography

| Use | Font |
|---|---|
| UI copy, headings | **Rubik** (Google Fonts, loaded in `index.html`) |
| Code, IDs, payloads | **Monaco** / ui-monospace |
| Brand compositions (wordmark lockups, marketing) | **Space Grotesk** (OFL) — never redraw the wordmark by hand |

Scale: Tailwind defaults; headings `font-semibold`, body `text-sm`/`text-base`.

## Components

- shadcn/ui primitives, themed exclusively through the tokens — a restyle
  is a token swap, never a component edit (proven: the Sentry-violet →
  HALA palette migration was one `index.css` diff).
- Radius: `--radius: 0.625rem` (cards `rounded-lg`, pills `rounded-full`).
- Depth: borders over shadows on dark; subtle shadows allowed on light
  (`shadow-xl` for floating panels like the emoji picker).
- Buttons: default = `primary` (blue); destructive
  variant for irreversible actions; ghost for toolbars.
- Focus: lavender ring (`--ring`) — keyboard navigation must always be
  visible.

## Assets in this repo

| File | Use |
|---|---|
| `public/hala-logo.svg` | Geometric burst mark used as the browser icon; in-app marks use the theme primary color |

## Don't

- Hardcode hex values in components (tokens only).
- Use sage teal and lavender for small details or filled icon treatments; avoid them for long body text on light surfaces.
- Add a second accent color, gradients, or glassmorphism.
- Restyle shadcn components inline — extend via tokens or a variant.
