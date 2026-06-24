import struct
from typing import Dict, Any, Tuple

class CANBusSimulator:
    """
    Simulates Controller Area Network (CAN) Bus encoding and decoding 
    for an EV Battery Management System (BMS).
    """

    @staticmethod
    def encode_frame(can_id: int, values: Dict[str, Any]) -> str:
        """
        Encodes telemetry variables into a 64-bit hexadecimal CAN frame (8 bytes).
        Returns a formatted hex string: "ID: 0x100 | DLC: 8 | Data: AA BB CC DD EE FF GG HH"
        """
        data_bytes = bytearray(8)
        
        if can_id == 0x100:
            # Core Pack Telemetry: Voltage (2B unsigned, scale 10), Current (2B signed, scale 10), Power (4B signed, scale 1)
            voltage = int(round(values.get("voltage", 350.0) * 10.0))
            current = int(round(values.get("current", 0.0) * 10.0))
            power = int(round(values.get("power_kw", 0.0) * 1000.0)) # Power in Watts
            
            # Pack values
            struct.pack_into(">H", data_bytes, 0, min(65535, max(0, voltage)))
            struct.pack_into(">h", data_bytes, 2, min(32767, max(-32768, current)))
            struct.pack_into(">i", data_bytes, 4, min(2147483647, max(-2147483648, power)))
            
        elif can_id == 0x101:
            # Environmental Telemetry: Temperature (2B signed, scale 10), SOC (2B unsigned, scale 100), Speed (2B unsigned, scale 10)
            temp = int(round(values.get("temperature", 25.0) * 10.0))
            soc = int(round(values.get("soc", 100.0) * 100.0))
            speed = int(round(values.get("speed_kmh", 0.0) * 10.0))
            
            struct.pack_into(">h", data_bytes, 0, min(32767, max(-32768, temp)))
            struct.pack_into(">H", data_bytes, 2, min(65535, max(0, soc)))
            struct.pack_into(">H", data_bytes, 4, min(65535, max(0, speed)))
            # Remaining 2 bytes remain 0x00
            
        elif can_id == 0x102:
            # Health Telemetry: SOH (2B unsigned, scale 100), Cycles (4B unsigned, scale 1000), Range (2B unsigned, scale 10)
            soh = int(round(values.get("soh", 100.0) * 100.0))
            cycles = int(round(values.get("charge_cycles", 0.0) * 1000.0))
            range_km = int(round(values.get("range_km", 300.0) * 10.0))
            
            struct.pack_into(">H", data_bytes, 0, min(65535, max(0, soh)))
            struct.pack_into(">I", data_bytes, 2, min(4294967295, max(0, cycles)))
            struct.pack_into(">H", data_bytes, 6, min(65535, max(0, range_km)))
            
        else:
            raise ValueError(f"Unknown CAN ID: {hex(can_id)}")
            
        hex_data = " ".join(f"{b:02X}" for b in data_bytes)
        return f"ID: {hex(can_id)} | DLC: 8 | Data: {hex_data}"

    @staticmethod
    def decode_frame(can_id: int, hex_data: str) -> Dict[str, Any]:
        """
        Decodes a hex data string (e.g. "AA BB CC DD EE FF GG HH") back to physical float values.
        """
        # Convert hex string to bytes
        clean_hex = hex_data.replace(" ", "")
        data_bytes = bytes.fromhex(clean_hex)
        
        decoded = {}
        
        if can_id == 0x100:
            voltage_raw, current_raw, power_raw = struct.unpack(">Hhi", data_bytes)
            decoded["voltage"] = voltage_raw / 10.0
            decoded["current"] = current_raw / 10.0
            decoded["power_kw"] = power_raw / 1000.0
            
        elif can_id == 0x101:
            temp_raw, soc_raw, speed_raw, _ = struct.unpack(">hHHH", data_bytes)
            decoded["temperature"] = temp_raw / 10.0
            decoded["soc"] = soc_raw / 100.0
            decoded["speed_kmh"] = speed_raw / 10.0
            
        elif can_id == 0x102:
            soh_raw, cycles_raw, range_raw = struct.unpack(">HIH", data_bytes)
            decoded["soh"] = soh_raw / 100.0
            decoded["charge_cycles"] = cycles_raw / 1000.0
            decoded["range_km"] = range_raw / 10.0
            
        else:
            raise ValueError(f"Unknown CAN ID: {hex(can_id)}")
            
        return decoded
