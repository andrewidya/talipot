# Design Tokens — Talipot RAG

Status: Draft
Last updated: 2026-12-29
Related: `docs/design-system.md`, `docs/product.md`, `docs/security.md`

## 1. Scope

This document is the normative token specification for the Talipot RAG admin
console. It defines primitive values, semantic roles, domain roles, layout
dimensions, Tailwind v4 mappings, and contrast expectations. It is a
customization layer over shadcn; component primitives come from the shadcn
registry.

Implementation target:

- `frontend/src/styles/tokens.css` — primitive and semantic values.
- `frontend/src/styles/theme.css` — Tailwind `@theme inline` mapping, dark
  overrides, and base layer.
- `frontend/src/index.css` — import order and font imports only.

This document does not implement the frontend. It is the contract for that work.

## 2. Token Layers

### 2.1 Primitive

Raw, context-free values: color ramps, font families, type steps, radii, shadows,
motion durations. Primitives are never used directly in product components.

### 2.2 Semantic

Role-based tokens: background, foreground, primary, muted, border, status,
sidebar, chart. Components consume these.

### 2.3 Domain and component

Domain roles add product meaning: ingestion status, score quality, citation
surface, code surface, table header, row states. Component tokens cover layout
dimensions such as control heights, sidebar width, dialog width, and row height.

Dependency direction is one-way:

`primitive -> semantic/domain -> component`

A component must not introduce a new raw color.

## 3. Naming Rules

- Use kebab-case: `--status-processing-background`.
- Primitive colors: `--rb-{family}-{step}`, e.g. `--rb-teal-600`. The `--rb-`
  prefix keeps the project palette out of Tailwind's `--color-*` namespace.
- Do not define the project palette as `--color-teal-*` or
  `--color-neutral-*`. Those are Tailwind theme variables and overriding them
  changes every shadcn/Tailwind utility that uses the default palette.
- Semantic colors keep the shadcn-compatible names: `--background`,
  `--foreground`, `--primary`, `--muted`, `--border`, `--ring`, `--sidebar-*`,
  `--chart-*`, `--radius`.
- Domain tokens use the full property name: `--status-ready-foreground`,
  `--citation-background`, `--table-header-background`.
- State tokens use `hover`, `active`, `disabled`, `selected`, or `focus`.
- Do not abbreviate `foreground` to `fg` in new tokens. Existing shadcn names are
  the exception.
- Do not create one-off component colors. Add a semantic or domain token instead.
- Raw values live only in `tokens.css`. Components use `var()` or mapped Tailwind
  utilities.

## 4. Color Primitives

All values are OKLCH. Hex is a reference approximation for design review only; do
not use hex in components.

### 4.1 Teal

| Token | OKLCH | Hex ref |
|---|---|---|
| `--rb-teal-50` | `oklch(0.980 0.010 190)` | `#f1fbfa` |
| `--rb-teal-100` | `oklch(0.955 0.018 190)` | `#e3f4f3` |
| `--rb-teal-200` | `oklch(0.900 0.035 190)` | `#c5e6e3` |
| `--rb-teal-300` | `oklch(0.800 0.060 190)` | `#91cbc6` |
| `--rb-teal-400` | `oklch(0.720 0.100 190)` | `#4ab9b2` |
| `--rb-teal-500` | `oklch(0.620 0.110 190)` | `#009b95` |
| `--rb-teal-600` | `oklch(0.520 0.100 190)` | `#007b76` |
| `--rb-teal-700` | `oklch(0.440 0.090 190)` | `#00625d` |
| `--rb-teal-800` | `oklch(0.360 0.070 190)` | `#004845` |
| `--rb-teal-850` | `oklch(0.275 0.028 190)` | `#162c2b` |
| `--rb-teal-900` | `oklch(0.300 0.050 190)` | `#033633` |
| `--rb-teal-950` | `oklch(0.220 0.030 190)` | `#071f1e` |

### 4.2 Neutral

The neutral ramp is cool and very slightly teal-tinted.

| Token | OKLCH | Hex ref |
|---|---|---|
| `--rb-neutral-0` | `oklch(1 0 0)` | `#ffffff` |
| `--rb-neutral-50` | `oklch(0.991 0.004 190)` | `#f9fdfd` |
| `--rb-neutral-100` | `oklch(0.966 0.006 190)` | `#eff5f5` |
| `--rb-neutral-200` | `oklch(0.905 0.008 200)` | `#dae1e2` |
| `--rb-neutral-300` | `oklch(0.800 0.010 200)` | `#b7c0c0` |
| `--rb-neutral-400` | `oklch(0.660 0.012 205)` | `#8a9496` |
| `--rb-neutral-450` | `oklch(0.620 0.015 210)` | `#7c898b` |
| `--rb-neutral-500` | `oklch(0.510 0.018 220)` | `#5b696d` |
| `--rb-neutral-600` | `oklch(0.400 0.018 220)` | `#3d4a4e` |
| `--rb-neutral-700` | `oklch(0.305 0.014 220)` | `#273134` |
| `--rb-neutral-800` | `oklch(0.255 0.014 220)` | `#1b2528` |
| `--rb-neutral-850` | `oklch(0.205 0.014 220)` | `#10191c` |
| `--rb-neutral-900` | `oklch(0.205 0.020 220)` | `#0c191d` |
| `--rb-neutral-925` | `oklch(0.180 0.014 220)` | `#0b1316` |
| `--rb-neutral-950` | `oklch(0.160 0.012 220)` | `#080f11` |
| `--rb-neutral-1000` | `oklch(0.120 0.012 220)` | `#020708` |

