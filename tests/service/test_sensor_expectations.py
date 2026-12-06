"""Host-side missing-sensor expectations around VFIO passthrough."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "service"))
from server import expected_sensor_keys


class ExpectedSensorKeys(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "BDF directory names are not valid on Windows")
    def test_vfio_bound_nouveau_key_is_not_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dev = root / "0000:21:00.0"
            dev.mkdir(parents=True)
            driver = root / "vfio-pci"
            driver.mkdir()
            (dev / "driver").symlink_to(driver)
            missing = expected_sensor_keys(
                {"nouveau/0000:21:00.0/temp1/temperature", "hp_wmi_sensors/8F/Aux Fan/speed"},
                set(), pci_root=root)
            self.assertEqual(missing, {"hp_wmi_sensors/8F/Aux Fan/speed"})

    @unittest.skipIf(os.name == "nt", "BDF directory names are not valid on Windows")
    def test_nouveau_bound_key_still_alarms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dev = root / "0000:21:00.0"
            dev.mkdir(parents=True)
            driver = root / "nouveau"
            driver.mkdir()
            (dev / "driver").symlink_to(driver)
            missing = expected_sensor_keys(
                {"nouveau/0000:21:00.0/temp1/temperature"}, set(), pci_root=root)
            self.assertEqual(missing, {"nouveau/0000:21:00.0/temp1/temperature"})

    @unittest.skipIf(os.name == "nt", "BDF directory names are not valid on Windows")
    def test_unbound_device_key_still_alarms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = expected_sensor_keys(
                {"nouveau/0000:21:00.0/temp1/temperature"}, set(), pci_root=root)
            self.assertEqual(missing, {"nouveau/0000:21:00.0/temp1/temperature"})

    def test_unrelated_missing_keys_unchanged(self):
        keys = {"nvme/0000:2e:00.0/temp1/temperature", "coretemp/0/temp1/temperature"}
        self.assertEqual(expected_sensor_keys(keys, set()), keys)


if __name__ == "__main__":
    unittest.main()
