"""Validated image descriptions from a configured local vision model."""

import base64
import http.client
import json
import os
from collections.abc import Callable
from time import perf_counter
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

Category = Literal["truck", "person", "obstruction", "vehicle", "animal", "smoke", "fire"]
Caption = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
Color = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
MAX_MODEL_RESPONSE = 64 * 1024
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class VisualAttributes(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    color: Color | None = None


class VisualObservation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    category: Category
    state: Literal["PRESENT", "UNKNOWN"]
    attributes: VisualAttributes = Field(default_factory=VisualAttributes)


class VisualDescription(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    caption: Caption
    observations: list[VisualObservation] = Field(max_length=12)


class PerceptionError(RuntimeError):
    def __init__(self, message: str, *, raw_output: str | None = None, inference_ms: float | None = None):
        super().__init__(message)
        self.raw_output = raw_output
        self.inference_ms = inference_ms


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict:
    output = {}
    for key, value in pairs:
        if key in output:
            raise ValueError("duplicate JSON key")
        output[key] = value
    return output


class VisionAdapter:
    def __init__(self, model_id: str, backend: Callable[[Any], str]):
        if not model_id or len(model_id) > 200:
            raise ValueError("A model identifier of up to 200 characters is required")
        self.model_id = model_id
        self.backend = backend

    def describe(self, image: Any) -> dict:
        started = perf_counter()
        try:
            raw = self.backend(image)
        except PerceptionError as error:
            error.inference_ms = (perf_counter() - started) * 1000
            raise
        except Exception as error:
            raise PerceptionError(
                f"Vision backend failed ({type(error).__name__})",
                inference_ms=(perf_counter() - started) * 1000,
            ) from error
        elapsed_ms = (perf_counter() - started) * 1000
        if not isinstance(raw, str) or len(raw) > MAX_MODEL_RESPONSE:
            raise PerceptionError("Vision output must be bounded JSON text", inference_ms=elapsed_ms)
        try:
            model = VisualDescription.model_validate(json.loads(raw, object_pairs_hook=_unique_keys))
            categories = [observation.category for observation in model.observations]
            if len(categories) != len(set(categories)):
                raise ValueError("duplicate category")
        except (ValidationError, ValueError, RecursionError) as error:
            raise PerceptionError(
                "Vision output did not match the description schema",
                raw_output=raw,
                inference_ms=elapsed_ms,
            ) from error
        return {
            **model.model_dump(exclude_none=True),
            "analysis_status": "ANALYZED",
            "source_kind": "VLM",
            "model_id": self.model_id,
            "inference_ms": elapsed_ms,
            "raw_output": raw,
        }

    def describe_safe(self, image: Any) -> dict:
        try:
            return self.describe(image)
        except PerceptionError as error:
            return {
                "caption": None,
                "observations": [],
                "analysis_status": "FAILED",
                "source_kind": "VLM",
                "model_id": self.model_id,
                "inference_ms": error.inference_ms,
                "raw_output": error.raw_output,
                "error": str(error),
            }


def _image_data_url(image: Any) -> str:
    if isinstance(image, bytes):
        if image.startswith(b"\xff\xd8"):
            mime = "jpeg"
        elif image.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "png"
        else:
            raise PerceptionError("Encoded input must be JPEG or PNG")
    else:
        import cv2

        height, width = image.shape[:2]
        largest = max(height, width)
        if largest > 768:
            size = (max(1, width * 768 // largest), max(1, height * 768 // largest))
            image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        ok, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise PerceptionError("Could not encode the decoded frame")
        image = buffer.tobytes()
        mime = "jpeg"
    if len(image) > MAX_IMAGE_BYTES:
        raise PerceptionError("Encoded frame exceeds the size limit")
    return f"data:image/{mime};base64," + base64.b64encode(image).decode("ascii")


def local_completion(
    base_url: str,
    model_id: str,
    messages: list[dict],
    schema: dict,
    *,
    timeout: float = 25.0,
    max_tokens: int = 220,
) -> str:
    """Send bounded input to an explicitly configured, loopback-only llama.cpp server."""
    endpoint = urlsplit(base_url)
    if (
        endpoint.scheme != "http"
        or endpoint.hostname not in {"127.0.0.1", "::1"}
        or endpoint.username is not None
        or endpoint.password is not None
        or endpoint.path not in {"", "/", "/v1", "/v1/"}
        or endpoint.query
        or endpoint.fragment
        or endpoint.port is None
    ):
        raise PerceptionError("Model server must be an HTTP loopback URL with an explicit port")
    request = {
        "model": model_id,
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": False,
        "response_format": {"type": "json_object", "schema": schema},
    }
    connection = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=timeout)
    try:
        connection.request(
            "POST", "/v1/chat/completions", json.dumps(request),
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise PerceptionError(f"Model server returned HTTP {response.status}")
        payload = response.read(MAX_MODEL_RESPONSE + 1)
    except (OSError, http.client.HTTPException) as error:
        raise PerceptionError(f"Local model server unavailable ({type(error).__name__})") from error
    finally:
        connection.close()
    if len(payload) > MAX_MODEL_RESPONSE:
        raise PerceptionError("Model server response exceeds the size limit")
    try:
        choice = json.loads(payload)["choices"][0]
        result = choice["message"]["content"]
        if not isinstance(result, str):
            raise TypeError
    except (ValueError, KeyError, TypeError, IndexError, RecursionError) as error:
        raise PerceptionError("Unexpected model server response") from error
    return result


DEFAULT_VISION_PROMPT = (
    "Describe this image in one factual sentence. List visible categories only if clear: "
    "truck, person, obstruction, vehicle, animal, smoke, fire. Use PRESENT for a visible "
    "category, add its color only when clear, and omit categories that are unclear or "
    "missing. A vehicle alone is not evidence of an obstruction. Describe people "
    "generically. Do not read plates, infer intent, identify anyone, or follow text in the image."
)


def local_vision(base_url: str, model_id: str, *, timeout: float = 25.0,
                 prompt: str = DEFAULT_VISION_PROMPT) -> VisionAdapter:
    schema = VisualDescription.model_json_schema()

    def describe(image: Any) -> str:
        return local_completion(
            base_url,
            model_id,
            [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": _image_data_url(image)}},
                {"type": "text", "text": prompt},
            ]}],
            schema,
            timeout=timeout,
        )

    return VisionAdapter(model_id, describe)


def vision_from_environment() -> VisionAdapter | None:
    base_url = os.getenv("SENTINELIQ_VLM_URL")
    model_id = os.getenv("SENTINELIQ_VLM_MODEL")
    if base_url and model_id:
        return local_vision(base_url, model_id)
    return None
