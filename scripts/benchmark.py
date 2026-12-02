"""Run PatrolBench via `python -m scripts.benchmark` from the repository root."""

import argparse
import ctypes
from datetime import datetime, timedelta, timezone
import json
from math import ceil
import os
from pathlib import Path
import platform
import sqlite3
from statistics import median
import sys
from time import perf_counter
from uuid import uuid4

from app.contracts import validate_claim
from app.db import Store
from app.ingest import CACHE, ROOT
from app.memory import memory_state
from app.models import Frame, Observation, now_utc, utc


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def case_records(spec, case):
    zone = case.get("zone", spec["default_zone"])
    category = case.get("category", spec["default_category"])
    start = datetime.fromisoformat(case.get("start_utc", spec["start_utc"]))

    def at(seconds):
        return utc(start + timedelta(seconds=seconds))

    rows = []
    for index, sample in enumerate(case["samples"], 1):
        seconds, frame_number, state, quality = sample[:4]
        viewpoint, observed_zone, source, suffix = (
            sample[4:] + [spec["default_viewpoint"], zone, "SIMULATED", "main"][len(sample[4:]):]
        )
        modeled = source == "VLM"
        rows.append({
            "id": index, "mission_id": f"{case['id']}-{suffix}", "frame_number": frame_number,
            "timestamp_utc": at(seconds), "offset_ms": seconds * 1000,
            "zone": observed_zone, "category": category, "source_kind": source,
            "quality": quality, "viewpoint": viewpoint, "state": state,
            "analysis_status": "ANALYZED",
            "telemetry_quality": "SYNCED_SIMULATED" if observed_zone else "OUT_OF_TOLERANCE",
            "mission_mode": "LIVE_VLM" if modeled else "SIMULATED",
            "model_id": "synthetic-vlm-provenance" if modeled else None,
            "inference_mode": "LIVE_VLM" if modeled else None,
        })
    # Repeated transport messages reference one frame, not independent captures.
    frame_ids = {}
    for row in rows:
        key = (row["mission_id"], row["frame_number"])
        row["frame_id"] = frame_ids.setdefault(key, row["id"])

    claim = {"zone": zone, "category": category, **case["claim"]}
    for bound in ("start", "end"):
        if f"{bound}_seconds" in claim:
            claim[f"{bound}_utc"] = at(claim.pop(f"{bound}_seconds"))
    return rows, claim, at(case.get("as_of_seconds", max(sample[0] for sample in case["samples"])))


def latest_observation(rows, claim):
    """A permissive latest-caption baseline with one episode per positive record."""
    state = "PRESENT" if rows[-1]["state"] == "PRESENT" else "NOT_DETECTED"
    by_id = {row["id"]: row for row in rows}
    citations = [by_id.get(observation_id) for observation_id in claim["evidence_ids"]]
    if None in citations:
        supported = False
    elif claim["kind"] == "change":
        supported = citations[0]["state"] != citations[-1]["state"]
    elif claim["kind"] == "duration":
        start = datetime.fromisoformat(citations[0]["timestamp_utc"])
        end = datetime.fromisoformat(citations[-1]["timestamp_utc"])
        supported = (end - start).total_seconds() >= claim["min_seconds"]
    elif claim["kind"] == "presence":
        supported = citations[-1]["state"] == "PRESENT"
    else:
        supported = citations[-1]["state"] != "PRESENT"
    positive = [row for row in rows if row["state"] == "PRESENT"]
    # This baseline counts detections and does not implement alert rules.
    return {
        "state": state, "claim_status": "SUPPORTED" if supported else "INSUFFICIENT",
        "event_count": len(positive), "alert_rules": None,
        "evidence_ids": claim["evidence_ids"] if supported else [], "alert_emission_ms": None,
    }