### 4.3 Supporting hues

| Token | OKLCH | Hex ref |
|---|---|---|
| `--rb-blue-100` | `oklch(0.950 0.025 245)` | `#e1f1ff` |
| `--rb-blue-200` | `oklch(0.860 0.040 245)` | `#bcd4ea` |
| `--rb-blue-300` | `oklch(0.740 0.100 245)` | `#73b1e6` |
| `--rb-blue-500` | `oklch(0.550 0.120 245)` | `#2677b2` |
| `--rb-blue-700` | `oklch(0.320 0.080 245)` | `#013658` |
| `--rb-blue-800` | `oklch(0.260 0.040 245)` | `#122636` |
| `--rb-amber-100` | `oklch(0.960 0.040 80)` | `#fff0d4` |
| `--rb-amber-200` | `oklch(0.880 0.060 80)` | `#edd4ab` |
| `--rb-amber-300` | `oklch(0.800 0.120 80)` | `#e6b55d` |
| `--rb-amber-500` | `oklch(0.600 0.120 75)` | `#a97416` |
| `--rb-amber-700` | `oklch(0.380 0.080 70)` | `#5d3904` |
| `--rb-amber-800` | `oklch(0.280 0.050 80)` | `#362607` |
| `--rb-rose-100` | `oklch(0.960 0.030 25)` | `#ffebe8` |
| `--rb-rose-200` | `oklch(0.860 0.060 25)` | `#f6c2bd` |
| `--rb-rose-300` | `oklch(0.740 0.120 20)` | `#ed8b8b` |
| `--rb-rose-500` | `oklch(0.580 0.160 20)` | `#c74a51` |
| `--rb-rose-700` | `oklch(0.400 0.120 25)` | `#7c2524` |
| `--rb-rose-800` | `oklch(0.280 0.050 25)` | `#3e1e1c` |
| `--rb-violet-300` | `oklch(0.740 0.100 300)` | `#b49ce1` |
| `--rb-violet-500` | `oklch(0.550 0.140 300)` | `#7f5bb6` |
| `--rb-red-200` | `oklch(0.860 0.080 25)` | `#ffbdb7` |
| `--rb-red-300` | `oklch(0.760 0.130 25)` | `#f98f87` |
| `--rb-red-400` | `oklch(0.700 0.170 25)` | `#f66d67` |
| `--rb-red-500` | `oklch(0.575 0.190 27)` | `#d23934` |
| `--rb-red-600` | `oklch(0.520 0.180 27)` | `#ba2b28` |
| `--rb-red-700` | `oklch(0.450 0.160 27)` | `#9b1f1d` |

## 5. Semantic Colors

Light values live in `:root`. Dark values override in `.dark`.

In the tables below, shorthand such as `teal-600` or `neutral-950` means
`--rb-teal-600` or `--rb-neutral-950`.

| Token | Light | Dark |
|---|---|---|
| `--background` | `neutral-50` | `neutral-950` |
| `--foreground` | `neutral-900` | `neutral-100` |
| `--card` | `neutral-0` | `neutral-850` |
| `--card-foreground` | `neutral-900` | `neutral-100` |
| `--popover` | `neutral-0` | `neutral-850` |
| `--popover-foreground` | `neutral-900` | `neutral-100` |
| `--primary` | `teal-600` | `teal-400` |
| `--primary-foreground` | `neutral-50` | `neutral-950` |
| `--primary-hover` | `teal-700` | `teal-300` |
| `--primary-active` | `teal-800` | `teal-200` |
| `--secondary` | `neutral-100` | `neutral-800` |
| `--secondary-foreground` | `neutral-900` | `neutral-100` |
| `--secondary-hover` | `neutral-200` | `neutral-700` |
| `--muted` | `neutral-100` | `neutral-800` |
| `--muted-foreground` | `neutral-500` | `neutral-400` |
| `--accent` | `teal-100` | `teal-850` |
| `--accent-foreground` | `teal-900` | `teal-300` |
| `--accent-hover` | `teal-200` | `teal-800` |
| `--destructive` | `red-500` | `red-400` |
| `--destructive-foreground` | `neutral-50` | `neutral-950` |
| `--destructive-hover` | `red-600` | `red-300` |
| `--destructive-active` | `red-700` | `red-200` |
| `--border` | `neutral-200` | `neutral-700` |
| `--control-border` | `neutral-450` | `neutral-500` |
| `--input` | `neutral-450` | `neutral-500` |
| `--ring` | `teal-600` | `teal-400` |
| `--link-foreground` | `teal-700` | `teal-300` |
| `--link-hover` | `teal-800` | `teal-200` |
| `--disabled-background` | `neutral-100` | `neutral-800` |
| `--disabled-foreground` | `neutral-500` | `neutral-400` |
| `--overlay` | `oklch(0.120 0.012 220 / 0.45)` | `oklch(0.120 0.012 220 / 0.65)` |
| `--selection-background` | `oklch(0.900 0.035 190 / 0.55)` | `oklch(0.360 0.070 190 / 0.55)` |
| `--skeleton-background` | `neutral-100` | `neutral-800` |

