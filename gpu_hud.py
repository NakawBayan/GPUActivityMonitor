import ctypes
import argparse
import csv
import io
import os
import queue
import struct
import subprocess
import threading
import tkinter as tk
import traceback
from pathlib import Path
from urllib.parse import urlsplit

import pystray
from PIL import Image, ImageDraw, ImageTk
import windows_gpu_memory

REFRESH_MS = 1000
CREATE_NO_WINDOW = 0x08000000

BG_MAIN = "#1e1e1e"
BG_PANEL = "#262626"
BG_BAR = "#333333"
FG_TEXT = "#e5e5e5"
FG_DIM = "#aaaaaa"
TRANS_KEY = "#ff00ff"

HUD_W = 360
HEADER_H = 26
COMPACT_H = 152
EXPANDED_H = 265
MINI_H = 30
TASKBAR_PAD = 56
EDGE_PAD = 12


def initial_position(root):
    """Place the HUD inside the primary display's usable work area."""
    class Rect(ctypes.Structure):
        _fields_ = [(name, ctypes.c_long) for name in ("left", "top", "right", "bottom")]

    area = Rect()
    if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0):
        left, top, right, bottom = area.left, area.top, area.right, area.bottom
    else:
        left, top = 0, 0
        right, bottom = root.winfo_screenwidth(), root.winfo_screenheight() - TASKBAR_PAD
    return max(left, right - HUD_W - EDGE_PAD), max(top, bottom - COMPACT_H - EDGE_PAD)


def run_cmd(cmd, env=None):
    try:
        return subprocess.check_output(
            cmd,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=CREATE_NO_WINDOW,
            timeout=2
        ).strip()
    except Exception:
        return ""


def get_gpu_name():
    out = run_cmd([
        "nvidia-smi",
        "--query-gpu=name",
        "--format=csv,noheader"
    ])
    if not out:
        return ""
    name = out.splitlines()[0].strip()
    return name.replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "")


def get_gpu_stats():
    out = run_cmd([
        "nvidia-smi",
        "--query-gpu=temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,clocks.gr",
        "--format=csv,noheader,nounits"
    ])
    if not out:
        return None
    parts = [p.strip() for p in out.splitlines()[0].split(",")]
    try:
        return {
            "temp": int(parts[0]),
            "util": int(parts[1]),
            "mem_used": int(parts[2]),
            "mem_total": int(parts[3]),
            "power": float(parts[4]),
            "clock": int(parts[5]),
        }
    except Exception:
        return None


def get_ollama_models():
    # A server can listen on all interfaces, but a client must connect to a
    # concrete address. Change only this child process, never the system env.
    env = os.environ.copy()
    host = env.get("OLLAMA_HOST", "").strip()
    try:
        parsed = urlsplit(host if "://" in host else "http://" + host)
        if parsed.hostname == "0.0.0.0":
            env["OLLAMA_HOST"] = host.replace("0.0.0.0", "127.0.0.1", 1)
        elif parsed.hostname == "::" and "[::]" in host:
            env["OLLAMA_HOST"] = host.replace("[::]", "[::1]", 1)
    except ValueError:
        pass
    out = run_cmd(["ollama", "ps"], env=env)
    if not out:
        return None
    return [line.strip() for line in out.splitlines()[1:] if line.strip()]


def get_top_processes(gpu_name=""):
    out = run_cmd([
        "nvidia-smi",
        "--id=0",
        "--query-compute-apps=pid,process_name,used_memory",
        "--format=csv,noheader,nounits"
    ])
    nvidia = {}
    for parts in csv.reader(io.StringIO(out)):
        if len(parts) >= 3 and parts[0].strip().isdigit():
            pid = int(parts[0].strip())
            name = parts[1].strip().split("\\")[-1]
            nvidia[pid] = (name, parts[2].strip())

    # Windows provides per-process dedicated memory where NVIDIA returns N/A
    # in WDDM mode. Use only the adapter matching the selected NVIDIA GPU.
    try:
        rows = windows_gpu_memory.get_process_memory(gpu_name)
    except Exception:
        rows = None
    lines = []
    seen = set()
    if rows is not None:
        for pid, name, used in rows:
            if name == f"PID {pid}" and pid in nvidia:
                name = nvidia[pid][0]
            amount = f"{used / 1048576:.0f} MiB" if used >= 1048576 else "<1 MiB"
            label = name if name == f"PID {pid}" else f"{name} (PID {pid})"
            lines.append(f"{label}: {amount}")
            seen.add(pid)

    for pid, (name, memory) in nvidia.items():
        if pid not in seen:
            amount = f"{memory} MiB" if memory.isdigit() else "VRAM unavailable"
            lines.append(f"{name} (PID {pid}): {amount}")
    if rows is None and not lines:
        return ["Windows GPU process counters unavailable"]
    return lines


