import os
import datetime
import random
import numpy as np
import pandas as pd

def generate_sample_dataset(filepath: str, num_points: int = 2880):
    """
    Generates a highly realistic EV battery telemetry dataset with advanced variables.
    num_points = 2880 points with a 30-second interval equals 24 hours of data.
    """
    # Parameters
    capacity_ah = 170.0  # 60 kWh pack at 350V nominal
    r_internal = 0.045   # 45 mOhms internal resistance
    t_ambient = 25.0     # Ambient temperature in °C
    
    # Starting state
    soc = 98.0
    soh = 100.0
    temp = 24.5
    cumulative_ah = 0.0
    
    # Timestamps starting at 2026-06-20 00:00:00
    start_time = datetime.datetime(2026, 6, 20, 0, 0, 0)
    data = []
    
    for i in range(num_points):
        ts = start_time + datetime.timedelta(seconds=i * 30)
        ts_str = ts.strftime("%Y-%m-%d %H:%M:%S")
        
        # Determine the phase and set current (I)
        current = 0.0
        
        if 0 <= i < 960:
            # Phase 1: Driving (00:00 to 08:00)
            current = -18.0
            
            # Inject random driving events
            rand_val = random.random()
            if rand_val < 0.08:
                # Heavy acceleration
                current = random.uniform(-180.0, -260.0)
            elif rand_val < 0.03:
                # Severe acceleration (trip over-current alert of -300A occasionally)
                current = random.uniform(-280.0, -315.0)
            elif rand_val < 0.22:
                # Regenerative braking
                current = random.uniform(15.0, 50.0)
            else:
                # Normal cruising fluctuations
                current += random.uniform(-8.0, 8.0)
                
        elif 960 <= i < 2040:
            # Phase 2: Idle at work (08:00 to 17:00)
            current = 0.0
            
        elif 2040 <= i < 2400:
            # Phase 3: Charging (17:00 to 20:00)
            if soc < 80.0:
                # CC Phase (Fast charging)
                current = 110.0
                current += random.uniform(-1.0, 1.0)
            else:
                # CV Phase (Current decays exponentially)
                fraction_above_80 = (soc - 80.0) / 20.0
                current = 5.0 + 105.0 * np.exp(-4.5 * fraction_above_80)
        else:
            # Phase 4: Idle at home (20:00 to 24:00)
            current = 0.0

        # Update SOC based on current: dt = 30s
        dt_hours = 30.0 / 3600.0
        soc_delta = (current * dt_hours) / capacity_ah * 100.0
        soc += soc_delta
        soc = max(0.0, min(100.0, soc))
        
        # Update Cumulative Ah throughput and Cycles
        # 1 cycle = 2 * capacity_ah throughput (full discharge + full charge)
        ah_delta = abs(current) * dt_hours
        cumulative_ah += ah_delta
        charge_cycles = cumulative_ah / (2.0 * capacity_ah)
        
        # Open Circuit Voltage (OCV) as a function of SOC
        v_oc = 315.0 + 1.0 * soc
        
        # Terminal Voltage: V = V_oc + I * R_internal + noise
        voltage = v_oc + (current * r_internal) + random.uniform(-0.5, 0.5)
        voltage = max(280.0, min(430.0, voltage))
        
        # Update Temperature (T) with I^2 * R heating and convection cooling
        heat_gen = (current ** 2) * r_internal
        alpha = 0.000085
        beta = 0.003
        
        # Inject occasional cooling system faults or high current thermal spikes
        if 0 <= i < 960 and i % 300 in range(250, 260):
            # Simulate high-load spikes (e.g. driving up a hill)
            alpha = 0.00014
            
        temp_delta = (alpha * heat_gen) - (beta * (temp - t_ambient))
        temp += temp_delta + random.uniform(-0.05, 0.05)
        temp = max(10.0, temp)
        
        # State of Health (SOH) Degradation Model:
        # Dependent on cycling (charge_cycles) and thermal stress (temp > 40°C)
        thermal_stress = max(0.0, temp - 38.0) * (abs(current) * dt_hours) * 0.00012
        cycling_wear = charge_cycles * 0.022
        
        # SOH drops slowly
        soh = 100.0 - cycling_wear - thermal_stress
        soh = max(10.0, min(100.0, soh))
        
        data.append({
            "timestamp": ts_str,
            "voltage": round(voltage, 2),
            "current": round(current, 2),
            "temperature": round(temp, 2),
            "soc": round(soc, 2),
            "soh": round(soh, 4),
            "charge_cycles": round(charge_cycles, 4)
        })
        
    df = pd.DataFrame(data)
    
    # Ensure directory exists
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    df.to_csv(filepath, index=False)
    print(f"Generated advanced sample dataset with {len(df)} rows at: {filepath}")

if __name__ == "__main__":
    filepath = os.path.join("data", "sample_battery_data.csv")
    generate_sample_dataset(filepath)
