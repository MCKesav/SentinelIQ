"""Read-only LangChain retrieval with deterministic evidence-bearing responses."""

import json
import os
import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator, model_validator

from app.models import utc
from app.perception import Category, local_completion

try:
    from langchain_core.runnables import RunnableLambda
    from langchain_core.tools import StructuredTool
    from langsmith import tracing_context
except ModuleNotFoundError:
    RunnableLambda = StructuredTool = None

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")]
PositiveInt = Annotated[int, Field(gt=0, le=2**63 - 1)]
PAGE_SIZE = 25
KNOWN_ZONES = ("garage", "gate", "driveway", "yard", "perimeter")
CAT_WORDS = {
    "truck": r"trucks?|pickup",
    "person": r"persons?|people|pedestrians?|loitering",
    "obstruction": r"obstructions?|blockage|obstacles?|blocked",
    "vehicle": r"vehicles?|cars?",
    "animal": r"animals?",
    "smoke": r"smoke",
    "fire": r"fires?",
}
ISO_TIME = r"\d{4}-\d\d-\d\d[Tt]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)"


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Scope(ToolInput):
    mission_id: Identifier | None = None
    zone: Identifier | None = None
    category: Category | None = None


class FrameQuery(Scope):
    start_utc: str | None = Field(default=None, max_length=35)
    end_utc: str | None = Field(default=None, max_length=35)
    limit: int = Field(default=PAGE_SIZE, ge=1, le=PAGE_SIZE)

    @field_validator("start_utc", "end_utc")
    @classmethod
    def validate_time(cls, value):
        return utc(value) if value is not None else None

    @model_validator(mode="after")
    def validate_range(self):
        if self.start_utc and self.end_utc and self.start_utc > self.end_utc:
            raise ValueError("The end time must follow the start time")
        return self


class EventQuery(FrameQuery):
    event_id: PositiveInt | None = None


class ZoneQuery(ToolInput):
    zone: Identifier
    category: Category


class SummaryQuery(ToolInput):
    mission_id: Identifier


class ClaimQuery(ToolInput):
    kind: Literal["presence", "absence", "duration", "change"]
    zone: Identifier
    category: Category
    evidence_ids: list[PositiveInt] = Field(min_length=1, max_length=200)
    mission_id: Identifier | None = None
    start_utc: str | None = None
    end_utc: str | None = None
    min_seconds: float | None = Field(default=None, ge=0)


class Context(Scope):
    event_id: PositiveInt | None = None


class QueryPlan(Context):
    action: Literal["state", "frames", "events", "duration", "change", "summary", "recommend", "abstain"]
    start_utc: str | None = Field(default=None, max_length=35)
    end_utc: str | None = Field(default=None, max_length=35)


class PlanAction(ToolInput):
    action: Literal["state", "frames", "events", "duration", "change", "summary", "recommend", "abstain"]


def _matching_word(phrase: str, words: str) -> bool:
    return bool(re.search(rf"\b(?:{words})\b", phrase, re.IGNORECASE))


def _restricted_question(question: str) -> bool:
    return _matching_word(
        question,
        r"who|whom|whose|identity|identify|plate|plates|face|faces|why|intent|motive|"
        r"predict|tomorrow|yesterday|same person|same truck|same vehicle|exact departure",
    )


