# Raster Upscale token spine

## Intent

- Product surface: direct local upscale workspace with a secondary dense evidence viewer, not a marketing page.
- Theme: graphite neutrals with a warm copper accent; both light and dark are intentional.
- Type: macOS system sans for interface text and system monospace for paths, hashes and numeric evidence.
- Motion: immediate drag-hover, progress and focus feedback only, 80–150 ms; reduced motion removes non-essential transforms and progress transitions, while the essential activity wheel keeps a slower linear rotation.

## Primitive tokens

### Colour

- Warm neutral hue: OKLCH 70° with chroma between 0.006 and 0.018.
- Copper accent hue: OKLCH 48° with restrained chroma between 0.08 and 0.13.
- Status hues: green 145°, amber 78°, red 25°. Status always includes a text label or icon.

### Spacing

- `4, 8, 12, 16, 24, 32, 48` px.
- Shell content: 20–24 px; table rows: 44 px minimum.

### Type

- Body: `-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif`.
- Data: `ui-monospace, "SFMono-Regular", Menlo, monospace`.
- Sizes: 12, 13, 15, 18, 24, 32 px.

### Shape, depth and motion

- Inputs/buttons 6 px, panels 10 px, overlays 14 px.
- Raised light surfaces use two-layer neutral shadows; dark surfaces use a subtle light edge.
- Durations: 80 ms instant, 150 ms fast, 250 ms overlay.

## Semantic tokens

- Surfaces: canvas, sidebar, raised, sunken and overlay.
- Text: primary, secondary, tertiary and inverse.
- Lines: subtle, default, strong and focus.
- Accent: fill, hover, active, soft background and text.
- Status: succeeded, failed, running, interrupted and unknown.

Dark mode remaps semantic values only. It uses warm near-black rather than pure black, lowers accent chroma and replaces large shadows with edge contrast.

## Component tokens

Created only where multiple states justify them: four-destination Simple navigation, seven-destination Lab navigation, Simple/Lab depth switch, first-run guide, image drop target, content-profile selector, canonical recipe import/export disclosure, scale selector, resource preflight, runtime diagnostic disclosure, advanced engine disclosure, destination picker, sticky run action, durable-comparison restore notice, evidence row, status marker, verified-history reopen/prepare actions, bounded batch intake, batch-result comparison overlay, multi-variant synchronized comparison overlay with raw Lab axes, named inspection zones, bounded-preview loading/error/notice states, comparison difference/export controls and before/after preview.
The ROI audition overlay adds one direct-manipulation source canvas, a 2–3 treatment selector,
bounded progress/cancellation and paired Fit/1:1 results. The selected source region uses the same
copper accent and focus token; surrounding pixels are dimmed, not blurred. Dragging tracks the
pointer without easing, while results reuse direct drag and Space-drag at 1:1.
The runtime disclosure also owns the support-safe diagnostic export states: exact include/exclude copy, 200 ms delayed activity, fail-closed error with retry, cancellation and durable local success receipt.
It also names the bounded Python controller as active or automatically recovered, using text plus the existing success/warning status colours; process identifiers, environment and paths never enter the surface.
The empty Upscale surface owns the native last-result discovery states: silence below 200 ms, bounded verification activity, precise retryable failure, hash-verified reopen and pointer-only forget.
The queue intake owns a 200-image ceiling, four concurrent local inspections, deterministic ordering and deduplication, delayed progress, partial-success preservation, exact per-file rejection and targeted retry or dismissal.
Upscale and Queue settings share the outer page scroll; only the bounded image list may keep its own scroll. The primary action stays at the top of the settings surface below the application toolbar.
Single-image sizing keeps direct 2×/4× choices and discloses custom geometry on demand. Its
labelled 44 px fields use 6 px corners and semantic borders; French decimal input, contextual
errors, cancellation and the exact verified pixel target share the existing controls and tokens.
The sticky primary action stays below the 58 px toolbar at narrow widths as well as desktop.
Delivery naming and local presets share one disclosure below the destination. The automatic
path stays unchanged; applying a preset prepares an explicit verification, never an engine change
or a render. Inputs reuse 44 px height, 6 px corners and semantic focus; naming/preset fields
use 16 px text. The reset inherits only the input font family so it cannot override authored sizes.
Preset storage failures stay inline with reload; deletion is reversible and never deletes an image.

## Accent budget

The copper accent appears in at most five roles in the initial viewport: active navigation marker, active drop target or selected scale, primary run action, focus ring and one key result. Status colours do not compete with it and are limited to recorded state.
