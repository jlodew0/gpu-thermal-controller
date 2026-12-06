"""Host-side GPU PWM supervisor. Only authenticated guest samples can renew cooling leases."""
from collections import deque
from statistics import median
import math
import os
import time
from pathlib import Path

# Site configuration. The supervisor refuses to start with the empty
# defaults; set the environment variables to the validated site values.
# Validated reference site: P100 GPU UUID, controller at the USB CDC
# by-id path, QEMU guest as VMID 100.
UUID = os.environ.get("GPU_THERMAL_P100_UUID", "")
PORT = os.environ.get("GPU_THERMAL_CONTROLLER_PORT", "")
VM_SCOPE = os.environ.get("GPU_THERMAL_VM_SCOPE", "/sys/fs/cgroup/qemu.slice/100.scope/cgroup.events")
SAFETY_HOLD = os.environ.get("GPU_THERMAL_SAFETY_HOLD", "/etc/gpu-thermal-manager/p100-safety-hold")
CURVE = "35 35 35 40 50 60 75 90 100"
CONFIG = "OK min=35 offline=100 hyst=2 curve=" + CURVE.replace(" ", ",")


def aux():
    for node in Path("/sys/class/hwmon").glob("hwmon*"):
        if (node / "name").read_text().strip() == "hp_wmi_sensors":
            if (node / "fan6_label").read_text().strip() == "Aux Fan":
                return int((node/"fan6_input").read_text()), int((node/"fan6_fault").read_text())
    raise OSError("HP AUX fan 6 unavailable")


def vm_present():
    events = Path(VM_SCOPE)
    try:
        flags = dict(line.split() for line in events.read_text().splitlines())
        return flags.get("populated") == "1" and flags.get("frozen") == "0"
    except OSError:
        return False


def demand(packet, now, last, rpm, fault, vm, uuid=UUID):
    if fault or not 1000 <= rpm <= 5000:
        return "AUX tach or fault", None
    if not vm or packet is None:
        return "VM or guest telemetry unavailable", None
    ts = packet["timestamp"]
    if ts < last or not 0 <= now-ts < 2.5:
        return "P100 telemetry stale", None
    matches = [d for d in packet["devices"] if d["uuid"] == uuid]
    if len(matches) != 1:
        return "P100 identity unavailable", None
    gpu = matches[0]
    temp = gpu.get("temperature")
    if type(temp) not in (int,float) or not 0 < temp <= 125:
        return "P100 temperature unavailable", None
    return "", math.ceil(temp)


class Tachometer:
    """Only plausible observations refresh the median or its freshness deadline."""
    def __init__(self):
        self.samples = deque(maxlen=7)
        self.high_count = 0
        self.duty_since = None
        self.duty = None
        self.quality = "unavailable"

    def observe(self, rpm, fault, now, applied):
        while self.samples and now - self.samples[0][0] >= 8:
            self.samples.popleft()
        if applied != self.duty or self.duty_since is None:
            self.duty, self.duty_since = applied, now
        self.quality = "unavailable"
        if fault or type(rpm) is not int or rpm < 1000:
            self.samples.clear()
            return None, "fault, missing or low RPM"

        recent = median(v for _, v in self.samples) if self.samples else None
        # Applied duty is independent actuator feedback. HP fault and HP RPM
        # share a provider. The median cannot independently prove rotor speed.
        full_settled = applied == 100 and now - self.duty_since >= 3
        if full_settled and rpm < 3650:
            self.samples.clear()
            self.quality = "insufficient_full_duty"
            return None, "insufficient full-duty RPM"
        # Measured 50% is about 2520 RPM. Keep rejecting a persistent low-duty
        # high signal even after prior valid history has expired.
        above_low_duty_range = applied is not None and applied <= 50 and rpm > 3100
        if rpm > 5000 or above_low_duty_range:
            self.high_count += 1
            self.quality = "unexplained_high"
            baseline = [v for stamp, v in self.samples
                        if stamp >= self.duty_since and now-stamp <= 4]
            if (len(baseline) >= 3 and now - self.samples[-1][0] <= 2
                    and applied is not None and 35 <= applied <= 100
                    and now - self.duty_since >= 3
                    and (applied != 100 or min(baseline) >= 3650)
                    and max(baseline) - min(baseline) <= 100
                    and abs(rpm / median(baseline) - 2) <= 0.02):
                self.quality = "probable_hp_double"

            return recent, "high RPM rejected"
        self.quality = "plausible"
        self.samples.append((now, rpm))
        return median(v for _, v in self.samples), ""


