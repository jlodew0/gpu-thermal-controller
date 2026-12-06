"""Multi-guest telemetry aggregation and cooling-zone separation.

Two guests (e.g. VM 100 with an RTX A400 and VM 110 with a Tesla P100)
publish to one receiver. Each GPU keeps independent per-source state;
the P100 blower zone consumes only the P100's validated samples, and
the A400 can never influence it.
"""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "service"))
from monitor import Guest
from p100_pwm import demand

P100 = "GPU-a4a07cdf-f312-ed05-5f24-e4ffa76c0cb8"
A400 = "GPU-97becc27-1cfa-d29e-fc01-4e68e6b081a5"


def packet(ts, uuid, temp, source):
    return {"timestamp": ts, "source": source, "errors": [],
            "devices": [{"uuid": uuid, "name": "gpu", "temperature": temp,
                         "power": None, "utilization": 0}]}


class MultiGuest(unittest.TestCase):
    def test_concurrent_publishers_never_overwrite_each_other(self):
        guest = Guest(5)
        guest.receive(packet(100, P100, 30, "vm110"), now=100, clock=10)
        guest.receive(packet(100.5, A400, 44, "vm100"), now=100, clock=10.2)
        state, merged = guest.current(clock=12)
        self.assertEqual(state, "fresh")
        self.assertEqual(sorted(d["uuid"] for d in merged["devices"]), [A400, P100])
        self.assertEqual(sorted(merged["sources"]), ["vm100", "vm110"])
        # Reversed arrival order gives the same merged result.
        guest2 = Guest(5)
        guest2.receive(packet(200.5, A400, 44, "vm100"), now=200, clock=20)
        guest2.receive(packet(200, P100, 30, "vm110"), now=200, clock=20.2)
        state, merged = guest2.current(clock=22)
        self.assertEqual(state, "fresh")
        self.assertEqual(sorted(d["uuid"] for d in merged["devices"]), [A400, P100])

    def test_stale_source_does_not_hide_the_other_gpu(self):
        guest = Guest(5)
        guest.receive(packet(100, P100, 30, "vm110"), now=100, clock=10)
        guest.receive(packet(100.5, A400, 44, "vm100"), now=100, clock=10.2)
        state, merged = guest.current(clock=20)  # both stale
        self.assertEqual(state, "stale")
        self.assertIsNone(merged)
        # Only the A400 source keeps publishing afterwards.
        guest.receive(packet(121, A400, 45, "vm100"), now=121, clock=21.5)
        state, merged = guest.current(clock=22)
        self.assertEqual(state, "fresh")
        self.assertEqual([d["uuid"] for d in merged["devices"]], [A400])
        self.assertEqual(guest.gpu(A400, clock=22)[0], "fresh")
        self.assertEqual(guest.gpu(P100, clock=22)[0], "stale")

    def test_missing_gpu_reports_never_received(self):
        guest = Guest(5)
        state, packet = guest.gpu(P100, clock=5)
        self.assertEqual(state, "never received")
        self.assertIsNone(packet)

    def test_duplicate_identity_rejected_while_owner_fresh(self):
        guest = Guest(5)
        guest.receive(packet(100, P100, 30, "vm110"), now=100, clock=10)
        with self.assertRaises(ValueError):
            guest.receive(packet(101, P100, 31, "vm100"), now=101, clock=11)

    def test_identity_takeover_after_owner_stale(self):
        guest = Guest(5)
        guest.receive(packet(100, P100, 30, "vm110"), now=100, clock=10)
        # Owner goes stale; another source may now claim the GPU.
        guest.receive(packet(130, P100, 32, "vm100"), now=130, clock=30)
        state, sample = guest.gpu(P100, clock=31)
        self.assertEqual(state, "fresh")
        self.assertEqual(sample["devices"][0]["temperature"], 32)

    def test_out_of_order_is_per_source_not_global(self):
        guest = Guest(5)
        guest.receive(packet(200, A400, 44, "vm100"), now=200, clock=20)
        # A slightly older timestamp from a DIFFERENT source is fine
        # (the old shared watermark rejected it).
        guest.receive(packet(199, P100, 30, "vm110"), now=200, clock=20.2)
        state, merged = guest.current(clock=21)
        self.assertEqual(state, "fresh")
        self.assertEqual(sorted(d["uuid"] for d in merged["devices"]), [A400, P100])
        # The SAME source stepping backwards is still rejected.
        with self.assertRaises(ValueError):
            guest.receive(packet(199.5, A400, 43, "vm100"), now=200, clock=20.4)

    def test_guest_restart_and_automatic_recovery(self):
        guest = Guest(5)
        guest.receive(packet(100, P100, 30, "vm110"), now=100, clock=10)
        self.assertEqual(guest.gpu(P100, clock=12)[0], "fresh")
        # After an outage the samples go stale; the same source resumes
        # (its clock may be anywhere inside the freshness window) and the
        # zone recovers without any manual action.
        self.assertEqual(guest.gpu(P100, clock=20)[0], "stale")
        guest.receive(packet(150, P100, 31, "vm110"), now=150, clock=21)
        self.assertEqual(guest.gpu(P100, clock=22)[0], "fresh")
        self.assertEqual(guest.gpu(P100, clock=30)[0], "stale")
        guest.receive(packet(200, P100, 32, "vm110"), now=200, clock=31)
        state, sample = guest.gpu(P100, clock=32)
        self.assertEqual(state, "fresh")
        self.assertEqual(sample["devices"][0]["temperature"], 32)

    def test_unauthorized_source_rejected(self):
        guest = Guest(5, allowed_sources={"vm100", "vm110"})
        with self.assertRaises(ValueError):
            guest.receive(packet(100, P100, 30, "vm999"), now=100, clock=10)
        guest.receive(packet(100, P100, 30, "vm110"), now=100, clock=11)

    def test_source_identity_bound_to_client_ip(self):
        guest = Guest(5, allowed_sources={"vm100", "vm110"},
                      source_map={"vm100": "192.168.0.5", "vm110": "192.168.0.31"})
        # A legacy packet without a source field from a mapped IP gets
        # the mapped identity.
        guest.receive(packet(100, P100, 30, None), now=100, clock=10,
                      source_ip="192.168.0.31")
        self.assertEqual(guest.gpu(P100, clock=11)[0], "fresh")
        state, merged = guest.current(clock=11)
        self.assertIn("vm110", merged["sources"])
        # A sender-provided name is not trusted: claiming a different
        # source than the IP mapping is rejected.
        with self.assertRaises(ValueError):
            guest.receive(packet(101, A400, 44, "vm100"), now=101, clock=12,
                          source_ip="192.168.0.31")
        # An unmapped IP is rejected while allow-listing is active.
        with self.assertRaises(ValueError):
            guest.receive(packet(102, A400, 44, "vm100"), now=102, clock=13,
                          source_ip="192.168.0.99")
        # Mapped source with its correct claim is accepted.
        guest.receive(packet(103, A400, 44, "vm100"), now=103, clock=14,
                      source_ip="192.168.0.5")
        state, merged = guest.current(clock=14)
        self.assertEqual(sorted(d["uuid"] for d in merged["devices"]), [A400, P100])

    def test_source_map_absent_keeps_field_semantics(self):
        guest = Guest(5)
        guest.receive(packet(100, P100, 30, "vm110"), now=100, clock=10,
                      source_ip="10.0.0.1")
        state, merged = guest.current(clock=11)
        self.assertIn("vm110", merged["sources"])

    def test_legacy_single_guest_multi_gpu(self):
        guest = Guest(5)
        data = {"timestamp": 100, "errors": [], "devices": [
            {"uuid": P100, "name": "Tesla P100", "temperature": 30, "power": 100.0, "utilization": 0},
            {"uuid": A400, "name": "RTX A400", "temperature": 44, "power": None, "utilization": 7}]}
        guest.receive(data, now=100, clock=10)
        state, merged = guest.current(clock=11)
        self.assertEqual(state, "fresh")
        self.assertEqual(merged["sources"], ["single"])
        self.assertEqual(sorted(d["uuid"] for d in merged["devices"]), [A400, P100])
        self.assertEqual(guest.gpu(P100, clock=11)[0], "fresh")
        self.assertEqual(guest.gpu(A400, clock=11)[0], "fresh")

    def test_source_registry_is_bounded(self):
        from monitor import MAX_SOURCES
        guest = Guest(5)
        for i in range(MAX_SOURCES):
            guest.receive(packet(100 + i * 0.1, P100 if i == 0 else "GPU-0000000%d-0000-0000-0000-00000000000%d" % (i, i),
                                 None if i == 0 else 30 + i, "vm%02d" % i), now=100, clock=10 + i * 0.1)
        # A new live source beyond the cap is rejected while all slots
        # are fresh...
        with self.assertRaises(ValueError):
            guest.receive(packet(101, "GPU-00000099-0000-0000-0000-000000000099", 40, "vm99"),
                          now=101, clock=12)
        # ...but after the earlier sources expire they are reclaimed and
        # the same admission succeeds with a bounded registry.
        guest.receive(packet(200, "GPU-00000099-0000-0000-0000-000000000099", 40, "vm99"),
                      now=200, clock=100)
        self.assertLessEqual(len(guest.sources), MAX_SOURCES)


