# 🔋 EV Battery Monitoring & Protection System

A professional, real-world Electric Vehicle (EV) Battery Monitoring and Safety System written in Python. It simulates telemetry data (CAN bus messages), checks critical operating envelopes (Voltage, Current, Temperature, SOC), triggers active protection alerts, and displays battery state via a premium, dark-themed Streamlit dashboard.

---

## 🛠️ System Architecture & Code Structure

The project is structured according to clean code and Object-Oriented Programming (OOP) guidelines:

```
EV Battery Monitoring System/
├── data/
│   └── sample_battery_data.csv        # Simulated 24-hour EV telemetry log
├── src/
│   ├── __init__.py
│   ├── battery.py                     # Battery class modeling current physical state
│   ├── alerts.py                      # AlertSystem verifying cell voltage/temp ranges
│   ├── analyzer.py                    # DataAnalyzer computing average metrics, C-rate, and efficiency
│   ├── monitor.py                     # BatteryMonitor orchestrating load/save data flows
│   ├── logger.py                      # setup_logger configurations
│   └── generate_data.py               # Generates realistic charging/driving cycles
├── dashboard/
│   └── app.py                         # Streamlit dashboard script
├── test_system.py                     # Automated unit testing suite
├── requirements.txt                   # Dependency file
└── README.md                          # Operations and Setup documentation
```

### Core OOP Modules Description

1. **`Battery` (src/battery.py)**:
   - Models the physical telemetry parameters of an EV battery pack (Nominal Voltage, Capacity in Ah, Live Voltage, Live Current, Cell Temperature, State of Charge, State of Health).
   - Computes active charging/discharging power (kW) and battery status (Charging, Discharging, Idle).
2. **`AlertSystem` (src/alerts.py)**:
   - Evaluates sensor thresholds (Voltage boundaries, maximum current charge/discharge envelopes, low battery warnings, high-temperature protections) and dispatches severity levels (`Warning` & `Critical`).
   - Supports checks on both individual live telemetry data structures and historical datasets.
3. **`DataAnalyzer` (src/analyzer.py)**:
   - Uses Pandas and NumPy to execute historical evaluations.
   - Calculates **Coulombic Energy Efficiency** (Energy Discharged vs Energy Charged in Wh), **C-rate profiles**, **Thermal Distribution bands** (percentages of time spent under Cool, Optimal, Warm, or Hot conditions), and **State of Health (SOH) degradation cycles** with End-of-Life (EOL) useful life projections.
4. **`BatteryMonitor` (src/monitor.py)**:
   - Coordinates file input/output, real-time message streams, saving telemetry reports, and connects the UI with backend processing modules.

---

## ⚙️ Installation & Environment Setup

### 1. Install Dependencies
Run the following pip command to download all required packages:
```bash
pip install -r requirements.txt
```

### 2. Generate Sample Battery Dataset
To populate the system with a realistic 24-hour log (simulating driving drain, thermal accumulation, resting cooldowns, and Constant Current/Constant Voltage charging phases), execute:
```bash
python src/generate_data.py
```
This generates the CSV file at `data/sample_battery_data.csv`.

---

## 🧪 Automated Testing

Verify the mathematical equations, alert conditions, and class interactions using the automated unittest suite:
```bash
python test_system.py
```
The test suite ensures:
- Correct state updates and power calculations in the `Battery` class.
- Reliable trigger mechanisms of the `AlertSystem`.
- Accurate computation of statistical metrics, averages, and thermal bands in the `DataAnalyzer`.
- Correct routing and load/save functions in the `BatteryMonitor`.

---

## 🖥️ Streamlit Interactive Dashboard

To start the local web application:
```bash
streamlit run dashboard/app.py
```

### Key Features of the Dashboard:
- **Dual Dashboard Modes**:
  - **Real-Time Simulation**: Runs the synthetic CAN bus database row-by-row with playback controls (Play, Pause, Reset, speed sliders). Displays indicators, safety threshold alarms, active alerts, and dynamically updating charts.
  - **Historical Diagnostics**: Runs full battery diagnostic scans over the entire dataset. Displays overall Coulombic efficiency, SOH degradation metrics, estimated remaining useful life hours, thermal zone percentages, and scatter correlations.
- **Custom Configurable Thresholds**: Modify maximum temperatures, low SOC levels, and pack voltage limits dynamically on the fly via the dashboard sidebar.
- **Interactive Visualizations**: Includes Plotly charts displaying Voltage, Current, Temperature, SOC, SOH, correlation distributions, and thermal exposure counts.
- **Alert Export Logs**: Download filtered alert violations as Excel-compatible CSV documents.
