import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from app.events import record_events
from app.models import Observation, now_utc, utc

SCHEMA = """
CREATE TABLE IF NOT EXISTS missions (
    id TEXT PRIMARY KEY, mode TEXT NOT NULL, start_utc TEXT NOT NULL,
    timezone TEXT NOT NULL, source TEXT NOT NULL, video_url TEXT
);
CREATE TABLE IF NOT EXISTS frames (
    id INTEGER PRIMARY KEY, mission_id TEXT NOT NULL REFERENCES missions(id),
    frame_number INTEGER NOT NULL, timestamp_utc TEXT NOT NULL, offset_ms INTEGER NOT NULL,
    zone TEXT, telemetry_quality TEXT NOT NULL, altitude REAL, viewpoint TEXT, caption TEXT,
    quality REAL NOT NULL, analysis_status TEXT NOT NULL, source_kind TEXT NOT NULL,
    model_id TEXT, inference_ms REAL, inference_mode TEXT, processed_utc TEXT NOT NULL,
    UNIQUE(mission_id,frame_number)
);
CREATE INDEX IF NOT EXISTS frame_time ON frames(mission_id,timestamp_utc DESC,id DESC);
CREATE INDEX IF NOT EXISTS global_time ON frames(timestamp_utc DESC,id DESC);
CREATE INDEX IF NOT EXISTS zone_time ON frames(zone,timestamp_utc DESC,id DESC);
CREATE TABLE IF NOT EXISTS frame_inputs (
    frame_id INTEGER PRIMARY KEY REFERENCES frames(id), digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY, frame_id INTEGER NOT NULL REFERENCES frames(id),
    category TEXT NOT NULL, state TEXT NOT NULL, attributes_json TEXT NOT NULL,
    UNIQUE(frame_id,category)
);
CREATE INDEX IF NOT EXISTS observation_category ON observations(category,frame_id);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, mission_id TEXT NOT NULL REFERENCES missions(id),
    zone TEXT NOT NULL, category TEXT NOT NULL, start_utc TEXT NOT NULL,
    end_utc TEXT NOT NULL, last_frame INTEGER NOT NULL, viewpoint TEXT NOT NULL,
    source_kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'OBSERVED'
);
CREATE INDEX IF NOT EXISTS event_episode ON events(mission_id,zone,category,id DESC);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id), rule_id TEXT NOT NULL,
    severity TEXT NOT NULL, reason TEXT NOT NULL, timestamp_utc TEXT NOT NULL,
    emission_ms REAL NOT NULL, status TEXT NOT NULL DEFAULT 'REVIEW_REQUIRED',
    UNIQUE(event_id,rule_id)
);
CREATE TABLE IF NOT EXISTS event_evidence (
    event_id INTEGER REFERENCES events(id), observation_id INTEGER REFERENCES observations(id),
    frame_id INTEGER NOT NULL REFERENCES frames(id), PRIMARY KEY(event_id,observation_id)
);
CREATE INDEX IF NOT EXISTS frame_events ON event_evidence(frame_id,event_id);
CREATE TABLE IF NOT EXISTS alert_evidence (
    alert_id INTEGER REFERENCES alerts(id), observation_id INTEGER REFERENCES observations(id),
    frame_id INTEGER NOT NULL REFERENCES frames(id), PRIMARY KEY(alert_id,observation_id)
);
CREATE TABLE IF NOT EXISTS zone_categories (
    zone TEXT NOT NULL, category TEXT NOT NULL, PRIMARY KEY(zone,category)
);
"""

OBSERVATIONS = """
SELECT o.id,o.frame_id,o.category,o.state,o.attributes_json,
       f.mission_id,f.timestamp_utc,f.frame_number,f.zone,f.quality,f.source_kind,f.viewpoint,
       f.analysis_status,f.telemetry_quality,f.model_id,f.inference_mode,m.mode AS mission_mode
FROM observations o JOIN frames f ON f.id=o.frame_id JOIN missions m ON m.id=f.mission_id
"""
FRAME_COLUMNS = (
    "frame_number timestamp_utc offset_ms zone telemetry_quality altitude viewpoint caption "
    "quality analysis_status source_kind model_id inference_ms inference_mode"
).split()


