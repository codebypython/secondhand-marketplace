# Marketplace Design System

## Single Source of Truth

`DESIGN.md` governs visual intent, interaction and accessibility. Root `tokens.json` governs all shared palette, typography, spacing and radius values.

Components consume semantic CSS custom properties derived from these tokens. Do not duplicate raw palette values or introduce independent design scales.

## Design principles

- Clean editorial layouts with generous whitespace and clear hierarchy.
- Product photography and listing information take priority over decoration.
- Use restrained teal accents for primary actions, selection and focus.
- Prefer opaque surfaces, subtle borders and consistent alignment.
- Zero decorative emoji.
- Zero glassmorphism, backdrop blur or translucent card surfaces.
- Avoid decorative gradients, excessive shadows and unnecessary animation.

## Themes

| Role | Clean Editorial Light | Slate Dark |
| --- | --- | --- |
| Background | `#F8FAFC` | `#121214` |
| Surface | `#FFFFFF` | `#16161A` |
| Accent | `#0F766E` | `#2DD4BF` |
| Primary text | `#0F172A` | `#F8FAFC` |
| Secondary text | `#475569` | `#CBD5E1` |
| On accent | `#FFFFFF` | `#042F2E` |

Light is the default visual direction. Respect the operating system preference unless the user explicitly selects a theme. Persist explicit selection and apply it before first paint where possible.

Both themes must share the same component structure, hierarchy and interaction behavior. Dark mode is not a color inversion.

### Semantic colors

- `background`: page canvas.
- `surface`: cards, forms, navigation and dialogs.
- `surfaceMuted`: secondary panels and placeholders.
- `text`, `textMuted`: primary and supporting content.
- `accent`, `accentHover`, `onAccent`: primary interactive controls.
- `border`: decorative separators and card outlines.
- `borderStrong`: essential control boundaries.
- `focus`: keyboard focus indicator.
- `success`, `warning`, `danger`, `info`: semantic feedback text and icons.

Never use a decorative border as the sole visual identifier of an interactive control.

## Typography

Use the system sans-serif stack defined in `tokens.json`. Use monospace only for technical identifiers.

| Role | Size token | Weight | Line height |
| --- | --- | --- | --- |
| Page title | `3xl` | Bold | Tight |
| Section title | `2xl` | Semibold | Tight |
| Card title | `lg` | Semibold | Normal |
| Listing price | `xl` | Bold | Tight |
| Body and inputs | `base` | Regular | Relaxed |
| Metadata | `sm` | Regular | Normal |
| Compact labels | `xs` | Medium | Normal |

Use sentence case. Keep titles descriptive and concise. Do not truncate essential prices, validation messages or transaction details. Support browser text resizing without content loss.

## Layout and spacing

- Use the 4px-based spacing scale from `tokens.json`.
- Maintain a centered content column with a maximum width of 1280px.
- Use 16px mobile gutters, 24px tablet gutters and 32px desktop gutters.
- Use responsive listing grids with consistent gaps and image ratios.
- Prefer 2 columns on mobile when space permits, 3 on tablet and 4 on desktop. Collapse to one column when necessary.
- Keep forms readable, with labels above controls and related fields grouped.
- Avoid horizontal page scrolling at a viewport width of 320 CSS pixels.

## Components

### Navigation

Use an opaque surface, clear active state and visible search affordance. Keep primary marketplace actions discoverable on mobile. Indicate the current destination programmatically.

### Listing cards

- Consistent 4:5 image area with `object-fit: cover`.
- Surface background, subtle border and `lg` radius.
- Show price prominently, followed by title, condition and location.
- Use a clearly labeled favorite control separate from the listing link.
- Reserve image dimensions to prevent layout shifts.

### Buttons

- Primary: accent background with `onAccent` text.
- Secondary: opaque surface, strong border and primary text.
- Destructive: explicit action label and danger treatment.
- Use `md` radius and a minimum 44px interactive target.
- Provide distinct hover, focus-visible, active, disabled and pending states.
- Prevent duplicate submissions while preserving accessible status feedback.

### Inputs

Use visible labels, opaque backgrounds, strong borders and `md` radius. Do not rely on placeholders as labels. Associate hints and errors programmatically. Preserve user input after validation failures.

### Icons

Use `lucide-react` with consistent stroke weight and sizing. Hide redundant icons from assistive technology. Give icon-only controls accessible names. Never substitute decorative emoji for icons.

### Dialogs

Use opaque surfaces and `xl` radius. Provide a title, accessible dismissal, focus containment and focus restoration. Confirm irreversible actions explicitly.

## Four boundary states

Every data-driven view and asynchronous action must account for all four states.

| State | Required behavior |
| --- | --- |
| Loading | Reserve layout space, show a skeleton or progress indicator and expose busy status. |
| Empty | Explain the absence of content and offer a relevant next action, such as clearing filters. |
| Error | Explain the problem in plain language, preserve recoverable input and provide retry or recovery. |
| Success | Display the resulting content or confirmation and make the next action clear. |

Do not present a failed request as an empty result. Do not show indefinite loading without a recovery path. Announce important state changes through appropriate live regions.

## Accessibility — WCAG 2.1 AA

- Maintain at least 4.5:1 contrast for normal text and 3:1 for large text.
- Maintain at least 3:1 contrast for essential control boundaries, icons and focus indicators against adjacent colors.
- Use a visible focus ring at least 2px wide with an appropriate offset.
- Support complete keyboard navigation, logical focus order and skip navigation.
- Use semantic landmarks, headings, native controls and descriptive accessible names.
- Provide meaningful alternative text for listing images and empty alternatives for decorative imagery.
- Never communicate status, selection or validation using color alone.
- Support 200% text resizing and responsive reflow.
- Respect `prefers-reduced-motion`. Avoid flashing and nonessential motion.
- Provide a text-based alternative to map-only listing discovery.
- Verify both themes through automated checks and manual keyboard and screen-reader review.

## Change policy

Update `tokens.json` first when changing shared design values. Update this document when changing semantic meaning or component behavior. Review both themes and all four boundary states before accepting design changes.
