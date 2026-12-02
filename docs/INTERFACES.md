# Runtime interfaces

Lists are JSON arrays. All timestamps are UTC ISO 8601. Evidence IDs are
observation IDs. Frame IDs refer to indexed rows.

| Request | Response |
| --- | --- |
| GET /api/fixtures | [{id, label, mode}] |
| POST /api/replay/start {fixture_id, speed: 1–100} | Replay status |
| POST /api/replay/stop | Replay status |
| GET /api/replay/status | {state: IDLE/RUNNING/COMPLETE/STOPPED/FAILED, mission_id, processed, total, mode, error, latest_frame, video_url} |
| GET /api/missions | [{id, mode, start_utc, timezone, source, video_url}] |
| GET /api/frames | [{id,mission_id,frame_number,timestamp_utc,offset_ms,zone,telemetry_quality,altitude,caption,analysis_status,model_id,source_kind,quality,viewpoint,observations:[{id,category,state,quality,attributes}],event_ids}] |
| GET /api/events | [{id,mission_id,zone,category,start_utc,end_utc,evidence_ids,frame_ids,status}] |
| GET /api/alerts | [{id,event_id,mission_id,zone,category,rule_id,severity,status,evidence_ids,frame_ids,reason,timestamp_utc,emission_ms}] |
| GET /api/zones | [{zone,category,state,last_confirmed_at,updated_at,evidence_ids,reason,as_of,clock_basis}] |
| GET /api/summary?mission_id=... | {mission_id,frame_count,analyzed_count,event_count,alert_count,events,alerts,evidence_ids,source_counts,analysis_counts,video_samples} |
| POST /api/ask {question,mission_id?,context?} | {answer,mode,evidence_ids,context,claims} |
| GET /api/benchmarks | JSON artifact, or {status:"NOT RUN"} |

Frame filters: mission_id, zone, category, start_utc, end_utc, frame_id,
evidence_id, limit (default 50, maximum 200), offset. Event filters: mission_id,
zone, category, event_id, start_utc, end_utc (source-time overlap), limit, offset. Alert filters: mission_id, limit, offset.
Zone filters: zone, category, as_of. With no as_of, use the active property
observation clock (`LATEST_SOURCE_TIME`); use an explicit later timestamp
(`EXPLICIT_AS_OF`) to inspect TTL expiry. `SKIPPED_QUALITY` indicates a
scheduled frame rejected before inference. Nulls mean unavailable. Video is an allowlisted
same-origin URL. Replay start is singleton and returns 409 when occupied.