Do not use `--destructive` as a large surface. It is for text, icons, borders,
and small destructive controls.

Hard-delete controls use `--destructive`, `--destructive-hover`, and
`--destructive-active`; the confirmation dialog remains a normal card surface.
The action must include a text label and accessible name, not color alone.

## 6. Domain Tokens

### 6.1 Ingestion status

Status always renders icon plus text. Background and foreground are paired.

| Token | Light | Dark |
|---|---|---|
| `--status-ready-background` | `teal-100` | `teal-850` |
| `--status-ready-foreground` | `teal-900` | `teal-300` |
| `--status-processing-background` | `blue-100` | `blue-800` |
| `--status-processing-foreground` | `blue-700` | `blue-200` |
| `--status-queued-background` | `neutral-100` | `neutral-800` |
| `--status-queued-foreground` | `neutral-600` | `neutral-300` |
| `--status-failed-background` | `rose-100` | `rose-800` |
| `--status-failed-foreground` | `rose-700` | `rose-200` |
| `--status-warning-background` | `amber-100` | `amber-800` |
| `--status-warning-foreground` | `amber-700` | `amber-200` |

Usage:

- `queued`: neutral clock icon.
- `processing`: blue loader icon.
- `ready`: teal check icon.
- `failed`: rose x-circle icon.
- `warning`: amber triangle icon.

### 6.2 Score quality

Score text is accessible on the app background. Bars may use chart colors.

| Token | Light | Dark |
|---|---|---|
| `--score-high` | `teal-600` | `teal-400` |
| `--score-medium` | `amber-700` | `amber-300` |
| `--score-low` | `neutral-500` | `neutral-400` |

Display thresholds: `>= 0.75` high, `0.50-0.74` medium, `< 0.50` low. Do not
encode score only as a bar color. Always show the numeric score and a text label
such as "strong", "moderate", or "weak".

### 6.3 Citation and code

| Token | Light | Dark |
|---|---|---|
| `--citation-background` | `teal-50` | `teal-950` |
| `--citation-border` | `teal-200` | `teal-800` |
| `--citation-foreground` | `neutral-900` | `neutral-100` |
| `--code-background` | `neutral-100` | `neutral-800` |
| `--code-foreground` | `neutral-900` | `neutral-100` |
| `--code-border` | `neutral-200` | `neutral-700` |

### 6.4 Tables and lists

| Token | Light | Dark |
|---|---|---|
| `--table-header-background` | `neutral-100` | `neutral-800` |
| `--row-hover-background` | `oklch(0.966 0.006 190 / 0.60)` | `oklch(0.255 0.014 220 / 0.60)` |
| `--row-selected-background` | `teal-50` | `teal-950` |

### 6.5 Charts

Categorical chart colors, not status colors.

| Token | Light | Dark |
|---|---|---|
| `--chart-1` | `teal-600` | `teal-400` |
| `--chart-2` | `blue-500` | `blue-300` |
| `--chart-3` | `amber-500` | `amber-300` |
| `--chart-4` | `rose-500` | `rose-300` |
| `--chart-5` | `violet-500` | `violet-300` |
| `--chart-grid` | `neutral-200` | `neutral-700` |
| `--chart-axis` | `neutral-500` | `neutral-400` |
| `--chart-tooltip-background` | `neutral-0` | `neutral-850` |
| `--chart-tooltip-border` | `neutral-200` | `neutral-700` |

Charts must also provide a text summary or accessible table. Do not rely on a
five-color legend alone.

## 7. Sidebar Colors

| Token | Light | Dark |
|---|---|---|
| `--sidebar` | `teal-50` | `neutral-925` |
| `--sidebar-foreground` | `neutral-900` | `neutral-200` |
| `--sidebar-primary` | `teal-600` | `teal-400` |
| `--sidebar-primary-foreground` | `neutral-50` | `neutral-950` |
| `--sidebar-accent` | `teal-100` | `teal-850` |
| `--sidebar-accent-foreground` | `teal-900` | `teal-300` |
| `--sidebar-border` | `neutral-200` | `neutral-800` |
| `--sidebar-ring` | `teal-600` | `teal-400` |

