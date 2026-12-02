import json
import math
import re
from bisect import bisect_left
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from hashlib import file_digest
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic
from uuid import uuid4

from app.models import Frame, Observation, utc

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "data" / "drone-park.webm"
CACHE = ROOT / "artifacts" / "vlm_smoke.json"
VIDEO_SOURCE = "Wikimedia Commons / Drone flight over park.webm / ThePlatypusofDoom / CC BY-SA 4.0"
SAMPLE_SECONDS = (0, 7, 14, 21, 28)
TELEMETRY_TOLERANCE_MS = 500
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Telemetry:
    offset_ms: int
    zone: str
    altitude: float
    viewpoint: str


class TelemetryIndex:
    def __init__(self, telemetry):
        self.rows = sorted(telemetry, key=lambda row: row.offset_ms)
        self.offsets = [row.offset_ms for row in self.rows]

    def nearest(self, offset_ms):
        if not self.rows:
            return "MISSING", None
        index = bisect_left(self.offsets, offset_ms)
        candidates = self.rows[max(0, index - 1):index + 1]
        result = min(candidates, key=lambda row: abs(row.offset_ms - offset_ms))
        if abs(result.offset_ms - offset_ms) > TELEMETRY_TOLERANCE_MS:
            return "OUT_OF_TOLERANCE", None
        return "SYNCED_SIMULATED", result


def _with_telemetry(frame, index):
    status, sample = index.nearest(frame.offset_ms)
    if sample is None:
        return replace(frame, telemetry_quality=status)
    return replace(frame, telemetry_quality=status, zone=sample.zone, altitude=sample.altitude,
                   viewpoint=sample.viewpoint)


def _time(start, offset_ms):
    return utc(datetime.fromisoformat(start) + timedelta(milliseconds=offset_ms))


def simulation(path=ROOT / "fixtures" / "patrols.json"):
    return json.loads(path.read_text(encoding="utf-8"))


def simulation_frames(patrol):
    samples = []
    for offset, zone, delta, *_ in patrol["frames"]:
        if delta is not None:
            samples.append(Telemetry(offset + delta, zone, 21, f"{zone}-fixed"))
    index = TelemetryIndex(samples)
    for number, row in enumerate(patrol["frames"]):
        offset, _, _, caption, category, state, quality, *color = row
        observation = Observation(category, state, {"color": color[0]} if color else {})
        yield _with_telemetry(
            Frame(number, _time(patrol["start_utc"], offset), offset, caption=caption,
                  quality=quality, source_kind="SIMULATED", analysis_status="ANALYZED",
                  observations=(observation,)), index
        )


def video_images(path):
    import cv2

    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise ValueError("Video could not be opened")
        fps = capture.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or not 0 < fps <= 500:
            raise ValueError("Video has an invalid nominal frame rate")
        number = 0
        while True:
            ok, image = capture.read()
            if not ok:
                if not number:
                    raise ValueError("Video contains no decodable frame")
                break
            yield number, round(number * 1000 / fps), fps, image
            number += 1
    finally:
        capture.release()


def sample_numbers(fps):
    return {round(second * fps) for second in SAMPLE_SECONDS}


def image_quality(image):
    """Measure inexpensive image suitability, independently of model confidence."""
    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    texture = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    return {"laplacian_variance": texture, "brightness": brightness,
            "adequate": texture >= 30 and 30 < brightness < 225}


def video_frames(path, start, *, adapter=None, cached=None):
    cached = cached or {}
    scheduled = None
    for number, offset, fps, image in video_images(path):
        if scheduled is None:
            scheduled = sample_numbers(fps)
        frame = Frame(number, _time(start, offset), offset)
        result = cached.get(number)
        if result is not None and result.get("source_offset_ms") != offset:
            result = None
        kind = "CACHED_VLM" if result is not None else "LIVE_VLM"
        if result is None and not (adapter and number in scheduled):
            yield frame
            continue
        adequate = image_quality(image)["adequate"]
        if result is None:
            if not adequate:
                yield replace(frame, analysis_status="SKIPPED_QUALITY", quality=0.3)
                continue
            result = adapter.describe_safe(image)
        if result is not None:
            analyzed = result["analysis_status"] == "ANALYZED"
            quality = (0.8 if adequate else 0.3) if analyzed else 0
            frame = replace(
                frame, caption=result["caption"], analysis_status=result["analysis_status"],
                source_kind="VLM" if analyzed else "DERIVED",
                model_id=result["model_id"], inference_ms=result["inference_ms"], inference_mode=kind,
                quality=quality,
                observations=tuple(Observation(**row) for row in result["observations"]) if analyzed else (),
            )
        # The public clip has no synchronized property mapping. Its visual records are
        # searchable, but cannot support named property zones or trigger property alerts.
        yield frame


