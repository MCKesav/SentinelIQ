from datetime import datetime, timedelta

import pytest

from app.contracts import validate_claim
from app.memory import memory_state

START = datetime.fromisoformat("2026-11-16T12:00:00+00:00")


def timestamp(seconds):
    return (START + timedelta(seconds=seconds)).isoformat()


def observed(number, seconds, *, state="PRESENT", quality=0.9, viewpoint="north", **fields):
    return {
        "id": number, "frame_id": number, "mission_id": "test", "frame_number": number - 1,
        "zone": "garage", "viewpoint": viewpoint, "category": "truck",
        "source_kind": "SIMULATED", "state": state, "quality": quality,
        "analysis_status": "ANALYZED", "telemetry_quality": "SYNCED_SIMULATED",
        "mission_mode": "SIMULATED",
        "timestamp_utc": timestamp(seconds), **fields,
    }


def claim(kind, evidence_ids, **fields):
    return {"kind": kind, "zone": "garage", "category": "truck", "evidence_ids": evidence_ids, **fields}


def test_unknown_and_stale_keep_last_confirmed_evidence():
    initial = observed(1, 0)
    blurry = observed(2, 8, state="NOT_DETECTED", quality=0.25)
    future = observed(3, 1000, state="NOT_DETECTED")
    rows = [future, blurry, initial]
    early = memory_state(rows, as_of=timestamp(8))
    assert early["state"] == "UNKNOWN"
    assert early["last_confirmed_state"] == "PRESENT"
    assert early["last_confirmed_evidence_ids"] == [1]
    assert early["evidence_ids"] == [2]
    expired = memory_state(rows, as_of=timestamp(24), ttl_seconds=15)
    assert expired["state"] == "STALE" and expired["last_confirmed_evidence_ids"] == [1]


def test_comparable_conflict_preserves_prior_even_if_citations_omit_conflict():
    rows = [observed(1, 0), observed(2, 20), observed(3, 23, state="NOT_DETECTED")]
    state = memory_state(rows, as_of=timestamp(23))
    assert state["state"] == "CONFLICTING"
    assert state["evidence_ids"] == [2, 3]
    assert state["last_confirmed_evidence_ids"] == [1]
    assert validate_claim(claim("presence", [2]), rows)["status"] == "INSUFFICIENT"


@pytest.mark.parametrize("fields", [
    {"zone": None}, {"viewpoint": ""}, {"source_kind": "DERIVED"}, {"quality": float("nan")},
])
def test_inadequate_provenance_or_telemetry_cannot_confirm(fields):
    rows = [observed(1, 0, **fields)]
    assert memory_state(rows, as_of=timestamp(0))["state"] == "UNKNOWN"
    assert validate_claim(claim("presence", [1]), rows)["status"] == "INSUFFICIENT"


def test_clear_nondetection_and_cross_patrol_change_retain_scope():
    rows = [observed(1, 0), observed(2, 100, state="NOT_DETECTED", mission_id="next")]
    assert memory_state(rows, as_of=timestamp(100))["state"] == "NOT_DETECTED"
    assert validate_claim(claim("absence", [2]), rows)["status"] == "SUPPORTED"
    assert validate_claim(claim("change", [1, 2]), rows)["status"] == "SUPPORTED"
    assert validate_claim(claim("change", [2, 1]), rows)["status"] == "INSUFFICIENT"
    changed_view = {**rows[1], "viewpoint": "west"}
    assert memory_state([rows[0], changed_view], as_of=timestamp(100))["state"] == "UNKNOWN"
    assert validate_claim(claim("change", [1, 2]), [rows[0], changed_view])["status"] == "INSUFFICIENT"


@pytest.mark.parametrize("overrides", [
    {"evidence_ids": [99]}, {"evidence_ids": [True]}, {"evidence_ids": [1, 1]},
    {"zone": "gate"}, {"category": "person"}, {"mission_id": "other"},
    {"start_utc": "2026-11-16T12:00:00"}, {"start_utc": timestamp(2)}, {"arbitrary": "field"},
])
def test_reject_missing_or_mismatched_evidence(overrides):
    assert validate_claim({**claim("presence", [1]), **overrides}, [observed(1, 0)])["status"] == "INSUFFICIENT"


def test_explicit_opposite_observation_contradicts_presence():
    assert validate_claim(claim("presence", [1]), [observed(1, 0, state="NOT_DETECTED")])["status"] == "CONTRADICTED"


def test_duration_requires_distinct_consecutive_frames_and_full_history():
    rows = [observed(i, (i - 1) * 10) for i in range(1, 5)]
    requested = claim("duration", [1, 2, 3, 4], min_seconds=30, start_utc=timestamp(0), end_utc=timestamp(30))
    assert validate_claim(requested, rows)["status"] == "SUPPORTED"
    assert validate_claim(requested, [rows[0], rows[1], {**rows[2], "frame_id": 2}, rows[3]])["status"] == "INSUFFICIENT"
    assert validate_claim({**requested, "evidence_ids": [1, 2, 4]},
                          [rows[0], rows[1], {**rows[2], "state": "UNKNOWN"}, rows[3]])["status"] == "INSUFFICIENT"
    assert validate_claim({**requested, "min_seconds": 31}, rows)["status"] == "INSUFFICIENT"