The dark sidebar must not use the shadcn default indigo.

## 8. Typography Tokens

### 8.1 Families

| Token | Value |
|---|---|
| `--font-sans` | `"Geist Variable", ui-sans-serif, system-ui, sans-serif` |
| `--font-mono` | `"JetBrains Mono Variable", ui-monospace, SFMono-Regular, monospace` |
| `--font-heading` | `var(--font-sans)` |

Add `@fontsource-variable/jetbrains-mono`; Geist is already installed.

### 8.2 Type scale

Keep the standard Tailwind scale intact. Do not redefine `--text-xs` through
`--text-3xl`; shadcn primitives already use them. Add product aliases instead.

Tailwind defaults used by shadcn:

| Token | Size | Line height |
|---|---:|---:|
| `--text-xs` | `0.75rem` (12px) | `1rem` (16px) |
| `--text-sm` | `0.875rem` (14px) | `1.25rem` (20px) |
| `--text-base` | `1rem` (16px) | `1.5rem` (24px) |
| `--text-lg` | `1.125rem` (18px) | `1.75rem` (28px) |
| `--text-xl` | `1.25rem` (20px) | `1.75rem` (28px) |
| `--text-2xl` | `1.5rem` (24px) | `2rem` (32px) |
| `--text-3xl` | `1.875rem` (30px) | `2.25rem` (36px) |

Product aliases:

| Token | Size | Line height | Use |
|---|---:|---:|---|
| `--text-2xs` | `0.6875rem` (11px) | `0.875rem` (14px) | Micro metadata |
| `--text-ui` | `0.875rem` (14px) | `1.25rem` (20px) | Default UI text |
| `--text-reading` | `1rem` (16px) | `1.625rem` (26px) | Chunk content |
| `--text-section` | `1.125rem` (18px) | `1.5rem` (24px) | Card/dialog titles |
| `--text-page` | `1.375rem` (22px) | `1.75rem` (28px) | Page headers |
| `--text-display` | `1.75rem` (28px) | `2.125rem` (34px) | Login / empty hero |

Body defaults to `--text-sm`. Keep `html` at 16px; do not set `html` to 14px or
Tailwind spacing will shrink. Use `text-ui`, `text-reading`, `text-section`,
`text-page`, and `text-display` for product roles rather than overriding the
standard scale.

### 8.3 Weights, tracking, leading

| Token | Value |
|---|---|
| `--font-weight-normal` | `400` |
| `--font-weight-medium` | `500` |
| `--font-weight-semibold` | `600` |
| `--tracking-tight` | `-0.011em` |
| `--tracking-normal` | `0` |
| `--tracking-wide` | `0.04em` |
| `--leading-tight` | `1.2` |
| `--leading-snug` | `1.35` |
| `--leading-normal` | `1.5` |
| `--leading-relaxed` | `1.625` |

## 9. Layout and Density Tokens

| Token | Value | Use |
|---|---|---|
| `--page-max` | `90rem` | Admin content max width |
| `--page-gutter` | `1rem` / `1.5rem` / `2rem` | Mobile / tablet / desktop |
| `--sidebar-width` | `15rem` | Expanded sidebar |
| `--sidebar-width-collapsed` | `4rem` | Future collapse |
| `--topbar-height` | `3.5rem` | Topbar |
| `--section-gap` | `2rem` | Between page regions |
| `--stack-gap` | `1rem` | Between cards / blocks |
| `--field-gap` | `0.5rem` | Label to control |
| `--card-padding` | `1.25rem` | Card interior |
| `--row-height` | `2.75rem` | Table row |
| `--table-header-height` | `2.5rem` | Table header |
| `--control-height-sm` | `1.75rem` | Dense icon/secondary action |
| `--control-height-md` | `2rem` | Default control |
| `--control-height-lg` | `2.25rem` | Prominent form action |
| `--dialog-width` | `32rem` | Default dialog |
| `--dialog-width-lg` | `40rem` | Wide form dialog |
| `--drawer-width` | `28rem` | Detail sheet |
| `--toast-width` | `22rem` | Toast |
| `--reading-max` | `46rem` | Chunk content |
| `--form-max` | `32rem` | Single-column form |
| `--icon-sm` | `1rem` | Inline icon |
| `--icon-md` | `1.25rem` | Control icon |
| `--icon-lg` | `1.5rem` | Page/empty-state icon |
| `--focus-ring-width` | `2px` | Focus ring |
| `--focus-ring-offset` | `2px` | Focus offset |
| `--border-width` | `1px` | Structural border |

Spacing uses Tailwind's 4px base. Do not add a parallel spacing scale.

Responsive gutter:

