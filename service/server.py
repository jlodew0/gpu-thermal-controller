"""GPU thermal monitor and authenticated guest receiver. Firmware owns all fans."""
import base64
import hmac
import json
import logging
import os
from pathlib import Path
import re
import ssl
import threading
from p100_pwm import Supervisor
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from gpu import sample
from monitor import FAILSAFE, Guest, Store, add_gpus, assess
from sensors import discover, read

ROOT = Path(__file__).resolve().parent


def native_gpu_bound():
    driver = Path("/sys/bus/pci/drivers/nvidia")
    return any(read(p / "class").startswith("0x03") for p in driver.glob("*:*"))


def expected_sensor_keys(expected, keys, pci_root=Path("/sys/bus/pci/devices")):
    """Historical sensor keys that may legitimately disappear.

    A key like ``nouveau/<bdf>/temp1/temperature`` recorded while a GPU
    was host-bound to nouveau stops existing when the card is passed
    through to a guest (vfio-pci binding exposes no hwmon). Such keys
    are dropped from the missing set only when the PCI device is
    currently vfio-bound; every other missing key still alarms.
    """
    missing = expected - keys
    relevant = set()
    for key in missing:
        parts = key.split("/")
        if (len(parts) >= 2 and parts[0] == "nouveau"
                and re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]", parts[1])):
            try:
                driver = (pci_root / parts[1] / "driver").resolve().name
            except OSError:
                driver = None
            if driver == "vfio-pci":
                continue
        relevant.add(key)
    return relevant


class Monitor:
    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store
        self.guest = Guest(cfg["guest_ttl_seconds"], cfg.get("allowed_sources"),
                           cfg.get("sources"))
        self.lock = threading.Lock()
        self.host = None
        self.last_alarms = None
        if cfg.get("p100_pwm_enabled") is True:
            zones = cfg.get("cooling_zones")
            if zones is None:
                zones = [{"fan": "Aux Fan",
                          "gpu_uuid": os.environ.get("GPU_THERMAL_P100_UUID", "")}]
            self.pwm = Supervisor(self.guest, zones)
        else:
            self.pwm = None

    def poll(self):
        started, clock = time.time(), time.monotonic()
        rows = discover()
        keys = set(rows)
        errors = []
        if native_gpu_bound():
            packet = sample()
            errors.extend(add_gpus(rows, packet, "local-nvml"))
        missing = expected_sensor_keys(self.store.expected, keys)
        with self.lock:
            self.host = (started, clock, rows, missing, errors)
        snapshot = self.live()
        self.store.save(snapshot, keys, self.cfg["retention_days"])
        alarms = tuple(sorted(snapshot["alarms"]))
        if alarms != self.last_alarms:
            logging.warning("Alarm state: %s", ", ".join(alarms) or "clear")
            self.last_alarms = alarms

    def live(self):
        with self.lock:
            host = self.host
        now = time.time()
        stale = host is None or time.monotonic() - host[1] >= self.cfg["stale_seconds"]
        rows = {} if stale else dict(host[2])
        errors = ["Host sample stale or unavailable"] if stale else list(host[4])
        missing = set() if stale else host[3]
        state, packet = self.guest.current()
        if packet:
            errors.extend(add_gpus(rows, packet, "guest"))
        alarms = assess(self.cfg, rows, missing, errors)
        result = dict(timestamp=now, host_sample=host[0] if host else None,
                    guest_sample=packet["timestamp"] if packet else None,
                    guest=state, sensors=rows, alarms=alarms, mode="Monitoring only",
                    failsafe=FAILSAFE, maximum_required=bool(alarms), maximum_verified=False)

        if self.pwm:
            info = self.pwm.snapshot()
            reason = info["reason"]
            result.update(mode="P100 blower supervision", controller=info,
                          failsafe=" · ".join(filter(None, (reason, info["status"]))),
                          maximum_required=bool(reason or alarms))
            if reason:
                alarms.append(reason)
        return result

    def loop(self):
        while True:
            self.poll()
            time.sleep(self.cfg["interval_seconds"])


def handler(monitor, account, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, data=b"", mime="application/json", challenge=False):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if challenge:
                self.send_header("WWW-Authenticate", 'Basic realm="GPU thermal monitor"')
            self.end_headers()
            self.wfile.write(data)

        def authorized(self, expected):
            return hmac.compare_digest(self.headers.get("Authorization", "").encode(), expected)

        def do_GET(self):
            if not self.authorized(account):
                return self.reply(401, challenge=True)
            url = urlsplit(self.path)
            if url.path == "/":
                return self.reply(200, (ROOT / "dashboard.html").read_bytes(), "text/html; charset=utf-8")
            if url.path == "/api/live":
                data = monitor.live()
            elif url.path == "/api/history":
                query = parse_qs(url.query)
                key = query.get("sensor", [""])[0]
                try:
                    hours = int(query.get("hours", ["1"])[0])
                except ValueError:
                    return self.reply(400)
                if not key or len(key) > 256 or hours not in (1, 6, 24, 168):
                    return self.reply(400)
                data = monitor.store.history(key, hours)
            else:
                return self.reply(404)
            self.reply(200, json.dumps(data, allow_nan=False).encode())

        def do_POST(self):
            if self.path != "/api/telemetry":
                return self.reply(404)
            if not self.authorized(token):
                return self.reply(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 32768:
                    return self.reply(413)
                monitor.guest.receive(json.loads(self.rfile.read(size)),
                                      source_ip=self.client_address[0])
            except (ValueError, UnicodeError, RecursionError):
                return self.reply(400)
            return self.reply(204)
    return Handler


class HttpsServer(ThreadingHTTPServer):
    daemon_threads = True

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(4)
        return self.context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), addr


def main():
    cfg = json.loads(Path("/etc/gpu-thermal-manager/config.json").read_text())
    if cfg["mode"] != "monitor" or not (1 <= cfg["interval_seconds"] < cfg["stale_seconds"] <= 300
            and 1 <= cfg["retention_days"] <= 90 and 1 <= cfg["guest_ttl_seconds"] <= 60):
        raise ValueError("Invalid monitoring mode or timing limits")
    creds = Path(os.environ["CREDENTIALS_DIRECTORY"])
    password, token = [(creds / name).read_bytes().strip() for name in ("dashboard-password", "agent-token")]
    if min(len(password), len(token)) < 24:
        raise ValueError("Missing service credentials")
    mon = Monitor(cfg, Store("/var/lib/gpu-thermal-manager/history.sqlite"))
    http = HttpsServer((cfg["listen"], cfg["port"]), handler(mon,
                       b"Basic " + base64.b64encode(b"operator:" + password), b"Bearer " + token))
    http.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    http.context.minimum_version = ssl.TLSVersion.TLSv1_2
    http.context.load_cert_chain("/etc/gpu-thermal-manager/host.crt", creds / "tls-key")
    # Keep sampling in the main thread so systemd can recover from collector failure.
    threading.Thread(target=http.serve_forever, daemon=True).start()
    if mon.pwm:
        threading.Thread(target=mon.pwm.run, daemon=True).start()
    mon.loop()


if __name__ == "__main__":
    main()
