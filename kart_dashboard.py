import tkinter as tk
from tkinter import messagebox, ttk
import serial
import serial.tools.list_ports
import threading
import datetime
import os
from collections import deque
import math
import time
import random
import json
import winsound

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

# ============================================================================
# TELEMETRY SNAPSHOT
# ============================================================================
class TelemetrySnapshot:
    def __init__(self):
        self.speed = 0.0
        self.rpm = 0.0
        self.eng_temp = 0.0
        self.brake_temp = 0.0
        self.tyreL = 0.0
        self.tyreR = 0.0
        self.gx = 0.0
        self.gy = 0.0
        self.co = 0.0
        self.lap = 0
        self.lap_time_s = 0.0
        self.session_time_s = 0.0
        self.engine_time_s = 0.0
        self.session_fuel_l = 0.0
        self.engine_load = 0.0

live_snapshot = TelemetrySnapshot()

# ============================================================================
# GLOBAL SERIAL HANDLE
# ============================================================================
ser = None

# ============================================================================
# CONFIGURATION
# ============================================================================
SERIAL_PORT = "COM13"
BAUD_RATE = 115200
USE_SIMULATOR = False

BG_MAIN    = "#0B1020"
BG_PANEL   = "#171F33"
BG_DARK    = "#050815"
BG_GRAPH   = "#050A18"
ACCENT_CYAN    = "#00E1FF"
ACCENT_YELLOW  = "#FFE44C"
TEXT_MAIN  = "#F5F7FF"
TEXT_SUB   = "#8893B5"

MASTER_EXCEL = r"C:\Users\achiwiza.aneel.com\Desktop\TELEMETRY\sessions\recorded_data.xlsx"

TRACK_POINTS_NORM = [
    (0.20, 0.80), (0.40, 0.20), (0.80, 0.10), (0.90, 0.40),
    (0.85, 0.70), (0.60, 0.90), (0.30, 0.85), (0.20, 0.80),
]

# ============================================================================
# BUZZER ALERT TYPES
# ============================================================================
BUZZER_ALERTS = {
    "ENGINE": {"code": "BUZZER_ENG", "beeps": 4, "color": "#FF3333", "label": "🔴 ENGINE"},
    "BRAKE":  {"code": "BUZZER_BRK", "beeps": 3, "color": "#FF8800", "label": "🟠 BRAKE"},
    "TYRE":   {"code": "BUZZER_TYR", "beeps": 2, "color": "#FFCC00", "label": "🟡 TYRE"},
    "CO":     {"code": "BUZZER_CO",  "beeps": 1, "color": "#9944FF", "label": "🟣 CO"}
}

# ============================================================================
# ALARM CONFIG
# ============================================================================
CONFIG_FILE = "config_alarm.json"

alarm_cfg = {
    "eng": {"enabled": 1, "threshold": 110.0},
    "brk": {"enabled": 1, "threshold": 250.0},
    "tyre": {"enabled": 1, "threshold": 90.0},
    "co": {"enabled": 1, "threshold": 50.0},
    "rpm": {"enabled": 1, "threshold": 8500.0},
    "spd": {"enabled": 1, "threshold": 80.0},
    "mute": 0,
}

preferred_device = {
    "vid": None,
    "pid": None,
    "serial_number": None,
    "description": None,
    "last_port": None,
}

def load_alarm_cfg():
    global alarm_cfg, preferred_device
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                data = json.load(f)
            alarm_cfg.update(data)
            if "preferred_device" in data:
                preferred_device.update(data["preferred_device"])
            print("Alarm config loaded from", CONFIG_FILE)
        except Exception as e:
            print("Config load error:", e)

def save_config():
    global alarm_cfg, preferred_device
    try:
        data = alarm_cfg.copy()
        data["preferred_device"] = preferred_device
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f, indent=2)
        print("Config saved")
    except Exception as e:
        print("Config save error:", e)

load_alarm_cfg()
alarm_last_beep = 0

# ============================================================================
# SERIAL PORT UTILITIES - MANUAL CONNECT ONLY
# ============================================================================
serial_lock = threading.Lock()
serial_thread_stop = threading.Event()

def list_serial_ports():
    """Return list of dicts: device, description, vid, pid, serial_number."""
    ports = []
    for p in serial.tools.list_ports.comports():
        ports.append({
            "device": p.device,
            "description": p.description,
            "vid": p.vid,
            "pid": p.pid,
            "serial_number": p.serial_number,
        })
    return ports

def save_preferred_from_port(port_device):
    """Save preferred_device fields from a port device string."""
    global preferred_device
    try:
        for p in serial.tools.list_ports.comports():
            if p.device == port_device:
                preferred_device["vid"] = p.vid
                preferred_device["pid"] = p.pid
                preferred_device["serial_number"] = p.serial_number
                preferred_device["description"] = p.description
                preferred_device["last_port"] = p.device
                save_config()
                return
    except Exception:
        pass

def open_serial_port(port, baud=115200):
    """Open serial port and start reader thread."""
    global ser, serial_thread_stop
    with serial_lock:
        try:
            if ser is not None and getattr(ser, "is_open", False):
                if getattr(ser, "port", None) == port:
                    return True
                try:
                    ser.close()
                except Exception:
                    pass
            ser = serial.Serial(port, baud, timeout=1)
            preferred_device["last_port"] = port
            save_config()
            serial_thread_stop.clear()
            t = threading.Thread(target=serial_read_loop, daemon=True)
            t.start()
            return True
        except Exception as e:
            print("Serial open error:", e)
            ser = None
            return False

def close_serial_port():
    global ser, serial_thread_stop
    with serial_lock:
        try:
            if ser is not None and getattr(ser, "is_open", False):
                ser.close()
        except Exception as e:
            print("Serial close error:", e)
        ser = None
    serial_thread_stop.set()

