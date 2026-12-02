# SentinelIQ design

The [feature specification](PRODUCT.md) defines the operator value. This document describes the implementation. The [runtime interface reference](INTERFACES.md) lists response fields, filters, and source identifiers.

## System architecture

```mermaid
flowchart LR
    S[Simulation fixture] --> J[Source time and telemetry join]
    V[Allowlisted video] --> D[OpenCV frame decoder]
    D --> J
    D --> M[Sampled VLM or verified cache]
    M --> J
    J --> F[(SQLite frame and observation index)]
    F --> E[Temporal episode aggregation]
    E --> A[Alert rules]
    F --> P[Zone and category history]
    P --> C[Deterministic claim validation]
    F --> T[Typed read-only tools]
    E --> T
    C --> T
    Q[Question and bounded context] --> R[Offline or local model router]
    R --> T
    T --> H[Deterministic answer renderer]
    F --> U[Patrol console]
    P --> U
    A --> U
    H --> U
```

## Time, indexing and durability

The replay worker consumes one frame at a time. Simulation frames have fixture offsets and explicit UTC source timestamps. A nearest-time lookup joins simulated telemetry within 500 ms. Telemetry reports a camera zone, nominal altitude and camera viewpoint, with a fixed mapping assumed for the fixture. Frames outside the tolerance remain searchable with no associated zone. Public footage uses nominal frame rate for offsets and a demonstration UTC origin. The source and indexing timestamps are stored independently.

SQLite persists missions, frame metadata, observations, grouped events, alerts and evidence links. A write transaction covers each frame and its derived rows. A mission and frame-number uniqueness constraint makes identical replay idempotent. Conflicting duplicates are rejected. Bound parameters separate filter values from SQL and result pagination is bounded. Frame search indexes cover time, zone and category. In the playback console, the links resolve observation IDs to their indexed frames.

## Property history

Zone and category define a monitored subject. The default clock is the latest indexed source time, so freshness during replay is relative to that source clock. An explicit UTC cutoff supports historical inspection and later freshness evaluation. The zone API exposes the effective time and identifies its origin through `clock_basis`.

| State | Rule |
| --- | --- |
| PRESENT | Positive report with known camera coverage and adequate quality |
| NOT_DETECTED | Explicit negative report with adequate and comparable coverage |
| UNKNOWN | Evidence is missing, obscured, unlocalized, or inadequate for a decisive state |
| CONFLICTING | Compatible positive and negative reports disagree within five seconds |
| STALE | Latest observation exceeds the 24-hour fixture freshness threshold |

History retains prior rows and the last uncontested confirmation. A new adequately supported observation can establish a reference viewpoint. A camera switch can prevent a negative comparison. Decisive evidence requires a completed analysis, synchronized telemetry and a known zone and viewpoint. It also requires a consistent source and mission mode. A model observation requires a model ID and a matching live or cached inference mode.

## Events and incident review

Consecutive adequate positives in the same mission, zone, category, viewpoint and source form an episode if their timestamps are at most 12 seconds apart. Interruptions and gaps open a separate episode. A review alert fires at the first frame satisfying a rule, deduplicated by event and rule. The demonstration includes sustained activity at the gate in a configured local overnight window and consecutive observations of an obstruction. Alert evidence is recorded when the threshold is reached. The rules represent scene activity and preserve anonymous subject handling.

## Claim validation

```mermaid
flowchart TD
    A[Structured claim and observation IDs] --> B{Known IDs and matching subject?}
    B -- No --> I[Insufficient]
    B -- Yes --> C{Timestamp, view, source and quality valid?}
    C -- No --> I
    C -- Yes --> D{Claim-specific evidence sufficient?}
    D -- Yes --> S[Supported with citations]
    D -- Opposite report --> X[Contradicted with citations]
    D -- Missing or conflicting --> I
```

The validator evaluates positive detections, explicit negative observations, sampled duration and change. It rejects repeated evidence IDs. Duration requires distinct consecutive frames within the gap bound and checks intervening reports. Change requires two ordered, comparable samples from the same evidence domain and can span patrols. A supported change states that detections differ between samples. This evidence leaves the exact transition time and identity unresolved.

## AI boundaries and scaling

The VLM returns bounded JSON. The adapter validates schema and categories and preserves failed or skipped inference as frame metadata. Public video without a valid zone mapping cannot produce a property alert. Live processing measures brightness and edge texture on scheduled frames before deciding whether to call the model. Historical cached replay checks media checksum, provenance, sample IDs and offsets and preserves earlier model outputs for inspection. Real footage is decoded incrementally and the SQLite index stores frame metadata.

The analyst's optional local model selects a typed retrieval action. Retrieved records are processed as data and rendered deterministically. The offline mode uses the same typed tools with deterministic routing. No model output becomes executable SQL or an enforcement instruction. Runtime inference uses loopback and the application serves same-origin browser assets. The API retains its machine-readable OpenAPI schema while disabling interactive documentation pages that load CDN resources. SQLite's single replay writer is appropriate for the prototype. Large property histories and distributed ingestion would require separate profiling and storage decisions.
