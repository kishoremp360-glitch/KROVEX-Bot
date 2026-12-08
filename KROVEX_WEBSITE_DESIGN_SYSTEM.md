# KROVEX Security — Website Design System (Cyber Void)

**Phase:** 2 (UI/UX Architecture & Design System — Documentation Only)  
**Brand:** KROVEX SECURITY  
**Theme:** Cyber Void Cybersecurity SaaS

---

## 1. Color Tokens

| Token | Hex | Usage |
|---|---|---|
| `--bg-main` | `#080A12` | Primary page canvas |
| `--bg-secondary` | `#101421` | Sidebar, topbar, alternate sections |
| `--bg-card` | `#171D2E` | Cards, panels, modals, table surfaces |
| `--border-subtle` | `rgba(148, 163, 184, 0.14)` | Card & divider borders |
| `--border-active` | `rgba(139, 92, 246, 0.55)` | Active/focused inputs and selected panels |
| `--accent-purple` | `#8B5CF6` | Primary CTAs, active nav indicator, primary highlights |
| `--accent-cyan` | `#22D3EE` | Section eyebrows, telemetry tags, secondary highlights |
| `--status-success` | `#22C55E` | Enabled protections, online API, verified snapshots |
| `--status-warning` | `#F59E0B` | Elevated risk, partial setup, pending confirmations |
| `--status-error` | `#EF4444` | Disabled critical modules, Level 4 lockdown, access denied |
| `--text-main` | `#F8FAFC` | Headings, primary copy |
| `--text-muted` | `#94A3B8` | Descriptions, metadata, timestamps |

---

## 2. Typography

- **Primary Sans:** `Inter`, system-ui, sans-serif (body copy, navigation, tables).
- **Display / Headings:** `Oxanium` / `Inter` (`font-weight: 700–800`, tight tracking `-0.02em`).
- **Monospace / IDs / Logs:** `Chakra Petch` / `JetBrains Mono` (Guild IDs, Case IDs, Incident IDs, SHA-256 hashes, timestamps).
- **Type Scale:**
  - `H1 Hero`: `48px–56px` (`3rem–3.5rem`), line-height `1.08`
  - `H1 Page`: `28px` (`1.75rem`), line-height `1.2`
  - `H2 Section`: `20px` (`1.25rem`), line-height `1.3`
  - `Card Title`: `15px–16px`, `font-weight: 600`
  - `Body`: `14px–15px`, line-height `1.6`
  - `Caption / Mono ID`: `12px`, `tabular-nums`

---

## 3. Spacing, Radius & Elevation

- **Spacing Scale:** `4px` base grid (`4, 8, 12, 16, 24, 32, 48, 64px`).
- **Border Radius:** Disciplined SaaS geometry — `8px` (buttons/inputs), `10px` (inner rows), `12px–14px` (cards/modals). Avoid oversized bubbly corners.
- **Glass & Lighting:** Subtle `backdrop-filter: blur(10px)` on sticky topbars/modals and soft `0 0 24px rgba(139, 92, 246, 0.18)` focus rings. No heavy neon bloom.
- **Transitions:** `150ms–220ms cubic-bezier(0.16, 1, 0.3, 1)` for hover, drawer, and state transitions.

---

## 4. Accessibility & Contrast

- `#F8FAFC` on `#080A12` (`18.6:1`) and on `#171D2E` (`14.7:1`) exceed WCAG AAA.
- `#94A3B8` on `#080A12` (`7.9:1`) and on `#171D2E` (`6.2:1`) exceed WCAG AA.
- Every interactive control must have visible `:focus-visible` ring (`2px solid #22D3EE`) and full keyboard operability (`Tab`, `Enter`, `Escape`).
