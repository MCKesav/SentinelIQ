# SentinelIQ checkpoint

Final audit began on 2026-12-03 at 04:53 IST. The application and evaluation were verified locally. Candidate review and submission remain pending.

| Gate | Observed result |
| --- | --- |
| Core and provenance | Conflicting duplicate inputs are rejected; exact replays keep their IDs. Evidence now uses analysis status, telemetry, mission mode and model provenance from SQLite. Alert policy uses the registered timezone. Memory displays its source replay clock. |
| Regression | Final pytest exited 0, 58 passed in 12.47 s. Pre-audit evidence was 49 tests. |
| PatrolBench | 23 authored synthetic challenges, 0/17 unsupported claims accepted, 6/6 supportable claims accepted, 23/23 states, two expected alerts and zero false alerts. Of 23 claims, 16 were insufficient and one was contradicted. Retrieval 360/360. Largest run was 50,000 frames plus 50,000 observations, 335.67 ms median bulk write and 2.95 ms maximum measured query p95. |
| Local AI | Loopback-only audit exited 0. Live aerial replay indexed 664 frames, called the VLM three times and quality-skipped two scheduled frames. Two of three captions passed the visual check. Three of four analyst questions selected their expected tool with the local model; deterministic fallback handled the last. |
| Controlled observation | The focused local model returned a structured obstruction on one licensed barrier photo. Simulated zone association produced one event, a supported presence claim and zero alerts. The generic prompt failed validation and the focused caption itself was uninformative. |
| Browser and privacy | Installed Chrome exercised desktop and narrow widths, real video in cached mode, simulation, analyst, search, replay clock and summary. Observed page requests used the loopback origin. Python socket guard observed 25 loopback events and zero non-loopback attempts; sampled llama.cpp connections were loopback-only. |
| Documentation | Evidence appendix, technical PDF, recording guide, candidate walkthrough, licensing and reproducibility prepared. |

Launch `./.venv/Scripts/python.exe -m uvicorn app.main:from_environment --factory --host 127.0.0.1 --port 8000`. See [README](README.md) for acquisition and reproduction.

Local raw evidence is under `artifacts/`. The confirmed submission deadline is December 3, 2026, 12:11 PM IST. The aerial data has no calibrated property mapping, and neither the visual sample nor the synthetic evaluation establishes production accuracy. Resource and scope ledgers are recorded locally. The verified Git checkpoint and archive digest are recorded in the ignored `artifacts/local_checkpoint.json`.

Next action is candidate review using [the walkthrough](docs/CANDIDATE_WALKTHROUGH.md), followed by [recording](docs/DEMO.md) and [manual submission](docs/SUBMISSION.md).