def _offline_plan(question: str, scope: Context) -> QueryPlan:
    zone = next((zone for zone in KNOWN_ZONES if _matching_word(question, zone)), None)
    category = next((category for category, words in CAT_WORDS.items() if _matching_word(question, words)), None)
    event = re.search(r"\bevent\s*#?([0-9]{1,12})\b", question, re.IGNORECASE)
    timestamps = re.findall(ISO_TIME, question)
    followup = not event and (
        _matching_word(question, r"what about|how about|and what about|and there|there|it|that event|those")
        or question.lower().startswith(("and ", "what if "))
    )
    zone = zone or (scope.zone if followup else None)
    category = category or (scope.category if followup else None)
    event_id = int(event[1]) if event and int(event[1]) > 0 else None
    if event_id is None and followup and not zone and not category:
        event_id = scope.event_id

    if _matching_word(question, r"recommend|recommendation|what should|next step|actions?"):
        action = "recommend"
    elif _matching_word(question, r"summarize|summary|overview|recap|alerts?|incidents?|what happened") and event_id is None:
        action = "summary"
    elif _matching_word(question, r"compare|change|changed|difference") and zone and category:
        action = "change"
    elif _matching_word(question, r"how long|duration"):
        action = "duration"
    elif _matching_word(question, r"frames?|search|show observations|historical|history"):
        action = "frames"
    elif event_id or _matching_word(question, r"events?|episodes?|visits?|how many"):
        action = "events"
    elif timestamps:
        action = "frames"
    elif zone and category and (
        followup or _matching_word(question, r"current|status|state|there|is|any|observed|seen|detected|absent|present")
    ):
        action = "state"
    elif _matching_word(question, r"when|was|were"):
        action = "frames"
    else:
        action = "abstain"

    start = timestamps[0] if timestamps else None
    end = timestamps[1] if len(timestamps) > 1 else None
    if len(timestamps) == 1:
        if re.search(rf"\b(?:before|until|through)\s+{ISO_TIME}", question, re.IGNORECASE):
            start, end = None, timestamps[0]
        elif re.search(rf"\bat\s+{ISO_TIME}", question, re.IGNORECASE):
            end = timestamps[0]
    return QueryPlan(
        action=action,
        mission_id=scope.mission_id,
        zone=zone,
        category=category,
        event_id=event_id,
        start_utc=start,
        end_utc=end,
    )


class LocalChatModel:
    """Adapter for schema-constrained text routing on the existing vision server."""

    def __init__(self, base_url: str, model_id: str):
        self.base_url = base_url
        self.model_id = model_id

    def with_structured_output(self, schema):
        def generate(messages):
            # The vision model's chat template accepts a single text turn.
            prompt = "\n\n".join(message["content"] for message in messages)
            raw = local_completion(
                self.base_url, self.model_id, [{"role": "user", "content": prompt}],
                schema.model_json_schema(),
            )
            return schema.model_validate_json(raw)

        return RunnableLambda(generate)


def chat_from_environment() -> LocalChatModel | None:
    base_url = os.getenv("SENTINELIQ_CHAT_URL")
    model_id = os.getenv("SENTINELIQ_CHAT_MODEL")
    return LocalChatModel(base_url, model_id) if base_url and model_id and RunnableLambda else None


def _invoke(runnable, value):
    with tracing_context(enabled=False):
        return runnable.invoke(value)