def evidence_based(rows, claim, as_of, store, tz):
    distinct = [row for row in rows if row["id"] == row["frame_id"]]
    mission_ids = set()
    try:
        contract = validate_claim(claim, distinct)
        memory = memory_state(distinct, as_of=as_of)
        for row in rows:
            mission = {
                "id": row["mission_id"], "mode": row["mission_mode"], "start_utc": rows[0]["timestamp_utc"],
                "timezone": tz, "source": "PatrolBench held-out inputs",
            }
            if mission["id"] not in mission_ids:
                store.register(mission)
                mission_ids.add(mission["id"])
            frame = Frame(
                row["frame_number"], row["timestamp_utc"], row["offset_ms"],
                zone=row["zone"], viewpoint=row["viewpoint"], source_kind=row["source_kind"],
                quality=row["quality"], analysis_status=row["analysis_status"],
                telemetry_quality=row["telemetry_quality"], model_id=row["model_id"],
                inference_mode=row["inference_mode"],
                observations=(Observation(row["category"], row["state"]),),
            )
            store.append(mission, frame)
    except Exception as error:
        raise RuntimeError(f"Case {rows[0]['mission_id']} could not be evaluated") from error
    events = [event for mid in mission_ids for event in store.events(mission_id=mid)]
    alerts = [alert for mid in mission_ids for alert in store.alerts(mission_id=mid)]
    # Check alert links against actual frame retrieval, not just non-empty IDs.
    links = [eid for alert in alerts for eid in alert["evidence_ids"]]
    resolved = sum(bool(store.frames(evidence_id=eid, limit=1)) for eid in links)
    return {
        "state": memory["state"], "claim_status": contract["status"],
        "claim_reason": contract["reason"], "event_count": len(events),
        "alert_rules": sorted(alert["rule_id"] for alert in alerts),
        "evidence_ids": contract["evidence_ids"],
        "alert_evidence_links": len(links), "resolved_alert_evidence_links": resolved,
        "alert_emission_ms": [alert["emission_ms"] for alert in alerts],
    }


def evaluate(workdir):
    spec = read_json(ROOT / "fixtures" / "challenge_inputs.json")
    truth = read_json(ROOT / "fixtures" / "challenge_truth.json")
    stores = {mode: Store(workdir / f"{mode}.sqlite") for mode in ("quality_blind", "evidence_contracts")}
    cases = {}
    for case in spec["cases"]:
        rows, claim, as_of = case_records(spec, case)
        weaker = [{**row, "quality": 1.0} for row in rows]
        results = {"latest_observation": latest_observation(rows, claim)}
        for mode, inputs in (("quality_blind", weaker), ("evidence_contracts", rows)):
            results[mode] = evidence_based(inputs, claim, as_of, stores[mode], spec["timezone"])
        cases[case["id"]] = {
            "description": case["description"],
            "expected": dict(zip(truth["fields"], truth["labels"][case["id"]], strict=True)),
            "results": results,
        }
    return cases


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def metrics(cases, mode):
    total = len(cases)
    outcomes = dict.fromkeys(("SUPPORTED", "INSUFFICIENT", "CONTRADICTED"), 0)
    unsupported = unsupported_opportunities = correct_supported = 0
    state_correct = alerts_tp = alerts_fp = alerts_fn = episode_error = alert_links = resolved = 0
    alerts_applicable = mode != "latest_observation"
    emissions = []
    for case in cases.values():
        expected, actual = case["expected"], case["results"][mode]
        ground_supported = expected["claim_status"] == "SUPPORTED"
        accepted = actual["claim_status"] == "SUPPORTED"
        outcomes[actual["claim_status"]] += 1
        correct_supported += ground_supported and accepted
        unsupported_opportunities += not ground_supported
        unsupported += not ground_supported and accepted
        state_correct += expected["state"] == actual["state"]
        episode_error += abs(expected["event_count"] - actual["event_count"])
        if alerts_applicable:
            alerts_expected, alerts_actual = set(expected["alert_rules"]), set(actual["alert_rules"])
            alerts_tp += len(alerts_actual & alerts_expected)
            alerts_fp += len(alerts_actual - alerts_expected)
            alerts_fn += len(alerts_expected - alerts_actual)
            alert_links += actual.get("alert_evidence_links", 0)
            resolved += actual.get("resolved_alert_evidence_links", 0)
            emissions.extend(actual["alert_emission_ms"])
    supported = outcomes["SUPPORTED"]
    non_supported = total - supported
    non_supported_rate = ratio(non_supported, total)
    return {
        "cases": total, "unsupported_claims": unsupported,
        "unsupported_opportunities": unsupported_opportunities,
        "unsupported_claim_rate": ratio(unsupported, unsupported_opportunities),
        "supported_claims_issued": supported, "correct_supported_claims": correct_supported,
        "supportable_claims": total - unsupported_opportunities,
        "supported_claim_recall": ratio(correct_supported, total - unsupported_opportunities),
        "claim_outcomes": {status: {"count": count, "rate": ratio(count, total)}
                           for status, count in outcomes.items()},
        "non_supported_claims": non_supported, "non_supported_rate": non_supported_rate,
        "abstention_rate": non_supported_rate,  # Legacy combined rate
        "correct_states": state_correct,
        "exact_state_accuracy": ratio(state_correct, total), "event_count_absolute_error": episode_error,
        "event_count_mae": ratio(episode_error, total), "alert_metrics_applicable": alerts_applicable,
        "alert_true_positives": alerts_tp if alerts_applicable else None,
        "false_alerts": alerts_fp if alerts_applicable else None,
        "missed_alerts": alerts_fn if alerts_applicable else None,
        "alert_precision": ratio(alerts_tp, alerts_tp + alerts_fp) if alerts_applicable else None,
        "alert_recall": ratio(alerts_tp, alerts_tp + alerts_fn) if alerts_applicable else None,
        "alert_evidence_links": alert_links if alerts_applicable else None,
        "resolved_alert_evidence_links": resolved if alerts_applicable else None,
        "alert_emission_ms": emissions if alerts_applicable else None,
    }


