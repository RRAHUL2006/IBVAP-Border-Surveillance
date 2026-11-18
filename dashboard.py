import os
import time
import threading
import cv2
import tkinter as tk
import json

from pathlib import Path
from datetime import datetime

from config import (
    PLATE_MODEL_PATH,
    PLATE_CONFIDENCE,
    PLATE_OCR_CONFIDENCE,
    PLATE_OCR_INTERVAL,
    PLATE_MIN_OBSERVATIONS,
    PLATE_OCR_AGREEMENT,
)

from tkinter import ttk, filedialog, simpledialog, messagebox
from PIL import Image, ImageTk

from modes.mode1_tracking import Mode1Processor
from modes.mode2_face import Mode2FaceProcessor, capture_face_samples
from modes.mode3_anpr import Mode3ANPRProcessor
from modes.mode4_security import Mode4SecurityProcessor

from common.evidence import EvidenceManager
from backend.event_store import save_event_bundle


# ============================================================
# PATHS / CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parent

MODEL1 = ROOT / "yolo26m.pt"

EVIDENCE = ROOT / "evidence"
EVIDENCE.mkdir(exist_ok=True)

PERSON_VIDEO = r"D:\Downloads\WhatsApp Video 2026-08-25 at 1.19.19 PM.mp4"

VEHICLE_VIDEO = (
    r"C:\Users\R RAHUL\OneDrive\Desktop\park"
    r"\WhatsApp Video 2025-11-21 at 11.56.09 AM.mp4"
)


# ============================================================
# COLORS
# ============================================================

BG = "#0B1120"
SIDEBAR = "#111827"
CARD = "#151F32"
CARD2 = "#1B263B"
BORDER = "#26344D"

TEXT = "#F8FAFC"
MUTED = "#94A3B8"

BLUE = "#3B82F6"
BLUE_HOVER = "#2563EB"

GREEN = "#22C55E"
RED = "#EF4444"
ORANGE = "#F59E0B"
CYAN = "#06B6D4"
PURPLE = "#8B5CF6"

VIDEO_BG = "#050A14"


# ============================================================
# MAIN DASHBOARD
# ============================================================

