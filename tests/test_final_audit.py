import json
from dataclasses import replace
from hashlib import sha256

import numpy as np
import pytest

from app.db import Store
from app.ingest import public_cache, video_frames
from app.models import Frame, Observation

START = "2026-11-16T19:00:00.000Z"


def mission(mode="SIMULATED"):
    return dict(id="audit", mode=mode, start_utc=START, timezone="UTC", source="Audit fixture")


def direct(number=0, **fields):
    values = dict(zone="driveway", viewpoint="fixture-front", quality=.9,
                  source_kind="SIMULATED", analysis_status="ANALYZED", telemetry_quality="SYNCED_SIMULATED",
                  observations=(Observation("obstruction", "PRESENT", {"color": "gray"}),))
    stamp = START.replace("00.000Z", f"{number * 10:02d}.000Z")
    return Frame(number, stamp, number * 10_000, **(values | fields))


def test_identical_and_conflicting_duplicate_frame_payloads(tmp_path):
    store = Store(tmp_path / "audit.sqlite")
    source = mission()
    store.register(source)
    recorded = direct(caption="Original capture")
    frame_id = store.append(source, recorded)
    assert store.append(source, recorded) == frame_id
    for changed in (replace(recorded, caption="Other capture"),
                    replace(recorded, observations=(Observation("obstruction", "NOT_DETECTED"),)),
                    replace(recorded, observations=(Observation("obstruction", "PRESENT", {"color": "orange"}),))):
        with pytest.raises(ValueError, match="immutable content"):
            store.append(source, changed)
    saved, = store.frames()
    assert saved["caption"] == recorded.caption
    assert saved["observations"][0]["attributes"] == {"color": "gray"}
    assert len(store.events()) == 1 and not store.alerts()


@pytest.mark.parametrize(("mode", "fields"), [
    ("SIMULATED", {"analysis_status": "FAILED"}),
    ("SIMULATED", {"telemetry_quality": "MISSING"}),
    ("SIMULATED", {"source_kind": "DERIVED"}),
    ("VIDEO_OFFLINE", {"source_kind": "VLM", "model_id": "test-double", "inference_mode": "LIVE_VLM"}),
    ("LIVE_VLM", {"source_kind": "VLM", "inference_mode": "LIVE_VLM"}),
])
def test_incomplete_provenance_cannot_support_state_event_or_contract(tmp_path, mode, fields):
    store = Store(tmp_path / "audit.sqlite")
    source = mission(mode)
    store.register(source)
    for number in (0, 1):
        store.append(source, direct(number, **fields))
    assert store.zones()[0]["state"] == "UNKNOWN"
    assert store.zones()[0]["clock_basis"] == "LATEST_SOURCE_TIME"
    assert store.zones(as_of=START)[0]["clock_basis"] == "EXPLICIT_AS_OF"
    assert not store.alerts() and not store.events()
    citation = store.frames()[0]["observations"][0]["id"]
    claim = dict(kind="presence", zone="driveway", category="obstruction", evidence_ids=[citation])
    assert store.validate(claim)["status"] == "INSUFFICIENT"


def test_gate_rule_uses_registered_mission_timezone(tmp_path):
    store = Store(tmp_path / "audit.sqlite")
    source = mission()
    store.register(source)
    for number in range(4):
        store.append(source | {"timezone": "Asia/Kolkata"},
                     direct(number, zone="gate", observations=(Observation("person", "PRESENT"),)))
    assert len(store.events()) == 1 and not store.alerts()


def test_live_skips_inadequate_image_before_inference(monkeypatch):
    image = np.full((24, 32, 3), 100, dtype=np.uint8)
    monkeypatch.setattr("app.ingest.video_images", lambda _: iter(((0, 0, 20, image),)))

    class NoCall:
        def describe_safe(self, _):
            pytest.fail("A model invocation should be blocked for an untextured image")

    frame, = video_frames("placeholder", START, adapter=NoCall())
    assert frame.analysis_status == "SKIPPED_QUALITY" and frame.source_kind == "DERIVED"
    assert not frame.observations and frame.caption is None and frame.inference_ms is None


def test_cache_rejects_simulated_provenance_and_duplicate_frames(tmp_path):
    media = tmp_path / "fixture.bin"
    media.write_bytes(b"fixture data")
    artifact = tmp_path / "cache.json"
    sample = {
        "frame_number": 0, "offset_ms": 0, "analysis_status": "ANALYZED",
        "source_kind": "VLM", "model_id": "test-double", "inference_ms": 1,
        "raw_output": '{"caption":"Sample caption","observations":[]}',
    }
    verified = {"status": "ACTUAL", "media_sha256": sha256(media.read_bytes()).hexdigest(),
                "model_sha256": "a" * 64, "projector_sha256": "b" * 64, "samples": [sample]}
    artifact.write_text(json.dumps(verified), encoding="utf-8")
    assert public_cache(media, artifact)[0]["source_offset_ms"] == 0
    for invalid in (verified | {"status": "SIMULATED"},
                    verified | {"samples": [sample | {"source_kind": "SIMULATED"}]},
                    verified | {"samples": [sample, sample]}):
        artifact.write_text(json.dumps(invalid), encoding="utf-8")
        assert public_cache(media, artifact) == {}
