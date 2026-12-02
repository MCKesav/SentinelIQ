# AI-assisted development log
The initial planning kit was generated with ChatGPT from the candidate's assignment and discussion. This log records the setup, implementation and measured verification.

## 2026-12-02 IST — Codex CLI setup

Codex desktop coordinated setup with a read-only CLI/config audit. Baseline captured before installation. The approved npm global install and scoped uninstall each exited 0. `git init`, the global CLI version and ChatGPT login checks, strict app-server `config/read`, role TOML parsing, and `START_CODEX.cmd --check` from outside the project all exited 0. The interactive launcher opened SentinelIQ with GPT-6.2 Sol medium and shut down with exit 0. The standalone CLI ran `cmd.exe /d /c ver` inside its workspace sandbox and exited 0. The first native sandbox attempt from the desktop inherited a package selector and failed with incompatible package identity. The approved standalone retry used its native unelevated sandbox and a scratch profile.

Updated project config, launcher, resource guidance and inventories. No live role spawn, model turn or reviewer decision was exercised by the CLI. Application dependencies, AI model downloads, application tests and benchmarks were NOT RUN. No candidate corrections during the setup check.

## 2026-12-02 IST — CLI notifications

Added a project-only `[tui]` section for completed turns, approval prompts and input requests, with BEL and focus-independent delivery. Used the 0.173.0 source to verify event names. The installed CLI's strict app-server config read returned the expected settings and exited 0. The PTY captured BEL (0x07), and Windows SoundPlayer played the built-in Windows Ding with exit 0. Physical speaker output and live Codex approval or completion events were not observed. Existing global Codex, Windows audio and terminal settings were preserved.

## 2026-12-02 IST — application development and evaluation

Codex coordinated separate memory/contracts, vision/analyst, dashboard, QA, review and documentation tasks. The coordinator implemented the replay API, SQLite persistence, alert rules and artifact generation. Independent review reproduced issues in local-midnight alerting, conflicting observations, skipped frames, analyst time ranges and request validation. Targeted regressions cover these and video summaries. Candidate review of the challenge labels and caption judgments is pending.

| Command or check | Exit/status | Evidence |
| --- | --- | --- |
| Python ctypes GlobalMemoryStatusEx and shutil.disk_usage | 0 | 16,678,793,216 total RAM bytes, 7,636,217,856 available RAM bytes, 96,170,856,448 free disk bytes and eight logical CPUs. CIM denied access. |
| Base Python -m venv .venv in restricted shell | 1 | ensurepip could not write to its Python-created workspace temp directory. A direct PyPI probe failed under the restricted proxy. |
| Base Python -m venv --without-pip .venv, then base Python -m pip --python .venv/Scripts/python.exe --isolated install --index-url https://pypi.org/simple --no-cache-dir pip fastapi uvicorn pytest httpx opencv-python-headless langchain tzdata reportlab pypdf pymupdf | 0 | Approved workspace-local installation. pip check exit 0. Exact versions and locations in the resource manifest. |
| ./scripts/Get-DemoAssets.ps1 -WithModel | 0 | Hash verification of official CPU release, public weights and licensed public aerial clip. |
| ./.venv/Scripts/python.exe -m scripts.vlm_smoke | 0 | artifacts/vlm_smoke.json, five genuine responses and measured adapter latency. |
| ./.venv/Scripts/python.exe -B -m scripts.analyst_smoke | 0 | Initial schema experiment retained in artifacts/analyst_initial.json. Revised action-only result in artifacts/analyst_smoke.json records three expected model-routed calls and one expected fallback. |
| ./.venv/Scripts/python.exe -B -m scripts.benchmark | 0 | artifacts/benchmark.json, synthetic experiments separate from public visual footage. |
| ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp .tmp/pytest-final-01 | 2 | Pytest discovered the UTF-16 test transcript as a test text file. Added pytest.ini to restrict collection. |
| ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp .tmp/pytest-final-02 | 0 | artifacts/tests.txt, 49 passed in 9.77 s. |
| node --check app/static/console.js and node .tmp/browser-smoke.mjs | 0 | Syntax valid. The native browser bridge lacked its pipe. Headless Chrome used a local profile. An initial missing favicon request and browser timing test were corrected. |
| ./.venv/Scripts/python.exe -B -m scripts.build_report | 0 | docs/report.pdf, rendered to .tmp/pdfs/ with PyMuPDF. |

