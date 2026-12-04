import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "service"))
os.environ["GPU_THERMAL_P100_UUID"] = "GPU-P100-TEST"
from p100_pwm import CONFIG, UUID, Supervisor, Tachometer, demand


class PWM(unittest.TestCase):
    def test_temperature_and_safety_inputs(self):
        gpu = dict(uuid=UUID, temperature=29.2, utilization=0)
        packet = dict(timestamp=100, devices=[gpu])
        self.assertEqual(demand(packet,101,100,2520,0,True), ("",30))
        for args in [(103,100,2520,0,True),(101,102,2520,0,True),
                     (101,100,999,0,True),(101,100,2520,1,True),
                     (101,100,8200,0,True),(101,100,2520,0,False)]:
            self.assertTrue(demand(packet,*args)[0])
        for util in (0, 100, None):
            self.assertEqual(demand(dict(packet, devices=[dict(gpu, utilization=util, temperature=72)]),101,100,2520,0,True), ("",72))
        for changes in [dict(uuid="other"),dict(temperature=None),
                        dict(temperature=126),dict(temperature=float("nan"))]:
            self.assertTrue(demand(dict(packet,devices=[dict(gpu,**changes)]),101,100,2520,0,True)[0])

    def test_repeated_observations_do_not_replay_temperature(self):
        client, guest = Mock(), Mock()
        commands = []
        def send(command):
            commands.append(command)
            if command == "CONFIG": return CONFIG
            if command == "STATUS":
                mode = "FAILSAFE HOST req=100" if commands[-2] == "FAULT" else "AUTOMATIC NONE req=50"
                return "OK "+mode+" applied=100 uptime_ms=1000"
            return "OK"
        client.send.side_effect=send
        gpu=dict(uuid=UUID,temperature=30,utilization=0)
        guest.current.side_effect=[("fresh",dict(timestamp=t,devices=[gpu])) for t in (100,100.5,101,101)]+[("stale",None)]
        with patch("p100_pwm.time.time",return_value=101), patch("p100_pwm.time.sleep",side_effect=[None]*4+[KeyboardInterrupt]), patch("p100_pwm.aux",return_value=(4100,0)), patch("p100_pwm.vm_present",return_value=True), self.assertRaises(KeyboardInterrupt):
            Supervisor(guest).session(client)
        self.assertEqual(commands[:6], ["FAULT", "MIN 35", "OFFLINE 100", "HYST 2",
                                          "CURVE 35 35 35 40 50 60 75 90 100", "CONFIG"])
        self.assertEqual(commands.count("TEMP 30 0"),1)
        self.assertEqual(commands[-2:],["FAULT","STATUS"])

    def test_reset_requires_new_configuration_before_heartbeat(self):
        client, guest = Mock(), Mock()
        client.send.side_effect = lambda cmd: "OK min=25" if cmd == "CONFIG" else "OK"
        supervisor = Supervisor(guest)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "configuration changed"):
                supervisor.session(client)
        self.assertEqual([x.args[0] for x in client.send.call_args_list], [
            "FAULT", "MIN 35", "OFFLINE 100", "HYST 2",
            "CURVE 35 35 35 40 50 60 75 90 100", "CONFIG"] * 2)
        guest.current.assert_not_called()

    def test_tach_median_deadline_and_failure_priority(self):
        for rpm, applied in [(8200,100), (6269,66), (3700,35)]:
            guard = Tachometer()
            for i, good in enumerate([1800,1900,2000]):
                guard.observe(good,0,i,applied)
            self.assertEqual(guard.observe(rpm,0,3,applied), (1900,"high RPM rejected"))
            self.assertEqual(guard.observe(rpm,0,10,applied), (None,"high RPM rejected"))
            self.assertEqual(guard.observe(rpm,0,11,applied)[0],None)
        for value, fault in [(0,0),(999,0),(None,0),(4100,1),(8200,1)]:
            guard = Tachometer()
            guard.observe(4100,0,0,100)
            self.assertIsNone(guard.observe(value,fault,1,100)[0])
            self.assertIsNone(guard.observe(8200,0,2,100)[0])

    def test_previous_protective_stop_replay(self):
        path = Path(__file__).resolve().parents[2]/"evidence/p100-supervised-gemm-20261201.jsonl"
        guard = Tachometer()
        for line in path.read_text().splitlines():
            ts, _, _, _, _, ctrl = json.loads(line)
            duty = int(re.search(r"applied=(\d+)", ctrl["status"])[1])
            filtered, flag = guard.observe(ctrl["rpm"],ctrl["fault"],ts,duty)
            self.assertIsNotNone(filtered)
        self.assertEqual(ctrl["rpm"],6269)
        self.assertEqual(flag,"high RPM rejected")
        self.assertTrue(3000 < filtered < 3200)

    def test_full_duty_hp_period_doubling_never_renews_history(self):
        guard = Tachometer()
        for stamp in range(5):
            guard.observe(4120, 0, stamp, 100)
        for stamp in (4.8, 5.6):
            guard.observe(8264, 0, stamp, 100)
            self.assertEqual(guard.quality, "probable_hp_double")
        guard.observe(8264, 0, 6.4, 100)
        self.assertEqual(guard.quality, "unexplained_high")
        self.assertIsNone(guard.observe(8264, 0, 13, 100)[0])
        self.assertIsNone(guard.observe(2300, 0, 14, 100)[0])
        self.assertEqual(guard.quality, "insufficient_full_duty")
        self.assertIsNone(guard.observe(8200, 1, 15, 100)[0])
        self.assertEqual(guard.quality, "unavailable")
