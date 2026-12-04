"""Local USB acceptance test for a bare board with the PWM stage disconnected."""
import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from client import Client, frame


def status(client, state, reason, requested):
    reply = client.send("STATUS")
    words = reply.split()
    values = dict(item.split("=") for item in words[3:])
    if words[:3] != ["OK", state, reason] or int(values["req"]) != requested:
        raise RuntimeError(f"Unexpected status: {reply}")
    return int(values["applied"]), reply


def expect_settled(client, state, reason, duty):
    applied, reply = status(client, state, reason, duty)
    if applied != duty:
        raise RuntimeError(f"Unexpected applied duty: {reply}")
    print(reply, flush=True)


def online(client):
    client.send("HB ON")
    client.send("TEMP 25 0")


def manual(client, duty):
    online(client)
    client.send(f"MAN {duty}")
    deadline = time.monotonic() + 22
    while time.monotonic() < deadline:
        applied, reply = status(client, "MANUAL", "NONE", duty)
        if applied == duty:
            print(reply, flush=True)
            return
        time.sleep(0.5)
        online(client)
        client.send(f"MAN {duty}")
    raise RuntimeError(f"Duty failed to settle at {duty}%")


def review_checks(client):
    client.send("HB ON")
    client.send("TEMP 65 0")
    client.send("MAN 25")
    _, reply = status(client, "MANUAL", "NONE", 90)
    print(reply, flush=True)
    client.send("MAN 95")
    for _ in range(6):
        time.sleep(1)
        client.send("HB ON")
        client.send("TEMP 65 0")
    _, reply = status(client, "AUTOMATIC", "NONE", 90)
    print(reply, flush=True)

    original = client.send("CONFIG")
    client.port.write(frame("CONFIG") + frame("MIN 90"))
    if client.port.read_until(b"\n", 144) != (original + "\n").encode():
        raise RuntimeError("Overlapping request corrupted first reply")
    expect_settled(client, "FAILSAFE", "UART", 100)
    if client.send("CONFIG") != original:
        raise RuntimeError("Overlapping configuration change executed")


def uart_timing_test(client):
    def timestamp():
        before = time.monotonic()
        reply = client.send("STATUS")
        midpoint = (before + time.monotonic()) / 2
        fields = dict(word.split("=") for word in reply.split()[3:])
        return midpoint, int(fields["uptime_ms"])

    config = client.send("CONFIG")
    curve = config.split("curve=")[1].split(",")
    command = "CURVE " + " ".join(f"{int(value):04d}" for value in curve)
    began, first = timestamp()
    for _ in range(512):
        if client.send(command) != "OK" or client.send("CONFIG") != config:
            raise RuntimeError("UART request or readback mismatch")
    ended, last = timestamp()
    elapsed = ended - began
    ticks = (last - first) & 0xFFFFFFFF
    print(f"1024 UART exchanges passed; {ticks} ticks in {elapsed:.6f} seconds", flush=True)
    if abs(ticks / elapsed - 1000) > 10:
        raise RuntimeError("Tick rate outside the 1% serial bench tolerance")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM4")
    parser.add_argument("--bare-board", required=True, action="store_true")
    args = parser.parse_args()
    client = Client(args.port)
    try:
        # Force a known external reset even on a bridge that leaves DTR steady on open.
        client.port.dtr = False
        time.sleep(0.15)
        client.port.dtr = True
        time.sleep(3.2)
        client.port.reset_input_buffer()
        print(client.send("ID"), flush=True)
        expect_settled(client, "STARTUP", "NONE", 100)
        for duty in (25, 50, 75, 100):
            manual(client, duty)
        manual(client, 75)
        # Keep the port open and send nothing. A reopen could hide the timeout via reset.
        time.sleep(5.5)
        expect_settled(client, "FAILSAFE", "LINK", 100)
        client.send("HB ON")
        expect_settled(client, "FAILSAFE", "LINK", 100)
        client.send("TEMP 40 0")
        _, reply = status(client, "AUTOMATIC", "NONE", 30)
        print(reply, flush=True)
        review_checks(client)
        uart_timing_test(client)
        client.send("HB OFF")
        expect_settled(client, "VM_OFFLINE_CONFIRMED", "NONE", 100)
    finally:
        try:
            client.send("FAULT")
        finally:
            client.port.close()


if __name__ == "__main__":
    main()