def serial_read_loop():
    """Background reader that feeds parse_serial_line(line)."""
    global ser, telemetry_paused
    while not serial_thread_stop.is_set():
        try:
            with serial_lock:
                s = ser
            if s is None or not getattr(s, "is_open", False):
                time.sleep(0.2)
                continue

            if telemetry_paused:
                time.sleep(0.1)
                continue

            if s.in_waiting > 0:
                line = s.readline().decode("utf-8", errors="ignore").strip()
                if line:
                    try:
                        parse_serial_line(line)
                    except Exception as e:
                        print("parse_serial_line error:", e)
            else:
                time.sleep(0.01)
        except Exception as e:
            print("Read loop error:", e)
            time.sleep(0.5)

# ============================================================================
# PLAY/PAUSE CONTROL
# ============================================================================
telemetry_paused = False

# ============================================================================
# EXCEL SETUP
# ============================================================================
EXCEL_HEADERS = [
    "Timestamp", "Lap", "Lap Time (s)", "Avg Speed (km/h)", "Max Speed (km/h)",
    "Avg Engine Temp (°C)", "Avg Brake Temp (°C)", "Avg Tyre Left (°C)", "Avg Tyre Right (°C)",
    "Avg Gx", "Avg Gy", "Avg CO (ppm)", "Lap Distance (km)", "Session Fuel Used (L)",
    "Avg Engine Load (%)", "Total Distance (km)", "Engine Run Time (s)"
]

def write_headers(ws):
    for col, head in enumerate(EXCEL_HEADERS, start=1):
        c = ws.cell(row=1, column=col, value=head)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill(start_color="003b6f", end_color="003b6f", fill_type="solid")
        c.alignment = Alignment(horizontal="center", vertical="center")
    widths = [20, 6, 12, 16, 16, 18, 18, 18, 18, 10, 10, 12, 14, 18, 18, 16, 16]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"

def init_excel_file():
    if not os.path.exists("sessions"):
        os.makedirs("sessions")
    if not os.path.exists(MASTER_EXCEL):
        wb = Workbook()
        ws = wb.active
        ws.title = "Telemetry Data"
        write_headers(ws)
        wb.save(MASTER_EXCEL)
        wb.close()
    else:
        wb = load_workbook(MASTER_EXCEL)
        ws = wb.active
        if ws.max_row == 0 or ws.cell(row=1, column=1).value is None:
            write_headers(ws)
        wb.save(MASTER_EXCEL)
        wb.close()

def append_lap_to_excel(lap_no, lap_time_s, stats, session_fuel_l=0.0,
                        avg_engine_load=0.0, total_distance_km=0.0, engine_time_s=0.0):
    try:
        wb = load_workbook(MASTER_EXCEL)
        ws = wb.active
        if ws.max_row == 0 or ws.cell(row=1, column=1).value is None:
            write_headers(ws)
        row = ws.max_row + 1
        data = [
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), lap_no, round(lap_time_s, 2),
            stats["avg_speed"], stats["max_speed"], stats["avg_eng_temp"], stats["avg_brake_temp"],
            stats["avg_tyreL"], stats["avg_tyreR"], stats["avg_gx"], stats["avg_gy"], stats["avg_co"],
            stats.get("lap_dist", 0), round(session_fuel_l, 3), round(avg_engine_load, 1),
            round(total_distance_km, 2), round(engine_time_s, 1)
        ]
        for col, value in enumerate(data, start=1):
            ws.cell(row=row, column=col, value=value)
        wb.save(MASTER_EXCEL)
        wb.close()
        print(f"✓ Lap {lap_no} written to Excel (row {row})")
    except Exception as e:
        print("Excel write error:", e)

# ============================================================================
# LAP STATS
# ============================================================================
current_lap = 0
prev_lap = 0

lap_stats = {
    "speeds": deque(maxlen=2000), "eng_temps": deque(maxlen=2000), "brake_temps": deque(maxlen=2000),
    "tyreL_temps": deque(maxlen=2000), "tyreR_temps": deque(maxlen=2000),
    "gx_vals": deque(maxlen=2000), "gy_vals": deque(maxlen=2000), "co_vals": deque(maxlen=2000),
}

def reset_lap_stats():
    for key in lap_stats:
        lap_stats[key].clear()

def compute_lap_stats():
    stats = {
        "avg_speed": round(sum(lap_stats["speeds"]) / len(lap_stats["speeds"]), 2) if lap_stats["speeds"] else 0,
        "max_speed": round(max(lap_stats["speeds"]), 2) if lap_stats["speeds"] else 0,
        "avg_eng_temp": round(sum(lap_stats["eng_temps"]) / len(lap_stats["eng_temps"]), 2) if lap_stats["eng_temps"] else 0,
        "avg_brake_temp": round(sum(lap_stats["brake_temps"]) / len(lap_stats["brake_temps"]), 2) if lap_stats["brake_temps"] else 0,
        "avg_tyreL": round(sum(lap_stats["tyreL_temps"]) / len(lap_stats["tyreL_temps"]), 2) if lap_stats["tyreL_temps"] else 0,
        "avg_tyreR": round(sum(lap_stats["tyreR_temps"]) / len(lap_stats["tyreR_temps"]), 2) if lap_stats["tyreR_temps"] else 0,
        "avg_gx": round(sum(lap_stats["gx_vals"]) / len(lap_stats["gx_vals"]), 2) if lap_stats["gx_vals"] else 0,
        "avg_gy": round(sum(lap_stats["gy_vals"]) / len(lap_stats["gy_vals"]), 2) if lap_stats["gy_vals"] else 0,
        "avg_co": round(sum(lap_stats["co_vals"]) / len(lap_stats["co_vals"]), 2) if lap_stats["co_vals"] else 0,
    }
    return stats

# ============================================================================
# ALARMS
# ============================================================================
def alarm_beep(reason):
    global alarm_last_beep
    if alarm_cfg.get("mute", 0):
        return
    now = time.time()
    if now - alarm_last_beep < 1.0:
        return
    alarm_last_beep = now
    try:
        winsound.Beep(1000, 200)
    except Exception:
        pass
    print("ALARM:", reason)
    try:
        lbl_alarm_reason.config(text=f"ALARM: {reason}")
    except Exception:
        pass

