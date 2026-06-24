import os
import sys
import datetime
import joblib
import pandas as pd
from typing import Dict, Any, Optional, List

# Append parent directory to sys.path to allow importing from src
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.battery import Battery
from src.alerts import AlertSystem
from src.analyzer import DataAnalyzer
from src.notifier import EmailNotifier
from src.report_generator import ReportGenerator
from src.logger import setup_logger

class BatteryMonitor:
    """
    Coordinates battery state updates, ML SOH predictions, alert checking, 
    data logging, email notification triggers, and analytical report generations.
    """
    def __init__(self, battery_id: str, nominal_voltage: float = 350.0, capacity_ah: float = 170.0):
        self.battery_id = battery_id
        self.logger = setup_logger(f"Monitor_{battery_id}")
        self.battery = Battery(battery_id, nominal_voltage, capacity_ah)
        self.alert_system = AlertSystem()
        self.analyzer = DataAnalyzer()
        
        # Load ML SOH prediction model
        self.model_path = os.path.join(os.path.dirname(__file__), "models", "soh_model.pkl")
        self.soh_model = None
        self._load_ml_model()
        
        # Email Alert System
        self.notifier = EmailNotifier()
        
        # Data Log paths
        self.telemetry_log_path = os.path.join("data", "session_logs", "telemetry_log.csv")
        os.makedirs(os.path.dirname(self.telemetry_log_path), exist_ok=True)
        
        # Internal state tracking
        self.last_timestamp = None
        self.df_data = pd.DataFrame()
        
        self.logger.info(f"Upgraded BatteryMonitor initialized for Battery ID: {battery_id}")

    def _load_ml_model(self) -> None:
        """
        Loads the SOH regression model from joblib file.
        """
        if os.path.exists(self.model_path):
            try:
                self.soh_model = joblib.load(self.model_path)
                self.logger.info("Successfully loaded ML State of Health (SOH) model.")
            except Exception as e:
                self.logger.error(f"Failed to load SOH model: {e}")
        else:
            self.logger.warning("ML SOH prediction model not found. Fallback logic will be utilized.")

    def set_smtp_notifier(self, notifier: EmailNotifier) -> None:
        """
        Sets a customized SMTP email notifier from the UI config.
        """
        self.notifier = notifier

    def load_dataset(self, filepath: str) -> pd.DataFrame:
        """
        Loads telemetry log from a CSV file.
        """
        if not os.path.exists(filepath):
            self.logger.error(f"File not found: {filepath}")
            raise FileNotFoundError(f"Telemetry data file not found at: {filepath}")

        try:
            self.logger.info(f"Loading dataset from: {filepath}")
            df = pd.read_csv(filepath)
            
            required_cols = {"timestamp", "voltage", "current", "temperature", "soc", "soh"}
            if not required_cols.issubset(df.columns):
                missing = required_cols - set(df.columns)
                self.logger.error(f"Missing required columns in CSV: {missing}")
                raise ValueError(f"CSV file is missing columns: {missing}")
                
            self.df_data = df
            self.logger.info(f"Successfully loaded {len(df)} telemetry records.")
            return df
        except Exception as e:
            self.logger.error(f"Failed to load dataset: {e}")
            raise

    def process_realtime_point(self, data_point: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], float]:
        """
        Processes a single telemetry reading:
         1. Calculates time elapsed since last record to update throughput and cycles.
         2. Predicts State of Health (SOH) using the ML Model.
         3. Updates Battery object.
         4. Checks for safety warnings and critical faults.
         5. Saves telemetry to the CSV database.
         6. Dispatches email alerts for critical events.
        Returns a tuple: (list of alerts triggered, predicted SOH).
        """
        try:
            # Time delta calculation
            ts_str = data_point.get("timestamp")
            dt_seconds = 30.0
            
            if ts_str and self.last_timestamp:
                try:
                    t1 = datetime.datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
                    t0 = datetime.datetime.strptime(self.last_timestamp, "%Y-%m-%d %H:%M:%S")
                    dt_seconds = (t1 - t0).total_seconds()
                except ValueError:
                    pass
            
            self.last_timestamp = ts_str
            
            # Retrieve or calculate cycles
            charge_cycles = data_point.get("charge_cycles", 0.0)
            if charge_cycles <= 0.0:
                # Accumulate on battery class
                ah_delta = abs(data_point["current"]) * (dt_seconds / 3600.0)
                self.battery.cumulative_ah_throughput += ah_delta
                charge_cycles = self.battery.cumulative_ah_throughput / (2.0 * self.battery.capacity_ah)
            
            # Predict SOH using ML Model
            predicted_soh = float(data_point["soh"])  # Fallback to simulated SOH
            
            if self.soh_model is not None:
                # Features: voltage, current, temperature, charge_cycles
                features = pd.DataFrame([[
                    data_point["voltage"],
                    data_point["current"],
                    data_point["temperature"],
                    charge_cycles
                ]], columns=["voltage", "current", "temperature", "charge_cycles"])
                try:
                    predicted_soh = float(self.soh_model.predict(features)[0])
                except Exception as e:
                    self.logger.error(f"Inference prediction error: {e}")
            
            # Update Battery physical state (with ML predicted SOH)
            self.battery.update_state(
                voltage=data_point["voltage"],
                current=data_point["current"],
                temperature=data_point["temperature"],
                soc=data_point["soc"],
                soh=predicted_soh,
                charge_cycles=charge_cycles,
                dt_seconds=dt_seconds
            )
            
            # Check alerts
            alerts = self.alert_system.check_state(self.battery, timestamp=ts_str)
            
            # Save telemetry reading to session CSV database
            record = self.battery.to_dict()
            record["timestamp"] = ts_str
            record["true_soh"] = data_point.get("soh", 100.0)
            record["predicted_soh"] = predicted_soh
            
            self.save_telemetry_record(record, self.telemetry_log_path)
            
            # Dispatch email notifications for critical events
            for alt in alerts:
                if alt.get("severity") == "Critical":
                    self.notifier.send_alert(alt, record)
                    
            return alerts, predicted_soh
            
        except Exception as e:
            self.logger.error(f"Telemetry processing failed: {e}")
            raise

    def save_telemetry_record(self, record: Dict[str, Any], filepath: str) -> None:
        """
        Appends a telemetry record to CSV file.
        """
        try:
            df_new = pd.DataFrame([record])
            file_exists = os.path.exists(filepath)
            df_new.to_csv(filepath, mode='a', index=False, header=not file_exists)
        except Exception as e:
            self.logger.error(f"Failed to save telemetry point: {e}")

    def run_full_analysis(self) -> Dict[str, Any]:
        """
        Performs full performance analysis over the loaded dataset.
        """
        if self.df_data.empty:
            raise ValueError("No data loaded. Call load_dataset first.")
            
        report = {
            "battery_id": self.battery_id,
            "total_records": len(self.df_data),
            "averages": self.analyzer.calculate_averages(self.df_data),
            "efficiency_percentage": self.analyzer.calculate_efficiency(self.df_data),
            "health_summary": self.analyzer.get_health_summary(self.df_data),
            "thermal_distribution": self.analyzer.get_thermal_distribution(self.df_data),
        }
        
        # Calculate C-rates
        c_rates = self.analyzer.calculate_c_rates(self.df_data, self.battery.capacity_ah)
        report["max_charge_c_rate"] = float(c_rates.max())
        report["max_discharge_c_rate"] = float(c_rates.min())
        
        # Alerts
        alerts_df = self.alert_system.check_dataframe(self.df_data)
        report["total_alerts_triggered"] = len(alerts_df)
        report["alerts_dataframe"] = alerts_df
        
        return report

    def generate_pdf_report(self, report: Dict[str, Any], filepath: str) -> None:
        """
        Generates PDF report.
        """
        ReportGenerator.generate_pdf(self.df_data, report, filepath)

    def generate_excel_report(self, report: Dict[str, Any], filepath: str) -> None:
        """
        Generates styled Excel workbook report.
        """
        ReportGenerator.generate_excel(self.df_data, report, filepath)
