import os
import datetime
import pandas as pd
from typing import List, Dict, Any, Optional
from src.battery import Battery
from src.logger import setup_logger

class AlertSystem:
    """
    Monitors battery telemetry values against configured thresholds,
    detects advanced faults (including Thermal Runaway Risk), and logs alerts.
    """
    def __init__(
        self,
        max_temp: float = 45.0,
        min_soc: float = 20.0,
        min_voltage: float = 300.0,
        max_voltage: float = 420.0,
        max_charge_current: float = 150.0,
        max_discharge_current: float = -300.0
    ):
        self.max_temp = max_temp
        self.min_soc = min_soc
        self.min_voltage = min_voltage
        self.max_voltage = max_voltage
        self.max_charge_current = max_charge_current
        self.max_discharge_current = max_discharge_current
        
        # State tracking for rate-of-change calculations (dT/dt)
        # Structure: {battery_id: {"temp": float, "timestamp": datetime}}
        self.last_state: Dict[str, Dict[str, Any]] = {}
        
        self.logger = setup_logger("AlertSystem")
        
        # Session log path
        self.fault_log_path = os.path.join("data", "session_logs", "fault_log.csv")
        os.makedirs(os.path.dirname(self.fault_log_path), exist_ok=True)

    def check_state(self, battery: Battery, timestamp: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Evaluates the current state of a Battery and generates safety protection alerts.
        Detects: Over/Under Voltage, Over Current, Over Temp, Low SOC, and Thermal Runaway.
        """
        alerts = []
        
        # Parse timestamp
        ts_str = timestamp or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            ts_dt = datetime.datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            ts_dt = datetime.datetime.now()

        # 1. Thermal Runaway Risk Check (dT/dt > 0.2 °C/s and Temp > 50 °C)
        b_id = battery.battery_id
        if b_id in self.last_state:
            prev = self.last_state[b_id]
            dt = (ts_dt - prev["timestamp"]).total_seconds()
            
            if dt > 0.0:
                dt_dt = (battery.temperature - prev["temp"]) / dt
                # Thermal Runaway Threshold: Temperature > 50°C and rising rate > 0.2°C/sec
                if battery.temperature > 50.0 and dt_dt > 0.20:
                    alert = {
                        "timestamp": ts_str,
                        "parameter": "Thermal Runaway",
                        "value": battery.temperature,
                        "threshold": 50.0,
                        "severity": "Critical",
                        "message": f"CRITICAL: Thermal Runaway Risk! Temp is {battery.temperature:.1f}°C and rising at {dt_dt:.3f}°C/s!"
                    }
                    alerts.append(alert)
                    self.logger.critical(f"PROTECTION SHUTDOWN TRIGGERED: {alert['message']}")
        
        # Update last state
        self.last_state[b_id] = {"temp": battery.temperature, "timestamp": ts_dt}

        # 2. Temperature Threshold
        if battery.temperature > self.max_temp:
            alert = {
                "timestamp": ts_str,
                "parameter": "Temperature",
                "value": battery.temperature,
                "threshold": self.max_temp,
                "severity": "Critical" if battery.temperature > 48.0 else "Warning",
                "message": f"Overheating: Temp is {battery.temperature:.1f}°C (Threshold: {self.max_temp}°C)."
            }
            alerts.append(alert)
            self.logger.warning(f"ALERT: {alert['message']}")

        # 3. State of Charge (SOC) Check
        if battery.soc < self.min_soc:
            alert = {
                "timestamp": ts_str,
                "parameter": "SOC",
                "value": battery.soc,
                "threshold": self.min_soc,
                "severity": "Critical" if battery.soc < 10.0 else "Warning",
                "message": f"Low Battery: SOC is {battery.soc:.1f}% (Threshold: {self.min_soc}%)."
            }
            alerts.append(alert)
            self.logger.warning(f"ALERT: {alert['message']}")

        # 4. Under-voltage Check
        if battery.voltage < self.min_voltage:
            alert = {
                "timestamp": ts_str,
                "parameter": "Voltage",
                "value": battery.voltage,
                "threshold": self.min_voltage,
                "severity": "Critical",
                "message": f"Under-voltage: Voltage is {battery.voltage:.1f}V (Safe Limit: {self.min_voltage}V)."
            }
            alerts.append(alert)
            self.logger.critical(f"ALERT: {alert['message']}")

        # 5. Over-voltage Check
        if battery.voltage > self.max_voltage:
            alert = {
                "timestamp": ts_str,
                "parameter": "Voltage",
                "value": battery.voltage,
                "threshold": self.max_voltage,
                "severity": "Critical",
                "message": f"Over-voltage: Voltage is {battery.voltage:.1f}V (Safe Limit: {self.max_voltage}V)."
            }
            alerts.append(alert)
            self.logger.critical(f"ALERT: {alert['message']}")

        # 6. Over-current Check (Charge / Discharge)
        if battery.current > self.max_charge_current:
            alert = {
                "timestamp": ts_str,
                "parameter": "Current",
                "value": battery.current,
                "threshold": self.max_charge_current,
                "severity": "Warning",
                "message": f"Overcharge Current: Current is {battery.current:.1f}A (Safe Limit: {self.max_charge_current}A)."
            }
            alerts.append(alert)
            self.logger.warning(f"ALERT: {alert['message']}")
            
        elif battery.current < self.max_discharge_current:
            alert = {
                "timestamp": ts_str,
                "parameter": "Current",
                "value": battery.current,
                "threshold": self.max_discharge_current,
                "severity": "Critical",
                "message": f"Overdischarge Current: Current is {battery.current:.1f}A (Safe Limit: {self.max_discharge_current}A)."
            }
            alerts.append(alert)
            self.logger.critical(f"ALERT: {alert['message']}")

        # Log alerts to CSV session file
        if alerts:
            self._log_faults_to_csv(alerts)

        return alerts

    def _log_faults_to_csv(self, alerts: List[Dict[str, Any]]) -> None:
        """
        Appends alerts to the session CSV fault database.
        """
        try:
            df_new = pd.DataFrame(alerts)
            file_exists = os.path.exists(self.fault_log_path)
            df_new.to_csv(self.fault_log_path, mode='a', index=False, header=not file_exists)
        except Exception as e:
            self.logger.error(f"Failed to log faults to CSV: {e}")

    def check_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Scans a historical telemetry DataFrame for safety violations.
        """
        alerts_list = []
        required = {"timestamp", "voltage", "current", "temperature", "soc", "soh"}
        if not required.issubset(df.columns):
            raise ValueError(f"DataFrame must contain all of: {required}")
            
        # Reset local tracking to ensure clean evaluations
        self.last_state.clear()
        temp_bat = Battery(battery_id="df_eval")
        
        # Detect if charge_cycles is in the data
        has_cycles = "charge_cycles" in df.columns

        for _, row in df.iterrows():
            temp_bat.update_state(
                voltage=row["voltage"],
                current=row["current"],
                temperature=row["temperature"],
                soc=row["soc"],
                soh=row["soh"],
                charge_cycles=row["charge_cycles"] if has_cycles else 0.0
            )
            row_alerts = self.check_state(temp_bat, timestamp=str(row["timestamp"]))
            alerts_list.extend(row_alerts)
            
        return pd.DataFrame(alerts_list)