```css
:root {
  --page-gutter: 1rem;
}

@media (min-width: 768px) {
  :root {
    --page-gutter: 1.5rem;
  }
}

@media (min-width: 1024px) {
  :root {
    --page-gutter: 2rem;
  }
}
```

## 10. Radius, Border, and Shadow

### 10.1 Radius

| Token | Value | Use |
|---|---|---|
| `--radius` | `0.625rem` (10px) | Base |
| `--radius-sm` | `calc(var(--radius) * 0.6)` (6px) | Small controls, badges |
| `--radius-md` | `calc(var(--radius) * 0.8)` (8px) | Inputs, buttons |
| `--radius-lg` | `var(--radius)` (10px) | Cards, panels |
| `--radius-xl` | `calc(var(--radius) * 1.4)` (14px) | Dialogs, sheets |
| `--radius-2xl` | `calc(var(--radius) * 1.8)` (18px) | Large surfaces |
| `--radius-3xl` | `calc(var(--radius) * 2.2)` (22px) | Shadcn compatibility |
| `--radius-4xl` | `calc(var(--radius) * 2.6)` (26px) | Shadcn compatibility |
| `--radius-full` | `9999px` | Status pills, avatars |

### 10.2 Shadows

Store elevation values as `--elevation-*` tokens, then map them to Tailwind's
`--shadow-*` names in `@theme inline`. Do not define `--shadow-xs:
var(--shadow-xs)`; that is circular.

Light:

| Token | Value |
|---|---|
| `--elevation-xs` | `0 1px 2px 0 oklch(0.120 0.012 220 / 0.05)` |
| `--elevation-sm` | `0 1px 3px 0 oklch(0.120 0.012 220 / 0.08), 0 1px 2px -1px oklch(0.120 0.012 220 / 0.06)` |
| `--elevation-md` | `0 8px 24px -8px oklch(0.120 0.012 220 / 0.14), 0 2px 6px -2px oklch(0.120 0.012 220 / 0.08)` |
| `--elevation-overlay` | `0 20px 48px -12px oklch(0.120 0.012 220 / 0.24), 0 4px 12px -4px oklch(0.120 0.012 220 / 0.12)` |

Dark:

| Token | Value |
|---|---|
| `--elevation-xs` | `0 1px 2px 0 oklch(0 0 0 / 0.30)` |
| `--elevation-sm` | `0 1px 3px 0 oklch(0 0 0 / 0.45), 0 1px 2px -1px oklch(0 0 0 / 0.35)` |
| `--elevation-md` | `0 8px 24px -8px oklch(0 0 0 / 0.55), 0 2px 6px -2px oklch(0 0 0 / 0.40)` |
| `--elevation-overlay` | `0 20px 48px -12px oklch(0 0 0 / 0.70), 0 4px 12px -4px oklch(0 0 0 / 0.50)` |

Components use `shadow-xs`, `shadow-sm`, `shadow-md`, and `shadow-overlay`
utilities. Dark mode uses borders for structure. Do not rely on shadows alone.

## 11. Motion Tokens

| Token | Value |
|---|---|
| `--duration-instant` | `0ms` |
| `--duration-fast` | `120ms` |
| `--duration-base` | `180ms` |
| `--duration-slow` | `280ms` |
| `--ease-standard` | `cubic-bezier(0.2, 0, 0, 1)` |
| `--ease-out` | `cubic-bezier(0.16, 1, 0.3, 1)` |
| `--ease-in` | `cubic-bezier(0.4, 0, 1, 1)` |

Rules:

- Animate opacity and transform only.
- No looping decorative animation.
- Disable non-essential motion under `prefers-reduced-motion: reduce`.
- Loading skeleton pulse is optional; it must stop under reduced motion.

## 12. Z-Index Tokens

| Token | Value |
|---|---|
| `--z-base` | `0` |
| `--z-sticky` | `10` |
| `--z-dropdown` | `20` |
| `--z-overlay` | `30` |
| `--z-modal` | `40` |
| `--z-toast` | `50` |
| `--z-tooltip` | `60` |

Do not use arbitrary z-index values in components.

## 13. shadcn Compatibility

This document is a customization layer over shadcn, not a replacement component
system.

Implementation order:

1. Add the shadcn primitive with the CLI, e.g. `npx shadcn@latest add button`.
2. Keep the generated file in `frontend/src/components/ui/` and keep its public
   API.
3. Customize it through the shadcn tokens in this document and, when needed,
   through `cva` variants in the same file.
4. Put product compositions in `frontend/src/components/layout/`,
   `frontend/src/components/rag/`, or `frontend/src/features/`; do not put them
   in `components/ui/`.

Compatibility rules:

- Keep the shadcn core token names: `--background`, `--foreground`, `--card`,
  `--popover`, `--primary`, `--secondary`, `--muted`, `--accent`,
  `--destructive`, `--border`, `--input`, `--ring`, `--chart-1..5`,
  `--sidebar-*`, and `--radius-*`.
