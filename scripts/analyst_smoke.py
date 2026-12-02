"""Verify a genuine local model route through tools against synthetic patrol data."""

import json
from pathlib import Path
from time import perf_counter

from app.analyst import Analyst, LocalChatModel
from app.db import Store
from app.ingest import ROOT, simulation, simulation_frames
from app.models import now_utc, utc
from scripts.vlm_smoke import MODEL_ID, local_server


def main():
    directory = ROOT / "artifacts"
    store = Store(ROOT / ".tmp" / "analyst-smoke.sqlite")
    fixture = simulation()
    patrol = fixture["patrols"][0]
    mission = dict(id=patrol["id"], start_utc=utc(patrol["start_utc"]),
                   mode="SIMULATED", timezone=fixture["timezone"], source=patrol["label"])
    store.register(mission, [("garage", "truck")])
    for frame in simulation_frames(patrol):
        store.append(mission, frame)

    cases = [
        ("Summarize this patrol", "summarize_mission"),
        ("Show the current status of truck at garage", "get_zone_state"),
        ("Show the frames of the truck in the garage", "search_frames"),
        ("What should I do next?", "summarize_mission"),
    ]
    answers = []
    port = 18765
    with local_server(port, directory / "analyst_smoke.server.log") as runtime:
        analyst = Analyst(store, LocalChatModel(f"http://127.0.0.1:{port}", MODEL_ID))
        for question, expected in cases:
            started = perf_counter()
            result = analyst.ask(question, mission_id=mission["id"])
            answers.append({"question": question, "expected_tool": expected,
                            "expected_tool_called": expected in result["tools"],
                            "elapsed_ms": (perf_counter() - started) * 1000, **result})
            print(question, result["mode"], result["tools"], flush=True)
    payload = {
        "status": "ACTUAL", "timestamp_utc": now_utc(), "model_id": MODEL_ID,
        "retrieval_provenance": "SIMULATED", **runtime, "cases": answers,
    }
    Path(directory / "analyst_smoke.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if not any(row["mode"] == "LLM_ROUTED_LANGCHAIN" and row["expected_tool_called"] for row in answers):
        raise SystemExit("No genuine route called the expected LangChain tool. See the artifact.")


if __name__ == "__main__":
    main()
