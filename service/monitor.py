"""Read-only unit health, timestamp validation and bounded snapshot storage."""
import json
from contextlib import closing, contextmanager
import math
import re
import sqlite3
import threading
import time

from sensors import FANS

METRICS = {"temperature": ("°C", -60, 200), "power": ("W", 0, 2000), "utilization": ("%", 0, 100)}
FAILSAFE = "Monitoring only. Automatic maximum-cooling fallback unverified."
MAX_SOURCES = 8


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


class Guest:
    """Authenticated guest telemetry registry.

    Holds independent state per source and per GPU so concurrent guests
    (e.g. one VM per GPU) can publish at the same time without
    overwriting each other. A GPU is owned by exactly one source while
    that source is fresh; a conflicting claim is rejected, and a stale
    owner's GPU can be taken over by another source (guest restart or
    GPU migration recovery). Sources without a ``source`` field use the
    legacy ``"single"`` id, preserving the original single-guest,
    multi-GPU configuration. The merged ``current()`` view is for
    monitoring only; cooling zones must consume per-GPU samples through
    :meth:`gpu` so one GPU can never influence another's fan.
    """

    def __init__(self, ttl, allowed_sources=None, source_map=None):
        self.ttl = ttl
        self.allowed = set(allowed_sources) if allowed_sources else None
        # Client IP -> source id: the receiver-side identity. When
        # configured, the sender-provided "source" field is validated
        # against this mapping instead of being trusted. The config is
        # written source-id -> IP and inverted here for IP lookup.
        self.source_map = ({ip: src for src, ip in source_map.items()}
                           if source_map else None)
        self.lock = threading.Lock()
        self.sources = {}
        self.owner = {}

    def _resolve_source(self, data, source_ip):
        claimed = data.get("source")
        if claimed is not None and (not isinstance(claimed, str) or not 1 <= len(claimed) <= 64):
            raise ValueError("Invalid telemetry source")
        if self.source_map is not None:
            # Enforcement mode: only mapped client IPs may publish, and
            # the sender-provided source field must agree with the
            # mapping (or be absent). Unmapped IPs cannot claim a
            # mapped identity even with the shared bearer credential.
            if source_ip not in self.source_map:
                raise ValueError("Unauthorized telemetry source")
            source = self.source_map[source_ip]
            if claimed is not None and claimed != source:
                raise ValueError("Source identity mismatch")
            return source
        if claimed is None:
            return "single"
        return claimed

    def receive(self, data, now=None, clock=None, source_ip=None):
        now = time.time() if now is None else now
        clock = time.monotonic() if clock is None else clock
        if not isinstance(data, dict):
            raise ValueError("Invalid sample")
        ts, devices, errors = (data.get(k) for k in ("timestamp", "devices", "errors"))
        if not finite(ts) or ts < now - self.ttl or ts > now + 2:
            raise ValueError("Sample expired or clocks out of sync")
        if not isinstance(devices, list) or len(devices) > 16 or not isinstance(errors, list) or len(errors) > 64:
            raise ValueError("Invalid telemetry inventory")
        if any(not isinstance(s, str) or len(s) > 512 for s in errors):
            raise ValueError("Invalid error details")
        source = self._resolve_source(data, source_ip)
        if self.allowed is not None and source not in self.allowed:
            raise ValueError("Unauthorized telemetry source")
        seen = set()
        for gpu in devices:
            if not isinstance(gpu, dict):
                raise ValueError("Invalid device")
            uuid, name = gpu.get("uuid"), gpu.get("name")
            if not isinstance(uuid, str) or not re.fullmatch(r"GPU-[a-fA-F0-9-]{8,64}", uuid) or uuid in seen:
                raise ValueError("Missing or duplicate GPU UUID")
            if not isinstance(name, str) or not 1 <= len(name) <= 128:
                raise ValueError("Invalid GPU name")
            seen.add(uuid)
            for key, (_, lo, hi) in METRICS.items():
                if key not in gpu or gpu[key] is not None and (not finite(gpu[key]) or not lo <= gpu[key] <= hi):
                    raise ValueError("Invalid " + key)
        with self.lock:
            # Bound the registry: expired sources are reclaimed (their
            # packet bodies and ownership entries dropped) before a new
            # source is admitted, and the live-source count never
            # exceeds MAX_SOURCES.
            if source not in self.sources and len(self.sources) >= MAX_SOURCES:
                expired = [src for src, slot in self.sources.items()
                           if clock >= slot["deadline"]]
                for src in expired:
                    del self.sources[src]
                for uuid, owner in list(self.owner.items()):
                    if owner not in self.sources:
                        del self.owner[uuid]
                if len(self.sources) >= MAX_SOURCES:
                    raise ValueError("Too many telemetry sources")
            # Validate the whole packet before committing anything: a
            # rejected packet must never alter GPU ownership or the
            # source slot (a later device or the ordering check could
            # otherwise leave a partial, false reservation behind).
            for gpu in devices:
                uuid = gpu["uuid"]
                owner = self.owner.get(uuid)
                if owner is not None and owner != source:
                    slot = self.sources.get(owner)
                    if slot is not None and clock < slot["deadline"]:
                        raise ValueError("Conflicting identity for " + uuid)
            slot = self.sources.get(source)
            if slot is not None and clock < slot["deadline"] and ts <= slot["last"]["timestamp"]:
                raise ValueError("Out-of-order telemetry")
            for gpu in devices:
                self.owner[gpu["uuid"]] = source
            # Prune historical bindings this source no longer publishes:
            # ownership state stays bounded by the current inventory.
            current = {gpu["uuid"] for gpu in devices}
            for uuid, owner in list(self.owner.items()):
                if owner == source and uuid not in current:
                    del self.owner[uuid]
            self.sources[source] = {
                "last": data,
                "deadline": clock + self.ttl - max(0, now - ts),
            }

    def current(self, clock=None):
        """Merged monitoring view: every fresh source's devices, errors and
        the newest timestamp across them. One source's samples can never
        overwrite or hide another source's GPUs."""
        clock = time.monotonic() if clock is None else clock
        with self.lock:
            fresh = [(source, slot) for source, slot in self.sources.items()
                     if clock < slot["deadline"]]
            if not fresh:
                return ("never received" if not self.sources else "stale"), None
            devices, errors, sources, ts = [], [], [], None
            for source, slot in fresh:
                packet = slot["last"]
                if ts is None or packet["timestamp"] > ts:
                    ts = packet["timestamp"]
                sources.append(source)
                devices.extend(packet["devices"])
                errors.extend(packet["errors"])
            return "fresh", {"timestamp": ts, "devices": devices,
                             "errors": errors, "sources": sources}

    def gpu(self, uuid, clock=None):
        """Per-GPU sample for cooling zones: fresh only while the owning
        source is fresh and still publishes this exact GPU."""
        clock = time.monotonic() if clock is None else clock
        with self.lock:
            owner = self.owner.get(uuid)
            if owner is None:
                return "never received", None
            slot = self.sources.get(owner)
            if slot is None or clock >= slot["deadline"]:
                return "stale", None
            packet = slot["last"]
            matches = [d for d in packet["devices"] if d["uuid"] == uuid]
            if len(matches) != 1:
                return "identity unavailable", None
            return "fresh", {"timestamp": packet["timestamp"], "devices": matches,
                             "errors": packet["errors"]}