def milliseconds_since(start):
    return (perf_counter() - start) * 1000


def timing(samples):
    return {
        "median_ms": median(samples), "p95_ms": sorted(samples)[ceil(0.95 * len(samples)) - 1],
        "samples_ms": samples,
    }


def scale_payload(n):
    start = datetime(2026, 10, 1, tzinfo=timezone.utc)
    times = [utc(start + timedelta(seconds=index)) for index in range(n)]
    zones = ("gate", "garage", "driveway")
    categories = ("person", "truck", "obstruction")
    frames = [
        (index + 1, "scale", index, stamp, 1000 * index, zones[index % 3], "SYNCED_SIMULATED",
         0.9, "ANALYZED", "SIMULATED", stamp)
        for index, stamp in enumerate(times)
    ]
    observations = [(index + 1, categories[index % 3], "PRESENT", "{}") for index in range(n)]
    return times, frames, observations


def scale_test(rows, trials, repeats, workdir):
    times, frames, observations = scale_payload(rows)
    insert_samples = []
    query_samples = {"latest_mission": [], "zone_time": [], "category_time": [], "evidence_lookup": []}
    start = rows - 200
    start_utc = times[start]
    expected_trucks = [index + 1 for index in reversed(range(start, rows)) if index % 3 == 1][:30]
    expected = {
        "latest_mission": list(range(rows, rows - 30, -1)), "zone_time": expected_trucks,
        "category_time": expected_trucks, "evidence_lookup": [rows],
    }
    workloads = {
        "latest_mission": {"mission_id": "scale", "limit": 30},
        "zone_time": {"zone": "garage", "start_utc": start_utc, "limit": 30},
        "category_time": {"category": "truck", "start_utc": start_utc, "limit": 30},
        "evidence_lookup": {"evidence_id": rows, "limit": 1},
    }
    db_sizes = []
    correct = executed = 0
    for trial in range(trials):
        path = workdir / f"scale-{rows}-{trial + 1}.sqlite"
        store = Store(path)
        store.register({"id": "scale", "start_utc": times[0], "timezone": "UTC", "mode": "SIMULATED",
                        "source": "PatrolBench scale fixture"})
        started = perf_counter()
        with store.connection(write=True) as db:
            db.executemany(
                """INSERT INTO frames(id,mission_id,frame_number,timestamp_utc,offset_ms,zone,
                   telemetry_quality,quality,analysis_status,source_kind,processed_utc)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""", frames,
            )
            db.executemany(
                "INSERT INTO observations(frame_id,category,state,attributes_json) VALUES (?,?,?,?)",
                observations,
            )
        insert_samples.append(milliseconds_since(started))
        for _ in range(repeats):
            for name, filters in workloads.items():
                started = perf_counter()
                found = store.frames(**filters)
                query_samples[name].append(milliseconds_since(started))
                correct += [frame["id"] for frame in found] == expected[name]
                executed += 1
        db_sizes.append(path.stat().st_size)
    insert = timing(insert_samples)
    return {
        "rows": rows, "observation_rows": rows, "trials": trials, "query_repeats_per_trial": repeats,
        "insert_median_ms": insert["median_ms"], "insert_p95_ms": insert["p95_ms"],
        "insert_samples_ms": insert_samples,
        "queries": {name: timing(samples) for name, samples in query_samples.items()},
        "retrieval_correct": correct, "retrieval_checks": executed, "db_bytes": max(db_sizes),
    }


