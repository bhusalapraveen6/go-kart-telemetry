import tkinter as tk
from tkinter import ttk
import json
import os
import winsound

BG_MAIN   = "#0B1020"
BG_PANEL  = "#171F33"
TEXT_MAIN = "#FFFFFF"
ACCENT    = "#00E1FF"

CONFIG_FILE = "config_alarm.json"


def create_settings_window():
    win = tk.Tk()
    win.title("GARUDA Settings")
    win.configure(bg=BG_MAIN)
    win.geometry("900x550")

    title = tk.Label(
        win, text="GARUDA SETTINGS",
        font=("Arial", 20, "bold"),
        fg=ACCENT, bg=BG_MAIN
    )
    title.pack(pady=10)

    main_frame = tk.Frame(win, bg=BG_MAIN)
    main_frame.pack(fill="both", expand=True, padx=20, pady=10)

    # ====== LEFT: Alarm thresholds ======
    alarms_frame = tk.LabelFrame(
        main_frame, text="Parameter Alarms",
        font=("Arial", 12, "bold"),
        fg=TEXT_MAIN, bg=BG_PANEL, bd=2, padx=10, pady=10
    )
    alarms_frame.pack(side="left", fill="both", expand=True, padx=(0, 10))

    mute_var = tk.IntVar(value=0)

    # try to load previous config if exists
    default_cfg = {
        "eng": {"enabled": 1, "threshold": 110.0},
        "brk": {"enabled": 1, "threshold": 250.0},
        "tyre": {"enabled": 1, "threshold": 90.0},
        "co": {"enabled": 1, "threshold": 50.0},
        "rpm": {"enabled": 1, "threshold": 8500.0},
        "spd": {"enabled": 1, "threshold": 80.0},
        "mute": 0,
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                loaded = json.load(f)
            # merge with defaults
            for key in default_cfg:
                if key in loaded:
                    default_cfg[key] = loaded[key]
        except Exception:
            pass

    mute_var.set(default_cfg.get("mute", 0))

    def add_alarm_row(parent, label_text, key, unit):
        row = tk.Frame(parent, bg=BG_PANEL)
        row.pack(fill="x", pady=4)

        cfg = default_cfg.get(key, {"enabled": 1, "threshold": 0})

        var_enable = tk.IntVar(value=int(cfg.get("enabled", 1)))
        chk = tk.Checkbutton(
            row, text=label_text,
            variable=var_enable,
            font=("Arial", 11),
            bg=BG_PANEL, fg=TEXT_MAIN,
            activebackground=BG_PANEL,
            activeforeground=TEXT_MAIN,
            selectcolor=BG_PANEL
        )
        chk.pack(side="left")

        tk.Label(
            row, text="Threshold:",
            font=("Arial", 10),
            bg=BG_PANEL, fg=TEXT_MAIN
        ).pack(side="left", padx=(10, 2))

        entry = tk.Entry(
            row, width=8,
            font=("Arial", 10)
        )
        entry.insert(0, str(cfg.get("threshold", "")))
        entry.pack(side="left")

        tk.Label(
            row, text=unit,
            font=("Arial", 9),
            bg=BG_PANEL, fg="#AAAAAA"
        ).pack(side="left", padx=(4, 0))

        return var_enable, entry

    eng_alarm  = add_alarm_row(alarms_frame, "Engine Temp Alarm", "eng", "°C")
    brk_alarm  = add_alarm_row(alarms_frame, "Brake Temp Alarm", "brk", "°C")
    tyre_alarm = add_alarm_row(alarms_frame, "Tyre Temp Alarm", "tyre", "°C")
    co_alarm   = add_alarm_row(alarms_frame, "CO Alarm", "co", "ppm")
    rpm_alarm  = add_alarm_row(alarms_frame, "RPM Alarm", "rpm", "rpm")
    spd_alarm  = add_alarm_row(alarms_frame, "Speed Alarm", "spd", "km/h")

    # Mute + Test
    bottom_alarm = tk.Frame(alarms_frame, bg=BG_PANEL)
    bottom_alarm.pack(fill="x", pady=(10, 0))

    mute_chk = tk.Checkbutton(
        bottom_alarm, text="Mute all alarms",
        variable=mute_var,
        font=("Arial", 10),
        bg=BG_PANEL, fg=TEXT_MAIN,
        activebackground=BG_PANEL,
        activeforeground=TEXT_MAIN,
        selectcolor=BG_PANEL
    )
    mute_chk.pack(side="left")

    def test_alarm():
        if mute_var.get() == 1:
            return
        # simple test beep using current mute state
        try:
            winsound.Beep(1000, 200)
            winsound.Beep(1200, 200)
        except Exception as e:
            print("Test alarm error:", e)

    btn_test = tk.Button(
        bottom_alarm, text="Test Alarm",
        font=("Arial", 10, "bold"),
        bg=ACCENT, fg=BG_MAIN,
        padx=10, pady=4,
        command=test_alarm
    )
    btn_test.pack(side="right")

    # ====== RIGHT: Maintenance schedule ======
    maint_frame = tk.LabelFrame(
        main_frame, text="Maintenance Schedule",
        font=("Arial", 12, "bold"),
        fg=TEXT_MAIN, bg=BG_PANEL, bd=2, padx=10, pady=10
    )
    maint_frame.pack(side="left", fill="both", expand=True)

    def add_maintenance_row(parent, label_text, default_km, default_hr):
        row = tk.Frame(parent, bg=BG_PANEL)
        row.pack(fill="x", pady=5)

        tk.Label(
            row, text=label_text,
            font=("Arial", 11, "bold"),
            bg=BG_PANEL, fg=TEXT_MAIN
        ).grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 2))

        tk.Label(row, text="Every", bg=BG_PANEL, fg=TEXT_MAIN,
                 font=("Arial", 10)).grid(row=1, column=0, sticky="w")

        km_entry = tk.Entry(row, width=6, font=("Arial", 10))
        km_entry.insert(0, str(default_km))
        km_entry.grid(row=1, column=1, padx=(2, 2))
        tk.Label(row, text="km or", bg=BG_PANEL, fg="#AAAAAA",
                 font=("Arial", 9)).grid(row=1, column=2, sticky="w")

        hr_entry = tk.Entry(row, width=4, font=("Arial", 10))
        hr_entry.insert(0, str(default_hr))
        hr_entry.grid(row=1, column=3, padx=(2, 4))
        tk.Label(row, text="hrs", bg=BG_PANEL, fg="#AAAAAA",
                 font=("Arial", 9)).grid(row=1, column=4, sticky="w")

        done_var = tk.IntVar(value=0)
        chk_done = tk.Checkbutton(
            row, text="Task done / reset",
            variable=done_var,
            bg=BG_PANEL, fg=TEXT_MAIN,
            activebackground=BG_PANEL,
            activeforeground=TEXT_MAIN,
            selectcolor=BG_PANEL,
            font=("Arial", 9)
        )
        chk_done.grid(row=2, column=0, columnspan=5, sticky="w", pady=(2, 0))

        return km_entry, hr_entry, done_var

    oil_task      = add_maintenance_row(maint_frame, "Engine Oil Change",          300, 10)
    brake_task    = add_maintenance_row(maint_frame, "Brake Pad Inspection",       200, 8)
    tyre_task     = add_maintenance_row(maint_frame, "Tyre Rotation / Check",      150, 6)
    chain_task    = add_maintenance_row(maint_frame, "Chain / Sprocket Service",   250, 10)
    coolant_task  = add_maintenance_row(maint_frame, "Coolant Check / Flush",      400, 15)
    filter_task   = add_maintenance_row(maint_frame, "Air / Fuel Filter Change",   300, 12)

    # ====== Bottom buttons ======
    btn_frame = tk.Frame(win, bg=BG_MAIN)
    btn_frame.pack(fill="x", pady=10)

    def on_save():
        cfg = {
            "eng": {
                "enabled": eng_alarm[0].get(),
                "threshold": float(eng_alarm[1].get() or 0),
            },
            "brk": {
                "enabled": brk_alarm[0].get(),
                "threshold": float(brk_alarm[1].get() or 0),
            },
            "tyre": {
                "enabled": tyre_alarm[0].get(),
                "threshold": float(tyre_alarm[1].get() or 0),
            },
            "co": {
                "enabled": co_alarm[0].get(),
                "threshold": float(co_alarm[1].get() or 0),
            },
            "rpm": {
                "enabled": rpm_alarm[0].get(),
                "threshold": float(rpm_alarm[1].get() or 0),
            },
            "spd": {
                "enabled": spd_alarm[0].get(),
                "threshold": float(spd_alarm[1].get() or 0),
            },
            "mute": mute_var.get(),
            # you can later add maintenance to this dict as well
        }

        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(cfg, f, indent=2)
            print("Settings saved to", CONFIG_FILE)
        except Exception as e:
            print("Save error:", e)

        win.destroy()

    btn_save = tk.Button(
        btn_frame, text="Save & Close",
        font=("Arial", 12, "bold"),
        bg=ACCENT, fg=BG_MAIN,
        padx=20, pady=8,
        command=on_save
    )
    btn_save.pack()

    win.mainloop()


if __name__ == "__main__":
    create_settings_window()
