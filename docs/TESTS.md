# PatrolBench and acceptance tests

Build deterministic fixtures with independent expected labels committed separately from predictions. Split synthetic development and held-out challenge scenarios; candidate reviews labels. Do not generate truth from system outputs. Real clip labels manually reviewed, source/license documented. Record model, hardware, sample count, seed, config, command, date, raw outputs and limitations. Do not compare different input sets or call synthetic tests real model accuracy.

## Required cases
- ingest all frames, correct time/zone, search by truck/time, invalid inputs rejected, restart persistence, duplicate replay idempotent;
- consecutive truck frames aggregate one episode; later episode not unique identity; missing frames break duration continuity;
- midnight simulated loitering positive and negative, non-midnight no alert, obstruction confirmation, alert deduplication, measured alert emission latency;
- PRESENT -> UNKNOWN preserves last confirmed; valid negative -> NOT_DETECTED; stale TTL; conflicting evidence; missing telemetry prevents zone claim; blurred/skipped frame cannot clear area;
- nonexistent evidence ID, wrong category/zone, mismatched timestamp, unsupported duration, conflicting evidence rejected; valid claim accepted; unanswerable question abstains;
- malformed VLM output and unavailable model preserve ingestion, mode labels accurate; real adapter smoke separate from mock tests;
- LangChain tool input validation, actual invocation, evidence-bearing answer, injection-like caption treated as data; no arbitrary SQL;
- API filters/pagination, safe fixture identifiers, UI smoke, restart recovery.

## Comparative evaluation (highest priority)
Baseline A: same structured observations, latest caption/naive negative on missing detection; count frames as detections only if clearly labeled as naive. Baseline B if time: temporal grouping without observation quality. Proposed: same inputs with quality-aware states + contracts. Evaluate held-out claims with expected supported/unsupported/unknown labels. Measure unsupported claim count/rate, correctly supported recall, abstention rate, event count error. Report counts and denominators; include coverage/recall to avoid rewarding blanket abstention. Include failure examples. Baselines are intentionally defined ablations, not representative of all industry systems.

Scalability: generate 1k/10k/50k synthetic rows (reduce if needed), time inserts and fixed query set using perf_counter, report median/p95 and number of trials, DB size, hardware. Separate synthetic index scaling from end-to-end live video speed. Actual VLM test: 3–10 frames or short clip, record latency and manual caption correctness, report failure cases. Optional adaptive sampling only after required gates: compare fixed vs event-triggered with equal inputs, actual call counts, event recall and latency; moving camera can trigger false motion. No fabricated speedups.

Artifacts: `artifacts/benchmark.json`, CSV if useful, test command output, real model smoke metadata, screenshots from running UI. Store no sensitive data. Each artifact labeled ACTUAL/SIMULATED/NOT RUN as applicable. Use pytest; report exact executed test totals, not desired count. Do not set arbitrary 50-test target at expense of coverage.