def check_alarms_from_config(speed, rpm, eng_temp, brake_temp, tyreL, tyreR, co, gx, gy):
    cfg = alarm_cfg
    if cfg["eng"]["enabled"] and eng_temp > cfg["eng"]["threshold"]:
        alarm_beep(f"Engine Temp {eng_temp:.1f}°C > {cfg['eng']['threshold']}°C")
        return
    if cfg["brk"]["enabled"] and brake_temp > cfg["brk"]["threshold"]:
        alarm_beep(f"Brake Temp {brake_temp:.1f}°C > {cfg['brk']['threshold']}°C")
        return
    if cfg["tyre"]["enabled"] and (tyreL > cfg["tyre"]["threshold"] or tyreR > cfg["tyre"]["threshold"]):
        alarm_beep(f"Tyre Temp > {cfg['tyre']['threshold']}°C")
        return
    if cfg["co"]["enabled"] and co > cfg["co"]["threshold"]:
        alarm_beep(f"CO {co:.0f} ppm > {cfg['co']['threshold']} ppm")
        return
    if cfg["rpm"]["enabled"] and rpm > cfg["rpm"]["threshold"]:
        alarm_beep(f"RPM {rpm:.0f} > {cfg['rpm']['threshold']:.0f}")
        return
    if cfg["spd"]["enabled"] and speed > cfg["spd"]["threshold"]:
        alarm_beep(f"Speed {speed:.1f} km/h > {cfg['spd']['threshold']} km/h")
        return

# ============================================================================
# BUZZER CHECKBOX + SINGLE BUTTON
# ============================================================================
chk_vars = {}

def send_selected_alerts():
    global ser
    sent_count = 0
    try:
        with serial_lock:
            s = ser
        if s is None or not getattr(s, "is_open", False):
            print("❌ Serial not connected")
            lbl_buzzer_status.config(text="❌ No Connection", fg="#FF3333")
            return

        alerts_sent = []
        for alert_type in BUZZER_ALERTS:
            if chk_vars[alert_type].get():
                alert_code = BUZZER_ALERTS[alert_type]["code"]
                s.write(f"{alert_code}\n".encode())
                alerts_sent.append(BUZZER_ALERTS[alert_type]["label"])
                sent_count += 1

        if sent_count > 0:
            status_text = f"✅ {sent_count}: {' + '.join(alerts_sent)}"
            lbl_buzzer_status.config(text=status_text, fg="#00FF88")
            print(f"📡 SENT: {alerts_sent}")
            root.after(3000, lambda: lbl_buzzer_status.config(text="✅ Ready", fg=TEXT_MAIN))
        else:
            lbl_buzzer_status.config(text="⚠️ Select first", fg="#FFAA00")
    except Exception as e:
        print(f"Buzzer error: {e}")
        lbl_buzzer_status.config(text="❌ Error", fg="#FF3333")

# ============================================================================
# SIMULATOR
# ============================================================================
sim_time = 0.0
sim_lap = 1
sim_lap_time = 0.0
sim_lap_dist = 0.0
sim_session_time = 0.0
sim_engine_time = 0.0
sim_fuel_used = 0.0
sim_engine_load = 0.0

def simulator():
    global sim_time, sim_lap, sim_lap_time, sim_lap_dist, sim_session_time, sim_engine_time
    global sim_fuel_used, sim_engine_load, telemetry_paused
    while True:
        if not USE_SIMULATOR:
            time.sleep(0.1)
            continue
        if telemetry_paused:
            time.sleep(0.1)
            continue

        dt = 0.05
        sim_time += dt
        sim_session_time += dt
        sim_engine_time += dt
        sim_lap_time += dt
        sim_lap_dist += 0.00015

        speed = max(0, min(200, 60 + 40 * math.sin(sim_time / 8) + random.uniform(-5, 5)))
        rpm = max(0, min(12000, speed * 80 + random.uniform(-200, 200)))
        eng_temp = 70 + sim_time * 0.5 + random.uniform(-2, 2)
        brake_temp = 80 + sim_time * 0.3 + random.uniform(-3, 3)
        tyreL = 65 + sim_time * 0.4 + random.uniform(-2, 2)
        tyreR = 68 + sim_time * 0.4 + random.uniform(-2, 2)
        gx = 0.5 + 0.3 * math.sin(sim_time / 3)
        gy = 0.8 * math.sin(sim_time / 2.5) + random.uniform(-0.2, 0.2)
        co = 50 + random.uniform(-10, 30)
        sim_engine_load = max(0.0, min(100.0, 20 + speed * 0.3 + abs(gx) * 10))
        fuel_rate_lph = 3.0 + 0.05 * sim_engine_load
        sim_fuel_used += fuel_rate_lph * (dt / 3600.0)

        t_norm = (sim_time / 30.0) % 1.0
        seg_count = len(TRACK_POINTS_NORM) - 1
        seg_pos = t_norm * seg_count
        i = int(seg_pos)
        frac = seg_pos - i
        x1, y1 = TRACK_POINTS_NORM[i]
        x2, y2 = TRACK_POINTS_NORM[i + 1]
        track_x = x1 + (x2 - x1) * frac
        track_y = y1 + (y2 - y1) * frac

        if t_norm < 0.03 and sim_lap_time > 5:
            sim_lap += 1
            sim_lap_time = 0.0
            sim_lap_dist = 0.0

        packet = (
            f"T,{speed:.2f},{rpm:.0f},{eng_temp:.1f},{brake_temp:.1f},"
            f"{tyreL:.1f},{tyreR:.1f},{gx:.2f},{gy:.2f},{co:.1f},"
            f"{sim_lap},{sim_lap_time:.2f},{sim_lap_dist:.3f},"
            f"{sim_session_time:.2f},{sim_engine_time:.2f},"
            f"{track_x:.3f},{track_y:.3f},{sim_fuel_used:.3f},{sim_engine_load:.1f}"
        )
        parse_serial_line(packet)
        time.sleep(dt)

# ============================================================================
# SERIAL READER (DISABLED AUTO; ONLY SIM IF ENABLED)
# ============================================================================
def serial_reader():
    global ser
    if USE_SIMULATOR:
        simulator()
    # No auto-open here; manual_connect handles real serial

