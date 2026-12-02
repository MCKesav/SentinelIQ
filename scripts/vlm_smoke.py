"""Run five real aerial samples through a local, short-lived CPU model."""

import argparse
import ctypes
import hashlib
import http.client
import json
import platform
import subprocess
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep

from app.ingest import MEDIA, ROOT, VIDEO_SOURCE, sample_numbers, video_images
from app.models import now_utc
from app.perception import local_vision

RUNTIME = ROOT / ".cache" / "sentineliq-vlm"
MODEL_ID = "SmolVLM2-256M-Video-Instruct-Q4_K_M"
PROJECTOR = "mmproj-SmolVLM2-256M-Video-Instruct-Q8_0.gguf"
MIN_RAM = 6 * 1024**3


def available_ram():
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                    ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                    ("remaining", ctypes.c_uint64 * 5)]

    status = Status()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx failed")
    return status.available


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def wait_ready(process, port):
    deadline = monotonic() + 40
    while monotonic() < deadline and process.poll() is None:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            conn.request("GET", "/health")
            response = conn.getresponse()
            if response.status == 200:
                return
        except OSError:
            pass
        finally:
            conn.close()
        sleep(0.25)
    raise RuntimeError("The project-owned model server did not become healthy within 40 seconds")


@contextmanager
def local_server(port, log_path, *, include_pid=False):
    before = available_ram()
    if before < MIN_RAM:
        raise SystemExit(f"BLOCKED: {before} available bytes, below the project model loading minimum")
    server = RUNTIME / "runtime" / "llama-server.exe"
    model = RUNTIME / f"{MODEL_ID}.gguf"
    projector = RUNTIME / PROJECTOR
    command = [
        str(server), "--model", str(model), "--mmproj", str(projector), "--no-mmproj-offload",
        "--alias", MODEL_ID, "--host", "127.0.0.1", "--port", str(port),
        "--ctx-size", "4096", "--threads", "4", "--parallel", "1",
    ]
    version = subprocess.run([server, "--version"], check=True, capture_output=True, text=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            wait_ready(process, port)
            yield {
                "model_sha256": digest(model), "projector_sha256": digest(projector),
                "runtime_version": (version.stdout + version.stderr).strip(),
                "platform": platform.platform(), "ram_before_bytes": before,
                **({"process_id": process.pid} if include_pid else {}),
            }
        finally:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, default=MEDIA)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "vlm_smoke.json")
    parser.add_argument("--port", type=int, default=18765)
    args = parser.parse_args()
    samples = []
    started = monotonic()
    with local_server(args.port, args.output.with_suffix(".server.log")) as runtime:
        adapter = local_vision(f"http://127.0.0.1:{args.port}", MODEL_ID, timeout=35)
        for frame_number, offset_ms, fps, image in video_images(args.media):
            if frame_number in sample_numbers(fps):
                if available_ram() < 2 * 1024**3:
                    raise RuntimeError("Available RAM fell below the 2 GiB abort threshold")
                result = adapter.describe_safe(image)
                samples.append(dict(result, frame_number=frame_number, offset_ms=offset_ms,
                                    image_width=image.shape[1], image_height=image.shape[0],
                                    available_ram_bytes=available_ram()))
                print(frame_number, offset_ms, result["analysis_status"], result["caption"], flush=True)
    artifact = {
        "status": "ACTUAL", "timestamp_utc": now_utc(), "media": args.media.name,
        "source": VIDEO_SOURCE if args.media.resolve() == MEDIA else "Operator-supplied local clip",
        "media_sha256": digest(args.media),
        **runtime,
        "elapsed_ms": (monotonic() - started) * 1000,
        "samples": samples,
    }
    args.output.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    if sum(sample["analysis_status"] == "ANALYZED" for sample in samples) < 3:
        raise SystemExit("Fewer than three real samples passed schema validation. See the raw artifact.")


if __name__ == "__main__":
    main()
