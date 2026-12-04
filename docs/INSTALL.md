# Installation

Two systemd units and one MCU. The host owns alarms, the dashboard and
the PWM supervisor; the guest only sends temperature telemetry; the MCU
owns the blower signal.

## Requirements

### Host (validated: HP Z4 G4, Proxmox)

- Linux with systemd (LoadCredential support), Python 3.8+, `openssl`,
  `sqlite3`.
- hwmon fan tachometer + fault channel reachable as `fan6` labelled
  `Aux Fan` under `hp_wmi_sensors` — the validated provider is the
  upstream `hp-wmi-sensors` driver on the HP Z4 G4. Other providers are
  unvalidated.
- A QEMU VM with a known VMID whose cgroup scope reports the
  running/stopped state (validated with Proxmox VMID 100).
- The controller board (see [docs/HARDWARE.md](HARDWARE.md)) on a
  stable USB serial path; the service user needs `dialout`.

### Guest (validated: Ubuntu VM with the P100 via VFIO)

- NVIDIA kernel driver and NVML (`libnvidia-ml.so.1`) visible to the
  agent; Python 3.8+, systemd.
- `guest.json` with the correct `gpu_uuid` and `p100_pci_bdf`.

### Controller

- LGT8F328P LQFP32 MiniEVB with 16 MHz crystal, IRLZ44N gate stage and
  the blower wiring from [docs/WIRING.md](WIRING.md). Build and flash
  firmware per [docs/BUILD.md](BUILD.md), then commission on a dummy
  load per [docs/COMMISSIONING.md](COMMISSIONING.md) before connecting
  the real blower.

## 1. Firmware

```powershell
python -B scripts/setup.py          # downloads pinned toolchains into .tools/
python -B scripts/project.py build  # build/fan.hex (production 1.2.4)
python -B scripts/project.py test   # native tests + host adapter tests
python -B scripts/project.py upload # interactive, typed approval, 57600 boot baud
```

## 2. Host service

```bash
sudo install -d -m 0755 /opt/gpu-thermal-manager/current
sudo cp -r service/. /opt/gpu-thermal-manager/current/
sudo install -d -m 0700 /etc/gpu-thermal-manager
cp service/config.example.json config.json   # edit: listen address, real
                                             # expected_gpu_uuids, thresholds
sudo cp config.json /etc/gpu-thermal-manager/config.json
# TLS + credentials (create once; protect them):
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
  -keyout host.key -out host.crt -days 397 -nodes \
  -subj "/CN=thermal-manager" -addext "subjectAltName=DNS:thermal-manager,IP:127.0.0.1"
sudo install -m 0600 host.crt host.key /etc/gpu-thermal-manager/
openssl rand -base64 32 | tr -d '\n' | sudo tee /etc/gpu-thermal-manager/dashboard-password > /dev/null
openssl rand -base64 32 | tr -d '\n' | sudo tee /etc/gpu-thermal-manager/agent-token > /dev/null
sudo systemctl enable --now gpu-thermal-manager.service
```

The dashboard login is `operator` + the generated
`dashboard-password`. Import `host.crt` into the browser trust store
for the dashboard client.

Environment for the supervisor (only when enabling it):

```
GPU_THERMAL_P100_UUID=GPU-<real p100 uuid>
GPU_THERMAL_CONTROLLER_PORT=/dev/serial/by-id/usb-1a86_USB_CDC-Serial_<site-serial>-if00
GPU_THERMAL_VM_SCOPE=/sys/fs/cgroup/qemu.slice/<vmid>.scope/cgroup.events
```

These can be placed in a systemd `EnvironmentFile`. The supervisor
refuses to start without UUID and port.

## 3. Guest agent

```bash
sudo install -d -m 0755 /opt/gpu-thermal-manager/current
sudo cp -r service/. /opt/gpu-thermal-manager/current/
sudo install -d -m 0700 /etc/gpu-thermal-manager
cp service/guest.example.json guest.json   # endpoint = https://<host>:9443/api/telemetry,
                                           # ca_file = /etc/gpu-thermal-manager/host.crt,
                                           # gpu_uuid, p100_pci_bdf
sudo cp guest.json /etc/gpu-thermal-manager/guest.json
sudo cp /path/to/host.crt /etc/gpu-thermal-manager/host.crt
sudo cp /path/to/agent-token /etc/gpu-thermal-manager/agent-token
sudo systemctl enable --now gpu-thermal-agent.service
```

Both clocks must be synchronized (the receiver enforces expiry and
ordering windows).

## 4. Enable supervision (last, after validation)

Add `"p100_pwm_enabled": true` to the host `config.json` only after:

1. The installed-blower test passes: run
   `scripts/installed_pwm_test.py` on the host with the environment
   variables above set (it uses the dashboard API and the HP tach;
   it verifies duty→RPM response and link-loss full cooling).
2. The safety checklist in [docs/SAFETY.md](SAFETY.md) is confirmed
   for your board.

The service then refreshes the controller profile (`MIN 35`,
`OFFLINE 100`, `HYST 2`, the deployed curve) and renews leases once per
second. `FAULT` is sent on every anomaly; the MCU and its watchdog
remain the last line of defense.

## Verification

```bash
cd /opt/gpu-thermal-manager/current
python3 -B -m unittest discover -s tests -v   # service + adapter tests
```

The sysfs-filesystem tests (`test_nvdriver_thermal.py`) build a fake
`/sys` tree with PCI BDF directory names and therefore run on Linux.
The TLS integration test is skipped without `openssl` on PATH.

## Unvalidated configurations

Deploying with a different hypervisor, tachometer provider, GPU model,
or in the standalone variants sketched in
[architecture/ARCHITECTURE.md](../architecture/ARCHITECTURE.md) is not
supported by the current evidence. Validate each integration point
before reducing any duty below 100 %.