def parse_serial_line(line):
    global current_lap, prev_lap, telemetry_paused
    if telemetry_paused:
        return
    try:
        parts = line.split(",")
        if len(parts) < 17 or parts[0] != "T":
            return
        speed = float(parts[1])
        rpm = float(parts[2])
        eng_temp = float(parts[3])
        brake_temp = float(parts[4])
        tyreL = float(parts[5])
        tyreR = float(parts[6])
        gx = float(parts[7])
        gy = float(parts[8])
        co = float(parts[9])
        lap = int(parts[10])
        lap_time_s = float(parts[11])
        lap_dist_km = float(parts[12])
        session_time_s = float(parts[13])
        engine_time_s = float(parts[14])
        track_x = float(parts[15])
        track_y = float(parts[16])
        session_fuel_l = float(parts[17]) if len(parts) > 17 else 0.0
        engine_load = float(parts[18]) if len(parts) > 18 else 0.0

        lap_stats["speeds"].append(speed)
        lap_stats["eng_temps"].append(eng_temp)
        lap_stats["brake_temps"].append(brake_temp)
        lap_stats["tyreL_temps"].append(tyreL)
        lap_stats["tyreR_temps"].append(tyreR)
        lap_stats["gx_vals"].append(gx)
        lap_stats["gy_vals"].append(gy)
        lap_stats["co_vals"].append(co)

        current_lap = lap
        check_alarms_from_config(speed, rpm, eng_temp, brake_temp, tyreL, tyreR, co, gx, gy)

        if current_lap > prev_lap and prev_lap > 0:
            stats = compute_lap_stats()
            stats["lap_dist"] = lap_dist_km
            total_distance = lap_dist_km * current_lap
            append_lap_to_excel(prev_lap, lap_time_s, stats, session_fuel_l, engine_load, total_distance, engine_time_s)
            reset_lap_stats()
        prev_lap = current_lap

        root.after(
            0,
            lambda: update_display(
                speed, rpm, eng_temp, brake_temp, tyreL, tyreR,
                gx, gy, co, lap, lap_time_s, lap_dist_km,
                session_time_s, engine_time_s, track_x, track_y,
                session_fuel_l, engine_load
            )
        )
    except Exception as e:
        print(f"Parse error: {e}")

# ============================================================================
# BARS & COLORS
# ============================================================================
def get_bar_color(value, max_value):
    ratio = min(max(value / max_value, 0.0), 1.0)
    if ratio < 0.5:
        r = int(255 * (ratio * 2))
        g = 255
        b = 0
    else:
        r = 255
        g = int(170 * (1.0 - (ratio - 0.5) * 2))
        b = 0
    return f"#{r:02x}{g:02x}{b:02x}"

def update_bar(fill_frame, value, max_value, height=25, width=250):
    fill_width = min(max(value / max_value, 0.0), 1.0) * width
    color = get_bar_color(value, max_value)
    fill_frame.config(bg=color)
    fill_frame.place(x=0, y=0, width=int(fill_width), height=height)

# ============================================================================
# DISPLAY FUNCTIONS
# ============================================================================
def draw_speed_gauge(canvas, speed, rpm):
    canvas.delete("all")
    w = canvas.winfo_width()
    h = canvas.winfo_height()
    if w < 10 or h < 10:
        return
    cx, cy = w / 2, h / 2.2
    radius = min(w, h) / 2.8
    canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                       outline="#30374F", width=3, fill=BG_GRAPH)
    speed_ratio = min(speed / 200.0, 1.0)
    arc_color = "#00FF00" if speed < 60 else "#FFAA00" if speed < 120 else "#FF3333"
    arc_width = 25
    canvas.create_arc(
        cx - radius + arc_width / 2, cy - radius + arc_width / 2,
        cx + radius - arc_width / 2, cy + radius - arc_width / 2,
        start=180, extent=180 * speed_ratio,
        outline=arc_color, width=arc_width, style="arc"
    )
    canvas.create_text(
        cx, cy + 15, text=f"{int(speed)}",
        font=("Arial", 72, "bold"), fill=ACCENT_YELLOW, anchor="center"
    )
    canvas.create_text(
        cx, cy + 60, text="km/h",
        font=("Arial", 18), fill=TEXT_SUB, anchor="center"
    )
    canvas.create_text(
        cx, cy - 50, text=f"{int(rpm):,} rpm",
        font=("Arial", 14, "bold"), fill=ACCENT_CYAN, anchor="center"
    )

kart_dot = None
track_map_drawn = False
g_force_history = deque(maxlen=200)

def draw_track_map(canvas):
    global kart_dot, track_map_drawn
    if track_map_drawn:
        return
    canvas.delete("all")
    w = canvas.winfo_width()
    h = canvas.winfo_height()
    if w < 10 or h < 10:
        return
    canvas.create_rectangle(0, 0, w, h, outline="#30374F", width=2, fill=BG_GRAPH)
    pts = [(xn * w, yn * h) for xn, yn in TRACK_POINTS_NORM]
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        canvas.create_line(x1, y1, x2, y2, fill="white", width=2, smooth=True)
    sx, sy = pts[0]
    canvas.create_oval(sx - 5, sy - 5, sx + 5, sy + 5, outline="#00FF00", width=2)
    canvas.create_text(sx, sy - 15, text="S/F", fill="#00FF00", font=("Arial", 8))
    kart_dot = canvas.create_oval(0, 0, 8, 8, fill="#FF3333", outline="")
    track_map_drawn = True

def update_track_map(canvas, track_x, track_y):
    global kart_dot, track_map_drawn
    if not track_map_drawn:
        draw_track_map(canvas)
    if kart_dot is None:
        return
    tx = max(0.0, min(1.0, track_x))
    ty = max(0.0, min(1.0, track_y))
    w = canvas.winfo_width()
    h = canvas.winfo_height()
    if w < 10 or h < 10:
        return
    x = tx * w
    y = ty * h
    canvas.coords(kart_dot, x - 4, y - 4, x + 4, y + 4)

def add_g_force_point(gx, gy):
    g = math.sqrt(gx ** 2 + gy ** 2)
    g_force_history.append(g)
    draw_g_force_graph()

