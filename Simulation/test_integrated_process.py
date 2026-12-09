"""Headless regression tests for integrated TC Bonder process + thermal model."""
from __future__ import annotations
import unittest
from integrated_process_model import IntegratedTCBonderModel

class IntegratedModelTests(unittest.TestCase):
    def test_normal_cycle_completes(self):
        model = IntegratedTCBonderModel(350, 25, 5, coolant_on=True, interlock_enabled=True)
        self.assertEqual(model.run_to_terminal(12000), "COMPLETE")
        self.assertGreaterEqual(model.process.hold_elapsed_s, 5.0)
        self.assertLessEqual(model.thermal.state.heater, 80.0)
        self.assertFalse(model.thermal.state.heater_tripped)

    def test_coolant_flow_fault_trips_during_bond(self):
        model = IntegratedTCBonderModel(300, 20, 2, coolant_on=True, interlock_enabled=True)
        model.start()
        while model.state != "BOND" and model.state not in ("FAULT", "COMPLETE"):
            model.step()
        model.step()
        model.set_safety(coolant_failure=True)
        self.assertEqual(model.state, "FAULT")
        self.assertEqual(model.thermal.state.heater_power_w, 0.0)

    def test_door_open_trips(self):
        model = IntegratedTCBonderModel()
        model.start()
        model.set_safety(door_closed=False)
        self.assertEqual(model.state, "FAULT")

    def test_emergency_stop_trips(self):
        model = IntegratedTCBonderModel()
        model.start()
        model.set_safety(emergency_stop=True)
        self.assertEqual(model.state, "FAULT")

    def test_vacuum_loss_during_alignment_trips(self):
        model = IntegratedTCBonderModel()
        model.start()
        while model.state != "ALIGN" and model.state not in ("FAULT", "COMPLETE"):
            model.step()
        model.set_safety(vacuum_ok=False)
        self.assertEqual(model.state, "FAULT")

    def test_overload_injection_during_bond_trips(self):
        model = IntegratedTCBonderModel(300, 20, 2)
        model.start()
        while model.state != "BOND" and model.state not in ("FAULT", "COMPLETE"):
            model.step()
        model.set_safety(inject_overload=True)
        self.assertEqual(model.state, "FAULT")

    def test_pump_off_causes_cooling_block_overtemperature_trip(self):
        model = IntegratedTCBonderModel(350, 25, 2, coolant_on=False, interlock_enabled=True)
        self.assertEqual(model.run_to_terminal(12000), "FAULT")
        self.assertIn("냉각 블록 과온", model.process.fault_message)

if __name__ == "__main__":
    unittest.main(verbosity=2)
