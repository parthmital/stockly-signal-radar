# Design

Purpose: how the UI looks and behaves. Read when: changing any user-facing UI.
Last verified: 2026-12-03.

## Tokens

Defined in `frontend/src/styles/tokens.css` using `color-scheme: light dark`, `light-dark()`, and `@media (prefers-color-scheme: dark)` fallbacks:

- Surfaces: `--bg-canvas` (`#f6f7f9` / `#0b0d12`), `--bg-surface` (`#ffffff` / `#13161e`), `--bg-subtle` (`#eceff4` / `#1b202b`), `--bg-selected` (`#eef4ff` / `#17243d`).
- Text: `--text-primary` (`#10141c` / `#f1f4f9`), `--text-secondary` (`#434d5e` / `#aeb7c6`), `--text-muted` (`#596375` / `#8e98ab`).
- Accent and tiers: `--accent` (`#1d4ed8` / `#60a5fa`), `--tier-hot-bg` / `--tier-hot-fg`, `--tier-warm-bg` / `--tier-warm-fg`, `--tier-watch-bg` / `--tier-watch-fg`.
- Typography: `Inter` for UI text and `JetBrains Mono` with `font-variant-numeric: tabular-nums` for scores, dates, and signal counts.
- Breakpoints: desktop two-column master-detail above `1024px`, tablet/mobile stacked layout at `<=1024px` and `<=640px`, plus `@container (width < 560px)` stacked table rows.

## Components

- `frontend/src/components/CustomSelect.tsx`: accessible custom listbox built on `@radix-ui/react-select` (replaces native `<select>`).
- `frontend/src/components/ScanModal.tsx`: accessible modal built on `@radix-ui/react-dialog` supporting both broad ICP scans and single-company domain lookups.
- `frontend/src/components/CompanyInspector.tsx`: Account 360 drill-down with one-click outreach copy, matched Stockly modules, collapsible score arithmetic breakdown, and verbatim evidence quotes.
- `frontend/src/components/RunLogsView.tsx`: run observability metrics and execution history table.
- `frontend/src/components/EvaluationView.tsx`: precision/recall cards and failure-case breakdown.

## Patterns

- **Visual hierarchy**: Level 1 is the page heading and single filled `Run scan` primary action, Level 2 is the ranked table and sales hand-off box, and Level 3 is domain, NAICS, and source metadata.
- **Signature interaction**: Selecting any row updates the side-by-side Account drill-down immediately with the likely buyer, evidence-backed outreach line, and word-for-word quote proof.
- **Theme persistence**: `<meta name="color-scheme" content="light dark">` in `frontend/index.html` paired with a tiny inline FOUC script reading `localStorage.getItem('color-scheme')`.
- **Copy standard**: Sentence case everywhere, action-plus-object labels, no exclamation marks or native browser dialogs.

## Decisions

- Master-detail workbench on first load instead of a marketing hero or KPI wall: sales reps land directly on actionable ranked accounts. References: Linear (density and `tabular-nums`), Common Room (Account 360 feed), Clay (tabular columns), Stripe (calm surfaces).
- Removed redundant sort-order subtitle from the table header after Round 1 visual review because Rank and Score columns already communicate order.
