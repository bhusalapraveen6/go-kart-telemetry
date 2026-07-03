import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import threading
import time
import random
import datetime
import os
from collections import deque
import winsound

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors


# ============================================================
# GLOBAL FLAGS
# ============================================================
USE_SIMULATOR = True          # Toggle between simulator and real data
telemetry_paused = False
running = True

# ============================================================
# DATA MODELS
# ============================================================
class BioSample:
    """One time-stamped bio sample."""
    def __init__(self, t, hr, ecg, resp, stress):
        self.t = t              # seconds from session start
        self.hr = hr            # bpm
        self.ecg = ecg          # arbitrary uV
        self.resp = resp        # arbitrary uV
        self.stress = stress    # 0–100


class BioSession:
    def __init__(self):
        self.start_time = time.time()
        self.samples = []                   # full history
        self.ecg_buffer = deque(maxlen=600) # for graph
        self.resp_buffer = deque(maxlen=600)
        self.hr_buffer = deque(maxlen=600)
        self.last_sample = None

    def add_sample(self, sample: BioSample):
        self.samples.append(sample)
        self.last_sample = sample
        self.ecg_buffer.append((sample.t, sample.ecg))
        self.resp_buffer.append((sample.t, sample.resp))
        self.hr_buffer.append((sample.t, sample.hr))

    def get_duration(self):
        if not self.samples:
            return 0.0
        return self.samples[-1].t

    def filter_by_time(self, start_s, end_s):
        return [s for s in self.samples if start_s <= s.t <= end_s]


session = BioSession()

# ============================================================
# ALARM CONFIG
# ============================================================
ALARM_CFG = {
    "HR":     {"enabled": True,  "threshold": 170.0},
    "STRESS": {"enabled": True,  "threshold": 80.0},
}
last_alarm_beep = 0.0


# ============================================================
# SIMULATED BIO SIGNAL GENERATOR
# ============================================================
def simulate_stream():
    global running, session, telemetry_paused, USE_SIMULATOR
    base_hr = 90.0
    t0 = session.start_time

    while running:
        if not USE_SIMULATOR:
            time.sleep(0.1)
            continue
        if telemetry_paused:
            time.sleep(0.1)
            continue

        now = time.time()
        t = now - t0

        # HR slowly drifting with noise
        base_hr += random.uniform(-0.3, 0.3)
        base_hr = max(55, min(180, base_hr))
        hr = base_hr + random.uniform(-2, 2)

        # Simple pseudo‑ECG and respiration waveforms
        ecg = 600 * (0.8 * random.random()) * (
            1.5 if random.random() < 0.02 else 0.3
        )
        resp = 300 * (0.5 + 0.5 * (1 + random.uniform(-0.2, 0.2)))

        stress = max(0, min(100, (hr - 60) * 0.7 + random.uniform(-5, 5)))

        sample = BioSample(t, hr, ecg, resp, stress)
        session.add_sample(sample)

        # Ask UI to refresh
        try:
            root.after(0, update_display)
        except RuntimeError:
            break

        time.sleep(0.1)

# ============================================================
# DRAWING HELPERS
# ============================================================
def draw_signal(canvas_widget, data_buffer, color):
    canvas_widget.delete("all")
    w = canvas_widget.winfo_width()
    h = canvas_widget.winfo_height()
    if w < 10 or h < 10 or len(data_buffer) < 2:
        return
    t_vals = [t for t, _ in data_buffer]
    v_vals = [v for _, v in data_buffer]
    t_min, t_max = min(t_vals), max(t_vals)
    if t_max == t_min:
        t_max = t_min + 1.0
    v_min, v_max = min(v_vals), max(v_vals)
    if v_max == v_min:
        v_max = v_min + 1.0

    # grid
    for x in range(0, w, 50):
        canvas_widget.create_line(x, 0, x, h, fill="#30374F")
    for y in range(0, h, 40):
        canvas_widget.create_line(0, y, w, y, fill="#30374F")

    pts = []
    for t, v in data_buffer:
        x = (t - t_min) / (t_max - t_min) * (w - 10) + 5
        y = h - (v - v_min) / (v_max - v_min) * (h - 10) - 5
        pts.append((x, y))
    for i in range(len(pts) - 1):
        canvas_widget.create_line(
            pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
            fill=color, width=2
        )

