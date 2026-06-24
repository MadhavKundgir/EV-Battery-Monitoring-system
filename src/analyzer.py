import pandas as pd
import numpy as np
from typing import Dict, Any, Optional
from src.logger import setup_logger

class DataAnalyzer:
    """
    Analyzes historical EV Battery telemetry data using Pandas and NumPy.
    """
    def __init__(self):
        self.logger = setup_logger("DataAnalyzer")

    def calculate_averages(self, df: pd.DataFrame) -> Dict[str, float]:
        """
        Calculates the average values of key metrics in the dataset.
        """
        if df.empty:
            return {"avg_voltage": 0.0, "avg_current": 0.0, "avg_temperature": 0.0}
            
        return {
            "avg_voltage": float(df["voltage"].mean()),
            "avg_current": float(df["current"].mean()),
            "avg_temperature": float(df["temperature"].mean()),
            "max_voltage": float(df["voltage"].max()),
            "min_voltage": float(df["voltage"].min()),
            "max_current": float(df["current"].max()),
            "min_current": float(df["current"].min()),
            "max_temperature": float(df["temperature"].max()),
            "min_temperature": float(df["temperature"].min())
        }

    def calculate_c_rates(self, df: pd.DataFrame, capacity_ah: float) -> pd.Series:
        """
        Computes the C-rate for each data point: C-rate = Current (A) / Capacity (Ah).
        """
        if capacity_ah <= 0:
            self.logger.error("Capacity must be positive to calculate C-rate.")
            raise ValueError("capacity_ah must be greater than 0.")
        return df["current"] / capacity_ah

    def calculate_efficiency(self, df: pd.DataFrame) -> Optional[float]:
        """
        Calculates the energy efficiency (%) of the battery pack over the logged cycles.
        Energy (Wh) = Sum(Voltage(V) * Current(A) * dt(hours))
        Returns energy output (discharge) divided by energy input (charge).
        """
        if df.empty or len(df) < 2:
            return None

        # Convert timestamps to datetime to compute time difference dt (in hours)
        times = pd.to_datetime(df["timestamp"])
        dts = times.diff().dt.total_seconds() / 3600.0  # diff in hours
        dts = dts.fillna(0.0)

        # Power in Watts (Voltage * Current)
        power_w = df["voltage"] * df["current"]
        
        # Energy in Watt-hours (Power * dt)
        energy_wh = power_w * dts

        # Separate energy input (charging, current > 0) and output (discharging, current < 0)
        energy_in = energy_wh[energy_wh > 0].sum()
        energy_out = -energy_wh[energy_wh < 0].sum()

        if energy_in <= 0:
            self.logger.warning("No charging energy recorded; cannot calculate efficiency.")
            return None

        efficiency = (energy_out / energy_in) * 100.0
        # Efficiency should logically be <= 100%. In noise-filled real-world data it might skew slightly,
        # but we'll cap it or just return the raw calculation.
        return min(float(efficiency), 100.0)

    def get_health_summary(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Analyzes State of Health (SOH) degradation trends and estimates remainder useful life.
        """
        if df.empty:
            return {"initial_soh": 100.0, "final_soh": 100.0, "soh_degradation": 0.0, "projected_remaining_hours": 0.0}

        initial_soh = float(df["soh"].iloc[0])
        final_soh = float(df["soh"].iloc[-1])
        soh_degradation = initial_soh - final_soh

        # Calculate time span
        times = pd.to_datetime(df["timestamp"])
        time_span_hours = (times.max() - times.min()).total_seconds() / 3600.0

        if time_span_hours > 0 and soh_degradation > 0:
            deg_rate_per_hour = soh_degradation / time_span_hours
            # Hours remaining until SOH hits 80% (End-Of-Life for EV batteries)
            hours_to_eol = (final_soh - 80.0) / deg_rate_per_hour if final_soh > 80.0 else 0.0
        else:
            deg_rate_per_hour = 0.0
            hours_to_eol = float('inf')

        return {
            "initial_soh": initial_soh,
            "final_soh": final_soh,
            "soh_degradation": soh_degradation,
            "degradation_rate_per_hour": deg_rate_per_hour,
            "projected_hours_to_eol": hours_to_eol
        }

    def get_thermal_distribution(self, df: pd.DataFrame) -> Dict[str, float]:
        """
        Calculates the percentage of time the battery spent in different temperature zones.
        - Cool: < 15°C
        - Optimal: 15°C - 35°C
        - Warm: 35°C - 45°C
        - Hot: > 45°C
        """
        if df.empty:
            return {"Cool": 0.0, "Optimal": 0.0, "Warm": 0.0, "Hot": 0.0}

        total_points = len(df)
        cool_count = int((df["temperature"] < 15.0).sum())
        opt_count = int(((df["temperature"] >= 15.0) & (df["temperature"] <= 35.0)).sum())
        warm_count = int(((df["temperature"] > 35.0) & (df["temperature"] <= 45.0)).sum())
        hot_count = int((df["temperature"] > 45.0).sum())

        return {
            "Cool": (cool_count / total_points) * 100.0,
            "Optimal": (opt_count / total_points) * 100.0,
            "Warm": (warm_count / total_points) * 100.0,
            "Hot": (hot_count / total_points) * 100.0
        }
