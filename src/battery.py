from typing import Dict, Any

class Battery:
    """
    Represents the physical state of an EV Battery Pack.
    """
    def __init__(
        self,
        battery_id: str,
        nominal_voltage: float = 350.0,
        capacity_ah: float = 170.0
    ):
        self.battery_id = battery_id
        self.nominal_voltage = nominal_voltage
        self.capacity_ah = capacity_ah
        
        # Static configuration
        self.pack_capacity_kwh = (nominal_voltage * capacity_ah) / 1000.0
        
        # Dynamic telemetry parameters
        self.voltage = nominal_voltage
        self.current = 0.0
        self.temperature = 25.0
        self.soc = 100.0
        self.soh = 100.0
        
        # Upgraded advanced parameters
        self.charge_cycles = 0.0
        self.cumulative_ah_throughput = 0.0
        self.last_current = 0.0
        self.last_timestamp = None

    def update_state(
        self,
        voltage: float,
        current: float,
        temperature: float,
        soc: float,
        soh: float,
        charge_cycles: float = 0.0,
        dt_seconds: float = 30.0
    ) -> None:
        """
        Updates the telemetry state and tracks charge cycles and throughput.
        """
        self.voltage = float(voltage)
        self.current = float(current)
        self.temperature = float(temperature)
        self.soc = float(soc)
        self.soh = float(soh)
        
        # Calculate dynamic throughput and cycles if they aren't explicitly passed
        if charge_cycles > 0.0:
            self.charge_cycles = float(charge_cycles)
        else:
            # 1 Cycle = 2 * capacity_ah (one full charge + one full discharge)
            ah_delta = abs(self.current) * (dt_seconds / 3600.0)
            self.cumulative_ah_throughput += ah_delta
            self.charge_cycles = self.cumulative_ah_throughput / (2.0 * self.capacity_ah)

    def get_status(self) -> str:
        """
        Returns status (Charging, Discharging, Idle).
        """
        if self.current > 0.1:
            return "Charging"
        elif self.current < -0.1:
            return "Discharging"
        else:
            return "Idle"

    def get_power_kw(self) -> float:
        """
        Calculates active power in kW. (Positive = Charging, Negative = Discharging)
        """
        return (self.voltage * self.current) / 1000.0

    def get_virtual_speed_kmh(self) -> float:
        """
        Simulates vehicle speed based on battery current for range consumption models.
        """
        status = self.get_status()
        if status == "Discharging":
            # Higher discharge current = higher vehicle speed
            return min(160.0, 15.0 + 0.45 * abs(self.current))
        elif status == "Charging":
            return 0.0
        elif self.current > 0.1: # Regenerative braking
            # Regen is slower speeds or braking event
            return max(5.0, 40.0 - 0.5 * abs(self.current))
        else:
            return 0.0

    def get_energy_consumption_kwh_km(self) -> float:
        """
        Dynamically calculates energy consumption rate (kWh/km) based on live power and speed.
        """
        speed = self.get_virtual_speed_kmh()
        power = self.get_power_kw()
        
        # Standard nominal EV consumption is 0.16 kWh / km (Tesla Model 3 style)
        baseline_consumption = 0.16
        
        if speed < 5.0:
            return baseline_consumption
            
        if self.get_status() == "Discharging":
            # Power is negative during discharge. Take absolute power
            consumption = abs(power) / speed
            return max(0.08, min(0.60, consumption))  # Clamp to realistic bounds
        elif self.get_status() == "Charging":
            return baseline_consumption
        else: # Regenerative braking (returns negative consumption, extending range)
            regen_gain = power / speed  # Negative value
            return max(-0.15, min(0.0, regen_gain))

    def get_remaining_range_km(self) -> float:
        """
        Calculates remaining range in km based on SOC and current energy consumption.
        """
        # Remaining energy in kWh
        remaining_energy_kwh = (self.soc / 100.0) * self.pack_capacity_kwh * (self.soh / 100.0)
        consumption = self.get_energy_consumption_kwh_km()
        
        if consumption <= 0:
            # During regen (negative consumption), use baseline consumption to avoid division by zero
            consumption = 0.16
            
        return max(0.0, remaining_energy_kwh / consumption)

    def to_dict(self) -> Dict[str, Any]:
        """
        Converts the dynamic state to a dictionary.
        """
        return {
            "battery_id": self.battery_id,
            "nominal_voltage": self.nominal_voltage,
            "capacity_ah": self.capacity_ah,
            "pack_capacity_kwh": self.pack_capacity_kwh,
            "voltage": self.voltage,
            "current": self.current,
            "temperature": self.temperature,
            "soc": self.soc,
            "soh": self.soh,
            "charge_cycles": self.charge_cycles,
            "power_kw": self.get_power_kw(),
            "status": self.get_status(),
            "speed_kmh": self.get_virtual_speed_kmh(),
            "consumption_kwh_km": self.get_energy_consumption_kwh_km(),
            "range_km": self.get_remaining_range_km()
        }
