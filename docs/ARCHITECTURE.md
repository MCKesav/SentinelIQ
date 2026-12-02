# Architecture and contracts

## Modules
`app/main.py` FastAPI routes; `app/models.py` typed records; `app/db.py` migrations and parameterized queries; `app/ingest.py` adapters/replay; `app/perception.py` VLM provider; `app/events.py` aggregation/rules; `app/memory.py` observation states; `app/contracts.py` evidence validator; `app/analyst.py` LangChain tools; `app/static/` HTML/CSS/JS; `fixtures/` synthetic scenarios; `tests/`; `scripts/benchmark.py`; `artifacts/` measured outputs. Adjust names only if documented.

```mermaid
flowchart TD
 A[Text simulator or MP4] --> C[Timestamp join and validation]
 B[Simulated telemetry] --> C
 C --> D[Frame index]
 C --> E[Perception adapter]
 E --> F[Structured observations]
 F --> G[Temporal event builder]
 G --> H[Observation-aware memory]
 G --> I[Deterministic alert rules]
 H --> J[Evidence contracts]
 I --> J
 D --> K[Typed retrieval tools]
 J --> K
 K --> L[LangChain analyst]
 L --> M[Validated response and citations]
 J --> N[Dashboard and human review]
 M --> N
```

## Data schema minimum
- missions(id, mode, start_utc, source, timezone); frames(id, mission_id, frame_number, timestamp_utc, offset_ms, zone_nullable, telemetry_quality, altitude_nullable, caption_nullable, analysis_status, model_id_nullable, source_kind, quality, evidence_ref). Unique mission+frame_number; index mission/time, zone/time. Store metadata for every decoded frame; no claim every frame has caption.
- observations(id, frame_id, category, attributes_json, state, quality, source_kind, zone_nullable); events(id, mission_id, zone, category, start/end, evidence_ids, status); alerts(id, event_id, rule_id, severity, status, evidence_ids, reason); zone_memory(zone, category, latest_state, last_confirmed_at, updated_at, evidence_ids). Persist historical state transitions separately. Use transactions, foreign keys, unique idempotency keys, indexes; FTS5 optional with parameterized fallback.
- Source kind: SIMULATED, VLM, DERIVED; store model/version and inference latency for actual calls. Simulated quality is fixture truth, real quality is heuristic (not calibrated probability).

## Core logic
Join telemetry by nearest timestamp within documented tolerance (e.g. 500 ms in fixtures); missing/stale -> unknown zone. Never use drone location as object location without stated zone mapping assumption. Validate times monotonic per mission or explicitly handle late records; idempotent replay. Use UTC plus configured property timezone (fixture UTC); midnight rules use local property clock.

Memory: PRESENT when valid positive observation; NOT_DETECTED only when adequate comparable coverage and valid negative observation (not merely a missing caption); UNKNOWN when occluded, telemetry invalid, skipped or model fails; CONFLICTING for incompatible observations within a defined window; STALE when age exceeds configurable TTL. Preserve last confirmed state and evidence when current state is unknown. No exact departure assertion from absence. Temporal grouping by zone/category/short continuity window; distinct episodes require gap or explicit transition; no cross-patrol identity claims. Count visits/episodes, not unique vehicles. Document limitations of coarse matching.

Contracts: pure function returns SUPPORTED / INSUFFICIENT / CONTRADICTED with reason and evidence IDs. For presence require existing matching positive evidence; for absence require adequate comparable negative evidence; for duration require ordered continuous observation sequence within max gap; for change require comparable zones/quality/ordered evidence. Reject nonexistent or unrelated frame IDs; validate mission, time, category and provenance. LLM proposes typed claims; render only validated claims, or use deterministic rendering if invalid. Contracts constrain evidence, not guarantee correctness of model perception.

Rules: configurable gate loitering (fixture 30 seconds continuous evidence, midnight window defined in config), safety obstruction (two supporting observations). Do not infer intent; alert is review required. Deduplicate by event/rule. Emit immediately once threshold met during replay; measure processing latency separately from replay time.

## VLM and analyst
Preflight actual hardware. Prefer already available verified local vision model; otherwise attempt one small open VLM (e.g. SmolVLM2 or Qwen family) only after checking model card, license, installed runtime and resource fit. Can use an explicitly configured provider if candidate consents; no API keys in code. 3–10 actual frames minimum smoke, record raw output/time/model identifier, validate descriptions against manually labeled observations. Never use CLIP similarity alone as generated caption. If no model runs, retain adapter and disclose missing real inference. Simulation text is not VLM output.
LangChain tools: search_frames(category,time,zone), get_event(event_id), get_zone_state(zone,category), summarize_mission(mission_id). Typed input, bounded result sizes, read-only parameterized queries; no shell or unrestricted SQL. Use installed supported APIs; verify actual tool invocation with test. Optional configured local/chat provider for natural language agent; offline deterministic query routing through tools clearly labelled, not marketed as LLM. No invented LLM output. Summary generated from validated records, with evidence.

## API and UI
POST /api/replay/start (fixture or approved local clip identifier), GET /api/replay/status, GET /api/frames, /api/events, /api/alerts, /api/zones, POST /api/ask, GET /api/summary, GET /api/benchmarks. Use bounded pagination and validated filters. Replay incrementally with background worker or bounded step endpoint, polling UI (no WebSocket requirement). Single process acceptable; stop/restart safe. Serve local files via safe allowlisted identifiers; no arbitrary filesystem path from client. Bind localhost by default. No authentication claim. UI uses real API results and explicit mode. Benchmark raw files are not overwritten by display.