def format_time_str(sec):
    sec = int(sec)
    return f"{sec // 60:02d}:{sec % 60:02d}"

# ============================================================
# ALARM BEEP
# ============================================================
def alarm_beep():
    global last_alarm_beep
    now = time.time()
    if now - last_alarm_beep < 1.0:
        return
    last_alarm_beep = now
    try:
        winsound.Beep(1200, 180)
        winsound.Beep(900, 180)
    except Exception:
        pass

# ============================================================
# DISPLAY UPDATE
# ============================================================
def update_display():
    if not session.last_sample:
        return
    s = session.last_sample

    # Big BPM tile
    lbl_bpm_big.config(text=f"{int(s.hr):d}")

    # Small tiles
    lbl_stress_val.config(text=f"{s.stress:4.1f}")
    lbl_duration_val.config(text=format_time_str(session.get_duration()))

    # Graphs
    draw_signal(canvas_ecg, session.ecg_buffer, "#00FF66")
    draw_signal(canvas_resp, session.resp_buffer, "#FFCC00")
    draw_signal(canvas_hr, session.hr_buffer, "#00E1FF")

    # Alarms (respect enables as “mute” toggles)
    alerts = []
    # HR alarm
    if var_hr_enable.get() and s.hr > ALARM_CFG["HR"]["threshold"]:
        alerts.append("HR HIGH")
    # STRESS alarm
    if var_stress_enable.get() and s.stress > ALARM_CFG["STRESS"]["threshold"]:
        alerts.append("STRESS HIGH")

    if alerts:
        lbl_bpm_text.config(text=" | ".join(alerts), fg="#FF4444")
        alarm_beep()
    else:
        lbl_bpm_text.config(text="BPM", fg="#FFFFFF")

# ============================================================
# SIM TOGGLE / PAUSE / BACK
# ============================================================
def toggle_sim():
    global USE_SIMULATOR
    USE_SIMULATOR = not USE_SIMULATOR
    if USE_SIMULATOR:
        btn_sim.config(text="SIM ON", bg="#2a8f2a")
    else:
        btn_sim.config(text="SIM OFF", bg="#555B7F")
    # In real mode, feed session.add_sample(...) from your serial parser

def toggle_pause():
    global telemetry_paused
    telemetry_paused = not telemetry_paused
    if telemetry_paused:
        btn_pause.config(text="▶ Resume", bg="#2a8f2a")
    else:
        btn_pause.config(text="⏸ Pause", bg="#c23030")

def go_back():
    global running
    running = False
    root.destroy()

# ============================================================
# REPORTS (PDF) – BETTER LAYOUT
# ============================================================
def ensure_data():
    if not session.samples:
        messagebox.showwarning("No Data", "No samples captured yet.")
        return False
    return True

def make_reports_dir():
    if not os.path.exists("bio_reports"):
        os.makedirs("bio_reports")

def _pdf_path(prefix):
    make_reports_dir()
    return datetime.datetime.now().strftime(f"bio_reports\\{prefix}_%Y%m%d_%H%M%S.pdf")

