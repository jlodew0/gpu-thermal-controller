"""Fetch hash-pinned Windows tools into the workspace. Run from any directory."""
from pathlib import Path
import hashlib
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools"
PACKAGES = [
    ("board.zip", "https://raw.githubusercontent.com/dbuezas/lgt8fx/307d152b44f4b9f27a07c33ee7e40befbcc6bf80/lgt8f-2.0.7.zip",
     "53c7306a833d8a2e393bc48269668be6556c2b2dcb221587deca0acaedad356c", "."),
    ("gcc.zip", "https://downloads.arduino.cc/tools/avr-gcc-7.3.0-atmel3.6.1-arduino7-i686-w64-mingw32.zip",
     "a54f64755fff4cb792a1495e5defdd789902a2a3503982e81b898299cf39800e", "."),
    ("dude.zip", "https://downloads.arduino.cc/tools/avrdude-6.3.0-arduino17-i686-w64-mingw32.zip",
     "e99188873c7c5ad8f8f906f068c33600e758b2e36cce3adbd518a21bd266749d", "."),
    ("serial.whl", "https://files.pythonhosted.org/packages/07/bc/587a445451b253b285629263eb51c2d8e9bcea4fc97826266d186f96f558/pyserial-3.5-py2.py3-none-any.whl",
     "c4451db6ba391ca6ca299fb3ec7bae67a5c55dde170964c7a14ceefec02f2cf0", "python"),
]

if __name__ == "__main__":
    TOOLS.mkdir(exist_ok=True)
    for name, url, digest, dest in PACKAGES:
        target = TOOLS / name
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            urllib.request.urlretrieve(url, target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Checksum mismatch: {name}")
        with zipfile.ZipFile(target) as archive:
            archive.extractall(TOOLS / dest)
        print(f"Installed {name}")