def pick_color(pct):
    if pct < 60:
        return "#2ecc71"
    elif pct < 85:
        return "#f1c40f"
    return "#e74c3c"


def make_circle_icon(color_hex):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((6, 6, 58, 58), fill=color_hex, outline="#1e1e1e", width=5)
    return img


def make_windows_icon(image, size):
    """Create an owned Windows icon from the same artwork used by the tray."""
    data = io.BytesIO()
    image.save(data, format="ICO", sizes=[(size, size)])
    ico = data.getvalue()
    byte_count, offset = struct.unpack_from("<II", ico, 14)
    resource = ico[offset:offset + byte_count]
    buf = (ctypes.c_ubyte * len(resource)).from_buffer_copy(resource)
    create = ctypes.windll.user32.CreateIconFromResourceEx
    create.argtypes = [ctypes.POINTER(ctypes.c_ubyte), ctypes.c_uint32, ctypes.c_int,
                       ctypes.c_uint32, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
    create.restype = ctypes.c_void_p
    handle = create(buf, len(resource), True, 0x00030000, size, size, 0)
    if not handle:
        raise ctypes.WinError()
    return handle


def enable_taskbar_alt_tab(tk_root):
    """Force frameless window to still appear in Windows Taskbar and Alt+Tab."""
    try:
        GWL_EXSTYLE = -20
        WS_EX_APPWINDOW = 0x00040000
        WS_EX_TOOLWINDOW = 0x00000080
        hwnd = ctypes.windll.user32.GetParent(tk_root.winfo_id())
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        tk_root.wm_withdraw()
        tk_root.after(10, tk_root.wm_deiconify)
    except Exception:
        pass


class GpuHud:
    def __init__(self, root, use_tray=True, use_taskbar=True):
        self.root = root
        self.use_tray = use_tray
        self.use_taskbar = use_taskbar
        self.gpu_name = ""
        self.title_text = f"GPU Activity Monitor - {self.gpu_name}" if self.gpu_name else "GPU Activity Monitor"
        self.root.title(self.title_text)
        self._topmost = True
        self.root.attributes("-topmost", self._topmost)
        self.root.overrideredirect(True)
        self.root.configure(bg=TRANS_KEY, highlightthickness=0)
        self.root.wm_attributes("-transparentcolor", TRANS_KEY)

        self._drag_x = 0
        self._drag_y = 0
        self._minimized = False
        self._expanded = False
        self._models_visible = False
        self._header_visible = False
        self._normal_geo = None
        self._status_color = None
        self._taskbar_image = None
        self._windows_icons = ()
        self.tray_icon = None
        self._stop = threading.Event()
        self._gpu_results = queue.Queue(maxsize=1)
        self._detail_results = queue.Queue(maxsize=1)
        self._model_results = queue.Queue(maxsize=1)
        self._latest_stats = None
        self._has_gpu_result = False
        self._latest_details = (None, "")
        self._latest_models = None
        self._models_checked = False
        self._actions = queue.Queue()

        # Place in lower-right corner above taskbar
        x, y = initial_position(self.root)
        self.root.geometry(f"{HUD_W}x{COMPACT_H}+{x}+{y}")

        # --- Transparent fixed-height header slot ---
        self.header_slot = tk.Frame(root, bg=TRANS_KEY, height=HEADER_H, highlightthickness=0)
        self.header_slot.pack(fill="x", side="top")
        self.header_slot.pack_propagate(False)

        self.header_content = tk.Frame(self.header_slot, bg="#181818")

        self.header_label = tk.Label(
            self.header_content,
            text=self.title_text,
            fg="#ffffff", bg="#181818",
            font=("Segoe UI", 9, "bold"),
            cursor="fleur"
        )
        self.header_label.pack(side="left", anchor="w", padx=(6, 0))
        self.header_label.bind("<Button-1>", self.start_move)
        self.header_label.bind("<B1-Motion>", self.do_move)
        self.header_content.bind("<Button-1>", self.start_move)
        self.header_content.bind("<B1-Motion>", self.do_move)

        btn_cfg = {
            "bg": "#181818", "fg": "#bbbbbb",
            "activebackground": "#3a3a3a", "activeforeground": "#ffffff",
            "bd": 0, "highlightthickness": 0, "width": 3,
            "font": ("Segoe UI", 9), "cursor": "hand2"
        }
        tk.Button(self.header_content, text="✕", command=self.quit_app, **btn_cfg).pack(side="right")
        tk.Button(self.header_content, text="□", command=self.toggle_expand, **btn_cfg).pack(side="right")
        tk.Button(self.header_content, text="—", command=self.toggle_mini, **btn_cfg).pack(side="right")

        self.pin_btn = tk.Button(
            self.header_content, text="📌", command=self.toggle_topmost,
            bg="#181818", fg="#2ecc71",
            activebackground="#3a3a3a", activeforeground="#2ecc71",
            bd=0, highlightthickness=0, width=3,
            font=("Segoe UI", 8), cursor="hand2"
        )
        self.pin_btn.pack(side="right")

        # --- Single-line Mini Bar ---
        self.mini_frame = tk.Frame(
            root, bg=BG_MAIN, height=MINI_H,
            highlightbackground="#3a3a3a", highlightthickness=1
        )
        self.mini_frame.bind("<Button-1>", self.start_move)
        self.mini_frame.bind("<B1-Motion>", self.do_move)
        self.mini_frame.bind("<Double-Button-1>", lambda e: self.toggle_mini())

        self.mini_dot = tk.Label(self.mini_frame, text="●", fg="#f1c40f", bg=BG_MAIN, font=("Segoe UI", 9))
        self.mini_dot.pack(side="left", padx=(6, 4))
        self.mini_dot.bind("<Button-1>", self.start_move)
        self.mini_dot.bind("<B1-Motion>", self.do_move)

        self.mini_gpu_lbl = tk.Label(self.mini_frame, text="GPU --%", fg=FG_TEXT, bg=BG_MAIN, font=("Consolas", 8))
        self.mini_gpu_lbl.pack(side="left")
        self.mini_gpu_cv = tk.Canvas(self.mini_frame, width=82, height=10, bg=BG_BAR, highlightthickness=0)
        self.mini_gpu_cv.pack(side="left", padx=(4, 10))
        self.mini_gpu_bar = self.mini_gpu_cv.create_rectangle(0, 0, 0, 10, fill="#2ecc71", width=0)

        self.mini_vram_lbl = tk.Label(self.mini_frame, text="VRAM --%", fg=FG_TEXT, bg=BG_MAIN, font=("Consolas", 8))
        self.mini_vram_lbl.pack(side="left")
        self.mini_vram_cv = tk.Canvas(self.mini_frame, width=82, height=10, bg=BG_BAR, highlightthickness=0)
        self.mini_vram_cv.pack(side="left", padx=(4, 6))
        self.mini_vram_bar = self.mini_vram_cv.create_rectangle(0, 0, 0, 10, fill="#2ecc71", width=0)

        # --- Full Body container ---
        self.body = tk.Frame(
            root, bg=BG_MAIN,
            highlightbackground="#3a3a3a", highlightthickness=1
        )
        self.body.pack(fill="both", expand=True)

        util_row = tk.Frame(self.body, bg=BG_MAIN)
        util_row.pack(fill="x", padx=10, pady=(2, 1))

        self.util_text = tk.Label(
            util_row, text="GPU Utilization: --%",
            fg=FG_TEXT, bg=BG_MAIN, font=("Segoe UI", 9), anchor="w"
        )
        self.util_text.pack(side="left")

        self.warn_label = tk.Label(
            util_row, text="WAITING FOR GPU",
            fg="#f1c40f", bg="#333022",
            font=("Segoe UI", 8, "bold"),
            anchor="e", padx=6, pady=1
        )
        self.warn_label.pack(side="right")

        self.util_canvas = tk.Canvas(self.body, height=11, bg=BG_BAR, highlightthickness=0)
        self.util_canvas.pack(fill="x", padx=10, pady=(1, 5))
        self.util_bar = self.util_canvas.create_rectangle(0, 0, 0, 11, fill="#2ecc71", width=0)

        self.vram_text = tk.Label(
            self.body, text="VRAM: -- / -- MiB",
            fg=FG_TEXT, bg=BG_MAIN, font=("Segoe UI", 9)
        )
        self.vram_text.pack(anchor="w", padx=10)
        self.vram_canvas = tk.Canvas(self.body, height=11, bg=BG_BAR, highlightthickness=0)
        self.vram_canvas.pack(fill="x", padx=10, pady=(1, 5))
        self.vram_bar = self.vram_canvas.create_rectangle(0, 0, 0, 11, fill="#2ecc71", width=0)

        self.metrics_label = tk.Label(
            self.body, text="Temp: --°C  |  Power: -- W  |  Clock: -- MHz",
            fg="#bbbbbb", bg=BG_MAIN, font=("Consolas", 8)
        )
        self.metrics_label.pack(anchor="w", padx=10, pady=(0, 3))

        toggle_row = tk.Frame(self.body, bg=BG_MAIN)
        toggle_row.pack(fill="x", padx=10, pady=(0, 4))

        self.toggle_btn = tk.Button(
            toggle_row,
            text="▸ Reveal Models / Processes",
            command=self.toggle_models,
            bg="#2b2b2b", fg="#cccccc",
            activebackground="#3a3a3a", activeforeground="#ffffff",
            bd=0, highlightthickness=0,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
            padx=6, pady=2
        )
        self.toggle_btn.pack(side="left")

        self.grip = tk.Label(
            toggle_row, text="◢", fg="#666666", bg=BG_MAIN,
            font=("Segoe UI", 8), cursor="size_nw_se"
        )
        self.grip.pack(side="right")
        self.grip.bind("<Button-1>", self.start_resize)
        self.grip.bind("<B1-Motion>", self.do_resize)

        self.list_frame = tk.Frame(self.body, bg=BG_PANEL)

        self.scrollbar = tk.Scrollbar(self.list_frame, orient="vertical", bg=BG_PANEL, troughcolor=BG_MAIN)
        self.scrollbar.pack(side="right", fill="y")

        self.proc_text = tk.Text(
            self.list_frame,
            height=5,
            bg=BG_PANEL,
            fg="#cccccc",
            font=("Consolas", 8),
            bd=0,
            highlightthickness=0,
            wrap="none",
            yscrollcommand=self.scrollbar.set,
            padx=5,
            pady=4
        )
        self.proc_text.pack(side="left", fill="both", expand=True)
        self.scrollbar.config(command=self.proc_text.yview)
        self.proc_text.config(state="disabled")

        self._set_status_color("#f1c40f")
        if self.use_taskbar:
            self.root.after(100, lambda: enable_taskbar_alt_tab(self.root))
            self.root.after(150, self._apply_windows_icons)
        if self.use_tray:
            self._start_tray()
        self._poll_hover()
        self.root.after(50, self._consume_results)
        self.root.after_idle(self.root.deiconify)
        threading.Thread(target=self._collect_gpu, daemon=True).start()
        threading.Thread(target=self._collect_details, daemon=True).start()
        threading.Thread(target=self._collect_models, daemon=True).start()

    def _start_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem("Show / Bring to Front", lambda icon, item: self._actions.put(self.bring_to_front), default=True),
            pystray.MenuItem("Toggle Mini Bar", lambda icon, item: self._actions.put(self.toggle_mini)),
            pystray.MenuItem("Toggle Always on Top", lambda icon, item: self._actions.put(self.toggle_topmost)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda icon, item: self._actions.put(self.quit_app)),
        )
        self.tray_icon = pystray.Icon(
            "gpu_activity_monitor",
            make_circle_icon(self._status_color),
            self.title_text,
            menu
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _set_status_color(self, color):
        """Use the same status image for the window and notification area."""
        if color == self._status_color:
            return
        icon = make_circle_icon(color)
        self._taskbar_image = ImageTk.PhotoImage(icon, master=self.root)
        self.root.iconphoto(True, self._taskbar_image)
        previous = self._windows_icons
        new_icons = []
        try:
            new_icons.append(make_windows_icon(icon, 16))
            new_icons.append(make_windows_icon(icon, 32))
        except (OSError, ValueError):
            for handle in new_icons:
                ctypes.windll.user32.DestroyIcon(ctypes.c_void_p(handle))
        else:
            self._windows_icons = tuple(new_icons)
            self._apply_windows_icons()
            for handle in previous:
                ctypes.windll.user32.DestroyIcon(ctypes.c_void_p(handle))
        if self.tray_icon:
            self.tray_icon.icon = icon
        self._status_color = color

    def _apply_windows_icons(self):
        if not self._windows_icons:
            return
        user32 = ctypes.windll.user32
        user32.GetParent.argtypes = [ctypes.c_void_p]
        user32.GetParent.restype = ctypes.c_void_p
        hwnd = user32.GetParent(self.root.winfo_id())
        if not hwnd:
            return
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        for kind, handle in enumerate(self._windows_icons):
            user32.SendMessageW(hwnd, 0x0080, kind, handle)  # WM_SETICON: small, then large

    def bring_to_front(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        if not self._topmost:
            self.root.after(100, lambda: self.root.attributes("-topmost", False))

    def quit_app(self):
        self._stop.set()
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.root.destroy()
        for handle in self._windows_icons:
            ctypes.windll.user32.DestroyIcon(ctypes.c_void_p(handle))
        self._windows_icons = ()

    def _poll_hover(self):
        px, py = self.root.winfo_pointerxy()
        wx, wy = self.root.winfo_rootx(), self.root.winfo_rooty()
        ww, wh = self.root.winfo_width(), self.root.winfo_height()

        if self._header_visible:
            inside = (wx <= px <= wx + ww) and (wy <= py <= wy + wh)
        else:
            inside = (wx <= px <= wx + ww) and (wy + HEADER_H <= py <= wy + wh)

        if inside and not self._header_visible:
            self._header_visible = True
            self.header_content.pack(fill="both", expand=True)
        elif not inside and self._header_visible:
            self._header_visible = False
            self.header_content.pack_forget()

        self.root.after(120, self._poll_hover)

    def _set_height_keep_bottom(self, new_h):
        w = self.root.winfo_width() or HUD_W
        cur_y = self.root.winfo_y()
        cur_h = self.root.winfo_height()
        bottom = cur_y + cur_h
        new_y = max(0, bottom - new_h)
        self.root.geometry(f"{w}x{new_h}+{self.root.winfo_x()}+{new_y}")

    def toggle_topmost(self):
        self._topmost = not self._topmost
        self.root.attributes("-topmost", self._topmost)
        color = "#2ecc71" if self._topmost else "#666666"
        self.pin_btn.config(fg=color, activeforeground=color)

    def start_move(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def do_move(self, event):
        x = self.root.winfo_x() + (event.x - self._drag_x)
        y = self.root.winfo_y() + (event.y - self._drag_y)
        self.root.geometry(f"+{x}+{y}")

    def start_resize(self, event):
        self._res_x = event.x_root
        self._res_y = event.y_root
        self._res_w = self.root.winfo_width()
        self._res_h = self.root.winfo_height()

    def do_resize(self, event):
        new_w = max(320, self._res_w + (event.x_root - self._res_x))
        min_h = (EXPANDED_H - 40) if self._models_visible else COMPACT_H
        new_h = max(min_h, self._res_h + (event.y_root - self._res_y))
        self.root.geometry(f"{new_w}x{new_h}")

    def toggle_models(self):
        if self._models_visible:
            self.list_frame.pack_forget()
            self.toggle_btn.config(text="▸ Reveal Models / Processes")
            self._models_visible = False
            self._set_height_keep_bottom(COMPACT_H)
        else:
            self.list_frame.pack(fill="both", expand=True, padx=10, pady=(2, 6))
            self.toggle_btn.config(text="▾ Hide Models / Processes")
            self._models_visible = True
            self._set_height_keep_bottom(EXPANDED_H)

    def toggle_mini(self):
        if not self._minimized:
            self._minimized = True
            self.body.pack_forget()
            self.mini_frame.pack(fill="both", expand=True)
            self._set_height_keep_bottom(HEADER_H + MINI_H)
        else:
            self._minimized = False
            self.mini_frame.pack_forget()
            self.body.pack(fill="both", expand=True)
            self._set_height_keep_bottom(EXPANDED_H if self._models_visible else COMPACT_H)

    def toggle_expand(self):
        if self._minimized:
            self.toggle_mini()
        if not self._expanded:
            self._normal_geo = self.root.geometry()
            if not self._models_visible:
                self.toggle_models()
            self.root.geometry("460x380")
            self._expanded = True
        else:
            if self._normal_geo:
                self.root.geometry(self._normal_geo)
            self._expanded = False

    @staticmethod
    def _put_latest(target, value):
        try:
            target.get_nowait()
        except queue.Empty:
            pass
        target.put_nowait(value)

    def _collect_gpu(self):
        """Keep GPU readings independent of the optional detail probes."""
        while not self._stop.is_set():
            try:
                result = get_gpu_stats()
            except Exception:
                result = None
            self._put_latest(self._gpu_results, result)
            self._stop.wait(REFRESH_MS / 1000)

    def _collect_details(self):
        while not self._stop.is_set():
            try:
                name = get_gpu_name()
                result = (get_top_processes(name), name)
            except Exception:
                result = ([], "")
            self._put_latest(self._detail_results, result)
            self._stop.wait(REFRESH_MS / 1000)

    def _collect_models(self):
        while not self._stop.is_set():
            try:
                result = get_ollama_models()
            except Exception:
                result = None
            self._put_latest(self._model_results, result)
            self._stop.wait(REFRESH_MS / 1000)

    def _consume_results(self):
        while not self._actions.empty():
            self._actions.get_nowait()()
            if self._stop.is_set():
                return
        changed = False
        try:
            self._latest_stats = self._gpu_results.get_nowait()
            self._has_gpu_result = True
            changed = True
        except queue.Empty:
            pass
        try:
            self._latest_details = self._detail_results.get_nowait()
            changed = True
        except queue.Empty:
            pass
        try:
            self._latest_models = self._model_results.get_nowait()
            self._models_checked = True
            changed = True
        except queue.Empty:
            pass
        if changed:
            if self._has_gpu_result:
                self.update_stats(self._latest_stats, self._latest_models, *self._latest_details)
            else:
                self._render_details(self._latest_models, self._latest_details[0])
        self.root.after(100, self._consume_results)

    def update_stats(self, stats, models, procs, current_name):
        if current_name != self.gpu_name:
            self.gpu_name = current_name
            self.title_text = f"GPU Activity Monitor - {self.gpu_name}" if self.gpu_name else "GPU Activity Monitor"
            self.header_label.config(text=self.title_text)
            self.root.title(self.title_text)

        new_tray_color = "#f1c40f"

        if stats:
            util = stats["util"]
            mem_used = stats["mem_used"]
            mem_total = max(stats["mem_total"], 1)
            mem_pct = int((mem_used / mem_total) * 100)
            temp = stats["temp"]
            power = stats["power"]
            clock = stats["clock"]

            warnings = []
            if temp >= 83:
                warnings.append("THERMAL")
            if util >= 80 and clock <= 400:
                warnings.append("PWR LIMIT")
            if mem_pct >= 92:
                warnings.append("VRAM FULL")
            for m in models or []:
                if "CPU" in m:
                    warnings.append("SPILLOVER")
                    break

            new_tray_color = "#e74c3c" if warnings else pick_color(max(util, mem_pct))

            self.mini_gpu_lbl.config(text=f"GPU {util:>2}%")
            self.mini_gpu_cv.coords(self.mini_gpu_bar, 0, 0, int(82 * util / 100), 10)
            self.mini_gpu_cv.itemconfig(self.mini_gpu_bar, fill=pick_color(util))

            self.mini_vram_lbl.config(text=f"VRAM {mem_pct:>2}%")
            self.mini_vram_cv.coords(self.mini_vram_bar, 0, 0, int(82 * mem_pct / 100), 10)
            self.mini_vram_cv.itemconfig(self.mini_vram_bar, fill=pick_color(mem_pct))
            self.mini_dot.config(fg=new_tray_color)

            if not self._minimized:
                self.util_text.config(text=f"GPU Utilization: {util}%")
                w = self.util_canvas.winfo_width() or (HUD_W - 24)
                self.util_canvas.coords(self.util_bar, 0, 0, int(w * util / 100), 11)
                self.util_canvas.itemconfig(self.util_bar, fill=pick_color(util))

                self.vram_text.config(text=f"VRAM: {mem_used} / {mem_total} MiB ({mem_pct}%)")
                w2 = self.vram_canvas.winfo_width() or (HUD_W - 24)
                self.vram_canvas.coords(self.vram_bar, 0, 0, int(w2 * mem_pct / 100), 11)
                self.vram_canvas.itemconfig(self.vram_bar, fill=pick_color(mem_pct))

                self.metrics_label.config(text=f"Temp: {temp}°C  |  Power: {power:.1f} W  |  Clock: {clock} MHz")

                if warnings:
                    self.warn_label.config(text="⚠ " + " | ".join(warnings), fg="#ff5555", bg="#3d1e1e")
                else:
                    self.warn_label.config(text="STATUS: OK (Full Speed)", fg="#2ecc71", bg="#223322")

                if self.tray_icon:
                    self.tray_icon.title = f"{self.title_text} | GPU {util}% | VRAM {mem_pct}%"
        else:
            self.mini_dot.config(fg="#f1c40f")
            self.mini_gpu_lbl.config(text="GPU --%")
            self.mini_vram_lbl.config(text="VRAM --%")
            self.mini_gpu_cv.coords(self.mini_gpu_bar, 0, 0, 0, 10)
            self.mini_vram_cv.coords(self.mini_vram_bar, 0, 0, 0, 10)
            self.util_text.config(text="GPU Utilization: --%")
            self.vram_text.config(text="VRAM: -- / -- MiB")
            self.metrics_label.config(text="Temp: --°C  |  Power: -- W  |  Clock: -- MHz")
            self.util_canvas.coords(self.util_bar, 0, 0, 0, 11)
            self.vram_canvas.coords(self.vram_bar, 0, 0, 0, 11)
            self.warn_label.config(text="GPU UNAVAILABLE", fg="#f1c40f", bg="#333022")
            if self.tray_icon:
                self.tray_icon.title = self.title_text + " | GPU unavailable"

        self._set_status_color(new_tray_color)
        self._render_details(models, procs)

    def _render_details(self, models, procs):
        if not self._minimized:
            yview = self.proc_text.yview()
            lines = ["Ollama:"]
            if models:
                for m in models:
                    lines.append("  " + " ".join(m.split()[:6]))
            elif models is None:
                lines.append("  (Not available)" if self._models_checked else "  (Checking...)")
            else:
                lines.append("  (No loaded models)")
            lines.append("GPU processes (dedicated VRAM):")
            if procs:
                for p in procs:
                    lines.append(f"  {p}")
            elif procs is None:
                lines.append("  (Checking...)")
            else:
                lines.append("  (No processes reported)")

            self.proc_text.config(state="normal")
            self.proc_text.delete("1.0", "end")
            self.proc_text.insert("1.0", "\n".join(lines))
            self.proc_text.yview_moveto(yview[0])
            self.proc_text.config(state="disabled")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-tray", action="store_true", help="Disable System Tray icon")
    parser.add_argument("--no-taskbar", action="store_true", help="Hide Taskbar and Alt+Tab icon")
    args = parser.parse_args()

    try:
        root = tk.Tk()
        root.withdraw()
        app = GpuHud(root, use_tray=not args.no_tray, use_taskbar=not args.no_taskbar)
        root.mainloop()
    except Exception:
        Path(__file__).with_name("gpu_hud_error.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