def _where(filters):
    active = [(expression, value) for expression, value in filters if value is not None]
    return (
        " WHERE " + " AND ".join(expression for expression, _ in active) if active else "",
        [value for _, value in active],
    )


def _rows(cursor):
    return [dict(row) for row in cursor]


def _observations(cursor):
    rows = _rows(cursor)
    for row in rows:
        row["attributes"] = json.loads(row.pop("attributes_json"))
    return rows


def _frame_digest(values):
    payload = {**values, "observations": sorted(values["observations"], key=lambda row: row["category"])}
    return sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()


def _legacy_matches(db, existing, values):
    if any(existing[key] != values[key] for key in FRAME_COLUMNS):
        return False
    stored = {
        row["category"]: (row["state"], json.loads(row["attributes_json"]))
        for row in db.execute("SELECT category,state,attributes_json FROM observations WHERE frame_id=?", (existing["id"],))
    }
    for row in values["observations"]:
        if stored.pop(row["category"], None) != (row["state"], row["attributes"]):
            return False
    # Pre-audit databases did not mark automatically recorded coverage gaps.
    return all(value == ("UNKNOWN", {}) for value in stored.values())


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection(initialize=True) as db:
            db.execute("PRAGMA journal_mode = WAL").fetchone()
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self, *, write=False, initialize=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            elif not initialize:
                db.execute("PRAGMA query_only = ON")
            with db:
                yield db
        finally:
            db.close()

    def register(self, mission, zone_categories=()):
        fields = ("id", "mode", "start_utc", "timezone", "source", "video_url")
        with self.connection(write=True) as db:
            db.execute("INSERT OR IGNORE INTO missions VALUES (?,?,?,?,?,?)",
                       tuple(mission.get(key) for key in fields))
            saved = db.execute("SELECT * FROM missions WHERE id=?", (mission["id"],)).fetchone()
            if any(saved[key] != mission.get(key) for key in fields):
                raise ValueError("Mission ID already represents a different source or mode")
            db.executemany("INSERT OR IGNORE INTO zone_categories VALUES (?,?)", zone_categories)

    def missions(self):
        with self.connection() as db:
            return _rows(db.execute("SELECT * FROM missions ORDER BY start_utc DESC,id"))

    def append(self, mission, frame):
        started = perf_counter()
        values = asdict(frame)
        digest = _frame_digest(values)
        with self.connection(write=True) as db:
            previous = db.execute(
                "SELECT * FROM frames WHERE mission_id=? ORDER BY frame_number DESC LIMIT 1",
                (mission["id"],),
            ).fetchone()
            if previous and frame.frame_number <= previous["frame_number"]:
                existing = db.execute(
                    """SELECT f.*,i.digest FROM frames f LEFT JOIN frame_inputs i ON i.frame_id=f.id
                       WHERE f.mission_id=? AND f.frame_number=?""",
                    (mission["id"], frame.frame_number),
                ).fetchone()
                if existing:
                    verified = existing["digest"] == digest if existing["digest"] else _legacy_matches(db, existing, values)
                    if verified:
                        return existing["id"]
                raise ValueError("Frame identity or immutable content conflicts with the index")
            if previous and frame.timestamp_utc < previous["timestamp_utc"]:
                raise ValueError("Frame timestamps must be monotonic within a mission")
            columns = ",".join(["mission_id", *FRAME_COLUMNS, "processed_utc"])
            params = [mission["id"], *(values[key] for key in FRAME_COLUMNS), now_utc()]
            marks = ",".join("?" for _ in params)
            frame_id = db.execute(f"INSERT INTO frames({columns}) VALUES ({marks})", params).lastrowid
            db.execute("INSERT INTO frame_inputs VALUES (?,?)", (frame_id, digest))
            observations = []
            readings = list(frame.observations)
            if frame.zone:
                explicit = {row.category for row in readings}
                monitored = db.execute("SELECT category FROM zone_categories WHERE zone=?", (frame.zone,))
                readings.extend(Observation(row["category"], "UNKNOWN") for row in monitored
                                if row["category"] not in explicit)
            for observation in readings:
                obs_id = db.execute("INSERT INTO observations(frame_id,category,state,attributes_json) VALUES (?,?,?,?)",
                                    (frame_id, observation.category, observation.state,
                                     json.dumps(observation.attributes, allow_nan=False))).lastrowid
                observations.append((obs_id, observation))
                if frame.zone:
                    db.execute("INSERT OR IGNORE INTO zone_categories VALUES (?,?)",
                               (frame.zone, observation.category))
            registered = db.execute("SELECT * FROM missions WHERE id=?", (mission["id"],)).fetchone()
            record_events(db, registered, frame, frame_id, observations, started)
            return frame_id

    def frames(self, *, mission_id=None, zone=None, category=None, start_utc=None,
               end_utc=None, frame_id=None, evidence_id=None, limit=50, offset=0):
        clause, args = _where([
            ("f.mission_id=?", mission_id), ("f.zone=?", zone),
            ("f.timestamp_utc>=?", utc(start_utc) if start_utc else None),
            ("f.timestamp_utc<=?", utc(end_utc) if end_utc else None),
            ("f.id=?", frame_id),
            ("EXISTS (SELECT 1 FROM observations o WHERE o.frame_id=f.id AND o.category=?)", category),
            ("EXISTS (SELECT 1 FROM observations o WHERE o.frame_id=f.id AND o.id=?)", evidence_id),
        ])
        with self.connection() as db:
            items = _rows(db.execute(
                f"SELECT f.* FROM frames f{clause} ORDER BY timestamp_utc DESC,id DESC LIMIT ? OFFSET ?",
                [*args, limit, offset],
            ))
            if items:
                by_id = {item["id"]: item for item in items}
                marks = ",".join("?" for _ in by_id)
                for item in items:
                    item.update(observations=[], event_ids=[])
                for row in _observations(db.execute(
                    f"{OBSERVATIONS} WHERE o.frame_id IN ({marks}) ORDER BY o.id", list(by_id)
                )):
                    by_id[row["frame_id"]]["observations"].append(row)
                for row in db.execute(
                    f"SELECT DISTINCT frame_id,event_id FROM event_evidence WHERE frame_id IN ({marks})",
                    list(by_id),
                ):
                    by_id[row["frame_id"]]["event_ids"].append(row["event_id"])
            return items

    @staticmethod
    def _evidence(db, rows, kind):
        for row in rows:
            linked = list(db.execute(
                f"SELECT observation_id,frame_id FROM {kind}_evidence WHERE {kind}_id=? ORDER BY observation_id",
                (row["id"],),
            ))
            row["evidence_ids"] = [item["observation_id"] for item in linked]
            row["frame_ids"] = [item["frame_id"] for item in linked]
        return rows

    def events(self, *, event_id=None, mission_id=None, zone=None, category=None,
               start_utc=None, end_utc=None, limit=50, offset=0):
        clause, args = _where([("id=?", event_id), ("mission_id=?", mission_id),
                               ("zone=?", zone), ("category=?", category),
                               ("end_utc>=?", utc(start_utc) if start_utc else None),
                               ("start_utc<=?", utc(end_utc) if end_utc else None)])
        with self.connection() as db:
            rows = _rows(db.execute(f"SELECT * FROM events{clause} ORDER BY end_utc DESC,id DESC LIMIT ? OFFSET ?",
                                    [*args, limit, offset]))
            return self._evidence(db, rows, "event")

    def alerts(self, *, mission_id=None, limit=50, offset=0):
        clause, args = _where([("e.mission_id=?", mission_id)])
        with self.connection() as db:
            rows = _rows(db.execute(
                f"""SELECT a.*,e.mission_id,e.zone,e.category FROM alerts a
                    JOIN events e ON e.id=a.event_id{clause}
                    ORDER BY a.timestamp_utc DESC,a.id DESC LIMIT ? OFFSET ?""", [*args, limit, offset]
            ))
            return self._evidence(db, rows, "alert")

    def observations(self, *, zone=None, category=None, as_of=None):
        clause, args = _where([("f.zone=?", zone), ("o.category=?", category),
                               ("f.timestamp_utc<=?", as_of)])
        with self.connection() as db:
            return _observations(db.execute(OBSERVATIONS + clause + " ORDER BY f.timestamp_utc,o.id", args))

    def zones(self, *, zone=None, category=None, as_of=None):
        from app.memory import memory_state

        clause, args = _where([("zone=?", zone), ("category=?", category)])
        with self.connection() as db:
            keys = list(db.execute("SELECT zone,category FROM zone_categories" + clause + " ORDER BY zone,category", args))
            latest = db.execute("SELECT MAX(timestamp_utc) FROM frames").fetchone()[0]
        clock = utc(as_of) if as_of else latest or now_utc()
        results = []
        for key in keys:
            filters = dict(key)
            result = memory_state(self.observations(**filters, as_of=clock), as_of=clock)
            results.append({**result, **filters,
                            "clock_basis": "EXPLICIT_AS_OF" if as_of else "LATEST_SOURCE_TIME"})
        return results

    def validate(self, claim):
        from app.contracts import validate_claim

        zone, category = claim.get("zone"), claim.get("category")
        rows = self.observations(zone=zone, category=category) if isinstance(zone, str) and isinstance(category, str) else []
        return validate_claim(claim, rows)

    def summary(self, mission_id=None):
        if not mission_id:
            missions = self.missions()
            mission_id = missions[0]["id"] if missions else None
        events = self.events(mission_id=mission_id, limit=20)
        alerts = self.alerts(mission_id=mission_id, limit=20)
        with self.connection() as db:
            window = db.execute(
                "SELECT source_kind,analysis_status,COUNT(*) AS n FROM frames WHERE mission_id=? GROUP BY 1,2",
                (mission_id,),
            ).fetchall()
            event_count = db.execute("SELECT COUNT(*) FROM events WHERE mission_id=?", (mission_id,)).fetchone()[0]
            alert_count = db.execute(
                "SELECT COUNT(*) FROM alerts a JOIN events e ON e.id=a.event_id WHERE e.mission_id=?", (mission_id,)
            ).fetchone()[0]
            video_samples = _rows(db.execute(
                """SELECT id AS frame_id,offset_ms,caption,model_id,inference_mode,quality
                   FROM frames WHERE mission_id=? AND source_kind='VLM' AND caption IS NOT NULL
                       AND analysis_status='ANALYZED' AND model_id IS NOT NULL
                   ORDER BY frame_number LIMIT 8""", (mission_id,)
            ))
        counts = {}
        analysis_counts = {}
        for row in window:
            source = row["source_kind"]
            counts[source] = counts.get(source, 0) + row["n"]
            status = row["analysis_status"]
            analysis_counts[status] = analysis_counts.get(status, 0) + row["n"]
        return {
            "mission_id": mission_id, "frame_count": sum(counts.values()),
            "analyzed_count": sum(row["n"] for row in window if row["analysis_status"] == "ANALYZED"),
            "event_count": event_count, "alert_count": alert_count, "events": events, "alerts": alerts,
            "evidence_ids": sorted({eid for row in events for eid in row["evidence_ids"]})[:200],
            "source_counts": counts, "analysis_counts": analysis_counts, "video_samples": video_samples,
        }
