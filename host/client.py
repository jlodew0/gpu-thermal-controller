"""Serial console and synchronous adapter for the thermal manager's dedicated worker."""
import argparse
import math
import sys
import time

import serial


def frame(command):
    body = ("1 " + command).encode("ascii")
    if len(body) > 92 or any(c < 32 or c > 126 or c == 42 for c in body):
        raise ValueError("Invalid command body")
    crc = 0
    for byte in body:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ (7 if crc & 128 else 0)) & 255
    return body + f"*{crc:02X}\n".encode()

class Client:
    identities = ("OK P100-FAN fw=1.0.0 protocol=1", "OK P100-FAN fw=1.1.0 protocol=1",
                  "OK P100-FAN fw=1.2.0 protocol=1", "OK P100-FAN fw=1.2.1 protocol=1",
                  "OK P100-FAN fw=1.2.2 protocol=1",
                  "OK P100-FAN fw=1.2.3 protocol=1",
                  "OK P100-FAN fw=1.2.4 protocol=1")

    def __init__(self, port):
        self.port = serial.Serial(port=None, baudrate=115200, timeout=0.4, write_timeout=0.4)
        self.port.port = port
        self.port.dtr = self.port.rts = False
        self.port.open()
        try:
            time.sleep(3.2)  # Some USB bridges pulse reset on open.
            self.port.reset_input_buffer()
            if self.send("ID") not in self.identities:
                raise ValueError("Controller identification failed")
        except BaseException:
            self.port.close()
            raise

    def send(self, command):
        self.port.write(frame(command))
        raw = self.port.read_until(b"\n", 144)
        if not raw.endswith(b"\n"):
            raise OSError("Incomplete serial response; close and reconnect")
        reply = raw[:-1].decode("ascii")
        if reply != "OK" and not reply.startswith("OK "):
            raise ValueError(reply)
        return reply

class Bridge:
    """Call update once per fresh host poll, with an authoritative VM observation."""
    def __init__(self, send, p100_uuid):
        self.send = send
        self.p100 = p100_uuid
        self.last_timestamp = -math.inf

    def update(self, vm, packet, clock=time.time):
        if vm == "stopped":
            self.send("HB OFF")
            return
        if vm != "running" or not isinstance(packet, dict):
            self.send("FAULT")
            return
        try:
            ts = packet["timestamp"]
            devices = [d for d in packet["devices"] if d["uuid"] == self.p100]
            t = devices[0]["temperature"]
            if (len(devices) != 1 or type(t) not in (int,float) or not 0 <= t <= 125
                    or type(ts) not in (int,float) or not math.isfinite(ts)
                    or not 0 <= clock()-ts < 5 or ts < self.last_timestamp):
                raise ValueError()
        except (KeyError, IndexError, TypeError, ValueError):
            self.send("FAULT")
            return
        self.send("HB ON")
        if ts != self.last_timestamp:
            age = math.ceil((clock()-ts)*1000)
            if not 0 <= age < 5000:
                self.send("FAULT")
                return
            self.send(f"TEMP {math.ceil(t)} {age}")
            self.last_timestamp = ts

def main():
    parser = argparse.ArgumentParser(description="Protocol-aware serial monitor")
    parser.add_argument("port", nargs="?", default="COM4", help="Serial port (default COM4)")
    client = Client(parser.parse_args().port)
    try:
        while True:
            command = input("fan> ").strip()
            if command in ("quit","exit"): break
            try: print(client.send(command))
            except ValueError as exc: print(exc)
    finally:
        client.port.close()

if __name__ == "__main__": main()
