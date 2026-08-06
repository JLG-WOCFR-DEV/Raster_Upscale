---
name: base-ui-stylex
description: >
  Scaffold and implement Upscale Lab's future desktop shell with Base UI primitives
  and StyleX styling (light/dark, no decorative AI excess). Use when building Tauri/React
  UI, Base UI components, StyleX tokens/themes, or when the user runs /base-ui-stylex.
  Do not use this skill to start a GUI before Upscale Lab hardware rankings exist —
  defer to raster-upscale-protocol first.
---

# Base UI + StyleX (Upscale Lab product shell)

## Gate

Before any non-trivial UI work, check with `raster-upscale-protocol`:

- Evidence for ≥2 engines + baseline exists, **or**
- The task is pure scaffolding/docs with no product claims.

If the user asks for a full GUI early, explain the protocol gate and offer a minimal prototype branch only if they override explicitly.

## Stack defaults (this project)

| Layer | Choice | Notes |
|-------|--------|--------|
| Shell | Tauri 2 + React + Vite | Local-first, no cloud upscaler |
| Primitives | **Base UI** | Headless, accessible |
| Styling | **StyleX** | Tokens, light/dark, no CSS-in-JS runtime tax |
| Domain async | Effect-TS (when wiring IPC) | Not for presentational components |
| Viewer FX | Shader / WebGL later | Wipe, loupe, difference — not chrome |
| Alternatives | Dialkit **or** Base UI — never both | Pick one design system |

## Design constraints

- Light/dark via tokens; **no** decorative gradients, glassmorphism for its own sake, or “AI product” purple glows.
- Prefer dense, tool-like layouts (queue, inspector, before/after) over marketing hero pages.
- Keyboard-first: queue navigation, run focus, dialog escape.
- Honour `prefers-reduced-motion`.
- Reports and evaluation already exist as static HTML — desktop shell should **orchestrate** the lab, not reimplement metrics.

## First screens (when unblocked)

1. **Doctor / environment** — mirror `raster-upscale doctor`
2. **Model manager** — list, fetch with licence gate, verify hash
3. **Run / benchmark queue** — single image + batch corpus subset
4. **Before/after viewer** — pixel-aligned; shaders optional phase 2
5. **Evidence export** — call bundle create/verify

## Implementation patterns

### Base UI

- Compose primitives (`Dialog`, `Menu`, `Tabs`, `Combobox`, `Checkbox`) — do not restyle by forking internals.
- Keep focus management and aria labels from Base UI; only theme through StyleX classNames.
- Portals: ensure pointer/keyboard regressions are tested (nested dialogs, menus over canvas).

### StyleX

- Define semantic tokens: `color.bg`, `color.panel`, `color.text`, `color.muted`, `color.line`, `color.accent`, `space.*`, `radius.*`, `font.*`.
- Map light/dark with StyleX themes / media — match the sober evaluation viewer palette (warm neutrals + restrained accent) rather than neon.
- No inline style objects for layout systems that StyleX can express.

### Effect-TS boundary

- UI components stay pure React.
- IPC, filesystem, model session lifecycle, and error aggregation live in Effect services.
- Surface failures as typed domain errors (LicenceRejected, WorkerTimeout, BundleInvalid), not raw strings in JSX.

## Anti-patterns

- Mixing Dialkit + Base UI in the same tree
- Calling neural inference from the renderer without a worker boundary
- Shipping “compare to Topaz” marketing copy in the UI
- Storing answer keys next to evaluator assets

## Related skills

- `raster-upscale-protocol` — when and why not to build UI yet
- `ui-craft` / `mies` / `impeccable` — visual quality passes
- `fixing-accessibility` — dialogs, forms, focus
- `fixing-motion-performance` — viewer animations
