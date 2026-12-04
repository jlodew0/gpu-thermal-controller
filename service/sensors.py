"""Read Linux hwmon and nvidia-smi without loading drivers or writing to devices."""
import json
import math
import re
import socket
from pathlib import Path

FANS = ("CPU0 Fan", "Rear Chassis Fan0", "Front Chassis Fan0", "Memory Fan0", "Memory Fan1", "Aux Fan")


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def number(text):
    try:
        value = float(text)
        return value if math.isfinite(value) else None
    except ValueError:
        return None


def backing(node):
    device = node / "device"
    if device.exists():
        return device.resolve()
    return node.resolve().parent.parent


def discover(root=Path("/sys/class/hwmon")):
    rows = {}
    for node in sorted(root.glob("hwmon*")):
        driver = read(node / "name").replace("-", "_")
        if driver not in {"hp", "hp_wmi_sensors", "hp_wmi", "coretemp", "nvme", "nouveau"}:
            continue
        device = backing(node)
        # PCI address survives hwmon and NVMe controller renumbering.
        pci = next((p.name for p in (device, *device.parents)
                    if re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", p.name)), None)
        origin = driver + "/" + (pci or device.name)
        for attr in sorted(node.iterdir()):
            match = re.fullmatch(r"(temp\d+|fan\d+)_(input|fault|alarm)|(pwm\d+)(_enable)?", attr.name)
            if not match:
                continue
            channel = match[1] or match[3]
            label = read(node / (channel + "_label")) or channel
            spec = match[2]
            value = number(read(attr))
            if spec in {"fault", "alarm"}:
                metric, unit = spec, "flag"
            elif channel.startswith("temp"):
                metric, unit = "temperature", "°C"
                if value is not None:
                    value /= 1000
            elif channel.startswith("fan"):
                metric, unit = "speed", "RPM"
            elif match[4]:
                metric, unit = "mode", "enum"
            else:
                metric, unit = "duty", "%"
                if value is not None:
                    value = round(value * 100 / 255, 1)
            key = "/".join((origin, channel, metric))
            rows[key] = dict(label=label, source=driver, device=origin, metric=metric, unit=unit, value=value)
    return rows


def inventory():
    pci = Path("/sys/bus/pci/devices")
    gpu = {p.name: (p / "driver").resolve().name for p in pci.glob("*")
           if read(p / "vendor") == "0x10de" and read(p / "class").startswith("0x03")}
    return dict(host=socket.gethostname(), kernel=read(Path("/proc/sys/kernel/osrelease")),
                board=read(Path("/sys/class/dmi/id/board_name")), gpu_bindings=gpu, sensors=discover())


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
