import base64
import copy
import json
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch
from urllib import error, request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "service"))
from gpu import Nvml
from monitor import Guest, Store, add_gpus, assess
from sensors import FANS, discover
from server import HttpsServer, Monitor, handler
from agent import publish

CFG = json.loads((ROOT / "service" / "config.example.json").read_text())


def packet(ts):
    return {"timestamp": ts, "errors": [], "devices": [
        {"uuid": "GPU-abcd0123", "name": "Tesla P100", "temperature": 51, "power": 29.5, "utilization": 0},
        {"uuid": "GPU-98765432", "name": "RTX A400", "temperature": 44, "power": None, "utilization": 7}]}


class Monitoring(unittest.TestCase):
    def test_sender_recovers_with_a_new_measurement(self):
        client = MagicMock()
        success = MagicMock()
        success.__enter__.return_value.status = 204
        client.open.side_effect = [OSError("offline"), success]
        with patch("agent.time.sleep", side_effect=[None, KeyboardInterrupt]), \
             self.assertLogs(level="WARNING") as logs, self.assertRaises(KeyboardInterrupt):
            publish("https://host/api/telemetry", "fixture", 1, client, iter([packet(100), packet(101)]))
        sent = [call.args[0] for call in client.open.call_args_list]
        self.assertEqual([json.loads(req.data)["timestamp"] for req in sent], [100, 101])
        self.assertEqual(sent[1].get_header("Authorization"), "Bearer fixture")
        self.assertIn("restored", logs.output[-1])

    def test_guest_expiry_replay_order_reconnect(self):
        guest = Guest(5)
        self.assertEqual(guest.current()[0], "never received")
        guest.receive(packet(99), now=100, clock=10)
        self.assertEqual(guest.current(13.9)[0], "fresh")
        with self.assertRaises(ValueError):
            guest.receive(packet(99), now=100, clock=11)
        self.assertEqual(guest.current(14), ("stale", None))
        for bad in (90, 105, float("nan")):
            with self.assertRaises(ValueError):
                guest.receive(packet(bad), now=100, clock=15)
        guest.receive(packet(120), now=120, clock=30)
        self.assertEqual(len(guest.current(30)[1]["devices"]), 2)

    def test_nvml_enumeration_and_units(self):
        class Fake(Nvml):
            def __init__(self):
                self.closed = False
            def string(self, fn, handle):
                return {"nvmlDeviceGetName":"P100", "nvmlDeviceGetUUID":"GPU-abcd0123"}[fn]
            def call(self, fn, types, *args):
                if fn == "nvmlInit_v2": return 0
                if fn == "nvmlShutdown": self.closed = True; return 0
                if fn == "nvmlDeviceGetUtilizationRates": return 3
                args[-1]._obj.value = {"nvmlDeviceGetCount_v2":1, "nvmlDeviceGetHandleByIndex_v2":5,
                                      "nvmlDeviceGetTemperature":52, "nvmlDeviceGetPowerUsage":29250}[fn]
                return 0
        fake = Fake()
        devices, errors = fake.devices()
        self.assertTrue(fake.closed)
        self.assertEqual(devices[0]["power"], 29.25)
        self.assertIsNone(devices[0]["utilization"])
        self.assertIn("rc=3", errors[0])

    def test_guest_stream_reuses_session_and_recovers_from_lost_inventory(self):
        from contextlib import closing, nullcontext
        from gpu import samples

        device = {"temperature": 39, "power": None}
        with patch("gpu.Nvml") as create, closing(samples()) as stream:
            reader = create.return_value
            reader.session.side_effect = [nullcontext(0), nullcontext(0)]
            reader.read_devices.side_effect = [
                ([device], ["power rc=3"]), ([device], ["power rc=3"]),
                ([], ["enumeration failed"]), ([device], ["power rc=3"])]
            self.assertEqual(next(stream)["devices"], [device])
            self.assertEqual(next(stream)["devices"], [device])
            self.assertEqual(next(stream)["devices"], [])
            self.assertEqual(create.call_count, 1)
            self.assertEqual(next(stream)["devices"], [device])
            self.assertEqual(create.call_count, 2)

    def test_hwmon_renumbering_fault_and_disappearance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            node = root / "hwmon14"
            node.mkdir()
            (node / "name").write_text("hp_wmi_sensors")
            for i, label in enumerate(FANS, 1):
                for suffix, value in (("input","1000"),("label",label),("fault","0")):
                    (node / f"fan{i}_{suffix}").write_text(value)
            with patch("sensors.backing", return_value=Path("/devices/HP-WMI")):
                original = discover(root)
                self.assertEqual(len(original), 12)
                new = root / "hwmon3"
                node.rename(new)
                self.assertEqual(discover(root), original)
                (new / "fan6_input").write_text("0")
                (new / "fan6_fault").write_text("1")
                alarms = assess(CFG, discover(root), [], [])
                self.assertIn("Fan stalled: Aux Fan", alarms)
                self.assertTrue(any("fault/alarm" in text for text in alarms))
                (new / "fan6_input").unlink()
                self.assertIn("Aux Fan: speed missing or ambiguous", assess(CFG, discover(root),[],[]))

    def test_restart_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history"
            store = Store(path)
            ts = time.time()
            store.save({"timestamp":ts,"sensors":{"sensor":{"value":21}}}, {"sensor"}, 7)
            restarted = Store(path)
            self.assertIn("sensor", restarted.expected)
            self.assertEqual(restarted.history("sensor",1), [[ts,21]])
            mon = Monitor(CFG, restarted)
            self.assertFalse(mon.live()["maximum_verified"])
            self.assertTrue(mon.live()["maximum_required"])
            mon.guest.receive(packet(time.time()))
            self.assertTrue(any(k.startswith("guest/") for k in mon.live()["sensors"]))
            with patch("monitor.time.monotonic", return_value=time.monotonic() + 60):
                result = mon.live()
            self.assertEqual(result["guest"], "stale")
            self.assertFalse(any(k.startswith("guest/") for k in result["sensors"]))
            self.assertTrue(any("P100" in alarm for alarm in result["alarms"]))

    def test_optional_power_preserves_temperature_and_unexpected_power_alarms(self):
        data = packet(time.time())
        p100, a400 = data["devices"]
        p100["temperature"] = 85
        p100["power"] = None
        a400["temperature"] = None
        data["errors"] = [f"{a400['uuid']} power rc=3", f"{a400['uuid']} temperature rc=3",
                          f"{p100['uuid']} power rc=999"]
        rows = {}
        errors = add_gpus(rows, data, "guest")
        key = f"guest/{a400['uuid']}/power"
        self.assertEqual(rows[key]["availability"], "unsupported")
        self.assertIsNone(rows[key]["value"])
        alarms = assess(CFG, rows, [], errors)
        self.assertFalse(any(a400["uuid"] in a and "power" in a for a in alarms))
        self.assertTrue(any(p100["uuid"] in a and "exceeds" in a for a in alarms))
        self.assertIn(f"{a400['uuid']} temperature rc=3", alarms)
        self.assertIn(f"{p100['uuid']} power rc=999", alarms)

    def test_invalid_packets_and_missing_metrics(self):
        for value in (-1, 101, float("nan")):
            p = packet(100)
            p["devices"][0]["utilization"] = value
            with self.assertRaises(ValueError):
                Guest(5).receive(p, now=100)
        p = packet(100)
        p["devices"].append(copy.copy(p["devices"][0]))
        with self.assertRaises(ValueError):
            Guest(5).receive(p, now=100)
        rows = {}
        add_gpus(rows, packet(100), "guest")
        self.assertTrue(any("power" in a for a in assess(CFG, rows, [], [])))