def add_gpus(rows, packet, source):
    errors = list(packet["errors"])
    for gpu in packet["devices"]:
        for metric, (unit, _, _) in METRICS.items():
            row = dict(label=gpu["name"], device=gpu["uuid"], source=source,
                       metric=metric, value=gpu[metric], unit=unit)
            if metric == "power" and gpu[metric] is None:
                # Match the NVML return code for this GPU and field only.
                unsupported = f"{gpu['uuid']} power rc=3"
                if unsupported in errors:
                    row["availability"] = "unsupported"
                    errors = [error for error in errors if error != unsupported]
            rows[f"{source}/{gpu['uuid']}/{metric}"] = row
    return errors


def assess(config, rows, missing, errors):
    alarms = list(errors)
    alarms.extend("Missing sensor: " + key for key in sorted(missing))
    for key, row in rows.items():
        value, metric, driver = row["value"], row["metric"], row["source"]
        if value is None:
            if row.get("availability") != "unsupported":
                alarms.append("Unavailable: " + key)
        elif metric in ("fault", "alarm") and value != 0:
            alarms.append("Sensor reports fault/alarm: " + key)
        elif metric == "speed" and value <= 0:
            alarms.append("Fan stalled: " + row["label"])
        elif metric == "temperature":
            group = {"nvme": "nvme", "coretemp": "cpu", "guest": "gpu", "local-nvml": "gpu", "nouveau": "gpu"}.get(driver)
            if group is None:
                group = "ambient" if "ambient" in row["label"].lower() else "cpu"
            if value >= config["thresholds_c"][group]:
                alarms.append(f"{key} at {value:g} °C exceeds {group} alarm threshold")
    hp = [r for r in rows.values() if r["source"] in ("hp", "hp_wmi", "hp_wmi_sensors")]
    for fan in FANS:
        for metric in ("speed", "fault"):
            hits = [r for r in hp if r["label"].strip().casefold() == fan.casefold() and r["metric"] == metric]
            if len(hits) != 1 or hits[0]["value"] is None:
                alarms.append(f"{fan}: {metric} missing or ambiguous")
            elif metric == "speed" and 0 < hits[0]["value"] < config["fan_min_rpm"][fan]:
                alarms.append(f"{fan}: below configured RPM alarm")
    for name, predicate in (
        ("Ambient", lambda r: "ambient" in r["label"].lower() and r in hp),
        ("CPU package", lambda r: r["source"] == "coretemp" and "package" in r["label"].lower()),
        ("CPU core", lambda r: r["source"] == "coretemp" and "core" in r["label"].lower()),
        ("NVMe", lambda r: r["source"] == "nvme"),
    ):
        if not any(r["metric"] == "temperature" and r["value"] is not None and predicate(r) for r in rows.values()):
            alarms.append(name + " temperature unavailable")
    temps = [r for r in rows.values() if r["source"] in ("guest", "local-nvml")
             and r["metric"] == "temperature" and r["value"] is not None]
    for model in config["expected_gpus"]:
        if not any(model.casefold() in r["label"].casefold() for r in temps):
            alarms.append("Missing GPU temperature and identity: " + model)
    for uuid in config["expected_gpu_uuids"]:
        if not any(uuid == r["device"] for r in temps):
            alarms.append("Missing GPU temperature: " + uuid)
    return alarms


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript("""PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS samples(id INTEGER PRIMARY KEY, ts REAL, body TEXT);
                CREATE INDEX IF NOT EXISTS samples_ts ON samples(ts);
                CREATE TABLE IF NOT EXISTS expected(sensor TEXT PRIMARY KEY);""")
            self.expected = {row[0] for row in db.execute("SELECT sensor FROM expected")}

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            yield db

    def save(self, snapshot, host_keys, retention):
        new = set(host_keys) - self.expected
        with self.connect() as db:
            db.executemany("INSERT OR IGNORE INTO expected VALUES (?)", ((key,) for key in new))
            db.execute("INSERT INTO samples(ts,body) VALUES (?,?)",
                       (snapshot["timestamp"], json.dumps(snapshot, allow_nan=False)))
            db.execute("DELETE FROM samples WHERE ts < ?", (snapshot["timestamp"] - retention * 86400,))
        self.expected.update(new)

    def history(self, key, hours):
        now = time.time()
        bucket = max(1, int(hours * 3600 / 180))
        with self.connect() as db:
            records = db.execute("""SELECT ts,body FROM samples WHERE id IN
                (SELECT max(id) FROM samples WHERE ts BETWEEN ? AND ? GROUP BY CAST(ts/? AS INTEGER))
                ORDER BY ts""", (now-hours*3600, now, bucket))
            return [[ts, json.loads(body)["sensors"].get(key, {}).get("value")] for ts, body in records]