- Do not redefine the standard type scale (`--text-xs` through `--text-3xl`).
  Keep Tailwind's values and use the product aliases (`--text-ui`,
  `--text-reading`, `--text-section`, `--text-page`, `--text-display`).
- Keep `--radius-3xl` and `--radius-4xl`; the registry uses them.
- Keep project palette primitives in the `--rb-*` namespace. Do not declare
  `--color-teal-*`, `--color-neutral-*`, and similar names in `:root`; they would
  override Tailwind's theme palette and every utility built on it.
- Additive tokens such as `--control-border`, `--status-*`, `--score-*`, and
  `--elevation-*` must be declared in `:root`/`.dark` and registered in
  `@theme inline`. They must not replace a shadcn slot with a different name.
- `--rb-*` palette primitives are not mapped to Tailwind color utilities.
  Components use semantic/domain tokens only.
- `--elevation-*` values are the source for Tailwind's `--shadow-*`. Components
  keep using `shadow-xs`, `shadow-sm`, `shadow-md`, and `shadow-overlay`; they do
  not reference `--elevation-*` directly.
- Keep `--input` as the shadcn input border slot. `--control-border` is an
  additional role for outline buttons and other interactive boundaries.
- Do not rename a shadcn token just to match this document. Adapt the component
  recipe to the token contract instead.
- This project uses shadcn `base-nova`, which uses `@base-ui/react`. Do not
  replace Base UI primitives with Radix or hand-roll a parallel primitive.
- If a shadcn component update conflicts with a local customization, re-add the
  primitive and reapply the token/variant changes. Fork only when the public
  behavior must change.
- The component inventory in `docs/design-system.md` names shadcn primitives and
  app-level compositions. It does not authorize a second primitive library.

## 14. Tailwind v4 Mapping

`tokens.css` defines runtime variables. `theme.css` exposes them to Tailwind with
`@theme inline` so utilities resolve `var()` at runtime.

Import order in `frontend/src/index.css`:

```css
@import "tailwindcss";
@import "tw-animate-css";
@import "shadcn/tailwind.css";
@import "@fontsource-variable/geist";
@import "@fontsource-variable/jetbrains-mono";
@import "./styles/tokens.css";
@import "./styles/theme.css";
```

Representative `theme.css` mapping:

