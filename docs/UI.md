# UI design — restrained white operations console

Use vanilla HTML/CSS/JS served by FastAPI. No npm/build pipeline, icon package, charts library or external fonts required. System font: Segoe UI, Inter if installed, Arial, sans-serif. White theme only. No gradients, glassmorphism, oversized rounded cards, neon, AI sparkles, decorative hero, excessive badges or animated counters. Compact industrial B2B style, generous but not wasteful whitespace.

## Fixed palette
- Canvas #F7F8FA; surface #FFFFFF; border #DDE2E8
- Primary text #17212B; secondary #526170
- Primary action #28556B; hover #204456; link #28556B
- Supported #286447 / background #EAF4ED
- Unknown/review #8A5A14 / background #FFF4DF
- Alert #A33232 / background #FCECEC
- Neutral #526170 / background #EFF2F5
Use semantic colors only for actual state. Text labels accompany color, visible focus rings, accessible contrast; verify in browser. 6px radius, 1px borders, subtle/no shadows, spacing 4/8/12/16/24px. Heading 22px, section 15px, body 14px, metadata 12px. Tabular numbers. No invented metrics.

## Single page layout
Header: SentinelIQ / Patrol console, mode label (Simulation / Real VLM / Offline fallback), selected mission, replay start/stop. Main desktop grid 60/40: video or clearly labelled simulated text frame, synchronized telemetry, timeline; right incident queue and zone state table (last confirmed/current state/evidence). Lower section tabs or anchors: searchable observations, analyst Q&A, evaluation. Show benchmark results only from actual artifact, otherwise Not run. Clicking an event opens related frame IDs/time and supporting reason. Display stale/unknown clearly. Mobile stack. Use local video only when available, no stock video presented as actual dataset.

## Acceptance
Run app and inspect screenshot at 1440x900 and narrow width if possible. Replay updates timeline, alert and memory from API. Search and Q&A actually work. Loading/empty/error states, no console errors, no fake controls, no hardcoded demo numbers. Do not spend more than 30–45 min on styling. UI is secondary to engineering.
