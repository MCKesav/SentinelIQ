# Frozen product specification

## Value and three key requirements
1. Ingest simulated drone frames and telemetry, plus a real video adapter, and persist timestamped observations for future search.
2. Produce timely, deterministic security/safety alerts with evidence and explicit unknown states; avoid counting repeated frames as new events.
3. Enable a LangChain analyst to answer evidence-grounded questions and summarize patrols; demonstrate measured reliability/scalability.

## Distinguishing hypothesis
Repeated drone patrols have imperfect observation coverage. A memory model that distinguishes present, not detected under adequate observation, unknown, conflicting and stale can reduce unsupported conclusions compared with caption-only retrieval. Evidence contracts make the distinction executable. Do not claim global novelty or safety certification.

## P0 features
Simulation replay (timestamped text descriptions and telemetry), real MP4 frame decoding and actual VLM adapter, SQLite frame index (all decoded frames metadata, only selected frames analyzed; expose coverage), logs, temporal events and deterministic alerts, property-zone memory, contract validator, LangChain typed query tools and configured model path, natural-language Q&A, patrol summary, light dashboard, tests, evaluation and docs. No actual drone flight or integration required.

## Demo narrative (synthetic, explicitly labelled)
Patrol A: blue truck at garage across four frames -> one visit observation, not four. Patrol B: garage obscured -> unknown, retain last confirmed observation. Patrol C: adequate view with no truck detection -> not detected; cannot infer exact departure time. Patrol D: new truck appearance -> separate visit episode, not proof of same vehicle. Simulated midnight gate event triggers a configurable loitering rule after continuous supporting observations; no personal identity inference. Include safety obstruction alert and missing telemetry. Real clip demonstrates actual captions and indexing; do not claim synthetic telemetry is actual GPS.

## Non-goals
No identity recognition, cross-mission person tracking, autonomous enforcement, flight control, facial/plate recognition, production security certification, training models, 3D twin, elaborate frontend. Vehicle category/color descriptions are tentative, exact make only if supported. No actual person tracking beyond short anonymous event continuity necessary for the simulated rule.