def draw_g_force_graph():
    canvas_g.delete("all")
    w = canvas_g.winfo_width()
    h = canvas_g.winfo_height()
    if w < 10 or h < 10:
        return
    for i in range(0, int(h), int(h / 3)):
        canvas_g.create_line(0, i, w, i, fill="#30374F", dash=(3, 3), width=1)
    max_g_display = 3.0
    for i in range(0, int(max_g_display) + 1):
        y = h - (i / max_g_display) * (h - 10)
        canvas_g.create_text(8, y, text=f"{i}G", fill="#6F7BB0", anchor="w", font=("Arial", 8))
    if len(g_force_history) < 2:
        return
    max_g = max(g_force_history)
    max_g = max(max_g, 2.5)
    pts = []
    for i, g in enumerate(g_force_history):
        x = (i / max(len(g_force_history), 1)) * w
        y = h - (g / max_g) * (h - 10)
        pts.append((x, y))
    for i in range(len(pts) - 1):
        canvas_g.create_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                             fill=ACCENT_CYAN, width=2)
    for x, y in pts[-10:]:
        canvas_g.create_oval(x - 3, y - 3, x + 3, y + 3,
                             fill=ACCENT_CYAN, outline=ACCENT_CYAN)

# ============================================================================
# UPDATE DISPLAY
# ============================================================================
def update_display(speed, rpm, eng_temp, brake_temp, tyreL, tyreR,
                   gx, gy, co, lap, lap_time_s, lap_dist_km,
                   session_time_s, engine_time_s, track_x, track_y,
                   session_fuel_l, engine_load):

    live_snapshot.speed = speed
    live_snapshot.rpm = rpm
    live_snapshot.eng_temp = eng_temp
    live_snapshot.brake_temp = brake_temp
    live_snapshot.tyreL = tyreL
    live_snapshot.tyreR = tyreR
    live_snapshot.gx = gx
    live_snapshot.gy = gy
    live_snapshot.co = co
    live_snapshot.lap = lap
    live_snapshot.lap_time_s = lap_time_s
    live_snapshot.session_time_s = session_time_s
    live_snapshot.engine_time_s = engine_time_s
    live_snapshot.session_fuel_l = session_fuel_l
    live_snapshot.engine_load = engine_load

    update_bar(fill_eng, eng_temp, 140)
    lbl_eng_temp.config(text=f"{eng_temp:.1f}°C")

    update_bar(fill_brake, brake_temp, 250)
    lbl_brake_temp.config(text=f"{brake_temp:.1f}°C")

    update_bar(fill_tyreL, tyreL, 120)
    lbl_tyreL_temp.config(text=f"{tyreL:.1f}°C")

    update_bar(fill_tyreR, tyreR, 120)
    lbl_tyreR_temp.config(text=f"{tyreR:.1f}°C")

    draw_speed_gauge(canvas_gauge, speed, rpm)
    update_track_map(canvas_map, track_x, track_y)

    lap_time_str = f"0:{int(lap_time_s)//60:02d}:{int(lap_time_s)%60:02d}"
    lbl_lap_time.config(text=lap_time_str)

    lbl_gx.config(text=f"{gx:.2f} G")
    lbl_gy.config(text=f"{gy:.2f} G")
    add_g_force_point(gx, gy)

    lbl_co.config(text=f"{co:.0f} ppm")
    update_bar(fill_co, co, 200, height=20, width=250)

    lbl_total_dist.config(text=f"{lap_dist_km * lap:.1f} km")
    lbl_lap_dist.config(text=f"{lap_dist_km:.1f} km")
    lbl_lap_num.config(text=str(lap))

    session_min = int(session_time_s) // 60
    session_sec = int(session_time_s) % 60
    lbl_session_time.config(text=f"{session_min:02d}:{session_sec:02d}")

    engine_min = int(engine_time_s) // 60
    engine_sec = int(engine_time_s) % 60
    lbl_engine_time.config(text=f"{engine_min:02d}:{engine_sec:02d}")

    now = datetime.datetime.now()
    lbl_time_of_day.config(text=now.strftime("%H:%M:%S"))

    lbl_fuel_used.config(text=f"{session_fuel_l:.2f} L")
    lbl_engine_load.config(text=f"{engine_load:.1f} %")

# ============================================================================
# PLAY/PAUSE
# ============================================================================
def toggle_telemetry():
    global telemetry_paused
    telemetry_paused = not telemetry_paused
    if telemetry_paused:
        btn_play_pause.config(text="▶ Play", bg="#2a8f2a")
        lbl_status.config(text="PAUSED")
    else:
        btn_play_pause.config(text="⏸ Pause", bg="#c23030")
        lbl_status.config(text="LIVE")

# ============================================================================
# TKINTER UI
# ============================================================================
root = tk.Tk()
root.title("GARUDA 2.0 – Live Telemetry Dashboard")
root.geometry("1700x950")
root.configure(bg=BG_MAIN)

# HEADER
header = tk.Frame(root, bg=BG_DARK, height=70)
header.pack(fill="x")
header.pack_propagate(False)

lbl_title = tk.Label(
    header,
    text="GARUDA 2.0 – Live Telemetry Dashboard",
    font=("Arial", 18, "bold"),
    fg=ACCENT_YELLOW,
    bg=BG_DARK
)
lbl_title.pack(side="left", padx=30, pady=20)

lbl_status = tk.Label(header, text="LIVE", font=("Arial", 14, "bold"), fg=TEXT_MAIN, bg=BG_DARK)
lbl_status.pack(side="right", padx=30, pady=20)

lbl_alarm_reason = tk.Label(header, text="", font=("Arial", 10), fg="#FF6666", bg=BG_DARK, anchor="w")
lbl_alarm_reason.pack(side="left", padx=(30, 0))

# PORT CONTROLS (MANUAL)
port_frame = tk.Frame(header, bg=BG_DARK)
port_frame.pack(side="right", padx=10)

lbl_conn_status = tk.Label(
    port_frame,
    text="Disconnected",
    font=("Arial", 10),
    fg="#FF3333",
    bg=BG_DARK
)
lbl_conn_status.pack(side="right", padx=(10, 0))

cmb_ports = ttk.Combobox(port_frame, width=40, state="readonly")
cmb_ports.pack(side="right", padx=(10, 0))

