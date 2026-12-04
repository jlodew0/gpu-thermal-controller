"""Local project commands used by VS Code."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from setup import ROOT, TOOLS

os.chdir(ROOT)
BUILD = ROOT / "build"
BIN = TOOLS / "avr/bin"
ELF = BUILD / "fan.elf"
HEX = BUILD / "fan.hex"
sys.path.insert(0, str(TOOLS / "python"))
os.environ["TMP"] = os.environ["TEMP"] = str(BUILD / "tmp")

def run(*args):
    subprocess.run(args, check=True)

def build(watchdog_bench=False, legacy_name=False):
    name = "bench-hang" if watchdog_bench else "fan"
    if legacy_name:
        name += "-low-power"
    elf = BUILD / f"{name}.elf"
    image = BUILD / f"{name}.hex"
    flags = ["-DBENCH_HANG_AT_50"] if watchdog_bench else []
    image.unlink(missing_ok=True)
    run(BIN/"avr-gcc", "-mmcu=atmega328p", "-DF_CPU=16000000UL", "-std=gnu11",
        "-D__LGT8FX8P__", "-Os", "-Wall", "-Wextra", "-Werror", f"-Wl,-Map,build/{name}.map", *flags,
        "-I.tools/lgt8f/cores/lgt8f", "firmware/main.c", "firmware/control.c",
        "firmware/protocol.c", "-o", elf)
    report = subprocess.check_output([BIN/"avr-size", elf], text=True)
    print(report)
    code, data, bss = map(int, report.splitlines()[1].split()[:3])
    if code+data > 29696 or data+bss > 2048:
        raise SystemExit("Board memory budget exceeded")
    run(BIN/"avr-objcopy", "-O", "ihex", "-R", ".eeprom", elf, image)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices="build clean rebuild size list upload monitor test watchdog-build low-power-build low-power-watchdog-build".split())
    parser.add_argument("--port", default="COM4", help="Serial port (default COM4)")
    parser.add_argument("--baud", type=int, choices=[57600,115200,19200], default=57600)
    args = parser.parse_args()
    action = args.action
    if action in ("clean","rebuild") and BUILD.exists():
        if BUILD.resolve().parent != ROOT.resolve() or BUILD.is_symlink() or os.path.isjunction(BUILD):
            raise SystemExit("Unexpected build path")
        shutil.rmtree(BUILD)
    if action == "clean": return
    (BUILD/"tmp").mkdir(parents=True, exist_ok=True)
    if action in ("build","rebuild"): build()
    elif action == "watchdog-build": build(watchdog_bench=True)
    elif action in ("low-power-build", "low-power-watchdog-build"):
        build(watchdog_bench=action == "low-power-watchdog-build", legacy_name=True)
    elif action == "size": run(BIN/"avr-size","-A",ELF)
    elif action == "test":
        run("cmd.exe","/d","/c","scripts\\test.cmd")
        run(sys.executable,"-m","unittest","discover","-s","tests","-v")
    elif action == "list":
        from serial.tools.list_ports import comports
        ports = list(comports())
        for port in ports: print(port.device,port.description,port.hwid)
        if not ports: print("No serial ports enumerated")
    elif action == "monitor":
        run(sys.executable,"host/client.py",args.port)
    elif action == "upload":
        if not HEX.is_file(): raise SystemExit("Build the firmware first")
        if input(f"Board, bootloader, clock and wiring verified? Type UPLOAD {args.port} to approve: ") != f"UPLOAD {args.port}":
            raise SystemExit("Upload cancelled")
        upload(args)

def upload(args):
    # Relative image path avoids the Windows drive colon in avrdude's -U field.
    run(TOOLS/"avrdude/bin/avrdude","-C",TOOLS/"avrdude/etc/avrdude.conf",
        "-p","m328p","-c","arduino","-P",args.port,"-b",str(args.baud),"-D","-U","flash:w:build/fan.hex:i")

if __name__ == "__main__": main()
