from datetime import datetime, timedelta

import pytest

from app.analyst import Analyst
from app.db import Store
from app.models import Frame, Observation, utc


def stamp(start, seconds):
    return utc(datetime.fromisoformat(start) + timedelta(seconds=seconds))


def register(store, mission_id, start, mode="SIMULATED"):
    mission = {
        "id": mission_id, "mode": mode, "source": "controlled regression fixture",
        "timezone": "Asia/Kolkata", "start_utc": start,
    }
    store.register(mission, [("gate", "person"), ("garage", "truck")])
    return mission


def append(store, mission, number, seconds, *, zone="gate", category="person", state="PRESENT"):
    frame = Frame(
        number, stamp(mission["start_utc"], seconds), seconds * 1000,
        zone=zone, viewpoint="fixed", quality=0.95, analysis_status="ANALYZED",
        source_kind="SIMULATED", telemetry_quality="SYNCED_SIMULATED",
        observations=(Observation(category, state),),
    )
    return store.append(mission, frame)


@pytest.mark.parametrize("case", ["midnight_boundary", "conflicting_prior"])
def test_gate_dwell_alert_uses_only_supported_in_window_suffix(tmp_path, case):
    store = Store(tmp_path / "alert.sqlite")
    midnight = "2026-11-30T18:30:00.000Z"
    start = stamp(midnight, -10) if case == "midnight_boundary" else midnight
    if case == "conflicting_prior":
        prior = register(store, "prior", stamp(midnight, -2))
        append(store, prior, 0, 0, state="NOT_DETECTED")
    mission = register(store, "overnight", start)
    frame_ids = [append(store, mission, i, i * 10) for i in range(4)]
    assert store.alerts(mission_id=mission["id"]) == []

    frame_ids.append(append(store, mission, 4, 40))
    alert, = store.alerts(mission_id=mission["id"])
    episode, = store.events(mission_id=mission["id"])
    assert alert["rule_id"] == "GATE_DWELL"
    assert alert["timestamp_utc"] == stamp(start, 40)
    assert episode["frame_ids"] == frame_ids
    assert alert["frame_ids"] == frame_ids[1:]
    assert store.validate({
        "kind": "duration", "zone": "gate", "category": "person", "mission_id": mission["id"],
        "evidence_ids": alert["evidence_ids"], "start_utc": stamp(start, 10),
        "end_utc": stamp(start, 40), "min_seconds": 30,
    })["status"] == "SUPPORTED"


def test_mapped_skipped_frame_records_unknown_preserving_confirmation(tmp_path):
    store = Store(tmp_path / "memory.sqlite")
    mission = register(store, "garage-patrol", "2026-11-17T16:00:00Z")
    original_id = append(store, mission, 0, 0, zone="garage", category="truck")
    before, = store.zones(zone="garage", category="truck")
    assert before["state"] == "PRESENT"
    skipped = Frame(1, stamp(mission["start_utc"], 10), 10000, zone="garage",
                    viewpoint="fixed", telemetry_quality="SYNCED_SIMULATED")
    skipped_id = store.append(mission, skipped)
    after, = store.zones(zone="garage", category="truck")
    skipped_row, = store.frames(frame_id=skipped_id)
    assert after["state"] == "UNKNOWN"
    assert after["last_confirmed_state"] == "PRESENT"
    assert after["last_confirmed_evidence_ids"] == before["evidence_ids"]
    assert store.frames(evidence_id=before["evidence_ids"][0])[0]["id"] == original_id
    assert skipped_row["analysis_status"] == "SKIPPED"
    assert skipped_row["observations"][0]["state"] == "UNKNOWN"
    assert skipped_row["observations"][0]["id"] in after["evidence_ids"]


def test_analyst_before_and_event_interval_bound_retrieval(tmp_path):
    store = Store(tmp_path / "chronology.sqlite")
    mission = register(store, "timed-patrol", "2026-11-17T16:00:00Z")
    frames = [
        append(store, mission, number, seconds, zone="garage", category="truck")
        for number, seconds in enumerate((0, 10, 60))
    ]
    analyst = Analyst(store)
    before = analyst.ask(
        "Search truck frames in garage before 2026-11-17T16:00:05Z", mission_id=mission["id"],
    )
    assert before["tools"] == ["search_frames"]
    assert [store.frames(evidence_id=i)[0]["id"] for i in before["evidence_ids"]] == frames[:1]

    interval = analyst.ask(
        "Show truck events in garage from 2026-11-17T16:00:05Z to 2026-11-17T16:00:30Z",
        mission_id=mission["id"],
    )
    assert interval["tools"] == ["get_event"]
    assert "1 event episode" in interval["answer"]
    assert [store.frames(evidence_id=i)[0]["id"] for i in interval["evidence_ids"]] == frames[:2]


def test_video_summary_links_model_sample_to_indexed_frame(tmp_path):
    store = Store(tmp_path / "video.sqlite")
    mission = register(store, "video", "2026-11-17T16:00:00Z", mode="CACHED_VLM")
    skipped = Frame(0, stamp(mission["start_utc"], 0), 0)
    modeled = Frame(
        1, stamp(mission["start_utc"], 1), 1000, caption="A test-double scene description.",
        quality=0.8, analysis_status="ANALYZED", source_kind="VLM", model_id="test-double",
        inference_mode="CACHED_VLM",
    )
    store.append(mission, skipped)
    frame_id = store.append(mission, modeled)
    summary = store.summary(mission["id"])
    sample, = summary["video_samples"]
    assert summary["frame_count"] == 2 and summary["analyzed_count"] == 1
    assert sample["frame_id"] == frame_id and sample["caption"] == modeled.caption
    assert sample["inference_mode"] == "CACHED_VLM" and sample["model_id"] == "test-double"
    answer = Analyst(store).ask("Summarize the patrol", mission_id=mission["id"])
    assert answer["tools"] == ["summarize_mission"]
    assert f"Frame {frame_id} at 1s" in answer["answer"] and modeled.caption in answer["answer"]
    assert summary["event_count"] == 0
