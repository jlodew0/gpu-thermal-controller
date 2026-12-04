# Thermal Manager adapter

This repository combines the controller firmware and the Linux thermal
manager into one release. In `service/gpu.py`, guest NVML emits a
wall-clock acquisition timestamp and devices with uuid, name,
temperature, power and utilization. In `service/server.py` the guest
receiver passes the packet to `monitor.guest.receive`;
`Guest.current()` in `service/monitor.py` returns a freshness label
and the original packet under a lock. Existing dashboard snapshots
have their own sampling time and may reuse the same guest packet. Use
the original packet timestamp.

The release copies of the validation evidence identify the Tesla
P100-PCIE-16GB by the placeholder identity **GPU-P100** (the site UUID
is provisioned in `service/config.example.json` /
`service/guest.example.json`). The RTX A400 has a different UUID. The
adapter requires exactly one match, validates a finite usable
temperature through range checks, and rounds fractional °C upward. The
manager's guest TTL can differ from the controller's 5 seconds.

[host/client.py](../host/client.py) provides a serial connection and a
Bridge. Run the protocol-aware console directly with
`python host/client.py COMn`. Install pyserial==3.5 and use a stable
/dev/serial/by-id path. A single worker owns that port, separate from
HTTP handlers and sensor polling. One complete iteration would look
like this:

```python
# client = Client(configured_port); bridge = Bridge(client.send, p100_uuid)
freshness, packet = monitor.guest.current()
bridge.update(observed_vm_state, packet if freshness == "fresh" else None)
status = client.send("STATUS")
```

Poll approximately once per second. Provide a **new authoritative** running/stopped observation for the correct VM on every iteration (for example a bounded local Proxmox status query for its verified VMID). Map shutdown-in-progress, paused, unreachable, wrong VM or query error to unknown. Never reuse an earlier stopped observation after its validity expires. This VM-state provider is a future host integration dependency. The current telemetry receiver alone cannot establish shutdown.

Running sends HB ON and one TEMP per distinct guest timestamp. Sample age is computed again after the heartbeat acknowledgement. Both machines need synchronized clocks; future, missing, stale or reversed timestamps cause FAULT. Duplicate timestamps can renew only the link. Confirmed stopped sends HB OFF and no TEMP. Unknown state sends FAULT. On serial timeout or exception close the descriptor and reconnect with bounded backoff. Discard queued commands and old manual overrides. Re-identify firmware/protocol, read back CONFIG, apply the validated profile and begin with current observations.

Publish controller state, reason, requested/applied duty and uptime
next to HP AUX fan 6 RPM and fan faults. A port error, reset or
missing tach should raise a host alarm. The MCU cannot measure RPM or
independently read GPU temperature. Preserve the existing fan power
wiring and HP monitoring.


## Temperature-independent AUX feedback

The thermal manager's `service/sensors.py` reads fan input and fault
attributes and preserves the HP label. Its `service/monitor.py::assess`
already alarms on nonpositive RPM, nonzero fault, missing or ambiguous
speed/fault rows and positive speed below the threshold. In
`service/config.example.json`, Aux Fan is 600 RPM. That is an example
alarm setting; the qualified blower floor still needs bench data at
each duty.

A host worker requires one fresh HP channel 6 / Aux Fan speed and
fault pair before authorizing any reduced duty, including VM-offline
cooling (this is what the shipped supervisor in
`service/p100_pwm.py` implements). On asserted fault, stall, low RPM,
stale or unavailable feedback, the supervisor sends FAULT and keeps
sending it in place of HB/TEMP until recovery. If serial is
unavailable, it stops renewing the leases so the MCU releases the PWM
input. The host latches a host alarm, requires sustained fresh healthy
readings for recovery, and allows for measured spin-up time. Monotonic
acquisition age catches cached readings. A stuck fan or loss of 12 V
may require stopping workload through a separately approved host
policy. Tach confirms rotation; airflow obstruction and heatsink
contact require independent thermal observation.