No Docker operations, paid runtime calls, external publication or global changes were made during development. Test temporary files, the model cache and the browser profile are recorded for scoped cleanup. Actual Codex usage readings were unavailable. The candidate owns repository sharing, narration and submission.

## 2026-12-02 IST (23:55) — Independent verification and PatrolBench expansion

Independently verified the existing implementation, 49/49 pytest suite (outside sandbox for `TestClient` sockets), live Uvicorn HTTP responses (`GET /` and `GET /api/fixtures`), `DERIVED` frame non-propagation, and VLM/analyst artifacts. Added three independent edge cases to `fixtures/challenge_inputs.json` and `fixtures/challenge_truth.json` (`gate_time_gap_split`, `contradicted_presence`, `conflicting_different_views`), re-ran `scripts.benchmark` (23 cases, 0/17 unsupported claims, 6/6 supportable claims, 360/360 retrieval checks), and regenerated `docs/report.pdf`.

## 2026-12-03 IST (00:02) — Parallel subagent review and targeted fixes

Ran three parallel read-only review subagents (`flash`) covering VLM/PatrolBench, Analyst/Dashboard, and Report/Reproducibility. Applied targeted fixes: guarded `record_events` (`app/events.py`) and `_reading` (`app/memory.py`) against non-`ANALYZED` or `DERIVED` frames, cleared `quality`/`observations` on non-`ANALYZED` frames in `video_frames` (`app/ingest.py`), fixed `"Was a truck observed..."` / `"How many frames..."` / `"abstain"` routing in `app/analyst.py` with regression assertions in `tests/test_ai.py`, and clarified the 50k p95 rounding (`10.0008 ms`) in `docs/report_draft.md` + rebuilt `docs/report.pdf`. Final `pytest` exited 0 with 49 passed in 9.92 s.

## 2026-12-03 IST — Codex final audit

The candidate attributed the intermediate verification and PatrolBench changes above to Google Antigravity. The repository log and artifacts substantiate the changes and results; assistant identity for that pass comes from the candidate. This final Codex pass used independent read-only review, frontend, benchmark and documentation workstreams and preserved the existing app, venv and model assets.

| Check | Exit | Observed evidence |
| --- | ---: | --- |
| Audit preflight, Python 3.12.10 | 0 | 8,602,189,824 available RAM bytes, 105,108,824,064 free disk bytes, eight logical CPUs. Two Windows CPU samples were 4.86% and 7.70%. No usage meter was exposed. |
| Local audit review probes | 0 | Reproduced silent conflicting duplicates, incomplete persisted provenance, simulated cache relabeling, an untrusted caller timezone, and remote documentation assets. Fixed the affected paths with regressions. |
| python -B -m scripts.local_audit | 0 | artifacts/local_audit.json. Three genuine local aerial calls, 664 indexed frames, an additional controlled single-observation event, local LangChain routing and CPython process-level loopback checks. The generic controlled-image prompt failed; the focused prompt yielded a valid structured observation and an uninformative caption. |
| python -B -m pytest -q -p no:cacheprovider --basetemp .tmp/pytest-final-audit-01 | 0 | artifacts/tests.txt, 58 passed in 12.47 s. |
| python -B -m scripts.benchmark | 0 | artifacts/benchmark.json; 23 synthetic cases and 360 retrieval checks. Rejected claims are reported separately by insufficiency and contradiction. Baseline alert metrics are inapplicable. |
| scripts/Get-DemoAssets.ps1 -WithModel -WithAuditPhoto; python -B -m pip check | 0 | Existing files matched published or recorded hashes. No packages reinstalled. Downloaded only the 714,766-byte CC BY-SA 3.0 reference photo in this pass. |
| node scripts/browser_audit.mjs | 0 | artifacts/browser-smoke.txt and console captures; Chrome observed only the loopback origin. |
| Visual audit | ACTUAL | artifacts/local_visual_review.json. Prior fixed captions passed 3/5. Latest live captions passed 2/3 with two quality skips. Results describe one clip; the clear-frame error remains visible. |

No external model provider or system-wide network modification was used. The model and the browser test ended their project-owned processes. The audit used an existing environment. Candidate review remains required for the labels, narration, private repository access and submission.