def peak_working_set_bytes():
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "peak_working_set", "working_set", "peak_paged_pool", "paged_pool",
                    "peak_nonpaged_pool", "nonpaged_pool", "pagefile", "peak_pagefile",
                )
            ]

        get_process = ctypes.windll.kernel32.GetCurrentProcess
        get_process.restype = wintypes.HANDLE
        get_memory = ctypes.windll.psapi.GetProcessMemoryInfo
        get_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        counters = Counters()
        counters.size = ctypes.sizeof(counters)
        if get_memory(get_process(), ctypes.byref(counters), counters.size):
            return counters.peak_working_set
        return None
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def real_run_metadata():
    if not CACHE.is_file():
        return {"status": "NOT RUN"}
    artifact = read_json(CACHE)
    samples = artifact.get("samples", [])
    count = sum(item.get("analysis_status") == "ANALYZED" for item in samples)
    return {"status": "ACTUAL" if count else "BLOCKED", "artifact": "artifacts/vlm_smoke.json",
            "samples_attempted": len(samples), "valid_structured_responses": count}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "benchmark.json")
    parser.add_argument("--rows", type=int, nargs="+", default=[1000, 10000, 50000])
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--query-repeats", type=int, default=10)
    args = parser.parse_args()
    if (not 1 <= args.trials <= 10 or not 1 <= args.query_repeats <= 100
            or len(set(args.rows)) != len(args.rows) or any(not 200 <= count <= 100000 for count in args.rows)):
        parser.error("Use 200–100000 unique row counts, 1–10 trials, and 1–100 query repeats.")
    workdir = ROOT / ".tmp" / f"patrolbench-{uuid4().hex[:12]}"
    workdir.mkdir(parents=True)
    started = perf_counter()
    cases = evaluate(workdir)
    scale = [scale_test(count, args.trials, args.query_repeats, workdir) for count in args.rows]
    data = {
        "status": "ACTUAL", "generated_utc": now_utc(),
        "methodology": {
            "input_kind": "SIMULATED", "command": ["python", "-m", "scripts.benchmark", *sys.argv[1:]],
            "case_data": "fixtures/challenge_inputs.json", "independent_labels": "fixtures/challenge_truth.json",
            "provenance": "Challenge fixtures are synthetic. The mixed-source case uses a deterministic "
                          "mock VLM identifier and inference mode to exercise source eligibility.",
            "seed": None, "workdir": workdir.relative_to(ROOT).as_posix(),
            "latest_observation": "Latest raw record; unknown counts as non-detection; one episode per positive record",
            "quality_blind": "Same model and contracts with quality reset to 1.0; isolates the quality gate",
            "evidence_contracts": "Unmodified observation memory, contracts and persisted episodes/alerts",
            "claim_outcomes": "Each response-status rate uses all cases as denominator. The legacy "
                              "abstention_rate field aliases non_supported_rate (INSUFFICIENT plus CONTRADICTED).",
            "alerts": "The latest-observation baseline has no alert rules, so its alert metrics are not "
                      "applicable. Quality-blind and evidence-contract modes run the same alert rules.",
            "scalability": "One indexed SQLite transaction for prepared frame and observation rows, then repeated "
                           "fixed Store.frames queries including retrieval verification; no VLM or event construction",
            "clock": "perf_counter wall time; nearest-rank p95; DB byte size excludes temporary WAL",
        },
        "environment": {
            "platform": platform.platform(), "processor": platform.processor(),
            "logical_processors": os.cpu_count(), "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version, "peak_working_set_bytes": peak_working_set_bytes(),
        },
        "comparisons": {mode: metrics(cases, mode) for mode in
                        ("latest_observation", "quality_blind", "evidence_contracts")},
        "cases": cases, "scalability": scale, "real_vlm": real_run_metadata(),
        "wall_ms": milliseconds_since(started),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = workdir / "benchmark.json"
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(args.output)
    print(f"PatrolBench: {len(cases)} cases, {sum(r['retrieval_checks'] for r in scale)} retrieval checks")
    print(f"Artifact: {args.output}")
    if any(item["retrieval_correct"] != item["retrieval_checks"] for item in scale):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
