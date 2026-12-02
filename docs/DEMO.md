# Candidate demo recording

Record the screen and your own narration. Hide unrelated windows, turn off notifications during the recording, and open the local console at 100% browser zoom. Use a fresh database so the alerts appear during the replay. Record the same repository revision that you submit.

```powershell
./scripts/Get-DemoAssets.ps1
$env:SENTINELIQ_DB = "$PWD/.tmp/demo-recording.sqlite"
./.venv/Scripts/python.exe -m uvicorn app.main:from_environment --factory --host 127.0.0.1 --port 8000
```

Choose a new database filename for another clean take. Open the console at http://127.0.0.1:8000/.

| Time | Show | Suggested narration |
| --- | --- | --- |
| 0:00–0:25 | Patrol console and its source selector | “SentinelIQ keeps a searchable record of what the drone saw and how well it could see. The operator can check the frames that support an alert or answer.” |
| 0:25–1:20 | Use **Drone video · cached genuine VLM**, inspect a caption and load its video summary | “OpenCV indexes every decoded frame. These five sampled descriptions came from a CPU model run on this licensed aerial clip. This replay uses cached output. The blurred frames produced unsupported details, and the clip has no calibrated property mapping.” |
| 1:20–2:20 | Run patrol A at 5×. Open alerts during the replay and inspect evidence | “This patrol uses simulated telemetry and captions. Four truck views produce one episode. The gate alert requires thirty seconds inside the local review window. Two adequate observations support the driveway obstruction alert. Both go to a human for review.” |
| 2:20–3:20 | Run B, C, D. Inspect historical garage states | “Blur makes patrol B unknown and preserves the last confirmed view. Patrol C reports an explicit non-detection under comparable coverage. Patrol D observes a truck again. These samples leave its identity and exact departure time unresolved.” |
| 3:20–4:20 | Select patrol A and ask for a summary, a recommendation, and current garage state | “The analyst invokes typed LangChain tools. It links answers to indexed observations and checks claims about presence or change. Follow-ups carry the selected subject and mission. The optional local model router was evaluated separately.” |
| 4:20–5:20 | Open **PatrolBench evaluation** and its raw artifact | “On twenty-three labeled synthetic challenges the proposed pipeline accepted zero of seventeen unsupported claims and all six supportable claims. The quality-blind variant accepted two unsupported claims. The index test scaled to fifty thousand frame and fifty thousand observation rows, with all 360 retrieval checks matching their expected IDs.” |
| 5:20–5:40 | Show the architecture in the report | “The design preserves observation quality and provenance from indexing through the evidence contract. These experiments used synthetic challenges and five aerial samples. A next step is independent validation on real property patrols with synchronized telemetry.” |

Suggested analyst questions in sequence:

1. Summarize this patrol
2. What should I do next?
3. Is there a truck at the garage?
4. What about the driveway obstruction?
5. Compare truck at garage between 2026-11-30T17:00:00Z and 2026-11-30T18:00:00Z

For a genuine live run, follow the README's CPU model instructions and select **Drone video · live VLM**. Allow time for the selected frames to complete. Show the actual live result and its provenance. The raw vision artifact records adapter latency.

Use the **Patrol summary** for the live mission to show the workload. In the recorded live audit, 664 frames were indexed, 659 were unscheduled, two failed the image-quality screen before inference, and three were analyzed. Two of the three descriptions passed the same human-visible scene check. One admitted sample added an unsupported person description. A repeat run can produce different captions. [Live audit](../artifacts/local_audit.json) · [Visual review](../artifacts/local_visual_review.json)

For the visual-to-event segment, show the `controlled_observation` object in the local audit. A yellow boom visibly spans a road in a licensed still image. The generic model output failed validation, and the focused local prompt gave a valid structured obstruction detection with a terse caption. A simulated driveway association joins that single source frame to one event and the supported presence claim. Open evidence ID 18 in the recorded trace. There are zero alerts because one independent capture cannot satisfy the consecutive-evidence rule. Keep this separate from the public aerial clip and from the simulated alert sequence. [Controlled image](https://commons.wikimedia.org/wiki/File:ClosedRoad.jpg)

Review the completed recording for audio, legible evidence links, correct mode labels, and absence of private material. Verify the private repository and recording link permissions. Confirm the deadline and submission channel directly from the recruitment email before sending anything. [Submission checklist](SUBMISSION.md)