```css
@custom-variant dark (&:is(.dark *));

@theme inline {
  --font-sans: "Geist Variable", ui-sans-serif, system-ui, sans-serif;
  --font-mono: "JetBrains Mono Variable", ui-monospace, SFMono-Regular, monospace;
  --font-heading: var(--font-sans);

  --color-background: var(--background);
  --color-foreground: var(--foreground);
  --color-card: var(--card);
  --color-card-foreground: var(--card-foreground);
  --color-popover: var(--popover);
  --color-popover-foreground: var(--popover-foreground);
  --color-primary: var(--primary);
  --color-primary-foreground: var(--primary-foreground);
  --color-primary-hover: var(--primary-hover);
  --color-primary-active: var(--primary-active);
  --color-secondary: var(--secondary);
  --color-secondary-foreground: var(--secondary-foreground);
  --color-secondary-hover: var(--secondary-hover);
  --color-muted: var(--muted);
  --color-muted-foreground: var(--muted-foreground);
  --color-accent: var(--accent);
  --color-accent-foreground: var(--accent-foreground);
  --color-accent-hover: var(--accent-hover);
  --color-destructive: var(--destructive);
  --color-destructive-foreground: var(--destructive-foreground);
  --color-destructive-hover: var(--destructive-hover);
  --color-destructive-active: var(--destructive-active);
  --color-border: var(--border);
  --color-control-border: var(--control-border);
  --color-input: var(--input);
  --color-ring: var(--ring);
  --color-link: var(--link-foreground);
  --color-link-hover: var(--link-hover);
  --color-disabled-background: var(--disabled-background);
  --color-disabled-foreground: var(--disabled-foreground);
  --color-overlay: var(--overlay);
  --color-skeleton: var(--skeleton-background);

  --color-sidebar: var(--sidebar);
  --color-sidebar-foreground: var(--sidebar-foreground);
  --color-sidebar-primary: var(--sidebar-primary);
  --color-sidebar-primary-foreground: var(--sidebar-primary-foreground);
  --color-sidebar-accent: var(--sidebar-accent);
  --color-sidebar-accent-foreground: var(--sidebar-accent-foreground);
  --color-sidebar-border: var(--sidebar-border);
  --color-sidebar-ring: var(--sidebar-ring);

  --color-status-ready: var(--status-ready-foreground);
  --color-status-ready-background: var(--status-ready-background);
  --color-status-processing: var(--status-processing-foreground);
  --color-status-processing-background: var(--status-processing-background);
  --color-status-queued: var(--status-queued-foreground);
  --color-status-queued-background: var(--status-queued-background);
  --color-status-failed: var(--status-failed-foreground);
  --color-status-failed-background: var(--status-failed-background);
  --color-status-warning: var(--status-warning-foreground);
  --color-status-warning-background: var(--status-warning-background);

  --color-score-high: var(--score-high);
  --color-score-medium: var(--score-medium);
  --color-score-low: var(--score-low);
  --color-citation-background: var(--citation-background);
  --color-citation-border: var(--citation-border);
  --color-citation-foreground: var(--citation-foreground);
  --color-code-background: var(--code-background);
  --color-code-foreground: var(--code-foreground);
  --color-code-border: var(--code-border);
  --color-table-header: var(--table-header-background);
  --color-row-hover: var(--row-hover-background);
  --color-row-selected: var(--row-selected-background);

  --color-chart-1: var(--chart-1);
  --color-chart-2: var(--chart-2);
  --color-chart-3: var(--chart-3);
  --color-chart-4: var(--chart-4);
  --color-chart-5: var(--chart-5);
  --color-chart-grid: var(--chart-grid);
  --color-chart-axis: var(--chart-axis);
  --color-chart-tooltip-background: var(--chart-tooltip-background);
  --color-chart-tooltip-border: var(--chart-tooltip-border);

  /* Standard --text-xs..--text-3xl stay at Tailwind defaults. */
  --text-2xs: 0.6875rem;
  --text-2xs--line-height: 0.875rem;
  --text-ui: 0.875rem;
  --text-ui--line-height: 1.25rem;
  --text-reading: 1rem;
  --text-reading--line-height: 1.625rem;
  --text-section: 1.125rem;
  --text-section--line-height: 1.5rem;
  --text-page: 1.375rem;
  --text-page--line-height: 1.75rem;
  --text-display: 1.75rem;
  --text-display--line-height: 2.125rem;

  --radius-sm: calc(var(--radius) * 0.6);
  --radius-md: calc(var(--radius) * 0.8);
  --radius-lg: var(--radius);
  --radius-xl: calc(var(--radius) * 1.4);
  --radius-2xl: calc(var(--radius) * 1.8);
  --radius-3xl: calc(var(--radius) * 2.2);
  --radius-4xl: calc(var(--radius) * 2.6);

  --shadow-xs: var(--elevation-xs);
  --shadow-sm: var(--elevation-sm);
  --shadow-md: var(--elevation-md);
  --shadow-overlay: var(--elevation-overlay);
}
```

Do not define `--font-sans` twice with different values.

Base layer:

```css
@layer base {
  * {
    @apply border-border outline-ring/50;
  }

  html {
    color-scheme: light;
  }

  html.dark {
    color-scheme: dark;
  }

  body {
    @apply bg-background text-foreground font-sans;
    font-size: var(--text-sm);
    line-height: var(--text-sm--line-height);
    -webkit-font-smoothing: antialiased;
    text-rendering: optimizeLegibility;
  }
}
```

## 15. Component Recipes

These are reference compositions, not new component APIs.

### 14.1 Primary button

```html
<button
  class="inline-flex h-8 items-center justify-center rounded-md bg-primary px-3
         text-sm font-medium text-primary-foreground transition-colors
         hover:bg-primary-hover active:bg-primary-active
         focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring
         focus-visible:ring-offset-2 focus-visible:ring-offset-background
         disabled:bg-disabled-background disabled:text-disabled-foreground"
>
  Upload document
</button>
```

Do not use `bg-primary/90` for text-bearing hover states. It can drop contrast
below AA. Outline buttons use `border-control-border`, not the decorative
`border-border`.

### 14.2 Input

```html
<input
  class="h-8 w-full rounded-md border border-input bg-background px-3 text-sm
         text-foreground placeholder:text-muted-foreground
         focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring
         focus-visible:ring-offset-2 focus-visible:ring-offset-background
         disabled:bg-disabled-background disabled:text-disabled-foreground
         aria-invalid:border-destructive"
/>
```

### 14.3 Card

```html
<section class="rounded-lg border border-border bg-card p-5 text-card-foreground shadow-xs">
  ...
</section>
```

### 14.4 Table

```html
<table class="w-full border-collapse text-sm">
  <thead class="h-10 bg-table-header text-xs text-muted-foreground">
    ...
  </thead>
  <tbody>
    <tr class="h-11 border-b border-border hover:bg-row-hover data-[selected=true]:bg-row-selected">
      ...
    </tr>
  </tbody>
</table>
```

### 14.5 Status badge

```html
<span
  class="inline-flex items-center gap-1.5 rounded-full
         bg-status-ready-background px-2 py-0.5 text-xs font-medium
         text-status-ready"
>
  <CheckIcon class="size-3" aria-hidden="true" />
  Ready
</span>
```

### 14.6 Citation card

