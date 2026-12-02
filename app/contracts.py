"""Deterministic contracts for observations. Evidence IDs refer to observation rows."""

from math import isfinite

from .memory import KNOWN_STATES, assess_history, utc


MAX_GAP_SECONDS = 12
COMMON_FIELDS = {"kind", "zone", "category", "mission_id", "start_utc", "end_utc", "evidence_ids"}


def _result(status, reason, ids=()):
    return {"status": status, "reason": reason, "evidence_ids": list(dict.fromkeys(ids))}


def _insufficient(reason, ids=()):
    return _result("INSUFFICIENT", reason, ids)


def _duration(selected, relevant, min_seconds, start, end):
    ids = [r.row["id"] for r in selected]
    if (type(min_seconds) not in (int, float) or min_seconds <= 0
            or (type(min_seconds) is float and not isfinite(min_seconds))):
        return _insufficient("Duration requires a finite positive min_seconds.")
    if len(selected) < 2:
        return _insufficient("Duration needs distinct captures over time.", ids)
    first, last = selected[0], selected[-1]
    if (start and first.when != start) or (end and last.when != end):
        return _insufficient("Evidence must cover the claimed duration endpoints.", ids)
    if (last.when - first.when).total_seconds() < min_seconds:
        return _insufficient("Evidence spans less than the claimed duration.", ids)

    # Check the full supplied history so that omitting an unfavorable citation
    # cannot hide a negative, an unusable observation or a viewpoint switch.
    for r in relevant:
        if r.row.get("mission_id") != first.row["mission_id"] or not first.when <= r.when <= last.when:
            continue
        if r.state == "NOT_DETECTED":
            return _result("CONTRADICTED", "An explicit negative interrupts the episode.", r.ids)
        if r.state != "PRESENT" or r.row["viewpoint"] != first.row["viewpoint"]:
            return _insufficient("Episode continuity is unresolved within the interval.", r.ids)
    for previous, current in zip(selected, selected[1:]):
        elapsed = (current.when - previous.when).total_seconds()
        if not 0 < elapsed <= MAX_GAP_SECONDS:
            return _insufficient("Capture spacing exceeds the continuity policy or is unordered.", ids)
        a, b = previous.row, current.row
        if type(a.get("frame_number")) is not int or type(b.get("frame_number")) is not int:
            return _insufficient("Episode frame sequence is unavailable.", ids)
        if b["frame_number"] != a["frame_number"] + 1 or b["frame_id"] == a["frame_id"]:
            return _insufficient("Duration requires consecutive distinct indexed frames.", ids)
    return _result("SUPPORTED", "Consecutive positive samples support the episode duration under the gap policy.", ids)


def validate_claim(claim, rows):
    """Validate a typed historical claim against complete rows for its zone/category.

    Presence and absence describe detections in cited views. Duration describes
    sampled continuity. Change compares two explicitly cited observations in
    chronological order, including comparisons across missions of the same source.
    """
    if not isinstance(claim, dict):
        return _insufficient("A structured claim is required.")
    kind = claim.get("kind")
    if kind not in ("presence", "absence", "duration", "change"):
        return _insufficient("Unsupported claim kind.")
    allowed = COMMON_FIELDS | ({"min_seconds"} if kind == "duration" else set())
    if claim.keys() - allowed:
        return _insufficient("Unsupported claim field.")
    for key in ("zone", "category"):
        if not isinstance(claim.get(key), str) or not claim[key].strip():
            return _insufficient("A specific zone and category are required.")
    mission = claim.get("mission_id")
    if mission is not None and (not isinstance(mission, str) or not mission.strip()):
        return _insufficient("Invalid mission identifier.")
    ids = claim.get("evidence_ids")
    if not isinstance(ids, (list, tuple)) or not ids or any(type(i) is not int or i <= 0 for i in ids):
        return _insufficient("Citations must be positive integer observation IDs.")
    if len(ids) != len(set(ids)):
        return _insufficient("Repeated citations cannot provide independent evidence.")
    try:
        start = utc(claim["start_utc"]) if claim.get("start_utc") is not None else None
        end = utc(claim["end_utc"]) if claim.get("end_utc") is not None else None
        if start and end and start > end:
            return _insufficient("Invalid claim interval.")
        relevant = assess_history(r for r in rows
                                  if r.get("zone") == claim["zone"] and r.get("category") == claim["category"])
        index = {r.row["id"]: r for r in relevant}
        if len(index) != len(relevant):
            return _insufficient("Observation identifiers are ambiguous.")
        selected = [index[i] for i in ids]
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return _insufficient("Evidence is missing, malformed or outside the requested zone/category.")

    for r in selected:
        if type(r.row.get("frame_id")) is not int or r.row["frame_id"] <= 0:
            return _insufficient("Evidence lacks an indexed frame.")
        if mission is not None and r.row.get("mission_id") != mission:
            return _insufficient("A cited observation belongs to a different mission.")
        if (start and r.when < start) or (end and r.when > end):
            return _insufficient("Evidence falls outside the requested interval.")
        if r.state not in KNOWN_STATES:
            return _insufficient(r.reason, r.ids)
    if len({r.row["source_kind"] for r in selected}) != 1:
        return _insufficient("The cited observations have incompatible provenance.", ids)
    if len({r.row["viewpoint"] for r in selected}) != 1:
        return _insufficient("The cited observations cover different viewpoints.", ids)
    if kind != "change" and len({r.row["mission_id"] for r in selected}) != 1:
        return _insufficient("This claim requires evidence from one mission.", ids)

    if kind == "duration":
        return _duration(selected, relevant, claim.get("min_seconds"), start, end)
    if kind == "change":
        if len(selected) != 2 or selected[0].when >= selected[1].when:
            return _insufficient("Change requires two time-ordered samples.", ids)
        if selected[0].row["frame_id"] == selected[1].row["frame_id"]:
            return _insufficient("Change requires two distinct frames.", ids)
        if selected[0].state == selected[1].state:
            return _result("CONTRADICTED", "The two observed states agree.", ids)
        return _result("SUPPORTED", "The comparable sampled views differ in detection state.", ids)

    expected = "PRESENT" if kind == "presence" else "NOT_DETECTED"
    for r in selected:
        if r.state != expected:
            return _result("CONTRADICTED", "Cited observation reports the opposite detection state.", r.ids)
    return _result("SUPPORTED", selected[-1].reason, ids)
