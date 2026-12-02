from datetime import datetime, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo

from app.contracts import validate_claim
from app.memory import CONFLICT_SECONDS, assess_history
from app.models import direct_evidence, utc

MAX_GAP_SECONDS = 12
MIN_QUALITY = 0.7


def _supported_suffix(db, mission_id, event_id, frame, category, start, clock=None):
    history = [dict(row) for row in db.execute(
        """SELECT o.id,o.frame_id,o.category,o.state,f.mission_id,f.timestamp_utc,
                  f.frame_number,f.zone,f.quality,f.source_kind,f.viewpoint,
                  f.analysis_status,f.telemetry_quality,f.model_id,f.inference_mode,m.mode AS mission_mode
           FROM observations o JOIN frames f ON f.id=o.frame_id JOIN missions m ON m.id=f.mission_id
           WHERE f.zone=? AND o.category=? AND f.timestamp_utc BETWEEN ? AND ?""",
        (frame.zone, category, utc(datetime.fromisoformat(start) - timedelta(seconds=CONFLICT_SECONDS)),
         frame.timestamp_utc),
    )]
    readings = {row.row["id"]: row for row in assess_history(history)}
    event_rows = db.execute(
        """SELECT observation_id,frame_id FROM event_evidence
           WHERE event_id=? ORDER BY observation_id DESC""", (event_id,),
    )
    suffix = []
    for row in event_rows:
        reading = readings[row["observation_id"]]
        if reading.state != "PRESENT" or (clock is not None and reading.when.astimezone(clock).hour not in (0, 1)):
            break
        suffix.append((row["observation_id"], row["frame_id"], reading.row["timestamp_utc"]))
        if clock is None and len(suffix) == 2:
            break
        if clock is not None and (datetime.fromisoformat(frame.timestamp_utc) - reading.when).total_seconds() >= 30:
            break
    if len(suffix) < 2:
        return []
    suffix.reverse()
    seconds = (datetime.fromisoformat(frame.timestamp_utc) - datetime.fromisoformat(suffix[0][2])).total_seconds()
    claim = dict(kind="duration", zone=frame.zone, category=category, mission_id=mission_id,
                 evidence_ids=[row[0] for row in suffix], start_utc=suffix[0][2],
                 end_utc=frame.timestamp_utc, min_seconds=30 if clock is not None else seconds)
    return suffix if validate_claim(claim, history)["status"] == "SUPPORTED" else []


def record_events(db, mission, frame, frame_id, observations, started):
    if (
        frame.zone is None or frame.viewpoint is None or frame.quality < MIN_QUALITY
        or not direct_evidence(source_kind=frame.source_kind, analysis_status=frame.analysis_status,
                               telemetry_quality=frame.telemetry_quality, mission_mode=mission["mode"],
                               model_id=frame.model_id, inference_mode=frame.inference_mode)
    ):
        return
    for observation_id, observation in observations:
        if observation.state != "PRESENT":
            continue
        previous = db.execute(
            """SELECT * FROM events WHERE mission_id=? AND zone=? AND category=?
               ORDER BY id DESC LIMIT 1""",
            (mission["id"], frame.zone, observation.category),
        ).fetchone()
        timestamp = datetime.fromisoformat(frame.timestamp_utc)
        continuous = (
            previous
            and frame.frame_number == previous["last_frame"] + 1
            and frame.viewpoint == previous["viewpoint"]
            and frame.source_kind == previous["source_kind"]
            and 0 < (timestamp - datetime.fromisoformat(previous["end_utc"])).total_seconds()
            <= MAX_GAP_SECONDS
        )
        if continuous:
            event_id = previous["id"]
            start_utc = previous["start_utc"]
            db.execute("UPDATE events SET end_utc=?, last_frame=? WHERE id=?",
                       (frame.timestamp_utc, frame.frame_number, event_id))
        else:
            start_utc = frame.timestamp_utc
            event_id = db.execute(
                """INSERT INTO events(mission_id,zone,category,start_utc,end_utc,
                   last_frame,viewpoint,source_kind) VALUES (?,?,?,?,?,?,?,?)""",
                (mission["id"], frame.zone, observation.category, start_utc,
                 frame.timestamp_utc, frame.frame_number, frame.viewpoint, frame.source_kind),
            ).lastrowid
        db.execute("INSERT INTO event_evidence VALUES (?,?,?)", (event_id, observation_id, frame_id))
        duration = (timestamp - datetime.fromisoformat(start_utc)).total_seconds()
        clock = None
        if observation.category == "person" and frame.zone == "gate" and duration >= 30:
            clock = ZoneInfo(mission["timezone"])
            if timestamp.astimezone(clock).hour not in (0, 1):
                continue
            rule = ("GATE_DWELL", "REVIEW", "Continuous gate activity for at least 30 seconds during the local 00:00–02:00 review window.")
        elif observation.category == "obstruction" and continuous:
            rule = ("OBSTRUCTION", "HIGH", "Two consecutive adequate observations report an obstruction.")
        else:
            continue
        if db.execute("SELECT 1 FROM alerts WHERE event_id=? AND rule_id=?", (event_id, rule[0])).fetchone():
            continue
        support = _supported_suffix(db, mission["id"], event_id, frame, observation.category, start_utc, clock)
        if not support:
            continue
        cursor = db.execute(
            """INSERT OR IGNORE INTO alerts(event_id,rule_id,severity,reason,timestamp_utc,emission_ms)
               VALUES (?,?,?,?,?,?)""",
            (event_id, *rule, frame.timestamp_utc, (perf_counter() - started) * 1000),
        )
        if cursor.rowcount:
            db.executemany("INSERT INTO alert_evidence VALUES (?,?,?)",
                           [(cursor.lastrowid, obs_id, source_frame) for obs_id, source_frame, _ in support])
