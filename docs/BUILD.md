# Windows build and VS Code

From the repository root, run the following in a VS Code terminal.

```powershell
python -B scripts/setup.py
python -B scripts/project.py build
python -B scripts/project.py test
python -B scripts/project.py size
python -B scripts/project.py list
```

Setup downloads and verifies SHA-256 for each archive, then extracts into `.tools/`. Exact URLs, digests and versions are in [setup.py](../scripts/setup.py). Later builds and tests run offline. Build scratch files and compiler temporary files use `build/`. Rebuild cleans that generated directory. The ELF, linker map and production HEX are `build/fan.elf`, `build/fan.map` and `build/fan.hex`. The build enforces the board package's 29,696-byte application and 2,048-byte static SRAM limits.

| Tool | Version and use |
|---|---|
| Arduino AVR GCC / AVR libc / binutils | 7.3.0-atmel3.6.1-arduino7 Windows bundle, C11, -Os, m328p instruction set and link layout |
| lgt8fx | 2.0.7, commit 307d152b44f4b9f27a07c33ee7e40befbcc6bf80. Vendor LGT register definitions; native main owns initialization |
| avrdude | 6.3.0-arduino17 with bundled config; opt-in serial upload |
| pySerial | 3.5, installed locally from the pinned wheel; port listing, console and host adapter |
| Python | Existing Windows CPython 3.15.2; use Python 3.12+ for scripts |
| MSVC x64 | Existing Visual Studio C++ Build Tools, selected by vswhere; native C11 policy and protocol tests. Requires C++ x64 tools and Windows SDK |
| Git, VS Code | Existing workstation programs. Recommended extensions in .vscode/extensions.json; extensions are optional for scripts |

[Arduino tool distribution](https://downloads.arduino.cc/packages/package_index.json) · [LGT board support](https://github.com/dbuezas/lgt8fx/tree/v2.0.7)

Use `python -B scripts/project.py watchdog-build` for the isolated fault-injection image. It has a distinct ID and separate HEX, ELF and map. Normal build and upload use the production image. [Watchdog procedure](COMMISSIONING.md#failure-injection-on-dummy-load)

The 1.2.4 production and watchdog builds target the LQFP32 external 16 MHz profile. Git tag `bench-com4-v1.1.0` preserves the internal 32 MHz profile.

## Tasks

Use **Terminal → Run Task**. Build firmware (also Ctrl+Shift+B), Clean firmware, Rebuild firmware, List available serial ports, Upload firmware, Open serial monitor, Run automated tests and Firmware size report each call `scripts/project.py`. Only Upload firmware invokes avrdude. Upload always requires an existing production image, selected port, boot baud and typed approval. Size uses the most recent ELF.

COM4 is the default in VS Code, the command-line upload and monitor actions, and the standalone console. Override the port in the VS Code prompt or pass `--port COMn` to project.py. The installed loader answered at 57600 baud with the arduino programmer protocol. The controller application uses 115200 baud. See the [board verification record](COMMISSIONING.md#com4-factory-board) for the factory clock evidence and outstanding checks.

After board verification and approval, the explicit upload task is equivalent to `python -B scripts/project.py upload`. It verifies application flash after writing and retains the bootloader. Run `python -B scripts/project.py monitor` for the controller protocol console after commissioning. The factory blink program does not implement its ID handshake.

The default production and isolated watchdog images share the same 1.2.4 peripheral setup. The previous low-power commands remain filename aliases for those same two images. Tag `bench-com4-v1.2.1` preserves the previously tested low-power build and `bench-com4-v1.2.0` preserves the HFRC-enabled crystal build.
