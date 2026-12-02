# SentinelIQ technical report

Candidate [add your name] · Narrated demo [add the verified private viewing link]

## Abstract

Recurring drone patrols produce uneven evidence. A blurred view can leave a vehicle's status unknown even when the video gives an impression of a clear driveway. SentinelIQ indexes source history, represents what each patrol could establish, groups redundant detections into episodes, and checks proposed conclusions using deterministic evidence contracts. The prototype was exercised through simulated telemetry and security events, a genuine CPU vision run on public drone footage, and LangChain-based retrieval. PatrolBench evaluates synthetic claim and event behavior separately from visual model quality.

FlytBase describes AI-R as on-site drone intelligence with visual analysis and timestamped incident records. SentinelIQ uses this as operational context for a standalone local evidence-review prototype. It runs independently of FlytBase's platform. [FlytBase AI-R](https://flytbase.com/ai-r)

## Property-owner value

1. Locate timestamped observations by mission, property zone, object category and related event. Preserve source and indexing timestamps and expose data provenance.
2. Surface timely review alerts and retain the evidence that triggered each one. Use observation quality, camera coverage and timing to qualify operator-facing conclusions.
3. Answer and summarize common patrol questions with indexed evidence. Use bounded context for follow-ups and offer review recommendations grounded in observed coverage.

## Architecture and original contributions

FastAPI hosts a vanilla web console and bounded query API. OpenCV decodes the local allowlisted clip incrementally. Simulation supplies structured descriptions, coverage and telemetry. The timestamp join accepts a simulated telemetry sample only when its offset differs by at most 500 ms. A separate ingest clock records when the database indexed the frame.

Each frame is stored with its mission, source time, telemetry association, provenance, camera viewpoint and analysis status. SQLite stores metadata and observations with foreign-keyed links to events and alerts. Per-frame transactions and unique mission/frame indexes support repeat replay and interrupted workloads. Identical duplicate writes return the existing frame ID, while conflicting duplicates are rejected. Time and category indexes support historical lookup. [System and claim-flow diagrams](design.md)

The observation-aware memory reconstructs five states from immutable history. Positive observation and adequate non-detection are decisive states. Missing or unusable coverage yields unknown, opposing compatible observations can conflict, and old evidence can become stale. An operator can recover the most recent uncontested observation while looking at newer uncertainty. A changed viewpoint can prevent an absence comparison. The default clock follows the latest indexed source timestamp. The operator can use an explicit UTC cutoff to inspect earlier observations or test freshness at a later time. The zone API labels both bases using `clock_basis`.

The temporal layer groups adequate, adjacent positives by mission, zone, category, viewpoint, provenance and time. A 12-second maximum source-time gap bounds continuity. Consecutive observations establish one scene episode and a later patrol can establish another. Episode counts represent repeated evidence of activity and leave object identity unresolved. The simulation shows one truck episode from four truck observations.

Evidence contracts use unique observation IDs and check category, zone, time, quality, provenance and viewpoint. Decisive evidence requires completed analysis, a synchronized telemetry association and a known zone and viewpoint. Model evidence also needs an identified model and an inference mode consistent with the mission. Duration requires distinct consecutive indexed frames and checks intervening reports. Cross-patrol change requires compatible ordered samples. An accepted absence claim means a category was not detected in the cited adequate view. Contract results are conditional on source evidence.

## Models, tools and alternatives