class HttpsIntegration(unittest.TestCase):
    def test_tls_auth_roles_timestamp_and_dashboard(self):
        openssl = shutil.which("openssl")
        if not openssl:
            self.skipTest("openssl needed to create temporary loopback certificate")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            key, cert = root/"key", root/"cert"
            subprocess.run([openssl,"req","-newkey","rsa:2048","-nodes","-x509","-days","1",
                            "-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost",
                            "-keyout",str(key),"-out",str(cert)], check=True, capture_output=True)
            mon = Monitor(CFG, Store(root/"history"))
            basic = b"Basic "+base64.b64encode(b"operator:fixture")
            srv = HttpsServer(("127.0.0.1",0),handler(mon,basic,b"Bearer fixture-token"))
            srv.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            srv.context.load_cert_chain(cert,key)
            url = f"https://localhost:{srv.server_port}"
            sslctx = ssl.create_default_context(cafile=str(cert))
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            def send(path, auth="", data=None):
                req = request.Request(url+path, data=data, headers={"Authorization":auth})
                with request.urlopen(req, context=sslctx, timeout=4) as reply:
                    return reply.status, reply.read()
            try:
                for uri, auth, data, code in [("/", "", None, 401),("/api/live","Bearer fixture-token",None,401),
                                              ("/api/telemetry",basic.decode(),b"{}",403),
                                              ("/api/telemetry","Bearer fixture-token",b"{}",400)]:
                    with self.assertRaises(error.HTTPError) as denied:
                        send(uri,auth,data)
                    self.assertEqual(denied.exception.code,code)
                    denied.exception.close()
                self.assertEqual(send("/api/telemetry","Bearer fixture-token",json.dumps(packet(time.time())).encode())[0],204)
                self.assertEqual(json.loads(send("/api/live",basic.decode())[1])["guest"],"fresh")
                self.assertIn(b"Live sensors",send("/",basic.decode())[1])
            finally:
                srv.shutdown()
                srv.server_close()
                thread.join()
