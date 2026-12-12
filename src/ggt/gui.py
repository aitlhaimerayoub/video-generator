"""GeoGlobeTales Video Factory - desktop dashboard.

Studio mode: any topic (geography, history, mystery, documentary, science, storytelling) in English, French
or Arabic, Shorts / TikTok / Reels / YouTube. Classic mode: the original English map documentary pipeline.
Everything runs locally; nothing is uploaded anywhere.
"""

import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox

from ggt import config, deps
from ggt.pipeline import STAGES
from ggt import studio, voices

BG = "#0b1220"
PANEL = "#111b2e"
PANEL2 = "#16233b"
FG = "#e8edf5"
DIM = "#8b9ab3"
GOLD = "#f6ba48"
TEAL = "#48c4d6"
RED = "#e86056"
GREEN = "#6cc070"
LINE = "#26354f"

EXAMPLES = [
    "Egypt: How the Nile Shaped a Nation",
    "Why Chile Is So Long and Thin",
    "Morocco vs Algeria: Two Neighbours Compared",
    "Why Almost Nobody Lives in Mongolia",
    "How Switzerland's Mountains Made It Rich",
    "Why Russia Is So Big",
]


EXAMPLES += [
    "Le mystère du Triangle des Bermudes",
    "يوسف بن تاشفين ومعركة الزلاقة",
    "How did Apollo 11 land on the Moon?",
    "L'histoire vraie de l'expédition Franklin",
]
SDURATIONS = {"30 seconds": 30, "60 seconds": 60, "90 seconds": 90, "3 minutes": 180, "5 minutes": 300, "10 minutes": 600}
STYLES = [
    "Cinematic Documentary",
    "Historical Documentary",
    "Mystery & Suspense",
    "Investigative Documentary",
    "Educational Explainer",
    "Geographic Exploration",
    "Animated Map Documentary",
    "Realistic Storytelling",
    "Motion Graphics",
    "Dark Cinematic Storytelling",
]
SCRIPT_MODES = {
    "Automatically generate script": "auto",
    "Generate script from research": "auto",
    "User-provided script": "user",
    "Improve existing script": "improve",
}
LANG_CODE = {"Auto": "auto", "English": "en", "Français": "fr", "العربية": "ar"}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GeoGlobeTales Video Factory")
        self.geometry("1280x800")
        self.minsize(1100, 700)
        self.configure(bg=BG)
        try:
            self.iconbitmap(str(config.ASSETS / "app.ico"))
        except Exception:
            pass
        self.q = queue.Queue()
        self.worker = None
        self.cancel_event = threading.Event()
        self._last_progress = 0.0
        self.project_dir = None
        self.video_path = None
        self._img_refs = []
        self.t_start = None
        self._style()
        self._build()
        self.after(100, self._poll)
        self.after(400, self._startup_check)

    # ------------------------------------------------------------------ look & feel
    def _style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=BG, foreground=FG, fieldbackground=PANEL2, font=("Segoe UI", 10))
        st.configure("Panel.TFrame", background=PANEL)
        st.configure("TLabel", background=PANEL, foreground=FG)
        st.configure("Dim.TLabel", background=PANEL, foreground=DIM, font=("Segoe UI", 9))
        st.configure("H1.TLabel", background=BG, foreground=FG, font=("Segoe UI Semibold", 20))
        st.configure("Sub.TLabel", background=BG, foreground=DIM, font=("Segoe UI", 10))
        st.configure("H2.TLabel", background=PANEL, foreground=GOLD, font=("Segoe UI Semibold", 11))
        # dark comboboxes everywhere (the selected text must not turn into a white highlight)
        st.configure(
            "TCombobox",
            fieldbackground=PANEL,
            background=PANEL,
            foreground=FG,
            arrowcolor=GOLD,
            bordercolor=LINE,
            lightcolor=PANEL,
            darkcolor=PANEL,
            selectbackground=PANEL,
            selectforeground=FG,
            padding=(6, 4),
            arrowsize=14,
        )
        st.map(
            "TCombobox",
            fieldbackground=[("readonly", PANEL), ("disabled", PANEL)],
            foreground=[("readonly", FG), ("disabled", DIM)],
            selectbackground=[("readonly", PANEL), ("focus", PANEL)],
            selectforeground=[("readonly", FG), ("focus", FG)],
            background=[("active", "#21324f"), ("readonly", PANEL)],
            bordercolor=[("focus", GOLD), ("active", "#3b5078")],
            arrowcolor=[("active", "#ffd27a")],
        )
        st.configure(
            "Vertical.TScrollbar",
            background=PANEL2,
            troughcolor=BG,
            bordercolor=BG,
            arrowcolor=DIM,
            lightcolor=PANEL2,
            darkcolor=PANEL2,
            gripcount=0,
            arrowsize=12,
        )
        st.map("Vertical.TScrollbar", background=[("active", "#2b3d5e")])
        st.configure("Big.TLabel", background=PANEL, foreground=GOLD, font=("Segoe UI Semibold", 26))
        st.configure("Step.TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 10))
        st.configure("Go.TButton", background=GOLD, foreground="#1a1200", font=("Segoe UI Semibold", 13), padding=(10, 12), borderwidth=0)
        st.map("Go.TButton", background=[("active", "#ffd27a"), ("disabled", "#5b5140")])
        st.configure("Soft.TButton", background=PANEL2, foreground=FG, padding=(8, 6), borderwidth=0)
        st.map("Soft.TButton", background=[("active", "#21324f"), ("disabled", PANEL)], foreground=[("disabled", DIM)])
        st.configure("TCheckbutton", background=PANEL, foreground=FG)
        st.map("TCheckbutton", background=[("active", PANEL)])
        st.configure(
            "Horizontal.TProgressbar",
            troughcolor=PANEL2,
            background=GOLD,
            bordercolor=PANEL2,
            lightcolor=GOLD,
            darkcolor=GOLD,
            thickness=10,
        )
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", "#2b3d5e")
        self.option_add("*TCombobox*Listbox.selectForeground", GOLD)
        self.option_add("*TCombobox*Listbox.font", ("Segoe UI", 10))

    def _build(self):
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=22, pady=(14, 4))
        logo = tk.Canvas(head, width=46, height=46, bg=BG, highlightthickness=0)
        logo.create_oval(3, 3, 43, 43, outline=GOLD, width=3)
        logo.create_arc(10, 3, 36, 43, start=90, extent=180, style="arc", outline=TEAL, width=2)
        logo.create_line(5, 23, 41, 23, fill=TEAL, width=2)
        logo.create_polygon(19, 15, 19, 31, 32, 23, fill=GOLD)
        logo.pack(side="left", padx=(0, 12))
        tbox = tk.Frame(head, bg=BG)
        tbox.pack(side="left")
        ttk.Label(tbox, text="GeoGlobeTales Video Factory", style="H1.TLabel").pack(anchor="w")
        ttk.Label(
            tbox, text="Documentary & storytelling studio  ·  100% local & free  ·  English · Français · العربية", style="Sub.TLabel"
        ).pack(anchor="w")
        ttk.Button(head, text="⚙  Check dependencies", style="Soft.TButton", command=self._deps_dialog).pack(side="right")
        tk.Frame(self, bg=LINE, height=1).pack(fill="x", padx=22, pady=(8, 0))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=10)
        body.columnconfigure(0, weight=0, minsize=390)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # ---------------- left: inputs + statuses (scrollable)
        outer = ttk.Frame(body, style="Panel.TFrame")
        outer.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        canvas = tk.Canvas(outer, bg=PANEL, highlightthickness=0, width=460)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        left = ttk.Frame(canvas, style="Panel.TFrame", padding=(16, 12))
        left.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=left, anchor="nw", width=448)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / 120), "units"))
        self._left = left
        self._rows = {}

        def section(parent, title):
            ttk.Label(parent, text=title, style="H2.TLabel").pack(anchor="w", pady=(14, 4))
            f = tk.Frame(parent, bg=PANEL2, padx=10, pady=8)
            f.pack(fill="x")
            f.columnconfigure(1, weight=1)
            return f

        def combo(f, row, label, attr, values, default, width=26):
            l = tk.Label(f, text=label, bg=PANEL2, fg=DIM, font=("Segoe UI", 9))
            l.grid(row=row, column=0, sticky="w", pady=3)
            cb = ttk.Combobox(f, values=values, state="readonly", width=width)
            cb.set(default)
            cb.grid(row=row, column=1, sticky="ew", pady=3, padx=(10, 0))
            setattr(self, attr, cb)
            self._rows[attr] = (l, cb)
            return cb

        ttk.Label(left, text="VIDEO TOPIC", style="H2.TLabel").pack(anchor="w")
        self.topic = tk.Text(
            left, height=3, wrap="word", bg=PANEL2, fg=FG, insertbackground=FG, relief="flat", font=("Segoe UI", 12), padx=8, pady=6
        )
        self.topic.pack(fill="x", pady=(6, 2))
        self.topic.insert("1.0", EXAMPLES[0])
        ex = ttk.Label(
            left, text="Any topic, question, story or place - English, français or العربية.  Examples ▾", style="Dim.TLabel", cursor="hand2"
        )
        ex.pack(anchor="w")
        ex.bind("<Button-1>", self._examples_menu)
        eng = tk.Frame(left, bg=PANEL)
        eng.pack(fill="x", pady=(10, 0))
        self.engine = tk.StringVar(value="studio")
        for val, txt in (("studio", "★ Studio  (any topic · EN/FR/AR)"), ("classic", "Classic geography (English maps)")):
            tk.Radiobutton(
                eng,
                text=txt,
                value=val,
                variable=self.engine,
                command=self._engine_changed,
                indicatoron=False,
                bg=PANEL2,
                fg=FG,
                selectcolor="#2b3d5e",
                activebackground="#21324f",
                activeforeground=FG,
                relief="flat",
                padx=10,
                pady=6,
                font=("Segoe UI Semibold", 9),
            ).pack(side="left", expand=True, fill="x", padx=(0, 4))

        # ---- studio sections
        self.studio_box = tk.Frame(left, bg=PANEL)
        self.studio_box.pack(fill="x")
        c = section(self.studio_box, "1 · CONTENT")
        combo(
            c,
            0,
            "Category",
            "category",
            [
                "Auto Detect",
                "Geography",
                "History",
                "Mystery",
                "True Stories",
                "Science",
                "Technology",
                "Business",
                "Education",
                "Documentary",
                "Storytelling",
                "Custom",
            ],
            "Auto Detect",
        )
        combo(c, 1, "Language", "lang", ["Auto", "English", "Français", "العربية"], "Auto")
        combo(
            c,
            2,
            "Production",
            "prod",
            [
                "Hybrid Automatic (recommended)",
                "VOX-inspired Documentary",
                "Creative Motion Graphics",
                "Cinematic Documentary",
                "Animated Explainer",
                "Classic Studio (photos only)",
            ],
            "Hybrid Automatic (recommended)",
        )
        combo(c, 3, "Intensity", "intensity", ["Minimal", "Professional", "Highly Dynamic", "Cinematic Premium"], "Professional")
        combo(c, 4, "Mood & music", "style", ["Auto"] + STYLES, "Auto")
        combo(c, 5, "Script", "smode", list(SCRIPT_MODES), "Automatically generate script")
        self.fiction = tk.BooleanVar(value=False)
        tk.Checkbutton(
            c,
            text="This is FICTION (labelled in the video)",
            variable=self.fiction,
            bg=PANEL2,
            fg=FG,
            selectcolor=PANEL,
            activebackground=PANEL2,
            activeforeground=FG,
        ).grid(row=6, column=0, columnspan=2, sticky="w")
        ttk.Button(c, text="✎  Write / paste my own script…", style="Soft.TButton", command=self._edit_script).grid(
            row=7, column=0, columnspan=2, sticky="ew", pady=(4, 0)
        )

        f = section(self.studio_box, "2 · FORMAT & LENGTH")
        combo(f, 0, "Format", "sfmt", list(studio.FORMATS) + ["Custom resolution…"], "YouTube Shorts 9:16")
        self.sfmt.bind("<<ComboboxSelected>>", lambda e: self._format_changed())
        self.custom_size = None
        tk.Label(f, text="Duration", bg=PANEL2, fg=DIM, font=("Segoe UI", 9)).grid(row=1, column=0, sticky="w", pady=3)
        dur = tk.Frame(f, bg=PANEL2)
        dur.grid(row=1, column=1, sticky="w", padx=(10, 0))
        self.dur_min = tk.IntVar(value=1)
        self.dur_sec = tk.IntVar(value=0)
        spin_kw = dict(
            bg=PANEL,
            fg=FG,
            buttonbackground=PANEL2,
            insertbackground=FG,
            relief="flat",
            justify="center",
            font=("Segoe UI Semibold", 12),
            width=3,
            command=self._duration_changed,
        )
        self.min_spin = tk.Spinbox(dur, from_=0, to=20, textvariable=self.dur_min, **spin_kw)
        self.min_spin.pack(side="left")
        tk.Label(dur, text=" min ", bg=PANEL2, fg=FG).pack(side="left")
        self.sec_spin = tk.Spinbox(dur, from_=0, to=55, increment=5, textvariable=self.dur_sec, **spin_kw)
        self.sec_spin.pack(side="left")
        tk.Label(dur, text=" s", bg=PANEL2, fg=FG).pack(side="left")
        for w in (self.min_spin, self.sec_spin):
            w.bind("<KeyRelease>", lambda e: self._duration_changed())
            w.bind("<FocusOut>", lambda e: self._duration_changed())
        chips = tk.Frame(f, bg=PANEL2)
        chips.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        for lab, secs in (("0:30", 30), ("1:00", 60), ("1:30", 90), ("3:00", 180), ("5:00", 300), ("8:00", 480), ("10:00", 600)):
            tk.Button(
                chips,
                text=lab,
                command=lambda v=secs: self._set_duration(v),
                bg=PANEL,
                fg=FG,
                relief="flat",
                activebackground="#21324f",
                activeforeground=FG,
                padx=6,
                pady=2,
                font=("Segoe UI", 9),
            ).pack(side="left", padx=(0, 4))
        self.dur_info = tk.Label(f, text="", bg=PANEL2, fg=TEAL, font=("Segoe UI", 9), justify="left")
        self.dur_info.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

        v = section(self.studio_box, "3 · VOICE")
        combo(
            v,
            0,
            "Narration",
            "snarr",
            ["Automatic voice (matches language)", "No narration (I record my voice)"],
            "Automatic voice (matches language)",
        )
        combo(v, 1, "Voice", "svoice", ["Auto"] + [x["name"] for x in voices.installed()], "Auto")
        combo(v, 2, "Gender", "gender", ["Any", "Male", "Female"], "Any")
        combo(v, 3, "Speed", "speed", ["0.85x", "0.9x", "1.0x", "1.1x", "1.2x"], "1.0x")
        self.voice_info = tk.Label(v, text="", bg=PANEL2, fg=TEAL, font=("Segoe UI", 9), justify="left", wraplength=400)
        self.voice_info.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        vb = tk.Frame(v, bg=PANEL2)
        vb.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Button(vb, text="🔊 Preview voice", style="Soft.TButton", command=self._preview_voice).pack(side="left", expand=True, fill="x")
        ttk.Button(vb, text="⬇ Install voice…", style="Soft.TButton", command=self._install_voice_menu).pack(
            side="left", expand=True, fill="x", padx=(6, 0)
        )

        a = section(self.studio_box, "4 · ADVANCED")
        combo(a, 0, "Subtitles", "subpos", ["Lower safe area", "Lower-middle", "Very low (no app UI)"], "Lower safe area")
        self.music_on = tk.BooleanVar(value=True)
        self.sfx_on = tk.BooleanVar(value=True)
        for i, (txt, var) in enumerate((("Background music", self.music_on), ("Sound effects", self.sfx_on))):
            tk.Checkbutton(
                a, text=txt, variable=var, bg=PANEL2, fg=FG, selectcolor=PANEL, activebackground=PANEL2, activeforeground=FG
            ).grid(row=1, column=i, sticky="w")
        ttk.Button(a, text="🗂  Previous projects…", style="Soft.TButton", command=self._projects).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )
        self.user_script = ""

        # ---- classic sections (original pipeline, unchanged)
        self.classic = tk.Frame(left, bg=PANEL)
        k = section(self.classic, "CLASSIC GEOGRAPHY")
        combo(k, 0, "Duration", "duration", list(config.DURATIONS), "5 minutes")
        combo(k, 1, "Format", "fmt", list(config.FORMATS), list(config.FORMATS)[0])
        combo(k, 2, "Narration", "narration", ["Piper voice (automatic)", "None - I will record my own voice"], "Piper voice (automatic)")
        combo(
            k,
            3,
            "Narrator voice",
            "voice",
            config.list_voices() or ["(run setup.bat)"],
            config.DEFAULT_VOICE if config.DEFAULT_VOICE in config.list_voices() else (config.list_voices() or ["(run setup.bat)"])[0],
        )
        self.hidetail = tk.BooleanVar(value=(config.NE_DIR / "ne_10m_admin_0_countries.geojson").exists())
        tk.Checkbutton(
            k,
            text="High-detail borders (1:10m, slower)",
            variable=self.hidetail,
            bg=PANEL2,
            fg=FG,
            selectcolor=PANEL,
            activebackground=PANEL2,
            activeforeground=FG,
        ).grid(row=4, column=0, columnspan=2, sticky="w")
        self.use_llm = tk.BooleanVar(value=True)
        tk.Checkbutton(
            left,
            text="Use local AI model if installed (Ollama)",
            variable=self.use_llm,
            bg=PANEL,
            fg=DIM,
            selectcolor=PANEL2,
            activebackground=PANEL,
            activeforeground=FG,
        ).pack(anchor="w", pady=(8, 0))

        self.go = ttk.Button(left, text="▶  GENERATE VIDEO", style="Go.TButton", command=self._generate)
        self.go.pack(fill="x", pady=(12, 6))
        self.cancel_btn = ttk.Button(left, text="Cancel", style="Soft.TButton", command=self._cancel, state="disabled")
        self.cancel_btn.pack(fill="x")

        ttk.Label(left, text="PRODUCTION STATUS", style="H2.TLabel").pack(anchor="w", pady=(16, 6))
        self.status_frame = tk.Frame(left, bg=PANEL)
        self.status_frame.pack(fill="x")
        self.stage_rows = {}
        for w in (self.category, self.lang, self.snarr, self.svoice, self.gender):
            w.bind("<<ComboboxSelected>>", lambda e: self._options_changed())
        self.smode.bind("<<ComboboxSelected>>", lambda e: self._script_mode_changed())
        self.topic.bind("<KeyRelease>", lambda e: self._options_changed())
        self._engine_changed()
        self._duration_changed()

        # ---------------- right: progress, preview, log
        right = ttk.Frame(body, style="Panel.TFrame", padding=16)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(3, weight=1)
        top = ttk.Frame(right, style="Panel.TFrame")
        top.grid(row=0, column=0, sticky="ew")
        self.pct = ttk.Label(top, text="0%", style="Big.TLabel")
        self.pct.pack(side="left")
        info = ttk.Frame(top, style="Panel.TFrame")
        info.pack(side="left", padx=(14, 0), fill="x", expand=True)
        ttk.Label(info, text="PROGRESS", style="H2.TLabel").pack(anchor="w")
        self.step_lbl = ttk.Label(info, text="Ready - type a topic and press Generate.", style="Step.TLabel")
        self.step_lbl.pack(anchor="w")
        self.eta = ttk.Label(top, text="", style="Dim.TLabel")
        self.eta.pack(side="right", anchor="s")
        self.pbar = ttk.Progressbar(right, maximum=1.0, style="Horizontal.TProgressbar")
        self.pbar.grid(row=1, column=0, sticky="ew", pady=(8, 14))

        prev = ttk.Frame(right, style="Panel.TFrame")
        prev.grid(row=2, column=0, sticky="ew")
        prev.columnconfigure(0, weight=1)
        self.preview = tk.Label(
            prev,
            bg="#060b14",
            text="🎬\n\nScene previews appear here while rendering",
            fg=DIM,
            width=80,
            height=18,
            font=("Segoe UI", 11),
            justify="center",
        )
        self.preview.grid(row=0, column=0, sticky="nsew")
        side = ttk.Frame(prev, style="Panel.TFrame")
        side.grid(row=0, column=1, sticky="ns", padx=(12, 0))
        self.thumb = tk.Label(side, bg="#060b14", text="Thumbnail", fg=DIM, width=32, height=9)
        self.thumb.pack(pady=(0, 10))
        self.play_btn = ttk.Button(side, text="▶  Play final video", style="Soft.TButton", command=self._play, state="disabled")
        self.play_btn.pack(fill="x", pady=2)
        self.folder_btn = ttk.Button(side, text="📂  Open output folder", style="Soft.TButton", command=self._open_folder)
        self.folder_btn.pack(fill="x", pady=2)
        self.kit_btn = ttk.Button(
            side, text="📝  Title / description / tags", style="Soft.TButton", command=self._open_kit, state="disabled"
        )
        self.kit_btn.pack(fill="x", pady=2)
        self.script_btn = ttk.Button(
            side, text="📄  Script & fact-check", style="Soft.TButton", command=self._open_script, state="disabled"
        )
        self.script_btn.pack(fill="x", pady=2)
        ttk.Label(side, text="Videos are never uploaded\nautomatically.", style="Dim.TLabel", justify="left").pack(anchor="w", pady=(10, 0))

        ttk.Label(right, text="ACTIVITY LOG", style="H2.TLabel").grid(row=3, column=0, sticky="nw", pady=(14, 0))
        self.logbox = tk.Text(
            right,
            height=10,
            bg="#060b14",
            fg="#b9c5d8",
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
            padx=10,
            pady=8,
            highlightthickness=1,
            highlightbackground=LINE,
        )
        self.logbox.grid(row=4, column=0, sticky="nsew", pady=(4, 0))
        right.rowconfigure(4, weight=1)

    # ------------------------------------------------------------------ studio controls
    def _is_studio(self):
        return self.engine.get() == "studio"

    def _engine_changed(self):
        if self._is_studio():
            self.classic.pack_forget()
            self.studio_box.pack(fill="x", after=self._left.winfo_children()[3])
        else:
            self.studio_box.pack_forget()
            self.classic.pack(fill="x", after=self._left.winfo_children()[3])
        for w in self.status_frame.winfo_children():
            w.destroy()
        self.stage_rows = {}
        items = studio.STAGES if self._is_studio() else [(k, n) for k, n, _ in STAGES]
        for i, (key, name) in enumerate(items, 1):
            row = tk.Frame(self.status_frame, bg=PANEL)
            row.pack(fill="x", pady=1)
            dot = tk.Label(row, text="○", fg="#3a4a66", bg=PANEL, font=("Segoe UI Symbol", 11), width=2)
            dot.pack(side="left")
            tk.Label(
                row, text=f"{i:>2}. {name}" if self._is_studio() else name, bg=PANEL, fg=FG, width=24, anchor="w", font=("Segoe UI", 9)
            ).pack(side="left")
            msg = tk.Label(row, text="waiting", bg=PANEL, fg=DIM, anchor="w", font=("Segoe UI", 8), wraplength=190, justify="left")
            msg.pack(side="left", fill="x")
            self.stage_rows[key] = (dot, msg)
        self._options_changed()

    # duration -------------------------------------------------------
    def _duration_seconds(self):
        def val(var):
            try:
                return int(var.get() or 0)
            except Exception:  # noqa: BLE001 - half-typed value in the box
                return 0

        m, sec = val(self.dur_min), val(self.dur_sec)
        return max(15, min(1200, m * 60 + sec))

    def _format_changed(self):
        if self.sfmt.get().startswith("Custom"):
            from tkinter import simpledialog

            v = simpledialog.askstring(
                "Custom resolution", "Width x height in pixels (e.g. 1080x1350 or 1280x720):", initialvalue="1080x1350", parent=self
            )
            try:
                w, h = [int(x) for x in v.lower().replace(" ", "").split("x")]
                if not (320 <= w <= 3840 and 320 <= h <= 3840):
                    raise ValueError
                self.custom_size = (w - w % 2, h - h % 2)
                self._log(f"Custom resolution: {self.custom_size[0]}x{self.custom_size[1]}")
            except Exception:  # noqa: BLE001
                self.custom_size = None
                self.sfmt.set("YouTube Shorts 9:16")
        self._options_changed()

    def _set_duration(self, secs):
        self.dur_min.set(secs // 60)
        self.dur_sec.set(secs % 60)
        self._duration_changed()

    def _duration_changed(self):
        d = self._duration_seconds()
        from ggt.studio_script import WPS

        L = LANG_CODE.get(self.lang.get(), "auto")
        wps = WPS.get(L if L != "auto" else "en", 2.5)
        words = int(d * wps * (0.80 if d <= 90 else 0.86))
        vertical = "9:16" in self.sfmt.get()
        hint = ""
        if vertical and d > 180:
            hint = "\n⚠ YouTube Shorts are limited to 3 minutes - choose 16:9 for longer videos."
        est = d * (6.0 if vertical else 4.5) / 60  # measured: ~6 s of work per second of 9:16 video, ~4.5 s for 16:9
        self.dur_info.configure(
            text=f"{d // 60}:{d % 60:02d} → about {words} words of narration, ~{max(2, words // 22)} scenes."
            f"\nRendering takes roughly {max(1, round(est * 0.7))}-{max(2, round(est * 1.5))} min on this PC.{hint}"
        )

    # voice status -----------------------------------------------------
    def _options_changed(self):
        if not hasattr(self, "voice_info"):
            return
        self._duration_changed()
        from ggt.topic import detect_language

        L = LANG_CODE.get(self.lang.get(), "auto")
        if L == "auto":
            L = detect_language(" ".join(self.topic.get("1.0", "end").split()) or "x")
        names = [v["name"] for v in voices.installed(L)]
        self.svoice.configure(values=["Auto"] + names)
        if self.svoice.get() not in ["Auto"] + names:
            self.svoice.set("Auto")
        lname = {"en": "English", "fr": "French", "ar": "Arabic"}[L]
        if self.snarr.get().startswith("No"):
            txt, col = "No narration: the video is timed for your own voice-over (empty voice track).", DIM
        elif names:
            pick = self.svoice.get() if self.svoice.get() != "Auto" else voices.choose(L, self.gender.get().lower())
            txt, col = f"✓ {lname} voice ready: {pick}", GREEN
        elif L == "ar":
            txt, col = (
                "⬇ No Arabic voice yet - ar_JO-kareem-medium will be downloaded when you press Generate "
                "(you'll be asked once: its licence is not stated).",
                GOLD,
            )
        else:
            safe = [n for n, v in voices.CATALOG.items() if v["lang"] == L and not v.get("warning")]
            txt, col = f"⬇ No {lname} voice yet - {safe[0] if safe else '?'} will be downloaded automatically (free).", TEAL
        self.voice_info.configure(text=txt, fg=col)

    def _confirm_voice(self, opts):
        """Arabic has only one free voice and its licence is unclear: ask once, remember the answer."""
        from ggt.topic import detect_language

        L = opts["lang"] if opts["lang"] != "auto" else detect_language(opts["topic"])
        if opts["narration"] == "none" or voices.installed(L):
            return True
        if not any(v.get("warning") for v in voices.CATALOG.values() if v["lang"] == L):
            return True  # a free voice with a clear licence is downloaded automatically
        prefs = _prefs()
        if prefs.get("accept_unclear_voice_" + L):
            opts["accept_unclear_voice"] = True
            return True
        ans = messagebox.askyesnocancel(
            "Arabic voice",
            "No Arabic narrator voice is installed.\n\n"
            "The only free Arabic voice for Piper (ar_JO-kareem-medium, male, ~60 MB) does not state a licence on its model card. "
            "It is fine for testing and personal videos; check its licence before monetising.\n\n"
            "Yes = download it now and use it (you won't be asked again)\n"
            "No = make this video without narration (empty voice track for your own recording)\n"
            "Cancel = stop",
        )
        if ans is None:
            return False
        if ans:
            prefs["accept_unclear_voice_" + L] = True
            _save_prefs(prefs)
            opts["accept_unclear_voice"] = True
        else:
            opts["narration"] = "none"
            self.snarr.set("No narration (I record my voice)")
        return True

    def _refresh_voices(self):
        self._options_changed()

    def _script_mode_changed(self):
        if SCRIPT_MODES[self.smode.get()] in ("user", "improve") and not self.user_script.strip():
            self._edit_script()

    def _edit_script(self):
        win = tk.Toplevel(self)
        win.title("My script (one sentence per line is best)")
        win.configure(bg=BG)
        tx = tk.Text(win, width=90, height=24, bg=PANEL2, fg=FG, insertbackground=FG, font=("Segoe UI", 11), wrap="word")
        tx.pack(fill="both", expand=True, padx=10, pady=10)
        tx.insert("1.0", self.user_script)

        def save():
            self.user_script = tx.get("1.0", "end").strip()
            if self.user_script and SCRIPT_MODES[self.smode.get()] == "auto":
                self.smode.set("User-provided script")
            self._log(f"Script saved ({len(self.user_script.split())} words).")
            win.destroy()

        ttk.Button(win, text="Save script", style="Go.TButton", command=save).pack(fill="x", padx=10, pady=(0, 10))

    def _studio_options(self):
        dur = self._duration_seconds()
        sp = float(self.speed.get().rstrip("x"))
        subpos = {"Lower safe area": None, "Lower-middle": 0.66, "Very low (no app UI)": 0.86}[self.subpos.get()]
        prod = self.prod.get().replace(" (recommended)", "")
        prod = "Classic Studio" if prod.startswith("Classic Studio") else prod
        cat = self.category.get()
        cat = {
            "Auto Detect": "auto",
            "True Stories": "documentary",
            "Technology": "science",
            "Business": "documentary",
            "Education": "science",
        }.get(cat, cat.lower())
        return {
            "prod_style": prod,
            "intensity": self.intensity.get(),
            "custom_size": self.custom_size,
            "category_label": self.category.get(),
            "topic": " ".join(self.topic.get("1.0", "end").split()),
            "category": cat,
            "lang": LANG_CODE[self.lang.get()],
            "format": self.sfmt.get() if not self.sfmt.get().startswith("Custom") else "Custom",
            "duration": dur,
            "style": "auto" if self.style.get() == "Auto" else self.style.get(),
            "script_mode": SCRIPT_MODES[self.smode.get()],
            "user_script": self.user_script,
            "narration": "none" if self.snarr.get().startswith("No") else (self.svoice.get() if self.svoice.get() != "Auto" else "auto"),
            "gender": self.gender.get().lower(),
            "speed": sp,
            "music": self.music_on.get(),
            "sfx": self.sfx_on.get(),
            "subtitle_y": subpos,
            "fiction_ok": self.fiction.get(),
            "use_llm": self.use_llm.get(),
        }

    def _preview_voice(self):
        o = self._studio_options()
        from ggt.topic import detect_language

        L = o["lang"] if o["lang"] != "auto" else detect_language(o["topic"])
        name = o["narration"] if o["narration"] not in ("auto", "none") else voices.choose(L, o["gender"])
        if not name:
            messagebox.showwarning("No voice", voices.missing_voice_message(L))
            return
        text = {
            "en": "This is how your documentary narration will sound.",
            "fr": "Voici comment sonnera la narration de votre vidéo.",
            "ar": "هكذا سيبدو صوت التعليق في الفيديو.",
        }[L]

        def work():
            try:
                from ggt.tts import TTS
                from ggt.story import synth_line

                out = config.CACHE_DIR / f"voice_preview_{name}.wav"
                tts = TTS(voice=name, length_scale=round(1 / o["speed"], 3), engine="piper")
                synth_line(tts, {"voice_pitch": 0.94 if voices.CATALOG.get(name, {}).get("gender") == "male" else 1.0}, text, None, out)
                self.q.put({"type": "log", "msg": f"Voice preview: {name}"})
                _open(out)
            except Exception as e:  # noqa: BLE001
                self.q.put({"type": "log", "msg": f"Voice preview failed: {e}"})

        threading.Thread(target=work, daemon=True).start()

    def _install_voice_menu(self):
        m = tk.Menu(self, tearoff=0, bg=PANEL2, fg=FG)
        have = {v["name"] for v in voices.installed()}
        for name, info in voices.CATALOG.items():
            lab = f"{name}  ({info['lang']}, {info['gender']}, licence: {info['license']})" + ("  ✓ installed" if name in have else "")
            m.add_command(label=lab, command=lambda n=name: self._install_voice(n))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _install_voice(self, name):
        info = voices.CATALOG[name]
        if info.get("warning") and not messagebox.askyesno(
            "Licence warning", f"{name}: {info['license']}.\nCheck the licence before using it in monetised videos. Download anyway?"
        ):
            return
        self._log(f"Downloading voice {name}...")

        def work():
            try:
                voices.install(name)
                self.q.put({"type": "log", "msg": f"Voice installed: {name}"})
                self.q.put({"type": "voices_changed"})
            except Exception as e:  # noqa: BLE001
                self.q.put({"type": "log", "msg": f"Voice download failed: {e}"})

        threading.Thread(target=work, daemon=True).start()

    def _projects(self):
        projs = studio.list_projects()
        if not projs:
            messagebox.showinfo("Projects", "No Studio projects yet.")
            return
        win = tk.Toplevel(self)
        win.title("Previous projects")
        win.configure(bg=BG)
        lb = tk.Listbox(win, width=100, height=18, bg=PANEL2, fg=FG, font=("Segoe UI", 10))
        lb.pack(fill="both", expand=True, padx=10, pady=10)
        for p in projs:
            lb.insert("end", f"{Path(p['folder']).name}   {'✓ video' if p['video'] else '✗ no video'}")

        def load(open_folder=False):
            sel = lb.curselection()
            if not sel:
                return
            p = projs[sel[0]]
            if open_folder:
                _open(p["folder"])
                return
            self._apply_settings(p["settings"])
            self.project_dir = p["folder"]
            self.video_path = p["video"]
            self.play_btn.configure(state="normal" if p["video"] else "disabled")
            self._log(f"Settings loaded from {Path(p['folder']).name}")
            win.destroy()

        row = ttk.Frame(win, style="Panel.TFrame")
        row.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(row, text="Reuse these settings", style="Go.TButton", command=load).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Open folder", style="Soft.TButton", command=lambda: load(True)).pack(side="left", padx=(6, 0))

    def _apply_settings(self, o):
        self.engine.set("studio")
        self._engine_changed()
        self.topic.delete("1.0", "end")
        self.topic.insert("1.0", o.get("topic", ""))
        inv_lang = {v: k for k, v in LANG_CODE.items()}
        self.lang.set(inv_lang.get(o.get("lang", "auto"), "Auto"))
        self.category.set("Auto Detect" if o.get("category", "auto") == "auto" else o["category"].title())
        if o.get("format") in studio.FORMATS:
            self.sfmt.set(o["format"])
        self._set_duration(int(o.get("duration", 60)))
        self.style.set("Auto" if o.get("style", "auto") == "auto" else o["style"])
        inv_mode = {"auto": "Automatically generate script", "user": "User-provided script", "improve": "Improve existing script"}
        self.smode.set(inv_mode.get(o.get("script_mode", "auto"), "Automatically generate script"))
        self.user_script = o.get("user_script", "")
        self.snarr.set("No narration (I record my voice)" if o.get("narration") == "none" else "Automatic voice (matches language)")
        self.music_on.set(o.get("music", True))
        self.sfx_on.set(o.get("sfx", True))
        self.fiction.set(o.get("fiction_ok", False))
        ps = o.get("prod_style", "Hybrid Automatic")
        self.prod.set(
            "Hybrid Automatic (recommended)"
            if ps == "Hybrid Automatic"
            else ("Classic Studio (photos only)" if ps == "Classic Studio" else ps)
        )
        self.intensity.set(o.get("intensity", "Professional"))
        if o.get("category_label"):
            self.category.set(o["category_label"])
        if o.get("format") == "Custom" and o.get("custom_size"):
            self.custom_size = tuple(o["custom_size"])
            self.sfmt.set("Custom resolution…")
        self._options_changed()

    # ------------------------------------------------------------------ actions
    def _examples_menu(self, ev):
        m = tk.Menu(self, tearoff=0, bg=PANEL2, fg=FG)
        for e in EXAMPLES:
            m.add_command(label=e, command=lambda e=e: (self.topic.delete("1.0", "end"), self.topic.insert("1.0", e)))
        m.tk_popup(ev.x_root, ev.y_root)

    def _startup_check(self):
        def work():
            res = deps.check_all(online=False)
            missing = [r for r in res if r["level"] == deps.REQUIRED and not r["ok"]]
            self.q.put({"type": "deps", "missing": missing, "res": res})

        threading.Thread(target=work, daemon=True).start()

    def _deps_dialog(self):
        self._log("Checking dependencies...")

        def work():
            text, ok, _ = deps.write_report(online=True)
            self.q.put({"type": "deps_text", "text": text, "ok": ok})

        threading.Thread(target=work, daemon=True).start()

    def _generate(self):
        topic = " ".join(self.topic.get("1.0", "end").split())
        if len(topic) < 3:
            messagebox.showwarning("Topic needed", "Please type a video topic first.")
            return
        for key, (dot, msg) in self.stage_rows.items():
            dot.configure(fg="#3a4a66", text="○")
            msg.configure(text="waiting", fg=DIM)
        self.pbar["value"] = 0
        self.pct.configure(text="0%")
        self.step_lbl.configure(text="Starting…")
        self.logbox.delete("1.0", "end")
        self.go.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        for b in (self.play_btn, self.kit_btn, self.script_btn):
            b.configure(state="disabled")
        self.cancel_event.clear()
        self.t_start = time.time()
        self._last_progress = 0.0
        self._tick()
        if self._is_studio():
            opts = self._studio_options()
            if not self._confirm_voice(opts):
                self.go.configure(state="normal")
                self.cancel_btn.configure(state="disabled")
                return

            def swork():
                try:
                    studio.run(opts, callback=self.q.put, cancel_event=self.cancel_event)
                except Exception as e:  # noqa: BLE001
                    self.q.put({"type": "error", "msg": str(e)})
                finally:
                    self.q.put({"type": "worker_done"})

            self.worker = threading.Thread(target=swork, daemon=True)
            self.worker.start()
            return
        dur = config.DURATIONS[self.duration.get()]
        fmt = config.FORMATS[self.fmt.get()]
        voice = self.voice.get() if not self.voice.get().startswith("(") else None
        detail = "10m" if self.hidetail.get() else "50m"
        narration_mode = "none" if self.narration.get().startswith("None") else "piper"

        def work():
            from ggt import pipeline

            try:
                pipeline.run(
                    topic,
                    dur,
                    fmt,
                    voice=voice,
                    detail=detail,
                    use_llm=self.use_llm.get(),
                    callback=self.q.put,
                    cancel_event=self.cancel_event,
                    narration_mode=narration_mode,
                )
            except Exception as e:  # already reported through callback
                self.q.put({"type": "log", "msg": f"ERROR: {e}"})
            finally:
                self.q.put({"type": "worker_done"})

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _tick(self):
        if not (self.worker and self.worker.is_alive()) and self.go.cget("state") != "disabled":
            return
        if self.t_start:
            el = int(time.time() - self.t_start)
            self.eta.configure(text=f"{self._last_progress * 100:.0f}%   ·   elapsed {el // 60}:{el % 60:02d}")
        self.after(1000, self._tick)

    def _cancel(self):
        self.cancel_event.set()
        self._log("Cancelling after the current step...")

    def _play(self):
        if self.video_path and Path(self.video_path).exists():
            _open(self.video_path)

    def _open_folder(self):
        _open(self.project_dir or config.OUTPUT)

    def _open_kit(self):
        if self.project_dir:
            kit = Path(self.project_dir) / "seo.txt"
            _open(kit if kit.exists() else Path(self.project_dir) / "youtube_upload_kit.txt")

    def _open_script(self):
        if self.project_dir:
            _open(Path(self.project_dir) / "script.md")
            _open(Path(self.project_dir) / "fact_check.md")

    # ------------------------------------------------------------------ events from the worker
    def _poll(self):
        try:
            while True:
                ev = self.q.get_nowait()
                self._handle(ev)
        except queue.Empty:
            pass
        self.after(120, self._poll)

    def _handle(self, ev):
        t = ev.get("type")
        if t == "stage":
            key = ev.get("stage") or ev.get("id")
            if key not in self.stage_rows:
                return
            dot, msg = self.stage_rows[key]
            col = {"running": GOLD, "done": GREEN, "error": RED, "failed": RED}.get(ev["state"], DIM)
            icon = {"running": "◐", "done": "✓", "error": "✗", "failed": "✗"}.get(ev["state"], "○")
            dot.configure(fg=col, text=icon)
            if ev["state"] == "running":
                names = dict(studio.STAGES) if self._is_studio() else {k: n for k, n, _ in STAGES}
                self.step_lbl.configure(text=f"{names.get(key, key)}…  {(ev.get('detail') or ev.get('msg') or '')[:70]}")
            msg.configure(text=(ev.get("msg") or ev.get("detail") or ev["state"])[:90], fg=FG if ev["state"] == "running" else DIM)
        elif t == "msg":
            self._log(ev["msg"])
        elif t == "done":
            self.video_path = ev["video"]
            self.project_dir = ev["folder"]
            self.pbar["value"] = 1.0
            for b in (self.play_btn, self.kit_btn, self.script_btn):
                b.configure(state="normal")
            th = Path(ev["folder"]) / "thumbnail.png"
            if th.exists():
                self._show_image(self.thumb, th, 300)
            self._log(f"DONE and validated: {ev['video']}")
            self.pct.configure(text="100%")
            self.step_lbl.configure(text="✓ Finished and validated - press ▶ Play final video.")
            self._filmstrip(ev["video"])
        elif t == "voices_changed":
            self._refresh_voices()
        elif t == "progress":
            self.pbar["value"] = ev["value"]
            self._last_progress = ev["value"]
            self.pct.configure(text=f"{ev['value'] * 100:.0f}%")
        elif t == "eta":
            self.eta.configure(text=ev["msg"])
        elif t == "log":
            self._log(ev["msg"])
        elif t == "project":
            self.project_dir = ev["path"]
        elif t == "preview_frame":
            self._show_image(self.preview, ev["path"], 720)
        elif t == "thumbnail":
            self._show_image(self.thumb, ev["path"], 300)
        elif t == "finished":
            self.video_path = ev["video"]
            self.pbar["value"] = 1.0
            for b in (self.play_btn, self.kit_btn, self.script_btn):
                b.configure(state="normal")
            r = ev["report"]
            self._log(f"DONE: {Path(r['video']).name}  ({r['duration_s'] / 60:.1f} min video, made in {r['render_minutes']:.1f} min)")
            self._filmstrip(ev["video"])
        elif t == "error":
            if self.stage_rows.get(getattr(self, "_cur_stage", ""), None):
                pass
            self._log("ERROR: " + ev["msg"])
            self.step_lbl.configure(text="✗ Stopped - see the message.")
            for key, (dot, msg) in self.stage_rows.items():
                if dot.cget("fg") == GOLD:
                    dot.configure(fg=RED, text="✗")
                    msg.configure(text="stopped - see message")
            messagebox.showerror("Production stopped", f"{ev['msg']}\n\nThe project folder and logs\\ggt.log contain the details.")
        elif t == "cancelled":
            self._log("Production cancelled.")
        elif t == "worker_done":
            self.go.configure(state="normal")
            self.cancel_btn.configure(state="disabled")
        elif t == "deps":
            if ev["missing"]:
                names = "\n".join(f"• {m['name']}: {m['fix']}" for m in ev["missing"])
                self._log("Missing components:\n" + names)
                messagebox.showwarning(
                    "Setup needed",
                    "Some required components are missing:\n\n" + names + "\n\nDouble-click setup.bat in the app folder to install them.",
                )
            else:
                self._log("All required components found. Ready.")
        elif t == "deps_text":
            win = tk.Toplevel(self)
            win.title("Dependency check")
            win.configure(bg=BG)
            tx = tk.Text(win, width=110, height=28, bg="#060b14", fg=FG, font=("Consolas", 9))
            tx.pack(fill="both", expand=True, padx=10, pady=10)
            tx.insert("1.0", ev["text"])
            self._log("Dependency check: " + ("READY" if ev["ok"] else "missing items - see report"))

    def _log(self, msg):
        self.logbox.insert("end", time.strftime("%H:%M:%S  ") + msg + "\n")
        self.logbox.see("end")

    def _show_image(self, label, path, width):
        try:
            from PIL import Image, ImageTk

            im = Image.open(path)
            im.thumbnail((width, width))
            ph = ImageTk.PhotoImage(im)
            label.configure(image=ph, text="", width=im.width, height=im.height)
            self._img_refs.append(ph)
            self._img_refs = self._img_refs[-6:]
        except Exception as e:
            self._log(f"(preview unavailable: {e})")

    def _filmstrip(self, video):
        def work():
            try:
                from PIL import Image
                from ggt import compose

                info = compose.probe(video)
                dur = float(info.get("format", {}).get("duration", 10))
                tiles = []
                tmp = Path(self.project_dir) / "_strip"
                tmp.mkdir(exist_ok=True)
                for i in range(6):
                    p = tmp / f"f{i}.jpg"
                    compose.extract_frame(video, dur * (i + 0.5) / 6, p)
                    im = Image.open(p)
                    tw, th = (320, 180) if im.width >= im.height else (120, 213)
                    tiles.append(im.resize((tw, th)))
                tw, th = tiles[0].size
                strip = Image.new("RGB", (tw * 3 if tw > th else tw * 6, th * 2 if tw > th else th))
                for i, tl in enumerate(tiles):
                    strip.paste(tl, ((i % 3) * tw, (i // 3) * th) if tw > th else (i * tw, 0))
                out = Path(self.project_dir) / "contact_sheet.jpg"
                strip.save(out, quality=88)
                self.q.put({"type": "preview_frame", "path": str(out)})
            except Exception as e:
                self.q.put({"type": "log", "msg": f"(filmstrip failed: {e})"})

        threading.Thread(target=work, daemon=True).start()


def _prefs():
    import json

    p = config.DATA / "user_prefs.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save_prefs(d):
    import json

    (config.DATA / "user_prefs.json").write_text(json.dumps(d, indent=1), encoding="utf-8")


def _open(path):
    path = str(path)
    if os.name == "nt":
        os.startfile(path)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
