# SentinelIQ file inventory

| Path | Purpose and origin |
| --- | --- |
| `AGENTS.md`, `START_HERE.md`, `RUN_THIS_FIRST.md`, `PLANS.md`, `PROMPTS.md` | Original instructions and phase prompts |
| `docs/` | Original architecture, product, UI, evaluation, isolation and execution guidance. `RESOURCES.md` updated with live scheduling checks |
| `.codex/config.toml`, `.codex/agents/*.toml` | Updated project settings and six original custom roles |
| `.gitignore`, `.git/` | Ignore rules and newly initialized local repository |
| `START_CODEX.cmd`, `CLI_SETUP.md` | New Windows launcher and updated operator guide |
| `STATUS.md`, `AI_LOG.md` | Phase checkpoint and setup evidence |
| `FILE_INDEX.md`, `CLEANUP.md` | Project inventory and cleanup instructions |
| `artifacts/setup_baseline.json` | Pre-change system and file inventory |
| `artifacts/resource_manifest.json`, `artifacts/setup_inventory.csv` | Change ledger and measured workspace file inventory |
| `artifacts/cli_config_check.json` | Strict app-server config and local role-file check |
| `.cache/` | Project npm cache and accidental-install metadata backup. Also holds configured future dependency and model caches |
| `.tmp/` | Launcher temp directory and setup-only CLI probes, generated protocol and scratch Codex state |

The global Codex CLI under `%APPDATA%\npm` is user-owned and permanent. See the resource manifest for exact paths, status and rollback details.

## Development inventory

| Path | Purpose |
| --- | --- |
| .venv/ | 64-bit Python 3.12 project environment and tested package versions |
| app/ | API, SQLite, replay, alerts, memory, contracts, VLM, LangChain and static dashboard |
| fixtures/ | Demo patrols and separate challenge inputs and expected labels |
| tests/, pytest.ini | Regression suite and collection scope |
| scripts/ | Asset acquisition, evaluation, smoke runs and PDF generation |
| data/ | Ignored runtime SQLite data and attributed public aerial clip |
| .cache/sentineliq-vlm/ | Ignored CPU server archive, binaries, decoder and projector |
| artifacts/benchmark.json, artifacts/tests.txt | Measured synthetic benchmark and final test transcript |
| artifacts/vlm_*.json, artifacts/analyst_*.json | Genuine model measurements, reviewed labels and routing outcomes |
| artifacts/console-*.png, artifacts/browser-smoke.txt | Actual browser captures and interaction result |
| artifacts/workspace_inventory.csv | Ignored measured path inventory, excluding Git metadata and skipped paths |
| README.md, docs/design.md, docs/INTERFACES.md | Launch guide, system diagrams and API |
| docs/report.pdf, docs/report_draft.md, docs/DEMO.md, docs/ATTRIBUTION.md | Technical report, editable source, candidate recording guide and attribution |

## Final technical audit additions

| Path | Purpose |
| --- | --- |
| fixtures/quality_controls.json | Frozen controlled quality labels and road photo attribution |
| scripts/local_audit.py, scripts/browser_audit.mjs | Reproducible loopback vision, analyst and browser checks |
| artifacts/local_audit.json, artifacts/local_visual_review.json | Measured loopback inference, quality, hardware and controlled event evidence |
| docs/CANDIDATE_WALKTHROUGH.md | Candidate rehearsal notes and interview questions |
| SentinelIQ_REVIEW.zip | Verified private-review bundle, ignored by Git |
| artifacts/local_checkpoint.json | Local Git and archive verification evidence, omitted from the review bundle |
| data/closed-road-audit.jpg, data/closed-road-single-capture.mp4 | Attributed source photo and one-frame derivative, excluded from Git and archive |
