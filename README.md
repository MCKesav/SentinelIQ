# SentinelIQ

SentinelIQ indexes drone patrol observations and gives property operators evidence they can inspect before responding to an alert. The prototype joins timestamped telemetry, groups repeated detections into episodes, preserves property observation history, and checks analyst claims against indexed evidence.

The project is a standalone prototype. FlytBase's on-site drone video analysis provides product context. [FlytBase AI-R](https://flytbase.com/ai-r)

## Run on Windows

The reference environment uses 64-bit Python 3.12.10 and PowerShell. From the repository root, run the following in a fresh checkout.

```powershell
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m uvicorn app.main:from_environment --factory --host 127.0.0.1 --port 8000
```

If the Windows Python alias resolves to the Microsoft Store and Python is already installed, run the first command using its full executable path. The default database is `data/patrols.sqlite`. Set `SENTINELIQ_DB` before launch to use a separate database. Stop the server with Ctrl+C. [Patrol console](http://127.0.0.1:8000/) · [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)

### Local operation and privacy

After installing dependencies and fetching any optional public demo assets, the application runs offline. The console uses same-origin assets and API requests. FastAPI's interactive documentation pages are disabled to avoid external CDN dependencies. Model inference, when enabled, uses a configured loopback endpoint. Analytics, browser storage, cloud uploads, and external model calls are outside the application workflow. Keep the server loopback-bound. The prototype has no authentication, and its local database should be handled as patrol evidence.

### Simulation walkthrough

1. Start **A · Truck and overnight gate activity** at 5× or 10×. Open the incident evidence while replay is active. Inspect the 30-second gate activity and two consecutive driveway obstruction observations. The four truck frames form one garage episode.
2. Run **B**, **C**, and **D** in order. Follow garage memory from observed to unknown under blur, then explicit non-detection under a comparable view and a later positive observation. Use the UTC **As of** picker to inspect earlier states or test freshness at a later time. The default clock follows the latest indexed source timestamp. Prior observations remain searchable.
3. Filter Indexed observations by mission, zone, category, or UTC time. Select an evidence link to load its indexed frame and source details.
4. Select patrol A and ask **Summarize this patrol**, then **What should I do next?**. Ask **Is there a truck at the garage?**, then **What about the driveway obstruction?**. The console shows the mode, evidence links, and any evidence contract results. Use **Evaluation** to inspect the recorded PatrolBench run when present.

Simulation, frame indexing, property memory, alerting, and offline LangChain tool execution require no model or application API key. Alert dispositions require human review.

### Real footage and inference

```powershell
./scripts/Get-DemoAssets.ps1
```

Download the attributed media to enable **Drone video · frame index**. The checksum-matched inference artifact enables **Drone video · cached genuine VLM**. In these modes OpenCV decodes the original clip and indexes each frame. Cached mode preserves genuine historical outputs, including the two blurred samples whose errors are documented in the report. Live replay evaluates image quality before model inference and indexes rejected samples with `SKIPPED_QUALITY`. The original clip has no synchronized property telemetry and its frame timestamps use a demonstration origin.

To perform genuine CPU inference locally, stop the application if resource headroom is tight, then run:

```powershell
./scripts/Get-DemoAssets.ps1 -WithModel
./.venv/Scripts/python.exe -m scripts.vlm_smoke
./.venv/Scripts/python.exe -m scripts.analyst_smoke
```

The harness starts one project-owned Windows llama.cpp CPU process on loopback port 18765 and shuts it down after each run. It checks at least 6 GiB available before loading. The vision harness decodes the clip and sends five sampled frames to SmolVLM2 256M. It writes the actual responses and latency to `artifacts/vlm_smoke.json`. The analyst harness calls the same model as a typed query router and records tool calls or fallback outcomes in `artifacts/analyst_smoke.json`.

For interactive **live VLM** replay, first launch the downloaded model in a dedicated foreground PowerShell window.

```powershell
$modelDir = '.cache/sentineliq-vlm'
$model = 'SmolVLM2-256M-Video-Instruct-Q4_K_M'
& "$modelDir/runtime/llama-server.exe" --model "$modelDir/$model.gguf" --mmproj "$modelDir/mmproj-SmolVLM2-256M-Video-Instruct-Q8_0.gguf" --no-mmproj-offload --alias $model --host 127.0.0.1 --port 18765 --ctx-size 4096 --threads 4 --parallel 1
```

In a second PowerShell window, configure the same loopback URL and alias, then start the console. Allow time for each selected frame's inference. End the model session with Ctrl+C after replay.

```powershell
$env:SENTINELIQ_VLM_URL = 'http://127.0.0.1:18765'
$env:SENTINELIQ_VLM_MODEL = 'SmolVLM2-256M-Video-Instruct-Q4_K_M'
./.venv/Scripts/python.exe -m uvicorn app.main:from_environment --factory --host 127.0.0.1 --port 8000
```

To enable model routing for the analyst, set `SENTINELIQ_CHAT_URL` and `SENTINELIQ_CHAT_MODEL` to the same values before starting Uvicorn. The reference action-only model agreed with grounded intent for three of four questions. Deterministic routing handled the fourth and remains the default. Both paths invoke the installed LangChain tools.

| Displayed mode | Meaning |
| --- | --- |
| SIMULATED | Authored frame descriptions and simulated telemetry |
| VIDEO_OFFLINE | Actual video metadata, no visual inference |
| CACHED_VLM | Genuine previously generated inference replayed on a checksum-matched clip |
| LIVE_VLM | On-demand inference through the configured CPU server |
| LANGCHAIN_OFFLINE | Deterministic routing and real LangChain tool invocation |
| LLM_ROUTED_LANGCHAIN | A configured local model selects an action that agrees with grounded intent extraction. Tool scope and answer rendering are deterministic. |

### Validation

```powershell
./.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
./.venv/Scripts/python.exe -m pytest -q
./.venv/Scripts/python.exe -m scripts.benchmark
```

The final suite passed 58 tests in 12.47 seconds. The synthetic PatrolBench run issued zero unsupported claims in 17 opportunities, covered all six supportable claims, matched all 23 expected states and passed 360 retrieval checks. In the local audit the live video path indexed 664 frames, made three model calls and deferred two scheduled frames for poor image quality. Two of three returned captions passed the visual review, with one unsupported person claim. [Evaluation specification](docs/TESTS.md) · [PatrolBench results](artifacts/benchmark.json) · [Local audit](artifacts/local_audit.json) · [Visual review](artifacts/local_visual_review.json)

## Design and attribution

- [Product specification](docs/PRODUCT.md), [implemented architecture](docs/design.md), and [API contract](docs/INTERFACES.md).
- [Technical report PDF](docs/report.pdf), [report source](docs/report_draft.md), [candidate walkthrough](docs/CANDIDATE_WALKTHROUGH.md), [recording script](docs/DEMO.md), [submission checklist](docs/SUBMISSION.md), and [cleanup instructions](CLEANUP.md).
- [Local runtime and privacy audit](artifacts/local_audit.json).
- The aerial video, *Drone flight over park.webm*, is by ThePlatypusofDoom and licensed under CC BY-SA 4.0. The original is downloaded separately. [Wikimedia Commons source](https://commons.wikimedia.org/wiki/File:Drone_flight_over_park.webm) · [License](https://creativecommons.org/licenses/by-sa/4.0/)
- The CPU demo uses the GGUF SmolVLM2 256M model and projector under Apache 2.0, served by llama.cpp under MIT. [Model repository](https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF) · [llama.cpp license](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE)

The local prototype assumes a consistent camera-to-zone mapping in simulation. A decisive state describes an adequately observed sample, and a valid contract describes support under encoded assumptions. Production operation would require calibrated coverage, time synchronization, verification on representative footage, and an authenticated deployment.

To regenerate the PDF after editing the report source, run `./.venv/Scripts/python.exe -m scripts.build_report`. [Dependency attribution](docs/ATTRIBUTION.md)

To repeat the final loopback-only audit and its controlled single-capture comparison, close any project model server on port 18765 and run:

```powershell
./.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
./scripts/Get-DemoAssets.ps1 -WithModel -WithAuditPhoto
./.venv/Scripts/python.exe -B -m scripts.local_audit
```

The control uses a still photo encoded as a one-frame clip. Keep this separate from the 664-frame aerial video and the simulated alerts. The audit records raw responses in `artifacts/local_audit.json`. Repeat judgments require looking at the images, since structured outputs can vary.