def refresh_port_list():
    ports = list_serial_ports()
    cmb_ports["values"] = [f"{p['device']}  -  {p['description'] or ''}" for p in ports]
    if preferred_device.get("last_port"):
        for i, p in enumerate(ports):
            if p["device"] == preferred_device["last_port"]:
                cmb_ports.current(i)
                break

btn_refresh = tk.Button(
    port_frame,
    text="Refresh",
    command=refresh_port_list,
    bg=BG_DARK,
    fg=TEXT_MAIN,
    relief="flat"
)
btn_refresh.pack(side="right", padx=(10, 0))

def manual_connect():
    sel = cmb_ports.get()
    if not sel:
        messagebox.showwarning("Select port", "Choose a port from the list.")
        return
    port_device = sel.split()[0]

    def worker():
        ok = open_serial_port(port_device, BAUD_RATE)
        if ok:
            save_preferred_from_port(port_device)
            root.after(
                0,
                lambda: lbl_conn_status.config(
                    text=f"Connected: {port_device}", fg="#00FF88"
                )
            )
            print(f"✓ Connected to {port_device}")
        else:
            root.after(
                0,
                lambda: lbl_conn_status.config(
                    text=f"Failed: {port_device}", fg="#FF3333"
                )
            )
    threading.Thread(target=worker, daemon=True).start()

def manual_disconnect():
    close_serial_port()
    lbl_conn_status.config(text="Disconnected", fg="#FF3333")
    print("✗ Disconnected")

btn_connect = tk.Button(
    port_frame,
    text="Connect",
    command=manual_connect,
    bg=BG_DARK,
    fg=TEXT_MAIN,
    relief="flat"
)
btn_connect.pack(side="right", padx=(10, 0))

btn_disconnect = tk.Button(
    port_frame,
    text="Disconnect",
    command=manual_disconnect,
    bg=BG_DARK,
    fg=TEXT_MAIN,
    relief="flat"
)
btn_disconnect.pack(side="right", padx=(10, 0))

# MAIN FRAME
main_frame = tk.Frame(root, bg=BG_MAIN)
main_frame.pack(fill="both", expand=True, padx=15, pady=15)

row1 = tk.Frame(main_frame, bg=BG_MAIN)
row1.pack(fill="both", expand=True, pady=(0, 10))

# LEFT PANEL - TEMPERATURES
left_panel = tk.LabelFrame(
    row1,
    text="TEMPERATURES",
    font=("Arial", 12, "bold"),
    bg=BG_PANEL,
    fg=TEXT_MAIN,
    padx=20,
    pady=20,
    highlightthickness=1,
    highlightbackground="#30374F"
)
left_panel.pack(side="left", fill="y", padx=(0, 10))