class Supervisor:
    def __init__(self, guest, zones=None):
        self.guest = guest
        if zones is None:
            # Back-compat: the validated single-zone site layout. The
            # UUID/port environment check still guards run().
            self.zone_uuid = UUID
        else:
            aux = [z for z in zones if isinstance(z, dict) and z.get("fan") == "Aux Fan"]
            if len(aux) != 1 or not isinstance(aux[0].get("gpu_uuid"), str) or not aux[0]["gpu_uuid"]:
                raise ValueError("Exactly one Aux Fan cooling zone with a gpu_uuid is required")
            self.zone_uuid = aux[0]["gpu_uuid"]
        self.last = (0, "Controller starting", None, None, None, None, "", 0, "unavailable")

    def publish(self, reason, status=None, rpm=None, fault=None, filtered=None, flag="", high_count=0, quality="unavailable"):
        self.last = (time.monotonic(), reason, status, rpm, fault, filtered, flag, high_count, quality)

    def snapshot(self):
        stamp, reason, status, rpm, fault, filtered, flag, high_count, quality = self.last
        if time.monotonic()-stamp > 4:
            quality = "unavailable"
            reason, status, rpm, fault, filtered = "Controller feedback unavailable", None, None, None, None
        return dict(reason=reason, status=status, rpm=rpm, fault=fault,
                    filtered_rpm=filtered, tach_flag=flag, tach_quality=quality, rejected_high_samples=high_count,
                    verified_config=CONFIG if status else None)

    def session(self, c):
        c.send("FAULT")
        c.send("MIN 35")
        c.send("OFFLINE 100")
        c.send("HYST 2")
        c.send("CURVE " + CURVE)
        last = -math.inf
        good = 0
        needs_full_tach = True
        tach = Tachometer()
        applied = None
        previous_uptime = None
        while True:
            if c.send("CONFIG") != CONFIG:
                raise ValueError("PWM configuration changed")
            rpm, fault = aux()
            # Only the zone's own GPU may influence this blower: a
            # per-GPU sample ignores every other GPU and source.
            _, packet = self.guest.gpu(self.zone_uuid)
            now = time.monotonic()
            feedback, flag = tach.observe(rpm, fault, now, applied)
            reason, temp = demand(packet,time.time(),last,feedback or 0,fault,vm_present(),self.zone_uuid)
            # HP caches a reading across polls. Never extend the deadline on
            # a rejected observation, including briefly during a PWM ramp.
            if (tach.quality == "unexplained_high" and
                    (not tach.samples or now - tach.samples[-1][0] > 2)):
                reason = "Unexplained high AUX RPM"
            ts = packet["timestamp"] if packet else None
            if Path(SAFETY_HOLD).exists():
                reason = "Supervised validation safety hold"
            if not reason and needs_full_tach and (flag or feedback < 3650 or rpm < 3650):
                reason = "Waiting for full-speed tach recovery"
            if reason:
                needs_full_tach = True
                good = 0
            elif ts > last:
                good = min(3,good+1)
            if good < 3:
                reason = reason or "Waiting for healthy samples"
            if reason:
                c.send("FAULT")
            else:
                needs_full_tach = False
                if ts > last:
                    c.send("HB ON")
                    age = math.ceil((time.time()-ts)*1000)
                    if not 0 <= age < 2500:
                        raise ValueError("Sample expired before transmission")
                    c.send(f"TEMP {temp} {age}")
            if ts is not None:
                last = max(last, ts)
            status = c.send("STATUS")
            words = status.split()
            fields = dict(word.split("=") for word in words[3:])
            requested, applied = int(fields["req"]), int(fields["applied"])
            if reason and (words[1] != "FAILSAFE" or (requested, applied) != (100, 100)):
                raise ValueError("Full-cooling acknowledgement missing")
            uptime = int(fields["uptime_ms"])
            if previous_uptime is not None and uptime < previous_uptime:
                raise ValueError("Controller restarted")
            previous_uptime = uptime
            if not reason and words[1:3] == ["FAILSAFE", "CRITICAL"] and (requested, applied) == (100, 100):
                reason = "Controller critical-temperature protection"
            if not reason and (words[1] != "AUTOMATIC" or not 35 <= requested <= applied <= 100):
                raise ValueError("Unexpected automatic cooling status")
            self.publish(reason,status,rpm,fault,feedback,flag,tach.high_count,tach.quality)
            time.sleep(0.8)

    def run(self):
        from p100_serial import Client
        if not self.zone_uuid or not PORT:
            raise ValueError("A cooling-zone gpu_uuid and GPU_THERMAL_CONTROLLER_PORT are required")
        while True:
            c = None
            try:
                c = Client(PORT)
                self.session(c)
            except Exception as exc:
                self.publish(str(exc))
            finally:
                if c:
                    try:
                        c.send("FAULT")
                    except (OSError,ValueError):
                        pass
                    finally:
                        c.port.close()
            time.sleep(2)
