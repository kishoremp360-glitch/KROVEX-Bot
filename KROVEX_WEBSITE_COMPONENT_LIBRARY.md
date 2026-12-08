# KROVEX Security — Component Library Specification

## 1. Navigation & Shell Components
- **`PublicNavbar`**: Sticky `#080A12/90` bar with brand mark, links (`Home`, `Features`, `Docs`, `Support`), `Add to Discord` (least-privilege bitmask `1374690864374`), and `Open Dashboard`.
- **`DashboardSidebar`**: Fixed `240px` `#101421` navigation rail on desktop (`>= 1024px`), collapsible slide-over drawer on mobile/tablet. Active route uses `#8B5CF6` left border + `#171D2E` surface.
- **`ServerSwitcher`**: Displays owned guilds only; shows whether KROVEX is installed.

## 2. Telemetry & Control Components
- **`StatusBadge`**: Semantic pill (`#22C55E` Active/OK, `#F59E0B` Advisory/Warning, `#EF4444` Locked/Error, `#22D3EE` Info).
- **`SecurityHealthBar`**: Computed strictly from real guild settings (`active_modules` + `response_level` >= 2). Never uses synthetic/fake numbers.
- **`ModuleToggleRow`**: Accessible `role="switch"`, `aria-checked`, optimistic disabled state while saving, inline error banner on `403`/`502`.
- **`ResponseLevelSelector`**: 5-state radio group (`Level 0`–`Level 4`) with clear behavior description and confirmation modal before enabling `Level 4` (Emergency Lockdown).
- **`ConfirmDestructiveModal`**: Required for `Level 4`, `Lockdown`, `Unlockdown`, and `Structure Restore` — requires explicit owner click (never auto-executes).
- **`IncidentTable` / `IncidentDrawer`**: Displays `id`, `action_type`, `severity`, `actor_id`, `status`, `details`, `timestamp` with severity filter chips and detail drawer.
- **`EmptyState` / `ErrorBanner` / `SkeletonCard`**: Consistent loading, empty, `401` re-auth, and `403` owner-only rejection states.