def public_cache(media=MEDIA, path=CACHE):
    if not path.is_file() or not media.is_file():
        return {}
    from app.perception import VisionAdapter

    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
        if artifact["status"] != "ACTUAL" or not all(
            SHA256_PATTERN.fullmatch(artifact[key]) for key in ("model_sha256", "projector_sha256")
        ):
            return {}
        with media.open("rb") as stream:
            if artifact["media_sha256"] != file_digest(stream, "sha256").hexdigest():
                return {}
        samples = artifact["samples"]
        if not isinstance(samples, list) or len(samples) > len(SAMPLE_SECONDS):
            return {}
        results = {}
        seen = set()
        for item in samples:
            number, offset = item["frame_number"], item["offset_ms"]
            if (type(number) is not int or number < 0 or number in seen or type(offset) is not int
                    or not any(abs(offset - second * 1000) <= 250 for second in SAMPLE_SECONDS)):
                return {}
            seen.add(number)
            if item["analysis_status"] != "ANALYZED":
                continue
            latency = item["inference_ms"]
            if item["source_kind"] != "VLM" or not math.isfinite(latency) or latency < 0:
                return {}
            adapter = VisionAdapter(item["model_id"], lambda _, raw=item["raw_output"]: raw)
            result = adapter.describe_safe(None)
            if result["analysis_status"] == "ANALYZED":
                results[number] = {**result, "inference_ms": latency, "source_offset_ms": offset}
        return results
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return {}


class Replay:
    def __init__(self, store, *, media=MEDIA, adapter=None):
        self.store = store
        self.media = media
        self.adapter = adapter
        self.fixture = simulation()
        self.patrols = {patrol["id"]: patrol for patrol in self.fixture["patrols"]}
        self.lock = Lock()
        self.stop_event = Event()
        self.thread = None
        self.current = dict(state="IDLE", mission_id=None, processed=0, total=None,
                            mode=None, error=None, latest_frame=None, video_url=None)

    def fixtures(self):
        items = [{"id": item["id"], "label": item["label"], "mode": "SIMULATED"}
                 for item in self.patrols.values()]
        if self.media.is_file():
            items.append({"id": "drone-video", "label": "Drone video · frame index", "mode": "VIDEO_OFFLINE"})
            if public_cache(self.media):
                items.append({"id": "drone-cached", "label": "Drone video · cached genuine VLM", "mode": "CACHED_VLM"})
            if self.adapter:
                items.append({"id": "drone-live", "label": "Drone video · live VLM", "mode": "LIVE_VLM"})
        return items

    def _source(self, fixture_id):
        if fixture_id in self.patrols:
            patrol = self.patrols[fixture_id]
            categories = [(zone, category) for zone, values in self.fixture["zones"].items()
                          for category in values]
            mission = dict(id=fixture_id, mode="SIMULATED", start_utc=utc(patrol["start_utc"]),
                           timezone=self.fixture["timezone"], source=patrol["label"])
            return mission, categories, simulation_frames(patrol), len(patrol["frames"])
        modes = {"drone-video": "VIDEO_OFFLINE", "drone-cached": "CACHED_VLM", "drone-live": "LIVE_VLM"}
        if fixture_id not in modes or not self.media.is_file():
            raise KeyError(fixture_id)
        mode = modes[fixture_id]
        cached = public_cache(self.media) if mode == "CACHED_VLM" else None
        adapter = self.adapter if mode == "LIVE_VLM" else None
        if (mode == "CACHED_VLM" and not cached) or (mode == "LIVE_VLM" and adapter is None):
            raise KeyError(fixture_id)
        start = "2026-11-29T12:00:00.000Z"
        mission_id = f"{fixture_id}-{uuid4().hex[:12]}" if mode == "LIVE_VLM" else fixture_id
        with self.media.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        mission = dict(id=mission_id, mode=mode, start_utc=start, timezone="UTC",
                       source=f"{VIDEO_SOURCE} / SHA-256 {digest}", video_url="/api/media/drone-park")
        return mission, (), video_frames(self.media, start, adapter=adapter, cached=cached), None

    def start(self, fixture_id, speed):
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise RuntimeError("A replay is already active")
            mission, categories, frames, total = self._source(fixture_id)
            self.store.register(mission, categories)
            self.stop_event.clear()
            self.current.update(state="RUNNING", mission_id=mission["id"], processed=0,
                                total=total, mode=mission["mode"], error=None, latest_frame=None,
                                video_url=mission.get("video_url"))
            self.thread = Thread(target=self._run, args=(mission, frames, speed),
                                 name="sentineliq-replay", daemon=True)
            self.thread.start()
            return dict(self.current)

    def _run(self, mission, frames, speed):
        phase = "COMPLETE"
        error = None
        started = monotonic()
        try:
            saved = self.store.frames(mission_id=mission["id"], limit=1)
            last_number = saved[0]["frame_number"] if saved else -1
            for frame in frames:
                wait = max(0, started + frame.offset_ms / (speed * 1000) - monotonic())
                if self.stop_event.wait(wait):
                    phase = "STOPPED"
                    break
                frame_id = self.store.append(mission, frame)
                latest = None
                if frame.frame_number % 5 == 0 or frame.frame_number <= last_number or frame.analysis_status != "SKIPPED":
                    latest = self.store.frames(frame_id=frame_id, limit=1)[0]
                with self.lock:
                    self.current["processed"] += 1
                    if latest is not None:
                        self.current["latest_frame"] = latest
            else:
                latest = self.store.frames(mission_id=mission["id"], limit=1)
                with self.lock:
                    self.current["latest_frame"] = latest[0] if latest else None
        except Exception as exc:
            phase = "FAILED"
            error = f"{type(exc).__name__}: {exc}"
        finally:
            frames.close()
            with self.lock:
                if phase == "COMPLETE":
                    self.current["total"] = self.current["processed"]
                self.current.update(state=phase, error=error)

    def stop(self):
        self.stop_event.set()
        return self.status()

    def status(self):
        with self.lock:
            return dict(self.current)

    def close(self):
        self.stop()
        if self.thread:
            self.thread.join(timeout=30)
