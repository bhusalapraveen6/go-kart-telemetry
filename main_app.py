import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
import subprocess
import sys
import os


# ---- NEW IMPORT FOR REPORT WINDOW ----
try:
    from kart_report import ReportGenerator
except ImportError:
    ReportGenerator = None


BG        = "#050711"
PANEL     = "#111826"
ACCENT    = "#00B7FF"
TEXT_MAIN = "#F5F5F5"
TEXT_SUB  = "#C8C8C8"


# Base telemetry folder (handles normal run and PyInstaller exe)
if getattr(sys, "frozen", False):
    # Running from bundled exe -> use the folder containing the exe
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # Running from .py source -> use this file's folder
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# Master Excel and reports folder (adjust path if you keep Excel elsewhere)
SESSIONS_DIR   = os.path.join(BASE_DIR, "sessions")
MASTER_EXCEL   = os.path.join(SESSIONS_DIR, "recorded_data.xlsx")
REPORT_FOLDER  = os.path.join(SESSIONS_DIR, "reports")


# Ensure folders exist
os.makedirs(SESSIONS_DIR, exist_ok=True)
os.makedirs(REPORT_FOLDER, exist_ok=True)


class KartApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GARUDA 2.0 Telemetry Suite")
        self.geometry("1200x700")
        self.configure(bg=BG)

        self.logo_image = None

        self.container = tk.Frame(self, bg=BG)
        self.container.pack(fill="both", expand=True)
        self.container.rowconfigure(0, weight=1)
        self.container.columnconfigure(0, weight=1)

        self.frames = {}
        for F in (WelcomeScreen, HomeScreen):
            frame = F(parent=self.container, controller=self)
            self.frames[F.__name__] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        self.show_frame("WelcomeScreen")

    def show_frame(self, name):
        frame = self.frames[name]
        frame.tkraise()


class WelcomeScreen(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG)
        self.controller = controller

        main = tk.Frame(self, bg=BG)
        main.pack(fill="both", expand=True)
        main.rowconfigure(0, weight=1)
        main.rowconfigure(1, weight=3)
        main.rowconfigure(2, weight=1)
        main.columnconfigure(0, weight=1)

        top = tk.Frame(main, bg=BG)
        top.grid(row=0, column=0, sticky="nsew")
        center = tk.Frame(main, bg=BG)
        center.grid(row=1, column=0, sticky="nsew")
        bottom = tk.Frame(main, bg=BG)
        bottom.grid(row=2, column=0, sticky="nsew")

        tk.Label(
            top,
            text="GARUDA 2.0 Telemetry Suite",
            font=("Segoe UI", 30, "bold"),
            fg=ACCENT, bg=BG
        ).pack(pady=(30, 5))

        tk.Label(
            top,
            text="Live Performance  •  Health Monitoring  •  Fuel & Emissions Insight",
            font=("Segoe UI", 13),
            fg=TEXT_SUB, bg=BG
        ).pack(pady=(0, 20))

        logo_panel = tk.Frame(center, bg=PANEL, bd=0, relief="ridge")
        logo_panel.pack(pady=10, ipadx=40, ipady=20, expand=True)

        try:
            img = Image.open("image.jpg")
            img = img.resize((320, 320), Image.LANCZOS)
            controller.logo_image = ImageTk.PhotoImage(img)
            logo_label = tk.Label(logo_panel, image=controller.logo_image, bg=PANEL)
            logo_label.pack()
        except Exception:
            tk.Label(
                logo_panel,
                text="(Logo image not found)",
                font=("Segoe UI", 14, "italic"),
                fg="#888888", bg=PANEL,
                width=30, height=10
            ).pack()

        tk.Label(
            bottom,
            text=(
                "Welcome to the GARUDA 2.0 control center.\n"
                "Use this suite to watch your kart like a professional race team – "
                "live telemetry, health checks and eco‑performance."
            ),
            font=("Segoe UI", 11),
            fg=TEXT_MAIN, bg=BG,
            justify="center"
        ).pack(pady=10)

        style = ttk.Style(self)
        style.configure("Start.TButton", font=("Segoe UI", 12, "bold"), padding=10)

        ttk.Button(
            bottom,
            text="ENTER GARUDA CONTROL",
            style="Start.TButton",
            command=lambda: controller.show_frame("HomeScreen")
        ).pack(pady=(5, 20))


