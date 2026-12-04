from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "service"))
from gpu import owner_samples

TEST_UUID = "GPU-P100-TEST"


class ThermalSourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.card = self.root / "0000:01:00.0"
        self.node = self.card / "hwmon/hwmon0"
        self.node.mkdir(parents=True)
        for key, value in (("vendor","0x10de"),("device","0x15f8"),
                           ("subsystem_vendor","0x10de"),("subsystem_device","0x118f")):
            (self.card / key).write_text(value)
        (self.root / "nvidia_rs").mkdir()
        (self.card / "driver").symlink_to(self.root / "nvidia_rs", target_is_directory=True)
        (self.node / "name").write_text("nvdriver")
        (self.node / "temp1_label").write_text("PH400 live TSENSE")
        self.temp = self.node / "temp1_input"
        self.temp.write_text("31000")
        self.stream = owner_samples(self.card.name, TEST_UUID, self.root)
        self.addCleanup(self.stream.close)

    def test_stable_temperature_renews_successful_acquisitions(self):
        with patch("gpu.time.monotonic", side_effect=[0, 0.1, 4, 4.1]), \
             patch("gpu.time.time", side_effect=[100, 104]):
            for stamp in (100, 104):
                packet = next(self.stream)
                device, = packet["devices"]
                self.assertEqual((device["uuid"], device["temperature"]), (TEST_UUID, 31))
                self.assertEqual(packet["timestamp"], stamp)

    def test_expired_acquisition_cannot_publish(self):
        with patch("gpu.time.monotonic", side_effect=[0, 2.5]):
            self.assertFalse(next(self.stream)["devices"])

    def test_failed_or_unidentified_acquisition_cannot_publish(self):
        self.assertTrue(next(self.stream)["devices"])
        self.temp.unlink()
        self.assertFalse(next(self.stream)["devices"])
        self.temp.write_text("31000")
        self.assertTrue(next(self.stream)["devices"])
        self.temp.write_text("999999")
        self.assertFalse(next(self.stream)["devices"])
        (self.node / "temp1_label").write_text("generic cached temperature")
        self.temp.write_text("35000")
        self.assertFalse(next(self.stream)["devices"])
        (self.card / "driver").unlink()
        self.assertFalse(next(self.stream)["devices"])

    def test_wrong_subsystem_cannot_publish(self):
        (self.card / "subsystem_device").write_text("0x0000")
        self.assertFalse(next(self.stream)["devices"])
