import unittest
from host.client import Bridge, frame

P100 = "GPU-P100-TEST"

class Adapter(unittest.TestCase):
    def setUp(self):
        self.commands = []
        self.bridge = Bridge(self.commands.append, P100)
        self.packet = dict(timestamp=99.5, devices=[dict(uuid="other", temperature=12),
                                                   dict(uuid=P100, temperature=51.2)])

    def step(self, vm="running"):
        self.bridge.update(vm, self.packet, lambda: 100)

    def test_select_and_deduplicate(self):
        self.step()
        self.step()
        self.assertEqual(self.commands, ["HB ON","TEMP 52 500","HB ON"])

    def test_invalid_sources(self):
        for timestamp in (90,101,float("nan")):
            self.packet["timestamp"] = timestamp
            self.step()
            self.assertEqual(self.commands[-1],"FAULT")
        self.packet["timestamp"] = 100
        self.packet["devices"].pop()
        self.step()
        self.assertEqual(self.commands[-1],"FAULT")

    def test_state_evidence(self):
        self.step("unknown")
        self.step("stopped")
        self.assertEqual(self.commands,["FAULT","HB OFF"])

    def test_wire(self):
        self.assertTrue(frame("ID").startswith(b"1 ID*"))
        for bad in ("HB ON\n","*", "x"*100):
            with self.assertRaises(ValueError): frame(bad)
