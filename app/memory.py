"""Historical state of one zone/category, reconstructed from source-time observations."""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite

from .models import direct_evidence


MIN_QUALITY = 0.70
CONFLICT_SECONDS = 5
KNOWN_STATES = ("PRESENT", "NOT_DETECTED")


def utc(value):
    """Accept explicit offsets and normalize to UTC. Never infer the host timezone."""
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(parsed, datetime) or parsed.utcoffset() is None:
        raise ValueError("A timezone-aware timestamp is required.")
    return parsed.astimezone(timezone.utc)


def _utc_text(value):
    return value.isoformat().replace("+00:00", "Z")


def _label(value):
    return isinstance(value, str) and bool(value.strip())


def _nonnegative(value):
    return (type(value) is int or (type(value) is float and isfinite(value))) and value >= 0


@dataclass
class Reading:
    row: dict
    when: datetime
    state: str
    reason: str
    ids: list[int]


def _reading(row, when):
    state = row.get("state")
    quality = row.get("quality")
    if not direct_evidence(**{key: row.get(key) for key in (
        "source_kind", "analysis_status", "telemetry_quality", "mission_mode", "model_id", "inference_mode",
    )}):
        reason = "Direct analysis provenance or telemetry association is unavailable."
    elif not all(_label(row.get(key)) for key in ("zone", "category", "mission_id", "viewpoint")):
        reason = "Zone, category, mission or camera coverage is unknown."
    elif not _nonnegative(quality) or not MIN_QUALITY <= quality <= 1:
        reason = "Observation quality is inadequate."
    elif state == "PRESENT":
        return Reading(row, when, state, "Positive detection in the observed view.", [row["id"]])
    elif state == "NOT_DETECTED":
        return Reading(row, when, state, "Explicit negative in an adequately observed view.", [row["id"]])
    else:
        reason = "Frame has no decisive observation for this category."
    return Reading(row, when, "UNKNOWN", reason, [row["id"]])


def assess_history(rows, *, as_of=None, conflict_seconds=CONFLICT_SECONDS):
    """Assess a single subject. An opposing report may challenge either side of a pair."""
    if not _nonnegative(conflict_seconds):
        raise ValueError("Conflict window must be finite and nonnegative.")
    cutoff = utc(as_of) if as_of is not None else None
    readings = []
    for row in rows:
        when = utc(row["timestamp_utc"])
        if cutoff is None or when <= cutoff:
            readings.append(_reading(row, when))
    readings.sort(key=lambda r: (r.when, r.row["id"]))

    groups = defaultdict(list)
    for r in readings:
        if r.state in KNOWN_STATES:
            key = (r.row["source_kind"], r.row["viewpoint"], r.state)
            groups[key].append((r.when, r.row["id"]))

    # Compare only views from the same evidence domain. A stable positive from a
    # new camera view may establish a new reference for later negative checks.
    reference_views = {}
    for r in readings:
        if r.state not in KNOWN_STATES:
            continue
        source, view = r.row["source_kind"], r.row["viewpoint"]
        opposite = "NOT_DETECTED" if r.state == "PRESENT" else "PRESENT"
        others = groups.get((source, view, opposite), [])
        i = bisect_left(others, (r.when,))
        for when, observation_id in others[max(0, i - 1):i + 1]:
            if abs((when - r.when).total_seconds()) <= conflict_seconds:
                r.state = "CONFLICTING"
                r.ids = sorted([r.row["id"], observation_id])
                r.reason = "Comparable observations disagree within the conflict window."
                break
        if r.state == "NOT_DETECTED" and reference_views.get(source, view) != view:
            r.state = "UNKNOWN"
            r.reason = "The negative observation covers a different viewpoint."
        if r.state in KNOWN_STATES:
            reference_views[source] = view
    return readings


def memory_state(rows, *, as_of, ttl_seconds=86400, conflict_seconds=CONFLICT_SECONDS):
    """Return as-of state plus the most recent uncontested confirmation and its citations."""
    now = utc(as_of)
    if not _nonnegative(ttl_seconds):
        raise ValueError("TTL must be finite and nonnegative.")
    result = {
        "state": "UNKNOWN", "zone": None, "category": None, "updated_at": None,
        "source_kind": None, "mission_id": None, "viewpoint": None,
        "as_of": _utc_text(now), "evidence_ids": [], "last_confirmed_at": None,
        "last_confirmed_state": None, "last_confirmed_evidence_ids": [],
        "last_confirmed_source_kind": None,
        "reason": "No observation was available by the requested time.",
    }
    readings = assess_history(rows, as_of=now, conflict_seconds=conflict_seconds)
    if not readings:
        return result
    zones = {r.row.get("zone") for r in readings if r.row.get("zone") is not None}
    categories = {r.row.get("category") for r in readings}
    if len(zones) > 1 or len(categories) != 1:
        result["reason"] = "Memory requires observations for a single zone and category."
        return result
    latest = readings[-1]
    result.update(
        zone=next(iter(zones), None), category=next(iter(categories)),
        state=latest.state, reason=latest.reason, updated_at=_utc_text(latest.when),
        source_kind=latest.row.get("source_kind"), mission_id=latest.row.get("mission_id"),
        viewpoint=latest.row.get("viewpoint"),
        evidence_ids=latest.ids,
    )
    confirmed = next((r for r in reversed(readings) if r.state in KNOWN_STATES), None)
    if confirmed:
        result.update(last_confirmed_at=_utc_text(confirmed.when),
                      last_confirmed_state=confirmed.state,
                      last_confirmed_source_kind=confirmed.row.get("source_kind"),
                      last_confirmed_evidence_ids=confirmed.ids)
    if (now - latest.when).total_seconds() > ttl_seconds:
        result.update(state="STALE", reason="Latest observation exceeds the memory TTL.")
    return result
