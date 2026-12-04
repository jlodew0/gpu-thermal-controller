# NVML telemetry loss and recovery

This documents the verified behavior when GPU telemetry stops: the
host marks the guest stale, the supervisor stops renewing the
controller leases, and the controller forces the blower to 100 % duty.
Recovery is automatic once fresh, authenticated telemetry returns.

## Failure chain

| Layer | Timeout (deployed) | Reaction |
| --- | --- | --- |
| Guest agent (NVML sampler) | — | Sends an explicit error packet (empty device list + error strings) on NVML init/enumeration/field failures; keeps re-acquiring |
| Host receiver | `guest_ttl_seconds` = 5 s | Marks guest `stale`, drops expired readings, raises `Missing GPU temperature` alarms, `maximum_required: true` |
| Host supervisor | packet age < 2.5 s | Reason `P100 telemetry stale` → sends FAULT instead of HB/TEMP |
| Controller | 5 s leases | `FAILSAFE HOST req=100 applied=100` (host fault) or `FAILSAFE STALE/LINK` (lease expiry) — blower at full duty |

The MCU expires its own leases independently of the host and the guest,
so the blower returns to full cooling even if the host service also
dies; with the host service alive, FAULT arrives within one poll.

## Verified loss scenarios

1. **Preflight absence (2026-11-30)**: neither the host receiver nor
   the guest agent unit was installed yet. The host had no guest
   telemetry and raised the full missing-temperature alarm set. The
   same state is reached whenever both units are stopped.
2. **Deliberate sender stop**: stopping `gpu-thermal-agent.service`
   let the 5 s deadline expire; the host reported `guest: stale`,
   alarms for both GPUs, `maximum_required: true`. Restarting the
   sender cleared the alarms within one packet (fresh guest,
   `maximum_required: false`).
3. **Receiver stop**: with the host receiver down for 5 s the guest
   logged delivery failures and reconnected with the same process once
   the receiver returned.
4. **Controller serial lease loss** (installed-blower test,
   2026-12-01): 12.7 s of silence at 25 % duty → `FAILSAFE STALE
   req=100 applied=100`, RPM returned to 4129–4140.
5. **R580 benchmark incident (operator-confirmed)**: during the
   2026-12-04 R580 llama.cpp baseline session the guest NVML library
   became unusable (kernel driver 580.178.04 with a mismatched
   userspace NVML build). The telemetry chain reported failures, the
   supervisor kept sending FAULT and the controller held the blower at
   full duty for the duration. After the operator restored the guest
   telemetry feed, the controller returned to `AUTOMATIC NONE req=35
   applied=35` (temp 33 °C, age_ms=72, ≈1839 RPM). This is the
   deployed failsafe exercised under a real NVML outage. The in-repo
   mechanism tests above are the reproducible evidence; the incident
   statement is operator-confirmed.

## Recovery ladder (observed)

After the fault cause disappears, the supervisor does not immediately
renew leases:

1. `FAILSAFE HOST req=100 applied=100` persists while any anomaly
   remains.
2. `Waiting for full-speed tach recovery` — the tachometer must show a
   plausible, settled full-duty RPM (≥ 3650 RPM at 100 % deployed)
   before any reduced duty is considered.
3. `Waiting for healthy samples` — three consecutive good polls.
4. Only then HB ON + fresh TEMP resumes; the controller enters
   AUTOMATIC and ramps applied duty down at ≤ 1 %/200 ms
   (observed 100 → 96 → 84 → … → 35 with RPM 3952 → 3116 → ≈1839).

`evidence/aux-plateaus.jsonl` and `evidence/aux-restored.json` record
an observed full pass through this ladder.

## Design notes

- The guest agent acquires a **new NVML sample on every packet** with
  its own wall-clock timestamp and keeps one NVML session open
  (re-enumeration per packet; the original reopen-per-sample agent took
  ≈2.4 s between warm samples and was replaced for this reason).
- Duplicate timestamps can only renew the link — a temperature is
  never replayed (host adapter and supervisor both enforce this).
- The controller's own leases are monotonic-time based; clock
  desynchronization between host and guest shows up as stale/expired
  samples and therefore fails safe.
- NVML field errors are explicit: unsupported power (rc=3, the A400)
  is recorded as optional; a failed P100 temperature is an error and
  raises alarms.