class ZoneSeparation(unittest.TestCase):
    def test_a400_samples_never_influence_the_p100_zone(self):
        guest = Guest(5)
        p100_gpu = {"uuid": P100, "name": "Tesla P100", "temperature": 60,
                    "power": 100.0, "utilization": 0}
        a400_gpu = {"uuid": A400, "name": "RTX A400", "temperature": 90,
                    "power": None, "utilization": 100}
        guest.receive({"timestamp": 100, "source": "vm110", "errors": [],
                       "devices": [p100_gpu]}, now=100, clock=10)
        # A400's extreme telemetry must not disturb the P100 zone even
        # when it arrives later with a higher timestamp.
        guest.receive({"timestamp": 101, "source": "vm100", "errors": [],
                       "devices": [a400_gpu]}, now=100, clock=10.2)
        state, sample = guest.gpu(P100, clock=11)
        self.assertEqual(state, "fresh")
        reason, temp = demand(sample, 101, 100, 2520, 0, True, P100)
        self.assertEqual((reason, temp), ("", 60))

    def test_missing_stale_invalid_p100_keeps_full_failsafe(self):
        guest = Guest(5)
        # Only the A400 publishes fresh samples.
        guest.receive(packet(100, A400, 44, "vm100"), now=100, clock=10)
        state, sample = guest.gpu(P100, clock=11)
        self.assertEqual(state, "never received")
        self.assertTrue(demand(None, 101, 100, 2520, 0, True, P100)[0])
        # Stale P100 owner.
        guest.receive(packet(100, P100, 30, "vm110"), now=100, clock=11)
        self.assertEqual(guest.gpu(P100, clock=30)[0], "stale")
        self.assertTrue(demand(None, 131, 100, 2520, 0, True, P100)[0])
        # Fresh but invalid temperature.
        guest.receive(packet(135, P100, None, "vm110"), now=135, clock=31)
        state, sample = guest.gpu(P100, clock=32)
        self.assertEqual(state, "fresh")
        self.assertTrue(demand(sample, 136, 100, 2520, 0, True, P100)[0])

    def test_p100_zone_runs_while_a400_is_absent(self):
        guest = Guest(5)
        guest.receive(packet(100, P100, 29.2, "vm110"), now=100, clock=10)
        state, sample = guest.gpu(P100, clock=11)
        self.assertEqual(state, "fresh")
        self.assertEqual(demand(sample, 101, 100, 2520, 0, True, P100), ("", 30))


if __name__ == "__main__":
    unittest.main()
