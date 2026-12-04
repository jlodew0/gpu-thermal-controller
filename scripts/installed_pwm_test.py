"""Supervised installed-blower test, using authenticated live GPU measurements on the host."""
import base64
import json
import math
import os
import ssl
import subprocess
from statistics import median
import time
from pathlib import Path
from urllib.request import Request, urlopen

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from client import Client

PORT = os.environ.get("GPU_THERMAL_CONTROLLER_PORT", "")
P100 = os.environ.get("GPU_THERMAL_P100_UUID", "")
ETC = Path(os.environ.get("GPU_THERMAL_ETC", "/etc/gpu-thermal-manager"))
VMID = os.environ.get("GPU_THERMAL_VMID", "100")
FULL = "OK P100-FAN fw=1.2.4 protocol=1"


def run():
    if not PORT or not P100:
        raise RuntimeError("GPU_THERMAL_CONTROLLER_PORT and GPU_THERMAL_P100_UUID are required")
    cfg = json.loads((ETC / "config.json").read_text())
    context = ssl.create_default_context(cafile=str(ETC / "host.crt"))
    auth = base64.b64encode(b"operator:" + (ETC / "dashboard-password").read_bytes().strip()).decode()
    request = Request(f"https://{cfg['listen']}:{cfg['port']}/api/live", headers={"Authorization": "Basic " + auth})
    node, = [d for d in Path("/sys/class/hwmon").glob("hwmon*")
             if (d/"name").read_text().strip() == "hp_wmi_sensors" and (d/"fan6_label").read_text().strip() == "Aux Fan"]

    def sample():
        with urlopen(request, context=context, timeout=1) as resp:
            live = json.load(resp)
        ts = live["guest_sample"]
        if live["guest"] != "fresh" or ts is None or not 0 <= time.time()-ts < 2.5:
            raise RuntimeError("stale P100 telemetry")
        gpu = live["sensors"]
        key = "guest/" + P100 + "/"
        temp = gpu[key+"temperature"]["value"]
        rpm = int((node/"fan6_input").read_text())
        fault = int((node/"fan6_fault").read_text())
        if gpu[key+"utilization"]["value"] != 0 or not 0 < temp < 45 or rpm < 1000 or fault:
            raise RuntimeError(f"idle/thermal/tach guard: temp={temp} rpm={rpm} fault={fault}")
        return ts, temp, rpm, fault

    if subprocess.check_output(["qm","status",VMID],text=True).strip() != "status: running":
        raise RuntimeError("VM unavailable")
    if subprocess.run(["fuser","-v",PORT]).returncode != 1:
        raise RuntimeError("serial port busy")
    _, baseline, full_rpm, _ = sample()
    if full_rpm < 3700:
        raise RuntimeError(f"full cooling precheck {full_rpm}")
    c = Client(PORT)
    try:
        if c.send("ID") != FULL: raise RuntimeError("unexpected firmware")
        print(c.send("CONFIG"),flush=True)
        last_ts = -1
        last_temp = baseline

        def guarded():
            nonlocal last_temp
            ts, temp, rpm, fault = sample()
            if ts < last_ts or temp >= baseline+5 or temp > last_temp+2:
                raise RuntimeError(f"unexpected temperature or clock change: {temp} C")
            last_temp = temp
            return ts,temp,rpm,fault

        speeds = []
        for duty in (100,75,50,25):
            plateau = []
            start = time.monotonic()
            while time.monotonic()-start < 30:
                ts,temp,rpm,fault = guarded()
                c.send("HB ON")
                if ts > last_ts:
                    age = math.ceil((time.time()-ts)*1000)
                    if not 0 <= age < 2500: raise RuntimeError("sample expired")
                    c.send(f"TEMP {math.ceil(temp)} {age}")
                    last_ts = ts
                c.send(f"MAN {duty}")
                reply = c.send("STATUS")
                fields = dict(item.split("=") for item in reply.split()[3:])
                print(time.strftime("%T"),duty,reply,f"rpm={rpm} tempC={temp} fault={fault}",flush=True)
                if not reply.startswith("OK MANUAL NONE ") or int(fields["req"]) < duty:
                    raise RuntimeError("unexpected controller state")
                if fields["req"] == fields["applied"]:
                    plateau.append(rpm)
                else:
                    plateau.clear()
                if len(plateau) >= 14:
                    speeds.append(median(plateau[-7:]))
                    break
                time.sleep(0.7)
            else: raise RuntimeError("ramp did not settle")
        # Leave port open but send zero bytes; reopening can reset the MCU.
        start = time.monotonic()
        recovery = []
        while time.monotonic()-start < 14:
            ts,temp,rpm,fault = guarded()
            recovery.append(rpm)
            print(time.strftime("%T"),"silent",f"rpm={rpm} tempC={temp} fault={fault}",flush=True)
            time.sleep(0.7)
        reply = c.send("STATUS")
        print(reply,flush=True)
        if not any(reply.startswith(f"OK FAILSAFE {reason} req=100 applied=100 ") for reason in ("STALE", "LINK")) or not 0.9*speeds[0] <= median(recovery[-5:]) <= 1.1*speeds[0]:
            raise RuntimeError("link loss full cooling unconfirmed")
        if any(low >= 0.95 * high for high, low in zip(speeds, speeds[1:])):
            raise RuntimeError(f"physical response unconfirmed: {speeds}")
    finally:
        try: print("restore",c.send("FAULT"),c.send("STATUS"),flush=True)
        finally: c.port.close()


if __name__ == "__main__":
    run()
