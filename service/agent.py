"""Send current GPU measurements over verified TLS; acquire a new sample on every attempt."""
from contextlib import closing
import json
import logging
import math
import os
import re
from pathlib import Path
import ssl
import time
from urllib import error, request
from urllib.parse import urlsplit

from gpu import owner_samples


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def main():
    cfg = json.loads(Path("/etc/gpu-thermal-manager/guest.json").read_text())
    interval = float(cfg["interval_seconds"])
    url = urlsplit(cfg["endpoint"])
    if not math.isfinite(interval) or not 0.25 <= interval <= 60 or url.scheme != "https" or url.username or url.path != "/api/telemetry":
        raise ValueError("Invalid guest interval or HTTPS endpoint")
    token = Path(os.environ["CREDENTIALS_DIRECTORY"], "agent-token").read_text().strip()
    if not token:
        raise ValueError("Missing telemetry credential")
    context = ssl.create_default_context(cafile=cfg["ca_file"])
    client = request.build_opener(request.ProxyHandler({}), NoRedirect(), request.HTTPSHandler(context=context))
    bdf = cfg.get("p100_pci_bdf", "0000:01:00.0")
    if not isinstance(bdf, str) or not re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]", bdf):
        raise ValueError("Invalid P100 PCI address")
    uuid = cfg.get("gpu_uuid", "")
    if not isinstance(uuid, str) or not re.fullmatch(r"GPU-[a-fA-F0-9-]{8,64}", uuid):
        raise ValueError("Missing or invalid gpu_uuid in guest.json")
    source = cfg.get("source")
    if source is not None and (not isinstance(source, str) or not 1 <= len(source) <= 64):
        raise ValueError("Invalid telemetry source in guest.json")
    with closing(owner_samples(bdf, uuid)) as stream:
        publish(cfg["endpoint"], token, interval, client, stream, source)


def publish(endpoint, token, interval, client, stream, source=None):
    failures = 0
    while True:
        packet = dict(next(stream), source=source)
        started = time.monotonic()
        message = request.Request(endpoint, data=json.dumps(packet, allow_nan=False).encode(),
                                  headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with client.open(message, timeout=3) as response:
                if response.status != 204:
                    raise OSError(f"Unexpected response {response.status}")
            if failures:
                logging.warning("GPU telemetry connection restored")
            failures = 0
        except (OSError, error.URLError) as exc:
            failures += 1
            if failures == 1 or failures % 30 == 0:
                logging.warning("GPU telemetry delivery failed: %s", exc)
        time.sleep(max(0.05, interval - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
