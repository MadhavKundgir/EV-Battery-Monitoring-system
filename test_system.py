import unittest
import os
import pandas as pd
import numpy as np
from src.battery import Battery
from src.alerts import AlertSystem
from src.analyzer import DataAnalyzer
from src.monitor import BatteryMonitor
from src.can_bus import CANBusSimulator

class TestEVBatterySystem(unittest.TestCase):
    
    def setUp(self):
        # Create a tiny mock telemetry file for monitor loading tests
        self.test_csv = "data_test_temp.csv"
        self.mock_data = pd.DataFrame({
            "timestamp": [
                "2026-06-20 00:00:00",
                "2026-06-20 00:00:30",
                "2026-06-20 00:01:00",
                "2026-06-20 00:01:30"
            ],
            "voltage": [350.0, 348.0, 360.0, 350.0],
            "current": [-20.0, -50.0, 100.0, 0.0],
            "temperature": [25.0, 26.5, 46.0, 30.0],
            "soc": [90.0, 88.0, 89.5, 89.5],
            "soh": [100.0, 100.0, 99.9, 99.9],
            "charge_cycles": [0.01, 0.02, 0.03, 0.04]
        })
        self.mock_data.to_csv(self.test_csv, index=False)

    def tearDown(self):
        # Clean up temporary test files
        if os.path.exists(self.test_csv):
            os.remove(self.test_csv)
        if os.path.exists("test_report.pdf"):
            os.remove("test_report.pdf")
        if os.path.exists("test_report.xlsx"):
            os.remove("test_report.xlsx")
        
        # Clean up log output directories created during tests
        session_telemetry = os.path.join("data", "session_logs", "telemetry_log.csv")
        session_faults = os.path.join("data", "session_logs", "fault_log.csv")
        if os.path.exists(session_telemetry):
            try:
                os.remove(session_telemetry)
            except PermissionError:
                pass
        if os.path.exists(session_faults):
            try:
                os.remove(session_faults)
            except PermissionError:
                pass

    def test_battery_calculations(self):
        # Initialize battery
        bat = Battery(battery_id="Test_BAT_01", nominal_voltage=350.0, capacity_ah=100.0)
        
        # Test default states
        self.assertEqual(bat.battery_id, "Test_BAT_01")
        self.assertEqual(bat.get_status(), "Idle")
        
        # Test update state
        bat.update_state(voltage=340.0, current=-50.0, temperature=30.0, soc=85.0, soh=99.0, charge_cycles=1.2, dt_seconds=30.0)
        self.assertEqual(bat.voltage, 340.0)
        self.assertEqual(bat.current, -50.0)
        self.assertEqual(bat.temperature, 30.0)
        self.assertEqual(bat.soc, 85.0)
        self.assertEqual(bat.soh, 99.0)
        self.assertEqual(bat.charge_cycles, 1.2)
        
        # Check power calculation (P = V * I / 1000 kW)
        self.assertAlmostEqual(bat.get_power_kw(), -17.0)
        self.assertEqual(bat.get_status(), "Discharging")
        
        # Check virtual speed and range calculation
        speed = bat.get_virtual_speed_kmh()
        self.assertGreater(speed, 0.0)
        consumption = bat.get_energy_consumption_kwh_km()
        self.assertGreater(consumption, 0.0)
        rem_range = bat.get_remaining_range_km()
        self.assertGreater(rem_range, 0.0)

    def test_alert_system_and_thermal_runaway(self):
        alerts_sys = AlertSystem(max_temp=45.0, min_soc=20.0, min_voltage=300.0, max_voltage=420.0)
        bat = Battery(battery_id="Test_BAT_02")
        
        # Normal state
        bat.update_state(voltage=350.0, current=-10.0, temperature=28.0, soc=80.0, soh=100.0)
        alerts = alerts_sys.check_state(bat, timestamp="2026-06-20 00:00:00")
        self.assertEqual(len(alerts), 0)
        
        # Temperature increase - rising slowly
        bat.update_state(voltage=350.0, current=-10.0, temperature=51.0, soc=80.0, soh=100.0)
        alerts = alerts_sys.check_state(bat, timestamp="2026-06-20 00:03:00")
        # Should trigger standard overheating warning, but NOT thermal runaway because rate of change is small
        params = [a["parameter"] for a in alerts]
        self.assertIn("Temperature", params)
        self.assertNotIn("Thermal Runaway", params)
        
        # Reset alert state
        alerts_sys.last_state.clear()
        
        # Temperature increase - rising extremely fast (Thermal Runaway: Temp > 50 and dT/dt > 0.2°C/s)
        # Step 0: Set initial state at 28.0 °C
        bat.update_state(voltage=350.0, current=-10.0, temperature=28.0, soc=80.0, soh=100.0)
        alerts_sys.check_state(bat, timestamp="2026-06-20 00:00:00")
        
        # Step 1: Jump temp to 52.0 °C in 10 seconds -> dT/dt = (52 - 28) / 10 = 2.4 °C/s (> 0.2 °C/s)
        bat.update_state(voltage=350.0, current=-10.0, temperature=52.0, soc=80.0, soh=100.0)
        alerts = alerts_sys.check_state(bat, timestamp="2026-06-20 00:00:10")
        params = [a["parameter"] for a in alerts]
        self.assertIn("Thermal Runaway", params)

    def test_can_bus_simulator(self):
        can_sim = CANBusSimulator()
        
        # Mock battery dict values
        bat_values = {
            "voltage": 350.5,
            "current": -45.2,
            "power_kw": -15.842,
            "temperature": 42.5,
            "soc": 85.34,
            "speed_kmh": 80.5,
            "soh": 99.82,
            "charge_cycles": 12.345,
            "range_km": 285.4
        }
        
        # 1. Test 0x100
        encoded_100 = can_sim.encode_frame(0x100, bat_values)
        self.assertTrue(encoded_100.startswith("ID: 0x100"))
        # Decode and check
        hex_part = encoded_100.split("Data: ")[1]
        decoded_100 = can_sim.decode_frame(0x100, hex_part)
        self.assertAlmostEqual(decoded_100["voltage"], 350.5, places=1)
        self.assertAlmostEqual(decoded_100["current"], -45.2, places=1)
        self.assertAlmostEqual(decoded_100["power_kw"], -15.842, places=3)
        
        # 2. Test 0x101
        encoded_101 = can_sim.encode_frame(0x101, bat_values)
        self.assertTrue(encoded_101.startswith("ID: 0x101"))
        hex_part_101 = encoded_101.split("Data: ")[1]
        decoded_101 = can_sim.decode_frame(0x101, hex_part_101)
        self.assertAlmostEqual(decoded_101["temperature"], 42.5, places=1)
        self.assertAlmostEqual(decoded_101["soc"], 85.34, places=2)
        self.assertAlmostEqual(decoded_101["speed_kmh"], 80.5, places=1)

    def test_monitor_diagnostics_and_reports(self):
        monitor = BatteryMonitor(battery_id="MON_BAT_02", nominal_voltage=350.0, capacity_ah=100.0)
        
        # Test loading data
        df = monitor.load_dataset(self.test_csv)
        self.assertEqual(len(df), 4)
        
        # Test processing real-time point
        data_point = {
            "timestamp": "2026-06-20 00:02:00", 
            "voltage": 320.0, 
            "current": -15.0, 
            "temperature": 48.0, 
            "soc": 15.0, 
            "soh": 99.8,
            "charge_cycles": 0.05
        }
        alerts, predicted_soh = monitor.process_realtime_point(data_point)
        # Low SOC (15% < 20%) and high temperature (48 > 45) -> 2 alerts
        self.assertEqual(len(alerts), 2)
        # If model is loaded, SOH predicted will be close to true, if model isn't loaded it falls back to 99.8.
        self.assertGreater(predicted_soh, 0.0)

        # Test reports generation
        report = monitor.run_full_analysis()
        
        # PDF
        monitor.generate_pdf_report(report, "test_report.pdf")
        self.assertTrue(os.path.exists("test_report.pdf"))
        self.assertGreater(os.path.getsize("test_report.pdf"), 0)
        
        # Excel
        monitor.generate_excel_report(report, "test_report.xlsx")
        self.assertTrue(os.path.exists("test_report.xlsx"))
        self.assertGreater(os.path.getsize("test_report.xlsx"), 0)

if __name__ == "__main__":
    unittest.main()