class Analyst:
    def __init__(self, store, chat_model=None):
        self.store = store
        self.chat_model = chat_model
        bindings = [
            ("search_frames", FrameQuery, store.frames, "Retrieve indexed frames by bounded filters."),
            ("get_event", EventQuery, store.events, "Retrieve bounded event records or one event by ID."),
            ("get_zone_state", ZoneQuery, store.zones, "Read the current state of one property zone."),
            ("summarize_mission", SummaryQuery, store.summary, "Read a mission summary and its evidence."),
            ("validate_claim", ClaimQuery, self._validate, "Validate a structured observation claim."),
        ]
        self.schemas = {name: schema for name, schema, _, _ in bindings}
        self.readers = {name: handler for name, _, handler, _ in bindings}
        self.tools = {
            name: StructuredTool.from_function(
                func=handler, name=name, description=description, args_schema=schema,
            )
            for name, schema, handler, description in bindings
        } if StructuredTool else {}

    def _validate(self, **kwargs):
        return self.store.validate({key: value for key, value in kwargs.items() if value is not None})

    def _answer(self, plan, mode):
        trace = []
        evidence = []
        claims = []

        def run(name, **kwargs):
            parsed = self.schemas[name].model_validate(kwargs).model_dump(exclude_none=True)
            trace.append(name)
            return _invoke(self.tools[name], parsed) if self.tools else self.readers[name](**parsed)

        subject = {"zone": plan.zone, "category": plan.category}
        scoped = {"mission_id": plan.mission_id, **subject}
        answer = "I need a mission for a patrol summary or a zone and category for a property-state question."
        if plan.action == "abstain":
            answer = "I can answer questions about indexed frames, property observations, events and patrol summaries."
        elif plan.action in {"summary", "recommend"} and plan.mission_id and not (
            plan.action == "recommend" and plan.zone and plan.category
        ):
            summary = run("summarize_mission", mission_id=plan.mission_id)
            if summary and summary.get("frame_count", 0):
                evidence = list(summary.get("evidence_ids", ()))
                answer = (
                    f"Patrol {plan.mission_id} indexed {summary['frame_count']} frames, with "
                    f"{summary['analyzed_count']} analyzed, {summary['event_count']} event episodes "
                    f"and {summary['alert_count']} alerts."
                )
                samples = summary.get("video_samples", [])
                if samples:
                    chronology = " ".join(
                        f"Frame {row['frame_id']} at {row['offset_ms'] / 1000:g}s: “{row['caption']}”"
                        for row in samples[:3]
                    )
                    answer += " Sampled model descriptions for review: " + chronology
                if plan.action == "recommend":
                    action = (
                        "Review the linked alerts and inspect the corresponding frames."
                        if summary["alert_count"] else
                        "Review patrol coverage before relying on areas with limited observation."
                    )
                    answer += " " + action
            else:
                answer = "This mission has no indexed patrol frames."
        elif plan.action in {"state", "recommend"} and plan.zone and plan.category:
            states = run("get_zone_state", **subject)
            state = states[0] if states else {}
            evidence = list(state.get("evidence_ids", ()))
            label = state.get("state", "UNKNOWN")
            answer = f"Current property memory for {plan.category} in {plan.zone} is {label.lower().replace('_', ' ')}."
            updated = state.get("updated_at")
            if label in {"PRESENT", "NOT_DETECTED"} and evidence and updated:
                claim = run(
                    "validate_claim", **subject, evidence_ids=evidence,
                    kind="presence" if label == "PRESENT" else "absence",
                    start_utc=updated, end_utc=updated,
                )
                claims.append(claim)
                if claim.get("status") == "SUPPORTED":
                    answer += f" This applies to the observed view at {updated}."
                else:
                    answer = f"The stored {plan.category} state in {plan.zone} has insufficient claim support."
            if label in {"UNKNOWN", "STALE", "CONFLICTING"}:
                previous = state.get("last_confirmed_at")
                if previous:
                    answer += f" The last uncontested observation was at {previous}."
                    evidence += list(state.get("last_confirmed_evidence_ids", ()))
                if plan.action == "recommend":
                    answer += " Request a fresh, comparable view and review its coverage."
            elif plan.action == "recommend":
                answer += " Review the linked evidence before deciding how to respond."
        elif plan.action == "change" and plan.zone and plan.category:
            frames = run(
                "search_frames", **subject, start_utc=plan.start_utc, end_utc=plan.end_utc,
            )
            # Compare endpoints of the bounded search, without selecting endpoints
            # because of an earlier result. The contract checks compatibility.
            samples = [
                (frame, item) for frame in reversed(frames) for item in frame.get("observations", ())
                if item.get("category") == plan.category
            ]
            answer = "A comparison needs two comparable observations of that zone and category."
            if len(samples) >= 2:
                older, old = samples[0]
                newer, new = samples[-1]
                evidence = [old["id"], new["id"]]
                claim = run(
                    "validate_claim", **subject, kind="change", evidence_ids=evidence,
                    start_utc=older["timestamp_utc"], end_utc=newer["timestamp_utc"],
                )
                claims.append(claim)
                if claim.get("status") == "SUPPORTED":
                    answer = (
                        f"The sampled {plan.category} detection state in {plan.zone} differs between "
                        f"{older['timestamp_utc']} and {newer['timestamp_utc']}."
                    )
                elif claim.get("status") == "CONTRADICTED":
                    answer = "The two cited samples report the same detection state."
                else:
                    answer = "The two retrieved samples do not establish a change in detection state."
        elif plan.action == "frames":
            frames = run("search_frames", **scoped, start_utc=plan.start_utc, end_utc=plan.end_utc)
            evidence = [
                observation["id"] for frame in frames for observation in frame.get("observations", ())
                if not plan.category or observation.get("category") == plan.category
            ]
            count = "At least " if len(frames) == PAGE_SIZE else ""
            answer = f"{count}{len(frames)} indexed frames matched the filters."
            if frames:
                answer += " Frame IDs " + ", ".join(str(frame["id"]) for frame in frames) + "."
        elif plan.action in {"events", "duration"}:
            events = run("get_event", **scoped, event_id=plan.event_id,
                         start_utc=plan.start_utc, end_utc=plan.end_utc)
            evidence = [item for event in events for item in event.get("evidence_ids", ())]
            if plan.action == "events":
                count = "At least " if len(events) == PAGE_SIZE else ""
                answer = f"{count}{len(events)} event episodes matched the filters."
                if events:
                    answer += " Event IDs " + ", ".join(str(event["id"]) for event in events) + "."
            else:
                answer = "Duration requires a single event with supporting observations."
                if len(events) == 1 and 1 <= len(evidence) <= 200:
                    event = events[0]
                    start, end = event["start_utc"], event["end_utc"]
                    seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
                    claim = run(
                        "validate_claim", kind="duration", zone=event["zone"], category=event["category"],
                        mission_id=event["mission_id"], start_utc=start, end_utc=end,
                        min_seconds=seconds, evidence_ids=evidence,
                    )
                    claims.append(claim)
                    if claim.get("status") == "SUPPORTED":
                        answer = f"Event {event['id']} spans {seconds:g} seconds of supported observations."
                    else:
                        answer = f"Event {event['id']} has insufficient evidence for a duration claim."

        return {
            "answer": answer, "mode": mode, "evidence_ids": list(dict.fromkeys(evidence))[:200],
            "context": Context.model_validate(plan.model_dump(include=set(Context.model_fields))).model_dump(exclude_none=True),
            "claims": claims, "tools": trace,
        }

    def ask(self, question: str, *, mission_id: str | None = None, context: dict | None = None) -> dict:
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500:
            raise ValueError("Ask a question between 1 and 500 characters")
        scope = Context.model_validate(context or {})
        if mission_id is not None:
            prior = scope.model_dump() if scope.mission_id in {None, mission_id} else {}
            scope = Context.model_validate({**prior, "mission_id": mission_id})
        mode = "LANGCHAIN_OFFLINE" if self.tools else "DETERMINISTIC_OFFLINE"
        if _restricted_question(question):
            plan = QueryPlan(action="abstain", mission_id=scope.mission_id)
            return self._answer(plan, mode)
        plan = _offline_plan(question, scope)
        router_error = None
        if self.chat_model is not None and self.tools:
            try:
                schema = PlanAction if isinstance(self.chat_model, LocalChatModel) else QueryPlan
                router = self.chat_model.with_structured_output(schema)
                proposal = _invoke(router, [
                    {"role": "system", "content": (
                        "Select a read-only patrol query. Use state for zone/category, frames for search, "
                        "events for episodes, duration for one event, change for comparisons, summary for counts, and recommend for "
                        "review suggestions. Use abstain for unsupported, unsafe or unrelated questions. "
                        "Return the action only for the local router. The caller extracts filters and enforces scope."
                    )},
                    {"role": "user", "content": json.dumps({
                        "question": question, "context": scope.model_dump(exclude_none=True),
                    })},
                ])
                proposal = schema.model_validate(proposal)
                # This compact model can generate valid JSON for the wrong task.
                # Use it only when its action agrees with grounded intent extraction.
                if proposal.action == plan.action:
                    mode = "LLM_ROUTED_LANGCHAIN"
                else:
                    router_error = "ACTION_DISAGREEMENT"
            except Exception as error:
                router_error = type(error).__name__
        try:
            result = self._answer(plan, mode)
        except ValidationError:
            result = self._answer(QueryPlan(action="abstain", mission_id=scope.mission_id), mode)
        if router_error is not None:
            result["model_router_error"] = router_error
        return result