tk.Label(left_panel, text="Engine", font=("Arial", 10), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w", pady=(0, 5))
bar_eng_bg = tk.Frame(left_panel, bg="#26304A", height=25)
bar_eng_bg.pack(fill="x", pady=(0, 8))
bar_eng_bg.pack_propagate(False)
fill_eng = tk.Frame(bar_eng_bg, bg="#00FF00", height=25)
fill_eng.place(x=0, y=0, width=100, height=25)
lbl_eng_temp = tk.Label(left_panel, text="00.0°C", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_MAIN)
lbl_eng_temp.pack(anchor="w", pady=(0, 15))

tk.Label(left_panel, text="Brake Disc", font=("Arial", 10), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w", pady=(0, 5))
bar_brake_bg = tk.Frame(left_panel, bg="#26304A", height=25)
bar_brake_bg.pack(fill="x", pady=(0, 8))
bar_brake_bg.pack_propagate(False)
fill_brake = tk.Frame(bar_brake_bg, bg="#FFAA00", height=25)
fill_brake.place(x=0, y=0, width=100, height=25)
lbl_brake_temp = tk.Label(left_panel, text="00.0°C", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_MAIN)
lbl_brake_temp.pack(anchor="w", pady=(0, 15))

tk.Label(left_panel, text="Rear Left Tyre", font=("Arial", 10), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w", pady=(0, 5))
bar_tyreL_bg = tk.Frame(left_panel, bg="#26304A", height=25)
bar_tyreL_bg.pack(fill="x", pady=(0, 8))
bar_tyreL_bg.pack_propagate(False)
fill_tyreL = tk.Frame(bar_tyreL_bg, bg="#00FF00", height=25)
fill_tyreL.place(x=0, y=0, width=100, height=25)
lbl_tyreL_temp = tk.Label(left_panel, text="00.0°C", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_MAIN)
lbl_tyreL_temp.pack(anchor="w", pady=(0, 15))

tk.Label(left_panel, text="Rear Right Tyre", font=("Arial", 10), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w", pady=(0, 5))
bar_tyreR_bg = tk.Frame(left_panel, bg="#26304A", height=25)
bar_tyreR_bg.pack(fill="x", pady=(0, 8))
bar_tyreR_bg.pack_propagate(False)
fill_tyreR = tk.Frame(bar_tyreR_bg, bg="#00FF00", height=25)
fill_tyreR.place(x=0, y=0, width=100, height=25)
lbl_tyreR_temp = tk.Label(left_panel, text="00.0°C", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_MAIN)
lbl_tyreR_temp.pack(anchor="w")

# CENTER PANEL - PERFORMANCE
center_panel = tk.LabelFrame(
    row1,
    text="PERFORMANCE",
    font=("Arial", 12, "bold"),
    bg=BG_PANEL,
    fg=TEXT_MAIN,
    padx=10,
    pady=10,
    highlightthickness=1,
    highlightbackground="#30374F"
)
center_panel.pack(side="left", fill="both", expand=True, padx=(0, 10))

center_inner = tk.Frame(center_panel, bg=BG_PANEL)
center_inner.pack(fill="both", expand=True, padx=5, pady=5)

tk.Label(center_inner, text="TRACK MAP", font=("Arial", 10, "bold"), bg=BG_PANEL, fg=TEXT_SUB).pack(
    side="left", padx=(0, 5), anchor="n"
)
canvas_map = tk.Canvas(center_inner, bg=BG_GRAPH, width=220, height=250, highlightthickness=0)
canvas_map.pack(side="left", padx=(0, 10), pady=0)

gauge_frame = tk.Frame(center_inner, bg=BG_PANEL)
gauge_frame.pack(side="left", fill="both", expand=True)
canvas_gauge = tk.Canvas(gauge_frame, bg=BG_GRAPH, highlightthickness=0, height=250)
canvas_gauge.pack(fill="both", expand=True)

lap_frame = tk.Frame(center_panel, bg=BG_PANEL)
lap_frame.pack(fill="x", padx=10, pady=(10, 0))
tk.Label(lap_frame, text="LAP TIME", font=("Arial", 11, "bold"), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="center")
lbl_lap_time = tk.Label(lap_frame, text="0:00:00", font=("Arial", 32, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_lap_time.pack(anchor="center", pady=(5, 10))

# RIGHT PANEL - ENVIRONMENT
right_panel = tk.LabelFrame(
    row1,
    text="ENVIRONMENT",
    font=("Arial", 12, "bold"),
    bg=BG_PANEL,
    fg=TEXT_MAIN,
    padx=20,
    pady=20,
    highlightthickness=1,
    highlightbackground="#30374F"
)
right_panel.pack(side="left", fill="both", expand=False)

tk.Label(right_panel, text="CO (ppm)", font=("Arial", 10, "bold"), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_co = tk.Label(right_panel, text="0 ppm", font=("Arial", 16, "bold"), bg=BG_PANEL, fg=TEXT_MAIN)
lbl_co.pack(anchor="w", pady=(0, 8))
co_bar_bg = tk.Frame(right_panel, bg="#26304A", height=20)
co_bar_bg.pack(fill="x", pady=(0, 20))
co_bar_bg.pack_propagate(False)
fill_co = tk.Frame(co_bar_bg, bg="#00FF00", height=20)
fill_co.place(x=0, y=0, width=50, height=20)

tk.Label(right_panel, text="Lateral G (Gy)", font=("Arial", 10, "bold"), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_gy = tk.Label(right_panel, text="0.00 G", font=("Arial", 14), bg=BG_PANEL, fg=TEXT_MAIN)
lbl_gy.pack(anchor="w", pady=(0, 15))

tk.Label(right_panel, text="Longitudinal G (Gx)", font=("Arial", 10, "bold"), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_gx = tk.Label(right_panel, text="0.00 G", font=("Arial", 14), bg=BG_PANEL, fg=TEXT_MAIN)
lbl_gx.pack(anchor="w", pady=(0, 20))

tk.Label(right_panel, text="G-Force Spikes", font=("Arial", 11, "bold"), bg=BG_PANEL, fg=TEXT_MAIN).pack(
    anchor="w", pady=(5, 5)
)
canvas_g = tk.Canvas(right_panel, bg=BG_GRAPH, height=140, highlightthickness=0)
canvas_g.pack(fill="both", expand=True)

# ROW 2 - STATS & BUTTONS
row2 = tk.Frame(main_frame, bg=BG_MAIN)
row2.pack(fill="x", pady=(10, 0))

mileage_panel = tk.LabelFrame(
    row2,
    text="MILEAGE",
    font=("Arial", 11, "bold"),
    bg=BG_PANEL,
    fg=TEXT_MAIN,
    padx=20,
    pady=20,
    highlightthickness=1,
    highlightbackground="#30374F"
)
mileage_panel.pack(side="left", fill="both", expand=True, padx=(0, 10))

tk.Label(mileage_panel, text="Total Distance:", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_total_dist = tk.Label(mileage_panel, text="0.0 km", font=("Arial", 14, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_total_dist.pack(anchor="w", pady=(0, 12))

tk.Label(mileage_panel, text="Session Lap Distance:", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_lap_dist = tk.Label(mileage_panel, text="0.0 km", font=("Arial", 14, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_lap_dist.pack(anchor="w", pady=(0, 12))

tk.Label(mileage_panel, text="Lap Number:", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_lap_num = tk.Label(mileage_panel, text="0", font=("Arial", 14, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_lap_num.pack(anchor="w")

runtime_panel = tk.LabelFrame(
    row2,
    text="RUN TIME",
    font=("Arial", 11, "bold"),
    bg=BG_PANEL,
    fg=TEXT_MAIN,
    padx=20,
    pady=20,
    highlightthickness=1,
    highlightbackground="#30374F"
)
runtime_panel.pack(side="left", fill="both", expand=True, padx=(0, 10))

tk.Label(runtime_panel, text="Session Time:", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_session_time = tk.Label(runtime_panel, text="00:00", font=("Arial", 14, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_session_time.pack(anchor="w", pady=(0, 12))

tk.Label(runtime_panel, text="Engine Run Time:", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_engine_time = tk.Label(runtime_panel, text="00:00", font=("Arial", 14, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_engine_time.pack(anchor="w", pady=(0, 12))

tk.Label(runtime_panel, text="Time of Day:", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_time_of_day = tk.Label(runtime_panel, text="00:00:00", font=("Arial", 14, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_time_of_day.pack(anchor="w")

fuel_panel = tk.LabelFrame(
    row2,
    text="ENGINE LOAD / FUEL",
    font=("Arial", 11, "bold"),
    bg=BG_PANEL,
    fg=TEXT_MAIN,
    padx=20,
    pady=20,
    highlightthickness=1,
    highlightbackground="#30374F"
)
fuel_panel.pack(side="left", fill="both", expand=True, padx=(0, 10))

tk.Label(fuel_panel, text="Session Fuel Used:", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_fuel_used = tk.Label(fuel_panel, text="0.00 L", font=("Arial", 14, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_fuel_used.pack(anchor="w", pady=(0, 12))

tk.Label(fuel_panel, text="Avg Engine Load:", font=("Arial", 9), bg=BG_PANEL, fg=TEXT_SUB).pack(anchor="w")
lbl_engine_load = tk.Label(fuel_panel, text="0.0 %", font=("Arial", 14, "bold"), bg=BG_PANEL, fg=ACCENT_CYAN)
lbl_engine_load.pack(anchor="w")

# CONTROL BUTTONS PANEL
btn_panel = tk.Frame(row2, bg=BG_MAIN)
btn_panel.pack(side="left", fill="both", expand=True, padx=(10, 0))

def open_excel_file():
    try:
        if not os.path.exists(MASTER_EXCEL):
            messagebox.showwarning("Excel File Not Found", "No Excel file yet. Run at least one lap.")
            return
        os.startfile(MASTER_EXCEL)
    except Exception as e:
        messagebox.showerror("Open Error", f"Could not open Excel file:\n{e}")

def open_report_window():
    try:
        from kart_report import ReportGenerator
    except ImportError as e:
        messagebox.showerror("Import Error", f"Could not import kart_report:\n{e}")
        return
    ReportGenerator(snapshot=live_snapshot)

btn_back = tk.Button(
    btn_panel,
    text="⬅ Back",
    font=("Arial", 12, "bold"),
    bg="#444B6F",
    fg="white",
    padx=25,
    pady=20,
    relief="raised",
    bd=2,
    command=root.destroy
)
btn_back.pack(side="left", padx=(0, 10))

btn_play_pause = tk.Button(
    btn_panel,
    text="⏸ Pause",
    font=("Arial", 12, "bold"),
    bg="#c23030",
    fg="white",
    padx=25,
    pady=20,
    relief="raised",
    bd=2,
    command=toggle_telemetry
)
btn_play_pause.pack(side="left", padx=(0, 10))

btn_excel = tk.Button(
    btn_panel,
    text="📊 Open Excel",
    font=("Arial", 12, "bold"),
    bg=ACCENT_CYAN,
    fg=BG_DARK,
    padx=25,
    pady=20,
    relief="raised",
    bd=2,
    command=open_excel_file
)
btn_excel.pack(side="left", padx=(0, 10))

btn_report = tk.Button(
    btn_panel,
    text="📄 Report",
    font=("Arial", 12, "bold"),
    bg="#555B7F",
    fg="white",
    padx=25,
    pady=20,
    relief="raised",
    bd=2,
    command=open_report_window
)
btn_report.pack(side="left", padx=(0, 10))

# BUZZER PANEL (CHECKBOXES + BUTTON BESIDE)
buzzer_panel = tk.LabelFrame(
    row2,
    text="🚨 WIRELESS ALERT",
    font=("Arial", 11, "bold"),
    bg=BG_PANEL,
    fg=TEXT_MAIN,
    padx=15,
    pady=15,
    highlightthickness=1,
    highlightbackground="#30374F"
)
buzzer_panel.pack(side="left", padx=(10, 0), fill="both")

chk_frame = tk.Frame(buzzer_panel, bg=BG_PANEL)
chk_frame.pack(side="left", anchor="n")

chk_vars["ENGINE"] = tk.BooleanVar(value=False)
chk_engine = tk.Checkbutton(
    chk_frame,
    text="🔴 ENGINE",
    font=("Arial", 10),
    bg=BG_PANEL,
    fg="#FF3333",
    selectcolor=BG_PANEL,
    activebackground=BG_PANEL,
    activeforeground="#FF3333",
    variable=chk_vars["ENGINE"],
    onvalue=True,
    offvalue=False,
    relief="flat",
    borderwidth=0,
    highlightthickness=0
)
chk_engine.pack(anchor="w", pady=3)

chk_vars["BRAKE"] = tk.BooleanVar(value=False)
chk_brake = tk.Checkbutton(
    chk_frame,
    text="🟠 BRAKE",
    font=("Arial", 10),
    bg=BG_PANEL,
    fg="#FF8800",
    selectcolor=BG_PANEL,
    activebackground=BG_PANEL,
    activeforeground="#FF8800",
    variable=chk_vars["BRAKE"],
    onvalue=True,
    offvalue=False,
    relief="flat",
    borderwidth=0,
    highlightthickness=0
)
chk_brake.pack(anchor="w", pady=3)

chk_vars["TYRE"] = tk.BooleanVar(value=False)
chk_tyre = tk.Checkbutton(
    chk_frame,
    text="🟡 TYRE",
    font=("Arial", 10),
    bg=BG_PANEL,
    fg="#FFCC00",
    selectcolor=BG_PANEL,
    activebackground=BG_PANEL,
    activeforeground="#FFCC00",
    variable=chk_vars["TYRE"],
    onvalue=True,
    offvalue=False,
    relief="flat",
    borderwidth=0,
    highlightthickness=0
)
chk_tyre.pack(anchor="w", pady=3)

chk_vars["CO"] = tk.BooleanVar(value=False)
chk_co = tk.Checkbutton(
    chk_frame,
    text="🟣 CO",
    font=("Arial", 10),
    bg=BG_PANEL,
    fg="#9944FF",
    selectcolor=BG_PANEL,
    activebackground=BG_PANEL,
    activeforeground="#9944FF",
    variable=chk_vars["CO"],
    onvalue=True,
    offvalue=False,
    relief="flat",
    borderwidth=0,
    highlightthickness=0
)
chk_co.pack(anchor="w", pady=3)

btn_frame = tk.Frame(buzzer_panel, bg=BG_PANEL)
btn_frame.pack(side="left", padx=(15, 0), anchor="n", fill="both", expand=True)

btn_alert_all = tk.Button(
    btn_frame,
    text="🚨\nALERT\nDRIVER",
    font=("Arial", 11, "bold"),
    bg="#FF3333",
    fg="white",
    padx=20,
    pady=35,
    relief="raised",
    bd=3,
    command=send_selected_alerts
)
btn_alert_all.pack(fill="both", expand=True)

lbl_buzzer_status = tk.Label(
    buzzer_panel,
    text="✅ Ready",
    font=("Arial", 9),
    bg=BG_PANEL,
    fg=TEXT_MAIN
)
lbl_buzzer_status.pack(anchor="center", pady=(10, 0))

def init_map():
    root.after(200, lambda: draw_track_map(canvas_map))

init_map()
refresh_port_list()

# START THREADS
init_excel_file()
serial_thread = threading.Thread(target=serial_reader, daemon=True)
serial_thread.start()

root.mainloop()