class HomeScreen(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, bg=BG)
        self.controller = controller

        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)

        # Top bar
        top = tk.Frame(self, bg=BG)
        top.grid(row=0, column=0, sticky="nsew", padx=20, pady=(20, 5))

        tk.Label(
            top,
            text="GARUDA 2.0 – Telemetry Control Center",
            font=("Segoe UI", 24, "bold"),
            fg=ACCENT, bg=BG
        ).pack(side="left")

        tk.Label(
            top,
            text="Monitor • Analyze • Protect",
            font=("Segoe UI", 11),
            fg=TEXT_SUB, bg=BG
        ).pack(side="right")

        # Middle section
        middle = tk.Frame(self, bg=BG)
        middle.grid(row=1, column=0, sticky="nsew", padx=20, pady=10)
        middle.columnconfigure(0, weight=1)
        middle.columnconfigure(1, weight=1)
        middle.rowconfigure(0, weight=1)

        left = tk.Frame(middle, bg=PANEL, bd=1, relief="solid")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=5)

        tk.Label(
            left, text="Team & Kart",
            font=("Segoe UI", 15, "bold"),
            fg=TEXT_MAIN, bg=PANEL
        ).pack(anchor="w", padx=15, pady=(12, 4))

        info_text = (
            "Team: GARUDA 2.0\n"
            "Event: APEC 2026\n"
            "Engine: 160 cc 4‑stroke\n"
            "Focus: Reliability • Fuel • Emissions\n"
            "Innovation: Live Telemetry + Health Dashboard"
        )
        tk.Label(
            left, text=info_text,
            font=("Segoe UI", 11),
            fg=TEXT_SUB, bg=PANEL,
            justify="left"
        ).pack(anchor="w", padx=15, pady=(0, 10))

        right = tk.Frame(middle, bg=PANEL, bd=1, relief="solid")
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=5)

        tk.Label(
            right, text="Last Session Snapshot",
            font=("Segoe UI", 15, "bold"),
            fg=TEXT_MAIN, bg=PANEL
        ).pack(anchor="w", padx=15, pady=(12, 4))

        stats_text = (
            "Best Lap: 00:00.000\n"
            "Max Speed: 0 km/h\n"
            "Max Engine Temp: 0 °C\n"
            "Avg Emissions Index: 0\n"
            "Last Run: –"
        )
        self.stats_label = tk.Label(
            right, text=stats_text,
            font=("Segoe UI", 11),
            fg=TEXT_SUB, bg=PANEL,
            justify="left"
        )
        self.stats_label.pack(anchor="w", padx=15, pady=(0, 10))

        # Button strip
        buttons = tk.Frame(self, bg=BG)
        buttons.grid(row=2, column=0, pady=10)

        style = ttk.Style(self)
        style.configure("Home.TButton", font=("Segoe UI", 11, "bold"), padding=9)

        ttk.Button(
            buttons, text="▶  Live Telemetry",
            style="Home.TButton",
            width=22,
            command=self.open_live
        ).grid(row=0, column=0, padx=10, pady=5)

        ttk.Button(
            buttons, text="📂  Session History",
            style="Home.TButton",
            width=22,
            command=self.open_history
        ).grid(row=0, column=1, padx=10, pady=5)

        ttk.Button(
            buttons, text="📊  Generate Report",
            style="Home.TButton",
            width=22,
            command=self.open_report
        ).grid(row=0, column=2, padx=10, pady=5)

        # Bio Telemetry button (tk.Button so colors/text are reliable)
        bio_btn = tk.Button(
            buttons,
            text="🧬  Bio Telemetry",
            font=("Segoe UI", 11, "bold"),
            bg="#00C853",       # green
            fg="#FFFFFF",       # white text
            activebackground="#00E676",
            activeforeground="#FFFFFF",
            relief="raised",
            bd=2,
            padx=15,
            pady=6,
            command=self.open_bio_telemetry
        )
        bio_btn.grid(row=1, column=0, padx=10, pady=5)

        ttk.Button(
            buttons, text="⚙  Settings",
            style="Home.TButton",
            width=22,
            command=self.open_settings
        ).grid(row=1, column=1, padx=10, pady=5)

        ttk.Button(
            self, text="← Back to Welcome",
            style="Home.TButton",
            command=lambda: controller.show_frame("WelcomeScreen")
        ).grid(row=3, column=0, pady=(0, 5))

        # Status bar
        status = tk.Frame(self, bg=PANEL)
        status.grid(row=4, column=0, sticky="ew")
        self.conn_label = tk.Label(
            status, text="COM5: status unknown",
            font=("Segoe UI", 9),
            fg="#7CFF7C", bg=PANEL
        )
        self.conn_label.pack(side="left", padx=10, pady=3)

        self.last_status = tk.Label(
            status, text="Last session: –",
            font=("Segoe UI", 9),
            fg=TEXT_SUB, bg=PANEL
        )
        self.last_status.pack(side="right", padx=10, pady=3)

    # ---------- helper used by live/settings ----------
    def _run_if_exists(self, filename_py, filename_exe, nice_name):
        try:
            # Use exe when frozen, .py when running from source
            if getattr(sys, "frozen", False):
                target = filename_exe      # e.g. "GARUDA_Dashboard.exe"
            else:
                target = filename_py       # e.g. "kart_dashboard.py"

            path = os.path.join(BASE_DIR, target)
            if not os.path.exists(path):
                messagebox.showinfo(
                    f"{nice_name} not available",
                    f"{target} has not been created yet.\n"
                    f"Create {target} in:\n{BASE_DIR}"
                )
                return

            if target.lower().endswith(".exe"):
                # Child app is an exe
                subprocess.Popen([path])
            else:
                # Child app is a .py file
                subprocess.Popen([sys.executable, path])
        except Exception as e:
            messagebox.showerror("Error", f"Could not open {nice_name}:\n{str(e)}")

    def open_live(self):
        self._run_if_exists("kart_dashboard.py", "GARUDA_Dashboard.exe", "Live Telemetry")

    def open_history(self):
        """Open the reports folder (session history) in the OS file manager."""
        folder = REPORT_FOLDER
        if not os.path.exists(folder):
            os.makedirs(folder, exist_ok=True)

        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            messagebox.showerror("Error", f"Could not open Session History:\n{e}")

    def open_report(self):
        # If you prefer the separate EXE, use dual helper:
        # self._run_if_exists("kart_report.py", "GARUDA_Report.exe", "Report")
        # If you want to keep the in-process ReportGenerator, leave as is:
        if ReportGenerator is None:
            messagebox.showerror(
                "Report Generator",
                "kart_report.py not found or could not be imported.\n"
                "Make sure kart_report.py is in the same folder."
            )
            return
        ReportGenerator(snapshot=None)

    def open_settings(self):
        self._run_if_exists("kart_settings.py", "GARUDA_Settings.exe", "Settings")

    # ---------- new bio telemetry opener ----------
    def open_bio_telemetry(self):
        """Launch the bio telemetry form."""
        self._run_if_exists("bio_telemetry.py", "GARUDA_Bio.exe", "Bio Telemetry")


if __name__ == "__main__":
    app = KartApp()
    app.mainloop()
