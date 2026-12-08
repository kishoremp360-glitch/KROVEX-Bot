# KROVEX Security — Responsive Design Specification

## 1. Breakpoints

| Breakpoint | Width | Layout Behaviour |
|---|---|---|
| **Mobile** | `< 640px` (`sm`) | Single-column stack; collapsible drawer sidebar via hamburger button; horizontal scroll wrapper for incident/case tables; `16px` page padding |
| **Tablet** | `640px – 1023px` (`md`) | 2-column metric & module grids; slide-over navigation drawer; sticky compact topbar (`56px`) |
| **Desktop** | `1024px – 1279px` (`lg`) | Fixed `240px` left sidebar (`#101421`) + fluid content area (`max-w-6xl`); 2–3 column grids |
| **Wide** | `>= 1280px` (`xl`) | Fixed `240px` sidebar + `1200px` centered operations canvas; 3-column incident/automod/case telemetry panels |

## 2. Touch, Keyboard & State Standards
- Minimum interactive tap target on mobile/tablet: `44px × 44px`.
- Sidebar drawer traps focus when open on mobile and closes on `Escape` or backdrop click.
- Every data view implements 4 explicit states: `Loading` (`SkeletonCard`), `Empty` (actionable empty state), `Error` (retry + HTTP status), and `Success` (inline toast / live badge).
