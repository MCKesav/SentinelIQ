# Submission and report checklist

Source: candidate assignment requirements, paraphrased. Keep original PDF private. The report is important; reserve time. Scoring: correctness/model performance 25%, reasoning/scalability 25%, experimentation/innovation 30%, documentation/code quality 20%. No explicit deadline in PDF; use candidate's actual deadline.

- [ ] Private GitHub repo: source, VLM adapter/scripts, LangChain code, context management, tests. Invite assignments@flytbase.com (candidate handles; verify access/invite status). Do not publish publicly.
- [ ] README: prerequisites, exact tested commands for Windows and optionally Unix, simulation run, actual VLM setup, model selection and fallback, API/UI, test/benchmark commands, architecture/design decisions, AI usage, limitations. Fresh clone smoke test; no secrets/weights/DB committed.
- [ ] Feature spec (three requirements in PRODUCT.md), architecture diagram (Mermaid plus export/screenshot if possible), QA/test documentation and raw actual evaluation artifacts.
- [ ] PDF report (use REPORT_TEMPLATE.md, fill from actual evidence, export locally via Word/browser print or other available tool; review rendered PDF). Assumptions, why models/tools chosen, results, examples, failure modes, scalability, future work, AI-assisted process, links to demos. Avoid claiming unrun features.
- [ ] Narrated screen recordings with candidate's own voice: real video processing and captions; context summaries and agent recommendations/Q&A; scalability/benchmark and innovative observation states/contracts. One combined video with clear chapter times plus separate clips if necessary to satisfy each goal. Test playback/audio; no secrets visible. Upload privately/viewable to evaluator and verify viewing rights.
- [ ] Submission email/form per actual recruiter instruction, repo URL, PDF, video links and access. Candidate sends; no automatic external actions.

## Suggested demo sequence (4–6 min, actual results only)
0:00 problem and hypothesis; 0:25 real VLM clip + telemetry explicitly simulated; 1:15 three patrol states and duplicate episode handling; 2:15 deterministic alert with evidence and query; 3:00 benchmark and scalability results; 4:15 architecture, AI assistance, limitations. If real model blocked, say so and show adapter/fixture separately. Candidate must be able to explain schema, contract checks, latency and baseline fairness without Codex.

## Prepared locally

- [Report PDF](report.pdf) and [architecture diagrams](design.md)
- [Recording sequence and personal voiceover script](DEMO.md)
- [Candidate walkthrough and interview preparation](CANDIDATE_WALKTHROUGH.md)
- [Installation and launch commands](../README.md)
- [Checkpoint and measured execution evidence](../STATUS.md)

The public real clip has no synchronized property telemetry. Patrol A supplies the simulated telemetry demonstration. Candidate review, narration, recruitment-email verification, private repository access and submission remain manual.