class IBVAPDashboard:

    def __init__(self, root):

        self.root = root

        self.root.title("IBVAP | Intelligent Border & Vehicle Analytics Platform")
        self.root.geometry("1450x900")
        self.root.minsize(1200, 750)

        self.root.configure(bg=BG)

        self.root.protocol(
            "WM_DELETE_WINDOW",
            self.close
        )

        # Runtime
        self.stop_event = threading.Event()
        self.cap = None
        self.thread = None
        self.photo = None

        self.current_mode = ""
        self.current_source = ""

        self.evidence_manager = EvidenceManager(EVIDENCE)

        self._last_event_times = {}

        # Live event log table state
        self.event_counter = 0
        self._snapshot_map = {}

        # Statistics
        self.stats = {
            "vehicles": 0,
            "persons": 0,
            "plates": 0,
            "alerts": 0,
        }

        # Mode button registry
        self.mode_buttons = {}

        # Build UI
        self.configure_styles()
        self.build()

        self.root.after(
            500,
            self.update_clock
        )

    # ========================================================
    # STYLE
    # ========================================================

    def configure_styles(self):

        style = ttk.Style()

        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "TFrame",
            background=BG
        )

        style.configure(
            "Card.TFrame",
            background=CARD
        )

        style.configure(
            "TLabel",
            background=BG,
            foreground=TEXT,
            font=("Segoe UI", 10)
        )

        style.configure(
            "Title.TLabel",
            background=BG,
            foreground=TEXT,
            font=("Segoe UI", 22, "bold")
        )

        style.configure(
            "Subtitle.TLabel",
            background=BG,
            foreground=MUTED,
            font=("Segoe UI", 9)
        )

        style.configure(
            "CardTitle.TLabel",
            background=CARD,
            foreground=MUTED,
            font=("Segoe UI", 9)
        )

        style.configure(
            "CardValue.TLabel",
            background=CARD,
            foreground=TEXT,
            font=("Segoe UI", 20, "bold")
        )

        style.configure(
            "TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 10),
            background=CARD2,
            foreground=TEXT,
            borderwidth=0,
            focusthickness=0
        )

        style.map(
            "TButton",
            background=[
                ("active", BLUE_HOVER)
            ],
            foreground=[
                ("active", "white")
            ]
        )

        style.configure(
            "Treeview",
            background=CARD,
            foreground=TEXT,
            fieldbackground=CARD,
            borderwidth=0,
            rowheight=28
        )

        style.configure(
            "Treeview.Heading",
            background=CARD2,
            foreground=MUTED,
            font=("Segoe UI", 9, "bold"),
            borderwidth=0
        )

    # ========================================================
    # UI BUILD
    # ========================================================

    def build(self):

        # Main container
        main = tk.Frame(
            self.root,
            bg=BG
        )

        main.pack(
            fill="both",
            expand=True
        )

        # ====================================================
        # SIDEBAR
        # ====================================================

        sidebar = tk.Frame(
            main,
            bg=SIDEBAR,
            width=250
        )

        sidebar.pack(
            side="left",
            fill="y"
        )

        sidebar.pack_propagate(False)

        # Logo
        logo_frame = tk.Frame(
            sidebar,
            bg=SIDEBAR
        )

        logo_frame.pack(
            fill="x",
            padx=20,
            pady=(24, 30)
        )

        logo_icon = tk.Label(
            logo_frame,
            text="◈",
            bg=SIDEBAR,
            fg=CYAN,
            font=("Segoe UI", 30, "bold")
        )

        logo_icon.pack(
            side="left"
        )

        logo_text = tk.Frame(
            logo_frame,
            bg=SIDEBAR
        )

        logo_text.pack(
            side="left",
            padx=10
        )

        tk.Label(
            logo_text,
            text="IBVAP",
            bg=SIDEBAR,
            fg=TEXT,
            font=("Segoe UI", 19, "bold")
        ).pack(anchor="w")

        tk.Label(
            logo_text,
            text="COMMAND CENTER",
            bg=SIDEBAR,
            fg=MUTED,
            font=("Segoe UI", 7, "bold")
        ).pack(anchor="w")

        # Navigation title
        tk.Label(
            sidebar,
            text="ANALYTICS MODULES",
            bg=SIDEBAR,
            fg=MUTED,
            font=("Segoe UI", 8, "bold")
        ).pack(
            anchor="w",
            padx=20,
            pady=(0, 10)
        )

        # Mode buttons
        self.create_sidebar_button(
            sidebar,
            "01",
            "Person & Vehicle",
            "TRACKING",
            self.open_mode1,
            "MODE 1"
        )

        self.create_sidebar_button(
            sidebar,
            "02",
            "Face Recognition",
            "IDENTIFICATION",
            self.open_mode2,
            "MODE 2"
        )

        self.create_sidebar_button(
            sidebar,
            "03",
            "ANPR",
            "PLATE + OCR",
            self.open_mode3,
            "MODE 3"
        )

        self.create_sidebar_button(
            sidebar,
            "04",
            "Intrusion Security",
            "RESTRICTED ZONE",
            self.open_mode4,
            "MODE 4"
        )

        # Separator
        tk.Frame(
            sidebar,
            bg=BORDER,
            height=1
        ).pack(
            fill="x",
            padx=18,
            pady=22
        )

        tk.Label(
            sidebar,
            text="TOOLS",
            bg=SIDEBAR,
            fg=MUTED,
            font=("Segoe UI", 8, "bold")
        ).pack(
            anchor="w",
            padx=20,
            pady=(0, 8)
        )

        self.create_tool_button(
            sidebar,
            "◉",
            "Investigation Assistant",
            self.open_investigation
        )

        self.create_tool_button(
            sidebar,
            "▣",
            "Evidence Folder",
            lambda: os.startfile(str(EVIDENCE))
        )

        self.create_tool_button(
            sidebar,
            "■",
            "Stop Current Mode",
            self.stop_current
        )

        # Bottom system status
        bottom = tk.Frame(
            sidebar,
            bg=SIDEBAR
        )

        bottom.pack(
            side="bottom",
            fill="x",
            padx=20,
            pady=20
        )

        tk.Frame(
            bottom,
            bg=BORDER,
            height=1
        ).pack(
            fill="x",
            pady=(0, 15)
        )

        self.system_dot = tk.Label(
            bottom,
            text="●",
            bg=SIDEBAR,
            fg=GREEN,
            font=("Segoe UI", 10)
        )

        self.system_dot.pack(
            side="left"
        )

        self.system_status = tk.Label(
            bottom,
            text=" SYSTEM OPERATIONAL",
            bg=SIDEBAR,
            fg=TEXT,
            font=("Segoe UI", 8, "bold")
        )

        self.system_status.pack(
            side="left"
        )

        # ====================================================
        # CONTENT
        # ====================================================

        content = tk.Frame(
            main,
            bg=BG
        )

        content.pack(
            side="left",
            fill="both",
            expand=True
        )

        # ====================================================
        # HEADER
        # ====================================================

        header = tk.Frame(
            content,
            bg=BG
        )

        header.pack(
            fill="x",
            padx=25,
            pady=(20, 10)
        )

        title_frame = tk.Frame(
            header,
            bg=BG
        )

        title_frame.pack(
            side="left"
        )

        tk.Label(
            title_frame,
            text="IBVAP COMMAND CENTER",
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 21, "bold")
        ).pack(
            anchor="w"
        )

        tk.Label(
            title_frame,
            text="Intelligent Border & Vehicle Analytics Platform",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9)
        ).pack(
            anchor="w",
            pady=(2, 0)
        )

        header_right = tk.Frame(
            header,
            bg=BG
        )

        header_right.pack(
            side="right"
        )

        self.clock_label = tk.Label(
            header_right,
            text="",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9)
        )

        self.clock_label.pack(
            anchor="e"
        )

        self.header_status = tk.Label(
            header_right,
            text="●  SYSTEM READY",
            bg=BG,
            fg=GREEN,
            font=("Segoe UI", 10, "bold")
        )

        self.header_status.pack(
            anchor="e",
            pady=(5, 0)
        )

        # ====================================================
        # STAT CARDS
        # ====================================================

        stats_frame = tk.Frame(
            content,
            bg=BG
        )

        stats_frame.pack(
            fill="x",
            padx=25,
            pady=10
        )

        self.vehicle_card = self.create_stat_card(
            stats_frame,
            "VEHICLES DETECTED",
            "0",
            "▣",
            BLUE
        )

        self.person_card = self.create_stat_card(
            stats_frame,
            "PERSONS DETECTED",
            "0",
            "●",
            PURPLE
        )

        self.plate_card = self.create_stat_card(
            stats_frame,
            "PLATES IDENTIFIED",
            "0",
            "▤",
            CYAN
        )

        self.alert_card = self.create_stat_card(
            stats_frame,
            "SECURITY ALERTS",
            "0",
            "!",
            RED
        )

        # ====================================================
        # WORKSPACE
        # ====================================================

        workspace = tk.Frame(
            content,
            bg=BG
        )

        # Keep the main workspace compact so the LIVE EVENT LOGS
        # table remains visible inside the 1450x900 dashboard window.
        workspace.pack(
            fill="x",
            expand=False,
            padx=25,
            pady=(5, 8)
        )

        workspace.configure(
            height=390
        )

        workspace.pack_propagate(False)

        # Left video section
        video_section = tk.Frame(
            workspace,
            bg=CARD
        )

        video_section.pack(
            side="left",
            fill="both",
            expand=True,
            padx=(0, 10)
        )

        # Video header
        video_header = tk.Frame(
            video_section,
            bg=CARD,
            height=55
        )

        video_header.pack(
            fill="x"
        )

        tk.Label(
            video_header,
            text="LIVE AI ANALYTICS",
            bg=CARD,
            fg=TEXT,
            font=("Segoe UI", 11, "bold")
        ).pack(
            side="left",
            padx=18,
            pady=15
        )

        self.camera_badge = tk.Label(
            video_header,
            text="● NO SOURCE",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 8, "bold")
        )

        self.camera_badge.pack(
            side="right",
            padx=18
        )

        # Video container
        video_container = tk.Frame(
            video_section,
            bg=VIDEO_BG
        )

        video_container.pack(
            fill="both",
            expand=True,
            padx=12,
            pady=(0, 12)
        )

        self.video = tk.Label(
            video_container,
            text="SELECT AN ANALYTICS MODE\n\nChoose Mode 1, 2, 3 or 4 from the left panel",
            anchor="center",
            justify="center",
            bg=VIDEO_BG,
            fg=MUTED,
            font=("Segoe UI", 12)
        )

        self.video.pack(
            fill="both",
            expand=True
        )

        # Right event section
        event_section = tk.Frame(
            workspace,
            bg=CARD,
            width=360
        )

        event_section.pack(
            side="right",
            fill="y"
        )

        event_section.pack_propagate(False)

        event_header = tk.Frame(
            event_section,
            bg=CARD
        )

        event_header.pack(
            fill="x"
        )

        tk.Label(
            event_header,
            text="ACTIVITY MONITOR",
            bg=CARD,
            fg=TEXT,
            font=("Segoe UI", 11, "bold")
        ).pack(
            side="left",
            padx=18,
            pady=15
        )

        self.event_count_label = tk.Label(
            event_header,
            text="0 EVENTS",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 8, "bold")
        )

        self.event_count_label.pack(
            side="right",
            padx=18
        )

        # Event text
        log_frame = tk.Frame(
            event_section,
            bg=VIDEO_BG
        )

        log_frame.pack(
            fill="both",
            expand=True,
            padx=12
        )

        self.info = tk.Text(
            log_frame,
            bg=VIDEO_BG,
            fg="#CBD5E1",
            insertbackground=TEXT,
            selectbackground=BLUE,
            font=("Consolas", 9),
            relief="flat",
            bd=0,
            padx=12,
            pady=12,
            wrap="word",
            state="disabled"
        )

        self.info.pack(
            side="left",
            fill="both",
            expand=True
        )

        scrollbar = ttk.Scrollbar(
            log_frame,
            orient="vertical",
            command=self.info.yview
        )

        scrollbar.pack(
            side="right",
            fill="y"
        )

        self.info.configure(
            yscrollcommand=scrollbar.set
        )

        # Action buttons
        actions = tk.Frame(
            event_section,
            bg=CARD
        )

        actions.pack(
            fill="x",
            padx=12,
            pady=12
        )

        self.stop_button = tk.Button(
            actions,
            text="■  STOP CURRENT MODE",
            command=self.stop_current,
            bg=RED,
            fg="white",
            activebackground="#B91C1C",
            activeforeground="white",
            relief="flat",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            pady=10
        )

        self.stop_button.pack(
            fill="x",
            pady=(0, 6)
        )

        self.investigate_button = tk.Button(
            actions,
            text="⌕  INVESTIGATION ASSISTANT",
            command=self.open_investigation,
            bg=CARD2,
            fg=TEXT,
            activebackground=BLUE,
            activeforeground="white",
            relief="flat",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            pady=10
        )

        self.investigate_button.pack(
            fill="x"
        )

        # ====================================================
        # LIVE EVENT LOG TABLE
        # ====================================================

        logs_container = tk.Frame(
            content,
            bg=CARD
        )

        logs_container.pack(
            fill="x",
            padx=25,
            pady=(0, 20)
        )

        logs_header = tk.Frame(
            logs_container,
            bg=CARD,
            height=48
        )

        logs_header.pack(
            fill="x"
        )

        tk.Label(
            logs_header,
            text="LIVE EVENT LOGS",
            bg=CARD,
            fg=TEXT,
            font=("Segoe UI", 11, "bold")
        ).pack(
            side="left",
            padx=15,
            pady=12
        )

        self.live_log_status = tk.Label(
            logs_header,
            text="● LIVE | 0 EVENTS",
            bg=CARD,
            fg=GREEN,
            font=("Segoe UI", 8, "bold")
        )

        self.live_log_status.pack(
            side="right",
            padx=15
        )

        table_frame = tk.Frame(
            logs_container,
            bg=CARD
        )

        table_frame.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=(0, 10)
        )

        columns = (
            "event_id",
            "timestamp",
            "event_type",
            "snapshot",
            "live_log"
        )

        self.event_table = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            height=5
        )

        self.event_table.heading(
            "event_id",
            text="EVENT ID"
        )
        self.event_table.heading(
            "timestamp",
            text="TIMESTAMP"
        )
        self.event_table.heading(
            "event_type",
            text="EVENT TYPE"
        )
        self.event_table.heading(
            "snapshot",
            text="SNAPSHOT"
        )
        self.event_table.heading(
            "live_log",
            text="LIVE LOG"
        )

        self.event_table.column(
            "event_id",
            width=90,
            anchor="center"
        )
        self.event_table.column(
            "timestamp",
            width=160,
            anchor="center"
        )
        self.event_table.column(
            "event_type",
            width=180,
            anchor="center"
        )
        self.event_table.column(
            "snapshot",
            width=100,
            anchor="center"
        )
        self.event_table.column(
            "live_log",
            width=620,
            anchor="w"
        )

        self.event_table.pack(
            side="left",
            fill="both",
            expand=True
        )

        # Vertical scroll for the event log table.
        table_scroll = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.event_table.yview
        )

        table_scroll.pack(
            side="right",
            fill="y"
        )

        # Horizontal scroll for long live-log messages.
        table_hscroll = ttk.Scrollbar(
            logs_container,
            orient="horizontal",
            command=self.event_table.xview
        )

        table_hscroll.pack(
            fill="x",
            padx=10,
            pady=(0, 10)
        )

        self.event_table.configure(
            yscrollcommand=table_scroll.set,
            xscrollcommand=table_hscroll.set
        )

        # Double-click an event to open its snapshot.
        self.event_table.bind(
            "<Double-1>",
            self.open_selected_snapshot
        )

        # Mouse-wheel scrolling for the live event table.
        self.event_table.bind(
            "<MouseWheel>",
            lambda event: self.event_table.yview_scroll(
                int(-1 * (event.delta / 120)),
                "units"
            )
        )

        self.event_table.bind(
            "<Button-4>",
            lambda event: self.event_table.yview_scroll(-1, "units")
        )

        self.event_table.bind(
            "<Button-5>",
            lambda event: self.event_table.yview_scroll(1, "units")
        )

        # Keyboard scrolling while the log table is focused.
        self.event_table.bind(
            "<Prior>",
            lambda event: self.event_table.yview_scroll(-5, "units")
        )

        self.event_table.bind(
            "<Next>",
            lambda event: self.event_table.yview_scroll(5, "units")
        )

    # ========================================================
    # LIVE EVENT TABLE HELPERS
    # ========================================================

    def add_event_log(
        self,
        event_id,
        timestamp,
        event_type,
        snapshot,
        live_log
    ):
        """Insert one stored event into the live event table."""

        if event_id is None:
            event_id = "N/A"

        event_type = str(
            event_type or "AI_EVENT"
        ).upper()

        timestamp = str(
            timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )

        snapshot_text = (
            "VIEW"
            if snapshot
            else "—"
        )

        item = self.event_table.insert(
            "",
            0,
            values=(
                event_id,
                timestamp,
                event_type,
                snapshot_text,
                live_log
            )
        )

        self._snapshot_map[item] = snapshot

        self.event_counter += 1

        self.live_log_status.config(
            text=f"● LIVE | {self.event_counter} EVENTS"
        )

        # Always bring the newest event into view.
        self.event_table.see(item)

        # Keep only the newest 100 rows.
        children = self.event_table.get_children()

        if len(children) > 100:
            for old_item in children[100:]:
                self.event_table.delete(old_item)
                self._snapshot_map.pop(old_item, None)

        # Severity tags.
        event_lower = event_type.lower()

        if (
            "intrusion" in event_lower
            or "security" in event_lower
            or "violation" in event_lower
            or "alert" in event_lower
        ):
            self.event_table.item(
                item,
                tags=("critical",)
            )

        elif (
            "anpr" in event_lower
            or "plate" in event_lower
        ):
            self.event_table.item(
                item,
                tags=("anpr",)
            )

        elif (
            "face" in event_lower
            or "person" in event_lower
        ):
            self.event_table.item(
                item,
                tags=("face",)
            )

        else:
            self.event_table.item(
                item,
                tags=("normal",)
            )

        self.event_table.tag_configure(
            "critical",
            foreground=RED
        )
        self.event_table.tag_configure(
            "anpr",
            foreground=CYAN
        )
        self.event_table.tag_configure(
            "face",
            foreground=PURPLE
        )
        self.event_table.tag_configure(
            "normal",
            foreground=TEXT
        )

    def create_live_log(self, payload):
        """Create a compact human-readable live log from event specifications."""

        specs = payload.get(
            "specifications",
            {}
        ) or {}

        event = payload.get(
            "event",
            "AI_EVENT"
        )

        plate = (
            specs.get("plate_number")
            or specs.get("plate_text")
            or specs.get("plate")
        )

        if plate:
            return f"{event} | Plate: {plate}"

        person = (
            specs.get("person_name")
            or specs.get("name")
        )

        if person:
            return f"{event} | Person: {person}"

        track_id = specs.get(
            "track_id"
        )

        if track_id is not None:
            return f"{event} | Track ID: {track_id}"

        description = specs.get(
            "description"
        )

        if description:
            return f"{event} | {description}"

        return str(event)

    def open_selected_snapshot(self, event=None):
        """Open the snapshot belonging to the selected event row."""

        selection = self.event_table.selection()

        if not selection:
            return

        item = selection[0]

        snapshot = self._snapshot_map.get(
            item
        )

        if not snapshot:
            messagebox.showinfo(
                "Snapshot",
                "No snapshot is available for this event."
            )
            return

        snapshot_path = Path(
            snapshot
        )

        if not snapshot_path.is_absolute():
            snapshot_path = ROOT / snapshot_path

        if snapshot_path.exists():

            try:
                os.startfile(
                    str(snapshot_path)
                )
            except Exception as e:
                messagebox.showerror(
                    "Snapshot",
                    str(e)
                )

        else:

            messagebox.showwarning(
                "Snapshot Missing",
                f"Snapshot not found:\n\n{snapshot_path}"
            )

    # ========================================================
    # SIDEBAR BUTTONS
    # ========================================================

    def create_sidebar_button(
        self,
        parent,
        number,
        title,
        subtitle,
        command,
        mode
    ):

        frame = tk.Frame(
            parent,
            bg=SIDEBAR,
            cursor="hand2"
        )

        frame.pack(
            fill="x",
            padx=12,
            pady=4
        )

        self.mode_buttons[mode] = frame

        number_label = tk.Label(
            frame,
            text=number,
            bg=SIDEBAR,
            fg=MUTED,
            font=("Segoe UI", 9, "bold"),
            width=3
        )

        number_label.pack(
            side="left",
            padx=(8, 2),
            pady=10
        )

        text_frame = tk.Frame(
            frame,
            bg=SIDEBAR
        )

        text_frame.pack(
            side="left",
            fill="x",
            expand=True
        )

        title_label = tk.Label(
            text_frame,
            text=title,
            bg=SIDEBAR,
            fg=TEXT,
            font=("Segoe UI", 9, "bold")
        )

        title_label.pack(
            anchor="w"
        )

        sub_label = tk.Label(
            text_frame,
            text=subtitle,
            bg=SIDEBAR,
            fg=MUTED,
            font=("Segoe UI", 7)
        )

        sub_label.pack(
            anchor="w"
        )

        def click(event=None):
            command()

        for widget in [
            frame,
            number_label,
            text_frame,
            title_label,
            sub_label
        ]:
            widget.bind(
                "<Button-1>",
                click
            )

    def create_tool_button(
        self,
        parent,
        icon,
        text,
        command
    ):

        button = tk.Button(
            parent,
            text=f"{icon}   {text}",
            command=command,
            bg=SIDEBAR,
            fg="#CBD5E1",
            activebackground=CARD2,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            anchor="w",
            font=("Segoe UI", 9),
            cursor="hand2",
            padx=10,
            pady=8
        )

        button.pack(
            fill="x"
        )

    # ========================================================
    # STAT CARDS
    # ========================================================

    def create_stat_card(
        self,
        parent,
        title,
        value,
        icon,
        accent
    ):

        card = tk.Frame(
            parent,
            bg=CARD,
            height=90
        )

        card.pack(
            side="left",
            fill="x",
            expand=True,
            padx=5
        )

        card.pack_propagate(False)

        icon_label = tk.Label(
            card,
            text=icon,
            bg=CARD,
            fg=accent,
            font=("Segoe UI", 23, "bold")
        )

        icon_label.pack(
            side="left",
            padx=(15, 10)
        )

        text = tk.Frame(
            card,
            bg=CARD
        )

        text.pack(
            side="left",
            pady=13
        )

        tk.Label(
            text,
            text=title,
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 8, "bold")
        ).pack(
            anchor="w"
        )

        value_label = tk.Label(
            text,
            text=value,
            bg=CARD,
            fg=TEXT,
            font=("Segoe UI", 19, "bold")
        )

        value_label.pack(
            anchor="w"
        )

        return value_label

    # ========================================================
    # CLOCK
    # ========================================================

    def update_clock(self):

        now = datetime.now()

        self.clock_label.config(
            text=now.strftime(
                "%d %b %Y   |   %H:%M:%S"
            )
        )

        self.root.after(
            1000,
            self.update_clock
        )

    # ========================================================
    # LOGGING
    # ========================================================

    def log(self, msg):

        timestamp = datetime.now().strftime(
            "%H:%M:%S"
        )

        line = f"[{timestamp}] {msg}"

        self.info.configure(
            state="normal"
        )

        self.info.insert(
            "end",
            line + "\n"
        )

        self.info.see(
            "end"
        )

        self.info.configure(
            state="disabled"
        )

        try:
            current = int(
                self.event_count_label.cget("text").split()[0]
            )

            self.event_count_label.config(
                text=f"{current + 1} EVENTS"
            )
        except Exception:
            pass

    # ========================================================
    # MODE STATE
    # ========================================================

    def set_mode_active(self, mode):

        for key, frame in self.mode_buttons.items():

            if key == mode:

                frame.configure(
                    bg="#1E3A5F"
                )

                for child in frame.winfo_children():

                    try:
                        child.configure(
                            bg="#1E3A5F"
                        )
                    except Exception:
                        pass

                    for sub in child.winfo_children():

                        try:
                            sub.configure(
                                bg="#1E3A5F"
                            )
                        except Exception:
                            pass

            else:

                frame.configure(
                    bg=SIDEBAR
                )

                for child in frame.winfo_children():

                    try:
                        child.configure(
                            bg=SIDEBAR
                        )
                    except Exception:
                        pass

                    for sub in child.winfo_children():

                        try:
                            sub.configure(
                                bg=SIDEBAR
                            )
                        except Exception:
                            pass

    # ========================================================
    # STOP
    # ========================================================

    def stop_current(self):

        self.stop_event.set()

        if self.cap:

            try:
                self.cap.release()
            except Exception:
                pass

        self.cap = None

        self.current_mode = ""

        self.status_text("SYSTEM READY")

        self.camera_badge.config(
            text="● NO SOURCE",
            fg=MUTED
        )

        self.log(
            "Current analytics mode stopped."
        )

    # ========================================================
    # STATUS
    # ========================================================

    def status_text(self, text):

        self.header_status.config(
            text=f"●  {text}"
        )

        self.status_color(
            text
        )

    def status_color(self, text):

        if "RUNNING" in text:

            self.header_status.config(
                fg=GREEN
            )

            self.system_dot.config(
                fg=GREEN
            )

        elif "ERROR" in text:

            self.header_status.config(
                fg=RED
            )

            self.system_dot.config(
                fg=RED
            )

        else:

            self.header_status.config(
                fg=GREEN
            )

            self.system_dot.config(
                fg=GREEN
            )

    # ========================================================
    # SOURCE SELECTOR
    # ========================================================

    def ask_source(
        self,
        title,
        allow_training=False
    ):

        w = tk.Toplevel(
            self.root
        )

        w.title(title)

        w.geometry(
            "560x500"
        )

        w.configure(
            bg=BG
        )

        w.transient(
            self.root
        )

        w.grab_set()

        result = {
            "source": None
        }

        # Header
        tk.Label(
            w,
            text=title,
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 17, "bold")
        ).pack(
            pady=(25, 5)
        )

        tk.Label(
            w,
            text="Select an input source",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9)
        ).pack(
            pady=(0, 20)
        )

        def choose(value):

            result["source"] = value

            w.destroy()

        self.source_button(
            w,
            "VIDEO",
            "Person test video",
            lambda: choose(PERSON_VIDEO)
        )

        self.source_button(
            w,
            "VIDEO",
            "Vehicle test video",
            lambda: choose(VEHICLE_VIDEO)
        )

        self.source_button(
            w,
            "FILE",
            "Select video file",
            lambda: choose(
                self.select_video()
            )
        )

        self.source_button(
            w,
            "CAM",
            "Webcam 0",
            lambda: choose(0)
        )

        self.source_button(
            w,
            "CAM",
            "Custom webcam index",
            lambda: choose(
                self.webcam_index()
            )
        )

        self.source_button(
            w,
            "IP",
            "RTSP / IP camera",
            lambda: choose(
                self.rtsp()
            )
        )

        tk.Button(
            w,
            text="CANCEL",
            command=w.destroy,
            bg=CARD2,
            fg=MUTED,
            activebackground=CARD,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            padx=25,
            pady=9
        ).pack(
            pady=18
        )

        self.root.wait_window(w)

        return result["source"]

    def source_button(
        self,
        parent,
        icon,
        title,
        command
    ):

        frame = tk.Frame(
            parent,
            bg=CARD
        )

        frame.pack(
            fill="x",
            padx=35,
            pady=4
        )

        button = tk.Button(
            frame,
            text=f"{icon}   {title}",
            command=command,
            bg=CARD,
            fg=TEXT,
            activebackground=BLUE,
            activeforeground="white",
            relief="flat",
            bd=0,
            anchor="w",
            font=("Segoe UI", 10, "bold"),
            padx=15,
            pady=11,
            cursor="hand2"
        )

        button.pack(
            fill="x"
        )

    def select_video(self):

        return filedialog.askopenfilename(
            filetypes=[
                (
                    "Video files",
                    "*.mp4 *.avi *.mov *.mkv"
                ),
                (
                    "All files",
                    "*.*"
                )
            ]
        )

    def webcam_index(self):

        return simpledialog.askinteger(
            "Webcam",
            "Enter webcam index",
            initialvalue=0,
            parent=self.root
        )

    def rtsp(self):

        return simpledialog.askstring(
            "RTSP",
            "Enter RTSP URL",
            parent=self.root
        )

    # ========================================================
    # START STREAM
    # ========================================================

    def start_stream(
        self,
        mode_name,
        source,
        processor
    ):

        self.stop_current()

        self.stop_event = threading.Event()

        self.current_mode = mode_name
        self.current_source = source

        self.set_mode_active(
            mode_name
        )

        self.status_text(
            f"{mode_name} RUNNING"
        )

        self.camera_badge.config(
            text="● LIVE SOURCE",
            fg=GREEN
        )

        self.log(
            f"{mode_name} started: {source}"
        )

        # The bottom LIVE EVENT LOGS table is populated from events
        # successfully stored by backend.event_store.
        self.live_log_status.config(
            text=f"● LIVE | {self.event_counter} EVENTS"
        )

        def worker():

            self.cap = cv2.VideoCapture(
                source
            )

            if not self.cap.isOpened():

                self.root.after(
                    0,
                    lambda: messagebox.showerror(
                        "Camera",
                        "Could not open source."
                    )
                )

                self.root.after(
                    0,
                    lambda: self.status_text(
                        "SYSTEM READY"
                    )
                )

                return

            frame_no = 0
            last_evidence = 0

            while not self.stop_event.is_set():

                ok, frame = self.cap.read()

                if not ok:
                    break

                frame_no += 1

                try:

                    if mode_name == "MODE 3":

                        out = processor.process(
                            frame,
                            frame_no
                        )

                    else:

                        out = processor.process(
                            frame
                        )

                except Exception as e:

                    self.root.after(
                        0,
                        lambda e=e: self.log(
                            f"{mode_name} ERROR: {e}"
                        )
                    )

                    self.root.after(
                        0,
                        lambda: self.status_text(
                            "SYSTEM ERROR"
                        )
                    )

                    break

                # ==========================================
                # PROCESS EVENTS
                # ==========================================

                events = getattr(
                    processor,
                    "last_events",
                    []
                ) or []

                for ev in events:

                    event_name = ev.get(
                        "event",
                        "AI_EVENT"
                    )

                    event_key = (
                        mode_name,
                        event_name,
                        ev.get("track_id"),
                        ev.get("person_name"),
                        ev.get("plate_number")
                    )

                    now = time.time()

                    last_event = (
                        self._last_event_times
                        .get(
                            event_key,
                            0
                        )
                    )

                    if now - last_event < 5:
                        continue

                    self._last_event_times[
                        event_key
                    ] = now

                    stamp = datetime.now()

                    # ======================================
                    # MODE
                    # ======================================

                    if mode_name == "MODE 1":

                        db_mode = "vehicle_tracking"

                        specs = dict(ev)

                    elif mode_name == "MODE 2":

                        db_mode = "face_recognition"

                        specs = dict(ev)

                    elif mode_name == "MODE 3":

                        db_mode = "anpr"

                        specs = dict(ev)

                    else:

                        db_mode = "security"

                        specs = dict(ev)

                    specs["zone"] = os.getenv(
                        "IBVAP_DEFAULT_ZONE",
                        "UNKNOWN"
                    )

                    specs["description"] = (
                        f"{event_name} generated by {db_mode}"
                    )

                    # ======================================
                    # EVIDENCE
                    # ======================================

                    _, saved_image, _ = (
                        self.evidence_manager.record(
                            out,
                            "CAM-01",
                            db_mode,
                            event_name,
                            specs,
                            stamp
                        )
                    )

                    screenshot_location = ""

                    if saved_image:

                        try:

                            screenshot_location = str(
                                saved_image.relative_to(
                                    ROOT
                                )
                            ).replace(
                                "/",
                                "\\"
                            )

                        except Exception:

                            screenshot_location = str(
                                saved_image
                            )

                    payload = {

                        "cam_no": "CAM-01",

                        "mode": db_mode,

                        "timestamp":
                            stamp.strftime(
                                "%Y-%m-%d %H:%M:%S"
                            ),

                        "event": event_name,

                        "screenshot_location":
                            screenshot_location,

                        "specifications":
                            specs
                    }

                    # ======================================
                    # UPDATE UI STATISTICS
                    # ======================================

                    event_lower = event_name.lower()

                    if (
                        "vehicle" in event_lower
                        or "car" in event_lower
                        or "truck" in event_lower
                        or "motor" in event_lower
                    ):

                        self.stats["vehicles"] += 1

                    if "person" in event_lower:

                        self.stats["persons"] += 1

                    if (
                        "plate" in event_lower
                        or "anpr" in event_lower
                    ):

                        self.stats["plates"] += 1

                    if (
                        "alert" in event_lower
                        or "intrusion" in event_lower
                        or "security" in event_lower
                        or "violation" in event_lower
                    ):

                        self.stats["alerts"] += 1

                    self.root.after(
                        0,
                        self.refresh_stats
                    )

                    # ======================================
                    # DATABASE
                    # ======================================

                    try:

                        event_id = save_event_bundle(
                            "CAM-01",
                            db_mode,
                            event_name,
                            specs,
                            payload[
                                "screenshot_location"
                            ],
                            stamp
                        )

                        payload[
                            "event_id"
                        ] = event_id

                        # Add the successfully stored event to the
                        # live event table. The snapshot path is the same
                        # path stored with the SQLite event bundle.
                        live_log_text = self.create_live_log(payload)

                        self.root.after(
                            0,
                            lambda eid=event_id,
                                   ts=payload["timestamp"],
                                   et=event_name,
                                   snap=payload["screenshot_location"],
                                   ll=live_log_text:
                            self.add_event_log(
                                eid,
                                ts,
                                et,
                                snap,
                                ll
                            )
                        )

                        self.root.after(
                            0,
                            lambda p=payload:
                            self.log(
                                "DB EVENT: "
                                +
                                json.dumps(
                                    p,
                                    default=str
                                )
                            )
                        )

                    except Exception as db_exc:

                        self.root.after(
                            0,
                            lambda e=db_exc:
                            self.log(
                                "SQLite/RAG unavailable: "
                                +
                                str(e)
                            )
                        )

                # ==========================================
                # HEARTBEAT EVIDENCE
                # ==========================================

                now = time.time()

                if now - last_evidence >= 300:

                    stamp = datetime.now()

                    day = stamp.strftime(
                        "%Y%m%d"
                    )

                    folder = (
                        EVIDENCE
                        / "heartbeats"
                        / day
                    )

                    folder.mkdir(
                        parents=True,
                        exist_ok=True
                    )

                    name = stamp.strftime(
                        "%H%M%S_%f"
                    )[:-3]

                    cv2.imwrite(
                        str(
                            folder
                            /
                            f"CAM-01_heartbeat_{name}_frame_{frame_no}.jpg"
                        ),
                        out
                    )

                    last_evidence = now

                # ==========================================
                # DISPLAY FRAME
                # ==========================================

                rgb = cv2.cvtColor(
                    out,
                    cv2.COLOR_BGR2RGB
                )

                im = Image.fromarray(
                    rgb
                )

                im.thumbnail(
                    (1000, 680),
                    Image.LANCZOS
                )

                ph = ImageTk.PhotoImage(
                    im
                )

                def update(
                    ph=ph
                ):

                    self.photo = ph

                    self.video.config(
                        image=ph,
                        text=""
                    )

                self.root.after(
                    0,
                    update
                )

            # ==============================================
            # STREAM FINISHED
            # ==============================================

            if self.cap:

                try:
                    self.cap.release()
                except Exception:
                    pass

            self.cap = None

            self.root.after(
                0,
                lambda: self.status_text(
                    "SYSTEM READY"
                )
            )

            self.root.after(
                0,
                lambda: self.camera_badge.config(
                    text="● NO SOURCE",
                    fg=MUTED
                )
            )

        self.thread = threading.Thread(
            target=worker,
            daemon=True
        )

        self.thread.start()

    # ========================================================
    # STATISTICS
    # ========================================================

    def refresh_stats(self):

        self.vehicle_card.config(
            text=str(
                self.stats["vehicles"]
            )
        )

        self.person_card.config(
            text=str(
                self.stats["persons"]
            )
        )

        self.plate_card.config(
            text=str(
                self.stats["plates"]
            )
        )

        self.alert_card.config(
            text=str(
                self.stats["alerts"]
            )
        )

    # ========================================================
    # MODE 1
    # ========================================================

    def open_mode1(self):

        src = self.ask_source(
            "MODE 1 - PERSON & VEHICLE TRACKING"
        )

        if src is None:
            return

        try:

            p = Mode1Processor(
                str(MODEL1)
            )

        except Exception as e:

            messagebox.showerror(
                "Mode 1",
                str(e)
            )

            return

        self.start_stream(
            "MODE 1",
            src,
            p
        )

    # ========================================================
    # MODE 2
    # ========================================================

    def open_mode2(self):

        menu = tk.Toplevel(
            self.root
        )

        menu.title(
            "MODE 2 | FACE RECOGNITION"
        )

        menu.geometry(
            "620x600"
        )

        menu.configure(
            bg=BG
        )

        menu.transient(
            self.root
        )

        tk.Label(
            menu,
            text="FACE RECOGNITION",
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 20, "bold")
        ).pack(
            pady=(25, 5)
        )

        tk.Label(
            menu,
            text="Buffalo_L face embedding pipeline",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9)
        ).pack(
            pady=(0, 20)
        )

        # Training card
        train_box = tk.Frame(
            menu,
            bg=CARD
        )

        train_box.pack(
            fill="x",
            padx=35,
            pady=8
        )

        tk.Label(
            train_box,
            text="01",
            bg=CARD,
            fg=PURPLE,
            font=("Segoe UI", 18, "bold")
        ).pack(
            side="left",
            padx=18
        )

        train_text = tk.Frame(
            train_box,
            bg=CARD
        )

        train_text.pack(
            side="left",
            fill="x",
            expand=True,
            pady=15
        )

        tk.Label(
            train_text,
            text="REGISTER / TRAIN PERSON",
            bg=CARD,
            fg=TEXT,
            font=("Segoe UI", 10, "bold")
        ).pack(
            anchor="w"
        )

        tk.Label(
            train_text,
            text="Capture 150 face samples and build embeddings.",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 8)
        ).pack(
            anchor="w",
            pady=3
        )

        tk.Button(
            train_text,
            text="CAPTURE 150 + TRAIN",
            command=lambda:
            self.capture_and_train_person(menu),
            bg=PURPLE,
            fg="white",
            activebackground="#6D28D9",
            activeforeground="white",
            relief="flat",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            pady=8
        ).pack(
            fill="x",
            pady=(8, 0)
        )

        # Recognition card
        run_box = tk.Frame(
            menu,
            bg=CARD
        )

        run_box.pack(
            fill="x",
            padx=35,
            pady=8
        )

        tk.Label(
            run_box,
            text="02",
            bg=CARD,
            fg=GREEN,
            font=("Segoe UI", 18, "bold")
        ).pack(
            side="left",
            padx=18
        )

        run_text = tk.Frame(
            run_box,
            bg=CARD
        )

        run_text.pack(
            side="left",
            fill="x",
            expand=True,
            pady=15
        )

        tk.Label(
            run_text,
            text="RUN FACE RECOGNITION",
            bg=CARD,
            fg=TEXT,
            font=("Segoe UI", 10, "bold")
        ).pack(
            anchor="w"
        )

        tk.Label(
            run_text,
            text="Analyze video, webcam or RTSP camera.",
            bg=CARD,
            fg=MUTED,
            font=("Segoe UI", 8)
        ).pack(
            anchor="w",
            pady=3
        )

        tk.Button(
            run_text,
            text="RUN RECOGNITION",
            command=lambda:
            self.start_face_recognition(menu),
            bg=GREEN,
            fg="white",
            activebackground="#16A34A",
            activeforeground="white",
            relief="flat",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            pady=8
        ).pack(
            fill="x",
            pady=(8, 0)
        )

        model_exists = (
            ROOT
            / "models"
            / "face_embeddings.pkl"
        ).exists()

        status = (
            "● FACE DATABASE READY"
            if model_exists
            else "● FACE DATABASE NOT TRAINED"
        )

        status_color = (
            GREEN
            if model_exists
            else ORANGE
        )

        tk.Label(
            menu,
            text=status,
            bg=BG,
            fg=status_color,
            font=("Segoe UI", 10, "bold")
        ).pack(
            pady=20
        )

        tk.Button(
            menu,
            text="CLOSE",
            command=menu.destroy,
            bg=CARD2,
            fg=MUTED,
            activebackground=CARD,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            padx=30,
            pady=9
        ).pack()

    def capture_and_train_person(
        self,
        parent_menu=None
    ):

        name = simpledialog.askstring(
            "Register Person",
            "Enter the person's name:",
            parent=self.root
        )

        if not name or not name.strip():
            return

        self.log(
            f"MODE 2: Starting 150-image capture for '{name.strip()}'."
        )

        try:

            person_name, count = capture_face_samples(
                name.strip(),
                sample_count=150,
                camera_index=0
            )

            self.log(
                f"MODE 2: Captured {count}/150 images for {person_name}."
            )

            model_file = (
                ROOT
                / "models"
                / "face_embeddings.pkl"
            )

            if not model_file.exists():

                raise RuntimeError(
                    "Face samples were captured, "
                    "but the Buffalo_L embedding database "
                    "was not created."
                )

            processor = Mode2FaceProcessor()

            processor.reload_database()

            images = count
            people = len(
                processor.database
            )

            self.log(
                f"MODE 2: Training completed — "
                f"{images} captured images, "
                f"{people} registered people."
            )

            messagebox.showinfo(
                "Training Completed",
                f"Face training completed successfully.\n\n"
                f"Person: {person_name}\n"
                f"Images captured: {count}\n"
                f"Registered people: {people}",
                parent=self.root
            )

            if (
                parent_menu
                and parent_menu.winfo_exists()
            ):

                parent_menu.destroy()

            self.open_mode2()

        except Exception as e:

            self.log(
                f"MODE 2 training error: {e}"
            )

            messagebox.showerror(
                "Face Training",
                f"Face training could not be completed.\n\n{e}",
                parent=self.root
            )

    def start_face_recognition(
        self,
        parent_menu=None
    ):

        model_file = (
            ROOT
            / "models"
            / "face_embeddings.pkl"
        )

        if not model_file.exists():

            messagebox.showwarning(
                "Face Database Not Ready",
                "Please capture 150 images and train first.",
                parent=self.root
            )

            return

        src = self.ask_source(
            "MODE 2 - FACE RECOGNITION"
        )

        if src is None:
            return

        if (
            parent_menu
            and parent_menu.winfo_exists()
        ):

            parent_menu.destroy()

        try:

            processor = Mode2FaceProcessor()

        except Exception as e:

            messagebox.showerror(
                "Mode 2",
                str(e)
            )

            return

        self.start_stream(
            "MODE 2",
            src,
            processor
        )

    # ========================================================
    # MODE 3
    # ========================================================

    def open_mode3(self):

        if not PLATE_MODEL_PATH.exists():

            messagebox.showerror(
                "ANPR Model Missing",
                f"New license-plate model was not found:\n\n"
                f"{PLATE_MODEL_PATH}\n\n"
                "Place the trained model at "
                "models/license_plate_best.pt."
            )

            return

        src = self.ask_source(
            "MODE 3 - ANPR + PaddleOCR"
        )

        if src is None:
            return

        try:

            p = Mode3ANPRProcessor(
                PLATE_MODEL_PATH,
                conf=PLATE_CONFIDENCE,
                ocr_conf=PLATE_OCR_CONFIDENCE,
                ocr_interval=PLATE_OCR_INTERVAL,
                min_observations=PLATE_MIN_OBSERVATIONS,
                agreement=PLATE_OCR_AGREEMENT,
            )

        except Exception as e:

            messagebox.showerror(
                "Mode 3",
                str(e)
            )

            return

        self.log(
            f"ANPR model: {PLATE_MODEL_PATH.name}"
        )

        self.log(
            "OCR engine: PaddleOCR"
        )

        self.start_stream(
            "MODE 3",
            src,
            p
        )

    # ========================================================
    # MODE 4 ROI
    # ========================================================

    def select_restricted_roi(
        self,
        source
    ):

        cap = cv2.VideoCapture(
            source
        )

        if not cap.isOpened():

            messagebox.showerror(
                "Mode 4",
                "Could not open the selected source."
            )

            return None

        ok, frame = cap.read()

        cap.release()

        if not ok or frame is None:

            messagebox.showerror(
                "Mode 4",
                "Could not read the first frame."
            )

            return None

        points = []

        window = (
            "IBVAP MODE 4 - DRAW RESTRICTED ZONE"
        )

        def mouse(
            event,
            x,
            y,
            flags,
            param
        ):

            if event == cv2.EVENT_LBUTTONDOWN:

                points.append(
                    (
                        int(x),
                        int(y)
                    )
                )

        cv2.namedWindow(
            window,
            cv2.WINDOW_NORMAL
        )

        cv2.setMouseCallback(
            window,
            mouse
        )

        while True:

            display = frame.copy()

            if points:

                import numpy as np

                pts = np.array(
                    points,
                    dtype="int32"
                )

                if len(points) >= 3:

                    overlay = display.copy()

                    cv2.fillPoly(
                        overlay,
                        [pts],
                        (0, 0, 180)
                    )

                    display = cv2.addWeighted(
                        overlay,
                        0.18,
                        display,
                        0.82,
                        0
                    )

                    cv2.polylines(
                        display,
                        [pts],
                        True,
                        (0, 0, 255),
                        3,
                        cv2.LINE_AA
                    )

                else:

                    cv2.polylines(
                        display,
                        [pts],
                        False,
                        (0, 0, 255),
                        2,
                        cv2.LINE_AA
                    )

                for i, (px, py) in enumerate(
                    points,
                    1
                ):

                    cv2.circle(
                        display,
                        (px, py),
                        5,
                        (0, 255, 255),
                        -1
                    )

                    cv2.putText(
                        display,
                        str(i),
                        (px + 7, py - 7),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (0, 255, 255),
                        2
                    )

            instructions = [
                "IBVAP MODE 4 | RESTRICTED ZONE",
                "LEFT CLICK  → Add point",
                "ENTER       → Confirm ROI",
                "R / C       → Reset",
                "ESC         → Cancel",
            ]

            for i, text in enumerate(
                instructions
            ):

                cv2.putText(
                    display,
                    text,
                    (15, 30 + i * 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65 if i == 0 else 0.52,
                    (
                        (0, 255, 255)
                        if i == 0
                        else
                        (255, 255, 255)
                    ),
                    2,
                    cv2.LINE_AA
                )

            cv2.imshow(
                window,
                display
            )

            key = cv2.waitKey(
                30
            ) & 0xFF

            if key in (13, 10):

                if len(points) >= 3:
                    break

            elif key in (
                ord("r"),
                ord("R"),
                ord("c"),
                ord("C")
            ):

                points.clear()

            elif key == 27:

                points.clear()

                break

        cv2.destroyWindow(
            window
        )

        return (
            points
            if len(points) >= 3
            else None
        )

    # ========================================================
    # MODE 4
    # ========================================================

    def open_mode4(self):

        src = self.ask_source(
            "MODE 4 - INTRUSION + USER-DRAWN ROI"
        )

        if src is None:
            return

        points = self.select_restricted_roi(
            src
        )

        if not points:

            self.log(
                "MODE 4 cancelled: no valid ROI."
            )

            return

        try:

            p = Mode4SecurityProcessor(
                str(MODEL1),
                zone_points=points
            )

        except Exception as e:

            messagebox.showerror(
                "Mode 4",
                str(e)
            )

            return

        self.log(
            f"MODE 4 started: "
            f"{len(points)}-point restricted zone."
        )

        self.start_stream(
            "MODE 4",
            src,
            p
        )

    # ========================================================
    # INVESTIGATION ASSISTANT
    # ========================================================

    def open_investigation(self):

        w = tk.Toplevel(
            self.root
        )

        w.title(
            "IBVAP | INVESTIGATION ASSISTANT"
        )

        w.geometry(
            "950x720"
        )

        w.configure(
            bg=BG
        )

        w.transient(
            self.root
        )

        tk.Label(
            w,
            text="INVESTIGATION ASSISTANT",
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 20, "bold")
        ).pack(
            pady=(20, 4)
        )

        tk.Label(
            w,
            text="RAG → Event Documents → pgvector → PostgreSQL → Ollama",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9)
        ).pack(
            pady=(0, 15)
        )

        frame = tk.Frame(
            w,
            bg=BG
        )

        frame.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=10
        )

        tk.Label(
            frame,
            text="Ask an investigation question",
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 10, "bold")
        ).pack(
            anchor="w"
        )

        question = tk.Text(
            frame,
            height=4,
            bg=CARD,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            bd=0,
            font=("Segoe UI", 10),
            padx=12,
            pady=12
        )

        question.pack(
            fill="x",
            pady=8
        )

        question.insert(
            "1.0",
            "What happened on CAM-01?"
        )

        result = tk.Text(
            frame,
            height=25,
            bg=VIDEO_BG,
            fg="#CBD5E1",
            insertbackground=TEXT,
            relief="flat",
            bd=0,
            font=("Consolas", 9),
            padx=15,
            pady=15,
            wrap="word",
            state="disabled"
        )

        result.pack(
            fill="both",
            expand=True,
            pady=8
        )

        def run_query():

            q = question.get(
                "1.0",
                "end"
            ).strip()

            if not q:
                return

            result.configure(
                state="normal"
            )

            result.delete(
                "1.0",
                "end"
            )

            result.insert(
                "end",
                "INVESTIGATING...\n\n"
            )

            result.configure(
                state="disabled"
            )

            def worker():

                try:

                    from investigation.client import investigate

                    data = investigate(
                        q
                    )

                    output = (
                        data.get("report")
                        or
                        data.get("answer", "")
                    )

                except Exception as exc:

                    output = (
                        "Investigation error:\n"
                        + str(exc)
                    )

                def show():

                    result.configure(
                        state="normal"
                    )

                    result.delete(
                        "1.0",
                        "end"
                    )

                    result.insert(
                        "end",
                        output
                    )

                    result.configure(
                        state="disabled"
                    )

                self.root.after(
                    0,
                    show
                )

            threading.Thread(
                target=worker,
                daemon=True
            ).start()

        tk.Button(
            frame,
            text="⌕  INVESTIGATE",
            command=run_query,
            bg=BLUE,
            fg="white",
            activebackground=BLUE_HOVER,
            activeforeground="white",
            relief="flat",
            bd=0,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
            pady=11
        ).pack(
            fill="x",
            pady=5
        )

    # ========================================================
    # CLOSE
    # ========================================================

    def close(self):

        self.stop_event.set()

        if self.cap:

            try:
                self.cap.release()
            except Exception:
                pass

        self.root.destroy()


# ============================================================
# MAIN
# ============================================================

def main():

    root = tk.Tk()

    app = IBVAPDashboard(
        root
    )

    root.mainloop()


if __name__ == "__main__":
    main()
