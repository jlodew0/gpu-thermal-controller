"""Generate sustained commissioning traffic for a disconnected dummy-load bench."""
import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"host"))
from client import Client

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("port")
parser.add_argument("duty", type=int, choices=[25,50,75,100])
parser.add_argument("--dummy-load", required=True, action="store_true")
parser.add_argument("--heartbeat-only-after", type=int, metavar="SECONDS")
args = parser.parse_args()
client = Client(args.port)
start = time.monotonic()
try:
    while True:
        client.send("HB ON")
        if args.heartbeat_only_after is None or time.monotonic()-start < args.heartbeat_only_after:
            client.send("TEMP 25 0")
            client.send(f"MAN {args.duty}")
        print(client.send("STATUS"), flush=True)
        time.sleep(1)
finally:
    client.port.close()
