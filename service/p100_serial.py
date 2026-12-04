"""Protocol v1 transport from LGT8F328P-PWM-Controller host/client.py."""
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
    def __init__(self, port):
        self.port = serial.Serial(port=None, baudrate=115200, timeout=0.4, write_timeout=0.4, exclusive=True)
        self.port.port = port
        self.port.dtr = self.port.rts = False
        self.port.open()
        try:
            time.sleep(3.2)  # Some USB bridges pulse reset on open.
            self.port.reset_input_buffer()
            if self.send("ID") != "OK P100-FAN fw=1.2.4 protocol=1":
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
