# SentinelIQ candidate walkthrough

## A two-minute technical explanation

SentinelIQ helps an operator review what a drone patrol could establish. It joins observations with telemetry, indexes frames, groups repeated detections into episodes, and returns the evidence behind a conclusion. An obscured garage, a clear view with no truck detection, and a confirmed truck sighting have distinct meanings.

1. The simulator supplies timestamped captions, observations and telemetry. In video modes OpenCV decodes the clip and indexes each frame. Sparse scheduled samples may go to the local vision model. Bad image quality can cancel a scheduled model call while leaving the frame indexed.
2. SQLite keeps capture timestamps, processing timestamps, provenance and observation IDs. The source timestamp drives replay and evidence evaluation. The processing timestamp records when the index was written. The replay clock can be set explicitly in the console.
3. Mapped, adequate forward observations can form an episode if the category, mission, zone, viewpoint and source agree, indexed frames are consecutive, and the gap is within policy. A repeated delivery of the same frame keeps the same ID. A new payload for that identity is rejected.
4. Memory distinguishes observed, adequate non-detection, unknown, conflicting and stale. It preserves the last uncontested evidence even when the latest reading is unknown.
5. Rules and typed evidence contracts check observation IDs, capture time, quality and relevant provenance. Duration requires consecutive distinct frames. A change claim requires comparable samples. The grade is support under an explicit policy.
6. LangChain tools perform bounded, read-only retrieval and validation. The local LLM can help select a typed action. The deterministic parser supplies filters and provides fallback. The answer renderer uses retrieved results and does not execute captions.

The laptop runs SmolVLM2 on a local CPU through llama.cpp. Source media, database, transcripts and inference requests can stay on the machine after acquisition. The stack still needs protection in a deployment, including authentication, access controls, encryption, monitoring and retention rules. SentinelIQ is an independent prototype. [FlytBase AI-R product context](https://flytbase.com/ai-r)

## Rehearse the evidence

Use the [recording script](DEMO.md), with a fresh database for the take. Run the feature sequence before recording. Keep the simulation, cached inference and live model states visible whenever the source changes.

- **Patrol A.** Four garage truck observations form one episode. Open both incident evidence lists while the replay is processing. The gate rule detects continuous anonymous activity under a local-time policy. The obstruction rule requires two consecutive adequate readings and remains a human review prompt.
- **Patrol B/C/D.** Watch the garage state change from unknown to adequate non-detection and then observed. Use the replay clock to revisit B. Open the last confirmed evidence and explain why the blurred view leaves the status unresolved.
- **Analyst.** Select patrol A. Ask “Summarize this patrol,” “What should I do next?” and “Is there a truck at the garage?” Follow with “What about the driveway obstruction?” For a cross-patrol comparison use “Compare truck at garage between 2026-11-30T17:00:00Z and 2026-11-30T18:00:00Z” after C and D have been indexed.
- **Video.** Select the cached aerial clip for a quick replay, then open its summary and a sampled frame. Frame IDs, milliseconds and model provenance are indexed. Use the local audit command or live console mode to show on-demand inference. The park clip has no calibrated property mapping. Present any bounded controlled visual-to-event result from the measured artifact and label its simulated mapping.
- **Evaluation.** Open PatrolBench and its raw artifact. Explain the support and rejection counts, rule-bearing ablation and single-transaction SQLite test. Point to the separate visual review and to examples where the model added unsupported details.

## Questions to expect

| Question | Answer you can defend |
| --- | --- |
| Why SQLite? | It gives one local artifact with transactions, indexes and relational evidence references. It fits this single-worker prototype and bounded query workload. The tests do not measure write contention or distributed ingestion. |
| How do you prevent duplicates? | The mission/frame key identifies the delivery. A canonical fingerprint compares immutable input contents. A matching retry keeps the record; a conflicting retry raises an error. Older rows are checked against their stored values, with legacy unknown placeholders treated conservatively. |
| What makes a result uncertain? | The frame can be missing, unlocated or blurred. The model can withhold a hypothesis. Matching observations can disagree. A contract independently verifies whether the available evidence supports the claim. These are separate failure modes. |
| Can loitering identify a person? | The rule detects continuous anonymous scene activity under a configured observation policy. It cannot identify an individual or infer intent. |
| Does local inference run at video frame rate? | The pipeline indexes all metadata. It calls the model only on a small number of selected frames. The actual per-sample CPU latency and run duration are recorded separately from the simulated replay and database timings. |
| Does the quality gate guarantee accuracy? | Laplacian variance and mean brightness screen obvious blur or exposure failures. A tiny ambiguous subject can pass the whole-image test. A sharp image and a schema-valid response can still contain semantic errors. |
| Why no heavyweight cloud model? | The existing CPU model demonstrates offline-capable execution and a bounded workload. Its shortcomings are measured. The provider boundary leaves room for stronger authorized models if a representative evaluation justifies them. |
| How was scalability measured? | A prepared index workload inserts up to 50,000 frames and 50,000 observations in one SQLite transaction, then repeats bounded indexed reads with known answers. This excludes decode, inference and per-frame processing. |
| What does the benchmark establish? | It tests encoded decisions on 23 authored synthetic challenges with independent expected outcomes. It does not estimate operational precision or the frequency of abstention in real patrols. Only the full and quality-blind variants share alert rules. |
| What would you build next? | Collect representative synchronized property patrols, annotate quality and events independently, calibrate viewpoint coverage, and evaluate a stronger local perception model and sampling policy against the same labels. |

Before submission, review the measured artifacts yourself, add your details and recording link to the report, verify the recruiter email and deadline, record the demonstration in your own voice, and test the private repository and video permissions. [Submission checklist](SUBMISSION.md)
