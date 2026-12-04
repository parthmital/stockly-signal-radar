# Design

Purpose: how the UI looks and behaves. Read when: changing any user-facing UI.
Last verified: 2026-12-04.

## Tokens

Defined in `frontend/src/styles/tokens.css` using `color-scheme: light dark`, `light-dark()`, `@media (prefers-color-scheme: dark)` fallbacks, and `@media (forced-colors: active)` system overrides:

- Surfaces: `--bg-canvas` (`#f6f7f9` / `#0b0d12`), `--bg-surface` (`#ffffff` / `#13161e`), `--bg-subtle` (`#eceff4` / `#1b202b`), `--bg-selected` (`#eef4ff` / `#17243d`).
- Text: `--text-primary` (`#10141c` / `#f1f4f9`), `--text-secondary` (`#434d5e` / `#b8c1d1`), `--text-muted` (`#596375` / `#94a0b5`).
- Accent and tiers: `--accent` (`#1d4ed8` / `#60a5fa`), `--tier-hot-bg` / `--tier-hot-fg` (`#ffedd5` / `#9a3412` light, `#431407` / `#fdba74` dark), `--tier-warm-bg` / `--tier-warm-fg` (`#ccfbf1` / `#115e59` light, `#0f2e2b` / `#5eead4` dark), `--tier-watch-bg` / `--tier-watch-fg`. Red (`--danger-bg` / `--danger-fg`) is reserved strictly for errors and validation messages.
- Type scale: 4 steps at 1.25x+ intervals: `14px` body (`16px` mobile), `18px` section titles, `24px` page `<h1>` and selected company title, `32px` display Radar score. `Inter` for UI text and `JetBrains Mono` with `font-variant-numeric: tabular-nums` for numbers and dates.
- Breakpoints: desktop two-column master-detail above `1024px`, tablet topbar/filter grid at `<= 900px`, mobile stacked layout at `<= 640px`, plus `@container (width < 560px)` stacked table rows. All interactive controls meet a `44px` minimum height with `8px` spacing.

## Components

- `frontend/src/components/CustomSelect.tsx`: accessible custom listbox built on `@radix-ui/react-select` (replaces native `<select>`).
- `frontend/src/components/ScanModal.tsx`: accessible modal built on `@radix-ui/react-dialog` and `@radix-ui/react-tabs`, with custom checkboxes (`appearance: none` hidden plumbing plus custom `.check-box` indicator) supporting both broad ICP scans and single-company domain lookups.
- `frontend/src/components/CompanyInspector.tsx`: sticky Account 360 drill-down with one-click outreach copy, matched Stockly modules, collapsible score arithmetic breakdown, sanitized external source links, and verbatim evidence quotes.
- `frontend/src/components/RunLogsView.tsx`: unified hairline-divided `.summary-strip` telemetry bar and execution history table.
- `frontend/src/components/EvaluationView.tsx`: unified `.summary-strip` precision/recall bar and failure-case breakdown with human-readable signal labels.

## Patterns

- **Visual hierarchy**: Level 1 is the page heading, single filled `Run scan` CTA, and selected account title + score. Level 2 is the ranked table, unified summary strip, and outreach hand-off quote. Level 3 is filter controls, domain metadata, and source links.
- **Wayfinding**: Primary tabs carry `aria-current="page"` matching each screen's `<h1>` and `document.title`, plus mobile `View detail` / `Back to ranked accounts` jump links below `1024px`.
- **Signature interaction**: Instant row-to-inspector selection (including keyboard `ArrowUp` / `ArrowDown`) paired with one-click `Copy angle` and `@radix-ui/react-tooltip` on the `Signals` column header.
- **Theme persistence**: `<meta name="color-scheme" content="light dark">` in `frontend/index.html` paired with a tiny inline FOUC script and `storage` / `prefers-color-scheme` listeners in `frontend/src/App.tsx`.
- **Motion and surfaces**: All interactive controls, panels, dropdowns, modals, tooltips, and disclosures use `160ms` to `200ms` `cubic-bezier(0.22, 1, 0.36, 1)` transitions (disabled under `prefers-reduced-motion: reduce`), with flat border-separated surfaces and zero shadows or glows anywhere.
- **Copy standard**: Title Case across all user-facing headings, tabs, buttons, labels, tooltips, and status messages per user preference (overriding `frontend-design` sentence-case copy), with no native browser dialogs or raw developer identifiers.

## Decisions

- Master-detail workbench on first load instead of a marketing hero or KPI wall: sales reps land directly on actionable ranked accounts. References: Linear (density and `tabular-nums`), Common Room (Account 360 feed), Clay (tabular columns), Stripe (hairline-divided summary strip and calm surfaces).
- Removed redundant topbar subtitle and nested card borders during Round 1 and Round 2 review so the page heading and selected company dominate cleanly under a 6px blur test.
