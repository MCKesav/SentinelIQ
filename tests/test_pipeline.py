from dataclasses import replace
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from app.db import Store
from app.ingest import Telemetry, TelemetryIndex, simulation, simulation_frames
from app.main import create_app


def await_status(client, predicate, timeout=6):
    until = monotonic() + timeout
    while monotonic() <= until:
        status = client.get("/api/replay/status").json()
        if status["state"] == "FAILED":
            pytest.fail(str(status))
        if predicate(status):
            return status
        sleep(0.025)
    pytest.fail(f"Replay predicate timed out with {status}")


def run(client, fixture="patrol-a", speed=100):
    assert client.post("/api/replay/start", json={"fixture_id": fixture, "speed": speed}).status_code == 202
    return await_status(client, lambda status: status["state"] == "COMPLETE")


def test_simulation_registers_alert_before_replay_finishes(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite", media=tmp_path / "missing.webm")) as client:
        started = client.post("/api/replay/start", json={"fixture_id": "patrol-a", "speed": 30})
        assert started.status_code == 202
        assert client.post("/api/replay/start", json={"fixture_id": "patrol-a"}).status_code == 409

        def alert_visible(status):
            return status["state"] == "RUNNING" and any(
                item["rule_id"] == "GATE_DWELL" for item in client.get("/api/alerts").json()
            )

        live = await_status(client, alert_visible)
        assert live["processed"] < live["total"]
        finished = await_status(client, lambda status: status["state"] == "COMPLETE")
        assert finished["mode"] == "SIMULATED" and finished["processed"] == 12
        alerts = client.get("/api/alerts", params={"mission_id": "patrol-a"}).json()
        assert {alert["rule_id"] for alert in alerts} == {"GATE_DWELL", "OBSTRUCTION"}
        for alert in alerts:
            assert alert["emission_ms"] >= 0 and alert["status"] == "REVIEW_REQUIRED"
            for evidence_id in alert["evidence_ids"]:
                frames = client.get("/api/frames", params={"evidence_id": evidence_id}).json()
                assert len(frames) == 1 and frames[0]["id"] in alert["frame_ids"]
        gate = next(alert for alert in alerts if alert["rule_id"] == "GATE_DWELL")
        assert len(gate["evidence_ids"]) == 4
        assert gate["timestamp_utc"] == "2026-11-29T19:01:10.000Z"
        frames = client.get("/api/frames", params={"mission_id": "patrol-a"}).json()
        assert [frame["frame_number"] for frame in reversed(frames)] == list(range(12))
        assert frames[0]["telemetry_quality"] == "OUT_OF_TOLERANCE" and frames[0]["zone"] is None
        assert frames[1]["telemetry_quality"] == "OUT_OF_TOLERANCE" and frames[1]["zone"] is None
        assert frames[0]["processed_utc"] != frames[0]["timestamp_utc"]
        events = client.get("/api/events", params={"category": "truck"}).json()
        assert len(events) == 1 and len(events[0]["frame_ids"]) == 4


def test_interrupted_replay_and_restart_preserve_index_and_deduplicate(tmp_path):
    db = tmp_path / "restart.sqlite"
    media = tmp_path / "missing.webm"
    with TestClient(create_app(db, media=media)) as client:
        assert client.post("/api/replay/start", json={"fixture_id": "patrol-a", "speed": 1}).status_code == 202
        await_status(client, lambda status: status["processed"] >= 1)
        assert client.post("/api/replay/stop").status_code == 200
        await_status(client, lambda status: status["state"] == "STOPPED")
        original = client.get("/api/frames").json()
        assert len(original) == 1
    with TestClient(create_app(db, media=media)) as client:
        assert client.get("/api/frames").json() == original
        run(client)
        frames, alerts = client.get("/api/frames").json(), client.get("/api/alerts").json()
        assert (len(frames), len(alerts)) == (12, 2)
        run(client)
        assert client.get("/api/frames").json() == frames
        assert client.get("/api/alerts").json() == alerts


def test_recurring_patrol_memory_and_historical_comparisons(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite", media=tmp_path / "missing.webm")) as client:
        def current():
            return client.get("/api/zones", params={"zone": "garage", "category": "truck"}).json()[0]

        run(client)
        starting = current()
        assert starting["state"] == "PRESENT"
        run(client, "patrol-b")
        obscured = current()
        assert obscured["state"] == "UNKNOWN"
        assert obscured["last_confirmed_evidence_ids"] == starting["evidence_ids"]
        run(client, "patrol-c")
        assert current()["state"] == "NOT_DETECTED"
        run(client, "patrol-d")
        assert current()["state"] == "PRESENT"
        historical = client.get("/api/zones", params={"zone": "garage", "as_of": "2026-11-30T16:00:00Z"}).json()[0]
        assert historical["state"] == "UNKNOWN"
        assert len(client.get("/api/events", params={"category": "truck"}).json()) == 2


def test_filters_pagination_and_allowlisted_media(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite", media=tmp_path / "missing.webm")) as client:
        run(client)
        filters = {"category": "truck", "zone": "garage", "start_utc": "2026-11-30T00:30:10+05:30"}
        result = client.get("/api/frames", params={**filters, "limit": 2}).json()
        assert [row["frame_number"] for row in result] == [3, 2]
        result = client.get("/api/frames", params={**filters, "limit": 2, "offset": 2}).json()
        assert [row["frame_number"] for row in result] == [1]
        assert client.get("/api/media/drone-park").status_code == 404
        assert client.post("/api/replay/start", json={"fixture_id": "../.git/config"}).status_code == 404
        assert client.post("/api/replay/start", json={"fixture_id": "patrol-a", "speed": 101}).status_code == 422
        assert "SentinelIQ" in client.get("/").text
        assert client.get("/static/console.js").status_code == 200


@pytest.mark.parametrize("url", [
    "/api/frames?limit=201", "/api/frames?offset=-1", "/api/frames?start_utc=2026-11-16",
    "/api/frames?start_utc=2026-11-17T00:00:00Z&end_utc=2026-11-16T00:00:00Z",
    "/api/frames?frame_id=9223372036854775808", "/api/frames?evidence_id=9223372036854775808",
    "/api/events?event_id=9223372036854775808",
])
def test_invalid_query_bounds_return_422(tmp_path, url):
    with TestClient(create_app(tmp_path / "test.sqlite", media=tmp_path / "missing.webm")) as client:
        assert client.get(url).status_code == 422


def test_nearest_telemetry_tolerance_and_missing_data():
    sample = Telemetry(1000, "gate", 10, "south")
    assert TelemetryIndex([]).nearest(0) == ("MISSING", None)
    index = TelemetryIndex([sample, Telemetry(2800, "garage", 11, "north")])
    assert index.nearest(500) == ("SYNCED_SIMULATED", sample)
    assert index.nearest(499) == ("OUT_OF_TOLERANCE", None)
    assert index.nearest(2799)[1].zone == "garage"


def test_store_rejects_mission_collision_and_nonmonotonic_frames(tmp_path):
    store = Store(tmp_path / "test.sqlite")
    source = simulation()
    patrol = source["patrols"][0]
    mission = {"id": patrol["id"], "mode": "SIMULATED", "start_utc": patrol["start_utc"],
               "timezone": source["timezone"], "source": "test"}
    store.register(mission)
    with pytest.raises(ValueError, match="different source"):
        store.register({**mission, "source": "changed"})
    first = next(simulation_frames(patrol))
    frame_id = store.append(mission, first)
    assert store.append(mission, first) == frame_id
    with pytest.raises(ValueError, match="monotonic"):
        store.append(mission, replace(first, frame_number=1, timestamp_utc="2026-11-29T18:59:59.000Z"))
    assert len(store.frames()) == 1
