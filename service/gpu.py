"""Read-only Linux NVML sampler shared by the host and the guest agent."""
from contextlib import closing, contextmanager
import ctypes as C
import time
from pathlib import Path

U = C.c_uint
H = C.c_void_p


class Util(C.Structure):
    _fields_ = [("gpu", U), ("memory", U)]


class Nvml:
    def __init__(self):
        self.lib = C.CDLL("libnvidia-ml.so.1")

    def call(self, name, types, *args):
        fn = getattr(self.lib, name)
        fn.argtypes = types
        fn.restype = C.c_int
        return fn(*args)

    def string(self, name, handle):
        buf = C.create_string_buffer(96)
        rc = self.call(name, [H, C.c_char_p, U], handle, buf, len(buf))
        return buf.value.decode("utf-8", "replace") if rc == 0 else None

    @contextmanager
    def session(self):
        rc = self.call("nvmlInit_v2", [])
        try:
            yield rc
        finally:
            if rc == 0:
                self.call("nvmlShutdown", [])

    def devices(self):
        with self.session() as rc:
            return ([], [f"NVML init rc={rc}"]) if rc else self.read_devices()

    def read_devices(self):
        errors, result = [], []
        count = U()
        rc = self.call("nvmlDeviceGetCount_v2", [C.POINTER(U)], C.byref(count))
        if rc:
            return [], [f"NVML enumeration rc={rc}"]
        for index in range(count.value):
            handle = H()
            rc = self.call("nvmlDeviceGetHandleByIndex_v2", [U, C.POINTER(H)], index, C.byref(handle))
            if rc:
                errors.append(f"GPU index {index} rc={rc}")
                continue
            uuid = self.string("nvmlDeviceGetUUID", handle)
            if not uuid:
                errors.append(f"GPU index {index} UUID unavailable")
                continue
            gpu = {"uuid": uuid, "name": self.string("nvmlDeviceGetName", handle) or uuid}
            for key, name, output, extra in (
                ("temperature", "nvmlDeviceGetTemperature", U(), [0]),
                ("power", "nvmlDeviceGetPowerUsage", U(), []),
                ("utilization", "nvmlDeviceGetUtilizationRates", Util(), []),
            ):
                rc = self.call(name, [H, *([U] * len(extra)), C.POINTER(type(output))],
                               handle, *extra, C.byref(output))
                gpu[key] = None
                if rc:
                    errors.append(f"{uuid} {key} rc={rc}")
                elif key == "utilization":
                    gpu[key] = output.gpu
                elif key == "power":
                    gpu[key] = output.value / 1000
                else:
                    gpu[key] = output.value
            result.append(gpu)
        return result, errors


def samples():
    """Hold a reader session while streaming and re-enumerate GPUs every cycle."""
    while True:
        try:
            nvml = Nvml()
            with nvml.session() as rc:
                if rc:
                    yield dict(timestamp=time.time(), devices=[], errors=[f"NVML init rc={rc}"])
                    continue
                while True:
                    ts = time.time()
                    devices, errors = nvml.read_devices()
                    yield dict(timestamp=ts, devices=devices, errors=errors)
                    if not devices or any(d["temperature"] is None for d in devices):
                        break
        except (AttributeError, OSError) as exc:
            yield dict(timestamp=time.time(), devices=[], errors=[str(exc)])


def owner_samples(bdf, uuid, devices=Path("/sys/bus/pci/devices")):
    """Use stock NVML on R580 and only the BDF-owned live sensor on nvdriver.

    `uuid` is the expected GPU UUID (provisioned in the guest config); it
    is reported for the nvdriver live-sensor path. The identity checks
    below are validated for the Tesla P100 PCIe 16 GB (PH400).
    """
    card = devices / bdf
    stock = None
    try:
        while True:
            stamp = time.time()
            started = time.monotonic()
            try:
                driver = (card / "driver").resolve(strict=True)
                if driver.name == "nvidia":
                    if stock is None:
                        stock = samples()
                    packet = next(stock)
                    if (card / "driver").resolve(strict=True) != driver:
                        raise ValueError("driver changed during collection")
                    yield packet
                    continue
                if stock is not None:
                    stock.close()
                    stock = None
                if driver.name != "nvidia_rs":
                    raise ValueError("P100 driver unavailable")
                ids = tuple((card / key).read_text().strip() for key in
                            ("vendor", "device", "subsystem_vendor", "subsystem_device"))
                if ids != ("0x10de", "0x15f8", "0x10de", "0x118f"):
                    raise ValueError("PH400 identity mismatch")
                nodes = [node for node in (card / "hwmon").glob("hwmon*")
                         if (node / "name").read_text().strip() == "nvdriver"]
                if len(nodes) != 1 or (nodes[0] / "temp1_label").read_text().strip() != "PH400 live TSENSE":
                    raise ValueError("live PH400 temperature source unavailable")
                node = nodes[0]
                inode = node.stat().st_ino
                value = int((node / "temp1_input").read_text())
                if (card / "driver").resolve(strict=True) != driver or not 0 < value <= 125000:
                    raise ValueError("invalid live temperature")
                if node.stat().st_ino != inode:
                    raise ValueError("sensor changed during collection")
                # temp1_input on this labelled driver performs two checked MMIO
                # reads. A new acquisition may legitimately return the same value.
                if time.monotonic() - started >= 2.5:
                    raise ValueError("PH400 temperature acquisition expired")
                yield dict(timestamp=stamp, devices=[dict(uuid=uuid, name="Tesla P100-PCIE-16GB",
                           temperature=value / 1000, power=None, utilization=None)], errors=[])
            except (OSError, ValueError) as exc:
                if stock is not None:
                    stock.close()
                    stock = None
                yield dict(timestamp=stamp, devices=[], errors=[str(exc)])
    finally:
        if stock is not None:
            stock.close()


def sample():
    with closing(samples()) as stream:
        return next(stream)


if __name__ == "__main__":
    import json
    print(json.dumps(sample(), allow_nan=False))
