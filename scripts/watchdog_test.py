"""Exercise the distinct watchdog bench image while keeping COM open across reset."""
import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from client import Client
from commission import manual


class WatchdogBench(Client):
    identities = ("OK P100-FAN-WDT-BENCH fw=1.2.0 protocol=1", "OK P100-FAN-WDT-BENCH fw=1.2.1 protocol=1",
                  "OK P100-FAN-WDT-BENCH fw=1.2.2 protocol=1",
                  "OK P100-FAN-WDT-BENCH fw=1.2.3 protocol=1",
                  "OK P100-FAN-WDT-BENCH fw=1.2.4 protocol=1")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bare-board", required=True, action="store_true")
    parser.add_argument("--port", default="COM4")
    args = parser.parse_args()
    client = WatchdogBench(args.port)
    try:
        print(client.send("ID"), flush=True)
        manual(client, 50)
        client.send("HANG")  # Bench build stalls only after the entire ACK is sent.
        ack = time.monotonic()
        time.sleep(2)
        reply = client.send("STATUS")
        print(reply, flush=True)
        fields = dict(word.split("=") for word in reply.split()[3:])
        if (reply.split()[:3] != ["OK", "STARTUP", "NONE"]
                or fields["req"] != "100" or fields["applied"] != "100"
                or not int(fields["reset_flags"]) & 8):
            raise RuntimeError("Missing full-cooling startup with watchdog reset flag")
        elapsed = time.monotonic() - ack
        print(f"ACK to STATUS {elapsed:.3f} s, estimated ACK to reboot "
              f"{elapsed - int(fields['uptime_ms']) / 1000:.3f} s", flush=True)
        time.sleep(3.2)
        again = client.send("STATUS")
        print(again, flush=True)
        later = int(again.split("uptime_ms=")[1].split()[0])
        if later - int(fields["uptime_ms"]) < 3000:
            raise RuntimeError("Application uptime failed to advance after reboot")
    finally:
        client.port.close()


if __name__ == "__main__":
    main()
