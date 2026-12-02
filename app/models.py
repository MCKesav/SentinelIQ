from dataclasses import dataclass, field
from datetime import datetime, timezone


def utc(value: str | datetime) -> str:
    value = datetime.fromisoformat(value) if isinstance(value, str) else value
    if value.utcoffset() is None:
        raise ValueError("Timestamp must have a timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def now_utc() -> str:
    return utc(datetime.now(timezone.utc))


def direct_evidence(*, source_kind, analysis_status, telemetry_quality, mission_mode,
                    model_id=None, inference_mode=None):
    """Located direct observations require complete analysis and a telemetry association."""
    if analysis_status != "ANALYZED" or telemetry_quality != "SYNCED_SIMULATED":
        return False
    if source_kind == "SIMULATED":
        return mission_mode == "SIMULATED" and model_id is None and inference_mode is None
    return (
        source_kind == "VLM" and mission_mode in ("LIVE_VLM", "CACHED_VLM")
        and inference_mode == mission_mode and isinstance(model_id, str) and bool(model_id.strip())
    )


@dataclass(frozen=True)
class Observation:
    category: str
    state: str
    attributes: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Frame:
    frame_number: int
    timestamp_utc: str
    offset_ms: int
    zone: str | None = None
    telemetry_quality: str = "MISSING"
    altitude: float | None = None
    viewpoint: str | None = None
    caption: str | None = None
    quality: float = 0
    analysis_status: str = "SKIPPED"
    source_kind: str = "DERIVED"
    model_id: str | None = None
    inference_ms: float | None = None
    inference_mode: str | None = None
    observations: tuple[Observation, ...] = ()