def _write_header(pdf, title):
    pdf.setFillColor(colors.HexColor("#111827"))
    pdf.rect(0, 800, 595, 42, stroke=0, fill=1)
    pdf.setFillColor(colors.HexColor("#FFE44C"))
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(40, 812, title)
    pdf.setFont("Helvetica", 9)
    pdf.setFillColor(colors.white)
    pdf.drawRightString(555, 812, f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    pdf.setFillColor(colors.black)

def _section_title(pdf, text, y):
    pdf.setFont("Helvetica-Bold", 12)
    pdf.setFillColor(colors.HexColor("#111827"))
    pdf.drawString(40, y, text)
    pdf.setFillColor(colors.black)
    pdf.line(40, y - 2, 200, y - 2)

def _draw_hr_graph_on_pdf(pdf, samples, x0, y0, width, height):
    if len(samples) < 2:
        return
    t_vals = [s.t for s in samples]
    hr_vals = [s.hr for s in samples]
    t_min, t_max = min(t_vals), max(t_vals)
    if t_max == t_min:
        t_max = t_min + 1.0
    v_min, v_max = min(hr_vals), max(hr_vals)
    if v_max == v_min:
        v_max = v_min + 1.0

    pdf.setStrokeColor(colors.HexColor("#111827"))
    pdf.rect(x0, y0, width, height, stroke=1, fill=0)

    # grid
    pdf.setStrokeColor(colors.HexColor("#9CA3AF"))
    for i in range(1, 4):
        y = y0 + i * height / 4
        pdf.line(x0, y, x0 + width, y)

    pdf.setStrokeColor(colors.HexColor("#00B4FF"))
    last_x = last_y = None
    for s in samples:
        x = x0 + (s.t - t_min) / (t_max - t_min) * width
        y = y0 + (s.hr - v_min) / (v_max - v_min) * height
        if last_x is not None:
            pdf.line(last_x, last_y, x, y)
        last_x, last_y = x, y

def _draw_stress_graph_on_pdf(pdf, samples, x0, y0, width, height):
    if len(samples) < 2:
        return
    t_vals = [s.t for s in samples]
    st_vals = [s.stress for s in samples]
    t_min, t_max = min(t_vals), max(t_vals)
    if t_max == t_min:
        t_max = t_min + 1.0
    v_min, v_max = 0.0, 100.0

    pdf.setStrokeColor(colors.HexColor("#111827"))
    pdf.rect(x0, y0, width, height, stroke=1, fill=0)

    pdf.setStrokeColor(colors.HexColor("#9CA3AF"))
    for i in range(1, 4):
        y = y0 + i * height / 4
        pdf.line(x0, y, x0 + width, y)

    pdf.setStrokeColor(colors.HexColor("#FBBF24"))
    last_x = last_y = None
    for s in samples:
        x = x0 + (s.t - t_min) / (t_max - t_min) * width
        y = y0 + (s.stress - v_min) / (v_max - v_min) * height
        if last_x is not None:
            pdf.line(last_x, last_y, x, y)
        last_x, last_y = x, y

def show_pdf_preview(path):
    preview_label.config(
        text=f"Last PDF: {os.path.basename(path)}",
        fg="#A9B4D8",
        bg="#0B1020",
        font=("Arial", 9)
    )

def report_current():
    if not ensure_data():
        return
    s = session.last_sample
    path = _pdf_path("Current")
    pdf = canvas.Canvas(path, pagesize=A4)

    _write_header(pdf, "Driver Bio – Current Snapshot")

    # Summary block
    y = 760
    _section_title(pdf, "Snapshot Metrics", y)
    pdf.setFont("Helvetica", 11)
    y -= 20
    pdf.drawString(40, y, f"Session time  : {s.t:6.1f} s");  y -= 16
    pdf.drawString(40, y, f"Heart rate    : {s.hr:.1f} bpm"); y -= 16
    pdf.drawString(40, y, f"Stress index  : {s.stress:.1f} / 100"); y -= 22

    # small window around last 30 s for graphs
    samples = [sp for sp in session.samples if s.t - 30 <= sp.t <= s.t]
    _section_title(pdf, "Recent Trends (last 30 s)", 690)
    _draw_hr_graph_on_pdf(pdf, samples, 40, 580, 240, 90)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(40, 675, "Heart rate [bpm]")
    _draw_stress_graph_on_pdf(pdf, samples, 310, 580, 240, 90)
    pdf.drawString(310, 675, "Stress index [0–100]")

    pdf.showPage()
    pdf.save()
    show_pdf_preview(path)
    messagebox.showinfo("Report Saved", f"Current snapshot PDF:\n{path}")

def report_overall():
    if not ensure_data():
        return
    samples = session.samples
    hrs = [s.hr for s in samples]
    stresses = [s.stress for s in samples]

    path = _pdf_path("Overall")
    pdf = canvas.Canvas(path, pagesize=A4)
    _write_header(pdf, "Driver Bio – Overall Session")

    y = 760
    _section_title(pdf, "Session Summary", y)
    pdf.setFont("Helvetica", 11)
    y -= 20
    pdf.drawString(40, y, f"Duration       : {format_time_str(session.get_duration())}"); y -= 16
    pdf.drawString(40, y, f"Samples        : {len(samples)}"); y -= 22
    pdf.drawString(40, y, f"HR avg / min / max   : {sum(hrs)/len(hrs):.1f} / {min(hrs):.1f} / {max(hrs):.1f}"); y -= 16
    pdf.drawString(40, y, f"Stress avg / max     : {sum(stresses)/len(stresses):.1f} / {max(stresses):.1f}")

    _section_title(pdf, "Full‑Session Trends", 690)
    _draw_hr_graph_on_pdf(pdf, samples, 40, 560, 240, 110)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(40, 675, "Heart rate vs time")

    _draw_stress_graph_on_pdf(pdf, samples, 310, 560, 240, 110)
    pdf.drawString(310, 675, "Stress vs time")

    pdf.showPage()
    pdf.save()
    show_pdf_preview(path)
    messagebox.showinfo("Report Saved", f"Overall session PDF:\n{path}")

def report_time_window():
    if not ensure_data():
        return
    duration = session.get_duration()
    msg = f"Enter start,end seconds within 0–{duration:.1f}"
    ans = simpledialog.askstring("Time Window", msg)
    if not ans:
        return
    try:
        a, b = ans.split(",")
        t1, t2 = float(a), float(b)
        if t1 > t2:
            t1, t2 = t2, t1
    except Exception:
        messagebox.showerror("Format Error", "Use: start,end")
        return

    subset = session.filter_by_time(t1, t2)
    if not subset:
        messagebox.showwarning("No Data", "No samples in that window.")
        return

    hrs = [s.hr for s in subset]
    stresses = [s.stress for s in subset]

    path = _pdf_path("Window")
    pdf = canvas.Canvas(path, pagesize=A4)
    _write_header(pdf, "Driver Bio – Time‑Window Analysis")

    y = 760
    _section_title(pdf, "Window Summary", y)
    pdf.setFont("Helvetica", 11)
    y -= 20
    pdf.drawString(40, y, f"Window        : {t1:.1f} – {t2:.1f} s"); y -= 16
    pdf.drawString(40, y, f"Samples       : {len(subset)}"); y -= 22
    pdf.drawString(40, y, f"HR avg / min / max   : {sum(hrs)/len(hrs):.1f} / {min(hrs):.1f} / {max(hrs):.1f}"); y -= 16
    pdf.drawString(40, y, f"Stress avg / max     : {sum(stresses)/len(stresses):.1f} / {max(stresses):.1f}")

    _section_title(pdf, "Window Trends", 690)
    _draw_hr_graph_on_pdf(pdf, subset, 40, 560, 240, 110)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(40, 675, "Heart rate (window)")

    _draw_stress_graph_on_pdf(pdf, subset, 310, 560, 240, 110)
    pdf.drawString(310, 675, "Stress (window)")

    pdf.showPage()
    pdf.save()
    show_pdf_preview(path)
    messagebox.showinfo("Report Saved", f"Window PDF:\n{path}")

# ============================================================
# ALARM PANEL SAVE
# ============================================================
def save_alarm_cfg():
    try:
        ALARM_CFG["HR"]["threshold"] = float(ent_hr_thr.get())
        ALARM_CFG["STRESS"]["threshold"] = float(ent_stress_thr.get())
        messagebox.showinfo("Alarms", "Alarm thresholds saved.")
    except ValueError:
        messagebox.showerror("Alarms", "Thresholds must be numeric.")

# ============================================================
# TKINTER UI LAYOUT
# ============================================================
root = tk.Tk()
root.title("GARUDA – Driver Bio Telemetry")
root.geometry("1200x650")
root.configure(bg="#0B1020")

# Header
header = tk.Frame(root, bg="#171F33", height=60)
header.pack(fill="x")
header.pack_propagate(False)

tk.Label(
    header,
    text="GARUDA – Driver Bio Telemetry",
    font=("Arial", 16, "bold"),
    fg="#FFE44C",
    bg="#171F33",
).pack(side="left", padx=20)

btn_back = tk.Button(
    header, text="⬅ Back", font=("Arial", 10, "bold"),
    bg="#444B6F", fg="white", padx=15, pady=5,
    command=go_back
)
btn_back.pack(side="right", padx=10)

btn_pause = tk.Button(
    header, text="⏸ Pause", font=("Arial", 10, "bold"),
    bg="#c23030", fg="white", padx=15, pady=5,
    command=toggle_pause
)
btn_pause.pack(side="right", padx=10)

btn_sim = tk.Button(
    header, text="SIM ON", font=("Arial", 10, "bold"),
    bg="#2a8f2a", fg="white", padx=15, pady=5,
    command=toggle_sim
)
btn_sim.pack(side="right", padx=10)

# Main split frame
main = tk.Frame(root, bg="#0B1020")
main.pack(fill="both", expand=True, padx=10, pady=10)

# LEFT: graphs and PDF preview
left = tk.Frame(main, bg="#0B1020")
left.pack(side="left", fill="both", expand=True, padx=(0, 10))

tk.Label(left, text="ECG (simulated)", fg="#A9B4D8", bg="#0B1020",
         font=("Arial", 10, "bold")).pack(anchor="w")
canvas_ecg = tk.Canvas(left, bg="#050A18", height=180, highlightthickness=0)
canvas_ecg.pack(fill="x", pady=(0, 10))

tk.Label(left, text="Respiration", fg="#A9B4D8", bg="#0B1020",
         font=("Arial", 10, "bold")).pack(anchor="w")
canvas_resp = tk.Canvas(left, bg="#050A18", height=120, highlightthickness=0)
canvas_resp.pack(fill="x", pady=(0, 10))

tk.Label(left, text="Heart Rate Trend", fg="#A9B4D8", bg="#0B1020",
         font=("Arial", 10, "bold")).pack(anchor="w")
canvas_hr = tk.Canvas(left, bg="#050A18", height=120, highlightthickness=0)
canvas_hr.pack(fill="x")

preview_label = tk.Label(left, bg="#0B1020", fg="#A9B4D8",
                         text="Last PDF: None", anchor="w")
preview_label.pack(fill="x", pady=(8, 0))

# RIGHT: numeric tiles, reports, alarms
right = tk.Frame(main, bg="#0B1020")
right.pack(side="left", fill="y")

# Big BPM tile
bpm_tile = tk.Frame(right, bg="#101522", width=260, height=150,
                    highlightthickness=1, highlightbackground="#30374F")
bpm_tile.pack(pady=(0, 10))
bpm_tile.pack_propagate(False)

lbl_bpm_big = tk.Label(
    bpm_tile, text="0", font=("Arial", 48, "bold"),
    fg="#FF3333", bg="#101522"
)
lbl_bpm_big.pack(expand=True)

lbl_bpm_text = tk.Label(
    bpm_tile, text="BPM", font=("Arial", 16, "bold"),
    fg="#FFFFFF", bg="#101522"
)
lbl_bpm_text.pack(pady=(0, 5))

# Small info tiles
info = tk.Frame(right, bg="#0B1020")
info.pack(fill="x", pady=(5, 10))

def make_tile(parent, title):
    frame = tk.Frame(parent, bg="#171F33", width=120, height=70)
    frame.pack(side="left", padx=5)
    frame.pack_propagate(False)
    tk.Label(frame, text=title, font=("Arial", 9),
             fg="#A9B4D8", bg="#171F33").pack()
    val = tk.Label(frame, text="0", font=("Arial", 14, "bold"),
                   fg="#00E1FF", bg="#171F33")
    val.pack(expand=True)
    return val

lbl_stress_val = make_tile(info, "Stress Index")
lbl_duration_val = make_tile(info, "Session Time")

# Report buttons
report_frame = tk.LabelFrame(
    right, text="Reports", bg="#0B1020", fg="#FFFFFF",
    font=("Arial", 11, "bold")
)
report_frame.pack(fill="x", pady=(10, 0))

btn_rep_current = tk.Button(
    report_frame, text="Current", font=("Arial", 10, "bold"),
    bg="#00E1FF", fg="#050815", padx=12, pady=5,
    command=report_current
)
btn_rep_current.pack(fill="x", padx=10, pady=4)

btn_rep_overall = tk.Button(
    report_frame, text="Overall Session", font=("Arial", 10, "bold"),
    bg="#00BBD4", fg="#050815", padx=12, pady=5,
    command=report_overall
)
btn_rep_overall.pack(fill="x", padx=10, pady=4)

btn_rep_window = tk.Button(
    report_frame, text="Specific Time Window", font=("Arial", 10, "bold"),
    bg="#0088CC", fg="#050815", padx=12, pady=5,
    command=report_time_window
)
btn_rep_window.pack(fill="x", padx=10, pady=4)

# Alarm configuration frame
alarm_frame = tk.LabelFrame(
    right, text="Alarms", bg="#0B1020", fg="#FFFFFF",
    font=("Arial", 11, "bold")
)
alarm_frame.pack(fill="x", pady=(10, 0), padx=2)

# HR row
row_hr = tk.Frame(alarm_frame, bg="#0B1020")
row_hr.pack(fill="x", pady=3)
var_hr_enable = tk.BooleanVar(value=ALARM_CFG["HR"]["enabled"])
chk_hr = tk.Checkbutton(
    row_hr, text="HR >", variable=var_hr_enable,
    bg="#0B1020", fg="#FF5555", selectcolor="#0B1020",
    activebackground="#0B1020", activeforeground="#FF5555"
)
chk_hr.pack(side="left")
ent_hr_thr = tk.Entry(row_hr, width=6)
ent_hr_thr.insert(0, str(ALARM_CFG["HR"]["threshold"]))
ent_hr_thr.pack(side="left", padx=5)
tk.Label(row_hr, text="bpm", bg="#0B1020", fg="#A9B4D8").pack(side="left")

# Stress row
row_stress = tk.Frame(alarm_frame, bg="#0B1020")
row_stress.pack(fill="x", pady=3)
var_stress_enable = tk.BooleanVar(value=ALARM_CFG["STRESS"]["enabled"])
chk_stress = tk.Checkbutton(
    row_stress, text="Stress >", variable=var_stress_enable,
    bg="#0B1020", fg="#FFCC00", selectcolor="#0B1020",
    activebackground="#0B1020", activeforeground="#FFCC00"
)
chk_stress.pack(side="left")
ent_stress_thr = tk.Entry(row_stress, width=6)
ent_stress_thr.insert(0, str(ALARM_CFG["STRESS"]["threshold"]))
ent_stress_thr.pack(side="left", padx=5)
tk.Label(row_stress, text="index", bg="#0B1020", fg="#A9B4D8").pack(side="left")

btn_save_alarm = tk.Button(
    alarm_frame, text="Save Alarms", font=("Arial", 9, "bold"),
    bg="#00E1FF", fg="#050815", command=save_alarm_cfg
)
btn_save_alarm.pack(fill="x", padx=8, pady=6)

# ============================================================
# CLEANUP
# ============================================================
def on_close():
    global running
    running = False
    root.destroy()

root.protocol("WM_DELETE_WINDOW", on_close)

# Start simulator thread
sim_thread = threading.Thread(target=simulate_stream, daemon=True)
sim_thread.start()

root.mainloop()
