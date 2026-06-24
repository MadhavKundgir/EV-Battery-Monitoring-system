import os
import sys
import time
import datetime
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Append parent directory to sys.path to allow importing from src
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.monitor import BatteryMonitor
from src.alerts import AlertSystem
from src.analyzer import DataAnalyzer
from src.battery import Battery
from src.can_bus import CANBusSimulator
from src.notifier import EmailNotifier

# Set Streamlit Page Config
st.set_page_config(
    page_title="Industrial EV Battery Management Dashboard",
    page_icon="🔋",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Stylesheet for Premium Dark Aesthetic and CAN bus Terminal
st.markdown("""
<style>
    /* Main body background styling */
    .stApp {
        background-color: #080a0f;
    }
    
    /* Premium Glassmorphism Card styling */
    .metric-card {
        background: linear-gradient(135deg, rgba(23, 28, 41, 0.9) 0%, rgba(13, 17, 26, 0.9) 100%);
        border: 1px solid rgba(0, 114, 255, 0.15);
        border-radius: 14px;
        padding: 22px;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
        backdrop-filter: blur(12px);
        transition: all 0.3s ease;
    }
    .metric-card:hover {
        transform: translateY(-3px);
        border-color: rgba(0, 114, 255, 0.4);
        box-shadow: 0 15px 35px rgba(0, 114, 255, 0.15);
    }
    
    /* Text styling */
    .metric-title {
        font-size: 0.85rem;
        color: #8c97ad;
        text-transform: uppercase;
        letter-spacing: 1.2px;
        font-weight: 600;
        margin-bottom: 8px;
    }
    .metric-value {
        font-size: 1.9rem;
        font-weight: 700;
        color: #ffffff;
        font-family: 'Courier New', Courier, monospace;
    }
    .metric-delta {
        font-size: 0.85rem;
        font-weight: 500;
        margin-top: 5px;
    }
    .delta-positive { color: #00e676; }
    .delta-negative { color: #ff3d00; }
    .delta-neutral { color: #ff9100; }
    
    /* Alert system box stylings */
    .alert-box {
        padding: 12px 16px;
        border-radius: 8px;
        margin-bottom: 8px;
        border-left: 5px solid;
        font-size: 0.9rem;
    }
    .alert-critical {
        background-color: rgba(255, 61, 0, 0.15);
        border-left-color: #ff3d00;
        color: #ff8a80;
    }
    .alert-warning {
        background-color: rgba(255, 145, 0, 0.15);
        border-left-color: #ff9100;
        color: #ffd180;
    }
    .alert-normal {
        background-color: rgba(0, 230, 118, 0.1);
        border-left-color: #00e676;
        color: #b9f6ca;
    }

    /* Live scrolling CAN bus terminal styling */
    .can-terminal {
        background-color: #030508;
        border: 1px solid #1a2333;
        border-radius: 8px;
        padding: 15px;
        font-family: 'Courier New', Courier, monospace;
        font-size: 0.85rem;
        color: #00e676;
        height: 250px;
        overflow-y: scroll;
        box-shadow: inset 0 0 10px rgba(0,0,0,0.8);
    }
    .can-line {
        margin-bottom: 4px;
        border-bottom: 1px solid rgba(0,230,118,0.05);
        padding-bottom: 2px;
    }
</style>
""", unsafe_allow_html=True)

# Helper function to render styled KPI cards
def kpi_card(title, value, delta_text, delta_type="neutral"):
    delta_class = "delta-neutral"
    if delta_type == "positive":
        delta_class = "delta-positive"
    elif delta_type == "negative":
        delta_class = "delta-negative"
        
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-title">{title}</div>
        <div class="metric-value">{value}</div>
        <div class="metric-delta {delta_class}">{delta_text}</div>
    </div>
    """, unsafe_allow_html=True)

# Initialize Streamlit session variables
if "sim_index" not in st.session_state:
    st.session_state.sim_index = 0
if "is_running" not in st.session_state:
    st.session_state.is_running = False
if "alerts_log" not in st.session_state:
    st.session_state.alerts_log = []
if "realtime_data" not in st.session_state:
    st.session_state.realtime_data = []
if "can_terminal_history" not in st.session_state:
    st.session_state.can_terminal_history = []
if "chart_render_count" not in st.session_state:
    st.session_state.chart_render_count = 0

# Sidebar configurations
st.sidebar.markdown("<h2 style='text-align: center; color: #0072ff;'>🔋 Control Center</h2>", unsafe_allow_html=True)
st.sidebar.markdown("---")

dashboard_mode = st.sidebar.radio(
    "Select Mode",
    ["Real-Time simulation", "Historical Diagnostics"],
    help="Real-Time streams telemetries. Historical calculates overall reports."
)

st.sidebar.markdown("### Safety Threshold Configuration")
config_max_temp = st.sidebar.slider("Max Temp Threshold (°C)", 35.0, 55.0, 45.0, 0.5)
config_min_soc = st.sidebar.slider("Min SOC Threshold (%)", 5.0, 30.0, 20.0, 1.0)
config_min_volts = st.sidebar.number_input("Min Pack Voltage (V)", 250.0, 320.0, 300.0, 5.0)
config_max_volts = st.sidebar.number_input("Max Pack Voltage (V)", 400.0, 450.0, 420.0, 5.0)

# SMTP Alert Settings
with st.sidebar.expander("📬 Automated Email Settings"):
    enable_email = st.checkbox("Enable Automated Alert Mails")
    smtp_srv = st.text_input("SMTP Server", "smtp.gmail.com")
    smtp_port = st.number_input("SMTP Port", 25, 65535, 587)
    sender = st.text_input("Sender Mail", "")
    pwd = st.text_input("Sender Pass (App Password)", "", type="password")
    recipient = st.text_input("Recipient Mail", "")

# Instantiate Notifier
if enable_email and all([smtp_srv, sender, pwd, recipient]):
    notifier = EmailNotifier(
        smtp_server=smtp_srv,
        smtp_port=int(smtp_port),
        sender_email=sender,
        sender_password=pwd,
        recipient_email=recipient
    )
else:
    # Falls back to saving HTML files locally
    notifier = EmailNotifier()

# Instantiate backend monitor
data_path = os.path.join("data", "sample_battery_data.csv")
monitor = BatteryMonitor(battery_id="EV_PACK_MODEL_3")
monitor.alert_system = AlertSystem(
    max_temp=config_max_temp,
    min_soc=config_min_soc,
    min_voltage=config_min_volts,
    max_voltage=config_max_volts
)
monitor.set_smtp_notifier(notifier)

# Load base data
try:
    df_full = monitor.load_dataset(data_path)
except Exception as e:
    st.error(f"Failed to load dataset: {e}")
    st.stop()

# Header layout
st.markdown("<h1 style='text-align: center; color: #0072ff;'>🔋 Advanced EV Battery Management & Protection System</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align: center; color: #8c97ad; font-size: 1.1rem;'>Machine Learning Health Predictions • Dynamic Range Algorithms • CAN Bus Translators • PDF/Excel Report Exporters</p>", unsafe_allow_html=True)

# ----------------- MODE 1: REAL-TIME SIMULATION -----------------
if dashboard_mode == "Real-Time simulation":
    st.sidebar.markdown("### Playback speed")
    sim_delay = st.sidebar.slider("Sensor Updates Interval (s)", 0.5, 3.0, 2.0, 0.1, help="Simulation time step interval")
    
    col_play, col_pause, col_reset = st.sidebar.columns(3)
    if col_play.button("▶ Play"):
        st.session_state.is_running = True
    if col_pause.button("⏸ Pause"):
        st.session_state.is_running = False
    if col_reset.button("🔄 Reset"):
        st.session_state.is_running = False
        st.session_state.sim_index = 0
        st.session_state.realtime_data = []
        st.session_state.alerts_log = []
        st.session_state.can_terminal_history = []
        # Clear log folders
        session_telemetry = os.path.join("data", "session_logs", "telemetry_log.csv")
        session_faults = os.path.join("data", "session_logs", "fault_log.csv")
        if os.path.exists(session_telemetry):
            try: os.remove(session_telemetry)
            except: pass
        if os.path.exists(session_faults):
            try: os.remove(session_faults)
            except: pass
        st.rerun()

    # Sidebar Progress Info
    total_steps = len(df_full)
    progress_val = st.session_state.sim_index / total_steps
    st.sidebar.progress(progress_val)
    st.sidebar.caption(f"Index: {st.session_state.sim_index} / {total_steps} | Time: {df_full.iloc[st.session_state.sim_index]['timestamp'] if st.session_state.sim_index < total_steps else 'Completed'}")

    # Tabs
    tab_dash, tab_can_bus, tab_history_alerts = st.tabs(["📊 Live Telemetry Dashboard", "📡 CAN Bus Hex Analyzer", "⚠️ Protection Alert Log"])

    # Load initial record
    if not st.session_state.realtime_data and st.session_state.sim_index == 0:
        row0 = df_full.iloc[0].to_dict()
        alerts, predicted_soh = monitor.process_realtime_point(row0)
        row0["predicted_soh"] = predicted_soh
        row0["true_soh"] = row0.get("soh", 100.0)
        row0["range_km"] = monitor.battery.get_remaining_range_km()
        row0["power_kw"] = monitor.battery.get_power_kw()
        row0["charge_cycles"] = row0.get("charge_cycles", 0.0)
        st.session_state.realtime_data.append(row0)
        
        # CAN message generation
        c_100 = CANBusSimulator.encode_frame(0x100, monitor.battery.to_dict())
        st.session_state.can_terminal_history.append(c_100)
        st.session_state.sim_index = 1

    # Placeholders for dynamic updates in Tab 1
    with tab_dash:
        # Top KPI cards
        kpi_cols = st.columns(4)
        kpi_v = kpi_cols[0].empty()
        kpi_i = kpi_cols[1].empty()
        kpi_t = kpi_cols[2].empty()
        kpi_range = kpi_cols[3].empty()
        
        st.markdown("<br>", unsafe_allow_html=True)
        
        # Gauges
        gauge_cols = st.columns(3)
        gauge_soc_placeholder = gauge_cols[0].empty()
        gauge_soh_placeholder = gauge_cols[1].empty()
        gauge_range_placeholder = gauge_cols[2].empty()
        
        st.markdown("<br>", unsafe_allow_html=True)
        
        # Alerts warning list
        col_l, col_r = st.columns([1, 2])
        with col_l:
            st.markdown("### 🚨 Active Safety Protection Flags")
            alerts_display = st.container(height=320)
        with col_r:
            st.markdown("### 📈 Real-Time Parameter Profiles")
            charts_display = st.empty()

    # Placeholders for Tab 2 (CAN bus hex dump)
    with tab_can_bus:
        st.markdown("### 📡 Scrolling CAN Bus Hex Interface (29-bit / 11-bit identifier packets)")
        st.caption("CAN identifier mapping: 0x100 = Pack Volt/Current, 0x101 = Cell Temperature/SOC, 0x102 = predicted SOH/Cycles")
        can_terminal_placeholder = st.empty()
        
        st.markdown("### 🔌 Decoded CAN Physical Signals")
        can_decoded_placeholder = st.empty()

    # Placeholders for Tab 3 (Violations table)
    with tab_history_alerts:
        st.markdown("### 📝 Session Alert Violation Database")
        alerts_table_placeholder = st.empty()

    # SIMULATION LOOP
    while st.session_state.is_running and st.session_state.sim_index < total_steps:
        raw_point = df_full.iloc[st.session_state.sim_index].to_dict()
        
        # Process telemetry point: Updates battery state & performs SOH regression predictions
        alerts, predicted_soh = monitor.process_realtime_point(raw_point)
        
        # Build telemetry state dictionary
        processed_state = monitor.battery.to_dict()
        processed_state["timestamp"] = raw_point["timestamp"]
        processed_state["true_soh"] = raw_point["soh"]
        processed_state["predicted_soh"] = predicted_soh
        
        # Log to lists
        st.session_state.realtime_data.append(processed_state)
        if alerts:
            st.session_state.alerts_log.extend(alerts)
            
        # Encode CAN Bus frames
        c_100 = CANBusSimulator.encode_frame(0x100, processed_state)
        c_101 = CANBusSimulator.encode_frame(0x101, processed_state)
        c_102 = CANBusSimulator.encode_frame(0x102, processed_state)
        st.session_state.can_terminal_history.extend([c_100, c_101, c_102])
        # Keep last 50 CAN messages to prevent overflow
        if len(st.session_state.can_terminal_history) > 50:
            st.session_state.can_terminal_history = st.session_state.can_terminal_history[-50:]
            
        # Draw metric KPI values
        voltage_val = processed_state["voltage"]
        current_val = processed_state["current"]
        temp_val = processed_state["temperature"]
        soc_val = processed_state["soc"]
        soh_val = processed_state["soh"]
        range_val = processed_state["range_km"]
        cycles_val = processed_state["charge_cycles"]
        power_kw = processed_state["power_kw"]
        
        status_text = "Idle"
        status_delta_class = "neutral"
        if current_val > 0.1:
            status_text = f"Charging (+{power_kw:.1f} kW)"
            status_delta_class = "positive"
        elif current_val < -0.1:
            status_text = f"Discharging ({abs(power_kw):.1f} kW)"
            status_delta_class = "negative"
            
        kpi_v.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Voltage (Pack)</div>
            <div class="metric-value">{voltage_val:.1f} V</div>
            <div class="metric-delta {'delta-negative' if voltage_val < config_min_volts or voltage_val > config_max_volts else 'delta-positive'}">
                {'⚠️ Out of Limits' if voltage_val < config_min_volts or voltage_val > config_max_volts else '✓ Normal range'}
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        kpi_i.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Current / Status</div>
            <div class="metric-value">{current_val:.1f} A</div>
            <div class="metric-delta {'delta-positive' if status_delta_class=='positive' else 'delta-negative' if status_delta_class=='negative' else 'delta-neutral'}">
                {status_text}
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Retrieve rate of change dT/dt for temperature card
        dt_dt = 0.0
        b_id = monitor.battery.battery_id
        if b_id in monitor.alert_system.last_state and len(st.session_state.realtime_data) > 1:
            # Simple difference over 30s
            prev_temp = st.session_state.realtime_data[-2]["temperature"]
            dt_dt = (temp_val - prev_temp) / 30.0
            
        kpi_t.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Cell Temp (dT/dt)</div>
            <div class="metric-value">{temp_val:.1f} °C</div>
            <div class="metric-delta {'delta-negative' if temp_val > config_max_temp else 'delta-positive'}">
                {f'dT/dt: +{dt_dt:.3f}°C/s' if dt_dt > 0 else f'dT/dt: {dt_dt:.3f}°C/s'}
            </div>
        </div>
        """, unsafe_allow_html=True)

        kpi_range.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Est. Driving Range</div>
            <div class="metric-value">{range_val:.0f} km</div>
            <div class="metric-delta delta-neutral">
                Cycles: {cycles_val:.3f} | SOH: {soh_val:.2f}%
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Update Plotly Gauges
        # 1. SOC Gauge
        fig_soc = go.Figure(go.Indicator(
            mode = "gauge+number",
            value = soc_val,
            title = {'text': "State of Charge (SOC %)", 'font': {'color': '#ffffff', 'size': 14}},
            gauge = {
                'axis': {'range': [0, 100], 'tickcolor': "#ffffff"},
                'bar': {'color': "#00e676" if soc_val > config_min_soc else "#ff3d00"},
                'bgcolor': "rgba(30,34,43,0.3)",
                'threshold': {'line': {'color': "red", 'width': 3}, 'value': config_min_soc}
            }
        ))
        fig_soc.update_layout(paper_bgcolor='rgba(0,0,0,0)', font={'color': "#ffffff"}, height=200, margin=dict(l=20, r=20, t=30, b=20))
        st.session_state.chart_render_count += 1
        _rc = st.session_state.chart_render_count
        gauge_soc_placeholder.plotly_chart(fig_soc, use_container_width=True, key=f"soc_gauge_{_rc}")
        
        # 2. SOH Health Gauge (zoom on 80%-100% SOH)
        fig_soh = go.Figure(go.Indicator(
            mode = "gauge+number",
            value = soh_val,
            title = {'text': "Predicted Health (SOH %)", 'font': {'color': '#ffffff', 'size': 14}},
            gauge = {
                'axis': {'range': [80, 100], 'tickcolor': "#ffffff"},
                'bar': {'color': "#0072ff"},
                'bgcolor': "rgba(30,34,43,0.3)",
                'threshold': {'line': {'color': "red", 'width': 3}, 'value': 85.0}
            }
        ))
        fig_soh.update_layout(paper_bgcolor='rgba(0,0,0,0)', font={'color': "#ffffff"}, height=200, margin=dict(l=20, r=20, t=30, b=20))
        gauge_soh_placeholder.plotly_chart(fig_soh, use_container_width=True, key=f"soh_gauge_{_rc}")
        
        # 3. Battery Range Gauge (0-400 km)
        fig_range = go.Figure(go.Indicator(
            mode = "gauge+number",
            value = range_val,
            title = {'text': "Estimated Range (km)", 'font': {'color': '#ffffff', 'size': 14}},
            gauge = {
                'axis': {'range': [0, 400], 'tickcolor': "#ffffff"},
                'bar': {'color': "#ff9100"},
                'bgcolor': "rgba(30,34,43,0.3)",
            }
        ))
        fig_range.update_layout(paper_bgcolor='rgba(0,0,0,0)', font={'color': "#ffffff"}, height=200, margin=dict(l=20, r=20, t=30, b=20))
        gauge_range_placeholder.plotly_chart(fig_range, use_container_width=True, key=f"range_gauge_{_rc}")

        # Active Safety Alert Flashes
        alerts_display.empty()
        with alerts_display:
            active_alerts = [a for a in st.session_state.alerts_log if a["timestamp"] == raw_point["timestamp"]]
            
            # Show overall count
            st.markdown(f"**Triggered Envelopes: <font color='#ff3d00'>{len(active_alerts)}</font>**", unsafe_allow_html=True)
            
            if not active_alerts:
                st.markdown("""
                <div class="alert-box alert-normal">
                    <strong>[NORMAL]</strong> Safety envelope is secure. Thermal and electrical parameters within limits.
                </div>
                """, unsafe_allow_html=True)
            else:
                for alt in active_alerts:
                    b_class = "alert-critical" if alt["severity"] == "Critical" else "alert-warning"
                    st.markdown(f"""
                    <div class="alert-box {b_class}">
                        <strong>[{alt['severity'].upper()}]</strong> {alt['message']}
                    </div>
                    """, unsafe_allow_html=True)
                    
        # Update Live Telemetry Charts
        df_rt = pd.DataFrame(st.session_state.realtime_data)
        df_rt["dt"] = pd.to_datetime(df_rt["timestamp"])
        
        fig_charts = make_subplots(
            rows=2, cols=2,
            subplot_titles=("Pack Voltage (V)", "Pack Current (A)", "Cell Temperature (°C)", "SOH ML Model Predictions (%)")
        )
        
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["voltage"], name="Voltage", line=dict(color="#00e676", width=2)), row=1, col=1)
        fig_charts.add_hline(y=config_min_volts, line_dash="dash", line_color="red", row=1, col=1)
        fig_charts.add_hline(y=config_max_volts, line_dash="dash", line_color="red", row=1, col=1)
        
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["current"], name="Current", line=dict(color="#0072ff", width=2)), row=1, col=2)
        
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["temperature"], name="Temp", line=dict(color="#ff9100", width=2)), row=2, col=1)
        fig_charts.add_hline(y=config_max_temp, line_dash="dash", line_color="red", row=2, col=1)
        
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["predicted_soh"], name="Pred SOH", line=dict(color="#ffffff", width=2)), row=2, col=2)
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["true_soh"], name="True SOH", line=dict(color="rgba(255,255,255,0.35)", width=1.5, dash="dot")), row=2, col=2)
        
        fig_charts.update_layout(
            height=450, showlegend=False,
            paper_bgcolor='rgba(30,34,43,0.3)', plot_bgcolor='rgba(10,13,20,0.5)',
            font={'color': "#ffffff"}, margin=dict(l=35, r=20, t=30, b=30)
        )
        fig_charts.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
        fig_charts.update_yaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
        charts_display.plotly_chart(fig_charts, use_container_width=True, key=f"multi_charts_{_rc}")

        # Update CAN Bus Tab
        # Scroll terminal in place
        can_lines_html = "".join([f'<div class="can-line">{line}</div>' for line in reversed(st.session_state.can_terminal_history)])
        can_terminal_placeholder.markdown(f'<div class="can-terminal">{can_lines_html}</div>', unsafe_allow_html=True)
        
        # Display Decoded CAN Data Grid
        decoded_grid = pd.DataFrame([
            {"Parameter": "Nominal Voltage ID 0x100", "Physical Value": f"{voltage_val:.2f} V", "Hex Equivalent": f"{int(voltage_val*10):04X}"},
            {"Parameter": "Nominal Current ID 0x100", "Physical Value": f"{current_val:.2f} A", "Hex Equivalent": f"{int(current_val*10) & 0xffff:04X}"},
            {"Parameter": "Cell Temperature ID 0x101", "Physical Value": f"{temp_val:.1f} °C", "Hex Equivalent": f"{int(temp_val*10) & 0xffff:04X}"},
            {"Parameter": "State of Charge ID 0x101", "Physical Value": f"{soc_val:.2f}%", "Hex Equivalent": f"{int(soc_val*100):04X}"},
            {"Parameter": "Predicted SOH ID 0x102", "Physical Value": f"{soh_val:.2f}%", "Hex Equivalent": f"{int(soh_val*100):04X}"},
            {"Parameter": "Charge Cycles ID 0x102", "Physical Value": f"{cycles_val:.4f} Cycles", "Hex Equivalent": f"{int(cycles_val*1000):08X}"}
        ])
        can_decoded_placeholder.dataframe(decoded_grid, use_container_width=True, hide_index=True)

        # Update Tab 3 Violations Log
        if st.session_state.alerts_log:
            df_al = pd.DataFrame(st.session_state.alerts_log)
            alerts_table_placeholder.dataframe(
                df_al[["timestamp", "parameter", "value", "severity", "message"]].sort_values(by="timestamp", ascending=False),
                use_container_width=True, hide_index=True
            )
        else:
            alerts_table_placeholder.info("No alert violation flags triggered yet.")

        # Sleep and increment
        st.session_state.sim_index += 1
        time.sleep(sim_delay)

    # Static View (when paused / completed)
    if not st.session_state.is_running and len(st.session_state.realtime_data) > 0:
        latest = st.session_state.realtime_data[-1]
        
        voltage_val = latest.get("voltage", 0.0)
        current_val = latest.get("current", 0.0)
        temp_val = latest.get("temperature", 25.0)
        soc_val = latest.get("soc", 100.0)
        soh_val = latest.get("soh", 100.0)
        range_val = latest.get("range_km", 0.0)
        cycles_val = latest.get("charge_cycles", 0.0)
        power_kw = latest.get("power_kw", (voltage_val * current_val) / 1000.0)
        
        status_text = "Idle"
        status_delta_class = "neutral"
        if current_val > 0.1:
            status_text = f"Charging (+{power_kw:.1f} kW)"
            status_delta_class = "positive"
        elif current_val < -0.1:
            status_text = f"Discharging ({abs(power_kw):.1f} kW)"
            status_delta_class = "negative"
            
        kpi_v.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Voltage (Pack)</div>
            <div class="metric-value">{voltage_val:.1f} V</div>
            <div class="metric-delta {'delta-negative' if voltage_val < config_min_volts or voltage_val > config_max_volts else 'delta-positive'}">
                {'⚠️ Out of Limits' if voltage_val < config_min_volts or voltage_val > config_max_volts else '✓ Normal range'}
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        kpi_i.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Current / Status</div>
            <div class="metric-value">{current_val:.1f} A</div>
            <div class="metric-delta {'delta-positive' if status_delta_class=='positive' else 'delta-negative' if status_delta_class=='negative' else 'delta-neutral'}">
                {status_text}
            </div>
        </div>
        """, unsafe_allow_html=True)

        kpi_t.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Cell Temp</div>
            <div class="metric-value">{temp_val:.1f} °C</div>
            <div class="metric-delta {'delta-negative' if temp_val > config_max_temp else 'delta-positive'}">
                {'🔥 OVERHEATING' if temp_val > config_max_temp else '✓ Thermal Normal'}
            </div>
        </div>
        """, unsafe_allow_html=True)

        kpi_range.markdown(f"""
        <div class="metric-card">
            <div class="metric-title">Est. Driving Range</div>
            <div class="metric-value">{range_val:.0f} km</div>
            <div class="metric-delta delta-neutral">
                Cycles: {cycles_val:.3f} | SOH: {soh_val:.2f}%
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Plotly Gauges
        fig_soc = go.Figure(go.Indicator(
            mode = "gauge+number",
            value = soc_val,
            title = {'text': "State of Charge (SOC %)", 'font': {'color': '#ffffff', 'size': 14}},
            gauge = {
                'axis': {'range': [0, 100], 'tickcolor': "#ffffff"},
                'bar': {'color': "#00e676" if soc_val > config_min_soc else "#ff3d00"},
                'bgcolor': "rgba(30,34,43,0.3)",
                'threshold': {'line': {'color': "red", 'width': 3}, 'value': config_min_soc}
            }
        ))
        fig_soc.update_layout(paper_bgcolor='rgba(0,0,0,0)', font={'color': "#ffffff"}, height=200, margin=dict(l=20, r=20, t=30, b=20))
        st.session_state.chart_render_count += 1
        _rc = st.session_state.chart_render_count
        gauge_soc_placeholder.plotly_chart(fig_soc, use_container_width=True, key=f"soc_gauge_{_rc}")
        
        fig_soh = go.Figure(go.Indicator(
            mode = "gauge+number",
            value = soh_val,
            title = {'text': "Predicted Health (SOH %)", 'font': {'color': '#ffffff', 'size': 14}},
            gauge = {
                'axis': {'range': [80, 100], 'tickcolor': "#ffffff"},
                'bar': {'color': "#0072ff"},
                'bgcolor': "rgba(30,34,43,0.3)",
                'threshold': {'line': {'color': "red", 'width': 3}, 'value': 85.0}
            }
        ))
        fig_soh.update_layout(paper_bgcolor='rgba(0,0,0,0)', font={'color': "#ffffff"}, height=200, margin=dict(l=20, r=20, t=30, b=20))
        gauge_soh_placeholder.plotly_chart(fig_soh, use_container_width=True, key=f"soh_gauge_{_rc}")
        
        fig_range = go.Figure(go.Indicator(
            mode = "gauge+number",
            value = range_val,
            title = {'text': "Estimated Range (km)", 'font': {'color': '#ffffff', 'size': 14}},
            gauge = {
                'axis': {'range': [0, 400], 'tickcolor': "#ffffff"},
                'bar': {'color': "#ff9100"},
                'bgcolor': "rgba(30,34,43,0.3)",
            }
        ))
        fig_range.update_layout(paper_bgcolor='rgba(0,0,0,0)', font={'color': "#ffffff"}, height=200, margin=dict(l=20, r=20, t=30, b=20))
        gauge_range_placeholder.plotly_chart(fig_range, use_container_width=True, key=f"range_gauge_{_rc}")

        # Static active alerts
        alerts_display.empty()
        with alerts_display:
            active_alerts = [a for a in st.session_state.alerts_log if a["timestamp"] == latest["timestamp"]]
            st.markdown(f"**Triggered Envelopes: <font color='#ff3d00'>{len(active_alerts)}</font>**", unsafe_allow_html=True)
            if not active_alerts:
                st.markdown('<div class="alert-box alert-normal"><strong>[NORMAL]</strong> Safety envelope is secure.</div>', unsafe_allow_html=True)
            else:
                for alt in active_alerts:
                    b_class = "alert-critical" if alt["severity"] == "Critical" else "alert-warning"
                    st.markdown(f'<div class="alert-box {b_class}"><strong>[{alt["severity"].upper()}]</strong> {alt["message"]}</div>', unsafe_allow_html=True)

        # Static charts
        df_rt = pd.DataFrame(st.session_state.realtime_data)
        df_rt["dt"] = pd.to_datetime(df_rt["timestamp"])
        
        fig_charts = make_subplots(
            rows=2, cols=2,
            subplot_titles=("Pack Voltage (V)", "Pack Current (A)", "Cell Temperature (°C)", "SOH ML Model Predictions (%)")
        )
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["voltage"], name="Voltage", line=dict(color="#00e676")), row=1, col=1)
        fig_charts.add_hline(y=config_min_volts, line_dash="dash", line_color="red", row=1, col=1)
        fig_charts.add_hline(y=config_max_volts, line_dash="dash", line_color="red", row=1, col=1)
        
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["current"], name="Current", line=dict(color="#0072ff")), row=1, col=2)
        
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["temperature"], name="Temp", line=dict(color="#ff9100")), row=2, col=1)
        fig_charts.add_hline(y=config_max_temp, line_dash="dash", line_color="red", row=2, col=1)
        
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["predicted_soh"], name="Pred SOH", line=dict(color="#ffffff")), row=2, col=2)
        fig_charts.add_trace(go.Scatter(x=df_rt["dt"], y=df_rt["true_soh"], name="True SOH", line=dict(color="rgba(255,255,255,0.3)", dash="dot")), row=2, col=2)
        
        fig_charts.update_layout(
            height=450, showlegend=False,
            paper_bgcolor='rgba(30,34,43,0.3)', plot_bgcolor='rgba(10,13,20,0.5)',
            font={'color': "#ffffff"}, margin=dict(l=35, r=20, t=30, b=30)
        )
        fig_charts.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
        fig_charts.update_yaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
        charts_display.plotly_chart(fig_charts, use_container_width=True, key=f"multi_charts_{_rc}")

        # Static CAN Terminal
        can_lines_html = "".join([f'<div class="can-line">{line}</div>' for line in reversed(st.session_state.can_terminal_history)])
        can_terminal_placeholder.markdown(f'<div class="can-terminal">{can_lines_html}</div>', unsafe_allow_html=True)
        static_decoded_grid = pd.DataFrame([
            {"Parameter": "Pack Voltage ID 0x100", "Physical Value": f"{voltage_val:.2f} V", "Hex Equivalent": f"{int(voltage_val*10):04X}"},
            {"Parameter": "Pack Current ID 0x100", "Physical Value": f"{current_val:.2f} A", "Hex Equivalent": f"{int(current_val*10) & 0xffff:04X}"},
            {"Parameter": "Cell Temperature ID 0x101", "Physical Value": f"{temp_val:.1f} °C", "Hex Equivalent": f"{int(temp_val*10) & 0xffff:04X}"},
            {"Parameter": "State of Charge ID 0x101", "Physical Value": f"{soc_val:.2f}%", "Hex Equivalent": f"{int(soc_val*100):04X}"},
            {"Parameter": "Predicted SOH ID 0x102", "Physical Value": f"{soh_val:.2f}%", "Hex Equivalent": f"{int(soh_val*100):04X}"},
            {"Parameter": "Charge Cycles ID 0x102", "Physical Value": f"{cycles_val:.4f} Cycles", "Hex Equivalent": f"{int(cycles_val*1000):08X}"}
        ])
        can_decoded_placeholder.dataframe(static_decoded_grid, use_container_width=True, hide_index=True)

        if st.session_state.alerts_log:
            df_al = pd.DataFrame(st.session_state.alerts_log)
            alerts_table_placeholder.dataframe(
                df_al[["timestamp", "parameter", "value", "severity", "message"]].sort_values(by="timestamp", ascending=False),
                use_container_width=True, hide_index=True
            )
        else:
            alerts_table_placeholder.info("No alert logs generated.")

    if st.session_state.sim_index >= total_steps:
        st.session_state.is_running = False
        st.sidebar.info("Simulation completed! Press Reset to restart.")

# ----------------- MODE 2: HISTORICAL DIAGNOSTICS -----------------
else:
    # Full analysis computation
    with st.spinner("Executing detailed historical diagnostic profiling..."):
        monitor.df_data = df_full
        report = monitor.run_full_analysis()
        
    avg = report["averages"]
    health = report["health_summary"]
    thermal = report["thermal_distribution"]
    eff = report["efficiency_percentage"]
    
    st.markdown("## 📊 Historical Diagnostic Profiling")
    
    # KPI Grid Row
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        kpi_card("Coulombic Efficiency", f"{eff:.2f}%", "Input vs Output Energy Ratio", "positive" if eff > 90 else "neutral")
    with col2:
        kpi_card("Average Temperature", f"{avg['avg_temperature']:.1f} °C", f"Peak Reached: {avg['max_temperature']:.1f} °C", "negative" if avg['avg_temperature'] > config_max_temp else "positive")
    with col3:
        kpi_card("SOH Health Loss", f"{health['soh_degradation']:.4f}% SOH", f"Final Health: {health['final_soh']:.2f}%", "neutral")
    with col4:
        eol_hrs = health["projected_hours_to_eol"]
        eol_text = f"{eol_hrs:.0f} hrs to EOL" if eol_hrs != float('inf') else "Stable (>10k hrs)"
        kpi_card("Useful Pack Lifetime", eol_text, "Time until SOH hits EOL 80%", "positive")

    # REPORT DOWNLOAD SECTION
    st.markdown("### 📤 Download Diagnostic Reports")
    col_dl_pdf, col_dl_xlsx = st.columns(2)
    
    # Paths for generated documents
    pdf_report_path = os.path.join("data", "session_logs", "battery_report.pdf")
    xlsx_report_path = os.path.join("data", "session_logs", "battery_report.xlsx")
    
    # Generate reports
    monitor.generate_pdf_report(report, pdf_report_path)
    monitor.generate_excel_report(report, xlsx_report_path)
    
    with col_dl_pdf:
        try:
            with open(pdf_report_path, "rb") as f:
                st.download_button(
                    label="📥 Download Formatted PDF Report",
                    data=f.read(),
                    file_name=f"BMS_Report_{report['battery_id']}.pdf",
                    mime="application/pdf",
                    key="btn_download_pdf"
                )
        except Exception as e:
            st.error(f"Failed to load PDF bytes for download: {e}")
            
    with col_dl_xlsx:
        try:
            with open(xlsx_report_path, "rb") as f:
                st.download_button(
                    label="📥 Download Formatted Excel (Multi-Sheet) Report",
                    data=f.read(),
                    file_name=f"BMS_Telemetry_{report['battery_id']}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="btn_download_xlsx"
                )
        except Exception as e:
            st.error(f"Failed to load Excel bytes for download: {e}")

    # Tabs for graphs
    tab_plots, tab_thermal_exposure, tab_logged_alerts = st.tabs([
        "📈 Parameter Profiles", 
        "🔥 Thermal Exposure & Cycles", 
        "⚠️ Safety Violations History"
    ])
    
    df_full["dt"] = pd.to_datetime(df_full["timestamp"])
    
    with tab_plots:
        st.markdown("### Pack Telemetry Profile Metrics")
        
        # Voltage and Current Plot
        fig_vc = make_subplots(specs=[[{"secondary_y": True}]])
        fig_vc.add_trace(go.Scatter(x=df_full["dt"], y=df_full["voltage"], name="Voltage (V)", line=dict(color="#00e676", width=2)), secondary_y=False)
        fig_vc.add_trace(go.Scatter(x=df_full["dt"], y=df_full["current"], name="Current (A)", line=dict(color="#0072ff", width=1.5, dash="dot")), secondary_y=True)
        
        fig_vc.update_layout(
            title_text="Pack Voltage and Current Output Profiles",
            paper_bgcolor='rgba(30,34,43,0.3)', plot_bgcolor='rgba(10,13,20,0.5)',
            font={'color': "#ffffff"}, height=380, margin=dict(l=40, r=40, t=50, b=40),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )
        fig_vc.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
        fig_vc.update_yaxes(title_text="Voltage (V)", secondary_y=False, showgrid=True, gridcolor='rgba(255,255,255,0.05)')
        fig_vc.update_yaxes(title_text="Current (A)", secondary_y=True, showgrid=False)
        st.plotly_chart(fig_vc, use_container_width=True, key="hist_volt_curr_chart")

        # Temp Profile
        fig_temp = px.line(df_full, x="dt", y="temperature", title="Pack Cell Temperature over Time", color_discrete_sequence=["#ff9100"])
        fig_temp.add_hline(y=config_max_temp, line_dash="dash", line_color="red", annotation_text="Safety Warning Threshold")
        fig_temp.update_layout(
            paper_bgcolor='rgba(30,34,43,0.3)', plot_bgcolor='rgba(10,13,20,0.5)',
            font={'color': "#ffffff"}, height=300, margin=dict(l=40, r=40, t=50, b=40)
        )
        fig_temp.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
        fig_temp.update_yaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
        st.plotly_chart(fig_temp, use_container_width=True, key="hist_temp_chart")

        # SOC/SOH Curves
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            fig_soc = px.area(df_full, x="dt", y="soc", title="SOC Charge Status Curve", color_discrete_sequence=["#00b0ff"])
            fig_soc.add_hline(y=config_min_soc, line_dash="dash", line_color="red")
            fig_soc.update_layout(
                paper_bgcolor='rgba(30,34,43,0.3)', plot_bgcolor='rgba(10,13,20,0.5)',
                font={'color': "#ffffff"}, height=300, margin=dict(l=40, r=40, t=50, b=40)
            )
            fig_soc.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
            fig_soc.update_yaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
            st.plotly_chart(fig_soc, use_container_width=True, key="hist_soc_chart")
            
        with col_c2:
            fig_soh = px.line(df_full, x="dt", y="soh", title="SOH Structural Degradation Curve", color_discrete_sequence=["#e040fb"])
            fig_soh.update_layout(
                paper_bgcolor='rgba(30,34,43,0.3)', plot_bgcolor='rgba(10,13,20,0.5)',
                font={'color': "#ffffff"}, height=300, margin=dict(l=40, r=40, t=50, b=40)
            )
            fig_soh.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
            fig_soh.update_yaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
            st.plotly_chart(fig_soh, use_container_width=True, key="hist_soh_chart")

    with tab_thermal_exposure:
        col_t1, col_t2 = st.columns(2)
        with col_t1:
            st.markdown("#### Thermal Zone Histogram (%)")
            df_th = pd.DataFrame(list(thermal.items()), columns=["Thermal Zone", "Time Percentage (%)"])
            color_map = {"Cool": "#00b0ff", "Optimal": "#00e676", "Warm": "#ff9100", "Hot": "#ff3d00"}
            
            fig_bar = px.bar(df_th, x="Thermal Zone", y="Time Percentage (%)", color="Thermal Zone", color_discrete_map=color_map, text_auto='.1f')
            fig_bar.update_layout(
                paper_bgcolor='rgba(30,34,43,0.3)', plot_bgcolor='rgba(10,13,20,0.5)',
                font={'color': "#ffffff"}, height=350, showlegend=False, margin=dict(l=40, r=40, t=30, b=40)
            )
            fig_bar.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
            fig_bar.update_yaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
            st.plotly_chart(fig_bar, use_container_width=True, key="hist_thermal_zone_bar")
            
        with col_t2:
            st.markdown("#### Current Load vs Temperature (Thermal Dissipation)")
            fig_sc = px.scatter(df_full, x="current", y="temperature", color="temperature", color_continuous_scale=px.colors.sequential.OrRd)
            fig_sc.update_layout(
                paper_bgcolor='rgba(30,34,43,0.3)', plot_bgcolor='rgba(10,13,20,0.5)',
                font={'color': "#ffffff"}, height=350, margin=dict(l=40, r=40, t=30, b=40)
            )
            fig_sc.update_xaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
            fig_sc.update_yaxes(showgrid=True, gridcolor='rgba(255,255,255,0.05)')
            st.plotly_chart(fig_sc, use_container_width=True, key="hist_power_temp_scatter")

    with tab_logged_alerts:
        df_al = report["alerts_dataframe"]
        st.markdown(f"### ⚠️ Logged System Violations ({len(df_al)} Flags)")
        
        if df_al.empty:
            st.success("✓ Battery pack operated safely. No violations logged.")
        else:
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                severity_filter = st.multiselect("Filter Severity", ["Warning", "Critical"], default=["Warning", "Critical"], key="flt_sev")
            with col_f2:
                param_filter = st.multiselect("Filter Param Type", list(df_al["parameter"].unique()), default=list(df_al["parameter"].unique()), key="flt_param")
                
            df_filtered = df_al[(df_al["severity"].isin(severity_filter)) & (df_al["parameter"].isin(param_filter))]
            st.dataframe(df_filtered[["timestamp", "parameter", "value", "severity", "message"]].sort_values(by="timestamp", ascending=True), use_container_width=True, hide_index=True)