```html
<article class="rounded-md border border-citation-border bg-citation-background p-3 text-citation-foreground">
  ...
</article>
```

### 14.7 Dialog

```html
<div class="fixed inset-0 z-30 bg-overlay" />
<div
  role="dialog"
  aria-modal="true"
  class="fixed z-40 w-[32rem] rounded-xl border border-border
         bg-popover p-6 text-popover-foreground shadow-overlay"
>
  ...
</div>
```

### 14.8 Code block

```html
<pre class="overflow-x-auto rounded-md border border-code-border
            bg-code-background p-3 font-mono text-[13px] leading-5
            text-code-foreground">
  ...
</pre>
```

## 16. Contrast Validation

Measured with OKLCH converted to sRGB and WCAG 2.x relative luminance. Recheck
with a browser or contrast tool before release.

| Pair | Light | Dark | Target |
|---|---:|---:|---:|
| foreground / background | 17.42 | 17.60 | 4.5 |
| muted-foreground / background | 5.57 | 6.26 | 4.5 |
| muted-foreground / muted | 5.19 | 5.08 | 4.5 |
| primary-foreground / primary | 5.03 | 8.17 | 4.5 |
| accent-foreground / accent | 11.79 | 8.05 | 4.5 |
| destructive-foreground / destructive | 4.69 | 6.73 | 4.5 |
| link-foreground / background | 7.08 | 10.64 | 4.5 |
| control-border / background | 3.53 | 3.39 | 3.0 |
| input boundary / background | 3.53 | 3.39 | 3.0 |
| ring / background | 5.03 | 8.17 | 3.0 |
| sidebar-foreground / sidebar | 16.91 | 14.18 | 4.5 |
| sidebar-accent-foreground / sidebar-accent | 11.79 | 8.05 | 4.5 |
| status ready | 11.79 | 8.05 | 4.5 |
| status processing | 10.95 | 10.17 | 4.5 |
| status queued | 8.31 | 8.44 | 4.5 |
| status failed | 8.50 | 9.51 | 4.5 |
| status warning | 9.03 | 10.18 | 4.5 |
| chart-1 / background | 5.03 | 8.17 | 3.0 |
| chart-2 / background | 4.69 | 8.49 | 3.0 |
| chart-3 / background | 3.93 | 10.27 | 3.0 |
| chart-4 / background | 4.53 | 7.98 | 3.0 |
| chart-5 / background | 5.02 | 8.14 | 3.0 |

`--border` is a low-contrast structural divider and is not used as the sole
boundary of an interactive control. Inputs use `--input`, which passes 3:1.

## 17. Implementation Rules

1. Raw colors appear only in `tokens.css`. Components use semantic/domain tokens
   or mapped Tailwind utilities.
2. Do not use `dark:` classes for colors that already have semantic tokens.
   Switch the token under `.dark`.
3. Do not use opacity modifiers on text-bearing primary, destructive, secondary,
   or accent surfaces. Use the explicit hover/active tokens.
4. Alpha is allowed for overlays, selection, row hover, and chart grid only.
5. Status always includes text or an icon. Score always includes a number.
6. Chart colors are categorical. Do not reuse status tokens for charts or chart
   tokens for status.
7. Add a token only when a semantic/domain role is missing. Do not add
   one-component colors.
8. Keep `--background`, `--foreground`, `--card`, `--popover`, `--primary`,
   `--secondary`, `--muted`, `--accent`, `--destructive`, `--border`, `--input`,
   `--ring`, `--sidebar-*`, and `--chart-*` compatible with shadcn components.
9. Do not hand-edit generated API files. Tokens do not change `contracts/openapi.yaml`.
10. Verify light and dark themes after any token change.

## 18. Migration Checklist

- [ ] Create `frontend/src/styles/tokens.css` with primitives and light semantics.
- [ ] Create `frontend/src/styles/theme.css` with `.dark` overrides, `@theme inline`,
      and the base layer.
- [ ] Update `frontend/src/index.css` imports and remove the old token block.
- [ ] Add `@fontsource-variable/jetbrains-mono` to `package.json`.
- [ ] Set the dark `--sidebar-primary` to teal, not indigo.
- [ ] Set body text to `--text-sm`; keep `html` at 16px.
- [ ] Add `/_design` in dev only, guarded by `import.meta.env.DEV`, with no router.
- [ ] Verify the production build excludes the design page.
- [ ] Run `npm run lint`, `npm run typecheck`, and `npm run build`.
- [ ] Check every page in light and dark at 320px, 768px, and 1440px.

## 19. Acceptance

- All semantic and domain tokens are defined for both themes.
- Every text/background and control/background pair meets its target.
- Components use no raw colors.
- Focus, input boundaries, status, and charts are distinguishable without color
  alone.
- The token layer is importable by Tailwind v4 and shadcn components.
- The design surface at `/_design` renders the full token set in development.