The genuine vision run used SmolVLM2 256M Video Instruct, a Q4_K_M decoder and Q8_0 projector from the ggml-org model repository, with Windows llama.cpp build 12925 on CPU. A compact model and portable runtime fit the local project resource policy and avoided a separate GPU toolchain and paid inference. Structured output constrains shape, category and size. This still allows content errors, as the real footage results show. [Model card and weights](https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF) · [llama.cpp server documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

The analyst calls typed LangChain tools for indexed frame lookup, mission summaries, event retrieval, zone state and claim validation. The deterministic router and configured model router share the same read-only tools. The model receives the question and bounded context. Actual records are used to render answers deterministically. The analyst exposes no SQL or command tools to a model.

The application runs with local assets after setup. Browser assets and API calls are same-origin and the optional model adapter is loopback-only. Interactive API documentation pages are disabled to remove their CDN dependency, and the machine-readable schema remains at `/openapi.json`. The prototype's unencrypted, unauthenticated local datastore and interface assume trusted local access. [Local runtime and privacy audit](../artifacts/local_audit.json)

Caption-only retrieval offers simple inspection but loses explicit coverage and conflates absent detections with negative evidence. Full 3D reconstruction and vector search add setup and operational cost beyond the prototype's named-zone workload. SQLite supports query filters directly and keeps reproducibility within a single local application. A larger model might improve aerial perception. That hypothesis requires a separate controlled comparison.

## Evaluation methodology and results

PatrolBench uses 23 synthetic challenges with separately authored inputs and expected outcomes, including time-gap episode splits, contradicted claims and cross-viewpoint conflicts. The latest-observation baseline treats uncertain observations as non-detections and counts positive records as episodes. Alert metrics are inapplicable to this baseline because it has no alert logic. The quality-blind ablation keeps the full system and resets quality to 1.0. The full system uses the original qualities, observation memory, contracts, persisted episodes and alerts. The comparison records `SUPPORTED`, `INSUFFICIENT` and `CONTRADICTED` as distinct outcomes. [Evaluation specification](TESTS.md) · [Raw PatrolBench output](../artifacts/benchmark.json)

The following table summarizes the final verified comparison.

| Variant | Unsupported claims | Supported recall | Exact states | Episode count MAE |
| --- | ---: | ---: | ---: | ---: |
| Latest observation | 14/17 | 6/6 | 16/23 | 0.78 |
| Quality blind | 2/17 | 6/6 | 22/23 | 0.04 |
| Full system | 0/17 | 6/6 | 23/23 | 0.00 |

In order of supported, insufficient and contradicted, the response counts were 20/3/0 for the latest-observation baseline, 8/14/1 for the quality-blind ablation and 6/16/1 for the full system. Each variant covered the same six supportable claims. The full system detected both labeled simulated alerts with zero false alerts and resolved all six cited evidence links. The quality-blind variant detected both and raised one extra alert. These results apply to the authored challenge cases.

The index experiment used three independent database trials per scale, a prepared bulk insert in one SQLite transaction and ten repeats of each query per trial. The final run passed all 360 predeclared retrieval checks. At 50,000 frames and one observation per frame, the database occupied 23,425,024 bytes excluding the temporary WAL. The median bulk insert took 335.67 ms and the maximum p95 across measured query types was 2.95 ms. The bulk transaction excludes OpenCV decode, model inference, event construction and per-frame replay transaction overhead. [Raw timing samples and method](../artifacts/benchmark.json)

The core integration smoke replayed patrol A through the API and indexed 12 frames. Both gate and obstruction alerts were visible before replay completed. Four consecutive garage truck observations yielded one truck episode. A LangChain frame lookup returned the four indexed truck frames with observation evidence IDs. The final test suite passed 58 tests in 12.47 seconds. Chrome exercised the simulation, incident display, search, analyst and cached video summary at desktop and narrow sizes. [Execution checkpoint](../STATUS.md)

### Genuine aerial vision

The public original is *Drone flight over park.webm*, by ThePlatypusofDoom, under CC BY-SA 4.0. OpenCV supplied five 1280 by 720 source frames sampled at 0, 7, 14, 21 and 28 seconds. The adapter can downsize large frames before HTTP transport. All five responses validated against the output schema. The median measured adapter latency was 14.03 seconds, with observations ranging from 11.34 to 15.86 seconds. The run took 71.49 seconds including local process startup and clip processing. These values come from a single CPU smoke run. [Footage and attribution](https://commons.wikimedia.org/wiki/File:Drone_flight_over_park.webm) · [Raw VLM output](../artifacts/vlm_smoke.json)

The first three captions described visible grass or a building by water at a coarse scene level. The 21-second caption introduced an unsupported person in fog, and the 28-second caption repeated an unsupported fire and obstruction account on blurred imagery. In a single Codex visual review of the five sampled frames, three captions identified the main scene without material unsupported security details. The candidate's visual review remains pending. These outputs demonstrate why schema validation and empirical semantic checks address different risks. This small public aerial sample is insufficient to estimate property-event detector accuracy. The clip lacks a calibrated property-zone mapping, so its captions cannot trigger mapped property alerts. [Visual review and labels](../artifacts/vlm_visual_review.json)

The historical cache preserves all five prior outputs so the failure cases remain visible. In the final live audit, the system indexed 664 frames. It made three VLM calls, deferred two blurred scheduled samples as `SKIPPED_QUALITY` and indexed 659 unscheduled frames. Per-call latency was 11.68 to 15.56 seconds, with 40.79 seconds in cumulative adapter calls versus 68.11 seconds across the five prior calls. The live replay took 50.39 seconds. Two of the three returned captions met the same visual review criteria used for the prior 3-of-5 result. One admitted frame yielded an unsupported person description. This repeated sample establishes observed behavior on one clip and model, with no claim of general caption improvement. [Local runtime audit](../artifacts/local_audit.json) · [Final visual review](../artifacts/local_visual_review.json)

All six controlled image-quality variants matched the expected gate result. The variant containing a tiny ambiguous mark still qualified as adequate imagery, illustrating that the heuristic cannot establish object recognizability. In a separate public photograph of a yellow road boom, the generic model response failed schema validation. A focused prompt produced a correct structured obstruction observation and a caption containing only the word `PRESENT`. With simulated zone telemetry, the one independent capture supported a presence claim and one episode. It triggered zero alerts because the rule requires consecutive evidence. [Controlled photograph and attribution](https://commons.wikimedia.org/wiki/File:ClosedRoad.jpg) · [Controlled result](../artifacts/local_audit.json)

The local audit measured 8,347,373,568 available bytes before model load, a 605,671,424-byte model peak working set and a 199,909,376-byte Python peak working set. The Python socket guard logged 25 loopback socket events and zero non-loopback attempts. Sampled model connections were loopback-only. The audit used no external model provider. [Local runtime audit](../artifacts/local_audit.json)

### Genuine analyst and verification

The offline analyst was exercised using installed LangChain structured tools. The initial local-model experiment used a full query schema. It called the expected tool for one of four prompts and invented fields such as an event ID. The revised router asks the model for an action only. It invoked the expected tool in genuine model routing mode for three of four prompts. The remaining recommendation was handled through deterministic routing, with the disagreement recorded. Answers and all query filters were grounded in synthetic patrol A. These four examples verify invocation and fallback behavior. A larger independent intent corpus would be needed to estimate reliability. [Initial routing results](../artifacts/analyst_initial.json) · [Revised routing results](../artifacts/analyst_smoke.json)

## Demonstration

Record the real clip replay and open an analyzed frame. Show genuine provenance and any skipped frames. In simulation, replay the overnight and obstruction incidents and inspect evidence before playback ends. Walk through the A-to-D changes in the garage record and retrieve an earlier state using **As of**. Show a mission summary, a recommendation, an evidence-checked state answer and a conversational follow-up. End with the measured PatrolBench comparison and scalability artifacts. The candidate records the narration and supplies the verified viewing links. [Candidate walkthrough](CANDIDATE_WALKTHROUGH.md) · [Recording script](DEMO.md) · [Submission checklist](SUBMISSION.md)

## AI-assisted engineering

Codex used the supplied project specification and ran specialized development tasks for observation contracts, vision and analyst integration, the dashboard, independent QA, review and documentation. The coordinator managed dependency installation, integration and local model runs. Review reproduced edge cases involving timestamp semantics and malformed analyst context. The development log also records a subsequent verification and refinement pass that the candidate identifies as Antigravity-assisted. That pass added three PatrolBench cases, checked derived-frame suppression, guarded modeled and derived frame handling, corrected analyst routing cases and regenerated the report. The repository log and corresponding artifacts support the changes and verification results. Attribution of the assistant behind that pass comes from the candidate. Candidate review and narration remain external deliverables. [AI-assisted development log](../AI_LOG.md)

## Limitations and future work

- The synthetic corpus verifies encoded behavior under authored cases. It cannot estimate operational outcomes from real security deployments.
- Nominal clip frame offsets and fixture telemetry are adequate for replay. Calibrated camera footprints, viewpoint comparability, and true synchronized mission telemetry would be required for deployment.
- The small CPU VLM is slow relative to native video frame rates and can hallucinate details. A controlled evaluation of on-device model choices, blur gates and sampling policies would test improvements on representative, independently annotated footage.
- The application has one local replay worker and stores frame metadata rather than video payloads. More extensive workloads need evaluation of sustained ingestion, contention, long histories and richer property mappings.
- Alert handling is an operator workflow. The application has no identity recognition or autonomous enforcement.

## Reproduction and references

The reference run used Windows 11, Python 3.12.10, SQLite 3.49.1 and eight logical CPUs. Preflight measured 15.53 GiB installed physical memory visible to Windows and 7.11 GiB available. Run the setup, replay, test, benchmark and model commands in the README. The real clip and model files are acquired separately through the documented asset script. Inspect artifact provenance before comparing runs. [Reproduction guide](../README.md) · [Dependency attribution](ATTRIBUTION.md)
