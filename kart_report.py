import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkcalendar import DateEntry
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.colors import HexColor
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.lib import colors
from openpyxl import load_workbook
import os


BG        = "#050711"
PANEL     = "#111826"
ACCENT    = "#00B7FF"
TEXT_MAIN = "#F5F5F5"
TEXT_SUB  = "#C8C8C8"

COLOR_ACCENT   = "#00B7FF"
COLOR_SUCCESS  = "#00CC44"
COLOR_WARNING  = "#FFAA00"

MASTER_EXCEL = r"C:\Users\achiwiza.aneel.com\Desktop\TELEMETRY\sessions\recorded_data.xlsx"


class ReportGenerator(tk.Toplevel):
    def __init__(self, master=None, snapshot=None):
        super().__init__(master)
        self.snapshot = snapshot

        self.title("GARUDA 2.0 – Session Report Generator")
        self.configure(bg=BG)
        self.geometry("900x750")

        # report type: 1 = current status, 2 = overall, 3 = specific time
        self.report_type = tk.IntVar(value=1)
        self.specific_datetime_var = tk.StringVar(
            value=datetime.now().strftime("%Y-%m-%d %H:00")
        )

        self.build_layout()
        self.load_excel_totals()

    # ======================================================================
    # UI LAYOUT
    # ======================================================================
    def build_layout(self):
        # --- TOP HEADER ---
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=20, pady=(20, 10))

        title = tk.Label(
            header,
            text="GARUDA 2.0 – Session Report Generator",
            font=("Segoe UI", 22, "bold"),
            fg=COLOR_ACCENT, bg=BG
        )
        title.pack(anchor="w")

        subtitle = tk.Label(
            header,
            text="Generate PDF reports from your telemetry data",
            font=("Segoe UI", 10),
            fg=TEXT_SUB, bg=BG
        )
        subtitle.pack(anchor="w", pady=(0, 5))

        # --- REPORT TYPE SELECTION ---
        type_frame = tk.LabelFrame(
            self, text="Report Type",
            font=("Segoe UI", 11, "bold"),
            fg=TEXT_MAIN, bg=PANEL
        )
        type_frame.pack(fill="x", padx=20, pady=(0, 10))

        tk.Radiobutton(
            type_frame, text="Current Status (live snapshot)",
            variable=self.report_type, value=1,
            font=("Segoe UI", 10),
            fg=TEXT_MAIN, bg=PANEL, selectcolor=PANEL,
            activebackground=PANEL, activeforeground=TEXT_MAIN
        ).pack(side="left", padx=10, pady=5)

        tk.Radiobutton(
            type_frame, text="Overall History (since first run)",
            variable=self.report_type, value=2,
            font=("Segoe UI", 10),
            fg=TEXT_MAIN, bg=PANEL, selectcolor=PANEL,
            activebackground=PANEL, activeforeground=TEXT_MAIN
        ).pack(side="left", padx=10, pady=5)

        tk.Radiobutton(
            type_frame, text="Specific Time / Day",
            variable=self.report_type, value=3,
            font=("Segoe UI", 10),
            fg=TEXT_MAIN, bg=PANEL, selectcolor=PANEL,
            activebackground=PANEL, activeforeground=TEXT_MAIN
        ).pack(side="left", padx=10, pady=5)

        tk.Label(
            type_frame, text="Time (YYYY-MM-DD HH:MM):",
            font=("Segoe UI", 9), fg=TEXT_SUB, bg=PANEL
        ).pack(side="left", padx=(20, 2))

        self.specific_datetime_entry = tk.Entry(
            type_frame, textvariable=self.specific_datetime_var,
            font=("Segoe UI", 9, "bold"), width=18,
            bg="#0A3A4A", fg=COLOR_ACCENT, bd=2, relief="solid"
        )
        self.specific_datetime_entry.pack(side="left", padx=(0, 10), pady=5)

        # --- MAIN CONTENT ---
        main = tk.Frame(self, bg=BG)
        main.pack(fill="both", expand=True, padx=20, pady=10)

        # Left: Input Fields with SCROLLBAR
        left_outer = tk.Frame(main, bg=PANEL, bd=1, relief="solid")
        left_outer.pack(side="left", fill="both", expand=True, padx=(0, 10))

        tk.Label(
            left_outer, text="Session Information",
            font=("Segoe UI", 13, "bold"),
            fg=TEXT_MAIN, bg=PANEL
        ).pack(anchor="w", padx=15, pady=(12, 8))

        canvas_frame = tk.Frame(left_outer, bg=PANEL)
        canvas_frame.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        self.form_canvas = tk.Canvas(canvas_frame, bg=PANEL, highlightthickness=0, height=400)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.form_canvas.yview)

        self.scrollable_frame = tk.Frame(self.form_canvas, bg=PANEL)
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.form_canvas.configure(scrollregion=self.form_canvas.bbox("all"))
        )

        self.form_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.form_canvas.configure(yscrollcommand=scrollbar.set)

        self.form_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.form_canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.form_canvas.bind_all("<Button-4>", self._on_mousewheel)
        self.form_canvas.bind_all("<Button-5>", self._on_mousewheel)

        form_frame = self.scrollable_frame

        # --- DateEntry STYLE FIX (visible colors on dark bg) ---
        style = ttk.Style(self)
        style.theme_use('clam')  # makes DateEntry styling work reliably[web:83]
        style.configure(
            'my.DateEntry',
            fieldbackground="#1A1A2E",   # entry field bg
            background="#111826",        # dropdown calendar border/bg
            foreground=TEXT_MAIN,        # entry text color
            arrowcolor=COLOR_ACCENT,
            bordercolor="#333333",
            darkcolor="#000000",
            lightcolor="#333333",
            insertcolor=TEXT_MAIN,
            selectbackground=ACCENT,
            selectforeground="#000000",
        )
        # Calendar day colors (avoid invisible days)[web:84]
        style.map('my.DateEntry', foreground=[('readonly', TEXT_MAIN)])

        # Session Date
        tk.Label(
            form_frame, text="Session Date:", font=("Segoe UI", 10, "bold"),
            fg=COLOR_ACCENT, bg=PANEL
        ).pack(anchor="w", pady=(0, 2))
        self.date_var = tk.StringVar()
        self.date_entry = DateEntry(
            form_frame,
            style='my.DateEntry',          # <-- use custom style
            textvariable=self.date_var,
            date_pattern="yyyy-mm-dd",
            background="#111826",
            foreground=TEXT_MAIN,
            borderwidth=2,
            headersbackground="#111826",
            headersforeground=TEXT_MAIN,
            normalbackground="#1A1A2E",
            normalforeground=TEXT_MAIN,
            weekendbackground="#22263A",
            weekendforeground=TEXT_MAIN,
            othermonthbackground="#15192A",
            othermonthforeground="#888888",
            selectbackground=ACCENT,
            selectforeground="#000000",
        )
        self.date_entry.set_date(datetime.now().date())
        self.date_entry.pack(anchor="w", pady=(0, 10), fill="x")

        # Track Name
        tk.Label(form_frame, text="Track Name:", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.track_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.track_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Best Lap Time
        tk.Label(form_frame, text="Best Lap Time (mm:ss.ms):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.best_lap_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.best_lap_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Max Speed
        tk.Label(form_frame, text="Max Speed (km/h):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.speed_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.speed_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Max Engine Temp
        tk.Label(form_frame, text="Max Engine Temp (°C):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.engine_temp_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.engine_temp_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Max Brake Temp
        tk.Label(form_frame, text="Max Brake Temp (°C):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.brake_temp_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.brake_temp_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Max Tyre Temp
        tk.Label(form_frame, text="Max Tyre Temp (°C):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.tyre_temp_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.tyre_temp_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Max CO
        tk.Label(form_frame, text="Max CO (ppm):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.co_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.co_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Total Laps
        tk.Label(form_frame, text="Total Laps (this session or range):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.laps_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.laps_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Total Distance
        tk.Label(form_frame, text="Total Distance (km):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.distance_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.distance_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Overall mileage / runtime
        tk.Label(form_frame, text="Overall Mileage (km):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.overall_mileage_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.overall_mileage_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        tk.Label(form_frame, text="Overall Engine Run Time (hh:mm:ss):", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.overall_runtime_var = tk.StringVar(value="")
        tk.Entry(form_frame, textvariable=self.overall_runtime_var,
                 font=("Segoe UI", 10), bg="#1A1A2E", fg=TEXT_MAIN,
                 bd=1, relief="solid").pack(anchor="w", pady=(0, 10), fill="x")

        # Notes
        tk.Label(form_frame, text="Notes / Comments:", font=("Segoe UI", 10),
                 fg=TEXT_SUB, bg=PANEL).pack(anchor="w", pady=(0, 2))
        self.notes_text = tk.Text(form_frame, font=("Segoe UI", 10),
                                  bg="#1A1A2E", fg=TEXT_MAIN, height=4,
                                  bd=1, relief="solid")
        self.notes_text.pack(anchor="w", pady=(0, 10), fill="x")

        # Right: Preview
        right = tk.Frame(main, bg=PANEL, bd=1, relief="solid")
        right.pack(side="right", fill="both", expand=True)

        tk.Label(
            right, text="Preview",
            font=("Segoe UI", 13, "bold"),
            fg=TEXT_MAIN, bg=PANEL
        ).pack(anchor="w", padx=15, pady=(12, 8))

        preview_frame = tk.Frame(right, bg="#1A1A2E", bd=1, relief="sunken")
        preview_frame.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        self.preview_text = tk.Text(preview_frame, font=("Courier New", 9),
                                    bg="#1A1A2E", fg="#00DD44", height=20, width=45)
        self.preview_text.pack(fill="both", expand=True, padx=5, pady=5)

        self.update_preview()

        # --- BOTTOM BUTTONS ---
        buttons = tk.Frame(self, bg=BG)
        buttons.pack(fill="x", padx=20, pady=(0, 20))

        style_btn = ttk.Style(self)
        style_btn.configure("Gen.TButton", font=("Segoe UI", 11, "bold"), padding=10)

        ttk.Button(
            buttons, text="📄  Generate PDF",
            style="Gen.TButton",
            command=self.generate_pdf
        ).pack(side="left", padx=(0, 10))

        ttk.Button(
            buttons, text="👁  Preview",
            style="Gen.TButton",
            command=self.update_preview
        ).pack(side="left", padx=5)

        ttk.Button(
            buttons, text="🔄  Reset",
            style="Gen.TButton",
            command=self.reset_form
        ).pack(side="left", padx=5)

        ttk.Button(
            buttons, text="✕  Close",
            style="Gen.TButton",
            command=self.destroy
        ).pack(side="right")

    # ======================================================================
    # LOAD EXCEL TOTALS (SUM ALL ROWS, PROPER TIME FORMAT)
    # ======================================================================
    def load_excel_totals(self):
        if not os.path.exists(MASTER_EXCEL):
            print("DEBUG: MASTER_EXCEL not found")
            return

        try:
            wb = load_workbook(MASTER_EXCEL, data_only=True)
            ws = wb.active

            total_mileage = 0.0
            total_engine_time_s = 0.0

            for row in ws.iter_rows(min_row=2, values_only=True):
                if row[0] is None:
                    break

                if len(row) > 12 and row[12] is not None:
                    try:
                        total_mileage += float(row[12])
                    except (ValueError, TypeError):
                        pass

                if len(row) > 16 and row[16] is not None:
                    try:
                        total_engine_time_s += float(row[16])
                    except (ValueError, TypeError):
                        pass

            if total_mileage:
                self.overall_mileage_var.set(f"{total_mileage:.2f}")

            if total_engine_time_s > 0:
                hours = int(total_engine_time_s // 3600)
                minutes = int((total_engine_time_s % 3600) // 60)
                seconds = int(total_engine_time_s % 60)
                self.overall_runtime_var.set(f"{hours:02d}:{minutes:02d}:{seconds:02d}")

            wb.close()
        except Exception as e:
            print(f"Excel load error: {e}")

    # ======================================================================
    # HELPERS
    # ======================================================================
    def _on_mousewheel(self, event):
        if event.num == 5 or event.delta < 0:
            self.form_canvas.yview_scroll(1, "units")
        elif event.num == 4 or event.delta > 0:
            self.form_canvas.yview_scroll(-1, "units")

    def update_preview(self):
        notes_text = self.notes_text.get("1.0", "end-1c")

        if self.report_type.get() == 1:
            rtype = "CURRENT STATUS REPORT (LIVE SNAPSHOT)"
            extra_line = ""
        elif self.report_type.get() == 2:
            rtype = "OVERALL HISTORY REPORT"
            extra_line = (
                f"Overall Mileage: {self.overall_mileage_var.get()} km\n"
                f"Overall Engine Run Time: {self.overall_runtime_var.get()} (hh:mm:ss)\n"
            )
        else:
            rtype = "SPECIFIC TIME REPORT"
            extra_line = f"Requested Time: {self.specific_datetime_var.get()}\n"

        preview = f"""
═══════════════════════════════════════════
        GARUDA 2.0 SESSION REPORT
═══════════════════════════════════════════


{rtype}
─────────────────────────────────────────


Session Date:        {self.date_var.get()}
Track Name:          {self.track_var.get()}


FUNDAMENTAL READINGS
─────────────────────────────────────────
Max Speed:           {self.speed_var.get()} km/h
Best Lap Time:       {self.best_lap_var.get()}
Max Engine Temp:     {self.engine_temp_var.get()}°C
Max Brake Temp:      {self.brake_temp_var.get()}°C
Max Tyre Temp:       {self.tyre_temp_var.get()}°C
Max CO (ppm):        {self.co_var.get()} ppm
Total Laps:          {self.laps_var.get()}
Total Distance:      {self.distance_var.get()} km


{extra_line if extra_line else ""}NOTES
─────────────────────────────────────────
{notes_text}


═══════════════════════════════════════════
Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
"""
        self.preview_text.config(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", preview)
        self.preview_text.config(state="disabled")

    def reset_form(self):
        self.report_type.set(1)
        self.specific_datetime_var.set(datetime.now().strftime("%Y-%m-%d %H:00"))
        self.track_var.set("")
        self.best_lap_var.set("")
        self.speed_var.set("")
        self.engine_temp_var.set("")
        self.brake_temp_var.set("")
        self.tyre_temp_var.set("")
        self.co_var.set("")
        self.laps_var.set("")
        self.distance_var.set("")
        self.load_excel_totals()
        self.notes_text.delete("1.0", "end")
        self.update_preview()

    # ======================================================================
    # EXCEL DATA LOADING HELPERS
    # ======================================================================
    def load_overall_history_data(self):
        speeds = []
        eng_temps = []

        if not os.path.exists(MASTER_EXCEL):
            messagebox.showwarning(
                "Excel missing",
                "No Excel data file found.\nRun a telemetry session first."
            )
            return speeds, eng_temps

        try:
            wb = load_workbook(MASTER_EXCEL, data_only=True)
            ws = wb.active

            laps_total = 0
            total_distance = 0.0
            max_brake = 0.0
            max_tyre = 0.0
            max_co = 0.0
            max_speed = 0.0
            max_eng = 0.0

            for row in ws.iter_rows(min_row=2, values_only=True):
                ts = row[0]
                if ts is None:
                    break

                lap_no      = int(row[1] or 0)
                max_sp      = float(row[4] or 0)
                avg_eng     = float(row[5] or 0)
                avg_brake   = float(row[6] or 0)
                avg_tyreL   = float(row[7] or 0)
                avg_tyreR   = float(row[8] or 0)
                avg_co      = float(row[11] or 0)
                lap_dist_km = float(row[12] or 0)

                speeds.append(max_sp)
                eng_temps.append(avg_eng)

                laps_total = max(laps_total, lap_no)
                total_distance += lap_dist_km
                max_speed = max(max_speed, max_sp)
                max_eng = max(max_eng, avg_eng)
                max_brake = max(max_brake, avg_brake)
                max_tyre = max(max_tyre, avg_tyreL, avg_tyreR)
                max_co = max(max_co, avg_co)

            wb.close()

            self.speed_var.set(f"{max_speed:.1f}" if max_speed else "")
            self.engine_temp_var.set(f"{max_eng:.1f}" if max_eng else "")
            self.brake_temp_var.set(f"{max_brake:.1f}" if max_brake else "")
            self.tyre_temp_var.set(f"{max_tyre:.1f}" if max_tyre else "")
            self.co_var.set(f"{max_co:.1f}" if max_co else "")
            self.laps_var.set(str(laps_total) if laps_total else "")
            self.distance_var.set(f"{total_distance:.2f}" if total_distance else "")

            self.update_preview()
            return speeds, eng_temps

        except Exception as e:
            messagebox.showerror("Excel Error", f"Could not load Excel:\n{e}")
            return speeds, eng_temps

    def load_specific_time_data(self, target_dt):
        speeds = []
        eng_temps = []

        if not os.path.exists(MASTER_EXCEL):
            messagebox.showwarning(
                "Excel missing",
                "No Excel data file found.\nRun a telemetry session first."
            )
            return speeds, eng_temps

        try:
            wb = load_workbook(MASTER_EXCEL, data_only=True)
            ws = wb.active

            total_distance = 0.0
            max_brake = 0.0
            max_tyre = 0.0
            max_co = 0.0

            sum_speed = 0.0
            sum_eng = 0.0
            sum_brake = 0.0
            sum_tyre = 0.0
            sum_co = 0.0
            hour_lap_count = 0

            for row in ws.iter_rows(min_row=2, values_only=True):
                ts = row[0]
                if ts is None:
                    continue

                if isinstance(ts, datetime):
                    ts_dt = ts
                else:
                    try:
                        ts_dt = datetime.strptime(str(ts), "%Y-%m-%d %H:%M:%S")
                    except ValueError:
                        ts_dt = None

                if not (ts_dt and
                        ts_dt.year == target_dt.year and
                        ts_dt.month == target_dt.month and
                        ts_dt.day == target_dt.day and
                        ts_dt.hour == target_dt.hour):
                    continue

                lap_no      = int(row[1] or 0)
                max_sp      = float(row[4] or 0)
                avg_eng     = float(row[5] or 0)
                avg_brake   = float(row[6] or 0)
                avg_tyreL   = float(row[7] or 0)
                avg_tyreR   = float(row[8] or 0)
                avg_co      = float(row[11] or 0)
                lap_dist_km = float(row[12] or 0)

                speeds.append(max_sp)
                eng_temps.append(avg_eng)
                total_distance += lap_dist_km
                max_brake = max(max_brake, avg_brake)
                max_tyre = max(max_tyre, avg_tyreL, avg_tyreR)
                max_co = max(max_co, avg_co)

                sum_speed += max_sp
                sum_eng += avg_eng
                sum_brake += avg_brake
                sum_tyre += max(avg_tyreL, avg_tyreR)
                sum_co += avg_co
                hour_lap_count += 1

            wb.close()

            if not speeds:
                messagebox.showwarning(
                    "No data",
                    "No telemetry found for that hour.\n"
                    "Check the time or run more laps."
                )
                return speeds, eng_temps

            if hour_lap_count > 0:
                avg_speed_hour = sum_speed / hour_lap_count
                avg_eng_hour = sum_eng / hour_lap_count
                avg_brake_hour = sum_brake / hour_lap_count
                avg_tyre_hour = sum_tyre / hour_lap_count
                avg_co_hour = sum_co / hour_lap_count

                self.speed_var.set(f"{avg_speed_hour:.1f}")
                self.engine_temp_var.set(f"{avg_eng_hour:.1f}")
                self.brake_temp_var.set(f"{avg_brake_hour:.1f}")
                self.tyre_temp_var.set(f"{avg_tyre_hour:.1f}")
                self.co_var.set(f"{avg_co_hour:.1f}")
                self.laps_var.set(str(hour_lap_count))
                self.distance_var.set(f"{total_distance:.2f}")

                self.update_preview()

            return speeds, eng_temps

        except Exception as e:
            messagebox.showerror("Excel Error", f"Could not load Excel:\n{e}")
            return speeds, eng_temps

    # ======================================================================
    # PDF GENERATION
    # ======================================================================
    def generate_pdf(self):
        try:
            filename = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
                initialfile=f"GARUDA_Report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            )
            if not filename:
                return

            notes = self.notes_text.get("1.0", "end-1c")
            speeds = []
            eng_temps = []

            # DATA SOURCE SWITCH
            if self.report_type.get() == 1:
                if self.snapshot is not None:
                    ok = messagebox.askyesno(
                        "Capture Live Snapshot?",
                        "This report will capture the most recent telemetry frame:\n"
                        "- Speed, engine, brake, tyre temperatures\n"
                        "- CO, current lap number\n\n"
                        "These values will be frozen into the PDF.\n\nContinue?"
                    )
                    if not ok:
                        return

                    snap = self.snapshot
                    self.speed_var.set(f"{snap.speed:.1f}")
                    self.engine_temp_var.set(f"{snap.eng_temp:.1f}")
                    self.brake_temp_var.set(f"{snap.brake_temp:.1f}")
                    self.tyre_temp_var.set(f"{max(snap.tyreL, snap.tyreR):.1f}")
                    self.co_var.set(f"{snap.co:.0f}")
                    self.laps_var.set(str(snap.lap))

                    speeds = [snap.speed]
                    eng_temps = [snap.eng_temp]
                else:
                    try:
                        if self.speed_var.get():
                            speeds = [float(self.speed_var.get())]
                        if self.engine_temp_var.get():
                            eng_temps = [float(self.engine_temp_var.get())]
                    except ValueError:
                        speeds = []
                        eng_temps = []

            elif self.report_type.get() == 2:
                speeds, eng_temps = self.load_overall_history_data()
                if not speeds:
                    return

            elif self.report_type.get() == 3:
                try:
                    target_dt = datetime.strptime(
                        self.specific_datetime_var.get(),
                        "%Y-%m-%d %H:%M"
                    )
                except ValueError:
                    messagebox.showerror(
                        "Invalid Time Format",
                        "Please use format: YYYY-MM-DD HH:MM"
                    )
                    return

                speeds, eng_temps = self.load_specific_time_data(target_dt)
                if not speeds:
                    return

            doc = SimpleDocTemplate(
                filename, pagesize=A4,
                leftMargin=1 * cm, rightMargin=1 * cm,
                topMargin=1 * cm, bottomMargin=1 * cm
            )

            styles = getSampleStyleSheet()
            story = []

            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=24,
                textColor=HexColor("#00B7FF"),
                spaceAfter=6,
                alignment=1
            )
            story.append(Paragraph("GARUDA 2.0 SESSION REPORT", title_style))
            story.append(Spacer(1, 0.3 * cm))

            if self.report_type.get() == 1:
                subtitle_text = "Current Status – Live Telemetry Snapshot"
            elif self.report_type.get() == 2:
                subtitle_text = "Overall History – Cumulative Usage Summary"
            else:
                subtitle_text = f"Specific Time – Telemetry Around {self.specific_datetime_var.get()}"

            subtitle_style = ParagraphStyle(
                'CustomSubtitle',
                parent=styles['Normal'],
                fontSize=10,
                textColor=HexColor("#666666"),
                alignment=1,
                spaceAfter=12
            )
            story.append(Paragraph(subtitle_text, subtitle_style))
            story.append(Spacer(1, 0.2 * cm))

            info_title = ParagraphStyle(
                'SectionTitle',
                parent=styles['Heading2'],
                fontSize=14,
                textColor=HexColor("#00B7FF"),
                spaceAfter=8,
                spaceBefore=8
            )
            story.append(Paragraph("SESSION INFORMATION", info_title))

            session_data = [
                ["Date:", Paragraph(f"<font color='#00B7FF'>{self.date_var.get()}</font>", styles["Normal"])],
                ["Track Name:", Paragraph(self.track_var.get() or "-", styles["Normal"])],
                ["Report Generated:", Paragraph(
                    f"<font color='#00B7FF'>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</font>",
                    styles["Normal"]
                )]
            ]
            if self.report_type.get() == 3:
                session_data.append([
                    "Requested Time:",
                    Paragraph(f"<font color='#00B7FF'>{self.specific_datetime_var.get()}</font>", styles["Normal"])
                ])

            session_table = Table(session_data, colWidths=[3 * cm, 10 * cm])
            session_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (0, -1), HexColor("#111826")),
                ('TEXTCOLOR', (0, 0), (-1, -1), HexColor("#F5F5F5")),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('GRID', (0, 0), (-1, -1), 1, HexColor("#333333")),
            ]))
            story.append(session_table)
            story.append(Spacer(1, 0.3 * cm))

            story.append(Paragraph("FUNDAMENTAL READINGS", info_title))

            readings_data = [
                ["Parameter", "Value"],
                ["Max Speed", f"{self.speed_var.get()} km/h"],
                ["Best Lap Time", self.best_lap_var.get()],
                ["Max Engine Temp", f"{self.engine_temp_var.get()}°C"],
                ["Max Brake Temp", f"{self.brake_temp_var.get()}°C"],
                ["Max Tyre Temp", f"{self.tyre_temp_var.get()}°C"],
                ["Max CO", f"{self.co_var.get()} ppm"],
                ["Total Laps", self.laps_var.get()],
                ["Total Distance", f"{self.distance_var.get()} km"],
            ]
            if self.report_type.get() == 2:
                readings_data.append(["Overall Mileage", f"{self.overall_mileage_var.get()} km"])
                readings_data.append(["Overall Engine Run Time", f"{self.overall_runtime_var.get()} (hh:mm:ss)"])

            readings_table = Table(readings_data, colWidths=[5 * cm, 5 * cm])
            readings_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), HexColor("#00B7FF")),
                ('TEXTCOLOR', (0, 0), (-1, 0), HexColor("#050711")),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('GRID', (0, 0), (-1, -1), 1, HexColor("#333333")),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [HexColor("#F0F0F0"), HexColor("#FFFFFF")]),
            ]))
            story.append(readings_table)
            story.append(Spacer(1, 0.3 * cm))

            if speeds and len(speeds) >= 1:
                try:
                    story.append(Paragraph("SPEED ANALYSIS (per lap)", info_title))
                    chart_speeds = speeds[:15]

                    drawing = Drawing(500, 250)
                    chart = VerticalBarChart()
                    chart.x = 50
                    chart.y = 40
                    chart.height = 150
                    chart.width = 400

                    chart.data = [chart_speeds]

                    chart.valueAxis.valueMin = 0
                    chart.valueAxis.valueMax = max(chart_speeds) * 1.2 if max(chart_speeds) > 0 else 10
                    chart.valueAxis.valueStep = max(5, int(max(chart_speeds) / 5)) if max(chart_speeds) > 0 else 5
                    chart.valueAxis.labels.fontSize = 8

                    labels = [f"L{i + 1}" for i in range(len(chart_speeds))]
                    chart.categoryAxis.categoryNames = labels
                    chart.categoryAxis.labels.fontSize = 8
                    chart.categoryAxis.labels.boxAnchor = 'ne'
                    chart.categoryAxis.labels.angle = 45
                    chart.categoryAxis.labels.dy = -12

                    chart.bars.fillColor = colors.HexColor("#00B7FF")

                    drawing.add(chart)
                    story.append(drawing)
                    story.append(Spacer(1, 0.3 * cm))
                except Exception as e:
                    messagebox.showwarning("Chart Warning", f"Speed chart failed: {e}")

            if eng_temps and len(eng_temps) >= 1:
                try:
                    story.append(Paragraph("THERMAL ANALYSIS (engine temp per lap)", info_title))
                    chart_eng = eng_temps[:15]

                    drawing = Drawing(500, 250)
                    chart = VerticalBarChart()
                    chart.x = 50
                    chart.y = 40
                    chart.height = 150
                    chart.width = 400

                    chart.data = [chart_eng]

                    chart.valueAxis.valueMin = 0
                    chart.valueAxis.valueMax = max(chart_eng) * 1.2 if max(chart_eng) > 0 else 10
                    chart.valueAxis.valueStep = max(5, int(max(chart_eng) / 5)) if max(chart_eng) > 0 else 5
                    chart.valueAxis.labels.fontSize = 8

                    labels = [f"L{i + 1}" for i in range(len(chart_eng))]
                    chart.categoryAxis.categoryNames = labels
                    chart.categoryAxis.labels.fontSize = 8
                    chart.categoryAxis.labels.boxAnchor = 'ne'
                    chart.categoryAxis.labels.angle = 45
                    chart.categoryAxis.labels.dy = -12

                    chart.bars.fillColor = colors.HexColor("#FF6B6B")

                    drawing.add(chart)
                    story.append(drawing)
                    story.append(Spacer(1, 0.3 * cm))
                except Exception as e:
                    messagebox.showwarning("Chart Warning", f"Engine temp chart failed: {e}")

            story.append(Paragraph("NOTES & COMMENTS", info_title))
            notes_style = ParagraphStyle(
                'Notes',
                parent=styles['Normal'],
                fontSize=10,
                textColor=HexColor("#333333"),
                spaceAfter=12
            )
            story.append(Paragraph(notes or "No notes provided.", notes_style))

            story.append(Spacer(1, 0.5 * cm))
            footer_style = ParagraphStyle(
                'Footer',
                parent=styles['Normal'],
                fontSize=8,
                textColor=HexColor("#999999"),
                alignment=1
            )
            story.append(Paragraph(
                "GARUDA 2.0 Telemetry Suite | Live Performance Monitoring",
                footer_style
            ))

            doc.build(story)

            messagebox.showinfo(
                "Success",
                f"PDF report generated successfully!\n\nSaved to:\n{filename}"
            )

            try:
                os.startfile(filename) if os.name == 'nt' else os.system(f"open '{filename}'")
            except Exception:
                pass

        except Exception as e:
            messagebox.showerror("Error", f"Failed to generate PDF:\n{str(e)}")
